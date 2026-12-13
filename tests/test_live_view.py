"""Painted nodes and lines read the live objects (D58): no copies, and only what changed is
looked at again (offscreen)."""

import pytest
from graphkit_core.model import Edge, EdgeType, Graph, Node, NodeType, TypeRegistry
from graphkit_core.perspective import parse

from qt_graphkit.view import ViewSync
from qt_graphkit.view.items import GraphkitNodeItem, rgba
from qt_graphkit.view.lines import GraphkitLine

TYPES = TypeRegistry(
    [NodeType("A", style={"color": "#3a6ea5"})],
    [EdgeType("CALLS", style={"color": "#cc8844"}), EdgeType("USES", style={"color": "#4488cc"})],
)
NEAR = {
    "name": "near",
    "interest": {"focus": "selection", "context": 1},
    "rules": [
        {"match": {"tier": "focus"}, "color": "#d04040"},
        {"match": {"tier": "background"}, "opacity": 0.3, "desaturate": 1.0},
    ],
}


@pytest.fixture
def sync(qapp):
    """a0 - a1 - ... - a9"""
    g = Graph()
    for i in range(10):
        g.add_node(Node(f"a{i}", "A", f"a{i}"))
    for i in range(9):
        g.add_edge(Edge(f"e{i}", "CALLS", f"a{i}", f"a{i + 1}"))
    return ViewSync(g, TYPES, auto_layout=False)


@pytest.fixture
def visited(monkeypatch):
    """The items told that their look changed."""
    out = {"nodes": [], "lines": []}
    for cls, kind in ((GraphkitNodeItem, "nodes"), (GraphkitLine, "lines")):
        was = cls.look_changed
        monkeypatch.setattr(
            cls, "look_changed", lambda s, was=was, kind=kind: (out[kind].append(s), was(s))
        )
    return out


def names(items) -> set[str]:
    return {item.live.id for item in items}


def line(sync, edge_id) -> GraphkitLine:
    return sync._pipe(*sync._edge_ports[edge_id])


def test_a_painted_node_holds_no_colour_of_its_own(sync):
    item = sync.scene_node("a3").view
    assert item.live is sync.live.nodes["a3"]
    assert item.color == rgba("#3a6ea5") == sync.scene_node("a3").get_property("color")
    sync.set_highlight(["a3"])
    assert item.border_color == rgba("#ffb000")
    sync.set_highlight([])
    assert item.border_color == item._properties["border_color"]  # NodeGraphQt's own again


def test_another_target_visits_only_what_looks_different(sync, visited):
    sync.set_perspective(parse(NEAR).bind())
    sync.select(["a2"])
    visited["nodes"].clear()
    visited["lines"].clear()
    sync.select(["a3"])
    # focus a2 -> a3; a1 leaves the context, a4 enters it
    assert names(visited["nodes"]) == {"a1", "a2", "a3", "a4"}
    assert {p.edges[0].id for p in visited["lines"]} == {"e1", "e3"}
    assert sync.scene_node("a3").view.color == rgba("#d04040")
    visited["nodes"].clear()
    sync.restyle()
    assert visited["nodes"] == []


def test_a_node_taken_away_and_put_back_in_one_change_is_drawn_like_before(sync):
    # (a listed focus: NodeGraphQt lets the selection go whenever a node is made)
    listed = {**NEAR, "interest": {"focus": ["a0"], "context": 1}}
    sync.set_perspective(parse(listed).bind())
    before = sync.scene_node("a7").view
    node = sync.graph.node("a7")
    with sync.graph.batch():
        sync.graph.remove_node("a7")
        sync.graph.add_node(node)
        sync.graph.add_edge(Edge("e6", "CALLS", "a6", "a7"))
    after = sync.scene_node("a7").view
    assert after is not before
    assert after.opacity() == pytest.approx(0.3) and after.color == before.color
    assert line(sync, "e6").opacity() == pytest.approx(0.3)


def test_a_line_stands_for_all_its_edges_and_looks_like_the_first(sync):
    sync.graph.add_edge(Edge("u", "USES", "a0", "a1"))
    p = line(sync, "e0")
    assert p is line(sync, "u") and [e.id for e in p.edges] == ["e0", "u"]
    assert p.pen().color().getRgb() == rgba("#cc8844")
    sync.graph.remove_edge("e0")
    assert [e.id for e in p.edges] == ["u"] and p.pen().color().getRgb() == rgba("#4488cc")


def test_the_looks_are_kept_until_something_changes(sync):
    looks = sync.set_perspective(parse(NEAR).bind())
    sync.restyle()
    assert sync.looks is looks and looks.perspective == "near"
    sync.graph.update_node("a1", x=1)
    assert sync.looks is not looks


def test_a_closed_view_lets_the_graph_go(sync):
    sync.close()
    sync.graph.remove_node("a9")
    assert "a9" in sync.live.nodes
