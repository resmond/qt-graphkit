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
    # NodeGraphQt's moves: Python may collect them before the stack that deletes them too
    s.node_graph.undo_stack().clear()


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


LEFT = Qt.MouseButton.LeftButton
CTRL, SHIFT = Qt.KeyboardModifier.ControlModifier, Qt.KeyboardModifier.ShiftModifier


def mouse_mod(kind, pos, button, buttons, mods):
    p = QtCore.QPointF(pos)
    return QtGui.QMouseEvent(kind, p, p, button, buttons, mods)


def drag(sync, start, end, mods=Qt.KeyboardModifier.NoModifier):
    viewer = sync.node_graph.viewer()
    send(viewer, mouse_mod(QEvent.Type.MouseButtonPress, start, LEFT, LEFT, mods))
    send(viewer, mouse_mod(QEvent.Type.MouseMove, end, NONE, LEFT, mods))
    send(viewer, mouse_mod(QEvent.Type.MouseButtonRelease, end, LEFT, NONE, mods))


def test_left_drag_on_empty_space_pans(sync):
    viewer = sync.node_graph.viewer()
    centre = viewer.viewport().rect().center()
    before = viewer.mapToScene(centre)
    start = empty_point(sync)
    drag(sync, start, start + QtCore.QPoint(60, 40))
    assert viewer.mapToScene(centre) != before
    assert not sync.pan.panning


def test_ctrl_left_drag_over_a_node_pans_and_moves_no_node(sync):
    viewer = sync.node_graph.viewer()
    centre = viewer.viewport().rect().center()
    before = viewer.mapToScene(centre)
    item = sync.scene_node("pad").view
    at = item.pos()
    start = node_point(sync, "pad")
    drag(sync, start, start + QtCore.QPoint(60, 40), CTRL)
    assert viewer.mapToScene(centre) != before and item.pos() == at


def test_left_press_on_a_node_or_with_shift_is_left_to_nodegraphqt(sync):
    viewer = sync.node_graph.viewer()
    on_node = mouse(QEvent.Type.MouseButtonPress, node_point(sync, "pad"), LEFT, LEFT)
    assert sync.pan.eventFilter(viewer.viewport(), on_node) is False
    rubber = mouse_mod(QEvent.Type.MouseButtonPress, empty_point(sync), LEFT, LEFT, SHIFT)
    assert sync.pan.eventFilter(viewer.viewport(), rubber) is False


def test_a_left_click_on_empty_space_still_clears_the_selection(sync):
    sync.select(["pad"])
    assert sync.selected_ids() == ["pad"]
    viewer = sync.node_graph.viewer()
    pos = empty_point(sync)
    send(viewer, mouse(QEvent.Type.MouseButtonPress, pos, LEFT, LEFT))
    send(viewer, mouse(QEvent.Type.MouseButtonRelease, pos, LEFT, NONE))
    assert sync.selected_ids() == []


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


# ---- picking a connection (D37) ------------------------------------------------------------
def left(kind, pos):
    buttons = Qt.MouseButton.LeftButton if kind != QEvent.Type.MouseButtonRelease else NONE
    return mouse(kind, pos, Qt.MouseButton.LeftButton, buttons)


def test_a_click_on_a_connection_selects_its_edge_and_never_pulls_it_off(sync):
    viewer = sync.node_graph.viewer()
    sync.fit_all()
    seen = []
    sync.on_edge_selection(seen.append)
    ports = next(iter(sync._pair_edges))
    pipe = sync._pipe(*ports)
    at = viewer.mapFromScene(pipe.path().pointAtPercent(0.5))
    send(viewer, left(QEvent.Type.MouseButtonPress, at))
    send(viewer, left(QEvent.Type.MouseMove, at + QtCore.QPoint(0, 120)))
    send(viewer, left(QEvent.Type.MouseButtonRelease, at + QtCore.QPoint(0, 120)))
    assert pipe.scene() is not None and len(viewer.all_pipes()) == 1  # still drawn
    assert sync.selected_edges() == ["inh"] and seen == [["inh"]]
    sync.select(["pad"])  # a node chosen: the connection lets go
    assert sync.selected_edges() == [] and seen[-1] == []


def test_a_click_on_a_port_selects_its_node(sync):
    viewer = sync.node_graph.viewer()
    sync.fit_all()
    port = next(iter(sync.scene_node("extrude").inputs().values())).view
    at = viewer.mapFromScene(port.sceneBoundingRect().center())
    send(viewer, left(QEvent.Type.MouseButtonPress, at))
    send(viewer, left(QEvent.Type.MouseMove, at + QtCore.QPoint(90, 90)))
    send(viewer, left(QEvent.Type.MouseButtonRelease, at + QtCore.QPoint(90, 90)))
    assert len(viewer.all_pipes()) == 1 and sync.selected_ids() == ["extrude"]
