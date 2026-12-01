"""``GraphWidget``: the embeddable graph view - scene, property panel and status line.

Wiring (decision D10: widgets do it, the api facade wraps a widget):
  double-click a node  -> Explorer.expand(node): its next batch of neighbours appears
  selection changes    -> the property panel shows the first selected node
  every load / expand  -> the status line says what is shown and what is left

Calls the source synchronously for now (the in-memory source); an async wrapper that keeps
slow sources off the GUI thread comes with the Neo4j adapter (Phase 1d).
"""

from __future__ import annotations

from collections.abc import Iterable

from qt_graphkit._qt import Qt, QtWidgets, Signal
from qt_graphkit.model import Graph, Subgraph, TypeRegistry
from qt_graphkit.sources import DEFAULT_LIMIT, Expansion, Explorer, GraphSource
from qt_graphkit.view import ViewSync
from qt_graphkit.widgets.property_panel import PropertyPanel


def shown_text(n: int) -> str:
    return f"{n} node{'' if n == 1 else 's'} shown"


def describe_load(sub: Subgraph, shown: int) -> str:
    text = shown_text(shown)
    if sub.truncated:
        matched = f": {sub.total:,} matched" if sub.total is not None else ""
        text += f" - limit reached{matched}"
    return text


def describe_expansion(exp: Expansion, label: str) -> str:
    if exp.exhausted and not exp.added:
        return f"{label}: nothing more to show"
    text = f"{label}: +{len(exp.added)}"
    if exp.truncated:
        more = f"{exp.remaining:,} more" if exp.remaining is not None else "more"
        text += f", {more} - double-click again"
    else:
        text += ", all shown"
    return text


class GraphWidget(QtWidgets.QWidget):
    expanded = Signal(object)  # Expansion
    selection_changed = Signal(list)  # model ids

    def __init__(
        self,
        source: GraphSource | None = None,
        types: TypeRegistry | None = None,
        limit: int = DEFAULT_LIMIT,
        parent: QtWidgets.QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.limit = limit
        self.graph = Graph()
        self.sync = ViewSync(self.graph, types)
        self.explorer: Explorer | None = None
        self.properties = PropertyPanel()
        self.status = QtWidgets.QLabel("no source")

        split = QtWidgets.QSplitter(Qt.Orientation.Horizontal)
        split.addWidget(self.sync.node_graph.widget)
        split.addWidget(self.properties)
        split.setStretchFactor(0, 4)
        split.setStretchFactor(1, 1)
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(split)
        layout.addWidget(self.status)

        self.sync.on_node_activated(self._activated)
        self.sync.on_selection_changed(self._selected)
        if source is not None:
            self.set_source(source)

    # ---- source ------------------------------------------------------------------------
    def set_source(self, source: GraphSource) -> None:
        """Show ``source`` from now on; what was shown is cleared. Node types come from it."""
        self.graph.clear()
        types = source.describe().types
        if types.node_types or types.edge_types:
            self.sync.types = types
        self.explorer = Explorer(source, self.graph, self.limit)
        self.status.setText(f"source: {source.describe().name}")

    def _need_explorer(self) -> Explorer:
        if self.explorer is None:
            raise RuntimeError("no source: call set_source() first")
        return self.explorer

    # ---- actions -----------------------------------------------------------------------
    def load(self, seeds: Iterable[str] = (), **kwargs) -> Subgraph:
        """Show a query's result (see Explorer.load for the keyword arguments)."""
        sub = self._need_explorer().load(seeds, **kwargs)
        self.status.setText(describe_load(sub, len(self.graph)))
        return sub

    def expand(self, node_id: str, **kwargs) -> Expansion:
        exp = self._need_explorer().expand(node_id, **kwargs)
        label = self.graph.node(node_id).label if node_id in self.graph else node_id
        self.status.setText(describe_expansion(exp, label))
        self.expanded.emit(exp)
        return exp

    def hide(self, node_ids: Iterable[str]) -> None:
        self._need_explorer().hide(node_ids)
        self.status.setText(shown_text(len(self.graph)))

    def hide_selected(self) -> None:
        self.hide(self.selected_ids())

    def select(self, node_ids: Iterable[str], replace: bool = True) -> None:
        self.sync.select(node_ids, replace)

    def selected_ids(self) -> list[str]:
        return self.sync.selected_ids()

    def layout_graph(self) -> None:
        self.sync.layout()

    # ---- wiring ------------------------------------------------------------------------
    def _activated(self, node_id: str) -> None:
        if self.explorer is not None:
            self.expand(node_id)

    def _selected(self, ids: list[str]) -> None:
        first = next((i for i in ids if i in self.graph), None)
        self.properties.show_node(self.graph.node(first) if first else None)
        self.selection_changed.emit(ids)
