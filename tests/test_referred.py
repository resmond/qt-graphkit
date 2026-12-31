"""What a step refers to beside its target, and the rest dimmed (D104)."""

import pytest
from graphkit_core.model import Node
from graphkit_core.screen_map import shared
from graphkit_core.sequence.run import ScriptRun
from graphkit_core.sequence.script import read_script
from graphkit_core.speaking_box.referred import DIM
from test_box_leader import at, led  # noqa: F401 - the fixture

from qt_graphkit._qt import Qt, QtCore
from qt_graphkit.widgets.pointing import plain

SCRIPT = """
kind = "guide script"
title = "A tour"
[[step]]
name = "two"
title = "Two more"
target = "accept"
text = "It accepts."
also = [{ target = "show", says = "shows it", tick = true },
  { target = "rows", says = "the rows", tick = true }]
[[step]]
name = "plain"
title = "Only one"
target = "show"
text = "This one."
dim = 0.45
[[step]]
name = "all"
title = "All nodes"
target = "graph.nodes"
text = "The nodes."
[[step]]
name = "end"
title = "The end"
text = "Thank you."
"""


@pytest.fixture
def more(led, qtbot):  # noqa: F811
    led.run.leave()
    for i in range(3):
        led.graph.graph.add_node(Node(f"n{i}", "Thing", f"node {i}"))
    led.display.leader.referred.veil.fade_ms = 0
    led.run = ScriptRun(read_script(SCRIPT), led.display.guide)
    led.run.next()
    led.display.choose("Start")
    at(led, qtbot, "two")
    return led


def labels(w):
    return w.display.leader.referred.labels


def veiled(w, name):
    veil = w.display.leader.referred.veil
    return veil.level > 0 and not veil.openings.contains(w.display._rect(name).center())


def test_each_secondary_target_has_a_label_at_the_box_and_a_calmer_line(more):
    d, box = more.display, plain(more.display.speaking_box.geometry())
    assert [x.tick.text() for x in labels(more)] == ["shows it", "the rows"]
    places = [plain(x.geometry()) for x in labels(more)]
    assert not shared(*places) and not any(shared(p, box) for p in places)
    for label in labels(more):
        assert all(p.isVisible() for p in label.parts)
        assert label.line.thick() < d.leader.tether.thick()
        near = d._rect(label.also.target).adjusted(-8, -8, 8, 8)
        assert near.contains(label.line.tip.toPoint())


def test_a_tick_means_got_it_and_the_target_relaxes(more, qtbot):
    first, second = labels(more)
    stood = second.pos()
    assert not veiled(more, "show")
    pos = QtCore.QPoint(first.tick.height() // 2, first.tick.height() // 2)
    qtbot.mouseClick(first.tick, Qt.MouseButton.LeftButton, pos=pos)
    assert labels(more) == [second] and second.pos() == stood
    assert veiled(more, "show") and not veiled(more, "rows")
    assert not any(p.isVisible() for p in first.parts)
    assert more.run.cursor.at == "two" and "Next" in more.display.speaking_box.buttons  # no gate


def test_what_is_left_goes_with_the_step_and_is_there_again(more, qtbot):
    labels(more)[0].tick.click()
    more.run.go("plain")
    at(more, qtbot, "plain")
    assert not labels(more)
    more.run.go("two")
    at(more, qtbot, "two")
    assert len(labels(more)) == 2


def test_the_rest_is_dimmed_as_the_step_says_and_takes_clicks(more, qtbot):
    veil = more.display.leader.referred.veil
    assert veil.isVisible() and veil.level == DIM and veil.geometry() == more.rect()
    assert veil.testAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
    assert not veiled(more, "accept")
    order = more.children()
    assert order.index(veil) < order.index(more.display.speaking_box)
    more.run.go("plain")
    at(more, qtbot, "plain")
    assert veil.level == 0.45 and veiled(more, "accept") and not veiled(more, "show")
    more.run.go("end")  # it refers to nothing in the window
    at(more, qtbot, "end")
    assert not veil.isVisible()


def test_it_lifts_while_the_window_is_the_persons(more, qtbot):
    veil = more.display.leader.referred.veil
    labels(more)[0].tick.click()
    more.run.guide.pause()
    assert not veil.isVisible() and not any(x.isVisible() for x in labels(more))
    more.display.choose("Carry on")
    at(more, qtbot, "two")
    qtbot.waitUntil(lambda: veil.isVisible() and labels(more)[0].isVisible())
    assert len(labels(more)) == 1  # what they have got they have got
    more.run.leave()
    assert not veil.isVisible() and not labels(more)


def test_a_frame_stands_around_all_the_nodes_and_not_the_graphs_window(more, qtbot):
    view = more.graph.sync.node_graph.viewer()
    view.centerOn(more.graph.sync._scene["n1"].view)
    view.scale(0.6, 0.6)
    more.run.go("all")
    at(more, qtbot, "all")
    d = more.display
    frame, light = d._rect("graph.nodes"), d.light
    assert d._rect("graph").contains(frame) and light.geometry() == frame
    assert all(frame.contains(d._rect(f"node:n{i}")) for i in range(3))
    assert light.open_at == frozenset() and d.leader.tether.isVisible()
    assert not d.speaking_box.geometry().intersects(frame)
    light.grab()
    view.scale(14, 14, more.graph.sync._scene["n1"].view.sceneBoundingRect().center())
    d._keep_up()
    assert light.open_at and d.target("graph.nodes").visible


def test_the_veil_fades_when_it_lifts(more):
    veil = more.display.leader.referred.veil
    veil.fade_ms = 10_000
    more.run.guide.pause()
    assert veil.isVisible() and veil.level == 0.0  # on its way
    veil.settle()
    assert not veil.isVisible()
