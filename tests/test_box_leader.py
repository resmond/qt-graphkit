"""The speaking box goes along with a guide script (D103)."""

import math

import pytest
from graphkit_core.model import Node
from graphkit_core.screen_map import SCOPE, shared
from graphkit_core.sequence.run import ScriptRun
from graphkit_core.sequence.script import read_script
from graphkit_core.talk import Aloud
from graphkit_core.talk.controls import ON, SPEAKING
from test_guide import Window
from test_talk_panel import FakeVoice

from qt_graphkit._qt import Qt, QtCore, QtWidgets
from qt_graphkit.widgets import GuideDisplay
from qt_graphkit.widgets.mwidget import MWidgetCardBody
from qt_graphkit.widgets.pointing import plain

SCRIPT = """
kind = "guide script"
title = "A tour"
[[step]]
name = "button"
title = "The button"
target = "accept"
text = "It accepts."
spoken = "This button is yours to press."
question = "Is it clear?"
spoken_question = "Is it clear to you?"
[[step]]
name = "pressed"
title = "Pressed"
press = ["show"]
target = "rows:row 3"
text = "A row."
spoken = "This is a row."
scope = ["show"]
[[step]]
name = "whole"
title = "All of it"
target = "graph"
text = "The graph."
[[step]]
name = "end"
title = "The end"
text = "Thank you."
"""


@pytest.fixture
def led(qtbot):
    w = Window()
    w.resize(1500, 1000)
    qtbot.addWidget(w)
    w.show()
    qtbot.waitExposed(w)
    d = w.display = GuideDisplay(w)
    d.glide_ms = 0
    d.speaking_box.deaf_ms = 0
    d.add("show", "Show in view", w.show_button, safe=True)
    d.add("accept", "Accept", w.accept)
    d.add_list("rows", "Rows", w.rows, safe=True)
    d.add("graph", "The graph", w.graph)
    d.add_nodes(w.graph)
    w.talk = d.guide.talk
    w.talk.voice = FakeVoice()
    w.talk.choose(SPEAKING, ON)
    w.beside = QtWidgets.QWidget()
    qtbot.addWidget(w.beside)
    d.lead_from(w.beside)
    w.run = ScriptRun(read_script(SCRIPT), d.guide)
    w.run.next()
    d.choose("Start")
    yield w
    d.clear()


def at(led, qtbot, step):
    qtbot.waitUntil(lambda: led.run.cursor.at == step and led.run._shown(), timeout=4000)


def test_it_points_by_itself_and_the_loose_pointer_is_gone(led, qtbot):
    at(led, qtbot, "button")
    d = led.display
    box, target = d.speaking_box.geometry(), d._rect("accept")
    line = d.leader.tether
    assert line.isVisible() and not d.pointer.isVisible() and d.light.isVisible()
    assert not box.intersects(target) and led.rect().contains(box)
    near = target.adjusted(-8, -8, 8, 8)
    assert near.contains(line.tip.toPoint())
    assert math.dist(d.leader.start, (line.start.x(), line.start.y())) == 0
    assert line.testAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)


def test_it_glides_there_with_its_new_words_and_the_line_comes_at_the_end(led, qtbot):
    at(led, qtbot, "button")
    d = led.display
    assert d.leader.grab()
    d.leader.drag(QtCore.QPoint(1200, 20))  # from where the person put it
    d.leader.drop()
    d.glide_ms = 200
    before = d.speaking_box.pos()
    led.run.go("whole")
    qtbot.waitUntil(lambda: d.leader.travels and d.speaking_box.pos() != before, timeout=3000)
    assert d.speaking_box.isVisible() and "The graph." in d.speaking_box.markdown
    assert not d.leader.tether.isVisible() and not d.light.isVisible()
    at(led, qtbot, "whole")
    assert plain(d.speaking_box.geometry()) == d.leader.at


def test_on_its_way_to_a_press_it_is_small_and_then_whole_again(led, qtbot):
    at(led, qtbot, "button")
    d, seen = led.display, []
    led.show_button.clicked.connect(lambda: seen.append(d.speaking_box.small))
    led.run.go("pressed")
    at(led, qtbot, "pressed")
    assert seen == [True] and not d.speaking_box.small
    assert d.speaking_box.words.isVisible()
    scope = [p.at for p in d.leader.measure(d._at).parts if p.role == SCOPE]
    assert plain(d._rect("show")) in scope
    assert not any(shared(r, d.leader.at) for r in scope)


def test_a_large_target_has_a_frame_and_no_line(led, qtbot):
    led.graph.graph.add_node(Node("n1", "Thing", "one"))
    led.run.go("whole")
    at(led, qtbot, "whole")
    d = led.display
    large = d.leader.measure("graph").large
    assert d.light.isVisible() and d.leader.tether.isVisible() != large


