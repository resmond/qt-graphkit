"""MPanels in Qt (D69): the desk draws the Desk's ops, hands become ops, the desk zooms."""

import pytest
from graphkit_core.mwidget.desk import Desk

from qt_graphkit._qt import Qt, QtCore, QtGui, QtWidgets
from qt_graphkit.widgets.mpanels import MPanels, Panel, TextControls, ZoomControls


@pytest.fixture
def desk_view(qtbot):
    d = Desk()
    d.register("graph", "Graph", area="centre", family="graph")
    d.register("work", "Work items", area="left", family="work")
    d.register("console", "Console", area="bottom", float_at=("bottom-right", 0.4, 0.4))
    d.register("tools", "Tools", [[("a", "First"), ("b", "Second")]], area="right")
    contents = {k: QtWidgets.QLabel(k) for k in ("graph", "work", "console", "a", "b")}
    dv = MPanels(d, contents, plain=("graph",), fixed=("graph",))
    qtbot.addWidget(dv)
    dv.resize(1000, 700)
    dv.show()
    qtbot.waitExposed(dv)
    return dv


def test_docked_panels_fill_their_areas(desk_view):
    g, w = desk_view.panel("graph").geometry(), desk_view.panel("work").geometry()
    assert w.right() < g.left() and g.width() > 400
    assert not desk_view.panel("graph").hide_b.isVisibleTo(desk_view.panel("graph"))
    assert desk_view.panel("console").hide_b.isVisibleTo(desk_view.panel("console"))


def test_hide_and_show_give_and_take_room(desk_view, qtbot):
    seen = []
    desk_view.shown_changed.connect(lambda s, on: seen.append((s, on)))
    before = desk_view.panel("graph").geometry().width()
    desk_view.op({"op": "hide", "surface": "tools"}, animate=False)
    assert not desk_view.panel("tools").isVisible() and seen == [("tools", False)]
    assert desk_view.panel("graph").geometry().width() > before


def test_float_tear_and_put_beside_are_drawn(desk_view):
    desk_view.op({"op": "float", "surface": "console"}, animate=False)
    p = desk_view.panel("console")
    assert p.property("placement") == "floating" and p.grip.isVisibleTo(p)
    desk_view.op({"op": "tear", "section": "b"}, animate=False)
    assert "b~" in desk_view.panels and desk_view.panel("b~").isVisible()
    desk_view.op({"op": "put", "section": "b", "surface": "console", "beside": True, "column": 1})
    assert "b~" not in desk_view.desk.layouts()
    assert len(desk_view.panel("console").columns) == 2


def test_every_panel_has_the_same_shade_and_none_fades(desk_view):
    """The usual look (D79): attention is in the title and the edge."""
    desk_view.op({"op": "guide_focus", "surfaces": ["console"], "active": ["work"]}, animate=False)
    names = ("console", "work", "tools")
    assert {desk_view.panel(n).property("tone") for n in names} == {"dark"}
    assert desk_view.panel("console").property("attention") == "high"
    assert desk_view.panel("tools").property("attention") == "low"
    assert desk_view.panel("tools").graphicsEffect() is None


def test_attention_and_tone_reach_the_panel(desk_view):
    desk_view.op({"op": "tone", "value": "attention"})
    desk_view.op({"op": "guide_focus", "surfaces": ["console"], "active": ["work"]}, animate=False)
    assert desk_view.panel("console").property("attention") == "high"
    assert desk_view.panel("console").property("tone") == "light"
    assert desk_view.panel("work").property("tone") == "medium"
    assert desk_view.panel("tools").property("tone") == "dark"
    assert isinstance(desk_view.panel("tools").graphicsEffect(), QtWidgets.QGraphicsOpacityEffect)
    assert desk_view.panel("graph").graphicsEffect() is None  # plain: no effect over a view


