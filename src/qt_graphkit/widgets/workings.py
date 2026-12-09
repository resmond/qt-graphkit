"""A workings window: the main view's own state as a graph, tuned live (decision D32).

    window = WorkingsWindow(gk)     # gk: the Graphkit of the main view
    window.show()                   # a top-level window: move it to another screen

It shows graphkit-core's workings graph of ``gk`` (the presentation chain from the query to
the change steps, the perspective's rules, and a Why for the node selected in the main view)
in its own ``GraphWidget``, as cards. Selecting a part lists what it offers to tune beside the
graph, as controls built from the core's fields: a spin box and a slider for a number, buttons
for a choice, a check box, a colour, a line of text. A change goes through ``gk.tune``: checked
by the core, applied to the main view at once, and recorded in ``gk.trail``; a refused value
says why under the controls. ``Save tuning set…`` keeps what was tuned (``gk.save_tunings``).

The window follows the main view (each trail step, each selection) and never shows its own
state, so it does not feed back on itself.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any, Protocol

from graphkit_core.model import Graph
from graphkit_core.perspective import Detail, Trail
from graphkit_core.workings import (
    TYPES,
    Field,
    Tuning,
    TuningError,
    TuningStore,
    Why,
    Workings,
    fields,
    parse_input,
    workings_graph,
)

from qt_graphkit._qt import QtCore, QtGui, QtWidgets
from qt_graphkit.widgets.graph_widget import GraphWidget


class Tunable(Protocol):
    """What a workings window needs of the main view: ``qt_graphkit.Graphkit`` (the window is
    a widget, so it does not import the scripting layer above it)."""

    trail: Trail
    tunings: list[Tuning]
    tuning_sets: TuningStore | None

    @property
    def graph(self) -> Graph: ...
    @property
    def selected(self) -> list[str]: ...
    @property
    def workings(self) -> Workings: ...
    def why(self, node_id: str) -> Why | None: ...
    def tune(self, path: str, value: Any) -> Tuning: ...
    def save_tunings(self, name: str, description: str = "", overwrite: bool = False) -> Path: ...
    def on_selection(self, callback: Callable[[list[str]], None]) -> Callable[[], None]: ...


APPLY_AFTER_MS = 250  # a control held still this long applies its value
STEPS_MS = (250, 400, 250)  # the window's own change steps: quick, it is a tool
SLIDER_STEPS = 1000
SIDE_WIDTH = 380  # the controls' column: room for a spin box, a slider and four choices


def sync_graph(target: Graph, new: Graph) -> None:
    """Make ``target`` hold what ``new`` holds, as one change: nodes in both stay (and glide),
    the others leave or arrive."""
    with target.batch():
        for eid, e in list(target.edges.items()):
            if new.edges.get(eid) != e:
                target.remove_edge(eid)
        for nid, n in list(target.nodes.items()):
            m = new.nodes.get(nid)
            if m is None or (m.type, m.label) != (n.type, n.label):
                target.remove_node(nid)
        for nid, n in new.nodes.items():
            if target.nodes.get(nid) != n:
                target.add_node(n)
        for eid, e in new.edges.items():
            if eid not in target.edges:
                target.add_edge(e)


class FieldEditor(QtWidgets.QWidget):
    """One field as a control; ``changed(path, value)`` once the user settles on a value."""

    changed = QtCore.Signal(str, object)

    def __init__(self, f: Field, parent: QtWidgets.QWidget | None = None) -> None:
        super().__init__(parent)
        self.field = f
        self._timer = QtCore.QTimer(self, singleShot=True, interval=APPLY_AFTER_MS)
        self._timer.timeout.connect(self._emit)
        self._pending: Any = None
        row = QtWidgets.QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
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
            self.set_value = lambda v: _quiet(box, box.setChecked, bool(v))
        elif f.kind == "color":
            self._color(row, f)
        else:
            self._text(row, f)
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
        slider = QtWidgets.QSlider(QtCore.Qt.Orientation.Horizontal)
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
        row.addWidget(slider, 1)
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
        swatch = QtWidgets.QPushButton()
        swatch.setFixedWidth(36)
        line = QtWidgets.QLineEdit()

        def show(v: Any) -> None:
            _quiet(line, line.setText, str(v or ""))
            swatch.setStyleSheet(f"background: {v};" if v else "")

        def pick() -> None:
            c = QtWidgets.QColorDialog.getColor(QtGui.QColor(line.text() or "#888888"), self)
            if c.isValid():
                show(c.name())
                self._now(c.name())

        swatch.clicked.connect(pick)
        line.returnPressed.connect(lambda: self._now(line.text().strip()))
        row.addWidget(swatch)
        row.addWidget(line, 1)
        show(f.value)
        self.line = line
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
                self.window_error(str(exc))

        line.returnPressed.connect(done)
        row.addWidget(line, 1)
        show(f.value)
        self.line = line
        self.set_value = show

    # ---- emitting --------------------------------------------------------------------------
    def window_error(self, text: str) -> None:
        panel = self.parent()
        if isinstance(panel, TuningPanel):
            panel.show_error(text)

    def _later(self, value: Any) -> None:
        self._pending = value
        self._timer.start()

    def _now(self, value: Any) -> None:
        self._timer.stop()
        self._pending = value
        self._emit()

    def _emit(self) -> None:
        self.changed.emit(self.field.path, self._pending)


def _quiet(widget: QtWidgets.QWidget, setter: Callable[[Any], None], value: Any) -> None:
    widget.blockSignals(True)
    try:
        setter(value)
    finally:
        widget.blockSignals(False)


class TuningPanel(QtWidgets.QWidget):
    """The fields of one part of the workings graph, as controls."""

    changed = QtCore.Signal(str, object)

    def __init__(self, parent: QtWidgets.QWidget | None = None) -> None:
        super().__init__(parent)
        self.title = QtWidgets.QLabel("Select a stage or a rule to tune it")
        self.title.setWordWrap(True)
        font = self.title.font()
        font.setBold(True)
        self.title.setFont(font)
        self.form = QtWidgets.QFormLayout()
        self.error = QtWidgets.QLabel()
        self.error.setWordWrap(True)
        self.error.setStyleSheet("color: #d0453a;")
        self.error.hide()
        lay = QtWidgets.QVBoxLayout(self)
        lay.addWidget(self.title)
        lay.addLayout(self.form)
        lay.addWidget(self.error)
        lay.addStretch(1)
        self.editors: dict[str, FieldEditor] = {}
        self.part: str | None = None

    def show_fields(self, part: str | None, title: str, items: list[Field]) -> None:
        """Show ``items`` for ``part``; the same fields again only update their values, so a
        control being dragged is not rebuilt under the cursor."""
        same = part == self.part and [f.path for f in items] == list(self.editors)
        if same:
            for f in items:
                self.editors[f.path].field = f
                self.editors[f.path].set_value(f.value)
            return
        self.part = part
        while self.form.rowCount():
            self.form.removeRow(0)
        self.editors = {}
        self.title.setText(title if items else f"{title}\n(nothing to tune here)")
        for f in items:
            ed = FieldEditor(f, self)
            ed.changed.connect(self.changed)
            label = QtWidgets.QLabel(f.label)
            if f.help:
                label.setToolTip(f.help)
            self.form.addRow(label, ed)
            self.editors[f.path] = ed
        self.show_error("")

    def show_error(self, text: str) -> None:
        self.error.setText(text)
        self.error.setVisible(bool(text))


class WorkingsWindow(QtWidgets.QWidget):
    """The main view's workings, in a window of its own (see the module's doc)."""

    def __init__(self, gk: Tunable, parent: QtWidgets.QWidget | None = None) -> None:
        super().__init__(parent, QtCore.Qt.WindowType.Window)
        self.setWindowTitle("Workings")
        self.gk = gk
        self.view = GraphWidget(types=TYPES)
        self.view.properties_box.hide()
        self.view.status.dismiss()
        sync = self.view.sync
        sync.detail = Detail(0.01, 0.01, 1000, 12)  # always cards: the values are the point
        sync.phase_ms = STEPS_MS
        sync.proxy_below = 0.0  # small cards keep their text: the values are what it shows
        self.panel = TuningPanel()
        self.panel.changed.connect(self.apply)
        self.count = QtWidgets.QLabel()
        self.save_button = QtWidgets.QPushButton("Save tuning set…")
        self.save_button.clicked.connect(self.save)
        side = QtWidgets.QWidget()
        side_lay = QtWidgets.QVBoxLayout(side)
        side_lay.setContentsMargins(0, 0, 0, 0)
        scroll = QtWidgets.QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(self.panel)
        side_lay.addWidget(scroll, 1)
        bar = QtWidgets.QHBoxLayout()
        bar.addWidget(self.count, 1)
        bar.addWidget(self.save_button)
        side_lay.addLayout(bar)
        split = QtWidgets.QSplitter(QtCore.Qt.Orientation.Horizontal)
        split.addWidget(self.view)
        split.addWidget(side)
        split.setStretchFactor(0, 3)
        split.setStretchFactor(1, 1)
        side.setMinimumWidth(SIDE_WIDTH)
        split.setSizes([1100 - SIDE_WIDTH, SIDE_WIDTH])
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(split)
        self.resize(1100, 650)
        self.view.selection_changed.connect(lambda _ids: self._show_part())
        self._unsubscribe = [
            gk.trail.subscribe(lambda _step: self.refresh()),
            gk.on_selection(lambda _ids: self.refresh()),
        ]
        self.refresh()

    # ---- following the main view -----------------------------------------------------------
    def refresh(self) -> None:
        """Draw the main view's workings as they are now."""
        gk = self.gk
        chosen = gk.selected
        why = gk.why(chosen[0]) if chosen else None
        new = workings_graph(gk.workings, why, shown=len(gk.graph))
        sync_graph(self.view.graph, new)
        matched = [e.target for e in new.edges.values() if e.type == "MATCHED"]
        self.view.set_highlight(matched)
        n = len(gk.tunings)
        self.count.setText(f"{n} tuning{'s' if n != 1 else ''} not saved" if n else "")
        self.save_button.setEnabled(bool(n) and gk.tuning_sets is not None)
        self._show_part()

    def _show_part(self) -> None:
        ids = self.view.selected_ids()
        part = ids[0] if ids else None
        if part is None or part not in self.view.graph:
            self.panel.show_fields(None, "Select a stage or a rule to tune it", [])
            return
        node = self.view.graph.node(part)
        self.panel.show_fields(part, node.label, fields(self.gk.workings, part))

    # ---- tuning ----------------------------------------------------------------------------
    def apply(self, path: str, value: Any) -> None:
        try:
            self.gk.tune(path, value)
        except TuningError as exc:
            self.panel.show_error(str(exc))
            self._show_part()  # back to the value in effect
            return
        self.panel.show_error("")

    def save(self) -> None:
        name, ok = QtWidgets.QInputDialog.getText(self, "Save tuning set", "Name:")
        if not ok or not name.strip():
            return
        try:
            path = self.gk.save_tunings(name.strip())
        except (FileExistsError, RuntimeError, ValueError, OSError) as exc:
            self.panel.show_error(str(exc))
            return
        self.panel.show_error("")
        self.count.setText(f"saved: {path.name}")
        self.save_button.setEnabled(False)

    def closeEvent(self, event: QtGui.QCloseEvent) -> None:  # noqa: N802 - Qt's name
        for undo in self._unsubscribe:
            undo()
        self._unsubscribe = []
        self.view.sync.close()
        super().closeEvent(event)
