"""What the guide's display offers to what goes along with a guide script (units 4, 6 and 7 of the
live reviews; D103 to D108): the speaking box's leader, the labels and the veil, and the
scriptpath in the main window. They know the display by this and by nothing private.

It is a small interface: **where a named target is**, **the room** and the map of the window,
**the graph**, **what must be kept clear**, **the text size**, and **whether things glide**.
``GuideDisplay`` is the one that offers it; a test that needs none of a real window can offer
its own.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Protocol

from graphkit_core.guide import Guide
from graphkit_core.options import Choices
from graphkit_core.screen_map import ScreenMap
from graphkit_core.space import Rect

from qt_graphkit._qt import QtCore, QtGui, QtWidgets


class Scene(Protocol):
    window: QtWidgets.QWidget  # what all of it is drawn over
    guide: Guide  # who leads, and whether a script does (``scripted``, ``state``)
    options: Choices | None  # what a person may choose, where a host offers that
    speaking_box: QtWidgets.QWidget  # the box itself; its font is the text size
    light: QtWidgets.QWidget  # the ring around what is spoken of
    glide_ms: int  # of a short way; none: nothing glides
    USUAL_MS: int  # the same where no host is in a hurry
    ALL_NODES: str  # the target that is all the nodes together
    things: tuple[Rect, ...]  # what a line should not run over, when the window was last measured
    # what must be kept clear: what the person works in, what stands in front for a while, and
    # where one of those opens. Each says where it is now (None: it is not there)
    in_use: list[Callable[[], QtCore.QRect | None]]
    keep_off: list[Callable[[], QtCore.QRect | None]]
    kept_free: list[Callable[[], QtCore.QRect | None]]
    fronts: list[QtWidgets.QWidget]  # what stands in front of the window for a while

    # ---- where a named target is
    def where(self, name: str) -> QtCore.QRect | None: ...  # in the window (None: not on screen)
    def meant(self, name: str) -> str: ...  # the target a name stands for
    def is_place(self, name: str) -> bool: ...  # on a page of code or text: the loose pointer's
    def frame_of(self, name: str) -> QtCore.QRect | None: ...  # of such a place: its page's panel
    def ring_of(
        self, name: str, rect: QtCore.QRect
    ) -> tuple[
        QtCore.QRect, frozenset[str] | None
    ]: ...  # the light around it, and where it is open
    def is_large(
        self, rect: QtCore.QRect
    ) -> bool: ...  # so much of the window that things stand on it

    @property
    def spoken_of(self) -> str | None: ...  # the target that is spoken of now
    @property
    def stands_beside(self) -> str | None: ...  # the target the box is beside
    def speaks_of(self, widget: QtWidgets.QWidget) -> bool: ...  # it is this widget, or in it

    # ---- the room, the graph, and what belongs to what is explained
    def measure(self, name: str | None) -> ScreenMap: ...  # the map of the window, as it is now
    def panels(self) -> list[QtWidgets.QWidget]: ...  # the window's panels that are seen
    def nodes(self) -> list[QtCore.QRect]: ...  # the boxes of the graph that are seen
    def graph_picture(
        self, rect: QtCore.QRect
    ) -> tuple[QtCore.QPoint, QtGui.QPixmap] | None: ...  # the graph as it is drawn under a place
    @property
    def scope(self) -> tuple[str, ...]: ...  # the targets the box covers none of
    @scope.setter
    def scope(self, names: Sequence[str]) -> None: ...

    # ---- what the display does when asked
    def speak(self) -> bool: ...  # the voice's own words in the box
    def place_box(self) -> None: ...  # the box where it belongs now
    def box_parts(self) -> tuple[QtWidgets.QWidget, ...]: ...  # the box and what stands at it
    def dim_again(self) -> None: ...  # what is dimmed is looked at again
    def raise_parts(self) -> None: ...  # the guide's parts above all else in the window
    def room_changed(self) -> None: ...  # other things are in view: all of it is placed again
    def lead_from(
        self, window: QtWidgets.QWidget, asks: bool = True
    ) -> None: ...  # a click there is the guide's


__all__ = ["Scene"]
