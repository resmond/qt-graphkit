"""Composite rules drawn (D65): outlines, lines between them, notes and words by zoom, the
repeat form with rows opened in place, and rule sets chosen through the session."""

import pytest
from graphkit_core.model import Edge, EdgeType, Graph, Node, NodeType, TypeRegistry
from graphkit_core.perspective import parse

from qt_graphkit._qt import QtCore, QtGui, QtWidgets
from qt_graphkit.api import Graphkit, InMemorySource
from qt_graphkit.view import ViewSync

TYPES = TypeRegistry(
    [NodeType("Start"), NodeType("Decision"), NodeType("Raise"), NodeType("Step")],
    [EdgeType(t, style={"label": "always"}) for t in ("then", "yes", "no")],
)


def flow() -> Graph:
    """start -> two guards (each raising on yes) -> a step that writes."""
    g = Graph()
    g.add_node(Node("s", "Start", "f()", {"column": 0, "row": 0, "note": "def f("}))
    for k, (name, row) in enumerate((("no title?", 1), ("no type?", 2))):
        g.add_node(Node(f"d{k}", "Decision", name, {"column": 0, "row": row, "note": f"if {k}:"}))
        g.add_node(
            Node(f"r{k}", "Raise", f"raise E{k}", {"column": 1, "row": row, "note": f"E{k}"})
        )
        g.add_edge(Edge(f"d{k}-yes", "yes", f"d{k}", f"r{k}"))
    g.add_node(Node("w", "Step", "write it", {"column": 0, "row": 3, "calls": ["write"]}))
    g.add_edge(Edge("s-then", "then", "s", "d0"))
    g.add_edge(Edge("d0-no", "no", "d0", "d1"))
    g.add_edge(Edge("d1-no", "no", "d1", "w"))
    return g


PERSPECTIVE = {
    "name": "flow",
    "arrangement": {
        "x": {"measure": "column", "unit": 1},
        "y": {"measure": "row", "unit": 1},
        "spacing": {"x": 340, "y": 130},
        "room": True,
    },
    "camera": {"viewpoint": "face-xy", "target": "all"},
    "rules": [
        {"match": {"type": "Decision"}, "outline": "diamond", "note": "note"},
        {"match": {"type": ["Start", "Raise"]}, "outline": "pill", "note": "note"},
        {"match": {"type": "Step"}, "outline": "box"},
    ],
    "rule_sets": [
        {"name": "as-written", "title": "As written", "applies_to": ["Start"]},
        {
            "name": "checks",
            "title": "Check, then do",
            "intent": "what it refuses first",
            "applies_to": ["Decision", "Raise"],
            "compose": ["guards"],
        },
        {"name": "never", "applies_to": ["Handler"]},
    ],
    "compose": [
        {
            "name": "guards",
            "match": {"pattern": "guard"},
            "gather": {"how": "leading-run", "min": 2},
            "present": {
                "form": "repeat",
                "label": "Checks",
                "mark": "raise",
                "place": {"column": "first", "row": "mean"},
            },
        }
    ],
}


@pytest.fixture
def gk(qapp):
    g = Graphkit(source=InMemorySource(flow(), TYPES))
    g.widget.resize(900, 700)
    g.show(*flow().nodes, depth=0)
    g.use(PERSPECTIVE, fetch=False)
    return g


def item(gk, node_id):
    return gk.widget.sync.scene_node(node_id).view


def test_outlines_from_the_channel(gk):
    d, r, w = item(gk, "d0"), item(gk, "r0"), item(gk, "w")
    assert (d.graphkit_outline, r.graphkit_outline, w.graphkit_outline) == (
        "diamond",
        "pill",
        "box",
    )
    assert d.drawn_own and not d._text_item.isVisible()
    # a diamond holds its name: wider than a box with the same name would be
    assert d.width > QtGui.QFontMetricsF(d._text_item.font()).horizontalAdvance("no title?") * 1.5
    # a click counts inside the outline only
    centre = QtCore.QPointF(d.width / 2, d.height / 2)
    assert d.shape().contains(centre) and not d.shape().contains(QtCore.QPointF(2, 2))


