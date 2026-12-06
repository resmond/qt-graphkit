"""``Graphkit``: the scripting facade for consoles, scripts and hosts.

    gk = Graphkit(source=InMemorySource(graph))   # or Graphkit(widget=existing_widget)
    gk.show("PartDesign::Pad")                    # what to start from
    gk.expand("PartDesign::Pad")                  # next batch of neighbours
    gk.select("PartDesign::FeatureExtrude")
    gk.on_selection(print)                        # react to the user's clicks
    gk.use("mutators.toml", module="src/App/")    # a perspective: how the graph is shown
    gk.frame(*gk.selected)                        # fit nodes in the view
    gk.viewpoint("face-zy"); gk.pivot(yaw=-30)    # turn an arranged perspective

Every call goes through the wrapped ``GraphWidget`` (decision D10), so what a script does and
what a user does in the window stay one and the same state.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from pathlib import Path
from typing import Any

from graphkit_core.model import Direction, Graph, GraphChange, Node, TypeRegistry
from graphkit_core.perspective import Camera, Looks, Perspective, load, parse
from graphkit_core.sources import DEFAULT_LIMIT, Expansion, GraphEdit, GraphSource

from qt_graphkit.widgets import GraphWidget


class Graphkit:
    def __init__(
        self,
        widget: GraphWidget | None = None,
        *,
        source: GraphSource | None = None,
        types: TypeRegistry | None = None,
        limit: int = DEFAULT_LIMIT,
    ) -> None:
        self.widget = widget if widget is not None else GraphWidget(types=types, limit=limit)
        if source is not None:
            self.open(source)

    def __repr__(self) -> str:
        src = self.widget.explorer.source.describe().name if self.widget.explorer else "none"
        return f"<Graphkit source={src!r} nodes={len(self.graph)} selected={len(self.selected)}>"

    # ---- state -------------------------------------------------------------------------
    @property
    def graph(self) -> Graph:
        """The graph on screen (a bounded part of the source)."""
        return self.widget.graph

    @property
    def selected(self) -> list[str]:
        return self.widget.selected_ids()

    def node(self, node_id: str) -> Node:
        return self.graph.node(node_id)

    def nodes(self, type: str | None = None) -> list[Node]:  # noqa: A002 - reads naturally
        return [n for n in self.graph.nodes.values() if type is None or n.type == type]

    def neighbours(
        self, node_id: str, direction: Direction = "both", types: Iterable[str] | None = None
    ) -> list[str]:
        """Neighbours on screen; ``expand`` fetches more from the source."""
        return self.graph.neighbors(node_id, direction, types)

    # ---- actions -----------------------------------------------------------------------
    def open(self, source: GraphSource) -> Graphkit:
        self.widget.set_source(source)
        return self

    def show(self, *seeds: str, replace: bool = True, **kwargs) -> list[str]:
        """Show the seeds (and, with depth=, their surroundings); returns the ids shown."""
        kwargs.setdefault("depth", 0)
        self.widget.load(seeds, replace=replace, **kwargs)
        return list(self.graph.nodes)

    def query(self, name: str, **params) -> list[str]:
        """Run a source's named query (see the source's describe().queries)."""
        self.widget.load((), named=name, params=params)
        return list(self.graph.nodes)

    def expand(
        self,
        node_id: str,
        direction: Direction = "both",
        types: Iterable[str] | None = None,
        limit: int | None = None,
    ) -> Expansion:
        return self.widget.expand(node_id, direction=direction, edge_types=types, limit=limit)

    def set(self, node_id: str, **properties) -> Node:
        """Write properties back to the source (where it allows them) and show them."""
        if node_id not in self.graph:
            raise KeyError(f"{node_id!r} is not shown")
        return self.widget.apply(GraphEdit(node_id, properties))

    def hide(self, *node_ids: str) -> None:
        self.widget.hide(node_ids)

    def select(self, *node_ids: str, replace: bool = True) -> None:
        self.widget.select(node_ids, replace)

    def layout(self) -> None:
        self.widget.layout_graph()

    def frame(self, *node_ids: str) -> None:
        """Fit these nodes in the view (none: everything shown)."""
        self.widget.frame(node_ids)

    # ---- perspectives (D25) ------------------------------------------------------------
    def use(
        self, perspective: Perspective | str | Path | Mapping[str, Any] | None, **params
    ) -> Looks:
        """Show the graph under a perspective: a ``Perspective``, a TOML file's path, or its
        dict form; ``params`` fill its placeholders. None goes back to the types' styles.
        Returns the resolved looks (what each node and edge got)."""
        if isinstance(perspective, str | Path):
            perspective = load(perspective)
        elif isinstance(perspective, Mapping):
            perspective = parse(perspective)
        return self.widget.set_perspective(perspective, **params)

    def viewpoint(self, name: str) -> bool:
        """Turn an arranged perspective to a named viewpoint: face-xy (x across, y down),
        face-zy (z across), face-xz (from above) or oblique. False when nothing is arranged."""
        return self.widget.viewpoint(name)

    def pivot(self, yaw: float = 0.0, pitch: float = 0.0) -> bool:
        """Orbit the camera's target (the focus) by ``yaw`` / ``pitch`` degrees."""
        return self.widget.pivot(yaw, pitch)

    @property
    def camera(self) -> Camera | None:
        """Where an arranged perspective is seen from now (None: nothing arranged)."""
        return self.widget.sync.camera

    @property
    def perspective(self) -> Perspective | None:
        """The perspective in use, with its parameters filled in."""
        return self.widget.sync.perspective

    @property
    def looks(self) -> Looks | None:
        """What each shown node and edge looks like now."""
        return self.widget.sync.looks

    # ---- listening ---------------------------------------------------------------------
    def on_selection(self, callback: Callable[[list[str]], None]) -> Callable[[], None]:
        """Call ``callback(selected ids)`` on every selection change; returns an unsubscribe."""
        self.widget.selection_changed.connect(callback)
        return lambda: self.widget.selection_changed.disconnect(callback)

    def on_change(self, callback: Callable[[GraphChange], None]) -> Callable[[], None]:
        """Call ``callback(change)`` whenever the graph on screen changes."""
        return self.graph.subscribe(callback)
