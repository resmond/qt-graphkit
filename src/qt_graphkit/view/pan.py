"""Drag panning (D17, D27): left or right drag on empty space, Ctrl + left drag anywhere.

NodeGraphQt pans with a middle-button drag or Alt + left drag. Alt + left drag often never reaches
the view (KDE and other window managers take it to move the window), and not every mouse has a
comfortable middle button, so a right-button drag that starts on empty space pans as well.

A right click that does not move past the platform's drag distance is still a right click: the
context menu NodeGraphQt would have shown is shown on release. On platforms that open context
menus on press (X11, Wayland, macOS) the menu event is held back until the release says whether
it was a click or a drag; on Windows (menus open on release) the menu after a drag is dropped.
Right presses on a node, port or connection are left to NodeGraphQt untouched.

The left button pans too (D27): a left drag that starts on empty space, or a Ctrl + left drag
that starts anywhere (over small, dense nodes it never grabs one). A left click that does not
move is given back to NodeGraphQt as it was (a click on empty space clears the selection, a
Ctrl + click toggles a node's). Shift + left drag on empty space is NodeGraphQt's rubber band
selection, untouched, as are left presses on a node without Ctrl.
"""

from __future__ import annotations

from qt_graphkit._qt import QtCore, QtGui, QtWidgets
from qt_graphkit.view._engine import NodeGraphQt

QEvent = QtCore.QEvent
_RIGHT = QtCore.Qt.MouseButton.RightButton
_LEFT = QtCore.Qt.MouseButton.LeftButton
_MOD = QtCore.Qt.KeyboardModifier
_MOUSE = (
    QEvent.Type.MouseButtonPress,
    QEvent.Type.MouseMove,
    QEvent.Type.MouseButtonRelease,
    QEvent.Type.ContextMenu,
)
_SCENE_ITEMS = (
    NodeGraphQt.qgraphics.node_abstract.AbstractNodeItem,
    NodeGraphQt.qgraphics.pipe.PipeItem,
)


def _pos(event) -> QtCore.QPoint:
    """Widget position of a mouse event (Qt 6 ``position()``, Qt 5 ``pos()``)."""
    return event.position().toPoint() if hasattr(event, "position") else event.pos()


