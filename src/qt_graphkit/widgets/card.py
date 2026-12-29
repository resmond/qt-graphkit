"""An MWidget card in Qt (D63): a panel over the window that rests as its **label** (one line
that says what matters), **peeks** open when something its description names wakes it (the
pointer coming near, a click on its label, a key, a guide), stays **open** while pinned,
and is **expanded** while its editor is open. When it opens and recedes is
``graphkit_core.presence`` (D48); the state's name is ``graphkit_core.mwidget.card``.

The card is drawn from two widgets the host makes: its **label** (a ``QLabel``, shown at rest) and
its **body** (the open panel). The body places itself and has:

- ``place()``, ``at_share(size)``, ``by_hand`` and ``aside`` (where it stands, as the talk panel);
- ``pin`` (a checkable button) and ``offer_pin()``, and a ``sent_away`` signal (Escape in it).

At rest the label stands at the right end of the window's status bar, where nothing else is
covered; without one, where the body would, out of the way. The body opens over it, around the
same place, and moves nothing. The pointer is looked at a few times a second, and only counts
while it is in the window. The talk panel is the first card (``receding.Receding``).

What it opens on and after how long it goes back is read from its **description** (D88, D89): the
kind it is of (``kind``, one of ``graphkit_core.mwidget.kinds``) unless the host gives another.

A card that opens on a press opens by a left click on its label; a second click rests it. The label
therefore stays while the body is open, and the body stands above it (below it, at the top). Only a
body dragged since it opened stays where the person put it, its label hidden until it rests.
Such a body also has ``share`` and ``clear`` (as the talk panel).

**One door** (``op``, D89): a click on the label, the card's key, its pin, a script and an agent ask
for how much shows in the same way, each by its own name; a card that says so in its description
also takes a place and a zoom. What the person set is not changed by the others: nothing moves, and
a quiet line offers to allow it (``refused``). What a script or an agent set is not kept as the
person's: it lasts until the card is at rest again.

A card that ``stand_along``s the bottom of the window (D72) asks its ``Bottom`` for the places of
its label and its body, unless the person dragged the body elsewhere. A label in the status bar
stays there; its body stands above the bar, over the label.

A card may also ``sit`` in one of the host's bars (D73): its label is then an item of that bar,
looks like a button there and stays while the body is open. ``MWidgets.seat`` does both.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import replace
from typing import TYPE_CHECKING

from graphkit_core.components import Description
from graphkit_core.components import words as W
from graphkit_core.components.door import Ask, Door
from graphkit_core.components.engine import Said
from graphkit_core.components.events import Event
from graphkit_core.components.levels import CARD, UNFOLDING, Shown, level_of
from graphkit_core.components.values import Value
from graphkit_core.mwidget import LayoutError, Refused, asks, card_state, placing
from graphkit_core.mwidget import unfolding as U
from graphkit_core.mwidget.kinds import described, traits
from graphkit_core.presence import BUTTON, KEYBOARD, MENU, Presence, is_near

from qt_graphkit._qt import Qt, QtCore, QtGui, QtWidgets, Signal
from qt_graphkit.widgets.arranger import every, halt, pressed, soon
from qt_graphkit.widgets.channel import mark, tell
from qt_graphkit.widgets.look import follow
from qt_graphkit.widgets.overlays import MARGIN, StatusBarWatch, seat_sheet, status_bar_of
from qt_graphkit.widgets.refused import say_refused

if TYPE_CHECKING:
    from qt_graphkit.widgets.bottom import Bottom

LOOK_MS = 80
OPEN_TIP, REST_TIP, PINNED_TIP = "Click to open", "Click to close", "Pinned open"
SELF = "self"  # the card, in its own door


class OwnUnfolding:
    """For a body with levels: the zoom, corner and level the person gave it, kept in the store.
    What a script or an agent gives it is drawn and not kept."""

    own = U.Unfolded()

    def _keep(self, **what: object) -> None:
        store, mwidget = self._kept_in()
        if store is not None:
            self.own = replace(self.own, **what)
            self.own.keep(store, mwidget)

    def _kept_in(self) -> tuple[object, str]:
        raise NotImplementedError

    def back_to_own(self) -> None:
        """As the person had it, before a script or an agent asked for something else."""
        raise NotImplementedError


class MWidgetCard(QtCore.QObject):
    pinned = Signal(bool)  # the person pinned the body, or let it go
    showing_changed = Signal(object)  # ``Shown``: how much of it shows now
    kind = "card"  # what it is described as (``mwidget.kinds``)

    def __init__(
        self,
        panel: QtWidgets.QWidget,
        chip: QtWidgets.QLabel,
        describes: Description | None = None,
        in_status_bar: bool = True,
    ) -> None:
        super().__init__(panel)
        self.in_status_bar = in_status_bar  # its label rests there, else in its own corner
        self.panel, self.chip, self.window = panel, chip, panel.parentWidget()
        self.describes = describes or described(self.kind)
        self.presence = Presence(traits(self.describes))
        self.door = Door()  # who set how much shows, its place and its zoom
        self._lent = False  # a script or an agent changed the body: until it is at rest
        self.on = False  # whether the body recedes at all (``start``)
        self.editing = False  # its editor is open: expanded
        self.seated = False  # its label is an item of one of the host's bars (``sit``)
        self.sign = ""  # what its label shows in a bar instead of its title (``MWidgets.seat``)
        self.about = ""  # more than the label says, for its tip
        self.state: str | None = None  # the card's own word for it (``mwidget.card``)
        self.showing = Shown(W.HIDDEN)  # the same in the one set of words
        self.clock: Callable[[], float] = time.monotonic
        self.cursor: Callable[[], QtCore.QPoint | None] = self._cursor
        self.aside = panel.aside  # its own place -> one that covers less, for the label
        self._bottom: Bottom | None = None  # the window's controls it stands among (D72)
        self._before: QtWidgets.QWidget | None = None  # who had the keyboard
        self._timer = every(self, "look", LOOK_MS, self.look)
        for part in (panel, chip):
            mark(part, self.name)
        panel.pin.toggled.connect(self._pin)
        panel.sent_away.connect(self.rest)
        if hasattr(panel, "level_changed"):
            panel.level_changed.connect(self.tell_showing)
        if hasattr(panel, "did"):
            panel.did.connect(self._did)
        self.window.installEventFilter(self)
        self._bar_floor = 0  # the least height the host gave the status bar
        self._bar_given = 0  # the one given here, for the label
        StatusBarWatch(self.window, self).changed.connect(self.place)
        self.clicks = W.ON_PRESS in self.describes.opens_on  # on its label: opens and rests it
        self._pressed = False  # a press on the label that may become a click
        if self.clicks:
            chip.setToolTip(OPEN_TIP)
            chip.installEventFilter(self)
            panel.clear = self._beside_label

    # ---- the host ------------------------------------------------------------------------------
    def start(self, shown: bool = True, pinned: bool = False) -> None:
        """From now on the body rests while it is not wanted."""
        self.on = True
        self.panel.offer_pin()
        self.aside, self.panel.aside = self.panel.aside, self._around
        self.presence.pin(pinned, self.clock())
        with QtCore.QSignalBlocker(self.panel.pin):
            self.panel.pin.setChecked(pinned)
        self._say()
        self.show(shown)
        if pinned:
            self._now_by_hand()

    def stand_along(self, bottom: Bottom, name: str) -> None:
        """Stand along the bottom of the window from now on, if its order lists ``name``."""
        if not bottom.lists(name):
            return
        self._bottom, self._name = bottom, name
        bottom.add(name, self.chip)
        bottom.add(name, self.panel, True, label=self._label_elsewhere)
        self.place()

    def _say_stands(self) -> None:
        """Whether its label and its body are on the line now: not in a bar, nor where the person
        put them."""
        if self._bottom is not None:
            home = self.at_home()
            self._bottom.stands(self._name, False, home and not self.seated and self._bar() is None)
            self._bottom.stands(self._name, True, home)

    def _label_elsewhere(self) -> QtCore.QRect | None:
        rect = self.label_rect() if self.seated or self._bar() is not None else QtCore.QRect()
        return None if rect.isEmpty() else rect

    def sit(self) -> None:
        """Its label is an item of a bar from now on: the bar places it, it looks like a button."""
        self.seated = True
        self._give_back_room()
        name = self.chip.objectName()
        alone = bool(self.sign)
        self._seat = follow(
            self.chip, lambda s: self.chip.setStyleSheet(seat_sheet(name, s, alone))
        )
        self.chip.setProperty("bar-font", True)
        fixed = QtWidgets.QSizePolicy.Policy.Fixed  # as high as its text, like the buttons beside
        self.chip.setSizePolicy(fixed, fixed)

    def settle(self) -> None:
        """The bar was drawn again: its label shows there if the card does."""
        if self.seated and self.chip.parentWidget() is not None:
            self.chip.setVisible(self.presence.shown or not self.on)

    def label_rect(self) -> QtCore.QRect:
        """Where its label is in the window (empty: it is not in it)."""
        chip = self.chip
        if not self.seated:
            return chip.geometry()
        if not self.window.isAncestorOf(chip):
            return QtCore.QRect()
        return QtCore.QRect(chip.mapTo(self.window, QtCore.QPoint(0, 0)), chip.size())

    def at_home(self) -> bool:
        """Whether it stands where its order or its spec puts it, not where the person did."""
        return not self._placed()

    def _placed(self) -> bool:
        """Whether its place is the person's, also while it rests."""
        return self.door.set_by(SELF, W.PLACE) == W.HAND

    def show(self, on: bool, by: str = W.RULE) -> None:
        self.presence.show(on)
        self._timer.start() if on else self._timer.stop()
        self._draw(by)

    # ---- the one door --------------------------------------------------------------------------
    @property
    def name(self) -> str:
        """Its name as a component."""
        return self.kind

    @property
    def title(self) -> str:
        """What the person calls it."""
        return "this card"

    def op(self, op: dict, strict: bool = False) -> bool:
        """What it is asked, as a desk's op (``graphkit_core.mwidget.asks``): ``{"op": "show",
        "to": "open", "by": "agent"}``. False: it cannot be done, or the person's own stands
        (``strict``: raises ``LayoutError`` or ``Refused``, for scripts and agents)."""
        try:
            ask, moment = asks.read_ask(self.title, self.describes, op)
            ask = replace(ask, target=SELF)
            if ask.verb == W.SHOW:
                body = self.panel.levels() if hasattr(self.panel, "levels") else ()
                to = asks.reach(self.describes, ask.to, body)
                level = asks.number(to) if body and W.above(to, W.STRIP) else None
                self._show(to, ask.by, W.above(to, W.STRIP) and not moment, level, op)
            elif ask.verb == W.PLACE:
                self._place_in(ask, op)
            elif self._may(ask, round(self.panel.zoom, 3), op):
                self.panel.apply_zoom(ask.to)
                self._given(ask.by, zoom=ask.to)
        except LayoutError as err:
            if isinstance(err, Refused):
                say_refused(self.window, err, lambda op=err.allowed: self.op(op))
            if strict:
                raise
            return False
        return True

    def _may(self, ask: Ask, now: object, op: dict | None) -> bool:
        """Whether there is something to do: raises ``Refused`` if it is not theirs to change,
        False if it is so already and stays whose it was."""
        said = self.door.ask(ask, now)
        if said is not None:
            raise Refused(said, op or {}, self.title)
        return self.door.set_by(ask.target, ask.verb) == ask.by

    def _given(self, by: str, **what: object) -> None:
        """The body was changed: the person's is kept, another's is lent until it rests."""
        if by == W.HAND:
            self.panel._keep(**what)
        else:
            self._lent = True

    def _show(
        self,
        to: str,
        by: str,
        kept: bool | None = None,
        level: int | None = None,
        op: dict | None = None,
    ) -> None:
        """This much of it, asked for by ``by``. ``kept``: by its pin (None: that stays as it
        is); ``level``: its body's own (None: as it is)."""
        if not self._may(Ask(W.SHOW, SELF, to, by), self.showing.level, op):
            return
        if to == W.HIDDEN:
            self.show(False, by)
            return
        opened = W.above(to, W.STRIP)
        self.presence.ask(opened, kept)
        if kept is not None:
            self._show_pin(kept, by)
        if opened:
            if level is not None:
                self.panel.set_level(level, keep=by == W.HAND)
                self._lent = self._lent or by != W.HAND
            self._timer.start()
        else:
            self._keyboard_back()
        self._draw(by)
        if by == W.HAND:
            self._now_by_hand()

    def _show_pin(self, on: bool, by: str) -> None:
        """The pin as it is now; only the person's is kept."""
        changed = self.panel.pin.isChecked() != on
        with QtCore.QSignalBlocker(self.panel.pin):
            self.panel.pin.setChecked(on)
        if changed and by == W.HAND:
            self.pinned.emit(on)

    def _place_in(self, ask: Ask, op: dict) -> None:
        """In a corner, where a card that stands there makes way: not one the person opened."""
        there = self.panel.standing_in(ask.to)
        if ask.by != W.HAND and there is not None and there.held():
            raise Refused(Said(W.REFUSED, there.title, W.HAND), op, there.title)
        if self._may(ask, self.panel.corner, op):
            self.panel.land(ask.to, keep=ask.by == W.HAND)
            self._lent = self._lent or ask.by != W.HAND

    def held(self) -> bool:
        """Whether the person set how much of it shows, and has not let go."""
        return self.door.set_by(SELF, W.SHOW) == W.HAND

    def _now_by_hand(self) -> None:
        """How much shows now is the person's: until they let the pin go; open for a moment,
        until it goes back; at rest, until it is asked for again by them."""
        open_ = self.presence.open
        until = W.LET_GO if self.presence.pinned else W.WORK_MOVES_ON if open_ else W.ASKED_AGAIN
        self.door.ask(Ask(W.SHOW, SELF, self.showing.level, W.HAND, until), self.showing.level)

    def _did(self, verb: str, to: object) -> None:
        """The person changed the body itself: its level, its zoom or its place. ``stand``: they
        pulled it free of its place, and have it there until it rests ("": it is back)."""
        if verb == W.SHOW:
            self._now_by_hand()
            return
        if verb != W.STAND:
            self.door.ask(Ask(verb, SELF, to), to)
        away = to if verb == W.STAND else verb == W.PLACE and to != self.panel.home()
        if verb in (W.STAND, W.PLACE):
            self.door.release(SELF, W.STAND, W.WORK_MOVES_ON)
            if away and self.presence.open:
                self.door.ask(Ask(W.STAND, SELF, W.FLOATING, W.HAND, W.WORK_MOVES_ON), "")
        self._say_stands()
        told = W.RESIZED if verb == W.ZOOM_TO else W.MOVED
        tell(Event(told, self.name, W.HAND, "pointer"), self.panel)

    def open(self) -> None:
        """The card's key: open, with the keyboard in it."""
        self._before = QtWidgets.QApplication.focusWidget()
        if W.ON_KEY in self.describes.opens_on:
            self._show(W.OPEN, W.HAND)
        self.focus_in()

    def click(self) -> None:
        """A click on its label: open, the keyboard left where it is; open already, to rest."""
        if W.ON_PRESS in self.describes.opens_on:
            self._show(W.STRIP if self.presence.open else W.OPEN, W.HAND)

    def focus_in(self) -> None:
        """Where the keyboard goes when its key opens it (the host's card may choose)."""
        self.panel.setFocus(Qt.FocusReason.ShortcutFocusReason)

    def rest(self) -> None:
        """Escape in it, or its ×: to rest, and the keyboard back to where it was. Also while a
        guide points at something in it: the person's own hand comes first."""
        self.presence.ask(False)
        self._keyboard_back()
        self._draw(W.HAND)
        self._now_by_hand()

    def give_way(self, by: str = W.HAND) -> None:
        """To rest because of what ``by`` did elsewhere: nobody asked it of this card, so it
        may be asked for again by anyone."""
        self.presence.ask(False, False)
        self._show_pin(False, by)
        self._keyboard_back()
        self._draw()  # by the rule: it follows from what was done elsewhere
        self.door.values.put(SELF, W.SHOWING, Value(self.showing.level))

    def _keyboard_back(self) -> None:
        before, self._before = self._before, None
        if self._within(QtWidgets.QApplication.focusWidget()):
            if before is not None and before.isVisible():
                before.setFocus()
            else:
                self.window.setFocus()

    def present(self, here: bool) -> None:
        """A guide goes to something in it now, or moved on."""
        self.presence.present(here, self.clock())
        self._draw(W.SCRIPT)

    def set_editing(self, on: bool) -> None:
        """Its editor opened or closed: expanded, or back."""
        self.editing = on
        self._draw()

    def _say(self) -> None:
        """The label says what matters now (the host's card fills it in), at its place."""
        self.place()

    # ---- what is drawn -------------------------------------------------------------------------
    def resting(self, widget: QtWidgets.QWidget) -> bool:
        """Whether ``widget`` is in the panel while that rests."""
        mine = widget is self.panel or self.panel.isAncestorOf(widget)
        return self.on and mine and self.presence.shown and not self.presence.open

    def rect(self) -> QtCore.QRect:
        if self.panel.isVisible():
            return self.panel.geometry()
        return self.label_rect() if self.chip.isVisible() else QtCore.QRect()

    def _pin(self, on: bool) -> None:
        """The person pressed the pin."""
        self.presence.pin(on, self.clock())
        self._draw(W.HAND)
        if on:
            self._now_by_hand()
        else:
            self.door.release(SELF, W.SHOW, W.LET_GO)
        self.pinned.emit(on)
        tell(Event(W.CHANGED, self.name, W.HAND, term="pin"), self.panel)

    def _draw(self, by: str = W.RULE) -> None:
        """``by``: whose act it follows from."""
        if not self.on:
            return
        self.state, was = card_state(self.presence, self.editing), self.showing
        self.tell_showing()
        p = self.presence
        turned = p.open == self.panel.isHidden()
        if self.clicks:
            tip = OPEN_TIP if not p.open else PINNED_TIP if p.pinned else REST_TIP
            self.chip.setToolTip(f"{self.about}\n{tip}" if self.about else tip)
        if turned:
            halt(self.panel)  # it opens and closes at once
            self.place()
        label = p.shown and (not p.open or self._label_stays())
        if self.seated and self.chip.property("open") != p.open:
            self.chip.setProperty("open", p.open)
            self.chip.style().unpolish(self.chip)
            self.chip.style().polish(self.chip)
        if self.seated and self.chip.parentWidget() is None:
            label = False  # the person left it out of the bar
        if turned or label == self.chip.isHidden():
            self.chip.setVisible(label)
            self.panel.setVisible(p.open)
            if turned and not p.open:
                self._went_back()
            (self.panel if p.open else self.chip).raise_()
            what = W.CHANGED
            if was.level != self.showing.level:
                what = W.OPENED if W.above(self.showing.level, was.level) else W.CLOSED
            tell(
                Event(what, self.name, by, term="showing" if what == W.CHANGED else ""), self.panel
            )

    def _went_back(self) -> None:
        """It is at rest: what held while it was open lets go, and what was lent to its body."""
        for verb in (W.SHOW, W.STAND):
            self.door.release(SELF, verb, W.WORK_MOVES_ON)
        self._say_stands()
        if self.door.set_by(SELF, W.SHOW) in (W.SCRIPT, W.AGENT):
            self.door.values.put(SELF, W.SHOWING, Value(self.showing.level))
        if self._lent:
            self._lent = False
            self.panel.back_to_own()

    def tell_showing(self) -> None:
        """How much of it shows, told when it changed. An open body with levels of its own (an
        unfolding one) says which; its editor open, all of it shows."""
        shown = level_of(CARD, self.state)
        level = getattr(self.panel, "level", None)
        if shown.level == W.OPEN and level is not None:
            shown = Shown(level_of(UNFOLDING, level).level, shown.for_a_moment)
        if shown != self.showing:
            self.showing = shown
            self.showing_changed.emit(shown)

    # ---- where ---------------------------------------------------------------------------------
    def _status_bar(self) -> QtWidgets.QStatusBar | None:
        bar = status_bar_of(self.window)
        return bar if bar is not None and bar.isVisibleTo(self.window) else None

    def _bar(self) -> QtWidgets.QStatusBar | None:
        """The status bar, if its label stands in it now."""
        return self._status_bar() if self.in_status_bar and not self._placed() else None

    def _make_room(self, bar: QtWidgets.QStatusBar) -> None:
        """The status bar at least as high as the label needs, and never lower than the host's
        items or its own minimum make it. While those suffice nothing is set here: an explicit
        minimum would keep the bar from following its items."""
        if bar.minimumHeight() != self._bar_given:
            self._bar_floor = bar.minimumHeight()  # the host set it since
        sides = bar.contentsMargins()
        need = max(self._bar_floor, self.chip.height() + 4 + sides.top() + sides.bottom())
        self._bar_given = need if need > bar.minimumSizeHint().height() else 0
        bar.setMinimumHeight(self._bar_given)

    def _give_back_room(self) -> None:
        """The least height given for a label over the status bar goes: as an item of a bar the
        label counts in the bar's own size, which an explicit minimum would overrule."""
        bar = status_bar_of(self.window)
        if bar is not None and self._bar_given and bar.minimumHeight() == self._bar_given:
            bar.setMinimumHeight(self._bar_floor)
        self._bar_given = 0

    def _label_stays(self) -> bool:
        """Whether the label is there beside the open body, for the click that rests it."""
        if self.seated:
            return True
        if not self.clicks or self._dragged():
            return False
        return not self.panel.geometry().intersects(self.chip.geometry())

    def _dragged(self) -> bool:
        """Whether the person moved the body away from its place since it opened."""
        return self.door.set_by(SELF, W.STAND) == W.HAND

    def _beside_label(self, home: QtCore.QRect) -> QtCore.QPoint:
        """``home``, moved up or down off the label (where there is room for neither: over it)."""
        if not self.on or self._dragged():
            return home.topLeft()
        at = placing.off_label(home.getRect(), self.label_rect().getRect(), self._room())
        return QtCore.QPoint(*at)

    def _room(self) -> placing.Box:
        return self.window.rect().adjusted(MARGIN, MARGIN, -MARGIN, -MARGIN).getRect()

    def place(self) -> None:
        """The chip at its place; an open panel stays around that."""
        chip, panel = self.chip, self.panel
        if not self.on:
            return
        self._say_stands()
        if self.seated:
            if panel.isVisible() or self.presence.open:
                panel.place()
            return
        bar = self._status_bar() if self.in_status_bar else None
        if bar is not None:
            self._make_room(bar)  # so that it fits, whatever the text's size
        if self._placed():
            chip.move(panel.at_share(chip.size()))
        elif bar is not None:
            at = QtCore.QRect(bar.mapTo(self.window, QtCore.QPoint(0, 0)), bar.size())
            kids = bar.findChildren(QtWidgets.QAbstractButton)
            ends = [b.mapTo(self.window, QtCore.QPoint(0, 0)).x() for b in kids if b.isVisible()]
            right = min([at.right() - 16, *ends]) - MARGIN
            middle = at.top() + bar.contentsRect().center().y()  # in the host's margins
            chip.move(right - chip.width(), middle - chip.height() // 2 + 1)
        elif self._bottom is not None and self.at_home():
            chip.move(self._bottom.where(self._name, chip.size()))
        else:
            chip.move(self.aside(QtCore.QRect(panel.at_share(chip.size()), chip.size())))
        if panel.isVisible() or self.presence.open:
            panel.place()

    def _around(self, home: QtCore.QRect) -> QtCore.QPoint:
        """Where the open panel stands: over the chip, from the chip's corner nearest the
        window's (a chip at the left grows rightwards, one at the top downwards), inside it."""
        if self._bottom is not None and self.at_home():
            return self._bottom.where(self._name, home.size(), True)
        label, middle = self.label_rect().getRect(), self.window.rect().center()
        size = (home.width(), home.height())
        at = placing.over_label(label, size, self._room(), (middle.x(), middle.y()))
        at = QtCore.QPoint(*at)
        return self._beside_label(QtCore.QRect(at, home.size())) if self.clicks else at

    # ---- the person ----------------------------------------------------------------------------
    def _cursor(self) -> QtCore.QPoint | None:
        """The pointer in the window (None: it is elsewhere, so nobody knows where)."""
        if not self.window.underMouse():
            return None
        return self.window.mapFromGlobal(QtGui.QCursor.pos())

    def _within(self, widget: QtWidgets.QWidget | None) -> bool:
        return widget is not None and (widget is self.panel or self.panel.isAncestorOf(widget))

    def _held(self) -> list[str]:
        app, held = QtWidgets.QApplication, []
        if pressed():
            held.append(BUTTON)
        menu = app.activePopupWidget()
        if menu is not None and self._within(menu.parentWidget()):
            held.append(MENU)
        if self._within(app.focusWidget()):
            held.append(KEYBOARD)
        return held

    def look(self) -> None:
        at = self.cursor()
        parts = [self.panel.geometry().getRect()] if self.panel.isVisible() else []
        if self.chip.isVisible():
            parts.append(self.label_rect().getRect())
        near = at is not None and any(is_near(r, (at.x(), at.y())) for r in parts)
        self.presence.look(near, self._held(), self.clock())
        self._draw()

    def eventFilter(self, obj, event) -> bool:  # noqa: N802 - Qt override
        if obj is self.window and event.type() in (
            QtCore.QEvent.Type.Resize,
            QtCore.QEvent.Type.Show,
        ):
            soon(self, "place", self.place)  # the status bar has moved then
        if obj is self.chip and self.clicks:
            return self._on_label(event)
        return False

    def _on_label(self, event: QtCore.QEvent) -> bool:
        """A left press and its release on the label are a click. The second press of a double
        click is none, or a double click would open the body and rest it at once."""
        kinds = QtCore.QEvent.Type
        if event.type() not in (
            kinds.MouseButtonPress,
            kinds.MouseButtonDblClick,
            kinds.MouseButtonRelease,
        ):
            return False
        if event.button() != Qt.MouseButton.LeftButton:
            return False
        if event.type() != kinds.MouseButtonRelease:
            self._pressed = event.type() == kinds.MouseButtonPress
            return True
        pressed, self._pressed = self._pressed, False
        if pressed and self.chip.rect().contains(event.position().toPoint()):
            self.click()
        return True


__all__ = ["MWidgetCard", "OwnUnfolding"]
