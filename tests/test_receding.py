"""The talk panel at rest, and how it opens (D48). No test waits: the clock is the test's."""

import pytest

from qt_graphkit._qt import Qt, QtCore, QtWidgets
from qt_graphkit.widgets import GuideDisplay


@pytest.fixture
def host(qtbot):
    window = QtWidgets.QMainWindow()
    qtbot.addWidget(window)
    window.edit = QtWidgets.QLineEdit()
    window.setCentralWidget(window.edit)
    window.statusBar().showMessage("ready")
    window.resize(900, 600)
    window.display = display = GuideDisplay(window)
    display.glide_ms = 0
    window.now, window.at = 0.0, None
    r = window.receding = display.receding
    r.clock, r.cursor = lambda: window.now, lambda: window.at
    window.show()
    qtbot.waitExposed(window)
    r.start()
    r._timer.stop()  # the test looks by itself
    settle()
    yield window
    display.clear()


def settle():
    for _ in range(3):
        QtWidgets.QApplication.processEvents()


def look(host, at, now):
    host.at, host.now = at, now
    host.receding.look()
    settle()


def test_it_rests_as_one_line_in_the_status_bar(host):
    chip, panel = host.receding.chip, host.display.talk_panel
    assert chip.isVisible() and not panel.isVisible()
    assert "Speaking off" in chip.text() and "Listening off" in chip.text()
    assert host.statusBar().geometry().contains(chip.geometry())
    panel.talk.choose("speaking", "on")
    assert "Speaking on" in chip.text()


def test_the_cards_open_and_go_back_as_they_are_described(host, tmp_path):
    from graphkit_core.components import read
    from graphkit_core.mwidget import Defaults, Spec, Store
    from graphkit_core.mwidget.kinds import described

    from qt_graphkit.widgets import MWidgets
    from qt_graphkit.widgets.unfolding import CursorBody, UnfoldingBody

    assert host.receding.describes == described("talk card") and host.receding.clicks
    slow = read({"goes_back_after": 9, "opens_on": ["press"]}, described("card", at="top-left"))
    specs = {
        "plain": Spec("plain", "Plain", place="top-left"),
        "slow": Spec("slow", "Slow", place="top-left", describes=slow),
        "wide": Spec("wide", "Wide", place="bottom-left"),
    }
    mw = MWidgets(specs, Store(tmp_path / "own.json"), Defaults(tmp_path / "rules.json"))
    plain, asked = mw.make_card("plain", host), mw.make_card("plain", host, asked=True)
    assert not plain.clicks and asked.clicks  # as an asked card, whatever its spec implies
    card = mw.make_card("slow", host)
    assert card.clicks and card.presence.traits.recedes_after == 9  # its own block decides
    assert mw.make_card("wide", host, UnfoldingBody).describes.least == (22, 2)
    assert mw.make_card("wide", host, CursorBody).describes.least == (30, 2)


def test_the_pointer_passing_by_leaves_it_resting(host):
    chip, panel = host.receding.chip, host.display.talk_panel
    for now, at in enumerate((chip.geometry().topLeft(), chip.geometry().center())):
        look(host, at, now * 10)
        look(host, at, now * 10 + 5)
        assert chip.isVisible() and not panel.isVisible()


def test_a_click_on_the_chip_opens_it_the_pointer_holds_it_and_it_recedes(qtbot, host):
    chip, panel = host.receding.chip, host.display.talk_panel
    host.edit.setFocus()
    assert chip.toolTip() == "Click to open"
    qtbot.mouseClick(chip, Qt.MouseButton.RightButton)
    assert not panel.isVisible()
    qtbot.mouseClick(chip, Qt.MouseButton.LeftButton)
    settle()
    assert panel.isVisible() and host.rect().contains(panel.geometry())
    assert not panel.isAncestorOf(QtWidgets.QApplication.focusWidget())  # left where it was
    on = panel.geometry().center()
    look(host, on, 1)
    look(host, on, 50)
    assert panel.isVisible()  # the pointer is on it
    look(host, chip.geometry().center(), 51)
    look(host, chip.geometry().center(), 60)
    assert panel.isVisible()  # or on its chip
    look(host, QtCore.QPoint(5, 5), 62)
    look(host, QtCore.QPoint(5, 5), 63.4)
    assert panel.isVisible()
    look(host, None, 63.6)
    assert chip.isVisible() and not panel.isVisible()


def test_a_second_click_on_the_chip_rests_it(qtbot, host):
    r, panel = host.receding, host.display.talk_panel
    host.edit.setFocus()
    host.activateWindow()
    settle()
    r.open()  # by its key: the keyboard is in it
    settle()
    assert r.chip.isVisible() and r.chip.toolTip() == "Click to close"
    assert not panel.geometry().intersects(r.chip.geometry())
    qtbot.mouseClick(r.chip, Qt.MouseButton.LeftButton)
    settle()
    assert r.chip.isVisible() and not panel.isVisible()
    assert QtWidgets.QApplication.focusWidget() is host.edit
    panel.pin.setChecked(True)
    qtbot.mouseClick(r.chip, Qt.MouseButton.LeftButton)
    assert panel.isVisible()  # pinned: its pin says so
    assert r.chip.toolTip() == "Pinned open"


@pytest.mark.parametrize("share", [(0.44, 0.98), (0.3, 0.02)])
def test_where_the_person_put_it_a_second_click_still_reaches_the_chip(qtbot, host, share):
    r, panel, left = host.receding, host.display.talk_panel, Qt.MouseButton.LeftButton
    panel.set_share(*share)
    r.place()
    at = r.chip.geometry()
    qtbot.mouseClick(r.chip, left)
    settle()
    assert panel.isVisible() and r.chip.isVisible() and r.chip.geometry() == at
    assert not panel.geometry().intersects(at) and host.rect().contains(panel.geometry())
    assert panel.share == share  # its own place is kept
    qtbot.mouseClick(r.chip, left)
    settle()
    assert not panel.isVisible() and r.chip.geometry() == at


