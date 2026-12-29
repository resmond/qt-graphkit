"""The sequence strip and the presenter's window, over a sequence that only counts its moves."""

import pytest
from graphkit_core.sequence import (
    AHEAD,
    DONE,
    FAILED,
    NOT_CHECKED,
    NOW,
    PASSED,
    Cursor,
    Mark,
    Notes,
    Piece,
    Strip,
    Track,
)
from graphkit_core.sequence.presenting import ANSWER, DO, GO_ON, GO_ON_LEVEL, GOES_ON, SAVE, WORDS
from graphkit_core.talk import Aloud

from qt_graphkit._qt import Qt, QtCore, QtGui, QtWidgets
from qt_graphkit.widgets import PresenterWindow, SequenceStrip, look, scriptpath
from qt_graphkit.widgets.presenter import CHANGED, CLEARED, KEPT


class Walk(Track):
    results = {}
    lanes = ()
    ended = came = problem = do = ""

    def __init__(self, *steps):
        super().__init__(Cursor(steps))

    def strip(self):
        c = self.cursor
        marks = [
            Mark(
                s,
                f"The step {s}",
                NOW if s == c.at else DONE if s in c.seen else AHEAD,
                ("guide", "person")[n % 2],
                result=self.results.get(s, ""),
            )
            for n, s in enumerate(c.steps)
        ]
        more = {"can_previous": c.previous is not None, "can_next": c.next is not None}
        return Strip("A walk", tuple(marks), c.at, lanes=self.lanes, ended=self.ended, **more)

    def notes(self):
        words = Piece("**Bold** <b>as written</b> [a link](http://example.org)", "Part 1")
        return Notes(
            f"At {self.cursor.at}",
            (words,),
            self.cursor.next or "",
            "",
            "A press",
            self.came,
            do=self.do,
        )


def test_the_moves_the_clicks_and_the_keys(qtbot):
    w, track = SequenceStrip(), Walk("a", "b", "c")
    qtbot.addWidget(w)
    w.resize(900, 140)
    w.show()
    w.show_track(track)
    assert w.says.text() == "Start, 3 steps ahead"
    assert not w.buttons["start"].isEnabled() and not w.buttons["previous"].isEnabled()
    qtbot.mouseClick(w.buttons["next"], Qt.MouseButton.LeftButton)
    assert track.cursor.at == "a" and w.says.text() == "Step 1 of 3"
    spot = w.line.spots["c"].center()
    qtbot.mouseClick(w.line, Qt.MouseButton.LeftButton, pos=spot)
    assert track.cursor.at == "c" and not w.buttons["end"].isEnabled()
    for key, at in (("Left", "b"), ("PageUp", "a"), ("Home", ""), ("End", "c"), ("Right", "c")):
        qtbot.keyClick(w.line, getattr(Qt.Key, f"Key_{key}"))
        assert track.cursor.at == at
    assert "Step 3 of 3" in w.line.accessibleName()


def test_two_strips_show_one_cursor(qtbot):
    track, strips = Walk("a", "b"), [SequenceStrip(), SequenceStrip()]
    for w in strips:
        qtbot.addWidget(w)
        w.show_track(track)
    strips[0].move_by("next")
    strips[1].move_by("next")
    assert [w.line.strip.at for w in strips] == ["b", "b"]
    strips[0].show_track(None)
    track.go("a")
    assert strips[0].line.strip is None and strips[1].line.strip.at == "a"


def test_steps_stand_evenly_and_a_second_lane_makes_room(qtbot):
    w, track = SequenceStrip(), Walk("a", "b", "c", "d")
    qtbot.addWidget(w)
    w.resize(1000, 200)
    w.show()
    w.show_track(track)
    xs = [p.x() for p in w.line._at.values()]
    steps = [b - a for a, b in zip(xs, xs[1:], strict=False)]
    assert max(steps) - min(steps) <= 1
    assert len({p.y() for p in w.line._at.values()}) == 1
    low = w.line.sizeHint().height()
    track.lanes = (("guide", "Guide"), ("person", "Person"))
    w.refresh()
    assert len({p.y() for p in w.line._at.values()}) == 2 and w.line.sizeHint().height() > low


