"""The talk panel, and Selecting: through the window's real events. The voice is a fake."""

import pytest
from graphkit_core.guide import DRIVING, GuideError
from graphkit_core.talk import CHOICES, LISTENING, OFF, ON, ONCE, ROWS, SELECTING, SPEAKING
from PySide6.QtTest import QTest

from qt_graphkit._qt import Qt, QtCore, QtWidgets
from qt_graphkit.widgets import GuideDisplay
from qt_graphkit.widgets.marks import COLOUR

NONE = Qt.KeyboardModifier.NoModifier
SHIFT = Qt.KeyboardModifier.ShiftModifier
HELD = Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier


class FakeVoice:
    name, settings = "fake", {}

    def __init__(self):
        self.why, self.said, self.stops = "", [], 0

    def available(self):
        return self.why

    def speak(self, text, done):
        self.said.append(text)

    def stop(self):
        self.stops += 1


class Window(QtWidgets.QMainWindow):
    def __init__(self):
        super().__init__()
        self.pressed = []
        body = QtWidgets.QWidget()
        box = QtWidgets.QVBoxLayout(body)
        self.button = QtWidgets.QPushButton("Accept")
        self.button.clicked.connect(lambda: self.pressed.append(1))
        self.rows = QtWidgets.QListWidget()
        self.rows.addItems(["first", "second", "third"])
        self.empty = QtWidgets.QWidget()
        for w in (self.button, self.rows, self.empty):
            box.addWidget(w)
        self.setCentralWidget(body)
        self.resize(1100, 800)


@pytest.fixture
def window(qtbot):
    w = Window()
    qtbot.addWidget(w)
    w.show()
    qtbot.waitExposed(w)
    w.display = GuideDisplay(w)
    w.display.glide_ms = 0
    w.display.add("accept", "Accept", w.button)
    w.talk = w.display.guide.talk
    w.talk.voice = FakeVoice()
    w.panel = w.display.talk_panel
    w.panel.refresh()
    w.panel.show()
    QtWidgets.QApplication.processEvents()
    yield w
    w.talk.choose(SELECTING, OFF)
    w.display.guide.marks.clear()
    assert QtWidgets.QApplication.overrideCursor() is None


def click(window, widget, at=None, held=NONE, do=QTest.mouseClick):
    at = widget.mapTo(window, at or widget.rect().center())
    do(window.windowHandle(), Qt.MouseButton.LeftButton, held, at)


def press(window, name, choice):
    click(window, window.panel.buttons[name, choice])


def titles(window):
    return [m["title"] for m in window.display.guide.marked()["marks"]]


# ---- the panel --------------------------------------------------------------------------------
def test_each_row_shows_choice_activity_and_readiness_apart(window):
    panel = window.panel
    press(window, SPEAKING, ON)
    press(window, SPEAKING, ON)  # again: it stays pressed
    assert panel.buttons[SPEAKING, ON].isChecked() and not panel.buttons[SPEAKING, OFF].isChecked()
    assert panel.activities[SPEAKING].text() == "idle"
    assert panel.statuses[SPEAKING].text() == "ready"
    window.talk.callout("Hello.")
    assert "talking" in panel.activities[SPEAKING].text() and window.talk.voice.said == ["Hello."]
    window.talk.voice.why = "spd-say is not installed"
    panel.refresh()
    assert panel.statuses[SPEAKING].text() == "not connected: spd-say is not installed"


def test_listening_without_a_recogniser_never_looks_as_if_it_hears(window):
    press(window, LISTENING, ON)
    panel = window.panel
    assert window.talk.row(LISTENING).choice == ON and panel.buttons[LISTENING, ON].isChecked()
    assert panel.activities[LISTENING].text() == "idle"
    assert panel.statuses[LISTENING].text() == "no recogniser yet"
    assert panel.buttons[LISTENING, ON].property("look") == "waiting"  # outlined, not filled


def test_it_is_dragged_stays_inside_and_says_where_it_was_put(window, qtbot):
    panel, placed = window.panel, []
    panel.placed.connect(lambda x, y: placed.append((x, y)))
    native, left = window.windowHandle(), Qt.MouseButton.LeftButton
    start = panel.names[SPEAKING].mapTo(window, QtCore.QPoint(3, 3))  # a label drags it too
    QTest.mousePress(native, left, NONE, start)
    QTest.mouseMove(native, start - QtCore.QPoint(300, 200))
    QTest.mouseMove(native, QtCore.QPoint(-50, -50))
    QTest.mouseRelease(native, left, NONE, QtCore.QPoint(-50, -50))
    assert placed == [(0.0, 0.0)] and window.rect().contains(panel.geometry())
    panel.set_share(1, 1)
    window.resize(600, 500)
    QtWidgets.QApplication.processEvents()
    assert window.rect().contains(panel.geometry())
    window.resize(1200, 900)
    QtWidgets.QApplication.processEvents()
    assert panel.geometry().right() > 1150 and panel.geometry().bottom() > 850  # its corner


