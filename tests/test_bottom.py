"""The controls along the bottom of the window (D72), offscreen: the View-like card, the message
bubble over the graph and the talk panel stand on one line, open upwards when asked and never
cover each other."""

import pytest
from graphkit_core.mwidget import Defaults, Item, Spec, Store
from graphkit_core.mwidget.bottom import Order

from qt_graphkit._qt import QtCore, QtWidgets
from qt_graphkit.widgets import Bottom, GuideDisplay, MWidgets
from qt_graphkit.widgets.overlays import MessageBubble, window_room
from qt_graphkit.widgets.unfolding import UnfoldingBody

ORDER = Order(left=("view", "messages"), right=("talk-panel",))


def spec(name, place, shape="card"):
    items = tuple(Item(f"a{i}", f"An action of {name}", "action") for i in range(4))
    return Spec(name, name.title(), shape, place, items)


def settle():
    for _ in range(6):
        QtWidgets.QApplication.processEvents()


@pytest.fixture
def win(qtbot, tmp_path):
    w = QtWidgets.QMainWindow()
    qtbot.addWidget(w)
    middle = QtWidgets.QWidget()
    w.setCentralWidget(middle)
    w.graph = QtWidgets.QScrollArea(middle)  # the graph's view, inside a frame of 6 px
    w.statusBar().showMessage("ready")
    w.resize(1200, 800)
    w.show()
    qtbot.waitExposed(w)
    w.graph.setGeometry(middle.rect().adjusted(6, 6, -6, -6))
    w.bubble = MessageBubble(w.graph, host=middle)
    specs = {
        "view": spec("view", "bottom-left"),
        "other": spec("other", "top-right"),
        "talk-panel": spec("talk-panel", "bottom-right"),
    }
    w.mw = MWidgets(specs, Store(tmp_path / "own.json"), Defaults(tmp_path / "rules.json"))
    w.bottom = Bottom(w, ORDER)
    w.mw.stand_along(w.bottom)
    w.bubble.stand_along(w.bottom)
    w.display = GuideDisplay(w)
    w.talk = w.display.receding
    w.talk.start()
    w.talk.stand_along(w.bottom, "talk-panel")
    w.view = w.mw.make_card("view", w, UnfoldingBody)
    w.other = w.mw.make_card("other", w)
    for card in (w.talk, w.view, w.other):
        card._timer.stop()
    settle()
    yield w
    w.display.clear()


def box(win, widget):
    return QtCore.QRect(widget.mapTo(win, QtCore.QPoint(0, 0)), widget.size())


def test_the_label_and_the_message_rest_side_by_side_on_one_line(win):
    win.bubble.setText("28 nodes shown")
    settle()
    label, message = box(win, win.view.chip), box(win, win.bubble)
    assert label.bottom() == message.bottom() < win.statusBar().y()
    assert label.right() < message.left() < label.right() + 20


def test_the_line_stays_as_messages_come_and_go(win):
    before = box(win, win.view.chip)
    win.bubble.setText("28 nodes shown")
    settle()
    assert box(win, win.view.chip) == before
    win.bubble.dismiss()
    settle()
    assert box(win, win.view.chip) == before


def test_a_listed_card_opens_when_asked_and_not_by_the_pointer(win):
    at = win.view.chip.geometry().center()
    corner = win.other.chip.geometry().center()
    win.view.cursor, win.other.cursor = lambda: at, lambda: corner
    win.view.look()
    win.other.look()
    assert win.view.state == "label" and win.other.state == "peek"  # not listed: as before
    win.view.click()
    assert win.view.state == "peek"
    win.view.click()
    assert win.view.state == "label"


def test_open_bodies_stand_above_the_line_and_beside_each_other(win):
    win.bubble.setText("28 nodes shown")
    win.view.click()
    win.talk.click()
    settle()
    boxes = [box(win, w) for w in (win.view.chip, win.bubble, win.view.panel, win.talk.panel)]
    for i, a in enumerate(boxes):
        assert window_room(win).contains(a)
        assert not any(a.intersects(b) for b in boxes[i + 1 :])
    assert win.view.chip.isVisible() and win.talk.chip.isVisible()  # for the second click


def test_an_open_body_goes_down_again_when_a_tall_message_leaves(win):
    win.view.click()
    settle()
    low = box(win, win.view.panel).bottom()
    win.bubble.setText("one line\nand another\nand a third")
    settle()
    assert box(win, win.view.panel).bottom() < low
    win.bubble.dismiss()
    settle()
    assert box(win, win.view.panel).bottom() == low


def test_all_follow_the_window(win):
    win.bubble.setText("28 nodes shown")
    win.talk.click()
    win.resize(1000, 600)
    settle()
    win.graph.setGeometry(win.centralWidget().rect().adjusted(6, 6, -6, -6))
    settle()
    for w in (win.view.chip, win.bubble, win.talk.panel):
        assert window_room(win).contains(box(win, w))
    assert box(win, win.view.chip).bottom() == box(win, win.bubble).bottom()


def test_a_card_put_elsewhere_by_the_person_stays_there(win):
    win.view.click()
    win.view.panel.land("top-right")
    settle()
    win.bubble.setText("28 nodes shown")
    settle()
    at = box(win, win.view.panel)
    assert at.top() < 100 and at.right() > win.width() - 60
    assert box(win, win.bubble).left() < 40  # its place at the bottom is free
    win.view.panel.land("bottom-left")
    settle()
    assert box(win, win.view.panel).left() < 40
    win.talk.click()
    win.talk.panel.set_share(0.5, 0.1)
    was = box(win, win.talk.panel)
    win.bottom.arrange()
    assert box(win, win.talk.panel) == was


def test_only_what_the_order_lists_can_be_added(win):
    assert not win.bottom.lists("other") and win.other.chip.y() < 100
    with pytest.raises(ValueError, match="does not list other"):
        win.bottom.add("other", win.other.chip)
    lone = MessageBubble(win.graph, host=win.centralWidget())
    lone.stand_along(win.bottom, "lone")  # not listed: it places itself, as before
    lone.setText("hello")
    assert box(win, lone).left() == box(win, win.graph.viewport()).left() + 10
