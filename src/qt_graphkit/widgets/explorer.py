"""The Explorer panel: the repositories and folders, one card open.

``ExplorerPanel`` draws ``graphkit_core.explorer.view.View`` and says what the person did:
``acted(what, args)``, which a host gives to ``graphkit_core.explorer.state.Explorer.do``. There is
no rule and no git here.

A row whose content is the same is not touched, so the scroll position, the focused row and the
text being typed stay as they are when the view is drawn again.
"""

from __future__ import annotations

from collections.abc import Sequence

from graphkit_core.explorer.view import Act, CardView, Row, View
from graphkit_core.mwidget import design as D

from qt_graphkit._qt import Qt, QtCore, QtGui, QtWidgets, Signal
from qt_graphkit.widgets.explorer_foot import Foot, Footed
from qt_graphkit.widgets.explorer_row import ENTER, KINDS, LineRow, Look, swatch_icon, words
from qt_graphkit.widgets.look import wear_icon

AT_ONCE = 50  # new rows made in one go: the rest a moment later, so that nothing stands still
TYPING = (QtWidgets.QLineEdit, QtWidgets.QTextEdit, QtWidgets.QPlainTextEdit)


def is_typing(w: QtWidgets.QWidget | None) -> bool:
    """Whether Space belongs to what has the focus: a text that can be written in, or a button."""
    if isinstance(w, QtWidgets.QAbstractButton | QtWidgets.QAbstractSpinBox):
        return True
    if isinstance(w, QtWidgets.QComboBox):
        return True
    return isinstance(w, TYPING) and not w.isReadOnly()


class Card(QtWidgets.QFrame):
    """One root: its stripe, its line, and what it holds while it is open."""

    def __init__(self, panel: ExplorerPanel, card: CardView) -> None:
        super().__init__()
        self.panel, self.card = panel, None
        self.lines = QtWidgets.QVBoxLayout(self)
        gap = D.space(0)
        self.lines.setContentsMargins(gap + D.space(1), gap, gap, gap)
        self.lines.setSpacing(D.BORDER["thick"])
        self.rows: dict[str, QtWidgets.QWidget] = {}
        self.head: LineRow | None = None
        self.show_card(card)

    def show_card(self, card: CardView) -> None:
        if card == self.card and all(w.look == self.panel.look for w in self.rows.values()):
            return
        self.card = card
        keys = {r.key for r in (card.head, *card.rows)}
        for key in [k for k in self.rows if k not in keys]:
            self._drop(key)
        self._fill()

    def _fill(self) -> None:
        made = 0
        for i, row in enumerate((self.card.head, *self.card.rows)):
            w = self.rows.get(row.key)
            kind = KINDS.get(row.kind, LineRow)
            if w is not None and type(w) is not kind:
                self._drop(row.key)
                w = None
            if w is None:
                if made == AT_ONCE:
                    QtCore.QTimer.singleShot(0, self, self._fill)
                    break
                made += 1
                w = self.rows[row.key] = self.panel.make_row(row)
                self.lines.insertWidget(i, w)
                w.show()
            else:
                if w.row != row or w.look != self.panel.look:
                    w.show_row(row, self.panel.look)
                if self.lines.indexOf(w) != i:
                    self.lines.insertWidget(i, w)
        self.head = self.rows[self.card.head.key]
        self.update()

    def _drop(self, key: str) -> None:
        w = self.rows.pop(key)
        self.lines.removeWidget(w)
        w.hide()
        w.deleteLater()

    def paintEvent(self, _event) -> None:  # noqa: N802 - Qt override
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        look, card, thin = self.panel.look, self.card, D.BORDER["thin"]
        r, line = D.radius("medium"), QtCore.QRectF(self.rect()).adjusted(thin, thin, -thin, -thin)
        if card.grey:
            p.setOpacity(D.ATTENTION_LOOK["low"].opacity)
        p.setPen(QtGui.QPen(look.colour("accent" if card.active else "border"), thin))
        p.setBrush(look.colour("surface" if card.open else "surface-raised"))
        p.drawRoundedRect(line, r, r)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QtGui.QColor(card.colour))
        gap, small = D.space(0), D.radius("tiny")
        p.drawRoundedRect(QtCore.QRectF(gap, gap, gap, self.height() - 2 * gap), small, small)


