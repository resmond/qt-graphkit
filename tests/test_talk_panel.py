"""The talk panel, and Selecting: through the window's real events. The voice is a fake."""

import pytest
from graphkit_core.guide import DRIVING, GuideError
from graphkit_core.mwidget import design
from graphkit_core.talk import (
    ALL,
    CHOICES,
    LISTENING,
    OFF,
    ON,
    ONCE,
    ROWS,
    SELECTING,
    SPEAKING,
    SUMMARY,
    Preferences,
    read_voices,
)
from PySide6.QtTest import QTest

from qt_graphkit._qt import Qt, QtCore, QtGui, QtWidgets
from qt_graphkit.widgets import GraphWidget, GuideDisplay, look
from qt_graphkit.widgets.marks import COLOUR
from qt_graphkit.widgets.unfolding import CARD_PT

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
        self.done = done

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


# ---- the panel --------------------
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
    d.speaking_box.buttons["Start"].click()
    for name in ROWS:
        for choice in CHOICES:
            with pytest.raises(GuideError, match="only the person"):
                d.guide.press(f"talk.{name}.{choice}")
    done = []
    d.guide.ask("Turn Speaking on.", "talk.speaking.on", until_pressed=True).then(
        lambda value, error: done.append(value)
    )
    assert not d.speaking_box.geometry().intersects(d.talk_panel.geometry())
    press(window, SPEAKING, ON)
    assert done == [{"pressed": "talk.speaking.on"}]
    press(window, SPEAKING, OFF)
    assert d.guide.state == DRIVING  # working the panel is not using the window


def test_stop_silences_and_turns_listening_off(window):
    d = window.display
    d.guide.start("x")
    d.speaking_box.buttons["Start"].click()
    press(window, SPEAKING, ON)
    press(window, LISTENING, ON)
    d.guide.point(text="A **long** story.")
    assert window.talk.voice.said == ["A long story."]
    click(window, d.marker_bar.stop)
    assert window.talk.voice.stops == 1
    assert [r.choice for r in window.talk.rows()] == [ON, OFF, OFF]
    assert window.panel.isVisible()


# ---- selecting --------------------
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
    click(window, d.speaking_box.buttons["Start"])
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


# ---- how it speaks (D42) --------------------
def voices(window):
    """Two voices in the settings; nothing can be played, so this computer's speaks."""
    table = {"kind": "command", "command": ["no-such-program"]}
    found = read_voices({"narrator": table | {"title": "Narrator"}, "workshop": table})
    window.talk.speaker.set_voices(found, ["narrator", "workshop"])
    window.panel.refresh()


def test_the_part_under_speaking_folds_away_and_sets_how_it_speaks(window):
    panel, talk, seen = window.panel, window.talk, []
    panel.how_shown.connect(seen.append)
    folded = panel.height()
    assert not panel.how.isVisible() and not panel.voice.isVisible()
    click(window, panel.fold)
    assert panel.how.isVisible() and panel.height() > folded and seen == [True]
    assert window.rect().contains(panel.geometry())
    assert not panel.voice.isVisible()  # there is only one voice
    panel.pace.setValue(131)
    assert talk.speaker.pace == 1.3 and panel.pace_text.text() == "1.30 ×"
    click(window, panel.details[ALL])
    click(window, panel.details[ALL])
    assert talk.detail == ALL and panel.details[ALL].isChecked()
    assert not panel.details[SUMMARY].isChecked()
    click(window, panel.questions)
    assert talk.questions and panel.questions.isChecked()
    click(window, panel.fold)
    assert panel.height() == folded and seen == [True, False]


def test_the_switch_of_the_spoken_answers_and_the_offers_hint(window, monkeypatch):
    panel, talk, guide = window.panel, window.talk, window.display.guide
    box = window.display.speaking_box
    monkeypatch.setattr(type(talk), "listens", property(lambda t: True))
    assert not panel.answers.isChecked() and not window.display.target("talk.answers").safe
    guide.start("A look")
    assert not box.aloud.isVisible()
    click(window, panel.answers)
    assert talk.triggers["answer"].on and panel.answers.isChecked()
    assert box.aloud.isVisible() and box.rect().contains(box.aloud.geometry())
    click(window, box.buttons["Start"])
    assert not box.aloud.isVisible()
    guide.ask("Seen?")
    assert not box.aloud.isVisible()  # only an offer says so
    click(window, panel.answers)
    assert not talk.triggers["answer"].on