def test_text_size_follows_the_surface_and_the_zoom(desk_view, qtbot):
    desk_view.op(desk_view.desk.font_step("console", 2))
    assert "font-size: 16px" in desk_view.panel("console").styleSheet()
    desk_view.zoom_by(0.5)
    assert desk_view.desk.view["zoom"] == 0.5
    qtbot.waitUntil(lambda: desk_view.text_zoom == 0.5, timeout=2000)
    assert "font-size: 8px" in desk_view.panel("console").styleSheet()
    controls = ZoomControls(desk_view)
    qtbot.addWidget(controls)
    assert controls.level.text() == "50%"
    controls.fit_b.click()
    assert desk_view.desk.view["zoom"] <= 1


def test_ctrl_shift_wheel_zooms_from_inside_a_panel(desk_view):
    label = desk_view.frames["console"].content
    pos = QtCore.QPointF(5, 5)
    event = QtGui.QWheelEvent(
        pos, label.mapToGlobal(pos), QtCore.QPoint(), QtCore.QPoint(0, -120),
        Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier,
        Qt.ScrollPhase.NoScrollPhase, False,
    )  # fmt: skip
    QtWidgets.QApplication.sendEvent(label, event)
    assert desk_view.desk.view["zoom"] < 1


def test_grant_and_keep_grant_for_make_room(desk_view):
    desk_view.op({"op": "float", "surface": "console"}, animate=False)
    p: Panel = desk_view.panel("console")
    hands = []
    p.by_hand.connect(lambda: hands.append(1))
    p.grant(QtCore.QRect(50, 60, 300, 200))
    desk_view.op({"op": "raise", "surface": "work"}, animate=False)
    assert p.geometry() == QtCore.QRect(50, 60, 300, 200)  # sync leaves a granted place alone
    p.keep_grant()
    assert p.granted is None and hands
    r = desk_view.desk.rect("console")
    assert r.x == pytest.approx((50 - 3) / 1000, abs=0.01)


def test_options_menu_has_text_size_attention_and_extras(desk_view):
    desk_view.extras["a"] = lambda m: m.addAction("Something of a's own")
    m = desk_view.build_options("tools")
    texts = [a.text() for a in m.actions()]
    assert "Something of a's own" in texts and "Fold every section" in texts
    assert m.findChild(QtWidgets.QPushButton, "mpanel-attention-high") is not None
    desk_view.look_menus(m)
    assert any(a.text() == "Tone" for a in m.actions())


def test_the_desk_tells_how_much_of_a_panel_or_a_section_shows(desk_view):
    said = lambda: desk_view.showing("console").level  # noqa: E731 - read again after each op
    assert said() == "open" and desk_view.showing("b").level == "open"
    desk_view.op({"op": "shrink", "surface": "console"})
    assert said() == "small"
    desk_view.hold("console", True)
    assert said() == "away"  # out of sight, and due back
    desk_view.hold("console", False)
    desk_view.op({"op": "hide", "surface": "console"})
    assert said() == "hidden"
    desk_view.op({"op": "fold", "section": "b"})
    assert desk_view.showing("b").level == "strip"


def test_a_held_panel_is_out_of_sight_but_still_shown(desk_view):
    desk_view.hold("console", True)
    assert not desk_view.panel("console").isVisible()
    assert desk_view.desk.surface("console").shown
    desk_view.hold("console", False)
    assert desk_view.panel("console").isVisible()


