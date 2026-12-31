"""The speaking box as it goes along with a guide script (D103): it stands near what it speaks of,
points at it with a line of its own, and glides there from step to step.

Where it stands is graphkit-core's (``speaking_box.stand``), on a map of the window
(``screen_map``) that is measured here each time a step begins. ``GuideDisplay`` has one
``BoxLeader`` and asks it whenever a script leads (``leads``). An agent's callout, and a place on a
page of code or text, still have the loose pointer.
"""

from __future__ import annotations

import math
from dataclasses import replace
from typing import TYPE_CHECKING

from graphkit_core import screen_map as M
from graphkit_core.mwidget import design as D
from graphkit_core.options import Spread
from graphkit_core.space import Rect
from graphkit_core.speaking_box import lines as L
from graphkit_core.speaking_box import referred as R
from graphkit_core.speaking_box import settings as S
from graphkit_core.speaking_box import stand as P
from graphkit_core.speaking_box import travel as T

from qt_graphkit._qt import QtCore, QtWidgets
from qt_graphkit.widgets.mpanels import Panel
from qt_graphkit.widgets.mwidget import MWidgetCardBody
from qt_graphkit.widgets.options_bubble import HOLDS_MS
from qt_graphkit.widgets.overlays import FloatingCard, room_above
from qt_graphkit.widgets.pointing import Light, Tether, ZoneLayer, drawn, plain
from qt_graphkit.widgets.referred import FORMS, TOURS, Referred

if TYPE_CHECKING:
    from qt_graphkit.widgets.guide import GuideDisplay

PANELS = (FloatingCard, MWidgetCardBody, Panel, QtWidgets.QDockWidget)  # what is one thing
LINES = frozenset((S.END.name,))  # seen at once (D108)
LEISURE = 3.2  # times the pointer's glide: what the paces are measured against (``moving``)
JUMPS = 24  # px: a correction this small is not worth a glide
MOST_NODES = 1500  # looked at: of more, each is too small to matter
RUNS = QtCore.QAbstractAnimation.State.Running
LOOKS_MS = 1000  # between two looks at the window while the zones are shown


