"""Perspectives drawn on NodeGraphQt (D25, steps 1-3): forms, tiers and depth, arrangement."""

import pytest
from graphkit_core.model import Edge, EdgeType, Graph, Node, NodeType, TypeRegistry
from graphkit_core.perspective import PerspectiveError, parse

from qt_graphkit._qt import QtCore
from qt_graphkit.api import Graphkit, InMemorySource
from qt_graphkit.view import ViewSync
from qt_graphkit.view.items import DOT
from qt_graphkit.view.lines import PIPE_STYLE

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


# ---- step 2: interest tiers and depth ------------------------------------------------------
TIERED = {
    "name": "tiers",
    "interest": {"follow": ["CONTAINS", "INHERITS"], "context": 0},
    "rules": [
        {"match": {"tier": "background"}, "opacity": 0.4, "scale": 0.5, "desaturate": 1.0},
    ],
}


def test_depth_scale_and_desaturation_follow_the_focus(graph):
    sync = ViewSync(graph, TYPES, auto_layout=False)
    sync.set_perspective(parse(TIERED).bind())
    pad, ext = sync.scene_node("pad").view, sync.scene_node("extrude").view
    assert sync.looks.focus == () and pad.opacity() == 1.0  # no focus: nothing pushed back
    sync.select(["pad"])
    assert sync.looks.focus == ("pad",)
    assert pad.zValue() > ext.zValue()  # focus in front (and selected)
    assert ext.opacity() == pytest.approx(0.4) and ext.scale() == pytest.approx(0.5)
    r, g, b, _ = sync.scene_node("extrude").get_property("color")
    assert r == g == b  # "#3a7" fully desaturated: grey
    sync.select(["extrude"])  # the focus moves: extrude comes forward
    assert ext.opacity() == 1.0 and ext.scale() == 1.0 and ext.zValue() > pad.zValue()
    r, g, b, _ = sync.scene_node("extrude").get_property("color")
    assert (r, g, b) == (0x33, 0xAA, 0x77)


def test_depth_orders_unselected_nodes(graph):
    sync = ViewSync(graph, TYPES, auto_layout=False)
    p = dict(TIERED, interest={"focus": ["pad"], "context": 0})
    sync.set_perspective(parse(p).bind())
    pad, ext = sync.scene_node("pad").view, sync.scene_node("extrude").view
    assert not pad.isSelected() and pad.zValue() > ext.zValue()
    sync.select(["extrude"])  # selected stays on top whatever its depth
    assert ext.zValue() > pad.zValue()


def test_changes_glide(graph, qtbot):
    sync = ViewSync(graph, TYPES, auto_layout=False, animate_ms=120)
    sync.settle()  # what the graph held has faded in
    p = dict(TIERED, interest={"focus": ["pad"], "context": 0})
    sync.set_perspective(parse(p).bind())
    ext = sync.scene_node("extrude").view
    assert ext.opacity() > 0.4  # still on its way
    qtbot.waitUntil(lambda: ext.opacity() == pytest.approx(0.4), timeout=2000)
    assert ext.scale() == pytest.approx(0.5)


# ---- step 3: arrangement and camera ----------------------------------------------------
ARRANGED = {
    "name": "planes",
    "interest": {"focus": ["pad"]},
    "arrangement": {"x": {"rank": "INHERITS"}, "z": {"rank": "CONTAINS"}},
    "camera": {"viewpoint": "face-xy", "target": "all"},
}


def centre(view):
    return view.xy_pos[0] + view.width / 2, view.xy_pos[1] + view.height / 2


def test_arranged_positions_are_projected(graph):
    sync = ViewSync(graph, TYPES)
    looks = sync.set_perspective(parse(ARRANGED).bind())
    assert looks.arranged and sync.camera.viewpoint == "face-xy"
    for mid in ("pad", "extrude", "exec"):
        x, y = centre(sync.scene_node(mid).view)
        px, py, _ = looks.nodes[mid].position
        assert (x, y) == pytest.approx((px, py))  # face-on to x-y: world x, y
    # pad and exec share x (exec only along z): different slots, no overlap face-on
    assert centre(sync.scene_node("pad").view) != centre(sync.scene_node("exec").view)


