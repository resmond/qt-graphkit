"""The scriptpath-control in the main window (unit 4 of the live reviews; D105 to D107), for as long
as a script runs. It has the same track as the presenter's window, on the same card
(``scriptpath.ScriptpathControl``).

**It is a described component** of the kind "floating panel" (``graphkit_core.mwidget.kinds``; D88
to D90). A host gives it its description, from a spec file: its levels (hidden, a strip, open),
that it starts as a strip, what it opens on and after how long it goes back, what it does while it
is in the way, the verbs it takes and the events it tells of.

- **One door** (``op``): everything that changes it is asked there and says who it is by. The four
  mouse moves of all that floats (``graphkit_core.floating``) are asks by the hand: a drag places
  it, Ctrl + wheel zooms it, Alt + wheel changes how much shows through, Ctrl + right-click shows
  its options. A click on free ground asks for it open, its icon for the strip. A script asks by
  its switch (``scriptpath.show``), and that counts as the person's (D90). What the resting
  pointer does is the rule's.
- **Set by hand until asked again:** where the person put it, its zoom and how much shows through.
  ``reset`` asks for the default. ``floats`` is what a host keeps of it.
- **It tells on the one channel** (``widgets.channel``): that it was asked for; its level (opened,
  closed); that the person moved, zoomed or changed it; and that they are done with the script
  (``stopped``), which the host then leaves.
- **It has no timer and no animation of its own:** looking again, unfolding and fading are the
  arranger's (``widgets.arranger``), in the lengths of ``design.LENGTHS_MS``.

**In the way, it lets what lies under it show through,** blurred (``see_through.BLUR``), and clicks
go through too. The mouse resting on it brings it back (``graphkit_core.see_through``). Or it stays
in front, or lies behind the boxes of the graph, which are then cut out of it: that is a person's
setting (``see_through.DEPTH``), among its options.

**It folds sideways** (``floating.Folds``): the strip is a narrow bar (``path_bar``). The mouse
resting on the bar opens it, but not on one of the bar's buttons; it folds when the mouse has left.
The bar is always within the open one, so the mouse that opened it is on it. The speaking box
keeps off the place where it opens, so that it does not go away each time the mouse comes by.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Mapping
from dataclasses import replace
from typing import Any

from graphkit_core import floating as F
from graphkit_core import see_through as T
from graphkit_core.components import words as W
from graphkit_core.components.describe import Description
from graphkit_core.components.door import Ask, Door
from graphkit_core.components.engine import Said, Verb
from graphkit_core.components.events import Event
from graphkit_core.components.values import Value, left_by, refusal
from graphkit_core.mwidget import LayoutError, Refused, asks
from graphkit_core.mwidget import design as D
from graphkit_core.mwidget.kinds import described
from graphkit_core.options.showing import HOLD, HOLDS, Showing
from graphkit_core.sequence import Track
from graphkit_core.space import clear_place
from graphkit_core.speaking_box import settings as S
from graphkit_core.speaking_box.stand import beside

from qt_graphkit._qt import Qt, QtCore, QtGui, QtWidgets
from qt_graphkit.widgets import arranger
from qt_graphkit.widgets.channel import mark, tell
from qt_graphkit.widgets.guide import GuideDisplay
from qt_graphkit.widgets.look import scheme_at
from qt_graphkit.widgets.mwidget import MWidgetCardBody
from qt_graphkit.widgets.options_bubble import FOLDS_MS, OptionsBubble
from qt_graphkit.widgets.overlays import FloatingCard, room_above
from qt_graphkit.widgets.path_bar import FoldedPath, fit_icon, path_icon
from qt_graphkit.widgets.pointing import drawn, plain
from qt_graphkit.widgets.refused import say_refused
from qt_graphkit.widgets.scriptpath import ScriptpathControl, ground, shade

NAME, TITLE = "scriptpath", "the scriptpath"  # as a component, and as the person calls it
SELF = "self"  # the panel, in its own door
# what a description has no word for, and a spec says in its block ``register``: the target it
# begins beside (at its left edge, at the bottom), its width in em, and its text's size
REGISTER = {"beside": "graph", "wide": 46, "text": 0.8}
TUNES = 1.2  # s after the wheel: so long one sees how clear it is now, though the mouse is on it
NOTCH = 120  # of the wheel, as Qt counts
COARSE = 14  # px that become one when what is behind is blurred
UNFOLD, FADE, LOOK, COMPARED = "unfold", "fade", "look", "compared"  # what the arranger runs for it


class PathPanel(QtWidgets.QWidget):
    """``describes``: what it declares about itself (none: as the kind "floating panel" does).
    ``register``: what goes with that (``REGISTER``)."""

    def __init__(
        self,
        display: GuideDisplay,
        describes: Description | None = None,
        register: Mapping[str, Any] | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        super().__init__(display.window)
        self.display, self.clock = display, clock
        self.describes = describes or described("floating panel", at="bottom-left")
        self.register = {**REGISTER, **(register or {})}
        self.setObjectName("path-panel")
        mark(self, NAME)
        self.setAttribute(Qt.WidgetAttribute.WA_NoMousePropagation)
        self.on = False  # the person or a script wants it
        self.door = Door()  # who set how much of it shows, its place, its zoom and how clear it is
        self._by = W.RULE  # who asks what is being done now
        self._told = W.HIDDEN  # the level that was last told
        self.find: Callable[[], Track | None] = lambda: None
        self.mouse: Callable[[], QtCore.QPoint] = QtGui.QCursor.pos  # on the screen
        self.control = ScriptpathControl()
        self.control.compact()
        self.control.bar.setCursor(Qt.CursorShape.SizeAllCursor)
        self.icon = path_icon()
        self.icon.setToolTip("Fold the scriptpath to a narrow bar")
        self.control.bar.layout().insertWidget(0, self.icon)
        self.folded = FoldedPath(self.control)
        self.folded.setCursor(Qt.CursorShape.SizeAllCursor)
        self.folded.buttons["done"].clicked.connect(lambda _=False: self._done())
        for part in (*self.folded.buttons.values(), self.icon, self.folded.icon):
            part.setCursor(Qt.CursorShape.ArrowCursor)
        self.icon.clicked.connect(lambda _=False: self.op({"op": W.SHOW, "to": W.STRIP}))
        self.folded.icon.clicked.connect(lambda _=False: self.op({"op": W.SHOW, "to": W.OPEN}))
        self.folds = self._folds()
        self.unfolded = False  # what is seen: the whole control, or the bar
        self._unfolding_to = False  # while it unfolds or folds: what it will be
        self._opened = self._bar = QtCore.QRect()  # where each of them is, or would be
        self.floats = F.Floating()
        self._base: QtGui.QFont | None = None  # before it is scaled
        self._drag: tuple[QtCore.QPoint, QtCore.QPoint] | None = None  # the mouse, the panel
        self._drags = False
        self._turned = 0  # of the wheel, less than a notch
        self._tuned = -TUNES  # when the wheel last changed how clear it is
        self._cut: QtGui.QRegion | None = None  # what is seen of it behind the boxes
        self.options = OptionsBubble(display.window)
        self.options.compares.connect(self._compare)
        self.options.resets.connect(lambda: self.op({"op": asks.RESET}))
        self.showing = Showing(display.options)  # "Compare": the rule is graphkit-core's
        room = QtWidgets.QVBoxLayout(self)
        room.setContentsMargins(0, 0, 0, 0)
        self.inside = (
            QtWidgets.QWidget()
        )  # what the opacity is of: the card has a shadow of its own
        around = QtWidgets.QVBoxLayout(self.inside)
        air = D.SPACE[1]  # for the shadow
        around.setContentsMargins(air, air, air, air)
        around.addWidget(self.control)
        around.addWidget(self.folded)
        self.control.hide()
        room.addWidget(self.inside)
        self._clear = QtWidgets.QGraphicsOpacityEffect(self.inside)
        self._clear.setEnabled(False)
        self.inside.setGraphicsEffect(self._clear)
        self.state = self._see_through()
        self.through, self._covers = 0.0, False  # how much shows through now
        self._looked = -1.0
        self._behind: QtGui.QImage | None = None
        self._looks = arranger.every(self, LOOK, D.LOOKS_MS["scriptpath"], self.look)
        self._watches = True  # it looks by itself where the mouse is (``watch``)
        self.control.strip.changed.connect(self._changed)
        for part in (self, self.options):
            display.lead_from(part, asks=False)
            display.fronts.append(part)
        display.keep_off.append(self.where)
        display.keep_off.append(self._options_at)
        display.kept_free.append(self._opens_at)
        if display.options is not None:
            display.options.watch(self._picked)
            self.wear()
        self.hide()

    def _folds(self) -> F.Folds:
        d = self.describes
        rests = T.RESTS if d.opens_after_resting is None else d.opens_after_resting
        return F.Folds(rests, T.LEAVES if d.goes_back_after is None else d.goes_back_after)

    def _see_through(self) -> T.SeeThrough:
        return T.SeeThrough(self.folds.rests, self.folds.leaves)

    # ---- the one door --------------------------------------------------------------------------
    @property
    def level(self) -> str:
        """How much of it shows: hidden, the strip, or open (while it unfolds: what it will be)."""
        if not self.isVisible():
            return W.HIDDEN
        opening = self._unfolding_to if arranger.running(self, UNFOLD) else self.unfolded
        return W.OPEN if opening else W.STRIP

    def op(self, op: Mapping[str, Any], strict: bool = False) -> bool:
        """What it is asked, as a desk's op (``graphkit_core.mwidget.asks.read_float``):

        - ``{"op": "show", "to": "strip"}``: in the window, as it starts or as the person pinned it;
          asked while it is open, it folds. ``"open"``: open until it is folded. ``"hidden"``: away.
        - ``{"op": "place", "to": [0.2, 1.0]}``: its share of the room, from the left and the top.
        - ``{"op": "zoom", "to": 1.2}`` and ``{"op": "show through", "to": 0.4}``.
        - ``{"op": "reset"}``: its place, its zoom and how much shows through as they begin.

        Each says who it is ``by`` (the hand unless said). A script's ask counts as the person's,
        who runs the script (D90). What the person set is not changed by an agent: nothing moves
        then, and a quiet line offers to allow it. False: it was not done (``strict``: raises)."""
        try:
            if op.get("op") == asks.RESET:
                if set(op) - {"op", "by"}:
                    raise LayoutError("reset: takes nothing but who it is by")
                self._reset(asks.who(op), op)
            else:
                self._do(asks.read_float(NAME, self.describes, op), op)
        except LayoutError as err:
            if isinstance(err, Refused):
                say_refused(self.display.window, err, lambda op=err.allowed: self.op(op))
            if strict:
                raise
            return False
        return True

    def _do(self, ask: Ask, op: Mapping[str, Any]) -> None:
        was, self._by = self._by, ask.by
        try:
            if ask.verb == W.SHOW:
                self._show(ask.to, ask.by, op)
            elif ask.verb == W.PLACE:
                if self._may(ask, self.floats.share, op):
                    self._put(ask.to)
                    self._say(W.MOVED)
            elif ask.verb == W.ZOOM_TO:
                if self._may(ask, self.floats.scale, op):
                    self._zoom(ask.to)
                    self._say(W.RESIZED)
            elif self._may(ask, self._clearness(), op):
                self._clear_to(ask.to)
                self._say(W.CHANGED, W.SHOWN_THROUGH)
        finally:
            self._by = was

    def _counted(self, by: str) -> str:
        """A script's ask counts as the person's, who runs the script (D90)."""
        return W.HAND if by == W.SCRIPT else by

    def _may(self, ask: Ask, now: object, op: Mapping[str, Any]) -> bool:
        """Whether there is something to do: raises ``Refused`` if it is not theirs to change.
        What the person sets is theirs until they ask again."""
        said = self.door.ask(replace(ask, target=SELF, by=self._counted(ask.by)), now)
        if said is not None:
            raise Refused(replace(said, target=NAME), dict(op), TITLE)
        return ask.to != now

    def _say(self, what: str, term: str = "") -> None:
        tell(Event(what, NAME, self._by, term=term), self)

    def _show(self, to: str, by: str, op: Mapping[str, Any] | None = None) -> None:
        """This much of it, asked for by ``by``. The pin is the person's, until they let it go:
        an agent does not fold or hide what they pinned open."""
        counted, now = self._counted(by), self.level
        if by != W.RULE:
            tell(Event(W.ASKED, NAME, by), self)  # also when it shows already
        if to != now and (why := refusal(self.door.values.get(SELF, W.SHOWING), counted)):
            if by == W.RULE:  # what the pointer does never undoes what the person set
                return
            said = Said(W.REFUSED, NAME, why, Verb(W.SHOW, NAME, to))
            raise Refused(said, dict(op or {}), TITLE)
        if to == W.HIDDEN:
            self._turn(False)
        elif not self.isVisible():  # not in the window yet
            if not self.on:
                self._turn(True)  # as it starts, or as the person pinned it
            if to == W.OPEN and by != W.RULE:
                self.pin(True)
        elif by == W.RULE:
            self._unfold(to == W.OPEN)
        else:
            self.pin(to == W.OPEN)
        self._note()

    def _note(self) -> None:
        """Who holds how much of it shows: the person, while they have it pinned open."""
        level = self.level
        pinned = level == W.OPEN and self.floats.pinned
        self.door.values.put(
            SELF, W.SHOWING, left_by(level, W.HAND, W.LET_GO) if pinned else Value(level)
        )

    def _levelled(self) -> None:
        """Its level is told when it has changed: it opened, or it closed."""
        level = self.level
        if level != self._told:
            what = W.OPENED if W.above(level, self._told) else W.CLOSED
            self._told = level
            tell(Event(what, NAME, self._by), self)

    def _done(self) -> None:
        """The person is done with the script, which can be taken up again: the host leaves it."""
        tell(Event(W.STOPPED, NAME, W.HAND, "pointer"), self)

    def over(self) -> None:
        """The script is over, or was left: the next one begins without the scriptpath, until it
        is asked for again. The pin is kept for then."""
        self._turn(False)
        self._note()

    # ---- what it shows -------------------------------------------------------------------------
    def _turn(self, on: bool) -> None:
        self.on = on
        self.follow()

    def follow(self) -> None:
        """Look again at which script runs."""
        track = self.find() if self.on else None
        self.control.show_track(track)
        self._changed()

    def _changed(self) -> None:
        track = self.control.strip.track
        strip = track.strip() if track is not None else None
        wanted = strip is not None and not strip.ended
        if strip is not None:
            self.control.title.setText(strip.title)
            self.folded.show_strip(strip)
        if wanted == self.isVisible():
            return
        self.setVisible(wanted)
        if wanted:
            self.folds = self._folds()
            self._unfold(self.floats.pinned, at_once=True)
            self.place()
            self._watch()
            self.display.raise_parts()
        else:
            self._looks.stop()
            self.state = self._see_through()
            self._to(0.0, at_once=True)
            self._behind_boxes(False)
            self.options.hide()
        self.display.room_changed()
        self._note()
        self._levelled()

    def watch(self, on: bool) -> None:
        """Whether it looks by itself, many times a second, at where the mouse is and at what it
        covers. Off: whoever tries it out looks by ``look`` and ``settle``."""
        self._watches = on
        self._watch()

    def _watch(self) -> None:
        if self._watches and self.isVisible():
            self._looks.start()
        else:
            self._looks.stop()

    def wear(self) -> None:
        """The look as the person set it (``settings.LOOK``): the same as the speaking box's."""
        choices = self.display.options
        look = choices.now(S.LOOK.name) if S.LOOK.name in choices.spreads else S.LOOK.first
        if look != self.control.look:
            self.control.set_look(look)
            self.folded.wear()

    def set_font(self, font: QtGui.QFont) -> None:
        self._base = QtGui.QFont(font)
        own = QtGui.QFont(font)
        share = self.register["text"] * self.floats.scale
        own.setPointSizeF(max(QtGui.QFontInfo(font).pointSizeF() * share, 6.0))
        self.setFont(own)
        self.control.set_font(own)
        self.folded.set_font(own)
        fit_icon(self.icon, own)
        self.place()

    # ---- where it is ---------------------------------------------------------------------------
    def where(self) -> QtCore.QRect | None:
        return self.geometry() if self.isVisible() else None

    def _opens_at(self) -> QtCore.QRect | None:
        return self._opened if self.isVisible() else None

    def place(self) -> None:
        window = self.display.window
        gap = D.SPACE[1]
        room = room_above(window).adjusted(gap, gap, -gap, -gap)
        wide = min(self.register["wide"] * self.fontMetrics().height(), room.width())
        self.control.strip.moves.setMinimumWidth(0)
        air = 2 * self.inside.layout().contentsMargins().left()
        self.folded.layout().invalidate()  # a smaller font is else not seen
        self.folded.layout().activate()
        high = self._high(wide - air) + air
        size = QtCore.QSize(wide, min(high, room.height()))
        bar = self.folded.sizeHint()
        bar = bar.width() + air, bar.height() + air
        self._room = plain(room)
        home = drawn(self.floats.at(self._room, (size.width(), size.height()), self._begins(size)))
        cards = (
            []
            if self.floats.share is not None
            else [
                plain(QtCore.QRect(c.mapTo(window, QtCore.QPoint(0, 0)), c.size()))
                for kind in (FloatingCard, MWidgetCardBody)
                for c in window.findChildren(kind)
                if c.isVisible() and c.window() is window
            ]
        )
        opened = clear_place(plain(room), plain(home), cards) if cards else plain(home)
        share = self.floats.share or (0.0, 1.0)
        self._opened = drawn(opened)
        self._bar = drawn(F.folded_in(opened, bar, share, plain(room)))
        at = self._opened if self.unfolded else self._bar
        if at != self.geometry():
            by = at.topLeft() - self.pos()
            self.setGeometry(at)
            self._looked = -1.0
            self._shape()
            if self.options.isVisible():
                if self._drags:
                    self.options.shift(by)
                else:
                    self._fold_out()

    def _high(self, wide: int) -> int:
        """How high the control is at this width. It may be hidden: then Qt does not fit it."""
        control, strip = self.control, self.control.strip
        control.resize(wide, control.height())
        for again in (False, True):
            for part in (strip.box, strip.moves, strip, control):
                part.layout().invalidate()
            for part in (control, strip, strip.moves, strip.box):
                part.layout().activate()
            if not again:
                strip._fit()
        return control.sizeHint().height()

    def _begins(self, size: QtCore.QSize) -> tuple[float, float]:
        """At the bottom left of what it begins beside (the graph)."""
        port = self.display.where(self.register["beside"])
        left = 0.0
        if port is not None:
            x = port.x() + D.SPACE[1]
            left = (x - self._room.x) / max(self._room.width - size.width(), 1)
        return min(max(left, 0.0), 1.0), 1.0

    # ---- the bar and the whole of it (D107) ----------------------------------------------------
    def pin(self, on: bool) -> None:
        """The person wants it open until they fold it; or it folds now."""
        if not on:
            self.folds.fold()
            self.options.hide()
        if on != self.floats.pinned:
            self._keep(replace(self.floats, pinned=on))
            self._note()  # the pin is the person's until they let it go; then the rule may fold it
            self._say(W.CHANGED, "pin")
        self._show_pin()
        self.look()

    def _show_pin(self) -> None:
        for icon in (self.icon, self.folded.icon):
            icon.setChecked(self.floats.pinned)

    def _unfold(self, on: bool, at_once: bool = False) -> None:
        """Show the whole of it, or the bar. It grows out of the bar, and back into it."""
        self._show_pin()
        runs = arranger.running(self, UNFOLD)
        aim = self._unfolding_to if runs else self.unfolded
        if on == aim and not at_once:
            return
        now = arranger.share(self, UNFOLD) if runs else float(self.unfolded)
        arranger.cancel(self, UNFOLD)
        if at_once or self.display.glide_ms <= 0 or not arranger.motion_ms(self):
            self._show_whole(on)
            self._levelled()
            return
        self._unfolding_to = on
        ms = D.LENGTHS_MS["scriptpath unfolds"]
        arranger.run(
            self,
            UNFOLD,
            ms,
            lambda _much: self._shape(),
            self._unfolding_ended,
            how=arranger.SLOWING,
            start=now,
            to=float(on),
        )
        self._show_whole(True)
        self._levelled()

    def _show_whole(self, on: bool) -> None:
        self.unfolded = on
        self.control.setVisible(on)
        self.folded.setVisible(not on)
        self.place()
        self._shape()
        if self.through:
            self._look_behind()
        if self.isVisible():
            self.display.dim_again()  # the rest is not dimmed where it is
            if on:
                self._make_room()

    def _make_room(self) -> None:
        """What had to stand where it opens goes from there."""
        parts = self.display.box_parts()
        if any(p.isVisible() and p.geometry().intersects(self.geometry()) for p in parts):
            self.display.room_changed()

    def _unfolding_ended(self) -> None:
        if not self._unfolding_to:
            self._show_whole(False)
        self._shape()

    def _shape(self) -> None:
        """So much of it is seen: without the boxes that are in front of it, and as far as it is
        unfolded."""
        whole = QtGui.QRegion(self.rect())
        seen = self._cut if self._cut is not None else whole
        if (much := arranger.share(self, UNFOLD)) is not None:
            bar = self._bar.translated(-self.pos())
            a, b = QtCore.QRectF(bar), QtCore.QRectF(self.rect())
            part = QtCore.QRectF(
                a.topLeft() + (b.topLeft() - a.topLeft()) * much,
                a.bottomRight() + (b.bottomRight() - a.bottomRight()) * much,
            )
            seen = seen & QtGui.QRegion(part.toAlignedRect())
        if seen == whole:
            self.clearMask()
        else:
            self.setMask(seen)

    # ---- the mouse moves of all that floats: each an ask by the hand ----------------------------
    def _keep(self, floats: F.Floating) -> None:
        self.floats = floats

    @staticmethod
    def _held(event) -> dict[str, bool]:
        mods, held = event.modifiers(), Qt.KeyboardModifier
        return {
            "ctrl": bool(mods & held.ControlModifier),
            "alt": bool(mods & held.AltModifier),
            "shift": bool(mods & held.ShiftModifier),
        }

    def mousePressEvent(self, event) -> None:  # noqa: N802 - Qt override
        names = {Qt.MouseButton.LeftButton: F.LEFT, Qt.MouseButton.RightButton: F.RIGHT}
        what = F.press(names.get(event.button(), ""), **self._held(event))
        if what == F.OPTIONS:
            self.turn_options()
        elif what == F.MOVE and not self._on_a_step(event.position().toPoint()):
            self._drag = event.globalPosition().toPoint(), self.pos()
        event.accept()

    def _on_a_step(self, spot: QtCore.QPoint) -> bool:
        line = self.control.strip.line
        here = line.mapFrom(self, spot)
        return line.rect().contains(here) and bool(line.step_at(here))

    def mouseMoveEvent(self, event) -> None:  # noqa: N802 - Qt override
        if self._drag is None or not event.buttons() & Qt.MouseButton.LeftButton:
            return
        began, was = self._drag
        way = event.globalPosition().toPoint() - began
        self._drags = self._drags or way.manhattanLength() >= F.DRAGS
        if self._drags:  # under the hand: it is told and kept once, when they let go
            to = plain(QtCore.QRect(was + way, self.size()))
            share = self.floats.moved(self._room, to).share
            self.door.ask(Ask(W.PLACE, SELF, share), self.floats.share)
            self._put(share)

    def mouseReleaseEvent(self, _event) -> None:  # noqa: N802 - Qt override
        was, moved = self._drag, self._drags
        self._drag, self._drags = None, False
        if moved:
            tell(Event(W.MOVED, NAME, W.HAND, "pointer"), self)
            if self.options.isVisible():
                self._fold_out()
            self.display.room_changed()
        elif was is not None and not self.floats.pinned:
            self.op({"op": W.SHOW, "to": W.OPEN})

    def wheelEvent(self, event) -> None:  # noqa: N802 - Qt override
        what = F.wheel(**self._held(event))
        event.accept()
        if not what:
            return
        turn = event.angleDelta()
        self._turned += turn.y() or turn.x()  # with Alt some desktops turn it on its side
        steps = int(self._turned / NOTCH)
        self._turned -= steps * NOTCH
        if what == F.SCALE:
            self.scale(steps)
        else:
            self.clearer(steps)
            self._alt_is_used(event)

    def _alt_is_used(self, event) -> None:
        """A menu bar takes Alt alone for its own. A move of the mouse tells it otherwise, the
        wheel does not."""
        moved = QtGui.QMouseEvent(
            QtCore.QEvent.Type.MouseMove,
            event.position(),
            event.globalPosition(),
            Qt.MouseButton.NoButton,
            Qt.MouseButton.NoButton,
            event.modifiers(),
        )
        QtWidgets.QApplication.sendEvent(self, moved)

    def scale(self, steps: int) -> None:
        """The wheel with Ctrl, so many notches: an ask for another zoom, by the hand."""
        self.op({"op": W.ZOOM_TO, "to": self.floats.scaled(steps).scale})

    def clearer(self, steps: int) -> None:
        """The wheel with Alt: an ask for more or less to show through, by the hand."""
        if steps:
            depth = self._depth()
            to = self.floats.clearer(depth, T.THROUGH[depth], steps).clear_in(depth, 0.0)
            self.op({"op": W.SHOW_THROUGH, "to": to})
            self._tuned = self.clock()
            self.look()

    def _put(self, share: tuple[float, float]) -> None:
        self._keep(replace(self.floats, share=share))
        self.place()

    def _zoom(self, scale: float) -> None:
        self._keep(replace(self.floats, scale=scale))
        if self._base is not None:
            self.set_font(self._base)
        self.display.room_changed()

    def _clearness(self) -> float:
        """How much shows through as it is set for what it does in the way now."""
        depth = self._depth()
        return self.floats.clear_in(depth, T.THROUGH[depth])

    def _clear_to(self, much: float) -> None:
        clear = {**dict(self.floats.clear), self._depth(): much}
        self._keep(replace(self.floats, clear=tuple(clear.items())))

    def restore(self, kept: object) -> None:
        """As the host kept it (``floats.to_json()``). What the person had set is theirs again."""
        self.floats = F.Floating.from_json(kept)
        for verb, kept_ in (
            (W.PLACE, self.floats.share),
            (W.ZOOM_TO, None if self.floats.scale == 1.0 else self.floats.scale),
            (W.SHOW_THROUGH, dict(self.floats.clear) or None),
        ):
            self.door.release(SELF, verb, W.ASKED_AGAIN)
            if kept_ is not None:
                self.door.ask(Ask(verb, SELF, kept_), None)
        if not self.floats.pinned:
            self.folds.fold()
        if self._base is not None:
            self.set_font(self._base)
        self._note()

    def _reset(self, by: str, op: Mapping[str, Any]) -> None:
        """Its place, its zoom and how much shows through as they begin, and folded."""
        counted = self._counted(by)
        for verb in (W.PLACE, W.ZOOM_TO, W.SHOW_THROUGH, W.SHOW):
            if why := refusal(self.door.values.get(SELF, W.SETS[verb]), counted):
                raise Refused(Said(W.REFUSED, NAME, why, Verb(asks.RESET, NAME)), dict(op), TITLE)
        was, self._by = self._by, by
        try:
            for verb in (W.PLACE, W.ZOOM_TO, W.SHOW_THROUGH):
                self.door.release(SELF, verb, W.ASKED_AGAIN)
            self._keep(F.Floating())
            self._note()
            self._tuned = -TUNES
            if self._base is not None:
                self.set_font(self._base)
            self.pin(False)
            self.display.room_changed()
            if self.isVisible():
                self.look()
            self._note()
            self._say(W.CHANGED, asks.RESET)
        finally:
            self._by = was

    # ---- its options ---------------------------------------------------------------------------
    def turn_options(self) -> None:
        choices = self.display.options
        if self.options.isVisible() or choices is None:
            self.options.hide()
            return
        names = [s.name for s in S.OF_THE_SCRIPTPATH if s.name in choices.spreads]
        font = self._base or self.font()
        self.options.fill(names, choices, moves=False, font=font, rounds=False, resets=True)
        self._fold_out()

    def _fold_out(self) -> None:
        box = plain(self.geometry())
        size = self.options.size().width(), self.options.size().height()
        inside, edge = self.options.inside.size(), 2 * D.BORDER["thick"]
        size = inside.width() + edge, inside.height() + edge
        at = beside(box, size, self.display.measure(None), None)
        ms = FOLDS_MS if self.display.glide_ms > 0 and not self.options.isVisible() else 0
        self.options.unfold(drawn(at), drawn(box), ms)
        self.options.raise_()

    def _options_at(self) -> QtCore.QRect | None:
        return self.options.geometry() if self.options.isVisible() else None

    def _compare(self, name: str) -> None:
        """The pick before, for a moment, and then this one again."""
        self._compared()
        self.showing.choices = self.display.options
        if self.showing.compare(name) == HOLD:
            arranger.later(self, COMPARED, round(1000 * HOLDS), self._compared)

    def _compared(self) -> None:
        arranger.cancel(self, COMPARED)
        self.showing.end()

    # ---- in the way ----------------------------------------------------------------------------
    def look(self) -> None:
        """How it is now: what it covers, and where the mouse is."""
        now = self.clock()
        if self._looked < 0 or now - self._looked >= D.LOOKS_MS["scriptpath covers"] / 1000:
            self._looked = now
            self.place()
            self._covers = self._in_the_way()
            if self.through:
                self._look_behind()
        mouse, depth = self.mouse(), self._depth()
        self._look_at_the_fold(self.display.window.mapFromGlobal(mouse), now)
        spot = self.mapFromGlobal(mouse)
        seen = self.rect().contains(spot) and (self._cut is None or self._cut.contains(spot))
        here = (spot.x(), spot.y()) if seen else None
        covers = self._covers and depth != T.FRONT
        on = self.state.follow(covers, here, now)
        self._behind_boxes(on and depth == T.BEHIND)
        gives = on and depth == T.GIVES and self.unfolded  # the bar takes its clicks at once
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, gives)
        clear = on or depth == T.FRONT or now - self._tuned < TUNES
        self._to(self.floats.clear_in(depth, T.THROUGH[depth]) if clear else 0.0)

    def _look_at_the_fold(self, spot: QtCore.QPoint, now: float) -> None:
        """Whether it is open now. ``spot``: the mouse, in the window. What the resting pointer
        does, and the mouse that has left, is the rule's."""
        inside = self.geometry().contains(spot)
        if self.folds.open:  # it may be lower than the bar was: there the mouse is on it too
            inside = inside or self._bar.contains(spot)
        elif inside and "buttons" in self.describes.not_resting_on:
            inside = not self.folded.on_a_button(self.folded.mapFrom(self.display.window, spot))
        held = self._drag is not None or self.options.isVisible()
        if self._drag is not None and not self.folds.open:
            return  # a bar that is dragged stays one
        at = (spot.x(), spot.y()) if inside else None
        open_ = self.folds.follow(at, now, self.floats.pinned, held)
        self._show(W.OPEN if open_ else W.STRIP, W.RULE)

    def _behind_boxes(self, on: bool) -> None:
        """The boxes of the graph are cut out of it, so that they are in front."""
        cut = None
        if on:
            cut = QtGui.QRegion(self.rect())
            for node in self.display.nodes():
                if node.intersects(self.geometry()):
                    cut -= node.translated(-self.pos())
        if cut == self._cut:
            return
        self._cut = cut
        self._shape()

    def _depth(self) -> str:
        """What it does while it is in the way: the person's setting, else what it declares."""
        choices = self.display.options
        if choices is not None and T.DEPTH.name in choices.spreads:
            return choices.now(T.DEPTH.name)
        return T.IN_THE_WAY.get(self.describes.in_the_way, T.DEPTH.first)

    def _in_the_way(self) -> bool:
        d = self.display
        if d.speaks_of(self):
            return False  # it is what is spoken of
        return T.in_the_way(plain(self.geometry()), d.measure(d.spoken_of))

    def _picked(self, name: str) -> None:
        if name not in [s.name for s in S.OF_THE_SCRIPTPATH]:
            return
        if self.options.isVisible():
            self.options.mark()
        if name == S.LOOK.name:
            self.wear()
            return
        if self.isVisible():
            self.state = self._see_through()  # one sees it at once, wherever the mouse is
            self._looked = -1.0
            self.look()
            self.update()

    def _to(self, much: float, at_once: bool = False) -> None:
        going = arranger.running(self, FADE)
        aim = arranger.aim(self, FADE) if going else self.through
        if much == aim and not at_once:
            return
        arranger.cancel(self, FADE)
        if much and self._behind is None:
            self._look_behind()
        if at_once or self.display.glide_ms <= 0:
            self._faded(much)
            return
        ms = D.LENGTHS_MS["scriptpath fades"]
        arranger.run(self, FADE, ms, self._faded, start=float(self.through), to=float(much))

    def _faded(self, much) -> None:
        self.through = float(much)
        self._clear.setEnabled(self.through > 0)
        self._clear.setOpacity(1 - self.through)
        if not self.through:
            self._behind = None
        self.update()

    def settle(self) -> None:
        """At once as it will be (a picture is wanted)."""
        self.options.settle()
        self._looked = -1.0
        self.look()
        if arranger.running(self, UNFOLD):
            arranger.cancel(self, UNFOLD)
            self._show_whole(self._unfolding_to)
        arranger.finish(self, FADE)

    def _look_behind(self) -> None:
        """A blurred picture of the graph where the panel is."""
        image = QtGui.QImage(self.size(), QtGui.QImage.Format.Format_RGB32)
        image.fill(QtGui.QColor(ground(scheme_at())))
        found = self.display.graph_picture(self.geometry())
        if found is not None:
            p = QtGui.QPainter(image)
            p.drawPixmap(*found)
            p.end()
        how = Qt.TransformationMode.SmoothTransformation
        keep = Qt.AspectRatioMode.IgnoreAspectRatio
        small = image.scaled(self.size() / COARSE, keep, how)
        self._behind = small.scaled(self.size() / (COARSE // 4), keep, how)
        self.update()

    def paintEvent(self, _event) -> None:  # noqa: N802 - Qt override
        if not self.through or self._behind is None:
            return
        p = QtGui.QPainter(self)
        p.setRenderHints(
            QtGui.QPainter.RenderHint.Antialiasing | QtGui.QPainter.RenderHint.SmoothPixmapTransform
        )
        card = QtGui.QPainterPath()
        at = QtCore.QRectF((self.control if self.unfolded else self.folded).geometry())
        card.addRoundedRect(at, D.RADII["xlarge"], D.RADII["xlarge"])
        p.setClipPath(card)
        p.fillPath(card, QtGui.QColor(shade(scheme_at())))
        p.drawImage(QtCore.QRectF(self.rect()), self._behind)
        p.end()


__all__ = ["NAME", "PathPanel"]
