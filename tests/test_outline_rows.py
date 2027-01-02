"""The outline's rows: painted from the core's state, gliding, and telling which piece was
clicked."""

import ast
from pathlib import Path

import pytest
from graphkit_core.cascade import rows as R
from graphkit_core.cascade.clauses import from_preset
from graphkit_core.cascade.store import InMemory
from graphkit_core.cascade.template import load_template
from graphkit_core.mwidget import design as D
from graphkit_core.outline import DraftFile, Outline
from graphkit_core.outline.draft import AGREED, Axis
from graphkit_core.outline.state import WORDS

from qt_graphkit._qt import Qt, QtCore
from qt_graphkit.widgets import arranger
from qt_graphkit.widgets.outline_rows import OutlineRows

WIDGETS = Path(__file__).parents[1] / "src" / "qt_graphkit" / "widgets"


@pytest.fixture
def outline(tmp_path):
    a = Axis("t", "q?")
    a.add("Several purposes", definition="More than one thing at a time. " * 8, standing=AGREED)
    a.add("Building", under="a")  # b
    a.add("Rows", under="b")  # c
    a.add("Sorting", under="a")  # d
    a.add("Refining")  # e
    d = DraftFile(tmp_path / "t.draft.yaml")
    d.write(a)
    return Outline(d, InMemory())


@pytest.fixture
def view(qtbot, outline):
    v = OutlineRows()
    qtbot.addWidget(v)
    v.resize(700, 400)
    v.show()
    qtbot.waitExposed(v)
    outline.told = lambda: v.set_state(outline.state)
    v.pressed.connect(outline.press)
    outline.told()
    v.settle()
    return v


def click(qtbot, view, key, role=R.ROW, held=Qt.KeyboardModifier.NoModifier, at=None):
    at = at or view.spot(key, role).center()
    qtbot.mouseClick(view.viewport(), Qt.MouseButton.LeftButton, held, at)


def tops(view):
    return {k: view.items[k].y() for k in view.order}


def test_it_shows_the_rows_of_the_state_in_their_order(view, outline):
    assert view.order == tuple(r.key for r in outline.state.rows)
    ys = list(tops(view).values())
    assert ys == sorted(ys) and len(set(ys)) == 5


def test_a_tiers_mini_ids_stand_directly_under_the_fold_mark_above_them(view):
    for parent, child in (("a", "b"), ("b", "c"), ("a", "d")):
        assert view.spot(child, R.ID).left() == view.spot(parent, R.FOLD).left()
    assert view.items["b"].label_x == view.items["d"].label_x


def test_with_the_mini_id_in_the_gutter_all_stand_in_one_column(view, outline):
    outline.design.store.write("row", "outline", from_preset(load_template(), "ids-in-gutter"))
    outline.design.read()
    outline.pick(())
    view.settle()
    for role in (R.ID, R.STANDING):  # against the gutter's right edge
        edges = [view.spot(k, role).right() for k in "abcde"]
        assert max(edges) - min(edges) <= 2
    inward = view.spot("b", R.FOLD).left() - view.spot("a", R.FOLD).left()
    assert inward == pytest.approx(view.measures.step, abs=1)


def test_a_click_is_told_by_the_piece_under_the_pointer(qtbot, view):
    told = []
    view.pressed.disconnect()
    view.pressed.connect(lambda *what: told.append(what))
    for role in (R.STANDING, R.ID, R.FOLD, R.HINT):
        click(qtbot, view, "a", role)
    far = QtCore.QPoint(view.viewport().width() - 20, view.spot("e").center().y())
    click(qtbot, view, "e", at=far)
    click(qtbot, view, "d", R.ID, Qt.KeyboardModifier.ShiftModifier)
    click(qtbot, view, "d", R.ID, Qt.KeyboardModifier.ControlModifier)
    assert told == [
        ("a", R.STANDING, False, False),
        ("a", R.ID, False, False),
        ("a", R.FOLD, False, False),
        ("a", R.HINT, False, False),
        ("e", R.ROW, False, False),
        ("d", R.ID, True, False),
        ("d", R.ID, False, True),
    ]


def test_rows_glide_to_a_new_arrangement_and_the_ones_that_go_fade(qtbot, view, outline):
    before = tops(view)
    click(qtbot, view, "b", R.FOLD)
    assert view.gliding and view.order == tuple("abde")
    assert view.items["d"].y() == before["d"]  # it begins where it was
    view.settle()
    assert not view.gliding and tops(view)["d"] == before["c"]
    assert "c" not in view.items
    click(qtbot, view, "b", R.FOLD)
    assert view.items["c"].opacity() < 1.0  # a new one fades in, where it will be
    view.settle()
    assert tops(view) == before and view.items["c"].opacity() == 1.0


def test_an_arrangement_that_changes_on_the_way_goes_on_from_there(view, outline):
    outline.fold(["a"], True)
    outline.fold(["a"], False)
    outline.fold(["a"], True)
    view.settle()
    assert view.order == ("a", "e") and set(view.items) == {"a", "e"}
    rows = [i for i in view.scene().items() if hasattr(i, "row")]
    assert len(rows) == 2  # nothing is left behind


def test_with_reduced_motion_the_rows_are_there_at_once_and_a_change_is_still_lit(view, outline):
    arranger.set_motion(view, "reduced")
    outline.file.do("agent", "move", lambda a: a.move("e", before="a"))
    outline.look()
    assert not view.gliding and view.order[0] == "e"
    assert view.items["e"].lit == 1.0 and view.items["a"].lit == 0.0


