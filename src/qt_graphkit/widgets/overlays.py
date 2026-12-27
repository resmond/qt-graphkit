"""Panels drawn over the graph view (D27): a message bubble and a floating card.

Both are child widgets laid over the view (a ``QGraphicsView``), so they stay where they are on
the screen while the graph pans and zooms under them, and clicks on them never reach the scene.
Their parent is ``host`` (default: the view), an ancestor of the view: the graph widget passes
itself, so NodeGraphQt's dark style sheet (set on its own widget, for every ``QWidget`` in it)
does not reach them, and they are drawn in the application's colours.

- ``MessageBubble``: what the view has to say ("28 nodes shown"), in a compact rounded box at
  the bottom left. It stays until it is clicked or the graph view changes again (the host calls
  ``dismiss``). It is a ``QLabel``: ``text()`` keeps the last message after it is dismissed.
  A host may seat it in its status bar instead (``sit_in``, D73): then it says the bar's own
  messages too, each for a while, and nothing in between.
- ``FloatingCard``: a panel (the property panel) in a card with a title bar. Dragging the title
  bar with the left button moves it; the corner grip resizes it; a button asks to put it back in
  its side panel (``dock_requested``). It keeps to the right edge until it is moved, and stays
  inside the view when the view is resized. ``set_opacity`` below 1 lets the graph show through.
  Other panels use it too: ``anchor`` names the corner it keeps to, ``size`` its first size as
  fractions of the view, ``add_controls`` puts the panel's own controls in its title row, and
  ``closable`` adds a close button (``closed``). ``grant`` gives it another place for a while
  (``room``), and its own again afterwards; ``by_hand`` says that the person placed it.
- ``ButtonColumn``: medium buttons down the view's top right edge, each on its own (not a
  toolbar), that show and hide panels; a host greys out one that cannot be used now.
- ``ButtonRow``: text buttons along the bottom edge, centred, one of them checked: choices a
  host offers (a journey's guesses). The message bubble stands above it while it shows.
- ``ActionRing``: small text buttons around the selected node (D30), the actions a host offers
  on it. They fade in quickly while the cursor is near the node, out when the cursor moves away
  or one is chosen (so they never hide the graph for long), and back when the cursor returns.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING

from graphkit_core.messages import PROBLEM, SIGN, Messages
from graphkit_core.mwidget import design as D

from qt_graphkit._qt import Qt, QtCore, QtGui, QtWidgets, Signal
from qt_graphkit.widgets.look import icon, scheme_at, wear_icon

if TYPE_CHECKING:
    from qt_graphkit.widgets.bottom import Bottom

CAPTURE = "capture"  # the capture window's object name
MARGIN = 10  # px between an overlay and the view's edge
MESSAGE_SIZES = {"compact": 0.9, "normal": 1.0, "large": 1.25}  # font scale
MESSAGE_WIDTH = 0.6  # of the view's width, at most
MESSAGE_MS = 10_000  # how long a message of the view stands in the status bar
WIDEST = (1 << 24) - 1  # Qt's QWIDGETSIZE_MAX: no limit
BUSY = "..."  # the end of a message that says something is going on: it stays
_VIEW_GEOMETRY = (QtCore.QEvent.Type.Resize, QtCore.QEvent.Type.Move)


def status_bar_of(window: QtWidgets.QWidget) -> QtWidgets.QStatusBar | None:
    """A main window's own status bar, if it has one (it may be hidden)."""
    if not isinstance(window, QtWidgets.QMainWindow):
        return None
    find = Qt.FindChildOption.FindDirectChildrenOnly
    bars = window.findChildren(QtWidgets.QStatusBar, "", find)
    return bars[-1] if bars else None  # the last: one just replaced is still a child for a while


class StatusBarWatch(QtCore.QObject):
    """Says when a window's status bar was given another size, place or content, once Qt has laid
    it out: what stands in it or over it is placed again then. The host may change the bar at any
    time, without the window's size changing."""

    changed = Signal()

    def __init__(self, window: QtWidgets.QWidget, parent: QtCore.QObject) -> None:
        super().__init__(parent)
        self.window = window
        self._bar: QtWidgets.QStatusBar | None = None
        self._soon = QtCore.QTimer(self)
        self._soon.setSingleShot(True)
        self._soon.setInterval(0)
        self._soon.timeout.connect(self._say)
        window.installEventFilter(self)
        self._find()

    def _find(self) -> None:
        bar = status_bar_of(self.window)
        if bar is not self._bar:
            self._bar = bar
            if bar is not None:
                bar.installEventFilter(self)

    def _say(self) -> None:
        self._find()  # the host may have given the window another one
        self.changed.emit()

    def eventFilter(self, obj, event) -> bool:  # noqa: N802 - Qt override
        kinds = QtCore.QEvent.Type
        if event.type() == kinds.LayoutRequest or (
            obj is not self.window
            and event.type() in (kinds.Resize, kinds.Move, kinds.Show, kinds.Hide)
        ):
            self._soon.start()
        return False


