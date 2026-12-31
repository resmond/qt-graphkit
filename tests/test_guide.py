"""Guided display, drawn: the pointer, the light, the callout, the marker, the person's clicks."""

from contextlib import nullcontext

import pytest
from graphkit_core.guide import DRIVING, IDLE, PAUSED, STOPPED, GuideError
from graphkit_core.model import Node

from qt_graphkit._qt import Qt, QtCore, QtWidgets
from qt_graphkit.widgets import GraphWidget, GuideDisplay
from qt_graphkit.widgets.guide import Found, text_rects
from qt_graphkit.widgets.marks import text_of


class Window(QtWidgets.QMainWindow):
    def __init__(self):
        super().__init__()
        self.shown, self.saved = [], []
        body = QtWidgets.QWidget()
        box = QtWidgets.QVBoxLayout(body)
        self.show_button = QtWidgets.QPushButton("Show in view")
        self.show_button.clicked.connect(lambda: self.shown.append(1))
        self.accept = QtWidgets.QPushButton("Accept")
        self.accept.clicked.connect(lambda: self.saved.append(1))
        self.rows = QtWidgets.QListWidget()
        self.rows.addItems([f"row {i}" for i in range(60)])
        self.graph = GraphWidget()
        for w in (self.show_button, self.accept, self.rows, self.graph):
            box.addWidget(w)
        self.setCentralWidget(body)
        self.resize(1000, 800)


def result(later):
    got = []
    later.then(lambda value, error: got.append((value, error)))
    return got[0] if got else None


def words(display):
    """What the callout shows, without its looks."""
    return text_of(display.speaking_box.text)


@pytest.fixture
def window(qtbot):
    w = Window()
    qtbot.addWidget(w)
    w.show()
    qtbot.waitExposed(w)
    d = w.guide_display = GuideDisplay(w)
    d.glide_ms = 0
    d.add("show", "Show in view", w.show_button, safe=True)
    d.add("accept", "Accept", w.accept)
    d.add_list("rows", "Rows", w.rows, safe=True)
    d.add_nodes(w.graph)
    yield w
    d.clear()


@pytest.fixture
def display(window, qtbot):
    d = window.guide_display
    d.guide.start("A test", "to see it work")
    assert d.speaking_box.isVisible() and not d.marker_bar.isVisible()
    qtbot.mouseClick(d.speaking_box.buttons["Start"], Qt.MouseButton.LeftButton)
    assert d.guide.state == DRIVING and d.marker_bar.isVisible()
    return d


def test_point_lights_the_target_and_the_callout_stands_clear_of_it(window, display):
    assert result(display.guide.point("accept", "This one saves.")) == ({"at": "accept"}, False)
    target = display._rect("accept")
    assert display.light.isVisible() and display.light.geometry().contains(target)
    assert target.contains(display.pointer.tip())
    box = display.speaking_box.geometry()
    assert words(display) == "This one saves."
    assert not box.intersects(target) and window.rect().contains(box)


def test_the_pointer_glides_and_then_presses(window, display, qtbot):
    display.glide_ms = 60
    later = display.guide.press("show")
    assert not window.shown
    qtbot.waitUntil(lambda: window.shown == [1], timeout=2000)
    assert result(later)[0]["pressed"] and display.guide.state == DRIVING  # its own press


def test_the_persons_button_is_never_pressed_for_them(window, display, qtbot):
    with pytest.raises(GuideError):
        display.guide.press("accept")
    later = display.guide.ask("Accept it if you agree.", "accept", until_pressed=True)
    assert not window.saved and result(later) is None
    qtbot.mouseClick(window.accept, Qt.MouseButton.LeftButton)
    assert window.saved == [1] and result(later) == ({"pressed": "accept"}, False)
    qtbot.mouseClick(window.accept, Qt.MouseButton.LeftButton)  # no longer watched
    assert display.guide.state == PAUSED


def test_a_click_in_the_window_pauses_and_carry_on_resumes(window, display, qtbot):
    qtbot.keyClick(window.rows, Qt.Key.Key_Control)
    assert display.guide.state == DRIVING  # a modifier alone is nothing
    qtbot.mouseClick(window.rows.viewport(), Qt.MouseButton.LeftButton)
    assert display.guide.state == PAUSED and display.marker_bar.carry_on.isVisible()
    qtbot.mouseClick(display.marker_bar.label, Qt.MouseButton.LeftButton)
    qtbot.mouseClick(display.marker_bar.carry_on, Qt.MouseButton.LeftButton)
    assert display.guide.state == DRIVING
    qtbot.mouseClick(display.speaking_box.text, Qt.MouseButton.LeftButton)
    assert display.guide.state == DRIVING  # the guide's own parts are not the window


