"""The options that fold out of the speaking box (D105): a spread for each thing that is still
being found out, one option of each picked. What there is to choose is graphkit-core's
(``options``); where the bubble folds out too (``avatar.fold``).
"""

from __future__ import annotations

from collections.abc import Sequence

from graphkit_core.mwidget import design as D
from graphkit_core.options import Choices

from qt_graphkit._qt import Qt, QtCore, QtGui, QtWidgets, Signal
from qt_graphkit.widgets.look import scheme_at

FOLDS_MS = 260
SHOW = "Show me"


class OptionsBubble(QtWidgets.QFrame):
    """``shows``: the person wants to see what they picked."""

    shows = Signal()

    def __init__(self, window: QtWidgets.QWidget) -> None:
        super().__init__(window)
        self.setObjectName("guide-options")
        self.setAttribute(Qt.WidgetAttribute.WA_NoMousePropagation)
        self.setAutoFillBackground(True)
        self.inside = QtWidgets.QWidget(self)  # as large as it will be, while the bubble unfolds
        self.rows = QtWidgets.QVBoxLayout(self.inside)
        self.rows.setContentsMargins(D.SPACE[2], D.SPACE[1], D.SPACE[2], D.SPACE[1])
        self.rows.setSpacing(D.SPACE[0])
        self.buttons: dict[str, dict[str, QtWidgets.QRadioButton]] = {}
        self.show_me = QtWidgets.QPushButton(SHOW)
        self._whole = QtCore.QRect()
        self._folds = QtCore.QVariantAnimation(self)
        self._folds.setEasingCurve(QtCore.QEasingCurve.Type.OutCubic)
        self._folds.valueChanged.connect(self._unfolded)
        self.hide()

    def fill(self, names: Sequence[str], choices: Choices, moves: bool, font: QtGui.QFont) -> None:
        """``moves``: one of them is about how the box goes, so that can be shown at once."""
        self.hide()
        while self.rows.count():
            if (w := self.rows.takeAt(0).widget()) is not None:
                w.hide()
                w.deleteLater()
        self.buttons = {}
        colour = D.swatch_colour(D.STRIP.swatch, scheme_at())
        self.setStyleSheet(
            f"#guide-options {{ background: palette(window); border-radius: {D.RADII['large']}px; "
            f"border: {D.BORDER['thick']}px solid {colour}; }}"
        )
        bold = QtGui.QFont(font)
        bold.setBold(True)
        for name in names:
            spread, group = choices.spreads[name], QtWidgets.QButtonGroup(self.inside)
            title = QtWidgets.QLabel(spread.title)
            title.setFont(bold)
            self.rows.addWidget(title)
            row = self.buttons[name] = {}
            for key, says in spread.options:
                b = row[key] = QtWidgets.QRadioButton(says)
                b.setFont(font)
                b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
                b.setChecked(choices.now(name) == key)
                b.clicked.connect(lambda _=False, n=name, k=key: choices.pick(n, k))
                group.addButton(b)
                self.rows.addWidget(b)
        if moves:
            self.show_me = QtWidgets.QPushButton(SHOW)
            self.show_me.setFont(font)
            self.show_me.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            self.show_me.setToolTip("The box goes away and comes back, as you picked it")
            self.show_me.clicked.connect(self.shows)
            self.rows.addWidget(self.show_me)
        self.rows.activate()
        edge = 2 * D.BORDER["thick"]
        self.inside.resize(self.inside.sizeHint())
        self.resize(self.inside.size() + QtCore.QSize(edge, edge))

    def unfold(self, at: QtCore.QRect, beside: QtCore.QRect, ms: int) -> None:
        """At its place, out of the edge of the box ``beside`` it."""
        if self.isVisible() and at == self._whole:
            return
        self._whole = at
        start = QtCore.QRect(at)
        if at.left() >= beside.right():
            start.setWidth(1)
        elif at.right() <= beside.left():
            start.setLeft(at.right())
        elif at.top() >= beside.bottom():
            start.setHeight(1)
        else:
            start.setTop(at.bottom())
        self.show()
        self._folds.stop()
        if ms <= 0:
            self._unfolded(at)
            return
        self._folds.setDuration(ms)
        self._folds.setStartValue(start)
        self._folds.setEndValue(at)
        self._unfolded(start)
        self._folds.start()

    def settle(self) -> None:
        if self.isVisible():
            self._folds.stop()
            self._unfolded(self._whole)

    def _unfolded(self, at: QtCore.QRect) -> None:
        self.setGeometry(at)
        edge = D.BORDER["thick"]  # what is inside stays where it will be
        self.inside.move(self._whole.topLeft() - at.topLeft() + QtCore.QPoint(edge, edge))


__all__ = ["OptionsBubble"]
