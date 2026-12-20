"""Scene items for authoring a query (D67): cards, tabs inside a rim, ports, phantoms, wires,
callouts and the pictures a focus change carries. Plain graphics items in a light scene, as the
Revelation-renderer's (D66): NodeGraphQt's node items would not take tabs, rims and ports.

A **card** is a chosen variable: compact (its noun phrase) or **rich** (larger, with its offers
snuggled inside a **rim** as **tabs**; edges end on the rim at a **port** beside each tab). A
**phantom** is an offered variable, drawn where it would land, in its label's outline. The items
draw and say when they are pointed at or clicked; what that means is the view's
(``widgets.authoring``) and the rules are the core's (``graphkit_core.authoring``).
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass

from graphkit_core.mwidget import design as D

from qt_graphkit._qt import QtCore, QtGui, QtWidgets
from qt_graphkit.view.shapes import outline_path

P, R = QtCore.QPointF, QtCore.QRectF
SCHEME = "dark"  # the authoring scene's colours: design's roles (D69) in this scheme
BACK = D.colour(SCHEME, "canvas")
AMBER = D.colour(SCHEME, "mark")
BLUE = D.colour(SCHEME, "accent-text")
WHITE = D.colour(SCHEME, "title")


@dataclass(frozen=True)
class Look:
    fill: str
    border: str
    text: str
    dashed: bool
    size: float  # point size
    bold: bool
    rest: float = 1.0  # opacity at rest, for the faintest offer (the busiest is opaque)


# the cards' own looks, tuned by hand for contrast (not design's roles yet)
# contrast (the owner, 2026-12-15): near-white on darker fills, tabs and phantoms bright at rest
STRONG = {
    "chosen": Look("#2f5f8f", BLUE, "#ffffff", False, 11, True),
    "step": Look("#1c2127", "#a9b4c0", "#f4f6f8", True, 9.5, False, 0.72),
    "filter": Look("#1b2a20", "#93c7a0", "#ecf7ef", True, 9.5, False, 0.72),
    "more": Look("#1c2127", "#a9b4c0", "#f4f6f8", True, 9.5, True, 0.72),
    "mod": Look("#3a3320", "#c9a14a", "#f0dcae", False, 9, False),
    "rim": Look("#202a35", "#5d7fa3", "#ffffff", False, 9, False),
}
SOFT = {
    "chosen": Look("#34506b", "#7c98b4", "#dde6ee", False, 11, True),
    "step": Look("#22272d", "#7d8792", "#c4cad0", True, 9.5, False, 0.5),
    "filter": Look("#212b24", "#76967e", "#c4d2c8", True, 9.5, False, 0.5),
    "more": Look("#22272d", "#7d8792", "#c4cad0", True, 9.5, True, 0.5),
    "mod": Look("#36311f", "#a08443", "#d8c69c", False, 9, False),
    "rim": Look("#222a32", "#4d6680", "#dde6ee", False, 9, False),
}
LOOKS = {"strong": STRONG, "soft": SOFT}


def font(size: float, bold: bool = False, italic: bool = False) -> QtGui.QFont:
    f = QtGui.QFont()
    f.setPointSizeF(max(size, 4.0))
    f.setBold(bold)
    f.setItalic(italic)
    return f


def wrap(text: str, f: QtGui.QFont, width: float) -> str:
    """``text`` broken between words into lines no wider than ``width``."""
    m, out = QtGui.QFontMetricsF(f), []
    for para in text.split("\n"):
        line = ""
        for word in para.split(" "):
            trial = f"{line} {word}".strip()
            if line and m.horizontalAdvance(trial) > width:
                out.append(line)
                line = word
            else:
                line = trial
        out.append(line)
    return "\n".join(out)


class Pointable:
    """An item that says when the pointer comes and goes, and when it is clicked."""

    hovered: Callable[[bool], None] | None = None
    clicked: Callable[[], None] | None = None

    def _enter(self) -> None:
        if self.hovered is not None:
            self.hovered(True)

    def _leave(self) -> None:
        if self.hovered is not None:
            self.hovered(False)

    def _press(self) -> None:
        if self.clicked is not None:  # later: the scene may be redrawn by what it does
            QtCore.QTimer.singleShot(0, self.clicked)


class BoxItem(QtWidgets.QGraphicsObject, Pointable):
    """A rounded box with words: a card's head, a tab, a corner tab, a rim. It glows when lit
    and comes up to full strength while pointed at."""

    def __init__(
        self,
        text: str,
        look: Look,
        *,
        scale: float = 1.0,
        width: float = 0.0,
        height: float = 0.0,
        left: bool = False,
        emphasis: float = 1.0,
        cursor: bool = False,
        tip: str = "",
        z: float = 1.0,
        body: str = "",
    ) -> None:
        super().__init__()
        self.text, self.look, self.left, self.cursor_ring = text, look, left, cursor
        self.body = body  # smaller lines under the words (a rich card's)
        self.lit = False
        self.font = font(look.size * scale, look.bold)
        self.body_font = font((look.size - 1.5) * scale)
        m = QtGui.QFontMetricsF(self.font)
        lines = text.split("\n") if text else [""]
        w = max(width, max(m.horizontalAdvance(x) for x in lines) + 22 if text else width)
        head = m.height() * len(lines) + 12 if text else 0.0
        bh = (
            QtGui.QFontMetricsF(self.body_font).height() * (body.count("\n") + 1) + 8 if body else 0
        )
        h = max(head + bh, height)
        self.rect = R(-w / 2, -h / 2, w, h)
        self.text_rect = R(-w / 2, -h / 2, w, head) if body else R(self.rect)
        self.rest = look.rest + (1.0 - look.rest) * emphasis
        self.z = z
        self.setZValue(z)
        self.setOpacity(self.rest)
        self.setAcceptHoverEvents(True)
        if tip:
            self.setToolTip(tip)

    def set_clicked(self, do: Callable[[], None] | None) -> BoxItem:
        self.clicked = do
        if do is not None:
            self.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        return self

    def light(self, on: bool) -> None:
        self.lit = on
        self.update()

    def boundingRect(self) -> QtCore.QRectF:  # noqa: N802 - Qt's name
        return self.rect.adjusted(-8, -8, 8, 8)

    def paint(self, p: QtGui.QPainter, _option, _widget=None) -> None:
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        if self.lit:
            p.setPen(QtGui.QPen(QtGui.QColor(*D.rgba_of(AMBER, 120)), 9))
            p.setBrush(QtCore.Qt.BrushStyle.NoBrush)
            glow = D.radius("large")
            p.drawRoundedRect(self.rect.adjusted(-3, -3, 3, 3), glow, glow)
        ring = self.cursor_ring
        pen = QtGui.QPen(QtGui.QColor(AMBER if ring else self.look.border), 3 if ring else 1.3)
        if self.look.dashed:
            pen.setStyle(QtCore.Qt.PenStyle.DashLine)
        p.setPen(pen)
        p.setBrush(QtGui.QColor(self.look.fill))
        corner = D.radius("medium")
        p.drawRoundedRect(self.rect, corner, corner)
        if not self.text:
            return
        p.setPen(QtGui.QColor(self.look.text))
        p.setFont(self.font)
        if self.left:
            align = QtCore.Qt.AlignmentFlag.AlignLeft | QtCore.Qt.AlignmentFlag.AlignVCenter
            p.drawText(self.text_rect.adjusted(10, 0, -6, 0), align, self.text)
        else:
            p.drawText(self.text_rect, QtCore.Qt.AlignmentFlag.AlignCenter, self.text)
        if self.body:
            p.setFont(self.body_font)
            below = R(self.rect.left() + 12, self.text_rect.bottom(), self.rect.width() - 24, 0)
            below.setBottom(self.rect.bottom() - 4)
            top = QtCore.Qt.AlignmentFlag.AlignLeft | QtCore.Qt.AlignmentFlag.AlignTop
            p.drawText(below, top, self.body)

    def grow_to(self, height: float) -> None:
        """At least ``height`` tall, the words staying at the top (a rich card beside its
        columns of tabs)."""
        if height <= self.rect.height():
            return
        self.prepareGeometryChange()
        w, head = self.rect.width(), self.text_rect.height()
        self.rect = R(-w / 2, -height / 2, w, height)
        self.text_rect = R(-w / 2, -height / 2, w, head if self.body else height)

    def hoverEnterEvent(self, event) -> None:  # noqa: N802 - Qt's name
        self.setOpacity(1.0)
        self.setZValue(self.z + 4)
        self._enter()

    def hoverLeaveEvent(self, event) -> None:  # noqa: N802 - Qt's name
        self.setOpacity(self.rest)
        self.setZValue(self.z)
        self._leave()

    def mousePressEvent(self, event) -> None:  # noqa: N802 - Qt's name
        if self.clicked is not None and event.button() == QtCore.Qt.MouseButton.LeftButton:
            self._press()
            event.accept()
            return
        event.ignore()


class PhantomItem(QtWidgets.QGraphicsObject, Pointable):
    """An offered variable where it would land: its label's outline, a header (name and label),
    its noun phrase and a few numbers."""

    def __init__(
        self,
        title: str,
        phrase: str,
        lines: list[str],
        outline: str,
        *,
        band: bool = False,
        scale: float = 1.0,
        strong: bool = False,
        soft: bool = False,
    ) -> None:
        super().__init__()
        self.title, self.outline, self.band = title, outline, band
        self.f_head, self.f_phrase = font(10 * scale, True), font(9 * scale, italic=True)
        self.f_line = font(8.5 * scale)
        w = 280.0 * scale
        self.phrase = wrap(phrase, self.f_phrase, w - 50)
        self.lines = wrap("\n".join(x for x in lines if x), self.f_line, w - 50).split("\n")
        mh, mp, ml = (
            QtGui.QFontMetricsF(f).height() for f in (self.f_head, self.f_phrase, self.f_line)
        )
        self.top = 14.0 if outline == "cylinder" else 6.0
        self.h_head = mh + 6
        h = self.top + self.h_head + 6 + mp * (self.phrase.count("\n") + 1) + 6
        h += ml * len(self.lines) + 10
        self.rect = R(-w / 2, -h / 2, w, h)
        self.soft = soft
        self.rest = 1.0 if strong else (0.6 if soft else 0.82)
        self.lit = False
        self.setOpacity(self.rest)
        self.setZValue(1)
        self.setAcceptHoverEvents(True)
        self.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        self.setToolTip("click to add it")

    def as_detail(self) -> PhantomItem:
        """Shown over or beside what is pointed at: it takes no pointer itself, so the pointer is
        still judged against the original and passes on to what is underneath."""
        self.setAcceptHoverEvents(False)
        self.setAcceptedMouseButtons(QtCore.Qt.MouseButton.NoButton)
        self.unsetCursor()
        self.setToolTip("")
        self.rest = 1.0
        self.setOpacity(1.0)
        self.setZValue(40)
        return self

    def light(self, on: bool) -> None:
        self.lit = on
        self.update()

    def boundingRect(self) -> QtCore.QRectF:  # noqa: N802 - Qt's name
        return self.rect.adjusted(-6, -6, 6, 6)

    def paint(self, p: QtGui.QPainter, _option, _widget=None) -> None:
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        r = self.rect
        if self.lit:
            p.setPen(QtGui.QPen(QtGui.QColor(*D.rgba_of(AMBER, 110)), 8))
            p.setBrush(QtCore.Qt.BrushStyle.NoBrush)
            glow = D.radius("xlarge")
            p.drawRoundedRect(r.adjusted(-3, -3, 3, 3), glow, glow)
        pen = QtGui.QPen(QtGui.QColor(BLUE), 1.6)
        pen.setStyle(QtCore.Qt.PenStyle.DashLine)
        p.setPen(pen)
        p.setBrush(QtGui.QColor(*D.rgba_of(D.colour(SCHEME, "accent-soft"), 230)))
        path = outline_path(self.outline, r.width(), r.height()).translated(r.topLeft())
        if self.outline == "box":
            path = QtGui.QPainterPath()
            path.addRoundedRect(r, D.radius("large"), D.radius("large"))
        p.drawPath(path)
        inset = 22 if self.outline in ("hexagon", "slanted", "pill") else 12
        y = r.top() + self.top
        text = QtGui.QColor(D.colour(SCHEME, "text" if self.soft else "title"))
        p.setPen(text)
        p.setFont(self.f_head)
        centre = QtCore.Qt.AlignmentFlag.AlignCenter
        p.drawText(R(r.left() + inset, y, r.width() - 2 * inset, self.h_head), centre, self.title)
        y += self.h_head
        if self.band:  # a header band, as a class box in a diagram
            p.setPen(QtGui.QPen(QtGui.QColor(*D.rgba_of(BLUE, 120)), D.BORDER["thin"]))
            p.drawLine(P(r.left(), y + 2), P(r.right(), y + 2))
        y += 6
        p.setPen(QtGui.QColor(WHITE) if not self.soft else text)
        p.setFont(self.f_phrase)
        mp = QtGui.QFontMetricsF(self.f_phrase).height() * (self.phrase.count("\n") + 1)
        p.drawText(R(r.left() + inset, y, r.width() - 2 * inset, mp), centre, self.phrase)
        y += mp + 6
        p.setPen(QtGui.QColor(D.colour(SCHEME, "text")) if not self.soft else text)
        p.setFont(self.f_line)
        ml = QtGui.QFontMetricsF(self.f_line).height()
        for line in self.lines:
            p.drawText(R(r.left() + inset, y, r.width() - 2 * inset, ml), centre, line)
            y += ml

    def hoverEnterEvent(self, event) -> None:  # noqa: N802 - Qt's name
        self.setOpacity(1.0)
        self.setZValue(5)
        self._enter()

    def hoverLeaveEvent(self, event) -> None:  # noqa: N802 - Qt's name
        self.setOpacity(self.rest)
        self.setZValue(1)
        self._leave()

    def mousePressEvent(self, event) -> None:  # noqa: N802 - Qt's name
        if self.clicked is not None and event.button() == QtCore.Qt.MouseButton.LeftButton:
            self._press()
            event.accept()
            return
        event.ignore()


class WireItem(QtWidgets.QGraphicsPathItem, Pointable):
    """A chosen clause's edge, from the parent's rim to the child's; it lights with its node."""

    def __init__(self, path: QtGui.QPainterPath, pen: QtGui.QPen) -> None:
        super().__init__(path)
        self.base = QtGui.QPen(pen)
        self.setPen(pen)
        self.setAcceptHoverEvents(True)
        self.setZValue(0)

    def shape(self) -> QtGui.QPainterPath:
        s = QtGui.QPainterPathStroker()
        s.setWidth(14)
        return s.createStroke(self.path())

    def light(self, on: bool) -> None:
        pen = QtGui.QPen(self.base)
        if on:
            pen.setColor(QtGui.QColor(AMBER))
            pen.setWidthF(3.5)
        self.setPen(pen)

    def hoverEnterEvent(self, event) -> None:  # noqa: N802 - Qt's name
        self._enter()

    def hoverLeaveEvent(self, event) -> None:  # noqa: N802 - Qt's name
        self._leave()


