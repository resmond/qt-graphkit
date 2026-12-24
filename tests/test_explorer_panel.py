"""The Explorer panel, its rows, the look card and the Diff panel, over the core's own state and
throwaway repositories."""

import os
import subprocess
import time

import pytest
from graphkit_core.explorer import state as st
from graphkit_core.explorer import view as v
from graphkit_core.explorer.diff import read_diff, ref_of
from graphkit_core.explorer.git import Git
from graphkit_core.explorer.look import look_inside
from graphkit_core.explorer.read import read_push, read_root
from graphkit_core.explorer.roots import Roots

from qt_graphkit._qt import Qt, QtCore, QtGui, QtWidgets
from qt_graphkit.widgets import DiffPanel, ExplorerPanel, LookInside
from qt_graphkit.widgets.explorer_row import Look

K = Qt.Key


@pytest.fixture(autouse=True)
def plain_git(tmp_path, monkeypatch):
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_SYSTEM", os.devnull)
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))


@pytest.fixture
def make(tmp_path):
    def made(name, **files):
        root = tmp_path / name
        root.mkdir()
        run(root, "init", "-q", "-b", "main")
        run(root, "config", "user.name", "Ada")
        run(root, "config", "user.email", "ada@example.org")
        write(root, files)
        run(root, "add", "-A")
        run(root, "commit", "-qm", "first", "--allow-empty")
        return root

    return made


def run(root, *args):
    done = subprocess.run(["git", "-C", str(root), *args], capture_output=True, check=True)
    return done.stdout.decode().strip()


def write(root, files):
    for name, text in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)


class Driven:
    """The panel with the core's state behind it, everything done at once."""

    def __init__(self, qtbot, *paths):
        roots = Roots()
        for p in paths:
            roots = roots.add(str(p))
        self.ex, self.now, self.effects = st.Explorer(roots), 1000.0, []
        self.window = QtWidgets.QWidget()
        self.window.resize(420, 700)
        line = QtWidgets.QVBoxLayout(self.window)
        self.panel = ExplorerPanel()
        line.addWidget(self.panel)
        self.panel.acted.connect(self.act)
        qtbot.addWidget(self.window)
        self.window.show()
        self.window.activateWindow()
        self.refresh()

    def refresh(self):
        self.ex.ask_again()
        self.settle()

    def settle(self):
        for _ in range(5):
            for want, last in self.ex.due(self.now, False):
                self.now += 0.01
                self.ex.arrived(want.root, read_root(Git(want.root), want, last), self.now)
        self.panel.show_view(v.build(self.ex, 2e9))  # "now" stands still
        QtWidgets.QApplication.processEvents()

    def act(self, what, args):
        for e in self.ex.do(what, *args):
            self.effects.append(e)
            if isinstance(e, st.Write):
                self.ex.writing(e.root, e.what)
                self.now += 0.01
                self.ex.wrote(e.root, e.what, e.run(Git(e.root)), self.now)
            elif isinstance(e, st.AskPush):
                self.ex.asked(e.root, read_push(Git(e.root)))
        self.settle()

    def row(self, *parts):
        return self.panel.row("|".join((self.ex.open, *parts)))

    @property
    def focused(self):
        w = QtWidgets.QApplication.focusWidget()
        return w.row.key.split("|", 1)[1] if hasattr(w, "row") else None


@pytest.fixture
def two(qtbot, make):
    a = make("a", **{"src/pkg/one.py": "1\n", "src/pkg/two.py": "2\n", "z.md": "z\n"})
    b = make("b", **{"b.txt": "b\n"})
    write(a, {"src/pkg/one.py": "11\n", "z.md": "zz\n", "new & <b>.txt": "n\n"})
    d = Driven(qtbot, a, b)
    d.a, d.b = a, b
    return d


