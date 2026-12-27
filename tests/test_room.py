"""Room for what is in focus (D43): acts, strips, the person's hand, and everything back."""

import pytest
from graphkit_core.space import review_plan
from PySide6.QtTest import QTest

from qt_graphkit._qt import Qt, QtCore, QtWidgets
from qt_graphkit.widgets import GraphWidget, GuideDisplay, MakeRoom
from qt_graphkit.widgets.arranger import gliding

CODE = {"part": (500, 300), "full": (700, 420), "wish": (1000, 900)}
LEFT = Qt.MouseButton.LeftButton


@pytest.fixture
def host(qtbot):
    gw = GraphWidget()
    qtbot.addWidget(gw)
    gw.resize(1200, 700)
    gw.display = GuideDisplay(gw)
    gw.display.glide_ms = 0
    gw.folds = []
    gw.writing = False

    def plan(names):
        return review_plan({n: gw.room.strip_size(n) for n in names}, CODE, (420, 400))

    gw.room = room = MakeRoom(gw, gw.display, plan)
    room.move_ms = 0
    room.add("lenses", "Lenses", folded=lambda on: gw.folds.append(on))
    room.add("code", "Code", held=lambda card: gw.writing)
    gw.lenses = gw.add_card("Lenses", anchor="top-left", size=(0.4, 0.88), closable=True)
    gw.code = gw.add_card("Code", anchor="bottom-right", size=(0.3, 0.4), closable=True)
    for name, card in (("lenses", gw.lenses), ("code", gw.code)):
        card.edit = QtWidgets.QLineEdit()
        card.set_content(card.edit)
        card.show()
        card.place()
        card.closed.connect(lambda n=name, c=card: (c.hide(), room.closed(n)))
    gw.show()
    qtbot.waitExposed(gw)
    QtWidgets.QApplication.processEvents()
    room.opened("lenses", gw.lenses)
    room.opened("code", gw.code)
    yield gw
    room.set_on(False)
    gw.display.clear()


def settle():
    for _ in range(4):
        QtWidgets.QApplication.processEvents()


def click(widget, where=None):
    QTest.mouseClick(widget, LEFT, pos=where or widget.rect().center())
    settle()