def test_a_panel_asked_for_is_told_on_every_route_and_hiding_ends_a_hold(desk_view):
    """One route (D90): a show or a raise is an ask, told with who it is by, also when the panel
    shows already; so what keeps it folded lets it out."""
    from qt_graphkit.widgets.channel import channel

    seen = []

    def listen(event, _widget):
        seen.append((event.what, event.where, event.by))

    channel().told.connect(listen)
    try:
        desk_view.op({"op": "hide", "surface": "console", "by": "agent"}, animate=False)
        seen.clear()
        desk_view.op({"op": "show", "surface": "console", "by": "agent"}, animate=False)
        assert seen == [("asked", "console", "agent"), ("opened", "console", "agent")]
        seen.clear()
        desk_view.op({"op": "show", "surface": "console", "by": "rule"}, animate=False)
        assert seen == []  # what a rule does follows from something: it is no ask
        desk_view.op({"op": "show", "surface": "console"}, animate=False)  # the person's now
        seen.clear()
        desk_view.hold("console", True)
        desk_view.handle("console").show()  # shown in the model, but folded away
        assert seen == [("asked", "console", "hand")]
        desk_view.op({"op": "raise", "surface": "console", "by": "script"}, quiet=True)
        assert seen[-1] == ("asked", "console", "script")
        assert not desk_view.op({"op": "hide", "surface": "console", "by": "script"})  # refused
        assert "console" in desk_view.held
        desk_view.op({"op": "hide", "surface": "console"}, animate=False)
        assert "console" not in desk_view.held  # hidden: nothing keeps it out of sight
    finally:
        channel().told.disconnect(listen)


def test_a_surface_added_from_its_spec(desk_view, tmp_path):
    from graphkit_core.mwidget.spec import load_spec

    f = tmp_path / "notes.yaml"
    f.write_text(
        "id: notes\ntitle: Notes\n"
        "describes: {as: panel, holds_work: true, starts: hidden, stands: [floating, docked],"
        " at: right}\n"
        "register: {family: review, float_at: [top-left, 0.4, 0.5], fixed: true}\n"
    )
    panel = desk_view.add_spec(load_spec(f), QtWidgets.QLabel("notes"))
    s = desk_view.desk.surface("notes")
    assert (s.area, s.shown, s.placement, s.family) == ("right", False, "floating", "review")
    assert "notes" in desk_view.fixed and "notes" not in desk_view.plain
    assert desk_view.desk.described("notes").holds_work and not panel.isVisible()
    desk_view.op({"op": "show", "surface": "notes"}, animate=False)
    assert panel.isVisible() and desk_view.showing("notes").level == "open"
    f.write_text(f.read_text().replace("id: notes", "id: more"))
    desk_view.add_spec(load_spec(f), QtWidgets.QLabel("more"), shown=True, plain=True)
    assert desk_view.desk.surface("more").shown and "more" in desk_view.plain  # the host's word


def test_a_surface_added_later_and_its_dock_like_handle(desk_view, qtbot):
    desk_view.add("chat", "Chat", QtWidgets.QLabel("chat"), area="bottom", shown=False)
    h = desk_view.handle("chat")
    assert h is desk_view.handle("chat") and h.isHidden()
    seen = []
    h.visibilityChanged.connect(seen.append)
    h.show()
    assert not h.isHidden() and h.isVisible() and seen == [True]
    h.setWindowTitle("Talk")
    assert h.windowTitle() == "Talk" and desk_view.panel("chat").title.text() == "Talk"
    assert not h.isFloating() and h.widget().text() == "chat"
    h.close()
    assert h.isHidden() and seen == [True, False]


def test_a_kept_layout_comes_back(desk_view):
    desk_view.op({"op": "float", "surface": "console"}, animate=False)
    desk_view.op({"op": "zoom", "value": 0.5}, animate=False)
    kept = desk_view.desk.to_json()
    desk_view.op({"op": "standard"}, animate=False)
    assert desk_view.restore(kept)
    assert desk_view.desk.surface("console").placement == "floating"
    assert desk_view.text_zoom == 0.5
    assert not desk_view.restore({"surfaces": []})


def test_an_empty_list_says_what_to_do(qtbot):
    from qt_graphkit.widgets import HintedList

    lists = HintedList("Nothing yet: add one"), HintedList("")
    for x in lists:
        qtbot.addWidget(x)
        x.resize(300, 100)
    hinted, plain = (x.grab().toImage() for x in lists)
    assert hinted != plain
    for x in lists:
        x.addItem("one")
    hinted, plain = (x.grab().toImage() for x in lists)
    assert hinted == plain


