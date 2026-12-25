"""The Explorer's rows: one widget per row of ``graphkit_core.explorer.view``, drawn from it.

``LineRow`` is painted, not made of labels, so a folder of some hundred files opens at once; its
buttons are made when the pointer or the focus comes to it. ``StripRow`` holds a question or a
refusal, ``ButtonsRow`` git's buttons, ``BoxRow`` the commit message and ``EntryRow`` one line of
text. Each says what the person did with ``acted``; none knows what it means.
"""

from __future__ import annotations

import html
from collections.abc import Sequence
from dataclasses import dataclass

from graphkit_core.explorer import view as V
from graphkit_core.explorer.view import Act, Row, Text
from graphkit_core.mwidget import design as D
from graphkit_core.perspective.palette import palette

from qt_graphkit._qt import Qt, QtCore, QtGui, QtWidgets, Signal

OPEN, FOLDED = "▾", "▸"
ENTER = (Qt.Key.Key_Return, Qt.Key.Key_Enter)
BOX_LINES = 3
# what an icon's colour says; the letters say the rest
_TINT = {
    "src": "working", "tests": "ok", "folder": "text-dim", "py": "working", "md": "accent",
    "to": "mark", "ya": "mark", "js": "mark",
}  # fmt: skip


@dataclass(frozen=True)
class Look:
    """How the rows are drawn: the panel's scheme and text size."""

    scheme: str = "dark"
    base_px: int = 13

    def colour(self, role: str) -> QtGui.QColor:
        return QtGui.QColor(D.colour(self.scheme, role))

    def px(self, small: bool = False) -> int:
        return D.px(self.base_px, "small" if small else "body")

    def font(self, base: QtGui.QFont, text: Text) -> QtGui.QFont:
        f = QtGui.QFont(base)
        f.setPixelSize(self.px(text.small))
        f.setBold(text.bold)
        f.setStrikeOut(text.strike)
        return f


def plain_tip(text: str) -> str:
    """A tooltip that shows a name as it is, whatever is in it."""
    return f"<p style='white-space:pre'>{html.escape(text)}</p>" if text else ""


def words(text: str) -> str:
    """For a button or a menu, where ``&`` would mark a letter."""
    return text.replace("&", "&&")


_WRAP = Qt.TextFlag.TextWordWrap


