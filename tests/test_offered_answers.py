"""Answers that a step offers to its question fold out of the speaking box, and the button that
goes on reads Save while an answer is typed (graphkit-core ``speaking_box.offers``, ``notes``)."""

import pytest
from graphkit_core.options import Choices
from graphkit_core.sequence.run import ScriptRun
from graphkit_core.sequence.script import read_script
from graphkit_core.speaking_box import offers as O
from graphkit_core.speaking_box import settings as S
from test_box_leader import at, led  # noqa: F401 - the fixture

from qt_graphkit._qt import Qt

SCRIPT = """
kind = "guide script"
title = "A tour"
[[step]]
name = "one"
title = "One"
target = "accept"
text = "It accepts."
question = "Is it clear?"
options = [
  "pace",
  { kind = "answer", says = "Yes" },
  { kind = "answer", says = "No" },
]
[[step]]
name = "press"
title = "Press it"
target = "show"
text = "This shows it."
question = "Does it show?"
wait = "press"
options = [{ kind = "answer", says = "Yes" }, { kind = "answer", says = "Not yet" }]
[[step]]
name = "plain"
title = "No answers"
target = "accept"
text = "Only the box."
question = "What is still hard?"
[[step]]
name = "end"
title = "The end"
text = "Thank you."
"""


@pytest.fixture
def w(led, qtbot):  # noqa: F811
    led.run.leave()
    d, box = led.display, led.display.speaking_box
    d.leader.referred.veil.fade_ms = 0
    d.offer(Choices(S.ALL))
    led.kept = []
    box.takes_notes = True  # a host keeps answers
    box.chose = lambda chosen, comment: led.kept.append((chosen, comment))
    box.noted = lambda text: led.kept.append(text)
    led.run = ScriptRun(read_script(SCRIPT), d.guide)
    led.run.next()
    d.choose("Start")
    at(led, qtbot, "one")
    return led


def test_offered_answers_fold_out_by_themselves_above_what_is_adjusted(w, qtbot):
    d, referred = w.display, w.display.leader.referred
    box, bubble = d.speaking_box, referred.options
    assert bubble.isVisible() and box.options.isVisible()  # nobody asked: the step offers them
    assert list(bubble.answers) == ["Yes", "No"] and bubble.buttons == {}
    assert [b.text() for b in bubble.answers.values()] == ["Yes", "No"]
    assert bubble.answers["Yes"].toolTip() == O.TIP_GOES_ON
    assert bubble.pencil.text() == O.PENCIL and not bubble.pencil.isChecked()  # beside them
    assert not bubble.geometry().intersects(box.geometry()) and w.rect().contains(bubble.geometry())
    assert not any(b.isChecked() for b in bubble.answers.values())
    assert box.notes.isVisible()  # the answer box stays, for an answer that fits none of them
    referred.adjust("pace")  # the person adjusts a pick as well: it stands under the answers
    assert list(bubble.answers) == ["Yes", "No"] and list(bubble.buttons) == ["pace"]
    first = bubble.inside.layout().itemAt(0).widget()
    assert first.text() == O.TITLE
    bubble.settled["pace"].click()  # settled: the answers stay folded out
    assert bubble.isVisible() and list(bubble.answers) == ["Yes", "No"] and not bubble.buttons
    box.options.click()  # the box's own button folds them away, and out again
    assert not bubble.isVisible()
    box.options.click()
    assert bubble.isVisible()
    w.run.go("plain")
    at(w, qtbot, "plain")  # a step that offers none: nothing is folded out
    assert not bubble.isVisible() and not box.options.isVisible() and box.notes.isVisible()


def test_a_plain_answer_is_kept_with_one_click_and_goes_on(w, qtbot):
    d, bubble = w.display, w.display.leader.referred.options
    bubble.answers["Yes"].click()
    assert w.kept == [("Yes", "")]
    at(w, qtbot, "press")  # it went on by itself
    assert bubble.isVisible() and list(bubble.answers) == ["Yes", "Not yet"]
    assert bubble.answers["Yes"].toolTip() == O.TIP  # the step waits for a press: no way to go on
    bubble.answers["Not yet"].click()
    assert w.kept[-1] == ("Not yet", "") and w.run.cursor.at == "press"
    assert bubble.answers["Not yet"].isChecked() and not bubble.answers["Yes"].isChecked()
    bubble.answers["Yes"].click()  # another one takes its place
    assert w.kept[-1] == ("Yes", "") and bubble.answers["Yes"].isChecked()
    assert not bubble.answers["Not yet"].isChecked()
    d.speaking_box.show_note("Yes", "Not yet")  # a host says which one counts: it is marked
    assert bubble.answers["Not yet"].isChecked() and not bubble.answers["Yes"].isChecked()


