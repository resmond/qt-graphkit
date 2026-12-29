"""The controls along the bottom of the window (D72): the Qt side of ``mwidget.bottom``.

The host makes one ``Bottom`` for its window with an ``Order`` (its own file) and gives it to its
``MWidgets`` (``stand_along``) and its message bubble (``MessageBubble.stand_along``). Each control
that the order lists is added here and asks ``where`` it stands when it places itself; the others
are then moved to fit, once Qt is done with the event at hand. Nothing here decides a place:
``graphkit_core.mwidget.bottom.arrange`` does. A control the order does not list places itself as
before, and so does one the person dragged elsewhere (it says so: ``stands``) until it is
home again.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from graphkit_core.mwidget.bottom import Box, Order, Piece, arrange

from qt_graphkit._qt import QtCore, QtWidgets, Signal
from qt_graphkit.widgets.arranger import glide, soon
from qt_graphkit.widgets.overlays import MARGIN, window_room


@dataclass
class _Part:
    """One widget of a control: its label (or message) at rest, or its open body."""

    widget: QtWidgets.QWidget
    here: bool | Callable[[], bool] = True  # whether it stands along the bottom now (``stands``)
    room: Callable[[], QtCore.QRect] | None = None  # its own room, in the window's coordinates
    lift: Callable[[], int] | None = None  # px kept free under it
    label: Callable[[], QtCore.QRect | None] | None = None  # a body's label that is not here


class Bottom(QtCore.QObject):
    company = Signal()  # a control was shown or hidden: one that can be narrower may be now

    def __init__(self, window: QtWidgets.QWidget, order: Order) -> None:
        super().__init__(window)
        self.window, self.order = window, order
        self._parts: dict[tuple[str, bool], _Part] = {}
        self._kept: list[QtWidgets.QWidget] = []  # what open controls keep clear of
        self._room = window_room(window)  # when they were last arranged

    def lists(self, name: str) -> bool:
        return self.order.zone(name) is not None

    def add(self, name: str, widget: QtWidgets.QWidget, is_open: bool = False, **more) -> None:
        """A control's widget; ``more``: ``here``, ``room``, ``lift`` and ``label`` (``_Part``)."""
        if not self.lists(name):
            raise ValueError(f"the bottom order does not list {name}")
        self._parts[name, is_open] = _Part(widget, **more)
        widget.installEventFilter(self)

    def keep_clear(self, widget: QtWidgets.QWidget) -> None:
        """Open controls do not cover ``widget`` (buttons over the work) where there is room."""
        self._kept.append(widget)
        widget.installEventFilter(self)

    def stands(self, name: str, is_open: bool, here: bool) -> None:
        """A control's widget stands along the bottom from now on, or elsewhere: told by the
        control when that changes."""
        part = self._parts.get((name, is_open))
        if part is not None and part.here != here:
            part.here = here
            soon(self, "arrange", self.arrange)

    def remove(self, name: str, is_open: bool = False) -> None:
        """A control's widget is going: the others take its place."""
        part = self._parts.pop((name, is_open), None)
        if part is not None:
            part.widget.removeEventFilter(self)
            soon(self, "arrange", self.arrange)

    def where(self, name: str, size: QtCore.QSize, is_open: bool = False) -> QtCore.QPoint:
        """Where a control's widget of that size stands, in the window's coordinates."""
        at = self._arranged((name, is_open), size)[name, is_open]
        soon(self, "arrange", self.arrange)  # the others, around it
        return QtCore.QPoint(at[0], at[1])

    def fits(self, name: str, size: QtCore.QSize, is_open: bool = False) -> bool:
        """Whether a control's widget of that size covers no other open one."""
        placed = {k: QtCore.QRect(*b) for k, b in self._arranged((name, is_open), size).items()}
        mine = placed.pop((name, is_open))
        return not any(r.intersects(mine) for (_, opened), r in placed.items() if opened)

    def arrange(self) -> None:
        """Every control here at its place. One that is moved aside is seen to go there; when the
        window has another size they all just stand where they belong."""
        room = window_room(self.window)
        same, self._room = self._room == room, room
        for key, at in self._arranged().items():
            widget = self._parts[key].widget
            parent, to = widget.parentWidget(), QtCore.QPoint(at[0], at[1])
            to = to if parent is self.window else parent.mapFrom(self.window, to)
            glide(widget, QtCore.QRect(to, widget.size()), same)

    def _arranged(
        self, asked: tuple[str, bool] | None = None, size: QtCore.QSize | None = None
    ) -> dict[tuple[str, bool], Box]:
        pieces = []
        for (name, is_open), part in self._parts.items():
            mine = (name, is_open) == asked
            if not mine and not (part.here() if callable(part.here) else part.here):
                continue
            w = part.widget
            own = size if mine and size is not None else w.size()
            label = part.label() if part.label is not None else None
            pieces.append(
                Piece(
                    name,
                    own.width(),
                    own.height(),
                    is_open,
                    part.room().getRect() if part.room is not None else None,
                    part.lift() if part.lift is not None else 0,
                    (label.x(), label.width()) if label is not None else None,
                    mine or w.isVisibleTo(self.window),
                )
            )
        room = window_room(self.window).adjusted(MARGIN, MARGIN, -MARGIN, -MARGIN)
        keep = [
            QtCore.QRect(w.mapTo(self.window, QtCore.QPoint(0, 0)), w.size()).getRect()
            for w in self._kept
            if w.isVisibleTo(self.window)
        ]
        return arrange(self.order, room.getRect(), pieces, keep)

    def eventFilter(self, obj, event) -> bool:  # noqa: N802 - Qt override
        kinds = QtCore.QEvent.Type
        if event.type() == kinds.Move and obj in self._kept:
            soon(self, "arrange", self.arrange)
        if event.type() in (kinds.Show, kinds.Hide, kinds.Resize):
            soon(self, "arrange", self.arrange)
            if event.type() != kinds.Resize:
                soon(self, "company", self.company.emit)
        return False


__all__ = ["Bottom"]
