"""Panels drawn over the graph view (D27): a message bubble and a floating card.

Both are child widgets laid over the view (a ``QGraphicsView``), so they stay where they are on
the screen while the graph pans and zooms under them, and clicks on them never reach the scene.
Their parent is ``host`` (default: the view), an ancestor of the view: the graph widget passes
itself, so NodeGraphQt's dark style sheet (set on its own widget, for every ``QWidget`` in it)
does not reach them, and they are drawn in the application's colours.

- ``MessageBubble``: what the view has to say ("28 nodes shown"), in a compact rounded box at
  the bottom left. It stays until it is clicked or the graph view changes again (the host calls
  ``dismiss``). It is a ``QLabel``: ``text()`` keeps the last message after it is dismissed.
- ``FloatingCard``: a panel (the property panel) in a card with a title bar. Dragging the title
  bar with the left button moves it; the corner grip resizes it; a button asks to put it back in
  its side panel (``dock_requested``). It keeps to the right edge until it is moved, and stays
  inside the view when the view is resized. ``set_opacity`` below 1 lets the graph show through.
"""

from __future__ import annotations

from qt_graphkit._qt import Qt, QtCore, QtWidgets, Signal

MARGIN = 10  # px between an overlay and the view's edge
MESSAGE_SIZES = {"compact": 0.9, "normal": 1.0, "large": 1.25}  # font scale
MESSAGE_WIDTH = 0.6  # of the view's width, at most
_VIEW_GEOMETRY = (QtCore.QEvent.Type.Resize, QtCore.QEvent.Type.Move)


def _port(overlay: QtWidgets.QWidget, view: QtWidgets.QAbstractScrollArea) -> QtCore.QRect:
    """The view's viewport, in the overlay's parent's coordinates."""
    vp = view.viewport()
    parent = overlay.parentWidget()
    if parent is vp or parent is None:
        origin = QtCore.QPoint(0, 0)
    elif parent.isAncestorOf(vp):
        origin = vp.mapTo(parent, QtCore.QPoint(0, 0))
    else:  # not laid out in the host yet
        origin = QtCore.QPoint(0, 0)
    return QtCore.QRect(origin, vp.size())


class MessageBubble(QtWidgets.QLabel):
    def __init__(
        self,
        view: QtWidgets.QAbstractScrollArea,
        text: str = "",
        host: QtWidgets.QWidget | None = None,
    ) -> None:
        super().__init__(text, host or view)
        self.view = view
        self.setObjectName("message-bubble")
        self.setWordWrap(True)
        self.setTextInteractionFlags(Qt.TextInteractionFlag.NoTextInteraction)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("Click to dismiss")
        self.size_name = "compact"
        self.set_size("compact")
        view.installEventFilter(self)
        self.hide()

    def set_size(self, name: str) -> None:
        """compact (the default), normal or large."""
        if name not in MESSAGE_SIZES:
            raise ValueError(f"message size: one of {', '.join(MESSAGE_SIZES)}")
        self.size_name = name
        base = QtWidgets.QApplication.font().pointSizeF()
        pt = max(base * MESSAGE_SIZES[name], 6.0)
        pad = round(3 * MESSAGE_SIZES[name])
        self.setStyleSheet(
            "QLabel#message-bubble { background: palette(window); color: palette(window-text);"
            f" border: 1px solid palette(mid); border-radius: 8px; padding: {pad}px {2 * pad}px;"
            f" font-size: {pt:.1f}pt; }}"
        )
        self._place()

    def setText(self, text: str) -> None:  # noqa: N802 - Qt's name
        super().setText(text)
        if text:
            self._place()
            self.show()
            self.raise_()
        else:
            self.hide()

    def dismiss(self) -> None:
        self.hide()

    def mousePressEvent(self, event) -> None:  # noqa: N802 - Qt override
        self.dismiss()

    def _place(self) -> None:
        port = _port(self, self.view)
        self.setMaximumWidth(max(int(port.width() * MESSAGE_WIDTH), 120))
        self.adjustSize()
        self.move(port.left() + MARGIN, port.bottom() - self.height() - MARGIN + 1)
        self.raise_()

    def eventFilter(self, obj, event) -> bool:  # noqa: N802 - Qt override
        if obj is self.view and event.type() in _VIEW_GEOMETRY:
            self._place()
        return False


