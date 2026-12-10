"""Walks in the backstage window (D35): the schema offers the steps, the view shows results."""

import pytest
from graphkit_core.model import Edge, Graph, Node
from graphkit_core.schema import SchemaStore
from graphkit_core.sources import InMemorySource

from qt_graphkit.api import Graphkit
from qt_graphkit.widgets import BackstageWindow


@pytest.fixture
def gk(qapp, tmp_path):
    g = Graph()
    for f in ("f1", "f2"):
        g.add_node(Node(f, "File", f))
    for n in ("main", "a", "b", "c"):
        g.add_node(Node(n, "Function", n, {"name": n}))
    for i, (s, t) in enumerate([("main", "a"), ("main", "b"), ("a", "c")]):
        g.add_edge(Edge(f"call{i}", "CALLS", s, t))
    for n, f in (("main", "f1"), ("a", "f2"), ("b", "f2"), ("c", "f1")):
        g.add_edge(Edge(f"decl:{n}", "DECLARED_IN", n, f))
    gk = Graphkit(source=InMemorySource(g, name="calls"))
    gk.widget.sync.animate_ms = 0
    gk.schema_store = SchemaStore(tmp_path)
    yield gk
    gk.widget.sync.close()


@pytest.fixture
def window(gk, qtbot):
    w = BackstageWindow(gk)
    w.view.sync.animate_ms = 0
    qtbot.addWidget(w)
    yield w


def posts(window, part):
    return {label: key for key, label, _tip, _on in window._guideposts(part)}


def test_the_schema_loads_off_the_gui_thread_and_is_cached(gk, qtbot, tmp_path):
    heard = []
    gk.on_backstage(lambda: heard.append(gk.schema))
    assert gk.load_schema() is None  # it comes later
    qtbot.waitUntil(lambda: gk.schema is not None, timeout=2000)
    assert heard and gk.schema.label("Function").count == 4
    assert (tmp_path / "calls.schema.json").exists()
    gk.schema = None
    assert gk.load_schema(wait=True).label("File").count == 2  # from the cache


def test_a_walk_starts_from_a_guidepost_and_shows_its_results(gk, window, qtbot):
    gk.load_schema(wait=True)
    window._on_guidepost("stage:query", posts(window, "stage:query")["Walk: Function"])
    qtbot.waitUntil(lambda: bool(gk.rings), timeout=2000)
    assert set(gk.graph.nodes) == {"main", "a", "b", "c"} and gk.ring_counts == [4]
    card = window.view.graph.node("walk:focus")
    assert card.label == "Focus: Function" and card.properties["nodes"] == 4
    window.view.select(["walk:focus"])
    assert "walk.focus.label" in window.editor.editors
    gk.tune("walk.focus.where.name", "main")
    qtbot.waitUntil(lambda: gk.ring_counts == [1], timeout=2000)
    window._on_guidepost("walk:focus", posts(window, "walk:focus")["+ CALLS → (few)"])
    qtbot.waitUntil(lambda: gk.ring_counts == [1, 2], timeout=2000)
    assert set(gk.graph.nodes) == {"main", "a", "b"}
    step = window.view.graph.node("walk:step:0")
    assert step.label == "Step 1: CALLS →" and step.properties["nodes"] == 2
    assert step.properties["fan-out"].startswith("few")
    assert [s.op for s in gk.trail.steps][-1] == "tune"


def test_a_focus_condition_is_taken_away_with_its_cross(gk, window, qtbot):
    gk.load_schema(wait=True)
    gk.use_walk({"focus": {"label": "Function", "where": {"name": "a"}}}, wait=True)
    assert gk.ring_counts == [1]
    window.view.select(["walk:focus"])
    window.editor.editors["walk.focus.where.name"].remove.click()
    qtbot.waitUntil(lambda: gk.ring_counts == [4], timeout=2000)


def test_another_query_ends_the_walk(gk, window, qtbot):
    gk.use_walk({"focus": {"label": "Function"}}, wait=True)
    assert gk.walk is not None and "walk:focus" in window.view.graph
    gk.show("f1")
    assert gk.walk is None and gk.rings == {}
    assert "walk:focus" not in window.view.graph and "stage:query" in window.view.graph
