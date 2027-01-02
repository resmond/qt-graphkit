"""The outline panel: its design anchors, the clause card beside it, and its activity paused."""

import ast
from pathlib import Path

import pytest
from graphkit_core.cascade import rows as R
from graphkit_core.cascade.design import LATER, NO_ROOM, Table
from graphkit_core.cascade.store import InMemory
from graphkit_core.cascade.template import MATCH
from graphkit_core.components import words as W
from graphkit_core.mwidget import Refused
from graphkit_core.outline import DraftFile
from graphkit_core.outline.draft import Axis
from graphkit_core.outline.state import TAKEN

from qt_graphkit._qt import Qt, QtWidgets
from qt_graphkit.widgets.channel import channel
from qt_graphkit.widgets.outline_panel import OPTION, OutlinePanel

WIDGETS = Path(__file__).parents[1] / "src" / "qt_graphkit" / "widgets"
FILES = ("outline_panel.py", "clause_card.py", "outline_rows.py", "gliding_rows.py", "flow.py")


def draft(folder, name="t") -> DraftFile:
    a = Axis(name, "q?")
    a.add("Several purposes", definition="More than one thing at a time.")
    a.add("Building", under="a")  # b
    a.add("Rows", under="b")  # c
    a.add("Sorting", under="a")  # d
    a.add("Refining")  # e
    d = DraftFile(folder / f"{name}.draft.yaml")
    d.write(a)
    return d


@pytest.fixture
def window(qtbot):
    w = QtWidgets.QWidget()
    qtbot.addWidget(w)
    w.resize(1600, 800)
    w.show()
    qtbot.waitExposed(w)
    return w


def a_panel(window, file, **more) -> OutlinePanel:
    p = OutlinePanel(file, window, store=more.pop("store", None) or InMemory(), **more)
    p.setGeometry(0, 0, 600, 800)
    p.show()
    p.rows.settle()
    return p


@pytest.fixture
def panel(window, tmp_path):
    return a_panel(window, draft(tmp_path))


def press(qtbot, panel, name):
    w, rect = panel.spot(name)
    qtbot.mouseClick(w, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, rect.center())


def click(qtbot, panel, part):
    qtbot.mouseClick(panel.card.part(part), Qt.MouseButton.LeftButton)


def drawn(panel, key, role=R.ID):
    row = panel.outline.state.row(key)
    return [p.text for run in row.pieces.values() for p in run if p.role == role and p.drawn]


def test_the_option_in_the_panels_menu_turns_the_anchors_on_and_off(panel):
    def option():
        menu = QtWidgets.QMenu(panel)
        panel.options(menu)
        return next(a for a in menu.actions() if a.text() == OPTION)

    assert panel.spot("head") is None and panel.spot("a/anchor") is None
    option().trigger()
    assert option().isChecked() and panel.spot("head") and panel.spot("a/anchor")
    assert panel.spot("a/fold")  # folding is not lost
    assert panel.spot("c/anchor") is None  # nothing stands under it
    option().trigger()
    assert not option().isChecked() and panel.spot("head") is None


def test_an_anchor_opens_the_clause_beside_the_panel_and_the_marks_go(qtbot, panel):
    panel.set_anchors(True)
    press(qtbot, panel, "a/anchor")
    assert panel.card.isVisible() and not panel.card.geometry().intersects(panel.geometry())
    assert panel.window().rect().contains(panel.card.geometry())
    assert panel.spot("head") is None and panel.spot("a/anchor") is None
    assert [r.key for r in panel.outline.state.rows if r.wash == TAKEN] == ["b", "d"]
    assert "Several purposes" in panel.card.title.text()


def test_a_choice_is_previewed_in_the_panel_and_kept_when_it_is_accepted(qtbot, panel):
    store = panel.outline.design.store
    panel.set_anchors(True)
    press(qtbot, panel, "head")
    click(qtbot, panel, "mini-id.stays=position")  # a sequence governs the ids that follow it
    click(qtbot, panel, "mini-id.sequence=numbers")
    assert drawn(panel, "a")[0].startswith("1")
    assert panel.card.part("mini-id.sequence=numbers").property("state") == "on"
    assert panel.card.part("mini-id.sequence=letters").property("state") == "off"
    assert "1, 2, 3" in panel.card.part("mini-id").text()
    assert store.read("row", "outline") is None  # nothing is kept yet
    click(qtbot, panel, "accept")
    assert not panel.card.isVisible() and store.read("row", "outline") is not None
    assert drawn(panel, "a")[0].startswith("1") and panel.spot("a/anchor")  # the marks are back


