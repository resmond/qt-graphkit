"""One door for what a component is asked (D89): the person's click, a script and an agent ask in
the same way; what the person set is not changed by the others, and that is said."""

import pytest
from graphkit_core.authoring.preferences import OPTIONS, TUNING, specs
from graphkit_core.mwidget import Defaults, Desk, Item, LayoutError, Refused, Spec, Store
from graphkit_core.mwidget import unfolding as U
from PySide6.QtTest import QTest

from qt_graphkit._qt import Qt, QtWidgets
from qt_graphkit.widgets import MWidgets
from qt_graphkit.widgets.mpanels import MPanels
from qt_graphkit.widgets.refused import NAME, RefusedLine
from qt_graphkit.widgets.unfolding import CursorBody, UnfoldingBody

LEFT = Qt.MouseButton.LeftButton
BAR = "small-bar"


@pytest.fixture
def win(qtbot, tmp_path):
    w = QtWidgets.QMainWindow()
    w.setCentralWidget(QtWidgets.QWidget())
    w.resize(1500, 950)
    qtbot.addWidget(w)
    items = tuple(Item(k, k.title(), "status") for k in ("one", "two", "three"))
    bar = Spec(BAR, "Small bar", shape="bar", items=items)
    w.mw = mw = MWidgets(
        {**specs(), BAR: bar}, Store(tmp_path / "own.json"), Defaults(tmp_path / "rules.json")
    )
    for i in items:
        mw.offer(f"{BAR}/{i.key}", QtWidgets.QLabel(i.label))
    w.statusBar().addWidget(mw.bar(BAR))
    w.tuning = mw.make_card(TUNING, w, body=CursorBody, asked=True)
    w.options = mw.make_card(OPTIONS, w, body=UnfoldingBody, asked=True)
    w.now = 0.0
    for card in (w.tuning, w.options):
        card.clock, card.cursor = lambda: w.now, lambda: None
        card._timer.setInterval(10_000_000)  # the test looks by itself
    w.show()
    qtbot.waitExposed(w)
    return w


def line(win) -> RefusedLine | None:
    here = win.findChild(RefusedLine, NAME)
    return here if here is not None and here.isVisible() else None


def later(win, card, seconds):
    card.look()
    win.now += seconds
    card.look()


def asked(card, **op):
    return card.mw.op({"mwidget": card.id, **op}, strict=op.get("by") == "agent")


# ---- a card
def test_a_click_a_script_and_an_agent_open_a_card_by_the_same_door(win):
    card = win.tuning
    for ask in (
        lambda: QTest.mouseClick(card.chip, LEFT),
        lambda: asked(card, op="show", by="script"),
        lambda: asked(card, op="show", by="agent"),
    ):
        ask()
        assert card.panel.isVisible() and card.showing.level == "open"
        card.give_way()
        assert not card.panel.isVisible() and card.showing.level == "strip"


def test_what_the_person_opened_an_agent_does_not_close_until_it_is_allowed(win):
    card = win.tuning
    QTest.mouseClick(card.chip, LEFT)
    with pytest.raises(Refused, match="stays as the person set it"):
        asked(card, op="show", to="strip", by="agent")
    assert card.panel.isVisible()
    said = line(win)
    assert said.words.text().startswith("An assistant asked to change Tuning")
    assert not said.allow.hasFocus()
    said.allow.click()  # the person's own act
    assert not card.panel.isVisible() and line(win) is None
    with pytest.raises(Refused):  # so it is theirs again
        asked(card, op="show", by="agent")
    assert not asked(card, op="show", by="script")  # a script ranks as an agent does
    assert "A script" in line(win).words.text()
    line(win).close_button.click()
    assert line(win) is None and not card.panel.isVisible()


def test_a_card_open_for_a_moment_is_anyones_once_it_has_gone_back(win):
    card = win.tuning
    QTest.mouseClick(card.chip, LEFT)
    win.setFocus()
    later(win, card, 60)
    assert not card.panel.isVisible()
    asked(card, op="show", by="agent")
    later(win, card, 60)
    assert card.panel.isVisible()  # asked open, it stays
    card.panel.pin.click()  # the person lets it go
    later(win, card, 60)
    assert not card.panel.isVisible()
    asked(card, op="show", for_a_moment=True, by="agent")
    later(win, card, 60)
    assert not card.panel.isVisible()


def test_a_pin_is_the_persons_until_it_is_let_go(win):
    card = win.tuning
    card.panel.pin.setChecked(True)
    for op in ({"op": "show", "to": "strip"}, {"op": "show", "to": "full"}):
        with pytest.raises(Refused):
            asked(card, by="agent", **op)
    card.panel.pin.setChecked(False)
    asked(card, op="show", to="strip", by="agent")
    assert not card.panel.isVisible()