def test_the_question_stands_in_the_window_that_leads(led, qtbot):
    at(led, qtbot, "button")
    box = led.display.speaking_box
    assert box.question.isVisible()  # no window leads: else nobody would see it
    led.beside.show()
    box._fit()
    assert not box.question.isVisible() and not box.line.isVisible() and box.words.isVisible()
    led.talk.voice.done("")  # now it is asked, and the box keeps to what it explains
    assert led.talk.aloud().asks and led.talk.voice.said[-1] == "Is it clear to you?"
    assert box.speaks == "This button is yours to press." and not box._reads
    led.run.guide.pause()  # another matter: the ways on have to be read
    assert box.question.isVisible() and "Carry on" in box.buttons


def test_shrunk_to_bars_and_back_by_the_person(led, qtbot, monkeypatch):
    at(led, qtbot, "button")
    d, box, told = led.display, led.display.speaking_box, []
    d.shrinks.append(told.append)
    size, corner = box.size(), d.leader.start
    qtbot.mouseClick(box.shrink, Qt.MouseButton.LeftButton)
    assert box.small and box.pill.isVisible() and not box.words.isVisible() and told == [True]
    assert box.width() < size.width() and box.height() < size.height()
    assert d.leader.start == corner and d.leader.tether.isVisible()  # it still points
    assert plain(box.geometry()) == d.leader.at
    assert box.buttons["Next"].isVisible()  # no other window has a way on
    led.beside.show()
    box._fit()
    assert not box.buttons["Next"].isVisible()
    said = box.speaks
    monkeypatch.setattr(led.talk, "aloud", lambda: Aloud("saying", said, loud=0.8))
    qtbot.waitUntil(lambda: (d._follow_voice(), max(box.bars.bars.levels))[1] == 0.8)
    monkeypatch.undo()
    qtbot.mouseClick(box.grow, Qt.MouseButton.LeftButton)
    assert not box.small and box.words.isVisible() and box.size().width() == size.width()


def test_shrunk_it_stays_so_from_step_to_step_but_not_without_a_voice(led, qtbot):
    at(led, qtbot, "button")
    box = led.display.speaking_box
    qtbot.mouseClick(box.shrink, Qt.MouseButton.LeftButton)
    led.run.go("pressed")
    at(led, qtbot, "pressed")
    assert box.small and led.display.leader.tether.isVisible()
    led.run.go("whole")  # this one has no words of the voice's own: it can only be read
    at(led, qtbot, "whole")
    assert not box.small and box.text.isVisible()


def test_the_zones_are_shown_when_asked_for_and_take_no_click(led, qtbot):
    at(led, qtbot, "button")
    layer = led.display.leader.layer
    assert not layer.isVisible()
    led.display.leader.show_zones(True)
    assert layer.isVisible() and layer.zones and layer.geometry() == led.rect()
    assert layer.testAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
    taken = layer.screen_map.taken()
    assert not any(shared(z.at, t) for z in layer.zones for t in taken)
    layer.grab()  # it is drawn without a fault
    led.display.leader.show_zones(False)
    assert not layer.isVisible()


def test_each_look_points_more_strongly(led, qtbot):
    at(led, qtbot, "button")
    leader, wide, grounds = led.display.leader, [], []
    for name in ("calmer", "rich", "stronger"):
        leader.set_look(name)
        wide.append(leader.tether.look.thick)
        grounds.append(leader.box.palette().window().color().hsvSaturation())
    assert wide == sorted(set(wide)) and grounds == sorted(set(grounds))


def test_when_the_script_is_over_nothing_of_it_stays(led, qtbot):
    at(led, qtbot, "button")
    led.run.leave()
    d = led.display
    for part in (d.leader.tether, d.speaking_box, d.light, d.pointer):
        assert not part.isVisible()
    d.guide.start("An agent")
    d.choose("Start")
    d.guide.point("accept", "Look here.")
    assert d.pointer.isVisible() and not d.leader.tether.isVisible()


def test_a_card_is_on_the_map_and_the_line_lies_over_it(led, qtbot):
    at(led, qtbot, "button")
    d = led.display
    card = MWidgetCardBody.__new__(MWidgetCardBody)
    QtWidgets.QFrame.__init__(card, led)  # its frame is all that counts here
    card.setGeometry(1150, 300, 320, 400)
    row = QtWidgets.QPushButton("Clear", card)
    row.setGeometry(20, 180, 200, 30)
    d.add("clear", "Clear", row)
    card.show()
    card.raise_()
    d.guide.scripted  # noqa: B018 - it still leads
    d.move_to("clear", lambda: None)
    screen = d.leader.measure("clear")
    assert plain(card.geometry()) in screen.scope
    assert not shared(d.leader.at, plain(card.geometry()))
    order = led.children()
    d.leader.point()
    assert d.leader.tether.isVisible()
    assert order.index(card) < led.children().index(d.leader.tether)
