"""GraphWidget and PropertyPanel: wiring of expand, selection, status (offscreen)."""

import pytest
from graphkit_core.model import Edge, Graph, Node, NodeType, TypeRegistry
from graphkit_core.perspective import Detail
from graphkit_core.sources import InMemorySource, SourceDescription

from qt_graphkit._qt import Qt, QtCore, QtWidgets
from qt_graphkit.widgets import GraphWidget, PropertyPanel, describe_expansion, describe_load
from qt_graphkit.widgets.property_panel import parse_like


def hub_source(callers=5):
    g = Graph()
    g.add_node(Node("hub", "Function", "Part::Feature::execute", {"file": "PartFeature.cpp"}))
    for k in range(callers):
        g.add_node(Node(f"c{k}", "Function", f"caller{k}"))
        g.add_edge(Edge(f"e{k}", "CALLS", f"c{k}", "hub"))
    return InMemorySource(g, TypeRegistry([NodeType("Function", style={"color": "#a63"})]))


@pytest.fixture
def widget(qtbot):
    w = GraphWidget(hub_source(), limit=2)
    qtbot.addWidget(w)
    return w


def test_needs_a_source(qtbot):
    w = GraphWidget()
    qtbot.addWidget(w)
    assert w.status.text() == "no source"
    with pytest.raises(RuntimeError, match="no source"):
        w.load(["hub"])


def test_load_and_status(widget):
    widget.load(["hub"], depth=0)
    assert widget.status.text() == "1 node shown"
    assert widget.sync.types.has_node_type("Function")  # types taken from the source


def test_double_click_expands_in_batches_and_reports(widget, qtbot):
    widget.load(["hub"], depth=0)
    with qtbot.waitSignal(widget.expanded) as sig:
        widget.sync.node_graph.node_double_clicked.emit(widget.sync.scene_node("hub"))
    assert len(sig.args[0].added) == 2
    assert widget.status.text() == "Part::Feature::execute: +2, 3 more - double-click again"
    for _ in range(2):
        with qtbot.waitSignal(widget.expanded):
            widget.sync.node_graph.node_double_clicked.emit(widget.sync.scene_node("hub"))
    assert widget.status.text().endswith("all shown") and len(widget.graph) == 6
    widget.expand("hub")
    assert widget.status.text() == "Part::Feature::execute: nothing more to show"


def test_selection_fills_the_property_panel(widget, qtbot):
    widget.load(["hub"], depth=0)
    with qtbot.waitSignal(widget.selection_changed) as sig:
        widget.select(["hub"])
    assert sig.args[0] == ["hub"]
    rows = dict(widget.properties.rows())
    assert rows["label"] == "Part::Feature::execute" and rows["file"] == "PartFeature.cpp"
    widget.select([])
    assert widget.properties.rowCount() == 0


def test_hide_selected(widget):
    widget.load(["hub"], depth=1, direction="in")  # limit 2 counts the seed: hub + c0
    assert widget.status.text().startswith("2 nodes shown - limit reached")
    widget.select(["c0"])
    widget.hide_selected()
    assert "c0" not in widget.graph and widget.status.text() == "1 node shown"


def test_status_texts():
    from graphkit_core.model import Subgraph
    from graphkit_core.sources import Expansion

    sub = Subgraph(nodes=(Node("a", "X"),), truncated=True, total=1204)
    assert describe_load(sub, 300) == "300 nodes shown - limit reached: 1,204 matched"
    exp = Expansion("a", ("b",), True, None, False)
    assert describe_expansion(exp, "A") == "A: +1, more - double-click again"


def test_property_panel_alone(qtbot):
    p = PropertyPanel()
    qtbot.addWidget(p)
    p.show_node(Node("x", "Class", "X", {"b": 2, "a": 1}))
    assert p.rows() == [("id", "x"), ("type", "Class"), ("label", "X"), ("a", "1"), ("b", "2")]