class LineRow(QtWidgets.QWidget):
    acted = Signal(object)  # Act
    pointed = Signal(object)  # this row: the mouse came to it
    left = Signal(object)
    keyed = Signal(object, object)  # this row, a key event it does not use itself
    menu_wanted = Signal(object, object)  # this row, where (global)

    def __init__(self, row: Row, look: Look, parent: QtWidgets.QWidget | None = None) -> None:
        super().__init__(parent)
        self.row, self.look = row, look
        self.buttons: list[QtWidgets.QToolButton] = []
        self._pressed = self._twice = False
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        policy = QtWidgets.QSizePolicy.Policy
        self.setSizePolicy(policy.Ignored, policy.Fixed)
        self.show_row(row, look)

    def show_row(self, row: Row, look: Look) -> None:
        had = self.row.acts if self.buttons else None
        self.row, self.look = row, look
        self.setToolTip(plain_tip(row.tip))
        said = " ".join(t.text for t in (*row.left, *row.right) if t.text.strip())
        self.setAccessibleName(said)
        clicks = row.click is not None
        shape = Qt.CursorShape.PointingHandCursor if clicks else Qt.CursorShape.ArrowCursor
        self.setCursor(shape)
        self.setFixedHeight(self.sizeHint().height())
        if had is not None and had != row.acts:
            self._drop_buttons()
        self._show_buttons()
        self.update()

    def sizeHint(self) -> QtCore.QSize:  # noqa: N802 - Qt override
        high = QtGui.QFontMetrics(self.look.font(self.font(), Text(""))).height()
        if self.row.wrap and self.row.left:
            text = self.row.left[0]
            m = QtGui.QFontMetrics(self.look.font(self.font(), text))
            place = QtCore.QRect(0, 0, max(self.width() - self._start(), D.space(3)), 1 << 16)
            high = max(high, m.boundingRect(place, int(_WRAP), text.text).height())
        return QtCore.QSize(D.space(3), high + D.space(1))

    def _start(self) -> int:
        """Where the row's own content begins."""
        return D.space(0) + self.row.depth * self._step()

    def _arrow_end(self) -> int:
        """Up to here a click is for the arrow, when the row has one of its own."""
        return self._start() + self._wide(Text(OPEN)) + D.space(0)

    # ---- its buttons: there while it is pointed at or has the focus
    @property
    def active(self) -> bool:
        return self.hasFocus() or self.underMouse()

    def _drop_buttons(self) -> None:
        for b in self.buttons:
            b.hide()
            b.deleteLater()
        self.buttons = []

    def _show_buttons(self) -> None:
        if not ((self.active or self.row.stay) and self.row.acts):
            self._drop_buttons()
            return
        if not self.buttons:
            c = self.look
            sheet = (
                f"QToolButton {{ border: none; color: {c.colour('accent-text').name()};"
                f" font-size: {c.px()}px; padding: 0 {D.space(0)}px;"
                f" border-radius: {D.radius('small')}px; }}"
                f"QToolButton:hover {{ background: {c.colour('pressed').name()}; }}"
                f"QToolButton:disabled {{ color: {c.colour('faded').name()}; }}"
            )
            for act in self.row.acts:
                b = QtWidgets.QToolButton(self)
                b.setText(words(act.text))
                b.setToolTip(plain_tip(act.tip))
                b.setAccessibleName(act.label or act.text)
                b.setEnabled(act.on)
                b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
                b.setCursor(Qt.CursorShape.PointingHandCursor)
                b.setStyleSheet(sheet)
                b.clicked.connect(lambda _=False, a=act: self.acted.emit(a))
                self.buttons.append(b)
        self._place_buttons()

    def _place_buttons(self) -> None:
        x = self.width() - self._letter_width() - D.space(0)
        for b in reversed(self.buttons):
            wide = b.sizeHint().width()
            x -= wide
            b.setGeometry(x, 0, wide, self.height())
            b.show()
        self._buttons_at = x if self.buttons else self.width()

    def _letter_width(self) -> int:
        """The status letter stays where it is; the time gives way to the buttons."""
        last = self.row.right[-1] if self.row.right else None
        if last is None or not last.bold:
            return 0
        return self._wide(last) + D.space(1)

    def wide(self, texts: Sequence[Text]) -> int:
        """How much room these take on the line, one after the other."""
        return sum(self._wide(t) + D.space(1) for t in texts)

    def _wide(self, text: Text) -> int:
        f = self.look.font(self.font(), text)
        return QtGui.QFontMetrics(f).horizontalAdvance(text.text)

    # ---- drawing
    def _step(self) -> int:
        return D.space(3)

    def paintEvent(self, _event) -> None:  # noqa: N802 - Qt override
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        look, row = self.look, self.row
        back = "surface-raised" if row.kind == V.TITLE else ""
        if self.active and row.kind == V.TITLE or self.underMouse():
            back = "hover"
        if self.hasFocus():
            back = "accent-soft"
        if back:
            r = D.radius("small")
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(look.colour(back))
            p.drawRoundedRect(QtCore.QRectF(self.rect()), r, r)
        p.setBrush(Qt.BrushStyle.NoBrush)
        gap, high = D.space(0), self.height()
        x = self._start()
        if row.wrap and row.left:
            text = row.left[0]
            p.setFont(look.font(self.font(), text))
            p.setPen(look.colour(text.role))
            half = D.space(0)
            p.drawText(self.rect().adjusted(x, half, 0, -half), int(_WRAP), text.text)
            return
        p.setPen(look.colour("border-strong"))
        for k in range(row.guides):
            at = gap + (k + 1) * self._step() + D.space(1)
            p.drawLine(at, 0, at, high)
        sign = Text(FOLDED if not row.arrow else OPEN, "text-dim")
        wide = self._wide(Text(OPEN))
        if row.arrow is not None:
            self._text(p, sign, x, wide)
            x += wide + gap
        elif row.hang:
            x += wide + gap
        elif row.icon and row.kind == V.LINE and row.depth:
            x += wide + gap if row.guides or row.icon.startswith("file") else 0
        if row.icon:
            side = QtGui.QFontMetrics(look.font(self.font(), Text(""))).height()
            draw_icon(p, row.icon, QtCore.QRectF(x, (high - side) / 2, side, side), look)
            x += side + gap + D.BORDER["thick"]
        right = self._right(p, x)
        self._left(p, x, right)

    def _right(self, p: QtGui.QPainter, start: int) -> int:
        """Draws what stands at the right; where the room for the rest ends. The first text at
        the left, a file's name, goes before a time."""
        some = list(self.row.right)
        x = self.width() - D.space(0)
        if self.buttons:
            if self._letter_width():
                letter = some[-1]
                wide = self._wide(letter)
                self._text(p, letter, x - wide, wide)
            return self._buttons_at - D.space(0)
        room = max(self.width() // 2, 0)
        name = self._wide(self.row.left[0]) if self.row.left else 0
        for i, text in reversed(list(enumerate(some))):
            wide = self._wide(text)
            if text.whole:
                before = sum(self._wide(t) + D.space(1) for t in some[:i] if not t.whole)
                if x - wide - D.space(1) - before < start + name:
                    continue
            elif not text.fixed:
                wide = min(wide, room)
            x -= wide
            self._text(p, text, x, wide)
            x -= D.space(1)
        return x

    def _left(self, p: QtGui.QPainter, x: int, end: int) -> None:
        """The first texts keep their width; the last one gives way first."""
        wides = [self._wide(t) for t in self.row.left]
        for i, text in enumerate(self.row.left):
            room = end - x
            if room <= 0:
                return
            wide = min(wides[i], room)
            self._text(p, text, x, wide)
            x += wide + (D.space(1) if text.text else 0)

    def _text(self, p: QtGui.QPainter, text: Text, x: int, wide: int) -> None:
        f = self.look.font(self.font(), text)
        p.setFont(f)
        m = QtGui.QFontMetrics(f)
        colour = self.look.colour(text.role)
        said = m.elidedText(text.text, Qt.TextElideMode.ElideRight, wide + 1)
        for a, b in text.marks:
            start, end = m.horizontalAdvance(text.text[:a]), m.horizontalAdvance(text.text[:b])
            if start < wide:
                rect = QtCore.QRect(x + start, 0, min(end, wide) - start, self.height())
                rect = rect.adjusted(0, D.space(0), 0, -D.space(0))
                found = self.look.colour("mark")
                found.setAlphaF(0.4)
                p.fillRect(rect, found)
        p.setPen(colour)
        place = QtCore.QRect(x, 0, wide + 1, self.height())
        p.drawText(place, int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft), said)

    # ---- what the person does
    def _changed(self) -> None:
        self._show_buttons()
        self.update()

    def enterEvent(self, event) -> None:  # noqa: N802 - Qt override
        super().enterEvent(event)
        self._changed()
        self.pointed.emit(self)

    def leaveEvent(self, event) -> None:  # noqa: N802 - Qt override
        super().leaveEvent(event)
        self._changed()
        self.left.emit(self)

    def focusInEvent(self, event) -> None:  # noqa: N802 - Qt override
        super().focusInEvent(event)
        self._changed()

    def focusOutEvent(self, event) -> None:  # noqa: N802 - Qt override
        super().focusOutEvent(event)
        self._changed()

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt override
        super().resizeEvent(event)
        if self.row.wrap and self.height() != self.sizeHint().height():
            self.setFixedHeight(self.sizeHint().height())
        if self.buttons:
            self._place_buttons()

    def mousePressEvent(self, event) -> None:  # noqa: N802 - Qt override
        self._pressed = event.button() == Qt.MouseButton.LeftButton
        self._twice = False
        event.accept()

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802 - Qt override
        inside = self.rect().contains(event.position().toPoint())
        act = self.row.click
        if self.row.fold is not None and event.position().x() < self._arrow_end():
            act = self.row.fold
        if self._pressed and not self._twice and inside and act is not None:
            self.acted.emit(act)
        self._pressed = False
        event.accept()

    def mouseDoubleClickEvent(self, event) -> None:  # noqa: N802 - Qt override
        self._twice = True  # the release that follows is no other click
        if event.button() == Qt.MouseButton.LeftButton and self.row.double is not None:
            self.acted.emit(self.row.double)
        event.accept()

    def contextMenuEvent(self, event) -> None:  # noqa: N802 - Qt override
        self.setFocus(Qt.FocusReason.MouseFocusReason)
        self.menu_wanted.emit(self, event.globalPos())
        event.accept()

    def keyPressEvent(self, event) -> None:  # noqa: N802 - Qt override
        self.keyed.emit(self, event)


