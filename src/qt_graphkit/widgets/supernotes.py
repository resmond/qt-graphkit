"""Super-notes (D68): the panels a quick note's card shows when it is expanded. The statement being
assembled - its points, numbered as they will be sent, and a cursor row where the next one goes -
and the repeat-back, "Ready" until one is written for it. The rules are graphkit-core's
(``notes.statement``); nothing here asks an AI.

At the left of the points runs a **stripe** (the owner, 2026-12-18): on each row a selection mark
and an outdent and an indent button. Several rows can be marked (Shift marks a range); indent,
outdent, Delete, Alt+Up/Down and a drag then act on all of them together. A click on a point's
words opens an editable box round it (Enter keeps, Esc leaves it as it was). Ctrl + / Ctrl − /
Ctrl 0 size the type in place; Ctrl+Z / Ctrl+Shift+Z undo and redo every change.
"""

from __future__ import annotations

from collections.abc import Callable

from graphkit_core.mwidget import design as D
from graphkit_core.notes import Folder, Statement, Undo, check, parse
from graphkit_core.notes.statement import Op

from qt_graphkit._qt import Qt, QtCore, QtGui, QtWidgets, Signal

SCHEME = "dark"  # super-notes' colours: design's roles (D69) in this scheme
AMBER, DIM = D.colour(SCHEME, "mark"), D.colour(SCHEME, "text-dim")
FLAG = D.mix(AMBER, D.colour(SCHEME, "title"), 0.25)  # a lighter amber
CURSOR = "__cursor__"
INDENT_PX = 26  # per level, at 1×
DRAG_PX = 6


class Stripe(QtWidgets.QFrame):
    """A row's part of the stripe: its selection mark, outdent and indent."""

    def __init__(self, row: PointRow) -> None:
        super().__init__(row)
        self.setObjectName("stripe")
        lay = QtWidgets.QHBoxLayout(self)
        lay.setContentsMargins(3, 0, 3, 0)
        lay.setSpacing(1)
        self.mark = QtWidgets.QToolButton()
        self.mark.setObjectName("mark")
        self.mark.setCheckable(True)
        self.mark.setToolTip("Select this row (Shift: a range); the buttons then act on them all")
        self.outdent = QtWidgets.QToolButton()
        self.outdent.setText("⇤")
        self.outdent.setToolTip("Outdent (Shift+Tab)")
        self.indent = QtWidgets.QToolButton()
        self.indent.setText("⇥")
        self.indent.setToolTip("Indent (Tab)")
        for b in (self.mark, self.outdent, self.indent):
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            b.setAutoRaise(True)
            lay.addWidget(b)


class PointRow(QtWidgets.QFrame):
    """One row: the stripe, then the point indented by its depth with its number (or the cursor
    row). Pressed and moved, it is dragged."""

    def __init__(self, assembly: Assembly, point_id: str, text: str, depth: int) -> None:
        super().__init__()
        self.assembly, self.id, self.depth = assembly, point_id, depth
        self.setObjectName("cursorrow" if point_id == CURSOR else "point")
        lay = QtWidgets.QHBoxLayout(self)
        lay.setContentsMargins(0, 0, D.space(0), 0)
        lay.setSpacing(0)
        self.stripe = Stripe(self)
        lay.addWidget(self.stripe)
        self.pad = QtWidgets.QWidget()
        lay.addWidget(self.pad)
        self.words = QtWidgets.QLabel(text)
        self.words.setObjectName("words")
        self.words.setWordWrap(True)
        self.words.setTextInteractionFlags(Qt.TextInteractionFlag.NoTextInteraction)
        lay.addWidget(self.words, 1)
        if point_id == CURSOR:
            for b in (self.stripe.mark, self.stripe.outdent, self.stripe.indent):
                b.setEnabled(False)
                b.setText(" ")
            self.setToolTip(
                "Drag this row to put the next point somewhere else; Up and Down move it"
            )
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self._press: QtCore.QPointF | None = None

    def set_k(self, k: float) -> None:
        self.pad.setFixedWidth(round(INDENT_PX * k * self.depth) + 6)

    def mousePressEvent(self, e) -> None:  # noqa: N802 - Qt override
        if e.button() == Qt.MouseButton.LeftButton:
            self._press = e.position()
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e) -> None:  # noqa: N802 - Qt override
        if self._press is not None and (e.position() - self._press).manhattanLength() > DRAG_PX:
            self._press = None
            self.assembly.drag_start(self)
        if self.assembly.dragging is not None:
            self.assembly.drag_move(self.mapTo(self.assembly.inner, e.position().toPoint()).y())

    def mouseReleaseEvent(self, e) -> None:  # noqa: N802 - Qt override
        if self.assembly.dragging is not None:
            self.assembly.drag_end()
        elif self._press is not None and self.id != CURSOR:
            self.assembly.clicked(self)
        self._press = None


