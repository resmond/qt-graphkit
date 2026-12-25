"""A backstage window: the main view's own state as a graph, tuned live (decisions D32, D33).

    window = BackstageWindow(gk)     # gk: the Graphkit of the main view
    window.show()                   # a top-level window: move it to another screen

It shows graphkit-core's backstage graph of ``gk`` (the presentation chain from the query to
the change steps, the perspective's rules, and a Why for the node selected in the main view)
in its own ``GraphWidget``, as cards. Selecting a card opens its controls **inside the card**
and moves the view to it: a spin box and a slider for a number, buttons for a choice, a check
box, a colour wheel over the palette (named colours and roles), a line of text. A rule's card
lists the channels it sets, each with × to take it away, and offers the others under *Add*.
Around the selected card stand **guideposts**: the ways on (the stage before and after, the
rules, what a Why names) and quick settings where a few choices say most (a rule's emphasis,
the face of a pose, the pace of the change steps).

With a walk in use (D35) its focus and steps take the query's place, one card each: a step's
card says its fan-out class and how many nodes its ring holds, and the guideposts of the last
card offer the steps the source's schema says lead on, busiest first. The main view shows the
walk's results in the plain view (its results role) as each change lands.

The **trace strip** along the bottom (D35, slice 3) shows how the node selected in the main
view came to be shown: back along the walk to its focus, one card a ring, each edge naming
the step, then its look. The backstage cards it passed through are emphasised. The links run
both ways: a walk card chosen lights its ring in the main view, a stop chosen in the strip
lights its node, and a stop's guideposts walk from there, step on from the last ring, exclude
it, or go to the card that brought it in.

With no walk, the query card's guideposts offer the **walk templates** that fit the source's
schema (``gk.walk_templates``, D35 slice 4), and *Save walk as template…* keeps the walk in
use as one. A model in the chat edits the same walk through the same ``gk.tune``; each edit
lands in the one trail marked with who made it, and the count line says when the last was
the model's.

A change goes through ``gk.tune``: checked by the core, applied to the main view at once, and
recorded in ``gk.trail``; a refused value says why inside the card. ``Save tuning set…`` keeps
what was tuned (``gk.save_tunings``). Escape, or a click on the empty canvas, closes the card
and shows the whole chain again.

The window follows the main view (each trail step, each selection) and never shows its own
state, so it does not feed back on itself.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any, Protocol

from graphkit_core.backstage import (
    TRACE_TYPES,
    TYPES,
    Backstage,
    EdgeWhy,
    Field,
    Guidepost,
    Trace,
    Tuning,
    TuningError,
    TuningStore,
    Why,
    backstage_graph,
    backstage_layout,
    fields,
    guideposts,
    parse_input,
    trace_graph,
    trace_parts,
    trace_posts,
)
from graphkit_core.model import Graph
from graphkit_core.mwidget import design as D
from graphkit_core.perspective import Detail, Trail
from graphkit_core.perspective.palette import palette

from qt_graphkit._qt import QtCore, QtGui, QtWidgets
from qt_graphkit.widgets.color_wheel import ColorWheel
from qt_graphkit.widgets.graph_widget import GraphWidget


class Tunable(Protocol):
    """What a backstage window needs of the main view: ``qt_graphkit.Graphkit`` (the window is
    a widget, so it does not import the scripting layer above it)."""

    trail: Trail
    tunings: list[Tuning]
    tuning_sets: TuningStore | None
    walk: dict[str, Any] | None
    open_card: str | None  # the window says which card it has open (a model can ask, D35)

    @property
    def graph(self) -> Graph: ...
    @property
    def selected(self) -> list[str]: ...
    @property
    def backstage(self) -> Backstage: ...
    @property
    def ring_counts(self) -> list[int]: ...
    @property
    def selected_edges(self) -> list[str]: ...
    @property
    def rings(self) -> dict[str, int]: ...
    @property
    def highlighted(self) -> frozenset[str]: ...
    def highlight(self, *node_ids: str) -> None: ...
    def trace(self, node_id: str) -> Trace | None: ...
    def why(self, node_id: str) -> Why | None: ...
    def edge_why(self, edge_ids: list[str]) -> EdgeWhy | None: ...
    def tune(self, path: str, value: Any) -> Tuning: ...
    def save_tunings(self, name: str, description: str = "", overwrite: bool = False) -> Path: ...
    def save_walk_template(
        self, name: str, description: str = "", overwrite: bool = False
    ) -> Path: ...
    def on_selection(self, callback: Callable[[list[str]], None]) -> Callable[[], None]: ...
    def on_backstage(self, callback: Callable[[], None]) -> Callable[[], None]: ...
    def on_edge_selection(self, callback: Callable[[list[str]], None]) -> Callable[[], None]: ...


REMOVABLE = ("rules[", "walk.focus.where.")  # fields with × to take them away
APPLY_AFTER_MS = 250  # a control held still this long applies its value
STEPS_MS = (250, 400, 250)  # the window's own change steps: quick, it is a tool
LOOK_MS = 350  # the view's move to the card being edited
STRIP_HEIGHT = 190  # the trace strip's first height (px); the splitter moves it
STRIP_GAP = 130.0  # between the trace's cards: room for the step on each edge
SLIDER_STEPS = 1000
SLIDER_WIDTH = 200  # a measure's slider: room to move, and the card is sized to hold it
EDITOR_WIDTH = 360  # the controls inside a card, at least
SCHEME = "dark"  # the window's own scheme (design's roles, D69)


def editor_style(scheme: str = SCHEME) -> str:
    """A card's editor: its labels, buttons and fields in design's roles."""
    c = D.COLOURS[D.scheme_of(scheme)]
    thin, s0, rs, rt = D.BORDER["thin"], D.space(0), D.radius("small"), D.radius("tiny")
    return f"""
