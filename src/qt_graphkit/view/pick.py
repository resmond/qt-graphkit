"""Picking a connection (D37): a left click on a pipe selects its edge.

NodeGraphQt treats a left press on a connection, or on a port, as the start of a drag that
pulls the connection off its port (or draws a new one), and drops it from the scene when let
go elsewhere. The graph shown is the model's, so here no connection is made or broken by hand:
a left press on a pipe selects the pipe (its edges are then the selected edges), and a left
press on a port selects the port's node. Presses with Shift or Alt, or with Ctrl (DragPan's
pan from anywhere), are left alone, as is everything over a node's body.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from qt_graphkit._qt import QtCore
from qt_graphkit.view._engine import NodeGraphQt

if TYPE_CHECKING:
    from qt_graphkit.view.sync import ViewSync

QEvent = QtCore.QEvent
_LEFT = QtCore.Qt.MouseButton.LeftButton
_MOD = QtCore.Qt.KeyboardModifier
_PIPE = NodeGraphQt.qgraphics.pipe.PipeItem
_LIVE = (NodeGraphQt.qgraphics.pipe.LivePipeItem,)
_PORT = NodeGraphQt.qgraphics.port.PortItem
_NODE = NodeGraphQt.qgraphics.node_abstract.AbstractNodeItem
REACH = 4  # px around the pointer a pipe may be picked from


class EdgePick(QtCore.QObject):
    """Event filter on a ViewSync's viewer viewport; ``install`` creates and installs one."""

    def __init__(self, sync: ViewSync) -> None:
        super().__init__(sync.node_graph.viewer())
        self.sync = sync
        self.viewer = sync.node_graph.viewer()

    @classmethod
    def install(cls, sync: ViewSync) -> EdgePick:
        pick = cls(sync)
        pick.viewer._graphkit_edge_pick = pick  # lives as long as the viewer
        pick.viewer.viewport().installEventFilter(pick)
        return pick

    def item_at(self, pos: QtCore.QPoint):
        """The port or pipe under ``pos`` (None: a node's body, or nothing of either)."""
        rect = QtCore.QRect(pos - QtCore.QPoint(REACH, REACH), QtCore.QSize(2 * REACH, 2 * REACH))
        items = self.viewer.items(rect)
        port = next((i for i in items if isinstance(i, _PORT) and i.isVisible()), None)
        if port is not None:
            return port
        if any(isinstance(i.topLevelItem(), _NODE) for i in self.viewer.items(pos)):
            return None  # over a node: its own
        return next(
            (
                i
                for i in items
                if isinstance(i, _PIPE) and not isinstance(i, _LIVE) and i.isVisible()
            ),
            None,
        )

    def eventFilter(self, obj, event) -> bool:  # noqa: N802 - Qt's name
        if event.type() != QEvent.Type.MouseButtonPress or event.button() != _LEFT:
            return False
        if event.modifiers() & (_MOD.ShiftModifier | _MOD.AltModifier | _MOD.ControlModifier):
            return False
        item = self.item_at(event.position().toPoint())
        if isinstance(item, _PORT):
            mid = self.sync.model_id_at(item)
            self.sync.select([mid] if mid is not None else [])
            return True
        if item is not None:
            self.sync.select_pipe(item)
            return True
        return False