def test_source_without_types_keeps_the_widgets_types(qtbot):
    class Bare(InMemorySource):
        def describe(self):
            return SourceDescription("bare", TypeRegistry())

    reg = TypeRegistry([NodeType("Function")])
    w = GraphWidget(types=reg)
    qtbot.addWidget(w)
    w.set_source(Bare(Graph()))
    assert w.sync.types is reg


class SlowSource:
    """Wraps a source; each query waits for ``release`` (to test the busy guard) or raises."""

    def __init__(self, inner, fail=False):
        import threading

        self.inner, self.fail, self.release = inner, fail, threading.Event()
        self.threads = []

    def describe(self):
        return self.inner.describe()

    def subscribe(self, listener):
        return self.inner.subscribe(listener)

    def query(self, q):
        import threading

        self.threads.append(threading.current_thread().name)
        self.release.wait(5)
        if self.fail:
            raise ConnectionError("database unavailable")
        return self.inner.query(q)


def test_async_runs_off_the_gui_thread_one_at_a_time(qtbot):
    src = SlowSource(hub_source())
    w = GraphWidget(src, limit=2)
    qtbot.addWidget(w)
    with qtbot.waitSignal(w.loaded):
        assert w.load_async(["hub"], depth=0)
        assert w.busy and w.status.text() == "loading..."
        assert not w.expand_async("hub")  # refused while busy
        assert w.status.text().startswith("busy")
        src.release.set()
    assert not w.busy and src.threads == ["graphkit-query_0"]
    assert list(w.graph.nodes) == ["hub"] and w.status.text() == "1 node shown"


def test_async_failure_is_reported_and_clears_busy(qtbot):
    src = SlowSource(hub_source(), fail=True)
    src.release.set()
    w = GraphWidget(src)
    qtbot.addWidget(w)
    with qtbot.waitSignal(w.query_failed) as sig:
        w.load_async(["hub"])
    assert "ConnectionError: database unavailable" in sig.args[0]
    assert not w.busy and w.status.text() == sig.args[0]


def test_result_after_a_source_switch_is_dropped(qtbot):
    slow = SlowSource(hub_source())
    w = GraphWidget(slow)
    qtbot.addWidget(w)
    w.load_async(["hub"])
    w.set_source(hub_source(callers=1))
    assert not w.busy
    with qtbot.assertNotEmitted(w.loaded, wait=200):
        slow.release.set()
    assert len(w.graph) == 0


# ---- editing -----------------------------------------------------------------------------


def test_long_values_are_cut_unless_they_can_be_edited(qapp):
    long = "x" * 500
    p = PropertyPanel()
    p.set_can_edit(lambda node, prop: prop == "note")
    p.show_node(Node("n", "Function", "n", {"doc": long, "note": long}))
    shown = dict(p.rows())
    assert shown["doc"] == "x" * 200 + "..."
    assert shown["note"] == long  # an edit writes back the whole value


@pytest.mark.parametrize(
    "old,text,new",
    [(True, "no", False), (1, " 42 ", 42), (1.0, "2.5", 2.5), ("a", " b ", " b ")],
)
def test_parse_like(old, text, new):
    assert parse_like(old, text) == new and type(parse_like(old, text)) is type(new)


def test_parse_like_refuses():
    with pytest.raises(ValueError):
        parse_like(1, "x")
    with pytest.raises(ValueError):
        parse_like(True, "maybe")


def edit_cell(widget, prop, text):
    panel = widget.properties
    panel.item(panel.row_of(prop), 1).setText(text)  # as committing an edit in the cell does


def test_editable_cells_follow_the_source(widget):
    widget.load(["hub"], depth=0)
    widget.select(["hub"])
    panel = widget.properties
    flags = {k: panel.item(panel.row_of(k), 1).flags() for k in ("id", "label", "file")}
    from qt_graphkit._qt import Qt

    assert flags["file"] & Qt.ItemFlag.ItemIsEditable
    assert not flags["id"] & Qt.ItemFlag.ItemIsEditable
    assert not flags["label"] & Qt.ItemFlag.ItemIsEditable


