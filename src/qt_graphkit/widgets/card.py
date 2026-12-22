"""An MWidget card in Qt (D63): a panel over the window that rests as its **label** (one line
that says what matters), **peeks** open when something its traits name wakes it (the pointer coming
near, a click on its label, a key, a guide), stays **open** while pinned, and is **expanded** while
its editor is open. When it opens and recedes is ``graphkit_core.presence`` (D48); the state's name
is ``graphkit_core.mwidget.card``.

The card is drawn from two widgets the host makes: its **label** (a ``QLabel``, shown at rest) and
its **body** (the open panel). The body places itself and has:

- ``place()``, ``at_share(size)``, ``by_hand`` and ``aside`` (where it stands, as the talk panel);
- ``pin`` (a checkable button) and ``offer_pin()``, and a ``sent_away`` signal (Escape in it).

At rest the label stands at the right end of the window's status bar, where nothing else is
covered; without one, where the body would, out of the way. The body opens over it, around the
same place, and moves nothing. The pointer is looked at a few times a second, and only counts
while it is in the window. The talk panel is the first card (``receding.Receding``).

A card woken by ``CLICK`` opens by a left click on its label, and a second click rests it: in the
status bar the label therefore stays while the body is open, and the body stands above it.
"""

from __future__ import annotations

import time
from collections.abc import Callable

from graphkit_core.mwidget import CARD, card_state
from graphkit_core.presence import BUTTON, CLICK, KEYBOARD, MENU, Presence, Traits, is_near

from qt_graphkit._qt import Qt, QtCore, QtGui, QtWidgets, Signal
from qt_graphkit.widgets.overlays import MARGIN

LOOK_MS = 80
OPEN_TIP, REST_TIP = "Click to open", "Click to close"
LABEL_GAP = 4  # px between the label and the open body above it


