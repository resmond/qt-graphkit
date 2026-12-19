"""The authoring view (D67): cards, rims, tabs and phantoms drawn from the core's query; choosing,
pointing (callout or lens), the focus change in named steps with a hold, the camera taken by
hand, the overview and the steps' card."""

import json
from dataclasses import replace
from pathlib import Path

import pytest
from graphkit_core.authoring import EXAMPLES, Preferences, Query, Terrain, build, find
from graphkit_core.schema import Schema

from qt_graphkit._qt import QtCore, QtGui, QtWidgets
from qt_graphkit.view.authoring import BoxItem, PhantomItem
from qt_graphkit.view.shapes import outline_path
from qt_graphkit.widgets.authoring import AuthoringView, FocusSteps

FIXTURE = Path(__file__).parent / "fixtures" / "authoring-schema.json"
BIGGER = [
    ("filter", "qname"),
    ("filter", "def"),
    ("optional", True),
    ("step", "CONTAINS", "out", "Function"),
    ("step", "CALLS", "in", "Function"),
    ("step", "DECLARED_IN", "out", "File"),
    ("move", "c"),
    ("step", "INHERITS", "out", "Class"),
    ("move", "f"),
    ("step", "READS", "out", "Field"),
]
QUICK = {"move": 60, "morph": 40, "fadein": 30, "glide": 60, "hover": 0, "grow": 0}


@pytest.fixture(scope="module")
def terrain():
    return Terrain(Schema.from_dict(json.loads(FIXTURE.read_text())))


def prefs(**kw):
    p = Preferences.read(lambda m, k: None)
    return replace(p, tune={**(p.tune or {}), **QUICK}, **kw)


@pytest.fixture
def view(qtbot, terrain):
    v = AuthoringView(build(Query.start(terrain, "Class"), BIGGER), prefs())
    qtbot.addWidget(v)
    v.resize(1400, 900)
    v.show()
    qtbot.waitExposed(v)
    v.draw()
    return v


def done(qtbot, view):
    qtbot.waitUntil(lambda: not view.busy, timeout=3000)


def test_the_cursor_is_rich_with_tabs_in_a_rim_and_phantoms_beside_it(view):
    q = view.query
    assert set(view.groups) == {v.name for v in q.vars}
    cursor = view.groups[q.cursor]
    assert cursor.rim is not None and cursor.tabs and cursor.ports
    assert cursor.outer.contains(cursor.card.rect)
    for tab, _side in cursor.tabs.values():  # inside the rim
        assert cursor.outer.contains(tab.rect.translated(tab.pos()))
    assert all(g.rim is None for n, g in view.groups.items() if n != q.cursor)  # (c)
    assert len(view.phantoms) == 3
    assert all(o.at == q.cursor and o.kind == "step" for _, o in view.phantoms)
    assert set(view.wires) == {v.name for v in q.vars[1:]}


def test_a_click_on_a_phantom_adds_it_and_the_change_is_shown(qtbot, view):
    reached = []
    view.step_reached.connect(reached.append)
    ph, offer = view.phantoms[0]
    with qtbot.waitSignal(view.changed):
        ph.clicked()
    done(qtbot, view)
    assert len(view.query.vars) == 7 and view.query.var(view.query.cursor).parent == offer.at
    assert reached[0] == "selected" and reached[-1] == "done"
    assert {"pictured", "laid-out", "travel", "look", "arrived", "fade-in", "glide"} <= set(reached)
    assert all(g.opacity() == 1.0 for g in view.groups.values())


def test_a_change_can_be_held_at_a_step_and_go_on(qtbot, view):
    view.hold = "travel"
    held = []
    view.held.connect(held.append)
    view.move("c")
    qtbot.waitUntil(lambda: held == ["travel"], timeout=2000)
    assert view.busy
    qtbot.wait(150)
    assert view.busy  # still held
    view.go_on()
    done(qtbot, view)
    assert view.query.cursor == "c"


def test_after_a_choice_the_cursor_can_stay(qtbot, view):
    view.set_preferences(replace(view.prefs, after="stay"))
    at = view.query.cursor
    view.choose(view.phantoms[0][1])
    done(qtbot, view)
    assert view.query.cursor == at


def test_pointing_shows_a_callout_with_a_cone_by_default_or_a_lens(view):
    offer = next(iter(view.groups[view.query.cursor].tabs))
    view.point(offer)
    assert len(view._detail) == 2  # the callout and its cone (b)
    detail, tie = view._detail
    assert isinstance(detail, PhantomItem) and isinstance(tie, QtWidgets.QGraphicsPolygonItem)
    card = view.groups[view.query.cursor].scene_outer()
    assert not detail.sceneBoundingRect().intersects(card.adjusted(4, 4, -4, -4))
    view.set_preferences(replace(view.prefs, pointing="lens over it"))
    view.point(offer)
    assert len(view._detail) == 1 and view._detail[0].acceptedMouseButtons() == (
        QtCore.Qt.MouseButton.NoButton
    )


def test_a_phantoms_callout_goes_towards_the_middle(view):
    ph, offer = view.phantoms[0]
    view.point(offer)
    detail = view._detail[0]
    assert detail.sceneBoundingRect().center().x() != ph.sceneBoundingRect().center().x() or (
        detail.sceneBoundingRect().center().y() != ph.sceneBoundingRect().center().y()
    )


