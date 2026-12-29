"""How the box goes, the options that fold out of it, the three kinds of label, and the scriptpath
in the main window (D105)."""

import pytest
from graphkit_core import moving, see_through
from graphkit_core.model import Node
from graphkit_core.options import Choices
from graphkit_core.screen_map import shared
from graphkit_core.sequence.run import ScriptRun
from graphkit_core.sequence.script import read_script
from test_avatar import at, led  # noqa: F401 - the fixture

from qt_graphkit._qt import Qt, QtCore, QtWidgets
from qt_graphkit.widgets import PathPanel
from qt_graphkit.widgets.pointing import plain

SCRIPT = """
kind = "guide script"
title = "A tour"
[[step]]
name = "one"
title = "One"
target = "accept"
text = "It accepts."
options = ["pace", "way"]
also = [{ target = "rows", says = "the rows", kind = "standing" }]
[[step]]
name = "far"
title = "Far"
target = "corner"
text = "This shows it."
[[step]]
name = "equal"
title = "Equal"
text = "These two."
also = [
  { target = "accept", says = "accepts", kind = "instead" },
  { target = "show", says = "shows", kind = "instead" },
]
"""


@pytest.fixture
def w(led, qtbot):  # noqa: F811
    led.run.leave()
    d = led.display
    d.avatar.referred.veil.fade_ms = 0
    corner = QtWidgets.QPushButton("Far", led)
    corner.move(1300, 800)
    corner.show()
    d.add("corner", "Far", corner, safe=True)
    d.options = Choices((moving.PACE, moving.WAY, see_through.SEEN, see_through.BLUR))
    led.run = ScriptRun(read_script(SCRIPT), d.guide)
    led.run.next()
    d.choose("Start")
    at(led, qtbot, "one")
    return led


def test_the_options_fold_out_of_the_box_and_a_pick_counts(w, qtbot):
    d, bubble = w.display, w.display.avatar.referred.bubble
    box, where = plain(d.callout_box.geometry()), plain(bubble.geometry())
    assert bubble.isVisible() and not shared(box, where) and w.rect().contains(bubble.geometry())
    assert not bubble.geometry().intersects(d._rect("accept"))
    assert bubble.geometry().size().width() >= bubble.inside.width()
    assert list(bubble.buttons) == ["pace", "way"] and bubble.buttons["pace"]["slow"].isChecked()
    bubble.buttons["way"]["fade"].click()
    assert d.options.now("way") == "fade" and d.options.now("pace") == "slow"
    assert bubble in d._own_parts()  # a click there does not pause the guide
    d.callout_box.options.click()
    assert not bubble.isVisible()
    d.callout_box.options.click()
    assert bubble.isVisible()
    w.run.go("far")
    at(w, qtbot, "far")
    assert not bubble.isVisible() and not d.callout_box.options.isVisible()


def test_options_that_the_host_does_not_have_are_said(w, qtbot):
    text = SCRIPT.replace('options = ["pace", "way"]', 'options = ["hats"]')
    w.run.leave()
    w.run = ScriptRun(read_script(text), w.display.guide)
    w.run.next()
    w.display.choose("Start")
    qtbot.waitUntil(lambda: bool(w.run.problem))
    assert "hats" in w.run.problem


@pytest.mark.parametrize("way", [key for key, _ in moving.WAY.options])
def test_each_way_brings_it_there_whole(w, qtbot, way):
    d, box, seen = w.display, w.display.callout_box, []
    d.options.pick("way", way)
    d.glide_ms, home = 60, box.x()
    moved = d.avatar.moved

    def watch(share):
        moved(share)
        if d.avatar.travels:
            line = d.avatar.tether.isVisible()
            seen.append((share, box.small, line, box.graphicsEffect() is not None))

    d.avatar.moved = watch
    w.run.go("far")
    qtbot.waitUntil(lambda: d.avatar.travels, timeout=3000)
    at(w, qtbot, "far")
    middle = [x for x in seen if 0.1 < x[0] < 0.95]
    assert middle and all(x[1] == (way == moving.SMALL) for x in middle)
    assert any(x[2] for x in middle) == (way == moving.AHEAD)
    assert any(x[3] for x in middle) == (way == moving.FADE)
    assert abs(box.x() - home) > 100
    assert not box.small and box.graphicsEffect() is None and d.avatar.tether.isVisible()
    assert plain(box.geometry()) == d.avatar.at


