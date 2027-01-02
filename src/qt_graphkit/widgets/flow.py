"""A layout that sets widgets side by side and goes on below where there is no more room, as words
in a paragraph do."""

from __future__ import annotations

from qt_graphkit._qt import Qt, QtCore, QtWidgets


class FlowLayout(QtWidgets.QLayout):
    def __init__(self, parent: QtWidgets.QWidget | None = None, gap: int = 0) -> None:
        super().__init__(parent)
        self.held: list[QtWidgets.QLayoutItem] = []
        self.setSpacing(gap)
        self.setContentsMargins(0, 0, 0, 0)

    def addItem(self, item) -> None:  # noqa: N802 - Qt override
        self.held.append(item)

    def count(self) -> int:
        return len(self.held)

    def itemAt(self, index: int):  # noqa: N802 - Qt override
        return self.held[index] if 0 <= index < len(self.held) else None

    def takeAt(self, index: int):  # noqa: N802 - Qt override
        return self.held.pop(index) if 0 <= index < len(self.held) else None

    def expandingDirections(self):  # noqa: N802 - Qt override
        return Qt.Orientation(0)

    def hasHeightForWidth(self) -> bool:  # noqa: N802 - Qt override
        return True

    def heightForWidth(self, width: int) -> int:  # noqa: N802 - Qt override
        return self._lay(QtCore.QRect(0, 0, width, 0), moves=False)

    def setGeometry(self, rect) -> None:  # noqa: N802 - Qt override
        super().setGeometry(rect)
        self._lay(rect, moves=True)

    def sizeHint(self):  # noqa: N802 - Qt override
        return self.minimumSize()

    def minimumSize(self):  # noqa: N802 - Qt override
        size = QtCore.QSize()
        for item in self.held:
            size = size.expandedTo(item.minimumSize())
        return size

    def _lay(self, rect: QtCore.QRect, moves: bool) -> int:
        """Lines of items, each in the middle of its line; the height that it takes."""
        x, y, gap = rect.x(), rect.y(), self.spacing()
        line: list[tuple[QtWidgets.QLayoutItem, int]] = []

        def close(y: int) -> int:
            high = max((i.sizeHint().height() for i, _ in line), default=0)
            for item, at in line if moves else ():
                hint = item.sizeHint()
                spot = QtCore.QPoint(at, y + (high - hint.height()) // 2)
                item.setGeometry(QtCore.QRect(spot, hint))
            return y + high

        for item in self.held:
            wide = item.sizeHint().width()
            if line and x + wide > rect.x() + rect.width():
                y = close(y) + gap
                x, line = rect.x(), []
            line.append((item, x))
            x += wide + gap
        return close(y) - rect.y()


__all__ = ["FlowLayout"]