def test_what_an_agent_sets_is_not_kept_and_goes_when_the_card_rests(win):
    card, store = win.tuning, win.mw.store
    asked(card, op="show", to="full", by="agent")
    asked(card, op="zoom", to=2.0, by="agent")
    asked(card, op="place", to="top-left", by="agent")
    body = card.panel
    assert (body.level, body.zoom, body.corner) == (3, 2.0, "top-left") and body.pin.isChecked()
    assert card.showing.level == "full"
    assert U.Unfolded.read(store, TUNING) == U.Unfolded() and not win.mw.kept_open(TUNING)
    card.panel.apply_zoom(1.0)
    card.panel._keep(zoom=1.0)  # the person's own change keeps only that
    assert U.Unfolded.read(store, TUNING) == U.Unfolded(zoom=1.0)
    asked(card, op="show", to="strip", by="agent")
    place = win.mw.specs[TUNING].place
    assert (body.level, body.zoom, body.corner) == (2, 1.0, place)


def test_the_persons_zoom_and_corner_are_theirs(win):
    card = win.tuning
    asked(card, op="show")
    body = card.panel
    asked(card, op="zoom", to=1.2)
    body.land("top-left")
    assert U.Unfolded.read(win.mw.store, TUNING) == U.Unfolded(1.2, "top-left", 2)
    for op in ({"op": "zoom", "to": 2}, {"op": "place", "to": "top-right"}):
        with pytest.raises(Refused):
            asked(card, by="agent", **op)
    assert (body.zoom, body.corner) == (1.2, "top-left")


def test_an_agent_does_not_send_away_what_the_person_opened_in_that_corner(win):
    asked(win.options, op="show")
    asked(win.tuning, op="show", by="agent")
    there = win.options.panel.corner
    with pytest.raises(Refused, match=win.options.title):
        asked(win.tuning, op="place", to=there, by="agent")
    assert win.options.panel.isVisible() and win.tuning.panel.corner != there
    line(win).allow.click()
    assert win.tuning.panel.corner == there and not win.options.panel.isVisible()
    asked(win.options, op="show", by="agent")  # nobody asked that one away: anyone may ask


def test_what_cannot_be_done_says_so(win):
    for op, why in (
        ({"op": "show", "mwidget": "nowhere"}, "no MWidget"),
        ({"op": "raise", "mwidget": TUNING}, "does not take 'raise'"),
        ({"op": "place", "mwidget": TUNING, "to": "middle"}, "to is one of"),
    ):
        with pytest.raises(LayoutError, match=why):
            win.mw.apply_strict({**op, "by": "agent"})
        assert not win.mw.op(op)
    assert line(win) is None  # nothing of the person's was in the way


# ---- a bar
def test_a_bar_takes_an_agents_order_under_the_persons_own(win):
    mw = win.mw

    def order():
        return [p.ref for p in mw.arranged()[BAR] if not p.hidden]

    mw.apply_strict({"op": "move", "mwidget": BAR, "item": "three", "places": -2, "by": "agent"})
    assert order() == ["three", "one", "two"] and mw.own(BAR).is_empty()
    mw.move(BAR, "two", -2)
    with pytest.raises(Refused, match="One in Small bar"):
        mw.apply_strict({"op": "move", "mwidget": BAR, "item": "one", "places": -2, "by": "agent"})
    assert order() == ["two", "three", "one"]
    line(win).allow.click()
    assert order() == ["one", "two", "three"]
    mw.apply_strict({"op": "hide", "mwidget": BAR, "item": "one", "by": "agent"})
    assert order() == ["two", "three"]
    mw.reset(BAR)
    assert order() == ["one", "two", "three"]


# ---- the desk
def test_the_desk_offers_to_allow_what_it_refused(qtbot):
    d = Desk()
    contents = {}
    for id, area in (("explorer", "left"), ("chat", "right")):
        d.register(id, id.title(), area=area)
        contents[id] = QtWidgets.QLabel(id)
    host = QtWidgets.QMainWindow()
    qtbot.addWidget(host)
    dv = MPanels(d, contents)
    host.setCentralWidget(dv)
    host.resize(1000, 700)
    host.show()
    qtbot.waitExposed(host)
    dv.op({"op": "hide", "surface": "chat"})
    with pytest.raises(Refused):
        dv.apply_strict({"op": "show", "surface": "chat", "by": "agent"})
    assert not d.surface("chat").shown and "Chat" in line(host).words.text()
    host.resize(700, 500)
    QtWidgets.QApplication.processEvents()
    assert host.rect().contains(line(host).geometry())
    line(host).allow.click()
    assert d.surface("chat").shown and d.set_by("chat", "showing") == "hand"
    assert line(host) is None


def test_the_line_goes_by_itself(win, qtbot):
    said = RefusedLine(win)
    said.stays_ms = 20
    said.say("x", lambda: None)
    qtbot.waitUntil(lambda: not said.isVisible())


def test_a_card_tells_what_happened_to_it_and_by_whom(win):
    from graphkit_core.components import words as W

    from qt_graphkit.widgets.channel import channel

    card, told = win.tuning, []

    def hear(event, widget):
        if event.where == card.name and event.what in (W.OPENED, W.CLOSED, W.CHANGED):
            told.append((event.what, event.by, event.term))

    channel().told.connect(hear)
    asked(card, op="show", by="agent")
    asked(card, op="show", to="strip", by="agent")
    QTest.mouseClick(card.chip, LEFT)
    card._pin(True)
    channel().told.disconnect(hear)
    assert told[:3] == [(W.OPENED, "agent", ""), (W.CLOSED, "agent", ""), (W.OPENED, "hand", "")]
    assert (W.CHANGED, "hand", "pin") in told