class MWidgetCard(QtCore.QObject):
    pinned = Signal(bool)  # the person pinned the body, or let it go
    state_changed = Signal(str)  # label, peek, open, expanded; "" while hidden

    def __init__(
        self,
        panel: QtWidgets.QWidget,
        chip: QtWidgets.QLabel,
        traits: Traits = CARD,
        in_status_bar: bool = True,
    ) -> None:
        super().__init__(panel)
        self.in_status_bar = in_status_bar  # its label rests there, else in its own corner
        self.panel, self.chip, self.window = panel, chip, panel.parentWidget()
        self.presence = Presence(traits)
        self.on = False  # whether the body recedes at all (``start``)
        self.editing = False  # its editor is open: expanded
        self.state = ""
        self.clock: Callable[[], float] = time.monotonic
        self.cursor: Callable[[], QtCore.QPoint | None] = self._cursor
        self.aside = panel.aside  # its own place -> one that covers less, for the label
        self.drawn: Callable[[], None] = lambda: None  # something opened or closed
        self._before: QtWidgets.QWidget | None = None  # who had the keyboard
        self._timer = QtCore.QTimer(self)
        self._timer.setInterval(LOOK_MS)
        self._timer.timeout.connect(self.look)
        panel.pin.toggled.connect(self._pin)
        panel.sent_away.connect(self.rest)
        self.window.installEventFilter(self)
        self.clicks = CLICK in traits.wakes_by  # a click on its label opens and rests it
        self._pressed = False  # a press on the label that may become a click
        if self.clicks:
            chip.setToolTip(OPEN_TIP)
            chip.installEventFilter(self)

    # ---- the host ------------------------------------------------------------------------------
    def start(self, shown: bool = True, pinned: bool = False) -> None:
        """From now on the body rests while it is not wanted."""
        self.on = True
        self.panel.offer_pin()
        self.aside, self.panel.aside = self.panel.aside, self._around
        self.presence.pin(pinned, self.clock())
        with QtCore.QSignalBlocker(self.panel.pin):
            self.panel.pin.setChecked(pinned)
        self._say()
        self.show(shown)

    def show(self, on: bool) -> None:
        self.presence.show(on)
        self._timer.start() if on else self._timer.stop()
        self._draw()

    def open(self) -> None:
        """The card's key: open, with the keyboard in it."""
        self._before = QtWidgets.QApplication.focusWidget()
        self.presence.key()
        self._timer.start()
        self._draw()
        self.focus_in()

    def click(self) -> None:
        """A click on its label: open, the keyboard left where it is; open already, to rest."""
        was = self.presence.open
        self.presence.click()
        if was and not self.presence.open:
            self._keyboard_back()
        self._timer.start()
        self._draw()

    def focus_in(self) -> None:
        """Where the keyboard goes when its key opens it (the host's card may choose)."""
        self.panel.setFocus(Qt.FocusReason.ShortcutFocusReason)

    def rest(self) -> None:
        """Escape in it: to rest, and the keyboard back to where it was."""
        self.presence.rest()
        self._keyboard_back()
        self._draw()

    def _keyboard_back(self) -> None:
        before, self._before = self._before, None
        if self._within(QtWidgets.QApplication.focusWidget()):
            if before is not None and before.isVisible():
                before.setFocus()
            else:
                self.window.setFocus()

    def present(self, here: bool) -> None:
        """A guide goes to something in it now, or moved on."""
        self.presence.present(here, self.clock())
        self._draw()

    def set_editing(self, on: bool) -> None:
        """Its editor opened or closed: expanded, or back."""
        self.editing = on
        self._draw()

    def _say(self) -> None:
        """The label says what matters now (the host's card fills it in), at its place."""
        self.place()

    # ---- what is drawn -------------------------------------------------------------------------
    def resting(self, widget: QtWidgets.QWidget) -> bool:
        """Whether ``widget`` is in the panel while that rests."""
        mine = widget is self.panel or self.panel.isAncestorOf(widget)
        return self.on and mine and self.presence.shown and not self.presence.open

    def rect(self) -> QtCore.QRect:
        part = next((p for p in (self.panel, self.chip) if p.isVisible()), None)
        return part.geometry() if part is not None else QtCore.QRect()

    def _pin(self, on: bool) -> None:
        self.presence.pin(on, self.clock())
        self._draw()
        self.pinned.emit(on)

    def _draw(self) -> None:
        if not self.on:
            return
        state = card_state(self.presence, self.editing) or ""
        if state != self.state:
            self.state = state
            self.state_changed.emit(state)
        p = self.presence
        label = p.shown and (not p.open or self._label_stays())
        if p.open == self.panel.isHidden() or label == self.chip.isHidden():
            self.place()
            if self.clicks:
                self.chip.setToolTip(REST_TIP if p.open else OPEN_TIP)
            self.chip.setVisible(label)
            self.panel.setVisible(p.open)
            (self.panel if p.open else self.chip).raise_()
            self.drawn()

    # ---- where ---------------------------------------------------------------------------------
    def _status_bar(self) -> QtWidgets.QStatusBar | None:
        if not isinstance(self.window, QtWidgets.QMainWindow):
            return None
        find = Qt.FindChildOption.FindDirectChildrenOnly
        bars = self.window.findChildren(QtWidgets.QStatusBar, "", find)
        return bars[0] if bars and bars[0].isVisibleTo(self.window) else None

    def _label_stays(self) -> bool:
        """Whether the label is there beside the open body, for the click that rests it. Where
        the person dragged the body, the label's place is under it."""
        bar = self.clicks and self.in_status_bar and not self.panel.by_hand
        return bool(bar) and self._status_bar() is not None

    def place(self) -> None:
        """The chip at its place; an open panel stays around that."""
        chip, panel = self.chip, self.panel
        if not self.on:
            return
        bar = self._status_bar() if self.in_status_bar else None
        if bar is not None:
            bar.setMinimumHeight(chip.height() + 4)  # so that it fits, whatever the text's size
        if panel.by_hand:
            chip.move(panel.at_share(chip.size()))
        elif bar is not None:
            at = QtCore.QRect(bar.mapTo(self.window, QtCore.QPoint(0, 0)), bar.size())
            kids = bar.findChildren(QtWidgets.QAbstractButton)
            ends = [b.mapTo(self.window, QtCore.QPoint(0, 0)).x() for b in kids if b.isVisible()]
            right = min([at.right() - 16, *ends]) - MARGIN
            chip.move(right - chip.width(), at.center().y() - chip.height() // 2 + 1)
        else:
            chip.move(self.aside(QtCore.QRect(panel.at_share(chip.size()), chip.size())))
        if panel.isVisible() or self.presence.open:
            panel.place()

    def _around(self, home: QtCore.QRect) -> QtCore.QPoint:
        """Where the open panel stands: over the chip, from the chip's corner nearest the
        window's (a chip at the left grows rightwards, one at the top downwards), inside it."""
        room = self.window.rect().adjusted(MARGIN, MARGIN, -MARGIN, -MARGIN)
        chip, middle = self.chip.geometry(), self.window.rect().center()
        x = chip.left() if chip.center().x() < middle.x() else chip.right() + 1 - home.width()
        y = chip.top() if chip.center().y() < middle.y() else chip.bottom() + 1 - home.height()
        if self._label_stays():
            y = chip.top() - LABEL_GAP - home.height()  # above it
        x = min(x, room.right() + 1 - home.width())
        y = min(y, room.bottom() + 1 - home.height())
        return QtCore.QPoint(max(x, room.left()), max(y, room.top()))

    # ---- the person ----------------------------------------------------------------------------
    def _cursor(self) -> QtCore.QPoint | None:
        """The pointer in the window (None: it is elsewhere, so nobody knows where)."""
        if not self.window.underMouse():
            return None
        return self.window.mapFromGlobal(QtGui.QCursor.pos())

    def _within(self, widget: QtWidgets.QWidget | None) -> bool:
        return widget is not None and (widget is self.panel or self.panel.isAncestorOf(widget))

    def _held(self) -> list[str]:
        app, held = QtWidgets.QApplication, []
        if app.mouseButtons() != Qt.MouseButton.NoButton:
            held.append(BUTTON)
        menu = app.activePopupWidget()
        if menu is not None and self._within(menu.parentWidget()):
            held.append(MENU)
        if self._within(app.focusWidget()):
            held.append(KEYBOARD)
        return held

    def look(self) -> None:
        at = self.cursor()
        parts = [p.geometry().getRect() for p in (self.panel, self.chip) if p.isVisible()]
        near = at is not None and any(is_near(r, (at.x(), at.y())) for r in parts)
        self.presence.look(near, self._held(), self.clock())
        self._draw()

    def eventFilter(self, obj, event) -> bool:  # noqa: N802 - Qt override
        if obj is self.window and event.type() in (
            QtCore.QEvent.Type.Resize,
            QtCore.QEvent.Type.Show,
        ):
            QtCore.QTimer.singleShot(0, self, self.place)  # the status bar has moved then
        if obj is self.chip and self.clicks:
            return self._on_label(event)
        return False

    def _on_label(self, event: QtCore.QEvent) -> bool:
        """A left press and its release on the label are a click. The second press of a double
        click is none, or a double click would open the body and rest it at once."""
        kinds = QtCore.QEvent.Type
        if event.type() not in (
            kinds.MouseButtonPress,
            kinds.MouseButtonDblClick,
            kinds.MouseButtonRelease,
        ):
            return False
        if event.button() != Qt.MouseButton.LeftButton:
            return False
        if event.type() != kinds.MouseButtonRelease:
            self._pressed = event.type() == kinds.MouseButtonPress
            return True
        pressed, self._pressed = self._pressed, False
        if pressed and self.chip.rect().contains(event.position().toPoint()):
            self.click()
        return True


__all__ = ["MWidgetCard"]
