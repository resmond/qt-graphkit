"""Expand-on-demand: grow the displayed graph from a source, a bounded batch at a time.

An ``Explorer`` holds a source and the ``Graph`` the view shows. ``expand(node)`` asks the source
for the node's neighbours that are not on screen yet (``GraphQuery.shown``), at most ``limit`` of
them, and merges them - with their edges to what is already shown - in one change event.
Expanding the same node again brings the next batch, until the source has no more
(``exhausted``). No Qt here: the widget layer calls this from the view's double-click or
selection, and running it off the GUI thread is the async wrapper's job (Phase 1d).
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any

from qt_graphkit.model import Direction, Graph, Subgraph
from qt_graphkit.sources.protocol import DEFAULT_LIMIT, GraphQuery, GraphSource


@dataclass(frozen=True)
class Expansion:
    node_id: str
    added: tuple[str, ...]  # node ids that appeared
    truncated: bool  # more neighbours are waiting: expand again for the next batch
    total: int | None  # neighbours not shown before this call, when the source knows
    exhausted: bool  # nothing more to bring for this node, direction and edge types

    @property
    def remaining(self) -> int | None:
        return None if self.total is None else max(self.total - len(self.added), 0)


class Explorer:
    def __init__(
        self, source: GraphSource, graph: Graph | None = None, limit: int = DEFAULT_LIMIT
    ) -> None:
        self.source = source
        self.graph = graph if graph is not None else Graph()
        self.limit = limit
        self._exhausted: set[tuple[str, Direction, frozenset[str] | None]] = set()

    def load(
        self,
        seeds: Iterable[str] = (),
        *,
        named: str | None = None,
        params: Mapping[str, Any] | None = None,
        depth: int = 1,
        direction: Direction = "both",
        edge_types: Iterable[str] | None = None,
        node_types: Iterable[str] | None = None,
        limit: int | None = None,
        replace: bool = True,
    ) -> Subgraph:
        """Show a query's result: replacing what is shown, or adding to it."""
        q = GraphQuery(
            seeds=tuple(seeds),
            depth=depth,
            direction=direction,
            edge_types=frozenset(edge_types) if edge_types is not None else None,
            node_types=frozenset(node_types) if node_types is not None else None,
            named=named,
            params=params or {},
            limit=limit or self.limit,
            shown=frozenset() if replace else frozenset(self.graph.nodes),
        )
        sub = self.source.query(q)
        with self.graph.batch():
            if replace:
                self.graph.clear()
                self._exhausted.clear()
            self.graph.merge(sub)
        return sub

    def expand(
        self,
        node_id: str,
        direction: Direction = "both",
        edge_types: Iterable[str] | None = None,
        limit: int | None = None,
    ) -> Expansion:
        """Show the next batch of ``node_id``'s neighbours (at most ``limit`` new nodes)."""
        types = frozenset(edge_types) if edge_types is not None else None
        key = (node_id, direction, types)
        if key in self._exhausted:
            return Expansion(node_id, (), False, 0, True)
        before = set(self.graph.nodes)
        sub = self.source.query(
            GraphQuery(
                seeds=(node_id,),
                depth=1,
                direction=direction,
                edge_types=types,
                limit=limit or self.limit,
                shown=frozenset(before),
            )
        )
        self.graph.merge(sub)
        added = tuple(n.id for n in sub.nodes if n.id not in before)
        exhausted = not sub.truncated
        if exhausted:
            self._exhausted.add(key)
        total = None if sub.total is None else sub.total - (0 if node_id in before else 1)
        return Expansion(node_id, added, sub.truncated, total, exhausted)

    def hide(self, node_ids: Iterable[str]) -> None:
        """Remove nodes from the view (not from the source). Hidden nodes can come back, so
        every node may have more to show again."""
        with self.graph.batch():
            for node_id in node_ids:
                if node_id in self.graph:
                    self.graph.remove_node(node_id)
        self._exhausted.clear()