def graph(host):
    port = host.room.view.viewport()
    click(port, QtCore.QPoint(port.width() // 2, port.height() - 12))


def test_off_nothing_changes(host):
    before = host.lenses.geometry(), host.code.geometry()
    click(host.code.edit)
    graph(host)
    assert (host.lenses.geometry(), host.code.geometry()) == before
    assert host.display.target("strip.code") is None


def test_a_click_in_the_code_gives_it_room_and_its_closing_gives_it_back(host):
    before = host.lenses.geometry()
    host.room.set_on(True)
    settle()
    assert host.lenses.geometry() == before  # nothing until an act
    click(host.code.edit)
    assert host.code.width() >= 700 and host.code.height() >= 420
    assert host.room.forms["lenses"] == "strip" and host.lenses.isHidden()
    assert host.room.showing("lenses").level == "strip"  # in the one set of words
    assert host.room.showing("code").level in ("open", "full")
    strip = host.room._panels["lenses"].strip
    assert strip.isVisible() and not strip.geometry().intersects(host.code.geometry())
    assert host.folds == [True]
    host.code.close_button.click()
    settle()
    assert host.lenses.isVisible() and host.lenses.geometry() == before
    assert not strip.isVisible() and host.folds == [True, False]


def test_a_strip_unfolds_on_a_click_and_the_guide_is_told_of_it(host):
    host.room.set_on(True)
    click(host.code.edit)
    host.display.add("lenses.edit", "A box", host.lenses.edit)
    seen = host.display.target("lenses.edit")
    assert not seen.visible and "press strip.lenses" in seen.note
    assert host.display.target("strip.lenses").safe
    click(host.room._panels["lenses"].strip)
    assert host.lenses.isVisible() and host.room.forms["lenses"] == "full"
    assert host.display.target("lenses.edit").visible


def test_the_graph_in_focus_folds_what_covers_it(host):
    host.room.set_on(True)
    graph(host)
    assert host.room.forms == {"lenses": "strip", "code": "strip"} or host.code.isHidden()


def test_the_pointer_arriving_is_an_act_and_a_mouse_passing_is_none(host):
    host.room.set_on(True)
    QTest.mouseMove(host.code.edit)
    settle()
    assert host.room.attention.focus == ""
    host.display.add("code.edit", "A box", host.code.edit)
    host.display.move_to("code.edit", lambda: None)
    settle()
    assert host.room.attention.focus == "code" and host.code.width() >= 700


def test_what_the_person_resizes_stays_until_it_closes(host):
    host.room.set_on(True)
    click(host.lenses.edit)
    host.lenses.resize(500, 600)
    host.lenses._resized()
    settle()
    mine = host.lenses.geometry()
    click(host.code.edit)
    assert host.lenses.geometry() == mine and host.lenses.isVisible()
    assert not host.code.geometry().intersects(mine)
    host.lenses.close_button.click()
    host.lenses.show()
    host.room.opened("lenses", host.lenses)
    settle()
    click(host.code.edit)
    assert host.lenses.isHidden()  # it takes part again


def test_dragging_takes_it_from_where_it_is(host):
    host.room.set_on(True)
    click(host.code.edit)
    was, bar = host.code.geometry(), host.code.title_bar
    start = QtCore.QPoint(60, 8)
    QTest.mousePress(bar, LEFT, pos=start)
    QTest.mouseMove(bar, start + QtCore.QPoint(-20, 10))
    QTest.mouseRelease(bar, LEFT, pos=start)
    settle()
    assert host.code.size() == was.size() and host.code.pos() != was.topLeft()
    now = host.code.geometry()
    graph(host)
    assert host.code.geometry() == now


def test_nothing_moves_under_a_pressed_mouse_or_while_typing(qtbot, host, monkeypatch):
    host.room.set_on(True)
    before = host.code.geometry()
    down = [LEFT]
    monkeypatch.setattr(QtWidgets.QApplication, "mouseButtons", staticmethod(lambda: down[0]))
    host.room.focus("code")
    settle()
    assert host.code.geometry() == before
    down[0] = Qt.MouseButton.NoButton
    host.code.edit.setFocus()
    QTest.keyClick(host.code.edit, "a")
    QTest.qWait(200)
    assert host.code.geometry() == before
    qtbot.waitUntil(lambda: host.code.width() >= 700, timeout=4000)


def test_a_panel_with_a_comment_being_written_is_left_alone(host):
    host.room.set_on(True)
    before, host.writing = host.code.geometry(), True
    graph(host)
    assert host.code.isVisible() and host.code.geometry() == before


def test_the_window_resized_and_the_setting_switched_off(host):
    before = host.lenses.geometry(), host.code.geometry()
    host.room.set_on(True)
    click(host.code.edit)
    host.resize(2200, 900)
    settle()
    assert host.room.forms == {"lenses": "full", "code": "full"}
    assert not host.lenses.geometry().intersects(host.code.geometry())
    host.resize(1200, 700)
    settle()
    host.room.set_on(False)
    settle()
    assert (host.lenses.geometry(), host.code.geometry()) == before
    assert host.display.target("strip.code") is None


def test_the_movement_is_seen_and_can_be_turned_off(qtbot, host):
    host.room.set_on(True)
    host.room.move_ms = 200
    before = host.code.geometry()
    host.room.focus("code")
    settle()
    assert host.code.geometry() != host.code._granted and gliding(host.code)
    assert before != host.code._granted
    qtbot.waitUntil(lambda: host.code.geometry() == host.code._granted, timeout=2000)


def test_what_the_person_works_in_keeps_the_room_until_they_work_elsewhere(host):
    from graphkit_core.mwidget import LayoutError, Refused

    from qt_graphkit.widgets.refused import NAME, RefusedLine

    room = host.room
    room.set_on(True)
    room.op({"op": "show", "panel": "lenses", "by": "agent"}, strict=True)
    settle()
    assert room.attention.focus == "lenses"
    click(host.code.edit)
    assert room.attention.focus == "code"
    with pytest.raises(Refused, match="Code stays"):
        room.op({"op": "show", "panel": "lenses", "by": "agent"}, strict=True)
    assert room.attention.focus == "code"
    host.window().findChild(RefusedLine, NAME).allow.click()
    settle()
    assert room.attention.focus == "lenses"
    with pytest.raises(LayoutError, match="no panel 'x'"):
        room.op({"op": "show", "panel": "x", "by": "agent"}, strict=True)


def test_a_press_on_a_panels_own_button_is_not_work_in_it(host):
    host.resize(2200, 900)  # room for both
    settle()
    host.room.set_on(True)
    click(host.lenses.edit)
    assert host.room.attention.focus == "lenses" and host.code.isVisible()
    button = host.code.close_button
    button.blockSignals(True)  # the press alone, not what it does
    click(button)
    assert host.room.attention.focus == "lenses"
    button.setProperty("control", "")
    click(button)
    assert host.room.attention.focus == "code"  # any other button in it is


def test_nothing_moves_while_typing_in_another_window(qtbot, host):
    dialog = QtWidgets.QDialog(host)
    qtbot.addWidget(dialog)
    box = QtWidgets.QLineEdit(dialog)
    dialog.show()
    host.room.set_on(True)
    before = host.room._key
    QTest.keyClick(box, "a")
    assert host.room._key > before
