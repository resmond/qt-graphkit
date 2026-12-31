"""Lists that fold to a title line once something is picked: the mouse, the keys, the guide."""

import pytest
from graphkit_core.fold import Title
from graphkit_core.guide import DRIVING

from qt_graphkit._qt import Qt, QtCore, QtWidgets
from qt_graphkit.widgets import Accordion, GuideDisplay

LEFT = Qt.MouseButton.LeftButton


class Panel(QtWidgets.QWidget):
    def __init__(self):
        super().__init__()
        self.folds = Accordion(("outer", "inner"), self)
        self.lists = {}
        column = QtWidgets.QVBoxLayout(self)
        for name in ("outer", "inner"):
            rows = self.lists[name] = QtWidgets.QListWidget()
            rows.addItems([f"{name} {i}" for i in range(50)])
            body = QtWidgets.QWidget()
            inside = QtWidgets.QVBoxLayout(body)
            inside.addWidget(rows)
            if name == "outer":
                self.extra = QtWidgets.QLineEdit()
                inside.addWidget(self.extra)
            column.addWidget(self.folds.add(name, rows, body))
            rows.itemSelectionChanged.connect(lambda n=name: self.picked(n))
        self.page = QtWidgets.QTextEdit()
        column.addWidget(self.page, 1)
        for name in self.lists:
            self.tell(name)

    def tell(self, name):
        items = self.lists[name].selectedItems()
        self.folds.put(name, bool(items), Title(name, items[0].text() if items else "", ("50",)))

    def picked(self, name):
        self.tell(name)
        self.folds.picked(name)

    @property
    def open(self):
        shown = [n for n, rows in self.lists.items() if rows.isVisible()]
        assert len(shown) <= 1
        return shown[0] if shown else None


@pytest.fixture
def panel(qtbot):
    w = QtWidgets.QMainWindow()
    qtbot.addWidget(w)
    p = Panel()
    w.setCentralWidget(p)
    w.resize(500, 700)
    w.show()
    qtbot.waitExposed(w)
    w.activateWindow()
    yield p


def click(qtbot, rows, i, held=Qt.KeyboardModifier.NoModifier):
    at = rows.visualItemRect(rows.item(i)).center()
    qtbot.mouseClick(rows.viewport(), LEFT, held, at)


def test_a_click_folds_the_list_and_opens_the_next(qtbot, panel):
    outer, inner = panel.lists.values()
    assert panel.open == "outer"
    at = outer.visualItemRect(outer.item(3)).center()
    qtbot.mousePress(outer.viewport(), LEFT, pos=at)
    qtbot.wait(60)
    assert outer.selectedItems() and panel.open == "outer"  # nothing moves under a pressed mouse
    qtbot.mouseRelease(outer.viewport(), LEFT, pos=at)
    qtbot.waitUntil(lambda: panel.open == "inner")
    qtbot.mouseDClick(inner.viewport(), LEFT, pos=at)  # the second half of the same click
    assert not inner.selectedItems()
    click(qtbot, inner, 2)
    qtbot.waitUntil(lambda: panel.open is None)
    assert panel.folds.showing("inner").level == "strip"  # in the one set of words
    assert panel.folds.line("inner").text() == "inner  inner 2  50"
    qtbot.waitUntil(lambda: panel.page.height() > 500)  # once it is laid out


def test_a_title_opens_its_list_and_escape_folds_it(qtbot, panel):
    for rows in panel.lists.values():
        rows.setCurrentRow(1)  # by the program: at once
    assert panel.open is None
    line = panel.folds.line("outer")
    qtbot.mouseClick(line, LEFT)
    assert panel.open == "outer"
    qtbot.keyClick(panel.lists["outer"], Qt.Key.Key_Escape)
    assert panel.open is None
    qtbot.keyClick(line, Qt.Key.Key_Return)
    assert panel.open == "outer"
    qtbot.keyClick(line, Qt.Key.Key_Return)
    assert panel.open is None


def test_arrow_keys_go_through_the_list_and_enter_is_done(qtbot, panel):
    outer = panel.lists["outer"]
    outer.setFocus()
    for _ in range(3):
        qtbot.keyClick(outer, Qt.Key.Key_Down)
    assert outer.selectedItems() and panel.open == "outer"
    qtbot.keyClick(outer, Qt.Key.Key_Return)
    assert panel.open == "inner"


def test_it_is_done_when_the_focus_leaves_the_level(qtbot, panel):
    outer = panel.lists["outer"]
    outer.setFocus()
    qtbot.waitUntil(outer.hasFocus)
    qtbot.keyClick(outer, Qt.Key.Key_Down)
    qtbot.keyClick(outer, Qt.Key.Key_Down)
    panel.extra.setFocus()  # beside the list, in the same level
    qtbot.wait(80)
    assert panel.open == "outer"
    panel.page.setFocus()
    qtbot.waitUntil(lambda: panel.open == "inner")


def test_ctrl_click_waits_for_more(qtbot, panel):
    outer = panel.lists["outer"]
    outer.setSelectionMode(QtWidgets.QAbstractItemView.SelectionMode.ExtendedSelection)
    for i in (1, 2, 4):
        click(qtbot, outer, i, Qt.KeyboardModifier.ControlModifier)
    qtbot.wait(60)
    assert len(outer.selectedItems()) == 3 and panel.open == "outer"
    qtbot.mouseClick(panel.folds.line("outer"), LEFT)
    assert panel.open == "inner"


def test_the_name_gives_way_and_the_facts_stay(panel):
    line = panel.folds.line("outer")
    line.show_title(Title("Member", "App::" * 30 + "last", ("unreviewed", "12 of 46")), False)
    parts = line.parts(400)
    texts = [p[0] for p in parts]
    assert texts[-2:] == ["unreviewed", "12 of 46"] and parts[-1][1] + parts[-1][2] <= 400
    assert texts[2].endswith("last") and texts[2] != line.title.name
    assert line.title.name in line.toolTip()


def test_the_guide_opens_the_list_its_target_is_in(qtbot, panel):
    for rows in panel.lists.values():
        rows.setCurrentRow(1)
    window = panel.window()
    d = GuideDisplay(window)
    d.glide_ms = 0
    d.add_folds(panel.folds)
    d.add_list("outer", "The outer list", panel.lists["outer"], safe=True)
    d.add("extra", "More", panel.extra)
    t = d.target("outer:outer 40")
    assert t.visible and "folded" in t.note
    d.guide.start("A test")
    qtbot.wait(d.speaking_box.deaf_ms + 50)
    qtbot.mouseClick(d.speaking_box.buttons["Start"], LEFT)
    assert d.guide.state == DRIVING
    d.guide.point("outer:outer 40", "This one.")
    assert panel.open == "outer" and d.light.isVisible()
    rows = panel.lists["outer"]
    middle = rows.visualItemRect(rows.item(40)).center()
    assert d.light.geometry().contains(rows.viewport().mapTo(window, middle))
    d.guide.press("outer:outer 40")
    assert rows.currentRow() == 40 and panel.open is None
    d.guide.point("extra", "And this.")
    assert panel.open == "outer"
    assert isinstance(d._rect("extra"), QtCore.QRect)
    d.clear()
