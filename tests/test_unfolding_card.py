"""Unfolding cards (D68), offscreen: Tuning drawn the unfolding way from the core's spec. The
unfolding draft's pictured stages, as behaviour checks: the end not chosen lifted (6g/6h), the row
cursor (6f), the pace's − and +, the next level from ``…`` (4), and the title grip: pulled in,
torn and landed in a corner (7-9)."""

import pytest
from graphkit_core.authoring.preferences import OPTIONS, TUNING, Preferences, specs
from graphkit_core.mwidget import Defaults, Item, Spec, Store
from graphkit_core.mwidget import unfolding as U

from qt_graphkit._qt import Qt, QtCore, QtGui, QtWidgets
from qt_graphkit.widgets import MWidgets
from qt_graphkit.widgets.unfolding import CursorBody, Ends, UnfoldingBody


@pytest.fixture
def win(qtbot, tmp_path):
    w = QtWidgets.QMainWindow()
    w.setCentralWidget(QtWidgets.QWidget())
    w.statusBar().showMessage("ready")
    w.resize(1500, 950)
    qtbot.addWidget(w)
    w.mw = MWidgets(specs(), Store(tmp_path / "own.json"), Defaults(tmp_path / "rules.json"))
    w.mw.offer(f"{TUNING}/here", QtWidgets.QLabel("c"))
    w.tried = []
    for key in ("back", "try"):
        act = QtGui.QAction(key, w)
        act.triggered.connect(lambda _=False, key=key: w.tried.append(key))
        w.mw.offer(f"{TUNING}/{key}", act)
    w.mw.offer(f"{TUNING}/steps", QtWidgets.QLabel("steps"))
    w.mw.offer(f"{OPTIONS}/undo", QtGui.QAction("Undo", w))
    w.cards = {
        TUNING: w.mw.make_card(TUNING, w, body=CursorBody),
        OPTIONS: w.mw.make_card(OPTIONS, w, body=UnfoldingBody),
    }
    w.show()
    qtbot.waitExposed(w)
    return w


def body(win, mwidget=TUNING) -> UnfoldingBody:
    b = win.mw.bodies[mwidget]
    if not b.pin.isChecked():
        b.pin.setChecked(True)
    QtWidgets.QApplication.processEvents()
    return b


def settle(qtbot):
    qtbot.wait(20)  # the rebuild after a click runs once the click is over


def field(b, key):
    return next(w for w in b.findChildren(QtWidgets.QWidget) if w.property("field") == key)


def test_open_at_one_and_a_half_with_sections_strips_and_the_pace(win):
    b = body(win)
    assert b.isVisible() and b.zoom == 1.5 and b.level == 2  # greedy by default
    strips = [
        w.property("section") for w in b.findChildren(QtWidgets.QLabel) if w.objectName() == "strip"
    ]
    assert strips[:2] == ["Options", "Node Transition Behaviors"]
    assert field(b, "pace").slider.value() == 600
    assert b.width() >= 300 * 1.5 * 0.99  # Tuning is wider
    assert b.dots.text() == "●●○"
    assert "share:travel" not in {w.property("field") for w in b.findChildren(QtWidgets.QWidget)}


def test_the_road_not_taken_is_lifted_and_pointed_at(win, qtbot):
    b = body(win)
    b.put_cursor("revelations")
    ends = b.findChildren(Ends)[0]
    on, off = ends.ends
    assert on.isChecked() and not on.property("other") and off.property("other")
    assert ends.label.text().startswith("Off:") and ends.side == 1
    off.setChecked(True)  # 6g: animation disabled
    settle(qtbot)
    assert not Preferences.read(win.mw.value).revelations
    ends = b.findChildren(Ends)[0]
    assert ends.label.text().startswith("On:") and ends.side == 0  # the other road, now
    assert not field(b, "nodes").isEnabled() and not field(b, "pace").slider.isEnabled()
    assert field(b, "pace").fine.isEnabled()  # the fine tuning stays reachable
    ends.ends[0].setChecked(True)  # 6h: enabled again
    settle(qtbot)
    assert field(b, "nodes").isEnabled() and field(b, "pace").slider.isEnabled()


