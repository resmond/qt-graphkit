"""The speaking box as it goes along with a guide script (D103): it stands near what it speaks of,
points at it with a line of its own, and glides there from step to step.

Where it stands is graphkit-core's (``avatar.stand``), on a map of the window (``screen_map``) that
is measured here each time a step begins. ``GuideDisplay`` has one ``Avatar`` and asks it whenever a
script leads (``leads``). An agent's callout, and a place on a page of code or text, still have the
loose pointer.
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

from graphkit_core import avatar as rules
from graphkit_core import screen_map as M
from graphkit_core.mwidget import design as D
from graphkit_core.space import Rect

from qt_graphkit._qt import QtCore, QtWidgets
from qt_graphkit.widgets.mpanels import Panel
from qt_graphkit.widgets.mwidget import MWidgetCardBody
from qt_graphkit.widgets.overlays import FloatingCard, room_above
from qt_graphkit.widgets.pointing import Tether, ZoneLayer, drawn, plain
from qt_graphkit.widgets.referred import Referred

if TYPE_CHECKING:
    from qt_graphkit.widgets.guide import GuideDisplay

PANELS = (FloatingCard, MWidgetCardBody, Panel, QtWidgets.QDockWidget)  # what is one thing
LEISURE = 3.2  # times the pointer's glide; slow for now, so that one sees how it moves
JUMPS = 24  # px: a correction this small is not worth a glide
MOST_NODES = 1500  # looked at: of more, each is too small to matter
LOOKS_MS = 1000  # between two looks at the window while the zones are shown


class Avatar(QtCore.QObject):
    def __init__(self, display: GuideDisplay) -> None:
        super().__init__(display)
        self.display, self.box = display, display.callout_box
        self.tether, self.layer = Tether(display.window), ZoneLayer(display.window)
        self.at: Rect | None = None  # where the box stands, or is going to
        self.start: rules.Point | None = None  # the corner its line begins at
        self.next: tuple | None = None  # what the box holds when it arrives (``prepare``)
        self._from = self._to = QtCore.QPointF()
        self.travels = False
        self._mends = QtCore.QVariantAnimation(self)  # to a better place while a step is on
        self._mends.setEasingCurve(QtCore.QEasingCurve.Type.InOutCubic)
        self._mends.valueChanged.connect(self.moved)
        self._mends.finished.connect(self._mended)
        self._looks = QtCore.QTimer(self)
        self._looks.setInterval(LOOKS_MS)
        self._looks.timeout.connect(self._look_again)
        self.referred = Referred(self)  # the labels, and the veil over the rest (D104)
        self.set_look(D.PATH_LOOK)

    def leads(self, name: str | None) -> bool:
        """Whether the box goes along to this target (None: it has none)."""
        d = self.display
        return d.guide.scripted and (name is None or d._pages(d._meant(name)) is None)

    def set_look(self, name: str) -> None:
        """One of ``design.PATH_LOOKS``, the same as the card's in the presenter's window."""
        self.look = D.path_look(name)
        self.tether.look = self.box.look = D.PATH_LOOKS[self.look]
        self.box.dress(self.display.guide.scripted)
        self.tether.update()

    @property
    def moving(self) -> bool:
        return self.travels or self._mends.state() == QtCore.QAbstractAnimation.State.Running

    # ---- the map of the window -----------------------------------------------------------------
    def panels(self) -> list[QtWidgets.QWidget]:
        """The window's panels that are seen now."""
        d = self.display
        return [p for kind in PANELS for p in d.window.findChildren(kind) if d._drawn(p)]

    def measure(self, name: str | None) -> M.ScreenMap:
        """What is where now; ``name``: the target that is in focus."""
        d, window, parts = self.display, self.display.window, []

        def add(kind: str, rects) -> None:
            parts.extend(M.Part(plain(r), kind) for r in rects if not r.isEmpty())

        zero = QtCore.QPoint(0, 0)
        cards = [QtCore.QRect(p.mapTo(window, zero), p.size()) for p in self.panels()]
        add(M.PANEL, [*cards, d._talk_rect()])
        entries = [e for e in d._entries.values() if e.kind == "button"]
        add(M.BUTTON, [r for e in entries if (r := d._rect(e.name)) is not None])
        in_use = [r for where in d.in_use if (r := where()) is not None]
        if d.marker_bar.isVisible():
            in_use.append(d.marker_bar.geometry())
        add(M.IN_USE, in_use)
        add(M.WORDS, d._words())
        add(M.NODE, self._nodes())
        rect = d._rect(name) if name is not None else None
        kind = M.NODE if (name or "").startswith("node:") else M.BUTTON
        kind = M.AREA if name == d.ALL_NODES else kind
        focus = M.Part(plain(rect), kind, M.FOCUS, name or "") if rect is not None else None
        scope = [plain(r) for r in map(d._rect, d._keep) if r is not None]
        margin = D.SPACE[1]
        room = room_above(window).adjusted(margin, margin, -margin, -margin)
        inch = M.inch_of(window.screen().physicalDotsPerInch())
        return M.picture(plain(room), parts, focus, scope, inch)

    def _nodes(self) -> list[QtCore.QRect]:
        graph = self.display._graph
        if graph is None:
            return []
        port = graph.sync.node_graph.viewer().viewport()
        if not self.display._drawn(port):
            return []
        to, seen, out = port.mapTo(self.display.window, QtCore.QPoint(0, 0)), port.rect(), []
        for node_id in graph.graph.nodes:
            rect = graph.node_rect(node_id)
            if rect is not None and not (rect := rect.intersected(seen)).isEmpty():
                out.append(rect.translated(to))
                if len(out) == MOST_NODES:
                    break
        return out

    # ---- from step to step ---------------------------------------------------------------------
    def set_out(self, name: str) -> int:
        """To ``name``, with what it holds there; or small, if it only goes to press something.
        The time that takes, in ms."""
        d, box = self.display, self.box
        self._mends.stop()
        self.travels = True
        self.tether.hide()
        coming, self.next = self.next, None
        if coming is not None:
            text, choices, question, d._keep, around = coming
            self.referred.refer(around)
            box.travel(False)
            box.say(text, choices, False, None, question)
            d._speak()
        else:
            d._keep = ()
            self.referred.refer(rules.ALONE)
            box.travel(True)
        self.referred.follow()
        seen = box.isVisible()
        self._decide(name, reads=False)
        self._from = QtCore.QPointF(box.pos()) if seen else self._to
        box.show()
        box.raise_()
        self.moved(0.0)
        return self._time()

    def _time(self) -> int:
        d, way = self.display, self._to - self._from
        across = math.hypot(d.window.width(), d.window.height())
        short = LEISURE * d.glide_ms / 1000
        return round(1000 * rules.glide_seconds(math.hypot(way.x(), way.y()), across, short))

    def _decide(self, name: str | None, reads: bool) -> bool:
        """Where it goes now; whether that is where it is."""
        size = self.box.width(), self.box.height()
        last = plain(self.box.geometry()) if self.box.isVisible() else None
        if self.at is not None and last is not None:
            last = rules.kept_at(self.at, size, self.start)
        screen = self.measure(name)
        there = rules.stand(screen, size, last, reads)
        self.at, self.start, self._tip = there.at, there.start, there.tip
        self._to = QtCore.QPointF(there.at.x, there.at.y)
        self._show_zones(screen)
        return self.at == last

    def moved(self, share) -> None:
        """So much of the way is behind it."""
        self.box.move((self._from + (self._to - self._from) * float(share)).toPoint())

    def arrived(self) -> None:
        self.travels = False
        self.moved(1.0)

    def place(self) -> None:
        """The step goes on, but something changed: the box's size, the target, the window. It stays
        where it is unless it stands on something in scope now."""
        d, box = self.display, self.box
        if self.travels:
            return
        self._mends.stop()
        stays = self._decide(d._beside, reads=True)
        way = self._to - QtCore.QPointF(box.pos())
        far = math.hypot(way.x(), way.y()) > JUMPS
        if box.isVisible() and d.glide_ms > 0 and far and not stays:
            self._from = QtCore.QPointF(box.pos())
            self.tether.hide()
            self._mends.setDuration(self._time())
            self._mends.setStartValue(0.0)
            self._mends.setEndValue(1.0)
            self._mends.start()
            self.referred.point()  # the labels wait until it stands
            return
        self._from = self._to
        self.moved(1.0)
        self.point()

    def settle(self) -> None:
        """At once where it is going (a picture is wanted)."""
        if self._mends.state() == QtCore.QAbstractAnimation.State.Running:
            self._mends.stop()
            self._mended()
        self.referred.veil.settle()

    def _mended(self) -> None:
        self.moved(1.0)
        self.point()

    def point(self) -> None:
        """The lines from where the box is to where the targets are now."""
        self._point()
        self.referred.follow()

    def _point(self) -> None:
        d = self.display
        rect = d._rect(d._at) if d._at is not None else None
        framed = self.start is None
        if (
            rect is None
            or self.moving
            or framed
            or not self.leads(d._at)
            or not self.box.isVisible()
        ):
            self.tether.hide()
            return
        self.start, tip = rules.line(plain(self.box.geometry()), plain(rect))
        self.tether.go(self.start, tip)
        if not self.tether.isVisible():  # a card may have come in front since
            self.tether.show()
            self.tether.raise_()
            self.box.raise_()

    def away(self) -> None:
        """The script is over, or what the box said is done with."""
        self._mends.stop()
        self.tether.hide()
        self.referred.off()
        self.travels, self.next, self.at, self.start = False, None, None, None
        self.box.travel(False)

    # ---- the layer that shows the map ----------------------------------------------------------
    def show_zones(self, on: bool) -> None:
        """The quiet zones, drawn over the window: the person's switch, off to begin with."""
        self.layer.setVisible(on)
        if on:
            self._looks.start()
            self._look_again()
            self.display.raise_parts()
        else:
            self._looks.stop()

    def _look_again(self) -> None:
        if not self.travels:
            self._show_zones(self.measure(self.display._at))

    def _show_zones(self, screen: M.ScreenMap) -> None:
        if self.layer.isVisible():
            size = (self.box.width(), self.box.height()) if self.box.isVisible() else (160, 90)
            self.layer.show_map(screen, screen.quiet(size, self.at))

    def rect(self) -> QtCore.QRect | None:
        return drawn(self.at) if self.at is not None else None


__all__ = ["Avatar"]