class Assembly(QtWidgets.QScrollArea):
    """The points with the stripe, and the cursor row. Signals carry what the person did; the
    statement is changed by ``SuperPanels``."""

    clicked_point = Signal(int)
    indent = Signal(list)  # ids
    outdent = Signal(list)
    moved = Signal(list, int)  # ids, their new place among the rest
    cursor_to = Signal(object)  # the point id the cursor row now follows (None: the start)
    menu_for = Signal(int, QtCore.QPoint)

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("assembly")
        self.setWidgetResizable(True)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)  # the keys belong to the text box
        self.inner = QtWidgets.QWidget()
        self.inner.setObjectName("assemblyinner")
        self.col = QtWidgets.QVBoxLayout(self.inner)
        self.col.setContentsMargins(0, D.space(0), 0, D.space(0))
        self.col.setSpacing(2)
        self.col.addStretch(1)
        self.setWidget(self.inner)
        self.rows: list[PointRow] = []
        self.marked: set[str] = set()
        self.last_marked: str | None = None
        self.dragging: list[str] | None = None
        self.drop_at = -1
        self.k = 1.0
        self.line = QtWidgets.QFrame(self.inner)
        self.line.setObjectName("dropline")
        self.line.setFixedHeight(3)
        self.line.hide()
        self.s = Statement()

    # ---- drawing
    def show_statement(self, s: Statement, k: float = 1.0) -> None:
        self.s, self.k = s, k
        self.marked &= {p.id for p in s.points}
        while self.col.count() > 1:
            w = self.col.takeAt(0).widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()
        self.rows = []
        if s.at == -1:
            self._cursor_row(s)
        for i, (p, n) in enumerate(zip(s.points, s.labels(), strict=True)):
            row = PointRow(
                self, p.id, f"{n}  {p.text}" + (f"   ⚑ {p.flag}" if p.flag else ""), p.depth
            )
            row.setToolTip(
                ("spoken" if p.spoken else "typed")
                + (f"\n⚑ {p.flag} (right-click to settle)" if p.flag else "")
            )
            row.setProperty("flagged", bool(p.flag))
            row.setProperty("at", i == s.at)
            self._wire(row, i)
            self._add(row)
            if i == s.at:
                self._cursor_row(s)
        self.paint_marks()
        cur = next((r for r in self.rows if r.id == CURSOR), None)
        if cur is not None:
            QtCore.QTimer.singleShot(0, self, lambda: self.ensureWidgetVisible(cur))

    def _add(self, row: PointRow) -> None:
        row.set_k(self.k)
        self.col.insertWidget(self.col.count() - 1, row)
        self.rows.append(row)

    def _cursor_row(self, s: Statement) -> None:
        row = PointRow(self, CURSOR, f"▸ the next point goes here · level {s.depth + 1}", s.depth)
        self._add(row)

    def _wire(self, row: PointRow, i: int) -> None:
        st = row.stripe
        st.mark.clicked.connect(lambda _=False, r=row: self.toggle_mark(r.id))
        st.indent.clicked.connect(lambda _=False, r=row: self.indent.emit(self.acting(r.id)))
        st.outdent.clicked.connect(lambda _=False, r=row: self.outdent.emit(self.acting(r.id)))
        row.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        row.customContextMenuRequested.connect(
            lambda at, r=row, i=i: self.menu_for.emit(i, r.mapToGlobal(at))
        )

    def point_rows(self) -> list[PointRow]:
        return [r for r in self.rows if r.id != CURSOR]

    def row_of(self, i: int) -> PointRow | None:
        rows = self.point_rows()
        return rows[i] if 0 <= i < len(rows) else None

    # ---- the marks (a selection of rows)
    def acting(self, point_id: str) -> list[str]:
        """The rows a row's button acts on: all the marked rows if it is one of them, else it."""
        if point_id in self.marked:
            return [p.id for p in self.s.points if p.id in self.marked]
        return [point_id]

    def toggle_mark(self, point_id: str) -> None:
        mods = QtWidgets.QApplication.keyboardModifiers()
        ids = [p.id for p in self.s.points]
        if mods & Qt.KeyboardModifier.ShiftModifier and self.last_marked in ids:
            a, b = sorted((ids.index(self.last_marked), ids.index(point_id)))
            self.marked |= set(ids[a : b + 1])
        elif point_id in self.marked:
            self.marked.discard(point_id)
        else:
            self.marked.add(point_id)
        self.last_marked = point_id
        self.paint_marks()

    def mark(self, ids) -> None:
        self.marked = set(ids) & {p.id for p in self.s.points}
        self.paint_marks()

    def paint_marks(self) -> None:
        for r in self.point_rows():
            on = r.id in self.marked
            r.stripe.mark.setChecked(on)
            r.stripe.mark.setText("●" if on else "○")
            r.setProperty("marked", on)
            r.style().unpolish(r)
            r.style().polish(r)

    # ---- dragging rows (the marked ones together) or the cursor row
    def drag_start(self, row: PointRow) -> None:
        self.dragging = [CURSOR] if row.id == CURSOR else self.acting(row.id)
        for r in self.rows:
            if r.id in self.dragging:
                r.setProperty("dragged", True)
                r.style().unpolish(r)
                r.style().polish(r)
        self.line.show()
        self.line.raise_()

    def drag_move(self, y: int) -> None:
        """``y`` in the inner widget: the drop place is before the first row whose middle is
        below it, counted among the rows not being dragged."""
        if self.dragging is None:
            return
        rest = [r for r in self.rows if r.id not in self.dragging]
        at = next((k for k, r in enumerate(rest) if r.geometry().center().y() > y), len(rest))
        self.drop_at = at
        top = (
            rest[at].geometry().top() - 2
            if at < len(rest)
            else (rest[-1].geometry().bottom() + 1 if rest else 0)
        )
        self.line.setGeometry(0, top, self.inner.width(), 3)

    def drag_end(self) -> None:
        dragging, self.dragging = self.dragging, None
        self.line.hide()
        if dragging is None or self.drop_at < 0:
            return
        rest = [r for r in self.rows if r.id not in dragging]
        at, self.drop_at = self.drop_at, -1
        if dragging == [CURSOR]:
            before = [r for r in rest[:at] if r.id != CURSOR]
            self.cursor_to.emit(before[-1].id if before else None)
            return
        # the place among the points not moved (the cursor row does not count)
        self.moved.emit(dragging, len([r for r in rest[:at] if r.id != CURSOR]))

    def clicked(self, row: PointRow) -> None:
        i = [r.id for r in self.point_rows()].index(row.id)
        self.clicked_point.emit(i)


