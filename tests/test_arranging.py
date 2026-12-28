"""The engine that arranges components, joined to a desk (D90): it hears what happens through the
one channel and carries out what its operations give, through the desk's door."""

import pytest
from graphkit_core.components import ON_A_DESK, Event
from graphkit_core.components import words as W
from graphkit_core.mwidget.desk import Desk
from graphkit_core.mwidget.spec import load_spec
from PySide6.QtTest import QTest

from qt_graphkit._qt import Qt, QtWidgets
from qt_graphkit.widgets.arranging import Arranging
from qt_graphkit.widgets.mpanels import MPanels

PANEL = """\
id: {id}
title: {id}
describes:
  as: panel
  holds_work: {works}
  shows: [hidden, small, open]
  starts: {starts}
  stands: [{stands}]
  at: {at}
  {more}
register: {register}
"""
REVIEWS = {"works": "true", "starts": "hidden", "stands": "floating, docked", "at": "right"}
ROW = {"works": "true", "starts": "open", "stands": "docked, floating", "at": "bottom", "more": ""}


@pytest.fixture
def desk_view(qtbot, tmp_path):
    def spec(id, register="{}", **words):
        f = tmp_path / f"{id}.yaml"
        f.write_text(PANEL.format(id=id, register=register, **words))
        return load_spec(f)

    dv = MPanels(Desk(), {}, plain=("graph",), fixed=("graph",))
    dv.add("graph", "Graph", QtWidgets.QLabel("graph"))
    lets_go = "lets_go: when the work moves on"
    corner = "{float_at: [top-left, 0.4, 0.8]}"
    for id in ("lenses", "review"):
        dv.add_spec(spec(id, corner, more=lets_go, **REVIEWS), QtWidgets.QLineEdit(id))
    dv.add_spec(spec("chat", **ROW), QtWidgets.QLineEdit("chat"))
    arrival = {**ROW, "more": "opens_on: [press, arrival]"}  # it opens for what arrives in it
    dv.add_spec(spec("console", **arrival), QtWidgets.QLineEdit("console"))
    dv.add_spec(spec("page", **{**ROW, "works": "false"}), QtWidgets.QLabel("page"))
    qtbot.addWidget(dv)
    dv.resize(1200, 800)
    dv.show()
    qtbot.waitExposed(dv)
    return dv


@pytest.fixture
def arranging(desk_view):
    return Arranging(desk_view, ON_A_DESK, start_in="graph")


def shown(dv):
    return sorted(s.id for s in dv.desk.surfaces if s.shown)


def test_it_knows_how_the_panels_stand(desk_view, arranging):
    values, engine = arranging.engine.values, arranging.engine
    assert arranging.work == "graph" and set(engine.components) == set(desk_view.desk.components())
    assert engine.showing()["lenses"] == W.HIDDEN and engine.showing()["chat"] == W.OPEN
    assert values.get("lenses", W.STANDING).value == W.FLOATING
    assert values.get("lenses", W.AT).value == values.get("review", W.AT).value == "top-left"
    assert (values.get("chat", W.STANDING).value, values.get("chat", W.AT).value) == (
        W.DOCKED,
        "bottom",
    )
    desk_view.op({"op": "hide", "surface": "chat", "by": "agent"}, animate=False)
    assert values.get("chat", W.SHOWING).value == W.HIDDEN
    assert values.get("chat", W.SHOWING).by == W.AGENT  # the desk's door did it: taken as it is
    desk_view.op({"op": "float", "surface": "chat"}, animate=False)
    assert values.get("chat", W.STANDING).value == W.FLOATING
    assert values.get("chat", W.AT).value == "chat"  # no corner said: a place of its own