def draw_icon(p: QtGui.QPainter, icon: str, r: QtCore.QRectF, look: Look) -> None:
    """A small quiet picture of what the row is: a folder (its use by colour), a file (its type in
    two letters), or a branch."""
    kind, _, letters = icon.partition(":")
    p.save()
    unit = r.width() / D.space(3)
    if kind == "branch":
        colour = look.colour("accent" if letters else "text-dim")
        p.setPen(QtGui.QPen(colour, D.BORDER["thin"]))
        p.setBrush(colour if letters else Qt.BrushStyle.NoBrush)
        inner = r.width() / D.space(0)
        p.drawEllipse(r.adjusted(inner, inner, -inner, -inner))
    elif kind == "file":
        colour = look.colour(_TINT.get(letters, "text-dim"))
        p.setPen(QtGui.QPen(colour, D.BORDER["thin"]))
        box = r.adjusted(unit, unit * D.BORDER["thick"], -unit, -unit * D.BORDER["thick"])
        corner = D.radius("tiny")
        p.drawRoundedRect(box, corner, corner)
        f = QtGui.QFont("monospace")
        f.setPixelSize(max(round(r.height() / D.BORDER["thick"]), 1))
        f.setBold(True)
        p.setFont(f)
        p.drawText(box, int(Qt.AlignmentFlag.AlignCenter), letters)
    else:
        colour = look.colour(_TINT.get(kind, "text-dim"))
        fill = QtGui.QColor(colour)
        fill.setAlphaF(0.2)
        p.setPen(QtGui.QPen(colour, D.BORDER["thin"]))
        p.setBrush(fill)
        x, y, w, h = r.x() + unit, r.y() + 3 * unit, r.width() - 2 * unit, r.height() - 6 * unit
        shape = QtGui.QPolygonF(
            [
                QtCore.QPointF(x, y),
                QtCore.QPointF(x + 0.35 * w, y),
                QtCore.QPointF(x + 0.5 * w, y + 0.2 * h),
                QtCore.QPointF(x + w, y + 0.2 * h),
                QtCore.QPointF(x + w, y + h),
                QtCore.QPointF(x, y + h),
            ]
        )
        p.drawPolygon(shape)
    p.restore()


