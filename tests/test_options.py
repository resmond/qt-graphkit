"""How the box goes, the options that fold out of it, the three kinds of label, and the scriptpath
in the main window (D105)."""

import pytest
from graphkit_core import moving, see_through
from graphkit_core.avatar import END, OFF
from graphkit_core.model import Node
from graphkit_core.options import Choices
from graphkit_core.screen_map import shared
from graphkit_core.sequence.run import ScriptRun
from graphkit_core.sequence.script import read_script
from test_avatar import at, led  # noqa: F401 - the fixture

from qt_graphkit._qt import Qt, QtCore, QtGui, QtWidgets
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
    d.offer(Choices((moving.PACE, moving.WAY, see_through.DEPTH, see_through.BLUR, OFF, END)))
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
    assert list(bubble.buttons) == ["pace", "way"] and bubble.buttons["pace"]["1.5"].isChecked()
    bubble.buttons["way"]["fade"].click()
    assert d.options.now("way") == "fade" and d.options.now("pace") == "1.5"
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
    assert not any(isinstance(x.tick, QtWidgets.QCheckBox) for x in labels)  # nothing to tick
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


def test_the_scriptpath_stands_at_the_bottom_left_and_moves_the_script(w, panel, qtbot):
    assert panel.isVisible() and w.rect().contains(panel.geometry())
    assert w.rect().bottom() - panel.geometry().bottom() < 20
    graph = w.display._rect("graph")
    assert 0 <= panel.x() - graph.x() < 20 or panel.x() < 20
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
    assert panel.through == see_through.THROUGH["gives"] and panel.testAttribute(through)
    panel.grab()
    d.options.pick("blur", "sharp")
    assert not panel._blurs()
    w.at = panel.mapToGlobal(panel.rect().center())
    panel.look()
    assert panel.through
    w.now += see_through.RESTS + 0.01
    panel.look()
    assert not panel.through and not panel.testAttribute(through)


# ---- in rounds, on the spot (D106) ----
def shown(w):
    return list(w.display.avatar.referred.bubble.buttons["pace"])


def test_show_me_puts_the_pick_in_the_middle(w, qtbot):
    d, bubble = w.display, w.display.avatar.referred.bubble
    d.glide_ms = 20
    assert shown(w) == ["1", "1.5", "2"]
    bubble.buttons["pace"]["1"].click()
    assert shown(w) == ["1", "1.5", "2"]
    bubble.show_me.click()
    qtbot.waitUntil(lambda: not d.avatar.moving, timeout=5000)
    assert shown(w) == ["0.75", "1", "1.5"] and bubble.isVisible()
    assert bubble.buttons["pace"]["1"].isChecked()


def test_the_last_two_are_shown_one_after_the_other(w, qtbot):
    d, bubble, seen = w.display, w.display.avatar.referred.bubble, []
    d.glide_ms = 20
    assert not bubble.compare["way"].isEnabled()
    bubble.buttons["way"]["fade"].click()
    assert bubble.compare["way"].isEnabled()
    start = d.avatar._start_leg
    d.avatar._start_leg = lambda way, a, b: (seen.append(way), start(way, a, b))
    home = d.callout_box.pos()
    bubble.compare["way"].click()
    qtbot.waitUntil(lambda: not d.avatar.moving, timeout=5000)
    assert seen == ["glide", "ahead", "fade", "fade"] and d.callout_box.pos() == home
    assert d.options.now("way") == "fade" and bubble.buttons["way"]["fade"].isChecked()
    bubble.compare["way"].click()  # a step that begins ends it
    w.run.go("far")
    assert d.options.now("way") == "fade"
    at(w, qtbot, "far")


def test_what_is_settled_makes_room_and_all_can_be_asked_again(w):
    bubble = w.display.avatar.referred.bubble
    bubble.settled["pace"].click()
    assert list(bubble.buttons) == ["way"] and bubble.isVisible()
    bubble.settled["way"].click()
    assert not bubble.buttons and bubble.show_me is None
    bubble.once_more.click()
    assert list(bubble.buttons) == ["pace", "way"]


def test_the_line_ends_as_one_picks(w):
    d = w.display
    assert d.avatar.tether.end == "bracket"  # it is a wide button, like a row
    for end in ("arrow", "ball", "bracket"):
        d.options.pick("end", end)
        assert d.avatar.tether.end == end and d.light.outlined == (end != "bracket")
        d.avatar.tether.grab()
    assert d.avatar.tether.geometry().contains(d.avatar.tether._bracket.p1().toPoint())


