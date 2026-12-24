"""Quick notes and super-notes in the window (D68), offscreen: the stages pictured in the
draft (6d2, 6d3-6d5, 6s2-6s5, 6s3b-e) and the stripe the owner added (2026-12-18)."""

import pytest
from graphkit_core.notes import Activity, Folder, Statement
from graphkit_core.notes.statement import Op
from graphkit_core.talk.dictation import Speech
from graphkit_core.talk.hearing import HearingConfig

from qt_graphkit._qt import Qt, QtWidgets
from qt_graphkit.widgets import Bubbles, NoteCard, SuperPanels


@pytest.fixture
def host(qtbot, tmp_path):
    w = QtWidgets.QWidget()
    w.resize(1200, 800)
    qtbot.addWidget(w)
    w.show()
    qtbot.waitExposed(w)
    activity = Activity()
    activity.did("opened the view")
    saved = []

    def context():
        return {
            "nodes": [],
            "where": "a test",
            "state": {},
            "source": "",
            "activity": activity,
            "titles": {"authoring-tuning": "Tuning", "pace": "Revelation Pace"},
        }

    card = NoteCard(
        w,
        context,
        Speech(False, "not in tests"),
        HearingConfig(),
        folder=Folder(tmp_path / "notes"),
    )
    card.saved.connect(saved.append)
    card.setGeometry(40, 400, 520, 260)
    card.show()
    card.open()
    return w, card, saved


def type_in(qtbot, card, words):
    card.text.setFocus()
    qtbot.keyClicks(card.text, words)


def test_enter_saves_and_the_card_is_ready_for_the_next_note(host, qtbot):
    """6d2: Enter saves; the card stays, empty and Ready; an empty note is not saved."""
    _w, card, saved = host
    assert card.pill.text() == "Ready"
    type_in(qtbot, card, "the pace slider is too coarse")
    qtbot.keyClick(card.text, Qt.Key.Key_Return)
    assert [n.text for n in saved] == ["the pace slider is too coarse"]
    assert saved[0].doing == ["opened the view"]
    assert card.text.toPlainText() == "" and card.pill.text().startswith("Saved")
    qtbot.keyClick(card.text, Qt.Key.Key_Return)
    assert len(saved) == 1 and card.pill.text() == "Nothing to save"
    qtbot.waitUntil(lambda: card.pill.text() in ("Ready", "Nothing to save"), timeout=2500)


def test_shift_enter_is_a_new_line(host, qtbot):
    _w, card, saved = host
    type_in(qtbot, card, "one")
    qtbot.keyClick(card.text, Qt.Key.Key_Return, Qt.KeyboardModifier.ShiftModifier)
    type_in(qtbot, card, "two")
    assert card.text.toPlainText() == "one\ntwo" and not saved


def test_a_picked_field_goes_with_the_note_by_its_name(host, qtbot):
    """6i: what is picked is attached and named as the person sees it."""
    _w, card, saved = host
    assert card.pick.isChecked() and card.picking
    card.toggle_target("authoring-tuning/pace")
    assert "Tuning › Revelation Pace" in card.nodes.text()
    qtbot.keyClick(card.text, Qt.Key.Key_Return)  # attachments alone are a note
    assert saved[0].targets == ["authoring-tuning/pace"]
    card.pick.setChecked(False)
    assert not card.picking and "nothing attached" in card.nodes.text()


def test_bubbles_add_change_and_delete(host, qtbot):
    """6d3-6d5: the notes said rise as bubbles; one handed back is changed in place, or gone."""
    w, card, saved = host
    bubbles = Bubbles(w)
    card.saved.connect(bubbles.put)
    for words in ("first", "second"):
        type_in(qtbot, card, words)
        qtbot.keyClick(card.text, Qt.Key.Key_Return)
    bubbles.anchor(card.geometry().topLeft(), 0)
    assert [b.note.text for b in bubbles.bubbles()] == ["first", "second"]  # newest at the bottom
    assert bubbles.geometry().bottom() < card.geometry().top()

    first = saved[0]
    card.edit(first, add=True)  # "Add to it"
    assert card.pill.text() == "Adding" and card.text.toPlainText() == "first "
    type_in(qtbot, card, "and more")
    qtbot.keyClick(card.text, Qt.Key.Key_Return)
    changed = saved[-1]
    assert changed.id == first.id and changed.text == "first and more" and changed.edited
    assert [b.note.text for b in bubbles.bubbles()] == ["first and more", "second"]

    card.edit(saved[1])  # "Change it", then Esc leaves it as it was
    assert card.pill.text() == "Editing"
    qtbot.keyClick(card.text, Qt.Key.Key_Escape)
    assert card.editing is None and card.isVisible()

    bubbles.drop(saved[1].id)  # "Delete it"
    assert [b.note.text for b in bubbles.bubbles()] == ["first and more"]


