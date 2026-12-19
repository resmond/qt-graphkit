"""A stack: every layer's live graph view drawn on a plane of its own, and still usable there (D70).

Each plane holds a hidden view of one layer, drawn into a picture whenever it changes; a click on
a plane goes to the node under it, as if the view were on the screen (click, drag, type). An empty
part of a plane lets the click through to the plane behind. Lines between planes are the links
from what is derived to what it is derived from; on one plane they arch towards the eye, so they
clear the boxes. A chosen node keeps only its own lines lit, through every layer.

Views are the host's (``qt_graphkit.widgets.GraphWidget`` has all that is needed: ``picture``,
``node_at``, ``send_mouse``, ``send_key``, ``activate``, ``on_scene_changed``); this package does
not import them, so it stays apart and can be left out.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from typing import Any

from graphkit_core.arrangement import Arranger, PlaneLine, StackCamera

from qt_graphkit._qt import QtCore, QtGui, QtWidgets, Signal
from qt_graphkit.planes.painter import GLIDE_MS, PlanePainter

ARCH_PARTS, ARCH_LIFT = 12, 0.12
TURNED = {"yaw": -32.0, "pitch": 20.0}


class StackView(QtWidgets.QWidget):
    """The planes of an arrangement's stack, from its ``Arranger`` and one view per layer."""

    chosen = Signal(object)  # the element clicked, or None: beside every element

    def __init__(
        self,
        arranger: Arranger,
        views: Sequence[Any],
        tints: Sequence[str],
        parent: QtWidgets.QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.arranger, self.views = arranger, list(views)
        g = arranger.layered
        p = arranger.places
        self.rect_of = QtCore.QRectF(-20, -20, p.wide + 40, p.high + 40)
        names = [g.layer_at(k) for k in range(len(g.layers))]
        self.painter = PlanePainter(names, list(tints), self.rect_of, self)
        self.tints = [QtGui.QColor(t) for t in tints]
        self.stale = [True] * len(self.views)
        self.grabbed: int | None = None
        self.focus: int | None = None
        self.pressed: QtCore.QPointF | None = None
        box = QtWidgets.QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.addWidget(self.painter)
        self.due = QtCore.QTimer(self)  # many changes in a row are handed over once
        self.due.setSingleShot(True)
        self.due.timeout.connect(self.hand_over)
        self._stops = [
            v.on_scene_changed(lambda k=k: self.touch(k)) for k, v in enumerate(self.views)
        ]
        self.painter.on_mouse, self.painter.on_key = self.mouse, self.key
        self.due.start(0)

    # ---- to the painter --------------------------------------------------------------------
    def touch(self, depth: int | None = None) -> None:
        """A plane's view changed (None: only the lines)."""
        if depth is not None:
            self.stale[depth] = True
        try:
            self.due.start(0)
        except RuntimeError:  # this stack is gone, its views not yet: stop listening
            self.close_views()

    def hand_over(self) -> None:
        for k, v in enumerate(self.views):
            if self.stale[k] and self.painter.shown[k]:
                self.stale[k] = False
                self.painter.put_picture(k, v.picture(self.rect_of))
        self.painter.put_lines(self.lines())

    def lines(self) -> list[PlaneLine]:
        """Every link: between planes straight, on one plane an arch towards the eye."""
        a = self.arranger
        g, centre, h = a.layered, a.places.centre, a.places.sizes.box_h
        lit = a.lit()
        out = []
        for link in g.links:
            la, lb = g.depth_of(link.derived), g.depth_of(link.source)
            c = self.tints[la].lighter(130)
            if lit is None:
                alpha, width = 0.5, 1.4
            elif lit.lit(link):
                alpha, width = 0.95, 2.6
            else:
                alpha, width = 0.08, 1.0
            rgba = (c.redF(), c.greenF(), c.blueF(), alpha)
            (xa, ya), (xb, yb) = centre[link.derived], centre[link.source]
            if la != lb:  # from the bottom of what is derived to the top of its source
                ya, yb = (ya + h / 2, yb - h / 2) if la > lb else (ya - h / 2, yb + h / 2)
                out.append(PlaneLine(la, xa, ya, lb, xb, yb, rgba, width))
                continue
            for j in range(ARCH_PARTS):
                t0, t1 = j / ARCH_PARTS, (j + 1) / ARCH_PARTS
                z0 = ARCH_LIFT * math.sin(math.pi * t0)
                z1 = ARCH_LIFT * math.sin(math.pi * t1)
                out.append(
                    PlaneLine(
                        la + z0,
                        xa + (xb - xa) * t0,
                        ya + (yb - ya) * t0,
                        la + z1,
                        xa + (xb - xa) * t1,
                        ya + (yb - ya) * t1,
                        rgba,
                        width,
                    )
                )
        return out

    def turned_out(self, ms: int = GLIDE_MS) -> None:
        """The usual look at the stack: turned, every plane in view."""
        p = self.painter
        target = (len(self.views) - 1) / 2
        cam = StackCamera(near=p.face() * 1.2, gap=p.camera.gap, target=target, **TURNED)
        p.look_from(cam, ms)

    # ---- from the painter ------------------------------------------------------------------
    def hit(self, pos: QtCore.QPointF) -> tuple[int, QtCore.QPointF, str] | None:
        """The nearest plane with a node under this place: (depth, point, element)."""
        for depth, x, y in self.painter.hits(pos):
            at = QtCore.QPointF(x, y)
            node = self.views[depth].node_at(at)
            if node is not None:
                return depth, at, node
        return None

    def mouse(self, kind: str, pos: QtCore.QPointF, event) -> bool:
        """An event from the painter. True: it was for a node; else the camera may have it."""
        if kind == "press":
            left = event.button() == QtCore.Qt.MouseButton.LeftButton
            hit = self.hit(pos) if left else None
            self.pressed = QtCore.QPointF(pos)
            if hit is None:
                return False
            depth, at, node = hit
            self.grabbed = self.focus = depth
            self.painter.setFocus()
            self.views[depth].activate()
            self.views[depth].send_mouse("press", at, event)
            self.chosen.emit(node)
            return True
        if self.grabbed is not None:
            depth = self.grabbed
            at = self.painter.under(pos, depth)
            if kind == "release":
                self.grabbed = None
            if at is not None:
                self.views[depth].send_mouse(kind, QtCore.QPointF(*at), event)
            return True
        if kind == "move":
            shape = (
                QtCore.Qt.CursorShape.PointingHandCursor
                if self.hit(pos)
                else QtCore.Qt.CursorShape.OpenHandCursor
            )
            self.painter.setCursor(shape)
        elif self.pressed is not None and (pos - self.pressed).manhattanLength() < 3:
            self.chosen.emit(None)  # a click beside every node
        return False

    def key(self, event) -> None:
        if self.focus is not None:
            self.views[self.focus].send_key(event)

    def close_views(self) -> None:
        for stop in self._stops:
            stop()
        self._stops = []
