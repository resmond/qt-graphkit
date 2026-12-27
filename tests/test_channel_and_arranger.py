"""The one channel of events and the one place that waits and glides (D89, patterns 4 and 6)."""

import pytest
from graphkit_core.components import words as W
from graphkit_core.components.events import Event
from PySide6.QtTest import QTest

from qt_graphkit._qt import Qt, QtCore, QtWidgets
from qt_graphkit.widgets import arranger, channel

LEFT = Qt.MouseButton.LeftButton
AWAY = QtCore.QRect(200, 100, 80, 40)


def settle():
    for _ in range(4):
        QtWidgets.QApplication.processEvents()


def gone(widget):
    widget.setParent(None)
    widget.deleteLater()
    QtWidgets.QApplication.sendPostedEvents(widget, QtCore.QEvent.Type.DeferredDelete)


@pytest.fixture
def win(qtbot):
    w = QtWidgets.QWidget()
    qtbot.addWidget(w)
    w.resize(600, 400)
    w.box = QtWidgets.QFrame(w)
    w.box.setGeometry(0, 0, 80, 40)
    channel.mark(w.box, "box")
    w.button = QtWidgets.QPushButton("x", w.box)
    w.show()
    qtbot.waitExposed(w)
    w.told = []
    hear = lambda event, widget: w.told.append((event, widget))  # noqa: E731
    channel.channel().told.connect(hear)
    yield w
    channel.channel().told.disconnect(hear)


def acts(win):
    return [(e.what, e.where, e.control) for e, _ in win.told]


def test_a_click_is_told_once_and_its_release_after_its_own_work(win):
    who = QtCore.QObject(win)
    channel.watch_hand(who, True)
    win.button.setProperty(channel.CONTROL, "close")
    win.button.clicked.connect(lambda: channel.tell(Event(W.CLOSED, "box", W.HAND), win.box))
    QTest.mouseClick(win.button, LEFT)
    settle()
    assert acts(win) == [
        (W.PRESS, "box", "close"),
        (W.CLOSED, "box", ""),
        (W.RELEASE, "box", "close"),
    ]
    channel.watch_hand(who, False)
    QTest.mouseClick(win.button, LEFT)
    settle()
    assert acts(win)[3:] == [(W.CLOSED, "box", "")]  # nobody listens for the hand


def test_a_button_that_its_click_takes_away_is_still_released(win):
    who = QtCore.QObject(win)
    channel.watch_hand(who, True)
    QTest.mousePress(win.button, LEFT)
    QTest.mouseRelease(win.button, LEFT)
    gone(win.button)
    settle()
    event, widget = win.told[-1]
    assert (event.what, event.where) == (W.RELEASE, "box") and widget is win
    channel.watch_hand(who, False)


def test_a_listener_that_is_destroyed_listens_no_more(win):
    who = QtWidgets.QWidget()
    channel.watch_hand(who, True)
    gone(who)
    QTest.mouseClick(win.button, LEFT)
    settle()
    assert not win.told


def test_a_glide_goes_to_its_place_and_reduced_motion_has_none(win, qtbot):
    arranger.glide(win.box, AWAY)
    assert arranger.gliding(win.box) and win.box.geometry() != AWAY
    qtbot.waitUntil(lambda: win.box.geometry() == AWAY)
    arranger.set_motion(win, "reduced")
    home = QtCore.QRect(0, 0, 80, 40)
    arranger.glide(win.box, home)
    assert win.box.geometry() == home and not arranger.gliding(win.box)


def test_a_glide_stands_still_under_a_pressed_mouse(win, qtbot):
    arranger.glide(win.box, AWAY)
    QTest.mousePress(win, LEFT, pos=QtCore.QPoint(500, 300))
    at = win.box.geometry()
    QTest.qWait(300)
    assert win.box.geometry() == at != AWAY
    QTest.mouseRelease(win, LEFT, pos=QtCore.QPoint(500, 300))
    qtbot.waitUntil(lambda: win.box.geometry() == AWAY)


def test_a_widget_destroyed_as_it_glides_is_forgotten(win):
    arranger.glide(win.box, AWAY)
    gone(win.box)
    QTest.mouseClick(win, LEFT, pos=QtCore.QPoint(500, 300))  # nothing is paused
    settle()
    assert not arranger._glides().now


def test_many_asks_in_a_burst_are_one_act(win):
    done = []
    for i in range(5):
        arranger.soon(win, "it", lambda i=i: done.append(i))
    settle()
    assert done == [4]