def grow(card, qtbot):
    card.grow.setChecked(True)
    assert card.big and card.supers is not None and card.keep.text() == "Add"
    return card.supers


def test_spoken_commands_make_points_and_levels(host, qtbot):
    """6s2: words make points; tab, untab and next point shape them; Enter adds what is typed."""
    _w, card, _saved = host
    supers = grow(card, qtbot)
    card.took.emit([Op("text", "Cards unfold")])  # what was heard, parsed
    card.took.emit(
        [Op("tab"), Op("text", "a road not taken"), Op("next"), Op("text", "pace nudges")]
    )
    type_in(qtbot, card, "Untab. typed")
    qtbot.keyClick(card.text, Qt.Key.Key_Return)
    s = supers.s
    assert [p.text for p in s.points][:3] == ["Cards unfold", "a road not taken", "pace nudges"]
    assert [p.depth for p in s.points][:3] == [0, 1, 1]
    assert (s.points[-1].text, s.points[-1].depth) == ("typed", 0)  # typed commands work too
    assert [r.id for r in supers.list.point_rows()] == [p.id for p in s.points]


def test_go_to_start_and_a_doubtful_command_is_flagged(host, qtbot, tmp_path):
    """6s3: the cursor can go back; a command among other words is flagged, not obeyed."""
    _w, card, _ = host
    supers = grow(card, qtbot)
    supers.take("One. Next point. Two. Go to start. Zero", spoken=True)
    assert [p.text for p in supers.s.points][0] == "Zero"
    supers.take("Indent the second line please", spoken=True)
    flagged = [p for p in supers.s.points if p.flag]
    assert flagged, "a command inside a sentence is kept as text and flagged"
    assert supers.folder.exceptions.all()[-1]["kind"] == "maybe a command"
    i = supers.s.points.index(flagged[0])
    supers.settle(i, "text")
    assert not supers.s.points[i].flag
    assert supers.folder.exceptions.all()[-1]["kind"] == "settled: text"


def test_checks_before_sending_then_send_once(host, qtbot):
    """6s4: Send checks first; a second Send sends anyway, once, to the clipboard."""
    _w, card, _ = host
    supers = grow(card, qtbot)
    sent = []
    supers.sent.connect(sent.append)
    supers.take("Tab stops are odd here", spoken=False)  # flagged: maybe a command
    supers.send()
    assert not sent and supers.found.isVisibleTo(supers) and "anyway" in supers.send_b.text()
    supers.send()
    assert len(sent) == 1 and "Tab stops" in sent[0]
    assert QtWidgets.QApplication.clipboard().text() == sent[0]
    assert supers.s.points == []


def test_the_repeat_back_takes_room_only_once_written(host, qtbot):
    """6s5: "Ready" until repeat-back.md is written; then it is shown beside the statement."""
    _w, card, _ = host
    supers = grow(card, qtbot)
    assert not supers.repeat_back_shown
    supers.folder.repeat_back.write_text("# I heard\n\n1. cards unfold\n")
    supers.read_repeat_back()
    assert supers.repeat_back_shown and "cards unfold" in supers.repeat.text()