def test_cancel_and_esc_throw_the_edit_away_and_esc_again_leaves_design_mode(qtbot, panel):
    panel.set_anchors(True)
    for how in ("cancel", "esc"):
        press(qtbot, panel, "head")
        click(qtbot, panel, "mini-id.delimiter=curly")
        assert drawn(panel, "a")[0].endswith("}")
        if how == "cancel":
            click(qtbot, panel, "cancel")
        else:
            qtbot.keyClick(panel.card, Qt.Key.Key_Escape)
        assert not panel.card.isVisible() and drawn(panel, "a")[0].endswith(")")
        assert panel.outline.design.anchors
    qtbot.keyClick(panel.rows.viewport(), Qt.Key.Key_Escape)
    assert not panel.outline.design.on and panel.spot("head") is None


def test_esc_is_not_taken_where_there_is_nothing_to_leave(qtbot, window, panel):
    got = []

    class Above(QtWidgets.QWidget):
        def keyPressEvent(self, e):  # noqa: N802 - Qt override
            got.append(e.key())

    above = Above(window)
    panel.setParent(above)
    above.show()
    panel.show()
    qtbot.keyClick(panel.rows.viewport(), Qt.Key.Key_Escape)
    assert got == [Qt.Key.Key_Escape]


def test_the_palette_follows_the_bubble_and_says_what_comes_from_above(qtbot, panel):
    panel.set_anchors(True)
    press(qtbot, panel, "a/anchor")
    card = panel.card
    from_above = card.part("mini-id.sequence=letters")
    assert from_above.property("state") == "above" and "from tier 1" in from_above.text()
    click(qtbot, panel, "signs")
    assert card.part("signs").property("selected") and not card.part("mini-id").property("selected")
    assert card.part("signs.standing=end") and card.part("mini-id.sequence=letters") is None
    click(qtbot, panel, MATCH)
    assert card.part("match=leaves")


def test_one_clause_is_open_at_a_time_on_all_panels_that_share_a_table(qtbot, window, tmp_path):
    table = Table()
    one = a_panel(window, draft(tmp_path, "one"), table=table)
    two = a_panel(window, draft(tmp_path, "two"), table=table)
    two.move(1000, 0)
    for p in (one, two):
        p.set_anchors(True)
    one.open_clause(None)
    two.open_clause("a")
    assert not one.card.isVisible() and one.outline.design.anchors
    assert two.card.isVisible() and not two.card.geometry().intersects(two.geometry())


def test_where_no_side_has_room_no_clause_is_opened_and_it_is_said(window, panel):
    panel.setGeometry(window.rect())
    panel.set_anchors(True)
    panel.open_clause(None)
    assert not panel.card.isVisible() and not panel.outline.design.clause
    assert NO_ROOM in panel.foot.text()


def test_the_card_goes_along_with_its_panel(qtbot, window, panel):
    panel.set_anchors(True)
    panel.open_clause(None)
    panel.setGeometry(900, 0, 700, 800)
    qtbot.waitUntil(lambda: panel.card.geometry().right() < 900)
    panel.hide()
    qtbot.waitUntil(lambda: not panel.card.isVisible())
    assert panel.outline.design.clause  # what was being edited is not lost
    panel.show()
    qtbot.waitUntil(panel.card.isVisible)
    panel.setGeometry(window.rect())
    qtbot.waitUntil(lambda: not panel.card.isVisible())
    assert NO_ROOM in panel.foot.text()
    panel.setGeometry(0, 0, 600, 800)
    qtbot.waitUntil(panel.card.isVisible)
    assert NO_ROOM not in panel.foot.text()


