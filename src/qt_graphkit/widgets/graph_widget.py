"""``GraphWidget``: the embeddable graph view - scene, property panel and messages.

Wiring (decision D10: widgets do it, the api facade wraps a widget):
  double-click a node  -> Explorer.expand(node): its next batch of neighbours appears
  selection changes    -> the property panel shows the first selected node
  every load / expand  -> a message says what is shown and what is left (``status``: a
                          bubble at the view's bottom left until clicked or the view changes)
  edit a property      -> written back through the source (where it allows), then shown
  right-click a node   -> Show text / Hide text: a read-only viewer beside it (node_text);
                          greyed out, with the reason, when its text cannot be read
  the property panel   -> docked beside the scene, or floating over it in a card (D27)

Threads: ``load``/``expand`` are synchronous (scripts, tests); ``load_async``/``expand_async``
and the double-click run ``source.query`` on one worker thread and merge the result on the GUI
thread, so a slow source (Neo4j) never freezes the view. A source that must stay on the GUI
thread (``SourceDescription.gui_thread``, e.g. FreeCAD) is called inline instead.
Live sources (``Capability.SUBSCRIBE``) are followed: their change events, from any thread,
are applied on the GUI thread to what is shown (``Explorer.follow``).
One query runs at a time: a request while busy is refused (returns False, says so in a
message). A result that arrives after ``set_source`` is dropped.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from graphkit_core.lens import combine
from graphkit_core.model import Graph, Subgraph, TypeRegistry, packed_placer
from graphkit_core.node_text import MAX_LINES, NodeText, NoText, TextProvider, TextState
from graphkit_core.perspective import (
    VIEWPOINTS,
    Camera,
    Looks,
    Perspective,
    PerspectiveError,
    Selection,
)
from graphkit_core.sources import (
    DEFAULT_LIMIT,
    Capability,
    Expansion,
    Explorer,
    GraphEdit,
    GraphSource,
    NotSupported,
)

from qt_graphkit._qt import Qt, QtCore, QtWidgets, Signal
from qt_graphkit.view import ViewSync
from qt_graphkit.widgets.guide import png_bytes
from qt_graphkit.widgets.look import wear_icon
from qt_graphkit.widgets.overlays import (
    MARGIN,
    ActionRing,
    ButtonColumn,
    ButtonRow,
    FloatingCard,
    MessageBubble,
    _port,
)
from qt_graphkit.widgets.property_panel import PropertyPanel
from qt_graphkit.widgets.stage import Ground

GLIDE_MS = 180  # opacity and scale glide when the focus moves (perspectives, D25)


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
    edge_selection_changed = Signal(list)  # model edge ids (D37)
    loaded = Signal(object)  # Subgraph (load and load_async)
    query_failed = Signal(str)  # an async query raised; the message is in the status line
    busy_changed = Signal(bool)
    edited = Signal(object)  # Node, after the source accepted an edit
    _delivered = Signal(object)  # worker -> GUI thread (queued: emitted from the worker)
    _changed = Signal(object, object)  # (generation, GraphChange) from a source's listener
    followed = Signal(object)  # GraphChange from a live source, after it is shown
    schema_ready = Signal(object)  # (source, Schema or the exception) from a worker (D35)
    texts_changed = Signal(list)  # model ids whose text is shown, after a viewer opens or closes
    properties_mode_changed = Signal(str)  # "docked" or "floating", after the person switches
    action_chosen = Signal(str, str)  # node id, action name: a button around a node (D30)

    layered_changed = Signal(bool)  # the layered layout places the nodes from now on, or no more
    needed = Signal()  # something is about to be shown in the graph: it must be on stage (D47)

    def __init__(
        self,
        source: GraphSource | None = None,
        types: TypeRegistry | None = None,
        limit: int = DEFAULT_LIMIT,
        parent: QtWidgets.QWidget | None = None,
        properties_side: str = "right",
        properties_mode: str = "docked",
        properties_shown: bool = True,
    ) -> None:
        """``properties_side``: "right" (default) or "left" of the scene, for the property panel
        when docked; the user can still move the splitter. ``properties_mode``: "docked" (a side
        panel) or "floating" (a card over the graph, D27); a button on each switches.
        ``properties_shown``: False keeps the panel away in both forms (D119)."""
        super().__init__(parent)
        # the selection the last load was for, and the nodes it brought (None: something else)
        self.fetched: tuple[Selection, frozenset[str]] | None = None
        self.limit = limit
        self.graph = Graph()
        self.sync = ViewSync(self.graph, types, animate_ms=GLIDE_MS)
        self.explorer: Explorer | None = None
        self.properties = PropertyPanel()
        self.properties.overlay_of = self.overlay_of
        view = self.sync.node_graph.viewer()
        # messages: a bubble at the view's bottom left, until clicked or the view changes (D27)
        self.status = MessageBubble(view, "no source", host=self)
        self.properties_mode = "docked"
        self.properties_shown = properties_shown
        self._held = False
        # buttons down the top right edge that show a host's panels (D28)
        self.panel_buttons = ButtonColumn(view, host=self)
        # choices along the bottom edge that a host offers (a journey's guesses; D29)
        self.choices = ButtonRow(view, host=self)
        # after each change the view moves to fit what is shown, clear of the button row
        self.sync.auto_fit = True
        self.sync.layered_changed = self.layered_changed.emit
        self.sync.fit_bottom = self.choices.reserved
        self.sync.fit_sides = self.card_sides  # and clear of a tall panel over a side
        # actions around the selected node, from a host's provider (D30)
        self.actions = ActionRing(view, host=self)
        self.actions.locate = self.node_rect
        self.actions.chosen.connect(self.action_chosen)
        self.action_provider: Callable[[str], list[tuple[str, str, str, bool]]] | None = None
        self.cards: list[FloatingCard] = []
        self.aside = False  # the graph is off stage
        self._view_was: tuple[float, QtCore.QPointF] | None = None  # when it left
        self.properties_card = self.add_card("Properties")
        self.properties_card.dock_requested.connect(lambda: self.set_properties_mode("docked"))
        self._pool = ThreadPoolExecutor(1, thread_name_prefix="graphkit-query")
        self._generation = 0  # bumped by set_source: older async results are dropped
        self._busy = False
        self._delivered.connect(self._deliver)
        self._changed.connect(self._follow, Qt.ConnectionType.QueuedConnection)
        self._unsubscribe = None
        self.show_new = True  # live sources: show nodes the source gains
        self.text: TextProvider = NoText()  # the open source's node text (set_source)
        self.text_max_lines = MAX_LINES  # a text viewer grows to this many lines, then scrolls
        self.text_inside = False  # where text is shown: beside its node (False) or inside it

        if properties_side not in ("left", "right"):
            raise ValueError(f"properties_side must be 'left' or 'right', not {properties_side!r}")
        scene = self.sync.node_graph.widget
        # the docked property panel: a header with a button to float it, then the table
        self.properties_box = box = QtWidgets.QWidget()
        head = QtWidgets.QHBoxLayout()
        head.setContentsMargins(4, 0, 0, 0)
        title = QtWidgets.QLabel("Properties")
        font = title.font()
        font.setBold(True)
        title.setFont(font)
        self.float_button = QtWidgets.QToolButton()
        wear_icon(self.float_button, "picture-in-picture-2")
        self.float_button.setAutoRaise(True)
        self.float_button.setToolTip("Float it over the graph")
        self.float_button.clicked.connect(lambda: self.set_properties_mode("floating"))
        head.addWidget(title, 1)
        head.addWidget(self.float_button)
        self._box_layout = QtWidgets.QVBoxLayout(box)
        self._box_layout.setContentsMargins(0, 0, 0, 0)
        self._box_layout.setSpacing(0)
        self._box_layout.addLayout(head)
        self._box_layout.addWidget(self.properties, 1)
        order = [box, scene] if properties_side == "left" else [scene, box]
        self.splitter = split = QtWidgets.QSplitter(Qt.Orientation.Horizontal)
        for w in order:
            split.addWidget(w)
        split.setStretchFactor(order.index(scene), 4)
        split.setStretchFactor(order.index(box), 1)
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(split, 1)
        self.ground = Ground(self, split)
        # what leaves with the graph and comes back with it; a host adds its own
        self.own = [self.status, self.choices, self.panel_buttons, self.properties_card]
        self.graph.subscribe(lambda _change: setattr(self, "_view_was", None))
        self.graph.subscribe(lambda _change: self.status.dismiss())  # the view changed
        self.set_properties_mode(properties_mode)

        self.properties.edit_requested.connect(self._edit_requested)
        self.properties.edit_rejected.connect(self.status.setText)
        self.sync.on_node_activated(self._activated)
        self.sync.on_selection_changed(self._selected)
        self.sync.on_edge_selection(self.edge_selection_changed.emit)
        self.sync.on_node_menu(self._text_menu)
        self.graph.subscribe(self._reread_texts)  # live sources: open viewers follow changes
        if source is not None:
            self.set_source(source)

    # ---- source ------------------------------------------------------------------------
    def set_source(self, source: GraphSource, text: TextProvider | None = None) -> None:
        """Show ``source`` from now on; what was shown is cleared. Node types come from it;
        ``text`` says which of its nodes have text to show (default: none)."""
        self._generation += 1
        self.text = text or NoText()
        self._set_busy(False)
        if self._unsubscribe is not None:
            self._unsubscribe()
            self._unsubscribe = None
        self.graph.clear()
        types = source.describe().types
        if types.node_types or types.edge_types:
            self.sync.types = types
        self.explorer = Explorer(source, self.graph, self.limit)
        desc = source.describe()
        self.properties.set_can_edit(desc.can_edit_node)
        if Capability.SUBSCRIBE in desc.capabilities:
            generation = self._generation
            try:
                self._unsubscribe = source.subscribe(
                    lambda change: self._changed.emit(generation, change)
                )
            except NotSupported:
                self._unsubscribe = None
        self.status.setText(f"source: {desc.name}")

    def _need_explorer(self) -> Explorer:
        if self.explorer is None:
            raise RuntimeError("no source: call set_source() first")
        return self.explorer

    # ---- actions -----------------------------------------------------------------------
    def load(self, seeds: Iterable[str] = (), **kwargs) -> Subgraph:
        """Show a query's result (see Explorer.load for the keyword arguments)."""
        self._need_stage()
        sub = self._need_explorer().load(seeds, **kwargs)
        self._after_load(sub, self._asked(kwargs))
        return sub

    def expand(self, node_id: str, **kwargs) -> Expansion:
        self._need_stage()
        exp = self._need_explorer().expand(node_id, **kwargs)
        self._after_expand(exp)
        return exp

    # ---- async: the source call on the worker, the merge here --------------------------
    @property
    def busy(self) -> bool:
        return self._busy

    def load_async(self, seeds: Iterable[str] = (), **kwargs) -> bool:
        """As ``load``, off the GUI thread; ``loaded`` fires when shown. False if busy."""
        self._need_stage()
        ex = self._need_explorer()
        replace = kwargs.get("replace", True)
        q, asked = ex.load_query(seeds, **kwargs), self._asked(kwargs)
        return self._submit(
            "loading",
            lambda: ex.source.query(q),
            lambda sub: self._after_load(ex.apply_load(sub, replace), asked),
        )

    def expand_async(self, node_id: str, **kwargs) -> bool:
        """As ``expand``, off the GUI thread; ``expanded`` fires when shown. False if busy."""
        self._need_stage()
        ex = self._need_explorer()
        q = ex.expand_query(node_id, **kwargs)
        if q is None:  # nothing more: no need for the worker
            self._after_expand(Expansion(node_id, (), False, 0, True))
            return True
        label = self.graph.node(node_id).label if node_id in self.graph else node_id
        return self._submit(
            f"expanding {label}",
            lambda: ex.source.query(q),
            lambda sub: self._after_expand(ex.apply_expand(q, sub)),
        )

    def apply(self, edit: GraphEdit):
        """Write an edit to the source, then show it (synchronous; raises if refused)."""
        node = self._need_explorer().apply(edit)
        self._after_edit(edit, node)
        return node

    def apply_async(self, edit: GraphEdit) -> bool:
        """As ``apply``, off the GUI thread; ``edited`` fires when shown. False if busy."""
        ex = self._need_explorer()
        return self._submit(
            f"writing {', '.join(edit.properties)}",
            lambda: ex.source.apply(edit),
            lambda _: self._after_edit(edit, ex.apply_edit(edit)),
            on_error=lambda: self.properties.show_node(self.properties.node),
        )

    def _submit(
        self, what: str, call: Callable, apply: Callable, on_error: Callable | None = None
    ) -> bool:
        if self._busy:
            self.status.setText(f"busy - {self.status.text()}")
            return False
        self._set_busy(True)
        self.status.setText(f"{what}...")
        generation = self._generation
        if self.explorer is not None and self.explorer.source.describe().gui_thread:
            try:
                result, error = call(), None
            except Exception as exc:  # noqa: BLE001 - reported in the GUI, not lost
                result, error = None, exc
            self._deliver((generation, apply, result, error, on_error))
            return True

        def work() -> None:
            try:
                result, error = call(), None
            except Exception as exc:  # noqa: BLE001 - reported in the GUI, not lost
                result, error = None, exc
            self._delivered.emit((generation, apply, result, error, on_error))

        self._pool.submit(work)
        return True

    def _deliver(self, payload) -> None:
        generation, apply, result, error, on_error = payload
        if generation != self._generation:
            return  # the source changed meanwhile
        self._set_busy(False)
        if error is not None:
            message = f"query failed: {type(error).__name__}: {error}"
            self.status.setText(message)
            if on_error is not None:
                on_error()
            self.query_failed.emit(message)
            return
        apply(result)

    def _set_busy(self, busy: bool) -> None:
        if busy != self._busy:
            self._busy = busy
            self.busy_changed.emit(busy)

    def _follow(self, generation: int, change) -> None:
        if generation != self._generation or self.explorer is None:
            return  # an event from a source that is no longer shown
        self.explorer.follow(change, self.show_new)
        node = self.properties.node
        if node is not None and node.id in self.graph and self.graph.node(node.id) != node:
            self.properties.show_node(self.graph.node(node.id))
        self.followed.emit(change)

    def _edit_requested(self, node_id: str, prop: str, value) -> None:
        if not self.apply_async(GraphEdit(node_id, {prop: value})):
            self.properties.show_node(self.properties.node)  # busy: show the value as it is

    def _after_edit(self, edit: GraphEdit, node) -> None:
        if node is None:
            return
        if self.properties.node is not None and self.properties.node.id == node.id:
            self.properties.show_node(node)
        self.status.setText(f"{node.label}: {', '.join(edit.properties)} written")
        self.edited.emit(node)

    @staticmethod
    def _asked(kwargs: Mapping[str, Any]) -> Selection | None:
        """The selection a load stands for: a named query's, replacing what was shown."""
        if kwargs.get("named") is None or not kwargs.get("replace", True):
            return None
        return Selection(kwargs["named"], dict(kwargs.get("params") or {}))

    def _after_load(self, sub: Subgraph, asked: Selection | None = None) -> None:
        self.fetched = (asked, frozenset(self.graph.nodes)) if asked is not None else None
        self.status.setText(describe_load(sub, len(self.graph)))
        self.loaded.emit(sub)

    def _after_expand(self, exp: Expansion) -> None:
        node_id = exp.node_id
        label = self.graph.node(node_id).label if node_id in self.graph else node_id
        self.status.setText(describe_expansion(exp, label))
        self.expanded.emit(exp)

    def hide(self, node_ids: Iterable[str]) -> None:
        self._need_stage()
        self._need_explorer().hide(node_ids)
        self.status.setText(shown_text(len(self.graph)))

    def hide_selected(self) -> None:
        self.hide(self.selected_ids())

    def select(self, node_ids: Iterable[str], replace: bool = True) -> None:
        if self.aside:
            self.needed.emit()
        self.sync.select(node_ids, replace)

    def selected_ids(self) -> list[str]:
        return self.sync.selected_ids()

    def layout_graph(self) -> None:
        self._need_stage()
        self.sync.layout()

    # ---- off stage and back (D47) -------------------------------------------------------
    def _need_stage(self) -> None:
        if self.aside:
            self.needed.emit()
        self._view_was = None  # what comes now decides what is in view

    def set_aside(self, on: bool) -> None:
        """Off stage: the graph and everything in ``own`` leave the view, a plain ground stands in
        their place. Nothing is cleared, and it comes back as it was: places, zoom, selection."""
        if on == self.aside:
            return
        self.aside = on
        view = self.sync.node_graph.viewer()
        if on:
            middle = view.mapToScene(view.viewport().rect()).boundingRect().center()
            self._view_was = view.transform().m11(), middle
            view.clearFocus()
            self.ground.setGeometry(self.splitter.geometry())
        for part in (*self.own, self.actions):
            part.set_aside(on)
        self._fit_card()
        self.ground.setVisible(on)
        if on:
            self.ground.raise_()
            for card in self.cards:
                card.raise_()
            return
        self.layout().activate()
        self._view_again()
        QtCore.QTimer.singleShot(0, self, self._view_again)  # its size may settle only now

    def _view_again(self) -> None:
        if self._view_was is None or self.aside:
            return
        scale, middle = self._view_was
        view = self.sync.node_graph.viewer()
        port = view.viewport().rect().adjusted(2, 2, -2, -2)  # fitInView leaves that free
        wide, high = port.width() / scale, port.height() / scale
        x, y = middle.x() - wide / 2, middle.y() - high / 2
        for _ in range(2):  # the second time by what whole pixels made of the first
            view.set_scene_rect([x, y, wide, high])
            got = view.mapToScene(view.viewport().rect()).boundingRect().center()
            x, y = x + middle.x() - got.x(), y + middle.y() - got.y()

    def off_stage(self, widget: QtWidgets.QWidget) -> bool:
        """Whether ``widget`` is the graph, or something that left with it."""
        mine = [self.splitter, *self.own]
        return self.aside and any(w is widget or w.isAncestorOf(widget) for w in mine)

    # ---- perspectives (D25) ------------------------------------------------------------
    def set_perspective(
        self, perspective: Perspective | None, fetch: bool = True, **params
    ) -> Looks:
        """Show what ``perspective`` selects (its named query, its lenses' members or the nodes
        it keeps, if it has a selection; synchronous; not with ``fetch=False``) and draw it;
        None goes back to the types' styles. ``params`` fill its placeholders."""
        self._need_stage()
        bound = perspective.bind(**params) if perspective is not None else None
        self.status.dismiss()  # the view changes
        sel = bound.selection if bound is not None else None
        if fetch and sel is not None and sel.query is not None:
            self.load((), named=sel.query, params=dict(sel.args))
        elif fetch and sel is not None and sel.lenses:
            self.load(self.lens_selection(sel.lenses, sel.combine), depth=0)
            self.fetched = (sel, frozenset(self.graph.nodes))
        elif fetch and sel is not None and sel.nodes:
            self._load_kept(bound.name, sel)
        return self.sync.set_perspective(bound)

    def _load_kept(self, name: str, sel: Selection) -> None:
        """Show the nodes a perspective keeps (D77). Some may be gone from the source: said;
        none there: an error, and what is shown stays."""
        nodes = self.explorer.known(sel.nodes) if self.explorer is not None else []
        if not nodes:
            kept = f" (they were kept from {sel.source})" if sel.source else ""
            raise PerspectiveError(f"{name}: none of its {len(sel.nodes)} nodes are here{kept}")
        self.load(nodes, depth=0, limit=len(nodes))
        if gone := len(sel.nodes) - len(nodes):
            self.status.setText(f"{name}: {gone} of its {len(sel.nodes)} nodes are not here now")

    def shows_fetched(self, selection: Selection | None, shown: Iterable[str]) -> bool:
        """Whether ``shown`` is just what ``selection`` (a query or lenses) brought."""
        return self.fetched == (selection, frozenset(shown))

    def lens_selection(self, names: Iterable[str], how: str = "all") -> list[str]:
        """The members of saved lenses, combined (D26), as the host finds them; none without
        a way to find them (``set_lens_members``)."""
        find = self.sync.lens_members
        names = tuple(names)
        found = find(names) if find is not None else {}
        return combine([found.get(n, ()) for n in names], how)

    # ---- the property panel: docked or floating (D27) ------------------------------------
    def set_properties_mode(self, mode: str) -> None:
        """ "docked": the property panel in its side panel; "floating": a card over the graph,
        shown while a node is selected."""
        if mode not in ("docked", "floating"):
            raise ValueError(f"properties mode: docked or floating, not {mode!r}")
        if mode == "floating":
            self.properties_card.set_content(self.properties)
            self.properties_box.hide()
        else:
            self._box_layout.addWidget(self.properties, 1)
            self.properties_card.hide()
        changed = mode != self.properties_mode
        self.properties_mode = mode
        self._fit_card()
        if changed:
            self.properties_mode_changed.emit(mode)

    def set_properties_shown(self, on: bool) -> None:
        """Whether the selected node's properties are shown at all (D119): off, neither the side
        panel nor the card comes, whatever is selected; the panel still knows the node."""
        self.properties_shown = on
        self._fit_card()

    def hold_properties(self, on: bool) -> None:
        """Keep the property panel away while something else needs its room (code, a change);
        afterwards it is as the selection and the mode say."""
        self._held = on
        self._fit_card()

    def add_card(self, title: str, **options) -> FloatingCard:
        """A card over the view (``FloatingCard`` options: anchor, size, dock_icon, dock_tip,
        closable), kept clear of the panel buttons and of the message bubble's corner."""
        card = FloatingCard(title, self.sync.node_graph.viewer(), host=self, **options)
        self.cards.append(card)
        self._card_insets()
        return card

    def add_panel_button(self, name: str, icon, tip: str) -> QtWidgets.QToolButton:
        """A button in the column at the view's top right (checkable; the host wires it)."""
        button = self.panel_buttons.add(name, icon, tip)
        self._card_insets()
        return button

    def set_panel_bar(self, bar: QtWidgets.QWidget) -> None:
        """An MWidget bar (``MWidgets.bar``, a column) holds the panel buttons from now on;
        offer each button to it as a part, ``<bar id>/<name>``."""
        self.panel_buttons.adopt(bar)
        bar.rebuilt.connect(self._card_insets)
        self._card_insets()

    def seat_status(self, bar: QtWidgets.QStatusBar) -> QtWidgets.QWidget:
        """The view's messages and the host's status bar's in one widget from now on, for the host
        to put in that bar, not in a bubble over the graph (D73). How many nodes are shown is not
        said there: ``status.text()`` keeps it."""
        self.status.sit_in(bar, lambda text: text == shown_text(len(self.graph)))
        self.own.remove(self.status)  # the window's now: there on every stage
        self._card_insets()
        return self.status

    def set_choices(self, choices: Iterable[tuple[str, str, str]]) -> None:
        """Buttons along the bottom edge: (name, text, tool tip) each; none removes them.
        ``choices.chosen`` says which was pressed; ``choices.check`` marks the current one."""
        self.choices.set_choices(list(choices))
        self._card_insets()
        self.status._place()
        for card in self.cards:
            if card.isVisible():
                card.place()

    def set_action_provider(
        self, provider: Callable[[str], Iterable[tuple[str, str, str, bool]]] | None
    ) -> None:
        """``provider(node_id)`` gives the actions offered around a selected node: (name,
        text, tool tip, available) each; ``action_chosen`` says which was pressed. None: no
        actions."""
        self.action_provider = provider
        self._offer_actions(self.selected_ids())

    def _offer_actions(self, ids: list[str]) -> None:
        if self.action_provider is None or len(ids) != 1 or ids[0] not in self.graph:
            self.actions.clear()
            return
        self.actions.show_for(ids[0], list(self.action_provider(ids[0])))

    def node_rect(self, node_id: str) -> QtCore.QRect | None:
        """Where a shown node is drawn, in the viewport's coordinates (None: not shown)."""
        scene = self.sync._scene.get(node_id)
        if scene is None:
            return None
        item = scene.view
        view = self.sync.node_graph.viewer()
        return view.mapFromScene(item.sceneBoundingRect()).boundingRect()

    def nodes_rect(self) -> QtCore.QRect | None:
        """What holds all the shown nodes, in the viewport's coordinates and maybe beyond it."""
        whole = QtCore.QRectF()
        for node_id in self.graph.nodes:
            if (scene := self.sync._scene.get(node_id)) is not None:
                whole = whole.united(scene.view.sceneBoundingRect())
        if whole.isEmpty():
            return None
        return self.sync.node_graph.viewer().mapFromScene(whole).boundingRect()

    def card_sides(self) -> tuple[int, int]:
        """The width that tall cards cover at the view's left and right edge, so that what is
        fitted stays beside them; nothing when they would leave it under a quarter of the view."""
        port = _port(self.properties_card, self.sync.node_graph.viewer())
        left = right = 0
        for card in self.cards:
            box = card.geometry().intersected(port)
            if not card.isVisible() or box.height() < port.height() / 2:
                continue
            if box.left() - port.left() <= port.right() - box.right():
                left = max(left, box.right() + 1 - port.left())
            else:
                right = max(right, port.right() + 1 - box.left())
        return (left, right) if left + right <= port.width() * 3 / 4 else (0, 0)

    def _card_insets(self) -> None:
        column = self.panel_buttons
        right = column.sizeHint().width() + MARGIN if column.buttons else 0
        row = self.choices.reserved()
        # none is needed where the messages are in the host's status bar
        bottom = 0 if self.status.seated else self.status.sizeHint().height() + MARGIN
        self.status.bottom_inset = row
        for card in self.cards:
            card.right_inset = right
            card.bottom_inset = row + (bottom if card.anchor == "bottom-left" else 0)

    def _fit_card(self) -> None:
        card = self.properties_card
        away = self._held or not self.properties_shown
        self.properties_box.setVisible(
            self.properties_mode == "docked" and not (away or self.aside)
        )
        if self.properties_mode != "floating":
            return
        if self.properties.node is None or away:
            card.hide()
            return
        table = self.properties
        rows = table.verticalHeader().length() + table.horizontalHeader().height()
        chrome = card.title_bar.sizeHint().height() + 2 * table.frameWidth() + 24
        card.place(rows + chrome)
        card.show()
        card.raise_()

    # ---- lenses (D26) ------------------------------------------------------------------
    def set_overlay(self, values: Mapping[str, Mapping[str, Any]] | None) -> None:
        """Show overlay values on nodes (node id -> values; None clears): rules, cards and the
        property panel see them, the source and the model graph never do."""
        self.sync.set_overlay(values)
        self.properties.show_node(self.properties.node)

    def overlay_of(self, node_id: str) -> dict[str, Any]:
        return self.sync.overlay_of(node_id)

    def set_highlight(self, node_ids: Iterable[str]) -> None:
        self.sync.set_highlight(node_ids)

    def set_lens_members(self, find: Callable[[tuple[str, ...]], Mapping[str, Any]] | None) -> None:
        """How the members of named lenses are found (lens names -> member ids), for
        perspective rules that match ``lens = "..."``."""
        self.sync.lens_members = find
        self.sync.refresh_lenses()

    def refresh_lenses(self) -> None:
        self.sync.refresh_lenses()

    def on_node_menu(self, fill: Callable[[QtWidgets.QMenu, str], None]) -> Callable[[], None]:
        """Add to a node's right-click menu: ``fill(menu, node id)``; returns a remover."""
        return self.sync.on_node_menu(fill)

    def frame(self, node_ids: Iterable[str] = ()) -> None:
        """Fit these nodes in the view (none given: everything shown, as ``fit_all``)."""
        self._need_stage()
        if any(i in self.graph for i in node_ids):
            self.sync.frame(node_ids)
        else:
            self.fit_all()

    def fit_all(self) -> bool:
        """Zoom and pan so that everything shown fills the view, a small margin from its
        edges and clear of the button row along the bottom; False when nothing is shown."""
        self._need_stage()
        return self.sync.fit_all()

    def follow(
        self,
        cursor: str,
        phantoms: Iterable[str] = (),
        rich: Iterable[str] = (),
        *,
        whole: bool = False,
        ms: int | None = None,
    ):
        """Glide to the frame the core's framing chooses for the cursor (D62); see
        ``ViewSync.follow``. The frame, or None when the cursor is not shown."""
        self._need_stage()
        return self.sync.follow(cursor, phantoms, rich, whole=whole, ms=ms)

    def packed(
        self,
        root: str | None,
        children: Mapping[str, Sequence[str]] | None = None,
        *,
        rich: Iterable[str] = (),
        cursor: str | None = None,
    ) -> None:
        """Lay the shown nodes out as a packed tree (D62): ``children`` lists each node's
        children in order from ``root``; leads to the ``rich`` cards go first. ``None``: back to
        the layered layout. Used while no perspective is in use."""
        self.sync.placer = (
            None if root is None else packed_placer(root, children or {}, rich=rich, cursor=cursor)
        )
        self.sync.layout(glide=True)

    # ---- arranged by a host (D70): places, own lines, and this view drawn on a plane -------
    def centres(self) -> dict[str, tuple[float, float]]:
        """Each shown node's centre, in scene units (y down): where a person left it."""
        return self.sync.centres()

    def node_sizes(self) -> dict[str, tuple[float, float]]:
        """Each shown node's drawn width and height, in scene units."""
        return self.sync.node_sizes()

    def place_centres(self, centres: Mapping[str, tuple[float, float]] | None) -> None:
        """Every node at its given centre from now on, while no perspective is in use (an
        arrangement's places); None: back to the layered layout."""
        self.sync.place_centres(centres)

    def fade_edges(self, keep: Iterable[str] | None) -> None:
        """The edges outside ``keep`` fade (a node's own lines stay); None: all plain."""
        self.sync.fade_edges(keep)

    def picture(self, rect: QtCore.QRectF, scale: float = 2.0):
        """The scene inside ``rect`` as a picture (a ``QImage``), for a plane in space."""
        return self.sync.picture(rect, scale)

    def node_at(self, at: QtCore.QPointF) -> str | None:
        """The node under a scene point, if any."""
        return self.sync.node_at(at)

    def send_mouse(self, kind: str, at: QtCore.QPointF, event) -> None:
        """Deliver a mouse event (``press``, ``move``, ``release``) at a scene point, as if it
        came from this view's own screen: the view works the same on a plane."""
        self.sync.send_mouse(kind, at, event)

    def send_key(self, event) -> None:
        """Deliver a key event to the view's scene (typing into a node on a plane)."""
        self.sync.send_key(event)

    def activate(self) -> None:
        """The view's scene takes key focus, as if its window were active."""
        self.sync.activate()

    def on_scene_changed(self, callback: Callable[[], None]) -> Callable[[], None]:
        """``callback()`` whenever anything drawn changes (a plane's picture is then stale)."""
        return self.sync.on_scene_changed(callback)

    def set_camera(self, camera: Camera) -> bool:
        """Turn the view to ``camera`` (arranged perspectives only; False otherwise)."""
        self._need_stage()
        return self.sync.set_camera(camera)

    def viewpoint(self, name: str) -> bool:
        """Turn to a named viewpoint: face-xy, face-zy, face-xz or oblique."""
        if name not in VIEWPOINTS:
            raise ValueError(f"viewpoint is one of {', '.join(VIEWPOINTS)}, not {name!r}")
        current = self.sync.camera or Camera()
        yaw, pitch = VIEWPOINTS[name]
        return self.set_camera(current.pivot(yaw - current.yaw, pitch - current.pitch))

    def pivot(self, yaw: float = 0.0, pitch: float = 0.0) -> bool:
        """Orbit the camera's target by ``yaw`` and ``pitch`` degrees."""
        return self.set_camera((self.sync.camera or Camera()).pivot(yaw, pitch))

    # ---- text viewers ------------------------------------------------------------------
    def text_state(self, node_id: str) -> TextState:
        """Whether a shown node has text (and if it should but cannot be read, why not)."""
        return self.text.state(self.graph.node(node_id))

    def node_text(self, node_id: str) -> NodeText:
        return self.text.text(self.graph.node(node_id))

    def show_text(self, node_ids: Iterable[str], inside: bool | None = None) -> dict[str, str]:
        """Show the text of each node that has some, in a viewer beside it or (``inside``)
        in the node itself (None: ``text_inside``); returns why not for the rest."""
        self._need_stage()
        if inside is None:
            inside = self.text_inside
        refused = {}
        for node_id in node_ids:
            if node_id not in self.graph:
                refused[node_id] = "not shown"
                continue
            state = self.text_state(node_id)
            if not state.available:
                refused[node_id] = state.reason or "this node has no text"
                continue
            t = self.node_text(node_id)
            title = f"{self.sync.shown_name(node_id)} - text"
            self.sync.show_text(node_id, t.markdown, title, self.text_max_lines, inside)
        self.texts_changed.emit(self.sync.texts_shown())
        return refused

    def hide_text(self, node_ids: Iterable[str] = ()) -> None:
        """Close these nodes' text viewers (none given: all)."""
        self.sync.hide_text(node_ids)
        self.texts_changed.emit(self.sync.texts_shown())

    def texts_shown(self) -> list[str]:
        return self.sync.texts_shown()

    # ---- a picture of the view -------------------------------------------------------
    def screenshot(self, max_side: int = 1280) -> bytes:
        """The graph view as the user sees it, as PNG bytes, scaled so its longer side is at
        most ``max_side`` pixels (for a model that looks at the view)."""
        return png_bytes(self.sync.node_graph.viewer().viewport().grab().toImage(), max_side)

    def _reread_texts(self, change) -> None:
        shown = set(self.sync.texts_shown())
        changed = [n.id for n in change.updated_nodes if n.id in shown]
        for node_id in changed:
            if self.text_state(node_id).available:
                t = self.node_text(node_id)
                title = f"{self.sync.shown_name(node_id)} - text"
                self.sync.show_text(node_id, t.markdown, title, self.text_max_lines)

    def _text_menu(self, menu: QtWidgets.QMenu, node_id: str) -> None:
        if node_id in self.sync.texts_shown():
            act = menu.addAction("Hide text")
            act.triggered.connect(lambda _=False: self.hide_text([node_id]))
            inside = self.sync.text_inside(node_id)
            move = menu.addAction(
                "Show text beside the node" if inside else "Show text inside the node"
            )
            move.triggered.connect(lambda _=False: self.show_text([node_id], not inside))
            return
        state = self.text_state(node_id)
        if not state.offered:
            return  # most nodes: no text, no option
        for label, inside in (
            ("Show text", self.text_inside),
            (
                "Show text " + ("beside the node" if self.text_inside else "inside the node"),
                not self.text_inside,
            ),
        ):
            act = menu.addAction(label)
            act.setEnabled(state.available)
            if state.reason:
                act.setToolTip(state.reason)
            act.triggered.connect(lambda _=False, i=inside: self.show_text([node_id], i))

    # ---- wiring ------------------------------------------------------------------------
    def _activated(self, node_id: str) -> None:
        if self.explorer is not None:
            self.expand_async(node_id)

    def _selected(self, ids: list[str]) -> None:
        first = next((i for i in ids if i in self.graph), None)
        self.properties.show_node(self.graph.node(first) if first else None)
        self._fit_card()
        self._offer_actions(ids)
        self.selection_changed.emit(ids)
