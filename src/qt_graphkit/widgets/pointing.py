"""What is drawn over a window and takes no click (units 6 and 7 of the live reviews): the base of
it, the light around a target, the line from the speaking box to it, the layer that shows the quiet
zones (D103), and the veil over what is not referred to (D104).

Where they are is graphkit-core's (``speaking_box``, ``screen_map``); here they are only drawn.
What fades or flashes does so by the arranger (``widgets.arranger``): none of them has a timer or
an animation of its own.
"""

from __future__ import annotations

import math

from graphkit_core import screen_map as M
from graphkit_core.mwidget import design as D
from graphkit_core.space import Rect
from graphkit_core.speaking_box.lines import ARROW, BALL, BRACKET, bracket

from qt_graphkit._qt import Qt, QtCore, QtGui, QtWidgets
from qt_graphkit.widgets import arranger
from qt_graphkit.widgets.look import scheme_at

RING = 6  # px: the light around the target begins so far from it, and the arrow ends there
HALO = 3  # px: the ground's colour around the line, so that it shows on anything
DASHES = (5.0, 3.0)  # of the frame around many things, against its line
DOTS = (0.1, 3.0)  # a line with round ends that is all dots
FADE = "fade"  # what the arranger runs for the veil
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


def drawing_colour(calm: bool) -> QtGui.QColor:
    """Amber says where to look; ``calm`` is for what is only there as well."""
    return QtGui.QColor(D.colour(scheme_at(), "text-dim") if calm else D.colour("dark", "agent"))


class Light(Through):
    """The ring around the target the pointer is at; thicker for a moment when it is pressed.
    ``share``: how strong it is, for a secondary target less. ``open_at``: a dashed frame around
    many things, without the sides at which they go on beyond the view (None: a ring)."""

    def __init__(self, window: QtWidgets.QWidget, share: float = 1.0) -> None:
        super().__init__(window)
        self.setObjectName("guide-light")
        self.thick, self.share = False, share
        self.calm = False  # not amber: it has nothing to do with the step (D105)
        self.open_at: frozenset[str] | None = None
        self.outlined = True

    def around(self, rect: QtCore.QRect, open_at: frozenset[str] | None = None) -> None:
        if open_at != self.open_at:
            self.open_at = open_at
            self.update()
        if rect != self.geometry():
            self.setGeometry(rect)

    def outline(self, on: bool) -> None:
        """Without it only the tint is left: a bracket along the edge says where it is."""
        if on != self.outlined:
            self.outlined = on
            self.update()

    def flash(self) -> None:
        self.thick = True
        self.update()
        arranger.later(self, "plain", D.LENGTHS_MS["light flashes"], self._plain)

    def _plain(self) -> None:
        self.thick = False
        self.update()

    def paintEvent(self, _event) -> None:  # noqa: N802 - Qt override
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        color = drawing_colour(self.calm)
        pen = QtGui.QPen(color, (4 if self.thick else 2.5) * self.share)
        r = QtCore.QRectF(self.rect()).adjusted(2, 2, -2, -2)
        if self.open_at is not None:
            pen.setDashPattern(DASHES)
            p.setPen(pen)
            for side, a, b in (
                ("left", r.topLeft(), r.bottomLeft()),
                ("top", r.topLeft(), r.topRight()),
                ("right", r.topRight(), r.bottomRight()),
                ("bottom", r.bottomLeft(), r.bottomRight()),
            ):
                if side not in self.open_at:
                    p.drawLine(a, b)
            p.end()
            return
        p.setPen(pen if self.outlined or self.thick else Qt.PenStyle.NoPen)
        color.setAlpha(round((110 if self.thick else 35) * self.share))
        if self.height() < 90:  # a tint on a button or a row; only the ring on a whole panel
            p.setBrush(color)
        p.drawRoundedRect(r, D.RADII["medium"], D.RADII["medium"])
        p.end()


class Veil(Through):
    """The window's own ground over what is not referred to, so strongly (0 to 1), with an opening
    for each thing that is. From one state to the next it fades; clicks go through it."""

    def __init__(self, window: QtWidgets.QWidget) -> None:
        super().__init__(window)
        self.setObjectName("guide-veil")
        self.fade_ms = D.LENGTHS_MS["veil fades"]  # from one state to the next
        self.level, self.openings = 0.0, QtGui.QRegion()
        self._before = 0.0, QtGui.QRegion()
        self._share = 1.0

    def cover(self, level: float, openings: QtGui.QRegion, fades: bool) -> bool:
        """``fades``: something else is referred to now; else the same things have moved. Whether
        it has just appeared."""
        self.setGeometry(self.parentWidget().rect())
        if (level, openings) == (self.level, self.openings):
            return False
        came = not self.isVisible() and level > 0
        if not self.isVisible() and not level:
            self.level, self.openings = level, openings
            return False
        if fades or level != self.level:
            self._before = self.level, self.openings if self.level else openings
            if not level:  # it goes as it was
                openings = self.openings
            self._share = 0.0
        self.level, self.openings = level, openings
        self.setVisible(True)
        if self._share == 0.0:
            arranger.run(self, FADE, self.fade_ms, self._faded)
        self.update()
        return came

    def settle(self) -> None:
        """At once as it will be."""
        arranger.cancel(self, FADE)
        self._faded(1.0)

    def _faded(self, share) -> None:
        self._share = float(share)
        if self._share >= 1.0 and not self.level:
            self.hide()
        self.update()

    def off(self) -> None:
        arranger.cancel(self, FADE)
        self.level, self._share, self.openings = 0.0, 1.0, QtGui.QRegion()
        self.hide()

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt override
        everything, new = QtGui.QRegion(event.rect()), self._share
        was, before = self._before
        old = 1.0 - new if new < 1.0 else 0.0
        now_veiled, was_veiled = everything - self.openings, everything - before
        p = QtGui.QPainter(self)
        for region, much in (
            (now_veiled & was_veiled, new * self.level + old * was),
            (now_veiled - was_veiled, new * self.level),
            (was_veiled - now_veiled, old * was),
        ):
            colour = QtGui.QColor(self.palette().window().color())
            colour.setAlphaF(min(max(much, 0.0), 1.0))
            for rect in region:
                p.fillRect(rect, colour)
        p.end()