def test_a_result_changes_the_drawing(qtbot):
    track = Walk("a", "b", "c")
    w = SequenceStrip()
    qtbot.addWidget(w)
    w.resize(900, 200)
    w.show()
    w.show_track(track)
    track.ended = "Finished"
    pictures = []
    for result in ("", PASSED, FAILED, NOT_CHECKED):
        track.results = {"a": result}
        w.refresh()
        w.line.resize(w.line.sizeHint())
        pictures.append(w.line.grab().toImage())
    assert all(a != b for n, a in enumerate(pictures) for b in pictures[n + 1 :])


@pytest.fixture
def window(qtbot):
    class Now:
        track, aloud, time = None, None, 100.0

    now = Now()
    w = PresenterWindow(lambda: now.track, lambda: now.aloud, lambda: now.time)
    w.now = now
    qtbot.addWidget(w)
    w.show()
    return w


def test_without_anything_to_show_it_says_what_it_is_for(window):
    assert window.isWindow() and window.parentWidget() is None
    assert window.pages.currentWidget() is window.empty
    assert "second screen" in window.empty.text() and not window.again.isVisible()


def test_it_follows_the_sequence_the_voice_and_the_time(window):
    now, track = window.now, Walk("a", "b")
    now.track = track
    window.follow()
    assert window.pages.currentWidget() is window.parts and window.time.text() == ""
    track.go("a")
    now.time = 165.0
    window._show_time()
    assert window.step.text() == "At a" and window.time.text() == "1:05"
    page = window.words.toPlainText()
    assert "Bold <b>as written</b> a link" in page and "href" not in window.words.toHtml()
    now.aloud = Aloud("saying", "Words for the ear.", "The rest.")
    window.follow()
    beside = window.beside.toPlainText()
    assert "Being said now" in beside and "The rest." in beside and "A press" in beside
    track.came = "Approved"
    window.follow()
    assert "The verdict came" in window.beside.toPlainText()
    window.note_press("Next")
    assert "Next, just now" in window.pressed.text()
    window.again.click()
    assert window.time.text() == "0:00"
    now.track = None
    window.follow()
    assert window.pages.currentWidget() is window.empty and window.time.text() == ""


def test_a_closed_window_listens_no_more(qtbot, window):
    track = window.now.track = Walk("a", "b")
    window.follow()
    with qtbot.waitSignal(window.closed):
        window.close()
    track.go("a")
    assert window.strip.track is None and not track.cursor._watchers


def test_larger_text_is_larger_everywhere(window):
    font = QtGui.QFont(window.font())
    font.setPointSizeF(20)
    window.set_font(font)
    assert window.strip.line.font().pointSizeF() == 20 == window.beside.font().pointSizeF()
    assert window.step.font().pointSizeF() > window.words.font().pointSizeF() > 20


def test_a_question_takes_an_answer_with_enter(window, qtbot):
    """The presenter's window takes the answer to the present step's question (2026-12-19)."""
    now, track = window.now, Walk("a", "b")
    kept = {"a": "earlier"}
    window.asks = lambda: ("a", "Is it one idea?") if track.cursor.at == "a" else None
    window.answer_for = lambda key: kept.get(key, "")
    got = []
    window.answered.connect(lambda key, text: got.append((key, text)))
    now.track = track
    window.follow()
    track.go("a")
    window.follow()
    assert window.answer_part.isVisible() and window.question.text() == "Is it one idea?"
    assert window.answer.toPlainText() == "earlier" and window.answer_state.text() == KEPT
    window.answer.clear()
    qtbot.keyClicks(window.answer, "two words")
    qtbot.keyClick(
        window.answer, QtCore.Qt.Key.Key_Return, QtCore.Qt.KeyboardModifier.ShiftModifier
    )
    qtbot.keyClicks(window.answer, "focus")
    assert not got  # Shift+Enter is a new line
    qtbot.keyClick(window.answer, QtCore.Qt.Key.Key_Return)
    assert got == [("a", "two words\nfocus")] and window.answer_state.text() == KEPT
    track.go("b")
    window.follow()
    assert not window.answer_part.isVisible()


