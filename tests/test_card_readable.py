"""The floating card's content follows the card, not the desk panel around it (brief
2026-12-21, part 2): a properties grid inside a ``FloatingCard`` inside a ``QFrame#mpanel`` styled
by ``design.content_qss`` reads at least WCAG 3:1, unselected rows and the header, for every tone
and both app palettes."""

from collections import Counter

import pytest
from graphkit_core.model import Node
from graphkit_core.mwidget import design as D

from qt_graphkit._qt import Qt, QtGui, QtWidgets
from qt_graphkit.widgets.overlays import FloatingCard
from qt_graphkit.widgets.property_panel import PropertyPanel


def _lum(c: QtGui.QColor) -> float:
    def ch(v: int) -> float:
        s = v / 255
        return s / 12.92 if s <= 0.03928 else ((s + 0.055) / 1.055) ** 2.4

    return 0.2126 * ch(c.red()) + 0.7152 * ch(c.green()) + 0.0722 * ch(c.blue())


def _contrast(a: QtGui.QColor, b: QtGui.QColor) -> float:
    la, lb = sorted((_lum(a), _lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def _legibility(img: QtGui.QImage) -> float:
    """The ground is the commonest colour; the text the pixel farthest from it."""
    seen = Counter(img.pixel(x, y) for x in range(img.width()) for y in range(img.height()))
    ground = QtGui.QColor(seen.most_common(1)[0][0])
    return max(_contrast(ground, QtGui.QColor(p)) for p in seen)


def _palette(dark: bool) -> QtGui.QPalette:
    pal = QtGui.QPalette()
    if dark:
        ink, ground = (
            QtGui.QColor(D.colour("dark", "text")),
            QtGui.QColor(D.colour("dark", "surface")),
        )
        for role in (QtGui.QPalette.ColorRole.WindowText, QtGui.QPalette.ColorRole.Text,
                     QtGui.QPalette.ColorRole.ButtonText):  # fmt: skip
            pal.setColor(role, ink)
        for role in (QtGui.QPalette.ColorRole.Window, QtGui.QPalette.ColorRole.Base,
                     QtGui.QPalette.ColorRole.Button):  # fmt: skip
            pal.setColor(role, ground)
    return pal


@pytest.mark.parametrize("plain", [True, False])
@pytest.mark.parametrize("dark_app", [False, True])
@pytest.mark.parametrize("scheme", D.SCHEMES)
def test_the_grid_in_a_floating_card_reads_under_every_tone(qtbot, scheme, dark_app, plain):
    app = QtWidgets.QApplication.instance()
    before, sheet = app.palette(), app.styleSheet()
    # as the app sets them: a style sheet's text colour reaches the widgets inside, like a palette
    propagate = Qt.ApplicationAttribute.AA_UseStyleSheetPropagationInWidgetStyles
    was = app.testAttribute(propagate)
    app.setAttribute(propagate)
    app.setStyleSheet("QSplitter::handle { background: palette(mid); }")
    app.setPalette(_palette(dark_app) if dark_app else app.style().standardPalette())
    try:
        panel = QtWidgets.QFrame()
        panel.setObjectName("mpanel")
        panel.setStyleSheet(D.chrome_qss(scheme) + ("" if plain else D.content_qss(scheme)))
        qtbot.addWidget(panel)
        panel.resize(600, 400)
        view = QtWidgets.QPlainTextEdit(panel)
        view.resize(600, 400)
        card = FloatingCard("Properties", view, panel)
        grid = PropertyPanel()
        card.set_content(grid)
        grid.show_node(Node("n1", "Thing", "A thing", {"size": 12, "colour": "red"}))
        grid.clearSelection()
        card.setGeometry(10, 10, 360, 300)
        panel.show()
        card.show()
        qtbot.waitExposed(panel)
        shot = grid.viewport().grab().toImage()
        rect = grid.visualItemRect(grid.item(3, 1))  # an unselected value cell
        assert _legibility(shot.copy(rect)) >= 3.0, "an unselected row"
        header = grid.horizontalHeader()
        assert _legibility(header.grab().toImage()) >= 3.0, "the header"
        title = card.grab().toImage().copy(card.title.geometry().translated(card.title_bar.pos()))
        assert _legibility(title) >= 3.0, "the card's title"
    finally:
        app.setStyleSheet(sheet)
        app.setPalette(before)
        app.setAttribute(propagate, was)
