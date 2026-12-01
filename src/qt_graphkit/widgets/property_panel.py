"""Read-only property panel: the selected node's id, type, label and properties."""

from __future__ import annotations

from qt_graphkit._qt import QtWidgets
from qt_graphkit.model import Node


class PropertyPanel(QtWidgets.QTableWidget):
    def __init__(self, parent: QtWidgets.QWidget | None = None) -> None:
        super().__init__(0, 2, parent)
        self.setHorizontalHeaderLabels(["Property", "Value"])
        self.horizontalHeader().setStretchLastSection(True)
        self.verticalHeader().setVisible(False)
        self.setEditTriggers(QtWidgets.QAbstractItemView.EditTrigger.NoEditTriggers)
        self.node: Node | None = None

    def show_node(self, node: Node | None) -> None:
        self.node = node
        rows: list[tuple[str, str]] = []
        if node is not None:
            rows = [("id", node.id), ("type", node.type), ("label", node.label)]
            rows += [(k, str(v)) for k, v in sorted(node.properties.items())]
        self.setRowCount(len(rows))
        for r, (key, value) in enumerate(rows):
            self.setItem(r, 0, QtWidgets.QTableWidgetItem(key))
            self.setItem(r, 1, QtWidgets.QTableWidgetItem(value))
        self.resizeColumnToContents(0)

    def rows(self) -> list[tuple[str, str]]:
        return [(self.item(r, 0).text(), self.item(r, 1).text()) for r in range(self.rowCount())]