def test_stop_takes_everything_away(window, display, qtbot):
    later = display.guide.ask("Go on?", "show")
    qtbot.mouseClick(display.marker_bar.stop, Qt.MouseButton.LeftButton)
    assert display.guide.state == STOPPED and result(later)[0]["stopped"]
    for part in (display.pointer, display.light, display.speaking_box, display.marker_bar):
        assert not part.isVisible()
    assert not display._listening


def test_a_typed_reply(window, display, qtbot):
    later = display.guide.ask("What do you see?", reply=True, choices=["Nothing"])
    qtbot.keyClicks(display.speaking_box.reply, "one tall column")
    qtbot.keyClick(display.speaking_box.reply, Qt.Key.Key_Return)
    assert result(later) == ({"reply": "one tall column"}, False)
    assert display.speaking_box.isVisible() and not display.speaking_box.buttons
    assert "one tall column" in display.speaking_box.said.text()


def test_a_row_far_down_is_scrolled_to_and_picked(window, display):
    assert display.guide.describe("rows:", 3)["targets"][2]["target"] == "rows:row 2"
    assert result(display.guide.press("rows:row 50"))[0]["checked"] is True
    assert window.rows.currentItem().text() == "row 50" and display.light.isVisible()


def test_a_row_is_found_by_its_name_without_what_stands_behind_it(window, display):
    window.rows.addItems(["App::link  [unreviewed]", "App::link"])
    assert result(display.guide.press("rows:App::link"))[0]["checked"] is True
    assert window.rows.currentRow() == 61  # the whole text comes first
    window.rows.takeItem(61)
    window.rows.setCurrentRow(0)
    assert result(display.guide.press("rows:App::link"))[0]["checked"] is True
    assert window.rows.currentItem().text() == "App::link  [unreviewed]"


def test_a_shown_node_is_a_target(window, display):
    window.graph.graph.add_node(Node("n1", "Part", "Box"))
    window.graph.fit_all()
    t = display.target("node:n1")
    assert t.title == "Box" and t.safe
    result(display.guide.press("node:n1"))
    assert window.graph.selected_ids() == ["n1"]
    assert display.target("node:gone") is None


def test_the_light_follows_its_target_and_goes_when_it_goes(window, display, qtbot):
    result(display.guide.point("show", "Here."))
    window.resize(700, 500)
    qtbot.waitUntil(lambda: display.light.geometry().contains(display._rect("show")), timeout=2000)
    window.show_button.hide()
    qtbot.waitUntil(lambda: not display.light.isVisible(), timeout=2000)
    assert not display.target("show").visible


def test_unregistered_and_unpressable_things_are_not_safe(window):
    window.guide_display.add("area", "The graph", window.graph, safe=True)
    assert not window.guide_display.target("area").safe  # nothing to press


def test_the_callout_shows_html_as_text_and_fits_long_words(window, display):
    result(display.guide.point("show", "<b>bold</b> " + "word " * 100))
    box = display.speaking_box
    assert words(display).startswith("<b>bold</b> word")
    assert box.height() > 100 and window.rect().contains(box.geometry())


def test_picture_is_the_whole_window(window, display):
    data = display.picture(500)
    image = __import__("qt_graphkit._qt", fromlist=["QtGui"]).QtGui.QImage.fromData(
        QtCore.QByteArray(data)
    )
    assert image.width() == 500 and image.height() == 400


def test_the_agent_ends_it(window, display):
    assert display.guide.finish()["state"] == IDLE
    assert not display.marker_bar.isVisible()


def test_a_stand_in_answers_the_callout_through_the_displays_door(window, qtbot):
    """What a script's test asks for the person (D90): no button of the callout is reached for."""
    d = window.guide_display
    d.guide.start("A test", "to see it work")
    with pytest.raises(ValueError, match="does not offer 'Next' now .it offers: .*Start"):
        d.choose("Next")
    d.choose("Start")  # at once: it is no second half of a double click
    assert d.guide.state == DRIVING
    seen = []
    later = d.guide.ask("Which one?", "show", choices=["This", "That"])
    later.then(lambda result, _error: seen.append(result))
    d.choose("That")
    assert seen and "That" in seen[0].values()
    by = []
    d.pressing = lambda who: by.append(who) or nullcontext()
    d.press("show", "script")  # and a press says who it is by, to the host
    d.press("show")  # the person's hand, unless said
    assert by == ["script", "hand"]