def test_pivot_turns_the_view(graph, qtbot):
    sync = ViewSync(graph, TYPES, animate_ms=0)
    looks = sync.set_perspective(parse(ARRANGED).bind())
    assert sync.set_camera(sync.camera.pivot(yaw=90))  # at once: animate_ms 0
    tx, _, tz = looks.target
    for mid in ("pad", "exec"):
        x, _ = centre(sync.scene_node(mid).view)
        assert x == pytest.approx(tx + looks.nodes[mid].position[2] - tz)  # z across
    exec_ = sync.scene_node("exec").view
    sync.animate_ms = 40
    sync.set_camera(sync.camera.pivot(yaw=-90))
    qtbot.waitUntil(lambda: sync._pivot.state() == sync._pivot.State.Stopped, timeout=2000)
    assert centre(exec_)[0] == pytest.approx(looks.nodes["exec"].position[0])
    assert sync.scene_node("exec").pos() == pytest.approx(exec_.xy_pos)  # committed


def test_gk_viewpoints(graph, qtbot):
    gk = Graphkit(source=InMemorySource(graph))
    qtbot.addWidget(gk.widget)
    gk.show("pad")
    assert gk.viewpoint("face-zy") is False  # nothing arranged yet
    gk.use({**ARRANGED, "camera": {"viewpoint": "oblique", "projection": "perspective"}})
    assert gk.camera.viewpoint == "oblique"
    gk.widget.sync.animate_ms = 0
    assert gk.viewpoint("face-zy") and gk.camera.viewpoint == "face-zy"
    gk.pivot(yaw=-90)
    assert gk.camera.viewpoint == "face-xy"
    with pytest.raises(ValueError, match="viewpoint is one of"):
        gk.viewpoint("below")
    gk.use(None)
    assert gk.camera is None


# ---- step 4: the trail, going back, saving ----------------------------------------------
def test_trail_back_and_save(graph, qtbot, tmp_path):
    from graphkit_core.perspective import PerspectiveStore

    gk = Graphkit(source=InMemorySource(graph))
    qtbot.addWidget(gk.widget)
    gk.widget.sync.animate_ms = 0
    gk.show("pad", depth=1)
    gk.select("pad")
    gk.use(ARRANGED)
    gk.viewpoint("face-zy")
    gk.pivot(yaw=-45)
    assert [s.op for s in gk.trail.steps] == ["show", "select", "use", "viewpoint", "pivot"]
    assert gk.trail.steps[-1].perspective["camera"] == {"yaw": 45.0, "pitch": 0.0, "target": "all"}
    gk.select("exec")
    gk.back(2)  # before the pivot: face-zy, pad selected
    assert gk.camera.viewpoint == "face-zy" and gk.selected == ["pad"]
    assert len(gk.trail) == 4 and len(gk.graph) == 3  # nothing fetched or dropped
    with pytest.raises(RuntimeError, match="gk.perspectives is not set"):
        gk.save("x")
    gk.perspectives = PerspectiveStore(tmp_path)
    path = gk.save("Planes, turned", tags=["test"])
    assert path.name == "planes-turned.toml" and "face-zy" in path.read_text()
    gk.use(None)
    gk.use("planes-turned")  # a saved perspective by name
    assert gk.perspective.tags == ("test",) and gk.camera.viewpoint == "face-zy"
    gk.back(4)  # past both uses, the turn and the first use: after the select
    assert gk.perspective is None and len(gk.trail) == 2


def kept_view(qtbot, graph, tmp_path):
    from graphkit_core.perspective import PerspectiveStore

    gk = Graphkit(source=InMemorySource(graph, name="demo"), types=TYPES)
    qtbot.addWidget(gk.widget)
    gk.widget.sync.animate_ms = 0
    gk.perspectives = PerspectiveStore(tmp_path)
    return gk


def test_a_view_is_kept_with_its_nodes_and_no_perspective_in_use(graph, qtbot, tmp_path):
    gk = kept_view(qtbot, graph, tmp_path)
    with pytest.raises(RuntimeError, match="nothing is shown"):
        gk.save("Mine", nodes=True)
    gk.show("pad", "exec")
    gk.widget.sync.scene_node("pad").set_pos(900, 700)  # moved by hand
    gk.save("Mine", tags=["test"], nodes=True, source="demo")
    assert gk.perspective.name == "Mine" and gk.widget.sync.plain
    assert gk.widget.sync.scene_node("pad").pos() == [900, 700]  # saving moves nothing
    gk.use(None)
    gk.show("extrude")
    gk.use("mine")
    assert set(gk.graph.nodes) == {"pad", "exec"} and gk.perspective.tags == ("test",)


