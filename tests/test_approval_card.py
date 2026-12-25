"""A question that waits (D80): the card, its item in the bar, the marks and the problem that
stays."""

import pytest
from graphkit_core.approvals import APPROVED, REFUSED, WAITING, Approvals
from graphkit_core.messages import PROBLEM, REPORT, SIGN
from graphkit_core.tools import ToolSpec, Words

from qt_graphkit._qt import Qt, QtCore, QtWidgets
from qt_graphkit.widgets import approval as A
from qt_graphkit.widgets.overlays import ButtonColumn, MessageBubble

SPEC = ToolSpec(
    "save", "", lambda: 1, needs_approval=True, words=lambda a: Words("Save <b>it</b>?", "Save it")
)
LONG = ToolSpec(
    "long",
    "",
    lambda: 1,
    needs_approval=True,
    words=lambda a: Words("Long?", "Go", details=("x " * 900, "short")),
)


@pytest.fixture
def win(qtbot):
    w = QtWidgets.QMainWindow()
    qtbot.addWidget(w)
    w.edit = QtWidgets.QLineEdit()
    w.setCentralWidget(w.edit)
    w.resize(1200, 700)
    w.now = 0.0
    w.approvals = Approvals(lambda: w.now)
    w.card = A.ApprovalCard(w, w.approvals, lambda: w.now)
    w.item = A.WaitingItem(w.card)
    w.statusBar().addPermanentWidget(w.item)
    w.show()
    qtbot.waitExposed(w)
    return w


def click(qtbot, button):
    qtbot.mouseClick(button, Qt.MouseButton.LeftButton)


def test_it_opens_by_itself_and_the_keyboard_stays_where_it_was(win, qtbot):
    win.activateWindow()
    win.edit.setFocus()
    assert win.card.isHidden() and win.item.isHidden()
    q = win.approvals.ask(SPEC, {}, "Claude, in the chat")
    win.resize(1000, 700)
    assert win.item.text() == "? 1"  # a narrow window's bar
    win.resize(1200, 700)
    assert win.card.isVisible() and win.item.text() == "1 question waiting"
    assert win.item.isVisible() and not win.card.isAncestorOf(win.focusWidget())
    qtbot.keyClicks(win.edit, "typing")
    qtbot.keyClick(win.edit, Qt.Key.Key_Return)
    assert win.edit.text() == "typing" and q.state == WAITING
    assert win.card.asks.textFormat() == Qt.TextFormat.PlainText  # a model's words
    bar = win.statusBar().geometry()
    assert win.card.geometry().bottom() < bar.top() and win.rect().contains(win.card.geometry())


def test_a_click_in_the_first_half_second_is_no_answer(win, qtbot):
    q = win.approvals.ask(SPEC, {}, "Claude")
    click(qtbot, win.card.yes)
    assert q.state == WAITING
    win.now = 0.6
    click(qtbot, win.card.yes)
    assert q.state == APPROVED and win.card.isHidden() and win.item.isHidden()


def test_escape_sets_it_aside_and_the_bar_brings_it_back(win, qtbot):
    q = win.approvals.ask(SPEC, {}, "Claude")
    win.now = 10
    win.card.no.setFocus()
    qtbot.keyClick(win.card.no, Qt.Key.Key_Escape)
    assert win.card.isHidden() and q.state == WAITING and win.item.isVisible()
    click(qtbot, win.item)
    assert win.card.isVisible()
    click(qtbot, win.card.no)  # it just came back: the half second counts again
    assert q.state == WAITING
    win.now = 11
    click(qtbot, win.card.no)
    assert q.state == REFUSED


def test_three_questions_one_after_another(win, qtbot):
    some = [win.approvals.ask(SPEC, {}, f"Claude {i}") for i in range(3)]
    for i, q in enumerate(some):
        assert win.card.who.text() == f"Claude {i}"
        assert win.card.count.text() == (f"1 of {3 - i}" if i < 2 else "asks")
        click(qtbot, win.card.yes)
        assert q.state == WAITING  # the next one has its half second too
        win.now += 1
        click(qtbot, win.card.yes if i != 1 else win.card.no)
    assert [q.state for q in some] == [APPROVED, REFUSED, APPROVED]