# ---- the mouse moves of what floats (D106) ----
CTRL, ALT = Qt.KeyboardModifier.ControlModifier, Qt.KeyboardModifier.AltModifier


def turn(panel, mods, up=True, sideways=False):
    spot, much = QtCore.QPointF(30, 30), 120 if up else -120
    event = QtGui.QWheelEvent(
        spot,
        panel.mapToGlobal(spot),
        QtCore.QPoint(),
        QtCore.QPoint(much, 0) if sideways else QtCore.QPoint(0, much),
        Qt.MouseButton.NoButton,
        mods,
        Qt.ScrollPhase.NoScrollPhase,
        False,
    )
    QtWidgets.QApplication.sendEvent(panel, event)


def test_it_is_dragged_by_its_title_and_stays_there(w, panel, qtbot):
    title, was, told = panel.control.title, panel.pos(), []
    panel.floated.connect(lambda: told.append(panel.floats.to_json()))
    left, here = Qt.MouseButton.LeftButton, title.rect().center()
    qtbot.mousePress(title, left, pos=here)
    moved = QtGui.QMouseEvent(
        QtCore.QEvent.Type.MouseMove,
        QtCore.QPointF(here),
        QtCore.QPointF(title.mapToGlobal(here) + QtCore.QPoint(200, -300)),
        Qt.MouseButton.NoButton,
        left,
        Qt.KeyboardModifier.NoModifier,
    )
    QtWidgets.QApplication.sendEvent(title, moved)
    qtbot.mouseRelease(title, left, pos=here)
    assert (panel.pos() - was - QtCore.QPoint(200, -300)).manhattanLength() <= 4
    assert len(told) == 1 and w.run.cursor.at == "one"
    there = panel.pos()
    panel.place()
    assert panel.pos() == there
    panel.reset()
    assert panel.pos() == was


def test_ctrl_and_the_wheel_scale_it_and_alt_makes_it_clearer(w, panel):
    wide = panel.width()
    turn(panel, CTRL)
    assert panel.floats.scale == 1.1 and panel.width() > wide
    w.display.options.pick("depth", "front")
    turn(panel, ALT, up=False)
    turn(panel, ALT, up=False, sideways=True)
    assert panel.through == pytest.approx(0.1)
    assert not panel.testAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
    turn(panel, Qt.KeyboardModifier.NoModifier)
    assert panel.floats.scale == 1.1 and panel.through == pytest.approx(0.1)
    kept = panel.floats.to_json()
    panel.reset()
    assert panel.width() == wide and not panel.through
    panel.restore(kept)
    panel.look()
    assert panel.floats.scale == 1.1 and panel.through == pytest.approx(0.1)


def test_ctrl_and_a_right_click_open_its_options(w, panel, qtbot):
    right = Qt.MouseButton.RightButton
    qtbot.mousePress(panel.control.title, right)
    assert not panel.options.isVisible()
    qtbot.mousePress(panel.control.title, right, CTRL)
    assert panel.options.isVisible() and list(panel.options.buttons) == ["depth", "blur"]
    assert not panel.options.geometry().intersects(panel.geometry())
    assert w.rect().contains(panel.options.geometry()) and not panel.options.settled
    panel.options.buttons["depth"]["front"].click()
    assert w.display.options.now("depth") == "front"
    panel.options.compare["depth"].click()
    assert w.display.options.now("depth") == "gives"
    panel._compared()
    assert w.display.options.now("depth") == "front"
    qtbot.mousePress(panel.control.title, right, CTRL)
    assert not panel.options.isVisible()


def test_behind_the_boxes_these_are_cut_out_until_the_mouse_rests_on_it(w, panel):
    d = w.display
    node = QtCore.QRect(panel.pos() + QtCore.QPoint(100, 60), QtCore.QSize(80, 40))
    d.avatar._nodes = lambda: [node]
    d.options.pick("depth", "behind")
    panel.settle()
    spot = QtCore.QPoint(140, 80)
    assert not panel.mask().contains(spot) and panel.mask().contains(QtCore.QPoint(20, 20))
    assert not panel.through
    w.at = panel.mapToGlobal(spot)  # on the box in front of it, so not on it
    for _ in range(2):
        panel.look()
        w.now += see_through.RESTS + 0.01
    assert not panel.mask().isEmpty()
    w.at = panel.mapToGlobal(QtCore.QPoint(20, 20))
    for _ in range(2):
        panel.look()
        w.now += see_through.RESTS + 0.01
    assert panel.mask().isEmpty()
