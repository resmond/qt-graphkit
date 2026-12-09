"""The workings window (D32): the main view's state as a graph, tuned live (offscreen)."""

import pytest
from graphkit_core.model import Edge, Graph, Node
from graphkit_core.sources import InMemorySource
from graphkit_core.workings import TuningStore

from qt_graphkit.api import Graphkit
from qt_graphkit.widgets import WorkingsWindow
from qt_graphkit.widgets.workings import APPLY_AFTER_MS

POSE = {
    "name": "deps",
    "rules": [
        {"match": {"type": "Used"}, "form": "name", "opacity": 0.9},
        {"match": {"type": "Component"}, "color": "#c47a2c"},
    ],
    "pose": {"focus": "gui", "face": "top", "gap": 200},
}


@pytest.fixture
def gk(qapp):
    g = Graph()
    g.add_node(Node("gui", "Component", "Gui"))
    for i, kind in [("a", "Memory"), ("b", "Memory"), ("c", "Threads")]:
        g.add_node(Node(i, "Used", f"used {i}", {"kind": kind}))
        g.add_edge(Edge(f"u{i}", "USES", "gui", i, {"n": 5}, source_port=kind))
    gk = Graphkit(source=InMemorySource(g))
    gk.widget.sync.animate_ms = 0
    gk.show("gui", "a", "b", "c")
    gk.use(POSE, fetch=False)
    yield gk
    gk.widget.sync.close()


@pytest.fixture
def window(gk, qtbot):
    w = WorkingsWindow(gk)
    qtbot.addWidget(w)
    yield w


def test_it_shows_the_chain_and_offers_a_parts_fields(window):
    g = window.view.graph
    for part in ("stage:query", "stage:rules", "rule:0", "rule:1", "stage:shape", "stage:steps"):
        assert part in g
    assert g.node("stage:shape").label == "Pose: gui on the top"
    window.view.select(["stage:shape"])
    assert "pose.gap" in window.panel.editors and "pose.face" in window.panel.editors
    assert window.panel.editors["pose.gap"].spin.value() == 200


def test_a_control_tunes_the_main_view_and_the_trail_records_it(window, gk, qtbot):
    window.view.select(["stage:shape"])
    gap = window.panel.editors["pose.gap"]
    gap.spin.setValue(320)
    qtbot.waitUntil(lambda: gk.perspective.pose.gap == 320, timeout=APPLY_AFTER_MS * 8)
    step = gk.trail.steps[-1]
    assert step.op == "tune" and step.args == {"path": "pose.gap", "before": 200.0, "after": 320}
    assert [t.path for t in gk.tunings] == ["pose.gap"]
    assert window.panel.editors["pose.gap"] is gap  # not rebuilt under the cursor
    window.panel.editors["pose.face"].buttons["left"].click()
    assert gk.perspective.pose.face == "left"
    gk.back()  # a tuning is undone like any step
    assert gk.perspective.pose.face == "top" and gk.perspective.pose.gap == 320


def test_a_refused_value_says_why(window, gk):
    window.view.select(["stage:shape"])
    window.apply("pose.gap", 5)
    assert window.panel.error.isVisibleTo(window.panel)
    assert "pose.gap" in window.panel.error.text()
    assert gk.perspective.pose.gap == 200 and gk.tunings == []


def test_rules_and_view_settings_are_tuned_too(window, gk):
    window.view.select(["rule:0"])
    assert set(window.panel.editors) == {"rules[0].form", "rules[0].opacity"}
    window.panel.editors["rules[0].form"].buttons["card"].click()
    assert gk.perspective.rules[0].set["form"] == "card"
    window.view.select(["stage:steps"])
    window.apply("view.steps.move", 600)
    assert gk.widget.sync.phase_ms == (1000, 600, 1000)


def test_a_selected_node_says_why_it_looks_so(window, gk):
    gk.select("a")
    g = window.view.graph
    assert g.node("why").label == "Why: used a"
    assert g.node("why").properties["under port"] == "Memory"
    assert {e.target for e in g.edges.values() if e.type == "MATCHED"} == {"rule:0", "stage:shape"}
    gk.select()
    assert "why" not in window.view.graph


def test_tunings_are_saved_as_a_set(window, gk, tmp_path):
    assert not window.save_button.isEnabled()  # nothing tuned, nowhere to save
    gk.tuning_sets = TuningStore(tmp_path)
    window.apply("pose.gap", 260)
    window.apply("view.steps.in", 300)
    assert window.save_button.isEnabled() and window.count.text() == "2 tunings not saved"
    path = gk.save_tunings("Roomier deps")
    back = TuningStore(tmp_path).load("roomier-deps")
    assert path.exists() and [t.path for t in back.tunings] == ["pose.gap", "view.steps.in"]
    assert gk.tunings == []


def test_closing_stops_following(window, gk):
    window.close()
    gk.select("a")  # no error: the window no longer listens
    assert "why" not in window.view.graph