def test_edit_in_the_panel_is_written_back_off_thread(widget, qtbot):
    widget.load(["hub"], depth=0)
    widget.select(["hub"])
    with qtbot.waitSignal(widget.edited) as sig:
        edit_cell(widget, "file", "FeaturePartCommon.cpp")
    assert sig.args[0].properties["file"] == "FeaturePartCommon.cpp"
    assert widget.explorer.source.graph.node("hub").properties["file"] == "FeaturePartCommon.cpp"
    assert dict(widget.properties.rows())["file"] == "FeaturePartCommon.cpp"
    assert widget.status.text() == "Part::Feature::execute: file written"


def test_a_value_of_the_wrong_type_is_not_sent(qtbot):
    g = Graph()
    g.add_node(Node("f", "Function", "f", {"lines": 10}))
    w = GraphWidget(InMemorySource(g))
    qtbot.addWidget(w)
    w.load(["f"], depth=0)
    w.select(["f"])
    with qtbot.assertNotEmitted(w.properties.edit_requested):
        edit_cell(w, "lines", "ten")
    assert w.status.text().startswith("lines: invalid literal")
    assert dict(w.properties.rows())["lines"] == "10"


def test_refused_edit_shows_the_old_value(qtbot):
    class Refusing(InMemorySource):
        def apply(self, edit):
            raise PermissionError("no")

    g = Graph()
    g.add_node(Node("f", "Function", "f", {"file": "a.cpp"}))
    w = GraphWidget(Refusing(g))
    qtbot.addWidget(w)
    w.load(["f"], depth=0)
    w.select(["f"])
    with qtbot.waitSignal(w.query_failed) as sig:
        edit_cell(w, "file", "b.cpp")
    assert "PermissionError: no" in sig.args[0]
    assert dict(w.properties.rows())["file"] == "a.cpp" and not w.busy


def test_read_only_source_has_no_editable_cells(qtbot):
    from graphkit_core.sources import Capability

    from qt_graphkit._qt import Qt

    src = hub_source()
    desc = src.describe()
    src._description = SourceDescription(desc.name, desc.types, Capability.QUERY)
    w = GraphWidget(src)
    qtbot.addWidget(w)
    w.load(["hub"], depth=0)
    w.select(["hub"])
    panel = w.properties
    assert not panel.item(panel.row_of("file"), 1).flags() & Qt.ItemFlag.ItemIsEditable


# ---- live sources ------------------------------------------------------------------------
def live_widget(qtbot, **kwargs):
    src = hub_source()
    w = GraphWidget(src, **kwargs)
    qtbot.addWidget(w)
    w.load(["hub", "c0"], depth=0)
    return src, w


def test_live_changes_follow_on_screen(qtbot):
    src, w = live_widget(qtbot)
    g = src.graph  # the source's own graph: its changes are the source's events
    with qtbot.waitSignal(w.followed):
        g.add_node(Node("new", "Function", "newcaller"))
        g.add_edge(Edge("en", "CALLS", "new", "hub"))
    assert "new" in w.graph and "en" in w.graph.edges  # new node shown, edge between shown
    with qtbot.waitSignal(w.followed):
        g.add_node(Node("hub", "Function", "Renamed::execute", {"file": "x.cpp"}))
    assert w.graph.node("hub").label == "Renamed::execute"
    with qtbot.waitSignal(w.followed):
        g.remove_node("c0")
    assert "c0" not in w.graph and "c1" not in w.graph  # unshown nodes stay unshown


def test_follow_shows_the_selected_nodes_new_values(qtbot):
    src, w = live_widget(qtbot)
    w.select(["hub"])
    with qtbot.waitSignal(w.followed):
        src.graph.update_node("hub", file="moved.cpp")
    assert dict(w.properties.rows())["file"] == "moved.cpp"


def test_events_from_a_previous_source_are_ignored(qtbot):
    src, w = live_widget(qtbot)
    w.set_source(hub_source(callers=1))
    with qtbot.assertNotEmitted(w.followed, wait=100):
        src.graph.add_node(Node("late", "Function"))


