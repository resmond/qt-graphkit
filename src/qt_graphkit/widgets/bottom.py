"""The controls along the bottom of the window (D72): the Qt side of ``mwidget.bottom``.

The host makes one ``Bottom`` for its window with an ``Order`` (its own file) and gives it to its
``MWidgets`` (``stand_along``) and its message bubble (``MessageBubble.stand_along``). Each control
that the order lists is added here and asks ``where`` it stands when it places itself; the others
are then moved to fit, once Qt is done with the event at hand. Nothing here decides a place:
``graphkit_core.mwidget.bottom.arrange`` does. A control the order does not list places itself as
before, and so does one the person dragged elsewhere (its ``here`` says no) until it is home again.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from graphkit_core.mwidget.bottom import Box, Order, Piece, arrange

from qt_graphkit._qt import QtCore, QtWidgets, Signal
from qt_graphkit.widgets.overlays import MARGIN, window_room


def _always() -> bool:
    return True


@dataclass
class _Part:
    """One widget of a control: its label (or message) at rest, or its open body."""

    widget: QtWidgets.QWidget
    here: Callable[[], bool] = _always  # whether it stands along the bottom now
    room: Callable[[], QtCore.QRect] | None = None  # its own room, in the window's coordinates
    lift: Callable[[], int] | None = None  # px kept free under it
    label: Callable[[], QtCore.QRect | None] | None = None  # a body's label that is not here


class Bottom(QtCore.QObject):
    company = Signal()  # a control was shown or hidden: one that can be narrower may be now

    def __init__(self, window: QtWidgets.QWidget, order: Order) -> None:
        super().__init__(window)
        self.window, self.order = window, order
        self._parts: dict[tuple[str, bool], _Part] = {}
        self._soon = QtCore.QTimer(self)
        self._soon.setSingleShot(True)
        self._soon.setInterval(0)
        self._soon.timeout.connect(self.arrange)

    def lists(self, name: str) -> bool:
        return self.order.zone(name) is not None

    def add(self, name: str, widget: QtWidgets.QWidget, is_open: bool = False, **more) -> None:
        """A control's widget; ``more``: ``here``, ``room``, ``lift`` and ``label`` (``_Part``)."""
        if not self.lists(name):
            raise ValueError(f"the bottom order does not list {name}")
        self._parts[name, is_open] = _Part(widget, **more)
        widget.installEventFilter(self)

    def remove(self, name: str, is_open: bool = False) -> None:
        """A control's widget is going: the others take its place."""
        part = self._parts.pop((name, is_open), None)
        if part is not None:
            part.widget.removeEventFilter(self)
            self._soon.start()

    def where(self, name: str, size: QtCore.QSize, is_open: bool = False) -> QtCore.QPoint:
        """Where a control's widget of that size stands, in the window's coordinates."""
        at = self._arranged((name, is_open), size)[name, is_open]
        self._soon.start()  # the others, around it
        return QtCore.QPoint(at[0], at[1])

    def fits(self, name: str, size: QtCore.QSize, is_open: bool = False) -> bool:
        """Whether a control's widget of that size covers no other open one."""
        placed = {k: QtCore.QRect(*b) for k, b in self._arranged((name, is_open), size).items()}
        mine = placed.pop((name, is_open))
        return not any(r.intersects(mine) for (_, opened), r in placed.items() if opened)

    def arrange(self) -> None:
        """Every control here at its place."""
        for key, at in self._arranged().items():
            widget = self._parts[key].widget
            parent, to = widget.parentWidget(), QtCore.QPoint(at[0], at[1])
            widget.move(to if parent is self.window else parent.mapFrom(self.window, to))

    def _arranged(
        self, asked: tuple[str, bool] | None = None, size: QtCore.QSize | None = None
    ) -> dict[tuple[str, bool], Box]:
        pieces = []
        for (name, is_open), part in self._parts.items():
            mine = (name, is_open) == asked
            if not mine and not part.here():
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
        return arrange(self.order, room.getRect(), pieces)

    def eventFilter(self, obj, event) -> bool:  # noqa: N802 - Qt override
        kinds = QtCore.QEvent.Type
        if event.type() in (kinds.Show, kinds.Hide, kinds.Resize):
            self._soon.start()
            if event.type() != kinds.Resize:
                QtCore.QTimer.singleShot(0, self, self.company.emit)
        return False


__all__ = ["Bottom"]
