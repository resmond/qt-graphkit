"""Neo4j adapter: a read-only ``GraphSource`` over Cypher (optional extra ``qt-graphkit[neo4j]``).

A ``Neo4jMapping`` says how the database looks to the view: which labels become which node
types (most specific first, so ``:Symbol:Function`` shows as ``Function``), which property is a
label's stable key and which is its display text, which labels to leave out, and the named
Cypher queries the source offers (see ``presets/`` for codegraph's).

Node ids are ``"<type>:<key>"``, stable across reloads of the same data. Each query is bounded
(``GraphQuery.limit``); neighbourhood queries skip nodes already shown and report the total.
Calls are synchronous; the driver is thread-safe and every call opens its own session, so the
widget can run queries on a worker thread. No live changes, no write-back.
"""

from __future__ import annotations

import threading
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any

from qt_graphkit.model import Edge, EdgeType, Node, NodeType, Subgraph, TypeRegistry
from qt_graphkit.sources.protocol import (
    Capability,
    GraphEdit,
    GraphQuery,
    NotSupported,
    QuerySpec,
    SourceDescription,
    Unsubscribe,
)

MAX_PROPERTY_CHARS = 200  # long values (call sites, docs) are cut for display


@dataclass(frozen=True)
class LabelMap:
    label: str  # Neo4j label
    type: str  # model node type
    key: str  # stable key property
    text: str  # display property (falls back to key)
    color: str = ""  # display hint, e.g. "#3a6ea5"


@dataclass(frozen=True)
class NamedQuery:
    """Cypher returning nodes as column ``n`` (one row each); ``$limit`` is always passed."""

    spec: QuerySpec
    cypher: str


@dataclass(frozen=True)
class Neo4jMapping:
    name: str
    labels: tuple[LabelMap, ...]  # most specific first
    edge_types: tuple[EdgeType, ...] = ()
    exclude_labels: frozenset[str] = frozenset()
    queries: tuple[NamedQuery, ...] = ()
    hidden_properties: frozenset[str] = field(default_factory=frozenset)

    def types(self) -> TypeRegistry:
        seen: dict[str, NodeType] = {}
        for m in self.labels:
            if m.type not in seen:
                style = {"color": m.color} if m.color else {}
                seen[m.type] = NodeType(m.type, style=style)
        return TypeRegistry(seen.values(), self.edge_types)

    def label_for(self, labels: Iterable[str]) -> LabelMap | None:
        present = set(labels)
        return next((m for m in self.labels if m.label in present), None)


def node_from_neo4j(
    mapping: Neo4jMapping, labels: Iterable[str], props: Mapping[str, Any], element_id: str
) -> Node:
    """Model node for a Neo4j node (pure: unit-tested without a database)."""
    labels = list(labels)
    m = mapping.label_for(labels)
    if m is None:
        node_type = labels[0] if labels else "unknown"
        key, text = element_id, str(props.get("name") or element_id)
    else:
        node_type = m.type
        key = str(props.get(m.key) if props.get(m.key) is not None else element_id)
        text = str(props.get(m.text) or key)
    shown = {k: _short(v) for k, v in sorted(props.items()) if k not in mapping.hidden_properties}
    return Node(f"{node_type}:{key}", node_type, text, shown)


def _short(value: Any) -> Any:
    if isinstance(value, list) and len(value) > 8:
        value = [*value[:8], f"... {len(value) - 8} more"]
    text = str(value)
    return text[:MAX_PROPERTY_CHARS] + "..." if len(text) > MAX_PROPERTY_CHARS else value


PATTERNS = {"out": "(s)-[r]->(n)", "in": "(s)<-[r]-(n)", "both": "(s)-[r]-(n)"}


def neighbourhood_cypher(direction: str) -> str:
    """One hop from the seeds: new neighbours (not excluded), their total, a bounded page."""
    return f"""
MATCH (s) WHERE elementId(s) IN $seeds
MATCH {PATTERNS[direction]}
WHERE ($types IS NULL OR type(r) IN $types)
  AND NOT elementId(n) IN $exclude
  AND NOT any(l IN labels(n) WHERE l IN $excluded_labels)
  AND ($node_labels IS NULL OR any(l IN labels(n) WHERE l IN $node_labels))
WITH DISTINCT n
ORDER BY coalesce(n.qname, n.type_name, n.name, n.path, n.id, elementId(n))
WITH collect(n) AS ns
RETURN size(ns) AS total, ns[0..$limit] AS picked
"""


EDGES_CYPHER = """
MATCH (a) WHERE elementId(a) IN $returned
MATCH (a)-[r]-(b) WHERE elementId(b) IN $on_screen
  AND ($types IS NULL OR type(r) IN $types)
RETURN DISTINCT r, elementId(startNode(r)) AS s, elementId(endNode(r)) AS t
"""