class GhostItem(QtWidgets.QGraphicsPixmapItem):
    """A picture of a node, its old look or its new, carried from the old place to the new while
    a focus change is shown."""

    def __init__(self, pixmap: QtGui.QPixmap) -> None:
        super().__init__(pixmap)
        self.setAcceptHoverEvents(False)
        self.setAcceptedMouseButtons(QtCore.Qt.MouseButton.NoButton)
        self.setTransformationMode(QtCore.Qt.TransformationMode.SmoothTransformation)
        self.setZValue(50)

    def at(self, r: QtCore.QRectF) -> None:
        pix = self.pixmap()
        sx, sy = r.width() / max(pix.width(), 1), r.height() / max(pix.height(), 1)
        self.setTransform(QtGui.QTransform.fromScale(sx, sy))
        self.setPos(r.topLeft())


def lerp_rect(a: QtCore.QRectF, b: QtCore.QRectF, t: float) -> QtCore.QRectF:
    return R(
        a.x() + (b.x() - a.x()) * t,
        a.y() + (b.y() - a.y()) * t,
        a.width() + (b.width() - a.width()) * t,
        a.height() + (b.height() - a.height()) * t,
    )


def arrow_head(
    tip: QtCore.QPointF, came_from: QtCore.QPointF, size: float = 10.0
) -> QtGui.QPolygonF:
    ang = math.atan2(tip.y() - came_from.y(), tip.x() - came_from.x())
    return QtGui.QPolygonF(
        [tip] + [tip - P(size * math.cos(ang + d), size * math.sin(ang + d)) for d in (0.4, -0.4)]
    )


