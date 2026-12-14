"""The ground a stage leaves behind, and the line of stages above it (D47). The rule and the path
are ``graphkit_core.stage``.

``Ground`` covers the graph while something else has the stage: one plain colour, no picture. The
graph under it stays as it is. ``Crumbs`` is the way back: a slim line for the top of a window,
``Start: ... > Review: ...``, with a row of the host's own buttons at its right end.
"""

from __future__ import annotations

from graphkit_core.stage import Crumb, Path

from qt_graphkit._qt import Qt, QtCore, QtGui, QtWidgets, Signal


class Ground(QtWidgets.QWidget):
    """Nothing to see, and nothing to click."""

    def __init__(self, parent: QtWidgets.QWidget, under: QtWidgets.QWidget) -> None:
        super().__init__(parent)
        self.under = under
        self.setObjectName("stage-ground")
        self.setAutoFillBackground(True)
        under.installEventFilter(self)
        self.hide()

    def eventFilter(self, obj, event) -> bool:  # noqa: N802 - Qt override
        if event.type() in (QtCore.QEvent.Type.Resize, QtCore.QEvent.Type.Move):
            self.setGeometry(self.under.geometry())
        return False

    def wheelEvent(self, event) -> None:  # noqa: N802 - Qt override
        event.accept()

    def mousePressEvent(self, event) -> None:  # noqa: N802 - Qt override
        event.accept()


class Crumbs(QtWidgets.QWidget):
    """The line of stages. ``chosen(number)``: the person wants that one."""

    chosen = Signal(int)
    drawn = Signal()  # there are other buttons now
    LONGEST = (64, 48, 36, 28, 20, 14)  # characters of a title: the first that fits

    def __init__(self, parent: QtWidgets.QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("stage-path")
        self.path: Path | None = None
        self.buttons: dict[int, QtWidgets.QToolButton] = {}
        self._drawn: object = None
        self.rest = QtWidgets.QToolButton()
        self.rest.setText("...")
        self.rest.setToolTip("The other stages")
        self.rest.setPopupMode(QtWidgets.QToolButton.ToolButtonPopupMode.InstantPopup)
        self.rest.setMenu(QtWidgets.QMenu(self.rest))
        self.line = QtWidgets.QWidget()
        self.pieces = QtWidgets.QHBoxLayout(self.line)
        self.pieces.setContentsMargins(0, 0, 0, 0)
        self.pieces.setSpacing(2)
        self.tool_box = QtWidgets.QWidget()
        self.tools = QtWidgets.QHBoxLayout(self.tool_box)
        self.tools.setContentsMargins(0, 0, 0, 0)
        self.tools.setSpacing(4)
        row = QtWidgets.QHBoxLayout(self)
        row.setContentsMargins(8, 2, 8, 2)
        row.addWidget(self.line)
        row.addStretch(1)
        row.addWidget(self.tool_box)
        self.setSizePolicy(QtWidgets.QSizePolicy.Policy.Ignored, QtWidgets.QSizePolicy.Policy.Fixed)
        self.setStyleSheet(
            "QToolButton#stage-piece { border: none; border-radius: 4px; padding: 2px 6px;"
            " color: palette(link); }"
            " QToolButton#stage-piece:hover { background: palette(midlight); }"
            " QToolButton#stage-piece[where=here] { color: palette(window-text);"
            " font-weight: bold; }"
            " QToolButton#stage-piece[where=later] { color: palette(placeholder-text); }"
            " QToolButton#stage-tool { border: 1px solid palette(mid); border-radius: 5px;"
            " padding: 2px; background: palette(button); }"
            " QToolButton#stage-tool:hover { border-color: palette(highlight); }"
            " QToolButton#stage-tool:checked { background: palette(highlight);"
            " color: palette(highlighted-text); }"
        )

    def add_tool(self, like: QtWidgets.QToolButton) -> QtWidgets.QToolButton:
        """A small button at the right end that does what ``like`` does, and looks as it does."""
        b = QtWidgets.QToolButton()
        b.setObjectName("stage-tool")
        b.setIcon(like.icon())
        b.setToolTip(like.toolTip())
        b.setCheckable(True)
        b.setChecked(like.isChecked())
        b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        b.clicked.connect(lambda _=False: like.click())
        like.toggled.connect(b.setChecked)
        self.tools.addWidget(b)
        return b

    def show_path(self, path: Path) -> None:
        self.path = path
        self._draw()

    def _draw(self) -> None:
        if self.path is None:
            return
        self.ensurePolished()
        tools = self.tools.sizeHint().width() + 40
        for longest in self.LONGEST:
            line, rest = self.path.crumbs(long=longest)
            self._put(line, rest)
            if self.line.sizeHint().width() <= self.width() - tools:
                break

    def _put(self, line: list[Crumb], rest: list[Crumb]) -> None:
        looks = (tuple(line), tuple(rest))
        if looks == self._drawn:
            return
        self._drawn = looks
        while self.pieces.count():
            w = self.pieces.takeAt(0).widget()
            if w is not self.rest:
                w.hide()
                w.deleteLater()
        self.buttons = {}
        self.rest.hide()
        menu = self.rest.menu()
        menu.clear()
        for c in rest:
            menu.addAction(c.full).triggered.connect(lambda _=False, n=c.number: self._press(n))
        last = -1
        for c in line:
            if c.number:
                self.pieces.addWidget(QtWidgets.QLabel("›"))
            if c.number > last + 1:
                self.pieces.addWidget(self.rest)
                self.rest.show()
                self.pieces.addWidget(QtWidgets.QLabel("›"))
            last = c.number
            b = QtWidgets.QToolButton()
            b.setObjectName("stage-piece")
            b.setProperty("where", c.where)
            b.setText(c.text)
            b.setToolTip(c.tip)
            b.setFocusPolicy(Qt.FocusPolicy.TabFocus)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _=False, n=c.number: self._press(n))
            self.pieces.addWidget(b)
            self.buttons[c.number] = b
        if rest and last + 1 < len(self.path.stages):
            self.pieces.addWidget(QtWidgets.QLabel("›"))
            self.pieces.addWidget(self.rest)
            self.rest.show()
        for i in range(self.pieces.count()):
            w = self.pieces.itemAt(i).widget()  # its width counts now, not at the next event
            w.setFont(self.font())
            if w is not self.rest and self.line.isVisible():
                w.show()
        self.pieces.invalidate()
        self.drawn.emit()

    def _press(self, number: int) -> None:
        # the press may draw the line again, which drops the button that was pressed
        QtCore.QTimer.singleShot(0, self, lambda: self.chosen.emit(number))

    def set_font(self, font: QtGui.QFont) -> None:
        self.setFont(font)
        high = QtGui.QFontMetrics(font).height()
        for i in range(self.tools.count()):
            self.tools.itemAt(i).widget().setIconSize(QtCore.QSize(high, high))
        self._drawn = None
        self._draw()

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt override
        super().resizeEvent(event)
        if event.size().width() != event.oldSize().width():
            self._draw()


__all__ = ["Crumbs", "Ground"]
