"""The graph off stage and back, and the line of stages (D47)."""

import pytest
from graphkit_core.model import Graph, Node, NodeType, TypeRegistry
from graphkit_core.sources import InMemorySource
from graphkit_core.stage import REVIEW, Path, Stage

from qt_graphkit._qt import QtCore, QtWidgets
from qt_graphkit.widgets import Crumbs, GraphWidget
from qt_graphkit.widgets.overlays import window_room


@pytest.fixture
def shown(qtbot):
    graph = Graph()
    for n in "abcd":
        graph.add_node(Node(n, "Function", f"f{n}", {"file": "a.cpp"}))
    source = InMemorySource(graph, TypeRegistry([NodeType("Function")]))
    window = QtWidgets.QMainWindow()
    qtbot.addWidget(window)
    window.resize(1000, 700)
    w = GraphWidget(source, properties_mode="floating")
    w.set_choices([("a", "Overview", "")])
    w.add_panel_button("x", w.style().standardIcon(QtWidgets.QStyle.StandardPixmap.SP_ArrowUp), "")
    window.setCentralWidget(w)
    window.show()
    qtbot.waitExposed(window)
    w.load(list("abcd"), depth=0)
    w.select([next(iter(w.graph.nodes))])
    QtWidgets.QApplication.processEvents()
    yield window, w


def looks(w):
    view = w.sync.node_graph.viewer()
    middle = view.mapToScene(view.viewport().rect()).boundingRect().center()
    places = {n: (s.view.x(), s.view.y()) for n, s in w.sync._scene.items()}
    return view.transform().m11(), (middle.x(), middle.y()), places, w.selected_ids()


def test_the_graph_leaves_whole_and_comes_back_as_it_was(qtbot, shown):
    window, w = shown
    view = w.sync.node_graph.viewer()
    was = None
    while was != (was := looks(w)):  # the first fit came: on a busy machine it may be late
        qtbot.wait(150)
    view.scale(1.7, 1.7)
    view.set_scene_rect([40, 30, 500, 350])
    before = looks(w)
    seen = [p for p in w.own if p.isVisible()]
    assert w.choices in seen and w.panel_buttons in seen and w.properties_card in seen
    w.set_aside(True)
    assert w.ground.isVisible() and not any(p.isVisible() for p in w.own)
    w.status.setText("something came")  # what shows itself stays away too
    w._fit_card()
    assert not any(p.isVisible() for p in w.own)
    picture = w.grab().toImage()  # one plain colour
    colours = {picture.pixel(x, y) for x in range(5, 990, 35) for y in range(5, 650, 35)}
    assert len(colours) == 1
    bar = window.addToolBar("line")  # the line of stages takes some of the height meanwhile
    bar.addWidget(QtWidgets.QLabel("Start"))
    QtWidgets.QApplication.processEvents()
    w.set_aside(False)
    QtWidgets.QApplication.processEvents()
    assert all(p.isVisible() for p in seen) and not w.ground.isVisible()
    after = looks(w)
    assert after[0] == pytest.approx(before[0], rel=1e-3)
    assert after[1] == pytest.approx(before[1], abs=2 / before[0])
    assert after[2:] == before[2:]


def test_what_needs_the_graph_says_so_only_off_stage(qtbot, shown):
    _, w = shown
    heard = []
    w.needed.connect(lambda: heard.append(w.aside))
    w.fit_all()
    assert heard == []
    w.set_aside(True)
    w.fit_all()
    w.select([])
    assert heard == [True, True]
    assert w.off_stage(w.status) and w.off_stage(w.sync.node_graph.viewer().viewport())


def test_the_line_shortens_its_middle_and_puts_the_rest_in_a_menu(qtbot):
    path = Path("PartDesign::FeatureExtrude")
    line = Crumbs()
    qtbot.addWidget(line)
    line.resize(900, 30)
    line.show()
    line.show_path(path)
    path.open(Stage(REVIEW, "m", "Material: mark overriding methods override"))
    line.show_path(path)
    assert line.buttons[0].text() == "Start: PartDesign::FeatureExtrude"
    assert line.buttons[1].property("where") == "here" and line.rest.isHidden()
    line.resize(330, 30)
    assert "…" in line.buttons[1].text()
    assert "Material: mark overriding methods override" in line.buttons[1].toolTip()
    for n in range(12):
        path.open(Stage(REVIEW, str(n), f"change {n}"))
    line.show_path(path)
    assert len(line.buttons) == 8 and len(line.rest.menu().actions()) == 6
    with qtbot.waitSignal(line.chosen) as got:
        line.buttons[0].click()
    assert got.args == [0]


def test_nothing_stands_over_the_windows_top_lines(qtbot):
    window = QtWidgets.QMainWindow()
    qtbot.addWidget(window)
    window.menuBar().addMenu("File")
    window.resize(600, 400)
    window.show()
    bar = window.addToolBar("line")
    bar.addWidget(QtWidgets.QLabel("Start"))
    QtWidgets.QApplication.processEvents()
    assert window_room(window).top() == bar.geometry().bottom() + 1 > window.menuBar().height()
    bar.hide()
    assert window_room(window).top() == window.menuBar().geometry().bottom() + 1
    assert window_room(bar) == QtCore.QRect(QtCore.QPoint(0, 0), bar.size())
