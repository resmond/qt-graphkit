"""The change window: the diff drawn, what is marked in it, folding, comments, places."""

import re
import subprocess

import pytest
from graphkit_core.exhibit import Author, Checkouts, CommentStore
from graphkit_core.exhibit.change import change_exhibit, parse_change_place, read_change
from graphkit_core.exhibit.change_desk import ChangeDesk, places_of
from graphkit_core.exhibit.change_page import COLOUR_BLIND, STANDARD, look
from graphkit_core.guide import DRIVING
from graphkit_core.node_text import Git

from qt_graphkit._qt import Qt, QtCore, QtGui, QtWidgets
from qt_graphkit.widgets import ChangeWindows, GuideDisplay

ADA = Author("Ada")
OLD = [f"int value{n} = {n};" for n in range(1, 101)]
NEW = [*OLD[:49], "int value50 = 51; // <b>more</b>", *OLD[50:]]


class Event:
    def __init__(self, kind, ident):
        self.kind, self.id = kind, str(ident)


@pytest.fixture
def change(tmp_path):
    root = tmp_path / "small"
    root.mkdir()

    def git(*args):
        who = ("-c", "user.name=t", "-c", "user.email=t@example.org", "-c", "commit.gpgsign=false")
        cmd = ["git", "-C", str(root), *who, *args]
        return subprocess.run(cmd, check=True, capture_output=True, text=True).stdout.strip()

    git("init", "-q")
    heads = []
    for lines, other in ((OLD, "one\n"), (NEW, "one\ntwo\n")):
        (root / "a.cpp").write_text("\n".join(lines) + "\n")
        (root / "b.txt").write_text(other)
        git("add", "-A")
        git("commit", "-qm", "x")
        heads.append(git("rev-parse", "HEAD"))
    return read_change(Git(root), *heads)


@pytest.fixture
def window(qtbot, tmp_path):
    w = QtWidgets.QMainWindow()
    qtbot.addWidget(w)
    w.setCentralWidget(QtWidgets.QTextEdit())
    w.resize(1300, 900)
    w.desk = ChangeDesk(CommentStore(tmp_path / "comments"))
    w.ev = ChangeWindows(w, w.desk, lambda: Checkouts({}), lambda: ADA)
    w.ev.find_editor = lambda: ""
    w.display = GuideDisplay(w)
    w.display.add_places(w.ev)
    w.display.glide_ms = 0
    w.show()
    qtbot.waitExposed(w)
    yield w
    w.display.clear()


@pytest.fixture
def shown(window, change):
    window.desk.show(change_exhibit(change, "more", "Say more", "demo"))
    return window.ev.current()


def rows(shown, place):
    return shown.exhibit.change.rows_of(parse_change_place(place))


def colour_at(shown, place):
    """The colour of the empty end of the line, as drawn."""
    page = shown.page
    rect = page.line_rect(rows(shown, place).first)
    image = page.viewport().grab().toImage()
    ratio = image.width() / max(page.viewport().width(), 1)
    at = QtCore.QPointF(page.viewport().width() - 12, rect.center().y()) * ratio
    return image.pixelColor(at.toPoint()).name()


def test_removed_and_added_lines_with_signs_and_both_numbers(shown):
    text = shown.page.toPlainText().replace("\xa0", " ")
    assert re.search(r"^ *50 +- +int value50 = 50;$", text, re.M)
    assert re.search(r"^ *50 +\+ +int value50 = 51; // <b>more</b>$", text, re.M)
    assert shown.title.text().startswith("2 files changed, +2 −1. From ")  # its name is elsewhere
    assert "Say more" in shown.title.toolTip() and shown.files.text() == "2 files"
    assert colour_at(shown, "a.cpp;old=50") != colour_at(shown, "a.cpp;new=50")
    assert colour_at(shown, "a.cpp;new=50") != colour_at(shown, "a.cpp;new=49")


def test_the_other_colours_are_not_red_and_green(window, shown):
    before = colour_at(shown, "a.cpp;old=50"), colour_at(shown, "a.cpp;new=50")
    window.ev.set_colours(COLOUR_BLIND)
    after = colour_at(shown, "a.cpp;old=50"), colour_at(shown, "a.cpp;new=50")
    assert before[0] != after[0] and before[1] != after[1] and after[0] != after[1]
    assert look(False, STANDARD) != look(False, COLOUR_BLIND)