def test_one_at_a_time_where_two_float_at_one_spot_and_the_docked_ones_share(desk_view, arranging):
    answers = []
    arranging.answered.connect(lambda event, answer: answers.append((event.what, answer)))
    desk_view.op({"op": "show", "surface": "lenses"}, animate=False)
    assert shown(desk_view) == ["chat", "console", "graph", "lenses", "page"]
    assert arranging.work == "lenses"
    desk_view.op({"op": "show", "surface": "review"}, animate=False)  # at the same corner
    assert shown(desk_view) == ["chat", "console", "graph", "page", "review"]
    assert arranging.work == "review"
    assert desk_view.desk.set_by("lenses", W.SHOWING) == W.RULE  # put away by the rule
    why = [line for what, answer in answers if what == W.ASKED for line in answer.why()]
    assert "one_at_a_time: show lenses hidden" in why
    desk_view.op({"op": "show", "surface": "chat"}, animate=False)  # docked: they share the row
    assert shown(desk_view) == ["chat", "console", "graph", "page", "review"]
    desk_view.op({"op": "dock", "surface": "review"}, animate=False)  # the two stand apart now
    desk_view.op({"op": "show", "surface": "lenses"}, animate=False)
    assert shown(desk_view) == ["chat", "console", "graph", "lenses", "page", "review"]


def test_what_an_agent_asks_for_does_not_put_away_what_the_person_works_in(desk_view, arranging):
    desk_view.op({"op": "show", "surface": "lenses"}, animate=False)
    desk_view.op({"op": "show", "surface": "review", "by": "agent"}, animate=False)
    assert shown(desk_view) == ["chat", "console", "graph", "lenses", "page", "review"]
    assert arranging.work == "lenses"  # an agent's ask moves no work
    desk_view.op({"op": "hide", "surface": "review", "by": "agent"}, animate=False)
    desk_view.op({"op": "show", "surface": "review", "by": "agent"}, animate=False)
    desk_view.op({"op": "show", "surface": "lenses"}, animate=False)  # the person asks again
    assert shown(desk_view) == ["chat", "console", "graph", "lenses", "page"]  # the agent's goes


def test_the_work_is_where_the_person_presses_or_types(desk_view, arranging, qtbot):
    console = desk_view.frames["console"].content
    QTest.mouseClick(console, Qt.MouseButton.LeftButton)
    assert arranging.work == "console" and arranging.engine.situation.how == W.POINTING
    QTest.keyClick(desk_view.frames["chat"].content, "a")
    assert arranging.work == "chat" and arranging.engine.situation.how == W.TYPING
    QTest.mouseClick(desk_view.frames["page"].content, Qt.MouseButton.LeftButton)
    assert arranging.work == "chat"  # only read: no place one works in
    from qt_graphkit.widgets.channel import mark

    inner = QtWidgets.QPushButton("a list of its own", desk_view.frames["console"].content)
    mark(inner, "a-folding-list")  # a component the engine does not know: it is the panel's
    inner.show()
    QTest.mouseClick(inner, Qt.MouseButton.LeftButton)
    assert arranging.work == "console"
    QTest.keyClick(desk_view.frames["chat"].content, "b")
    QTest.mouseClick(desk_view.panel("console").hide_b, Qt.MouseButton.LeftButton)
    assert arranging.work == "chat" and "console" not in shown(desk_view)  # its own button


def test_the_host_tells_what_the_channel_does_not(desk_view, arranging):
    desk_view.op({"op": "hide", "surface": "console", "by": "rule"}, animate=False)
    answer = arranging.tell(Event(W.ARRIVED, "console", W.AGENT))
    assert [str(v) for v in answer.verbs] == ["opens_what_is_needed: show console open"]
    assert "console" in shown(desk_view) and desk_view.desk.set_by("console", W.SHOWING) == W.RULE
    assert not arranging.tell(Event(W.ARRIVED, "nowhere", W.AGENT))


def test_what_arrives_in_a_panel_that_does_not_open_for_it_waits_until_it_is_opened(
    desk_view, arranging
):
    """Says what waits (D90): the chat here does not name arrival in what it opens on."""
    waits = []
    arranging.waits.connect(lambda name, on: waits.append((name, on)))
    desk_view.op({"op": "hide", "surface": "chat"}, animate=False)
    arranging.tell(Event(W.ARRIVED, "chat", W.AGENT))
    assert waits == [("chat", True)] and "chat" not in shown(desk_view)  # it stays closed
    desk_view.op({"op": "show", "surface": "chat"}, animate=False)
    assert waits == [("chat", True), ("chat", False)]  # opened: nothing waits any more
    arranging.tell(Event(W.ARRIVED, "chat", W.AGENT))  # open: it is seen at once
    assert len(waits) == 2