def test_a_stand_in_answers_through_the_display_and_a_double_click_is_one_answer(w, qtbot):
    d, bubble = w.display, w.display.leader.referred.options
    box = d.speaking_box
    assert [e.says for e in d.offered()] == ["Yes", "No"]
    with pytest.raises(ValueError, match="does not offer 'Maybe' now .it offers: Yes, No"):
        d.answer_offered("Maybe")
    box.deaf_ms = 60_000  # the box has only just appeared: a click is no answer yet
    assert box.deaf
    bubble.answers["Yes"].click()
    assert w.kept == [] and w.run.cursor.at == "one" and not bubble.answers["Yes"].isChecked()
    d.answer_offered("No", comment=True)  # a stand-in is not a hasty hand; as with the pencil on
    assert w.kept == [("No", "")] and w.run.cursor.at == "one" and box.notes.open
    d.answer_offered("Yes")
    assert w.kept[-1] == ("Yes", "")
    box.deaf_ms = 0
    at(w, qtbot, "press")
    box.options.click()  # folded away: none is offered for a click
    assert d.offered() == ()


def test_with_the_pencil_on_an_answer_puts_the_answer_box_in_use_and_both_are_kept(w, qtbot):
    d, bubble = w.display, w.display.leader.referred.options
    box = d.speaking_box
    bubble.pencil.click()  # the person wants to say more
    assert box.refines and bubble.pencil.isChecked() and w.kept == []
    assert bubble.answers["No"].toolTip() == O.TIP_COMMENT == bubble.answers["Yes"].toolTip()
    bubble.pencil.click()  # and not: it toggles
    assert not box.refines and not bubble.pencil.isChecked()
    assert bubble.answers["Yes"].toolTip() == O.TIP_GOES_ON
    bubble.pencil.click()
    bubble.answers["No"].click()
    assert w.kept == [("No", "")] and w.run.cursor.at == "one"  # kept, and the step stays
    assert bubble.answers["No"].isChecked() and box.notes.open and not box.notes.toPlainText()
    box.notes.setPlainText("the letters are too small")
    assert box.keep_typed()  # the host keeps it: the step stays
    assert w.kept[-1] == ("No", "the letters are too small") and w.run.cursor.at == "one"
    box.notes.setPlainText("and too pale")  # another note goes with the same choice
    box.notes.keep()  # Enter: it is kept, and it goes on
    assert w.kept[-1] == ("No", "and too pale")
    at(w, qtbot, "press")  # another question: the pencil is off again
    assert not box.refines and not bubble.pencil.isChecked()
    box.notes.setPlainText("nothing")  # and what is typed is a note of its own, the whole answer
    box.notes.keep()  # this step waits for a press: the answer is kept, and it stays
    assert w.kept[-1] == "nothing" and w.run.cursor.at == "press" and box.notes.saved


def test_nothing_is_offered_while_another_window_has_the_question(w, qtbot):
    d, bubble = w.display, w.display.leader.referred.options
    w.beside.show()  # the presenter's window: it asks, and the box only explains
    w.run.go("press")
    at(w, qtbot, "press")
    assert not bubble.isVisible() and d.leader.referred.offered == ()
    assert not d.speaking_box.options.isVisible()
    w.beside.hide()
    w.run.go("one")
    at(w, qtbot, "one")
    assert bubble.isVisible() and list(bubble.answers) == ["Yes", "No"]


def test_the_button_that_goes_on_reads_save_while_an_answer_is_typed(w, qtbot):
    box = w.display.speaking_box
    go_on = box.buttons["Next"]
    assert go_on.text() == "Next" and not box.saves
    box.notes.setPlainText("It is clear, mostly.")
    assert go_on.text() == "Save" and box.saves and go_on.toolTip()
    wide = go_on.width()
    box.notes.setPlainText("")  # emptied again: nothing to save
    assert go_on.text() == "Next" and go_on.width() == wide  # nothing moved under the hand
    box.notes.setPlainText("It is clear, mostly.")
    go_on.click()  # it keeps the note, as Enter does, and goes on, as Enter does
    assert w.kept == ["It is clear, mostly."]
    at(w, qtbot, "press")


def test_enter_keeps_the_answer_and_goes_on_to_the_next_step(w, qtbot):
    box = w.display.speaking_box
    box.notes.take_up()
    qtbot.keyClicks(box.notes, "It is clear.")
    qtbot.keyClick(box.notes, Qt.Key.Key_Return, Qt.KeyboardModifier.ShiftModifier)
    assert w.kept == [] and w.run.cursor.at == "one"  # Shift+Enter: a new line
    qtbot.keyClicks(box.notes, "Mostly.")
    qtbot.keyClick(box.notes, Qt.Key.Key_Return)
    assert w.kept == ["It is clear.\nMostly."]
    at(w, qtbot, "press")
    assert not box.notes.open and not box.notes.toPlainText()  # put away, with nothing typed
