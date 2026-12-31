"""Where a line leaves the box, the bracket it ends in, and labels before options (D108)."""

import pytest
from graphkit_core.options import Choices
from graphkit_core.sequence.run import ScriptRun
from graphkit_core.sequence.script import read_script
from graphkit_core.space import Rect
from graphkit_core.speaking_box import lines as L
from graphkit_core.speaking_box import settings as S
from test_box_leader import at, led  # noqa: F401 - the fixture

from qt_graphkit.widgets.pointing import Tether, plain

SCRIPT = """
kind = "guide script"
title = "A tour"
[[step]]
name = "one"
title = "One"
target = "accept"
text = "It accepts."
options = ["across", "down"]
also = [{ target = "rows:row 3", says = "a row" }]
"""


@pytest.fixture
def w(led, qtbot):  # noqa: F811
    led.run.leave()
    d = led.display
    d.leader.referred.veil.fade_ms = 0
    d.offer(Choices(S.ALL))
    led.run = ScriptRun(read_script(SCRIPT), d.guide)
    led.run.next()
    d.choose("Start")
    at(led, qtbot, "one")
    d.leader.referred.adjust("across", "down")  # as the person chose in the box's menu
    return led


def ends(line: Tether) -> tuple[tuple[float, float], tuple[float, float]]:
    b = line._bracket
    return (b.x1(), b.y1()), (b.x2(), b.y2())


def test_a_bracket_lies_along_the_whole_edge_it_comes_to(led):  # noqa: F811
    line, node = Tether(led), Rect(540, 300, 120, 40)
    line.go((600, 100), (600, 300), L.BRACKET, node)  # from above: its width
    (x, y), (x2, y2) = ends(line)
    assert (x, x2) == (540, 660) and y == y2 < 300
    line.go((300, 320), (540, 320), L.BRACKET, node)  # from the side: its height
    (x, y), (x2, y2) = ends(line)
    assert (y, y2) == (300, 340) and x == x2 < 540
    row = Rect(100, 600, 400, 28)
    line.go((300, 400), (300, 600), L.BRACKET, row)  # a row has only a part of it
    assert [x for x, _ in ends(line)] == [300 - L.INSET, 300 + L.INSET]


def test_the_labels_have_their_places_first_and_the_options_take_what_is_left(w):
    d, referred = w.display, w.display.leader.referred
    (label,), bubble = referred.labels, referred.options
    assert label.isVisible() and bubble.isVisible()
    assert not bubble.geometry().intersects(label.geometry())
    assert not bubble.geometry().intersects(d.speaking_box.geometry())
    with_options = label.geometry()
    d.speaking_box.options.click()  # folded away: the label stays where it is
    assert not bubble.isVisible() and label.geometry() == with_options
    d.speaking_box.options.click()
    assert bubble.isVisible() and label.geometry() == with_options
    start, _tip = d.leader.line(label.geometry(), d._rect("rows:row 3"))
    assert (label.line.start.x(), label.line.start.y()) == start
    assert start in L.starts(plain(label.geometry()))


def test_the_line_leaves_the_box_where_it_is_cleanest_and_a_pick_moves_nothing(w):
    d, bubble = w.display, w.display.leader.referred.options
    box, there = plain(d.speaking_box.geometry()), bubble.geometry()
    assert list(bubble.buttons) == ["across", "down"]
    line = d.leader.tether
    assert d.leader.start in L.starts(box) and (line.start.x(), line.start.y()) == d.leader.start
    assert d.leader.line(d.speaking_box.geometry(), d._rect("accept"))[0] == d.leader.start
    for name, key in (("across", "2"), ("down", "1.25"), ("across", "1")):
        bubble.buttons[name][key].click()  # it counts when the box comes back from "Show me"
        assert d.options.now(name) == key
        assert (line.start.x(), line.start.y()) == d.leader.start
        assert plain(d.speaking_box.geometry()) == box and bubble.geometry() == there
