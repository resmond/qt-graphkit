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


def walked(gk, qtbot):
    gk.load_schema(wait=True)
    walk = {
        "focus": {"label": "Function", "where": {"name": "main"}},
        "steps": [{"relationship": "CALLS"}, {"relationship": "CALLS"}],
    }
    gk.tune("walk", walk)
    qtbot.waitUntil(lambda: gk.ring_counts == [1, 2, 1], timeout=2000)


def test_the_trace_strip_shows_how_a_node_came_and_links_both_ways(gk, window, qtbot):
    walked(gk, qtbot)
    assert not window.strip_box.isVisibleTo(window)  # nothing selected: no trace
    gk.select("c")
    assert window.strip_box.isVisibleTo(window)
    strip = window.strip.graph
    assert [strip.node(f"trace:{k}").label for k in range(3)] == ["main", "a", "c"]
    assert strip.edges["led:1"].properties["label"] == "CALLS →"
    # the cards it came by are emphasised
    assert {"walk:focus", "walk:step:0", "walk:step:1"} <= window.view.sync.highlighted
    # a stop chosen in the strip lights its node in the main view
    window.strip.select(["trace:1"])
    assert gk.highlighted == {"a"}
    window.strip.select([])
    assert gk.highlighted == frozenset()
    # a walk card chosen lights its ring in the main view
    window.view.select(["walk:step:0"])
    assert gk.highlighted == {"a", "b"}
    window.view.select([])
    assert gk.highlighted == frozenset()


def test_trace_guideposts_exclude_a_node_and_go_to_its_card(gk, window, qtbot):
    walked(gk, qtbot)
    gk.select("c")
    stop = {label: key for key, label, _t, _on in window._trace_posts("trace:2")}
    window._on_trace_post("trace:2", stop["Step 2 card"])
    assert window.view.selected_ids() == ["walk:step:1"]
    window._on_trace_post("trace:2", stop["Exclude this"])
    qtbot.waitUntil(lambda: "c" not in gk.graph.nodes, timeout=2000)
    assert gk.walk["skip"] == ["c"]


# ---- templates and the tandem loop (D35, slice 4) -------------------------------------------
def test_a_walk_starts_from_a_template_and_is_saved_as_one(gk, window, qtbot, tmp_path):
    from graphkit_core.backstage import TemplateStore

    gk.walk_templates = TemplateStore(tmp_path / "templates")
    gk.load_schema(wait=True)
    walk = {
        "focus": {"label": "Function", "where": {"name": "main"}},
        "steps": [{"relationship": "CALLS"}],
    }
    gk.tune("walk", walk)
    qtbot.waitUntil(lambda: gk.ring_counts == [1, 2], timeout=2000)
    assert window.template_button.isVisibleTo(window)
    path = gk.save_walk_template("Callees")
    assert path.name == "callees.toml"
    gk.tune("walk", None)
    start = posts(window, "stage:query")["Template: Callees"]
    window._on_guidepost("stage:query", start)
    qtbot.waitUntil(lambda: gk.ring_counts == [1, 2], timeout=2000)
    assert gk.walk["focus"]["where"] == {"name": "main"}


def test_a_models_edits_share_the_trail_and_are_marked(gk, window, qtbot):
    from graphkit_core.walk_tools import walk_tools

    gk.load_schema(wait=True)
    tools = {t.name: t.handler for t in walk_tools(gk)}
    tools["set_walk"]({"focus": {"label": "Function", "where": {"name": "main"}}, "steps": []})
    qtbot.waitUntil(lambda: gk.ring_counts == [1], timeout=2000)
    gk.tune("walk.steps", [{"relationship": "CALLS"}])  # the person, in the window
    qtbot.waitUntil(lambda: gk.ring_counts == [1, 2], timeout=2000)
    tools["change_walk"]("steps[0].cap", 1)
    qtbot.waitUntil(lambda: gk.ring_counts == [1, 1], timeout=2000)
    assert [s.by for s in gk.trail.steps if s.op == "tune"] == ["chat", "", "chat"]
    assert "the last by chat" in window.count.text()


def test_a_driver_marks_any_step_and_the_open_card_is_known(gk, window, qtbot):
    from graphkit_core.walk_tools import walk_tools

    gk.load_schema(wait=True)
    tools = {t.name: t.handler for t in walk_tools(gk, by="")}  # the host says who calls
    gk.driver = "agent"
    tools["set_walk"]({"focus": {"label": "Function", "where": {"name": "main"}}, "steps": []})
    gk.driver = ""
    qtbot.waitUntil(lambda: gk.ring_counts == [1], timeout=2000)
    assert gk.trail.steps[-1].by == "agent"
    assert "the last by agent" in window.count.text()
    assert tools["describe_open_card"]()["card"] is None
    window.view.select(["walk:focus"])
    qtbot.waitUntil(lambda: gk.open_card == "walk:focus", timeout=2000)
    card = tools["describe_open_card"]()
    assert card["title"].startswith("Focus") and card["values"]
    window.close()
    assert gk.open_card is None


def test_quick_walk_edits_keep_the_walk_and_show_the_last(gk, qtbot):
    """Edits that come while an earlier one's load runs (a model works fast) are not lost, and
    the earlier load's results do not end the walk as if another query had come."""
    gk.load_schema(wait=True)
    gk.tune("walk", {"focus": {"label": "Function", "where": {"name": "main"}}, "steps": []})
    gk.tune("walk.steps", [{"relationship": "CALLS"}])  # while the first load runs
    gk.tune("walk.steps[0].cap", 1)
    qtbot.waitUntil(lambda: gk.ring_counts == [1, 1], timeout=3000)
    qtbot.wait(300)
    assert gk.walk is not None and gk.walk["steps"][0]["cap"] == 1 and gk.ring_counts == [1, 1]