def test_what_was_typed_is_kept_on_going_on_and_only_once(window, qtbot):
    """In the first live review it was lost without Enter, and written again at each Enter."""
    got = []
    asked = {"now": ("a", "Easier?")}
    window.now.track = Walk("a", "b", "c")
    window.asks = lambda: asked["now"]
    window.answered.connect(lambda key, text: got.append((key, text)))
    window.follow()
    qtbot.keyClicks(window.answer, "much clearer")
    assert window.answer_state.text() == CHANGED and got == []
    for _ in range(3):
        qtbot.keyClick(window.answer, QtCore.Qt.Key.Key_Return)
    assert got == [("a", "much clearer")] and window.answer_state.text() == KEPT
    asked["now"] = ("b", "And this?")
    window.follow()
    assert got == [("a", "much clearer")] and window.answer.toPlainText() == ""
    qtbot.keyClicks(window.answer, "without Enter")
    asked["now"] = ("c", "The last?")
    window.follow()
    assert got[1:] == [("b", "without Enter")]
    qtbot.keyClicks(window.answer, "and at the end")
    window.close()
    assert got[2:] == [("c", "and at the end")]


AMBER = "#ff9f1c"


def ambers(window):
    """Which parts of the window are drawn in amber."""
    out = []
    if AMBER in window.words.toHtml():
        out.append("words")
    if window.question.palette().windowText().color().name() == AMBER:
        out.append("question")
    if AMBER in window.answer.styleSheet():
        out.append("box")
    if AMBER in window.beside.toHtml():
        out.append("waits")
    if window.go_on.aim:
        out.append("button")
    return out


@pytest.fixture
def dark(qapp):
    """The application in the dark scheme, and as it was afterwards."""
    old = qapp.palette(), qapp.styleSheet(), qapp.style().objectName(), qapp.property("worn")
    look.wear(qapp, "dark")
    yield
    qapp.setStyleSheet(old[1])
    qapp.setStyle(old[2])
    qapp.setPalette(old[0])
    qapp.setProperty("worn", old[3])


@pytest.fixture
def asked(dark, window):
    """The window at a step with a question, in the dark scheme."""
    track = window.now.track = Walk("a", "b", "c")
    window.asks = lambda: (track.cursor.at, "Does it hide a box?") if track.cursor.at else None
    track.go("a")
    window.follow()
    window.activateWindow()
    return window


def test_amber_goes_from_the_words_to_the_question_to_the_button(asked, qtbot):
    """One thing at a time is amber: where the person is to look or to act (D96)."""
    asked.now.aloud = Aloud("saying", "Words for the ear.")
    asked.follow()
    assert asked.attention == WORDS and ambers(asked) == ["words"]
    asked.now.aloud = Aloud("said", "Words for the ear.")
    asked.follow()
    assert asked.attention == ANSWER and ambers(asked) == ["question", "box"]
    asked._pause.setInterval(50)
    qtbot.keyClicks(asked.answer, "no")
    assert asked.attention == ANSWER
    assert not asked.go_on.aim and asked.go_on.text() == SAVE
    qtbot.waitUntil(lambda: asked.attention == GO_ON)  # they stopped typing
    assert ambers(asked) == ["button"] and asked.go_on.text() == SAVE
    slow = asked.go_on._moves.duration()
    qtbot.keyClick(asked.answer, Qt.Key.Key_Return)
    assert asked.go_on.text() == GOES_ON and asked.go_on.aim == GO_ON_LEVEL
    assert asked.go_on._moves.duration() * 4 < slow  # done: it need not wait any more
    qtbot.waitUntil(lambda: asked.go_on.level == GO_ON_LEVEL)


