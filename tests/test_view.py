"""ViewSync: the NodeGraphQt scene follows the model graph incrementally (offscreen)."""

import pytest
from graphkit_core.model import (
    Edge,
    Graph,
    GraphChange,
    Node,
    NodeType,
    PortDirection,
    PortSpec,
    TypeRegistry,
)

from qt_graphkit._qt import QtGui
from qt_graphkit.view import ViewSync

TYPES = TypeRegistry(
    [
        NodeType("Class", style={"color": "#3a7"}),
        NodeType(
            "Function",
            ports=(PortSpec("callers", PortDirection.IN), PortSpec("calls", PortDirection.OUT)),
        ),
    ]
)


@pytest.fixture
def graph(qapp):
    g = Graph()
    g.add_node(Node("pad", "Class", "PartDesign::Pad", {"file": "FeaturePad.h"}))
    g.add_node(Node("extrude", "Class", "PartDesign::FeatureExtrude"))
    g.add_edge(Edge("inh", "INHERITS", "pad", "extrude"))
    return g


def connected(sync, a, b):
    out = next(iter(sync.scene_node(a).outputs().values()))
    return any(p.node() is sync.scene_node(b) for p in out.connected_ports())


def test_existing_content_is_shown_with_style(graph):
    sync = ViewSync(graph, TYPES, auto_layout=False)
    assert len(sync.node_graph.all_nodes()) == 2
    pad = sync.scene_node("pad")
    assert pad.name() == "PartDesign::Pad"
    assert tuple(pad.color()[:3]) == (0x33, 0xAA, 0x77)  # "#3a7" = #33aa77
    assert "file=FeaturePad.h" in pad.view.toolTip()
    assert connected(sync, "pad", "extrude")
    assert sync.node_graph.undo_stack().count() == 0  # display never touches undo


def test_incremental_add_update_remove(graph):
    sync = ViewSync(graph, TYPES, auto_layout=False)
    with graph.batch():
        graph.add_node(Node("pocket", "Class", "PartDesign::Pocket"))
        graph.add_edge(Edge("inh2", "INHERITS", "pocket", "extrude"))
    assert connected(sync, "pocket", "extrude")
    graph.add_node(Node("pocket", "Class", "Pocket (renamed)"))
    assert sync.scene_node("pocket").name() == "Pocket (renamed)"
    graph.remove_node("extrude")
    assert {n.name() for n in sync.node_graph.all_nodes()} == {
        "PartDesign::Pad",
        "Pocket (renamed)",
    }
    assert sync.connection_count() == 0


def test_two_edges_on_one_port_pair_share_a_connection(graph):
    sync = ViewSync(graph, TYPES, auto_layout=False)
    graph.add_edge(Edge("uses", "USES_TYPE", "pad", "extrude"))  # same default ports
    assert sync.connection_count() == 1
    graph.remove_edge("inh")
    assert connected(sync, "pad", "extrude")  # still needed by "uses"
    graph.remove_edge("uses")
    assert not connected(sync, "pad", "extrude")


def test_explicit_ports_from_the_node_type(qapp):
    g = Graph()
    g.add_node(Node("a", "Function"))
    g.add_node(Node("b", "Function"))
    g.add_edge(Edge("c", "CALLS", "a", "b"))
    sync = ViewSync(g, TYPES, auto_layout=False)
    a, b = sync.scene_node("a"), sync.scene_node("b")
    assert list(a.inputs()) == ["callers"] and list(a.outputs()) == ["calls"]
    assert any(p.node() is b for p in a.outputs()["calls"].connected_ports())


def test_selection_maps_back_to_model_ids(graph):
    sync = ViewSync(graph, TYPES, auto_layout=False)
    sync.scene_node("extrude").set_selected(True)
    assert sync.selected_ids() == ["extrude"]


def test_close_stops_following(graph):
    sync = ViewSync(graph, TYPES, auto_layout=False)
    sync.close()
    graph.add_node(Node("late", "Class"))
    assert len(sync.node_graph.all_nodes()) == 2


def test_auto_layout_places_new_nodes(graph):
    sync = ViewSync(graph, TYPES, auto_layout=True)
    positions = {tuple(n.pos()) for n in sync.node_graph.all_nodes()}
    assert len(positions) == 2  # laid out, not stacked on one spot
    sync.apply(GraphChange())  # empty change is a no-op


