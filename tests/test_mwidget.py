"""MWidget bars and their editor (D63), offscreen."""

import pytest
from graphkit_core.mwidget import Defaults, Item, Spec, Store

from qt_graphkit._qt import QtGui, QtWidgets
from qt_graphkit.widgets import MWidgets
from qt_graphkit.widgets.mwidget import GROUP


def specs():
    bottom = Spec(
        "bottom",
        "Bottom bar",
        "bar",
        "bottom",
        (
            Item("console", "Console", "action"),
            Item("count", "Count", "status"),
            Item("fit", "Fit all", "action", hidden=True),
            Item("missing", "Missing", "action"),
        ),
    )
    strip = Spec("strip", "Top strip", "bar", "top-right", (Item("filter", "Filter", "action"),))
    return {"bottom": bottom, "strip": strip}


@pytest.fixture
def mw(qtbot, tmp_path):
    m = MWidgets(specs(), Store(tmp_path / "own.json"), Defaults(tmp_path / "rules.json"))
    m.console = QtGui.QAction("Console", m)
    m.console.setCheckable(True)
    m.offer("bottom/console", m.console)
    m.fit = QtGui.QAction("Fit", m)
    m.offer("bottom/fit", m.fit)
    from qt_graphkit._qt import QtWidgets

    m.count = QtWidgets.QLabel("4 nodes shown")
    m.offer("bottom/count", m.count)
    m.offer("strip/filter", QtGui.QAction("Filter", m))
    for b in ("bottom", "strip"):
        qtbot.addWidget(m.bar(b))
    return m


def texts(bar):
    return [getattr(w, "text", lambda: "?")() for w in bar.shown.values()]


def test_a_bar_shows_its_items_in_order_hidden_ones_left_out(mw):
    bar = mw.bar("bottom")
    assert list(bar.shown) == ["console", "count", "missing"]
    assert bar.shown["count"] is mw.count  # the host's own part, placed in the bar


def test_an_item_not_offered_is_greyed_and_says_so(mw):
    b = mw.bar("bottom").shown["missing"]
    assert not b.isEnabled() and "not offered" in b.toolTip()


def test_a_button_follows_and_triggers_its_action(mw):
    b = mw.bar("bottom").shown["console"]
    assert b.isCheckable()
    b.click()
    assert mw.console.isChecked() and b.isChecked()
    mw.console.setEnabled(False)
    assert not b.isEnabled()


def test_moving_hiding_renaming_are_the_persons_own_and_kept(mw, tmp_path):
    mw.move("bottom", "missing", -2)
    mw.set_hidden("bottom", "fit", False)
    mw.rename("bottom", "console", "Python")
    bar = mw.bar("bottom")
    assert list(bar.shown) == ["console", "missing", "count", "fit"]
    assert bar.shown["console"].text() == "Python"
    again = Store(tmp_path / "own.json").state("bottom").layout
    assert again.labels == {"console": "Python"} and "fit" not in (again.hidden or [])
    assert mw.rules.layout("bottom").is_empty()  # the rules are untouched


def test_an_item_sent_to_another_bar_stands_there_and_comes_back(mw):
    placed = next(p for p in mw.arranged()["bottom"] if p.ref == "console")
    mw.send(placed, "strip")
    assert "console" not in mw.bar("bottom").shown
    assert list(mw.bar("strip").shown) == ["filter", "bottom/console"]
    mw.bar("strip").shown["bottom/console"].click()
    assert mw.console.isChecked()  # still the same action
    moved = next(p for p in mw.arranged()["strip"] if p.ref == "bottom/console")
    mw.send(moved, "bottom")
    assert "console" in mw.bar("bottom").shown


def test_publishing_asks_for_authority(mw, tmp_path):
    mw.rename("bottom", "console", "Python")
    with pytest.raises(PermissionError, match="no publishing authority"):
        mw.publish("bottom")
    mw.allowed = lambda: (True, "may")
    mw.publish("bottom")
    assert Defaults(tmp_path / "rules.json").layout("bottom").labels == {"console": "Python"}
    assert mw.own("bottom").is_empty()
    assert mw.bar("bottom").shown["console"].text() == "Python"  # now from the rules


