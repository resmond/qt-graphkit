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
from graphkit_core.components.levels import ROOM, Shown, level_of
from graphkit_core.components.values import left_by
from graphkit_core.mwidget import LayoutError, Refused, asks
from graphkit_core.space import Attention, Plan, Rect, decide, largest_beside, may_move

from qt_graphkit._qt import Qt, QtCore, QtGui, QtWidgets
from qt_graphkit.widgets.guide import typed_into
from qt_graphkit.widgets.overlays import MARGIN, FloatingCard, _port
from qt_graphkit.widgets.refused import say_refused

GRAPH = "graph"
MOVE_MS = 160
AGAIN_MS = 120  # until it is tried again, when nothing may move now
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
    by_hand: bool = False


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
        self._moves: dict[str, QtCore.QVariantAnimation] = {}
        self._pressed = ""  # the panel the mouse went down in
        self._press = 0  # when that was
        self._acts = 0
        self._key = float("-inf")  # when a key last went to a box for typing
        self._due = QtCore.QTimer(self)
        self._due.setSingleShot(True)
        self._due.timeout.connect(self._round)
        self._glide = False  # whether the round that is due shows its movement
        self.view = graph.sync.node_graph.viewer()
        display.folded = self._folded_name
        display.pointed.connect(self._pointed)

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
        app = QtWidgets.QApplication.instance()
        if on:
            app.installEventFilter(self)
            for name, p in self._panels.items():
                title = f"The folded panel {p.title}: shows it again"
                self.display.add(f"strip.{name}", title, p.strip, safe=True)
        else:
            app.removeEventFilter(self)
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
            panel.card, panel.by_hand = card, False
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
                panel.by_hand = True
                self._stop(name)
                card.keep_grant()
                self.forms.pop(name, None)
                self.refresh()

    def _leave(self, name: str) -> None:
        """The panel's card goes out of the plan, to its own place."""
        panel = self._panels[name]
        panel.strip.hide()
        self.forms.pop(name, None)
        if panel.card is not None:
            panel.card.by_hand.disconnect(self._by_hand)
            self._move(name, panel.card, None)
        panel.card, panel.by_hand = None, False

    def strip_size(self, name: str) -> tuple[int, int]:
        panel = self._panels[name]
        return Strip.size_for(panel.title, (panel.card or self.graph).font())

    def refresh(self, glide: bool = True) -> None:
        """Something that counts changed: the window's or the text's size, what is open."""
        if self.on and self.attention.focus:
            self._glide = glide
            self._due.start(0)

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
            self._acts += 1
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
        self._acts += 1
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

    def _pointed(self, widget: QtWidgets.QWidget | None) -> None:
        """A guide points into a panel: the person runs the guide, so it leads."""
        if name := self._at(widget):
            self.focus(name, W.SCRIPT)

    def _folded_name(self, widget: QtWidgets.QWidget) -> str:
        """For the guide: the target that unfolds the panel ``widget`` is in."""
        name = self._at(widget)
        return f"strip.{name}" if self.forms.get(name) == "strip" else ""

    def _by_hand(self) -> None:
        """The person moved or resized a panel: it is theirs until it closes."""
        for name, panel in self._panels.items():
            if self.on and panel.card is self.sender():
                panel.by_hand = True
                self._stop(name)
                self.forms.pop(name, None)
                self.refresh()

    def eventFilter(self, obj, event) -> bool:  # noqa: N802 - Qt override
        kind, types = event.type(), QtCore.QEvent.Type
        if kind == types.MouseButtonPress and isinstance(obj, QtWidgets.QWidget):
            if event.timestamp() != self._press or not self._pressed:  # the innermost gets it first
                self._press, self._pressed = event.timestamp(), self._at(obj)
            for moving in self._moves.values():
                moving.pause()
        elif kind == types.MouseButtonRelease and isinstance(obj, QtWidgets.QWidget):
            for moving in self._moves.values():
                moving.resume()
            name, self._pressed, acts = self._pressed, "", self._acts
            if name:  # after the click has done its own work, which may open another panel
                QtCore.QTimer.singleShot(0, self, lambda: self._clicked(name, acts))
        elif kind == types.KeyPress and isinstance(obj, QtWidgets.QWidget) and typed_into(obj):
            self._key = time.monotonic()
        elif kind == types.Resize and obj is self.view:
            self.refresh(glide=False)
        return False

    def _clicked(self, name: str, acts: int) -> None:
        if acts == self._acts:
            self.focus(name)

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
        typing = QtWidgets.QApplication.focusWidget()
        if not may_move(
            QtWidgets.QApplication.mouseButtons() != Qt.MouseButton.NoButton,
            typing is not None and typed_into(typing),
            time.monotonic() - self._key,
        ):
            self._due.start(AGAIN_MS)
            return
        here = {n: p.card for n, p in self._panels.items() if p.card is not None}
        mine = [n for n in here if not (self._panels[n].by_hand or self._panels[n].held(here[n]))]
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
                self._move(name, card, None)
                if not card.isHidden():
                    panel.folded(True)
                    card.hide()
            elif at is not None:
                rect = QtCore.QRect(area.left() + at.x, area.top() + at.y, at.width, at.height)
                parent = card.parentWidget()
                rect.moveTopLeft(parent.mapFromGlobal(self.graph.mapToGlobal(rect.topLeft())))
                self._unfold(panel, card)
                self._move(name, card, rect, self._glide)
            panel.strip.setVisible(folded)
            panel.strip.raise_()
        self.display.raise_parts()

    def _in_graph(self, card: FloatingCard) -> QtCore.QRect:
        at = self.graph.mapFromGlobal(card.mapToGlobal(QtCore.QPoint(0, 0)))
        return QtCore.QRect(at, card.size())

    @staticmethod
    def _unfold(panel: _Panel, card: FloatingCard) -> None:
        if card.isHidden():
            panel.folded(False)
            card.show()

    def _move(
        self, name: str, card: FloatingCard, rect: QtCore.QRect | None, glide: bool = False
    ) -> None:
        """``card`` to ``rect`` (None: to its own place), seen moving if it may."""
        self._stop(name)
        start = card.geometry()
        card.grant(rect)
        end = card.geometry()
        if not glide or self.move_ms <= 0 or start == end or not card.isVisible():
            return
        card.setGeometry(start)
        moving = self._moves[name] = QtCore.QVariantAnimation(self)
        moving.setDuration(self.move_ms)
        moving.setStartValue(start)
        moving.setEndValue(end)
        moving.setEasingCurve(QtCore.QEasingCurve.Type.InOutCubic)
        moving.valueChanged.connect(card.setGeometry)
        moving.finished.connect(lambda: self._moves.pop(name, None))
        moving.start()

    def _stop(self, name: str) -> None:
        if (moving := self._moves.pop(name, None)) is not None:
            moving.stop()

    def _rest(self) -> None:
        """The focus ended: the person's own arrangement again."""
        self.door.release(ROOM, W.SHOW, W.WORK_MOVES_ON)
        self._due.stop()
        self.attention.focus = ""
        self.forms = {}
        for name, panel in self._panels.items():
            panel.strip.hide()
            card = panel.card
            if card is not None and not panel.by_hand:
                self._unfold(panel, card)
                self._move(name, card, None, glide=self.on)
        self.display.raise_parts()


__all__ = ["GRAPH", "MakeRoom", "Strip"]