class Neo4jSource:
    def __init__(
        self,
        uri: str,
        auth: tuple[str, str] | Callable[[], tuple[str, str]],
        mapping: Neo4jMapping,
        database: str = "neo4j",
    ) -> None:
        from neo4j import GraphDatabase  # optional extra: qt-graphkit[neo4j]

        user, pw = auth() if callable(auth) else auth
        self._driver = GraphDatabase.driver(uri, auth=(user, pw))
        self.uri, self.database, self.mapping = uri, database, mapping
        self._eid: dict[str, str] = {}  # model node id -> Neo4j elementId
        self._lock = threading.Lock()
        self._description = SourceDescription(
            name=mapping.name,
            types=mapping.types(),
            capabilities=Capability.QUERY,
            queries=tuple(q.spec for q in mapping.queries),
        )

    def close(self) -> None:
        self._driver.close()

    # ---- protocol ----------------------------------------------------------------------
    def describe(self) -> SourceDescription:
        return self._description

    def subscribe(self, listener) -> Unsubscribe:
        raise NotSupported(f"{self.mapping.name}: no live changes (refreshes after each load)")

    def apply(self, edit: GraphEdit) -> None:
        raise NotSupported(f"{self.mapping.name}: read-only")

    def query(self, q: GraphQuery) -> Subgraph:
        if q.named is not None:
            return self._named(q)
        return self._neighbourhood(q)

    # ---- internals ---------------------------------------------------------------------
    def _run(self, cypher: str, **params) -> list:
        with self._driver.session(database=self.database, default_access_mode="READ") as s:
            return list(s.run(cypher, **params))

    def _node(self, n) -> Node:
        node = node_from_neo4j(self.mapping, n.labels, dict(n), n.element_id)
        with self._lock:
            self._eid[node.id] = n.element_id
        return node

    def _eids(self, ids: Iterable[str]) -> list[str]:
        with self._lock:
            return [self._eid[i] for i in ids if i in self._eid]

    def _resolve(self, ids: Iterable[str]) -> list[str]:
        """elementIds for model ids: cached, or looked up by "<type>:<key>"."""
        out = []
        for node_id in ids:
            with self._lock:
                eid = self._eid.get(node_id)
            if eid is None:
                node_type, _, key = node_id.partition(":")
                m = next((x for x in self.mapping.labels if x.type == node_type), None)
                if m is None:
                    raise KeyError(f"{node_id!r}: unknown node type {node_type!r}")
                rows = self._run(
                    f"MATCH (n:`{m.label}`) WHERE n[$key] = $value RETURN n LIMIT 1",
                    key=m.key,
                    value=key,
                )
                if not rows:
                    raise KeyError(f"{node_id!r}: not in {self.mapping.name}")
                self._node(rows[0]["n"])  # caches its elementId
                eid = rows[0]["n"].element_id
            out.append(eid)
        return out

    def _labels_of_types(self, types: frozenset[str] | None) -> list[str] | None:
        if types is None:
            return None
        return [m.label for m in self.mapping.labels if m.type in types]

    def _neighbourhood(self, q: GraphQuery) -> Subgraph:
        seed_eids = self._resolve(q.seeds)
        shown_eids = set(self._eids(q.shown))
        seed_rows = self._run("MATCH (n) WHERE elementId(n) IN $ids RETURN n", ids=seed_eids)
        nodes: dict[str, Node] = {}
        for row in seed_rows:
            node = self._node(row["n"])
            nodes[node.id] = node
        counted = sum(1 for e in seed_eids if e not in shown_eids)  # as InMemorySource:
        frontier, total, truncated = seed_eids, counted, False  # new seeds count
        visited = set(seed_eids) | shown_eids
        types = sorted(q.edge_types) if q.edge_types is not None else None
        for _ in range(q.depth):
            if not frontier:
                break
            room = max(q.limit - counted, 0)
            row = self._run(
                neighbourhood_cypher(q.direction),
                seeds=frontier,
                types=types,
                exclude=sorted(visited),
                excluded_labels=sorted(self.mapping.exclude_labels),
                node_labels=self._labels_of_types(q.node_types),
                limit=room,
            )[0]
            total += row["total"]
            picked = row["picked"]
            truncated = truncated or row["total"] > len(picked)
            frontier = []
            for n in picked:
                node = self._node(n)
                nodes[node.id] = node
                frontier.append(n.element_id)
                visited.add(n.element_id)
            counted += len(picked)
            if counted >= q.limit:
                truncated = truncated or bool(frontier and q.depth > 1)
                break
        edges = self._edges(list(nodes), q.shown, types)
        note = f"limit {q.limit} reached; {total:,} in total" if truncated else ""
        return Subgraph(tuple(nodes.values()), edges, truncated, note, total)

    def _edges(self, returned: list[str], shown: Iterable[str], types) -> tuple[Edge, ...]:
        ret = self._eids(returned)
        on_screen = sorted(set(ret) | set(self._eids(shown)))
        with self._lock:
            model_of = {v: k for k, v in self._eid.items()}
        edges = []
        for row in self._run(EDGES_CYPHER, returned=ret, on_screen=on_screen, types=types):
            r = row["r"]
            a, b = model_of.get(row["s"]), model_of.get(row["t"])
            if a and b:
                props = {k: _short(v) for k, v in dict(r).items()}
                edges.append(Edge(r.element_id, r.type, a, b, props))
        return tuple(edges)

    def _named(self, q: GraphQuery) -> Subgraph:
        nq = next((x for x in self.mapping.queries if x.spec.name == q.named), None)
        if nq is None:
            raise NotSupported(f"{self.mapping.name} has no named query {q.named!r}")
        missing = [p for p in nq.spec.params if p not in q.params]
        if missing:
            raise ValueError(f"query {q.named!r} needs {missing}")
        rows = self._run(nq.cypher, limit=q.limit + 1, **dict(q.params))
        truncated = len(rows) > q.limit
        nodes = {}
        for row in rows[: q.limit]:
            node = self._node(row["n"])
            nodes[node.id] = node
        edges = self._edges(list(nodes), q.shown, None)
        note = f"limit {q.limit} reached" if truncated else ""
        return Subgraph(tuple(nodes.values()), edges, truncated, note)
