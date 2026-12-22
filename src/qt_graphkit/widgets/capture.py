"""The capture window: one line low in the window, where what the person says waits for Go (D51).
What happens is ``graphkit_core.talk.capture``; this draws it.

Settled words are solid, words that may still change fainter. The line is an ordinary text field:
Enter is Go, Escape discards. It shows itself while there is something to show.
"""

from __future__ import annotations

from collections.abc import Callable

from graphkit_core.mwidget import design as D
from graphkit_core.talk import HEARING
from graphkit_core.talk.capture import Capture
from graphkit_core.talk.controls import LISTENING

from qt_graphkit._qt import Qt, QtCore, QtGui, QtWidgets, Signal
from qt_graphkit.widgets.overlays import CAPTURE, StatusBarWatch, window_room

MARGIN = 12  # px above the status bar
SHARE, NARROWEST, WIDEST = 0.5, 480, 900  # of the window's width; px
LARGER = 1.15  # than a callout's text
HEARD = D.colour("dark", "hearing")  # design's hearing role, as in the talk panel


def _blend(a: QtGui.QColor, b: QtGui.QColor, share: float) -> QtGui.QColor:
    pairs = zip(a.getRgb()[:3], b.getRgb()[:3], strict=True)
    return QtGui.QColor(*(round(x + (y - x) * share) for x, y in pairs))


def _icon(name: str, colour: QtGui.QColor, size: int) -> QtGui.QIcon:
    """A microphone or a cross, in lines."""
    scale = 3
    pix = QtGui.QPixmap(size * scale, size * scale)
    pix.fill(Qt.GlobalColor.transparent)
    p = QtGui.QPainter(pix)
    p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
    p.scale(size * scale / 24, size * scale / 24)
    p.setPen(QtGui.QPen(colour, 2, c=Qt.PenCapStyle.RoundCap))
    if name == "microphone":
        p.setBrush(colour)
        p.drawRoundedRect(QtCore.QRectF(9.5, 3.5, 5, 10), 2.5, 2.5)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawArc(QtCore.QRectF(6, 5, 12, 12), 180 * 16, 180 * 16)
        p.drawLine(12, 17, 12, 20)
        p.drawLine(9, 20, 15, 20)
    else:
        p.drawLine(7, 7, 17, 17)
        p.drawLine(17, 7, 7, 17)
    p.end()
    pix.setDevicePixelRatio(scale)
    return QtGui.QIcon(pix)


class _Field(QtWidgets.QTextEdit):
    """One line whose end (``tail`` characters) may be drawn fainter."""

    go = Signal()
    discard = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("capture-line")
        self.setAccessibleName("What you said")
        self.setAcceptRichText(False)
        self.setTabChangesFocus(True)
        self.setLineWrapMode(QtWidgets.QTextEdit.LineWrapMode.NoWrap)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
        self.document().setDocumentMargin(2)
        self._tail = 0
        self.hint = ""  # while it is empty (Qt's own placeholder does not appear here)

    def set_words(self, whole: str, solid: int) -> None:
        """``whole``, of which the first ``solid`` characters are settled. The person's cursor
        stays where it is; at the end of the settled words it goes with them."""
        old, mine = self.toPlainText(), self.textCursor()
        end = len(old) - self._tail
        places = [mine.anchor(), mine.position()]
        same = 0
        for a, b in zip(old, whole, strict=False):
            if a != b:
                break
            same += 1
        if old != whole:
            edit = QtGui.QTextCursor(self.document())
            edit.setPosition(same)
            edit.movePosition(
                QtGui.QTextCursor.MoveOperation.End, QtGui.QTextCursor.MoveMode.KeepAnchor
            )
            edit.insertText(whole[same:])
        self._tail = len(whole) - solid
        anchor, position = (solid if p >= end else min(p, solid) for p in places)
        mine = self.textCursor()
        mine.setPosition(anchor)
        mine.setPosition(position, QtGui.QTextCursor.MoveMode.KeepAnchor)
        self.setTextCursor(mine)
        self.paint_tail()
        self.show_end()

    def show_end(self) -> None:
        """Keep the newest words in view, unless the person is at work further left."""
        if self.textCursor().position() >= len(self.toPlainText()) - self._tail:
            bar = self.horizontalScrollBar()
            bar.setValue(bar.maximum())

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt override
        super().resizeEvent(event)
        self.show_end()

    def paint_tail(self) -> None:
        faint = QtWidgets.QTextEdit.ExtraSelection()
        faint.format.setForeground(self.palette().placeholderText())
        faint.cursor = QtGui.QTextCursor(self.document())
        faint.cursor.movePosition(QtGui.QTextCursor.MoveOperation.End)
        faint.cursor.setPosition(
            max(faint.cursor.position() - self._tail, 0), QtGui.QTextCursor.MoveMode.KeepAnchor
        )
        self.setExtraSelections([faint] if self._tail else [])

    def set_hint(self, hint: str) -> None:
        if hint != self.hint:
            self.hint = hint
            self.viewport().update()

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt override
        super().paintEvent(event)
        if self.hint and self.document().isEmpty():
            p = QtGui.QPainter(self.viewport())
            p.setPen(self.palette().placeholderText().color())
            room = self.viewport().rect().adjusted(4, 0, 0, 0)
            cut = Qt.TextElideMode.ElideRight
            hint = self.fontMetrics().elidedText(self.hint, cut, room.width())
            p.drawText(room, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, hint)
            p.end()

    def event(self, event) -> bool:
        if event.type() == QtCore.QEvent.Type.ShortcutOverride and event.key() in (
            Qt.Key.Key_Escape,
            Qt.Key.Key_Return,
            Qt.Key.Key_Enter,
        ):
            event.accept()  # before the window's own Escape
            return True
        return super().event(event)

    def keyPressEvent(self, event) -> None:  # noqa: N802 - Qt override
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.go.emit()
        elif event.key() == Qt.Key.Key_Escape:
            self.discard.emit()
        else:
            super().keyPressEvent(event)

    def insertFromMimeData(self, source) -> None:  # noqa: N802 - Qt override
        self.insertPlainText(" ".join(source.text().split()))

    def wheelEvent(self, event) -> None:  # noqa: N802 - Qt override
        event.ignore()