class Tether(Through):
    """The line from the box's corner, and what it ends in (``lines.end_for``): an arrow, a ball on
    the edge of its target, or a bracket along it. ``share``: how strong it is, for a secondary
    target less."""

    def __init__(self, window: QtWidgets.QWidget, share: float = 1.0) -> None:
        super().__init__(window)
        self.setObjectName("guide-line-to-target")
        self.look, self.share = D.PATH_LOOKS[D.PATH_LOOK], share
        self.calm = False  # dotted, and not amber (D105)
        self.start = self.tip = QtCore.QPointF()  # in the window's coordinates
        self.end = ARROW
        self._bracket = QtCore.QLineF()  # along the edge of the target

    @property
    def bracket_line(self) -> QtCore.QLineF:
        """Of a line that ends in a bracket: where that lies, along the edge of its target (a
        line of no length: it ends in something else)."""
        return self._bracket

    def head(self) -> float:
        """The arrow's length, in px; the ball is as wide."""
        return 8 + 4 * self.thick()

    def thick(self) -> float:
        return self.look.thick * self.share

    def go(
        self,
        start: tuple[int, int],
        tip: tuple[int, int],
        end: str = ARROW,
        at: Rect | None = None,
        framed: bool = False,
    ) -> None:
        """``at``: the target, for a bracket along it. ``framed``: its frame is its own edge, else
        a light goes around it."""
        a, b = QtCore.QPointF(*start), QtCore.QPointF(*tip)
        long = math.dist(start, tip)
        if long > RING + self.head() and not (framed and end == BALL):
            b -= (b - a) * (RING / long)
        along = QtCore.QLineF()
        if end == BRACKET and at is not None:
            along = self._along(b, tip, at)
        if (a, b, end, along) == (self.start, self.tip, self.end, self._bracket):
            return
        self.start, self.tip, self.end, self._bracket = a, b, end, along
        room = math.ceil(self.head()) + HALO
        around = QtCore.QRectF(a, b).normalized()
        if not along.isNull():
            around = around.united(QtCore.QRectF(along.p1(), along.p2()).normalized())
        around.adjust(-room, -room, room, room)
        self.setGeometry(around.toAlignedRect())
        self.update()

    def _along(self, b: QtCore.QPointF, tip: tuple[int, int], at: Rect) -> QtCore.QLineF:
        """The bracket along the edge of the target that the line comes to (``lines.bracket`` says
        how much of it), as far off that edge as the line ends."""
        (x, y), (x2, y2) = bracket(tip, at)
        if x == x2:
            return QtCore.QLineF(b.x(), y, b.x(), y2)
        return QtCore.QLineF(x, b.y(), x2, b.y())

    def _ends(self, p: QtGui.QPainter, a, b, back, colour, more: float) -> None:
        """What the line ends in; ``more``: px around it, of the ground's colour."""
        if self.end == BALL:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(colour)
            wide = self.head() / 2 + more
            p.drawEllipse(b, wide, wide)
            return
        if self.end == BRACKET and not self._bracket.isNull():
            line = self._bracket.translated(-self.pos().toPointF())
            hook = (b - a) / max(math.dist((a.x(), a.y()), (b.x(), b.y())), 1) * RING
            hook = QtCore.QPointF(0, hook.y()) if line.dx() else QtCore.QPointF(hook.x(), 0)
            pen = QtGui.QPen(colour, self.thick() + 2 * more)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPolyline(
                QtGui.QPolygonF([line.p1() + hook, line.p1(), line.p2(), line.p2() + hook])
            )
            return
        along = b - back
        wide = QtCore.QPointF(-along.y(), along.x()) * 0.45
        pen = QtGui.QPen(colour, 1 + 2 * more)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        p.setBrush(colour)
        p.drawPolygon(QtGui.QPolygonF([b, back + wide, back - wide]))

    def paintEvent(self, _event) -> None:  # noqa: N802 - Qt override
        a, b = self.start - self.pos().toPointF(), self.tip - self.pos().toPointF()
        long = math.dist((a.x(), a.y()), (b.x(), b.y()))
        if long < 1:
            return
        back = b - (b - a) / long * self.head()
        to = back if self.end == ARROW else b
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        amber = drawing_colour(self.calm)
        halo = self.palette().window().color()
        p.setOpacity(self.look.pointing * (1 + self.share) / 2)
        for colour, more in ((halo, HALO), (amber, 0)):
            pen = QtGui.QPen(colour, self.thick() + 2 * more)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            if self.calm:
                if more:
                    continue
                pen.setDashPattern(DOTS)
            p.setPen(pen)
            p.drawLine(a, to)
            self._ends(p, a, b, back, colour, more)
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


__all__ = ["RING", "Light", "Tether", "Through", "Veil", "ZoneLayer", "drawn", "plain"]
