"""The one channel components tell each other events through (D89, pattern 4), each in the one shape
(``graphkit_core.components.events``): what happened, in which component, by whom, through what.

    tell(Event("closed", "talk", "hand"), card)
    channel().told.connect(lambda event, widget: ...)

``told`` gives the event and the widget it happened in; one application has one channel, so a
listener looks whether that widget is in its own window (``same_window``).

A widget says which component it is by the property ``component`` (``mark``); ``component_of``
finds the innermost one a widget is in. A component's own button says so by the property
``control`` (close, float, shrink): a press there is told as that, not as work in the component.

**The person's hand** is told while somebody listens for it (``watch_hand``): a ``press`` when the
mouse goes down, a ``release`` once the click is over and has done its own work, and a ``key``.
"""

from __future__ import annotations

from graphkit_core.components import words as W
from graphkit_core.components.events import Event

from qt_graphkit._qt import QtCore, QtWidgets, Signal
from qt_graphkit.widgets.arranger import kept, soon

COMPONENT, CONTROL, WAY_BACK = "component", "control", "way-back"
WINDOW = "window"  # an event in none of the components


class Channel(QtCore.QObject):
    told = Signal(object, object)  # the ``Event``, the widget it happened in (or None)

    def __init__(self, app: QtCore.QObject) -> None:
        super().__init__(app)
        self._watchers: set[int] = set()
        # where the mouse went down, and the window that is in
        self._down: tuple[QtWidgets.QWidget, QtWidgets.QWidget] | None = None
        self._when = 0

    def watch(self, who: QtCore.QObject, on: bool) -> None:
        key = id(who)
        if on and key not in self._watchers:
            who.destroyed.connect(lambda: self._watch(key, False))
        self._watch(key, on)

    def _watch(self, key: int, on: bool) -> None:
        was = bool(self._watchers)
        (self._watchers.add if on else self._watchers.discard)(key)
        if bool(self._watchers) != was:
            (self.parent().installEventFilter if on else self.parent().removeEventFilter)(self)

    def eventFilter(self, obj, event) -> bool:  # noqa: N802 - Qt override
        kind, kinds = event.type(), QtCore.QEvent.Type
        if kind not in (kinds.MouseButtonPress, kinds.MouseButtonRelease, kinds.KeyPress):
            return False
        if not isinstance(obj, QtWidgets.QWidget):
            return False
        if kind == kinds.KeyPress:
            tell(Event(W.KEY, component_of(obj) or WINDOW, W.HAND, "key"), obj)
        elif kind == kinds.MouseButtonPress:
            if event.timestamp() == self._when and self._down is not None:
                return False  # the innermost got it first
            self._when, self._down = event.timestamp(), (obj, obj.window())
            self._pressed = _act(W.RELEASE, obj)  # said now: it may be gone by then
            tell(_act(W.PRESS, obj), obj)
        elif self._down is not None:
            down, self._down = self._down, None
            soon(self, "release", lambda act=self._pressed: self._released(act, *down))
        return False

    def _released(self, act: Event, down: QtWidgets.QWidget, window: QtWidgets.QWidget) -> None:
        """What the click did may have taken the button away: then it is told of its window."""
        for widget in (down, window):
            try:
                widget.window()
            except RuntimeError:  # it is destroyed
                continue
            self.told.emit(act, widget)
            return


def _act(what: str, widget: QtWidgets.QWidget) -> Event:
    where = component_of(widget) or WINDOW
    return Event(what, where, W.HAND, "pointer", control=str(widget.property(CONTROL) or ""))


def channel() -> Channel:
    app = QtWidgets.QApplication.instance()
    return kept(app, "channel", lambda: Channel(app))


def tell(event: Event, widget: QtWidgets.QWidget | None = None) -> None:
    channel().told.emit(event, widget)


def watch_hand(who: QtCore.QObject, on: bool) -> None:
    channel().watch(who, on)


def mark(widget: QtWidgets.QWidget, component: str) -> None:
    """``widget`` is the component of that name."""
    widget.setProperty(COMPONENT, component)


def _up(widget: QtWidgets.QWidget | None, name: str) -> str:
    while widget is not None:
        if said := widget.property(name):
            return str(said)
        widget = widget.parentWidget()
    return ""


def component_of(widget: QtWidgets.QWidget | None) -> str:
    """The innermost component ``widget`` is in ("": none)."""
    return _up(widget, COMPONENT)


def way_back(widget: QtWidgets.QWidget | None) -> str:
    """What shows the component ``widget`` is in again, while that is folded away: a target of the
    guide ("": it is not)."""
    return _up(widget, WAY_BACK)


def same_window(a: QtWidgets.QWidget | None, b: QtWidgets.QWidget) -> bool:
    return a is not None and a.window() is b.window()


__all__ = [
    "Channel",
    "channel",
    "component_of",
    "mark",
    "same_window",
    "tell",
    "watch_hand",
    "way_back",
]