def test_the_editor_lists_rows_and_publish_follows_authority(mw, qtbot):
    ed = mw.edit("bottom")
    qtbot.addWidget(ed)
    names = [
        ed.grid.itemAtPosition(i, 0).widget().text()
        for i in range(ed.grid.rowCount())
        if ed.grid.itemAtPosition(i, 0)
    ]
    assert names == ["Console", "Count", "Fit all", "Missing"]
    assert not ed.publish_button.isEnabled() and not ed.reset_button.isEnabled()
    mw.allowed = lambda: (True, "may")
    mw.rename("bottom", "count", "Nodes")
    assert ed.publish_button.isEnabled() and ed.reset_button.isEnabled()
    ed.reset_button.click()
    assert mw.own("bottom").is_empty()
    ed.close()


def test_the_editor_cannot_be_taken_for_the_settings(mw, qtbot):
    ed = mw.edit("bottom")
    qtbot.addWidget(ed)
    assert ed.windowTitle().startswith("Arrange the ") and "Edit" not in ed.windowTitle()
    assert ed.layout().itemAt(0).widget() is ed.about
    assert ed.about.text() == "This changes the bar, not the settings on it."
    assert ed.grid.itemAtPosition(0, 3).widget().text() == "show this row"
    assert not ed.isModal()  # what it changes can be tried and undone while it is open
    assert mw.editors == {"bottom": ed} and mw.edit("bottom") is ed  # one of each
    ed.close()
    assert mw.editors == {}


@pytest.mark.parametrize(
    "title, shape, says",
    [
        ("View", "card", "Arrange the View card"),
        ("Bottom bar", "bar", "Arrange the Bottom bar"),
        ("Talk panel", "card", "Arrange the Talk panel"),
        ("Quick notes", "card", "Arrange the Quick notes card"),
    ],
)
def test_the_editor_names_what_it_arranges(qtbot, tmp_path, title, shape, says):
    m = MWidgets({"x": Spec("x", title, shape)}, Store(tmp_path / "a"), Defaults(tmp_path / "b"))
    ed = m.edit("x")
    qtbot.addWidget(ed)
    assert ed.windowTitle() == says
    ed.close()


def test_a_card_is_not_a_bar(tmp_path):
    m = MWidgets({"c": Spec("c", "Card")}, Store(tmp_path / "a"), Defaults(tmp_path / "b"))
    with pytest.raises(ValueError, match="not a bar"):
        m.bar("c")


def test_a_column_bar_runs_down_and_a_part_hidden_by_a_layer_is_not_left_showing(qtbot, tmp_path):
    from qt_graphkit._qt import QtWidgets

    column = Spec(
        "panels",
        "Panel buttons",
        "bar",
        "top-right",
        (Item("cypher", "Cypher", "part"), Item("lenses", "Lenses", "part")),
        direction="column",
    )
    m = MWidgets({"panels": column}, Store(tmp_path / "own.json"), Defaults(tmp_path / "r.json"))
    holder = QtWidgets.QWidget()
    qtbot.addWidget(holder)
    buttons = {k: QtWidgets.QToolButton(holder) for k in ("cypher", "lenses")}
    for k, b in buttons.items():
        b.setToolTip(f"{k} panel")
        m.offer(f"panels/{k}", b)
    bar = m.bar("panels", holder)
    bar.show()
    holder.show()
    assert bar.row.direction() == bar.row.Direction.TopToBottom
    assert list(bar.shown) == ["cypher", "lenses"]
    m.set_hidden("panels", "lenses", True)
    assert list(bar.shown) == ["cypher"] and not buttons["lenses"].isVisible()
    m.rename("panels", "cypher", "Queries")
    assert buttons["cypher"].toolTip() == "Queries"  # an icon button shows its new name as a tip
    m.reset("panels")
    assert buttons["cypher"].toolTip() == "cypher panel" and buttons["lenses"].isVisible()


