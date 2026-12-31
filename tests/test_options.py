"""How the box goes, the options that fold out of it, the three kinds of label, and the scriptpath
in the main window (D105)."""

import pytest
from graphkit_core import see_through
from graphkit_core.model import Node
from graphkit_core.mwidget import LayoutError, Refused
from graphkit_core.options import Choices
from graphkit_core.screen_map import shared
from graphkit_core.sequence.run import ScriptRun
from graphkit_core.sequence.script import read_script
from graphkit_core.speaking_box import settings as S
from graphkit_core.speaking_box import travel as T
from test_box_leader import at, led  # noqa: F401 - the fixture

from qt_graphkit._qt import Qt, QtCore, QtGui, QtWidgets
from qt_graphkit.widgets import PathPanel
from qt_graphkit.widgets.channel import channel
from qt_graphkit.widgets.pointing import plain

SCRIPT = """
kind = "guide script"
title = "A tour"
[[step]]
name = "one"
title = "One"
target = "accept"
text = "It accepts."
options = ["pace", "across"]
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
    d.leader.referred.veil.fade_ms = 0
    corner = QtWidgets.QPushButton("Far", led)
    corner.move(1300, 800)
    corner.show()
    d.add("corner", "Far", corner, safe=True)
    d.offer(Choices(S.ALL))
    led.run = ScriptRun(read_script(SCRIPT), d.guide)
    led.run.next()
    d.choose("Start")
    at(led, qtbot, "one")
    d.leader.referred.adjust("pace", "across")  # as the person chose in the box's menu
    return led


def test_the_options_fold_out_of_the_box_and_a_pick_counts(w, qtbot):
    d, bubble = w.display, w.display.leader.referred.options
    box, where = plain(d.speaking_box.geometry()), plain(bubble.geometry())
    assert bubble.isVisible() and not shared(box, where) and w.rect().contains(bubble.geometry())
    assert not bubble.geometry().intersects(d._rect("accept"))
    assert bubble.geometry().size().width() >= bubble.inside.width()
    assert list(bubble.buttons) == ["pace", "across"] and bubble.buttons["pace"]["0.45"].isChecked()
    bubble.buttons["across"]["2"].click()
    assert d.options.now("across") == "2" and d.options.now("pace") == "0.45"
    assert bubble in d._own_parts()  # a click there does not pause the guide
    d.speaking_box.options.click()
    assert not bubble.isVisible()
    d.speaking_box.options.click()
    assert bubble.isVisible()
    w.run.go("far")
    at(w, qtbot, "far")  # what the person adjusts stays with the box from step to step
    assert bubble.isVisible() and d.speaking_box.options.isVisible()
    assert list(bubble.buttons) == ["pace", "across"]
    d.leader.referred.adjust("pace", "across")  # the same again: they fold away
    assert not bubble.isVisible() and not d.speaking_box.options.isVisible()


def test_a_step_folds_nothing_out_by_itself_and_the_menu_of_the_box_does(w, qtbot):
    d, referred = w.display, w.display.leader.referred
    box, bubble = d.speaking_box, referred.options
    referred.adjust()  # none: as before the person chose anything
    assert not bubble.isVisible() and referred.around.options == ("pace", "across")
    assert box.has_menu and any(b.isVisible() for b in box.dots)
    menu = referred.menu()
    says = [a.text() for a in menu.actions() if not a.isSeparator()]
    assert says == [
        "How long it takes  \u00b7  asked at this step",
        "How far to the side  \u00b7  asked at this step",
        "How far above or below",
        "Show quiet zones",
    ]
    assert not any(a.isChecked() for a in menu.actions())
    menu.actions()[2].trigger()  # one that the step is not about can be adjusted as well
    assert bubble.isVisible() and list(bubble.buttons) == ["down"]
    assert [a.isChecked() for a in referred.menu().actions()[:3]] == [False, False, True]
    assert d.guide.state == "driving"  # the menu is the box's own: it does not pause the guide
    w.run.go("far")
    at(w, qtbot, "far")
    assert bubble.isVisible() and list(bubble.buttons) == ["down"]  # it stays, forward
    w.run.go("one")
    at(w, qtbot, "one")
    assert bubble.isVisible() and list(bubble.buttons) == ["down"]  # and back
    bubble.settled["down"].click()  # settled: it folds away, and the menu can ask it again
    assert not bubble.isVisible() and referred.adjusting == ()
    referred.menu().actions()[2].trigger()
    assert bubble.isVisible() and list(bubble.buttons) == ["down"]
    zones, told = referred.menu().actions()[-1], []
    d.leader.zone_watchers.append(told.append)  # another switch for them, as a host may have
    assert not zones.isChecked() and not d.leader.layer.isVisible()
    zones.trigger()
    assert d.leader.layer.isVisible() and referred.menu().actions()[-1].isChecked()
    referred.menu().actions()[-1].trigger()
    assert not d.leader.layer.isVisible() and told == [True, False]
    d.leader.show_zones(False)  # nothing changed: nobody is told again
    assert told == [True, False]


def test_an_option_says_what_it_does_and_not_only_a_value(w):
    bubble = w.display.leader.referred.options
    assert bubble.buttons["pace"]["0.45"].text() == "as it began"
    says = {key: b.text() for key, b in bubble.buttons["pace"].items()}
    assert says == {"0.3": "33% quicker", "0.45": "as it began", "0.75": "67% slower"}
    assert bubble.buttons["across"]["1.5"].text() == "1.5 inch to the side"
    assert S.DOWN.says("0.75") == "0.75 inch above or below"
    assert [S.paced(k, "0.45") for k in ("0.3", "0.45", "0.6", "1", "4")] == [
        "33% quicker",
        "as it began",
        "33% slower",
        "2.2 times as long",
        "8.9 times as long",
    ]


def test_options_that_the_host_does_not_have_are_said(w, qtbot):
    text = SCRIPT.replace('options = ["pace", "across"]', 'options = ["hats"]')
    w.run.leave()
    w.run = ScriptRun(read_script(text), w.display.guide)
    w.run.next()
    w.display.choose("Start")
    qtbot.waitUntil(lambda: bool(w.run.problem))
    assert "hats" in w.run.problem


@pytest.mark.parametrize("way", [key for key, _ in S.WAY.options])
def test_each_way_brings_it_there_whole(w, qtbot, way):
    d, box, seen = w.display, w.display.speaking_box, []
    d.options.pick("way", way)
    d.glide_ms, home = 60, box.x()
    moved = d.leader.moved

    def watch(share):
        moved(share)
        if d.leader.travels:
            line = d.leader.tether.isVisible()
            seen.append((share, box.small, line, box.graphicsEffect() is not None))

    d.leader.moved = watch
    w.run.go("far")
    qtbot.waitUntil(lambda: d.leader.travels, timeout=3000)
    at(w, qtbot, "far")
    middle = [x for x in seen if 0.1 < x[0] < 0.95]
    assert middle and all(x[1] == (way == T.SMALL) for x in middle)
    # no line while it moves, in any way; it comes out once the box stands (not from a small one)
    goes = 1.0 if way == T.SMALL else 1 - T.COMES_OUT
    assert not any(x[2] for x in seen if 0.02 < x[0] < goes)
    assert any(x[2] for x in seen if goes < x[0] < 1) == (way != T.SMALL)
    assert any(x[3] for x in middle) == (way == T.FADE)
    assert abs(box.x() - home) > 100
    assert not box.small and box.graphicsEffect() is None and d.leader.tether.isVisible()
    assert plain(box.geometry()) == d.leader.at


def test_show_me_goes_away_and_comes_back(w, qtbot):
    d, box = w.display, w.display.speaking_box
    home, been = box.geometry(), []
    d.glide_ms = 40
    d.options.pick("pace", "1")  # slow enough to be seen on its way
    d.leader.referred.options.show_me.click()
    assert d.leader.moving and not d.leader.referred.options.isVisible()
    qtbot.waitUntil(lambda: (been.append(box.pos()), not d.leader.moving)[1], timeout=5000)
    assert box.geometry() == home
    assert max((at - home.topLeft()).manhattanLength() for at in been) > 200
    assert d.leader.referred.options.isVisible() and d.leader.tether.isVisible()
    d.leader.show_me()
    w.run.go("far")  # it does not hold up the next step
    at(w, qtbot, "far")
    assert plain(box.geometry()) == d.leader.at


def test_a_standing_label_stays_until_it_is_ticked(w, qtbot):
    d, referred = w.display, w.display.leader.referred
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
    d, labels = w.display, w.display.leader.referred.labels[:2]
    assert [x.tick.text() for x in labels] == ["1  accepts", "2  shows"]
    assert not any(isinstance(x.tick, QtWidgets.QCheckBox) for x in labels)  # nothing to tick
    assert not d.leader.tether.isVisible()
    assert all(x.line.isVisible() and x.line.thick() == d.leader.tether.thick() for x in labels)


@pytest.fixture
def panel(w):
    p = PathPanel(w.display, clock=lambda: w.now)
    w.now, w.at = 0.0, QtCore.QPoint(-9999, -9999)
    p.mouse = lambda: w.at
    p.find = lambda: w.run
    p.set_font(w.font())
    assert p.op({"op": "show", "to": "strip"})  # the person asks for it
    p.watch(False)  # the test looks by itself
    return p


def heard(panel, *kinds):
    """What the scriptpath tells on the one channel from now on, as (what, by whom); ``kinds``:
    only these (none: all but that it was asked for, opened or closed)."""
    told = []

    def hear(event, widget):
        wanted = event.what in kinds if kinds else event.what not in ("asked", "opened", "closed")
        if widget is panel and wanted:
            told.append((event.what, event.by))

    channel().told.connect(hear)
    panel.destroyed.connect(lambda: channel().told.disconnect(hear))
    return told


@pytest.fixture
def opened(panel):
    panel.pin(True)
    QtWidgets.QApplication.processEvents()  # its parts get their places one after the other
    panel.settle()
    return panel


def test_the_scriptpath_stands_at_the_bottom_left_and_moves_the_script(w, opened, qtbot):
    panel = opened
    assert panel.isVisible() and w.rect().contains(panel.geometry())
    assert w.rect().bottom() - panel.geometry().bottom() < 20
    graph = w.display._rect("graph")
    assert 0 <= panel.x() - graph.x() < 20 or panel.x() < 20
    assert panel.control.title.text() == "A tour"
    assert not w.display.speaking_box.geometry().intersects(panel.geometry())
    panel.control.strip.buttons["next"].click()
    at(w, qtbot, "far")
    assert w.display.guide.state == "driving"  # its clicks are the guide's
    order = w.children()
    assert order.index(panel) > order.index(w.display.light)  # no frame runs over it
    assert not w.display._led_elsewhere()  # the question stays in the box
    w.run.leave()
    assert not panel.isVisible()


def test_it_shows_what_is_under_it_and_the_mouse_brings_it_back(w, opened, qtbot):
    panel = opened
    d, through = w.display, Qt.WidgetAttribute.WA_TransparentForMouseEvents
    panel._covers = False
    w.graph.graph.add_node(Node("n1", "Thing", "one"))
    d._words = lambda: [panel.geometry()]  # something to read, just there
    panel.settle()
    assert panel.through == see_through.THROUGH["gives"] and panel.testAttribute(through)
    panel.grab()
    w.at = panel.mapToGlobal(panel.rect().center())
    panel.look()
    assert panel.through
    w.now += see_through.RESTS + 0.01
    panel.look()
    assert not panel.through and not panel.testAttribute(through)


# ---- in rounds, on the spot (D106) ----
def shown(w):
    return list(w.display.leader.referred.options.buttons["pace"])


def test_show_me_puts_the_pick_in_the_middle(w, qtbot):
    d, bubble = w.display, w.display.leader.referred.options
    d.glide_ms = 20
    assert shown(w) == ["0.3", "0.45", "0.75"]
    bubble.buttons["pace"]["0.75"].click()
    assert shown(w) == ["0.3", "0.45", "0.75"]
    bubble.show_me.click()
    qtbot.waitUntil(lambda: not d.leader.moving, timeout=5000)
    assert shown(w) == ["0.45", "0.75", "1"] and bubble.isVisible()
    assert bubble.buttons["pace"]["0.75"].isChecked()


def test_the_last_two_are_shown_one_after_the_other(w, qtbot):
    d, bubble, seen = w.display, w.display.leader.referred.options, []
    d.glide_ms = 20
    d.leader.referred.turn_settings()  # how it moves is a person's setting, among the box's own
    assert not bubble.compare["way"].isEnabled()
    bubble.buttons["way"]["fade"].click()
    assert bubble.compare["way"].isEnabled()
    start = d.leader._start_leg
    d.leader._start_leg = lambda way, a, b: (seen.append(way), start(way, a, b))
    home = d.speaking_box.pos()
    bubble.compare["way"].click()
    qtbot.waitUntil(lambda: not d.leader.moving, timeout=5000)
    assert seen == ["glide", "ahead", "fade", "fade"] and d.speaking_box.pos() == home
    assert d.options.now("way") == "fade" and bubble.buttons["way"]["fade"].isChecked()
    bubble.compare["way"].click()  # a step that begins ends it
    w.run.go("far")
    assert d.options.now("way") == "fade"
    at(w, qtbot, "far")


def test_what_is_settled_makes_room_and_all_can_be_asked_again(w):
    bubble = w.display.leader.referred.options
    bubble.settled["pace"].click()
    assert list(bubble.buttons) == ["across"] and bubble.isVisible()
    bubble.settled["across"].click()
    assert not bubble.buttons and bubble.show_me is None
    bubble.once_more.click()
    assert list(bubble.buttons) == ["pace", "across"]


def test_the_line_ends_as_one_picks(w):
    d = w.display
    assert d.leader.tether.end == "bracket"  # it is a wide button, like a row
    for end in ("arrow", "ball", "bracket"):
        d.options.pick("end", end)
        assert d.leader.tether.end == end and d.light.outlined == (end != "bracket")
        d.leader.tether.grab()
    assert d.leader.tether.geometry().contains(d.leader.tether._bracket.p1().toPoint())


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


def test_it_is_dragged_by_its_title_and_stays_there(w, opened, qtbot):
    panel = opened
    title, was, told = panel.control.title, panel.pos(), heard(panel)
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
    assert told == [("moved", "hand")] and w.run.cursor.at == "one"
    there = panel.pos()
    panel.place()
    assert panel.pos() == there
    assert panel.op({"op": "reset"})
    panel.pin(True)
    assert panel.pos() == was


def test_ctrl_and_the_wheel_scale_it_and_alt_makes_it_clearer(w, opened):
    panel = opened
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
    assert panel.op({"op": "reset"})
    assert not panel.unfolded and not panel.through  # the bar again
    panel.pin(True)
    assert panel.width() == wide
    panel.restore(kept)
    panel.look()
    assert panel.floats.scale == 1.1 and panel.through == pytest.approx(0.1)


def test_ctrl_and_a_right_click_open_its_options(w, opened, qtbot):
    panel = opened
    right = Qt.MouseButton.RightButton
    qtbot.mouseClick(panel.control.title, right)
    assert not panel.options.isVisible()
    qtbot.mouseClick(panel.control.title, right, CTRL)
    assert panel.options.isVisible() and list(panel.options.buttons) == ["depth", "look"]
    assert not panel.options.geometry().intersects(panel.geometry())
    assert w.rect().contains(panel.options.geometry()) and not panel.options.settled
    panel.options.buttons["depth"]["front"].click()
    assert w.display.options.now("depth") == "front"
    panel.options.compare["depth"].click()
    assert w.display.options.now("depth") == "gives"
    panel.options.end()
    assert w.display.options.now("depth") == "front"
    thick = w.display.leader.tether.look.thick
    panel.options.buttons["look"]["stronger"].click()  # one value for the card and the box
    assert panel.control.look == "stronger" and w.display.leader.look == "stronger"
    assert w.display.leader.tether.look.thick > thick
    qtbot.mouseClick(panel.control.title, right, CTRL)
    assert not panel.options.isVisible()


def test_ctrl_and_a_right_click_on_the_box_open_its_settings(w, qtbot):
    d, box = w.display, w.display.speaking_box
    bubble, right, spot = d.leader.referred.options, Qt.MouseButton.RightButton, QtCore.QPoint(5, 5)
    assert list(bubble.buttons) == ["pace", "across"]  # what the person adjusts
    qtbot.mouseClick(box, right, pos=spot)
    assert list(bubble.buttons) == ["pace", "across"]
    qtbot.mouseClick(box, right, CTRL, pos=spot)
    assert bubble.isVisible() and list(bubble.buttons) == ["way", "end", "small-shows", "look"]
    assert not bubble.settled  # a setting is not asked in rounds
    assert not bubble.geometry().intersects(box.geometry()) and w.rect().contains(bubble.geometry())
    bubble.buttons["end"]["arrow"].click()
    assert d.options.now("end") == "arrow" and d.leader.tether.end == "arrow"
    bubble.buttons["way"]["fade"].click()
    assert d.options.now("way") == "fade"
    bubble.buttons["small-shows"]["face"].click()
    assert box.bars.isHidden() and not box.face.isHidden()
    thick = d.leader.tether.look.thick
    bubble.buttons["look"]["stronger"].click()
    assert d.leader.look == "stronger" and d.leader.tether.look.thick > thick
    assert d.guide.state == "driving"  # a click there does not pause the guide
    qtbot.mouseClick(box, right, CTRL, pos=spot)  # away again: what they adjust is back
    assert bubble.isVisible() and list(bubble.buttons) == ["pace", "across"]
    d.leader.referred.adjust()  # they adjust nothing any more
    w.run.go("far")
    at(w, qtbot, "far")  # nothing is folded out: the settings are there all the same
    assert not bubble.isVisible()
    qtbot.mouseClick(box, right, CTRL, pos=spot)
    assert bubble.isVisible() and list(bubble.buttons) == ["way", "end", "small-shows", "look"]
    assert bubble.buttons["way"]["fade"].isChecked()
    qtbot.mouseClick(box, right, CTRL, pos=spot)
    assert not bubble.isVisible()


def test_behind_the_boxes_these_are_cut_out_until_the_mouse_rests_on_it(w, opened):
    panel = opened
    d = w.display
    node = QtCore.QRect(panel.pos() + QtCore.QPoint(100, 60), QtCore.QSize(80, 40))
    d.nodes = lambda: [node]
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


# ---- it folds, the distances, and what the person drags (D107) ----
def rest(w, panel, spot):
    w.at = panel.mapToGlobal(spot)
    for _ in range(2):
        panel.look()
        w.now += see_through.RESTS + 0.01


def test_it_begins_as_a_bar_that_the_resting_mouse_opens_and_a_click_pins(w, panel, qtbot):
    bar, folded = panel.geometry(), panel.folded
    assert folded.isVisible() and not panel.control.isVisible() and bar.height() > bar.width()
    assert folded.step.text() == "step 1 [3]" and folded.buttons["next"].isEnabled()
    assert w.rect().contains(bar) and folded.rect().contains(folded.box.geometry())
    for b in folded.buttons.values():
        assert b.width() >= b.sizeHint().width() and b.height() >= b.sizeHint().height()
    rest(w, panel, folded.mapTo(panel, folded.step.geometry().center()))
    assert panel.unfolded and panel.control.isVisible() and panel.width() > 4 * bar.width()
    assert panel.x() <= bar.x() and panel.geometry().right() >= bar.right()
    w.at = QtCore.QPoint(-9999, -9999)
    panel.look()
    w.now += see_through.LEAVES + 0.01
    panel.look()
    assert not panel.unfolded and panel.geometry() == bar
    told = heard(panel, "changed")
    qtbot.mouseClick(folded.step, Qt.MouseButton.LeftButton)
    w.now += 99
    panel.look()
    assert panel.unfolded and len(told) == 1 and panel.floats.pinned and panel.icon.isChecked()
    w.at = panel.icon.mapToGlobal(panel.icon.rect().center())
    panel.icon.click()
    assert not panel.unfolded and len(told) == 2 and not panel.floats.pinned
    w.now += 99
    panel.look()  # the mouse that folded it is still there
    assert not panel.unfolded


def test_the_bars_buttons_do_not_open_it_and_move_the_script(w, panel, qtbot):
    b, told = panel.folded.buttons, heard(panel, "stopped")
    rest(w, panel, b["next"].mapTo(panel, b["next"].rect().center()))
    assert not panel.unfolded
    b["next"].click()
    at(w, qtbot, "far")
    assert panel.folded.step.text() == "step 2 [3]" and w.display.guide.state == "driving"
    b["previous"].click()
    at(w, qtbot, "one")
    b["done"].click()  # the person is done with the script: the host is told, and leaves it
    assert told == [("stopped", "hand")]


def test_it_unfolds_out_of_the_bar_and_the_box_does_not_go_away_for_it(w, panel, qtbot):
    box, bar = w.display.speaking_box, panel.geometry()
    assert not box.geometry().intersects(panel._opened)
    w.display.glide_ms, stood = 40, box.pos()
    panel.pin(True)
    first = panel.mask().boundingRect()
    assert first.width() < panel.width() and first.translated(panel.pos()).contains(bar.center())
    qtbot.waitUntil(lambda: panel.mask().isEmpty(), timeout=2000)
    panel.pin(False)
    assert panel.unfolded  # on its way back
    qtbot.waitUntil(lambda: not panel.unfolded, timeout=2000)
    assert panel.geometry() == bar and panel.mask().isEmpty() and box.pos() == stood


def test_the_box_is_dragged_with_all_that_is_open_and_stays_until_the_next_step(w, qtbot):
    d, box = w.display, w.display.speaking_box
    referred = d.leader.referred
    (label,), bubble = referred.labels, referred.options
    parts = (box, label, bubble)
    was = [p.pos() for p in parts]
    by = QtCore.QPoint(260, 240)
    qtbot.mousePress(box, Qt.MouseButton.LeftButton, pos=QtCore.QPoint(5, 5))
    box.drags(box.pos() + by)
    assert [p.pos() - q for p, q in zip(parts, was, strict=True)] == [by] * 3
    line = d.leader.tether
    assert line.isVisible() and line.start.toPoint().toTuple() == d.leader.start
    assert d.leader.start in ((box.x(), box.y()), (box.x() + box.width(), box.y()))
    qtbot.mouseRelease(box, Qt.MouseButton.LeftButton, pos=QtCore.QPoint(5, 5))
    there = box.pos()
    d.room_changed()
    d._place_callout()
    assert box.pos() == there == was[0] + by and d.guide.state == "driving"
    assert bubble.isVisible() and not bubble.geometry().intersects(box.geometry())
    w.run.go("far")
    at(w, qtbot, "far")
    w.run.go("one")
    at(w, qtbot, "one")
    assert box.pos() != there


def test_dragged_to_the_edge_all_of_it_stays_in_the_window(w, qtbot):
    d, box = w.display, w.display.speaking_box
    qtbot.mousePress(box, Qt.MouseButton.LeftButton, pos=QtCore.QPoint(5, 5))
    box.drags(QtCore.QPoint(9999, 9999))
    qtbot.mouseRelease(box, Qt.MouseButton.LeftButton, pos=QtCore.QPoint(5, 5))
    parts = [box, *d.leader.referred.labels, d.leader.referred.options]
    assert all(w.rect().contains(p.geometry()) for p in parts), [p.geometry() for p in parts]
    for i, p in enumerate(parts):
        assert not any(p.geometry().intersects(q.geometry()) for q in parts[:i])


def test_what_is_put_on_the_box_or_its_labels_makes_them_go_and_nothing_else_does(w, panel):
    d, box = w.display, w.display.speaking_box
    assert d.leader.grab()
    d.leader.drag(QtCore.QPoint(700, 520))  # where there is room around it
    d.leader.drop()
    bubble, stood = d.leader.referred.options, box.pos()

    def put(at):
        panel.floats = panel.floats.moved(panel._room, plain(QtCore.QRect(at, panel.size())))
        panel.place()
        d.room_changed()

    put(QtCore.QPoint(w.width() - 100, w.height() - 300))
    assert box.pos() == stood
    put(bubble.geometry().center())
    assert not bubble.geometry().intersects(panel.geometry())
    put(box.pos())
    assert not box.geometry().intersects(panel.geometry()) and bubble.isVisible()


def test_the_small_form_shows_what_one_picks_and_comparing_shows_it(w, qtbot):
    d, box = w.display, w.display.speaking_box
    d.options.pick("small-shows", "face")
    assert box.bars.isHidden() and not box.face.isHidden()
    d.options.pick("small-shows", "bars")
    assert box.face.isHidden() and not box.bars.isHidden()
    d.leader.referred.turn_settings()  # among the box's own settings
    d.glide_ms, seen = 30, []
    d.leader.referred.options.compare["small-shows"].click()  # the one before, then this one
    qtbot.waitUntil(lambda: (seen.append(box.small), not d.leader.moving)[1], timeout=5000)
    assert seen[0] and not box.small and d.options.now("small-shows") == "bars"


def test_another_distance_counts_when_it_comes_back(w, qtbot):
    from graphkit_core.speaking_box.stand import gaps

    d, box = w.display, w.display.speaking_box
    before = gaps(plain(box.geometry()), plain(d._rect("accept")))
    d.options.pick("down", "2")
    d.glide_ms = 20
    d.leader.show_me()
    qtbot.waitUntil(lambda: not d.leader.moving, timeout=5000)
    after = gaps(plain(box.geometry()), plain(d._rect("accept")))
    assert after[1] - before[1] > 40, (before, after)


# ---- the scriptpath as a described component (D88 to D90): one door, one channel ----
def test_it_is_asked_through_one_door_by_the_hand_and_by_a_script(w, qtbot):
    panel = PathPanel(w.display, clock=lambda: 0.0)
    panel.find = lambda: w.run
    panel.set_font(w.font())
    panel.watch(False)
    told = heard(panel, "asked", "opened", "closed", "moved", "resized", "changed")
    d = panel.describes
    assert (
        d.shows == ("hidden", "strip", "open") and d.starts == "strip" and panel.level == "hidden"
    )
    assert d.takes == ("show", "place", "zoom", "show through") and d.opens_after_resting == 0.35
    # a script asks by its switch: that counts as the person's, and is told as the script's
    assert panel.op({"op": "show", "to": "strip", "by": "script"})
    assert panel.isVisible() and panel.level == "strip" and not panel.unfolded
    assert told == [("asked", "script"), ("opened", "script")]
    del told[:]
    assert panel.op({"op": "show", "to": "open"})  # the hand: pinned open
    panel.settle()
    assert panel.level == "open" and panel.unfolded and panel.floats.pinned
    assert told == [("asked", "hand"), ("changed", "hand"), ("opened", "hand")]
    del told[:]
    was = panel.pos()
    assert panel.op({"op": "place", "to": [0.5, 0.0], "by": "script"})
    assert panel.pos() != was and panel.floats.share == (0.5, 0.0)
    assert panel.op({"op": "zoom", "to": 1.3})
    assert panel.floats.scale == 1.3
    assert panel.op({"op": "show through", "to": 0.4, "by": "script"})
    assert dict(panel.floats.clear) == {"gives": 0.4}
    assert told == [("moved", "script"), ("resized", "hand"), ("changed", "script")]
    # what the person set is theirs until they ask again: an agent is refused, and nothing moves
    there, kept = panel.pos(), panel.floats
    for op in (
        {"op": "place", "to": [0, 1]},
        {"op": "zoom", "to": 1},
        {"op": "show through", "to": 0.1},
        {"op": "show", "to": "strip"},
        {"op": "show", "to": "hidden"},
        {"op": "reset"},
    ):
        assert not panel.op({**op, "by": "agent"})
        with pytest.raises(Refused, match="stays as the person set it"):
            panel.op({**op, "by": "agent"}, strict=True)
    assert panel.pos() == there and panel.floats == kept and panel.level == "open"
    assert panel.op(
        {"op": "zoom", "to": 1.3, "by": "agent"}
    )  # saying again what is so is let through
    with pytest.raises(LayoutError, match="does not take 'size'"):
        panel.op({"op": "size", "to": [3, 4]}, strict=True)
    assert not panel.op({"op": "show", "to": "full"})  # a level it has not
    # "reset" asks for the default; then it is nobody's, and an agent may ask
    assert panel.op({"op": "reset", "by": "script"})
    assert panel.floats == type(panel.floats)() and panel.level == "strip"
    assert panel.op({"op": "zoom", "to": 0.9, "by": "agent"}) and panel.floats.scale == 0.9
    assert panel.op({"op": "show", "to": "hidden", "by": "agent"}) and not panel.isVisible()
    assert panel.level == "hidden" and not panel.on


def test_what_the_resting_pointer_does_is_the_rules_and_never_undoes_a_pin(w, panel):
    told = heard(panel, "asked", "opened", "closed")
    rest(w, panel, panel.folded.mapTo(panel, panel.folded.step.geometry().center()))
    assert panel.unfolded and told == [("opened", "rule")]  # nobody asked: the pointer rested
    w.at = QtCore.QPoint(-9999, -9999)
    panel.look()
    w.now += see_through.LEAVES + 0.01
    panel.look()
    assert not panel.unfolded and told == [("opened", "rule"), ("closed", "rule")]
    assert panel.op({"op": "show", "to": "open"})
    w.now += 99
    panel.look()  # the pointer is away for long: the pin is the person's, and holds
    assert panel.unfolded and panel.level == "open"
    panel.over()  # the script is over: the next one begins without it, and the pin is kept
    assert not panel.isVisible() and not panel.on and panel.floats.pinned
    assert panel.op({"op": "show", "to": "strip", "by": "script"})
    assert panel.isVisible() and panel.unfolded  # as the person pinned it


def test_it_goes_by_what_its_description_says(w):
    from graphkit_core.mwidget.kinds import described

    slow = described("floating panel", opens_after_resting=2.0, in_the_way="stays in front")
    w.display.options = None  # no person's setting: what it declares counts
    panel = PathPanel(w.display, slow, {"wide": 30}, clock=lambda: w.now)
    w.now, w.at = 0.0, QtCore.QPoint(-9999, -9999)
    panel.mouse = lambda: w.at
    panel.find = lambda: w.run
    panel.set_font(w.font())
    assert panel.op({"op": "show", "to": "strip"})
    panel.watch(False)
    assert panel._depth() == see_through.FRONT and panel.folds.rests == 2.0
    rest(w, panel, panel.folded.mapTo(panel, panel.folded.step.geometry().center()))
    assert not panel.unfolded  # the usual 0.35 s are not enough for this one
    w.now += 2.0
    panel.look()
    assert panel.unfolded and panel.width() <= 30 * panel.fontMetrics().height()


# ---- the options as a described component (D88 to D90): entries, one door, one channel ----
def test_the_options_draw_entries_and_settings_and_answers_are_built(w):
    from graphkit_core.options.entries import Entry, setting

    from qt_graphkit.widgets.options import DRAWS, Options

    options = w.display.box_options
    assert isinstance(options, Options) and options is w.display.leader.referred.options
    d = options.describes
    assert d.shows == ("hidden", "open") and d.starts == "hidden" and d.takes == ("show",)
    assert options.entries == (setting("pace"), setting("across"))  # as the step names them
    assert options.shown() == options.entries and list(options.buttons) == ["pace", "across"]
    assert set(DRAWS) == {"setting", "answer"}  # the other two kinds are data, with no drawer yet
    more = Entry("more", says="Why two distances?")
    with pytest.raises(KeyError):
        options.fill([setting("pace"), more], w.display.options, w.font())
    options.fill([setting("down"), setting("pace"), setting("across")], w.display.options, w.font())
    assert list(options.buttons) == ["down", "pace"]  # in rounds: two at a time, in their order
    options.fill([setting("way"), setting("end")], w.display.options, w.font(), rounds=False)
    assert list(options.buttons) == ["way", "end"] and not options.settled


def test_the_options_are_asked_through_one_door_by_a_script_and_by_the_hand(w, qtbot):
    d, options = w.display, w.display.box_options
    told = heard(options, "asked", "opened", "closed")
    assert options.wanted and options.isVisible()  # the person asked for them, in the menu
    assert options.door.set_by("self", "show") == "hand"
    d.speaking_box.options.click()  # the box's own button: the hand folds them away
    assert not options.wanted and not options.isVisible()
    assert told == [("asked", "hand"), ("closed", "hand")]
    assert options.op({"op": "show", "to": "open", "by": "script"})
    assert options.wanted and told[-1] == ("asked", "script")
    assert not options.op({"op": "show", "to": "hidden", "by": "agent"})  # not an agent's to fold
    with pytest.raises(Refused, match="stays as the person set it"):
        options.op({"op": "show", "to": "hidden", "by": "agent"}, strict=True)
    with pytest.raises(LayoutError, match="does not take 'place'"):
        options.op({"op": "place", "to": [0, 0]}, strict=True)
    assert options.wanted
    del told[:]
    d.leader.referred.adjust()  # they adjust nothing any more
    del told[:]
    w.run.go("far")  # the work moves on: what was asked for lets go, and a step asks for none
    at(w, qtbot, "far")
    assert not options.wanted and not options.isVisible()
    assert ("asked", "script") in told
    assert options.op({"op": "show", "to": "open"}) and options.wanted  # the hand asks
    options.release()  # as its owner says when a step is over
    assert not options.wanted and options.door.set_by("self", "show") == "rule"


def test_settled_show_me_and_compare_ask_graphkit_core(w, qtbot):
    d, options = w.display, w.display.box_options
    d.glide_ms = 20
    options.buttons["across"]["2"].click()
    options.compare["across"].click()  # seen only as the box goes: there and back, twice
    assert options.showing.comparing == "across" and d.options.now("across") == "1.5"
    qtbot.waitUntil(lambda: not d.leader.moving, timeout=5000)
    assert not options.showing.comparing and d.options.now("across") == "2"
    options.settled["pace"].click()
    assert d.options.settled == {"pace"} and list(options.buttons) == ["across"]
    options.settled["across"].click()
    options.once_more.click()
    assert not d.options.settled and list(options.buttons) == ["pace", "across"]


def test_with_reduced_motion_the_options_and_the_scriptpath_do_not_unfold_or_fade(w, panel, qtbot):
    from qt_graphkit.widgets import arranger

    arranger.set_motion(w, "reduced")
    d, options = w.display, w.display.box_options
    d.glide_ms = 60  # things would glide
    d.speaking_box.options.click()
    d.speaking_box.options.click()
    assert options.isVisible() and options.geometry() == options._whole  # at once as large as it is
    assert not arranger.running(options, "unfold")
    panel.pin(True)
    assert panel.unfolded and panel.mask().isEmpty() and not arranger.running(panel, "unfold")
    panel._covers = True
    d._words = lambda: [panel.geometry()]
    panel._looked = 0.0
    panel.look()
    assert panel.through == see_through.THROUGH["gives"] and not arranger.running(panel, "fade")