def test_a_line_leaves_the_facing_side_and_ends_at_the_outline(gk):
    sync = gk.widget.sync
    line = sync._pipe(*sync._edge_ports["d0-yes"])  # the raise stands to the right
    d, r = item(gk, "d0"), item(gk, "r0")
    start, end = line.path().pointAtPercent(0), line.path().pointAtPercent(1)
    assert start.x() == pytest.approx(d.sceneBoundingRect().right(), abs=1.5)
    assert start.y() == pytest.approx(d.sceneBoundingRect().center().y(), abs=1.5)
    assert end.x() == pytest.approx(r.sceneBoundingRect().left(), abs=1.5)
    below = sync._pipe(*sync._edge_ports["d0-no"])  # the next guard stands below
    assert below.path().pointAtPercent(0).y() == pytest.approx(
        d.sceneBoundingRect().bottom(), abs=1.5
    )


def entries() -> Graph:
    """A decision with a step above it, one beside it, one below that loops back, and a trace
    point to its left whose line points at it (``at``)."""
    g = Graph()
    g.add_node(Node("d", "Decision", "ok?", {"column": 0, "row": 1}))
    for nid, column, row in (("a", 0, 0), ("s", 1, 1), ("b", 0, 2)):
        g.add_node(Node(nid, "Step", f"step {nid}", {"column": column, "row": row}))
        g.add_edge(Edge(f"{nid}-d", "then", nid, "d"))
    g.add_node(Node("t", "Step", "trace", {"column": -1, "row": 1}))
    g.add_edge(Edge("t-d", "at", "t", "d"))
    return g


@pytest.fixture
def entered(qapp):
    types = TypeRegistry(
        TYPES.node_types,
        [EdgeType(t) for t in ("then", "at")],
    )
    g = Graphkit(source=InMemorySource(entries(), types))
    g.widget.resize(900, 700)
    g.show(*entries().nodes, depth=0)
    rules = [
        {"match": {"type": "Decision"}, "outline": "diamond", "entry": "top"},
        {"match": {"type": "Step"}, "outline": "box"},
        {"match": {"edge": "at"}, "attach": "facing"},
    ]
    g.use({**PERSPECTIVE, "rules": rules, "rule_sets": [], "compose": []}, fetch=False)
    return g


def line_of(gk, edge_id):
    sync = gk.widget.sync
    return sync._pipe(*sync._edge_ports[edge_id])


def test_a_decision_is_entered_at_its_top_from_any_side(entered):
    d = item(entered, "d")
    assert d.graphkit_entry == "top"
    top = d.mapToScene(QtCore.QPointF(d.width / 2, 0))
    inside = d.mapToScene(d.shape())
    for edge in ("a-d", "s-d", "b-d"):  # from above, from the right, from below
        line = line_of(entered, edge)
        end = line.path().pointAtPercent(1)
        assert end.x() == pytest.approx(top.x(), abs=1.5), edge
        assert end.y() == pytest.approx(top.y(), abs=1.5), edge
        assert line.path().angleAtPercent(1) == pytest.approx(270, abs=2), edge  # downwards
        assert line._dir_pointer.rotation() == pytest.approx(180), edge
        # it swings round the diamond rather than cutting through it
        crossing = [k for k in range(1, 95) if inside.contains(line.path().pointAtPercent(k / 100))]
        assert not crossing, edge


def test_a_note_line_keeps_the_facing_side(entered):
    d = item(entered, "d")
    end = line_of(entered, "t-d").path().pointAtPercent(1)
    left = d.mapToScene(QtCore.QPointF(0, d.height / 2))
    assert end.x() == pytest.approx(left.x(), abs=1.5)
    assert end.y() == pytest.approx(left.y(), abs=1.5)


def side_step() -> Graph:
    """A decision whose yes goes to a step at its side, which goes on to the next decision."""
    g = Graph()
    g.add_node(Node("p", "Decision", "private?", {"column": 0, "row": 0}))
    g.add_node(Node("s", "Step", "ensure it", {"column": 1, "row": 0.5}))
    g.add_node(Node("q", "Decision", "bytes?", {"column": 0, "row": 1}))
    g.add_edge(Edge("p-s", "then", "p", "s"))
    g.add_edge(Edge("s-q", "then", "s", "q"))
    g.add_edge(Edge("p-q", "then", "p", "q"))
    return g