def test_a_withdrawn_question_leaves_and_a_long_one_shows_all_when_asked(win, qtbot):
    q = win.approvals.ask(LONG, {}, "Claude")
    text = win.card.details.findChildren(QtWidgets.QLabel)[0].text
    assert len(text()) <= 300 and win.card.all_button.isVisible()
    click(qtbot, win.card.all_button)
    labels = [x for x in win.card.details.findChildren(QtWidgets.QLabel)]
    assert len(labels[0].text()) > 1000 and win.card.all_button.isHidden()
    assert win.rect().contains(win.card.geometry())
    win.approvals.withdraw(q)
    assert win.card.isHidden() and win.item.isHidden()


def test_a_dialogs_escape_means_the_second_button(qtbot):
    seen = []

    def look(press):
        box = QtWidgets.QApplication.activeModalWidget()
        seen.append([b.text() for b in box.buttons()])
        press(box)

    def later(press):
        QtCore.QTimer.singleShot(50, lambda: look(press))

    later(lambda box: qtbot.keyClick(box, Qt.Key.Key_Escape))
    assert A.ask(None, "t", "Replace it?", "Replace it", "Keep the old one") is False
    later(lambda box: box.buttons()[0].click())
    assert A.ask(None, "t", "Replace it?", "Replace it", "Keep the old one") in (True, False)
    assert sorted(seen[0]) == ["Keep the old one", "Replace it"]


def test_a_mark_on_a_button_says_why(qtbot):
    view = QtWidgets.QGraphicsView()
    qtbot.addWidget(view)
    column = ButtonColumn(view)
    b = column.add("chat", "message-square", "Chat (Ctrl+Shift+C)")
    view.show()
    plain = b.grab().toImage()
    column.set_news("chat", "waiting", "1 question waiting")
    dot = b.grab().toImage()
    assert b.toolTip() == "Chat (Ctrl+Shift+C)\n1 question waiting"
    column.set_news("chat", "news", "A reply is ready")
    ring = b.grab().toImage()
    assert plain != dot and dot != ring and "question" not in b.toolTip()
    column.set_news("chat", "")
    assert b.grab().toImage() == plain and b.toolTip() == "Chat (Ctrl+Shift+C)"


def test_a_problem_stays_in_the_bar_until_it_is_dismissed(qtbot):
    w = QtWidgets.QMainWindow()
    qtbot.addWidget(w)
    view = QtWidgets.QGraphicsView()
    w.setCentralWidget(view)
    bubble = MessageBubble(view)
    now = [0.0]
    bubble.messages.clock = lambda: now[0]
    w.statusBar().addPermanentWidget(bubble, 1)
    bubble.sit_in(w.statusBar(), lambda text: False)
    bubble.show()
    w.resize(900, 400)
    w.show()
    qtbot.waitExposed(w)
    bubble.say(PROBLEM, "Perspective: no such file", "perspective")
    assert bubble.said() == f"{SIGN} Perspective: no such file"
    w.statusBar().showMessage("Saved", 10)
    assert bubble.said() == "Saved"
    qtbot.waitUntil(lambda: bubble.said().startswith(SIGN), timeout=2000)
    bubble.say(REPORT, "Kept")
    assert bubble.said() == "Kept"
    now[0] = 60
    assert bubble.said().startswith(SIGN)
    qtbot.mouseClick(bubble, Qt.MouseButton.LeftButton)
    assert bubble.said() == ""
    bubble.say(PROBLEM, "Lens: broken", "lens")
    bubble.solved("lens")
    assert bubble.said() == ""
    bubble.say(PROBLEM, "Lens: broken", "lens")
    bubble.setFixedWidth(40)  # no room for its words: a click opens them, the next dismisses it
    qtbot.mouseClick(bubble, Qt.MouseButton.LeftButton)
    assert bubble.said().endswith("Lens: broken")
    qtbot.mouseClick(bubble, Qt.MouseButton.LeftButton)
    assert bubble.said() == ""
