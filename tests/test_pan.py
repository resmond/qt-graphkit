"""RightDragPan: right-drag on empty space pans; a right click still opens the menu (D17)."""

import pytest
from graphkit_core.model import Edge, Graph, Node

from qt_graphkit._qt import QtCore, QtGui, QtWidgets
from qt_graphkit.view import RightDragPan, ViewSync

Qt = QtCore.Qt
QEvent = QtCore.QEvent
RIGHT, NONE = Qt.MouseButton.RightButton, Qt.MouseButton.NoButton


@pytest.fixture
def sync(qapp):
    g = Graph()
    g.add_node(Node("pad", "Class", "PartDesign::Pad"))
    g.add_node(Node("extrude", "Class", "PartDesign::FeatureExtrude"))
    g.add_edge(Edge("inh", "INHERITS", "pad", "extrude"))
    s = ViewSync(g)
    viewer = s.node_graph.viewer()
    viewer.resize(800, 600)
    viewer.show()
    qapp.processEvents()
    yield s
    viewer.close()


def mouse(kind, pos, button, buttons):
    p = QtCore.QPointF(pos)
    return QtGui.QMouseEvent(kind, p, p, button, buttons, Qt.KeyboardModifier.NoModifier)


def send(viewer, event) -> None:
    QtWidgets.QApplication.sendEvent(viewer.viewport(), event)


def empty_point(sync) -> QtCore.QPoint:
    viewer = sync.node_graph.viewer()
    for x in range(10, viewer.viewport().width(), 40):
        for y in range(10, viewer.viewport().height(), 40):
            if sync.pan.is_empty_at(QtCore.QPoint(x, y)):
                return QtCore.QPoint(x, y)
    raise AssertionError("no empty space in the view")


def node_point(sync, node_id) -> QtCore.QPoint:
    viewer = sync.node_graph.viewer()
    item = sync.scene_node(node_id).view
    return viewer.mapFromScene(item.sceneBoundingRect().center())


def test_sync_installs_right_drag_pan(sync):
    assert isinstance(sync.pan, RightDragPan)


def test_right_drag_on_empty_space_pans(sync):
    viewer = sync.node_graph.viewer()
    start = empty_point(sync)
    centre = viewer.viewport().rect().center()
    before = viewer.mapToScene(centre)
    step = QtCore.QPoint(60, 40)

    send(viewer, mouse(QEvent.Type.MouseButtonPress, start, RIGHT, RIGHT))
    send(viewer, mouse(QEvent.Type.MouseMove, start + step, NONE, RIGHT))
    assert sync.pan.panning
    send(viewer, mouse(QEvent.Type.MouseMove, start + step * 2, NONE, RIGHT))
    send(viewer, mouse(QEvent.Type.MouseButtonRelease, start + step * 2, RIGHT, NONE))

    after = viewer.mapToScene(centre)
    moved = before - after  # dragging right/down shows what was left/up
    assert not sync.pan.panning
    assert moved.x() > 0 and moved.y() > 0


def test_right_press_on_a_node_is_left_to_nodegraphqt(sync):
    viewer = sync.node_graph.viewer()
    pos = node_point(sync, "pad")
    assert not sync.pan.is_empty_at(pos)
    event = mouse(QEvent.Type.MouseButtonPress, pos, RIGHT, RIGHT)
    assert sync.pan.eventFilter(viewer.viewport(), event) is False


def test_left_press_is_ignored(sync):
    viewer = sync.node_graph.viewer()
    left = Qt.MouseButton.LeftButton
    event = mouse(QEvent.Type.MouseButtonPress, empty_point(sync), left, left)
    assert sync.pan.eventFilter(viewer.viewport(), event) is False


def menu_event(pos):
    return QtGui.QContextMenuEvent(QtGui.QContextMenuEvent.Reason.Mouse, pos, pos)


def test_right_click_without_drag_still_opens_the_menu(sync, monkeypatch):
    """Menu-on-press platforms: the menu is held during the press and shown on release."""
    viewer = sync.node_graph.viewer()
    shown = []
    monkeypatch.setattr(sync.pan, "_show_menu", lambda pos, gpos: shown.append(pos))
    pos = empty_point(sync)
    send(viewer, mouse(QEvent.Type.MouseButtonPress, pos, RIGHT, RIGHT))
    assert sync.pan.eventFilter(viewer.viewport(), menu_event(pos)) is True  # held
    assert shown == []
    send(viewer, mouse(QEvent.Type.MouseButtonRelease, pos, RIGHT, NONE))
    assert shown == [pos]


def test_no_menu_after_a_drag(sync, monkeypatch):
    viewer = sync.node_graph.viewer()
    shown = []
    monkeypatch.setattr(sync.pan, "_show_menu", lambda pos, gpos: shown.append(pos))
    start = empty_point(sync)
    end = start + QtCore.QPoint(80, 80)
    send(viewer, mouse(QEvent.Type.MouseButtonPress, start, RIGHT, RIGHT))
    sync.pan.eventFilter(viewer.viewport(), menu_event(start))  # menu-on-press: held
    send(viewer, mouse(QEvent.Type.MouseMove, end, NONE, RIGHT))
    send(viewer, mouse(QEvent.Type.MouseButtonRelease, end, RIGHT, NONE))
    assert shown == []
    # menu-on-release platforms send it now: dropped too
    assert sync.pan.eventFilter(viewer.viewport(), menu_event(end)) is True
    # ... but only that one
    assert sync.pan.eventFilter(viewer.viewport(), menu_event(end)) is False


def test_replayed_menu_reaches_the_viewer(sync):
    """The replay is not swallowed by the filter itself (NodeGraphQt's graph menu, Undo/Redo,
    still opens on a right click)."""
    viewer = sync.node_graph.viewer()
    seen = []

    class Recorder(QtCore.QObject):
        def eventFilter(self, obj, event):  # noqa: N802
            if event.type() == QEvent.Type.ContextMenu:
                seen.append(event.pos())
                return True  # keep NodeGraphQt's (modal) menu from opening in the test
            return False

    rec = Recorder()
    viewer.viewport().installEventFilter(rec)  # runs before RightDragPan (installed later)
    pos = empty_point(sync)
    sync.pan._show_menu(pos, pos)
    viewer.viewport().removeEventFilter(rec)
    assert seen == [pos]
