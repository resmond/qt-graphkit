"""Perspectives drawn on NodeGraphQt (D25, step 1): forms, colours, opacity, edge styles."""

import pytest
from graphkit_core.model import Edge, EdgeType, Graph, Node, NodeType, TypeRegistry
from graphkit_core.perspective import parse

from qt_graphkit.api import Graphkit, InMemorySource
from qt_graphkit.view import ViewSync
from qt_graphkit.view.items import DOT, PIPE_STYLE

TYPES = TypeRegistry(
    [NodeType("Class", style={"color": "#3a7"}), NodeType("Function")],
    [EdgeType("INHERITS", style={"color": "#888", "style": "dotted"})],
)

P = {
    "name": "test",
    "params": {"file": "Feature.h"},
    "rules": [
        {"match": {"type": "Class"}, "form": "card", "fields": ["file"], "color": "#d04040"},
        {"match": {"id": "exec"}, "form": "dot", "opacity": 0.5},
        {"match": {"id": "extrude"}, "form": "name-type", "text_color": "#fff"},
        {"match": {"edge": "CONTAINS"}, "style": "dashed", "color": "#123456"},
    ],
}


@pytest.fixture
def graph(qapp):
    g = Graph()
    g.add_node(Node("pad", "Class", "Pad", {"file": "FeaturePad.h", "line": 3}))
    g.add_node(Node("extrude", "Class", "FeatureExtrude"))
    g.add_node(Node("exec", "Function", "execute"))
    g.add_edge(Edge("inh", "INHERITS", "pad", "extrude"))
    g.add_edge(Edge("con", "CONTAINS", "pad", "exec"))
    return g


def pipe(sync, eid):
    return sync._pipe(*sync._edge_ports[eid])


def test_types_alone_style_nodes_and_edges(graph):
    sync = ViewSync(graph, TYPES, auto_layout=False)
    pad = sync.scene_node("pad")
    assert tuple(pad.color()[:3]) == (0x33, 0xAA, 0x77)
    assert pad.view.graphkit_form == "name"
    inh = pipe(sync, "inh")  # EdgeType.style is applied
    assert inh.color[:3] == (0x88, 0x88, 0x88) and inh.style == PIPE_STYLE["dotted"]


def test_forms_colours_opacity_and_edges(graph):
    sync = ViewSync(graph, TYPES, auto_layout=False)
    plain_w = sync.scene_node("pad").view.width
    looks = sync.set_perspective(parse(P).bind())
    assert looks.perspective == "test"
    pad, ext, exe = (sync.scene_node(i).view for i in ("pad", "extrude", "exec"))
    assert pad.graphkit_form == "card" and pad.graphkit_lines == ("file: FeaturePad.h",)
    assert tuple(sync.scene_node("pad").color()[:3]) == (0xD0, 0x40, 0x40)
    assert pad.height > 60 and pad.width >= plain_w  # room for the card's line
    assert ext.graphkit_lines == ("Class",)
    assert tuple(sync.scene_node("extrude").get_property("text_color")[:3]) == (255, 255, 255)
    assert exe.graphkit_form == "dot" and exe.width == DOT and exe.height == DOT
    assert not exe._text_item.isVisible() and exe.opacity() == 0.5
    labels = [*exe._input_items.values(), *exe._output_items.values()]
    assert labels and not any(t.isVisible() for t in labels)  # no stray port labels
    exe.draw_node()  # NodeGraphQt's redraw must not bring them back
    assert not any(t.isVisible() for t in labels)
    con = pipe(sync, "con")
    assert con.style == PIPE_STYLE["dashed"] and con.color[:3] == (0x12, 0x34, 0x56)
    assert con.opacity() == 0.5  # never more opaque than its fainter end
    con.activate()  # hover...
    con.reset()  # ...and leave: the perspective's style stays
    assert con.style == PIPE_STYLE["dashed"]
    assert sync.node_graph.undo_stack().count() == 0


def test_back_to_defaults(graph):
    sync = ViewSync(graph, TYPES, auto_layout=False)
    before = tuple(sync.scene_node("extrude").get_property("text_color"))
    sync.set_perspective(parse(P).bind())
    sync.set_perspective(None)
    exe = sync.scene_node("exec").view
    assert exe.graphkit_form == "name" and exe._text_item.isVisible() and exe.opacity() == 1.0
    assert exe.width >= 160
    assert tuple(sync.scene_node("extrude").get_property("text_color")) == before
    assert pipe(sync, "con").style == PIPE_STYLE["solid"]


def test_new_nodes_and_selection_follow_the_perspective(graph):
    sync = ViewSync(graph, TYPES, auto_layout=False)
    sync.set_perspective(
        parse({"name": "sel", "rules": [{"match": {"selected": False}, "opacity": 0.2}]}).bind()
    )
    graph.add_node(Node("more", "Function", "more"))
    assert sync.scene_node("more").view.opacity() == pytest.approx(0.2)
    sync.select(["more"])
    assert sync.scene_node("more").view.opacity() == 1.0
    assert sync.scene_node("pad").view.opacity() == pytest.approx(0.2)


def test_gk_use_file_and_frame(graph, qtbot, tmp_path):
    gk = Graphkit(source=InMemorySource(graph, name="demo"), types=TYPES)
    qtbot.addWidget(gk.widget)
    gk.show("pad", depth=1)
    f = tmp_path / "p.toml"
    f.write_text('name = "dots"\n[[rules]]\nform = "dot"\n')
    looks = gk.use(f)
    assert gk.perspective.name == "dots" and looks.nodes["pad"].form == "dot"
    assert gk.looks is looks
    gk.frame("pad")
    gk.frame()
    gk.use(None)
    assert gk.perspective is None and gk.looks.nodes["pad"].form == "name"