def test_the_callout_is_as_tall_as_what_it_says(window, display, qtbot):
    display.guide.ask("Which one? " * 20, "show", choices=["This", "That"], reply=True)
    tall = display.speaking_box.height()
    qtbot.mouseClick(display.speaking_box.buttons["This"], Qt.MouseButton.LeftButton)
    result(display.guide.point("show", "Fine."))
    assert tall > 100 and display.speaking_box.height() < 60  # one line again


def test_the_callout_leaves_the_other_buttons_free(window, display):
    result(display.guide.point("show", "Press this one, or the one below it."))
    assert not display.speaking_box.geometry().intersects(display._rect("accept"))


def test_a_callout_shows_its_markdown_formatted(window, display):
    text = "**Your turn.** Press `Accept`, *or not*.\n\nSecond paragraph:\n\n- one\n- two"
    display.guide.point("accept", text)
    shown = words(display)
    assert shown.startswith("Your turn. Press Accept, or not.\nSecond paragraph:\none\ntwo")
    html = display.speaking_box.text.text()
    assert "font-weight:7" in html and "font-style:italic" in html and "<li" in html
    assert "monospace" in html.lower()


def test_a_callout_fetches_nothing_and_runs_no_html(window, display):
    display.guide.point(
        "show",
        "<b>bold</b> <img src='http://x.invalid/a.png'> ![a plan](http://x.invalid/b.png) "
        "[the page](http://x.invalid/c) <http://x.invalid/d>",
    )
    html, shown = display.speaking_box.text.text(), words(display)
    assert "<b>bold</b>" in shown and "a plan" in shown and "the page" in shown
    assert "<img" not in html and "href" not in html


def test_a_callout_is_as_tall_as_its_text_and_shrinks_again(window, display):
    box = display.speaking_box
    display.guide.point("show", "Short.")
    small = box.size()
    display.guide.point("show", "**Many words** to say. " * 25)
    assert box.width() <= window.width() and box.height() > small.height() * 3
    assert box.text.height() >= box.text.heightForWidth(box.text.width()) > 0
    display.guide.point("show", "Short.")
    assert box.size() == small


def test_the_callouts_buttons_and_reply_have_the_panels_text_size(window, display):
    display.set_text_scale(1.6)
    display.guide.ask("Is it **right**?", "show", choices=["Yes", "No"], reply=True)
    box = display.speaking_box
    size = box.font().pointSizeF()
    assert size > QtWidgets.QApplication.font().pointSizeF() * 1.5
    parts = [box.text, box.reply, *box.buttons.values()]
    assert [p.font().pointSizeF() for p in parts] == [size] * 4
    display.set_text_scale(1.0)  # changed while it is open
    size = box.font().pointSizeF()
    assert [p.font().pointSizeF() for p in parts] == [size] * 4


def test_a_double_click_answers_one_question_only(window, display, qtbot):
    box = display.speaking_box
    box.deaf_ms = 300
    asked = []

    def ask_next(value, _error):
        asked.append(value)
        display.guide.ask("And this?", "show", choices=["Yes", "No"]).then(
            lambda value, _error: asked.append(value)
        )

    display.guide.ask("Is it?", "show", choices=["Yes", "No"]).then(ask_next)
    qtbot.mouseClick(box.buttons["Yes"], Qt.MouseButton.LeftButton)
    assert not asked and box.isVisible()  # too soon after it appeared
    qtbot.wait(320)
    qtbot.mouseClick(box.buttons["Yes"], Qt.MouseButton.LeftButton)
    assert len(asked) == 1 and set(box.buttons) == {"Yes", "No"}
    second = box.buttons["Yes"]
    qtbot.mousePress(second, Qt.MouseButton.LeftButton)  # the double click's second half
    qtbot.wait(320)
    qtbot.mouseRelease(second, Qt.MouseButton.LeftButton)  # let go late: still too soon
    assert len(asked) == 1
    qtbot.mouseClick(second, Qt.MouseButton.LeftButton)
    assert len(asked) == 2


def test_a_callout_that_waited_for_a_press_goes_with_the_press(window, display, qtbot):
    later = display.guide.ask("Accept it if you agree.", "accept", until_pressed=True)
    assert display.speaking_box.isVisible()
    qtbot.mouseClick(window.accept, Qt.MouseButton.LeftButton)
    assert result(later) == ({"pressed": "accept"}, False)
    for part in (display.speaking_box, display.light, display.pointer):
        assert not part.isVisible()
    assert result(display.guide.point("show", "And here."))[0] == {"at": "show"}  # it goes on
    assert display.speaking_box.isVisible() and display.pointer.isVisible()