def test_the_graph_widgets_panel_buttons_stand_in_an_mwidget_column(qtbot, tmp_path):
    from qt_graphkit._qt import QtWidgets
    from qt_graphkit.widgets import GraphWidget

    gw = GraphWidget()
    qtbot.addWidget(gw)
    gw.resize(800, 600)
    gw.show()
    style = QtWidgets.QApplication.style()
    icon = style.standardIcon(style.StandardPixmap.SP_ArrowUp)
    made = {k: gw.add_panel_button(k, icon, k) for k in ("a", "b")}
    column = Spec(
        "panels",
        "Panel buttons",
        "bar",
        "top-right",
        (Item("a", "A", "part"), Item("b", "B", "part")),
        direction="column",
    )
    m = MWidgets({"panels": column}, Store(tmp_path / "own.json"), Defaults(tmp_path / "r.json"))
    for k, b in made.items():
        m.offer(f"panels/{k}", b)
    gw.set_panel_bar(m.bar("panels"))
    m.move("panels", "b", -1)
    assert list(m.bar("panels").shown) == ["b", "a"]
    assert made["b"].isVisible() and made["b"].y() < made["a"].y()
    assert gw.panel_buttons.isAncestorOf(made["a"])


def menu_window(qtbot, tmp_path):
    from qt_graphkit._qt import QtWidgets

    menu_spec = Spec(
        "menu-bar",
        "Menu bar",
        "menu",
        "top",
        (Item("file", "File", "action"), Item("view", "View", "action")),
    )
    bottom = Spec("bottom", "Bottom bar", "bar", "bottom", (Item("fit", "Fit all", "action"),))
    win = QtWidgets.QMainWindow()
    qtbot.addWidget(win)
    file_menu = win.menuBar().addMenu("&File")
    file_menu.addAction("Open")
    view_menu = win.menuBar().addMenu("&View")
    fit = QtGui.QAction("Fit all", win)
    m = MWidgets(
        {"menu-bar": menu_spec, "bottom": bottom},
        Store(tmp_path / "own.json"),
        Defaults(tmp_path / "r.json"),
    )
    m.offer("menu-bar/file", file_menu.menuAction())
    m.offer("menu-bar/view", view_menu.menuAction())
    m.offer("bottom/fit", fit)
    menus = m.menu_bar("menu-bar", win.menuBar())
    win.statusBar().addPermanentWidget(m.bar("bottom"))
    win.show()
    return win, m, menus, file_menu, fit


def test_the_menu_bar_is_drawn_from_its_mwidget_and_changes_in_place(qtbot, tmp_path):
    win, m, menus, file_menu, fit = menu_window(qtbot, tmp_path)
    texts = lambda: [a.text() for a in win.menuBar().actions()]  # noqa: E731
    assert texts() == ["&File", "&View"]  # the host's own text, keyboard letters kept
    assert win.menuBar().actions()[0].menu() is file_menu
    m.move("menu-bar", "view", -1)
    m.rename("menu-bar", "file", "&Documents")
    assert texts() == ["&View", "&Documents"]
    assert m.actions["menu-bar/file"].text() == "&File"  # the host's action keeps its name
    file_menu.setEnabled(False)
    assert not menus.shown["file"].isEnabled()
    m.set_hidden("menu-bar", "view", True)
    assert texts() == ["&Documents"]


def test_a_command_goes_to_the_menu_bar_and_a_menu_to_a_bar_as_a_drop_down(qtbot, tmp_path):
    win, m, menus, file_menu, fit = menu_window(qtbot, tmp_path)
    placed = {p.ref: p for p in m.arranged()["bottom"]}
    assert m.targets(placed["fit"]) == ["bottom", "menu-bar"]
    m.send(placed["fit"], "menu-bar")
    assert [a.text() for a in win.menuBar().actions()][-1] == "Fit all"
    with qtbot.waitSignal(fit.triggered):
        menus.shown["bottom/fit"].trigger()
    file_item = next(p for p in m.arranged()["menu-bar"] if p.ref == "file")
    m.send(file_item, "bottom")
    button = m.bar("bottom").shown["menu-bar/file"]
    assert button.menu() is file_menu and button.text() == "File"


