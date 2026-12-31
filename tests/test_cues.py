"""Cues drawn over the graph (D53): what lights up, and that the graph itself is left alone."""

import pytest
from graphkit_core.cues import Cue
from graphkit_core.guide import GuideError
from graphkit_core.model import Edge, Node
from test_guide import Window, result

from qt_graphkit._qt import QtCore, QtGui
from qt_graphkit.widgets import GuideDisplay
from qt_graphkit.widgets.cues import FAINT, STRONG

USERS = ["a", "b", "c"]
TWO = Cue("Two", ("node:a", "node:b"), True)
THREE = Cue("three", ("node:c",))


@pytest.fixture
def window(qtbot):
    w = Window()
    for part in (w.show_button, w.accept, w.rows):
        part.hide()
    qtbot.addWidget(w)
    w.show()
    qtbot.waitExposed(w)
    for n in ("part", *USERS, "gui"):
        w.graph.graph.add_node(Node(n, "Module", n))
    for n in USERS:
        w.graph.graph.add_edge(Edge(f"{n}>part", "USES", n, "part"))
    w.graph.graph.add_edge(Edge("a>gui", "USES", "a", "gui"))
    w.graph.graph.add_edge(Edge("part>gui", "USES", "part", "gui"))
    w.graph.sync.settle()
    w.graph.fit_all()
    d = w.guide_display = GuideDisplay(w)
    d.glide_ms = 0
    d.add_nodes(w.graph)
    d.cue_layer.fade_ms = 0
    d.guide.start("Modules")
    d.speaking_box.deaf_ms = 0
    d.speaking_box.buttons["Start"].click()
    yield w
    d.clear()


@pytest.fixture
def layer(window):
    return window.guide_display.cue_layer


def view_of(window):
    view = window.graph.sync.node_graph.viewer()
    return view.transform(), view.mapToScene(view.viewport().rect().center())


def the_graph(window):
    """All that the person has in the graph, and how it looks."""
    sync = window.graph.sync
    items = [
        (i.pos(), i.opacity(), i.zValue(), i.isSelected()) for i in sync.node_graph.scene().items()
    ]
    looks = (sync.highlighted, sync.overlay, window.graph.selected_ids())
    return items, looks, view_of(window), window.graph.grab().toImage()


def test_the_last_is_strong_and_those_before_stay_faint(window, layer):
    d = window.guide_display
    d.guide.point("node:part", "Part", "Two and three.", cues=[TWO, THREE])
    assert not layer.isVisible()
    d.show_cues([TWO])
    assert layer.isVisible() and layer.target == "part"
    assert layer.nodes == {"a": STRONG, "b": STRONG}
    assert layer.links == {"a>part": STRONG, "b>part": STRONG}  # not a's link to gui
    d.show_cues([TWO, THREE])
    assert layer.nodes == {"a": FAINT, "b": FAINT, "c": STRONG}
    assert layer.links == {"a>part": FAINT, "b>part": FAINT}


def test_the_graph_is_not_touched_and_is_as_before(window, layer, qtbot):
    d = window.guide_display
    window.graph.select(["gui"])
    window.graph.set_highlight(["b"])
    window.graph.properties_card.hide()
    before = the_graph(window)
    d.show_cues([TWO, THREE])
    during = the_graph(window)
    assert during[:3] == before[:3] and during[3] != before[3]
    d.show_cues([])
    assert not layer.isVisible() and the_graph(window) == before


def test_the_rest_steps_back_and_what_is_lit_does_not(window, layer):
    ground = window.graph.sync.node_graph.scene().background_color[0]

    def stands_out(node):
        r = window.graph.node_rect(node)
        at = (
            window.graph.sync.node_graph.viewer()
            .viewport()
            .mapTo(window.graph, r.center() + QtCore.QPoint(0, r.height() // 3))
        )
        return abs(QtGui.QColor(window.graph.grab().toImage().pixelColor(at)).red() - ground)

    was = {n: stands_out(n) for n in ("a", "c", "gui")}
    window.guide_display.show_cues([Cue("x", ("node:a",))])
    assert stands_out("a") == was["a"]
    assert stands_out("gui") < was["gui"] and stands_out("c") < was["c"]


def test_the_links_run_behind_the_other_nodes(window, layer):
    sync, d = window.graph.sync, window.guide_display
    path = sync.edge_path("a>part")
    c = sync.scene_node("c").view
    c.setPos(path.pointAtPercent(0.5) - c.boundingRect().center())

    def drawn():
        port = sync.node_graph.viewer().viewport()
        inner = window.graph.node_rect("c").adjusted(12, 12, -12, -12)
        at = QtCore.QRect(port.mapTo(window.graph, inner.topLeft()), inner.size())
        whole = window.graph.grab().toImage()
        return whole.copy(at), whole

    d._beside = "node:part"
    d.show_cues([Cue("x", ("node:a",))])
    without = drawn()
    d.show_cues([Cue("x", ("node:a",), True)])
    with_links = drawn()
    assert with_links[0] == without[0] and with_links[1] != without[1]


def test_it_comes_and_goes_with_the_callout(window, layer, qtbot):
    d = window.guide_display
    d.guide.talk.set_pace(2)
    d.guide.point("node:part", "Part", "Two, and three.", cues=[TWO, THREE])
    qtbot.waitUntil(lambda: layer.nodes.get("c") == STRONG, timeout=3000)
    d.guide.point("node:gui", "Gui")
    assert not layer.isVisible() and not layer.nodes


def test_a_fade_goes_on_from_where_it_is(window, layer, qtbot):
    layer.fade_ms = 60
    d = window.guide_display
    d.show_cues([TWO])
    assert layer._levels()[0]["a"] < STRONG
    d.show_cues([TWO, THREE])
    qtbot.waitUntil(lambda: layer._levels()[0] == {"a": FAINT, "b": FAINT, "c": STRONG})
    d.show_cues([])
    assert layer.isVisible()
    qtbot.waitUntil(lambda: not layer.isVisible())


def test_the_view_moves_only_if_nothing_of_the_cue_is_in_view(window, layer):
    sync, d = window.graph.sync, window.guide_display
    sync.animate_ms = 0
    scale = 2.0
    far = sync.scene_node("a").view.sceneBoundingRect().center() + QtCore.QPointF(0, 3000)
    sync.scene_node("c").view.setPos(far)
    sync._view_at(scale, sync.scene_node("a").view.sceneBoundingRect().center())
    was = view_of(window)
    d.show_cues([Cue("x", ("node:a", "node:c"))])  # one of them is
    assert view_of(window) == was
    d.show_cues([THREE])
    assert view_of(window) != was and view_of(window)[0].m11() == scale
    port = sync.node_graph.viewer().viewport().rect()
    assert port.contains(window.graph.node_rect("c"))
    was = view_of(window)
    d.show_cues([Cue("x", ("node:c",)), THREE])
    assert view_of(window) == was


def test_the_callout_covers_none_of_them_if_it_can_help_it(window):
    d = window.guide_display
    d.guide.point("node:part", "Part", "Two and three.", cues=[TWO, THREE])
    box = d.speaking_box.geometry()
    assert not any(box.intersects(d._rect(f"node:{n}")) for n in USERS)


def test_a_node_that_is_not_there_is_refused(window):
    with pytest.raises(GuideError, match="node:z"):
        window.guide_display.guide.point(
            "node:part", "Part", "Two.", cues=[Cue("Two", ("node:z",))]
        )
    assert result(window.guide_display.guide.point("node:part", "Part"))[0] == {"at": "node:part"}
