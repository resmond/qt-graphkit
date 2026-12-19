"""Arrangements in the view (D70): flat and melded views at the arrangement's places, moves carried
back, own lines, counts, the switch, the planes behind their one door (and missing OpenGL), a
click on a plane reaching the node under it, and the painter drawing when OpenGL is there."""

from __future__ import annotations

import subprocess
import sys
import textwrap
from pathlib import Path

import pytest
from graphkit_core.arrangement import FLAT, MELD, MODEL, STACK, WOVEN, Layered

from qt_graphkit._qt import QtCore, QtGui, QtWidgets
from qt_graphkit.widgets import ArrangedView, GraphWidget

CHAIN = Path(__file__).parent / "fixtures" / "arrangement-chain.json"


@pytest.fixture
def chain() -> Layered:
    return Layered.load(CHAIN)


def _view(qtbot, chain, **kw) -> ArrangedView:
    v = ArrangedView(chain, **kw)
    qtbot.addWidget(v)
    v.resize(1200, 800)
    v.show()
    qtbot.waitExposed(v)
    return v


def _near(a, b, tol=0.6):
    return abs(a[0] - b[0]) <= tol and abs(a[1] - b[1]) <= tol


def test_flat_and_meld_stand_at_the_arrangement_places(qtbot, chain):
    v = _view(qtbot, chain, space_on=False)
    assert v.arranger.shown.kind == FLAT
    for kind, layers, style in [
        (FLAT, ["query"], None),
        (MELD, ["query", "schema"], "stacked"),
        (MELD, ["query", "schema"], WOVEN),
    ]:
        v.arrange(kind, layers, style)
        want = v.arranger.flat_places()
        got = v.flat.centres()
        assert set(got) == set(want)
        assert all(_near(got[i], want[i]) for i in want), (kind, style)
    assert "woven" in v.title.text()


def test_a_move_in_a_flat_view_carries_to_the_others(qtbot, chain):
    """stack-and-meld's check: a node moved by (150, 40) stays moved in every arrangement."""
    v = _view(qtbot, chain, space_on=False)
    v.arrange(FLAT, ["query"])
    before = v.arranger.places.centre["var:m"]
    item = v.flat.sync.scene_node("var:m").view
    item.setPos(item.x() + 150, item.y() + 40)  # as a person's drag ends
    v.arrange(MELD, ["query", "schema"], "stacked")
    after = v.arranger.places.centre["var:m"]
    assert _near(after, (before[0] + 150, before[1] + 40))
    assert _near(v.flat.centres()["var:m"], v.arranger.flat_places()["var:m"])


def test_a_click_keeps_only_the_nodes_own_lines(qtbot, chain):
    v = _view(qtbot, chain, space_on=False)
    v.arrange(MELD, ["query", "schema"], WOVEN)
    v.choose("var:k")
    sync = v.flat.sync
    lit = v.arranger.lit()
    index = {link: n for n, link in enumerate(chain.links)}
    kept = {f"e{index[link]}" for link in lit.links}
    opacities = {}
    for eid, ports in sync._edge_ports.items():
        pipe = sync._pipe(*ports)
        if pipe is not None:
            opacities[eid] = pipe.opacity()
    assert opacities and any(e in kept for e in opacities)
    assert all((o == 1.0) == (e in kept) for e, o in opacities.items())
    assert "own lines" in v.title.text()
    v.flat.select(["var:c"])  # a click in the view does the same
    assert v.arranger.chosen == "var:c"
    v.choose(None)
    assert all(sync._pipe(*p).opacity() == 1.0 for p in sync._edge_ports.values())


def test_what_is_not_shown_is_counted(qtbot, chain):
    v = _view(qtbot, chain, space_on=False, most=5)
    v.arrange(FLAT, ["lineage"])
    assert len(v.flat.graph.nodes) == 5
    assert "lineage +22 more" in v.title.text()


def test_a_stack_switched_off_shows_flat_with_the_reason(qtbot, chain):
    v = _view(qtbot, chain, space_on=False)
    assert STACK not in v.available()
    asked = v.arrange(STACK, by=MODEL)
    assert asked.shown.kind == FLAT and "switched off" in asked.reason
    assert "switched off" in v.title.text()
    assert v.stack is None  # the planes were never touched


def test_switching_space_off_while_a_stack_is_shown(qtbot, chain):
    v = _view(qtbot, chain)
    if v.planes is None:
        pytest.skip(f"no planes here: {v.planes_reason}")
    assert v.arranger.shown.kind == STACK
    v.set_space(False)
    assert v.arranger.shown.kind == FLAT
    assert v.stage.currentWidget() is v.flat


def test_without_opengl_everything_but_the_stack_works():
    """qt_graphkit, its widgets and flat and melded views with OpenGL blocked: a stack is not
    offered, and asking for one gives a flat view with the reason."""
    script = textwrap.dedent(
        f"""
        import os, sys
        os.environ["QT_QPA_PLATFORM"] = "offscreen"
        for name in ("PySide6.QtOpenGL", "PySide6.QtOpenGLWidgets", "qtpy.QtOpenGL",
                     "qtpy.QtOpenGLWidgets"):
            sys.modules[name] = None
        from qt_graphkit._qt import QtWidgets
        from graphkit_core.arrangement import Layered
        from qt_graphkit.widgets import ArrangedView
        app = QtWidgets.QApplication([])
        v = ArrangedView(Layered.load({str(CHAIN)!r}))
        assert v.planes is None and "OpenGL" in v.planes_reason, v.planes_reason
        assert "stack" not in v.available()
        assert v.arranger.shown.kind == "flat"
        v.arrange("meld", ["query", "schema"], "woven")
        assert len(v.flat.graph.nodes) == 8
        asked = v.arrange("stack")
        assert asked.shown.kind == "flat" and "no painter" in asked.reason
        assert "qt_graphkit.planes.painter" not in sys.modules
        print("ok")
        """
    )
    out = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    assert out.stdout.strip().endswith("ok")