def test_a_kept_view_keeps_the_look_and_says_which_nodes_are_gone(graph, qtbot, tmp_path):
    gk = kept_view(qtbot, graph, tmp_path)
    gk.show("pad", "exec")
    gk.use(ARRANGED)
    gk.viewpoint("face-zy")
    gk.save("Planes", nodes=True, source="demo")
    gk.use(None)
    less = Graph()
    less.add_node(graph.node("pad"))
    gk.open(InMemorySource(less, name="less"))
    gk.use("planes")
    assert list(gk.graph.nodes) == ["pad"] and gk.camera.viewpoint == "face-zy"
    assert "1 of its 2 nodes are not here now" in gk.widget.status.text()
    other = Graph()
    other.add_node(Node("x", "Class", "X"))
    gk.open(InMemorySource(other, name="other"))
    gk.show("x")
    with pytest.raises(PerspectiveError, match="none of its 2 nodes are here .they were kept from"):
        gk.use("planes")
    assert list(gk.graph.nodes) == ["x"]  # what was shown stays


def test_a_perspective_that_shows_what_its_lenses_bring_keeps_them(graph, qtbot, tmp_path):
    gk = kept_view(qtbot, graph, tmp_path)
    gk.lens_members(lambda names: {n: ["pad", "extrude"] for n in names})
    gk.use({"name": "hot", "selection": {"lenses": ["hot"]}, "rules": P["rules"][:1]})
    assert gk.keeping().selection.lenses == ("hot",)  # as brought: they may bring more later
    gk.hide("extrude")
    assert gk.keeping("demo").selection.nodes == ("pad",)  # changed by hand: just these


def test_the_chosen_rule_set_is_kept_and_comes_back(graph, qtbot, tmp_path):
    gk = kept_view(qtbot, graph, tmp_path)
    gk.show("pad", "exec")
    rule = {"match": {"type": "Class"}, "form": "card"}
    sets = [{"name": "cards", "title": "Cards", "rules": [rule]}]
    gk.use({"name": "sets", "rule_sets": sets})
    gk.show_rule_set("cards")
    gk.save("Cards", nodes=True)
    gk.use(None)
    gk.use("cards")
    assert gk.perspective.chosen == "cards" and gk.looks.nodes["pad"].form == "card"


def test_fetch_false_restyles_without_running_the_selection(graph, qtbot):
    gk = Graphkit(source=InMemorySource(graph))
    qtbot.addWidget(gk.widget)
    gk.show("pad")
    calls = []
    gk.widget.load = lambda *a, **k: calls.append(a)
    gk.use({"name": "q", "selection": {"query": "anything"}}, fetch=False)
    assert calls == [] and gk.perspective.name == "q"


# ---- polish: labels, end-on edges, gliding --------------------------------------------
def test_labels_and_end_on_edges(graph):
    sync = ViewSync(graph, TYPES, animate_ms=0)
    sync.set_perspective(parse(ARRANGED).bind())
    texts = {label.text: item for item, label in sync._labels}
    assert {"x: rank INHERITS", "z: rank CONTAINS"} <= set(texts)
    # face-xy: the z axis points at the viewer, so its labels and edges (CONTAINS) fade
    assert texts["z: rank CONTAINS"].opacity() < 0.2 < texts["x: rank INHERITS"].opacity()
    con, inh = pipe(sync, "con"), pipe(sync, "inh")
    # con runs 260 along z and 70 down a slot: mostly end-on, partly seen
    assert con.opacity() < 0.5 and inh.opacity() == pytest.approx(1.0)
    sync.set_camera(sync.camera.pivot(yaw=90))  # side view: the other way round
    assert texts["z: rank CONTAINS"].opacity() > 0.9 and con.opacity() > 0.9
    assert inh.opacity() < 0.5
    flat = parse({**ARRANGED, "camera": {"fade_end_on": False, "target": "all"}}).bind()
    sync.set_perspective(flat)
    assert pipe(sync, "con").opacity() == pytest.approx(1.0)
    sync.set_perspective(None)  # not arranged: no labels
    assert sync._labels == [] and not any(
        isinstance(i, type(texts["x: rank INHERITS"])) for i in sync.node_graph.scene().items()
    )


