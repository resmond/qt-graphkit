"""A layered graph shown in arrangements: flat, melded, or as a stack of planes (D70, provisional).

``ArrangedView`` shows one ``graphkit_core.arrangement.Arranger``: a flat view or a meld is an
ordinary ``GraphWidget`` with the links among its elements as edges, every node at the
arrangement's places; drag a node there and the move carries to every other arrangement. A
stack is drawn by ``qt_graphkit.planes``, reached only through ``importlib`` here (the one lazy
factory): with OpenGL missing or the settings' switch off, a stack is never offered and asking
for one shows a flat view with the reason. A click on a node keeps only its own lines, through
every layer; where a layer holds more than ``most``, the rest are counted ("+14 more").
"""

from __future__ import annotations

import importlib
from collections.abc import Iterable, Sequence
from dataclasses import replace
from types import ModuleType
from typing import Any

from graphkit_core.arrangement import (
    PERSON,
    STACK,
    Arranger,
    Asked,
    Layered,
    Sizes,
    capped,
)
from graphkit_core.model import Edge, EdgeType, Graph, Node, NodeType, TypeRegistry
from graphkit_core.sources import InMemorySource

from qt_graphkit._qt import QtCore, QtWidgets, Signal
from qt_graphkit.widgets.graph_widget import GraphWidget

PLANES = "qt_graphkit.planes"
#: A plane's colour by depth, from the bottom (the drafts' lineage, schema, query, return type,
#: presentation); more layers take them again.
TINTS = ("#8c8a5c", "#8a63b8", "#4a9a5f", "#4280b8", "#b8605a")
DERIVED = "derived from"


def load_planes(space_on: bool = True) -> tuple[ModuleType | None, str]:
    """The planes package, or None and why not. The only way qt_graphkit reaches it."""
    if not space_on:
        return None, "planes in space are switched off in the settings"
    try:
        planes = importlib.import_module(PLANES)
    except Exception as exc:  # noqa: BLE001 - missing parts mean no stack, with the reason
        return None, f"no OpenGL painter here ({type(exc).__name__}: {exc})"
    reason = planes.why_not()
    return (None, reason) if reason else (planes, "")


def at_once(view: GraphWidget) -> GraphWidget:
    """A view that changes at once, with no fading or sliding: an arrangement switches whole."""
    view.sync.set_settings(replace(view.sync.settings, phase_ms=(0, 0, 0)))
    view.hold_properties(True)  # an element's words are in the title line when it is chosen
    return view


def tint(depth: int) -> str:
    return TINTS[depth % len(TINTS)]


def layered_source(
    layered: Layered, ids: Sequence[str], edges: bool = True, name: str = "arrangement"
) -> InMemorySource:
    """The elements ``ids`` as a graph (a node type per layer), with the links among them as
    edges named ``e<n>`` after the link's place in ``layered.links``."""
    graph = Graph()
    wanted = set(ids)
    for i in ids:
        e = layered.elements[i]
        graph.add_node(Node(i, e.layer, e.name))  # its words are told when it is chosen
    if edges:
        for n, link in enumerate(layered.links):
            if link.derived in wanted and link.source in wanted:
                graph.add_edge(Edge(f"e{n}", DERIVED, link.derived, link.source, {"how": link.how}))
    node_types = [
        NodeType(layer, layer, style={"color": tint(layered.depth(layer))})
        for layer in layered.layers
    ]
    return InMemorySource(graph, TypeRegistry(node_types, [EdgeType(DERIVED)]), name)