# ---- the planes ------------------------------------------------------------------------------
def _stack(qtbot, chain):
    pytest.importorskip("numpy")
    from qt_graphkit.planes import make_stack, why_not

    if why_not():
        pytest.skip(why_not())
    v = _view(qtbot, chain, space_on=False)  # its arranger and places; planes made by hand
    views = v._views()
    stack = make_stack(v.arranger, views, ["#888888"] * len(views))
    stack.setParent(v, QtCore.Qt.WindowType.Window)  # goes with the views, as in the app
    stack.resize(1000, 700)
    stack.show()
    qtbot.waitExposed(stack)
    return v, stack


def _press(pos: QtCore.QPointF, kind=QtCore.QEvent.Type.MouseButtonPress):
    left = QtCore.Qt.MouseButton.LeftButton
    return QtGui.QMouseEvent(kind, pos, pos, left, left, QtCore.Qt.KeyboardModifier.NoModifier)


def test_a_click_on_a_plane_reaches_the_node_under_it(qtbot, chain):
    """layers-in-space's check: a click on a plane goes to the node there, as if its view were
    on the screen; an empty part of the nearest plane lets the click through."""
    v, stack = _stack(qtbot, chain)
    p = stack.painter
    p.look_from(p.camera.__class__(yaw=0, pitch=0, near=p.face() * 1.6, gap=300, target=2), 0)
    cam, rt = p.camera, p.rect_tuple
    x, y = v.arranger.places.centre["var:k"]
    at = cam.seen(2, x, y, rt, p.width(), p.height())
    assert at is not None
    for k in range(5):  # the query plane alone first
        p.show_plane(k, k == 2)
    chosen = []
    stack.chosen.connect(chosen.append)
    pos = QtCore.QPointF(*at)
    took = stack.mouse("press", pos, _press(pos))
    stack.mouse("release", pos, _press(pos, QtCore.QEvent.Type.MouseButtonRelease))
    assert took and chosen == ["var:k"]
    assert v.views[2].selected_ids() == ["var:k"]  # the press reached the hidden view
    # with the presentation plane shown over it, a place where that plane is empty lets the
    # click through to the query plane
    p.show_plane(4, True)
    over = p.under(pos, 4)
    assert over is not None
    if v.views[4].node_at(QtCore.QPointF(*over)) is None:
        assert stack.hit(pos)[0] == 2
    else:
        assert stack.hit(pos)[0] == 4
    beside = QtCore.QPointF(2, 2)  # a corner of the screen, off every plane
    assert stack.hit(beside) is None
    assert not stack.mouse("press", beside, _press(beside))  # the camera may have it


def test_keys_go_to_the_plane_last_clicked(qtbot, chain):
    v, stack = _stack(qtbot, chain)
    seen = []

    class Count(QtCore.QObject):
        def eventFilter(self, obj, event):  # noqa: N802
            if event.type() == QtCore.QEvent.Type.KeyPress:
                seen.append(event.key())
            return False

    counter = Count()
    scene = v.views[1].sync.node_graph.viewer().scene()
    scene.installEventFilter(counter)
    stack.focus = 1
    key = QtGui.QKeyEvent(
        QtCore.QEvent.Type.KeyPress, QtCore.Qt.Key.Key_A, QtCore.Qt.KeyboardModifier.NoModifier, "a"
    )
    stack.key(key)
    assert seen == [QtCore.Qt.Key.Key_A]


def test_lines_follow_the_links_and_light_the_chosen(qtbot, chain):
    v, stack = _stack(qtbot, chain)
    lines = stack.lines()
    between = [ln for ln in lines if ln.depth_a != ln.depth_b and float(ln.depth_a).is_integer()]
    assert between and all(ln.rgba[3] == 0.5 for ln in between)
    v.arranger.choose("var:c")
    lit = [ln for ln in stack.lines() if ln.rgba[3] > 0.9]
    faded = [ln for ln in stack.lines() if ln.rgba[3] < 0.1]
    assert lit and faded


def test_a_plane_picture_has_no_grid(qtbot, chain):
    view = GraphWidget()
    qtbot.addWidget(view)
    view.resize(400, 300)
    image = view.picture(QtCore.QRectF(0, 0, 200, 100), 1.0)
    assert image.pixelColor(10, 10).alpha() == 0  # see-through where nothing is


def test_the_painter_draws_when_opengl_is_there(qtbot, chain):
    v, stack = _stack(qtbot, chain)
    qtbot.wait(300)
    p = stack.painter
    if not p.isValid() or not p.ready:
        pytest.skip(f"OpenGL could not start here: {p.failed or 'no valid context'}")
    stack.turned_out(0)
    qtbot.wait(200)
    image = p.grabFramebuffer()
    background = QtGui.QColor.fromRgbF(0.11, 0.12, 0.13)
    w, h = image.width(), image.height()
    colours = {image.pixelColor(x, y).name() for x in range(0, w, 23) for y in range(0, h, 23)}
    assert len(colours - {background.name()}) > 5  # planes and lines were drawn
    QtWidgets.QApplication.processEvents()