def test_a_pace_kept_from_before_is_not_changed_by_being_shown(window):
    window.talk.set_pace(0.835)
    assert window.talk.speaker.pace == 0.835 and window.panel.pace.value() in (83, 84)


def test_the_menus_list_the_voices_and_comparing_works_from_the_panel(window, tmp_path):
    panel, talk = window.panel, window.talk
    talk.preferences = Preferences(tmp_path / "liked.jsonl")
    voices(window)
    panel.show_how(True)
    assert panel.voice.text() == "Narrator ▾" and not panel.again.isEnabled()

    def menu(button):
        button.menu().aboutToShow.emit()
        return {a.text(): a for a in button.menu().actions()}

    assert list(menu(panel.voice)) == ["Narrator", "workshop", "This computer"]
    menu(panel.voice)["workshop"].trigger()
    assert talk.speaker.first == "workshop" and panel.voice.text() == "workshop ▾"
    press(window, SPEAKING, ON)
    talk.callout("Hello.")
    assert talk.voice.said == ["Hello."] and "workshop is missing" in panel.because.text()
    assert list(menu(panel.again)) == ["Narrator", "workshop"]
    assert not panel.prefer.isEnabled()
    talk.pair = ("narrator", "computer")  # as if another voice had said it before
    panel.refresh()
    click(window, panel.prefer)
    assert panel.prefer.text() == "Noted: This computer" and not panel.prefer.isEnabled()
    assert "narrator" in talk.preferences.path.read_text()


# ---- the rest of a callout --------------------
@pytest.fixture
def told(window):
    """A guide is driving, and its callout has a summary being read and a rest."""
    d = window.display
    d.guide.start("x")
    d.speaking_box.buttons["Start"].click()
    press(window, SPEAKING, ON)
    d.guide.point("accept", "It saves.", "It saves.", "And there is more to it.")
    window.box = d.speaking_box
    return window


def space(window, do=QTest.keyClick):
    do(window.windowHandle(), Qt.Key.Key_Space)


def test_space_and_the_button_read_the_rest_and_stop_it(told):
    said = told.talk.voice.said
    assert told.box.more.isVisible() and told.box.more.text() == "More (Space)"
    told.button.setFocus()
    space(told)
    assert told.box.more.text() == "Stop (Space)" and said == ["It saves."]
    space(told)
    assert told.talk.voice.stops == 1 and told.box.more.text() == "More (Space)"
    click(told, told.box.more)
    assert said == ["It saves.", "And there is more to it."]
    assert not told.pressed and told.display.guide.state == DRIVING  # no button, no pause


def test_held_down_space_asks_once(told):
    told.button.setFocus()
    space(told, QTest.keyPress)
    held = QtGui.QKeyEvent(QtCore.QEvent.Type.KeyPress, Qt.Key.Key_Space, NONE, " ", True)
    QtWidgets.QApplication.sendEvent(told.button, held)
    assert told.box.more.text() == "Stop (Space)"
    space(told, QTest.keyRelease)
    assert not told.pressed


def test_space_is_a_space_in_a_box_for_typing_and_itself_when_there_is_no_more(told):
    line = QtWidgets.QLineEdit(told.centralWidget())
    line.show()
    line.setFocus()
    space(told)
    assert line.text() == " " and told.box.more.text() == "More (Space)"
    told.display.guide.carry_on()
    told.display.guide.point("accept", "Only this.")
    assert not told.box.more.isVisible()
    told.button.setFocus()
    space(told)
    assert told.pressed == [1]


def test_space_on_the_graph_is_for_the_rest(told):
    graph = GraphWidget()
    told.setCentralWidget(graph)
    QtWidgets.QApplication.processEvents()
    view = graph.sync.node_graph.viewer()
    view.setFocus()
    space(told)
    assert told.box.more.text() == "Stop (Space)"