def window_room(window: QtWidgets.QWidget) -> QtCore.QRect:
    """Where panels over a window may stand: a main window's menu bar, the line of stages below
    it and the status bar stay uncovered; all of any other widget."""
    rect = window.rect()
    if isinstance(window, QtWidgets.QMainWindow):
        tops = [window.menuWidget()]
        tops += [b for b in window.findChildren(QtWidgets.QToolBar) if window is b.parentWidget()]
        for w in tops:
            if w is not None and w.isVisibleTo(window) and w.width() >= w.height():
                rect.setTop(max(rect.top(), w.geometry().bottom() + 1))
        bar = status_bar_of(window)
        if bar is not None and bar.isVisibleTo(window) and bar.y() > rect.top():
            rect.setBottom(min(rect.bottom(), bar.y() - 1))
    return rect


def room_above(window: QtWidgets.QWidget) -> QtCore.QRect:
    """``window_room`` without the strip of the capture window, while that is there (D51)."""
    rect = window_room(window)
    bar = window.findChild(QtWidgets.QFrame, CAPTURE, Qt.FindChildOption.FindDirectChildrenOnly)
    if bar is not None and bar.isVisible():
        rect.setBottom(min(rect.bottom(), bar.y() - 1))
    return rect


def label_sheet(name: str) -> str:
    """The look of what rests along the bottom of the window (a card's label, the message
    bubble): one sheet, for the ``QLabel`` of that object name (D72)."""
    return (
        f"QLabel#{name} {{ background: palette(window); color: palette(window-text);"
        f" border: {D.BORDER['thin']}px solid palette(mid);"
        f" border-radius: {D.radius('medium')}px; padding: {D.BORDER['thin']}px {D.space(1)}px; }}"
    )


def box_sheet(name: str, colours: dict[str, str]) -> str:
    """The rounded box around things that belong together in a bar (``name``: the frame's)."""
    return (
        f"*#{name} {{ border: {D.BORDER['thin']}px solid {colours['border-strong']};"
        f" border-radius: {D.radius('large')}px; padding: {D.space(0)}px; }}"
    )


def seat_sheet(name: str, scheme: str = "dark", alone: bool = False) -> str:
    """The look of a card's label in a bar (``card.sit``): a flat button, blue while open;
    ``alone``: a sign in a rounded bubble of its own."""
    c = D.COLOURS[scheme]
    thin, s0, s1 = D.BORDER["thin"], D.space(0), D.space(1)
    name = f"*#{name}"
    edge, corner = (c["border-strong"], "large") if alone else ("transparent", "small")
    return (
        f"{name} {{ border: {thin}px solid {edge}; padding: {s0}px {s1}px;"
        f" border-radius: {D.radius(corner)}px; }}"
        f" {name}:hover {{ background: {c['hover']}; }}"
        f' {name}[open="true"] {{ background: {c["accent-soft"]}; color: {c["accent-text"]};'
        f" border-color: {c['accent']}; }}"
    )


class Aside:
    """For what belongs to the graph: away while the graph is off stage (D47), and afterwards as
    it would be if the graph had been there all the time."""

    _aside = False
    _wanted = False

    def setVisible(self, on: bool) -> None:  # noqa: N802 - Qt's name
        self._wanted = bool(on)
        super().setVisible(self._wanted and not self._aside)

    def set_aside(self, on: bool) -> None:
        if on != self._aside:
            self._aside = on
            super().setVisible(self._wanted and not on)


def _port(overlay: QtWidgets.QWidget, view: QtWidgets.QWidget) -> QtCore.QRect:
    """The view's viewport (all of a view that has none; of a main window its
    ``window_room``), in the overlay's parent's coordinates."""
    if isinstance(view, QtWidgets.QMainWindow) and overlay.parentWidget() is view:
        return window_room(view)
    vp = view.viewport() if isinstance(view, QtWidgets.QAbstractScrollArea) else view
    parent = overlay.parentWidget()
    if parent is vp or parent is None:
        origin = QtCore.QPoint(0, 0)
    elif parent.isAncestorOf(vp):
        origin = vp.mapTo(parent, QtCore.QPoint(0, 0))
    else:  # not laid out in the host yet
        origin = QtCore.QPoint(0, 0)
    return QtCore.QRect(origin, vp.size())


