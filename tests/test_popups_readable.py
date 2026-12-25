"""What is opened from inside a desk panel reads (brief 2026-12-22, popups in panels): a text box's
menu, a message box and an input dialog, for every scheme of the panel on both app palettes."""

import pytest
from graphkit_core.mwidget import design as D
from test_card_readable import _legibility  # noqa: I001 - beside this file

from qt_graphkit._qt import Qt, QtGui, QtWidgets
from qt_graphkit.widgets.look import qt_palette


@pytest.fixture(params=["light", "dark"])
def app_in(request, qapp):
    before, sheet = qapp.palette(), qapp.styleSheet()
    propagate = Qt.ApplicationAttribute.AA_UseStyleSheetPropagationInWidgetStyles
    was = qapp.testAttribute(propagate)
    qapp.setAttribute(propagate, True)
    qapp.setPalette(qt_palette(request.param))
    yield request.param
    qapp.setAttribute(propagate, was)
    qapp.setPalette(before)
    qapp.setStyleSheet(sheet)


def _reads(widget: QtWidgets.QWidget, part: QtWidgets.QWidget | None = None) -> float:
    img = widget.grab().toImage().convertToFormat(QtGui.QImage.Format.Format_RGB32)
    if part is not None:
        img = img.copy(part.geometry())
    return _legibility(img)


@pytest.mark.parametrize("plain", [True, False])
@pytest.mark.parametrize("scheme", D.SCHEMES)
def test_popups_from_a_panel_read(qtbot, app_in, scheme, plain):
    panel = QtWidgets.QFrame()
    qtbot.addWidget(panel)
    panel.setObjectName("mpanel")
    panel.setStyleSheet(D.chrome_qss(scheme) + ("" if plain else D.content_qss(scheme)))
    box = QtWidgets.QLineEdit("Pad", panel)
    panel.resize(300, 100)
    panel.show()

    menu = QtWidgets.QMenu(box)
    menu.addAction("Paste")
    said = QtWidgets.QMessageBox(box)
    said.setText("The assistant wants to save a perspective")
    ask = QtWidgets.QInputDialog(box)
    ask.setLabelText("Title:")
    for w in (menu, said, ask):
        w.show()
    qtbot.wait(20)
    assert _reads(menu) >= 4.5
    assert _reads(said, said.findChild(QtWidgets.QLabel, "qt_msgbox_label")) >= 4.5
    label = next(x for x in ask.findChildren(QtWidgets.QLabel) if x.text() == "Title:")
    assert _reads(ask, label) >= 4.5
    for w in (menu, said, ask):
        w.close()