QWidget#backstage-editor {{ background: transparent; color: {c["text"]}; }}
QLabel {{ color: {c["text"]}; background: transparent; }}
QLabel#error {{ color: {c["error"]}; }}
QLabel#add {{ color: {c["text-dim"]}; }}
QToolButton {{ color: {c["text"]}; background: {c["surface-raised"]};
  border: {thin}px solid {c["border-strong"]}; border-radius: {rs}px; padding: {thin}px {s0}px; }}
QToolButton:checked {{ background: {c["accent-soft"]}; color: {c["accent-text"]};
  border-color: {c["accent"]}; }}
QToolButton#remove {{ background: transparent; border: none; color: {c["text-dim"]}; }}
QToolButton#add-channel {{ background: transparent; border: {thin}px dashed {c["faded"]};
  color: {c["text"]}; }}
QSpinBox, QDoubleSpinBox, QLineEdit {{ background: {c["input"]}; color: {c["text"]};
  border: {thin}px solid {c["border-strong"]}; border-radius: {rt}px; }}
QCheckBox {{ color: {c["text"]}; background: transparent; }}
"""


EDITOR_STYLE = editor_style()


def sync_graph(target: Graph, new: Graph) -> None:
    """Make ``target`` hold what ``new`` holds, as one change: nodes in both stay (renamed and
    restyled in place, so a card being edited keeps its controls), the others leave or come."""
    with target.batch():
        for eid, e in list(target.edges.items()):
            if new.edges.get(eid) != e:
                target.remove_edge(eid)
        for nid, n in list(target.nodes.items()):
            m = new.nodes.get(nid)
            if m is None or m.type != n.type:
                target.remove_node(nid)
        for nid, n in new.nodes.items():
            if target.nodes.get(nid) != n:
                target.add_node(n)
        for eid, e in new.edges.items():
            if eid not in target.edges:
                target.add_edge(e)


def _quiet(widget: QtWidgets.QWidget, setter: Callable[[Any], None], value: Any) -> None:
    widget.blockSignals(True)
    try:
        setter(value)
    finally:
        widget.blockSignals(False)


class FieldEditor(QtWidgets.QWidget):
    """One field as a control; ``changed(path, value)`` once the user settles on a value
    (None: take a rule's channel away)."""

    changed = QtCore.Signal(str, object)
    failed = QtCore.Signal(str)

    def __init__(self, f: Field, parent: QtWidgets.QWidget | None = None) -> None:
        super().__init__(parent)
        self.field = f
        self._timer = QtCore.QTimer(self, singleShot=True, interval=APPLY_AFTER_MS)
        self._timer.timeout.connect(self._emit)
        self._pending: Any = None
        row = QtWidgets.QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(D.space(0))
        self.set_value: Callable[[Any], None]
        if f.kind in ("number", "whole"):
            self._number(row, f)
        elif f.kind == "choice":
            self._choice(row, f)
        elif f.kind == "bool":
            box = QtWidgets.QCheckBox()
            box.setChecked(bool(f.value))
            box.toggled.connect(lambda v: self._now(bool(v)))
            row.addWidget(box)
            row.addStretch(1)
            self.set_value = lambda v: _quiet(box, box.setChecked, bool(v))
        elif f.kind == "color":
            self._color(row, f)
        else:
            self._text(row, f)
        if f.set and f.path.startswith(REMOVABLE):  # a rule's channel, a focus's condition
            remove = QtWidgets.QToolButton()
            remove.setObjectName("remove")
            remove.setText("×")
            remove.setToolTip(f"take {f.label} away")
            remove.clicked.connect(lambda: self._now(None))
            row.addWidget(remove)
            self.remove = remove
        if f.help:
            self.setToolTip(f.help)

    # ---- kinds ---------------------------------------------------------------------------
    def _number(self, row: QtWidgets.QHBoxLayout, f: Field) -> None:
        whole = f.kind == "whole"
        spin = QtWidgets.QSpinBox() if whole else QtWidgets.QDoubleSpinBox()
        lo, hi = f.lo if f.lo is not None else -1e9, f.hi if f.hi is not None else 1e9
        if whole:
            spin.setRange(int(lo), int(min(hi, 2**31 - 1)))
        else:
            spin.setDecimals(2 if f.step < 0.1 else 1 if f.step < 1 else 0)
            spin.setRange(lo, hi)
        spin.setSingleStep(f.step)
        spin.setKeyboardTracking(False)
        spin.setButtonSymbols(QtWidgets.QAbstractSpinBox.ButtonSymbols.UpDownArrows)
        if not f.slider:  # a count, a limit, a weight: typed, or stepped with the arrows
            spin.setValue(int(f.value) if whole and f.value is not None else f.value or lo)
            spin.valueChanged.connect(self._later)
            row.addWidget(spin)
            row.addStretch(1)
            self.spin, self.slider = spin, None
            self.set_value = lambda v: _quiet(spin, spin.setValue, int(v) if whole else float(v))
            return
        slider = QtWidgets.QSlider(QtCore.Qt.Orientation.Horizontal)
        slider.setFixedWidth(SLIDER_WIDTH)  # room to move, and inside the card
        slider.setRange(0, SLIDER_STEPS)
        span = hi - lo

        def to_slider(v: float) -> int:
            return round((v - lo) / span * SLIDER_STEPS) if span else 0

        def from_slider(k: int) -> float:
            v = lo + k / SLIDER_STEPS * span
            return round(v) if whole else round(v / f.step) * f.step

        def show(v: Any) -> None:
            v = v if v is not None else lo
            _quiet(spin, spin.setValue, int(v) if whole else float(v))
            _quiet(slider, slider.setValue, to_slider(float(v)))

        show(f.value)
        spin.valueChanged.connect(
            lambda v: (_quiet(slider, slider.setValue, to_slider(v)), self._later(v))
        )
        slider.valueChanged.connect(
            lambda k: (_quiet(spin, spin.setValue, from_slider(k)), self._later(from_slider(k)))
        )
        row.addWidget(spin)
        row.addWidget(slider)
        row.addStretch(1)
        self.spin, self.slider = spin, slider
        self.set_value = show

    def _choice(self, row: QtWidgets.QHBoxLayout, f: Field) -> None:
        group = QtWidgets.QButtonGroup(self)
        buttons = {}
        for c in f.choices:
            b = QtWidgets.QToolButton()
            b.setText(c)
            b.setCheckable(True)
            b.setChecked(c == f.value)
            group.addButton(b)
            buttons[c] = b
            b.clicked.connect(lambda _=False, c=c: self._now(c))
            row.addWidget(b)
        row.addStretch(1)
        self.buttons = buttons

        def show(v: Any) -> None:
            for c, b in buttons.items():
                _quiet(b, b.setChecked, c == v)

        self.set_value = show

    def _color(self, row: QtWidgets.QHBoxLayout, f: Field) -> None:
        swatch = QtWidgets.QToolButton()
        swatch.setFixedSize(34, 20)
        name = QtWidgets.QLabel()

        def show(v: Any) -> None:
            self.field_value = v
            hexa = palette().hex_of(v) if isinstance(v, str) else None
            swatch.setStyleSheet(
                f"QToolButton {{ background: {hexa}; border: {D.BORDER['thin']}px solid"
                f" {D.colour(SCHEME, 'on-mark')}; border-radius: {D.radius('small')}px; }}"
                if hexa
                else ""
            )
            name.setText(str(v or "—"))

        def pick() -> None:
            self.wheel = ColorWheel(palette(), self.field_value)
            self.wheel.chosen.connect(lambda value: (show(value), self._now(value)))
            self.wheel.pop_at(QtGui.QCursor.pos())

        swatch.clicked.connect(pick)
        swatch.setToolTip("pick from the palette: a named colour, or a role")
        row.addWidget(swatch)
        row.addWidget(name, 1)
        show(f.value)
        self.swatch, self.name, self.pick = swatch, name, pick
        self.set_value = show

    def _text(self, row: QtWidgets.QHBoxLayout, f: Field) -> None:
        line = QtWidgets.QLineEdit()

        def show(v: Any) -> None:
            text = ", ".join(map(str, v)) if isinstance(v, list | tuple) else str(v or "")
            _quiet(line, line.setText, text)

        def done() -> None:
            try:
                self._now(parse_input(self.field, line.text()))
            except TuningError as exc:
                self.failed.emit(str(exc))

        line.returnPressed.connect(done)
        row.addWidget(line, 1)
        show(f.value)
        self.line = line
        self.set_value = show

    # ---- emitting --------------------------------------------------------------------------
    def _later(self, value: Any) -> None:
        self._pending = value
        self._timer.start()

    def _now(self, value: Any) -> None:
        self._timer.stop()
        self._pending = value
        self._emit()

    def _emit(self) -> None:
        self.changed.emit(self.field.path, self._pending)


class NodeEditor(QtWidgets.QWidget):
    """The controls of one part of the backstage graph, drawn inside its card: a row per value
    it has, the rule channels it could add as ``+`` buttons, and why a value was refused."""

    changed = QtCore.Signal(str, object)

    def __init__(self, parent: QtWidgets.QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("backstage-editor")
        self.setAttribute(QtCore.Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setStyleSheet(EDITOR_STYLE)
        self.setMinimumWidth(EDITOR_WIDTH)
        self.form = QtWidgets.QFormLayout()
        self.form.setContentsMargins(0, D.space(0), 0, 0)
        self.form.setVerticalSpacing(D.space(0))
        self.add_label = QtWidgets.QLabel("Add:")
        self.add_label.setObjectName("add")
        self.add_box = QtWidgets.QWidget()
        self.add_row = QtWidgets.QGridLayout(self.add_box)
        self.add_row.setContentsMargins(0, 0, 0, 0)
        self.add_row.setSpacing(D.space(0))
        self.error = QtWidgets.QLabel()
        self.error.setObjectName("error")
        self.error.setWordWrap(True)
        self.error.hide()
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(D.space(0))
        lay.addLayout(self.form)
        lay.addWidget(self.add_label)
        lay.addWidget(self.add_box)
        lay.addWidget(self.error)
        self.editors: dict[str, FieldEditor] = {}
        self.adders: dict[str, QtWidgets.QToolButton] = {}
        self.part: str | None = None

    def show_fields(self, part: str, items: list[Field]) -> bool:
        """Show ``items``; True when the controls were rebuilt (the card changes size). The
        same fields again only take their new values, so a control being dragged stays."""
        on = [f for f in items if f.set]
        off = [f for f in items if not f.set]
        if (
            part == self.part
            and [f.path for f in on] == list(self.editors)
            and [f.path for f in off] == list(self.adders)
        ):
            for f in on:
                self.editors[f.path].field = f
                self.editors[f.path].set_value(f.value)
            return False
        self.part = part
        while self.form.rowCount():
            self.form.removeRow(0)
        while self.add_row.count():
            w = self.add_row.takeAt(0).widget()
            if w is not None:
                w.deleteLater()
        self.editors, self.adders = {}, {}
        for f in on:
            ed = FieldEditor(f, self)
            ed.changed.connect(self.changed)
            ed.failed.connect(self.show_error)
            label = QtWidgets.QLabel(f.label)
            if f.help:
                label.setToolTip(f.help)
            self.form.addRow(label, ed)
            self.editors[f.path] = ed
        for i, f in enumerate(off):
            b = QtWidgets.QToolButton()
            b.setObjectName("add-channel")
            b.setText(f"+ {f.label}")
            b.setToolTip(f"set {f.label} for the nodes this rule matches")
            b.clicked.connect(lambda _=False, f=f: self.changed.emit(f.path, f.value))
            self.add_row.addWidget(b, i // 3, i % 3)
            self.adders[f.path] = b
        self.add_label.setVisible(bool(off))
        self.add_box.setVisible(bool(off))
        if not items:
            self.form.addRow(QtWidgets.QLabel("nothing to tune here"))
        self.show_error("")
        return True

    def settle(self) -> None:
        """Lay the controls out now, so the card can take their size."""
        self.layout().activate()
        self.adjustSize()

    def show_error(self, text: str) -> None:
        self.error.setText(text)
        self.error.setVisible(bool(text))
        self.settle()


class BackstageWindow(QtWidgets.QWidget):
    """The main view's backstage, in a window of its own (see the module's doc)."""

    def __init__(self, gk: Tunable, parent: QtWidgets.QWidget | None = None) -> None:
        super().__init__(parent, QtCore.Qt.WindowType.Window)
        self.setWindowTitle("Backstage")
        self.gk = gk
        self.view = GraphWidget(types=TYPES)
        self.view.properties_box.hide()
        self.view.status.dismiss()
        sync = self.view.sync
        sync.detail = Detail(0.01, 0.01, 1000, 12)  # always cards: the values are the point
        sync.phase_ms = STEPS_MS
        sync.proxy_below = 0.0  # small cards keep their text
        sync.auto_fit = False  # the window decides: the card being edited, or everything
        # the chain left to right, the rules and the staging in their boxes (D36)
        sync.placer = self._place
        self.editor: NodeEditor | None = None
        self.editing: str | None = None
        self._posts: dict[str, Guidepost] = {}
        self.count = QtWidgets.QLabel()
        self.save_button = QtWidgets.QPushButton("Save tuning set…")
        self.save_button.clicked.connect(self.save)
        self.template_button = QtWidgets.QPushButton("Save walk as template…")
        self.template_button.clicked.connect(self.save_template)
        bar = QtWidgets.QHBoxLayout()
        s0, s1 = D.space(0), D.space(1)
        bar.setContentsMargins(s1, s0 // 2, s1, s0)
        bar.addWidget(self.count, 1)
        bar.addWidget(self.template_button)
        bar.addWidget(self.save_button)
        # the trace strip (D35, slice 3): how the node selected in the main view got there
        self.strip = GraphWidget(types=TRACE_TYPES)
        self.strip.properties_box.hide()
        self.strip.status.dismiss()
        ss = self.strip.sync
        ss.detail = Detail(0.01, 0.01, 1000, 8)
        ss.proxy_below, ss.auto_fit, ss.animate_ms = 0.0, False, 0
        ss.placer = self._row
        self.strip.set_action_provider(self._trace_posts)
        self.strip.action_chosen.connect(self._on_trace_post)
        self.strip.selection_changed.connect(self._stop_chosen)
        self.trace: Trace | None = None
        self.trace_title = QtWidgets.QLabel("Trace")
        self.trace_title.setContentsMargins(s1, s0 // 2, s1, 0)
        strip_box = QtWidgets.QWidget()
        sl = QtWidgets.QVBoxLayout(strip_box)
        sl.setContentsMargins(0, 0, 0, 0)
        sl.setSpacing(0)
        sl.addWidget(self.trace_title)
        sl.addWidget(self.strip, 1)
        self.strip_box = strip_box
        split = QtWidgets.QSplitter(QtCore.Qt.Orientation.Vertical)
        split.addWidget(self.view)
        split.addWidget(strip_box)
        split.setStretchFactor(0, 1)
        split.setSizes([650 - STRIP_HEIGHT, STRIP_HEIGHT])
        strip_box.hide()
        self._lit: frozenset[str] = frozenset()  # what this window lit in the main view
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addWidget(split, 1)
        lay.addLayout(bar)
        self.resize(1100, 650)
        self.view.set_action_provider(self._guideposts)
        self.view.action_chosen.connect(self._on_guidepost)
        self.view.selection_changed.connect(lambda _ids: self._edit_selected())
        QtGui.QShortcut(QtGui.QKeySequence("Escape"), self, activated=lambda: self.view.select([]))
        self._unsubscribe = [
            gk.trail.subscribe(lambda _step: self.refresh()),
            gk.on_selection(lambda _ids: self.refresh()),
            gk.on_backstage(self.refresh),
            gk.on_edge_selection(self._edge_chosen),
        ]
        self.refresh()
        QtCore.QTimer.singleShot(0, lambda: self.view.sync.look_at((), 0))

    def _place(self, size: Callable[[str], tuple[float, float]]) -> tuple:
        placed = backstage_layout(self.view.graph, size)
        return placed.positions, placed.boxes

    # ---- following the main view -----------------------------------------------------------
    def _why(self) -> Why | None:
        chosen = self.gk.selected
        return self.gk.why(chosen[0]) if chosen else None

    def _edge(self) -> EdgeWhy | None:
        chosen = self.gk.selected_edges
        return self.gk.edge_why(chosen) if chosen else None

    def _edge_chosen(self, edge_ids: list[str]) -> None:
        """An edge selected in the main view: its card, chosen, so its guideposts stand by it
        (D37); let go, the card goes."""
        self.refresh()
        if edge_ids and "edge" in self.view.graph:
            self.view.select(["edge"])

    def refresh(self) -> None:
        """Draw the main view's backstage as it is now; an open card takes the new values."""
        gk = self.gk
        why = self._why()
        new = backstage_graph(gk.backstage, why, len(gk.graph), gk.ring_counts, self._edge())
        sync_graph(self.view.graph, new)
        chosen = gk.selected
        self.trace = gk.trace(chosen[0]) if chosen else None
        matched = [e.target for e in new.edges.values() if e.type == "MATCHED"]
        rules = [f"rule:{k}" for k in why.rules] if why is not None else []
        passed = trace_parts(self.trace) if self.trace is not None else []  # what it came by
        self.view.set_highlight([p for p in matched + rules + passed if p in new])
        self._show_trace()
        n = len(gk.tunings)
        text = f"{n} tuning{'s' if n != 1 else ''} not saved" if n else ""
        last = gk.trail.steps[-1] if len(gk.trail) else None
        if last is not None and last.by:  # a model in tandem, or an agent (D35)
            text += f" · the last by {last.by}" if text else f"the last change by {last.by}"
        self.count.setText(text)
        self.template_button.setVisible(gk.walk is not None)
        self.save_button.setEnabled(bool(n) and gk.tuning_sets is not None)
        if self.editing is not None:
            if self.editing in self.view.graph:
                self._fill(self.editing)
            else:
                self.view.select([])
        self.view.set_action_provider(self._guideposts)  # offer the guideposts afresh

    # ---- the card being edited -------------------------------------------------------------
    def _item(self, part: str | None):
        scene = self.view.sync._scene.get(part) if part else None
        return scene.view if scene is not None else None

    def _edit_selected(self) -> None:
        ids = self.view.selected_ids()
        part = ids[0] if len(ids) == 1 and ids[0] in self.view.graph else None
        self._light_ring(part)
        if part == self.editing:
            return
        old = self._item(self.editing)
        if old is not None:
            old.set_editor(None)  # the old card shows its values again
        self.editor, self.editing = None, part
        self.gk.open_card = part
        if part is not None and part != "edge":  # the Edge card: guideposts, nothing to tune
            self.editor = NodeEditor()
            self.editor.changed.connect(self.apply)
            self._fill(part, opened=True)
        self._relayout()

    def _fill(self, part: str, opened: bool = False) -> None:
        if self.editor is None:
            return
        items = fields(self.gk.backstage, part)
        rebuilt = self.editor.show_fields(part, items)
        item = self._item(part)
        if item is None:
            return
        if opened:
            self.editor.settle()
            item.set_editor(self.editor)
        elif rebuilt:
            QtCore.QTimer.singleShot(0, self, lambda: self._refit(part))

    def _refit(self, part: str) -> None:
        """After a rebuild (once the old controls are gone): the card takes the new size."""
        item = self._item(part)
        if self.editor is None or item is None or part != self.editing:
            return
        self.editor.settle()
        item.refit_editor()
        self._relayout()

    def _relayout(self) -> None:
        """Make room for the card's new size, then move the view to it (or to all)."""
        sync = self.view.sync
        sync.layout(glide=True)
        wait = sync.phase_ms[1] + 30 if sync.animate_ms > 0 else 0
        part = self.editing
        QtCore.QTimer.singleShot(wait, self, lambda: sync.look_at([part] if part else (), LOOK_MS))

    # ---- linking both ways with the main view (D35, slice 3) ------------------------------
    def _light(self, ids: list[str]) -> None:
        """Light these nodes in the main view (none: put out what this window lit, leaving a
        highlight someone else set)."""
        gk = self.gk
        if ids:
            self._lit = frozenset(ids)
            gk.highlight(*ids)
        elif self._lit:
            if gk.highlighted == self._lit:
                gk.highlight()
            self._lit = frozenset()

    def _light_ring(self, part: str | None) -> None:
        """A walk card chosen: the nodes of its ring light up in the main view."""
        ring = None
        if part == "walk:focus":
            ring = 0
        elif part is not None and part.startswith("walk:step:"):
            ring = int(part.rsplit(":", 1)[1]) + 1
        rings = self.gk.rings
        self._light([n for n, r in rings.items() if r == ring] if ring is not None else [])

    def _show_trace(self) -> None:
        t = self.trace
        self.strip_box.setVisible(t is not None)
        if t is None:
            sync_graph(self.strip.graph, Graph())
            return
        self.trace_title.setText(f"Trace: {t.stops[-1].label}")
        sync_graph(self.strip.graph, trace_graph(t))
        self.strip.set_action_provider(self._trace_posts)
        QtCore.QTimer.singleShot(0, self, lambda: self.strip.sync.look_at((), 0))

    def _row(self, size: Callable[[str], tuple[float, float]]) -> tuple:
        """The trace's cards in a row, left to right, in the order of the trace."""
        g = self.strip.graph
        order = [f"trace:{k}" for k in range(len(g.nodes))] + ["trace:look"]
        positions, x = {}, 0.0
        for n in order:
            if n in g.nodes:
                positions[n] = (x, 0.0)
                x += size(n)[0] + STRIP_GAP
        return positions, ()

    def _stop_chosen(self, ids: list[str]) -> None:
        """A stop chosen in the strip: its node lights up in the main view."""
        t = self.trace
        stop = None
        if t is not None and len(ids) == 1 and ids[0].startswith("trace:"):
            try:
                stop = t.stops[int(ids[0].split(":", 1)[1])]
            except (ValueError, IndexError):
                stop = None
        self._light([stop.node] if stop is not None and stop.node else [])

    def _trace_posts(self, part: str) -> list[tuple[str, str, str, bool]]:
        if self.trace is None:
            return []
        posts = trace_posts(self.gk.backstage, self.trace, part)
        self._strip_posts = {g.key: g for g in posts}
        return [(g.key, g.label, g.tip, g.enabled) for g in posts]

    def _on_trace_post(self, _part: str, key: str) -> None:
        g = getattr(self, "_strip_posts", {}).get(key)
        if g is None:
            return
        if g.select is not None:  # a backstage card: choose it above
            self.view.select([g.select])
        elif g.path is not None:
            self.apply(g.path, g.value)

    # ---- guideposts --------------------------------------------------------------------------
    def _guideposts(self, part: str) -> list[tuple[str, str, str, bool]]:
        posts = guideposts(self.gk.backstage, part, self._why(), self._edge())
        self._posts = {g.key: g for g in posts}
        return [(g.key, g.label, g.tip, g.enabled) for g in posts]

    def _on_guidepost(self, _part: str, key: str) -> None:
        g = self._posts.get(key)
        if g is None:
            return
        if g.select is not None:
            self.view.select([g.select])
        elif g.path is not None:
            self.apply(g.path, g.value)

    # ---- tuning ----------------------------------------------------------------------------
    def apply(self, path: str, value: Any) -> None:
        try:
            self.gk.tune(path, value)
        except TuningError as exc:
            if self.editor is not None:
                self.editor.show_error(str(exc))
                if self.editing is not None:
                    self._fill(self.editing)  # back to the values in effect
                    item = self._item(self.editing)
                    if item is not None:
                        item.refit_editor()
            return
        if self.editor is not None:
            self.editor.show_error("")

    def save(self) -> None:
        name, ok = QtWidgets.QInputDialog.getText(self, "Save tuning set", "Name:")
        if not ok or not name.strip():
            return
        try:
            path = self.gk.save_tunings(name.strip())
        except (FileExistsError, RuntimeError, ValueError, OSError) as exc:
            self.count.setText(str(exc))
            return
        self.count.setText(f"saved: {path.name}")
        self.save_button.setEnabled(False)

    def save_template(self) -> None:
        name, ok = QtWidgets.QInputDialog.getText(self, "Save walk as template", "Name:")
        if not ok or not name.strip():
            return
        try:
            path = self.gk.save_walk_template(name.strip())
        except (FileExistsError, RuntimeError, ValueError, OSError) as exc:
            self.count.setText(str(exc))
            return
        self.count.setText(f"template saved: {path.name}")
        self.view.set_action_provider(self._guideposts)  # the query card offers it now

    def closeEvent(self, event: QtGui.QCloseEvent) -> None:  # noqa: N802 - Qt's name
        for undo in self._unsubscribe:
            undo()
        self._unsubscribe = []
        if self.gk.open_card == self.editing:
            self.gk.open_card = None
        self.view.sync.close()
        super().closeEvent(event)