def test_space_works_on_the_offer_before_the_guide_started(window):
    press(window, SPEAKING, ON)
    window.display.guide.start("x", "why", "Shall I?", spoken_more="It takes a minute.")
    window.button.setFocus()
    space(window)
    window.talk.voice.done("")
    assert window.talk.voice.said == ["Shall I?", "It takes a minute."] and not window.pressed


def test_more_comes_and_goes_with_speaking(told):
    press(told, SPEAKING, OFF)
    assert not told.box.more.isVisible() and told.box.isVisible()
    press(told, SPEAKING, ON)
    assert told.box.more.isVisible()


def test_a_question_stands_apart_from_its_explanation(window):
    d = window.display
    d.guide.start("x")
    d.speaking_box.buttons["Start"].click()
    press(window, SPEAKING, ON)
    d.guide.ask("This **saves** it.", "accept", ["Yes", "No"], question="Shall we go on?")
    box = d.speaking_box
    assert box.question.isVisible() and "go on" in box.question.text()
    assert box.line.isVisible() and box.question.y() > box.text.geometry().bottom()
    assert "go on" not in box.text.text() and window.talk.voice.said[-1] == "This saves it."
    box.buttons["Yes"].click()
    d.guide.ask(question="Only this?")
    assert box.question.isVisible() and not box.text.isVisible() and not box.line.isVisible()
    assert len(window.talk.voice.said) == 1
    box.buttons["Next"].click()
    d.guide.point(text="Good.")
    assert not box.question.isVisible()


def test_a_menu_of_the_panel_is_the_guides_own(told):
    voices(told)
    told.panel.voice.menu().aboutToShow.emit()
    assert told.display._own(told.panel.voice.menu()) and not told.display._own(told.button)


def test_its_lines_are_arranged_as_the_person_chose(window, tmp_path):
    from graphkit_core.mwidget import Defaults, Item, Spec, Store

    from qt_graphkit.widgets import MWidgets

    panel = window.panel
    keys = ("speaking", "voice", "listening", "trigger", "selecting", "pin")
    items = tuple(Item(k, k.capitalize(), "part") for k in keys)
    spec = Spec("talk", "Talk panel", "card", "bottom-right", items)
    mw = MWidgets({"talk": spec}, Store(tmp_path / "own.json"), Defaults(tmp_path / "r.json"))
    mw.follow("talk", panel.arrange)
    grid = panel.layout()
    row_of = lambda w: grid.getItemPosition(grid.indexOf(w))[0]  # noqa: E731
    assert row_of(panel.names[SPEAKING]) < row_of(panel.names[LISTENING])
    mw.move("talk", "selecting", -4)
    mw.set_hidden("talk", "trigger", True)
    mw.rename("talk", "listening", "Hearing")
    assert row_of(panel.names[SELECTING]) < row_of(panel.names[SPEAKING])
    assert not panel.trigger_line.isVisibleTo(panel)
    assert panel.names[LISTENING].text() == "Hearing"
    mw.set_hidden("talk", "speaking", True)
    assert not panel.buttons[SPEAKING, ON].isVisibleTo(panel) and not panel.fold.isVisibleTo(panel)
    press(window, LISTENING, ON)  # the rows left work as before
    assert panel.buttons[LISTENING, ON].isChecked()
    placed = next(p for p in mw.arranged()["talk"] if p.ref == "voice")
    assert mw.targets(placed) == ["talk"]  # a card's items stay in it
    mw.reset("talk")
    assert panel.trigger_line.isVisibleTo(panel) and panel.names[LISTENING].text() == "Listening"