def test_nodes_glide_when_the_perspective_changes(graph, qtbot):
    sync = ViewSync(graph, TYPES, animate_ms=0)
    sync.set_perspective(parse(ARRANGED).bind())
    exec_ = sync.scene_node("exec")
    before = exec_.pos()
    sync.animate_ms = 60
    turned = {**ARRANGED, "arrangement": {"x": {"rank": "CONTAINS"}}}
    sync.set_perspective(parse(turned).bind())
    assert exec_.pos() == pytest.approx(before)  # not there at once
    qtbot.waitUntil(lambda: exec_.pos() != pytest.approx(before), timeout=2000)
    qtbot.waitUntil(lambda: sync._slide.state() == sync._slide.State.Stopped, timeout=2000)
    x, _ = centre(exec_.view)
    assert x == pytest.approx(sync.looks.nodes["exec"].position[0])


# ---- lenses (D26): an overlay, lens membership in rules, a highlight -----------------------
LENSED = {
    "name": "lensed",
    "rules": [
        {"match": {"lens": "mutators"}, "color": "#c33"},
        {
            "match": {"where": {"job.directness": "direct"}},
            "form": "card",
            "fields": ["job.directness"],
        },
    ],
}


def test_overlay_lenses_and_highlight(graph, qtbot):
    gk = Graphkit(source=InMemorySource(graph, name="demo"), types=TYPES)
    qtbot.addWidget(gk.widget)
    gk.show("pad", depth=1)
    asked = []

    def find(names):
        asked.append(names)
        return {"mutators": {"exec"}}

    gk.lens_members(find)
    gk.use(parse(LENSED))
    assert asked[-1] == ("mutators",)
    assert gk.looks.nodes["exec"].color == "#c33" and gk.looks.nodes["pad"].color == "#3a7"
    gk.overlay({"pad": {"job.directness": "direct", "job.stale": True}})
    assert gk.looks.nodes["pad"].lines == ("job.directness: direct",)
    assert "job.directness" not in gk.graph.nodes["pad"].properties  # never the node's own
    assert gk.overlay_of("pad")["job.stale"] is True
    gk.select("pad")
    rows = dict(gk.widget.properties.rows())
    assert rows["job.directness"] == "direct" and rows["file"] == "FeaturePad.h"
    r = gk.widget.properties.row_of("job.directness")
    cell = gk.widget.properties.item(r, 1)
    assert cell.font().italic() and "stale" in cell.toolTip()
    assert not gk.widget.properties.editable("job.directness")
    gk.highlight("extrude")
    assert gk.looks.nodes["extrude"].border_color == "#ffb000"
    gk.highlight()
    gk.overlay(None)
    assert gk.looks.nodes["extrude"].border_color is None and gk.looks.nodes["pad"].form == "name"


def test_lenses_name_nodes_by_bare_key(qapp):
    """A Neo4j source's ids are <type>:<key>; results and lenses name nodes by the key."""
    g = Graph()
    g.add_node(Node("Function:freecad:c:touch", "Function", "touch"))
    g.add_node(Node("PartDesign::Pad", "Class", "Pad"))  # no type prefix: never aliased
    sync = ViewSync(g, TYPES, auto_layout=False)
    sync.lens_members = lambda names: {"m": {"freecad:c:touch"}}
    sync.set_perspective(parse({"name": "l", "rules": [{"match": {"lens": "m"}, "scale": 0.5}]}))
    sync.set_overlay({"freecad:c:touch": {"job.x": 1}, ":Pad": {"job.x": 2}})
    sync.set_highlight(["freecad:c:touch"])
    look = sync.looks.nodes["Function:freecad:c:touch"]
    assert look.scale == 0.5 and look.border_color == "#ffb000"
    assert sync.overlay_of("Function:freecad:c:touch") == {"job.x": 1}
    assert sync.overlay_of("PartDesign::Pad") == {}


def test_a_selection_from_lenses_shows_their_members(graph, qtbot):
    gk = Graphkit(source=InMemorySource(graph, name="demo"), types=TYPES)
    qtbot.addWidget(gk.widget)
    gk.lens_members(lambda names: {"a": ["pad", "exec"], "b": ["exec", "extrude"]})
    p = {"name": "sel", "selection": {"lenses": ["a", "b"]}}
    gk.use(p)
    assert set(gk.graph.nodes) == {"exec"}
    gk.use({**p, "selection": {"lenses": ["a", "b"], "combine": "any"}})
    assert set(gk.graph.nodes) == {"pad", "exec", "extrude"}


# ---- poses and nests (D30) -----------------------------------------------------------------
@pytest.fixture
def uses(qapp):
    g = Graph()
    g.add_node(Node("gui", "Component", "Gui"))
    for i, kind in [("a", "Memory"), ("b", "Memory"), ("c", "Threads"), ("d", "Comms")]:
        g.add_node(Node(i, "Used", f"used {i}", {"kind": kind}))
        g.add_edge(Edge(f"u{i}", "USES", "gui", i, {"n": 5}, source_port=kind))
    return g


