"""The Revelation-renderer's view (D66): it paints the core's state, follows its emphasis and
visibility, and glides between the tenses of a change with the trail's ends following."""

import pytest
from graphkit_core.revelation import background, code_change, reveal, spans_of

from qt_graphkit._qt import QtCore, QtGui
from qt_graphkit.widgets import RevelationView

SOURCE = """class Store:
    def add(self, key, text):
        text = text.strip()
        if not text:
            raise ValueError("empty")
        label = check(text)
        if key not in self.keys:
            raise KeyError(key)
        self.save(key, label)
        return label
"""
ROWS = [  # as a composite rule's repeat form gives them: the key check moves up
    {"text": "empty?", "nodes": ["body-0"], "first_line": "text = text.strip()",
     "last_line": "if not text:"},
    {"text": "checks check", "nodes": ["body-2"], "first_line": "label = check(text)",
     "last_line": "if key not in self.keys:"},
    {"text": "unknown key?", "nodes": ["body-3"], "first_line": "if key not in self.keys:",
     "last_line": "if key not in self.keys:", "moved": "up"},
    {"text": "saves", "nodes": ["body-5"], "first_line": "label = check(text)",
     "last_line": "label = check(text)"},
]  # fmt: skip


@pytest.fixture
def setup(qtbot):
    tree = spans_of(SOURCE, "Store.add", "store.py")
    change = code_change(SOURCE, "    def add(", ROWS, "store.py")
    view = RevelationView()
    qtbot.addWidget(view)
    view.resize(520, 260)
    view.show()
    qtbot.waitExposed(view)
    return tree, change, view


def row_colour(view, key) -> QtGui.QColor:
    """The mean colour of a line's band area as drawn (after the gutter)."""
    image = view.grab().toImage()
    item = view.items[key]
    top = view.mapFromScene(QtCore.QPointF(0, item.y())).y()
    x0 = int(view.metrics.code_x + 40)
    r = g = b = n = 0
    for x in range(x0, x0 + 120, 3):
        for y in range(top + 1, top + int(view.metrics.height) - 1, 2):
            c = image.pixelColor(x, y)
            r, g, b, n = r + c.red(), g + c.green(), b + c.blue(), n + 1
    return QtGui.QColor(r // n, g // n, b // n)


def test_the_view_paints_the_code(setup):
    tree, _change, view = setup
    view.set_reveal(reveal(tree))
    assert sorted(view.items) == list(range(tree.first_line, tree.last_line + 1))
    assert view.rows() == sorted(view.items)
    image = view.grab().toImage()
    bg = QtGui.QColor(background())
    painted = {
        image.pixelColor(x, y).name()
        for x in range(0, image.width(), 4)
        for y in range(0, image.height(), 4)
    }
    assert len(painted - {bg.name()}) > 5  # numbers and coloured tokens, not a blank pane
    assert not view.trail.isVisible()  # no change: no trail


def test_emphasis_and_visibility_follow_the_state(setup, qtbot):
    tree, _change, view = setup
    plain = reveal(tree)
    view.set_reveal(plain, animate=False)
    first, _ = tree.lines("body-3")
    before = row_colour(view, first)
    view.set_reveal(reveal(tree, emphasise=["span:body-3"], hide=["span:body-0"]), animate=False)
    after = row_colour(view, first)
    assert after.red() > before.red() + 8  # the amber band behind it
    body0 = range(tree.lines("body-0")[0], tree.lines("body-0")[1] + 1)
    assert all(view.items[k].opacity() == 0.0 for k in body0)
    assert view.items[first].opacity() == 1.0
    view.set_reveal(plain)  # fades back in, gliding
    qtbot.waitUntil(lambda: not view.gliding, timeout=3000)
    assert all(view.items[k].opacity() == 1.0 for k in body0)


def test_switching_the_tense_glides_and_the_trail_follows_the_code(setup, qtbot):
    tree, change, view = setup
    proposal = reveal(tree, change, "proposal")
    history = reveal(tree, change, "history")
    view.set_reveal(proposal)
    h = view.metrics.height
    moving = proposal.trail.lines[0]

    def mid(key) -> float:
        return view.items[key].y() + h / 2

    # proposal: the code is at the dot (where it is); the arrow at the gap it would go into
    assert view.trail.ends[0] == pytest.approx(mid(moving))
    gap = view.items[proposal.trail.destination.key].y()
    assert view.trail.ends[1] == pytest.approx(gap)
    start = view.items[moving].y()
    view.set_reveal(history)
    assert view.gliding
    qtbot.wait(300)
    assert view.items[moving].y() not in (start, view._to[moving][0])  # on its way
    qtbot.waitUntil(lambda: not view.gliding, timeout=3000)
    assert view.rows() == list(history.order)
    # history: the code is at the arrow (where it is now); the dot at the gap where it was
    assert view.trail.ends[1] == pytest.approx(mid(moving))
    assert view.trail.ends[0] == pytest.approx(view.items[history.trail.origin.key].y())
    assert view.items[moving].y() < start  # it moved up


def test_a_click_on_a_line_says_which(setup, qtbot):
    tree, _change, view = setup
    view.set_reveal(reveal(tree))
    key = tree.lines("body-3")[0]
    item = view.items[key]
    at = view.mapFromScene(item.mapToScene(QtCore.QPointF(view.metrics.code_x + 20, 4)))
    with qtbot.waitSignal(view.line_clicked, timeout=1000) as got:
        qtbot.mouseClick(view.viewport(), QtCore.Qt.MouseButton.LeftButton, pos=at)
    assert got.args == [key]