class MessageBubble(Aside, QtWidgets.QLabel):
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
        self._bottom: Bottom | None = None  # the window's controls it stands among (D72)
        self.bottom_inset = 0  # px kept free below it (a button row)
        self._quiet: Callable[[str], bool] | None = None  # in a status bar: not said there
        self._own, self._bars = False, ""  # there: whether its text is said; the bar's message
        self.messages = Messages()  # what the host says by its kind (``say``); a problem stays
        self._read = False  # a problem with no room for its words was opened by a click
        self._bar: QtWidgets.QStatusBar | None = None
        self._passing = QtCore.QTimer(self)
        self._passing.setSingleShot(True)
        self._passing.timeout.connect(self._say_now)
        self._back = QtCore.QTimer(self)
        self._back.setSingleShot(True)
        self._back.setInterval(MESSAGE_MS)
        self._back.timeout.connect(self.dismiss)
        self.set_size("compact")
        view.installEventFilter(self)
        if isinstance(view, QtWidgets.QMainWindow):  # else the view is resized with the bar
            StatusBarWatch(view, self).changed.connect(self._place)
        self.hide()

    def set_size(self, name: str) -> None:
        """compact (the default), normal or large; in a status bar it has the bar's size."""
        if name not in MESSAGE_SIZES:
            raise ValueError(f"message size: one of {', '.join(MESSAGE_SIZES)}")
        self.size_name = name
        if self._quiet is not None:
            return
        base = QtWidgets.QApplication.font().pointSizeF()
        pt = max(base * MESSAGE_SIZES[name], 6.0)
        pad = round(3 * MESSAGE_SIZES[name])
        self.setStyleSheet(
            label_sheet("message-bubble")
            + f" QLabel#message-bubble {{ font-size: {pt:.1f}pt; padding: {pad}px {2 * pad}px; }}"
        )
        self._place()

    def stand_along(self, bottom: Bottom, name: str = "messages") -> None:
        """Stand along the bottom of the window from now on, if its order lists ``name``: beside
        the labels there, inside the view, above what ``bottom_inset`` keeps free."""
        if not bottom.lists(name):
            return
        self._bottom, self._name = bottom, name

        def room() -> QtCore.QRect:
            port = _port(self, self.view).adjusted(MARGIN, MARGIN, -MARGIN, -MARGIN)
            return port.translated(self.parentWidget().mapTo(bottom.window, QtCore.QPoint(0, 0)))

        bottom.add(
            name,
            self,
            here=lambda: self.parentWidget().isVisibleTo(bottom.window),
            room=room,
            lift=lambda: self.bottom_inset,
        )
        self._place()

    @property
    def seated(self) -> bool:
        """Whether it stands in a status bar."""
        return self._quiet is not None

    def sit_in(self, bar: QtWidgets.QStatusBar, quiet: Callable[[str], bool]) -> None:
        """Be the one place for messages in ``bar`` from now on: the host puts it where they are
        to stand. It says the bar's own messages (``showMessage``) while they last, else its own
        text for a while, else nothing. A text that is ``quiet`` is kept but not said."""
        self._quiet, self._bar = quiet, bar
        if self._bottom is not None:
            self._bottom.remove(self._name)
            self._bottom = None
        self.setStyleSheet("")
        self.setProperty("bar-font", True)
        self.setContentsMargins(D.space(3), 0, D.space(2), 0)
        self.setWordWrap(False)
        self.setMaximumWidth(WIDEST)
        self.setCursor(Qt.CursorShape.ArrowCursor)
        policy = QtWidgets.QSizePolicy.Policy
        self.setSizePolicy(policy.Ignored, policy.Preferred)  # the room left: never more
        bar.messageChanged.connect(self._bar_says)
        self._bar_says(bar.currentMessage())
        self.dismiss()

    def _bar_says(self, text: str) -> None:
        self._bars = text or ""
        self._say_now()

    def say(self, kind: str, text: str, about: str = "", seconds: float = 0) -> None:
        """A message by its kind (``graphkit_core.messages``): a report leaves by itself, a problem
        stays until it is dismissed or the same action (``about``) succeeds."""
        if self._quiet is None:
            self.setText(f"{SIGN} {text}" if kind == PROBLEM else text)
            return
        self._own = False
        self.messages.say(kind, text, about, seconds or MESSAGE_MS / 1000)
        if self._bar is not None and self._bars:
            self._bar.clearMessage()  # the newest is what stands there
        self._say_now()

    def solved(self, about: str) -> None:
        """The action went well: a problem about it goes."""
        self.messages.solved(about)
        self._say_now()

    def _problem(self) -> bool:
        """Whether a problem is what stands there now."""
        now = self.messages.now()
        return not self._bars and not self._own and now is not None and now.kind == PROBLEM

    def said(self) -> str:
        """What stands in the status bar now ("" for nothing)."""
        now = self.messages.now()
        return self._bars or (self.text() if self._own else "") or (now.shown if now else "")

    def _say_now(self) -> None:
        wait = self.messages.wait()
        if wait is not None:
            self._passing.start(int(wait * 1000) + 1)
        problem, said = self._problem(), self.said()
        self._read = False
        self.setMinimumWidth(self.fontMetrics().height() if problem else 0)  # its sign, always
        self.setToolTip(f"{said}\nClick to dismiss" if problem else said)
        shape = Qt.CursorShape
        self.setCursor(shape.PointingHandCursor if problem else shape.ArrowCursor)
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt override
        """In a status bar, a text that does not fit ends in "…" (all of it is in the tip)."""
        if self._quiet is None:
            super().paintEvent(event)
            return
        painter = QtGui.QPainter(self)
        room, elide = self.contentsRect(), Qt.TextElideMode.ElideRight
        if self._problem():  # its own colour, a sign before it, and a × to send it away
            side, scheme = self.fontMetrics().height(), scheme_at()
            if self._cramped():
                painter.setPen(QtGui.QColor(D.colour(scheme, "error")))
                painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, SIGN)
                return
            at = QtCore.QRect(room.right() - side, 0, side, side)
            at.moveCenter(QtCore.QPoint(at.center().x(), room.center().y()))
            icon("x", scheme).paint(painter, at)
            room.setRight(at.left() - D.space(1))
            painter.setPen(QtGui.QColor(D.colour(scheme, "error")))
        text = self.fontMetrics().elidedText(self.said(), elide, room.width())
        painter.drawText(room, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, text)

    def _cramped(self) -> bool:
        """Whether there is no room for words: a problem then shows its sign alone."""
        return self.contentsRect().width() < 8 * self.fontMetrics().height()

    def setText(self, text: str) -> None:  # noqa: N802 - Qt's name
        super().setText(text)
        if self._quiet is not None:
            self._own = bool(text) and not self._quiet(text)
            self._back.start() if self._own and not text.endswith(BUSY) else self._back.stop()
            self._say_now()
            return
        if text:
            self._place()
            self.show()
            self.raise_()
        else:
            self.hide()

    def dismiss(self) -> None:
        if self._quiet is not None:
            if self._problem():
                if self._cramped() and not self._read:  # read it first, then send it away
                    self._read = True
                    at = self.mapToGlobal(QtCore.QPoint(0, 0))
                    QtWidgets.QToolTip.showText(at, self.toolTip(), self)
                    return
                self.messages.dismiss()
            self._own = False
            self._back.stop()
            self._say_now()
        else:
            self.hide()

    def mousePressEvent(self, event) -> None:  # noqa: N802 - Qt override
        self.dismiss()

    def _place(self) -> None:
        if self._quiet is not None:
            return
        port = _port(self, self.view)
        self.setMaximumWidth(max(int(port.width() * MESSAGE_WIDTH), 120))
        self.adjustSize()
        if self._bottom is not None:
            at = self._bottom.where(self._name, self.size())
            self.move(self.parentWidget().mapFrom(self._bottom.window, at))
        else:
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
        self._dragged = False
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
            self.card.keep_grant()
            self._dragged = True
            self.card.move_to(event.globalPosition().toPoint() - self._grab, moved=True)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802 - Qt override
        self._grab = None
        if self._dragged:
            self._dragged = False
            self.card.by_hand.emit()
        self.setCursor(Qt.CursorShape.OpenHandCursor)