def route(p0: QtCore.QPointF, p1: QtCore.QPointF, curved: bool = True) -> QtGui.QPainterPath:
    """A line from ``p0`` (leaving rightwards) to ``p1`` (coming in from the left)."""
    path = QtGui.QPainterPath(p0)
    if curved:
        mx = (p0.x() + p1.x()) / 2
        path.cubicTo(mx, p0.y(), mx, p1.y(), p1.x(), p1.y())
    else:
        path.lineTo(p1)
    return path


def leaving(p0: QtCore.QPointF, side: str, p1: QtCore.QPointF) -> QtGui.QPainterPath:
    """A line that leaves a port the way the port faces, then swings round into ``p1`` from its
    left (a phantom's edge)."""
    if side == "right":
        return route(p0, p1)
    out = {"left": (-1, 0), "top": (0, -1), "bottom": (0, 1)}[side]
    path = QtGui.QPainterPath(p0)
    path.cubicTo(P(p0.x() + out[0] * 160, p0.y() + out[1] * 160), P(p1.x() - 200, p1.y()), p1)
    return path


def cone(
    source: QtCore.QRectF, target: QtCore.QRectF, side: str
) -> tuple[QtGui.QPolygonF, QtGui.QLinearGradient]:
    """The faint cone that ties a callout (``target``) to what it tells of (``source``), which it
    stands beside on ``side``."""
    s, t = source, target
    corners = {
        "right": (s.topRight(), t.topLeft(), t.bottomLeft(), s.bottomRight()),
        "left": (s.topLeft(), t.topRight(), t.bottomRight(), s.bottomLeft()),
        "top": (s.topLeft(), t.bottomLeft(), t.bottomRight(), s.topRight()),
        "bottom": (s.bottomLeft(), t.topLeft(), t.topRight(), s.bottomRight()),
    }[side]
    grad = QtGui.QLinearGradient(s.center(), t.center())
    grad.setColorAt(0.0, QtGui.QColor(*D.rgba_of(AMBER, 70)))
    grad.setColorAt(1.0, QtGui.QColor(*D.rgba_of(AMBER, 18)))
    return QtGui.QPolygonF(list(corners)), grad


OPPOSITE = {"left": "right", "right": "left", "top": "bottom", "bottom": "top"}


def callout_side(
    side: str,
    place: Callable[[str], QtCore.QRectF],
    crowded: Callable[[QtCore.QRectF], bool],
    pointed: QtCore.QRectF,
    node: QtCore.QRectF,
) -> str:
    """The side a callout stands on: its own (the tab's side), else when that is crowded the
    nearer of the sides across, then the far side; its own when all are crowded."""
    if not crowded(place(side)):
        return side
    c = node.center()
    if side in ("top", "bottom"):
        across = ["left", "right"] if pointed.center().x() < c.x() else ["right", "left"]
    else:
        across = ["top", "bottom"] if pointed.center().y() < c.y() else ["bottom", "top"]
    for other in (*across, OPPOSITE[side]):
        if not crowded(place(other)):
            return other
    return side


def towards_middle(r: QtCore.QRectF, seen: QtCore.QRectF) -> str:
    """The side of ``r`` that faces the middle of what is seen (a phantom's callout side)."""
    d = seen.center() - r.center()
    if abs(d.x()) * seen.height() >= abs(d.y()) * seen.width():
        return "right" if d.x() > 0 else "left"
    return "bottom" if d.y() > 0 else "top"