def test_a_row_that_changed_is_lit_and_fades(view, outline):
    outline.file.do("agent", "move", lambda a: a.move("e", before="a"))
    outline.look()
    assert view.items["e"].lit == 1.0 and not any(view.items[k].lit for k in "abcd")
    arranger.finish(view, "lit")
    assert view.items["e"].lit == 0.0


def test_a_definition_peeks_under_the_pointer_and_opens_under_the_label(qtbot, view):
    item = view.items["a"]
    closed = item.height
    rest = view.grab().toImage()
    item.hoverEnterEvent(None)
    assert view.grab().toImage() != rest and item.height == closed  # it takes no room
    item.hoverLeaveEvent(None)
    click(qtbot, view, "a")
    view.settle()
    assert len(item.lines) > 1 and item.height > closed
    assert view.items["b"].y() == item.y() + item.height
    low = QtCore.QPoint(view.spot("a").center().x(), view.spot("a").bottom() - 4)
    assert item.role_at(view.mapToScene(low) - item.pos()) == WORDS
    click(qtbot, view, "a", at=low)
    assert item.height == closed


def test_selection_boxes_tick_as_in_a_list(qtbot, view, outline):
    c = from_preset(load_template(), "usual").chosen(load_template(), "c1", "clicks.box", "left")
    c = c.chosen(load_template(), "c1", "clicks.box", "end")
    outline.design.store.write("row", "outline", c)
    outline.design.read()
    outline.pick(())
    view.settle()
    left, *_, end = [view.items["a"].spots_of(R.BOX)][0]
    assert left.left() < 20 and end.right() > view.row_width - 20
    click(qtbot, view, "b", R.BOX)
    click(qtbot, view, "d", R.BOX, Qt.KeyboardModifier.ShiftModifier)
    assert outline.picked == set("bcd")
    click(qtbot, view, "c", R.BOX, Qt.KeyboardModifier.ControlModifier)
    assert outline.picked == set("bd")


def test_the_anchors_are_drawn_as_pieces_and_keep_their_room(qtbot, view, outline):
    outline.set_anchors(True)
    view.settle()
    fold, anchor = view.spot("a", R.FOLD), view.spot("a", R.ANCHOR)
    assert not anchor.isEmpty() and anchor.left() >= fold.right() - 1
    assert view.spot("e", R.ANCHOR).isEmpty()  # nothing stands under it
    label = view.items["a"].label_x
    click(qtbot, view, "a", R.ANCHOR)
    assert outline.design.clause and view.spot("a", R.ANCHOR).isEmpty()
    assert view.items["a"].label_x == label
    plain, washed = (view.items[k].mapRectToScene(view.items[k].boundingRect()) for k in "eb")
    shot = view.grab().toImage()

    def ground(rect):
        at = view.mapFromScene(rect.topLeft())
        return shot.pixelColor(at.x() + 2, at.y() + 3).name()

    assert ground(plain) == D.colour(view.scheme, "surface")
    assert ground(washed) == D.colour(view.scheme, "accent-soft")


def test_the_rows_follow_the_panels_text(view):
    was, high = view.measures.px, view.items["a"].height
    view.setStyleSheet("font-size: 30px")
    assert view.measures.px == D.px(30, "title") != was and view.items["a"].height > high


# ---- on the source
ROWS = ("gliding_rows.py", "outline_rows.py")
# what the view may know of the core: how things look, the names of pieces, and the state
MAY_KNOW = {
    "graphkit_core.mwidget",
    "graphkit_core.cascade",
    "graphkit_core.outline.state",
}
MAY_IMPORT = {"design", "rows"}
# what the state was made from, or is for the next state: a view that reads it decides something
NOT_ASKED = {"picked", "parent", "known", "kept_ids", "mini_id", "origin", "took", "reach"}


ACTIONS = ("AGREE", "FOLDS", "DEFINE", "SELECT", "PICK", "DESIGN")


@pytest.mark.parametrize("name", ROWS)
def test_the_rows_make_no_decision_that_the_state_could_make(name):
    tree, found = ast.parse((WIDGETS / name).read_text(encoding="utf-8")), []
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and (node.module or "").startswith("graphkit_core"):
            if node.module not in MAY_KNOW:
                found.append(f"{node.lineno}: knows {node.module}")
            if not node.module.endswith(".state"):
                found += [
                    f"{node.lineno}: {a.name}" for a in node.names if a.name not in MAY_IMPORT
                ]
        if isinstance(node, ast.Attribute) and node.attr in NOT_ASKED:
            found.append(f"{node.lineno}: asks {node.attr}")
        if isinstance(node, ast.Name | ast.Attribute):
            word = getattr(node, "id", None) or getattr(node, "attr", None)
            if word in ("open", "Path", "read_text", "yaml", "json", "QTimer"):
                found.append(f"{node.lineno}: {word}")
            if isinstance(node, ast.Attribute) and node.attr in ACTIONS:
                found.append(f"{node.lineno}: what a click does: {node.attr}")
    assert not found, found


def test_it_says_where_its_words_are(view):
    words = view.words()
    assert len(words) == len(view.order) == 5
    for key, rect in zip(view.order, words, strict=True):
        assert rect.contains(view.spot(key, R.ID)) and rect.right() < view.viewport().width()