# ---- rows that hold other widgets ------------------------------------------------------------
class _Held(QtWidgets.QFrame):
    acted = Signal(object)
    typed = Signal(object, str)  # this row, its text now

    def __init__(self, row: Row, look: Look, parent: QtWidgets.QWidget | None = None) -> None:
        super().__init__(parent)
        self.row, self.look = row, look
        self.make()
        self.show_row(row, look)

    def make(self) -> None:
        raise NotImplementedError

    def show_row(self, row: Row, look: Look) -> None:
        raise NotImplementedError

    def _button(self, act: Act) -> QtWidgets.QPushButton:
        b = QtWidgets.QPushButton(self)
        b.setMinimumWidth(1)
        b.clicked.connect(lambda _=False: self.acted.emit(b.property("act")))
        self._dress(b, act)
        return b

    def _dress(self, b: QtWidgets.QPushButton, act: Act) -> None:
        b.setProperty("act", act)
        b.setText(words(act.text))
        b.setToolTip(plain_tip(act.tip))
        b.setEnabled(act.on)
        sheet = ""
        if act.main and act.on:
            c = self.look
            sheet = (
                f"QPushButton {{ background: {c.colour('accent-soft').name()};"
                f" border: {D.BORDER['thin']}px solid {c.colour('accent').name()}; }}"
            )
        if b.styleSheet() != sheet:
            b.setStyleSheet(sheet)

    def _two_lines(self, column: QtWidgets.QVBoxLayout, push: bool) -> None:
        """Room for the buttons: one line, and one over it for the main one where it is narrow.
        ``push``: they stand at the right."""
        self.buttons: list[QtWidgets.QPushButton] = []
        self._over, self._line = QtWidgets.QHBoxLayout(), QtWidgets.QHBoxLayout()
        for line in (self._over, self._line):
            line.setSpacing(D.space(0))
            if push:
                line.addStretch(1)
            column.addLayout(line)
        self._first, self._narrow = int(push), False

    def _dress_all(self, acts: Sequence[Act]) -> None:
        """The buttons of ``acts``; the ones that are there already stay, with their focus."""
        while len(self.buttons) > len(acts):
            b = self.buttons.pop()
            b.hide()
            b.deleteLater()
        for i, act in enumerate(acts):
            if i < len(self.buttons):
                self._dress(self.buttons[i], act)
            else:
                self.buttons.append(self._button(act))
                self._line.insertWidget(self._first + i, self.buttons[i])
        self._narrow = False
        self._arrange(True)

    def _arrange(self, again: bool = False) -> None:
        gaps = D.space(0) * (len(self.buttons) - 1) + 2 * self._side()
        need = sum(b.sizeHint().width() for b in self.buttons) + gaps
        main = [b for b, act in zip(self.buttons, self.row.acts, strict=False) if act.main]
        narrow = bool(main) and len(self.buttons) > 1 and need > self.width()
        if narrow == self._narrow and not again:
            return
        self._narrow = narrow
        for i, b in enumerate(self.buttons):
            over = narrow and b in main
            line = self._over if over else self._line
            (self._line if over else self._over).removeWidget(b)
            if line.indexOf(b) < 0:
                line.insertWidget(min(self._first + i, line.count()), b)
            stretch = b in main or (narrow and not self._first)
            line.setStretchFactor(b, int(stretch and not self._first))

    def _side(self) -> int:
        return self.layout().contentsMargins().left()

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt override
        super().resizeEvent(event)
        if hasattr(self, "_line"):
            self._arrange()


