"""A question that asks the person to select nodes, each with its letter (D122)."""

import pytest
from graphkit_core.model import Node
from graphkit_core.sequence.run import ScriptRun
from graphkit_core.sequence.script import read_script
from test_box_leader import at, led  # noqa: F401 - the fixture

from qt_graphkit._qt import Qt

SCRIPT = """
kind = "guide script"
title = "A tour"
[[step]]
name = "two"
title = "Two of three"
target = "graph.nodes"
text = "Three boxes are lit."
question = "Which two belong together?"
select = { of = ["node:n1", "node:n2", "node:n3"], count = 2 }
[[step]]
name = "end"
title = "The end"
text = "Thank you."
"""


@pytest.fixture
def w(led, qtbot):  # noqa: F811
    led.run.leave()
    d = led.display
    d.leader.referred.veil.fade_ms = 0
    for n in ("n1", "n2", "n3", "n4"):
        led.graph.graph.add_node(Node(n, "Part", n.upper()))
    led.graph.fit_all()
    led.told = []
    d.on_selected = lambda: led.told.append(dict(d.selected()))
    led.run = ScriptRun(read_script(SCRIPT), d.guide)
    led.run.next()
    d.choose("Start")
    at(led, qtbot, "two")
    return led


def click(w, qtbot, name):
    port = w.graph.sync.node_graph.viewer().viewport()
    qtbot.mouseClick(
        port, Qt.MouseButton.LeftButton, pos=port.mapFrom(w, w.display.where(name).center())
    )


def test_a_click_on_a_lit_node_selects_it_with_the_next_letter(w, qtbot):
    d, letters = w.display, w.display.leader.referred.letters
    assert d.selectable() == (("node:n1", "node:n2", "node:n3"), 2) and d.selected() == {}
    outlines = d.leader.referred._outlines  # each node that may be selected has an amber outline
    assert set(outlines) == {"node:n1", "node:n2", "node:n3"}
    assert all(x.isVisible() and x.geometry().contains(d.where(n)) for n, x in outlines.items())
    assert d.target("selection:full") is None
    click(w, qtbot, "node:n2")
    assert d.selected() == {"a": "node:n2"} and w.told == [{"a": "node:n2"}]
    assert letters.at("node:n2").contains(d.where("node:n2").topLeft())
    assert w.graph.selected_ids() == []  # the graph's own selection is left alone
    assert d.guide.state == "driving"  # and the click is not one that pauses the script
    click(w, qtbot, "node:n4")  # not one of those that may be selected: nothing
    assert d.selected() == {"a": "node:n2"}
    click(w, qtbot, "node:n3")
    assert d.selected() == {"a": "node:n2", "b": "node:n3"} and d.selected_says() == "ⓐ n2, ⓑ n3"
    assert d.target("selection:full").visible
    click(w, qtbot, "node:n1")  # as many as are asked for: one more is not taken
    assert len(d.selected()) == 2 and letters.at("node:n1") is None
    click(w, qtbot, "node:n2")  # taken back: its circle goes, the other keeps its letter
    assert d.selected() == {"b": "node:n3"} and letters.at("node:n2") is None
    assert d.target("selection:full") is None
    assert d.select_node("node:n1") and d.selected() == {"b": "node:n3", "c": "node:n1"}


def test_each_selected_node_has_a_label_at_the_box_with_a_cross_that_takes_it_back(w, qtbot):
    from qt_graphkit.widgets.referred import Chosen

    d, referred = w.display, w.display.leader.referred
    d.select_node("node:n2")
    d.select_node("node:n3")
    d.leader.settle()
    labels = [x for x in referred.labels if isinstance(x, Chosen)]
    assert [x.tick.text() for x in labels] == ["a) N2", "b) N3"]
    box = d.speaking_box.geometry()
    for label in labels:
        assert label.isVisible() and label.line.isVisible()  # close against the box, with a line
        assert not label.geometry().intersects(box) and w.rect().contains(label.geometry())
    assert not labels[0].geometry().intersects(labels[1].geometry())
    labels[0].cross.click()  # changed their mind about the first one
    assert d.selected() == {"b": "node:n3"} and referred.letters.at("node:n2") is None
    left = [x for x in referred.labels if isinstance(x, Chosen)]
    assert [x.tick.text() for x in left] == ["b) N3"] and d.guide.state == "driving"
    w.run.go("end")
    at(w, qtbot, "end")
    assert not [x for x in referred.labels if isinstance(x, Chosen)]


def test_the_script_goes_on_only_when_so_many_are_selected(w, qtbot):
    d = w.display
    d.select_node("node:n1")
    d.choose("Next")  # one is not enough: it says what is asked, and stays
    qtbot.waitUntil(lambda: "Select 2 of the 3 lit nodes first" in d.speaking_box.markdown)
    assert w.run.cursor.at == "two" and not d.leader.referred.letters.drawn
    w.run.go("two")
    at(w, qtbot, "two")  # the question again: what was selected is still selected
    assert d.selected() == {"a": "node:n1"}
    d.select_node("node:n3")
    assert d.selected() == {"a": "node:n1", "b": "node:n3"}
    d.choose("Next")
    at(w, qtbot, "end")
    assert d.selectable() == ((), 0) and not d.leader.referred.letters.drawn
    assert not d.leader.referred._outlines  # and no outline stays
