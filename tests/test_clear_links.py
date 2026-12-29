"""Clear links (D92): lines run through the gaps between nodes, on request (offscreen)."""

import random
import time

import pytest
from graphkit_core.model import (
    Edge,
    EdgeType,
    Graph,
    Node,
    NodeType,
    PortDirection,
    PortSpec,
    TypeRegistry,
)
from graphkit_core.model.layout import layered_layout
from graphkit_core.perspective import ViewSettings
from graphkit_core.sources import InMemorySource

from qt_graphkit._qt import QtCore, QtWidgets
from qt_graphkit.api import Graphkit
from qt_graphkit.view import ViewSync
from qt_graphkit.view.lines import GraphkitLine
from qt_graphkit.view.shapes import through

TYPES = TypeRegistry([NodeType("A")], [EdgeType("CALLS")])


def graph(links, names=None) -> Graph:
    g = Graph()
    for n in names or dict.fromkeys(n for link in links for n in link):
        g.add_node(Node(n, "A", n))
    for i, (a, b) in enumerate(links):
        g.add_edge(Edge(f"e{i}", "CALLS", a, b))
    return g


# a chain, links that skip its layers, one that goes back, and one to itself
SKIPS = [("a", "b"), ("b", "c"), ("c", "d"), ("a", "d"), ("a", "c"), ("d", "a"), ("b", "b")]
# a layer of thirty, which wraps in a room, and links on past it
WRAPS = [("hub", f"n{i}") for i in range(30)] + [("n0", "end"), ("hub", "end"), ("end", "hub")]


@pytest.fixture
def sync(qapp):
    return ViewSync(graph(SKIPS), TYPES)


def clear(sync, on=True) -> None:
    s = sync.settings
    sync.set_settings(ViewSettings(s.phase_ms, s.rank_gap, s.node_gap, s.detail, on))


def line(sync, a, b) -> GraphkitLine:
    edge = next(e.id for e in sync.graph.edges.values() if (e.source, e.target) == (a, b))
    return sync._pipe(*sync._edge_ports[edge])


def places(sync):
    return {m: (n.view.x(), n.view.y()) for m, n in sync._scene.items()}


def paths(sync):
    out = {}
    for eid, ports in sync._edge_ports.items():
        p = sync._pipe(*ports).path()
        out[eid] = [
            (p.elementAt(i).x, p.elementAt(i).y, p.elementAt(i).type)
            for i in range(p.elementCount())
        ]
    return out


def hidden(sync) -> list:
    """(edge, node) for each line whose drawn path runs through the inside of another's node."""
    boxes = {
        m: QtCore.QRectF(n.view.x(), n.view.y(), n.view.width, n.view.height).adjusted(1, 1, -1, -1)
        for m, n in sync._scene.items()
    }
    out = []
    for eid, ports in sync._edge_ports.items():
        edge, path = sync.graph.edges[eid], sync._pipe(*ports).path()
        long = path.length()
        dots = [path.pointAtPercent(path.percentAtLength(min(d, long))) for d in _steps(long)]
        around = path.boundingRect().adjusted(-1, -1, 1, 1)  # a flat one meets nothing
        for m, box in boxes.items():
            if m not in (edge.source, edge.target) and box.intersects(around):
                if any(box.contains(d) for d in dots):
                    out.append((edge.source, edge.target, m))
    return out


def _steps(long, step=2.0):
    return [i * step for i in range(int(long / step) + 2)]


def test_off_is_the_layered_layout_and_todays_paths(sync):
    sizes = sync.node_sizes()
    edges = [(e.source, e.target) for e in sync.graph.edges.values()]
    there = layered_layout(sizes, edges, sizes.__getitem__, sync.rank_gap, sync.node_gap)
    assert not sync.settings.clear_links and places(sync) == there
    before = paths(sync)
    assert not any(line(sync, *link).on_route for link in SKIPS)
    clear(sync)
    assert paths(sync) != before
    clear(sync, False)
    assert places(sync) == there and paths(sync) == before
    assert not any(line(sync, *link).route for link in SKIPS)


def test_on_no_line_runs_behind_a_node(sync):
    assert hidden(sync)  # what the request is for
    clear(sync)
    assert not hidden(sync)
    assert all(line(sync, *link).on_route for link in SKIPS)


def test_a_layer_that_wraps_hides_no_line_either(qapp):
    sync = ViewSync(graph(WRAPS), TYPES)
    viewer = sync.node_graph.viewer()
    viewer.resize(900, 600)
    viewer.show()
    try:
        clear(sync)
        middle = [sync._scene[f"n{i}"].view.x() for i in range(30)]
        assert len(set(middle)) > 1  # it did wrap
        assert not hidden(sync) and line(sync, "end", "hub").on_route
    finally:
        viewer.hide()


