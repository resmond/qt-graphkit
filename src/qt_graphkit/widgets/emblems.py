"""Emblems, drawn: a letter in a small rounded box on each thing a note or an answer is about, so
that its words can refer to the thing by the letter (the rule is ``graphkit_core.emblems``; D121,
and D122 for its look: the guide's amber on a dark ground).

``EmblemLayer`` is over one window. Its owner says which thing has which letter (``show``) and
where a thing is now (``where``: its place in the window, or None while it cannot be seen). A
circle stands on the top left corner of its thing, half on it, and follows it when the owner asks
(``place``). A click goes through it to what lies under it.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping

from graphkit_core.mwidget import design as D

from qt_graphkit._qt import Qt, QtCore, QtGui, QtWidgets


class Emblem(QtWidgets.QWidget):
    """One letter in its box."""

    def __init__(self, window: QtWidgets.QWidget, letter: str) -> None:
        super().__init__(window)
        self.letter = letter
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.fit(window.font())
        self.hide()

    def fit(self, font: QtGui.QFont) -> None:
        bold = QtGui.QFont(font)
        bold.setBold(True)
        bold.setPointSizeF(QtGui.QFontInfo(bold).pointSizeF() * D.EMBLEM_TEXT)
        self.setFont(bold)
        high = round(D.EMBLEM_EM * QtGui.QFontMetrics(bold).height())
        wide = max(high, QtGui.QFontMetrics(bold).horizontalAdvance(self.letter) + high // 2)
        self.setFixedSize(wide, high)

    def paintEvent(self, _event) -> None:  # noqa: N802 - Qt override
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        edge = D.BORDER["thin"]
        p.setPen(QtGui.QPen(QtGui.QColor(D.EMBLEM["edge"]), edge))
        p.setBrush(QtGui.QColor(D.EMBLEM["ground"]))
        inside = QtCore.QRectF(self.rect()).adjusted(edge, edge, -edge, -edge)
        round_ = D.RADII[D.EMBLEM_CORNER]  # a box with round corners
        p.drawRoundedRect(inside, round_, round_)
        p.setPen(QtGui.QColor(D.EMBLEM["ink"]))
        p.drawText(self.rect(), int(Qt.AlignmentFlag.AlignCenter), self.letter)
        p.end()


class EmblemLayer(QtCore.QObject):
    def __init__(self, window: QtWidgets.QWidget) -> None:
        super().__init__(window)
        self.window = window
        self.where: Callable[[str], QtCore.QRect | None] = lambda _thing: None
        self.letters: dict[str, str] = {}  # thing to letter, as shown now
        self.drawn: dict[str, Emblem] = {}

    def show(self, letters: Mapping[str, str]) -> None:
        """These things have these letters now; the others lose their circles."""
        self.letters = dict(letters)
        for thing in [t for t in self.drawn if self.letters.get(t) != self.drawn[t].letter]:
            self._drop(thing)
        for thing, letter in self.letters.items():
            if thing not in self.drawn:
                self.drawn[thing] = Emblem(self.window, letter)
        self.place()

    def place(self) -> None:
        """Each circle on the corner of its thing, where that is now."""
        room = self.window.rect()
        for thing, emblem in self.drawn.items():
            rect = self.where(thing)
            if rect is None or not room.intersects(rect):
                emblem.hide()
                continue
            x = rect.left() - emblem.width() // 2
            y = rect.top() - emblem.height() // 2
            emblem.move(  # whole in the window, also for a thing at its edge
                min(max(x, 0), room.width() - emblem.width()),
                min(max(y, 0), room.height() - emblem.height()),
            )
            if not emblem.isVisible():
                emblem.show()
            emblem.raise_()

    def at(self, thing: str) -> QtCore.QRect | None:
        """Where the circle of a thing stands (None: it has none that is seen)."""
        emblem = self.drawn.get(thing)
        return emblem.geometry() if emblem is not None and emblem.isVisible() else None

    def _drop(self, thing: str) -> None:
        emblem = self.drawn.pop(thing)
        emblem.hide()
        emblem.deleteLater()

    def clear(self) -> None:
        self.letters = {}
        for thing in list(self.drawn):
            self._drop(thing)


__all__ = ["Emblem", "EmblemLayer"]
