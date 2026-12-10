"""The backstage window (D32, D33): the main view's state as a graph, tuned in its cards."""

import pytest
from graphkit_core.backstage import TuningStore
from graphkit_core.model import Edge, Graph, Node
from graphkit_core.sources import InMemorySource

from qt_graphkit._qt import QtCore
from qt_graphkit.api import Graphkit
from qt_graphkit.widgets import BackstageWindow
from qt_graphkit.widgets.backstage import APPLY_AFTER_MS
from qt_graphkit.widgets.color_wheel import ColorWheel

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
    w = BackstageWindow(gk)
    w.view.sync.animate_ms = 0
    qtbot.addWidget(w)
    yield w


def card(window, part):
    window.view.select([part])
    return window.editor


def test_selecting_a_card_opens_its_controls_inside_it(window):
    g = window.view.graph
    for part in ("stage:query", "stage:rules", "rule:0", "rule:1", "stage:shape", "stage:steps"):
        assert part in g
    item = window.view.sync.scene_node("stage:shape").view
    before = item.height
    ed = card(window, "stage:shape")
    assert item.editor is not None and item.editor.widget() is ed  # inside the node
    assert item.height > before
    assert "pose.gap" in ed.editors and ed.editors["pose.gap"].spin.value() == 200
    window.view.select([])
    assert item.editor is None and window.editor is None


def test_a_control_tunes_the_main_view_and_the_trail_records_it(window, gk, qtbot):
    ed = card(window, "stage:shape")
    gap = ed.editors["pose.gap"]
    gap.spin.setValue(320)
    qtbot.waitUntil(lambda: gk.perspective.pose.gap == 320, timeout=APPLY_AFTER_MS * 8)
    step = gk.trail.steps[-1]
    assert step.op == "tune" and step.args == {"path": "pose.gap", "before": 200.0, "after": 320}
    assert window.editor.editors["pose.gap"] is gap  # not rebuilt under the cursor
    ed.editors["pose.face"].buttons["left"].click()
    assert gk.perspective.pose.face == "left"
    gk.back()  # a tuning is undone like any step
    assert gk.perspective.pose.face == "top" and gk.perspective.pose.gap == 320


def test_a_refused_value_says_why_inside_the_card(window, gk):
    ed = card(window, "stage:shape")
    window.apply("pose.gap", 5)
    assert ed.error.isVisibleTo(ed) and "pose.gap" in ed.error.text()
    assert gk.perspective.pose.gap == 200 and gk.tunings == []


def test_a_rules_channels_are_added_and_taken_away(window, gk):
    ed = card(window, "rule:0")
    assert set(ed.editors) == {"rules[0].form", "rules[0].opacity"}
    assert "rules[0].emphasis" in ed.adders and "rules[0].color" in ed.adders
    ed.adders["rules[0].emphasis"].click()  # added, at its starting value
    assert gk.perspective.rules[0].set["emphasis"] == "strong"
    ed = window.editor
    assert "rules[0].emphasis" in ed.editors
    ed.editors["rules[0].emphasis"].buttons["halo"].click()
    assert gk.perspective.rules[0].set["emphasis"] == "halo"
    assert gk.widget.sync.scene_node("a").view.graphkit_emphasis == "halo"  # the main view
    window.editor.editors["rules[0].opacity"].remove.click()
    assert "opacity" not in gk.perspective.rules[0].set


def test_colours_come_from_the_palette_wheel(window, gk, qtbot):
    ed = card(window, "rule:1")
    colour = ed.editors["rules[1].color"]
    colour.pick()
    wheel = colour.wheel
    assert isinstance(wheel, ColorWheel) and wheel.isVisible()
    spot = wheel.spot_of("azure").toPoint()
    qtbot.mouseClick(wheel, QtCore.Qt.MouseButton.LeftButton, pos=spot)
    assert gk.perspective.rules[1].set["color"] == "azure"
    assert gk.looks.nodes["gui"].color == "#3d6c9e"
    colour = window.editor.editors["rules[1].color"]
    colour.pick()
    colour.wheel.role_buttons["1st level - key"].click()  # a role, not a colour
    assert gk.perspective.rules[1].set["color"] == "1st level - key"


def test_guideposts_lead_on_and_set_quickly(window, gk):
    card(window, "rule:0")
    posts = dict((label, key) for key, label, _tip, _on in window._guideposts("rule:0"))
    window._on_guidepost("rule:0", posts["Halo"])
    assert gk.perspective.rules[0].set["emphasis"] == "halo"
    window._on_guidepost("rule:0", posts["#1 →"])
    assert window.editing == "rule:1"
    shape = dict((label, key) for key, label, _tip, _on in window._guideposts("stage:shape"))
    window._on_guidepost("stage:shape", shape["Focus left"])
    assert gk.perspective.pose.face == "left"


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
