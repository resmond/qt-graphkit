"""The controls along the bottom of the window (D72), offscreen: the View-like card, the message
bubble over the graph and the talk panel stand on one line, open upwards when asked and never
cover each other."""

import pytest
from graphkit_core.mwidget import Defaults, Item, Spec, Store
from graphkit_core.mwidget.bottom import Order

from qt_graphkit._qt import QtCore, QtWidgets
from qt_graphkit.widgets import Bottom, GuideDisplay, MWidgets
from qt_graphkit.widgets.arranger import gliding, set_motion
from qt_graphkit.widgets.overlays import MARGIN, MESSAGE_MS, MessageBubble, window_room
from qt_graphkit.widgets.receding import switches_sheet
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
    set_motion(w, "reduced")  # places are read at once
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


def test_what_is_moved_aside_is_seen_to_go_there_but_not_with_another_window(win, qtbot):
    win.view.click()
    settle()
    set_motion(win, "on")
    low = box(win, win.view.panel).bottom()
    win.bubble.setText("one line\nand another\nand a third")
    settle()
    assert gliding(win.view.panel) and not gliding(win.bubble)
    qtbot.waitUntil(lambda: not gliding(win.view.panel))
    assert box(win, win.view.panel).bottom() < low
    win.resize(1000, 600)
    settle()
    assert not gliding(win.view.panel)
    assert window_room(win).contains(box(win, win.view.panel))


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


# ---- in the bar (D73) ---------------------------------------------------------------------------
@pytest.fixture
def bar(win):
    """The same window with a bar in its status bar, where both cards' labels are items."""
    items = (Item("view", "View", "part"), Item("talk", "Talk", "part"))
    win.mw.specs["bar"] = Spec("bar", "Bar", "bar", "bottom", items)
    win.bar = win.mw.bar("bar")
    win.statusBar().addPermanentWidget(win.bar)
    win.mw.card("talk-panel", win.talk)
    win.mw.seat("view", "bar/view")
    win.mw.seat("talk-panel", "bar/talk")
    settle()
    return win


def test_labels_in_the_bar_open_their_cards_above_it_and_rest_them(bar, qtbot):
    openers = {bar.view: bar.view.chip, bar.talk: bar.talk.chip.opener}
    for card, opener in openers.items():
        # ⋯ lets the mouse through to its label: a click there is the label's own
        spot = opener.mapTo(card.chip, opener.rect().center())
        assert bar.bar.isAncestorOf(card.chip) and card.chip.isVisible()
        qtbot.mouseClick(card.chip, QtCore.Qt.MouseButton.LeftButton, pos=spot)
        settle()
        at = box(bar, card.panel)
        assert card.panel.isVisible() and window_room(bar).contains(at)
        label = card.label_rect()
        assert at.left() <= label.right() and label.left() <= at.right()  # above its label
        assert card.chip.isVisible() and card.chip.property("open") is True
        qtbot.mouseClick(card.chip, QtCore.Qt.MouseButton.LeftButton, pos=spot)
        settle()
        assert not card.panel.isVisible() and card.chip.isVisible()


def test_a_label_left_out_of_the_bar_never_stands_loose(bar):
    bar.mw.set_hidden("bar", "view", True)
    bar.view.open()  # by its key
    settle()
    assert bar.view.panel.isVisible() and not bar.view.chip.isVisible()
    assert bar.view.label_rect().isEmpty()
    bar.mw.set_hidden("bar", "view", False)
    settle()
    assert bar.view.chip.isVisible() and bar.bar.isAncestorOf(bar.view.chip)


def test_a_hidden_cards_label_is_not_in_the_bar_even_when_that_is_drawn_again(bar):
    bar.talk.show(False)
    bar.mw.reset("bar")
    settle()
    assert not bar.talk.chip.isVisible()
    bar.talk.show(True)
    assert bar.talk.chip.isVisible()


def test_the_talk_panels_x_rests_it_when_its_label_is_in_the_bar(bar):
    bar.talk.panel.pin.setChecked(True)
    bar.talk.panel.closed.emit()
    assert not bar.talk.panel.isVisible() and bar.talk.chip.isVisible()


def test_a_click_on_a_word_switches_it_and_leaves_the_card_closed(bar, qtbot):
    """D74: on is said by the word alone, bold and green; off as plain text."""
    talk, chip = bar.talk.panel.talk, bar.talk.chip
    word = chip.words["speaking"]
    assert (word.text(), word.property("look") or "") == ("Speech off", "")
    assert chip.words["selecting"].isHidden()  # only while it is on
    places = [w.x() for w in chip.words.values()]
    qtbot.mouseClick(word, QtCore.Qt.MouseButton.LeftButton)
    settle()
    assert talk.row("speaking").choice == "on" and word.text() == "Speaking"
    assert word.property("look") == ("on" if talk.row("speaking").ready else "waiting")
    assert not bar.talk.panel.isVisible()
    assert [w.x() for w in chip.words.values()] == places  # nothing beside it moved
    qtbot.mouseClick(word, QtCore.Qt.MouseButton.LeftButton)
    assert talk.row("speaking").choice == "off" and word.text() == "Speech off"


