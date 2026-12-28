"""Outlines and the geometry of lines between them (D65): plain Qt geometry, no items.

A node with an ``outline`` (the perspective channel: box, cylinder, pill, diamond, hexagon,
slanted; D65, slanted D67) is
drawn as that outline around its name, sized to the name. A line between two such nodes leaves
the side of one that faces the other and ends where it meets the other's outline: on the side
facing it, or on the node's fixed ``entry`` side (a decision's top, as flowcharts draw it). A line
that comes from behind a fixed side swings round the node to come in at it.

A line with a course (D92) runs ``through`` its points instead, in straight pieces with slightly
rounded corners.
"""

from __future__ import annotations

import math
from collections.abc import Sequence

from qt_graphkit._qt import QtCore, QtGui

P, R = QtCore.QPointF, QtCore.QRectF
WRAP = 165.0  # how wide a name may grow before it wraps
CYLINDER_LID = 16.0  # the height of a cylinder's top ellipse
CENTRE = QtCore.Qt.AlignmentFlag.AlignCenter | QtCore.Qt.TextFlag.TextWordWrap
LEFT = QtCore.Qt.AlignmentFlag.AlignLeft | QtCore.Qt.TextFlag.TextWordWrap
SIDES = {"right": (1, 0), "left": (-1, 0), "down": (0, 1), "up": (0, -1)}
SIDE_GAP = 20.0  # nodes further apart than this across face each other sideways
# a node's entry (the perspective channel) as the side it names here
ENTRY_SIDE = {"top": "up", "bottom": "down", "left": "left", "right": "right"}
LEAD = 36.0  # how far out from a fixed entry a line lines up before coming in
CORNER = 10.0  # how much of a straight piece a rounded corner takes, at most
CLEAR = 28.0  # how far beside the node a line passes when it swings round to its entry


def text_size(text: str, font: QtGui.QFont, width: float = WRAP) -> tuple[float, float]:
    """The size ``text`` takes in ``font``, wrapped at ``width``."""
    r = QtGui.QFontMetricsF(font).boundingRect(R(0, 0, width, 10000), CENTRE, text)
    return math.ceil(r.width()) + 2, math.ceil(r.height())


def outline_size(outline: str, tw: float, th: float) -> tuple[float, float]:
    """The size of an outline that holds a text of ``tw`` by ``th``."""
    w, h = tw + 24, th + 18
    if outline == "diamond":  # the text's box fits inside: its shares of width and height add to 1
        return tw * 1.75 + 10, th * 2.35 + 10
    if outline == "cylinder":
        return w, h + CYLINDER_LID + 2
    if outline in ("hexagon", "slanted"):
        return w + 22, h
    return w, h


def outline_path(outline: str, w: float, h: float) -> QtGui.QPainterPath:
    """The outline's path in a ``w`` by ``h`` box at the origin."""
    path = QtGui.QPainterPath()
    k = min(16.0, h / 2)
    if outline == "pill":
        path.addRoundedRect(R(0, 0, w, h), h / 2, h / 2)
    elif outline == "cylinder":
        e = CYLINDER_LID
        path.moveTo(0, e / 2)
        path.arcTo(R(0, 0, w, e), 180, -180)
        path.lineTo(w, h - e / 2)
        path.arcTo(R(0, h - e, w, e), 0, -180)
        path.closeSubpath()
    elif outline in ("diamond", "hexagon", "slanted"):
        points = {
            "diamond": [(w / 2, 0), (w, h / 2), (w / 2, h), (0, h / 2)],
            "hexagon": [(k, 0), (w - k, 0), (w, h / 2), (w - k, h), (k, h), (0, h / 2)],
            "slanted": [(k, 0), (w, 0), (w - k, h), (0, h)],  # a value held (D67)
        }[outline]
        path.addPolygon(QtGui.QPolygonF([P(*p) for p in points]))
        path.closeSubpath()
    else:  # box
        path.addRoundedRect(R(0, 0, w, h), 3, 3)
    return path


def text_area(outline: str, w: float, h: float) -> QtCore.QRectF:
    """Where the name goes inside the outline."""
    if outline == "cylinder":
        return R(0, CYLINDER_LID - 4, w, h - CYLINDER_LID + 4)
    return R(0, 0, w, h)


def facing(a: QtCore.QRectF, b: QtCore.QRectF) -> tuple[str, str]:
    """(the side of ``a`` facing ``b``, the side of ``b`` facing ``a``), rectangles in the
    scene: sideways when they stand apart across, else up or down."""
    ca, cb = a.center(), b.center()
    gap = abs(cb.x() - ca.x()) - (a.width() + b.width()) / 2
    if gap > SIDE_GAP:
        return ("right", "left") if cb.x() > ca.x() else ("left", "right")
    return ("down", "up") if cb.y() > ca.y() else ("up", "down")


