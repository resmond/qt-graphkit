"""``Accordion``: a panel's lists that fold to one title line once something is picked (D46).

The rule and the titles' words are ``graphkit_core.fold``; here is what a click, a key or a change
of focus means for it, and the drawing. A host adds each level with its list and what belongs to
the list, tells what is picked (``put``), and gives the room that comes free to its page
(``changed``).

A pick counts as done on a click, on Enter, or when the focus leaves the level; never while the
mouse button is down, and not for an arrow key on its way through the list. A pick by the program
(an agent, a node's menu, the next one after a verdict) is done at once. Ctrl or Shift with the
click: more may be picked, so the list waits.
"""

from __future__ import annotations

from dataclasses import dataclass

from graphkit_core.components.levels import FOLD, Shown, level_of
from graphkit_core.fold import Levels, Title

from qt_graphkit._qt import Qt, QtCore, QtGui, QtWidgets, Signal

OPEN, FOLDED = "▾", "▸"
GAP = 10
MAX = 16777215  # QWIDGETSIZE_MAX
_MOVES = (
    Qt.Key.Key_Up,
    Qt.Key.Key_Down,
    Qt.Key.Key_PageUp,
    Qt.Key.Key_PageDown,
    Qt.Key.Key_Home,
    Qt.Key.Key_End,
    Qt.Key.Key_Space,
)
_ENTER = (Qt.Key.Key_Return, Qt.Key.Key_Enter)


class TitleLine(QtWidgets.QAbstractButton):
    """A level's title: a click, Space or Enter opens the level or folds it."""

    def __init__(self) -> None:
        super().__init__()
        self.title, self.open = Title(""), True
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        policy = QtWidgets.QSizePolicy.Policy
        self.setSizePolicy(policy.Expanding, policy.Fixed)

    def show_title(self, title: Title, is_open: bool) -> None:
        self.title, self.open = title, is_open
        self.setText(title.words)
        does = "Click to fold the list" if is_open else "Click to open the list"
        self.setToolTip(f"{title.words}\n{does}")
        self.setAccessibleName(title.words)
        self.update()

    def sizeHint(self) -> QtCore.QSize:  # noqa: N802 - Qt override
        m = self.fontMetrics()
        return QtCore.QSize(24 * m.averageCharWidth(), m.height() + 10)

    def minimumSizeHint(self) -> QtCore.QSize:  # noqa: N802 - Qt override
        return QtCore.QSize(12 * self.fontMetrics().averageCharWidth(), self.sizeHint().height())

    def parts(self, width: int) -> list[tuple[str, int, int, bool]]:
        """What is drawn in ``width``: text, x, width, bold. The name gives way, at its front."""
        bold = QtGui.QFont(self.font())
        bold.setBold(True)
        plain, strong = self.fontMetrics(), QtGui.QFontMetrics(bold)
        x, out = 6, []
        mark = OPEN if self.open else FOLDED
        for text in (mark, self.title.what):
            wide = plain.horizontalAdvance(text)
            out.append((text, x, wide, False))
            x += wide + GAP
        facts = [(f, plain.horizontalAdvance(f)) for f in self.title.facts]
        room = width - x - sum(w + GAP for _, w in facts) - 6
        cut = Qt.TextElideMode.ElideLeft
        name = strong.elidedText(self.title.name, cut, max(room, 0))
        wide = strong.horizontalAdvance(name)
        if name:
            out.append((name, x, wide, True))
            x += wide + GAP
        for text, w in facts:
            out.append((text, x, w, False))
            x += w + GAP
        return out

    def paintEvent(self, _event) -> None:  # noqa: N802 - Qt override
        p = QtGui.QPainter(self)
        look, role = self.palette(), QtGui.QPalette.ColorRole
        line = self.rect().adjusted(0, 0, -1, -1)
        back = look.color(role.Button)
        if self.underMouse():
            back = back.lighter(120) if back.lightness() < 128 else back.darker(106)
        p.setPen(look.color(role.Highlight) if self.hasFocus() else look.color(role.Mid))
        p.setBrush(back)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        p.drawRoundedRect(QtCore.QRectF(line).adjusted(0.5, 0.5, -0.5, -0.5), 4, 4)
        p.setPen(look.color(role.ButtonText))
        for text, x, wide, strong in self.parts(self.width()):
            font = QtGui.QFont(self.font())
            font.setBold(strong)
            p.setFont(font)
            place = QtCore.QRect(x, 0, wide + 2, self.height())
            p.drawText(place, int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft), text)

    def enterEvent(self, event) -> None:  # noqa: N802 - Qt override
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802 - Qt override
        self.update()
        super().leaveEvent(event)

    def keyPressEvent(self, event) -> None:  # noqa: N802 - Qt override
        if event.key() in _ENTER:
            self.click()
        else:
            super().keyPressEvent(event)