def test_the_row_cursor_unfolds_one_row_and_keys_change_it(win, qtbot):
    b = body(win)
    assert b.cursor() == "pointing"
    rows = [w for w in b.findChildren(QtWidgets.QLabel) if w.objectName() == "row"]
    assert "Revelations: enabled" in [r.text() for r in rows]
    for _ in range(5):  # 6f: down to the view's row
        qtbot.keyClick(b, Qt.Key.Key_Down)
    assert b.cursor() == "glide"
    qtbot.keyClick(b, Qt.Key.Key_Right)
    settle(qtbot)
    assert Preferences.read(win.mw.value).glide == "glides after arrival"
    rows = [w.text() for w in b.findChildren(QtWidgets.QLabel) if w.objectName() == "row"]
    assert "The view: glides after arrival" not in rows  # the cursor's row is unfolded
    qtbot.keyClick(b, Qt.Key.Key_Up)
    assert b.cursor() == "look"


def test_the_pace_nudges_and_rolls_out_the_fine_tuning(win, qtbot):
    b = body(win)
    pace = field(b, "pace")
    pace.minus.click()
    assert win.mw.value(TUNING, "pace") == 480
    pace.plus.click()
    pace.plus.click()
    assert win.mw.value(TUNING, "pace") == 690
    pace.fine.click()  # 4: the fine tuning
    settle(qtbot)
    assert b.level == 3 and b.dots.text() == "●●●"
    fields = {w.property("field") for w in b.findChildren(QtWidgets.QWidget)}
    assert {"share:travel", "steps", "hover"} <= fields
    assert U.Unfolded.read(win.mw.store, TUNING).level == 3  # kept
    b.buttons["less"].click()
    assert b.level == 2


def test_the_card_tells_how_much_of_it_shows(win):
    card, told = win.cards[TUNING], []
    assert card.showing.level == "strip"
    card.showing_changed.connect(lambda s: told.append((s.level, s.for_a_moment)))
    b = body(win)
    b.buttons["more"].click()
    b.buttons["less"].click()
    b.pin.setChecked(False)
    card.rest()
    assert told[:3] == [("open", False), ("full", False), ("open", False)]
    assert told[-1] == ("strip", False)


def test_try_a_move_and_back_are_the_hosts_actions(win):
    b = body(win)
    row = field(b, "try")
    buttons = {x.text(): x for x in row.findChildren(QtWidgets.QPushButton)}
    buttons["Try a move ▶"].click()
    buttons["◀ Back"].click()
    assert win.tried == ["try", "back"]


