"""Read-only text viewers: a node of its own beside the node whose text it shows."""

import pytest
from graphkit_core.model import Edge, Graph, Node
from graphkit_core.node_text import NONE, NodeText, TextState, code_markdown

from qt_graphkit._qt import QtCore, QtGui, QtWidgets
from qt_graphkit.api import Graphkit, InMemorySource
from qt_graphkit.view.text_viewer import TextViewerItem

Qt = QtCore.Qt


class Texts:
    """f has 100 lines of text; g should have some but cannot be read; h has none."""

    def state(self, node):
        return {
            "f": TextState(True),
            "g": TextState(False, "src/g.cpp is not in the checkout"),
        }.get(node.id, NONE)

    def text(self, node):
        lines = [f"line {i}" for i in range(100)]
        return NodeText(node.id, node.label, code_markdown(node.label, lines, 1, "cpp"), 100)


@pytest.fixture
def gk(qapp):
    g = Graph()
    for n in "fgh":
        g.add_node(Node(n, "Function", n))
    g.add_edge(Edge("fg", "CALLS", "f", "g"))
    gk = Graphkit(source=InMemorySource(g))
    gk.widget.sync.detail = None  # names only: these tests measure the plain node
    gk.widget.set_source(InMemorySource(g), Texts())
    gk.show("f", "g", "h")
    viewer = gk.widget.sync.node_graph.viewer()
    viewer.resize(1000, 800)
    viewer.show()
    qapp.processEvents()
    gk.widget.sync.settle()  # the reveal is over: nodes placed and shown
    yield gk
    viewer.close()
    gk.widget.sync.close()


def test_show_text_opens_a_joined_viewer_beside_its_node(gk):
    sync = gk.widget.sync
    assert gk.show_text("f", "g", "h", "nope") == {
        "g": "src/g.cpp is not in the checkout",
        "h": "this node has no text",
        "nope": "not shown",
    }
    assert gk.texts_shown == ["f"] and gk.trail.steps[-1].op == "show_text"
    viewer = sync.viewer("f")
    owner = sync.scene_node("f")
    assert viewer.inputs()["of"].connected_ports()[0].node() is owner
    assert viewer.view.x() > owner.view.x()  # the next layer of the layout
    assert "f" not in gk.graph.edges and len(gk.graph) == 3  # not in the model
    assert sync.model_id_at(viewer.view) == "f"


def test_it_grows_to_the_maximum_then_scrolls(gk):
    gk.widget.text_max_lines = 10
    gk.show_text("f")
    item: TextViewerItem = gk.widget.sync.viewer("f").view
    _, shown = item.panel_size()
    assert item.overflow > 0 and shown < item.doc.size().height()
    assert not item.scroll_by(-3)  # already at the top
    assert item.scroll_by(3) and item.scroll > 0
    while item.scroll_by(50):
        pass
    assert item.scroll == pytest.approx(item.overflow)
    gk.widget.text_max_lines = 500
    gk.show_text("f")  # shown again: replaced, not doubled
    assert gk.widget.sync.viewer("f").view.overflow == 0 and gk.texts_shown == ["f"]


def test_the_wheel_over_a_viewer_scrolls_it(gk, qapp):
    gk.widget.text_max_lines = 5
    gk.show_text("f")
    sync = gk.widget.sync
    view = sync.node_graph.viewer()
    item = sync.viewer("f").view
    view.centerOn(item)
    qapp.processEvents()
    at = QtCore.QPointF(view.mapFromScene(item.sceneBoundingRect().center()))
    zoom = view.transform().m11()

    def wheel(mods):
        e = QtGui.QWheelEvent(
            at,
            QtCore.QPointF(view.mapToGlobal(at.toPoint())),
            QtCore.QPoint(),
            QtCore.QPoint(0, -120),
            Qt.MouseButton.NoButton,
            mods,
            Qt.ScrollPhase.NoScrollPhase,
            False,
        )
        QtWidgets.QApplication.sendEvent(view.viewport(), e)

    wheel(Qt.KeyboardModifier.NoModifier)
    assert item.scroll > 0 and view.transform().m11() == zoom
    wheel(Qt.KeyboardModifier.ControlModifier)
    assert view.transform().m11() != zoom  # Ctrl + wheel still zooms