class CaptureBar(QtWidgets.QFrame):
    stood = Signal()  # it came, went or has another place

    def __init__(self, window: QtWidgets.QWidget, capture: Capture) -> None:
        super().__init__(window)
        self.capture = capture
        self._mine = False  # the change of the field is not the person's
        self._look: tuple = ()
        self._under: list[QtWidgets.QWidget] = []
        self.setObjectName(CAPTURE)
        self.setAttribute(Qt.WidgetAttribute.WA_NoMousePropagation)
        self.setAutoFillBackground(True)
        self.microphone = self._button("The microphone, on or off")
        self.microphone.setCheckable(True)
        self.microphone.clicked.connect(self._microphone)
        self.discard = self._button("Discard (Esc)")
        self.discard.clicked.connect(capture.discard)
        self.field = _Field()
        self.field.textChanged.connect(self._edited)
        self.field.go.connect(capture.go)
        self.field.discard.connect(capture.discard)
        self.said = QtWidgets.QLabel()
        self.said.setObjectName("capture-said")
        self.said.setTextFormat(Qt.TextFormat.PlainText)
        self.go = QtWidgets.QPushButton("Go")
        self.go.setObjectName("capture-go")
        self.go.setToolTip("Send it (Enter)")
        self.go.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.go.clicked.connect(capture.go)
        row = QtWidgets.QHBoxLayout(self)
        row.setContentsMargins(10, 8, 10, 8)
        row.setSpacing(6)
        for part in (self.microphone, self.discard, self.field, self.said, self.go):
            row.addWidget(part, 1 if part is self.field else 0)
        window.installEventFilter(self)
        StatusBarWatch(window, self).changed.connect(self.place)
        capture.changed = self.refresh
        self.hide()
        self.refresh()

    @staticmethod
    def _button(tip: str) -> QtWidgets.QToolButton:
        b = QtWidgets.QToolButton()
        b.setToolTip(tip)
        b.setAccessibleName(tip)
        b.setAutoRaise(True)
        b.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        return b

    # ---- the person --------------------------------------------------------------------------
    def _microphone(self) -> None:
        self.capture.microphone()
        self.refresh()  # the press unchecks it otherwise
        self.field.setFocus()

    def toggle(self) -> None:
        """The shortcut: listen, or stop, with the keyboard in the line."""
        self.capture.microphone()
        if self.isVisible():
            self.field.setFocus()

    def _edited(self) -> None:
        if not self._mine:
            self.capture.edited(self.field.toPlainText())

    # ---- what it shows -----------------------------------------------------------------------
    def refresh(self) -> None:
        c = self.capture
        line = c.line
        self._mine = True
        self.field.set_words(line.shown, len(line.text))
        self._mine = False
        empty = not line.shown
        self.field.set_hint(c.hint)
        self.field.setToolTip(c.hint if empty else c.says)
        self.said.setText(c.says)
        self.said.setVisible(bool(c.says) and not empty)
        self.go.setEnabled(not c.going)
        self.microphone.setChecked(c.listening)
        self._restyle()
        if c.shown != self.isVisibleTo(self.parentWidget()):
            self.setVisible(c.shown)
            if c.shown:
                self.place()
                self.raise_()
                self.field.show_end()
            self.stood.emit()

    def _restyle(self) -> None:
        pal = self.palette()
        hearing = self.capture.talk.row(LISTENING).activity == HEARING
        look = (
            *(pal.window().color().name(), pal.windowText().color().name()),
            *(hearing, self.capture.listening, self.font().toString()),
        )
        if look == self._look:
            return
        self._look = look
        text, back = pal.windowText().color(), pal.window().color()
        line, field = _blend(back, text, 0.25).name(), _blend(back, text, 0.5).name()
        self.setStyleSheet(
            f"QFrame#capture {{ background: palette(window); border: 1px solid {line};"
            " border-radius: 16px; }"
            f" QLabel#capture-said {{ color: {field}; }}"
            " QPushButton#capture-go { background: palette(highlight);"
            " color: palette(highlighted-text); border: none; border-radius: 9px;"
            " padding: 5px 16px; font-weight: bold; }"
            f" QPushButton#capture-go:disabled {{ background: {line}; }}"
        )
        colours, role = QtGui.QPalette(pal), QtGui.QPalette.ColorRole
        for part, colour in ((role.Text, text), (role.PlaceholderText, QtGui.QColor(field))):
            colours.setColor(part, colour)
        colours.setColor(role.Base, Qt.GlobalColor.transparent)
        self.field.setPalette(colours)
        self.field.viewport().setAutoFillBackground(False)
        self.field.paint_tail()
        large = QtGui.QFont(self.font())
        large.setPointSizeF(large.pointSizeF() * LARGER)
        self.field.setFont(large)
        for part in (self.said, self.go):
            part.setFont(self.font())
        high = QtGui.QFontMetrics(large).height()
        self.field.setFixedHeight(high + 6)
        shown = QtGui.QColor(HEARD) if hearing else pal.highlight().color()
        for b, name, colour in (
            (self.microphone, "microphone", shown if self.capture.listening else text),
            (self.discard, "cross", text),
        ):
            b.setIconSize(QtCore.QSize(high, high))
            b.setIcon(_icon(name, colour, high))
        if self.isVisible():
            self.place()

    def set_font(self, font: QtGui.QFont) -> None:
        self.setFont(font)
        self._restyle()

    def changeEvent(self, event) -> None:  # noqa: N802 - Qt override
        super().changeEvent(event)
        if event.type() == QtCore.QEvent.Type.PaletteChange:
            QtCore.QTimer.singleShot(0, self, self.refresh)  # not while Qt applies it

    # ---- where it is ---------------------------------------------------------------------------
    def stand_above(self, panel: QtWidgets.QWidget) -> None:
        """While ``panel`` is where this would stand (the open talk panel, a row of buttons at
        the graph's bottom), stand above it."""
        self._under.append(panel)
        panel.installEventFilter(self)

    def place(self) -> None:
        room = window_room(self.parentWidget())
        wide = min(max(round(room.width() * SHARE), NARROWEST), WIDEST, room.width() - 2 * MARGIN)
        self.layout().activate()
        high = self.sizeHint().height()
        left = room.left() + (room.width() - wide) // 2
        at = QtCore.QRect(left, room.bottom() + 1 - MARGIN - high, wide, high)
        for under in sorted(self._taken(), key=QtCore.QRect.bottom, reverse=True):
            if under.intersects(at.adjusted(0, -MARGIN, 0, MARGIN)):
                at.moveBottom(max(under.y() - MARGIN, room.top() + high))
        if at != self.geometry():
            self.setGeometry(at)
            if self.isVisible():
                self.stood.emit()

    def _taken(self) -> list[QtCore.QRect]:
        window = self.parentWidget()
        return [
            QtCore.QRect(w.mapTo(window, QtCore.QPoint(0, 0)), w.size())
            for w in self._under
            if w.isVisible() and w.window() is window.window()
        ]

    def eventFilter(self, obj, event) -> bool:  # noqa: N802 - Qt override
        if obj is self.parentWidget() and event.type() == QtCore.QEvent.Type.Resize:
            QtCore.QTimer.singleShot(0, self, self.place)  # once the status bar has moved
        elif obj in self._under and event.type() in (
            QtCore.QEvent.Type.Show,
            QtCore.QEvent.Type.Hide,
            QtCore.QEvent.Type.Move,
            QtCore.QEvent.Type.Resize,
        ):
            QtCore.QTimer.singleShot(0, self, self.place)
        return False


def add_targets(bar: CaptureBar, add: Callable) -> None:
    """To be pointed at; never ``safe``: they are the person's."""
    add("capture", "What the person says, until Go", bar, kind="panel")
    add("capture.line", "The words: they can be edited", bar.field)
    add("capture.microphone", "The microphone, on or off", bar.microphone)
    add("capture.discard", "Discards the line", bar.discard)
    add("capture.go", "Sends the line", bar.go)