def test_a_step_takes_its_path_in_at_the_top_and_out_at_the_bottom(qapp):
    types = TypeRegistry(TYPES.node_types, [EdgeType("then")])
    g = Graphkit(source=InMemorySource(side_step(), types))
    g.widget.resize(900, 700)
    g.show(*side_step().nodes, depth=0)
    rules = [
        {"match": {"type": "Decision"}, "outline": "diamond", "entry": "top"},
        {"match": {"type": "Step"}, "outline": "box", "entry": "top", "exit": "bottom"},
    ]
    g.use({**PERSPECTIVE, "rules": rules, "rule_sets": [], "compose": []}, fetch=False)
    s, q = item(g, "s"), item(g, "q")
    assert (s.graphkit_entry, s.graphkit_exit) == ("top", "bottom")
    into, out = line_of(g, "p-s").path(), line_of(g, "s-q").path()
    top = s.mapToScene(QtCore.QPointF(s.width / 2, 0))
    bottom = s.mapToScene(QtCore.QPointF(s.width / 2, s.height))
    assert into.pointAtPercent(1).x() == pytest.approx(top.x(), abs=1.5)
    assert into.pointAtPercent(1).y() == pytest.approx(top.y(), abs=1.5)
    assert out.pointAtPercent(0).x() == pytest.approx(bottom.x(), abs=1.5)
    assert out.pointAtPercent(0).y() == pytest.approx(bottom.y(), abs=1.5)
    assert out.angleAtPercent(0) == pytest.approx(270, abs=2)  # it leaves downwards
    # the layout puts what follows below the step's bottom: the path reads downward
    assert q.sceneBoundingRect().top() > s.sceneBoundingRect().bottom()
    for k in range(0, 101, 5):  # no hook back up: it only ever goes down
        assert out.pointAtPercent(k / 100).y() >= bottom.y() - 0.5


def zoom(gk, scale):
    viewer = gk.widget.sync.node_graph.viewer()
    viewer.setTransform(QtGui.QTransform.fromScale(scale, scale))


def test_notes_and_words_by_zoom(gk):
    d = item(gk, "d0")
    assert d.graphkit_note == "if 0:" and d.note_item is not None
    assert item(gk, "w").note_item is None  # no note channel for steps
    zoom(gk, 1.0)
    assert not d.note_item.shown()
    zoom(gk, 1.6)
    assert d.note_item.shown()
    zoom(gk, 1.0)
    gk.select("d0")
    assert d.note_item.shown()
    gk.select()
    sync = gk.widget.sync
    label = sync._pipe(*sync._edge_ports["d0-yes"]).graphkit_label
    assert label is not None and label.always
    zoom(gk, 0.7)
    assert label.shown()
    zoom(gk, 0.5)
    assert not label.shown()  # too far out: the words go, even those always shown


def test_rule_sets_offered_and_chosen(gk):
    assert [s.name for s in gk.rule_sets()] == ["as-written", "checks"]
    out = gk.show_rule_set("checks")
    assert [a.rule for a in out.applied] == ["guards"] and out.near == ()
    assert set(gk.graph.nodes) == {"s", "guards:d0", "w"}
    assert set(gk.facts.nodes) == set(flow().nodes)  # the facts are kept whole
    box = item(gk, "guards:d0")
    assert box.graphkit_form == "repeat" and [r.text for r in box.graphkit_rows] == [
        "no title?",
        "no type?",
    ]
    assert gk.perspective.chosen == "checks"
    assert gk.trail.steps[-1].op == "rule_set"
    gk.show_rule_set("as-written")
    assert set(gk.graph.nodes) == set(flow().nodes) and gk.facts is gk.graph
    gk.show_rule_set("checks")
    gk.use(PERSPECTIVE, fetch=False)  # another perspective: the facts come back
    assert set(gk.graph.nodes) == set(flow().nodes)