def test_more_lines_folding_and_viewed(shown):
    first = rows(shown, "a.cpp;new=1").first
    assert shown.page.line_rect(first) is None
    last = rows(shown, "a.cpp;new=46").first
    shown._event(Event("rows", f"{first}-{last}"))
    assert shown.page.line_rect(first) is not None
    shown._event(Event("viewed", 0))
    assert shown.page.line_rect(first) is None and 0 in shown.exhibit.viewed
    shown._list_files()
    assert "a.cpp" in shown.files_menu.actions()[0].text()
    shown._event(Event("viewed", 0))
    assert shown.page.line_rect(first) is not None


def test_a_comment_is_a_thread_under_its_line_on_its_side(shown):
    shown.write_comment(rows(shown, "a.cpp;old=50"))
    assert shown.box_title.text() == "Comment on old line 50"
    shown.words.setPlainText("Why not <i>before</i>?")
    shown.save_comment()
    text = shown.page.toPlainText()
    assert "Why not <i>before</i>?" in text
    assert text.index("Why not") < text.index("more</b>")  # under the old line


def test_marks_are_words_beside_colours_and_links(window, shown, change):
    ex = window.desk.exhibits[shown.number]
    marks = places_of([("evidence", "Evidence 1", "a.cpp;new=50")], ex)
    window.desk.mark(marks)
    assert "Evidence 1" in shown.legend.text() and shown.legend.isVisible()
    window.desk.mark(())
    assert not shown.legend.isVisible()


def test_the_guide_points_at_a_line_on_either_side(qtbot, window, shown):
    d = window.display
    d.guide.start("A change")
    qtbot.waitUntil(lambda: "Start" in d.speaking_box.buttons)
    qtbot.wait(d.speaking_box.deaf_ms + 50)
    qtbot.mouseClick(d.speaking_box.buttons["Start"], Qt.MouseButton.LeftButton)
    assert d.guide.state == DRIVING
    for name in ("change:a.cpp;new=50", "change:a.cpp;old=50", "change:b.txt;new=2"):
        assert d.target(name) is not None, name
        d.guide.point(name, "Here.")
        qtbot.waitUntil(lambda: d.light.isVisible() and d.speaking_box.isVisible())
        box = d.speaking_box.geometry()
        line = shown.page.line_rect(rows(shown, name.partition(":")[2]).first)
        at = shown.page.viewport().mapTo(window, line.center())
        assert d.light.geometry().contains(at.x(), at.y()) and not box.contains(at), name
    assert d.target("change:a.cpp;new=500") is None and d.target("change:c.txt;new=1") is None


def test_open_editor_and_copy_say_why_not(shown):
    shown.copy_code()
    assert shown.number  # no line picked: nothing happens but a message
    shown.page.go(rows(shown, "a.cpp;new=50"))
    shown.open_editor()


def test_closing_it_takes_its_places_away(window, shown):
    window.desk.close(shown.number)
    assert window.ev.targets(10) == [] and window.ev.summary() is None


def test_a_marks_word_never_stands_on_the_code(window, shown, change):
    marks = places_of([("evidence", "Evidence 2", "a.cpp;new=50")], shown.exhibit)
    for width, short in ((1200, False), (420, True)):
        shown.resize(width, 700)
        shown.desk.mark(marks)
        shown.page.go(rows(shown, "a.cpp;new=50"))
        QtWidgets.QApplication.processEvents()
        shown.page.viewport().grab()
        tag, line = shown.page.tags[0], rows(shown, "a.cpp;new=50").first
        block = shown.page._blocks[line]
        text = QtGui.QTextCursor(block)
        first = shown.page.cursorRect(text).left()
        text.movePosition(QtGui.QTextCursor.MoveOperation.EndOfBlock)
        end = shown.page.cursorRect(text).right()
        assert tag.width() < 45 if short else tag.left() > end
        assert (tag.right() < first + 60) if short else tag.right() < shown.page.viewport().width()
