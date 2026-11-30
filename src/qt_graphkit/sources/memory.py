"""An in-memory ``GraphSource`` over a ``Graph``: for tests, examples and the size test.

Neighbourhood queries walk breadth-first from the seeds, depth by depth, and stop at the
limit (``truncated``). It supports live changes and property write-back, so the view's
subscribe/apply paths can be exercised without a real source.
"""

from __future__ import annotations

from collections import deque
from collections.abc import Callable

from qt_graphkit.model import Graph, GraphChange, Subgraph, TypeRegistry
from qt_graphkit.sources.protocol import (
    Capability,
    GraphEdit,
    GraphQuery,
    NotSupported,
    SourceDescription,
    Unsubscribe,
)


class InMemorySource:
    def __init__(self, graph: Graph, types: TypeRegistry | None = None, name: str = "memory"):
        self.graph = graph
        self._description = SourceDescription(
            name=name,
            types=types or TypeRegistry(),
            capabilities=Capability.QUERY | Capability.SUBSCRIBE | Capability.APPLY,
        )

    def describe(self) -> SourceDescription:
        return self._description

    def query(self, q: GraphQuery) -> Subgraph:
        if q.named is not None:
            raise NotSupported(f"source {self._description.name!r} has no named queries")
        g = self.graph
        missing = [s for s in q.seeds if s not in g]
        if missing:
            raise KeyError(f"seed node(s) not in the source: {missing}")

        def wanted(node_id: str) -> bool:
            return q.node_types is None or g.node(node_id).type in q.node_types

        # Breadth-first from the seeds; stop at the limit. Truncated = a wanted node was
        # still waiting when the limit was reached.
        picked: dict[str, None] = {}
        queue = deque((s, 0) for s in q.seeds if wanted(s))
        truncated = False
        while queue:
            node_id, depth = queue.popleft()
            if node_id in picked:
                continue
            if len(picked) >= q.limit:
                truncated = True
                break
            picked[node_id] = None
            if depth < q.depth:
                queue.extend(
                    (n, depth + 1)
                    for n in g.neighbors(node_id, q.direction, q.edge_types)
                    if n not in picked and wanted(n)
                )

        ids = set(picked)
        edges = tuple(
            e
            for e in g.edges.values()
            if e.source in ids
            and e.target in ids
            and (q.edge_types is None or e.type in q.edge_types)
        )
        note = f"limit {q.limit} reached" if truncated else ""
        return Subgraph(tuple(g.node(i) for i in picked), edges, truncated, note)

    def subscribe(self, listener: Callable[[GraphChange], None]) -> Unsubscribe:
        return self.graph.subscribe(listener)

    def apply(self, edit: GraphEdit) -> None:
        if edit.node_id not in self.graph:
            raise KeyError(f"node {edit.node_id!r} is not in the source")
        self.graph.update_node(edit.node_id, **edit.properties)