def test_gui_thread_sources_run_inline(qtbot):
    import threading
    from dataclasses import replace

    src = hub_source()
    calls = []
    query = src.query
    src.query = lambda q: (calls.append(threading.current_thread().name), query(q))[1]
    src._description = replace(src.describe(), gui_thread=True)
    w = GraphWidget(src)
    qtbot.addWidget(w)
    assert w.load_async(["hub"], depth=0)
    assert not w.busy and list(w.graph.nodes) == ["hub"]  # done before returning
    assert calls == [threading.main_thread().name]


def test_per_node_editability(qtbot):
    from dataclasses import replace

    from qt_graphkit._qt import Qt

    src = hub_source()
    src._description = replace(src.describe(), node_editable=lambda node, prop: node.id != "hub")
    w = GraphWidget(src)
    qtbot.addWidget(w)
    w.load(["hub"], depth=0)
    w.select(["hub"])
    panel = w.properties
    assert not panel.item(panel.row_of("file"), 1).flags() & Qt.ItemFlag.ItemIsEditable


def test_property_panel_side(qtbot):
    right = GraphWidget()
    left = GraphWidget(properties_side="left")
    for w in (right, left):
        qtbot.addWidget(w)
    assert right.splitter.widget(1) is right.properties_box  # default: scene, then panel
    assert left.splitter.widget(0) is left.properties_box
    assert left.splitter.widget(1) is left.sync.node_graph.widget
    with pytest.raises(ValueError):
        GraphWidget(properties_side="top")


def test_messages_are_a_bubble_until_clicked_or_the_view_changes(widget, qtbot):
    widget.show()
    widget.resize(900, 600)
    widget.load(["hub"], depth=0)
    bubble = widget.status
    assert bubble.isVisible() and bubble.text() == "1 node shown"
    port = widget.sync.node_graph.viewer().viewport().geometry()
    assert bubble.x() < port.width() // 2 and bubble.y() > port.height() // 2  # bottom left
    qtbot.mouseClick(bubble, Qt.MouseButton.LeftButton)
    assert not bubble.isVisible() and bubble.text() == "1 node shown"
    widget.status.setText("again")
    widget.graph.add_node(Node("x", "Function", "x"))  # the view changes: the message goes
    assert not bubble.isVisible()
    bubble.set_size("large")
    with pytest.raises(ValueError):
        bubble.set_size("huge")


def test_the_property_panel_floats_over_the_graph_or_docks(widget, qtbot):
    widget.show()
    widget.resize(900, 600)
    widget.load(["hub"], depth=0)
    widget.set_properties_mode("floating")
    card = widget.properties_card
    assert not widget.properties_box.isVisible() and not card.isVisible()  # nothing selected
    nid = next(iter(widget.graph.nodes))
    widget.select([nid])
    assert card.isVisible() and widget.properties.parent() is not widget.properties_box
    port = widget.sync.node_graph.viewer().viewport().geometry()
    assert card.geometry().right() > port.width() - 20  # at the right edge
    bar = card.title_bar
    qtbot.mousePress(bar, Qt.MouseButton.LeftButton, pos=QtCore.QPoint(20, 5))
    qtbot.mouseMove(bar, QtCore.QPoint(-80, 40))
    qtbot.mouseRelease(bar, Qt.MouseButton.LeftButton, pos=QtCore.QPoint(-80, 40))
    assert card.moved and card.geometry().right() < port.width() - 20
    card.set_opacity(0.7)
    assert card.graphicsEffect() is not None
    with qtbot.waitSignal(widget.properties_mode_changed) as sig:
        card.dock_button.click()
    assert sig.args == ["docked"] and widget.properties_box.isVisible() and not card.isVisible()
    widget.float_button.click()
    assert widget.properties_mode == "floating" and card.isVisible()


