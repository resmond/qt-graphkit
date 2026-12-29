"""The mark of a voice (D102): a disc with a ring around it that widens as the voice gets louder.

It has the colour of the voice's lane on the path (``design.path_colour``), never the amber that
says where to look. How loud the voice is comes from graphkit-core (``Aloud.loud``), already
smooth; ``follow`` is told it many times a second. When the voice ends the ring sinks back to the
disc.
"""

from __future__ import annotations

import time
from collections.abc import Callable

from graphkit_core.mwidget import design as D

from qt_graphkit._qt import Qt, QtCore, QtGui, QtWidgets
from qt_graphkit.widgets.look import scheme_at

SINKS = 0.35  # s from the loudest to nothing, when the voice has ended
DISC, WIDEST = 0.24, 0.5  # the disc and the ring's reach, of the mark's width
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


__all__ = ["VoiceMark"]
