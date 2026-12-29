"""What is drawn over a window and takes no click: the base of it, the line from the speaking box to
what it speaks of, and the layer that shows the quiet zones (D103).

Where they are is graphkit-core's (``avatar``, ``screen_map``); here they are only drawn.
"""

from __future__ import annotations

import math

from graphkit_core import screen_map as M
from graphkit_core.mwidget import design as D
from graphkit_core.space import Rect

from qt_graphkit._qt import Qt, QtCore, QtGui, QtWidgets
from qt_graphkit.widgets.look import scheme_at

RING = 6  # px: the light around the target begins so far from it, and the arrow ends there
HALO = 3  # px: the ground's colour around the line, so that it shows on anything
ZONE, PART, SCOPE = 0.16, 0.10, 0.22  # how clearly the boxes of the zone layer are seen


def plain(r: QtCore.QRect) -> Rect:
    return Rect(r.x(), r.y(), r.width(), r.height())


def drawn(r: Rect) -> QtCore.QRect:
    return QtCore.QRect(r.x, r.y, r.width, r.height)


class Through(QtWidgets.QWidget):
    """Something drawn over the window that never takes a click."""

    def __init__(self, window: QtWidgets.QWidget) -> None:
        super().__init__(window)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.hide()


class Tether(Through):
    """The line from the box's corner, and the arrow at its other end."""

    def __init__(self, window: QtWidgets.QWidget) -> None:
        super().__init__(window)
        self.setObjectName("guide-line-to-target")
        self.look = D.PATH_LOOKS[D.PATH_LOOK]
        self.start = self.tip = QtCore.QPointF()  # in the window's coordinates

    def head(self) -> float:
        """The arrow's length, in px."""
        return 8 + 4 * self.look.thick

    def go(self, start: tuple[int, int], tip: tuple[int, int]) -> None:
        a, b = QtCore.QPointF(*start), QtCore.QPointF(*tip)
        long = math.dist(start, tip)
        if long > RING + self.head():
            b -= (b - a) * (RING / long)
        if (a, b) == (self.start, self.tip):
            return
        self.start, self.tip = a, b
        room = math.ceil(self.head()) + HALO
        around = QtCore.QRectF(a, b).normalized().adjusted(-room, -room, room, room)
        self.setGeometry(around.toAlignedRect())
        self.update()

    def paintEvent(self, _event) -> None:  # noqa: N802 - Qt override
        a, b = self.start - self.pos().toPointF(), self.tip - self.pos().toPointF()
        long = math.dist((a.x(), a.y()), (b.x(), b.y()))
        if long < 1:
            return
        along = (b - a) / long
        across = QtCore.QPointF(-along.y(), along.x())
        back = b - along * self.head()
        wide = across * (self.head() * 0.45)
        arrow = QtGui.QPolygonF([b, back + wide, back - wide])
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        amber = QtGui.QColor(D.colour("dark", "agent"))
        halo = self.palette().window().color()
        p.setOpacity(self.look.pointing)
        for colour, more in ((halo, HALO), (amber, 0)):
            pen = QtGui.QPen(colour, self.look.thick + 2 * more)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            p.setPen(pen)
            p.drawLine(a, back)
            pen = QtGui.QPen(colour, 1 + 2 * more)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            p.setPen(pen)
            p.setBrush(colour)
            p.drawPolygon(arrow)
        p.end()


class ZoneLayer(Through):
    """The map of the window, as mostly transparent boxes: what is spoken of, what belongs to it,
    the other parts, and the quiet zones with their worth."""

    def __init__(self, window: QtWidgets.QWidget) -> None:
        super().__init__(window)
        self.setObjectName("guide-zones")
        self.screen_map: M.ScreenMap | None = None
        self.zones: list[M.Zone] = []

    def show_map(self, screen: M.ScreenMap, zones: list[M.Zone]) -> None:
        self.setGeometry(self.parentWidget().rect())
        if (screen, zones) != (self.screen_map, self.zones):
            self.screen_map, self.zones = screen, zones
            self.update()

    def paintEvent(self, _event) -> None:  # noqa: N802 - Qt override
        if self.screen_map is None:
            return
        p, scheme = QtGui.QPainter(self), scheme_at()
        amber, calm, own = (
            QtGui.QColor(c)
            for c in (
                D.colour(scheme, "agent"),
                D.path_colour("done", scheme),
                D.path_colour("person", scheme),
            )
        )

        def box(at: Rect, colour: QtGui.QColor, much: float, says: str = "") -> None:
            fill, r = QtGui.QColor(colour), drawn(at)
            fill.setAlphaF(much)
            p.fillRect(r, fill)
            p.setPen(QtGui.QPen(colour, 1))
            p.drawRect(r.adjusted(0, 0, -1, -1))
            if says:
                p.drawText(r.adjusted(8, 4, -8, -4), Qt.AlignmentFlag.AlignLeft, says)

        for part in self.screen_map.parts:
            if part.role == M.FOCUS:
                continue
            in_scope = part.role == M.SCOPE
            box(part.at, own, SCOPE if in_scope else PART, "in scope" if in_scope else "")
        for n, zone in enumerate(self.zones, 1):
            box(zone.at, calm, ZONE, f"quiet zone {n} · worth {zone.worth:.2f}")
        if (focus := self.screen_map.focus) is not None:
            box(focus, amber, 0.0 if self.screen_map.large else SCOPE, "in focus")
        p.end()


__all__ = ["RING", "Tether", "Through", "ZoneLayer", "drawn", "plain"]