def test_panel_buttons_down_the_right_edge_and_cards_in_their_corners(widget, qtbot):
    widget.show()
    widget.resize(900, 600)
    style = widget.style()
    sp = QtWidgets.QStyle.StandardPixmap
    a = widget.add_panel_button("a", style.standardIcon(sp.SP_FileIcon), "Panel A")
    b = widget.add_panel_button("b", style.standardIcon(sp.SP_DirIcon), "Panel B")
    port = widget.sync.node_graph.viewer().viewport()
    top_right = port.mapTo(widget, port.rect().topRight())
    assert a.isCheckable() and a.width() == a.height() == 40
    ga, gb = (QtCore.QRect(x.mapTo(widget, QtCore.QPoint(0, 0)), x.size()) for x in (a, b))
    assert ga.right() > top_right.x() - 20 and ga.top() < top_right.y() + 20  # top right
    assert 0 < gb.top() - ga.bottom() <= 10  # below it, a small gap apart
    widget.panel_buttons.set_available("b", False, "nothing to show")
    assert not b.isEnabled() and "nothing to show" in b.toolTip()
    card = widget.add_card("Lower left", anchor="bottom-left", size=(0.4, 0.3), closable=True)
    card.show()
    card.place()
    geo = card.geometry()
    assert geo.left() < 30 and abs(geo.width() - int(port.width() * 0.4)) <= 1
    assert geo.bottom() < port.mapTo(widget, port.rect().bottomLeft()).y() - 20  # above messages
    right = widget.add_card("Right")
    right.show()
    right.place()
    assert right.geometry().right() < ga.left()  # clear of the buttons
    with qtbot.waitSignal(card.closed):
        card.close_button.click()
    controls = QtWidgets.QPushButton("Run")
    card.add_controls(controls, show_title=False)
    assert card.title_bar.isAncestorOf(controls) and card.title.isHidden()


def test_choices_along_the_bottom_with_messages_and_cards_above(widget, qtbot):
    widget.show()
    widget.resize(900, 600)
    port = widget.sync.node_graph.viewer().viewport()
    bottom = port.mapTo(widget, port.rect().bottomLeft()).y()
    widget.set_choices([("a", "Overview", "The top"), ("b", "Qt in parts", "Qt split")])
    row = widget.choices
    a, b = row.buttons["a"], row.buttons["b"]
    assert row.isVisible() and a.text() == "Overview" and a.isCheckable()
    ga, gb = (QtCore.QRect(x.mapTo(widget, QtCore.QPoint(0, 0)), x.size()) for x in (a, b))
    assert bottom - 30 < ga.bottom() <= bottom and 0 < gb.left() - ga.right() <= 10
    centre = port.mapTo(widget, port.rect().center()).x()
    assert abs((ga.left() + gb.right()) / 2 - centre) < 5  # centred
    widget.status.setText("57 nodes shown")
    assert widget.status.geometry().bottom() < ga.top()  # the message stands above the row
    card = widget.add_card("Guess", anchor="bottom-left", closable=True)
    card.show()
    card.place()
    assert card.geometry().bottom() < ga.top()
    with qtbot.waitSignal(row.chosen) as sig:
        b.click()
    assert sig.args == ["b"] and b.isChecked()
    row.check("a")
    assert a.isChecked() and not b.isChecked()
    row.check(None)
    assert not a.isChecked() and not b.isChecked()
    widget.set_choices([])
    assert not row.isVisible() and row.reserved() == 0


