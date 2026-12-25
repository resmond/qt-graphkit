"""A list that says what to do while it is empty, as a text box does with its placeholder."""

from __future__ import annotations

from graphkit_core.mwidget import design as D

from qt_graphkit._qt import Qt, QtGui, QtWidgets


class HintedList(QtWidgets.QListWidget):
    def __init__(self, hint: str = "", parent: QtWidgets.QWidget | None = None) -> None:
        super().__init__(parent)
        self.hint = hint

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt override
        super().paintEvent(event)
        if self.count() or not self.hint:
            return
        p = QtGui.QPainter(self.viewport())
        p.setPen(self.palette().color(QtGui.QPalette.ColorRole.PlaceholderText))
        gap = D.space(1)
        room = self.viewport().rect().adjusted(gap, gap, -gap, -gap)
        flags = Qt.TextFlag.TextWordWrap | Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft
        p.drawText(room, int(flags), self.hint)