class BoxLeader(QtCore.QObject):
    def __init__(self, display: GuideDisplay) -> None:
        super().__init__(display)
        self.display, self.box = display, display.speaking_box
        self.tether, self.layer = Tether(display.window), ZoneLayer(display.window)
        self.at: Rect | None = None  # where the box stands, or is going to
        self.start: L.Point | None = None  # where its line begins
        self.things: tuple[Rect, ...] = ()  # what a line should not run over, when last measured
        self.next: tuple | None = None  # what the box holds when it arrives (``prepare``)
        self._from = self._to = QtCore.QPointF()
        self.travels = False
        self._mends = QtCore.QVariantAnimation(self)  # to a better place while a step is on
        self.before: Rect | None = None  # where it stood at the last step
        self._left = False  # it was put away, and goes on from there to what comes next
        self._way = T.GLIDE  # how it goes now
        self._leg = 0  # of what ``show_me`` shows
        self._stood_off = P.OFF  # how far off it was asked to stand
        self._held = False  # the person drags it
        self._put = False  # they did, at this step: there it stays
        self._put_on: list[QtCore.QRect] = []  # what it was put on, though it is in use
        self._places: dict[
            tuple[float, float], tuple
        ] = {}  # at this step: where it stood for each of these
        self._compares = ""  # the spread of which two picks are shown one after the other
        self._then: str | None = None  # the second of them, still to come
        self._holds = QtCore.QTimer(self)
        self._holds.setSingleShot(True)
        self._holds.timeout.connect(self._compared)
        self._tour = QtCore.QVariantAnimation(self)
        self._tour.setStartValue(0.0)
        self._tour.setEndValue(1.0)
        self._tour.valueChanged.connect(self.moved)
        self._tour.finished.connect(self._next_leg)
        self._mends.valueChanged.connect(self.moved)
        self._mends.finished.connect(self._mended)
        self._looks = QtCore.QTimer(self)
        self._looks.setInterval(LOOKS_MS)
        self._looks.timeout.connect(self._look_again)
        box = self.box
        box.grabs, box.drags, box.drops = self.grab, self.drag, self.drop
        box.asks = lambda: self.referred.turn_settings()  # Ctrl + right-click on it (D106)
        self.referred = Referred(self)  # the labels, the veil over the rest, the options (D104)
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

    def wear(self) -> None:
        """The look as the person set it (``settings.LOOK``)."""
        if (look := self._chosen(S.LOOK)) != self.look:
            self.set_look(look)
            for label in self.referred.labels:
                label.line.look = self.tether.look
                label.line.update()

    @property
    def moving(self) -> bool:
        return self.travels or self._leg > 0 or self._mends.state() == RUNS

    def _chosen(self, spread: Spread) -> str:
        """What the person picked, where the host lets them pick."""
        choices = self.display.options
        known = choices is not None and spread.name in choices.spreads
        return choices.now(spread.name) if known else spread.first

    def off(self) -> tuple[float, float]:
        """How far from its target it should stand, to the side and up or down, in inches."""
        return float(self._chosen(S.ACROSS)), float(self._chosen(S.DOWN))

    # ---- the person drags it (D107) ------------------------------------------------------------
    def grab(self) -> bool:
        """The mouse goes down on it; whether it can be dragged now."""
        if not self.leads(self.display._beside) or self.travels or self._leg:
            return False
        self.stop()
        self.at, self._held = plain(self.box.geometry()), True
        return True

    def drag(self, to: QtCore.QPoint) -> None:
        """Its corner there, whole in the window."""
        if not self._held:  # the script went on meanwhile
            return
        room, box = room_above(self.display.window), self.box
        x = max(min(to.x(), room.right() + 1 - box.width()), room.left())
        y = max(min(to.y(), room.bottom() + 1 - box.height()), room.top())
        by = QtCore.QPoint(x, y) - box.pos()
        box.move(x, y)
        self._put, self.at = True, plain(box.geometry())
        self._from = self._to = QtCore.QPointF(box.pos())
        self._point()
        self.referred.shift(by)

    def drop(self) -> None:
        if self._held:
            self._held = False
            self._put_on = self._under()
            self.referred.tidy()

    def _under(self) -> list[QtCore.QRect]:
        """What is in use and lies under it."""
        some = [r for where in self.display.keep_off if (r := where()) is not None]
        return [r for r in some if r.intersects(self.box.geometry())]

    def _stays_put(self) -> bool:
        """The person put it here. It goes only if they then put something else on it."""
        if self._put and all(r in self._put_on for r in self._under()):
            size, room = (self.box.width(), self.box.height()), room_above(self.display.window)
            at = drawn(P.kept_at(self.at, size, self.start))
            at.moveRight(min(at.right(), room.right()))
            at.moveBottom(min(at.bottom(), room.bottom()))
            at.moveTopLeft(QtCore.QPoint(max(at.left(), room.left()), max(at.top(), room.top())))
            self.at = plain(at)
            self._from = self._to = QtCore.QPointF(at.topLeft())
            return True
        self._put = False
        return False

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
        in_use = [where() for where in (*d.in_use, *d.keep_off)]
        in_use = [r for r in in_use if r is not None]
        add(M.KEPT, [r for where in d.kept_free if (r := where()) is not None])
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
        equal = [a.target for a in self.referred.around.also if a.kind == R.INSTEAD]
        toward = M.around_all([plain(r) for r in map(d._rect, equal) if r is not None])
        screen = M.picture(plain(room), parts, focus, scope, inch, toward)
        self.things = L.things(screen)
        return screen

    def line(self, box: QtCore.QRect, target: QtCore.QRect) -> tuple[L.Point, L.Point]:
        """The line from the box, or from a label, to its target (``lines.line``)."""
        return L.line(plain(box), plain(target), self.things)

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
    def leaves(self) -> None:
        """What it spoke of is done, or the person moved the script: the box goes on from here."""
        self.stop()
        self._left = self.box.isVisible()
        self.tether.hide()
        self.referred.done()

    def set_out(self, name: str) -> int:
        """To ``name``, with what it holds there; or small, if it only goes to press something.
        The time that takes, in ms."""
        d, box = self.display, self.box
        self.stop()
        self._held = self._put = False
        self.travels, self._way, self._places = True, self._chosen(S.WAY), {}
        self.tether.hide()
        seen, self._left = box.isVisible() or self._left, False
        was, corner = plain(box.geometry()), self.start
        self.before = was if seen else None
        coming, self.next = self.next, None
        if coming is not None:
            text, choices, question, d._keep, around = coming
            self.referred.refer(around)
            box.travel(False)
            box.say(text, choices, False, None, question)
            d._speak()
        else:
            d._keep = ()
            self.referred.refer(R.ALONE)
            box.travel(True)
        self.referred.follow()
        self._decide(name, reads=False, last=was if seen else None)
        if self._way == T.SMALL and coming is not None and seen:
            box.travel(True)  # it opens where it arrives, from the corner that its line has
            size = box.width(), box.height()
            here, there = P.kept_at(was, size, corner), P.kept_at(self.at, size, self.start)
            box.move(here.x, here.y)
            self._to = QtCore.QPointF(there.x, there.y)
        self._from = QtCore.QPointF(box.pos()) if seen else self._to
        box.show()
        box.raise_()
        self.moved(0.0)
        return self._time()

    def _time(self) -> int:
        d, way = self.display, self._to - self._from
        across = math.hypot(d.window.width(), d.window.height())
        short, pace = LEISURE * d.glide_ms / 1000, T.PACES[self._chosen(S.PACE)]
        if 0 < d.glide_ms < d.USUAL_MS:  # a host in a hurry: a rehearsal
            pace = replace(pace, fastest=pace.fastest * d.USUAL_MS / d.glide_ms)
        inch = M.inch_of(d.window.screen().physicalDotsPerInch())
        far = math.hypot(way.x(), way.y())
        if not far:  # it is there: only its words change
            return round(300 * short)
        return round(1000 * T.seconds(far, across, short, inch, pace, self._way))

    def _decide(self, name: str | None, reads: bool, last: Rect | None) -> bool:
        """Where it goes now; whether that is where it is."""
        size = self.box.width(), self.box.height()
        if self.at is not None and last is not None:
            last = P.kept_at(self.at, size, self.start)
        screen = self.measure(name)
        self._stood_off = self.off()
        there = P.stand(screen, size, last, reads, self._stood_off)
        self.at, self.start, self._tip = there.at, there.start, there.tip
        self._places[self._stood_off] = self.at, self.start
        self._to = QtCore.QPointF(there.at.x, there.at.y)
        self._show_zones(screen)
        return self.at == last

    def moved(self, share) -> None:
        """After so much of the time."""
        now = T.course(self._way, float(share))
        self.box.move((self._from + (self._to - self._from) * now.moved).toPoint())
        self._see(now.seen)
        if now.reach is not None:
            self._reach(now.reach)

    def lead(
        self, line: Tether, light: Light, start, tip, name: str, rect, there: bool = True
    ) -> None:
        """This line to that target, with the end that fits it. ``there``: it has got to it."""
        d = self.display
        around = d._meant(name) == d.ALL_NODES
        end = L.end_for(plain(rect), around, self._chosen(S.END))
        if end == L.BRACKET and not there:
            end = L.ARROW  # it closes around it on arrival
        line.go(start, tip, end, plain(rect), around)
        light.outline(end != L.BRACKET)

    def _see(self, much: float) -> None:
        """How clearly the box is seen."""
        effect = self.box.graphicsEffect()
        if much >= 1:
            if effect is not None:
                self.box.setGraphicsEffect(None)
            return
        if effect is None:
            effect = QtWidgets.QGraphicsOpacityEffect(self.box)
            self.box.setGraphicsEffect(effect)
        effect.setOpacity(max(much, 0.0))

    def _reach(self, much: float) -> None:
        """The line goes ahead of the box."""
        rect = self.display._rect(self.display._at) if self.display._at is not None else None
        if rect is None or self.start is None:
            return
        (x, y), (x2, y2) = self.line(self.box.geometry(), rect)
        to = round(x + (x2 - x) * much), round(y + (y2 - y) * much)
        self.lead(
            self.tether, self.display.light, (x, y), to, self.display._at, rect, there=much >= 1
        )
        if not self.tether.isVisible():
            self.tether.show()
            self.tether.raise_()
            self.box.raise_()

    # ---- the person wants to see how it goes ---------------------------------------------------
    def show_me(self) -> None:
        """Away to where it was at the last step, or to the other side, and back again."""
        d, box = self.display, self.box
        if self.moving or not box.isVisible() or self.at is None or d.glide_ms <= 0:
            return
        starts = QtCore.QPointF(box.pos())
        if self._stood_off != self.off():  # it comes back to another place
            self._put = False
            if (known := self._places.get(self.off())) is not None:
                (self.at, self.start), self._stood_off = known, self.off()
            else:
                self._decide(d._beside, reads=False, last=None)
        self._home = QtCore.QPointF(self.at.x, self.at.y)
        room = plain(room_above(d.window))
        size = box.width(), box.height()
        away = self.before
        if away is None or math.dist((away.x, away.y), (box.x(), box.y())) < room.width / 4:
            left = box.geometry().center().x() > room.x + room.width / 2
            x = room.x + D.SPACE[3] if left else room.x + room.width - size[0] - D.SPACE[3]
            away = Rect(x, box.y(), *size)
        x = min(max(away.x, room.x), room.x + room.width - size[0])
        y = min(max(away.y, room.y), room.y + room.height - size[1])
        self._leg = 1
        self.tether.hide()
        self._out = QtCore.QPointF(x, y)
        way = self._chosen(S.WAY)
        choices = d.options
        asked = choices.open(self.referred.around.options) if choices is not None else ()
        self._small = way == T.SMALL or bool(FORMS & {*asked, self._compares})
        if self._small:
            box.travel(True)
        self._start_leg(T.GLIDE if way == T.AHEAD else way, starts, self._out)
        self.referred.point()

    def _start_leg(self, way: str, a: QtCore.QPointF, b: QtCore.QPointF) -> None:
        self._way, self._from, self._to = way, a, b
        self._tour.setDuration(self._time())
        self._tour.start()

    def _next_leg(self) -> None:
        if self._leg == 1:
            self._leg = 2
            self._start_leg(self._chosen(S.WAY), self._out, self._home)
        elif self._leg == 2:
            self._end_tour()
            if self._then is not None:
                key, self._then = self._then, None
                self.display.options.show(self._compares, key)
                self.show_me()
                return
            if self._compares:
                self._compared()
            else:
                self.referred.next_round()
            self.point()

    def compare(self, name: str) -> None:
        """The pick before, and then this one: as it goes, or each for a moment."""
        choices = self.display.options
        before, now = choices.before(name), choices.all()[name]
        if before is None or self.moving:
            return
        self.stop()
        self._compares = name
        choices.show(name, before)
        if name in TOURS and self.display.glide_ms > 0:
            self._then = now
            self.show_me()
        else:
            self._holds.start(HOLDS_MS)

    def _compared(self) -> None:
        name, self._compares, self._then = self._compares, "", None
        self._holds.stop()
        if name:
            self.display.options.show(name, None)

    def counts(self, name: str) -> None:
        """Something else counts now, of a thing one may choose."""
        self.referred.bubble.mark()
        if name in LINES:  # the lines at once; nothing moves under the hand that picks
            self.point()
        elif name in FORMS:
            self.dress_small()
        elif name == S.LOOK.name:
            self.wear()

    def dress_small(self) -> None:
        """The small form as the person picked it."""
        if self.box.small_shows(self._chosen(S.SHOWS)) and self.box.isVisible() and not self.moving:
            self.display._place_callout()

    def _end_tour(self) -> None:
        if not self._leg:
            return
        self._leg = 0
        self._tour.stop()
        self._to = self._from = self._home
        if self._small:
            self.box.travel(False)
        self._way = T.GLIDE
        self.moved(1.0)

    def stop(self) -> None:
        """What it only shows is over."""
        self._compared()
        self._mends.stop()
        self._end_tour()

    def arrived(self) -> None:
        self.travels = False
        self.moved(1.0)
        self._way = T.GLIDE

    def place(self) -> None:
        """The step goes on, but something changed: the box's size, the target, the window. It stays
        where it is unless it stands on something in scope now."""
        d, box = self.display, self.box
        if self.travels or self._held:
            return
        self.stop()
        if self._stays_put():
            self.moved(1.0)
            self.point()
            return
        last = plain(box.geometry()) if box.isVisible() else None
        self._places = {}
        stays = self._decide(d._beside, reads=True, last=last)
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
        if self._mends.state() == RUNS:
            self._mends.stop()
            self._mended()
        self.referred.bubble.settle()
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
            or rect.intersects(self.box.geometry())  # dragged onto it
        ):
            self.tether.hide()
            d.light.outline(True)
            return
        self.start, tip = self.line(self.box.geometry(), rect)
        self.lead(self.tether, d.light, self.start, tip, d._at, rect)
        if not self.tether.isVisible():  # a card may have come in front since
            self.tether.show()
            self.tether.raise_()
            self.box.raise_()

    def away(self) -> None:
        """The script is over, or what the box said is done with."""
        self.stop()
        self._see(1.0)
        self.tether.hide()
        self.referred.off()
        self.travels, self.next, self.at, self.start = False, None, None, None
        self._left = False
        self.before = None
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


__all__ = ["BoxLeader"]