def test_it_unfolds_as_the_other_cards_do_and_never_tears(window, tmp_path):
    """Speak & Listen (D68): 1.5× by default, levels by dots, − / + / ×, the grip grows and
    shrinks it but never tears it free; a guide's target unfolds it without keeping the level."""
    from graphkit_core.mwidget import Defaults, Item, Spec, Store
    from graphkit_core.mwidget import unfolding as U

    from qt_graphkit.widgets import MWidgets

    panel, receding = window.panel, window.display.receding
    lines = {"speaking", "listening", "selecting"}
    keys = ("speaking", "voice", "listening", "trigger", "selecting", "pin")
    items = tuple(
        Item(
            k,
            k.capitalize(),
            "part",
            look="line" if k in lines else "",
            level=2 if k in lines else 3,
        )
        for k in keys
    )
    spec = Spec("talk", "Speak & Listen", "card", "bottom-right", items, tears=False)
    store = Store(tmp_path / "own.json")
    mw = MWidgets({"talk": spec}, store, Defaults(tmp_path / "r.json"))
    receding.start(True, True)
    mw.card("talk", receding)
    assert panel.head.isVisibleTo(panel) and panel.grip.text() == "Speak & Listen"
    assert (panel.zoom, panel.level) == (U.ZOOM, U.OPEN_LEVEL)
    assert panel.font().pointSizeF() == pytest.approx(CARD_PT * U.ZOOM, rel=0.05)
    assert panel.dots.text() == "●●○"
    assert panel.buttons[SPEAKING, ON].isVisibleTo(panel)
    assert not panel.trigger_line.isVisibleTo(panel) and not panel.fold.isVisibleTo(panel)
    click(window, panel.level_buttons["less"])  # the low level: each line its state only
    assert panel.level == U.LOW_LEVEL and panel.dots.text() == "●○○"
    assert not panel.buttons[LISTENING, ON].isVisibleTo(panel)
    assert panel.names[LISTENING].isVisibleTo(panel)
    assert panel.activities[LISTENING].isVisibleTo(panel)
    assert U.Unfolded.read(store, "talk", U.LOW_LEVEL).level == U.LOW_LEVEL  # kept
    receding.present("talk.trigger.word")  # a guide points at the trigger word
    assert panel.level == U.NEXT_LEVEL and panel.trigger_line.isVisibleTo(panel)
    assert U.Unfolded.read(store, "talk", U.LOW_LEVEL).level == U.LOW_LEVEL  # not kept
    receding.present(None)
    panel.set_level(U.OPEN_LEVEL)
    click(window, panel.level_buttons["more"])
    assert panel.fold.isVisibleTo(panel) and panel.pin.isVisibleTo(panel)
    assert not panel.level_buttons["more"].isEnabled()
    # the grip: away grows it to the most, further never tears it; into its corner shrinks it
    at = QtCore.QPointF(panel.grip.mapToGlobal(QtCore.QPoint(4, 4)))
    panel.grab_start(at)
    panel.grab_move(at - QtCore.QPointF(0, 3000))
    assert panel.zoom == U.ZOOM_MAX and panel.parentWidget() is window
    assert window.rect().contains(panel.geometry())
    panel.grab_move(at + QtCore.QPointF(3000, 3000))
    panel.grab_end(at)
    assert panel.zoom == U.ZOOM_MIN and U.Unfolded.read(store, "talk").zoom == U.ZOOM_MIN
    again = MWidgets({"talk": spec}, store, Defaults(tmp_path / "r.json"))
    panel.zoom, panel.level = 1.0, 2
    again.card("talk", receding)
    assert (panel.zoom, panel.level) == (U.ZOOM_MIN, U.NEXT_LEVEL)  # as it was left
    shut = []
    panel.closed.connect(lambda: shut.append(1))
    click(window, panel.level_buttons["away"])
    assert shut and not panel.isVisible()


# ---- the voice's own words in the callout (D101) ----
SCRIPT = """
kind = "guide script"
title = "A tour"
[[step]]
name = "a"
title = "A"
target = "accept"
text = "The button."
spoken = "This button is yours to press."
question = "Is it clear?"
[[step]]
name = "b"
title = "B"
target = "accept"
text = "It has no words for the ear."
"""


@pytest.fixture
def led(window):
    """A guide script leads, and a voice reads it."""
    from graphkit_core.sequence.run import ScriptRun
    from graphkit_core.sequence.script import read_script

    window.talk.choose(SPEAKING, ON)
    window.run = ScriptRun(read_script(SCRIPT), window.display.guide)
    window.run.next()
    window.display.choose("Start")
    return window


