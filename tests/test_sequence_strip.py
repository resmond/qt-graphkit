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
from graphkit_core.talk import Aloud

from qt_graphkit._qt import Qt, QtCore, QtGui
from qt_graphkit.widgets import PresenterWindow, SequenceStrip
from qt_graphkit.widgets.presenter import CHANGED, KEPT


class Walk(Track):
    results = {}
    lanes = ()
    ended = came = problem = ""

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
            f"At {self.cursor.at}", (words,), self.cursor.next or "", "", "A press", self.came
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