def test_many_graphs_hide_no_line(qapp):
    rng = random.Random(5)
    plain = 0
    for _ in range(25):
        names = [f"n{i}" * rng.randint(1, 6) for i in range(rng.randint(4, 16))]
        links = {(rng.choice(names), rng.choice(names)) for _ in range(rng.randint(3, 26))}
        sync = ViewSync(graph(sorted(links), names), TYPES)
        plain += len(hidden(sync))
        clear(sync)
        assert not hidden(sync)
    assert plain


def test_a_line_lets_go_when_its_node_moves(sync):
    clear(sync)
    p, other = line(sync, "a", "d"), line(sync, "b", "c")
    x, y = places(sync)["d"]
    sync.scene_node("d").view.setPos(x + 40, y + 200)
    assert not p.on_route and other.on_route
    today = [p.path().elementAt(i).type for i in range(p.path().elementCount())]
    clear(sync, False)
    q = line(sync, "a", "d").path()
    assert today == [q.elementAt(i).type for i in range(q.elementCount())]  # the curve it was
    clear(sync)
    assert p.on_route  # the next layout gives it a way again


def test_a_line_lets_go_when_its_node_changes_size(sync):
    clear(sync)
    p, item = line(sync, "a", "d"), sync.scene_node("d").view
    assert p.on_route
    item.set_form("dot", ())
    item.draw_node()
    p.draw_path(p.input_port, p.output_port)
    assert not p.on_route
    sync.layout()
    assert p.on_route and not hidden(sync)


def test_the_hosts_places_take_over(sync):
    clear(sync)
    sync.place_centres({m: (i * 300.0, 0.0) for i, m in enumerate("abcd")})
    assert not any(line(sync, *link).route for link in SKIPS)
    sync.place_centres(None)
    assert all(line(sync, *link).on_route for link in SKIPS)


def test_a_glide_ends_with_the_lines_on_their_way(sync):
    sync.phase_ms = (0, 60, 0)
    sync.animate_ms = 60
    sync.node_gap = 90.0  # so that the nodes have somewhere to go
    clear(sync)
    p = line(sync, "a", "d")
    assert not p.on_route  # on the way: as ever
    for _ in range(100):
        if p.on_route:
            break
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)
    assert all(line(sync, *link).on_route for link in SKIPS) and not hidden(sync)
    clear(sync, False)
    clear(sync)
    sync.settle()  # at once, mid-glide
    assert all(line(sync, *link).on_route for link in SKIPS)


def test_lines_that_share_a_course_run_apart(qapp):
    into, out = PortDirection.IN, PortDirection.OUT
    ports = (PortSpec("in", into), PortSpec("calls", out), PortSpec("uses", out))
    types = TypeRegistry([NodeType("A", ports=ports)], [EdgeType("CALLS")])
    g = graph([("a", "b"), ("b", "c")])
    g.add_edge(Edge("e2", "CALLS", "a", "c", source_port="calls"))
    g.add_edge(Edge("u", "CALLS", "a", "c", source_port="uses"))
    sync = ViewSync(g, types)
    clear(sync)
    p, q = line(sync, "a", "c"), sync._pipe(*sync._edge_ports["u"])
    assert p is not q and p.on_route and q.on_route
    apart = p.path().pointAtPercent(0.5).y() - q.path().pointAtPercent(0.5).y()
    assert 2 <= abs(apart) <= 10 and not hidden(sync)


def test_hover_selection_label_and_picking_on_a_way(sync):
    clear(sync)
    p = line(sync, "a", "d")
    middle = p.path().pointAtPercent(0.5)
    assert p.shape().contains(middle)
    b = sync.scene_node("b").view
    assert not p.shape().contains(b.mapToScene(b.boundingRect().center()))
    p.set_label("x", True)
    assert (p.graphkit_label.pos() - middle).manhattanLength() < 1e-6
    before = p.path()
    p.activate()
    p.reset()
    p.setSelected(True)
    p.highlight()
    p.reset()
    assert p.path() == before and p.on_route


def test_the_arrow_points_where_the_edge_leads(sync):
    def turned(p):
        return p._dir_pointer.rotation() % 360

    ahead = line(sync, "a", "b")  # level, on and off
    today = turned(ahead)
    clear(sync)
    assert ahead.on_route and turned(ahead) == pytest.approx(today)
    for link in SKIPS:  # each at the end of its line, on it, short of the port
        p = line(sync, *link)
        path, at = p.path(), p._dir_pointer.pos()
        assert 8 <= (path.pointAtPercent(1) - at).manhattanLength() <= 40
        assert p.shape().contains(at)
        assert abs((turned(p) - today + 180) % 360 - 180) < 91  # into the left side