def test_waiting_for_a_verdict_has_no_button(window, display):
    later = display.guide.ask("Judge it when you are ready.", "accept", until_verdict=True)
    assert not display.speaking_box.buttons and result(later) is None
    display.guide.verdict_given({"verdict": "approved", "subject": "x", "note": ""})
    assert result(later)[0]["verdict"] == "approved" and not display.speaking_box.isVisible()


def test_the_talk_panel_stands_clear_of_where_the_person_answers(window, display, qtbot):
    panel = display.talk_panel
    panel.show()
    panel.place()
    home = panel.geometry()
    frame = QtWidgets.QFrame(window)
    keep = QtWidgets.QPushButton("Approve", frame)
    display.stand_clear(frame, keep)
    frame.setGeometry(home)
    frame.show()
    qtbot.waitUntil(lambda: not panel.geometry().intersects(frame.geometry()))
    frame.hide()
    qtbot.waitUntil(lambda: panel.geometry() == home)


def test_a_callout_covers_no_words_while_there_is_room(window, display):
    page = QtWidgets.QTextBrowser(window)
    page.setPlainText("\n".join(["a fairly long line of words to be read here"] * 12))
    page.setGeometry(10, 120, window.width() - 20, window.height() - 130)
    page.show()
    display.add_text(page)
    title = QtWidgets.QLabel("The title of the page", window)
    title.setGeometry(150, 80, 180, 28)
    title.show()
    other = QtWidgets.QPushButton("No target", window)
    other.setGeometry(350, 80, 100, 28)
    other.show()
    above = QtWidgets.QPushButton("Next", window)
    above.setGeometry(40, 80, 80, 28)
    above.show()
    display.add("next", "Next", above, safe=True)
    display.move_to("next", lambda: None)
    display.callout("Press it.", "next", (), False, None)
    words = [
        r.translated(page.viewport().mapTo(window, QtCore.QPoint(0, 0))) for r in text_rects(page)
    ]
    box = display.speaking_box.geometry()
    assert len(words) == 12 and words[0].width() < page.width()
    assert not any(
        box.intersects(r) for r in [*words, *(w.geometry() for w in (above, title, other))]
    )


def test_a_callout_that_changes_on_the_screen_has_room_for_all_of_it(qtbot, display):
    """D59: a pause puts buttons and a line under words that are there already."""
    box = display.speaking_box
    display.callout("Some words that stand here.", None, (), False, None)
    qtbot.wait(20)
    before = box.height()
    choices = ("Carry on", "Back", "Ask", "Step by step", "Stop")
    display.callout("Some words that stand here.", None, choices, False, None, "Paused")
    qtbot.wait(20)
    assert box.height() > before + box.buttons["Ask"].height()
    assert box.question.geometry().top() >= box.text.geometry().bottom()
    for b in box.buttons.values():
        assert b.width() >= b.sizeHint().width() and box.rect().contains(b.geometry())


def test_rows_that_are_drawn_again_are_found_each_time(window, display):
    """A family of targets is looked up by name: what stands there now, and how it is pressed."""
    brought, pressed = [], []
    now = {"head": Found("Open it", window.accept, lambda: pressed.append(1), False)}
    display.add_found("part", now.get, lambda: list(now))
    t = display.target("part:head")
    assert (t.title, t.kind, t.safe, t.checked, t.visible) == ("Open it", "row", True, False, True)
    assert [x.name for x in display.targets("part:")] == ["part:head"]
    display.guide.press("part:head", "on")
    assert pressed == [1]
    now["head"] = Found("Yours", window.show_button, bring=lambda: brought.append(1))
    assert not display.target("part:head").safe  # nothing to press it with: the person's
    display.guide.point("part:head", "Here.")
    assert brought == [1] and display._rect("part:head") == display._rect("show")
    now.clear()
    assert display.target("part:head") is None and display._rect("part:head") is None


def test_a_callout_makes_room_for_what_the_person_works_in(window, display):
    display.guide.point("accept", "This one saves.")
    note = display.speaking_box.geometry()  # a note opens just there
    display.in_use.append(lambda: note)
    display.room_changed()
    assert not display.speaking_box.geometry().intersects(note)
    assert window.rect().contains(display.speaking_box.geometry())