def test_a_tab_opens_its_offer_card_and_adds_if_any(qtbot, view):
    g = view.groups[view.query.cursor]
    offer = next(o for o in g.tabs if o.kind == "step")
    view.toggle_open(offer)
    proxies = [i for i in view.scene().items() if isinstance(i, QtWidgets.QGraphicsProxyWidget)]
    assert len(proxies) == 1
    view.choose(offer, optional=True)
    done(qtbot, view)
    assert view.query.clause_of(view.query.cursor).optional


def test_the_camera_taken_by_hand_stays_until_the_next_click(qtbot, view):
    before = view.transform().m11()
    wheel = QtGui.QWheelEvent(
        QtCore.QPointF(10, 10),
        QtCore.QPointF(10, 10),
        QtCore.QPoint(0, 0),
        QtCore.QPoint(0, 120),
        QtCore.Qt.MouseButton.NoButton,
        QtCore.Qt.KeyboardModifier.NoModifier,
        QtCore.Qt.ScrollPhase.NoScrollPhase,
        False,
    )
    view.wheelEvent(wheel)
    assert view.camera_taken and view.transform().m11() != before
    view.move("c")
    assert not view.camera_taken  # a click on something: the magnifier acts again
    done(qtbot, view)


def test_the_overview_pans_by_hand(qtbot, view):
    o = view.overview()
    qtbot.addWidget(o)
    o.show()
    view.camera_taken = False
    o.main.pan_to(QtCore.QPointF(0, 0))
    assert view.camera_taken
    o.set_size("large")
    assert o.width() == 420


def test_rules_may_make_more_nodes_rich(view):
    view.set_rules(EXAMPLES["cursor + parent"])
    rims = [n for n, g in view.groups.items() if g.rim is not None]
    assert set(rims) == {view.query.cursor, view.query.var(view.query.cursor).parent}
    view.set_rules(None)
    assert [n for n, g in view.groups.items() if g.rim is not None] == [view.query.cursor]


def test_labels_and_undo(qtbot, view):
    view.set_preferences(replace(view.prefs, labels="name · label"))
    assert view.groups["f"].card.text.startswith("f · Function")
    n = len(view.query.vars)
    view.undo()
    done(qtbot, view)
    assert len(view.query.vars) == n - 1
    view.start_again()
    done(qtbot, view)
    assert len(view.query.vars) == 1 and len(view.phantoms) == 3


def test_the_if_any_corner_switches_the_clause(view):
    name = view.query.cursor
    was = view.query.clause_of(name).optional
    box = view.groups[name].corners["bottom-left"]
    box.clicked()
    assert view.query.clause_of(name).optional is not was


def test_the_steps_card_lights_steps_and_selects_a_hold(qtbot, view):
    steps = FocusSteps(view)
    qtbot.addWidget(steps)
    steps.reached("travel")
    assert steps.buttons["travel"].property("state") == "now"
    assert steps.buttons["selected"].property("state") == "past"
    steps.buttons["glide"].click()
    assert view.hold == "glide"
    assert "glide along" in steps.motions["glide"].toolTip()  # (a)
    assert steps.times["travel"].text() == "60 ms"
    steps.buttons["glide"].click()
    assert view.hold is None


def test_find_offers_and_slanted_outline(terrain):
    q = Query.start(terrain, "Class")
    assert find(q, ("filter", "qname")) is not None
    path = outline_path("slanted", 100, 40)
    assert path.elementCount() >= 4 and not path.contains(QtCore.QPointF(2, 2))


def test_items_say_when_pointed_and_clicked(qtbot):
    from qt_graphkit.view.authoring import STRONG

    calls = []
    b = BoxItem("x", STRONG["step"]).set_clicked(lambda: calls.append("click"))
    b.hovered = calls.append
    b.hoverEnterEvent(None)
    b.hoverLeaveEvent(None)
    b._press()
    qtbot.waitUntil(lambda: "click" in calls)
    assert calls[:2] == [True, False]


# ---- D68: a move tried and taken back, as the Node Transition Behaviors say (draft stages 10-13)


def test_try_a_move_then_back_stay_leave_come(qtbot, view):
    """10-13: a move from the cursor to the next variable not visited, played as a focus change
    (the cursor's tabs leave, the new cursor's come), then back."""
    start = view.query.cursor
    reached = []
    view.step_reached.connect(reached.append)
    to = view.try_move()
    assert to is not None and to != start and view.busy  # 11: mid-move
    done(qtbot, view)
    assert view.query.cursor == to and "travel" in reached and reached[-1] == "done"  # 12
    assert view.trail.stops[-2:] == [start, to]
    assert view.back() == start  # 13: back
    done(qtbot, view)
    assert view.query.cursor == start
    assert view.forward() == to
    done(qtbot, view)
    assert view.query.cursor == to


def test_disabled_animation_puts_everything_in_place_at_once(qtbot, view):
    """6g: revelations disabled - a move is not shown, it is simply there."""
    view.set_preferences(prefs(revelations=False))
    reached = []
    view.step_reached.connect(reached.append)
    to = view.try_move()
    assert not view.busy and view.query.cursor == to
    assert "travel" not in reached and reached[-1] == "done"


def test_the_view_can_stay_put(qtbot, view):
    view.set_preferences(prefs(glide="stays put"))
    done(qtbot, view)
    centre = view.mapToScene(view.viewport().rect().center())
    zoom = view.transform().m11()
    view.try_move()
    done(qtbot, view)
    assert view.transform().m11() == zoom
    assert (view.mapToScene(view.viewport().rect().center()) - centre).manhattanLength() < 2