def click(qtbot, w):
    qtbot.mouseClick(w, Qt.MouseButton.LeftButton, pos=QtCore.QPoint(60, w.height() // 2))


def test_a_click_opens_one_card_and_closes_the_other(two, qtbot):
    cards = two.panel.cards
    opened = []
    two.panel.opened.connect(opened.append)
    assert cards[str(two.a)].card.open and len(cards[str(two.b)].rows) == 1
    click(qtbot, cards[str(two.b)].head)
    assert cards[str(two.b)].card.open and len(cards[str(two.a)].rows) == 1
    assert opened == [str(two.b)] and two.ex.active == str(two.b)


def test_nothing_new_touches_nothing(two, monkeypatch):
    rows = {id(w) for w in two.panel.line_rows()}
    touched = []
    for w in two.panel.line_rows():
        monkeypatch.setattr(w, "show_row", lambda *a: touched.append(a))
    two.refresh()
    assert {id(w) for w in two.panel.line_rows()} == rows and not touched


def test_focus_scroll_and_typed_text_stay(two, qtbot):
    two.act("part", (str(two.a), "files"))
    two.window.resize(420, 200)
    QtWidgets.QApplication.processEvents()
    bar = two.panel.verticalScrollBar()
    box = two.row("message").edit
    box.setFocus()
    qtbot.keyClicks(box, "half a mess")
    cursor = box.textCursor().position()
    bar.setValue(bar.maximum() // 2)
    was = bar.value()
    write(two.a, {"later.txt": "x"})
    two.refresh()
    assert two.row("changes", "", "later.txt") is not None
    assert box is two.row("message").edit and box.toPlainText() == "half a mess"
    assert box.textCursor().position() == cursor and box.hasFocus() and bar.value() == was


def test_the_keys_go_through_the_rows_and_do_what_the_buttons_do(two, qtbot):
    w = two.row("changes", "", "src/pkg/one.py")
    w.setFocus()
    assert [b.text() for b in w.buttons] == ["↗", "+"]
    qtbot.keyClick(w, K.Key_Down)
    assert two.focused == "changes||z.md" and not w.buttons
    qtbot.keyClick(two.panel.focusWidget(), K.Key_Up)
    qtbot.keyClicks(w, "+")
    assert run(two.a, "diff", "--cached", "--name-only") == "src/pkg/one.py"
    assert two.focused == "changes||z.md"  # the next one in that list
    s = two.row("staged", ":", "src/pkg/one.py")
    s.setFocus()
    qtbot.keyClicks(s, "-")
    assert run(two.a, "diff", "--cached", "--name-only") == ""
    w = two.row("changes", "", "z.md")
    w.setFocus()
    qtbot.keyClick(w, K.Key_Return)
    assert isinstance(two.effects[-1], st.ShowDiff) and two.effects[-1].ref.path == "z.md"
    qtbot.keyClick(w, K.Key_Return, Qt.KeyboardModifier.ControlModifier)
    assert two.effects[-1] == st.OpenFile(os.path.join(str(two.a), "z.md"))


def test_left_and_right_fold_and_unfold(two, qtbot):
    title = two.row("part", "files")
    title.setFocus()
    qtbot.keyClick(title, K.Key_Right)
    folder = two.row("folder", "src/pkg")
    folder.setFocus()
    qtbot.keyClick(folder, K.Key_Right)
    assert two.row("folder", "src/pkg") is folder and folder.row.arrow
    qtbot.keyClick(folder, K.Key_Right)
    assert two.focused == "tree||src/pkg/one.py"
    qtbot.keyClick(two.panel.focusWidget(), K.Key_Left)
    assert two.focused == "folder|src/pkg"
    qtbot.keyClick(folder, K.Key_Left)
    assert not folder.row.arrow and two.row("tree", "", "src/pkg/one.py") is None
    qtbot.keyClick(folder, K.Key_Left)
    assert two.focused == "part|files"


def test_find_by_name_takes_the_keys_and_escape_goes_back(two, qtbot):
    head = two.panel.cards[str(two.a)].head
    head.setFocus()
    qtbot.keyClick(head, K.Key_F, Qt.KeyboardModifier.ControlModifier)
    box = two.row("find").edit
    assert box.hasFocus()
    qtbot.keyClicks(box, "TWO")
    assert two.row("find").edit is box and two.row("found", "", "src/pkg/two.py") is not None
    qtbot.keyClick(box, K.Key_Escape)
    assert two.row("find") is None and two.row("folder", "src/pkg") is not None


def test_a_commit_from_the_box(two, qtbot):
    two.row("list", "changes").setFocus()
    qtbot.keyClicks(two.row("list", "changes"), "+")
    box = two.row("message").edit
    qtbot.keyClicks(box, "done")
    qtbot.keyClick(box, K.Key_Return, Qt.KeyboardModifier.ControlModifier)
    assert run(two.a, "log", "-1", "--format=%s") == "done"
    assert run(two.a, "status", "--porcelain") == ""


def test_a_new_branch_in_the_card(two, qtbot):
    two.act("part", (str(two.a), "branches"))
    click(qtbot, two.row("new-branch"))
    entry = two.row("naming")
    assert entry.edit.hasFocus()
    qtbot.keyClick(entry.edit, K.Key_Return)
    assert entry.wrong.text() == "The branch needs a name"
    qtbot.keyClicks(entry.edit, "topic")
    qtbot.keyClick(entry.edit, K.Key_Return)
    assert run(two.a, "branch", "--show-current") == "topic" and two.row("naming") is None


def test_a_double_click_is_one_click_and_one_opening(two, qtbot):
    done = []
    two.panel.acted.connect(lambda what, args: done.append(what))
    w = two.row("changes", "", "z.md")
    pos = QtCore.QPoint(60, 5)
    click(qtbot, w)
    qtbot.mouseDClick(w, Qt.MouseButton.LeftButton, pos=pos)
    assert done.count("open-file") == 1
    head = two.panel.cards[str(two.a)].head
    done.clear()
    qtbot.mouseClick(head, Qt.MouseButton.LeftButton, pos=pos)
    qtbot.mouseDClick(head, Qt.MouseButton.LeftButton, pos=pos)
    assert done in (["card"], ["card", "card"])


def test_the_menu_has_every_button(two):
    w = two.row("changes", "", "new & <b>.txt")
    menu = two.panel.menu_for(w)
    said = [a.text() for a in menu.actions() if a.text()]
    assert said == [
        "Show what changed", "Look inside (Space)", "Open in VS Code", "Stage", "Copy path",
    ]  # fmt: skip
    next(a for a in menu.actions() if a.text() == "Stage").trigger()
    assert run(two.a, "diff", "--cached", "--name-only") == "new & <b>.txt"
    menu = two.panel.menu_for(two.panel.cards[str(two.a)].head)
    colours = next(a for a in menu.actions() if a.text() == "Colour").menu()
    assert len(colours.actions()) == 8 and not colours.actions()[0].icon().isNull()


def test_a_name_is_shown_as_it_is(two):
    w = two.row("changes", "", "new & <b>.txt")
    assert "&lt;b&gt;" in w.toolTip() and "new & <b>.txt" in w.accessibleName()


def test_space_looks_inside_but_not_while_typing(two, qtbot):
    looks = []
    two.panel.look_wanted.connect(lambda row, place: looks.append(row.path))
    w = two.row("changes", "", "z.md")
    w.setFocus()
    qtbot.keyClick(w, K.Key_Space)
    assert looks == ["z.md"]
    box = two.row("message").edit
    box.setFocus()
    qtbot.keyClicks(box, "a b")
    assert box.toPlainText() == "a b" and looks == ["z.md"]


def test_space_is_for_the_row_under_the_mouse(two, qtbot):
    looks = []
    two.panel.look_wanted.connect(lambda row, place: looks.append(row.path))
    w = two.row("changes", "", "z.md")
    two.panel._mouse = QtCore.QPoint(-9, -9)
    two.panel._pointed(w)
    two.window.setFocus()
    qtbot.keyClick(two.window, K.Key_Space)
    assert looks == ["z.md"]
    two.panel._unpointed(w)
    qtbot.keyClick(two.window, K.Key_Space)
    assert looks == ["z.md"]


def test_the_look_card(two, qtbot):
    card = LookInside(two.window)
    row = next(r for r in two.ex.status(str(two.a)).changes if r.path == "z.md")
    w = two.row("changes", "", "z.md")
    w.setFocus()
    place = QtCore.QRect(w.mapToGlobal(QtCore.QPoint(0, 0)), w.size())
    inside = look_inside(Git(str(two.a)), row)
    card.show_inside(inside, "a", "#2f8aa6", Look(), place)
    assert card.isVisible() and "zz" in card.page.toPlainText() and w.hasFocus()
    assert two.window.rect().contains(card.geometry())
    qtbot.keyClick(w, K.Key_Escape)
    assert not card.isVisible()
    card.show_inside(inside, "a", "#2f8aa6", Look(), place)
    qtbot.mouseClick(card.page.viewport(), Qt.MouseButton.LeftButton)
    assert card.isVisible()
    click(qtbot, two.panel.cards[str(two.b)].head)
    assert not card.isVisible()


def test_the_diff_panel(qtbot, make):
    root = make("r", **{"a.py": "".join(f"x{n} = {n}\n" for n in range(300))})
    text = "".join(f"x{n} = {n if n % 60 else -n - 1}\n" for n in range(300))
    write(root, {"a.py": text, "big.txt": "x\n" * 1_100_000})
    git = Git(str(root))
    ex = st.Explorer(Roots().add(str(root)))
    for want, last in ex.due(0, False):
        ex.arrived(want.root, read_root(git, want, last), 1)
    rows = {r.path: r for r in ex.status(str(root)).changes}
    panel = DiffPanel()
    qtbot.addWidget(panel)
    panel.resize(700, 200)
    panel.show()
    shown = read_diff(git, ref_of(rows["a.py"]))
    panel.show_diff(shown, "r", "#2f8aa6")
    head = QtGui.QTextDocumentFragment.fromHtml(panel.head.text()).toPlainText()
    assert "a.py" in head and "not staged · read only" in head
    page = panel.page
    assert "Viewed" not in page.toPlainText() and "x60 = 60" in page.toPlainText()
    page.verticalScrollBar().setValue(120)
    write(root, {"a.py": text + "end = 1\n"})
    panel.show_diff(read_diff(git, shown.ref), "r", "#2f8aa6")
    assert page.verticalScrollBar().value() == 120 and "end = 1" in page.toPlainText()
    panel.show_diff(read_diff(git, ref_of(rows["big.txt"])), "r", "#2f8aa6")
    assert panel.note.text() == "Too large to show here" and panel.open.isVisible()
    wanted = []
    panel.open_wanted.connect(wanted.append)
    panel.open.click()
    assert wanted[0].path == "big.txt"
    write(root, {"a.py": "".join(f"x{n} = {n}\n" for n in range(300))})
    panel.show_diff(read_diff(git, shown.ref), "r", "#2f8aa6")
    assert panel.note.text() == "No difference any more." and not panel.open.isVisible()


def test_a_folder_of_many_files_unfolds_quickly(qtbot, tmp_path, make):
    files = {f"d{n % 100:02}/f{n:05}.txt": "" for n in range(20_000)}
    root = make("many", **files)
    d = Driven(qtbot, root)
    slowest = 0.0
    for act in (("part", (str(root), "files")), ("folder", (str(root), "d07"))):
        d.ex.do(*[act[0], *act[1]])
        for want, last in d.ex.due(d.now, False):
            d.ex.arrived(want.root, read_root(Git(want.root), want, last), d.now + 0.01)
        began = time.perf_counter()
        d.panel.show_view(v.build(d.ex, 2e9))
        QtWidgets.QApplication.processEvents()
        slowest = max(slowest, time.perf_counter() - began)
    drawn = lambda: [w.row.key for c in d.panel.cards.values() for w in c.rows.values()]  # noqa: E731
    wanted = {r.key for c in d.panel.view.cards for r in (c.head, *c.rows)}
    qtbot.waitUntil(lambda: set(drawn()) == wanted)
    in_order = sorted(d.panel.line_rows()[:-1], key=lambda w: w.y() + w.parent().y())
    assert in_order == d.panel.line_rows()[:-1]
    assert d.row("tree", "", "d07/f00007.txt") is not None
    print(f"slowest redraw: {slowest * 1000:.0f} ms")
    assert slowest < 0.5  # the report has the measured time; a busy computer is no failure
