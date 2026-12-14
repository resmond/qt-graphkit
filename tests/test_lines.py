"""Our connections (D55): the line class, and the viewer that makes them (offscreen)."""

import math

import pytest
from graphkit_core.model import Edge, EdgeType, Graph, Node, NodeType, TypeRegistry
from graphkit_core.perspective import EdgeLook

from qt_graphkit._qt import QtWidgets
from qt_graphkit.view import ViewSync
from qt_graphkit.view.items import rgba
from qt_graphkit.view.lines import GraphkitLine, PipeText

TYPES = TypeRegistry([NodeType("A")], [EdgeType("CALLS", style={"color": "#cc8844"})])


@pytest.fixture
def sync(qapp):
    g = Graph()
    for i in "abc":
        g.add_node(Node(i, "A", i))
    g.add_edge(Edge("ab", "CALLS", "a", "b"))
    g.add_edge(Edge("bc", "CALLS", "b", "c"))
    return ViewSync(g, TYPES)


def line(sync, edge_id) -> GraphkitLine:
    return sync._pipe(*sync._edge_ports[edge_id])


def look_like(p: GraphkitLine, color: str, style: str) -> None:
    """Another look for the line's edge, as a rule would give it."""
    p.edges[0].look = EdgeLook(color, style)
    p.look_changed()


def arrow_is_on_its_line(p) -> bool:
    path, arrow = p.path(), p._dir_pointer
    a, b = path.pointAtPercent(0.49), path.pointAtPercent(0.51)
    turned = math.degrees(math.atan2(b.y() - a.y(), b.x() - a.x())) - 90
    near = (arrow.pos() - path.pointAtPercent(0.5)).manhattanLength() < 1e-6
    return near and abs((arrow.rotation() - turned + 180) % 360 - 180) < 1e-6


def test_every_connection_is_ours_and_keeps_no_picture(sync):
    pipes = sync.node_graph.viewer().all_pipes()
    assert len(pipes) == 2 and all(type(p) is GraphkitLine for p in pipes)
    assert {p.cacheMode() for p in pipes} == {QtWidgets.QGraphicsItem.CacheMode.NoCache}


def test_the_undo_history_is_the_graphs_own(sync):
    graph = sync.node_graph
    assert graph.undo_stack().parent() is graph and graph.undo_stack().count() == 0


def test_a_restyle_that_changes_nothing_leaves_the_lines_alone(sync, monkeypatch):
    pens = []
    set_pen = GraphkitLine.setPen
    monkeypatch.setattr(GraphkitLine, "setPen", lambda s, pen: (pens.append(s), set_pen(s, pen)))
    sync.restyle()
    assert pens == []
    look_like(line(sync, "ab"), "#112233", "dashed")
    assert pens == [line(sync, "ab")]


def test_hover_and_selection_give_the_look_back(sync):
    p = line(sync, "ab")
    own = p.pen().color().getRgb()
    assert own == rgba("#cc8844")
    p.activate()
    assert p.pen().color().getRgb() != own
    look_like(p, "#112233", "solid")  # a new look meanwhile waits until it is let go
    assert p.pen().color().getRgb() != rgba("#112233")
    p.reset()
    assert p.pen().color().getRgb() == rgba("#112233")


def test_the_arrow_follows_its_line(sync):
    p = line(sync, "ab")
    assert arrow_is_on_its_line(p)
    sync.scene_node("b").view.setPos(400, 900)
    assert arrow_is_on_its_line(p)
    p.activate()
    p.reset()
    assert arrow_is_on_its_line(p)


def test_the_label_is_redrawn_with_hover_and_follows_the_path(sync, monkeypatch):
    p, drawn = line(sync, "ab"), []
    label = p.graphkit_label
    monkeypatch.setattr(PipeText, "update", lambda s: drawn.append(s))
    p.activate()
    p.reset()
    p.highlight()
    assert drawn == [label] * 3
    sync.scene_node("b").view.setPos(500, 300)
    assert label.pos() == p.path().pointAtPercent(0.5)
