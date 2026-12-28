"""The engine that arranges components, joined to a window's desk (D90).

``Arranging`` keeps a ``graphkit_core.components.Engine`` over the desk's panels as they describe
themselves, tells it what happens in the window, and carries out what it gives through the desk's
door. The rules are the engine's operations; this only listens and does.

    arranging = Arranging(desk_view, ON_A_DESK, start_in="graph")
    arranging.work                       # the panel the person works in
    arranging.tell(Event("arrived", "console", "rule"))

- **What happens** comes through the one channel (``channel``): the person's hand while this
  listens, a panel asked for, opened, closed, moved. What a panel's own door has done is taken as
  it stands, with who set it (``Engine.put``); the engine is then told the event.
- **What the engine gives** is the rule's. It has gone by who set what, so the desk lets go of
  what the person set there (``Desk.release``) and the level is taken by the desk's own op.
  A level the desk does not have (a strip, away) is the room maker's, and left to it.
- **What must be said** (something waits; a change was refused to a script or an agent) is
  given to the host with the answer (``answered``); that something waits in a panel, and that it
  no longer does, also by ``waits``. That a rule left what the person set is not said.

Sections are described to the engine, but only panels are moved by it in this cut.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import replace

from graphkit_core.components import Answer, Engine, Event, Operation
from graphkit_core.components import words as W

from qt_graphkit._qt import QtCore, QtWidgets, Signal
from qt_graphkit.widgets.channel import COMPONENT, channel, same_window, watch_hand
from qt_graphkit.widgets.mpanels import MPanels

OPS = {W.HIDDEN: "hide", W.SMALL: "shrink", W.OPEN: "show", W.FULL: "show"}


class Arranging(QtCore.QObject):
    answered = Signal(object, object)  # the ``Event``, the engine's ``Answer`` to it
    # a panel that does not open for what arrives has something waiting (True), or no longer:
    # the host puts the sign on what shows the panel (its button)
    waits = Signal(str, bool)

    def __init__(
        self, desk_view: MPanels, operations: Iterable[Operation], start_in: str = ""
    ) -> None:
        super().__init__(desk_view)
        self.desk_view, self.desk = desk_view, desk_view.desk
        self.engine = Engine(self.desk.components(), start_in, operations)
        self.engine.begin()  # the work is where it starts; the levels are taken from the desk
        self.take()
        watch_hand(self, True)
        channel().told.connect(self._told)
        desk_view.changed.connect(self.take)

    # ---- what the host reads and tells ---------------------------------------------------------
    @property
    def work(self) -> str:
        """The panel the person works in ("": none yet)."""
        return self.engine.situation.work

    def tell(self, event: Event) -> Answer:
        """Something happened that the channel does not tell of (something arrived, something
        was picked): the engine's answer, carried out."""
        answer = self.engine.tell(event)
        self._carry_out(answer)
        for said in answer.said:
            if said.sign == W.WAITING:
                self.waits.emit(said.target, True)
        for verb in answer.verbs:
            if verb.verb == W.CLEAR:
                self.waits.emit(verb.target, False)
        self.answered.emit(event, answer)
        return answer

    # ---- the desk as it stands -----------------------------------------------------------------
    def take(self) -> None:
        """The engine knows the panels there are, and how each stands now. A value the engine
        has already is left as it is (with what lets go of it); one that the desk's own door
        changed is taken with who set it."""
        desk = self.desk
        if set(desk.components()) != set(self.engine.components):
            self.engine.describe(desk.components())  # a section was torn out, or went home
        for s in desk.surfaces:
            floats = s.placement != "docked"
            spot = s.float_at[0] if s.float_at else s.id  # where it floats: a place of its own
            for term, value in (
                (W.SHOWING, desk.level(s.id, held=s.id in self.desk_view.held)),
                (W.STANDING, W.FLOATING if floats else W.DOCKED),
                (W.AT, spot if floats else s.area),
            ):
                was = self.engine.values.get(s.id, term)
                if was is None or was.value != value:
                    self.engine.put(s.id, term, value, desk.set_by(s.id, term) or W.RULE)

    # ---- what happens --------------------------------------------------------------------------
    def _told(self, event: Event, widget: QtWidgets.QWidget | None) -> None:
        if not same_window(widget, self.desk_view):
            return
        if event.where not in self.engine.components:
            # in a component of the panel's own (a folding list, a card in it): the panel's
            where = self._panel_of(widget)
            if not where:
                return
            event = replace(event, where=where)
        if event.what in W.COMPONENT_EVENTS:
            self.take()  # the desk did it already: the engine hears how it stands
        self.tell(event)

    def _panel_of(self, widget: QtWidgets.QWidget | None) -> str:
        """The nearest component around ``widget`` that the engine knows ("": none)."""
        while widget is not None:
            name = widget.property(COMPONENT)
            if name and str(name) in self.engine.components:
                return str(name)
            widget = widget.parentWidget()
        return ""

    # ---- what the engine gives -----------------------------------------------------------------
    def _carry_out(self, answer: Answer) -> None:
        surfaces = {s.id: s for s in self.desk.surfaces}
        for verb in answer.verbs:
            s = surfaces.get(verb.target)
            if verb.verb != W.SHOW or s is None or verb.to not in OPS:
                continue
            if self.desk.level(s.id) == verb.to or (verb.to == W.FULL and s.shown):
                continue
            op = OPS[verb.to]
            if op == "show" and s.shown:
                op = "grow"  # it is shown, but shrunk
            self.desk.release(s.id, W.SHOWING)
            if op != "hide" and op != "show":
                self.desk.release(s.id, W.STANDING)
            self.desk_view.op({"op": op, "surface": s.id, "by": W.RULE})
