"""The options that fold out of the speaking box (D105): a spread for each thing that is still
being found out, one option of each picked. What there is to choose is graphkit-core's
(``options``); where the bubble folds out too (``options.fold``).

A pick counts at once. **Show me** shows it, and then the bubble offers the next round around it;
**Compare** shows the pick before and then this one; **Settled** makes room for the next question
(D106).
"""

from __future__ import annotations

from collections.abc import Sequence

from graphkit_core.mwidget import design as D
from graphkit_core.options import Choices

from qt_graphkit._qt import Qt, QtCore, QtGui, QtWidgets, Signal
from qt_graphkit.widgets.look import scheme_at

FOLDS_MS = 260
SHOW = "Show me"
SETTLED, COMPARE = "Settled", "Compare the last two"
HOLDS_MS = 1600  # so long the pick before is seen, where nothing moves


class OptionsBubble(QtWidgets.QFrame):
    """It only says what the person wants: ``shows`` (their picks), ``compares`` and ``settles``
    (one spread, by its name), ``again`` (all of them, once more) and ``resets`` (what floats goes
    back to how it began)."""

    shows = Signal()
    compares = Signal(str)
    settles = Signal(str)
    again = Signal()
    resets = Signal()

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
        self.settled: dict[str, QtWidgets.QPushButton] = {}
        self.compare: dict[str, QtWidgets.QPushButton] = {}
        self.show_me = self.once_more = self.reset = None
        self.choices: Choices | None = None
        self._whole = QtCore.QRect()
        self._folds = QtCore.QVariantAnimation(self)
        self._folds.setEasingCurve(QtCore.QEasingCurve.Type.OutCubic)
        self._folds.valueChanged.connect(self._unfolded)
        self.hide()

    def _button(self, words: str, tip: str, call, font: QtGui.QFont) -> QtWidgets.QPushButton:
        b = QtWidgets.QPushButton(words)
        b.setFont(font)
        b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        b.setToolTip(tip)
        b.clicked.connect(lambda _=False: call())
        return b

    def fill(
        self,
        names: Sequence[str],
        choices: Choices,
        moves: bool,
        font: QtGui.QFont,
        rounds: bool = True,
        resets: bool = False,
    ) -> None:
        """``moves``: one of them is about how the box goes, so that can be shown at once.
        ``rounds``: the person may settle them. ``resets``: they belong to something that floats."""
        self.hide()
        while self.rows.count():
            item = self.rows.takeAt(0)
            for w in (item.widget(), *_inside(item.layout())):
                if w is not None:
                    w.hide()
                    w.deleteLater()
        self.buttons, self.settled, self.compare, self.choices = {}, {}, {}, choices
        self.show_me = self.once_more = self.reset = None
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
            line = QtWidgets.QHBoxLayout()
            line.setSpacing(D.SPACE[2])
            line.addWidget(title, 1)
            if rounds:
                b = self.settled[name] = self._button(
                    SETTLED,
                    "This one is right: ask the next",
                    lambda n=name: self.settles.emit(n),
                    font,
                )
                line.addWidget(b)
            self.rows.addLayout(line)
            row = self.buttons[name] = {}
            for key, says in choices.offered(name):
                b = row[key] = QtWidgets.QRadioButton(says)
                b.setFont(font)
                b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
                b.clicked.connect(lambda _=False, n=name, k=key: choices.pick(n, k))
                group.addButton(b)
                self.rows.addWidget(b)
            b = self.compare[name] = self._button(
                COMPARE, "", lambda n=name: self.compares.emit(n), font
            )
            self.rows.addWidget(b)
        if not names:
            title = QtWidgets.QLabel("All settled")
            title.setFont(bold)
            self.rows.addWidget(title)
            self.once_more = self._button(
                "Ask again", "Open these questions once more", self.again.emit, font
            )
            self.rows.addWidget(self.once_more)
        if moves:
            tip = "The box goes away and comes back, as you picked it"
            self.show_me = self._button(SHOW, tip, self.shows.emit, font)
            self.rows.addWidget(self.show_me)
        if resets:
            tip = "Its place, its size and how much shows through"
            self.reset = self._button("As it began", tip, self.resets.emit, font)
            self.rows.addWidget(self.reset)
        self.mark()
        self.rows.activate()
        edge = 2 * D.BORDER["thick"]
        self.inside.resize(self.inside.sizeHint())
        self.resize(self.inside.size() + QtCore.QSize(edge, edge))

    def mark(self) -> None:
        """What is picked now, and what it can be compared with."""
        for name, row in self.buttons.items():
            picked, before = self.choices.all()[name], self.choices.before(name)
            seen = self.choices.now(name)
            for key, b in row.items():
                b.setChecked(key == seen)  # the one before too, while it is compared
            compare = self.compare[name]
            compare.setEnabled(before is not None)
            says = self.choices.spreads[name].says
            tip = "Pick another one first: then the two are shown one after the other"
            if before is not None:
                tip = f"First: {says(before)}. Then: {says(picked)}"
            compare.setToolTip(tip)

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

    def shift(self, by: QtCore.QPoint) -> None:
        """What it folds out of is moved, and it goes along."""
        self.settle()
        self._whole = self._whole.translated(by)
        self.move(self.pos() + by)

    def settle(self) -> None:
        if self.isVisible():
            self._folds.stop()
            self._unfolded(self._whole)

    def _unfolded(self, at: QtCore.QRect) -> None:
        self.setGeometry(at)
        edge = D.BORDER["thick"]  # what is inside stays where it will be
        self.inside.move(self._whole.topLeft() - at.topLeft() + QtCore.QPoint(edge, edge))


def _inside(layout) -> list[QtWidgets.QWidget | None]:
    return [layout.itemAt(i).widget() for i in range(layout.count())] if layout else []


__all__ = ["HOLDS_MS", "OptionsBubble"]