class ArrangedView(QtWidgets.QWidget):
    """One layered graph, in whichever arrangement is asked for."""

    arranged = Signal(object)  # Asked: after every change, by the person or a model

    def __init__(
        self,
        layered: Layered,
        space_on: bool = True,
        most: int | None = None,
        parent: QtWidgets.QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.planes, self.planes_reason = load_planes(space_on)
        self.flat = at_once(GraphWidget())
        self.arranger = Arranger(
            layered,
            space_on=space_on,
            painter_present=self.planes is not None,
            sizes=self._measure(layered),
        )
        self.most = most
        self.counts: dict[str, str] = {}  # layer -> "+N more"
        self.title = QtWidgets.QLabel()
        self.title.setObjectName("arrangementTitle")
        self.title.setStyleSheet("padding: 6px 10px; font-weight: bold;")
        self.title.setWordWrap(True)
        self.stage = QtWidgets.QStackedWidget()
        self.flat.selection_changed.connect(self._selected)
        self._framing: list[str] = []
        self.flat.installEventFilter(self)
        self.stage.addWidget(self.flat)
        self.stack: Any = None  # the planes' StackView, made at the first stack
        self.views: list[GraphWidget] = []  # one hidden view per plane
        box = QtWidgets.QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.addWidget(self.title)
        box.addWidget(self.stage, 1)
        self._quiet = False
        self._show()

    def _measure(self, layered: Layered) -> Sizes:
        """One box for every element, as large as the largest drawn: places never overlap."""
        ids = list(layered.elements)
        self.flat.set_source(layered_source(layered, ids, edges=False))
        self.flat.load(ids, depth=0)
        sizes = self.flat.node_sizes().values()
        w = max((s[0] for s in sizes), default=0.0)
        h = max((s[1] for s in sizes), default=0.0)
        base = Sizes()
        return Sizes(box_w=max(w, 80.0), box_h=max(h, 30.0), gap_x=base.gap_x, gap_y=base.gap_y)

    # ---- what the person and the tools ask ---------------------------------------------------
    @property
    def layered(self) -> Layered:
        return self.arranger.layered

    def available(self) -> tuple[str, ...]:
        return self.arranger.available()

    def arrange(
        self, kind: str, layers: Iterable[str | int] = (), style: str | None = None, by: str = ""
    ) -> Asked:
        """Show an arrangement; moves made in the flat view shown now are kept first."""
        self.keep_moves()
        asked = self.arranger.ask(kind, layers, style, by=by or PERSON)
        self._show()
        self.arranged.emit(asked)
        return asked

    def set_space(self, on: bool) -> Asked | None:
        """The settings' switch changed: a stack shown goes flat."""
        if on and self.planes is None:
            self.planes, self.planes_reason = load_planes(True)
        self.keep_moves()
        entry = self.arranger.set_space(on=on, painter=self.planes is not None)
        if entry is not None:
            self._show()
            self.arranged.emit(entry)
        return entry

    def choose(self, element: str | None) -> None:
        """Keep only ``element``'s own lines lit (None: every line plain)."""
        self.arranger.choose(element)
        self._light()

    def keep_moves(self) -> dict[str, tuple[float, float]]:
        """Places a person gave in the flat view, carried back to every arrangement."""
        if self.arranger.shown.kind == STACK or self.stage.currentWidget() is not self.flat:
            return {}
        shown = set(self.arranger.visible())
        placed = {i: xy for i, xy in self.flat.centres().items() if i in shown}
        moved = self.arranger.moved(placed)
        if moved and self.views:
            for k, view in enumerate(self.views):
                view.place_centres({i: self.arranger.places.centre[i] for i in self.layered.ids(k)})
        return moved

    # ---- showing ---------------------------------------------------------------------------
    def _show(self) -> None:
        s = self.arranger.shown
        if s.kind == STACK:
            self._show_stack()
        else:
            self._show_flat()
        self._say()

    def _shown_ids(self) -> list[str]:
        """The elements a flat view shows: every one, or the first ``most`` of each layer."""
        out: list[str] = []
        self.counts = {}
        lit = self.arranger.lit()
        first = lit.elements if lit is not None else ()
        for k in sorted(self.arranger.shown.depths):
            ids = self.layered.ids(k)
            if self.most is None:
                out += ids
                continue
            c = capped(ids, self.most, first)
            out += list(c.shown)
            if c.more:
                self.counts[self.layered.layer_at(k)] = c.says
        return out

    def _show_flat(self) -> None:
        ids = self._shown_ids()
        self._quiet = True
        try:
            places = self.arranger.flat_places()
            self.flat.place_centres({i: places[i] for i in ids})
            self.flat.set_source(
                layered_source(self.layered, ids, name=self.arranger.shown.says(self.layered))
            )
            self.flat.load(ids, depth=0)
            self.flat.place_centres({i: places[i] for i in ids})
        finally:
            self._quiet = False
        self.stage.setCurrentWidget(self.flat)
        self._framing = ids  # framed again once the view has its size (it may be hidden now)
        self.flat.frame(ids)
        QtCore.QTimer.singleShot(0, self._frame_again)
        self._light()

    def _frame_again(self) -> None:
        if self._framing and self.stage.currentWidget() is self.flat:
            self.flat.frame(self._framing)

    def eventFilter(self, obj, event) -> bool:  # noqa: N802 - Qt override
        kinds = (QtCore.QEvent.Type.Resize, QtCore.QEvent.Type.Show)
        if obj is self.flat and event.type() in kinds:
            QtCore.QTimer.singleShot(0, self._frame_again)
        return False

    def _views(self) -> list[GraphWidget]:
        """One hidden view per layer, each node at the stack's places."""
        if self.views:
            return self.views
        p = self.arranger.places
        for k in range(len(self.layered.layers)):
            ids = self.layered.ids(k)
            # A window of its own, never on screen, owned by this view: as a plain child it
            # would paint over the stage.
            view = at_once(GraphWidget(parent=self))
            view.setWindowFlags(QtCore.Qt.WindowType.Window)
            view.setAttribute(QtCore.Qt.WidgetAttribute.WA_DontShowOnScreen, True)
            view.resize(int(p.wide) + 40, int(p.high) + 40)
            view.set_source(
                layered_source(self.layered, ids, edges=False, name=self.layered.layer_at(k))
            )
            view.place_centres({i: p.centre[i] for i in ids})
            view.show()
            view.load(ids, depth=0)
            view.place_centres({i: p.centre[i] for i in ids})
            self.views.append(view)
        return self.views

    def _show_stack(self) -> None:
        if self.planes is None:  # the arranger never offers a stack then; kept for safety
            self._show_flat()
            return
        if self.stack is None:
            tints = [tint(k) for k in range(len(self.layered.layers))]
            self.stack = self.planes.make_stack(self.arranger, self._views(), tints, self)
            self.stack.chosen.connect(lambda node: self.choose(node))
            self.stage.addWidget(self.stack)
            self.stage.setCurrentWidget(self.stack)
            QtCore.QTimer.singleShot(0, lambda: self.stack.turned_out(0))
        else:
            for k in range(len(self.layered.layers)):
                self.stack.touch(k)
            self.stage.setCurrentWidget(self.stack)
            self.stack.turned_out()
        self._light()

    def _light(self) -> None:
        lit = self.arranger.lit()
        if self.stack is not None:
            self.stack.touch()
        if self.stage.currentWidget() is not self.flat:
            self._say()
            return
        if lit is None:
            self.flat.fade_edges(None)
            self.flat.set_highlight(())
        else:
            index = {link: n for n, link in enumerate(self.layered.links)}
            self.flat.fade_edges([f"e{index[link]}" for link in lit.links])
            self.flat.set_highlight(lit.elements & set(self.flat.graph.nodes))
        self._say()

    def _selected(self, ids: list[str]) -> None:
        if self._quiet:
            return
        node = ids[0] if len(ids) == 1 else None
        if node != self.arranger.chosen:
            self.choose(node)

    def _say(self) -> None:
        a = self.arranger
        s = a.shown
        parts = [s.says(self.layered)]
        shown = self._count_shown()
        parts.append(f"{shown} elements")
        if a.chosen is not None:
            lit = a.lit()
            e = a.layered.elements[a.chosen]
            said = f" ({e.says[0]})" if e.says else ""
            parts.append(f"{e.name}{said}: {len(lit.links)} own lines")
        parts += [f"{layer} {more}" for layer, more in self.counts.items()]
        last = a.log[-1] if a.log else None
        if last is not None and last.reason:
            parts.append(last.reason)
        self.title.setText(" · ".join(parts))

    def _count_shown(self) -> int:
        if self.arranger.shown.kind == STACK:
            return len(self.layered.elements)
        return len(self.flat.graph.nodes)

    def describe(self) -> dict:
        return self.arranger.describe()
