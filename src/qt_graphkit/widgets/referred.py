"""What a guide script's step refers to beside its target (D104): the secondary targets, each with
a label close against the speaking box, the veil over all that is not referred to, and the
options that fold out of the box (D105).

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
from graphkit_core.guide import DRIVING
from graphkit_core.mwidget import design as D
from graphkit_core.space import Rect
from graphkit_core.speaking_box import lines as L
from graphkit_core.speaking_box import referred as R
from graphkit_core.speaking_box import settings as S
from graphkit_core.speaking_box import stand as P

from qt_graphkit._qt import Qt, QtCore, QtGui, QtWidgets
from qt_graphkit.widgets.options_bubble import FOLDS_MS, OptionsBubble
from qt_graphkit.widgets.pointing import RING, Light, Tether, Veil, drawing_colour, drawn, plain

if TYPE_CHECKING:
    from qt_graphkit.widgets.box_leader import BoxLeader

FORMS = frozenset((S.SHOWS.name,))  # of the small form
OFFS = frozenset((S.ACROSS.name, S.DOWN.name))  # how far it stands
TOURS = FORMS | OFFS | {S.PACE.name, S.WAY.name}  # seen only as it goes
TICKED_MS = 300  # the tick is seen before its label goes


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


class Referred(QtCore.QObject):
    def __init__(self, leader: BoxLeader) -> None:
        super().__init__(leader)
        self.leader, self.display = leader, leader.display
        self.veil = Veil(leader.display.window)
        self.around = R.ALONE
        self.labels: list[GotIt] = []
        self.bubble = OptionsBubble(leader.display.window)
        self.bubble.shows.connect(leader.show_me)
        self.bubble.compares.connect(leader.compare)
        self.bubble.settles.connect(self._settle)
        self.bubble.again.connect(self._again)
        leader.box.options.clicked.connect(self._fold)
        self.known: set[str] = set()  # ticked, of those that stand from step to step
        self.got: set[str] = set()  # ticked in this step
        self._last: tuple[R.Around, set[str]] | None = None  # as it was before a pause
        self._beside: Rect | None = None  # where the box was when the labels got their places
        # the box's own settings are folded out, in place of what the step asks (D106)
        self.settings = False
        self._was: object = None  # what the veil was open for

    def refer(self, around: R.Around) -> None:
        """A step begins, or the same one goes on."""
        last, self._last = self._last, None
        if last is not None and last[0] == around:  # a pause was between: what they got they got
            self.got = last[1]
        elif around != self.around:
            self.got = set()
        self.around = around
        self._drop()
        for n, also in enumerate(around.also, 1):
            if also.target not in self.got | self.known:
                self.labels.append(self._label(also, n))
        box, choices = self.leader.box, self.display.options
        box.has_options = bool(around.options) and choices is not None
        box.options.setChecked(box.has_options)
        if box.has_options:
            self._fill()

    def _fill(self) -> None:
        """What is asked now, in its present round; or the box's own settings."""
        choices, font = self.display.options, self.leader.box.font()
        if self.settings:
            names = [s.name for s in S.OF_THE_BOX if s.name in choices.spreads]
            self.bubble.fill(names, choices, bool(TOURS & set(names)), font, rounds=False)
            return
        names = choices.open(self.around.options)
        self.bubble.fill(names, choices, bool(TOURS & set(names)), font)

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
        self._fold()

    def next_round(self) -> None:
        """The person has seen what they picked."""
        choices = self.display.options
        if self.settings:  # a setting is not asked in rounds
            return
        if any([choices.next_round(n) for n in choices.open(self.around.options) if n in TOURS]):
            self._fill()

    def _settle(self, name: str) -> None:
        self.leader.stop()
        self.display.options.settle(name)
        self._fill()
        self._fold()

    def _again(self) -> None:
        self.display.options.again(self.around.options)
        self._fill()
        self._fold()

    def _fold(self) -> None:
        """The person folds the options away, or out again."""
        self._beside = None
        self.point()

    def _label(self, also: R.Also, number: int) -> GotIt:
        def got() -> None:
            if self.display.glide_ms > 0:
                QtCore.QTimer.singleShot(TICKED_MS, label, lambda: self._relax(label))
            else:
                self._relax(label)

        label = GotIt(self.display.window, also, got, number)
        return label

    def _relax(self, label: GotIt) -> None:
        """They have got it: its target goes back to how it is when nobody speaks of it."""
        if label in self.labels:
            self.labels.remove(label)
            standing = label.also.kind == R.STANDING
            (self.known if standing else self.got).add(label.also.target)
            label.away()
            self.follow()

    def _drop(self) -> None:
        for label in self.labels:
            label.away()
        self.labels, self._beside, self.settings = [], None, False
        self.bubble.hide()
        self.leader.box.has_options = False

    def done(self) -> None:
        """Nothing is referred to any more: the veil fades."""
        self._drop()
        if self.around != R.ALONE:
            self._last = self.around, self.got
        self.around, self.got = R.ALONE, set()
        self.dim()

    def off(self) -> None:
        self._drop()
        self.around, self.got, self._was, self._last = R.ALONE, set(), None, None
        self.veil.off()

    @property
    def _leads(self) -> bool:
        guide = self.display.guide
        return guide.scripted and guide.state == DRIVING

    # ---- keeping up ----------------------------------------------------------------------------
    def follow(self) -> None:
        """The labels, lines and lights where the box and the targets are now, and the veil."""
        self.point()
        self.dim()

    def point(self) -> None:
        d, box = self.display, self.display.speaking_box
        stands = self._leads and box.isVisible() and not self.leader.moving
        folded_out = self.settings or (box.has_options and box.options.isChecked())
        placed = self._beside == plain(box.geometry())
        folds = folded_out and not self.bubble.isVisible()
        if stands and (folds or not placed and (self.labels or folded_out)):
            self._place(folded_out)
        if not stands or not folded_out:
            self.bubble.hide()
        for label in self.labels:
            rect = d._rect(label.also.target)
            shown = stands and rect is not None
            new = shown and not label.isVisible()
            if shown:
                start, tip = self.leader.line(label.geometry(), rect)
                self.leader.lead(label.line, label.light, start, tip, label.also.target, rect)
                ring, open_at = d._ring(label.also.target, rect)
                calm = label.also.kind == R.STANDING
                label.light.around(ring, frozenset() if calm and open_at is None else open_at)
            for part in label.parts:
                part.setVisible(shown)
                if new:
                    part.raise_()
        if stands and self.labels:
            box.raise_()

    @property
    def parts(self) -> tuple[QtWidgets.QWidget, ...]:
        """What the person can click."""
        return (*self.labels, self.bubble)

    def _place(self, folded_out: bool) -> None:
        """All of them; those that stay when one goes keep their places. The labels have theirs
        first, each on the side of its target, and the options take what is left (D108)."""
        d, box = self.display, plain(self.display.speaking_box.geometry())
        self._beside = box
        screen = self.leader.measure(d._at)
        places: list[Rect] = []
        lines: list[tuple[L.Point, L.Point]] = []
        if self.labels:
            rects = []
            for label in self.labels:
                label.line.look = self.leader.tether.look
                label.fit(d.speaking_box.font())
                rects.append(d._rect(label.also.target) or d.speaking_box.geometry())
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
            size = self.bubble.inside.width(), self.bubble.inside.height()
            edge = 2 * D.BORDER["thick"]
            size = size[0] + edge, size[1] + edge
            at = P.beside(box, size, screen, self.leader.start, places, lines)
            self.bubble.unfold(drawn(at), drawn(box), FOLDS_MS if d.glide_ms > 0 else 0)
            self.bubble.raise_()

    def shift(self, by: QtCore.QPoint) -> None:
        """The person drags the box: labels, options and lines go with it."""
        for label in self.labels:
            label.move(label.pos() + by)
        if self.bubble.isVisible():
            self.bubble.shift(by)
        self._beside = plain(self.display.speaking_box.geometry())
        self.point()

    def tidy(self) -> None:
        """New places for the labels and the options, if one of them has none of its own now: after
        the box was dragged, or something was put on them."""
        d, room = self.display, self.display.window.rect()
        seen = [p for p in self.parts if p.isVisible()]
        taken = [r for where in d.keep_off if (r := where()) is not None]
        taken += [r for r in map(d._rect, self.names()) if r is not None and not d.is_large(r)]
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
        some = ([d._at] if d._at is not None else []) + list(d._keep) + list(self.around.names)
        return [n for n in dict.fromkeys(some) if n not in self.got]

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
            rect = d._rect(name)
            if rect is None:
                continue
            pages = d._pages(d._meant(name))
            if pages is not None and (frame := pages.frame(d._meant(name))) is not None:
                rect = rect.united(frame)
            out += d._ring(name, rect)[0].adjusted(-RING, -RING, RING, RING)
            if name == d._at:  # with the panel it is in, unless that is large itself
                for panel in self.leader.panels():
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