class ExplorerPanel(QtWidgets.QScrollArea):
    acted = Signal(str, tuple)  # what, its arguments: for ``Explorer.do``
    look_wanted = Signal(object, object)  # a FileRow, and the row's place on the screen
    opened = Signal(str)  # another card is open, or none

    def __init__(self, parent: QtWidgets.QWidget | None = None) -> None:
        super().__init__(parent)
        self.look = Look()
        self.view: View | None = None
        self.cards: dict[str, Card] = {}
        self._aim: LineRow | None = None  # the row under the mouse, unless a key moved on since
        self._mouse = QtCore.QPoint()
        self._filtering = False
        self.setWidgetResizable(True)
        self.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        inner = QtWidgets.QWidget()
        inner.setObjectName("mpanel-inner")
        self.setWidget(inner)
        self.column = QtWidgets.QVBoxLayout(inner)
        gap = D.space(0)
        self.column.setContentsMargins(gap, gap, gap, gap)
        self.column.setSpacing(gap)
        self.note = QtWidgets.QLabel()
        self.note.setTextFormat(Qt.TextFormat.PlainText)
        self.note.setWordWrap(True)
        self.note.hide()
        self.column.addWidget(self.note)
        self.add: LineRow | None = None
        self.column.addStretch(1)
        self.controls = self._make_controls()
        self.foot = Foot(self)  # a host puts it under the panel (``with_foot``)

    def _make_controls(self) -> QtWidgets.QWidget:
        """For the panel's title row."""
        bar = QtWidgets.QWidget()
        line = QtWidgets.QHBoxLayout(bar)
        line.setContentsMargins(0, 0, 0, 0)
        line.addStretch(1)
        for sign, tip, what in (
            ("↻", "Read every repository again", "refresh"),
            ("⇡", "Fold the open card's parts", "fold-all"),
        ):
            b = QtWidgets.QToolButton()
            b.setObjectName("mpanel-button")
            b.setText(sign)
            wear_icon(b)
            b.setToolTip(tip)
            b.setAccessibleName(tip)
            b.clicked.connect(lambda _=False, w=what: self.acted.emit(w, ()))
            line.addWidget(b)
        return bar

    def set_look(self, scheme: str, base_px: int) -> None:
        look = Look(D.scheme_of(scheme), base_px)
        if look != self.look:
            self.look = look
            if self.view is not None:
                self.show_view(self.view)
            self.foot.show_sections(self.foot.views)

    def with_foot(self) -> QtWidgets.QWidget:
        """The panel over its fixed sections, as one widget for a host's panel."""
        return Footed(self)

    # ---- drawing ---------------------------------------------------------------------------------
    def make_row(self, row: Row) -> QtWidgets.QWidget:
        kind = KINDS.get(row.kind, LineRow)
        w = kind(row, self.look)
        w.acted.connect(self._act)
        if isinstance(w, LineRow):
            w.pointed.connect(self._pointed)
            w.left.connect(self._unpointed)
            w.keyed.connect(self._key)
            w.menu_wanted.connect(self._menu)
        else:
            w.typed.connect(self._typed)
        return w

    def show_view(self, view: View) -> None:
        """Draws what is different; from a row that is gone, the focus goes to its neighbour."""
        was_open = next((c.root for c in self.view.cards if c.open), "") if self.view else ""
        self.view = view
        before = self.line_rows()
        focused = next((w for w in before if w.hasFocus()), None)
        entries = {k for c in self.cards.values() for k, w in c.rows.items() if self._entry(w)}
        within = self.isAncestorOf(self.focusWidget()) if self.focusWidget() else False
        self.setUpdatesEnabled(False)
        try:
            self._draw(view)
        finally:
            self.setUpdatesEnabled(True)
        rows = self.line_rows()
        if focused is not None and focused not in rows and rows:
            self._neighbour(before, focused, rows).setFocus()
        for card in self.cards.values():
            for key, w in card.rows.items():
                if self._entry(w) and key not in entries:  # a box that opened: type there
                    w.edit.setFocus()
        gone = entries - {k for c in self.cards.values() for k in c.rows}
        if gone and within and rows and not is_typing(self.focusWidget()):
            self._to(next((w for w in rows if w.hasFocus()), rows[0]))
        now = next((c.root for c in view.cards if c.open), "")
        if now != was_open:
            self.opened.emit(now)

    @staticmethod
    def _neighbour(before: list[LineRow], gone: LineRow, rows: list[LineRow]) -> LineRow:
        """The nearest row still there: the next in the same list, else the one before it there,
        else the next of all."""
        at = before.index(gone)
        near = [w for w in (*before[at + 1 :], *reversed(before[:at])) if w in rows]
        part = gone.row.key.split("|")[:2]
        same = (w for w in near if w.row.key.split("|")[:2] == part)
        return next(same, near[0] if near else rows[0])

    @staticmethod
    def _entry(w: QtWidgets.QWidget) -> bool:
        return w.row.kind == "entry"

    def _draw(self, view: View) -> None:
        self.note.setText(view.note)
        self.note.setVisible(bool(view.note))
        self.note.setStyleSheet(f"color: {self.look.colour('warn').name()};")
        roots = {c.root for c in view.cards}
        for root in [r for r in self.cards if r not in roots]:
            card = self.cards.pop(root)
            self.column.removeWidget(card)
            card.hide()
            card.deleteLater()
        for i, c in enumerate(view.cards, 1):
            card = self.cards.get(c.root)
            if card is None:
                card = self.cards[c.root] = Card(self, c)
                self.column.insertWidget(i, card)
            else:
                card.show_card(c)
                if self.column.indexOf(card) != i:
                    self.column.insertWidget(i, card)
        if self.add is None:
            self.add = self.make_row(view.add)
            self.column.insertWidget(len(view.cards) + 1, self.add)
        elif self.add.row != view.add or self.add.look != self.look:
            self.add.show_row(view.add, self.look)

    def line_rows(self) -> list[LineRow]:
        """Every row the keys go through, from the top."""
        out = self.foot.line_rows(leads=True)
        for c in self.view.cards if self.view is not None else ():
            card = self.cards.get(c.root)
            if card is not None and card.card is not None:
                some = (card.rows.get(r.key) for r in (card.card.head, *card.card.rows))
                out += [w for w in some if isinstance(w, LineRow)]
        if self.add is not None:
            out.append(self.add)
        return out + self.foot.line_rows()

    def row(self, key: str) -> QtWidgets.QWidget | None:
        holders = (*self.cards.values(), *self.foot.sections.values())
        return next((c.rows[key] for c in holders if key in c.rows), None)

    def keys(self) -> list[str]:
        """Of every row there is now."""
        return [k for c in (*self.cards.values(), *self.foot.sections.values()) for k in c.rows]

    def bring(self, w: QtWidgets.QWidget) -> None:
        """Scrolls to a row, and leaves the keyboard where it is."""
        if not self.foot.reveal(w):
            self.ensureWidgetVisible(w, 0, D.space(3))

    # ---- what the person does ------------------------------------------------------------------
    def _act(self, act: Act | None) -> None:
        if act is not None and act.on and act.what:
            self.acted.emit(act.what, act.args)

    def _typed(self, w, text: str) -> None:
        card = next(root for root, c in self.cards.items() if w in c.rows.values())
        self.acted.emit(w.row.typed, (card, text))

    def _to(self, row: LineRow) -> None:
        self._aim = None
        row.setFocus(Qt.FocusReason.OtherFocusReason)
        self.bring(row)

    def focusInEvent(self, event) -> None:  # noqa: N802 - Qt override
        """The Tab key comes to the panel as one stop: on the open card, or the first one."""
        super().focusInEvent(event)
        rows = self.line_rows()
        heads = [c.head for c in self.cards.values() if c.card is not None and c.card.open]
        if rows:
            self._to(heads[0] if heads else rows[0])

    @staticmethod
    def _with_key(row: Row, key: str) -> Act | None:
        return next((a for a in row.acts if a.key == key), None)

    def _key(self, w: LineRow, event) -> None:
        key, row = event.key(), w.row
        ctrl = bool(event.modifiers() & Qt.KeyboardModifier.ControlModifier)
        shift = bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier)
        rows = self.line_rows()
        at = rows.index(w) if w in rows else 0
        if key == Qt.Key.Key_Menu or (key == Qt.Key.Key_F10 and shift):
            self._menu(w, w.mapToGlobal(QtCore.QPoint(D.space(3), w.height())))
        elif ctrl and key == Qt.Key.Key_F:
            self._act(self._find_act(w))
        elif ctrl and key in ENTER:
            self._act(self._with_key(row, "open"))
        elif ctrl:
            event.ignore()
        elif key == Qt.Key.Key_Up:
            self._to(rows[max(at - 1, 0)])
        elif key == Qt.Key.Key_Down:
            self._to(rows[min(at + 1, len(rows) - 1)])
        elif key == Qt.Key.Key_Home:
            self._to(rows[0])
        elif key == Qt.Key.Key_End:
            self._to(rows[-1])
        elif key == Qt.Key.Key_Right:
            if row.arrow is False:
                self._act(row.fold or row.click)
            elif row.arrow:
                self._to(rows[min(at + 1, len(rows) - 1)])
        elif key == Qt.Key.Key_Left:
            if row.arrow:
                self._act(row.fold or row.click)
            else:
                self._to(self._above(rows, at))
        elif key in ENTER:
            self._act(row.enter or row.click)
        elif event.text() in ("+", "-"):
            self._act(self._with_key(row, event.text()))
        else:
            event.ignore()

    @staticmethod
    def _above(rows: Sequence[LineRow], at: int) -> LineRow:
        """What a row is folded into: the open row above it that is less deep."""
        depth = rows[at].row.depth
        for w in reversed(rows[:at]):
            if w.row.arrow and w.row.depth < max(depth, 1):
                return w
        return rows[at]

    def _find_act(self, w: LineRow) -> Act | None:
        card = next((c for c in self.cards.values() if w in c.rows.values()), None)
        rows = card.card.rows if card is not None else ()
        return next((a for r in rows if (a := self._with_key(r, "find")) is not None), None)

    # ---- the menu
    def menu_for(self, w: LineRow) -> QtWidgets.QMenu | None:
        if not any(w.row.menu):
            return None
        menu = QtWidgets.QMenu(self)
        menu.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        menu.setStyleSheet(D.app_qss(self.look.scheme, base_px=self.look.base_px))
        self._fill(menu, w.row.menu)
        if w.row.look is not None:
            look = QtGui.QAction("Look inside (Space)", menu)
            look.triggered.connect(lambda _=False: self._look_at(w))
            some = menu.actions()
            menu.insertAction(some[1] if len(some) > 1 else None, look)
        return menu

    def _fill(self, menu: QtWidgets.QMenu, acts: Sequence[Act | None]) -> None:
        for act in acts:
            if act is None:
                menu.addSeparator()
            elif act.menu:
                self._fill(menu.addMenu(words(act.text)), act.menu)
            else:
                one = menu.addAction(words(act.label or act.text))
                one.setEnabled(act.on)
                if act.colour:
                    one.setIcon(swatch_icon(act.colour, self.look))
                one.triggered.connect(lambda _=False, a=act: self._act(a))

    def _menu(self, w: LineRow, at: QtCore.QPoint) -> None:
        menu = self.menu_for(w)
        if menu is not None:
            menu.popup(at)

    # ---- Space looks inside
    def _pointed(self, w: LineRow) -> None:
        now = QtGui.QCursor.pos()
        if now != self._mouse:  # the mouse moved, and not the rows under it
            self._mouse, self._aim = now, w
        self._filter(True)

    def _unpointed(self, w: LineRow) -> None:
        if self._aim is w:
            self._aim = None
            self._filter(False)

    def _filter(self, on: bool) -> None:
        """While the mouse is on a row, Space is for it, wherever the focus is."""
        app = QtWidgets.QApplication.instance()
        if on and not self._filtering:
            app.installEventFilter(self)
        elif not on and self._filtering:
            app.removeEventFilter(self)
        self._filtering = on

    def eventFilter(self, obj, event) -> bool:  # noqa: N802 - Qt override
        if (
            event.type() == QtCore.QEvent.Type.KeyPress
            and event.key() == Qt.Key.Key_Space
            and isinstance(obj, QtWidgets.QWidget)
            and self._space(event)
        ):
            return True
        return super().eventFilter(obj, event)

    def keyPressEvent(self, event) -> None:  # noqa: N802 - Qt override
        """What a row did not use: Space, for the row that has the focus."""
        if event.key() == Qt.Key.Key_Space and self._space(event):
            return
        super().keyPressEvent(event)

    def _space(self, event) -> bool:
        if event.modifiers() != Qt.KeyboardModifier.NoModifier or not self.isVisible():
            return False
        if is_typing(QtWidgets.QApplication.focusWidget()):
            return False
        w = self._aim if self._aim in self.line_rows() else None
        if w is None or w.row.look is None:
            w = next((x for x in self.line_rows() if x.hasFocus()), None)
        if w is None or w.row.look is None:
            return False
        self._look_at(w)
        return True

    def _look_at(self, w: LineRow) -> None:
        place = QtCore.QRect(w.mapToGlobal(QtCore.QPoint(0, 0)), w.size())
        self.look_wanted.emit(w.row.look, place)

    def hideEvent(self, event) -> None:  # noqa: N802 - Qt override
        self._aim = None
        self._filter(False)
        super().hideEvent(event)