def test_the_button_saves_what_is_typed_before_it_goes_on(asked, qtbot):
    got, track = [], asked.now.track
    asked.answered.connect(lambda key, text: got.append((key, text)))
    assert asked._pause.interval() == 20_000 and not asked.clear.isEnabled()
    qtbot.keyClicks(asked.answer, "no")
    high = asked.go_on.height()
    qtbot.mouseClick(asked.go_on, Qt.MouseButton.LeftButton)
    assert got == [("a", "no")] and track.cursor.at == "a" and asked.go_on.text() == GOES_ON
    assert asked.go_on.height() == high
    qtbot.keyClick(asked.strip.line, Qt.Key.Key_Space)
    assert track.cursor.at == "b" and got == [("a", "no")]


def test_a_comment_is_cleared_and_what_was_kept_is_taken_back(asked, qtbot):
    got = []
    asked.answered.connect(lambda key, text: got.append((key, text)))
    qtbot.keyClicks(asked.answer, "no")
    qtbot.mouseClick(asked.clear, Qt.MouseButton.LeftButton)
    assert not got and asked.answer.toPlainText() == "" and asked.go_on.text() == GOES_ON
    qtbot.keyClicks(asked.answer, "yes")
    qtbot.keyClick(asked.answer, Qt.Key.Key_Return)
    qtbot.mouseClick(asked.clear, Qt.MouseButton.LeftButton)
    assert got == [("a", "yes"), ("a", "")] and asked.attention == ANSWER
    assert asked.answer_state.text() == CLEARED and not asked.clear.isEnabled()


def test_who_types_before_the_voice_is_done_is_not_called_back(asked, qtbot):
    asked.now.aloud = Aloud("saying", "Words for the ear.")
    asked.follow()
    qtbot.keyClicks(asked.answer, "no")
    assert ambers(asked) == ["question", "box"]
    qtbot.keyClick(asked.answer, Qt.Key.Key_Return)
    assert ambers(asked) == ["button"]  # Enter: done at once


def test_the_space_bar_goes_on_but_not_from_the_answer(asked, qtbot):
    track = asked.now.track
    asked.answer.setFocus()
    qtbot.waitUntil(asked.answer.hasFocus)
    qtbot.keyClicks(asked.answer, "a b")
    assert track.cursor.at == "a" and asked.answer.toPlainText() == "a b"
    qtbot.keyClick(asked.answer, Qt.Key.Key_Return)
    assert asked.strip.line.hasFocus()  # so that the space bar goes on
    qtbot.keyClick(asked.strip.line, Qt.Key.Key_Space)
    assert track.cursor.at == "b"
    asked.answer.setFocus()
    qtbot.mouseClick(asked.go_on, Qt.MouseButton.LeftButton)
    assert track.cursor.at == "c" and asked.strip.line.hasFocus()  # not in the next answer


def test_a_step_done_in_the_main_window_greys_the_button_and_says_what(asked, qtbot):
    track = asked.now.track
    track.do = "Click View"
    asked.follow()
    assert asked.go_on.text() == "Click View" and not asked.go_on.isEnabled()
    assert asked.attention == DO and ambers(asked) == ["question"]
    qtbot.keyClick(asked.strip.line, Qt.Key.Key_Space)
    assert track.cursor.at == "a"
    asked.asks = lambda: None  # no answers are kept: the line beside the words says it
    asked.follow()
    assert not asked.answer_part.isVisible() and ambers(asked) == ["waits"]


def test_the_same_words_in_another_colour_stay_where_they_were_scrolled_to(asked):
    asked.now.track.notes = lambda: Notes("Long", (Piece("\n\n".join(["A line."] * 90)),))
    asked.now.aloud = Aloud("saying", "Words.")
    asked.follow()
    bar = asked.words.verticalScrollBar()
    bar.setValue(200)
    asked.now.aloud = Aloud("said", "Words.")
    asked.follow()
    assert AMBER not in asked.words.toHtml() and bar.value() == 200