def test_the_node_menu_offers_text_only_where_it_belongs(gk):
    menu_for = gk.widget.sync.node_menu.menu_for
    view = gk.widget.sync.node_graph.viewer()

    def at(node_id):
        item = gk.widget.sync.scene_node(node_id).view
        view.centerOn(item)
        return view.mapFromScene(item.sceneBoundingRect().center())

    show = menu_for(at("f")).actions()[0]
    assert show.text() == "Show text" and show.isEnabled()
    greyed = menu_for(at("g")).actions()[0]
    assert not greyed.isEnabled() and "not in the checkout" in greyed.toolTip()
    assert menu_for(at("h")) is None  # no text: no menu at all
    show.trigger()
    assert gk.texts_shown == ["f"]
    hide = menu_for(at("f")).actions()[0]
    assert hide.text() == "Hide text"
    hide.trigger()
    assert gk.texts_shown == []


def test_viewers_go_with_their_node(gk):
    gk.show_text("f")
    gk.hide("f")
    assert gk.texts_shown == []
    gk.show("f")
    gk.show_text("f")
    gk.hide_text()
    assert gk.texts_shown == [] and gk.trail.steps[-1].op == "hide_text"


def test_in_an_arranged_view_the_viewer_stands_beside_its_node(gk):
    gk.use({"name": "ranked", "arrangement": {"x": {"rank": "CALLS"}}}, fetch=False)
    gk.show_text("f")
    sync = gk.widget.sync
    owner, viewer = sync.scene_node("f").view, sync.viewer("f").view
    assert viewer.x() == pytest.approx(owner.x() + owner.width + 60)
    assert viewer.y() == pytest.approx(owner.y())
    gk.pivot(yaw=30)
    assert viewer.x() == pytest.approx(owner.x() + owner.width + 60, abs=1)


def test_an_open_viewer_follows_changes_to_its_node(gk):
    counter = {"n": 0}

    class Counting(Texts):
        def text(self, node):
            counter["n"] += 1
            return NodeText(node.id, node.label, f"**{node.label}** v{counter['n']}", 1)

    gk.widget.text = Counting()
    gk.show_text("f")
    doc = gk.widget.sync.viewer("f").view.doc
    assert "v1" in doc.toPlainText()
    gk.graph.update_node("f", x=1)
    assert "v2" in gk.widget.sync.viewer("f").view.doc.toPlainText()
    gk.graph.update_node("g", x=1)  # no viewer: not read
    assert counter["n"] == 2


def test_a_screenshot_of_the_view_is_a_scaled_png(gk):
    from qt_graphkit._qt import QtGui as G

    png = gk.screenshot(max_side=300)
    assert png[:8] == b"\x89PNG\r\n\x1a\n"
    image = G.QImage.fromData(png, "PNG")
    port = gk.widget.sync.node_graph.viewer().viewport().size()
    assert max(image.width(), image.height()) == 300
    ratio = port.width() / port.height()
    assert image.width() / image.height() == pytest.approx(ratio, rel=0.02)


def test_text_can_be_shown_inside_the_node_instead(gk):
    sync = gk.widget.sync
    item = sync.scene_node("f").view
    plain = (item.width, item.height)
    gk.widget.text_max_lines = 10
    assert gk.show_text("f", inside=True) == {}
    assert gk.texts_shown == ["f"] and sync.text_inside("f")
    assert gk.trail.steps[-1].args["inside"] is True
    assert item.text_panel is not None and item.height > plain[1] + 100
    assert len(gk.widget.sync.node_graph.all_nodes()) == 3  # no viewer node
    assert item.text_panel.scroll_by(3)  # scrolls like a viewer
    gk.graph.update_node("f", x=1)  # read again: still inside, at the same place
    assert sync.text_inside("f") and item.text_panel.scroll > 0
    gk.show_text("f", inside=False)  # moved beside it
    assert not sync.text_inside("f") and item.text_panel is None
    assert (item.width, item.height) == plain and sync.viewer("f")
    gk.show_text("f", inside=True)
    assert len(sync.node_graph.all_nodes()) == 3
    gk.hide_text()
    assert gk.texts_shown == [] and item.text_panel is None


def test_the_widget_default_and_the_menu_offer_both_places(gk):
    menu_for = gk.widget.sync.node_menu.menu_for
    view = gk.widget.sync.node_graph.viewer()
    item = gk.widget.sync.scene_node("f").view
    view.centerOn(item)
    at = view.mapFromScene(item.sceneBoundingRect().center())
    labels = [a.text() for a in menu_for(at).actions()]
    assert labels == ["Show text", "Show text inside the node"]
    gk.widget.text_inside = True
    menu_for(at).actions()[0].trigger()
    assert gk.widget.sync.text_inside("f")
    view.centerOn(item)
    at = view.mapFromScene(item.sceneBoundingRect().center())
    assert [a.text() for a in menu_for(at).actions()] == [
        "Hide text",
        "Show text beside the node",
    ]
