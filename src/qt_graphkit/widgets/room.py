"""Room for what is in focus (D43): the panels over a graph give way to the one that matters now,
and come back afterwards. Who gets what is ``graphkit_core.space``; this says when, and does it.

``MakeRoom`` looks after floating panels (``FloatingCard``) and the graph under them. A host brings
the data: the plan for the panels that are open now, with their forms.

    room = MakeRoom(graph_widget, display, plan)
    room.add("lenses", "Lenses")
    room.set_on(True)
    room.opened("lenses", card)                # and room.closed("lenses")

- **The focus is an act:** a click in a panel or on the graph, a panel opened, a strip pressed, the
  guide's pointer arriving. A mouse passing over changes nothing.
- **A folded panel** stands on a strip along the left edge, as a button with its name
  that unfolds it. The graph is the ground: it gets what the others leave free.
- **What the person moves, resizes or pins** is theirs: it keeps its place until it is closed, and
  the rest share the room beside it. So does what is ``held`` (a comment is being written there).
- **Nothing moves** under a pressed mouse, nor for a moment after a key in a box for typing.
- **Off** (and when the panel in focus closes) everything goes back to where it was.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from graphkit_core.components import words as W
from graphkit_core.components.door import Ask, Door
from graphkit_core.components.events import Event
from graphkit_core.components.levels import ROOM, Shown, level_of
from graphkit_core.components.values import left_by
from graphkit_core.mwidget import LayoutError, Refused, asks
from graphkit_core.mwidget import design as D
from graphkit_core.space import Attention, Plan, Rect, decide, largest_beside

from qt_graphkit._qt import Qt, QtCore, QtGui, QtWidgets
from qt_graphkit.widgets.arranger import cancel, glide, halt, when_free
from qt_graphkit.widgets.channel import WAY_BACK, channel, same_window, tell, watch_hand
from qt_graphkit.widgets.guide import typed_into
from qt_graphkit.widgets.overlays import MARGIN, FloatingCard, _port
from qt_graphkit.widgets.refused import say_refused

GRAPH = "graph"
MOVE_MS = D.MOTION_MS["on"]  # the desk's (``MakeRoom.move_ms``; none: at once)
STRIP_LONG = 16  # em, at most


class Strip(QtWidgets.QAbstractButton):
    """A folded panel: its name, read from the bottom up."""

    def __init__(self, parent: QtWidgets.QWidget, text: str) -> None:
        super().__init__(parent)
        self.setText(text)
        self.setObjectName("folded-panel")
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    @staticmethod
    def size_for(text: str, font: QtGui.QFont) -> tuple[int, int]:
        metrics = QtGui.QFontMetrics(font)
        em = metrics.horizontalAdvance("M")
        high = min(metrics.horizontalAdvance(text), STRIP_LONG * em) + 2 * em
        return metrics.height() + 14, high

    def sizeHint(self) -> QtCore.QSize:  # noqa: N802 - Qt override
        return QtCore.QSize(*self.size_for(self.text(), self.font()))

    def paintEvent(self, _event) -> None:  # noqa: N802 - Qt override
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        colours, role = self.palette(), QtGui.QPalette.ColorRole
        lit = self.underMouse() or self.hasFocus()
        p.setPen(colours.color(role.Highlight if lit else role.Mid))
        p.setBrush(colours.color(role.Button))
        p.drawRoundedRect(QtCore.QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 7, 7)
        p.setPen(colours.color(role.ButtonText))
        p.translate(0, self.height())
        p.rotate(-90)
        em = self.fontMetrics().horizontalAdvance("M")
        room = QtCore.QRect(em // 2, 0, self.height() - em, self.width())
        text = self.fontMetrics().elidedText(
            self.text(), Qt.TextElideMode.ElideMiddle, room.width()
        )
        p.drawText(room, Qt.AlignmentFlag.AlignCenter, text)
        p.end()


@dataclass
class _Panel:
    title: str
    strip: Strip
    folded: Callable[[bool], None]
    held: Callable[[FloatingCard], bool]
    card: FloatingCard | None = None  # None: it is closed, or not over the graph


class MakeRoom(QtCore.QObject):
    def __init__(self, graph, display, plan: Callable[[Sequence[str]], Plan]) -> None:
        """``graph``: the ``GraphWidget``; ``display``: the window's ``GuideDisplay``; ``plan``:
        the plan for these panels (the graph's name is ``graph``)."""
        super().__init__(graph)
        self.graph, self.display, self.plan = graph, display, plan
        self.on = False
        self.move_ms = MOVE_MS
        self.attention = Attention()
        self.door = Door()  # who gave the panel in focus its room
        self.forms: dict[str, str] = {}  # as they are now
        self._panels: dict[str, _Panel] = {}
        self._key = float("-inf")  # when a key last went to a box for typing
        self._glide = False  # whether the round that is due shows its movement
        self.view = graph.sync.node_graph.viewer()
        self.view.installEventFilter(self)
        channel().told.connect(self._told)

    # ---- the host ------------------------------------------------------------------------------
    def add(
        self,
        name: str,
        title: str,
        *,
        folded: Callable[[bool], None] = lambda on: None,
        held: Callable[[FloatingCard], bool] = lambda card: False,
    ) -> None:
        """A panel of the plan. ``folded(on)`` is told when it folds and unfolds; ``held(card)``:
        whether it must stay as it is now."""
        strip = Strip(self.graph, title)
        strip.hide()
        strip.clicked.connect(lambda _=False: self.focus(name))
        self._panels[name] = _Panel(title, strip, folded, held)

    def set_on(self, on: bool) -> None:
        if on == self.on:
            return
        self.on = on
        watch_hand(self, on)
        if on:
            for name, p in self._panels.items():
                title = f"The folded panel {p.title}: shows it again"
                self.display.add(f"strip.{name}", title, p.strip, safe=True)
        else:
            for name in self._panels:
                self.display.remove(f"strip.{name}")
            self._rest()

    def showing(self, name: str) -> Shown:
        """How much of a panel shows now, in the one set of words; one that is not shared out (the
        person placed it, or nothing is in focus) is open."""
        if self._panels[name].card is None:
            return Shown(W.HIDDEN)
        form = self.forms.get(name)
        return level_of(ROOM, form) if form is not None else Shown(W.OPEN)

    def card(self, name: str) -> FloatingCard | None:
        """The card that shows the panel now (None: it is closed, or not over the graph)."""
        return self._panels[name].card

    def opened(self, name: str, card: FloatingCard, title: str = "") -> None:
        """``card`` shows the panel now, with ``title`` on its strip."""
        panel = self._panels[name]
        panel.title = title or panel.title
        if panel.card is not card:
            self._leave(name)
            panel.card = card
            card.by_hand.connect(self._by_hand)
        self.focus(name, W.RULE)

    def closed(self, name: str) -> None:
        if self._panels[name].card is None:
            return
        self._leave(name)
        if self.attention.closed(name):
            self._rest()
        else:
            self.refresh()

    def keep(self, card: FloatingCard) -> None:
        """The person wants ``card`` to stay where it is (they pinned it)."""
        for name, panel in self._panels.items():
            if self.on and panel.card is card:
                self._placed_by_hand(name)
                card.keep_grant()

    def _leave(self, name: str) -> None:
        """The panel's card goes out of the plan, to its own place."""
        panel = self._panels[name]
        panel.strip.hide()
        self.forms.pop(name, None)
        if panel.card is not None:
            panel.card.by_hand.disconnect(self._by_hand)
            self._mark_folded(panel.card, "")
            self._move(panel.card, None)
        panel.card = None
        self.door.release(name, W.STAND, W.ASKED_AGAIN)

    def strip_size(self, name: str) -> tuple[int, int]:
        panel = self._panels[name]
        return Strip.size_for(panel.title, (panel.card or self.graph).font())

    def refresh(self, glide: bool = True) -> None:
        """Something that counts changed: the window's or the text's size, what is open."""
        if self.on and self.attention.focus:
            self._glide = glide
            when_free(self, "round", self._round, self._typing)

    def _typing(self) -> tuple[bool, float]:
        box = QtWidgets.QApplication.focusWidget()
        return box is not None and typed_into(box), time.monotonic() - self._key

    def op(self, op: dict, strict: bool = False) -> bool:
        """What it is asked, as the desk is: ``{"op": "show", "panel": "code", "by": "agent"}``
        gives a panel (or the graph) the room. What the person works in keeps it until they work
        elsewhere: nothing moves then, and a quiet line offers to allow it (``strict``: raises)."""
        try:
            by, name = asks.who(op), op.get("panel")
            if op.get("op") != W.SHOW or set(op) - {"op", "panel", "by"}:
                raise LayoutError("the room takes show, with the panel that gets it")
            if name != GRAPH and (name not in self._panels or self._panels[name].card is None):
                raise LayoutError(f"no panel {name!r} is open here")
            if not self.on:
                raise LayoutError("no room is shared out now")
            now = self.attention.focus
            said = self.door.ask(Ask(W.SHOW, ROOM, name, by, W.WORK_MOVES_ON), now)
            if said is not None:
                title = "the graph" if now == GRAPH else self._panels[now].title
                raise Refused(said, op, title)
            self._focus(name)
        except LayoutError as err:
            if isinstance(err, Refused):
                say_refused(self.graph, err, lambda op=err.allowed: self.op(op))
            if strict:
                raise
            return False
        return True

    def focus(self, name: str, by: str = W.HAND) -> None:
        """An act: ``name`` matters now. ``by`` the person, unless it follows from something."""
        if not self.on or (name != GRAPH and self._panels[name].card is None):
            return
        until = W.WORK_MOVES_ON if by == W.HAND else ""
        self.door.values.put(ROOM, W.SHOWING, left_by(name, by, until))
        self._focus(name)

    def _focus(self, name: str) -> None:
        self.attention.act(name)
        self.refresh()

    # ---- the acts ------------------------------------------------------------------------------
    def _at(self, widget: QtWidgets.QWidget | None) -> str:
        """The panel ``widget`` is in."""
        if widget is None:
            return ""
        for name, panel in self._panels.items():
            card = panel.card
            if card is not None and (card is widget or card.isAncestorOf(widget)):
                return name
        return GRAPH if widget is self.view or widget is self.view.viewport() else ""

    def _told(self, event: Event, widget: QtWidgets.QWidget | None) -> None:
        """What happened in this window, and whether it is an act. A press on a panel's own
        controls is none: it closes, floats or shrinks the panel."""
        if self.on and event.what == W.KEY and typed_into(widget):
            self._key = time.monotonic()  # in any window: nothing moves behind a dialog either
        if not self.on or not same_window(widget, self.graph):
            return
        if event.what == W.ASKED:  # by any route: a folded panel that is asked for gets the room
            name = self._at(widget)
            if name and name != GRAPH and self.forms.get(name) == "strip":
                if event.by == W.HAND:
                    self.focus(name)
                else:
                    self.op({"op": W.SHOW, "panel": name, "by": event.by})
        elif event.what == W.PRESS:
            self.attention.pressed("" if event.control else self._at(widget))
        elif event.what == W.RELEASE:
            if name := self.attention.clicked():
                self.focus(name)
        elif event.what == W.ENTERS and event.by == W.SCRIPT and (name := self._at(widget)):
            self.focus(name, W.SCRIPT)  # a guide points there: the person runs it, so it leads

    def _by_hand(self) -> None:
        """The person moved or resized a panel."""
        for name, panel in self._panels.items():
            if self.on and panel.card is self.sender():
                self._placed_by_hand(name)

    def _placed_by_hand(self, name: str) -> None:
        """It is theirs until it closes; the others share the room beside it."""
        card = self._panels[name].card
        self.door.ask(Ask(W.STAND, name, W.FLOATING), "")
        halt(card)
        self.forms.pop(name, None)
        self._mark_folded(card, "")
        self.refresh()

    def _theirs(self, name: str) -> bool:
        return self.door.set_by(name, W.STAND) == W.HAND

    @staticmethod
    def _mark_folded(card: FloatingCard, strip: str) -> None:
        """What shows the card again, for the guide ("": it is not folded)."""
        card.setProperty(WAY_BACK, strip)

    def eventFilter(self, obj, event) -> bool:  # noqa: N802 - Qt override
        if obj is self.view and event.type() == QtCore.QEvent.Type.Resize:
            self.refresh(glide=False)
        return False

    # ---- a round -------------------------------------------------------------------------------
    def _room(self) -> QtCore.QRect:
        """What there is to share, in the graph widget's coordinates."""
        port = _port(self.graph.status, self.view)
        if self.graph.aside:  # its buttons are gone with it: all of the room (D47)
            return port.adjusted(MARGIN, MARGIN, -MARGIN, -MARGIN)
        right = self.graph.panel_buttons
        inset = right.width() + MARGIN if right.buttons else 0
        foot = self.graph.choices.reserved()
        return port.adjusted(MARGIN, MARGIN, -MARGIN - inset, -MARGIN - foot)

    def _round(self) -> None:
        if not self.on or not self.attention.focus:
            return
        here = {n: p.card for n, p in self._panels.items() if p.card is not None}
        mine = [n for n in here if not (self._theirs(n) or self._panels[n].held(here[n]))]
        if not mine:
            return
        area = self._room()
        room = Rect(0, 0, area.width(), area.height())
        for name in set(here) - set(mine):  # the rest stand beside what was placed by hand
            at = self._in_graph(here[name]).translated(-area.topLeft())
            taken = Rect(at.x(), at.y(), at.width(), at.height())
            part = largest_beside(Rect(0, 0, room.width, room.height), taken)
            room = Rect(room.x + part.x, room.y + part.y, part.width, part.height)
            area = QtCore.QRect(area.topLeft() + QtCore.QPoint(part.x, part.y), area.size())
        focus = self.attention.focus
        if focus != GRAPH and focus not in mine:
            focus = GRAPH  # it has its place already: the others get what is left
        got = decide(self.plan(mine), room.size, focus, self.forms)
        if got is None:  # not even the smallest forms fit: as it was
            return
        self.forms = {n: got.forms[n] for n in mine}
        for name in mine:
            panel, card = self._panels[name], here[name]
            at = got.places.get(name)
            folded = got.forms[name] == "strip"
            if folded:
                panel.strip.setText(panel.title)
                panel.strip.setToolTip(f"Show {panel.title} again")
                panel.strip.setFont(card.font())
                panel.strip.setGeometry(area.left() + at.x, area.top() + at.y, at.width, at.height)
                self._move(card, None)
                self._mark_folded(card, f"strip.{name}")
                if not card.isHidden():
                    panel.folded(True)
                    card.hide()
                    tell(Event(W.CLOSED, name, W.RULE), card)
            elif at is not None:
                rect = QtCore.QRect(area.left() + at.x, area.top() + at.y, at.width, at.height)
                parent = card.parentWidget()
                rect.moveTopLeft(parent.mapFromGlobal(self.graph.mapToGlobal(rect.topLeft())))
                self._unfold(name, card)
                self._move(card, rect, self._glide)
            panel.strip.setVisible(folded)
            panel.strip.raise_()
        self.display.raise_parts()

    def _in_graph(self, card: FloatingCard) -> QtCore.QRect:
        at = self.graph.mapFromGlobal(card.mapToGlobal(QtCore.QPoint(0, 0)))
        return QtCore.QRect(at, card.size())

    def _unfold(self, name: str, card: FloatingCard) -> None:
        self._mark_folded(card, "")
        if card.isHidden():
            self._panels[name].folded(False)
            card.show()
            tell(Event(W.OPENED, name, W.RULE), card)

    def _move(self, card: FloatingCard, rect: QtCore.QRect | None, seen: bool = False) -> None:
        """``card`` to ``rect`` (None: to its own place), seen moving if it may."""
        halt(card)
        start = card.geometry()
        card.grant(rect)
        end = card.geometry()
        if seen and self.move_ms > 0 and start != end and card.isVisible():
            card.setGeometry(start)
            glide(card, end)

    def _rest(self) -> None:
        """The focus ended: the person's own arrangement again."""
        self.door.release(ROOM, W.SHOW, W.WORK_MOVES_ON)
        cancel(self, "round")
        self.attention.focus = ""
        self.forms = {}
        for name, panel in self._panels.items():
            panel.strip.hide()
            card = panel.card
            if card is not None and not self._theirs(name):
                self._unfold(name, card)
                self._move(card, None, self.on)
        self.display.raise_parts()


__all__ = ["GRAPH", "MakeRoom", "Strip"]