def test_the_voices_own_words_stand_in_the_box_of_a_guide_script(led, qtbot):
    box, target = led.display.speaking_box, led.display._rect("accept")
    assert box.words.isVisible() and not box.text.isVisible() and box.question.isVisible()
    assert box.voice.isVisible() and box.name.text() == "Guide"  # the computer's has no name
    assert box.voice.geometry().bottom() <= box.words.geometry().top()
    assert box.voice.rect().contains(box.mark.geometry())  # whole, from the first time on
    assert box.words.toPlainText() == "This button is yours to press."
    assert box.words.height() >= box.words.document().size().height()  # nothing is cut off
    assert led.rect().contains(box.geometry()) and not box.geometry().intersects(target)
    amber = design.colour(look.scheme_at(), "agent")
    assert amber in box.words.toHtml().lower() and led.display._beat.isActive()
    size = box.size()
    led.talk.voice.done("")  # it has ended: the words stay, without the amber
    assert amber not in box.words.toHtml().lower() and box.size() == size
    qtbot.waitUntil(lambda: not led.display._beat.isActive())
    led.talk.choose(SPEAKING, OFF)
    assert box.text.isVisible() and not box.words.isVisible() and not box.voice.isVisible()


def test_the_mark_moves_with_the_voice_and_sinks_back(led, monkeypatch, qtbot):
    from graphkit_core.talk import Aloud

    box, now = led.display.speaking_box, {"loud": 0.2}
    said = box.speaks
    monkeypatch.setattr(led.talk, "aloud", lambda: Aloud("saying", said, loud=now["loud"]))
    monkeypatch.setattr(led.talk.speaker, "who", lambda: "Ada")
    led.display._speak()
    assert box.name.text() == "Ada"
    led.display._follow_voice()
    small, quiet = box.mark.reach(), box.mark.grab().toImage()
    now["loud"] = 0.9
    led.display._follow_voice()
    assert box.mark.reach() > small and box.mark.reach() <= box.mark.width() / 2
    assert box.mark.grab().toImage() != quiet
    size = box.size()
    monkeypatch.setattr(led.talk, "aloud", lambda: None)
    qtbot.waitUntil(lambda: not led.display._beat.isActive())
    assert box.mark.level == 0 and box.size() == size


def test_words_around_the_heard_one_glide_in_the_box(led, monkeypatch):
    from graphkit_core.talk import Aloud

    box, said = led.display.speaking_box, led.display.speaking_box.speaks
    lit = ((0, 4, 0.64), (5, 11, 0.85), (12, 14, 0.4))
    monkeypatch.setattr(led.talk, "aloud", lambda: Aloud("saying", said, lit=lit))
    led.display._follow_voice()
    assert box.words.spoken.lit == {(a, b): level for a, b, level in lit}
    assert [p[0] for p in box.words.spoken.places((5, 11))] == ["button"]


def test_a_text_that_is_read_as_it_is_and_an_agents_callout_keep_their_looks(led):
    box = led.display.speaking_box
    led.run.next()
    assert box.text.isVisible() and not box.words.isVisible()
    led.run.leave()
    led.display.guide.start("An agent")
    led.display.choose("Start")
    led.display.guide.point("accept", "`save()` writes it.", spoken="It writes it.")
    assert box.text.isVisible() and not box.words.isVisible()


# ---- a repeat, and "Explain again" (``graphkit_core.sequence.telling``) --------------------------
MARKED = SCRIPT.replace(
    'spoken = "This button is yours to press."',
    'spoken = "This button is yours to press. <first>It keeps what you did.</first>"',
)


def repeated(window, pass_):
    from graphkit_core.sequence.run import ScriptRun
    from graphkit_core.sequence.script import read_script
    from graphkit_core.sequence.telling import Telling

    window.talk.choose(SPEAKING, ON)
    window.run = ScriptRun(read_script(MARKED, Telling(pass_=pass_)), window.display.guide)
    window.run.next()
    window.display.choose("Start")
    return window.display.speaking_box


