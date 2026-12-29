"""The word that is being said, lit in a page of text (D98).

``SpokenWords`` is drawn over a text browser's own text: the word brighter (in the light scheme
darker) and heavier, at the place it already has. Real bold is wider and would move the line at
every word, so the letters are thickened where they stand. Each word comes quickly and goes a little
slower, so that short ones do not flicker. Which word it is, is graphkit-core's (``Aloud.now``).
"""

from __future__ import annotations

import time
from collections.abc import Callable

from qt_graphkit._qt import Qt, QtCore, QtGui, QtWidgets

COMES, GOES = 0.06, 0.16  # s: the shortest words are said in 0.06
HEAVIER = 0.05  # of the text's height: how much the letters are thickened
Part = tuple[int, int]


def _units(text: str) -> int:
    """Its length as Qt counts it."""
    return len(text.encode("utf-16-le")) // 2


class SpokenWords:
    def __init__(
        self, page: QtWidgets.QTextEdit, clock: Callable[[], float] = time.monotonic
    ) -> None:
        self.page, self.clock = page, clock
        self.colour = QtGui.QColor()
        self.lit: dict[Part, float] = {}  # how far each part is lit, 0 to 1
        self._text, self._at = "", -1  # what is said, and where it begins in the page
        self._now: Part | None = None
        self._last = 0.0

    def read(self, text: str, colour: QtGui.QColor) -> None:
        """The page shows ``text``, which is said or about to be."""
        whole = self.page.document().toPlainText()
        found = whole.find(text) if text else -1
        self._text, self.colour = text, colour
        self._at = _units(whole[:found]) if found >= 0 else -1

    def light(self, part: Part | None) -> bool:
        """This part of the text is said now (None: none). Call it often; False: nothing is lit, and
        nothing has to be drawn any more."""
        now = self.clock()
        gone, self._last = now - self._last, now
        if part is not None and part != self._now:
            self.lit.setdefault(part, 0.0)
            self._in_sight(part)
        self._now = part
        before = dict(self.lit)
        for one, level in before.items():
            step = gone / COMES if one == part else -gone / GOES
            self.lit[one] = min(max(level + step, 0.0), 1.0)
        self.lit = {p: n for p, n in self.lit.items() if n > 0 or p == part}
        if self.lit != before:
            self.page.viewport().update()
        return bool(self.lit)

    def out(self) -> None:
        self.lit, self._now = {}, None
        self.page.viewport().update()

    def _in_sight(self, part: Part) -> None:
        """A long text goes along with the voice."""
        if places := self.places(part):
            bar, room = self.page.verticalScrollBar(), self.page.viewport().height()
            top, bottom = places[0][1].top(), places[-1][1].bottom()
            if bottom > room or top < 0:
                bar.setValue(round(bar.value() + top - room / 3))

    def places(self, part: Part) -> list[tuple[str, QtCore.QRectF, float, QtGui.QFont]]:
        """Its pieces, one for each line it is on: the words, their place in the viewport, the line
        that the letters stand on, and their font."""
        if self._at < 0:
            return []
        document, out = self.page.document(), []
        start = self._at + _units(self._text[: part[0]])
        end = self._at + _units(self._text[: part[1]])
        block = document.findBlock(start)
        layout = block.layout()
        if layout is None:
            return []
        up = self.page.verticalScrollBar().value()
        corner = document.documentLayout().blockBoundingRect(block).topLeft()
        text = block.text().encode("utf-16-le")
        first, last = start - block.position(), end - block.position()
        for n in range(layout.lineCount()):
            line = layout.lineAt(n)
            a = max(first, line.textStart())
            b = min(last, line.textStart() + line.textLength())
            if a >= b:
                continue
            left, right = (_x(line, at) for at in (a, b))
            top = corner.y() + line.y() - up
            place = QtCore.QRectF(corner.x() + left, top, right - left, line.height())
            words = text[2 * a : 2 * b].decode("utf-16-le")
            out.append((words, place, top + line.ascent(), document.defaultFont()))
        return out

    def paint(self) -> None:
        """Over the page's own text; call it at the end of its ``paintEvent``."""
        if not self.lit:
            return
        p = QtGui.QPainter(self.page.viewport())
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        for part, level in self.lit.items():
            p.setOpacity(level)
            for words, place, base, font in self.places(part):
                shape = QtGui.QPainterPath()
                shape.addText(QtCore.QPointF(place.left(), base), font, words)
                pen = QtGui.QPen(self.colour, HEAVIER * QtGui.QFontMetricsF(font).height())
                pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
                p.setPen(pen)
                p.setBrush(self.colour)
                p.drawPath(shape)


def _x(line: QtGui.QTextLine, at: int) -> float:
    """Where a character begins; PySide gives the place it settled on too."""
    x = line.cursorToX(at)
    return x[0] if isinstance(x, tuple) else x


__all__ = ["SpokenWords"]