ANCHORS = ("top-right", "top-left", "bottom-left", "bottom-right")


class FloatingCard(Aside, QtWidgets.QFrame):
    dock_requested = Signal()
    closed = Signal()  # the close button (``closable``)
    share_changed = Signal(float, float)  # the person resized it: its shares of the view
    by_hand = Signal()  # the person moved or resized it, and let go

    def __init__(
        self,
        title: str,
        view: QtWidgets.QAbstractScrollArea,
        host: QtWidgets.QWidget | None = None,
        *,
        anchor: str = "top-right",
        size: tuple[float, float] | None = None,
        dock_icon: str = "panel-right",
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
        # the card's content follows the card, not the desk panel it floats in: the panel's
        # content style (and, with style sheet propagation, its text colour) would reach the
        # widgets inside and put the panel's tone on the card's ground; the nearer sheet wins
        self.setStyleSheet(
            "QFrame#floating-card { background: palette(window);"
            f" border: {D.BORDER['thin']}px solid palette(mid);"
            f" border-radius: {D.radius('medium')}px; }}"
            " QFrame#floating-card QWidget { color: palette(window-text); }"
            " QFrame#floating-card QAbstractItemView, QFrame#floating-card QAbstractScrollArea"
            " { background: palette(base); color: palette(text);"
            " selection-background-color: palette(highlight);"
            " selection-color: palette(highlighted-text); }"
            " QFrame#floating-card QAbstractItemView::item:selected"
            " { background: palette(highlight); color: palette(highlighted-text); }"
            " QFrame#floating-card QHeaderView::section { background: palette(button);"
            " color: palette(button-text); }"
        )
        self.title_bar = _TitleBar(self)
        self.title = QtWidgets.QLabel(title)
        font = self.title.font()
        font.setBold(True)
        self.title.setFont(font)
        self.dock_button = QtWidgets.QToolButton()
        wear_icon(self.dock_button, dock_icon)
        self.dock_button.setAutoRaise(True)
        self.dock_button.setToolTip(dock_tip)
        self.dock_button.clicked.connect(self.dock_requested)
        self.close_button = QtWidgets.QToolButton()
        wear_icon(self.close_button, "x")
        self.close_button.setAutoRaise(True)
        self.close_button.setToolTip("Close it (its button brings it back)")
        self.close_button.clicked.connect(self.closed)
        self.close_button.setVisible(closable)
        self.dock_button.setProperty("control", "float")
        self.close_button.setProperty("control", "close")
        self.title_row = row = QtWidgets.QHBoxLayout(self.title_bar)
        half = D.space(0) // 2
        row.setContentsMargins(D.space(1), half, half, half)
        row.addWidget(self.title, 1)
        row.addWidget(self.dock_button)
        row.addWidget(self.close_button)
        self.body = QtWidgets.QVBoxLayout()
        self.body.setContentsMargins(D.space(0), 0, D.space(0), 0)
        grip_row = QtWidgets.QHBoxLayout()
        grip_row.setContentsMargins(0, 0, 0, 0)
        grip_row.addStretch(1)
        self.grip = QtWidgets.QSizeGrip(self)
        self.grip.installEventFilter(self)
        grip_row.addWidget(self.grip)
        layout = QtWidgets.QVBoxLayout(self)
        edge = D.BORDER["thin"]  # room for the frame's own border
        layout.setContentsMargins(edge, edge, edge, edge)
        layout.setSpacing(0)
        layout.addWidget(self.title_bar)
        layout.addLayout(self.body, 1)
        layout.addLayout(grip_row)
        self.moved = False  # the person moved it: it no longer keeps to its corner
        self._sized = size is None  # else its size follows the view's until the person resizes it
        self.opacity = 1.0
        self._granted: QtCore.QRect | None = None  # a place for a while, instead of its own
        self._own = QtCore.QRect()  # where it was before that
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
        if self._granted is not None:
            self.setGeometry(self._granted)
            return
        port = _port(self, self.view)
        if not self._sized and port.width() > 1:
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

    def set_share(self, width: float, height: float) -> None:
        """Its size, as shares of the view's, kept as the view is resized."""
        self.size_share = (min(max(width, 0.1), 1.0), min(max(height, 0.1), 1.0))
        self._sized = False
        self.place()

    def grant(self, rect: QtCore.QRect | None) -> None:
        """Another place for a while, in the parent's coordinates; None: its own again."""
        if rect is not None:
            if self._granted is None:
                self._own = self.geometry()
            self._granted = QtCore.QRect(rect)
            self.setGeometry(rect)
            self.raise_()
        elif self._granted is not None:
            self._granted = None
            self.setGeometry(self._own)
            self.place()

    def keep_grant(self) -> None:
        """The person takes it from where it is now: that is its own place and size."""
        if self._granted is not None:
            self._granted = None
            at, port = self.pos(), _port(self, self.view)
            self.set_share(
                self.width() / max(port.width(), 1), self.height() / max(port.height(), 1)
            )
            self.move_to(at)

    def _resized(self) -> None:
        """The person let go of the grip: that share of the view, from now on."""
        self.keep_grant()
        port = _port(self, self.view)
        if port.width() > 1 and port.height() > 1:
            share = (self.width() / port.width(), self.height() / port.height())
            self.set_share(*share)
            self.share_changed.emit(*self.size_share)
            self.by_hand.emit()

    def move_to(self, pos: QtCore.QPoint, moved: bool = False) -> None:
        port = _port(self, self.view)
        x = min(max(pos.x(), port.left()), max(port.right() - self.width() + 1, port.left()))
        y = min(max(pos.y(), port.top()), max(port.bottom() - self.height() + 1, port.top()))
        self.move(x, y)
        self.raise_()
        self.moved = self.moved or moved

    def eventFilter(self, obj, event) -> bool:  # noqa: N802 - Qt override
        if obj is self.grip and event.type() == QtCore.QEvent.Type.MouseButtonRelease:
            QtCore.QTimer.singleShot(0, self, self._resized)
        if obj is self.view and event.type() in _VIEW_GEOMETRY:
            # the viewport takes its new size after the view's resize event: place again then
            QtCore.QTimer.singleShot(0, self, self.place)
        return False


NO_NEWS, NEWS, WAITING = NEWS_LEVELS = ("", "news", "waiting")
DOT = 9  # px: a mark on a button


class PanelButton(QtWidgets.QToolButton):
    """A panel's button, with a mark on it when there is something new behind it: a filled dot for
    what waits for the person, a ring for news. Shape tells them apart as well as colour."""

    level = NO_NEWS

    def set_news(self, level: str, why: str = "") -> None:
        if level not in NEWS_LEVELS:
            raise ValueError(f"news: one of {', '.join(map(repr, NEWS_LEVELS))}")
        first = self.toolTip().split("\n")[0]
        self.level = level
        self.setToolTip(f"{first}\n{why}" if level and why else first)
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt override
        super().paintEvent(event)
        if not self.level:
            return
        c = D.COLOURS[scheme_at()]
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        edge = D.space(0)
        spot = QtCore.QRectF(self.width() - DOT - edge, edge, DOT, DOT)
        p.setPen(QtGui.QPen(QtGui.QColor(c["surface"]), 2))  # it stands clear of the icon
        p.setBrush(QtGui.QColor(c["surface"]))
        p.drawEllipse(spot)
        if self.level == WAITING:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QtGui.QColor(c["mark"]))
            p.drawEllipse(spot)
        else:
            p.setPen(QtGui.QPen(QtGui.QColor(c["accent"]), 2))
            p.drawEllipse(spot.adjusted(1, 1, -1, -1))