class ButtonsRow(_Held):
    def make(self) -> None:
        column = QtWidgets.QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, D.space(0))
        column.setSpacing(D.space(0))
        self._two_lines(column, False)

    def show_row(self, row: Row, look: Look) -> None:
        self.row, self.look = row, look
        self._dress_all(row.acts)


class StripRow(_Held):
    """A question or a refusal, in the card: never a dialog."""

    def make(self) -> None:
        self.setObjectName("explorer-strip")
        column = QtWidgets.QVBoxLayout(self)
        side = D.space(1)
        column.setContentsMargins(side, side, side, side)
        column.setSpacing(D.space(0))
        self.labels: list[QtWidgets.QLabel] = []
        self.lines = QtWidgets.QVBoxLayout()
        column.addLayout(self.lines)
        self._two_lines(column, True)

    def show_row(self, row: Row, look: Look) -> None:
        self.row, self.look = row, look
        self.setStyleSheet(
            f"QFrame#explorer-strip {{ border: {D.BORDER['thin']}px solid"
            f" {look.colour(row.tone).name()}; border-radius: {D.radius('small')}px;"
            f" background: {look.colour('input').name()}; }}"
        )
        while len(self.labels) > len(row.lines):
            w = self.labels.pop()
            w.hide()
            w.deleteLater()
        while len(self.labels) < len(row.lines):
            w = QtWidgets.QLabel(self)
            w.setTextFormat(Qt.TextFormat.PlainText)
            w.setWordWrap(True)
            w.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            self.labels.append(w)
            self.lines.addWidget(w)
        for w, text in zip(self.labels, row.lines, strict=True):
            w.setText(text.text)
            w.setStyleSheet(
                f"color: {look.colour(text.role).name()}; font-size: {look.px(text.small)}px;"
                f" font-weight: {'bold' if text.bold else 'normal'};"
            )
        self._dress_all(row.acts)


