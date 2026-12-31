"""The mark of a voice (unit 3 of the live reviews; D102): a disc with a ring around it that widens
as the voice gets louder.

It has the colour of the voice's lane on the path (``design.path_colour``), never the amber that
says where to look. How loud the voice is comes from graphkit-core (``Aloud.loud``), already
smooth; ``follow`` is told it many times a second. When the voice ends the ring sinks back to the
disc.

``VoiceBars`` is the same for the box in its small form (D103): a row of bars, each a moment of the
voice, the newest at the right. ``AvatarFace`` stands beside them (D104): who it is.
"""

from __future__ import annotations

import time
from collections.abc import Callable

from graphkit_core.mwidget import design as D
from graphkit_core.speaking_box.forms import BARS, Bars

from qt_graphkit._qt import Qt, QtCore, QtGui, QtWidgets
from qt_graphkit.widgets.look import scheme_at

SINKS = 0.35  # s from the loudest to nothing, when the voice has ended
DISC, WIDEST = 0.24, 0.5  # the disc and the ring's reach, of the mark's width
BAR = 0.6  # a bar's width, of the room each has
STILL, GLOW = 0.55, 0.45  # how clearly the disc is seen when it is silent, and the ring


class VoiceMark(QtWidgets.QWidget):
    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        super().__init__()
        self.setObjectName("voice-mark")
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.clock, self.level, self._last = clock, 0.0, 0.0

    def follow(self, loud: float | None) -> bool:
        """The voice is so loud now, 0 to 1. None: it has ended. False: the mark is at rest."""
        now = self.clock()
        gone, self._last = now - self._last, now
        new = max(self.level - gone / SINKS, 0.0) if loud is None else min(max(loud, 0.0), 1.0)
        if new != self.level:
            self.level = new
            self.update()
        return bool(new)

    def colour(self) -> QtGui.QColor:
        return QtGui.QColor(D.path_colour("guide", scheme_at()))

    def reach(self) -> float:
        """The ring's radius now, in px."""
        return min(self.width(), self.height()) * (DISC + (WIDEST - DISC) * self.level)

    def paintEvent(self, _event) -> None:  # noqa: N802 - Qt override
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        middle, colour = QtCore.QRectF(self.rect()).center(), self.colour()
        if self.level:
            colour.setAlphaF(GLOW)
            p.setBrush(colour)
            p.drawEllipse(middle, self.reach(), self.reach())
        colour.setAlphaF(STILL + (1 - STILL) * self.level)
        p.setBrush(colour)
        disc = min(self.width(), self.height()) * DISC
        p.drawEllipse(middle, disc, disc)


class AvatarFace(QtWidgets.QWidget):
    """The avatar, for now a head and shoulders in the colour of the voice's lane."""

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("avatar-face")
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    def paintEvent(self, _event) -> None:  # noqa: N802 - Qt override
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        side = min(self.width(), self.height())
        disc = QtGui.QPainterPath()
        disc.addEllipse(QtCore.QRectF(0, 0, side, side))
        colour = QtGui.QColor(D.path_colour("guide", scheme_at()))
        p.fillPath(disc, colour)
        body = QtGui.QPainterPath()
        body.addEllipse(QtCore.QPointF(side * 0.5, side * 0.38), side * 0.17, side * 0.17)
        body.addEllipse(QtCore.QPointF(side * 0.5, side * 0.98), side * 0.33, side * 0.36)
        p.fillPath(body.intersected(disc), self.palette().window())


class VoiceBars(QtWidgets.QWidget):
    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        super().__init__()
        self.setObjectName("voice-bars")
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.clock, self.bars = clock, Bars()

    def follow(self, loud: float | None) -> bool:
        """As ``VoiceMark.follow``."""
        before = list(self.bars.levels)
        moves = self.bars.follow(loud, self.clock())
        if list(self.bars.levels) != before:
            self.update()
        return moves

    def paintEvent(self, _event) -> None:  # noqa: N802 - Qt override
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        step, middle = self.width() / BARS, self.height() / 2
        wide = step * BAR
        for i, level in enumerate(self.bars.levels):
            colour = QtGui.QColor(D.path_colour("guide", scheme_at()))
            colour.setAlphaF(STILL + (1 - STILL) * level)
            pen = QtGui.QPen(colour, wide)  # a line with round ends: at rest a dot
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            p.setPen(pen)
            x, up = (i + 0.5) * step, max((self.height() - wide) * level / 2, 0.01)
            p.drawLine(QtCore.QPointF(x, middle - up), QtCore.QPointF(x, middle + up))


__all__ = ["AvatarFace", "VoiceBars", "VoiceMark"]