def test_show_me_goes_away_and_comes_back(w, qtbot):
    d, box = w.display, w.display.callout_box
    home, been = box.geometry(), []
    d.glide_ms = 40
    d.avatar.referred.bubble.show_me.click()
    assert d.avatar.moving and not d.avatar.referred.bubble.isVisible()
    qtbot.waitUntil(lambda: (been.append(box.x()), not d.avatar.moving)[1], timeout=5000)
    assert box.geometry() == home and max(abs(x - home.x()) for x in been) > 200
    assert d.avatar.referred.bubble.isVisible() and d.avatar.tether.isVisible()
    d.avatar.show_me()
    w.run.go("far")  # it does not hold up the next step
    at(w, qtbot, "far")
    assert plain(box.geometry()) == d.avatar.at


def test_a_standing_label_stays_until_it_is_ticked(w, qtbot):
    d, referred = w.display, w.display.avatar.referred
    (label,) = referred.labels
    assert label.line.calm and label.isVisible()
    assert referred.veil.level and not referred.veil.openings.contains(d._rect("rows").center())
    w.run.go("far")
    at(w, qtbot, "far")
    (label,) = referred.labels
    assert label.isVisible()
    label.tick.click()
    w.run.go("one")
    at(w, qtbot, "one")
    assert not referred.labels


def test_equal_labels_have_numbers_strong_lines_and_no_main_one(w, qtbot):
    w.run.go("equal")
    at(w, qtbot, "equal")
    d, labels = w.display, w.display.avatar.referred.labels[:2]
    assert [x.tick.text() for x in labels] == ["1  accepts", "2  shows"]
    assert not d.avatar.tether.isVisible()
    assert all(x.line.isVisible() and x.line.thick() == d.avatar.tether.thick() for x in labels)


@pytest.fixture
def panel(w):
    p = PathPanel(w.display, clock=lambda: w.now)
    w.now, w.at = 0.0, QtCore.QPoint(-9999, -9999)
    p.mouse = lambda: w.at
    p.find = lambda: w.run
    p.set_font(w.font())
    p.turn(True)
    p._timer.stop()  # the test looks by itself
    return p


def test_the_scriptpath_stands_at_the_bottom_right_and_moves_the_script(w, panel, qtbot):
    assert panel.isVisible() and w.rect().contains(panel.geometry())
    assert w.rect().bottomRight().x() - panel.geometry().right() < 20
    assert panel.control.title.text() == "A tour"
    assert not w.display.callout_box.geometry().intersects(panel.geometry())
    panel.control.strip.buttons["next"].click()
    at(w, qtbot, "far")
    assert w.display.guide.state == "driving"  # its clicks are the guide's
    order = w.children()
    assert order.index(panel) > order.index(w.display.light)  # no frame runs over it
    assert not w.display._led_elsewhere()  # the question stays in the box
    w.run.leave()
    assert not panel.isVisible()


def test_it_shows_what_is_under_it_and_the_mouse_brings_it_back(w, panel, qtbot):
    d, through = w.display, Qt.WidgetAttribute.WA_TransparentForMouseEvents
    panel._covers = False
    w.graph.graph.add_node(Node("n1", "Thing", "one"))
    d._words = lambda: [panel.geometry()]  # something to read, just there
    panel.settle()
    assert panel.through == see_through.THROUGH["medium"] and panel.testAttribute(through)
    panel.grab()
    d.options.pick("through", "strong")
    assert panel.through == see_through.THROUGH["strong"]
    d.options.pick("blur", "sharp")
    assert not panel._blurs()
    w.at = panel.mapToGlobal(panel.rect().center())
    panel.look()
    assert panel.through
    w.now += see_through.RESTS + 0.01
    panel.look()
    assert not panel.through and not panel.testAttribute(through)