class _Message(QtWidgets.QPlainTextEdit):
    submitted = Signal()

    def keyPressEvent(self, event) -> None:  # noqa: N802 - Qt override
        if event.key() in ENTER and event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            self.submitted.emit()
            return
        super().keyPressEvent(event)


class BoxRow(_Held):
    def make(self) -> None:
        self.edit = _Message(self)
        self.edit.setTabChangesFocus(True)
        line = QtWidgets.QVBoxLayout(self)
        line.setContentsMargins(0, 0, 0, 0)
        line.addWidget(self.edit)
        self.edit.textChanged.connect(lambda: self.typed.emit(self, self.edit.toPlainText()))
        self.edit.submitted.connect(lambda: self.acted.emit(self.row.submit))

    def show_row(self, row: Row, look: Look) -> None:
        self.row, self.look = row, look
        self.edit.setPlaceholderText(row.hint)
        self.edit.setAccessibleName(row.hint)
        high = self.edit.fontMetrics().lineSpacing() * BOX_LINES + D.space(1)
        self.edit.setFixedHeight(high)
        if self.edit.toPlainText() != row.value:  # not what is being typed: another text
            self.edit.blockSignals(True)
            self.edit.setPlainText(row.value)
            self.edit.blockSignals(False)


class EntryRow(_Held):
    def make(self) -> None:
        self.edit = QtWidgets.QLineEdit(self)
        self.wrong = QtWidgets.QLabel(self)
        self.wrong.setTextFormat(Qt.TextFormat.PlainText)
        self.wrong.setWordWrap(True)
        line = QtWidgets.QVBoxLayout(self)
        line.setContentsMargins(D.space(1), 0, 0, 0)
        line.setSpacing(D.space(0))
        line.addWidget(self.edit)
        line.addWidget(self.wrong)
        self.edit.textEdited.connect(lambda text: self.typed.emit(self, text))
        self.edit.installEventFilter(self)

    def show_row(self, row: Row, look: Look) -> None:
        self.row, self.look = row, look
        self.edit.setPlaceholderText(row.hint)
        self.edit.setAccessibleName(row.hint)
        if self.edit.text() != row.value:
            self.edit.setText(row.value)
        self.wrong.setText(row.error)
        self.wrong.setVisible(bool(row.error))
        self.wrong.setStyleSheet(f"color: {look.colour('error').name()};")

    def eventFilter(self, obj, event) -> bool:  # noqa: N802 - Qt override
        if obj is self.edit and event.type() == QtCore.QEvent.Type.KeyPress:
            if event.key() == Qt.Key.Key_Escape and self.row.cancel is not None:
                self.acted.emit(self.row.cancel)
                return True
            if event.key() in ENTER and self.row.submit is not None:
                self.acted.emit(self.row.submit)
                return True
        return super().eventFilter(obj, event)


KINDS = {V.BOX: BoxRow, V.ENTRY: EntryRow, V.BUTTONS: ButtonsRow, V.STRIP: StripRow}


def swatch_icon(name: str, look: Look) -> QtGui.QIcon:
    side = look.px()
    made = QtGui.QPixmap(side, side)
    made.fill(QtGui.QColor(palette().hex_of(name) or D.colour(look.scheme, "border")))
    return QtGui.QIcon(made)