def edge_point(path: QtGui.QPainterPath, w: float, h: float, side: str) -> QtCore.QPointF:
    """Where a ray from the middle of a ``w`` by ``h`` outline towards ``side`` leaves it (in
    the outline's own coordinates)."""
    dx, dy = SIDES[side]
    lo, hi = 0.0, max(w, h)
    for _ in range(14):
        mid = (lo + hi) / 2
        if path.contains(P(w / 2 + dx * mid, h / 2 + dy * mid)):
            lo = mid
        else:
            hi = mid
    return P(w / 2 + dx * lo, h / 2 + dy * lo)


def curve(p: QtCore.QPointF, out: str, q: QtCore.QPointF, into: str) -> QtGui.QPainterPath:
    """A curve leaving ``p`` towards ``out`` and arriving at ``q`` from ``into``."""
    reach = 0.45 * max(abs(q.x() - p.x()), abs(q.y() - p.y()))
    u, v = SIDES[out], SIDES[into]
    path = QtGui.QPainterPath(p)
    path.cubicTo(
        P(p.x() + u[0] * reach, p.y() + u[1] * reach),
        P(q.x() + v[0] * reach, q.y() + v[1] * reach),
        q,
    )
    return path


def through(points: Sequence[tuple[float, float]]) -> QtGui.QPainterPath:
    """A path along ``points`` in straight pieces, its corners rounded.

    The first piece leaves level and the last comes in level. A level piece between two points
    runs beside nodes, and the room at its ends is free: it is drawn on a little past each end, so
    that a corner lies wholly in the free room and never cuts into what the piece runs beside."""
    last = len(points) - 1
    level = [a[1] == b[1] for a, b in zip(points, points[1:], strict=False)]
    way: list[tuple[float, float, float]] = []  # x, y, how much its corner may take
    for i, (x, y) in enumerate(points):
        before, after = i > 0 and level[i - 1], i < last and level[i]
        if before and after:
            continue  # no corner here
        start, end = i == 0, i == last
        if start or end:
            way.append((x, y, 0.0))
        lead = None  # the next point, when a level piece ends here
        if (before or start) and not after and not end:
            lead = points[i + 1]
            ahead = 1.0 if start else math.copysign(1.0, x - points[i - 1][0])
        elif (after or end) and not before and not start:
            lead = points[i - 1]
            ahead = -1.0 if end else math.copysign(1.0, x - points[i + 1][0])
        if lead is not None:
            on = max(0.0, min(CORNER, (lead[0] - x) * ahead / 3))
            corner = (x + ahead * on, y, on)
            way.insert(len(way) - 1, corner) if end else way.append(corner)
        elif not (start or end):
            way.append((x, y, CORNER))
    path = QtGui.QPainterPath(P(way[0][0], way[0][1]))
    for (ax, ay, _), (x, y, most), (bx, by, _) in zip(way, way[1:], way[2:], strict=False):
        back, on = math.hypot(ax - x, ay - y), math.hypot(bx - x, by - y)
        cut = min(most, back / 2, on / 2)
        if cut <= 0:
            path.lineTo(x, y)
            continue
        path.lineTo(x + (ax - x) * cut / back, y + (ay - y) * cut / back)
        path.quadTo(x, y, x + (bx - x) * cut / on, y + (by - y) * cut / on)
    path.lineTo(way[-1][0], way[-1][1])
    return path


def entering(
    p: QtCore.QPointF, out: str, q: QtCore.QPointF, into: str, across: float
) -> QtGui.QPainterPath:
    """A curve from ``p`` (leaving towards ``out``) into a fixed entry at ``q`` (arriving from
    ``into``). From in front of the entry it is a curve whose last stretch comes straight in;
    from behind it or beside it, it swings out past the node's corner (``across``: the node's
    half extent across the entry) to a point ``LEAD`` in front of the entry, and comes in."""
    u, v = SIDES[out], SIDES[into]
    path = QtGui.QPainterPath(p)
    ahead = (p.x() - q.x()) * v[0] + (p.y() - q.y()) * v[1]
    if ahead >= LEAD:
        # no farther out than the way ahead, so the curve never turns back past either end
        reach = max(LEAD, min(0.45 * max(abs(q.x() - p.x()), abs(q.y() - p.y())), ahead))
        path.cubicTo(
            P(p.x() + u[0] * reach, p.y() + u[1] * reach),
            P(q.x() + v[0] * reach, q.y() + v[1] * reach),
            q,
        )
        return path
    t = (abs(v[1]), abs(v[0]))  # across the entry
    off = across + CLEAR
    if (p.x() - q.x()) * t[0] + (p.y() - q.y()) * t[1] < 0:
        off = -off
    w = P(q.x() + v[0] * LEAD + t[0] * off, q.y() + v[1] * LEAD + t[1] * off)
    reach = max(LEAD, 0.45 * max(abs(w.x() - p.x()), abs(w.y() - p.y())))
    path.cubicTo(
        P(p.x() + u[0] * reach, p.y() + u[1] * reach),
        P(w.x() - v[0] * LEAD, w.y() - v[1] * LEAD),
        w,
    )
    k = 0.55 * abs(off)
    path.cubicTo(
        P(w.x() + v[0] * LEAD, w.y() + v[1] * LEAD), P(q.x() + v[0] * k, q.y() + v[1] * k), q
    )
    return path
