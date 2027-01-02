"""Rows that glide: the base under a view that paints rows from a frozen state.

A row has a **stable key**, and its item is kept while the key is there, so a new arrangement is a
way for each row from where it is to where it belongs: rows that stay glide, new ones fade in where
they will be, and those that are gone fade out where they were. Which rows there are, in which order
and how high each is, is said by whoever stands on this (``arrange_to``); nothing here knows what a
row says.

It keeps no timer and no animation of its own: the glide is the arranger's (``arranger.run``), so it
stands still under a pressed mouse and is not there with "reduced motion".

(The outline's rows stand on it. It is made so that the Revelation-renderer can, too.)
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Generic, TypeVar

from graphkit_core.mwidget import design as D

from qt_graphkit._qt import Qt, QtCore, QtWidgets
from qt_graphkit.widgets import arranger

Key = TypeVar("Key", bound=object)
GLIDE = "rows"  # what the arranger runs for it


class RowItem(QtWidgets.QGraphicsObject):
    """One row. ``key``: what it is known by; ``height``: as it is laid out now."""

    def __init__(self, view: GlidingRows, key) -> None:
        super().__init__()
        self.view, self.key, self.height = view, key, 0.0

    def set_height(self, height: float) -> None:
        self.prepareGeometryChange()
        self.height = height

    def boundingRect(self) -> QtCore.QRectF:  # noqa: N802 - Qt's name
        return QtCore.QRectF(0, 0, self.view.row_width, self.height)


class GlidingRows(QtWidgets.QGraphicsView, Generic[Key]):
    def __init__(self, parent: QtWidgets.QWidget | None = None) -> None:
        super().__init__(parent)
        self.setScene(QtWidgets.QGraphicsScene(self))
        self.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        self.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setMouseTracking(True)
        self.items: dict[Key, RowItem] = {}
        self.order: tuple[Key, ...] = ()  # the rows that are there, top to bottom
        self._from: dict[Key, tuple[float, float]] = {}  # where each began, and how opaque
        self._to: dict[Key, float] = {}
        self._going: list[RowItem] = []

    @property
    def row_width(self) -> float:
        return float(self.viewport().width())

    # ---- arranging
    def item(self, key: Key) -> RowItem:
        """The item for a row: one that is fading out comes back; made by ``make`` when the key is
        new."""
        if key not in self.items:
            back = next((i for i in self._going if i.key == key), None)
            if back is not None:
                self._going.remove(back)
            else:
                back = self.make(key)
                back.setOpacity(0.0)
                self.scene().addItem(back)
            self.items[key] = back
        return self.items[key]

    def make(self, key: Key) -> RowItem:
        raise NotImplementedError

    def arrange_to(self, order: Sequence[Key], top: float = 0.0, seen: bool = True) -> None:
        """These rows, top to bottom, each as high as its item says now. ``seen``: gliding there
        from where they are, where things may move."""
        was = {k for k in self.order if k in self.items}
        self._from, self._to, y = {}, {}, top
        for key in order:
            item = self.item(key)
            self._to[key] = y
            self._from[key] = (item.y(), item.opacity()) if item.opacity() > 0 else (y, 0.0)
            y += item.height
        self._going += [self.items.pop(k) for k in was - set(order)]
        self.order = tuple(order)
        self.scene().setSceneRect(0, 0, self.row_width, y + top)
        ms = D.LENGTHS_MS["rows glide"] if seen and was and self.isVisible() else 0
        arranger.run(self, GLIDE, ms, self._step, self._landed, how=arranger.GENTLE)

    def _step(self, share: float) -> None:
        for key, to in self._to.items():
            y, opacity = self._from[key]
            self.items[key].setPos(0, y + (to - y) * share)
            self.items[key].setOpacity(opacity + (1.0 - opacity) * share)
        for item in self._going:
            item.setOpacity(min(item.opacity(), 1.0 - share))

    def _landed(self) -> None:
        for item in self._going:
            self.scene().removeItem(item)
        self._going = []

    def settle(self) -> None:
        """Where the rows are going, at once (a picture, a test)."""
        arranger.finish(self, GLIDE)

    @property
    def gliding(self) -> bool:
        return arranger.running(self, GLIDE)

    # ---- where a row is
    def part_rect(self, key: Key, part: QtCore.QRectF | None = None) -> QtCore.QRect:
        """A row, or a part of it in its own coordinates, in the viewport, where it is or glides
        to (an empty one: there is no such row)."""
        if key not in self._to:
            return QtCore.QRect()
        inside = part if part is not None else self.items[key].boundingRect()
        return self.mapFromScene(inside.translated(0, self._to[key])).boundingRect()

    def key_at(self, at: QtCore.QPoint) -> Key | None:
        """The row at a point of the viewport."""
        y = self.mapToScene(at).y()
        for key in self.order:
            item = self.items[key]
            if item.y() <= y < item.y() + item.height:
                return key
        return None

    def show_row(self, key: Key) -> None:
        """Scroll as little as it takes to bring a row in view."""
        if key in self._to:
            here = self.items[key].boundingRect().translated(0, self._to[key])
            self.ensureVisible(here, 0, D.space(1))


__all__ = ["GlidingRows", "RowItem"]