def test_a_click_picks_the_line_and_not_what_it_goes_round(sync):
    viewer = sync.node_graph.viewer()
    viewer.resize(1200, 500)
    viewer.show()
    try:
        clear(sync)
        sync.settle()
        pick, back = viewer._graphkit_edge_pick, line(sync, "d", "a")
        at = back.path().pointAtPercent(0.5)
        assert pick.item_at(viewer.mapFromScene(at)) is back
        beside = QtCore.QPointF(at.x(), at.y() + 22 / viewer.transform().m11())
        assert pick.item_at(viewer.mapFromScene(beside)) is not back
    finally:
        viewer.hide()


def test_outlines_with_a_side_of_their_own_are_drawn_as_ever(sync):
    clear(sync)
    for node in sync._scene.values():
        node.view.set_presentation("box", "", ())
    sync.layout()
    p, d = line(sync, "a", "d"), sync.scene_node("d").view
    assert p.on_route and not hidden(sync)
    end = p.path().pointAtPercent(1)
    assert end.x() == pytest.approx(d.x(), abs=1)
    d.set_entry("top")
    assert not p.on_route and p.path().pointAtPercent(1).y() == pytest.approx(d.y(), abs=1)
    d.set_entry("facing")
    assert p.on_route


def test_ports_on_top_and_bottom_are_drawn_as_ever(qapp):
    types = TypeRegistry([NodeType("A", style={"port_sides": "top-bottom"})], [EdgeType("CALLS")])
    sync = ViewSync(graph(SKIPS), types)
    before = paths(sync)
    clear(sync)
    assert not any(line(sync, *link).on_route for link in SKIPS)
    assert [len(p) for p in paths(sync).values()] == [len(p) for p in before.values()]


def test_a_text_viewers_line_has_a_way_too(sync):
    clear(sync)
    sync.show_text("a", "some words\n\nand more", "a", 12)
    assert sync._pipe(*sync._viewer_pipe["a"]).on_route
    assert not hidden(sync)
    sync.hide_text(["a"])
    assert not hidden(sync)


def test_a_corner_never_cuts_into_what_a_level_piece_runs_beside():
    """Between x 100 and 200 the line runs level at 50; there it must not leave that height."""
    for y0, y1 in ((0, 300), (300, 0), (0, 0), (49, 51)):
        for xs in ((0, 100, 200, 300), (90, 100, 200, 203)):
            a, b, c, d = xs
            path = through([(a, y0), (b, 50), (c, 50), (d, y1)])
            dots = [path.pointAtPercent(i / 2000) for i in range(2001)]
            assert all(abs(p.y() - 50) < 1e-6 for p in dots if 100 <= p.x() <= 200)
            assert all(dots[i].x() <= dots[i + 1].x() + 1e-9 for i in range(2000))
            assert (dots[0].x(), dots[-1].x()) == (a, d)


def test_the_switch_leaves_no_step_and_no_tuning(qapp):
    gk = Graphkit(source=InMemorySource(graph(SKIPS)))
    gk.widget.sync.animate_ms = 0
    gk.show(*"abcd")
    steps, told = len(gk.trail), []
    gk.on_backstage(lambda: told.append(gk.backstage.settings.clear_links))
    assert gk.clear_links() is False
    assert gk.clear_links(True) is True and gk.clear_links(True) is True
    assert told == [True]  # told once, and what the backstage shows is the new value
    assert len(gk.trail) == steps and not gk.tunings
    assert line(gk.widget.sync, "a", "d").on_route


def test_it_is_told_when_the_layered_layout_places_the_nodes_no_more(qapp):
    gk, told = Graphkit(source=InMemorySource(graph(SKIPS))), []
    gk.widget.sync.animate_ms = 0
    gk.show(*"abcd")
    gk.widget.layered_changed.connect(told.append)
    gk.use(
        {"name": "p", "rules": [], "pose": {"focus": "b", "face": "top", "gap": 200}}, fetch=False
    )
    assert told == [False] and not gk.layered
    gk.use(None)
    gk.widget.place_centres({m: (i * 300.0, 0.0) for i, m in enumerate("abcd")})
    gk.widget.place_centres(None)
    assert told == [False, True, False, True] and gk.layered


def test_a_host_chooses_the_free_side_by_what_is_being_fitted(sync):
    """Not by what stood there before (D93)."""
    asked = []
    sync.fit_sides = lambda: (asked.append(QtCore.QRectF(sync.fitting)), (0, 0))[1]
    tall = QtCore.QRectF(0, 0, 10, 900)
    sync._fit_target(tall)
    assert asked and all(rect == tall for rect in asked)