class ButtonColumn(Aside, QtWidgets.QWidget):
    """Medium buttons down the view's top right edge, a small gap between them, each with a
    frame of its own. ``add`` makes one (checkable: checked while its panel shows)."""

    BUTTON = 40  # px
    ICON = 20  # px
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
            "QToolButton#panel-button { background: palette(window); color: palette(button-text);"
            f" border: {D.BORDER['thin']}px solid palette(mid);"
            f" border-radius: {D.radius('large')}px; }}"
            " QToolButton#panel-button:hover { background: palette(button); }"
            " QToolButton#panel-button:checked { background: palette(highlight);"
            " color: palette(highlighted-text); border-color: palette(link); }"
            " QToolButton#panel-button:disabled { background: palette(window);"
            " color: palette(mid); border-color: palette(midlight); }"
        )
        self.column = QtWidgets.QVBoxLayout(self)
        self.column.setContentsMargins(0, 0, 0, 0)
        self.column.setSpacing(self.GAP)
        view.installEventFilter(self)
        self.hide()

    def add(self, name: str, icon, tip: str) -> QtWidgets.QToolButton:
        b = PanelButton(self)
        b.setObjectName("panel-button")
        if isinstance(icon, str):
            wear_icon(b, icon)
        else:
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

    def adopt(self, bar: QtWidgets.QWidget) -> None:
        """Let an MWidget bar (a column, qt-graphkit D63) hold the buttons: the host offers
        them to it as parts, and the person moves, hides or renames them there."""
        self.column.addWidget(bar)
        bar.show()
        bar.rebuilt.connect(self.place)
        self.place()

    def set_available(self, name: str, available: bool, why: str = "") -> None:
        """Grey out a button whose panel cannot be used now (``why`` joins its tool tip)."""
        b = self.buttons[name]
        b.setEnabled(available)
        tip = b.toolTip().split("\n")[0]
        b.setToolTip(tip if available or not why else f"{tip}\n{why}")

    def set_news(self, name: str, level: str, why: str = "") -> None:
        """A mark on a panel's button, wherever the person has put it: ``NEWS``, ``WAITING`` or
        none; ``why`` joins its tool tip."""
        self.buttons[name].set_news(level, why)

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