def test_a_drag_while_open_puts_it_where_the_hand_does(qtbot, host):
    r, panel = host.receding, host.display.talk_panel
    qtbot.mouseClick(r.chip, Qt.MouseButton.LeftButton)
    to = QtCore.QPoint(60, 90)
    panel.move_to(to)
    look(host, panel.geometry().center(), 1)
    assert (panel.pos() - to).manhattanLength() <= 2 and not r.chip.isVisible()
    look(host, None, 2)
    look(host, None, 9)
    assert r.chip.isVisible() and not panel.isVisible()


def test_a_double_click_opens_it_and_a_release_elsewhere_is_no_click(qtbot, host):
    chip, panel, left = host.receding.chip, host.display.talk_panel, Qt.MouseButton.LeftButton
    qtbot.mousePress(chip, left)
    qtbot.mouseRelease(chip, left, pos=QtCore.QPoint(-30, -30))
    assert not panel.isVisible()
    qtbot.mouseClick(chip, left)
    qtbot.mouseDClick(chip, left)  # press, release, second press, release
    qtbot.mouseRelease(chip, left)
    assert panel.isVisible()


def test_its_key_takes_the_keyboard_there_and_escape_brings_it_back(qtbot, host):
    panel = host.display.talk_panel
    host.edit.setFocus()
    host.activateWindow()
    settle()
    host.receding.open()
    settle()
    assert panel.isVisible() and panel.isAncestorOf(QtWidgets.QApplication.focusWidget())
    look(host, None, 50)
    look(host, None, 100)
    assert panel.isVisible()  # the keyboard is in it
    qtbot.keyClick(QtWidgets.QApplication.focusWidget(), Qt.Key.Key_Escape)
    settle()
    assert not panel.isVisible() and QtWidgets.QApplication.focusWidget() is host.edit


def test_the_guide_opens_it_until_it_moves_on(host):
    display, panel = host.display, host.display.talk_panel
    display.add("edit", "A box", host.edit)
    t = display.target("talk.speaking.on")
    assert t.visible and "rests" in t.note and not t.safe
    arrived = []
    display.move_to("talk.speaking.on", lambda: arrived.append(1))
    assert arrived and panel.isVisible() and display._rect("talk.speaking.on") is not None
    look(host, None, 500)
    assert panel.isVisible()
    display.move_to("edit", lambda: None)
    look(host, None, 500.1)
    look(host, None, 502)
    assert not panel.isVisible()


def test_the_person_sends_it_away_also_while_the_guide_is_at_it(host):
    display, panel = host.display, host.display.talk_panel
    display.move_to("talk.speaking.on", lambda: None)
    assert panel.isVisible()
    panel.sent_away.emit()  # Escape in it, or its ×
    assert not panel.isVisible()


def test_a_pin_keeps_it_and_its_place_is_for_both_sizes(qtbot, host):
    panel, chip = host.display.talk_panel, host.receding.chip
    host.receding.open()
    with qtbot.waitSignal(host.receding.pinned) as got:
        panel.pin.click()
    assert got.args == [True]
    host.edit.setFocus()
    look(host, None, 100)
    look(host, None, 200)
    assert panel.isVisible()
    panel.set_share(0.3, 0.4)
    panel.pin.click()
    look(host, None, 300)
    look(host, None, 302)
    assert chip.isVisible() and panel.by_hand
    at = chip.geometry()
    host.receding.open()
    settle()
    near = panel.geometry().adjusted(-8, -40, 8, 40)
    assert near.contains(at) and chip.isVisible()  # beside its chip, which stays


def test_hidden_is_hidden(host):
    host.receding.show(False)
    look(host, host.receding.chip.geometry().center(), 5)
    assert not host.receding.chip.isVisible() and not host.display.talk_panel.isVisible()
    host.receding.show(True)
    assert host.receding.chip.isVisible()


def test_the_talk_panel_is_a_card_with_four_states_its_pin_kept(host, tmp_path):
    from graphkit_core.mwidget import Defaults, Item, Spec, Store

    from qt_graphkit.widgets import MWidgets

    r, panel = host.receding, host.display.talk_panel
    seen = []
    r.showing_changed.connect(seen.append)
    spec = Spec(
        "talk", "Talk panel", "card", "bottom-right", (Item("speaking", "Speaking", "part"),)
    )
    store = Store(tmp_path / "own.json")
    mw = MWidgets({"talk": spec}, store, Defaults(tmp_path / "r.json"))
    mw.card("talk", r)
    assert r.state == "label"
    r.click()
    assert r.state == "peek" and panel.isVisible()
    look(host, QtCore.QPoint(5, 5), 2)
    look(host, QtCore.QPoint(5, 5), 9)
    assert r.state == "label"
    panel.pin.setChecked(True)  # the person pins it: open, and kept so
    assert r.state == "open" and Store(tmp_path / "own.json").state("talk").state == "open"
    dialog = mw.edit("talk", host)
    assert r.state == "expanded"
    dialog.accept()
    assert r.state == "open"
    panel.pin.setChecked(False)
    assert mw.kept_open("talk") is False
    # the talk panel has a spec without lines here: open, its level is the usual one
    told = [(s.level, s.for_a_moment) for s in seen]
    assert told[:3] == [("open", True), ("strip", False), ("open", False)]
    assert ("full", False) in told and r.showing == seen[-1]