def test_actions_around_the_selected_node_fade_with_the_cursor(widget, qtbot):
    widget.show()
    widget.resize(900, 600)
    widget.load(["hub"])
    ring = widget.actions
    widget.set_action_provider(
        lambda nid: [
            ("deps", "Dependencies", "What it uses", True),
            ("why", "Called by", "", False),
        ]
    )
    widget.select(["hub"])
    assert ring.node_id == "hub" and [b.text() for b in ring.buttons] == [
        "Dependencies",
        "Called by",
    ]
    assert ring.buttons[0].isEnabled() and not ring.buttons[1].isEnabled()
    node = ring.place()
    for b in ring.buttons:  # around the node, not on it
        assert not b.geometry().intersects(node)
        assert (b.geometry().center() - node.center()).manhattanLength() < 300
    far = QtCore.QPoint(node.right() + 300, node.bottom() + 300)
    ring.cursor = lambda: node.center()
    ring.update()
    qtbot.waitUntil(lambda: ring.opacity == 1.0, timeout=1000)
    assert ring.buttons[0].isVisible()
    ring.cursor = lambda: far
    ring.update()
    qtbot.waitUntil(lambda: ring.opacity == 0.0, timeout=1000)
    assert not ring.buttons[0].isVisible()  # faded out: clicks reach the graph
    ring.cursor = lambda: node.center()
    ring.update()
    qtbot.waitUntil(lambda: ring.opacity == 1.0, timeout=1000)
    with qtbot.waitSignal(widget.action_chosen) as sig:
        ring.buttons[0].click()
    assert sig.args == ["hub", "deps"]
    ring.update()  # chosen: it rests while the cursor stays near
    qtbot.waitUntil(lambda: ring.opacity == 0.0, timeout=1000)
    ring.cursor = lambda: far
    ring.update()
    ring.cursor = lambda: node.center()
    ring.update()  # it left and came back
    qtbot.waitUntil(lambda: ring.opacity == 1.0, timeout=1000)
    widget.select([])
    assert ring.node_id is None and ring.buttons == []


def test_fit_all_fills_the_view_with_a_margin(widget, qtbot):
    widget.show()
    widget.resize(900, 600)
    widget.load(["hub"])
    view = widget.sync.node_graph.viewer()
    view.scale(0.2, 0.2)  # far out, and off to one side
    view.translate(4000, 3000)
    assert widget.fit_all()
    port = view.viewport().rect()
    shown = QtCore.QRect()
    for scene in widget.sync._scene.values():
        shown = shown.united(view.mapFromScene(scene.view.sceneBoundingRect()).boundingRect())
    margin = 24
    assert port.adjusted(margin - 2, margin - 2, 2 - margin, 2 - margin).contains(shown)
    # it fills the view one way: width or height, up to the margins
    fills_w = shown.width() >= port.width() - 2 * margin - 4
    fills_h = shown.height() >= port.height() - 2 * margin - 4
    capped = abs(view.transform().m11() - 1.5) < 1e-6  # a few nodes: zoomed in no further
    assert fills_w or fills_h or capped
    assert abs(shown.center().x() - port.center().x()) < 3  # centred


def test_a_load_moves_the_view_to_fit_what_is_shown(widget, qtbot):
    widget.show()
    widget.resize(900, 600)
    view = widget.sync.node_graph.viewer()
    view.scale(0.2, 0.2)  # far out, before anything is shown
    widget.load(["hub"])
    widget.sync.settle()  # faded out, moved (the view with them), faded in
    port = view.viewport().rect()
    shown = view.mapFromScene(widget.sync._shown_rect()).boundingRect()
    assert port.contains(shown)
    assert view.transform().m11() > 0.2


def test_few_nodes_with_room_show_their_properties(widget, qtbot):
    widget.show()
    widget.resize(1200, 900)
    widget.load(["hub"])
    widget.sync.settle()
    hub = widget.sync.scene_node("hub").view
    assert widget.sync._rolled_out
    assert hub.graphkit_form == "card" and any("PartFeature.cpp" in x for x in hub.graphkit_lines)
    widget.sync.detail = Detail(max_nodes=1)  # now too many for the policy: names again
    widget.sync.layout()
    assert not widget.sync._rolled_out and hub.graphkit_lines == ()


def test_what_is_fitted_stays_beside_a_tall_card(qtbot):
    w = GraphWidget()
    qtbot.addWidget(w)
    w.resize(1200, 800)
    card = w.add_card("Panel", anchor="top-left", size=(0.3, 0.8), closable=True)
    w.show()
    qtbot.waitExposed(w)
    for i in range(6):
        w.graph.add_node(Node(f"n{i}", "Part", f"node {i}"))
    assert w.card_sides() == (0, 0)
    card.show()
    card.place()
    left, right = w.card_sides()
    assert left > 300 and right == 0
    for frame in (w.fit_all, lambda: w.frame(["n0"])):
        frame()
        assert w.node_rect("n0").left() >= left
    card.resize(1000, 700)
    assert w.card_sides() == (0, 0)  # too little would be left: the card covers some