def test_its_text_follows_the_panels_size(window):
    before = window.panel.size()
    window.display.set_text_scale(2.0)
    size = window.panel.font().pointSizeF()
    assert all(b.font().pointSizeF() == size for b in window.panel.buttons.values())
    assert window.panel.width() > before.width() * 1.5
    assert window.rect().contains(window.panel.geometry())


def test_an_agent_can_point_at_the_buttons_and_never_press_them(window):
    d = window.display
    d.guide.start("x")
    d.callout_box.buttons["Start"].click()
    for name in ROWS:
        for choice in CHOICES:
            with pytest.raises(GuideError, match="only the person"):
                d.guide.press(f"talk.{name}.{choice}")
    done = []
    d.guide.ask("Turn Speaking on.", "talk.speaking.on", until_pressed=True).then(
        lambda value, error: done.append(value)
    )
    assert not d.callout_box.geometry().intersects(d.talk_panel.geometry())
    press(window, SPEAKING, ON)
    assert done == [{"pressed": "talk.speaking.on"}]
    press(window, SPEAKING, OFF)
    assert d.guide.state == DRIVING  # working the panel is not using the window


def test_stop_silences_and_turns_listening_off(window):
    d = window.display
    d.guide.start("x")
    d.callout_box.buttons["Start"].click()
    press(window, SPEAKING, ON)
    press(window, LISTENING, ON)
    d.guide.point(text="A **long** story.")
    assert window.talk.voice.said == ["A long story."]
    click(window, d.marker_bar.stop)
    assert window.talk.voice.stops == 1
    assert [r.choice for r in window.talk.rows()] == [ON, OFF, OFF]
    assert window.panel.isVisible()


# ---- selecting ----------------------------------------------------------------------------------
def test_selecting_marks_with_plain_clicks_that_reach_nothing(window):
    press(window, SELECTING, ON)
    click(window, window.button)
    click(window, window.rows.viewport(), QtCore.QPoint(10, 8), SHIFT)
    assert titles(window) == ["Accept", "List"] and not window.pressed
    assert window.rows.currentRow() == -1
    press(window, SELECTING, OFF)
    click(window, window.button)
    assert window.pressed == [1] and len(titles(window)) == 2


def test_the_panel_and_the_guides_parts_work_while_selecting_and_are_not_marked(window):
    d = window.display
    press(window, SELECTING, ON)
    press(window, SPEAKING, ON)
    click(window, window.panel.names[SPEAKING])
    click(window, window.panel.buttons[SPEAKING, ONCE], held=HELD)
    d.guide.start("x")
    click(window, d.callout_box.buttons["Start"])
    assert d.guide.state == DRIVING and not titles(window)
    click(window, window.button, QtCore.QPoint(20, 10))  # beside the driving marker
    assert titles(window) == ["Accept"] and d.guide.state == DRIVING


def test_once_marks_one_thing_also_when_it_is_double_clicked(window):
    press(window, SELECTING, ONCE)
    click(window, window.button, do=QTest.mouseDClick)
    assert titles(window) == ["Accept"] and not window.pressed
    assert window.talk.row(SELECTING).choice == OFF
    click(window, window.button)
    assert window.pressed == [1]


def test_escape_turns_selecting_off_first_and_then_clears_the_marks(window):
    native = window.windowHandle()
    press(window, SELECTING, ON)
    click(window, window.button)
    QTest.keyClick(native, Qt.Key.Key_Escape)
    assert window.talk.row(SELECTING).choice == OFF and titles(window) == ["Accept"]
    assert window.panel.buttons[SELECTING, OFF].isChecked()
    QTest.keyClick(native, Qt.Key.Key_Escape)
    assert not titles(window)


def test_the_old_gesture_still_marks(window):
    click(window, window.button, held=HELD)
    assert titles(window) == ["Accept"] and not window.pressed


def test_selecting_looks_different(window):
    edge, app = window.display.mark_layer.edge, QtWidgets.QApplication
    native = window.windowHandle()
    assert not edge.isVisible()
    press(window, SELECTING, ON)
    assert edge.isVisible() and app.overrideCursor() is None  # over the panel: the usual one
    QTest.mouseMove(native, window.empty.mapTo(window, QtCore.QPoint(20, 20)))
    assert app.overrideCursor().shape() == Qt.CursorShape.CrossCursor
    image = window.grab().toImage()
    middle = QtCore.QPoint(2, window.height() // 2)
    ratio = image.devicePixelRatio()
    assert image.pixelColor((QtCore.QPointF(middle) * ratio).toPoint()).name() == COLOUR
    QTest.mouseMove(native, window.panel.geometry().center())
    assert app.overrideCursor() is None
    press(window, SELECTING, OFF)
    assert not edge.isVisible()