def test_a_card_is_built_from_its_specs_items_rests_as_its_label_and_keeps_values(qtbot, tmp_path):
    from qt_graphkit._qt import QtWidgets

    spec = Spec(
        "view",
        "View",
        "card",
        "bottom-left",
        (
            Item("inside", "Text inside", "toggle"),
            Item("gap", "Gap", "slider", lo=0, hi=40, step=5, unit=" px", default=10),
            Item("shape", "Shape", "choice", choices=("box", "round")),
            Item("fit", "Fit all", "action"),
            Item("note", "Note", "toggle", hidden=True),
        ),
        summary=("gap", "shape"),
    )
    win = QtWidgets.QMainWindow()
    qtbot.addWidget(win)
    win.setCentralWidget(QtWidgets.QWidget())
    win.resize(800, 600)
    win.show()
    qtbot.waitExposed(win)
    store = Store(tmp_path / "own.json")
    m = MWidgets({"view": spec}, store, Defaults(tmp_path / "r.json"))
    inside = QtGui.QAction("Text inside", win)
    inside.setCheckable(True)
    fit = QtGui.QAction("Fit", win)
    m.offer("view/inside", inside)
    m.offer("view/fit", fit)
    card = m.make_card("view", win)
    body = m.bodies["view"]
    assert card.state == "label" and card.chip.isVisible() and not body.isVisible()
    assert card.chip.text() == "View · gap 10 px · box"
    assert card.chip.x() < win.width() // 2 and card.chip.y() > win.height() // 2  # its corner
    assert list(body.shown) == ["inside", "gap", "shape", "fit"]  # the hidden one left out
    changed = []
    m.value_changed.connect(lambda *a: changed.append(a))
    body.shown["gap"].slider.setValue(4)
    body.shown["shape"].setCurrentIndex(1)
    body.shown["shape"].activated.emit(1)
    assert changed == [("view", "gap", 20.0), ("view", "shape", 1)]
    assert card.chip.text() == "View · gap 20 px · round"
    assert Store(tmp_path / "own.json").value("view", "gap") == 20.0
    body.shown["inside"].click()
    assert inside.isChecked() and m.value("view", "inside") is True
    with qtbot.waitSignal(fit.triggered):
        body.shown["fit"].click()
    body.pin.setChecked(True)
    assert card.state == "open" and body.isVisible()
    assert m.kept_open("view")
    m.set_hidden("view", "shape", True)
    assert "shape" not in body.shown


def test_a_card_at_the_left_opens_from_its_left_edge(qtbot, tmp_path):
    from qt_graphkit._qt import QtWidgets

    spec = Spec("c", "Card", "card", "bottom-left", (Item("a", "A long action name", "action"),))
    win = QtWidgets.QMainWindow()
    qtbot.addWidget(win)
    win.setCentralWidget(QtWidgets.QWidget())
    win.resize(800, 600)
    win.show()
    qtbot.waitExposed(win)
    m = MWidgets({"c": spec}, Store(tmp_path / "o.json"), Defaults(tmp_path / "r.json"))
    card = m.make_card("c", win)
    m.bodies["c"].pin.setChecked(True)
    assert m.bodies["c"].x() == card.chip.x()


def test_neighbours_of_one_group_share_a_box_also_after_a_change(qtbot, tmp_path):
    items = tuple(
        Item(k, k.title(), "part" if k == "c" else "action", group=g)
        for k, g in (("a", ""), ("b", "g"), ("c", "g"), ("d", ""))
    )
    spec = Spec("bar", "Bar", "bar", "bottom", items)
    mw = MWidgets({"bar": spec}, Store(tmp_path / "own.json"), Defaults(tmp_path / "rules.json"))
    part = QtWidgets.QLabel("mine")
    mw.offer("bar/c", part)
    bar = mw.bar("bar")
    qtbot.addWidget(bar)
    bar.show()

    def boxed():
        return [k for k, w in bar.shown.items() if w.parentWidget().objectName() == GROUP]

    assert boxed() == ["b", "c"] and part.isVisible()
    assert bar.shown["b"].parentWidget() is bar.shown["c"].parentWidget()
    mw.rename("bar", "b", "Bee")  # drawn again: the host's part is kept
    assert boxed() == ["b", "c"] and part.isVisible() and bar.shown["c"] is part
    mw.move("bar", "d", -1)  # between them: a box each
    assert boxed() == ["b", "c"]
    assert bar.shown["b"].parentWidget() is not bar.shown["c"].parentWidget()