class SuperPanels(QtWidgets.QWidget):
    """Shown inside the expanded card, above the speak/type box: the statement on the left, the
    repeat-back on the right (only once there is one), and under the statement what the checks
    found, and Send."""

    changed = Signal()
    sent = Signal(str)  # the statement as Markdown
    repeat_shown = Signal(bool)  # the repeat-back has something (it takes room only then)
    zoomed = Signal(float)

    def __init__(self, folder: Folder, parent: QtWidgets.QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("super")
        self.folder = folder
        self.exceptions = folder.exceptions
        self.s = folder.statement()
        self.anyway = False
        self.undo = Undo()
        self.undo.seen(self.s.to_json())
        self.k = folder.type_size()
        self.editor: QtWidgets.QPlainTextEdit | None = None
        self.editor_closed: Callable[[], None] = lambda: None  # the card gives its keys back

        split = QtWidgets.QSplitter(Qt.Orientation.Horizontal)
        left = QtWidgets.QWidget()
        lc = QtWidgets.QVBoxLayout(left)
        lc.setContentsMargins(0, 0, 0, 0)
        head = QtWidgets.QLabel("Statement")
        head.setObjectName("superhead")
        lc.addWidget(head)
        self.list = Assembly()
        self.list.clicked_point.connect(self._clicked)
        self.list.indent.connect(lambda ids: self._do(lambda: self.s.indent_many(ids)))
        self.list.outdent.connect(lambda ids: self._do(lambda: self.s.outdent_many(ids)))
        self.list.moved.connect(lambda ids, to: self._do(lambda: self.s.move_many(ids, to)))
        self.list.cursor_to.connect(self._cursor_to)
        self.list.menu_for.connect(self._menu)
        lc.addWidget(self.list, 1)
        self.found = QtWidgets.QLabel("")
        self.found.setObjectName("found")
        self.found.setWordWrap(True)
        self.found.hide()
        lc.addWidget(self.found)
        row = QtWidgets.QHBoxLayout()
        self.count = QtWidgets.QLabel()
        self.count.setObjectName("count")
        row.addWidget(self.count, 1)
        clear = QtWidgets.QPushButton("Clear")
        clear.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        clear.clicked.connect(self.clear)
        row.addWidget(clear)
        self.send_b = QtWidgets.QPushButton("Send ▶")
        self.send_b.setObjectName("send")
        self.send_b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.send_b.setToolTip(
            "Ctrl+Enter: checks, then the statement goes to the queue and the clipboard, once"
        )
        self.send_b.clicked.connect(self.send)
        row.addWidget(self.send_b)
        lc.addLayout(row)
        split.addWidget(left)

        self.right = QtWidgets.QWidget()
        rc = QtWidgets.QVBoxLayout(self.right)
        rc.setContentsMargins(0, 0, 0, 0)
        head2 = QtWidgets.QLabel("Repeat-back")
        head2.setObjectName("superhead")
        rc.addWidget(head2)
        self.repeat = QtWidgets.QLabel()
        self.repeat.setObjectName("repeat")
        self.repeat.setTextFormat(Qt.TextFormat.MarkdownText)
        self.repeat.setWordWrap(True)
        self.repeat.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        scroll = QtWidgets.QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(self.repeat)
        rc.addWidget(scroll, 1)
        split.addWidget(self.right)
        split.setSizes([620, 420])
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(split)

        self.watch = QtCore.QFileSystemWatcher(self)
        folder.super.mkdir(parents=True, exist_ok=True)
        self.watch.addPath(str(folder.super))
        self.watch.directoryChanged.connect(lambda _: self.read_repeat_back())
        self.watch.fileChanged.connect(lambda _: self.read_repeat_back())
        self._repeat_once = False
        self.read_repeat_back()
        self.zoom(0)
        self._update()

    # ---- type size (Ctrl + / Ctrl − / Ctrl 0), kept
    def zoom(self, step: int) -> None:
        if step > 0:
            self.k = min(2.5, round(self.k * 1.12, 2))
        elif step < 0:
            self.k = max(0.7, round(self.k / 1.12, 2))

        def px(n: float) -> int:
            return round(n * self.k)

        slate, thick = D.colour(SCHEME, "faded"), D.BORDER["thick"]
        rt, rs = D.radius("tiny"), D.radius("small")
        self.setStyleSheet(
            f"""
#assemblyinner QLabel#words {{ font-size: {px(17)}px; }}
#superhead {{ font-size: {px(16)}px; font-weight: bold; color: {AMBER}; }}
#repeat {{ font-size: {px(16)}px; padding: {D.space(1)}px; }}
#found {{ font-size: {px(15)}px; color: {FLAG}; }}
#count {{ font-size: {px(13)}px; color: {DIM}; }}
QPlainTextEdit#pointedit {{ font-size: {px(17)}px; border: {thick}px solid {AMBER}; }}
QFrame#stripe {{ background: {D.rgba(slate, 70)}; border-radius: {rt}px; }}
QFrame#stripe QToolButton {{ font-size: {px(13)}px; min-width: {px(18)}px; }}
QFrame#cursorrow QLabel#words {{ color: {AMBER}; }}
QFrame#point[at="true"] {{ background: {D.rgba(slate, 60)}; border-radius: {rs}px; }}
QFrame#point[marked="true"] {{ background: {D.rgba(AMBER, 45)}; border-radius: {rs}px; }}
QFrame#point[dragged="true"] {{ background: {D.rgba(AMBER, 90)}; }}
QFrame#point[flagged="true"] QLabel#words {{ color: {FLAG}; }}
QFrame#dropline {{ background: {AMBER}; }}
"""
        )
        if step:
            self.folder.keep_type_size(self.k)
        self.list.show_statement(self.s, self.k)
        self.zoomed.emit(self.k)

    def zoom_reset(self) -> None:
        self.k = 1.0
        self.zoom(0)
        self.folder.keep_type_size(self.k)

    # ---- a click: an editable box round the point
    def _clicked(self, i: int) -> None:
        self.s.put(i)
        self._update()
        self.edit_point(i)

    def edit_point(self, i: int) -> None:
        self.close_editor(commit=True)
        row = self.list.row_of(i)
        if row is None:
            return
        self.list.inner.layout().activate()  # the rows just drawn: their places are known
        ed = QtWidgets.QPlainTextEdit(self.list.inner)
        ed.setObjectName("pointedit")
        ed.setPlainText(self.s.points[i].text)
        ed.moveCursor(QtGui.QTextCursor.MoveOperation.End)
        g = row.words.geometry().translated(row.pos())
        ed.setGeometry(
            g.x() - 4, g.y() - 4, max(g.width(), 200), max(g.height() + 12, round(60 * self.k))
        )
        ed.setToolTip("Enter: keep  ·  Shift+Enter: new line  ·  Esc: leave it as it was")
        ed.installEventFilter(self)
        ed.point = i  # type: ignore[attr-defined]
        ed.show()
        ed.raise_()
        ed.setFocus()
        self.editor = ed

    def close_editor(self, commit: bool) -> None:
        ed, self.editor = self.editor, None
        if ed is None:
            return
        ed.removeEventFilter(self)
        if commit:
            i, text = ed.point, ed.toPlainText()  # type: ignore[attr-defined]
            p = self.s.points[i] if 0 <= i < len(self.s.points) else None
            if p is not None and text.strip() and text.strip() != p.text:
                if p.flag:
                    self.exceptions.log("settled: edited", p.flag, text.strip())
                    self.s.settle_flag(i)
                self.s.edit(i, text)
        ed.hide()
        ed.deleteLater()
        self._update()
        self.editor_closed()

    def eventFilter(self, obj, e) -> bool:  # noqa: N802 - Qt override
        if obj is self.editor:
            if e.type() == QtCore.QEvent.Type.KeyPress:
                if e.key() == Qt.Key.Key_Escape:
                    self.close_editor(commit=False)
                    return True
                enter = e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter)
                if enter and not e.modifiers() & Qt.KeyboardModifier.ShiftModifier:
                    self.close_editor(commit=True)
                    return True
            elif e.type() == QtCore.QEvent.Type.FocusOut:
                QtCore.QTimer.singleShot(
                    0, self, lambda: self.editor is obj and self.close_editor(commit=True)
                )
        return False

    # ---- undo (Ctrl+Z) and redo (Ctrl+Shift+Z, Ctrl+Y)
    def undo_step(self, back: bool = True) -> bool:
        snap = self.undo.undo() if back else self.undo.redo()
        if snap is None:
            return False
        self.s = Statement.from_json(snap)
        self._update()
        return True

    # ---- words and keys
    def take(self, words: str, spoken: bool) -> list[Op]:
        return self.take_ops(parse(words), spoken)

    def take_ops(self, ops: list[Op], spoken: bool) -> list[Op]:
        self.s.apply(ops, spoken=spoken)
        for op in ops:
            if op.flag:
                self.exceptions.log("maybe a command", op.flag, op.text)
        self._update()
        return ops

    def key(self, e: QtGui.QKeyEvent, box_empty: bool) -> bool:
        """Structure keys from the text box; True when used. With rows marked, indent, outdent,
        Delete and Alt+Up/Down act on them all."""
        k, mods = e.key(), e.modifiers()
        marked = [p.id for p in self.s.points if p.id in self.list.marked]
        cur = self.s.current()
        on = marked or ([cur.id] if cur else [])
        alt = mods & Qt.KeyboardModifier.AltModifier
        if k == Qt.Key.Key_Backtab or (
            k == Qt.Key.Key_Tab and mods & Qt.KeyboardModifier.ShiftModifier
        ):
            self.s.outdent_many(on) if (box_empty or marked) else self.s.untab()
        elif k == Qt.Key.Key_Tab:
            self.s.indent_many(on) if (box_empty or marked) else self.s.tab()
        elif k in (Qt.Key.Key_Up, Qt.Key.Key_Down) and alt:
            self.s.shift_many(on, -1 if k == Qt.Key.Key_Up else 1)
        elif k in (Qt.Key.Key_Up, Qt.Key.Key_Down) and box_empty:
            self.s.put(self.s.at + (-1 if k == Qt.Key.Key_Up else 1))
        elif k == Qt.Key.Key_Delete and (box_empty or marked):
            self.s.delete_many(on)
        elif k == Qt.Key.Key_Home and box_empty:
            self.s.to_start()
        elif k == Qt.Key.Key_End and box_empty:
            self.s.to_end()
        else:
            return False
        self._update()
        return True

    def keys_line(self) -> str:
        n = len(self.list.marked)
        return f"next point: level {self.s.depth + 1}" + (f" · {n} selected" if n else "")

    # ---- the list
    def _do(self, change: Callable[[], object]) -> None:
        change()
        self._update()

    def _cursor_to(self, after: str | None) -> None:
        self.s.put(self.s.index(after) if after else -1)
        self._update()

    def _menu(self, i: int, at: QtCore.QPoint) -> None:
        p = self.s.points[i]
        m = QtWidgets.QMenu(self)
        if p.flag:
            m.addAction("It is text - keep it").triggered.connect(lambda: self.settle(i, "text"))
            m.addAction("It was a command - apply it").triggered.connect(
                lambda: self.settle(i, "command")
            )
            m.addSeparator()
        ids = self.list.acting(p.id)
        m.addAction("Indent").triggered.connect(lambda: self._do(lambda: self.s.indent_many(ids)))
        m.addAction("Outdent").triggered.connect(lambda: self._do(lambda: self.s.outdent_many(ids)))
        m.addAction("Delete").triggered.connect(lambda: self._do(lambda: self.s.delete_many(ids)))
        m.exec(at)

    def settle(self, i: int, how: str) -> None:
        """The person decides what the rule could not; logged, so a kind that keeps coming can
        become a rule."""
        flag = self.s.settle_as(i, how)
        if flag:
            self.exceptions.log(f"settled: {how}", flag, self.s.points[i].text)
        self._update()

    # ---- out
    def send(self) -> None:
        found = check(self.s)
        if not self.s.points:
            self.found.setText("Nothing to send yet.")
            self.found.show()
            return
        if found and not self.anyway:
            where = "  ·  ".join(
                (f"{f.point + 1}: " if f.point >= 0 else "") + f.text for f in found
            )
            self.found.setText(f"Before sending:  {where}   (Send again to send anyway)")
            self.found.show()
            self.anyway = True
            self.send_b.setText("Send anyway ▶")
            return
        md = self.s.markdown()
        QtWidgets.QApplication.clipboard().setText(md)
        self.sent.emit(md)
        self.clear()

    def clear(self) -> None:
        self.s = Statement()
        self.list.marked.clear()
        self._update()

    def _update(self) -> None:
        self.undo.seen(self.s.to_json())
        self.anyway = False
        self.send_b.setText("Send ▶")
        self.found.hide()
        self.list.show_statement(self.s, self.k)
        n = len(self.s.points)
        self.count.setText(f"{n} point{'s' if n != 1 else ''} · {self.keys_line()}")
        self.folder.keep(self.s)
        self.changed.emit()

    def read_repeat_back(self) -> None:
        path = self.folder.repeat_back
        if path.exists() and str(path) not in self.watch.files():
            self.watch.addPath(str(path))
        text = self.folder.repeat_back_text()
        self.repeat.setText(text.strip() or "**Ready.**")
        shown = bool(text.strip())
        if shown != self.right.isVisibleTo(self) or not self._repeat_once:
            self._repeat_once = True
            self.right.setVisible(shown)  # room for the repeat-back only once there is one
            self.repeat_shown.emit(shown)

    @property
    def repeat_back_shown(self) -> bool:
        return self.right.isVisibleTo(self)


__all__ = ["Assembly", "SuperPanels"]