def test_a_first_pass_says_it_all_and_offers_nothing_more(window):
    box = repeated(window, "first")
    assert box.words.toPlainText() == "This button is yours to press. It keeps what you did."
    assert not box.again.isVisible()


def test_on_a_repeat_the_box_offers_to_explain_the_step_again(window):
    box = repeated(window, "repeat")
    assert box.words.toPlainText() == "This button is yours to press."
    assert box.again.isVisible() and box.again.text() == "Explain again"
    assert box.rect().contains(box.again.geometry())  # the box has room for it
    click(window, box.again)
    assert window.run.cursor.at == "a"  # the same step, in all its words
    assert box.words.toPlainText() == "This button is yours to press. It keeps what you did."
    assert not box.again.isVisible()  # nothing is left out of it any more
    window.run.next()
    assert window.run.cursor.at == "b" and not box.again.isVisible()  # nothing was marked there


def test_the_small_form_has_no_room_for_it(window):
    box = repeated(window, "repeat")
    assert box.shrink.isVisible() and box.again.isVisible()
    click(window, box.shrink)
    assert box.small and not box.again.isVisible()
    click(window, box.grow)
    assert box.again.isVisible()


# ---- the answer box (``graphkit_core.speaking_box.notes``) --------------------------------------
def typed(window, widget, text):
    QTest.keyClicks(widget, text)
    QtWidgets.QApplication.processEvents()


def test_the_answer_box_is_one_line_until_it_is_clicked_and_then_three(window):
    from qt_graphkit.widgets.script_notes import ScriptNotes

    notes = ScriptNotes()
    notes.setParent(window)
    notes.setGeometry(20, 20, 300, 20)
    notes.show()
    line = notes.fontMetrics().lineSpacing()
    folded = notes.height()
    assert not notes.open and not notes.clear_button.isVisible()
    assert notes.placeholderText() == "Leave a comment"
    told = []
    notes.folded = lambda: told.append(notes.open)
    click(window, notes.viewport())
    assert notes.open and notes.height() == folded + 2 * line and told == [True]
    assert notes.clear_button.isVisible() and notes.clear_button.text() == "Clear"
    # the line below the typed one is free of text, and the button stands in it
    assert notes.clear_button.y() >= notes.viewport().geometry().bottom()
    assert notes.rect().contains(notes.clear_button.geometry())
    typed(window, notes, "one")
    for n in range(6):
        QTest.keyClick(notes, Qt.Key.Key_Return, Qt.KeyboardModifier.ShiftModifier)
        typed(window, notes, f"line {n}")
    cursor = notes.cursorRect()  # in the viewport: the typed line is seen, above the spare one
    assert 0 <= cursor.top() and cursor.bottom() <= notes.viewport().height()
    assert notes.viewport().height() <= notes.height() - line
    assert notes.typing  # an answer is being typed: what holds it is told, and is wider
    kept = []
    notes.kept.connect(kept.append)
    QTest.keyClick(notes, Qt.Key.Key_Return)
    answer = "one\n" + "\n".join(f"line {n}" for n in range(6))
    assert kept == [answer]
    # Enter keeps it and puts the box away: empty, one line, and it says so
    assert not notes.open and not notes.typing and notes.height() == folded
    assert notes.toPlainText() == "" and notes.placeholderText() == "Saved"
    assert notes.saved == answer and not notes.hasFocus()
    QTest.keyClick(notes, Qt.Key.Key_Return)  # nothing is typed: nothing is kept again
    assert kept == [answer]
    click(window, notes.viewport())  # a click takes it up for another note: empty, and it
    assert notes.open and notes.toPlainText() == "" and not notes.typing  # says nothing
    assert notes.placeholderText() == ""
    typed(window, notes, "a second note")
    cleared = []
    notes.cleared.connect(lambda: cleared.append(True))
    notes.clear_button.click()  # only what is typed goes: the kept note stays kept
    assert notes.toPlainText() == "" and cleared == [True] and notes.saved == answer
    assert not notes.typing
    window.button.setFocus()
    QtWidgets.QApplication.processEvents()
    assert not notes.open and notes.height() == folded and told[-1] is False
    assert notes.placeholderText() == "Saved"
    typed(window, notes, "")  # nothing
    click(window, notes.viewport())
    typed(window, notes, "a second note")
    QTest.keyClick(notes, Qt.Key.Key_Return)
    assert kept == [answer, "a second note"] and notes.toPlainText() == ""  # each Enter, a note
    notes.show_text("")  # another question, with nothing kept for it
    assert notes.placeholderText() == "Leave a comment" and not notes.open


