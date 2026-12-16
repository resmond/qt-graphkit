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


def test_the_pointer_opens_it_over_the_rest_and_it_recedes(host):
    chip, panel = host.receding.chip, host.display.talk_panel
    by = chip.geometry().topLeft() - QtCore.QPoint(20, 20)
    look(host, by - QtCore.QPoint(60, 60), 0)
    assert not panel.isVisible()
    look(host, by, 1)
    assert panel.isVisible() and not chip.isVisible()
    assert panel.geometry().contains(chip.geometry().center())
    assert host.rect().contains(panel.geometry())
    look(host, QtCore.QPoint(5, 5), 2)
    look(host, QtCore.QPoint(5, 5), 3.4)
    assert panel.isVisible()
    look(host, None, 3.6)
    assert chip.isVisible() and not panel.isVisible()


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
    assert panel.geometry().contains(at)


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
    r.state_changed.connect(seen.append)
    spec = Spec(
        "talk", "Talk panel", "card", "bottom-right", (Item("speaking", "Speaking", "part"),)
    )
    store = Store(tmp_path / "own.json")
    mw = MWidgets({"talk": spec}, store, Defaults(tmp_path / "r.json"))
    mw.card("talk", r)
    assert r.state == "label"
    by = r.chip.geometry().center()
    look(host, by, 1)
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
    assert seen[:3] == ["peek", "label", "open"] and "expanded" in seen
