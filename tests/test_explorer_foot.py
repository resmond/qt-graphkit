"""The sections that stand still under the Explorer's repositories."""

import pytest
from graphkit_core.explorer.view import Act, Row, Text
from graphkit_core.projection.sections import SectionView

from qt_graphkit._qt import Qt, QtCore, QtWidgets
from qt_graphkit.widgets import ExplorerPanel


def section(name, n, is_open=True):
    head = Row(
        f"{name}|head",
        left=(Text(name, bold=True), Text("fact", "text-dim")),
        arrow=is_open,
        click=Act("unfold", (name,)),
        acts=(Act("make", (), "Make"),),
        stay=is_open,
    )
    rows = tuple(
        Row(
            f"{name}|{i}",
            left=(Text(f"row {i}"),),
            depth=1,
            arrow=False,
            click=Act("open", (i,)),
            fold=Act("unfold", (i,)),
        )
        for i in range(n)
    )
    return SectionView(name, head, rows if is_open else ())


@pytest.fixture
def panel(qtbot):
    p = ExplorerPanel()
    whole = p.with_foot()
    qtbot.addWidget(whole)
    whole.resize(420, 600)
    p.said = []
    p.acted.connect(lambda what, args: p.said.append((what, args)))
    p.whole = whole
    whole.show()
    qtbot.waitExposed(whole)
    return p


def test_folded_is_one_line_and_open_ones_share_the_room(panel):
    foot = panel.foot
    foot.show_sections([section("A", 3, False), section("B", 2, False)])
    assert not any(s.area.isVisible() for s in foot.sections.values())
    foot.show_sections([section("A", 3), section("B", 60)])
    QtWidgets.QApplication.processEvents()
    a, b = foot.sections["A"], foot.sections["B"]
    assert a.area.height() == a.wanted()  # the small one whole, the other what is left
    assert b.area.height() < b.wanted() and foot.height() <= round(0.62 * panel.whole.height())
    was = a.rows["A|1"]
    foot.show_sections([section("A", 2), section("B", 60)])
    assert a.rows["A|1"] is was and "A|2" not in a.rows


def test_the_arrow_folds_and_the_line_opens(panel, qtbot):
    panel.foot.show_sections([section("A", 3)])
    row = panel.row("A|1")
    left = Qt.MouseButton.LeftButton
    middle = row.height() // 2
    qtbot.mouseClick(row, left, pos=QtCore.QPoint(row._arrow_end() - 3, middle))
    qtbot.mouseClick(row, left, pos=QtCore.QPoint(row.width() // 2, middle))
    assert panel.said == [("unfold", (1,)), ("open", (1,))]
    row.setFocus()
    qtbot.keyClick(row, Qt.Key.Key_Right)
    qtbot.keyClick(row, Qt.Key.Key_Return)
    assert panel.said[2:] == [("unfold", (1,)), ("open", (1,))]


def test_the_keys_go_on_into_the_sections_and_open_ones_keep_their_button(panel, qtbot):
    panel.foot.show_sections([section("A", 1), section("B", 1, False)])
    assert [b.text() for b in panel.row("A|head").buttons] == ["Make"]
    assert not panel.row("B|head").buttons
    rows = panel.line_rows()
    assert [r.row.key for r in rows] == ["A|head", "A|0", "B|head"]
    rows[0].setFocus()
    qtbot.keyClick(rows[0], Qt.Key.Key_Down)
    assert rows[1].hasFocus()