class ButtonRow(Aside, QtWidgets.QWidget):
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
            f" border: {D.BORDER['thin']}px solid palette(mid);"
            f" border-radius: {D.radius('large')}px; padding: 0 {D.space(1)}px; }}"
            " QToolButton#choice-button:hover { border-color: palette(link); }"
            " QToolButton#choice-button:checked { background: palette(highlight);"
            " color: palette(highlighted-text); border-color: palette(link); }"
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


class ActionRing(QtCore.QObject):
    """Buttons around a node: ``show_for(node_id, actions)`` with (name, text, tool tip,
    available) each; ``chosen(node_id, name)`` when one is pressed; ``clear()`` takes them away.

    ``locate(node_id)`` (set by the host) gives the node's rectangle in the viewport's
    coordinates, or None when it is not shown; the ring follows it as it moves (a glide). A
    small node has its buttons in columns either side of it (one side only near the view's
    edge); a wide one (a posed focus) in a row above it, or below when there is no room above.
    Each button is a child of the host, so clicks between them reach the graph.
    """

    chosen = Signal(str, str)  # node id, action name
    FADE_IN_MS = 120
    FADE_OUT_MS = 160
    POLL_MS = 60  # how often the cursor and the node are looked at
    NEAR = 28  # px around the node and the buttons that count as near
    GAP = 8  # px between the node and its buttons
    HEIGHT = 24  # px

    def __init__(
        self, view: QtWidgets.QAbstractScrollArea, host: QtWidgets.QWidget | None = None
    ) -> None:
        super().__init__(host or view)
        self.view = view
        self.host = host or view
        self.node_id: str | None = None
        self.buttons: list[QtWidgets.QToolButton] = []
        self.locate: Callable[[str], QtCore.QRect | None] = lambda _id: None
        self.cursor: Callable[[], QtCore.QPoint] = lambda: self.host.mapFromGlobal(
            QtGui.QCursor.pos()
        )
        self.opacity = 0.0
        self.target = 0.0
        self.aside = False  # the graph is off stage
        self.resting = False  # after a choice: hidden until the cursor leaves and returns
        self._anim = QtCore.QVariantAnimation(self)
        self._anim.valueChanged.connect(lambda v: self._set_opacity(float(v)))
        self._poll = QtCore.QTimer(self)
        self._poll.setInterval(self.POLL_MS)
        self._poll.timeout.connect(self.update)

    # ---- what is offered -----------------------------------------------------------------
    def show_for(self, node_id: str, actions) -> None:
        """Offer ``actions`` (name, text, tip, available) on ``node_id``; none: clear."""
        actions = list(actions)
        if not actions:
            self.clear()
            return
        same = node_id == self.node_id
        self._drop_buttons()
        self.node_id = node_id
        for name, text, tip, available in actions:
            b = QtWidgets.QToolButton(self.host)
            b.setObjectName("action-button")
            b.setText(text)
            b.setToolTip(tip)
            b.setEnabled(bool(available))
            b.setFixedHeight(self.HEIGHT)
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setStyleSheet(
                "QToolButton#action-button { background: palette(window);"
                " color: palette(window-text);"
                f" border: {D.BORDER['thin']}px solid palette(link);"
                f" border-radius: {self.HEIGHT // 2}px; padding: 0 {D.space(1)}px; }}"
                " QToolButton#action-button:hover { background: palette(highlight);"
                " color: palette(highlighted-text); }"
                " QToolButton#action-button:disabled { color: palette(mid);"
                " border-color: palette(mid); }"
            )
            effect = QtWidgets.QGraphicsOpacityEffect(b)
            effect.setOpacity(self.opacity)
            b.setGraphicsEffect(effect)
            b.clicked.connect(lambda _=False, n=name: self._choose(n))
            b.adjustSize()
            b.setVisible(self.opacity > 0)
            self.buttons.append(b)
        if not same:
            self.resting = False
            self._set_opacity(0.0)
        self._poll.start()
        self.update()

    def clear(self) -> None:
        self._poll.stop()
        self._anim.stop()
        self._drop_buttons()
        self.node_id, self.opacity, self.target, self.resting = None, 0.0, 0.0, False

    def set_aside(self, on: bool) -> None:
        self.aside = on
        if on:
            self._anim.stop()
            self.target = 0.0
            self._set_opacity(0.0)

    def _drop_buttons(self) -> None:
        for b in self.buttons:
            b.hide()
            b.deleteLater()
        self.buttons = []

    def _choose(self, name: str) -> None:
        node_id = self.node_id
        self.resting = True
        self._fade(0.0)
        if node_id is not None:
            self.chosen.emit(node_id, name)

    # ---- placing and fading ----------------------------------------------------------------
    def _origin(self) -> QtCore.QPoint:
        return _port(self.buttons[0], self.view).topLeft() if self.buttons else QtCore.QPoint()

    def place(self) -> QtCore.QRect | None:
        """Put the buttons around the node; the node's rectangle in the host, or None."""
        if self.node_id is None or not self.buttons:
            return None
        rect = self.locate(self.node_id)
        if rect is None:
            return None
        port = _port(self.buttons[0], self.view)
        node = rect.translated(port.topLeft())
        sizes = [b.sizeHint() for b in self.buttons]
        row = sum(s.width() for s in sizes) + self.GAP * (len(sizes) - 1)
        if node.width() > max(3 * node.height(), row):  # wide: a row above (or below)
            x = node.center().x() - row // 2
            above = node.top() - self.GAP - self.HEIGHT
            y = above if above >= port.top() + MARGIN else node.bottom() + self.GAP
            corners = []
            for s in sizes:
                corners.append(QtCore.QPoint(x, y))
                x += s.width() + self.GAP
        else:  # small: in columns either side of it, the first on the right
            sides = []
            room_right = port.right() - node.right() - MARGIN
            room_left = node.left() - port.left() - MARGIN
            wide = max(s.width() for s in sizes) + self.GAP
            if room_right >= wide and room_left >= wide:
                sides = ["right", "left"]
            else:
                sides = ["right"] if room_right >= room_left else ["left"]
            columns: dict[str, list[int]] = {side: [] for side in sides}
            for k in range(len(sizes)):
                columns[sides[k % len(sides)]].append(k)
            corners = [QtCore.QPoint()] * len(sizes)
            step = self.HEIGHT + self.GAP // 2
            for side, ks in columns.items():
                y = node.center().y() - (len(ks) * step - self.GAP // 2) // 2
                for k in ks:
                    x = node.right() + self.GAP if side == "right" else node.left() - self.GAP
                    if side == "left":
                        x -= sizes[k].width()
                    corners[k] = QtCore.QPoint(x, y)
                    y += step

        def inside(at: QtCore.QPoint, s: QtCore.QSize) -> QtCore.QRect:
            x = min(max(at.x(), port.left() + MARGIN), port.right() - s.width() - MARGIN)
            y = min(max(at.y(), port.top() + MARGIN), port.bottom() - s.height() - MARGIN)
            return QtCore.QRect(x, y, s.width(), s.height())

        c = node.center()
        for b, s, at in zip(self.buttons, sizes, corners, strict=True):
            r = inside(at, s)
            if r.intersects(node):  # pushed onto the node by the view's edge: the other side
                r = inside(QtCore.QPoint(at.x(), 2 * c.y() - at.y() - s.height()), s)
            b.setGeometry(r)
            b.raise_()
        return node

    def near(self, point: QtCore.QPoint, node: QtCore.QRect) -> bool:
        """Whether ``point`` (host coordinates) is near the node or one of its buttons."""
        m = self.NEAR
        if node.adjusted(-m, -m, m, m).contains(point):
            return True
        return any(b.geometry().adjusted(-m, -m, m, m).contains(point) for b in self.buttons)

    def update(self) -> None:
        """Follow the node; fade in while the cursor is near it, out when it is not."""
        node = self.place()
        if node is None:
            self._fade(0.0)
            return
        near = not self.aside and self.near(self.cursor(), node)
        if not near:
            self.resting = False  # it left: the next return brings the buttons back
        self._fade(1.0 if near and not self.resting else 0.0)

    def _fade(self, to: float) -> None:
        running = self._anim.state() == QtCore.QAbstractAnimation.State.Running
        if to == self.target and (running or self.opacity == to):
            return
        self.target = to
        self._anim.stop()
        self._anim.setStartValue(self.opacity)
        self._anim.setEndValue(to)
        span = abs(to - self.opacity)
        self._anim.setDuration(
            max(1, round((self.FADE_IN_MS if to > 0 else self.FADE_OUT_MS) * span))
        )
        self._anim.start()

    def _set_opacity(self, value: float) -> None:
        self.opacity = value
        for b in self.buttons:
            effect = b.graphicsEffect()
            if effect is not None:
                effect.setOpacity(value)
            b.setVisible(value > 0.01)  # faded out: clicks reach the graph
