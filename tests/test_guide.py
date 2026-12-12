"""Guided display, drawn: the pointer, the light, the callout, the marker, the person's clicks."""

import pytest
from graphkit_core.guide import DRIVING, IDLE, PAUSED, STOPPED, GuideError
from graphkit_core.model import Node

from qt_graphkit._qt import Qt, QtCore, QtWidgets
from qt_graphkit.widgets import GraphWidget, GuideDisplay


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
    assert d.callout_box.isVisible() and not d.marker_bar.isVisible()
    qtbot.mouseClick(d.callout_box.buttons["Start"], Qt.MouseButton.LeftButton)
    assert d.guide.state == DRIVING and d.marker_bar.isVisible()
    return d


def test_point_lights_the_target_and_the_callout_stands_clear_of_it(window, display):
    assert result(display.guide.point("accept", "This one saves.")) == ({"at": "accept"}, False)
    target = display._rect("accept")
    assert display.light.isVisible() and display.light.geometry().contains(target)
    assert target.contains(display.pointer.tip())
    box = display.callout_box.geometry()
    assert display.callout_box.text.text() == "This one saves."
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
    qtbot.mouseClick(display.callout_box.text, Qt.MouseButton.LeftButton)
    assert display.guide.state == DRIVING  # the guide's own parts are not the window


def test_stop_takes_everything_away(window, display, qtbot):
    later = display.guide.ask("Go on?", "show")
    qtbot.mouseClick(display.marker_bar.stop, Qt.MouseButton.LeftButton)
    assert display.guide.state == STOPPED and result(later)[0]["stopped"]
    for part in (display.pointer, display.light, display.callout_box, display.marker_bar):
        assert not part.isVisible()
    assert not display._listening


def test_a_typed_reply(window, display, qtbot):
    later = display.guide.ask("What do you see?", reply=True, choices=["Nothing"])
    qtbot.keyClicks(display.callout_box.reply, "one tall column")
    qtbot.keyClick(display.callout_box.reply, Qt.Key.Key_Return)
    assert result(later) == ({"reply": "one tall column"}, False)
    assert display.callout_box.isVisible() and not display.callout_box.buttons
    assert "one tall column" in display.callout_box.said.text()


def test_a_row_far_down_is_scrolled_to_and_picked(window, display):
    assert display.guide.describe("rows:", 3)["targets"][2]["target"] == "rows:row 2"
    assert result(display.guide.press("rows:row 50"))[0]["checked"] is True
    assert window.rows.currentItem().text() == "row 50" and display.light.isVisible()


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


def test_the_callout_shows_markup_as_text_and_fits_long_words(window, display):
    result(display.guide.point("show", "<b>bold</b> " + "word " * 100))
    box = display.callout_box
    assert box.text.textFormat() == Qt.TextFormat.PlainText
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


def test_the_callout_is_as_tall_as_what_it_says(window, display, qtbot):
    display.guide.ask("Which one? " * 20, "show", choices=["This", "That"], reply=True)
    tall = display.callout_box.height()
    qtbot.mouseClick(display.callout_box.buttons["This"], Qt.MouseButton.LeftButton)
    result(display.guide.point("show", "Fine."))
    assert tall > 100 and display.callout_box.height() < 60  # one line again


def test_the_callout_leaves_the_other_buttons_free(window, display):
    result(display.guide.point("show", "Press this one, or the one below it."))
    assert not display.callout_box.geometry().intersects(display._rect("accept"))