@pytest.mark.parametrize("mode", ["docked", "floating"])
def test_the_property_panel_is_held_back_and_comes_again(widget, qtbot, mode):
    widget.resize(900, 600)
    widget.show()
    widget.set_properties_mode(mode)
    widget.load(["hub"], depth=0)
    widget.select(["hub"])
    part = widget.properties_box if mode == "docked" else widget.properties_card
    assert part.isVisible()
    widget.hold_properties(True)
    assert not part.isVisible()
    widget.select([])
    widget.select(["hub"])
    assert not part.isVisible()  # a selection does not bring it while something needs the room
    widget.hold_properties(False)
    assert part.isVisible()


@pytest.mark.parametrize("mode", ["docked", "floating"])
def test_the_property_panel_stays_away_when_a_host_switches_it_off(widget, qtbot, mode):
    widget.resize(900, 600)
    widget.show()
    widget.set_properties_mode(mode)
    widget.load(["hub"], depth=0)
    widget.set_properties_shown(False)
    widget.select(["hub"])
    box, card = widget.properties_box, widget.properties_card
    assert not box.isVisible() and not card.isVisible()
    assert widget.properties.node.id == "hub"  # it knows the node, for when it is shown again
    widget.set_properties_mode("floating" if mode == "docked" else "docked")
    assert not box.isVisible() and not card.isVisible()  # in the other form too
    widget.set_properties_mode(mode)
    widget.hold_properties(True)
    widget.hold_properties(False)
    assert not box.isVisible() and not card.isVisible()  # giving the room back brings nothing
    widget.set_properties_shown(True)
    assert (box if mode == "docked" else card).isVisible()


def test_packed_lays_the_shown_nodes_out_as_a_tree(widget, qtbot):
    widget.show()
    widget.resize(1200, 800)
    widget.load(["hub"], depth=1)
    widget.sync.settle()
    shown = sorted(n for n in widget.graph.nodes if n != "hub")
    widget.packed("hub", {"hub": shown}, rich=[shown[-1]])
    widget.sync.settle()
    at = {n: widget.node_rect(n) for n in widget.graph.nodes}
    first = shown[-1]  # leads to a rich card: first among its siblings, on its parent's row
    assert abs(at[first].center().y() - at["hub"].center().y()) < 1
    assert all(at[n].left() > at["hub"].right() for n in shown)
    rows = sorted(at[n].center().y() for n in shown)
    assert rows == sorted(set(rows))  # one row each
    widget.packed(None)
    assert widget.sync.placer is None


def test_follow_only_pans_while_it_fits_and_centres_the_cursor(widget, qtbot):
    widget.show()
    widget.resize(1200, 800)
    widget.load(["hub"], depth=1)
    widget.sync.settle()
    view = widget.sync.node_graph.viewer()
    widget.sync._view_at(0.8, QtCore.QPointF(-3000, -3000))  # far off, at 0.8
    frame = widget.follow("hub", ms=0)
    assert frame.held == "should" and frame.panned_only
    assert abs(view.transform().m11() - 0.8) < 1e-6
    port = view.viewport().rect()
    hub = view.mapFromScene(widget.sync.scene_node("hub").view.sceneBoundingRect()).boundingRect()
    assert abs(hub.center().x() - port.center().x()) < 3
    assert abs(hub.center().y() - port.center().y()) < 3


def test_follow_whole_fits_everything_and_needs_the_cursor_shown(widget, qtbot):
    widget.show()
    widget.resize(1200, 800)
    widget.load(["hub"], depth=1)
    widget.sync.settle()
    assert widget.follow("nobody", ms=0) is None
    frame = widget.follow("hub", whole=True, ms=0)
    assert frame.held == "whole"
    view = widget.sync.node_graph.viewer()
    shown = view.mapFromScene(widget.sync._shown_rect()).boundingRect()
    assert view.viewport().rect().contains(shown)