def test_the_look_of_a_switch_says_on_waiting_and_off():
    from graphkit_core.mwidget import design as D

    colours = D.COLOURS["light"]
    on, waiting = switches_sheet(colours).split('[look="on"]')[1].split('[look="waiting"]')
    assert colours["ok"] in on and "bold" in on
    assert colours["mark"] in waiting and "bold" in waiting


def test_the_words_shorten_when_told(bar):
    chip = bar.talk.chip
    full, saved = chip.sizeHint().width(), chip.saved()
    bar.talk.shorten(True)
    assert chip.words["listening"].text() == "Listening"
    assert chip.sizeHint().width() == full - saved < full
    bar.talk.shorten(False)
    assert chip.sizeHint().width() == full and chip.words["listening"].text() == "Listening off"


def test_the_bars_message_place_says_all_but_what_is_quiet(win):
    bar = win.statusBar()
    bar.clearMessage()
    bar.addPermanentWidget(win.bubble, 1)
    win.bubble.show()
    win.bubble.sit_in(bar, lambda text: text.endswith("nodes shown"))
    win.bubble.setText("28 nodes shown")
    settle()
    assert win.bubble.text() == "28 nodes shown" and win.bubble.said() == ""
    assert bar.geometry().contains(box(win, win.bubble))
    long = "a: name written " * 40  # as long as it likes: the bar keeps its width
    win.bubble.setText(long)
    settle()
    assert win.width() == 1200 and win.bubble.toolTip() == win.bubble.said() == long
    assert win.bubble._back.isActive() and win.bubble._back.interval() == MESSAGE_MS
    win.bubble._back.timeout.emit()
    assert win.bubble.said() == ""
    win.bubble.setText("Loading...")
    assert not win.bubble._back.isActive()  # it stays while it is going on
    bar.showMessage("Saved", 1000)  # the bar's own go first, and the other is back after them
    assert win.bubble.said() == "Saved"
    bar.clearMessage()
    assert win.bubble.said() == "Loading..."


def test_the_talk_card_opens_above_its_switches_though_it_was_dragged(bar):
    card = bar.talk
    card.click()
    settle()
    home = box(bar, card.panel)
    assert card.chip.opener.property("open") is True
    card.panel.move_to(QtCore.QPoint(20, 20))
    settle()
    assert box(bar, card.panel) != home  # it stays where the person put it, while it is open
    card.click()
    card.click()
    settle()
    assert box(bar, card.panel) == home


def test_a_card_in_a_bar_at_the_top_opens_under_its_sign_by_a_click(win, qtbot):
    items = (Item("more", "More", "part"),)
    win.mw.specs["top"] = Spec("top", "Top", "bar", "top-right", items)
    win.mw.specs["more"] = Spec("more", "More", "card", "top-right", (Item("a", "A", "toggle"),))
    holder = win.holder = QtWidgets.QWidget()  # Qt for Python does not keep a corner widget alive
    QtWidgets.QHBoxLayout(holder).addWidget(win.mw.bar("top"))
    win.menuBar().addMenu("File")
    win.menuBar().setCornerWidget(holder)
    card = win.mw.make_card("more", win, asked=True)
    win.mw.seat("more", "top/more", sign="⋯")
    settle()
    assert card.chip.text() == "⋯" and not card.panel.isVisible()
    qtbot.mouseClick(card.chip, QtCore.Qt.MouseButton.LeftButton)
    settle()
    at = box(win, card.panel)
    assert card.panel.isVisible() and win.rect().contains(at)
    assert at.top() > card.label_rect().bottom()  # under it, not over it
    qtbot.mouseClick(card.chip, QtCore.Qt.MouseButton.LeftButton)
    settle()
    assert not card.panel.isVisible() and card.chip.isVisible()


def test_a_card_of_the_right_zone_opens_at_the_edge_clear_of_what_is_kept(win):
    win.talk.click()
    settle()
    panel, edge = win.talk.panel, window_room(win).right() - MARGIN
    assert box(win, panel).right() == edge
    buttons = QtWidgets.QFrame(win)
    buttons.setGeometry(win.width() - 50, 60, 40, box(win, panel).top())  # beside its top
    win.bottom.keep_clear(buttons)
    buttons.show()
    settle()
    assert box(win, panel).right() < buttons.x()
    buttons.move(buttons.x(), 0)
    buttons.resize(40, 60)
    settle()
    assert box(win, panel).right() == edge