def _holds(body: QtWidgets.QWidget, w: QtWidgets.QWidget | None) -> bool:
    return w is not None and (body is w or body.isAncestorOf(w))


@dataclass
class _Level:
    name: str
    box: QtWidgets.QWidget  # the line and the body
    line: TitleLine
    body: QtWidgets.QWidget
    rows: QtWidgets.QAbstractItemView


class Accordion(QtCore.QObject):
    changed = Signal()  # another level is open, or none: the host shares out the height

    def __init__(self, names, parent: QtWidgets.QWidget) -> None:
        super().__init__(parent)
        self.levels = Levels(names)
        self._all: dict[str, _Level] = {}
        self._hand = ""  # the level the person is picking at: not done yet
        self._folded_at = QtCore.QElapsedTimer()
        self._wait = QtCore.QTimer(self)
        self._wait.setSingleShot(True)
        self._wait.setInterval(30)
        self._wait.timeout.connect(self._left)
        QtWidgets.QApplication.instance().focusChanged.connect(self._focus)

    def add(
        self,
        name: str,
        rows: QtWidgets.QAbstractItemView,
        body: QtWidgets.QWidget,
        beside: tuple[QtWidgets.QWidget, ...] = (),
    ) -> QtWidgets.QWidget:
        """The level ``name``: ``body`` holds ``rows`` and folds under a title line; ``beside`` that
        line stand things that stay. Gives the widget to put in the panel."""
        box, line = QtWidgets.QWidget(), TitleLine()
        column = QtWidgets.QVBoxLayout(box)
        column.setContentsMargins(0, 0, 0, 0)
        top = QtWidgets.QHBoxLayout()
        top.addWidget(line, 1)
        for w in beside:
            top.addWidget(w)
        column.addLayout(top)
        column.addWidget(body, 1)
        self._all[name] = _Level(name, box, line, body, rows)
        line.clicked.connect(lambda _=False: self.press(name))
        for w in (rows, rows.viewport(), line):
            w.installEventFilter(self)
        self._draw()
        return box

    def showing(self, name: str) -> Shown:
        """How much of a list shows now, in the one set of words."""
        return level_of(FOLD, "open" if self.levels.open == name else "folded")

    def line(self, name: str) -> TitleLine:
        return self._all[name].line

    # ---- what the host tells -----------------------------------------------------------------
    def put(self, name: str, picked: bool, title: Title) -> None:
        """What is picked at ``name`` now, and its title."""
        was = self.levels.open
        self.levels.put(name, picked)
        self.line(name).show_title(title, self.levels.open == name)
        self._after(was)

    def picked(self, name: str) -> None:
        """Another row is picked: done, unless the person's hand is still at it."""
        if self._hand != name:
            self.done(name)

    def done(self, name: str) -> None:
        self._hand = ""
        was = self.levels.open
        self.levels.done(name)
        self._after(was)

    def press(self, name: str) -> None:
        self._hand = ""
        was = self.levels.open
        self.levels.press(name)
        self._after(was)

    # ---- for the guided display --------------------------------------------------------------
    def _of(self, widget: QtWidgets.QWidget) -> _Level | None:
        return next((v for v in self._all.values() if _holds(v.body, widget)), None)

    def folds(self, widget: QtWidgets.QWidget) -> bool:
        """``widget`` is in a folded list that ``bring`` can open now."""
        level = self._of(widget)
        return (
            level is not None
            and self.levels.open != level.name
            and self.levels.may_open(level.name)
            and level.line.isVisible()
            and (widget is level.body or widget.isVisibleTo(level.body))
        )

    def bring(self, widget: QtWidgets.QWidget) -> None:
        """Open the list ``widget`` is in."""
        if self.folds(widget):
            was = self.levels.open
            self.levels.show(self._of(widget).name)
            self._after(was)

    def finish(self, widget: QtWidgets.QWidget) -> None:
        """A row of ``widget`` was picked for the person."""
        if (level := self._of(widget)) is not None:
            self.done(level.name)

    # ---- the person's hand -------------------------------------------------------------------
    def eventFilter(self, obj, event) -> bool:  # noqa: N802 - Qt override
        types, kind = QtCore.QEvent.Type, event.type()
        level = next(
            (v for v in self._all.values() if obj in (v.rows, v.rows.viewport(), v.line)), None
        )
        if level is None:
            return False
        if obj is level.line:
            if kind == types.FontChange:
                QtCore.QTimer.singleShot(0, self, self._draw)
            elif kind == types.KeyPress and event.key() == Qt.Key.Key_Escape:
                return self._back()
            return kind == types.MouseButtonDblClick and self._just_folded()
        if kind == types.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
            self._hand = level.name
        elif kind == types.MouseButtonDblClick and self._just_folded():
            return True  # the second half of the click that opened this list
        elif kind == types.MouseButtonRelease and self._hand == level.name:
            more = Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier
            on_row = level.rows.indexAt(event.position().toPoint()).isValid()
            if not event.modifiers() & more and on_row:  # the list hears of it first
                QtCore.QTimer.singleShot(0, self, lambda: self._clicked(level.name))
        elif kind == types.KeyPress and obj is level.rows:
            if event.key() in _ENTER:
                self.done(level.name)
                return True
            if event.key() == Qt.Key.Key_Escape:
                return self._back()
            if event.key() in _MOVES or event.text().strip():  # a letter goes to a row too
                self._hand = level.name
        return False

    def _clicked(self, name: str) -> None:
        if self._hand == name:
            self.done(name)

    def _back(self) -> bool:
        was = self.levels.open
        self._hand = ""
        gone = self.levels.back()
        self._after(was)
        return gone

    def _just_folded(self) -> bool:
        wait = QtWidgets.QApplication.doubleClickInterval()
        return self._folded_at.isValid() and self._folded_at.elapsed() < wait

    def _focus(self, _old, new) -> None:
        if self._hand and new is not None and new is not self._all[self._hand].rows:
            self._wait.start()

    def _left(self) -> None:
        """The focus is somewhere else. What was pressed there comes first: nothing moves under a
        pressed mouse."""
        if QtWidgets.QApplication.mouseButtons() != Qt.MouseButton.NoButton:
            self._wait.start()
            return
        if not self._hand:
            return
        now, body = QtWidgets.QApplication.focusWidget(), self._all[self._hand].body
        popup = QtWidgets.QApplication.activePopupWidget()
        if popup is None and now is not None and not _holds(body, now):
            self.done(self._hand)

    # ---- drawing -----------------------------------------------------------------------------
    def _after(self, was: str | None) -> None:
        now = self.levels.open
        if now == was:
            return
        self._folded_at.start()
        left = self._all.get(was) if was else None
        focus = QtWidgets.QApplication.focusWidget()
        had = left is not None and _holds(left.body, focus)
        self._draw()
        if now is not None:
            rows = self._all[now].rows
            if (at := rows.currentIndex()).isValid():
                rows.scrollTo(at)
        if had:  # the keys go on where the eyes go
            (self._all[now].rows if now is not None else left.line).setFocus()
        self.changed.emit()

    def _draw(self) -> None:
        for v in self._all.values():
            is_open = self.levels.open == v.name
            v.line.show_title(v.line.title, is_open)
            v.body.setVisible(is_open)
            v.box.setMaximumHeight(MAX if is_open else v.box.layout().sizeHint().height())