class _TitleBar(QtWidgets.QWidget):
    """The card's title bar: dragging it with the left button moves the card."""

    def __init__(self, card: FloatingCard) -> None:
        super().__init__(card)
        self.card = card
        self._grab: QtCore.QPoint | None = None
        self.setCursor(Qt.CursorShape.OpenHandCursor)

    def mousePressEvent(self, event) -> None:  # noqa: N802 - Qt override
        if event.button() == Qt.MouseButton.LeftButton:
            self._grab = event.globalPosition().toPoint() - self.card.pos()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            event.accept()
        else:
            event.ignore()

    def mouseMoveEvent(self, event) -> None:  # noqa: N802 - Qt override
        if self._grab is not None:
            self.card.move_to(event.globalPosition().toPoint() - self._grab, moved=True)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802 - Qt override
        self._grab = None
        self.setCursor(Qt.CursorShape.OpenHandCursor)


class FloatingCard(QtWidgets.QFrame):
    dock_requested = Signal()

    def __init__(
        self,
        title: str,
        view: QtWidgets.QAbstractScrollArea,
        host: QtWidgets.QWidget | None = None,
    ) -> None:
        super().__init__(host or view)
        self.view = view
        self.setObjectName("floating-card")
        self.setAutoFillBackground(True)
        self.setFrameShape(QtWidgets.QFrame.Shape.StyledPanel)
        self.setStyleSheet(
            "QFrame#floating-card { background: palette(window); border: 1px solid palette(mid);"
            " border-radius: 6px; }"
        )
        self.title_bar = _TitleBar(self)
        self.title = QtWidgets.QLabel(title)
        font = self.title.font()
        font.setBold(True)
        self.title.setFont(font)
        self.dock_button = QtWidgets.QToolButton()
        self.dock_button.setIcon(
            self.style().standardIcon(QtWidgets.QStyle.StandardPixmap.SP_ArrowRight)
        )
        self.dock_button.setAutoRaise(True)
        self.dock_button.setToolTip("Put it in the side panel")
        self.dock_button.clicked.connect(self.dock_requested)
        row = QtWidgets.QHBoxLayout(self.title_bar)
        row.setContentsMargins(8, 2, 2, 2)
        row.addWidget(self.title, 1)
        row.addWidget(self.dock_button)
        self.body = QtWidgets.QVBoxLayout()
        self.body.setContentsMargins(4, 0, 4, 0)
        grip_row = QtWidgets.QHBoxLayout()
        grip_row.setContentsMargins(0, 0, 0, 0)
        grip_row.addStretch(1)
        grip_row.addWidget(QtWidgets.QSizeGrip(self))
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(1, 1, 1, 1)
        layout.setSpacing(0)
        layout.addWidget(self.title_bar)
        layout.addLayout(self.body, 1)
        layout.addLayout(grip_row)
        self.moved = False  # the person moved it: it no longer keeps to the right edge
        self.opacity = 1.0
        self.resize(320, 260)
        view.installEventFilter(self)
        self.hide()

    def set_content(self, widget: QtWidgets.QWidget) -> None:
        self.body.addWidget(widget, 1)

    def set_opacity(self, opacity: float) -> None:
        """1.0 (the default): opaque; lower lets the graph show through."""
        self.opacity = min(max(float(opacity), 0.2), 1.0)
        if self.opacity >= 1.0:
            self.setGraphicsEffect(None)
        else:
            effect = QtWidgets.QGraphicsOpacityEffect(self)
            effect.setOpacity(self.opacity)
            self.setGraphicsEffect(effect)

    def place(self, height: int | None = None) -> None:
        """At the right edge (until moved), ``height`` tall if given, inside the view."""
        port = _port(self, self.view)
        if height is not None:
            self.resize(self.width(), min(max(height, 120), port.height() - 2 * MARGIN))
        if not self.moved:
            self.move(port.right() - self.width() - MARGIN + 1, port.top() + MARGIN)
        self.move_to(self.pos())

    def move_to(self, pos: QtCore.QPoint, moved: bool = False) -> None:
        port = _port(self, self.view)
        x = min(max(pos.x(), port.left()), max(port.right() - self.width() + 1, port.left()))
        y = min(max(pos.y(), port.top()), max(port.bottom() - self.height() + 1, port.top()))
        self.move(x, y)
        self.raise_()
        self.moved = self.moved or moved

    def eventFilter(self, obj, event) -> bool:  # noqa: N802 - Qt override
        if obj is self.view and event.type() in _VIEW_GEOMETRY:
            self.place()
        return False
