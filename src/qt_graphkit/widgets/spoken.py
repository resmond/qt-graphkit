"""The words that stand out while a text is read, lit in a page of text (unit 3 of the live reviews;
D98, D99).

``SpokenWords`` is drawn over a text browser's own text: each word brighter (in the light scheme
darker) and heavier by its level, at the place it already has. Real bold is wider and would move
the line at every word, so the letters are thickened where they stand. Which words, and how much, is
graphkit-core's (``Aloud.lit``); it is asked for many times a second and moves smoothly by itself.
``Page`` is such a page of text: the presenter's window and the guide's callout have one.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Sequence

from qt_graphkit._qt import Qt, QtCore, QtGui, QtWidgets
from qt_graphkit.widgets.sequence import blend

GOES = 0.5  # s for a word at full strength to go out, once the voice has ended
BEAT_MS = 16  # between looks at which word is said
BRIGHTER = 0.75  # the word that is said: how far from amber to the strongest text
SHOWS = 0.2  # from this level on a word is wholly drawn; below, it fades in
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
        self.plain, self.strong = QtGui.QColor(), QtGui.QColor()
        self.lit: dict[Part, float] = {}  # how far each part is lit, 0 to 1
        self._text, self._at = "", -1  # what is said, and where it begins in the page
        self._first: Part | None = None  # the strongest one, which is kept in sight
        self._last = 0.0

    def read(self, text: str, plain: QtGui.QColor, strong: QtGui.QColor) -> None:
        """The page shows ``text``, which is said or about to be. ``plain``: its colour there;
        ``strong``: a word's at full strength."""
        whole = self.page.document().toPlainText()
        found = whole.find(text) if text else -1
        self._text, self.plain, self.strong = text, plain, strong
        self._at = _units(whole[:found]) if found >= 0 else -1

    def light(self, lit: Sequence[tuple[int, int, float]] | None) -> bool:
        """These parts of the text stand out now, so strongly. None: the voice has ended, and what
        is lit goes out, the weakest first. Call it often; False: there is nothing left to draw."""
        now = self.clock()
        gone, self._last = now - self._last, now
        if lit is None:
            new = {p: n - gone / GOES for p, n in self.lit.items() if n > gone / GOES}
        else:
            new = {(start, end): level for start, end, level in lit}
        if new != self.lit:
            self.lit = new
            self.page.viewport().update()
        first = max(new, key=new.__getitem__, default=None)
        if first is not None and first != self._first:
            self._in_sight(first)
        self._first = first
        return bool(new)

    def out(self) -> None:
        self.lit, self._first = {}, None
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
            p.setOpacity(min(level / SHOWS, 1.0))
            colour = blend(self.plain, self.strong, level)
            for words, place, base, font in self.places(part):
                shape = QtGui.QPainterPath()
                shape.addText(QtCore.QPointF(place.left(), base), font, words)
                heavier = HEAVIER * level * QtGui.QFontMetricsF(font).height()
                pen = QtGui.QPen(colour, heavier) if heavier else QtGui.QPen(Qt.PenStyle.NoPen)
                pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
                p.setPen(pen)
                p.setBrush(colour)
                p.drawPath(shape)


def _x(line: QtGui.QTextLine, at: int) -> float:
    """Where a character begins; PySide gives the place it settled on too."""
    x = line.cursorToX(at)
    return x[0] if isinstance(x, tuple) else x


class Page(QtWidgets.QTextBrowser):
    """Text to read: nothing is opened or fetched, and the keys stay the strip's."""

    def __init__(self) -> None:
        super().__init__()
        self.setOpenLinks(False)
        self.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.viewport().setAutoFillBackground(False)
        self._shown = self._of = ""
        self.spoken = SpokenWords(self)

    def loadResource(self, _kind, _name):  # noqa: N802 - Qt override
        return None

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt override
        super().paintEvent(event)
        self.spoken.paint()

    def show_html(self, page: str, of: str = "") -> None:
        """Another page starts at its top; the same one stays where it was scrolled to, also in
        other colours (``of``: what it is about, when that did not change)."""
        if page != self._shown:
            bar = self.verticalScrollBar()
            at = bar.value() if of and of == self._of else 0
            if of != self._of:  # else the last words go out in the new colours
                self.spoken.out()
            self._shown, self._of = page, of
            self.document().setDocumentMargin(3)  # its words begin where the heading above does
            self.setHtml(page)
            bar.setValue(at)


__all__ = ["Page", "SpokenWords"]