def test_the_answer_has_the_whole_width_or_half_a_screen_it_fills(asked, qtbot):
    margins = asked.layout().contentsMargins()
    inside = asked.width() - margins.left() - margins.right()
    assert asked.answer_part.width() == inside
    asked.showMaximized()
    qtbot.waitUntil(lambda: asked.answer_part.maximumWidth() == asked.width() // 2)
    asked.showNormal()
    qtbot.waitUntil(lambda: asked.answer_part.maximumWidth() > asked.width())


def test_the_moves_are_larger_in_the_middle_and_stay_where_they_are(asked):
    asked.resize(1500, 800)
    QtWidgets.QApplication.processEvents()
    strip, size = asked.strip, asked.font().pointSizeF()
    assert strip.says.font().pointSizeF() == pytest.approx(scriptpath.MOVES * size)
    first, last = strip.buttons["start"].geometry(), strip.buttons["end"].geometry()
    box = strip.box.geometry()
    assert abs(box.left() - (strip.moves.width() - box.right())) <= 3
    assert abs(first.left() - (box.width() - last.right())) <= 3
    places = []
    for step in ("a", "b", "c"):
        asked.now.track.go(step)
        QtWidgets.QApplication.processEvents()
        places.append(strip.buttons["next"].geometry())
    assert len({p.left() for p in places}) == 1
    font = QtGui.QFont(asked.font())
    font.setPointSizeF(size := 22)
    asked.set_font(font)
    asked.resize(620, 800)  # a narrow window: as large as fits
    QtWidgets.QApplication.processEvents()
    assert asked.width() < 800 and strip.says.font().pointSizeF() < scriptpath.MOVES * size
    assert strip.box.geometry().right() <= strip.moves.width()


def test_the_scriptpath_control_is_a_card_and_stays_as_high(asked):
    """A title bar with Script at the far left, the time at the far right; two lanes (D97, D99)."""
    path, track = asked.path, asked.now.track
    track.lanes = (("guide", "Guide"), ("person", "Person"))
    asked.follow()
    for _ in range(4):  # the layouts inside each other settle one after another
        QtWidgets.QApplication.processEvents()
    highs = set()
    for step in ("a", "b", "c", ""):
        track.go(step)
        QtWidgets.QApplication.processEvents()
        highs.add(path.height())
        assert len({p.y() for p in path.strip.line._at.values()}) == 2  # a lane for each
    assert len(highs) == 1
    bar = [w.geometry().left() for w in (path.menu_button, path.title, path.again, path.time)]
    assert bar == sorted(bar) and bar[0] < 40 and path.width() - path.time.geometry().right() < 20
    heads = {w.font().pointSizeF() for w in (path.menu_button, path.title, path.again, path.time)}
    assert len(heads) == 1  # one line of one size
    card, around = path.palette().window().color(), asked.palette().window().color()
    assert card.lightness() > around.lightness()  # it stands out from the window
    asked.now.track = None
    asked.follow()  # nothing is shown: a script can still be picked
    assert path.menu_button.isVisible() and not path.strip.isVisible()


def test_a_step_done_by_a_click_has_a_pointer(qtbot):
    pictures = []
    for waits in (False, True):
        w = SequenceStrip(in_card=True)
        w.line.one_path = True
        qtbot.addWidget(w)
        w.resize(900, 200)
        marks = (Mark("a", "A", waits=waits), Mark("b", "B"))
        track = Walk("a", "b")
        track.strip = lambda marks=marks: Strip("x", marks)
        w.show_track(track)
        w.line.resize(w.line.sizeHint())
        pictures.append(w.line.grab().toImage())
    assert pictures[0] != pictures[1]


SAID = "Now look at the graph beside it, and at the card below it. Is it free?"


@pytest.fixture
def read_aloud(asked):
    """The voice reads: its words are not those of the main window."""
    track = asked.now.track
    track.notes = lambda: Notes(
        "Look", (Piece("Look here."), Piece("It moves.", "See")), spoken=SAID
    )
    asked.now.aloud = Aloud("coming", SAID)
    asked.follow()
    return asked


def test_the_voices_own_words_stand_large_while_it_reads(read_aloud):
    page = read_aloud.words.toPlainText()
    assert page.startswith(SAID) and "Look here." not in page and "It moves." in page
    assert SAID not in read_aloud.beside.toPlainText()  # once is enough
    read_aloud.now.aloud = None  # between two callouts: no flash of the other words
    read_aloud.follow()
    assert read_aloud.words.toPlainText().startswith(SAID)
    read_aloud.now.aloud = Aloud("silent", SAID)
    read_aloud.follow()
    assert read_aloud.words.toPlainText().startswith("Look here.")


def part(word, level):
    return SAID.index(word), SAID.index(word) + len(word), level


def test_the_words_around_the_one_that_is_heard_stand_out_where_they_are(read_aloud, qtbot):
    spoken, clock = read_aloud.words.spoken, [0.0]
    spoken.clock = lambda: clock[0]
    before = read_aloud.words.viewport().grab().toImage()
    read_aloud.now.aloud = Aloud("saying", SAID, lit=(part("graph", 1.0), part("beside", 0.4)))
    read_aloud.follow()
    assert read_aloud._beat.isActive()
    read_aloud._follow_voice()
    assert spoken.lit == {part("graph", 0)[:2]: 1.0, part("beside", 0)[:2]: 0.4}
    ((word, left, _, _),) = spoken.places(part("graph", 0)[:2])
    ((_, right, _, _),) = spoken.places(part("beside", 0)[:2])
    assert word == "graph"
    after = read_aloud.words.viewport().grab().toImage()
    k = after.devicePixelRatio()
    changed = [
        x
        for x in range(after.width())
        for y in range(int(left.top() * k), int(left.bottom() * k))
        if after.pixel(x, y) != before.pixel(x, y)
    ]
    assert changed  # and nothing beside them moved
    assert min(changed) >= left.left() * k - 3 and max(changed) <= right.right() * k + 3


def test_when_the_voice_ends_the_words_go_out_the_weakest_first(read_aloud):
    spoken, clock = read_aloud.words.spoken, [0.0]
    spoken.clock = lambda: clock[0]
    read_aloud.now.aloud = Aloud("saying", SAID, lit=(part("it free", 0.5), part("Is", 0.25)))
    read_aloud.follow()
    read_aloud._follow_voice()
    read_aloud.now.aloud = Aloud("said", SAID)
    read_aloud.follow()  # the words are no longer amber, and the light still goes out by itself
    assert AMBER not in read_aloud.words.toHtml() and len(spoken.lit) == 2
    clock[0] = 0.15
    read_aloud._follow_voice()
    assert list(spoken.lit) == [part("it free", 0)[:2]] and read_aloud._beat.isActive()
    clock[0] = 1.0
    read_aloud._follow_voice()
    assert not spoken.lit and not read_aloud._beat.isActive()


def test_a_sentence_over_two_lines_is_lit_on_both(read_aloud):
    read_aloud.resize(420, 800)
    QtWidgets.QApplication.processEvents()
    page = read_aloud.words
    page.spoken.read(SAID, QtGui.QColor("orange"), QtGui.QColor("white"))
    end = SAID.index(".") + 1
    places = page.spoken.places((0, end))
    assert len(places) > 1 and "".join(p[0] for p in places) == SAID[:end]
    tops = [p[1].top() for p in places]
    assert tops == sorted(set(tops))


def test_each_look_has_more_colour_than_the_one_before(asked):
    path, track = asked.path, asked.now.track
    track.lanes = (("guide", "Ada"), ("person", "You"))
    asked.now.track.go("b")
    colourful = []
    for name in ("plain", "restrained", "middle", "rich"):
        path.set_look(name)
        QtWidgets.QApplication.processEvents()
        image = path.grab().toImage()
        spots = [(x, y) for x in range(0, image.width(), 2) for y in range(0, image.height(), 2)]
        colourful.append(sum(image.pixelColor(x, y).hsvSaturation() for x, y in spots))
    assert colourful == sorted(set(colourful))
