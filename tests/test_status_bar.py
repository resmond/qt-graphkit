"""A host makes its status bar taller (offscreen): what stands in and over the bar follows, and
nothing here lowers it again."""

import pytest
from graphkit_core.mwidget import Defaults, Item, Spec, Store

from qt_graphkit._qt import QtCore, QtGui, QtWidgets
from qt_graphkit.widgets import GuideDisplay, MWidgets
from qt_graphkit.widgets.overlays import MessageBubble

TALL = 60
SHEET = "QStatusBar > QWidget { font-size: 23px; }"


class Strut(QtWidgets.QWidget):
    """A host's item that holds the bar open."""

    height_ = 0

    def set_height(self, height):
        self.height_ = height
        self.setFixedSize(4, height)
        self.updateGeometry()

    def sizeHint(self):  # noqa: N802 - Qt override
        return QtCore.QSize(4, self.height_)

    minimumSizeHint = sizeHint  # noqa: N815 - Qt override


@pytest.fixture
def host(qtbot):
    window = QtWidgets.QMainWindow()
    qtbot.addWidget(window)
    window.setCentralWidget(QtWidgets.QWidget())
    window.strut = Strut()
    window.statusBar().addPermanentWidget(window.strut)
    window.resize(900, 600)
    window.display = GuideDisplay(window)
    window.show()
    qtbot.waitExposed(window)
    window.display.receding.start()
    window.display.receding._timer.stop()
    settle()
    yield window
    window.display.clear()


def settle():
    for _ in range(6):
        QtWidgets.QApplication.processEvents()


def test_the_bar_stays_as_tall_as_its_items_and_the_chip_is_in_it(host):
    bar, chip = host.statusBar(), host.display.receding.chip
    assert bar.geometry().contains(chip.geometry())
    host.strut.set_height(TALL)  # the window keeps its size
    settle()
    assert bar.height() >= TALL and bar.geometry().contains(chip.geometry())
    host.display.receding.place()
    settle()
    assert bar.height() >= TALL
    host.strut.set_height(TALL + 30)
    settle()
    assert bar.height() >= TALL + 30 and bar.geometry().contains(chip.geometry())
    host.strut.set_height(0)
    settle()
    assert chip.height() + 4 <= bar.height() < TALL  # and back: as high as the chip needs


def test_the_chip_keeps_out_of_the_hosts_margins(host):
    bar, chip = host.statusBar(), host.display.receding.chip
    bar.setContentsMargins(8, 4, 8, 14)
    settle()
    inner = bar.contentsRect().translated(bar.pos())
    assert inner.top() <= chip.y() and chip.geometry().bottom() <= inner.bottom()


def test_a_minimum_the_host_set_is_kept(host):
    bar, chip = host.statusBar(), host.display.receding.chip
    bar.setMinimumHeight(TALL)
    settle()
    host.display.receding.place()
    settle()
    assert bar.height() >= TALL and bar.geometry().contains(chip.geometry())
    bar.setMinimumHeight(0)
    settle()
    assert bar.height() < TALL


def test_a_bubble_over_the_window_moves_up_with_the_bar(host):
    bubble = MessageBubble(host)
    bubble.setText("hello")
    settle()
    host.strut.set_height(TALL)
    settle()
    assert bubble.geometry().bottom() < host.statusBar().y()


def test_another_status_bar_is_followed_too(host):
    host.setStatusBar(QtWidgets.QStatusBar())
    settle()
    strut = Strut()
    host.statusBar().addPermanentWidget(strut)
    strut.show()
    strut.set_height(TALL)
    settle()
    bar, chip = host.statusBar(), host.display.receding.chip
    assert bar.height() >= TALL and bar.geometry().contains(chip.geometry())


@pytest.mark.parametrize("how", ["sheet", "font"])
def test_the_bars_buttons_take_the_hosts_font_also_when_made_again(host, tmp_path, how):
    spec = Spec("bottom", "Bottom bar", "bar", "bottom", (Item("c", "Console", "action"),))
    mw = MWidgets({"bottom": spec}, Store(tmp_path / "own"), Defaults(tmp_path / "rules"))
    mw.offer("bottom/c", QtGui.QAction("Console", host))
    row = mw.bar("bottom")
    host.statusBar().addPermanentWidget(row)
    settle()
    own = row.shown["c"].font()
    assert own == QtWidgets.QApplication.font(row.shown["c"])  # nothing given: its own
    if how == "sheet":
        host.statusBar().setStyleSheet(SHEET)
    else:
        font = QtGui.QFont(row.font())
        font.setPixelSize(23)
        row.setFont(font)
    settle()
    assert row.shown["c"].font().pixelSize() == 23
    mw.rename("bottom", "c", "Python")  # drawn again
    settle()
    assert row.shown["c"].text() == "Python" and row.shown["c"].font().pixelSize() == 23
    if how == "sheet":
        host.statusBar().setStyleSheet("")
        settle()
        assert row.shown["c"].font() == own


def test_a_label_that_moves_into_the_bar_gives_back_the_room_it_took_over_it(host):
    """Else the bar stays as low as the label alone needed, whatever is put in it later."""
    bar, card = host.statusBar(), host.display.receding
    host.strut.set_height(0)
    settle()
    assert bar.minimumHeight() > 0  # taken while the label stood over the empty bar
    card.sit()
    assert bar.minimumHeight() == 0
    host.strut.set_height(TALL)
    settle()
    assert bar.height() >= TALL


def test_a_label_that_moves_into_the_bar_keeps_the_hosts_minimum(host):
    bar = host.statusBar()
    bar.setMinimumHeight(TALL)
    settle()
    host.display.receding.sit()
    assert bar.minimumHeight() == TALL
