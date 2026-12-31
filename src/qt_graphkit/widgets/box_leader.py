"""The speaking box as it goes along with a guide script (unit 6 of the live reviews; D103): it
stands near what it speaks of, points at it with a line of its own, and glides there from step to
step.

Where it stands is graphkit-core's (``speaking_box.stand``), on a map of the window
(``screen_map``) that the display measures each time a step begins. ``GuideDisplay`` has one
``BoxLeader`` and asks it whenever a script leads (``leads``). An agent's own guiding, and a place
on a page of code or text, still have the loose pointer.

**It knows the display only by what that offers in public** (``widgets.scene.Scene``): where a
named target is, the room, the graph, what must be kept clear, the text size, whether things
glide. **It has no timer and no animation:** its travel, the mending while a step is on, the tour
of "Show me" and the looks while the zones are shown are the arranger's (``widgets.arranger``).
Where a dragged box stays, and what "Show me" and "Compare" show, it asks graphkit-core.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import replace
from typing import TYPE_CHECKING

from graphkit_core import screen_map as M
from graphkit_core.mwidget import design as D
from graphkit_core.options import Spread
from graphkit_core.options.showing import Showing
from graphkit_core.space import Rect
from graphkit_core.speaking_box import lines as L
from graphkit_core.speaking_box import referred as R
from graphkit_core.speaking_box import settings as S
from graphkit_core.speaking_box import stand as P
from graphkit_core.speaking_box import travel as T

from qt_graphkit._qt import QtCore, QtWidgets
from qt_graphkit.widgets import arranger
from qt_graphkit.widgets.overlays import room_above
from qt_graphkit.widgets.pointing import Light, Tether, ZoneLayer, drawn, plain
from qt_graphkit.widgets.referred import Referred

if TYPE_CHECKING:
    from qt_graphkit.widgets.scene import Scene

TRAVEL, MEND, TOUR, ZONES = "travel", "mend", "tour", "zones"  # what the arranger runs for it


class BoxLeader(QtCore.QObject):
    def __init__(self, display: Scene) -> None:
        super().__init__(display)
        self.display, self.box = display, display.speaking_box
        self.tether, self.layer = Tether(display.window), ZoneLayer(display.window)
        self.at: Rect | None = None  # where the box stands, or is going to
        self.start: L.Point | None = None  # where its line begins
        self.next: tuple | None = None  # what the box holds when it arrives (``prepare``)
        self._from = self._to = QtCore.QPointF()
        self.travels = False
        self.before: Rect | None = None  # where it stood at the last step
        self._left = False  # it was put away, and goes on from there to what comes next
        self._way = T.GLIDE  # how it goes now
        self._lined = True  # its line comes out where this leg ends (not where it only goes away)
        self._stays: QtCore.QPoint | None = None  # where it stays while the person types in it
        # told whether the quiet zones are shown: more than one switch may turn them on and off
        self.zone_watchers: list[Callable[[bool], None]] = []
        self._stood_off = P.OFF  # how far off it was asked to stand
        self._held = False  # the person drags it
        self.put = P.Put()  # where they put it: there it stays until the next step
        self._places: dict[
            tuple[float, float], tuple
        ] = {}  # at this step: where it stood for each of these
        # between two looks at the window while the zones are shown: the arranger's, as its
        # travel, the mending while a step is on and the tour are
        self._looks = arranger.every(self, ZONES, D.LOOKS_MS["zones"], self._look_again)
        box = self.box
        box.grabs, box.drags, box.drops = self.grab, self.drag, self.drop
        box.asks = lambda: self.referred.turn_settings()  # Ctrl + right-click on it (D106)
        self.referred = Referred(self)  # the labels, the veil over the rest, the options (D104)
        self.set_look(D.PATH_LOOK)

    def leads(self, name: str | None) -> bool:
        """Whether the box goes along to this target (None: it has none)."""
        d = self.display
        return d.guide.scripted and (name is None or not d.is_place(name))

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
    def showing(self) -> Showing:
        """ "Show me" and "Compare": what is shown, and in which order (graphkit-core's; the
        options of the box keep it)."""
        return self.referred.options.showing

    @property
    def moving(self) -> bool:
        return self.travels or self.showing.touring or arranger.running(self, MEND)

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
        if not self.leads(self.display.stands_beside) or self.travels or self.showing.touring:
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
        self.at = plain(box.geometry())
        self.put.by_hand(self.at)
        self._from = self._to = QtCore.QPointF(box.pos())
        self._point()
        self.referred.shift(by)

    def drop(self) -> None:
        if self._held:
            self._held = False
            self.put.let_go(self._under())
            self.referred.tidy()

    def stay(self, on: bool) -> None:
        """The person types an answer in the box (True), or is done with it (False). Meanwhile
        it stays where it is, whatever its size becomes and whatever it then lies on, whole in
        the window; afterwards it is where it was."""
        if on:
            if not (self.travels or self.showing.touring) and self.box.isVisible():
                self.stop()
                self._stays = self.box.pos()
        elif self._stays is not None:
            self.box.move(self._stays)
            self._stays = None

    def _stay(self) -> None:
        """Where it stays while they type, as near to that as the window lets it."""
        room, box = room_above(self.display.window), self.box
        x = max(min(self._stays.x(), room.right() + 1 - box.width()), room.left())
        y = max(min(self._stays.y(), room.bottom() + 1 - box.height()), room.top())
        box.move(x, y)
        self.at = plain(box.geometry())
        self._from = self._to = QtCore.QPointF(box.pos())
        self.point()

    def _under(self) -> list[Rect]:
        """What is in use and lies under it."""
        some = [r for where in self.display.keep_off if (r := where()) is not None]
        return [plain(r) for r in some if r.intersects(self.box.geometry())]

    def _stays_put(self) -> bool:
        """The person put it here. It goes only if they then put something else on it."""
        if self.put.stays(self._under()):
            size, room = (self.box.width(), self.box.height()), room_above(self.display.window)
            at = drawn(P.kept_at(self.at, size, self.start))
            at.moveRight(min(at.right(), room.right()))
            at.moveBottom(min(at.bottom(), room.bottom()))
            at.moveTopLeft(QtCore.QPoint(max(at.left(), room.left()), max(at.top(), room.top())))
            self.at = plain(at)
            self._from = self._to = QtCore.QPointF(at.topLeft())
            return True
        return False

    # ---- the map of the window -----------------------------------------------------------------
    def measure(self, name: str | None) -> M.ScreenMap:
        """What is where now (the display measures it); ``name``: the target that is in focus."""
        return self.display.measure(name)

    def line(self, box: QtCore.QRect, target: QtCore.QRect) -> tuple[L.Point, L.Point]:
        """The line from the box, or from a label, to its target (``lines.line``)."""
        return L.line(plain(box), plain(target), self.display.things)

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
        self._held = False
        self.put.release()  # the work moves on: it stands by the rules again
        self.travels, self._way, self._places = True, self._chosen(S.WAY), {}
        self._lined, self._stays = True, None
        self.tether.hide()
        seen, self._left = box.isVisible() or self._left, False
        was, corner = plain(box.geometry()), self.start
        self.before = was if seen else None
        coming, self.next = self.next, None
        if coming is not None:
            text, choices, question, d.scope, around = coming
            self.referred.refer(around)
            box.travel(False)
            box.say(text, choices, False, None, question)
            d.speak()
        else:
            d.scope = ()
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

    def travel(self, name: str, arrived: Callable[[], object]) -> None:
        """It sets out to ``name`` and goes there in its own time and way; then ``arrived()``.
        At once where nothing glides, or where the window is not seen."""
        d = self.display
        ms = self.set_out(name)
        if d.glide_ms <= 0 or not d.window.isVisible():
            ms = 0
        arranger.run(self, TRAVEL, ms, self.moved, arrived, within=d.window)

    def halt(self) -> None:
        """It goes no further: something else was asked of the display."""
        arranger.cancel(self, TRAVEL)

    def _time(self) -> int:
        d, way = self.display, self._to - self._from
        across = math.hypot(d.window.width(), d.window.height())
        short, pace = T.LEISURE * d.glide_ms / 1000, T.PACES[self._chosen(S.PACE)]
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
        if now.reach is not None and self._lined:
            self._reach(now.reach)

    def lead(
        self, line: Tether, light: Light, start, tip, name: str, rect, there: bool = True
    ) -> None:
        """This line to that target, with the end that fits it. ``there``: it has got to it."""
        d = self.display
        around = d.meant(name) == d.ALL_NODES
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
        """The box stands, and its line comes out to the target, as it will stay
        (``travel.COMES_OUT``)."""
        d = self.display
        rect = d.where(d.spoken_of) if d.spoken_of is not None else None
        if rect is None or self.start is None:
            return
        (x, y), (x2, y2) = self.line(self.box.geometry(), rect)
        to = round(x + (x2 - x) * much), round(y + (y2 - y) * much)
        self.lead(self.tether, d.light, (x, y), to, d.spoken_of, rect, there=much >= 1)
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
            self.put.release()
            if (known := self._places.get(self.off())) is not None:
                (self.at, self.start), self._stood_off = known, self.off()
            else:
                self._decide(d.stands_beside, reads=False, last=None)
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
        self.showing.begin()
        self.tether.hide()
        self._out = QtCore.QPointF(x, y)
        way = self._chosen(S.WAY)
        choices = d.options
        asked = choices.open(self.referred.around.options) if choices is not None else ()
        self._small = way == T.SMALL or bool(S.FORMS & {*asked, self.showing.comparing})
        if self._small:
            box.travel(True)
        self._lined = False  # it only goes away: no line comes out there
        self._start_leg(T.GLIDE if way == T.AHEAD else way, starts, self._out)
        self.referred.point()

    def _start_leg(self, way: str, a: QtCore.QPointF, b: QtCore.QPointF) -> None:
        self._way, self._from, self._to = way, a, b
        window = self.display.window
        arranger.run(self, TOUR, self._time(), self.moved, self._next_leg, within=window)

    def _next_leg(self) -> None:
        if self.showing.turn():
            self._lined = True
            self._start_leg(self._chosen(S.WAY), self._out, self._home)
            return
        if not self.showing.touring:
            return
        self._end_tour()
        if self.referred.options.toured():  # the second of two picks, there and back as well
            self.show_me()
            return
        self.point()

    def counts(self, name: str) -> None:
        """Something else counts now, of a thing one may choose."""
        self.referred.options.mark()
        if name in S.LINES:  # the lines at once; nothing moves under the hand that picks
            self.point()
        elif name in S.FORMS:
            self.dress_small()
        elif name == S.LOOK.name:
            self.wear()

    def dress_small(self) -> None:
        """The small form as the person picked it."""
        if self.box.small_shows(self._chosen(S.SHOWS)) and self.box.isVisible() and not self.moving:
            self.display.place_box()

    def _end_tour(self) -> None:
        if not self.showing.home():
            return
        arranger.cancel(self, TOUR)
        self._lined = True
        self._to = self._from = self._home
        if self._small:
            self.box.travel(False)
        self._way = T.GLIDE
        self.moved(1.0)

    def stop(self) -> None:
        """What it only shows is over."""
        self.referred.options.end()
        arranger.cancel(self, MEND)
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
        if self._stays is not None:
            self._stay()
            return
        self.stop()
        if self._stays_put():
            self.moved(1.0)
            self.point()
            return
        last = plain(box.geometry()) if box.isVisible() else None
        self._places = {}
        stays = self._decide(d.stands_beside, reads=True, last=last)
        way = self._to - QtCore.QPointF(box.pos())
        far = math.hypot(way.x(), way.y()) > T.JUMPS
        if box.isVisible() and d.glide_ms > 0 and far and not stays:
            self._from = QtCore.QPointF(box.pos())
            self.tether.hide()
            arranger.run(self, MEND, self._time(), self.moved, self._mended, within=d.window)
            self.referred.point()  # the labels wait until it stands
            return
        self._from = self._to
        self.moved(1.0)
        self.point()

    def settle(self) -> None:
        """At once where it is going (a picture is wanted)."""
        if arranger.running(self, MEND):
            arranger.cancel(self, MEND)
            self._mended()
        self.referred.options.settle_down()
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
        rect = d.where(d.spoken_of) if d.spoken_of is not None else None
        framed = self.start is None
        if (
            rect is None
            or self.moving
            or framed
            or not self.leads(d.spoken_of)
            or not self.box.isVisible()
            or rect.intersects(self.box.geometry())  # dragged onto it
        ):
            self.tether.hide()
            d.light.outline(True)
            return
        self.start, tip = self.line(self.box.geometry(), rect)
        self.lead(self.tether, d.light, self.start, tip, d.spoken_of, rect)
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
        self._left, self._stays = False, None
        self.before = None
        self.box.travel(False)

    # ---- the layer that shows the map ----------------------------------------------------------
    def show_zones(self, on: bool) -> None:
        """The quiet zones, drawn over the window: the person's switch, off to begin with. Every
        switch for them is told (``zone_watchers``), so that all of them say the same."""
        changed = on != self.layer.isVisible()
        self.layer.setVisible(on)
        if changed:
            for told in list(self.zone_watchers):
                told(on)
        if on:
            self._looks.start()
            self._look_again()
            self.display.raise_parts()
        else:
            self._looks.stop()

    def _look_again(self) -> None:
        if not self.travels:
            self._show_zones(self.measure(self.display.spoken_of))

    def _show_zones(self, screen: M.ScreenMap) -> None:
        if self.layer.isVisible():
            size = (self.box.width(), self.box.height()) if self.box.isVisible() else (160, 90)
            self.layer.show_map(screen, screen.quiet(size, self.at))

    def rect(self) -> QtCore.QRect | None:
        return drawn(self.at) if self.at is not None else None


__all__ = ["BoxLeader"]