# ---- docking by dragging (D83) ------------------------------------------------------------------
def drag(dv, widget, to, start=None, let_go=True):
    """Press on a widget, move the pointer to a point of the desk and let go."""
    T, left = QtCore.QEvent.Type, Qt.MouseButton.LeftButton
    at = QtCore.QPointF(widget.mapToGlobal(start or QtCore.QPoint(40, 6)))
    end = QtCore.QPointF(dv.mapToGlobal(to))
    steps = [(T.MouseButtonPress, at), (T.MouseMove, (at + end) / 2), (T.MouseMove, end)]
    if let_go:
        steps.append((T.MouseButtonRelease, end))
    for kind, g in steps:
        local = QtCore.QPointF(widget.mapFromGlobal(g.toPoint()))
        mods = Qt.KeyboardModifier.NoModifier
        ev = QtGui.QMouseEvent(kind, local, g, left, left, mods)
        QtWidgets.QApplication.sendEvent(widget, ev)


def test_a_panel_dragged_to_an_edge_is_outlined_and_docks_there(desk_view):
    dv, p = desk_view, desk_view.panel("console")
    dv.op({"op": "motion", "value": "reduced"})
    dv.op({"op": "hide", "surface": "tools"})
    drag(dv, p.bar, QtCore.QPoint(990, 300), let_go=False)
    assert dv.mark.isVisible() and dv.mark.geometry().right() > 980
    assert dv.desk.surface("console").placement == "floating"  # not yet
    outline = dv.mark.geometry()
    drag(dv, p.bar, QtCore.QPoint(990, 300))
    s = dv.desk.surface("console")
    assert (s.placement, s.area) == ("docked", "right") and not dv.mark.isVisible()
    assert p.geometry() == outline


def test_a_panel_let_go_over_the_graph_floats_under_the_pointer(desk_view):
    dv, p = desk_view, desk_view.panel("work")
    dv.op({"op": "motion", "value": "reduced"})
    drag(dv, p.bar, QtCore.QPoint(500, 200))
    assert dv.desk.surface("work").placement == "floating" and not dv.mark.isVisible()
    assert p.geometry().contains(500, 200)
    p.dock_b.click()
    assert dv.desk.surface("work").area == "left"


def test_dropped_on_a_docked_panel_they_share_and_the_line_between_moves(desk_view):
    dv = desk_view
    dv.op({"op": "motion", "value": "reduced"})
    drag(dv, dv.panel("console").bar, QtCore.QPoint(120, 60))
    assert dv.desk.beside("left") == ["console", "work"]
    edge = dv.splits["console", "work"]
    y = edge.geometry().center().y()
    assert abs(y - 350) < 4
    drag(dv, edge, QtCore.QPoint(120, y + 140), edge.rect().center())
    assert abs(dv.panel("console").height() - 484) < 6
    dv.op({"op": "float", "surface": "console"})
    assert not dv.splits


# ---- text size and the wheel (D84) --------------------------------------------------------------
def turn(widget, delta, mods=None):
    pos = QtCore.QPointF(5, 5)
    e = QtGui.QWheelEvent(
        pos, widget.mapToGlobal(pos), QtCore.QPoint(), QtCore.QPoint(0, delta),
        Qt.MouseButton.NoButton, mods or Qt.KeyboardModifier.NoModifier,
        Qt.ScrollPhase.NoScrollPhase, False,
    )  # fmt: skip
    QtWidgets.QApplication.sendEvent(widget, e)


def press(widget, key):
    mods = Qt.KeyboardModifier.ControlModifier
    e = QtGui.QKeyEvent(QtCore.QEvent.Type.KeyPress, key, mods, "")
    QtWidgets.QApplication.sendEvent(widget, e)


