"""The talk panel at rest, and how it opens (D48). What opens it, what keeps it open and when it
recedes is ``graphkit_core.presence``; here is what that looks like.

At rest there is a small **chip** that says what is on (``Talk.short``). It stands at the right end
of the window's status bar, where nothing else is covered; without one, where the panel would, out
of the way of code and of the buttons a person answers with. The panel opens over it, around the
same place, and moves nothing.

The pointer is looked at a few times a second, and only counts while it is in the window.
"""

from __future__ import annotations

import time
from collections.abc import Callable

from graphkit_core.presence import BUTTON, KEYBOARD, MENU, TALK, Presence, is_near

from qt_graphkit._qt import Qt, QtCore, QtGui, QtWidgets, Signal
from qt_graphkit.widgets.overlays import MARGIN
from qt_graphkit.widgets.talk import COLOURS, TalkPanel

LOOK_MS = 80
NAME = "talk"  # the panel's target, and the first part of those in it


class Chip(QtWidgets.QLabel):
    """What is on, in one line."""

    def __init__(self, window: QtWidgets.QWidget) -> None:
        super().__init__(window)
        self.setObjectName("talk-chip")
        self.setTextFormat(Qt.TextFormat.RichText)  # only words of ours
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setStyleSheet(
            "QLabel#talk-chip { background: palette(window); color: palette(window-text);"
            " border: 1px solid palette(mid); border-radius: 6px; padding: 1px 8px; }"
        )
        self.hide()

    def say(self, pieces: list[tuple[str, str]]) -> None:
        words = []
        for activity, text in pieces:
            colour = COLOURS[activity]
            dot = f'<span style="color: {colour}">●</span> ' if colour else ""
            words.append(dot + text.replace("&", "&amp;").replace("<", "&lt;"))
        self.setText(" &nbsp;·&nbsp; ".join(words))
        self.adjustSize()


class Receding(QtCore.QObject):
    pinned = Signal(bool)  # the person pinned the panel, or let it go

    def __init__(self, panel: TalkPanel) -> None:
        super().__init__(panel)
        self.panel, self.window = panel, panel.parentWidget()
        self.presence = Presence(TALK)
        self.on = False  # whether the panel recedes at all (``start``)
        self.chip = Chip(self.window)
        self.clock: Callable[[], float] = time.monotonic
        self.cursor: Callable[[], QtCore.QPoint | None] = self._cursor
        self.aside = panel.aside  # its own place -> one that covers less, for the chip
        self.drawn: Callable[[], None] = lambda: None  # something opened or closed
        self._before: QtWidgets.QWidget | None = None  # who had the keyboard
        self._timer = QtCore.QTimer(self)
        self._timer.setInterval(LOOK_MS)
        self._timer.timeout.connect(self.look)
        panel.talk.watch(self._say)
        panel.pin.toggled.connect(self._pin)
        panel.sent_away.connect(self.rest)
        self.window.installEventFilter(self)

    # ---- the host ------------------------------------------------------------------------------
    def start(self, shown: bool = True, pinned: bool = False) -> None:
        """From now on the panel rests while it is not wanted."""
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
        """The panel's key: open, with the keyboard in it."""
        self._before = QtWidgets.QApplication.focusWidget()
        self.presence.key()
        self._timer.start()
        self._draw()
        chosen = [b for (name, _), b in self.panel.buttons.items() if b.isChecked()]
        chosen[0].setFocus(Qt.FocusReason.ShortcutFocusReason)

    def rest(self) -> None:
        """Escape in it: to rest, and the keyboard back to where it was."""
        self.presence.rest()
        before, self._before = self._before, None
        if self._within(QtWidgets.QApplication.focusWidget()):
            if before is not None and before.isVisible():
                before.setFocus()
            else:
                self.window.setFocus()
        self._draw()

    def present(self, name: str | None) -> None:
        """The guide goes to this target now (None: to none)."""
        here = name is not None and name.partition(".")[0] == NAME
        self.presence.present(here, self.clock())
        self._draw()

    def set_font(self, font: QtGui.QFont) -> None:
        self.chip.setFont(font)
        self._say()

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

    def _say(self) -> None:
        self.chip.say(self.panel.talk.short())
        self.place()

    def _draw(self) -> None:
        if not self.on:
            return
        p = self.presence
        if p.open == self.panel.isHidden() or self.chip.isHidden() != (not p.shown or p.open):
            self.place()
            self.chip.setVisible(p.shown and not p.open)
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

    def place(self) -> None:
        """The chip at its place; an open panel stays around that."""
        chip, panel = self.chip, self.panel
        if not self.on:
            return
        if (bar := self._status_bar()) is not None:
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
        """Where the open panel stands: over the chip, inside the window."""
        room = self.window.rect().adjusted(MARGIN, MARGIN, -MARGIN, -MARGIN)
        x = min(self.chip.geometry().right() + 1 - home.width(), room.right() - home.width())
        y = min(self.chip.geometry().bottom() + 1 - home.height(), room.bottom() - home.height())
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
        near = at is not None and is_near(self.rect().getRect(), (at.x(), at.y()))
        self.presence.look(near, self._held(), self.clock())
        self._draw()

    def eventFilter(self, obj, event) -> bool:  # noqa: N802 - Qt override
        if obj is self.window and event.type() in (
            QtCore.QEvent.Type.Resize,
            QtCore.QEvent.Type.Show,
        ):
            QtCore.QTimer.singleShot(0, self, self.place)  # the status bar has moved then
        return False


__all__ = ["Chip", "Receding"]
