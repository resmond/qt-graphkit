"""Graphkit scripting facade: the same state a user sees in the widget."""

import pytest

from qt_graphkit.api import Edge, Graph, Graphkit, InMemorySource, Node


@pytest.fixture
def gk(qtbot):
    g = Graph()
    for i, t in [("pad", "Class"), ("extrude", "Class"), ("exec", "Function")]:
        g.add_node(Node(i, t))
    g.add_edge(Edge("i", "INHERITS", "pad", "extrude"))
    g.add_edge(Edge("c", "CONTAINS", "pad", "exec"))
    k = Graphkit(source=InMemorySource(g, name="demo"), limit=10)
    qtbot.addWidget(k.widget)
    return k


def test_show_expand_and_read(gk):
    assert gk.show("pad") == ["pad"]
    exp = gk.expand("pad", direction="out", types={"INHERITS"})
    assert exp.added == ("extrude",)
    assert gk.neighbours("pad") == ["extrude"]
    gk.expand("pad")
    assert {n.id for n in gk.nodes("Class")} == {"pad", "extrude"}
    assert gk.node("exec").type == "Function"
    assert repr(gk) == "<Graphkit source='demo' nodes=3 selected=0>"


def test_select_and_listen(gk, qtbot):
    gk.show("pad", depth=1)
    seen, changes = [], []
    stop_sel = gk.on_selection(seen.append)
    stop_chg = gk.on_change(changes.append)
    gk.select("extrude")
    assert gk.selected == ["extrude"] and seen[-1] == ["extrude"]
    gk.hide("exec")
    assert changes and changes[-1].removed_nodes == ["exec"]
    stop_sel()
    stop_chg()
    gk.select("pad")
    assert seen[-1] == ["extrude"]


def test_named_query_unsupported_by_memory_source(gk):
    from graphkit_core.sources import NotSupported

    with pytest.raises(NotSupported):
        gk.query("callers", symbol="pad")


def test_wraps_an_existing_widget(qtbot):
    from qt_graphkit.widgets import GraphWidget

    w = GraphWidget()
    qtbot.addWidget(w)
    assert Graphkit(widget=w).widget is w


def test_set_writes_back_and_shows(gk):
    gk.show("pad")
    node = gk.set("pad", note="checked")
    assert node.properties["note"] == "checked" and gk.node("pad").properties["note"] == "checked"
    assert gk.widget.explorer.source.graph.node("pad").properties["note"] == "checked"
    with pytest.raises(KeyError, match="not shown"):
        gk.set("exec", note="x")  # in the source, but not on screen


def test_a_bare_key_the_source_knows_works_like_its_id(gk):
    class Keyed(InMemorySource):  # as Neo4jSource.canonical: a bare key -> the model id
        def canonical(self, node_id):
            if node_id in self.graph:
                return node_id
            if node_id == "freecad:pad":
                return "pad"
            raise KeyError(node_id)

    gk.open(Keyed(gk.widget.explorer.source.graph, name="demo"))
    assert gk.show("freecad:pad") == ["pad"]
    assert gk.trail.steps[-1].args["seeds"] == ["pad"]  # the trail keeps the model id
    gk.select("freecad:pad")
    assert gk.selected == ["pad"]
    gk.select("nowhere")  # unknown everywhere: given to the view as it is, which ignores it
    assert gk.selected == []
    with pytest.raises(KeyError):
        gk.show("nowhere")