class DragPan(QtCore.QObject):
    """Event filter on a NodeGraphQt viewer's viewport; ``install`` creates and installs one."""

    def __init__(self, viewer: QtWidgets.QGraphicsView) -> None:
        super().__init__(viewer)
        self.viewer = viewer
        self._armed = False  # a panning button went down where it may pan
        self._button = _RIGHT  # ... which one
        self._left_press: tuple[QtCore.QPointF, QtCore.QPointF, object] | None = (
            None  # left: replay
        )
        self._dragging = False  # ... and moved past the drag distance
        self._press_pos = QtCore.QPoint()
        self._last_pos = QtCore.QPoint()
        self._held_menu: tuple[QtCore.QPoint, QtCore.QPoint] | None = None  # (pos, global)
        self._drop_next_menu = False  # Windows: the menu that follows a drag's release
        self._replaying = False

    @classmethod
    def install(cls, viewer: QtWidgets.QGraphicsView) -> DragPan:
        pan = cls(viewer)
        viewer._graphkit_drag_pan = pan  # the filter's Python side lives as long as the viewer
        viewer.viewport().installEventFilter(pan)
        return pan

    @property
    def panning(self) -> bool:
        return self._dragging

    def is_empty_at(self, pos: QtCore.QPoint) -> bool:
        """No node (or any of its ports and labels) and no connection under ``pos``."""
        for item in self.viewer.items(pos):
            if isinstance(item.topLevelItem(), _SCENE_ITEMS) or isinstance(item, _SCENE_ITEMS):
                return False
        return True

    # ---- event filter ------------------------------------------------------------------
    def eventFilter(self, obj, event) -> bool:  # noqa: N802 - Qt override
        kind = event.type()
        if kind not in _MOUSE or getattr(self, "_replaying", True):
            return False
        if kind == QEvent.Type.MouseButtonPress:
            return self._press(event)
        if kind == QEvent.Type.MouseMove and self._armed:
            return self._move(event)
        if kind == QEvent.Type.MouseButtonRelease and self._armed:
            return self._release(event)
        if kind == QEvent.Type.ContextMenu:
            return self._context_menu(event)
        return False

    def _press(self, event) -> bool:
        self._drop_next_menu = False
        button = event.button()
        if button not in (_RIGHT, _LEFT) or event.buttons() != button:
            return False  # only a right or left press with no other button held
        pos = _pos(event)
        mods = event.modifiers()
        if button == _LEFT:
            ctrl = bool(mods & _MOD.ControlModifier)
            if not ctrl and (mods & (_MOD.ShiftModifier | _MOD.AltModifier)):
                return False  # Shift: the rubber band; Alt: NodeGraphQt's own pan
            if not ctrl and not self.is_empty_at(pos):
                return False  # a node: select or move it
            self._left_press = (event.position(), event.globalPosition(), mods)
        elif not self.is_empty_at(pos):
            return False
        self._armed, self._dragging, self._held_menu = True, False, None
        self._button = button
        self._press_pos = self._last_pos = pos
        return True

    def _move(self, event) -> bool:
        pos = _pos(event)
        if not self._dragging:
            moved = (pos - self._press_pos).manhattanLength()
            if moved < QtWidgets.QApplication.startDragDistance():
                return True
            self._dragging = True
            self.viewer.viewport().setCursor(QtCore.Qt.CursorShape.ClosedHandCursor)
        delta = self.viewer.mapToScene(self._last_pos) - self.viewer.mapToScene(pos)
        # NodeGraphQt's own pan step (the one middle-drag uses): moves its scene range, so
        # zoom, fit and the grid stay consistent. Private, but NodeGraphQt is pinned (v0.6.44).
        self.viewer._set_viewer_pan(delta.x(), delta.y())
        self._last_pos = pos
        return True

    def _release(self, event) -> bool:
        if event.button() != self._button:
            return False
        if self._button == _LEFT:
            dragged, press = self._dragging, self._left_press
            self._armed = self._dragging = False
            self._left_press = None
            if dragged:
                self.viewer.viewport().unsetCursor()
            elif press is not None:
                self._replay_click(*press)  # a click: NodeGraphQt's, as it was
            return True
        dragged, held = self._dragging, self._held_menu
        self._armed = self._dragging = False
        self._held_menu = None
        if dragged:
            self.viewer.viewport().unsetCursor()
            self._drop_next_menu = True
        elif held is not None:
            self._show_menu(*held)
        return True

    def _context_menu(self, event) -> bool:
        if self._armed and self._button == _RIGHT:  # menu-on-press: wait for the release
            self._held_menu = (QtCore.QPoint(event.pos()), QtCore.QPoint(event.globalPos()))
            return True
        if self._drop_next_menu:  # menu-on-release platforms, after a drag
            self._drop_next_menu = False
            return True
        return False

    def _replay_click(self, pos, global_pos, mods) -> None:
        self._replaying = True
        try:
            for kind, buttons in (
                (QEvent.Type.MouseButtonPress, _LEFT),
                (QEvent.Type.MouseButtonRelease, QtCore.Qt.MouseButton.NoButton),
            ):
                event = QtGui.QMouseEvent(kind, pos, global_pos, _LEFT, buttons, mods)
                QtWidgets.QApplication.sendEvent(self.viewer.viewport(), event)
        finally:
            self._replaying = False

    def _show_menu(self, pos: QtCore.QPoint, global_pos: QtCore.QPoint) -> None:
        menu_event = QtGui.QContextMenuEvent(QtGui.QContextMenuEvent.Reason.Mouse, pos, global_pos)
        self._replaying = True
        try:
            QtWidgets.QApplication.sendEvent(self.viewer.viewport(), menu_event)
        finally:
            self._replaying = False


RightDragPan = DragPan  # its name before the left button panned too (D17)
