"""The options (unit 8 of the live reviews; D105 to D108): what a person can choose about the thing
they fold out of. One widget for both owners: the speaking box (what a step still asks, in rounds,
and the box's own settings) and the scriptpath in the main window (its settings).

**It is a described component** of the kind "fold-out" (``graphkit_core.mwidget.kinds``; D88 to
D90): it belongs to another component, stands beside it and goes along with it.

- **It draws entries** (``graphkit_core.options.entries``), each by the drawer of its kind
  (``DRAWS``). Settings and offered answers are built; "more about this" and a jump each get a
  drawer of their own, and nothing else here changes for them.
- **Offered answers stand first, in one row,** all at once and not in rounds. A click on one
  says so (``answered``); what that means is its owner's, who also says what stands on each
  (``offers``) and which one is chosen (``choose``). Beside them stands a pencil, where its
  owner has one (``offers_pencil``): the person turns it on to add a comment to the answer they
  click (``refining``; its owner says whether it is on: ``set_refines``).
- **"Show me", "Compare" and "Settled" ask graphkit-core:** ``options.showing.Showing`` says what
  is shown, in which order and for how long, ``options.rounds.Choices`` what is asked in this
  round. A pick counts at once, and moves nothing under the hand.
- **One door** (``op``): it is shown or folded away, by the hand, a script or an agent. What was
  asked for lets go when the work moves on (``release``): its owner says when.
- **It tells on the one channel** (``widgets.channel``): asked, opened, closed.
- **It has no timer and no animation of its own:** unfolding and the moment a comparison stands
  are the arranger's.

Where it stands is graphkit-core's (``options.fold``); its owner asks that and says it here
(``unfold``). How a pick is shown as it goes is the owner's too (``tour``: the box goes away and
comes back).
"""

from __future__ import annotations

import math
from collections.abc import Callable, Collection, Mapping, Sequence
from typing import Any

from graphkit_core.components import words as W
from graphkit_core.components.describe import Description
from graphkit_core.components.door import Ask, Door
from graphkit_core.components.events import Event
from graphkit_core.mwidget import LayoutError, Refused, asks
from graphkit_core.mwidget import design as D
from graphkit_core.mwidget.kinds import described
from graphkit_core.options import Choices
from graphkit_core.options.entries import ANSWER, SETTING, Entry, answers, in_order, settings
from graphkit_core.options.showing import HOLD, HOLDS, ROUND, TOUR, Showing

from qt_graphkit._qt import Qt, QtCore, QtGui, QtWidgets, Signal
from qt_graphkit.widgets import arranger
from qt_graphkit.widgets.channel import mark, tell
from qt_graphkit.widgets.look import scheme_at
from qt_graphkit.widgets.refused import say_refused

NAME = "options"  # as a component, unless its owner names it
SELF = "self"  # itself, in its own door
SHOW = "Show me"
SETTLED, COMPARE = "Settled", "Compare the last two"
UNFOLD, HELD = "unfold", "held"  # what the arranger runs for it