def test_ctrl_wheel_sizes_the_text_of_the_panel_under_the_pointer(desk_view):
    d, ctrl = desk_view.desk, Qt.KeyboardModifier.ControlModifier
    turn(desk_view.frames["work"].content, 120, ctrl)
    assert d.font("work") == 1.1 and d.font("console") == 1 and d.view["zoom"] == 1
    for _ in range(4):  # a touchpad's small parts make one step
        turn(desk_view.frames["work"].content, -30, ctrl)
    assert d.font("work") == 1
    turn(desk_view.frames["graph"].content, 120, ctrl)
    assert d.font("graph") == 1  # its own zoom


def test_ctrl_plus_and_minus_are_for_the_panel_worked_in(desk_view, qtbot):
    d, seen = desk_view.desk, []
    field = QtWidgets.QPlainTextEdit()
    desk_view.add("notes", "Notes", field, area="right")
    desk_view.activateWindow()
    field.setFocus()
    qtbot.waitUntil(field.hasFocus)
    press(field, Qt.Key.Key_Plus)
    press(field, Qt.Key.Key_Equal)
    assert d.font("notes") == 1.21
    press(field, Qt.Key.Key_Minus)
    assert d.font("notes") == 1.1 and field.toPlainText() == ""
    field.clearFocus()
    desk_view.steps["graph"] = seen.append
    desk_view.hover("graph")
    press(desk_view, Qt.Key.Key_Minus)
    assert seen == [-1] and d.font("graph") == 1


def test_the_wheel_turns_no_control_that_was_not_clicked_on(desk_view, qtbot):
    box, number = QtWidgets.QComboBox(), QtWidgets.QSpinBox()
    box.addItems(["one", "two", "three"])
    number.setValue(5)
    held = QtWidgets.QWidget()
    lay = QtWidgets.QVBoxLayout(held)
    lay.addWidget(box)
    lay.addWidget(number)
    desk_view.add("form", "Form", held, area="right")
    qtbot.waitUntil(number.isVisible)
    assert box.focusPolicy() == Qt.FocusPolicy.StrongFocus  # the wheel gives no focus either
    turn(box, -120)
    turn(number, -120)
    assert (box.currentIndex(), number.value()) == (0, 5)
    desk_view.activateWindow()
    box.setFocus()
    qtbot.waitUntil(box.hasFocus)
    turn(box, -120)
    assert box.currentIndex() == 1


def test_all_text_has_one_size_and_its_buttons(desk_view):
    controls = TextControls(desk_view)
    was = desk_view.base_px
    controls.larger.click()
    controls.larger.click()
    assert controls.level.text() == "120%" and desk_view.base_px == round(was * 1.2)
    assert f"font-size: {desk_view.base_px}px" in desk_view.panel("console").styleSheet()
    controls.level.click()
    assert controls.level.text() == "100%" and desk_view.base_px == was


def test_what_a_panel_leaves_over_does_not_move_the_desk(desk_view):
    """The wheel at the end of a list, or a press beside a button, comes to the desk too."""
    panel = next(p for p in desk_view.panels.values() if p.isVisible())
    at = QtCore.QPointF(panel.geometry().center())

    def wheel(pos):
        e = QtGui.QWheelEvent(
            pos,
            QtCore.QPointF(desk_view.mapToGlobal(pos.toPoint())),
            QtCore.QPoint(0, 0),
            QtCore.QPoint(0, -240),
            Qt.MouseButton.NoButton,
            Qt.KeyboardModifier.NoModifier,
            Qt.ScrollPhase.NoScrollPhase,
            False,
        )
        desk_view.wheelEvent(e)

    wheel(at)
    assert desk_view.desk.at_home()
    desk_view.op({"op": "pan", "x": 0.0, "y": 0.15}, animate=False)
    kept = desk_view.desk.to_json()
    assert desk_view.restore(kept) and desk_view.desk.at_home()
