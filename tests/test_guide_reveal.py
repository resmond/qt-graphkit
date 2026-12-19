"""The guide brings up the hidden panel a target is in (2026-12-19)."""

from qt_graphkit._qt import QtWidgets
from qt_graphkit.widgets import GuideDisplay


def test_reveal_asks_the_host_to_show_what_holds_the_target(qtbot):
    window = QtWidgets.QMainWindow()
    qtbot.addWidget(window)
    panel = QtWidgets.QFrame()
    button = QtWidgets.QPushButton("Shrink", panel)
    window.setCentralWidget(QtWidgets.QWidget())
    panel.setParent(window.centralWidget())
    window.resize(600, 400)
    window.show()
    panel.hide()
    d = GuideDisplay(window)
    d.add("panel.shrink", "Shrink", button, safe=True)
    assert not d.target("panel.shrink").visible
    assert d.reveal("panel.shrink") is False  # no host revealer: nothing happens
    asked = []

    def revealer(name, widget):
        asked.append((name, widget))
        panel.show()
        return True

    d.revealer = revealer
    assert d.reveal("panel.shrink") is True and asked == [("panel.shrink", button)]
    qtbot.waitUntil(lambda: d.target("panel.shrink").visible)