class Options(QtWidgets.QFrame):
    """``name``: as a component. ``describes``: what it declares about itself (none: as the kind
    "fold-out" does). ``tours``: the names of the spreads that are seen only as something goes.

    Its owner sets, where it has them: ``tour`` (shows the pick as it goes, there and back),
    ``busy`` (whether that is going on now), ``stops`` (ends what the owner only shows) and
    ``glides`` (whether things move). It says ``changed`` when what it holds is another now (one
    was settled, or all are asked again), so that its owner gives it its place anew, and
    ``resets`` when the person wants what it belongs to as it began."""

    changed = Signal()
    resets = Signal()
    answered = Signal(object)  # the ``Entry`` of an offered answer that was clicked
    refining = Signal(bool)  # the person turned the pencil beside the answers on, or off

    def __init__(
        self,
        window: QtWidgets.QWidget,
        name: str = NAME,
        describes: Description | None = None,
        tours: Collection[str] = (),
    ) -> None:
        super().__init__(window)
        self.name, self.describes = name, describes or described("fold-out")
        self.setObjectName("guide-options")
        mark(self, name)
        self.setAttribute(Qt.WidgetAttribute.WA_NoMousePropagation)
        self.setAutoFillBackground(True)
        self.inside = QtWidgets.QWidget(self)  # as large as it will be, while it unfolds
        self.rows = QtWidgets.QVBoxLayout(self.inside)
        self.rows.setContentsMargins(D.SPACE[2], D.SPACE[1], D.SPACE[2], D.SPACE[1])
        self.rows.setSpacing(D.SPACE[0])
        self.buttons: dict[str, dict[str, QtWidgets.QRadioButton]] = {}
        self.settled: dict[str, QtWidgets.QPushButton] = {}
        self.compare: dict[str, QtWidgets.QPushButton] = {}
        self.show_me = self.once_more = self.reset = None
        # the offered answers, by what each says; its owner says what stands on one and its tip,
        # and above them all; ``chosen``: the one that counts now
        self.answers: dict[str, QtWidgets.QPushButton] = {}
        self.offers: Callable[[Entry], tuple[str, str]] = lambda entry: (entry.says, "")
        self.offers_title = ""
        self.chosen = ""
        # the pencil beside them: its sign and its tip (None: there is none), and whether it is on
        self.offers_pencil: tuple[str, str] | None = None
        self.pencil: QtWidgets.QPushButton | None = None
        self.refines = False
        self._offered: dict[str, Entry] = {}
        self.choices: Choices | None = None
        self.showing = Showing(None, tours)  # "Show me" and "Compare": the rule is graphkit-core's
        self.entries: tuple[Entry, ...] = ()  # what it holds, as its owner gave it
        self.rounds = True  # they are asked in rounds, and can be settled
        self._resets = False
        self._font = QtGui.QFont()
        self.door = Door()  # who asked for it
        self.wanted = False  # it is asked for; it shows where its owner stands
        self._by = W.RULE  # who asks what is being done now
        self._open = False  # the level that was last told
        self.tour: Callable[[], object] | None = None
        self.busy: Callable[[], bool] = lambda: False
        self.stops: Callable[[], object] = self.end
        self.glides: Callable[[], bool] = lambda: True
        self._whole = QtCore.QRect()
        self.hide()

    # ---- the one door --------------------------------------------------------------------------
    def op(self, op: Mapping[str, Any], strict: bool = False) -> bool:
        """What it is asked, as a desk's op: ``{"op": "show", "to": "open", "by": "script"}``
        folds it out, ``"hidden"`` folds it away. ``by``: the hand unless said; a script's ask
        counts as the person's, who runs the script (D90). Shown, it stands where its owner puts
        it (``unfold``). False: it was not done (``strict``: raises)."""
        try:
            ask = asks.read_float(self.name, self.describes, op)
            counted = W.HAND if ask.by == W.SCRIPT else ask.by
            tell(Event(W.ASKED, self.name, ask.by), self)
            said = self.door.ask(Ask(W.SHOW, SELF, ask.to, counted, W.WORK_MOVES_ON), self._level())
            if said is not None:
                raise Refused(said, dict(op), "the options")
            self.wanted, self._by = ask.to == W.OPEN, ask.by
            if not self.wanted:
                self.away()
        except LayoutError as err:
            if isinstance(err, Refused):
                say_refused(self.window(), err, lambda op=err.allowed: self.op(op))
            if strict:
                raise
            return False
        return True

    def _level(self) -> str:
        return W.OPEN if self.wanted else W.HIDDEN

    def release(self) -> None:
        """The work moves on (a step is over, its owner is put away): what was asked for lets
        go, and it is folded away."""
        self.door.release(SELF, W.SHOW, W.WORK_MOVES_ON)
        self.wanted, self._by = False, W.RULE
        self.end()
        self.away()

    def away(self) -> None:
        """Out of sight: it was folded away, or what it belongs to does not stand now. It is
        still asked for if it was (``wanted``), and comes back with its owner."""
        self.hide()
        self._levelled()

    def _levelled(self) -> None:
        """Its level is told when it has changed: it opened, or it closed."""
        if self.isVisible() != self._open:
            self._open = self.isVisible()
            by = self._by if self._open == self.wanted else W.RULE  # it only follows its owner
            tell(Event(W.OPENED if self._open else W.CLOSED, self.name, by), self)

    # ---- what it holds -------------------------------------------------------------------------
    def fill(
        self,
        entries: Sequence[Entry],
        choices: Choices,
        font: QtGui.QFont,
        rounds: bool = True,
        resets: bool = False,
    ) -> None:
        """``entries``: all that its owner has to offer here. ``rounds``: they are asked in
        rounds, two at a time, and the person may settle each; else all of them are there to
        stay. ``resets``: they belong to something that floats, which can be as it began."""
        self.entries, self.choices, self.showing.choices = in_order(entries), choices, choices
        self.rounds, self._resets, self._font = rounds, resets, QtGui.QFont(font)
        self._draw()

    def shown(self) -> tuple[Entry, ...]:
        """The entries that are drawn now: of settings asked in rounds, those still open."""
        names = settings(self.entries)
        if not self.rounds or not names:
            return self.entries
        asked = self.choices.open(names)
        return tuple(e for e in self.entries if e.kind != SETTING or e.name in asked)

    def _draw(self) -> None:
        self.hide()
        while self.rows.count():
            item = self.rows.takeAt(0)
            for w in (item.widget(), *_inside(item.layout())):
                if w is not None:
                    w.hide()
                    w.deleteLater()
        self.buttons, self.settled, self.compare, self.answers = {}, {}, {}, {}
        self.show_me = self.once_more = self.reset = self.pencil = None
        colour = D.swatch_colour(D.STRIP.swatch, scheme_at())
        c = D.COLOURS[scheme_at()]
        self.setStyleSheet(
            f"#guide-options {{ background: palette(window); border-radius: {D.RADII['large']}px; "
            f"border: {D.BORDER['thick']}px solid {colour}; }}"
            # an offered answer is as large chosen as not; the chosen one has the colour of
            # what it folds out of
            f"#guide-answer {{ background: {c['surface-raised']}; color: {c['title']}; "
            f"border: {D.BORDER['thin']}px solid {c['control-edge']}; "
            f"border-radius: {D.RADII['small']}px; padding: {D.SPACE[0]}px {D.SPACE[2]}px; }}"
            f"#guide-answer:hover {{ background: {c['hover']}; }}"
            f"#guide-answer:checked {{ background: {colour}; color: {c['surface']}; "
            f"border-color: {colour}; }}"
            # the pencil beside them is round, so that it is not taken for one more answer
            f"#guide-pencil {{ background: transparent; color: {c['text-dim']}; "
            f"border: {D.BORDER['thin']}px solid {c['control-edge']}; "
            f"border-radius: {D.RADII['pill']}px; padding: {D.SPACE[0]}px {D.SPACE[1]}px; }}"
            f"#guide-pencil:hover {{ background: {c['hover']}; }}"
            f"#guide-pencil:checked {{ background: {colour}; color: {c['surface']}; "
            f"border-color: {colour}; }}"
        )
        font, shown = self._font, self.shown()
        bold = QtGui.QFont(font)
        bold.setBold(True)
        if offered := answers(shown):
            self._answers(offered, font, bold)
        for entry in shown:
            DRAWS[entry.kind](self, entry, font, bold)
        if not shown:
            title = QtWidgets.QLabel("All settled")
            title.setFont(bold)
            self.rows.addWidget(title)
            self.once_more = self._button(
                "Ask again", "Open these questions once more", self.ask_again, font
            )
            self.rows.addWidget(self.once_more)
        if self.tour is not None and self.showing.tours & set(settings(shown)):
            tip = "The box goes away and comes back, as you picked it"
            self.show_me = self._button(SHOW, tip, self.tour, font)
            self.rows.addWidget(self.show_me)
        if self._resets:
            tip = "Its place, its size and how much shows through"
            self.reset = self._button("As it began", tip, self.resets.emit, font)
            self.rows.addWidget(self.reset)
        self.mark()
        self.rows.activate()
        edge = 2 * D.BORDER["thick"]
        self.inside.resize(self.inside.sizeHint())
        self.resize(self.inside.size() + QtCore.QSize(edge, edge))

    def _button(self, words: str, tip: str, call, font: QtGui.QFont) -> QtWidgets.QPushButton:
        b = QtWidgets.QPushButton(words)
        b.setFont(font)
        b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        b.setToolTip(tip)
        b.clicked.connect(lambda _=False: call())
        return b

    def _answers(self, offered: Sequence[Entry], font: QtGui.QFont, bold: QtGui.QFont) -> None:
        """The answers a step offers to its question: side by side, the chosen one marked."""
        if self.offers_title:
            title = QtWidgets.QLabel(self.offers_title)
            title.setFont(bold)
            self.rows.addWidget(title)
        line = QtWidgets.QHBoxLayout()
        line.setSpacing(D.SPACE[1])
        self._offered = {entry.says: entry for entry in offered}
        for entry in offered:
            words, tip = self.offers(entry)
            b = self.answers[entry.says] = self._button(
                words.replace("&", "&&"), tip, lambda e=entry: self._answered(e), font
            )
            b.setObjectName("guide-answer")
            b.setCheckable(True)
            b.setChecked(entry.says == self.chosen)
            line.addWidget(b)
        line.addStretch(1)
        if self.offers_pencil is not None:
            sign, tip = self.offers_pencil
            b = self.pencil = self._button(sign, tip, self._pencilled, font)
            b.setObjectName("guide-pencil")
            b.setAccessibleName(tip)
            b.setCheckable(True)
            b.setChecked(self.refines)
            line.addWidget(b)
        self.rows.addLayout(line)

    def say_offers(self) -> None:
        """What a click on each offered answer does may be another thing now: its owner is asked
        again (the words stay, so nothing changes its size)."""
        for says, b in self.answers.items():
            b.setToolTip(self.offers(self._offered[says])[1])

    def _pencilled(self) -> None:
        on = not self.refines
        self.set_refines(self.refines)  # the click itself turns nothing: its owner says so
        self.refining.emit(on)

    def set_refines(self, on: bool) -> None:
        """Whether a comment goes with the answer that is clicked next: the pencil is on."""
        self.refines = on
        if self.pencil is not None:
            self.pencil.setChecked(on)
        self.say_offers()

    def _answered(self, entry: Entry) -> None:
        self.choose(self.chosen)  # the click itself marks nothing: its owner says what counts
        self.answered.emit(entry)

    def choose(self, says: str) -> None:
        """The offered answer that counts now ("": none of them)."""
        self.chosen = says
        for name, b in self.answers.items():
            b.setChecked(name == says)

    def _setting(self, entry: Entry, font: QtGui.QFont, bold: QtGui.QFont) -> None:
        """A setting: its title, one of its options picked, and the last two to compare. Asked in
        rounds it can be settled."""
        name, choices = entry.name, self.choices
        spread, group = choices.spreads[name], QtWidgets.QButtonGroup(self.inside)
        title = QtWidgets.QLabel(spread.title)
        title.setFont(bold)
        line = QtWidgets.QHBoxLayout()
        line.setSpacing(D.SPACE[2])
        line.addWidget(title, 1)
        if self.rounds:
            b = self.settled[name] = self._button(
                SETTLED, "This one is right: ask the next", lambda: self.settle(name), font
            )
            line.addWidget(b)
        self.rows.addLayout(line)
        row = self.buttons[name] = {}
        for key, says in choices.offered(name):
            b = row[key] = QtWidgets.QRadioButton(says)
            b.setFont(font)
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            b.clicked.connect(lambda _=False, k=key: choices.pick(name, k))
            group.addButton(b)
            self.rows.addWidget(b)
        b = self.compare[name] = self._button(COMPARE, "", lambda: self.compare_last(name), font)
        self.rows.addWidget(b)

    def mark(self) -> None:
        """What is picked now, and what it can be compared with."""
        for name, row in self.buttons.items():
            picked, before = self.choices.all()[name], self.choices.before(name)
            seen = self.choices.now(name)
            for key, b in row.items():
                b.setChecked(key == seen)  # the one before too, while it is compared
            compare = self.compare[name]
            compare.setEnabled(before is not None)
            says = self.choices.spreads[name].says
            tip = "Pick another one first: then the two are shown one after the other"
            if before is not None:
                tip = f"First: {says(before)}. Then: {says(picked)}"
            compare.setToolTip(tip)

    # ---- settled, asked again, shown: graphkit-core says what follows ---------------------------
    def settle(self, name: str) -> None:
        """This one is right: it is asked no more, and the next one takes its place."""
        self.stops()
        self.choices.settle(name)
        self._draw()
        self.changed.emit()

    def ask_again(self) -> None:
        """All of them once more."""
        self.choices.again(settings(self.entries))
        self._draw()
        self.changed.emit()

    def compare_last(self, name: str) -> None:
        """The pick before, and then this one: as it goes, or each for a moment."""
        if self.choices.before(name) is None or self.busy():
            return
        self.stops()
        what = self.showing.compare(name, moves=self.tour is not None and self.glides())
        if what == TOUR:
            self.tour()
        elif what == HOLD:
            arranger.later(self, HELD, round(1000 * HOLDS), self.showing.end)

    def toured(self) -> bool:
        """Its owner has shown the pick as it goes, and is back. True: once more, for the second
        of two picks. Else a comparison is over, or the person has looked at their pick: then
        the next round is offered, and it has to be given its place again."""
        what = self.showing.after()
        if what == TOUR:
            return True
        if what == ROUND and self.rounds:
            asked = self.choices.open(settings(self.entries))
            if any([self.choices.next_round(n) for n in asked if n in self.showing.tours]):
                self._draw()
        return False

    def end(self) -> None:
        """What is only shown is over: the pick counts again."""
        arranger.cancel(self, HELD)
        self.showing.end()

    # ---- where it stands: its owner says it ----------------------------------------------------
    def unfold(self, at: QtCore.QRect, beside: QtCore.QRect, glides: bool = True) -> None:
        """At its place, out of the edge of what it belongs to (``beside``)."""
        if self.isVisible() and at == self._whole:
            return
        self._whole = at
        start = QtCore.QRect(at)
        if at.left() >= beside.right():
            start.setWidth(1)
        elif at.right() <= beside.left():
            start.setLeft(at.right())
        elif at.top() >= beside.bottom():
            start.setHeight(1)
        else:
            start.setTop(at.bottom())
        self.show()
        self._levelled()
        ms = D.LENGTHS_MS["options unfold"] if glides else 0
        arranger.run(
            self,
            UNFOLD,
            ms,
            lambda share: self._unfolded(_between(start, at, share)),
            how=arranger.SLOWING,
        )

    def shift(self, by: QtCore.QPoint) -> None:
        """What it folds out of is moved, and it goes along."""
        self.settle_down()
        self._whole = self._whole.translated(by)
        self.move(self.pos() + by)

    def settle_down(self) -> None:
        """At once as large as it will be (a picture is wanted, or it is moved)."""
        if self.isVisible():
            arranger.cancel(self, UNFOLD)
            self._unfolded(self._whole)

    def _unfolded(self, at: QtCore.QRect) -> None:
        self.setGeometry(at)
        edge = D.BORDER["thick"]  # what is inside stays where it will be
        self.inside.move(self._whole.topLeft() - at.topLeft() + QtCore.QPoint(edge, edge))


# the drawer of each kind of entry. "More about this" and a jump are defined as data
# (``graphkit_core.options.entries``) and not built: each gets its drawer here. The offered
# answers are drawn together, in one row, before the rest (``_answers``)
DRAWS: dict[str, Callable[[Options, Entry, QtGui.QFont, QtGui.QFont], None]] = {
    SETTING: Options._setting,
    ANSWER: lambda _options, _entry, _font, _bold: None,
}


def _between(a: QtCore.QRect, b: QtCore.QRect, share: float) -> QtCore.QRect:
    """So far from ``a`` to ``b``, edge by edge."""

    def at(f: int, t: int) -> int:
        return math.floor(f + (t - f) * share + 0.5)  # as Qt rounds, between two whole numbers

    out = QtCore.QRect()
    out.setCoords(
        at(a.left(), b.left()),
        at(a.top(), b.top()),
        at(a.right(), b.right()),
        at(a.bottom(), b.bottom()),
    )
    return out


def _inside(layout) -> list[QtWidgets.QWidget | None]:
    return [layout.itemAt(i).widget() for i in range(layout.count())] if layout else []


__all__ = ["NAME", "Options"]
