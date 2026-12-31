"""Where a line leaves the box, the bracket it ends in, and labels before options (D108)."""

import pytest
from graphkit_core import avatar as rules
from graphkit_core import moving
from graphkit_core.options import Choices
from graphkit_core.sequence.run import ScriptRun
from graphkit_core.sequence.script import read_script
from graphkit_core.space import Rect
from test_avatar import at, led  # noqa: F401 - the fixture

from qt_graphkit.widgets.pointing import Tether, plain

SCRIPT = """
kind = "guide script"
title = "A tour"
[[step]]
name = "one"
title = "One"
target = "accept"
text = "It accepts."
options = ["start", "bracket"]
also = [{ target = "rows:row 3", says = "a row" }]
"""


@pytest.fixture
def w(led, qtbot):  # noqa: F811
    led.run.leave()
    d = led.display
    d.avatar.referred.veil.fade_ms = 0
    d.offer(Choices((moving.PACE, rules.END, rules.START, rules.SPAN)))
    led.run = ScriptRun(read_script(SCRIPT), d.guide)
    led.run.next()
    d.choose("Start")
    at(led, qtbot, "one")
    return led


def ends(line: Tether) -> tuple[tuple[float, float], tuple[float, float]]:
    b = line._bracket
    return (b.x1(), b.y1()), (b.x2(), b.y2())


def test_a_bracket_lies_along_the_whole_edge_it_comes_to(led):  # noqa: F811
    line, node = Tether(led), Rect(540, 300, 120, 40)
    line.go((600, 100), (600, 300), rules.BRACKET, node)  # from above: its width
    (x, y), (x2, y2) = ends(line)
    assert (x, x2) == (540, 660) and y == y2 < 300
    line.span = rules.HALF
    line.go((600, 100), (600, 300), rules.BRACKET, node)
    assert [x for x, _ in ends(line)] == [570, 630]
    line.go((300, 320), (540, 320), rules.BRACKET, node)  # from the side: its height
    (x, y), (x2, y2) = ends(line)
    assert (y, y2) == (300, 340) and x == x2 < 540
    row = Rect(100, 600, 400, 28)
    line.go((300, 400), (300, 600), rules.BRACKET, row)  # a row has only a part of it
    assert [x for x, _ in ends(line)] == [300 - rules.INSET, 300 + rules.INSET]


def test_the_labels_have_their_places_first_and_the_options_take_what_is_left(w):
    d, referred = w.display, w.display.avatar.referred
    (label,), bubble = referred.labels, referred.bubble
    assert label.isVisible() and bubble.isVisible()
    assert not bubble.geometry().intersects(label.geometry())
    assert not bubble.geometry().intersects(d.callout_box.geometry())
    with_options = label.geometry()
    d.callout_box.options.click()  # folded away: the label stays where it is
    assert not bubble.isVisible() and label.geometry() == with_options
    d.callout_box.options.click()
    assert bubble.isVisible() and label.geometry() == with_options
    start, _tip = d.avatar.line(label.geometry(), d._rect("rows:row 3"))
    assert (label.line.start.x(), label.line.start.y()) == start
    assert start in rules.starts(plain(label.geometry()))


def test_the_line_leaves_the_box_where_the_person_picked_and_nothing_moves(w):
    d, bubble = w.display, w.display.avatar.referred.bubble
    box, there = plain(d.callout_box.geometry()), bubble.geometry()
    assert list(bubble.buttons) == ["start", "bracket"]
    assert d.avatar.start in rules.starts(box)
    for how in (rules.MIDDLES, rules.CORNERS, rules.BEST):
        bubble.buttons["start"][how].click()
        assert d.avatar.start in rules.starts(box, how)
        line = d.avatar.tether
        assert (line.start.x(), line.start.y()) == d.avatar.start
        assert plain(d.callout_box.geometry()) == box and bubble.geometry() == there
    bubble.buttons["bracket"][rules.HALF].click()
    assert d.avatar.tether.span == rules.HALF