def test_a_row_opens_in_place_and_the_layout_makes_room(gk):
    heard = []
    gk.on_rule_set(heard.append)
    gk.show_rule_set("checks")
    assert len(heard) == 1
    box, below = item(gk, "guards:d0"), item(gk, "w")
    h0, gap0 = box.height, below.pos().y() - (box.pos().y() + box.height)
    box.toggle_row(1)
    assert box.open_rows == {1} and box.height > h0
    gap = below.pos().y() - (box.pos().y() + box.height)
    assert gap >= 17  # what is below moved down, not covered
    box.toggle_row(1)
    assert box.open_rows == frozenset() and box.height == h0
    assert below.pos().y() - (box.pos().y() + box.height) == pytest.approx(gap0)


def still(qtbot, viewer, box) -> None:
    """Wait until the view and the box have stood still for 600 ms: fits and glides are
    animated, and a glide may start a few hundred ms after it is asked for."""
    last, same = None, 0
    for _ in range(100):
        qtbot.wait(100)
        now = (viewer.transform().m11(), viewer.mapFromScene(box.scenePos()))
        same = same + 1 if now == last else 0
        if same >= 6:
            return
        last = now


def test_a_click_on_a_row_opens_it(gk, qtbot):
    gk.show_rule_set("checks")
    gk.widget.show()
    qtbot.waitExposed(gk.widget)
    box = item(gk, "guards:d0")
    viewer = gk.widget.sync.node_graph.viewer()
    still(qtbot, viewer, box)
    gk.frame("guards:d0")
    still(qtbot, viewer, box)
    band = box._repeat().bands[0]
    at = viewer.mapFromScene(box.mapToScene(QtCore.QPointF(60, band.y + band.height / 2)))
    heard = []
    gk.on_row(lambda *got: heard.append(got))
    qtbot.mouseClick(viewer.viewport(), QtCore.Qt.MouseButton.LeftButton, pos=at)
    assert box.open_rows == {0}
    assert heard == [("guards:d0", 0, ["d0"])]  # the row and the nodes it stands for (D66)


def test_a_sync_without_outlines_draws_as_before(qapp):
    sync = ViewSync(flow(), TYPES, auto_layout=False)
    d = sync.scene_node("d0").view
    assert d.graphkit_outline is None and not d.drawn_own and d._text_item.isVisible()
    p = parse({"name": "x", "rules": [{"match": {"type": "Decision"}, "outline": "hexagon"}]})
    sync.set_perspective(p)
    assert d.drawn_own and d.outline().contains(QtCore.QPointF(d.width / 2, d.height / 2))


def test_a_fold_refits_the_view_until_the_person_takes_the_camera(gk, qtbot):
    sync = gk.widget.sync
    sync.animate_ms = 0  # no glides: each step lands at once
    gk.widget.show()
    qtbot.waitExposed(gk.widget)
    viewer = sync.node_graph.viewer()

    def fitted() -> bool:
        scale, _ = sync._fit_target(sync._shown_rect())
        return viewer.transform().m11() == pytest.approx(scale, rel=1e-3)

    gk.fit_all()
    assert sync.follows and fitted()
    gk.show_rule_set("checks")  # the guards fold into one box: the view fits again
    assert "guards:d0" in gk.graph.nodes and fitted()
    # a person's zoom (the wheel) takes the camera; the next fold leaves it where it is
    wheel = QtGui.QWheelEvent(
        QtCore.QPointF(200, 200),
        viewer.mapToGlobal(QtCore.QPoint(200, 200)).toPointF(),
        QtCore.QPoint(0, 0),
        QtCore.QPoint(0, 240),
        QtCore.Qt.MouseButton.NoButton,
        QtCore.Qt.KeyboardModifier.NoModifier,
        QtCore.Qt.ScrollPhase.NoScrollPhase,
        False,
    )
    QtWidgets.QApplication.sendEvent(viewer.viewport(), wheel)
    assert sync.live.situation.camera_taken and not sync.follows
    kept = viewer.transform().m11()
    gk.show_rule_set("as-written")
    assert viewer.transform().m11() == kept and not fitted()
    gk.fit_all()  # a fit asked for: the view follows again
    assert sync.follows and fitted()
    assert gk.follow_changes(False) is False  # Follow changes off: no reflow, no follow
    assert not sync.follows and not sync._sized
    assert gk.follow_changes() is False and gk.follow_changes(True)
