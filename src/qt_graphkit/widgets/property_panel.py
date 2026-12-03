"""Property panel: the selected node's id, type, label and properties.

Values are read-only unless the source accepts edits to that property
(``SourceDescription.can_edit_node``, set by ``GraphWidget``). An edited cell is parsed to the type
the value had (bool, int, float, str; lists stay read-only) and offered as ``edit_requested``;
the widget writes it back and redisplays the node, so a refused edit shows the old value again.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from graphkit_core.model import Node

from qt_graphkit._qt import Qt, QtWidgets, Signal

FIXED = ("id", "type", "label")
EDITABLE_TYPES = (bool, int, float, str)
_EDITABLE = Qt.ItemFlag.ItemIsEditable


def parse_like(old: Any, text: str) -> Any:
    """``text`` as a value of ``old``'s type; ValueError if it is not one."""
    if isinstance(old, bool):
        low = text.strip().lower()
        if low in {"true", "1", "yes"}:
            return True
        if low in {"false", "0", "no"}:
            return False
        raise ValueError(f"not a boolean: {text!r}")
    if isinstance(old, int):
        return int(text.strip())
    if isinstance(old, float):
        return float(text.strip())
    return text


class PropertyPanel(QtWidgets.QTableWidget):
    edit_requested = Signal(str, str, object)  # node id, property, new value
    edit_rejected = Signal(str)  # why a typed value was not accepted

    def __init__(self, parent: QtWidgets.QWidget | None = None) -> None:
        super().__init__(0, 2, parent)
        self.setHorizontalHeaderLabels(["Property", "Value"])
        self.horizontalHeader().setStretchLastSection(True)
        self.verticalHeader().setVisible(False)
        self.setEditTriggers(
            QtWidgets.QAbstractItemView.EditTrigger.DoubleClicked
            | QtWidgets.QAbstractItemView.EditTrigger.EditKeyPressed
        )
        self.node: Node | None = None
        self.can_edit: Callable[[Node, str], bool] = lambda node, prop: False
        self._filling = False
        self.itemChanged.connect(self._changed)

    def set_can_edit(self, can_edit: Callable[[Node, str], bool]) -> None:
        self.can_edit = can_edit
        self.show_node(self.node)

    def editable(self, prop: str) -> bool:
        node = self.node
        return (
            node is not None
            and prop not in FIXED
            and isinstance(node.properties.get(prop), EDITABLE_TYPES)
            and self.can_edit(node, prop)
        )

    def show_node(self, node: Node | None) -> None:
        self.node = node
        rows: list[tuple[str, str]] = []
        if node is not None:
            rows = [("id", node.id), ("type", node.type), ("label", node.label)]
            rows += [(k, str(v)) for k, v in sorted(node.properties.items())]
        self._filling = True
        try:
            self.setRowCount(len(rows))
            for r, (key, value) in enumerate(rows):
                name = QtWidgets.QTableWidgetItem(key)
                name.setFlags(name.flags() & ~_EDITABLE)
                cell = QtWidgets.QTableWidgetItem(value)
                if self.editable(key):
                    font = cell.font()
                    font.setUnderline(True)  # a hint that it can be edited
                    cell.setFont(font)
                    cell.setToolTip("double-click to edit (written back to the source)")
                else:
                    cell.setFlags(cell.flags() & ~_EDITABLE)
                self.setItem(r, 0, name)
                self.setItem(r, 1, cell)
        finally:
            self._filling = False
        self.resizeColumnToContents(0)

    def rows(self) -> list[tuple[str, str]]:
        return [(self.item(r, 0).text(), self.item(r, 1).text()) for r in range(self.rowCount())]

    def row_of(self, prop: str) -> int:
        return next(r for r in range(self.rowCount()) if self.item(r, 0).text() == prop)

    def _changed(self, item: QtWidgets.QTableWidgetItem) -> None:
        if self._filling or item.column() != 1 or self.node is None:
            return
        prop = self.item(item.row(), 0).text()
        old = self.node.properties.get(prop)
        try:
            value = parse_like(old, item.text())
        except ValueError as exc:
            self.edit_rejected.emit(f"{prop}: {exc}")
            self.show_node(self.node)
            return
        if value != old:
            self.edit_requested.emit(self.node.id, prop, value)