POSE = {"name": "deps", "pose": {"focus": "gui", "face": "top"}}


def test_a_pose_lays_out_vertically_with_the_focus_across_its_ports(uses):
    sync = ViewSync(uses, auto_layout=True)
    gui = sync.scene_node("gui")
    assert {"Memory", "Threads", "Comms"} <= set(gui.outputs())  # added for the edges
    looks = sync.set_perspective(parse(POSE).bind())
    assert looks.direction == "vertical" and looks.nodes["gui"].ports == (
        "Memory",
        "Threads",
        "Comms",
    )
    assert sync.node_graph.layout_direction() == 1  # vertical
    item = gui.view
    assert item.graphkit_slots == ("Memory", "Threads", "Comms")
    assert item.width >= looks.nodes["gui"].width
    ports = {p.name: p for p in item.outputs}
    xs = [ports[n].pos().x() + ports[n].boundingRect().width() / 2 for n in item.graphkit_slots]
    for x, at in zip(xs, looks.nodes["gui"].port_at, strict=True):
        assert abs(x - at * item.width) < 1  # each at its slot's centre
    assert ports["Memory"].pos().y() > item.height / 2  # on the bottom face
    # the members stand below the focus, under their port's slot
    a, c = sync.scene_node("a").view, sync.scene_node("c").view
    assert a.pos().y() > item.pos().y() + item.height
    assert a.pos().x() < c.pos().x()
    sync.set_perspective(None)
    assert sync.node_graph.layout_direction() == 0 and item.graphkit_slots == ()
    for i in ("ua", "ub"):  # the Memory port's last edges go: the port goes with them
        uses.remove_edge(i)
    assert "Memory" not in gui.outputs() and "Threads" in gui.outputs()


NEST = {"name": "layers", "nest": {"by": ["kind"], "direction": ["row", "column"]}}


def test_a_nest_draws_containers_behind_their_members(uses):
    sync = ViewSync(uses, auto_layout=True)
    sync.set_perspective(parse(NEST).bind())
    boxes = dict(sync.boxes_shown())
    assert set(boxes) == {"Memory", "Threads", "Comms"}
    for mid, kind in [("a", "Memory"), ("b", "Memory"), ("c", "Threads")]:
        v = sync.scene_node(mid).view
        assert boxes[kind].contains(v.sceneBoundingRect().center())
    assert not boxes["Memory"].contains(sync.scene_node("c").view.sceneBoundingRect().center())
    sync.set_perspective(None)
    assert sync.boxes_shown() == []


def test_a_change_fades_out_moves_then_fades_in(uses, qtbot):
    # what leaves fades out; what stays moves as it ends; what is new fades in as that ends
    # (each step overlaps the end of the one before, PHASE_OVERLAP, so nothing pauses)
    sync = ViewSync(uses, auto_layout=True, animate_ms=100)
    sync.phase_ms = (140, 500, 220)
    sync.settle()
    a, gui = sync.scene_node("a"), sync.scene_node("gui").view
    start = QtCore.QPointF(gui.pos())
    with uses.batch():
        uses.remove_node("d")
        uses.add_node(Node("e", "Used", "used e"))
        uses.add_edge(Edge("ue", "USES", "gui", "e", source_port="Comms"))
    ghost = sync._ghosts[0].view
    assert "d" not in sync._scene and ghost.scene() is not None  # leaving, still drawn
    e = sync.scene_node("e").view
    assert e.opacity() == 0.0  # laid out but hidden
    qtbot.wait(40)
    assert 0.0 < ghost.opacity() < 1.0 and gui.pos() == start  # fading; nothing moves yet
    running = QtCore.QAbstractAnimation.State.Running
    qtbot.waitUntil(lambda: sync._slide.state() == running, timeout=1000)
    assert ghost.scene() is not None  # the glide starts before the fade-out ends
    qtbot.waitUntil(lambda: ghost.scene() is None, timeout=1000)  # gone
    assert e.opacity() == 0.0  # still hidden while the others move
    qtbot.waitUntil(lambda: e.opacity() > 0.0, timeout=2000)
    qtbot.waitUntil(lambda: e.opacity() == 1.0, timeout=1000)
    assert a.view.opacity() == 1.0