def test_its_activity_is_paused_while_the_anchors_are_on(qtbot, panel):
    file = panel.outline.file
    assert panel.looks.isActive()
    panel.set_anchors(True)
    assert not panel.looks.isActive()
    file.do("agent", "add", lambda a: a.add("New"))
    assert not panel.outline.look() and len(panel.outline.state.rows) == 5
    panel.set_anchors(False)
    assert panel.looks.isActive() and len(panel.outline.state.rows) == 6


def test_a_host_that_cannot_pause_is_asked_and_the_person_is_told(window, tmp_path):
    class Host:
        def pause(self):
            return False

        def resume(self):
            raise AssertionError("it was never paused")

    p = a_panel(window, draft(tmp_path), pausing=Host())
    assert not p.set_anchors(True) and p.spot("head") is None
    assert LATER in p.foot.text() and p.looks.isActive()


def test_a_change_to_the_file_is_seen(qtbot, panel):
    panel.outline.file.do("agent", "add", lambda a: a.add("New"))
    qtbot.waitUntil(lambda: len(panel.outline.state.rows) == 6)
    assert "an assistant" in panel.foot.text()


def test_the_card_is_a_described_component_with_one_door_and_tells_its_events(qtbot, panel):
    told = []

    def hear(event, _widget):
        told.append((event.what, event.by))

    channel().told.connect(hear)
    panel.set_anchors(True)
    panel.open_clause(None)
    card = panel.card
    assert card.describes.role == "dialog" and card.describes.holds_work
    with pytest.raises(Refused):  # the person opened it: an agent does not put it away
        card.op({"op": "show", "to": W.HIDDEN, "by": W.AGENT}, strict=True)
    assert card.isVisible()
    assert card.op({"op": "show", "to": W.HIDDEN, "by": W.SCRIPT})
    assert not card.isVisible() and not panel.outline.design.clause
    assert not card.op({"op": "show", "to": W.OPEN})  # it is opened at an anchor
    channel().told.disconnect(hear)
    assert (W.OPENED, W.HAND) in told and [w for w, _ in told].count(W.CLOSED) == 1


def test_it_says_what_stands_round_the_rows(qtbot, panel):
    assert "q?" in panel.head.text() and "proposed" in panel.foot.text()
    qtbot.mouseClick(panel.fold, Qt.MouseButton.LeftButton)
    assert [r.key for r in panel.outline.state.rows] == ["a", "e"] and panel.fold.isChecked()
    qtbot.mouseClick(panel.definitions, Qt.MouseButton.LeftButton)
    assert panel.outline.state.row("a").opened


def test_without_a_draft_it_says_so_and_offers_nothing(window):
    p = OutlinePanel(None, window)
    p.show()
    assert "No draft" in p.head.text() and not p.fold.isEnabled()
    assert not p.set_anchors(True) and p.spot("head") is None


def test_the_card_follows_the_panels_text(panel):
    panel.set_anchors(True)
    panel.open_clause(None)
    small = panel.card.sizes()
    font = panel.font()
    font.setPixelSize(font.pixelSize() * 2 if font.pixelSize() > 0 else 30)
    panel.setFont(font)
    assert panel.card.sizes()[0][1] > small[0][1]


@pytest.mark.parametrize("name", FILES)
def test_these_files_keep_no_timer_and_read_nothing_private_of_another(name):
    tree = ast.parse((WIDGETS / name).read_text(encoding="utf-8"))
    own = {n.name for n in tree.body if isinstance(n, ast.ClassDef)}
    found = []
    for node in ast.walk(tree):
        word = getattr(node, "attr", None) or getattr(node, "id", None)
        if word and (word.startswith("QTimer") or word.endswith("Animation")):
            found.append(f"{node.lineno}: {word}")
        if isinstance(node, ast.Attribute) and node.attr.startswith("_"):
            mine = isinstance(node.value, ast.Name) and node.value.id in ("self", "cls", *own)
            if not mine and not node.attr.startswith("__"):
                found.append(f"{node.lineno}: {ast.unparse(node)}")
    assert not found, found


def test_the_card_decides_nothing_about_a_clause():
    """What a clause says, what reaches it and how it is kept is graphkit-core's."""
    source = (WIDGETS / "clause_card.py").read_text(encoding="utf-8")
    for word in ("Cascade", "reaching", "Store", "Template", "traverse", "work_out"):
        assert word not in source, word