def test_type_size_is_kept_and_undo_goes_back(host, qtbot, tmp_path):
    """6s3b/6s3e: Ctrl + sizes the type (kept for next time); Ctrl+Z with an empty box undoes."""
    _w, card, _ = host
    supers = grow(card, qtbot)
    qtbot.keyClick(card.text, Qt.Key.Key_Plus, Qt.KeyboardModifier.ControlModifier)
    assert supers.k > 1.0 and supers.folder.type_size() == supers.k
    qtbot.keyClick(card.text, Qt.Key.Key_0, Qt.KeyboardModifier.ControlModifier)
    assert supers.k == 1.0
    supers.take("first. Next point. second", spoken=False)
    assert len(supers.s.points) == 2
    qtbot.keyClick(card.text, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
    assert len(supers.s.points) == 0
    redo = Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier
    qtbot.keyClick(card.text, Qt.Key.Key_Z, redo)
    assert len(supers.s.points) == 2


def test_a_click_on_a_point_opens_its_box(host, qtbot):
    """6s3c/6s3d: a click puts an editable box round the point; Enter keeps, Esc leaves it."""
    _w, card, _ = host
    supers = grow(card, qtbot)
    supers.take("first. Next point. second", spoken=False)
    supers._clicked(0)
    assert supers.editor is not None and supers.s.at == 0
    supers.editor.setPlainText("first, changed")
    qtbot.keyClick(supers.editor, Qt.Key.Key_Return)
    assert supers.editor is None and supers.s.points[0].text == "first, changed"
    supers._clicked(1)
    supers.editor.setPlainText("nothing")
    qtbot.keyClick(supers.editor, Qt.Key.Key_Escape)
    assert supers.s.points[1].text == "second"


def test_the_statement_survives_a_new_card(host, qtbot, tmp_path):
    _w, card, _ = host
    supers = grow(card, qtbot)
    supers.take("kept", spoken=False)
    again = SuperPanels(supers.folder)
    qtbot.addWidget(again)
    assert [p.text for p in again.s.points] == ["kept"]


# ---- the stripe: several rows at once (the owner, 2026-12-18)
@pytest.fixture
def five(qtbot, tmp_path):
    supers = SuperPanels(Folder(tmp_path / "notes"))
    qtbot.addWidget(supers)
    supers.resize(900, 600)
    supers.show()
    qtbot.waitExposed(supers)
    supers.take(
        "One. Next point. Two. Next point. Three. Next point. Four. Next point. Five", spoken=False
    )
    assert len(supers.s.points) == 5
    return supers


def texts(supers):
    return [p.text.rstrip(".") for p in supers.s.points]


def laid_out(supers, qtbot):
    qtbot.wait(30)
    supers.list.inner.layout().activate()
    assert supers.list.row_of(1).geometry().top() > supers.list.row_of(0).geometry().top()


def ids(supers, *at):
    return [supers.s.points[i].id for i in at]


def test_each_row_has_a_stripe_with_mark_and_indent_buttons(five):
    rows = five.list.point_rows()
    assert len(rows) == 5
    for r in rows:
        assert r.stripe.mark.text() == "○"
        assert r.stripe.indent.text() == "⇥" and r.stripe.outdent.text() == "⇤"


def test_marked_rows_indent_and_outdent_together(five, qtbot):
    for i in (1, 2):
        five.list.row_of(i).stripe.mark.click()
    assert five.list.marked == set(ids(five, 1, 2))
    assert five.list.row_of(1).stripe.mark.text() == "●"
    five.list.row_of(2).stripe.indent.click()  # a marked row's button acts on all marked
    assert [p.depth for p in five.s.points] == [0, 1, 1, 0, 0]
    five.list.row_of(1).stripe.outdent.click()
    assert [p.depth for p in five.s.points] == [0, 0, 0, 0, 0]
    five.list.row_of(4).stripe.indent.click()  # an unmarked row: only itself
    assert [p.depth for p in five.s.points] == [0, 0, 0, 0, 1]


def test_shift_marks_a_range(five, qtbot, monkeypatch):
    five.list.row_of(1).stripe.mark.click()
    monkeypatch.setattr(
        QtWidgets.QApplication, "keyboardModifiers", lambda: Qt.KeyboardModifier.ShiftModifier
    )
    five.list.toggle_mark(five.s.points[3].id)
    assert five.list.marked == set(ids(five, 1, 2, 3))


def test_delete_and_alt_arrows_act_on_marked_rows(five, qtbot):
    five.list.mark(ids(five, 0, 2))
    box = QtWidgets.QPlainTextEdit()
    qtbot.addWidget(box)

    def press(key, mods=Qt.KeyboardModifier.NoModifier):
        from qt_graphkit._qt import QtGui

        e = QtGui.QKeyEvent(QtGui.QKeyEvent.Type.KeyPress, key, mods)
        return five.key(e, box_empty=True)

    assert press(Qt.Key.Key_Down, Qt.KeyboardModifier.AltModifier)
    # the selection moves as one block, its first one place down
    assert texts(five) == ["Two", "One", "Three", "Four", "Five"]
    assert press(Qt.Key.Key_Delete)
    assert texts(five) == ["Two", "Four", "Five"]
    assert five.list.marked == set()


def test_dragging_marked_rows_moves_them_together(five, qtbot):
    five.list.mark(ids(five, 0, 1))
    laid_out(five, qtbot)
    five.list.drag_start(five.list.row_of(0))
    five.list.drag_move(five.list.row_of(4).geometry().bottom() + 5)
    five.list.drag_end()
    assert texts(five) == ["Three", "Four", "Five", "One", "Two"]


def test_dragging_the_cursor_row_moves_the_cursor(five, qtbot):
    five.s.to_end()
    five._update()
    laid_out(five, qtbot)
    cursor = next(r for r in five.list.rows if r.id == "__cursor__")
    five.list.drag_start(cursor)
    five.list.drag_move(five.list.row_of(1).geometry().bottom() + 1)
    five.list.drag_end()
    assert five.s.at == 1


def test_statement_is_qt_free_underneath():
    assert Statement.__module__ == "graphkit_core.notes.statement"
