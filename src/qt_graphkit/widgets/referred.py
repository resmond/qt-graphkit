"""What a guide script's step refers to beside its target (unit 7 of the live reviews; D104): the
secondary targets, each with a label close against the speaking box, the veil over all that is not
referred to, and the options that fold out of the box (D105; ``widgets.options``).

**The person says what folds out** (after the live reviews, 2026-12-31): the box has a menu
(``menu``, its "⋯"), with each pick that is still open and the quiet zones. What they choose
there folds out (``adjust``) and stays from step to step, until they choose it again or settle it.
A step no longer folds its options out by itself: it only names the picks it is about.

**But the answers a step offers to its question fold out by themselves** (2026-12-31;
``graphkit_core.speaking_box.offers``), above what the person adjusts: an answer behind a menu
would be more work than typing it. They are offered only where the box takes the answer itself.
Beside them is a pencil that the person turns on to add a comment to the answer they click.

**A question may ask the person to select some nodes** (D122; ``graphkit_core.speaking_box
.selecting``): the nodes to select from are among what the step is about, so the veil leaves them
lit, and each one that is selected has its letter in a circle (``widgets.emblems``).

A label says what its target is. It may have a check box: ticked it means "got it". Label, line and
light then go, and the target is dimmed with the rest. It is no gate: what is left goes with the
step, and is there again when the person comes back to it. Where the labels stand is graphkit-core's
(``speaking_box.referred.snuggle``). The veil lifts while the guide is not driving, so that the
person sees all of the window whenever it is theirs.

**Three kinds of label** (D105): one that goes with the main target; several equal ones in its
place, numbered, with lines as strong as the main one's; and one that has nothing to do with the
step, a little apart, in a calm colour with a dotted line. That one stays from step to step until it
is ticked, and its target is dimmed like the rest.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING

from graphkit_core import screen_map as M
from graphkit_core.components import words as W
from graphkit_core.guide import DRIVING
from graphkit_core.mwidget import design as D
from graphkit_core.options.entries import Entry, setting
from graphkit_core.space import Rect
from graphkit_core.speaking_box import lines as L
from graphkit_core.speaking_box import offers as O
from graphkit_core.speaking_box import referred as R
from graphkit_core.speaking_box import selecting as C
from graphkit_core.speaking_box import settings as S
from graphkit_core.speaking_box import stand as P

from qt_graphkit._qt import Qt, QtCore, QtGui, QtWidgets
from qt_graphkit.widgets import arranger
from qt_graphkit.widgets.emblems import EmblemLayer
from qt_graphkit.widgets.options import Options
from qt_graphkit.widgets.pointing import RING, Light, Tether, Veil, drawing_colour, drawn, plain

if TYPE_CHECKING:
    from qt_graphkit.widgets.box_leader import BoxLeader


class GotIt(QtWidgets.QFrame):
    """One secondary target: its label, its line and its light."""

    def __init__(
        self,
        window: QtWidgets.QWidget,
        also: R.Also,
        got: Callable[[], None],
        number: int = 0,
    ) -> None:
        super().__init__(window)
        self.also, self.number = also, number
        calm, equal = also.kind == R.STANDING, also.kind == R.INSTEAD
        self.apart = R.APART if calm else R.GAP
        self.setObjectName("guide-got-it")
        self.setAttribute(Qt.WidgetAttribute.WA_NoMousePropagation)
        self.setAutoFillBackground(True)
        colour = drawing_colour(calm).name()
        edge = f"{D.BORDER['thick' if equal else 'thin']}px {'dotted' if calm else 'solid'}"
        self.setStyleSheet(
            f"#guide-got-it {{ background: palette(window); border-radius: {D.RADII['medium']}px; "
            f"border: {edge} {colour}; }}"
        )
        says = f"{number}  {also.says}" if equal else also.says
        if also.ticks:
            self.tick = QtWidgets.QCheckBox(says.replace("&", "&&"))
            self.tick.setToolTip("Got it: tick, and it is dimmed with the rest")
            self.tick.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            self.tick.toggled.connect(lambda on: got() if on else None)
        else:
            self.tick = QtWidgets.QLabel(says)
            self.tick.setTextFormat(Qt.TextFormat.PlainText)
        row = QtWidgets.QHBoxLayout(self)
        row.setContentsMargins(D.SPACE[1], D.SPACE[0], D.SPACE[1], D.SPACE[0])
        row.addWidget(self.tick)
        share = 1.0 if equal else R.SECOND
        self.line, self.light = Tether(window, share), Light(window, share)
        self.line.calm = self.light.calm = calm
        self.hide()

    def fit(self, font: QtGui.QFont) -> None:
        self.setFont(font)
        self.tick.setFont(font)
        self.layout().invalidate()
        self.layout().activate()
        self.resize(self.sizeHint())

    @property
    def parts(self) -> tuple[QtWidgets.QWidget, ...]:
        return self.light, self.line, self

    def away(self) -> None:
        for part in self.parts:
            part.hide()
            part.deleteLater()


class Chosen(GotIt):
    """The label of a node that is selected for the step's question (D122): its letter, a bracket
    and its name, close against the box with a line to the node, and a cross that takes it back."""

    def __init__(self, window: QtWidgets.QWidget, target: str, says: str, back) -> None:
        super().__init__(window, R.Also(target, says, tick=False), lambda: None)
        self.cross = QtWidgets.QToolButton()
        self.cross.setObjectName("guide-chosen-cross")
        self.cross.setText(C.REMOVE)
        self.cross.setToolTip(C.REMOVE_TIP)
        self.cross.setAccessibleName(C.REMOVE_TIP)
        self.cross.setAutoRaise(True)
        self.cross.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.cross.clicked.connect(lambda _=False: back())
        self.layout().addWidget(self.cross)

    def fit(self, font: QtGui.QFont) -> None:
        self.cross.setFont(font)
        super().fit(font)


class Referred(QtCore.QObject):
    def __init__(self, leader: BoxLeader) -> None:
        super().__init__(leader)
        self.leader, self.display = leader, leader.display
        self.veil = Veil(leader.display.window)
        self.ticks = R.Ticks()  # which labels are ticked: the rule is graphkit-core's
        self.labels: list[GotIt] = []
        # the options that fold out of the box: what a step still asks, or the box's own settings
        self.options = Options(leader.display.window, tours=S.TOURS)
        self.options.tour = leader.show_me  # "Show me": the box goes away and comes back
        self.options.busy = lambda: leader.moving
        self.options.stops = leader.stop
        self.options.glides = lambda: self.display.glide_ms > 0
        self.options.changed.connect(self._fold)
        # the answers the step offers to its question, where the box takes the answer itself
        self.offered: tuple[Entry, ...] = ()
        box = leader.box
        self.options.offers = lambda entry: (entry.says, O.tip(box.refines, box.offers))
        self.options.offers_title = O.TITLE
        self.options.offers_pencil = (O.PENCIL, O.PENCIL_TIP)  # the person adds a comment
        self.options.answered.connect(box.choose)
        self.options.refining.connect(box.refine)
        box.marks = self._mark_answers
        leader.box.options.clicked.connect(lambda _=False: self._folded(W.HAND))
        self._beside: Rect | None = None  # where the box was when the labels got their places
        # the box's own settings are folded out, in place of what the person adjusts (D106)
        self.settings = False
        # the picks the person chose to adjust, in the box's menu: they stay from step to step
        self.adjusting: tuple[str, ...] = ()
        self._menu: QtWidgets.QMenu | None = None
        leader.box.menus = self.open_menu
        # what the step's question asks the person to select, and the letters on what is selected
        self.selecting: C.Selection | None = None
        self._asked: C.Selection | None = None  # the last one that was asked
        self.letters = EmblemLayer(leader.display.window)
        self.letters.where = leader.display.where
        self.selected: Callable[[], None] = lambda: None  # told: another node is, or one less
        self._outlines: dict[str, Light] = {}  # an amber outline on each node that may be selected
        self._was: object = None  # what the veil was open for

    @property
    def around(self) -> R.Around:
        """What the step refers to now."""
        return self.ticks.around

    def refer(self, around: R.Around) -> None:
        """A step begins, or the same one goes on."""
        labelled = self.ticks.refer(around)
        self._drop()
        if around.select is None:
            self.selecting = None  # something else is said meanwhile: what was selected waits
        elif self._asked is not None and self._asked.select == around.select:
            self.selecting = self._asked  # the same question again: what was selected stays
        else:
            self.selecting = self._asked = C.Selection(around.select)
        self._letter()
        for n, also in labelled:
            self.labels.append(self._label(also, n))
        box, choices = self.leader.box, self.display.options
        box.has_menu = choices is not None
        adjusts = bool(self.adjusting) and choices is not None
        self.offered = O.offered(around.answers, box.takes_notes, box.elsewhere())
        box.has_options = adjusts or bool(self.offered)
        box.options.setChecked(box.has_options)
        if box.has_options:
            self._fill()
        # what they adjust stays, and offered answers fold out by themselves; else none
        self._ask(W.HAND if adjusts else W.SCRIPT)

    # ---- what the person adjusts: the box's menu -------------------------------------------------
    def adjust(self, *names: str) -> None:
        """The person chose what to adjust (in the box's menu): these picks fold out of the box,
        and stay from step to step. The same again, or none: they fold away. One that was settled
        is asked again."""
        box, choices = self.leader.box, self.display.options
        if choices is None:
            return
        names = tuple(n for n in names if n in choices.spreads and choices.spreads[n].asked)
        self.adjusting = () if names == self.adjusting else names
        choices.again(n for n in self.adjusting if n in choices.settled)
        self.settings = False
        box.has_options = bool(self.adjusting) or bool(self.offered)
        box.options.setChecked(box.has_options)
        if box.has_options:
            self._fill()
        self.leader.box.fit()
        self._folded(W.HAND)

    # ---- what the question asks to select --------------------------------------------------------
    def select(self, target: str) -> bool:
        """A click on one of the nodes that may be selected: it is selected, with the next
        letter, or taken back. False: nothing changed."""
        if self.selecting is None or not self.selecting.toggle(target):
            return False
        self._letter()
        self.selected()
        return True

    def _outline(self) -> None:
        """An amber outline on each node that may be selected: they are what the question is
        about, and that the rest is dimmed did not say so strongly enough."""
        of = self.selecting.select.of if self.selecting is not None else ()
        for name in [n for n in self._outlines if n not in of]:
            light = self._outlines.pop(name)
            light.hide()
            light.deleteLater()
        for name in of:
            if name not in self._outlines:
                self._outlines[name] = Light(self.display.window, R.SECOND)

    def _letter(self) -> None:
        """The letters on what is selected, and a label for each at the box."""
        letters = self.selecting.letters() if self.selecting is not None else {}
        self._outline()
        self.letters.show(letters)
        for label in [x for x in self.labels if isinstance(x, Chosen)]:
            self.labels.remove(label)
            label.away()
        for target, at in letters.items():
            found = self.display.guide.display.target(target)
            name = found.title if found is not None else target.partition(":")[2]
            says = C.label(at, name)
            self.labels.append(
                Chosen(self.display.window, target, says, lambda t=target: self.select(t))
            )
        self._beside = None  # all that stands at the box gets its place anew
        self.point()

    def menu(self) -> QtWidgets.QMenu:
        """What the box's "⋯" offers: each pick that is still open (ticked: it is folded out;
        marked where the step is about it), and the quiet zones."""
        menu, choices = QtWidgets.QMenu(self.leader.box), self.display.options
        for spread in S.OPEN:
            if choices is None or spread.name not in choices.spreads:
                continue
            here = f"  ·  {S.ASKED_HERE}" if spread.name in self.around.options else ""
            action = menu.addAction(spread.title + here)
            action.setCheckable(True)
            action.setChecked(spread.name in self.adjusting)
            action.triggered.connect(lambda _=False, n=spread.name: self.adjust(n))
        menu.addSeparator()
        zones = menu.addAction(S.ZONES)
        zones.setCheckable(True)
        zones.setChecked(self.leader.layer.isVisible())
        zones.triggered.connect(lambda on: self.leader.show_zones(bool(on)))
        return menu

    def open_menu(self, at: QtWidgets.QWidget) -> None:
        """Below the button that was pressed."""
        if self._menu is not None:
            self._menu.deleteLater()
        self._menu = self.menu()
        self._menu.popup(at.mapToGlobal(QtCore.QPoint(0, at.height())))

    def _mark_answers(self) -> None:
        """Which offered answer counts, and whether the pencil is on: as the box says."""
        box = self.leader.box
        self.options.choose(box.chosen)
        self.options.set_refines(box.refines)

    def _fill(self) -> None:
        """The answers the step offers, and under them what the person adjusts, as entries of the
        kind setting; or the box's own settings."""
        choices, font = self.display.options, self.leader.box.font()
        self.options.chosen, self.options.refines = self.leader.box.chosen, self.leader.box.refines
        if self.settings:
            names = [s.name for s in S.OF_THE_BOX if s.name in choices.spreads]
            entries = [*self.offered, *(setting(n) for n in names)]
            self.options.fill(entries, choices, font, rounds=False)
            return
        self.options.fill([*self.offered, *(setting(n) for n in self.adjusting)], choices, font)

    def _wanted(self) -> bool:
        """Whether the options are folded out: the box's settings, or what the step asks while
        the box's button for them is down."""
        box = self.leader.box
        return self.settings or (box.has_options and box.options.isChecked())

    def _ask(self, by: str) -> None:
        """The options are asked for, or folded away, through their door."""
        to = W.OPEN if self._wanted() else W.HIDDEN
        self.options.op({"op": W.SHOW, "to": to, "by": by})

    def _folded(self, by: str) -> None:
        """The person folds the options away, or out again."""
        self._ask(by)
        self._fold()

    def turn_settings(self) -> None:
        """The person's own settings of the box fold out of it, or away again (Ctrl +
        right-click on the box, as on all that floats; D106): how it moves, where its line ends,
        what its small form shows, and the look. No step of a script offers these."""
        box = self.leader.box
        if self.display.options is None or not (self._leads and box.isVisible()):
            return
        self.settings = not self.settings
        if self.settings or box.has_options:
            self._fill()
        self._folded(W.HAND)

    def _fold(self) -> None:
        """What is at the box gets its place anew: the options came, went, or hold other things.
        When all that the person adjusted is settled, it folds away."""
        box, choices = self.leader.box, self.display.options
        if self.adjusting and not self.settings and choices is not None:
            if not choices.open(self.adjusting):
                self.adjusting = ()
                box.has_options = bool(self.offered)  # the offered answers stay
                box.options.setChecked(box.has_options)
                if box.has_options:
                    self._fill()
                box.fit()
                self._ask(W.HAND)
        self._beside = None
        self.point()

    def _label(self, also: R.Also, number: int) -> GotIt:
        def got() -> None:
            if self.display.glide_ms > 0:  # the tick is seen before its label goes
                ms = D.LENGTHS_MS["tick is seen"]
                arranger.later(label, "ticked", ms, lambda: self._relax(label))
            else:
                self._relax(label)

        label = GotIt(self.display.window, also, got, number)
        return label

    def _relax(self, label: GotIt) -> None:
        """They have got it: its target goes back to how it is when nobody speaks of it."""
        if label in self.labels:
            self.labels.remove(label)
            self.ticks.tick(label.also)
            label.away()
            self.follow()

    def _drop(self) -> None:
        for label in self.labels:
            label.away()
        self.labels, self._beside, self.settings = [], None, False
        self.options.release()  # the work moves on: what was asked for at the box lets go
        self.leader.box.has_options = False
        self.offered = ()

    def done(self) -> None:
        """Nothing is referred to any more: the veil fades."""
        self._drop()
        self.ticks.done()
        self.dim()

    def off(self) -> None:
        self._drop()
        self.selecting = self._asked = None
        self.letters.clear()
        self.adjusting = ()
        self.leader.box.has_menu = False
        self.ticks.off()
        self._was = None
        self.veil.off()

    def forget(self) -> None:
        """The script is over: nothing is ticked any more, also of what stood from step to step."""
        self.ticks.forget()

    @property
    def _leads(self) -> bool:
        guide = self.display.guide
        return guide.scripted and guide.state == DRIVING

    # ---- keeping up ----------------------------------------------------------------------------
    def follow(self) -> None:
        """The labels, lines and lights where the box and the targets are now, the letters on
        what is selected, and the veil."""
        self.point()
        self.dim()
        self.letters.place()  # and above the veil

    def point(self) -> None:
        d, box = self.display, self.display.speaking_box
        stands = self._leads and box.isVisible() and not self.leader.moving
        folded_out = self._wanted()
        placed = self._beside == plain(box.geometry())
        folds = folded_out and not self.options.isVisible()
        if stands and (folds or not placed and (self.labels or folded_out)):
            self._place(folded_out)
        if not stands or not folded_out:
            self.options.away()
        for label in self.labels:
            rect = d.where(label.also.target)
            shown = stands and rect is not None
            new = shown and not label.isVisible()
            if shown:
                start, tip = self.leader.line(label.geometry(), rect)
                self.leader.lead(label.line, label.light, start, tip, label.also.target, rect)
                ring, open_at = d.ring_of(label.also.target, rect)
                calm = label.also.kind == R.STANDING
                label.light.around(ring, frozenset() if calm and open_at is None else open_at)
            for part in label.parts:
                part.setVisible(shown)
                if new:
                    part.raise_()
        if stands and self.labels:
            box.raise_()
        for name, light in self._outlines.items():
            rect = d.where(name) if self._leads else None
            if rect is not None:
                light.around(d.ring_of(name, rect)[0])
            if light.isVisible() != (rect is not None):
                light.setVisible(rect is not None)
                light.raise_()
        self.letters.place()  # the letters above the lines that end at their nodes

    @property
    def parts(self) -> tuple[QtWidgets.QWidget, ...]:
        """What the person can click."""
        return (*self.labels, self.options)

    def _place(self, folded_out: bool) -> None:
        """All of them; those that stay when one goes keep their places. The labels have theirs
        first, each on the side of its target, and the options take what is left (D108)."""
        d, box = self.display, plain(self.display.speaking_box.geometry())
        self._beside = box
        screen = self.leader.measure(d.spoken_of)
        places: list[Rect] = []
        lines: list[tuple[L.Point, L.Point]] = []
        if self.labels:
            rects = []
            for label in self.labels:
                label.line.look = self.leader.tether.look
                label.fit(d.speaking_box.font())
                rects.append(d.where(label.also.target) or d.speaking_box.geometry())
            sizes = [
                ((x.width(), x.height()), plain(r)) for x, r in zip(self.labels, rects, strict=True)
            ]
            gaps = [x.apart for x in self.labels]
            off, start = self.leader.off(), self.leader.start
            places = R.snuggle(box, sizes, screen, start, gaps, (), off)
            for label, at in zip(self.labels, places, strict=True):
                label.move(at.x, at.y)
            lines = [self.leader.line(drawn(at), r) for at, r in zip(places, rects, strict=True)]
        if folded_out:
            self.options.say_offers()  # the box has its choices by now
            size = self.options.inside.width(), self.options.inside.height()
            edge = 2 * D.BORDER["thick"]
            size = size[0] + edge, size[1] + edge
            at = P.beside(box, size, screen, self.leader.start, places, lines)
            self.options.unfold(drawn(at), drawn(box), d.glide_ms > 0)
            self.options.raise_()

    def shift(self, by: QtCore.QPoint) -> None:
        """The person drags the box: labels, options and lines go with it."""
        for label in self.labels:
            label.move(label.pos() + by)
        if self.options.isVisible():
            self.options.shift(by)
        self._beside = plain(self.display.speaking_box.geometry())
        self.point()

    def tidy(self) -> None:
        """New places for the labels and the options, if one of them has none of its own now: after
        the box was dragged, or something was put on them."""
        d, room = self.display, self.display.window.rect()
        seen = [p for p in self.parts if p.isVisible()]
        taken = [r for where in d.keep_off if (r := where()) is not None]
        taken += [r for r in map(d.where, self.names()) if r is not None and not d.is_large(r)]
        if any(
            not room.contains(p.geometry()) or any(p.geometry().intersects(r) for r in taken)
            for p in seen
        ):
            self._beside = None
            self.point()

    # ---- the veil ------------------------------------------------------------------------------
    def names(self) -> list[str]:
        """What is referred to now."""
        d = self.display
        at = [d.spoken_of] if d.spoken_of is not None else []
        some = at + list(d.scope) + list(self.around.names)
        return self.ticks.meant(some)

    def dim(self) -> None:
        d, dim = self.display, self.around.dim
        names = self.names()
        openings = self._openings(names) if self._leads else None
        level = (R.DIM if dim is None else dim) if openings is not None else 0.0
        what = tuple(names), level
        came = self.veil.cover(level, openings or QtGui.QRegion(), what != self._was)
        self._was = what
        if came:
            self.veil.raise_()
            d.raise_parts()

    def _openings(self, names: list[str]) -> QtGui.QRegion | None:
        """Where the window is seen as it is (None: everywhere, for nothing in it is meant)."""
        d, out = self.display, QtGui.QRegion()
        room = M.area(plain(d.window.rect()))
        for name in names:
            rect = d.where(name)
            if rect is None:
                continue
            if (frame := d.frame_of(name)) is not None:  # a place on a page: with its panel
                rect = rect.united(frame)
            out += d.ring_of(name, rect)[0].adjusted(-RING, -RING, RING, RING)
            if name == d.spoken_of:  # with the panel it is in, unless that is large itself
                for panel in d.panels():
                    at = QtCore.QRect(panel.mapTo(d.window, QtCore.QPoint(0, 0)), panel.size())
                    if at.contains(rect) and M.area(plain(at)) < M.LARGE * room:
                        out += at
        if out.isEmpty():
            return None
        if d.cue_layer is not None and d.cue_layer.isVisible():  # it has a veil of its own there
            port = d.cue_layer.parentWidget()
            out += QtCore.QRect(port.mapTo(d.window, QtCore.QPoint(0, 0)), port.size())
        for where in (*d.in_use, *d.keep_off):
            if (rect := where()) is not None:
                out += rect
        return out


__all__ = ["GotIt", "Referred"]