def test_the_box_takes_the_answer_where_it_shows_the_question(led):
    box, noted, waits = led.display.speaking_box, [], []
    assert box.question.isVisible() and not box.notes.isVisible()  # no host keeps answers
    box.takes_notes, box.noted = True, noted.append
    box.notes.done.disconnect()  # Enter does not go on here: the box itself is looked at
    attend = box.attends
    box.attends = lambda on: (waits.append(on), attend(on))  # as the display hears it
    box.fit()
    assert box.notes.isVisible() and not box.notes.open
    assert box.rect().contains(box.notes.geometry())
    assert box.question.geometry().bottom() <= box.notes.geometry().top()
    high = box.height()
    click(led, box.notes.viewport())
    assert box.notes.open and box.height() > high  # the box grows with it
    assert led.rect().contains(box.geometry())
    usual, stood = box.width(), box.pos()
    assert waits == []  # a click is not typing yet
    typed(led, box.notes, "It is clear.")
    assert box.unkept() == "It is clear." and led.display.guide.state == DRIVING
    assert box.width() > usual and box.notes.width() > usual  # typing: twice the room
    assert led.rect().contains(box.geometry())
    # the script waits and the box stays where it is, whatever it lies on now
    assert waits == [True] and not led.display.leader.moving
    there = box.pos()
    assert there.y() == stood.y() and there.x() <= stood.x()  # only as the window lets it
    typed(led, box.notes, " And calm.")
    assert box.pos() == there and waits == [True]
    QTest.keyClick(box.notes, Qt.Key.Key_Return)
    assert noted == ["It is clear. And calm."] and waits == [True, False]
    assert box.width() == usual and box.height() == high  # put away, at its own size again
    assert box.notes.placeholderText() == "Saved" and box.unkept() == ""
    assert box.pos() == stood and not led.display.leader.moving  # and where it was
    click(led, box.notes.viewport())  # another note: the box is empty and says nothing
    assert box.notes.toPlainText() == "" and box.notes.placeholderText() == ""
    typed(led, box.notes, "x")
    box.notes.clear_button.click()  # only what is typed goes, and the script goes on
    assert noted == ["It is clear. And calm."] and box.unkept() == ""
    assert waits == [True, False, True, False]
    box.show_note("Kept before.")  # what a host has for this question
    assert box.notes.toPlainText() == "" and box.notes.placeholderText() == "Saved"
    assert not box.notes.open and box.notes.saved == "Kept before."
    click(led, box.shrink)  # the small form has no room for it
    assert box.small and not box.notes.isVisible()
    click(led, box.grow)
    led.display.speaking_box.elsewhere = lambda: True  # a presenter's window has the question
    box.fit()
    assert not box.question.isVisible() and not box.notes.isVisible()


def test_the_box_has_its_menu_button_in_each_of_its_forms(led):
    box = led.display.speaking_box
    assert not any(b.isVisible() for b in box.dots)  # no host offers anything to choose
    box.has_menu = True
    box.fit()
    beside_name, in_small, last_row = box.dots
    assert beside_name.isVisible() and not last_row.isVisible() and beside_name.text() == "\u22ef"
    asked = []
    box.menus = asked.append
    click(led, beside_name)
    assert asked == [beside_name]
    click(led, box.shrink)
    assert box.small and in_small.isVisible() and not beside_name.isVisible()
    assert box.rect().contains(in_small.geometry()) and in_small.size() == box.grow.size()
    click(led, in_small)
    assert asked == [beside_name, in_small]
    click(led, box.grow)
    led.run.next()  # a step without words for the ear: no name, so it is in the last row
    box.has_menu = True  # as a host that offers something says at each step
    box.fit()
    assert last_row.isVisible() and not beside_name.isVisible()