def test_the_grip_shrinks_grows_tears_and_lands(win, qtbot):
    b = body(win)
    corner = b.corner
    assert corner == "bottom-left"
    g0 = QtCore.QPointF(b.mapToGlobal(QtCore.QPoint(20, 12)))
    b.grab_start(g0)
    b.grab_move(g0 + QtCore.QPointF(-60, 60))  # 7: into its corner (down and left)
    assert b.zoom < 1.5
    b.grab_end(g0 + QtCore.QPointF(-60, 60))
    assert U.Unfolded.read(win.mw.store, TUNING).zoom == b.zoom  # kept
    z = b.zoom
    g0 = QtCore.QPointF(b.mapToGlobal(QtCore.QPoint(20, 12)))
    b.grab_start(g0)
    far = g0 + QtCore.QPointF(1200, -900)  # 8: away and further: torn free
    for i in range(1, 21):
        b.grab_move(g0 + (far - g0) * (i / 20))
    assert b.grab["torn"] and b.zoom == z
    room = win.rect()
    top_right = QtCore.QPointF(win.mapToGlobal(QtCore.QPoint(room.right() - 40, 60)))
    b.grab_move(top_right)
    b.move(room.right() - b.width() // 2 - 120, 120 - b.height() // 2)  # its centre near there
    b.grab_end(top_right)  # 9: drawn into the top right
    assert b.corner == "top-right"
    assert U.Unfolded.read(win.mw.store, TUNING).corner == "top-right"


def test_one_card_per_corner(win):
    tuning, options = body(win, TUNING), body(win, OPTIONS)
    tuning.land("bottom-right")  # where Options stands
    assert tuning.corner == "bottom-right"
    assert not win.cards[OPTIONS].presence.open  # sent to rest
    assert options.corner == "bottom-right"  # its own corner, for when it comes back


def test_few_choices_are_radios_in_a_plain_unfolding_card(win):
    b = body(win, OPTIONS)
    radios = [r.text() for r in b.findChildren(QtWidgets.QRadioButton)]
    assert "noun phrase" in radios and "fill their row" in radios
    assert not b.findChildren(QtWidgets.QComboBox)  # every choice here has four or fewer


def test_a_hosts_toggle_and_part_work_in_an_unfolding_card(qtbot, tmp_path):
    """The host's action is what a toggle changes and shows, whoever changed it; a part lent by
    the host is still the host's after the card was drawn again."""
    items = (Item("show", "Show:", "part", look="named"), Item("inside", "Inside", "toggle"))
    spec = Spec("view", "View", "card", "bottom-left", items, summary=("inside",))
    w = QtWidgets.QMainWindow()
    qtbot.addWidget(w)
    w.resize(800, 600)
    mw = MWidgets({"view": spec}, Store(tmp_path / "own.json"), Defaults(tmp_path / "rules.json"))
    action, part = QtGui.QAction("Inside", w), QtWidgets.QComboBox()
    action.setCheckable(True)
    mw.offer("view/inside", action)
    mw.offer("view/show", part)
    card = mw.make_card("view", w, UnfoldingBody)
    w.show()
    b = mw.bodies["view"]
    b.pin.setChecked(True)
    said = []
    mw.value_changed.connect(lambda *a: said.append(a))
    field(b, "inside").findChild(QtWidgets.QCheckBox).click()
    assert action.isChecked() and said == [("view", "inside", True)]
    assert card.chip.text() == "View · inside on"
    action.trigger()  # from the host's menu
    assert not field(b, "inside").findChild(QtWidgets.QCheckBox).isChecked()
    assert card.chip.text() == "View · inside off"
    for again in (b.rebuild, lambda: mw.reset("view")):  # the card alone, all of them
        again()
        qtbot.wait(20)  # what the card drew before is deleted by now
    assert part.isVisible() and part.parentWidget().isAncestorOf(part)
    names = [x.text() for x in b.findChildren(QtWidgets.QLabel, "name")]
    assert "Show" in names  # on the left, without its colon; the part is its value


def test_a_toggle_greyed_by_the_host_says_why(qtbot, tmp_path):
    spec = Spec("view", "View", "card", items=(Item("inside", "Inside", "toggle", tip="What"),))
    window = QtWidgets.QMainWindow()
    qtbot.addWidget(window)
    mw = MWidgets({"view": spec}, Store(tmp_path / "s.json"), Defaults(tmp_path / "rules.json"))
    action = QtGui.QAction("Inside", window)
    action.setCheckable(True)
    mw.offer("view/inside", action)
    mw.make_card("view", window, UnfoldingBody)
    b = mw.bodies["view"]
    row = [b.findChild(QtWidgets.QLabel, "name"), b.findChild(QtWidgets.QCheckBox)]
    assert all(x.isEnabled() and x.toolTip() == "What" for x in row)
    action.setToolTip("Not here")
    action.setEnabled(False)
    assert all(not x.isEnabled() and x.toolTip() == "Not here" for x in row)
    action.setEnabled(True)
    assert all(x.isEnabled() and x.toolTip() == "What" for x in row)


def test_what_belongs_to_a_label_is_stepped_in_and_its_values_stand_in_one_column(qtbot, tmp_path):
    """The style guide's labels (D79): strong and soft, names left, values in one column."""
    graph = "Graph <1>"
    items = (
        Item("show", "Show:", "part", look="named", section=graph),
        Item("inside", "Text inside nodes", "toggle", section=graph),
        Item("follow", "Follow", "toggle", section=graph),
        Item("fit", "Fit graph", "action", section=graph),
    )
    spec = Spec("view", "View", "card", items=items)
    window = QtWidgets.QMainWindow()
    qtbot.addWidget(window)
    window.resize(900, 700)
    mw = MWidgets({"view": spec}, Store(tmp_path / "s.json"), Defaults(tmp_path / "rules.json"))
    combo, said = QtWidgets.QComboBox(), ["4 nodes"]
    mw.offer("view/show", combo)
    mw.offer("view/fit", QtGui.QAction("Fit graph", window))
    mw.offer_fact("view/Graph <1>", lambda: said[0])
    card = mw.make_card("view", window, UnfoldingBody)
    window.show()
    qtbot.waitExposed(window)
    card.open()
    qtbot.wait(20)
    b = card.panel
    label = b.findChild(QtWidgets.QLabel, "strip")
    assert "&lt;1&gt;" in label.text() and "4 nodes" in label.text()
    said[0] = "5 nodes"
    mw.refresh_facts()
    assert "5 nodes" in label.text()
    card.rest()
    said[0] = "6 nodes"
    mw.refresh_facts()
    card.open()  # what changed while it was away is said when it comes back
    assert "6 nodes" in b.findChild(QtWidgets.QLabel, "strip").text()

    def left(w):
        return w.mapTo(b, QtCore.QPoint(0, 0)).x()

    def right(w):
        return left(w) + w.width()

    label = b.findChild(QtWidgets.QLabel, "strip")
    names = b.findChildren(QtWidgets.QLabel, "name")
    fit = next(x for x in b.findChildren(QtWidgets.QPushButton) if x.text() == "Fit graph")
    boxes = b.findChildren(QtWidgets.QCheckBox)
    assert [n.text() for n in names] == ["Show", "Text inside nodes", "Follow"]
    assert {left(n) for n in names} == {left(fit)} and left(fit) - left(label) >= 20
    assert left(fit) - left(label) == right(label) - right(fit)  # the same from both sides
    assert len({left(x) for x in (combo, *boxes)}) == 1  # one column of values
    assert [x.accessibleName() for x in boxes] == ["Text inside nodes", "Follow"]
    was = boxes[0].isChecked()
    qtbot.mouseClick(names[1], QtCore.Qt.MouseButton.LeftButton)  # the name ticks its box
    qtbot.wait(20)
    assert b.findChildren(QtWidgets.QCheckBox)[0].isChecked() is not was


def test_a_hosts_choice_is_shown_changed_and_not_kept(qtbot, tmp_path):
    item = Item("scheme", "Scheme", "choice", choices=("dark", "light"), look="named")
    spec = Spec("card", "Card", "card", "bottom-left", (item,))
    w = QtWidgets.QMainWindow()
    qtbot.addWidget(w)
    store = Store(tmp_path / "own.json")
    mw = MWidgets({"card": spec}, store, Defaults(tmp_path / "rules.json"))
    host = {"scheme": "light"}
    mw.offer_choice("card/scheme", lambda: host["scheme"], lambda v: host.update(scheme=v))
    mw.make_card("card", w, UnfoldingBody)
    b = mw.bodies["card"]

    def chosen():
        return [x.text() for x in b.findChildren(QtWidgets.QPushButton, "seg") if x.isChecked()]

    assert chosen() == ["light"]
    next(x for x in b.findChildren(QtWidgets.QPushButton, "seg") if x.text() == "dark").click()
    assert host == {"scheme": "dark"} and store.value("card", "scheme", None) is None
    qtbot.waitUntil(lambda: chosen() == ["dark"])
    host["scheme"] = "light"  # elsewhere
    mw.refresh("card")
    qtbot.waitUntil(lambda: chosen() == ["light"])
