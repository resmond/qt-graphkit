"""Marks: Ctrl+Alt+click numbers what is under the mouse, through the window's real events."""

import pytest
from graphkit_core.model import Node
from PySide6.QtTest import QTest

from qt_graphkit._qt import Qt, QtCore, QtWidgets
from qt_graphkit.widgets import GraphWidget, GuideDisplay

HELD = Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier
MORE = HELD | Qt.KeyboardModifier.ShiftModifier


class Window(QtWidgets.QMainWindow):
    def __init__(self):
        super().__init__()
        self.pressed = []
        self.menuBar().addMenu("&View")
        self.graph = GraphWidget()
        self.setCentralWidget(self.graph)
        self.resize(1100, 800)
        body = QtWidgets.QWidget()
        box = QtWidgets.QVBoxLayout(body)
        self.button = QtWidgets.QPushButton("Accept")
        self.button.clicked.connect(lambda: self.pressed.append(1))
        self.rows = QtWidgets.QListWidget()
        self.rows.addItems(["first", "second", "third"])
        self.page = QtWidgets.QTextBrowser()
        self.page.setPlainText("What the model said")
        for w in (self.button, self.rows, self.page):
            box.addWidget(w)
        self.card = self.graph.add_card("Lenses", anchor="top-left", size=(0.4, 0.9))
        self.card.set_content(body)


@pytest.fixture
def window(qtbot):
    w = Window()
    qtbot.addWidget(w)
    w.show()
    qtbot.waitExposed(w)
    w.card.show()
    w.card.place()
    w.display = GuideDisplay(w)
    w.display.add("accept", "Accept: saves your verdict", w.button)
    w.display.add_nodes(w.graph)
    QtWidgets.QApplication.processEvents()
    yield w
    w.display.guide.marks.clear()


def click(window, widget, at=None, held=HELD):
    at = at or widget.rect().center()
    QTest.mouseClick(
        window.windowHandle(), Qt.MouseButton.LeftButton, held, widget.mapTo(window, at)
    )


def marks(window):
    return window.display.guide.marked()["marks"]


def row_at(window, i):
    return window.rows.visualItemRect(window.rows.item(i)).center()


def test_a_marking_click_numbers_the_thing_and_does_not_press_it(window):
    click(window, window.button)
    click(window, window.page.viewport())
    first, second = marks(window)
    assert not window.pressed
    assert first["mark"] == 1 and first["target"] == "accept" and first["inside"] == "Lenses"
    assert second["title"] == "Text box in Lenses" and second["text"] == "What the model said"
    assert second["font_px"] > 5 and second["class"] == "QTextBrowser"
    click(window, window.button)  # again: taken away, and #2 stays #2
    assert [m["mark"] for m in marks(window)] == [2]
    click(window, window.button, held=Qt.KeyboardModifier.NoModifier)
    assert window.pressed == [1]  # a plain click is untouched


def test_a_row_and_with_shift_its_list_and_the_panel(window):
    click(window, window.rows.viewport(), row_at(window, 1))
    assert window.rows.currentRow() == -1  # not picked
    click(window, window.rows.viewport(), row_at(window, 1), MORE)
    click(window, window.card.title_bar, held=MORE)
    row, rows, panel = marks(window)
    assert (row["kind"], row["title"]) == ("row", "second")
    assert rows["kind"] == "list" and rows["size"][1] > row["size"][1]
    assert panel["title"] == "Panel Lenses"
    window.rows.clear()  # filled again: the row is gone, the mark says so
    assert marks(window)[0]["visible"] is False


def test_nodes_menus_and_empty_places(window):
    window.graph.graph.add_node(Node("n1", "Part", "Box"))
    window.graph.fit_all()
    port = window.graph.sync.node_graph.viewer().viewport()
    click(window, port, window.graph.node_rect("n1").center())
    click(window, port, QtCore.QPoint(port.width() - 60, port.height() - 120))
    bar = window.menuBar()
    click(window, bar, bar.actionGeometry(bar.actions()[0]).center())
    node, place, menu = marks(window)
    assert node["target"] == "node:n1" and node["title"] == "Box"
    assert place["kind"] == "place" and menu["title"] == "Menu View"


def test_the_name_fades_to_a_number_and_escape_clears(window, qtbot):
    click(window, window.button)
    drawn = window.display.mark_layer._drawn[1]
    assert drawn.bubble.isVisible() and "Accept" in drawn.bubble.text()
    drawn._named()
    assert drawn.badge.isVisible() and not drawn.bubble.isVisible() and drawn.isVisible()
    QTest.keyClick(window.windowHandle(), Qt.Key.Key_Escape)
    assert not marks(window) and not window.display.mark_layer._drawn
    click(window, window.page.viewport())
    assert marks(window)[0]["mark"] == 1


def test_the_agent_can_point_at_a_mark_and_marking_does_not_pause_it(window):
    d = window.display
    d.glide_ms = 0
    d.guide.start("x")
    d.speaking_box.buttons["Start"].click()
    click(window, window.page.viewport())
    assert d.guide.state == "driving"
    done = []
    d.guide.point("mark:1", "This one?").then(lambda value, error: done.append(value))
    assert done == [{"at": "mark:1"}]
    assert d.light.geometry().intersects(d._rect("mark:1"))
    with pytest.raises(Exception, match="only the person"):
        d.guide.press("mark:1")


def test_a_marked_thing_that_is_deleted_does_no_harm(window, qtbot):
    click(window, window.page.viewport())
    window.page.deleteLater()
    qtbot.wait(250)
    assert marks(window)[0].get("gone") or marks(window)[0]["visible"] is False


def test_a_card_keeps_its_share_of_the_view_and_the_persons_size(window, qtbot):
    port = window.graph.sync.node_graph.viewer().viewport()
    window.resize(1500, 900)
    qtbot.waitUntil(lambda: abs(window.card.width() - port.width() * 0.4) < 2)
    window.card.resize(500, 400)
    with qtbot.waitSignal(window.card.share_changed) as sig:
        qtbot.mouseRelease(window.card.grip, Qt.MouseButton.LeftButton)
    assert abs(sig.args[0] - 500 / port.width()) < 0.01 and abs(window.card.width() - 500) < 2