def test_double_click_reports_the_model_id(graph):
    sync = ViewSync(graph, TYPES, auto_layout=False)
    got = []
    stop = sync.on_node_activated(got.append)
    sync.node_graph.node_double_clicked.emit(sync.scene_node("pad"))
    stop()
    sync.node_graph.node_double_clicked.emit(sync.scene_node("extrude"))
    assert got == ["pad"]


def test_double_click_expands_through_an_explorer(qapp):
    from graphkit_core.sources import Explorer, InMemorySource

    src_graph = Graph()
    for i in ["hub", "a", "b", "c"]:
        src_graph.add_node(Node(i, "Class"))
    for i in ["a", "b", "c"]:
        src_graph.add_edge(Edge(f"{i}-hub", "CALLS", i, "hub"))
    ex = Explorer(InMemorySource(src_graph), limit=2)
    ex.load(["hub"], depth=0)
    sync = ViewSync(ex.graph, TYPES)
    sync.on_node_activated(lambda node_id: ex.expand(node_id))
    assert len(sync.node_graph.all_nodes()) == 1
    sync.node_graph.node_double_clicked.emit(sync.scene_node("hub"))
    assert len(sync.node_graph.all_nodes()) == 3  # first batch of 2
    sync.node_graph.node_double_clicked.emit(sync.scene_node("hub"))
    assert len(sync.node_graph.all_nodes()) == 4 and sync.connection_count() == 3


def test_cycles_and_self_loops_are_shown(qapp):
    """Recursion is normal in call graphs. With NodeGraphQt's acyclic mode on, connecting into
    an existing cycle (here b <-> c, then a -> b) never returned: it hung the live app."""
    g = Graph()
    for n in "abcf":
        g.add_node(Node(n, "Class", n))
    sync = ViewSync(g, TYPES, auto_layout=False)
    pairs = ["bc", "cb", "ab", "ca", "ff"]
    with g.batch():
        for k, (s, t) in enumerate(pairs):
            g.add_edge(Edge(f"e{k}", "CALLS", s, t))
    assert all(connected(sync, s, t) for s, t in pairs)


def test_twin_labels_get_distinct_names_not_numbers(qapp):
    # D15: NodeGraphQt would show a second "execute()" as "execute() 1"
    g = Graph()
    sync = ViewSync(g, TYPES, auto_layout=False)
    g.add_node(Node("f1", "Function", "execute()"))
    g.add_node(Node("c1", "Class", "execute()"))
    g.add_node(Node("f2", "Function", "execute()"))
    g.add_node(Node("f4", "Function", "execute()"))
    names = {i: sync.scene_node(i).name() for i in ("f1", "c1", "f2", "f4")}
    assert names == {
        "f1": "execute()",
        "c1": "execute() [Class]",
        "f2": "execute() [Function]",
        "f4": "execute() [f4]",  # type taken too: the id, which is unique
    }
    assert sync.shown_name("f4") == "execute() [f4]"
    g.remove_node("f1")  # the others keep their names (no renaming under the user)
    assert sync.scene_node("c1").name() == "execute() [Class]"
    g.add_node(Node("f3", "Function", "execute()"))  # the freed plain name is reused
    assert sync.scene_node("f3").name() == "execute()"
    g.add_node(Node("c1", "Class", "run()"))  # relabel: frees "execute() [Class]"
    assert sync.scene_node("c1").name() == "run()"
    assert sync.node_graph.undo_stack().count() == 0


def test_edge_labels_off_by_default_and_counts_always(graph):
    sync = ViewSync(graph)
    out = next(iter(sync.scene_node("pad").outputs().values()))
    inn = next(iter(sync.scene_node("extrude").inputs().values()))
    label = sync._pipe(out, inn).graphkit_label
    assert label.text == "INHERITS" and not label.always
    viewer = sync.node_graph.viewer()
    viewer.setTransform(QtGui.QTransform.fromScale(0.5, 0.5))
    assert not label.shown()  # zoomed out, not hovered or selected
    label.pipe.activate()  # hovered
    assert label.shown()
    label.pipe.reset()
    viewer.setTransform(QtGui.QTransform.fromScale(1.0, 1.0))
    assert label.shown()  # close enough to read
    graph.add_edge(Edge("inh2", "INHERITS", "pad", "extrude"))
    assert (label.text, label.always) == ("×2 INHERITS", True)
    graph.remove_edge("inh2")
    assert (label.text, label.always) == ("INHERITS", False)
    mid = label.pipe.path().pointAtPercent(0.5)
    assert label.pos() == mid  # at the middle of the pipe
