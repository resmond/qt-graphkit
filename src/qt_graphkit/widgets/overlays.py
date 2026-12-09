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
  Other panels use it too: ``anchor`` names the corner it keeps to, ``size`` its first size as
  fractions of the view, ``add_controls`` puts the panel's own controls in its title row, and
  ``closable`` adds a close button (``closed``).
- ``ButtonColumn``: medium buttons down the view's top right edge, each on its own (not a
  toolbar), that show and hide panels; a host greys out one that cannot be used now.
- ``ButtonRow``: text buttons along the bottom edge, centred, one of them checked: choices a
  host offers (a journey's guesses). The message bubble stands above it while it shows.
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
        self.bottom_inset = 0  # px kept free below it (a button row)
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
        y = port.bottom() - self.bottom_inset - self.height() - MARGIN + 1
        self.move(port.left() + MARGIN, y)
        self.raise_()

    def eventFilter(self, obj, event) -> bool:  # noqa: N802 - Qt override
        if obj is self.view and event.type() in _VIEW_GEOMETRY:
            # the viewport takes its new size after the view's resize event: place again then
            QtCore.QTimer.singleShot(0, self, self._place)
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


ANCHORS = ("top-right", "top-left", "bottom-left", "bottom-right")


class FloatingCard(QtWidgets.QFrame):
    dock_requested = Signal()
    closed = Signal()  # the close button (``closable``)

    def __init__(
        self,
        title: str,
        view: QtWidgets.QAbstractScrollArea,
        host: QtWidgets.QWidget | None = None,
        *,
        anchor: str = "top-right",
        size: tuple[float, float] | None = None,
        dock_icon: QtWidgets.QStyle.StandardPixmap = QtWidgets.QStyle.StandardPixmap.SP_ArrowRight,
        dock_tip: str = "Put it in the side panel",
        closable: bool = False,
    ) -> None:
        """``anchor``: the corner of the view it keeps to until moved; ``size``: its first size
        as fractions (width, height) of the view (None: 320 x 260 px)."""
        super().__init__(host or view)
        if anchor not in ANCHORS:
            raise ValueError(f"anchor: one of {', '.join(ANCHORS)}")
        self.view = view
        self.anchor = anchor
        self.size_share = size
        self.right_inset = 0  # px kept free at the view's right edge (the button column)
        self.bottom_inset = 0  # px kept free at the bottom (the message bubble)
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
        self.dock_button.setIcon(self.style().standardIcon(dock_icon))
        self.dock_button.setAutoRaise(True)
        self.dock_button.setToolTip(dock_tip)
        self.dock_button.clicked.connect(self.dock_requested)
        self.close_button = QtWidgets.QToolButton()
        self.close_button.setIcon(
            self.style().standardIcon(QtWidgets.QStyle.StandardPixmap.SP_TitleBarCloseButton)
        )
        self.close_button.setAutoRaise(True)
        self.close_button.setToolTip("Close it (its button brings it back)")
        self.close_button.clicked.connect(self.closed)
        self.close_button.setVisible(closable)
        self.title_row = row = QtWidgets.QHBoxLayout(self.title_bar)
        row.setContentsMargins(8, 2, 2, 2)
        row.addWidget(self.title, 1)
        row.addWidget(self.dock_button)
        row.addWidget(self.close_button)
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
        self.moved = False  # the person moved it: it no longer keeps to its corner
        self._sized = size is None  # the first size from ``size`` is set when first placed
        self.opacity = 1.0
        self.resize(320, 260)
        view.installEventFilter(self)
        self.hide()

    def set_content(self, widget: QtWidgets.QWidget) -> None:
        self.body.addWidget(widget, 1)
        widget.show()

    def add_controls(self, controls: QtWidgets.QWidget, show_title: bool = True) -> None:
        """A panel's own controls in the title row, after the title (or instead of it)."""
        self.title_row.insertWidget(1, controls, 1)
        controls.show()
        self.title.setVisible(show_title)
        if not show_title:
            self.title_row.setStretch(0, 0)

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
        """In its corner (until moved), ``height`` tall if given, inside the view."""
        port = _port(self, self.view)
        if not self._sized and port.width() > 1:
            self._sized = True
            w, h = self.size_share or (0, 0)
            self.resize(max(int(port.width() * w), 240), max(int(port.height() * h), 140))
        if height is not None:
            self.resize(self.width(), min(max(height, 120), port.height() - 2 * MARGIN))
        if not self.moved:
            if self.anchor.endswith("right"):
                x = port.right() - self.right_inset - self.width() - MARGIN + 1
            else:
                x = port.left() + MARGIN
            if self.anchor.startswith("top"):
                y = port.top() + MARGIN
            else:
                y = port.bottom() - self.bottom_inset - self.height() - MARGIN + 1
            self.move(x, y)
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
            # the viewport takes its new size after the view's resize event: place again then
            QtCore.QTimer.singleShot(0, self, self.place)
        return False


class ButtonColumn(QtWidgets.QWidget):
    """Medium buttons down the view's top right edge, a small gap between them, each with a
    frame of its own. ``add`` makes one (checkable: checked while its panel shows)."""

    BUTTON = 40  # px
    ICON = 24  # px
    GAP = 6  # px

    def __init__(
        self, view: QtWidgets.QAbstractScrollArea, host: QtWidgets.QWidget | None = None
    ) -> None:
        super().__init__(host or view)
        self.view = view
        self.buttons: dict[str, QtWidgets.QToolButton] = {}
        self.setObjectName("panel-buttons")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setStyleSheet(
            "QToolButton#panel-button { background: palette(button); color: palette(button-text);"
            " border: 1px solid palette(mid); border-radius: 7px; }"
            " QToolButton#panel-button:hover { border-color: palette(highlight); }"
            " QToolButton#panel-button:checked { background: palette(highlight);"
            " color: palette(highlighted-text); border-color: palette(highlight); }"
            " QToolButton#panel-button:disabled { background: palette(window);"
            " color: palette(mid); border-color: palette(midlight); }"
        )
        self.column = QtWidgets.QVBoxLayout(self)
        self.column.setContentsMargins(0, 0, 0, 0)
        self.column.setSpacing(self.GAP)
        view.installEventFilter(self)
        self.hide()

    def add(self, name: str, icon, tip: str) -> QtWidgets.QToolButton:
        b = QtWidgets.QToolButton(self)
        b.setObjectName("panel-button")
        b.setIcon(icon)
        b.setIconSize(QtCore.QSize(self.ICON, self.ICON))
        b.setFixedSize(self.BUTTON, self.BUTTON)
        b.setCheckable(True)
        b.setToolTip(tip)
        b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        self.column.addWidget(b)
        b.show()  # added to a shown column, a child stays hidden until shown
        self.buttons[name] = b
        self.show()
        self.place()
        return b

    def set_available(self, name: str, available: bool, why: str = "") -> None:
        """Grey out a button whose panel cannot be used now (``why`` joins its tool tip)."""
        b = self.buttons[name]
        b.setEnabled(available)
        tip = b.toolTip().split("\n")[0]
        b.setToolTip(tip if available or not why else f"{tip}\n{why}")

    def place(self) -> None:
        self.adjustSize()
        self.column.activate()  # the buttons' places now, not at the next layout pass
        port = _port(self, self.view)
        self.move(port.right() - self.width() - MARGIN + 1, port.top() + MARGIN)
        self.raise_()

    def eventFilter(self, obj, event) -> bool:  # noqa: N802 - Qt override
        if obj is self.view and event.type() in _VIEW_GEOMETRY:
            # the viewport takes its new size after the view's resize event: place again then
            QtCore.QTimer.singleShot(0, self, self.place)
        return False


class ButtonRow(QtWidgets.QWidget):
    """Text buttons along the view's bottom edge, centred, a small gap between them; at most
    one is checked. ``set_choices`` replaces them; ``chosen`` says which was pressed."""

    chosen = Signal(str)
    HEIGHT = 30  # px
    GAP = 6  # px

    def __init__(
        self, view: QtWidgets.QAbstractScrollArea, host: QtWidgets.QWidget | None = None
    ) -> None:
        super().__init__(host or view)
        self.view = view
        self.buttons: dict[str, QtWidgets.QToolButton] = {}
        self.setObjectName("choice-buttons")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setStyleSheet(
            "QToolButton#choice-button { background: palette(button); color: palette(button-text);"
            " border: 1px solid palette(mid); border-radius: 7px; padding: 0 10px; }"
            " QToolButton#choice-button:hover { border-color: palette(highlight); }"
            " QToolButton#choice-button:checked { background: palette(highlight);"
            " color: palette(highlighted-text); border-color: palette(highlight); }"
        )
        self.row = QtWidgets.QHBoxLayout(self)
        self.row.setContentsMargins(0, 0, 0, 0)
        self.row.setSpacing(self.GAP)
        self.group = QtWidgets.QButtonGroup(self)
        self.group.setExclusive(True)
        view.installEventFilter(self)
        self.hide()

    def set_choices(self, choices) -> None:
        """``choices``: (name, text, tool tip) each, in order; none hides the row."""
        for b in self.buttons.values():
            self.group.removeButton(b)
            self.row.removeWidget(b)
            b.deleteLater()
        self.buttons = {}
        for name, text, tip in choices:
            b = QtWidgets.QToolButton(self)
            b.setObjectName("choice-button")
            b.setText(text)
            b.setToolTip(tip)
            b.setCheckable(True)
            b.setFixedHeight(self.HEIGHT)
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _=False, n=name: self.chosen.emit(n))
            self.group.addButton(b)
            self.row.addWidget(b)
            b.show()
            self.buttons[name] = b
        self.setVisible(bool(self.buttons))
        self.place()

    def check(self, name: str | None) -> None:
        """Mark ``name`` as the current choice (None: none)."""
        if name is None:
            self.group.setExclusive(False)
            for b in self.buttons.values():
                b.setChecked(False)
            self.group.setExclusive(True)
        elif name in self.buttons:
            self.buttons[name].setChecked(True)

    def reserved(self) -> int:
        """Height kept free above the view's bottom edge while the row shows."""
        return self.HEIGHT + MARGIN if self.buttons else 0

    def place(self) -> None:
        self.adjustSize()
        self.row.activate()
        port = _port(self, self.view)
        x = port.left() + max((port.width() - self.width()) // 2, MARGIN)
        self.move(x, port.bottom() - self.height() - MARGIN + 1)
        self.raise_()

    def eventFilter(self, obj, event) -> bool:  # noqa: N802 - Qt override
        if obj is self.view and event.type() in _VIEW_GEOMETRY:
            # the viewport takes its new size after the view's resize event: place again then
            QtCore.QTimer.singleShot(0, self, self.place)
        return False
