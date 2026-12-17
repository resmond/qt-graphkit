"""Our connections (D55): NodeGraphQt's pipe with the model's look, and the viewer that makes them.

``NodeGraphQt.NodeGraph`` takes another viewer when it is made (its keyword arguments are there
"for overriding internal objects"), and a viewer makes the pipes. So a line of our own needs no
change to NodeGraphQt, and nothing has to be patched onto each pipe afterwards.

Two costs go with it. NodeGraphQt lets Qt keep a picture of every item; a line's picture is the
whole rectangle between its ends, so a few hundred long lines overflow Qt's store and each is
painted afresh all the time, plus its picture. And every reset of a pipe finds the arrow's place
along the curve again, though only a new path can move it.

A line stands for every edge between its two ports and refers to them as live edges
(``graphkit_core.live``, D58). It reads its colour and line style from the first one's look.

Between two nodes that draw their own outline (D65) a line leaves the side of one that faces the
other and ends at the other's outline, its arrow there: on the side facing it, or on the other's
fixed ``entry`` side (a decision's top); it leaves at the start's fixed ``exit`` side when it has
one (a step's bottom). A line with ``attach = facing`` in its look (a note line, which points at
a node and is not part of the path) keeps to the facing sides. Zoomed out below
``WORDS_FROM_SCALE`` the words on lines go, unless the line is hovered or selected.
"""

from __future__ import annotations

import math
from collections.abc import Callable

from graphkit_core.live import LiveEdge
from graphkit_core.model import SHOW_AT_SCALE, WORDS_FROM_SCALE

from qt_graphkit._qt import QtCore, QtGui, QtWidgets
from qt_graphkit.view._engine import NodeGraphQt
from qt_graphkit.view.items import rgba
from qt_graphkit.view.shapes import ENTRY_SIDE, LEAD, SIDES, curve, edge_point, entering, facing

_Pipe = NodeGraphQt.constants.PipeEnum
PIPE_STYLE = {
    "solid": _Pipe.DRAW_TYPE_DEFAULT.value,
    "dashed": _Pipe.DRAW_TYPE_DASHED.value,
    "dotted": _Pipe.DRAW_TYPE_DOTTED.value,
}
PIPE_COLOR = tuple(_Pipe.COLOR.value)
_PipeItem = NodeGraphQt.qgraphics.pipe.PipeItem
_NodeViewer = NodeGraphQt.widgets.viewer.NodeViewer
_UndoStack = getattr(QtGui, "QUndoStack", None) or QtWidgets.QUndoStack  # Qt 6, Qt 5


class PipeText(QtWidgets.QGraphicsItem):
    """An edge's label at the middle of its pipe (D37), at the same size on screen whatever
    the zoom. Off by default: drawn when the pipe is hovered or selected, when the view is
    zoomed in to ``SHOW_AT_SCALE`` or more, or always (``always``: a count, a walk step)."""

    PAD = 3.0

    def __init__(self, pipe, text: str, always: bool) -> None:
        super().__init__(pipe)
        self.setFlag(QtWidgets.QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations)
        self.setAcceptedMouseButtons(QtCore.Qt.MouseButton.NoButton)
        self.setZValue(2)
        self.pipe = pipe
        self.text, self.always = text, always
        self._rect = QtCore.QRectF()
        self.set_text(text, always)

    def set_text(self, text: str, always: bool) -> None:
        self.prepareGeometryChange()
        self.text, self.always = text, always
        fm = QtGui.QFontMetricsF(QtGui.QFont())
        w, h = fm.horizontalAdvance(text) + 2 * self.PAD, fm.height() + self.PAD
        self._rect = QtCore.QRectF(-w / 2, -h / 2, w, h)
        self.update()

    def place(self) -> None:
        path = self.pipe.path()
        if not path.isEmpty():
            self.setPos(path.pointAtPercent(0.5))

    def shown(self) -> bool:
        if not self.text:
            return False
        if self.pipe.active() or self.pipe.highlighted():
            return True
        views = self.scene().views() if self.scene() is not None else []
        scale = views[0].transform().m11() if views else 1.0
        if scale < WORDS_FROM_SCALE:  # too far out to read: the words go (D65)
            return False
        return self.always or (bool(views) and scale >= SHOW_AT_SCALE)

    def boundingRect(self) -> QtCore.QRectF:  # noqa: N802 - Qt's name
        return self._rect

    def paint(self, painter, option, widget=None) -> None:
        if not self.shown():
            return
        painter.save()
        painter.setPen(QtCore.Qt.PenStyle.NoPen)
        painter.setBrush(QtGui.QColor(30, 30, 30, 190))
        painter.drawRoundedRect(self._rect, 3, 3)
        painter.setPen(QtGui.QColor(210, 210, 210))
        painter.drawText(self._rect, QtCore.Qt.AlignmentFlag.AlignCenter, self.text)
        painter.restore()


class GraphkitLine(_PipeItem):
    """The drawn line of the edges between two ports: their colour, line style and label."""

    edges: tuple[LiveEdge, ...] = ()  # every edge it stands for, the one it looks like first
    _drawn: tuple | None = None  # the styling the pens have
    _attached: str | None = None  # the attach its path was drawn with
    graphkit_label: PipeText | None = None

    def __init__(self, *args) -> None:
        super().__init__(*args)
        self.setCacheMode(QtWidgets.QGraphicsItem.CacheMode.NoCache)

    # ---- the look ------------------------------------------------------------------------
    @property
    def color(self) -> tuple[int, int, int, int]:
        color = self.edges[0].look.color if self.edges else None
        return rgba(color) if color else PIPE_COLOR

    @property
    def style(self) -> int:
        style = self.edges[0].look.style if self.edges else "solid"
        return PIPE_STYLE.get(style, PIPE_STYLE["solid"])

    def look_changed(self) -> None:
        """Take the edges' colour and line style now; a line that is hovered or selected takes
        them when it is let go."""
        if not (self.active() or self.highlighted()):
            self.reset()
        if self.attach != self._attached and self.input_port is not None:
            self.draw_path(self.input_port, self.output_port)

    @property
    def attach(self) -> str | None:
        return self.edges[0].look.attach if self.edges else None

    def set_pipe_styling(self, color, width=2, style=0) -> None:
        wanted = (tuple(color), width, style)
        if wanted != self._drawn:
            self._drawn = wanted
            super().set_pipe_styling(color, width, style)

    def reset(self) -> None:
        """NodeGraphQt's, without finding the arrow's place again: ``draw_path`` did."""
        self._active = self._highlight = False
        self.set_pipe_styling(self.color, style=self.style)
        self._label_changed()

    def activate(self) -> None:
        super().activate()
        self._label_changed()

    def highlight(self) -> None:
        super().highlight()
        self._label_changed()

    # ---- the path ------------------------------------------------------------------------
    def viewer_layout_direction(self):
        """When both nodes put their ports on the same sides (a type with fixed port sides,
        D37), the line leaves and enters on those; otherwise it follows the view's direction."""
        a, b = self.output_port, self.input_port
        if a is not None and b is not None and a.node.layout_direction == b.node.layout_direction:
            return a.node.layout_direction
        return super().viewer_layout_direction()

    def draw_path(self, start_port, end_port=None, cursor_pos=None) -> None:
        if not self._between_outlines(end_port, cursor_pos):
            super().draw_path(start_port, end_port, cursor_pos)
        if self.graphkit_label is not None:
            self.graphkit_label.place()

    def _between_outlines(self, end_port, cursor_pos) -> bool:
        """Draw the line between two outlines (D65): out of the side that faces the other node,
        to the other's outline; False when either end is drawn as NodeGraphQt draws it."""
        a, b = self.output_port, self.input_port
        if cursor_pos is not None or end_port is None or a is None or b is None:
            return False
        start, end = a.node, b.node
        if start is end or not (getattr(start, "drawn_own", False) and end.drawn_own):
            return False
        if not (start.isVisible() and end.isVisible()):
            self.setVisible(False)
            return True
        self.setVisible(True)
        a_rect, b_rect = start.sceneBoundingRect(), end.sceneBoundingRect()
        out, into = facing(a_rect, b_rect)
        self._attached = self.attach
        own = self._attached != "facing"  # a note line keeps to the facing sides
        fixed_in = ENTRY_SIDE.get(end.graphkit_entry) if own else None
        fixed_out = ENTRY_SIDE.get(start.graphkit_exit) if own else None
        into, out = fixed_in or into, fixed_out or out
        p = start.mapToScene(edge_point(start.outline(), start.width, start.height, out))
        q = end.mapToScene(edge_point(end.outline(), end.width, end.height, into))
        u = SIDES[out]
        if fixed_out is not None and (q.x() - p.x()) * u[0] + (q.y() - p.y()) * u[1] < LEAD:
            # what follows is not ahead of the exit: swing round the start, as an entry would
            across = (a_rect.width() if u[0] == 0 else a_rect.height()) / 2
            self.setPath(entering(q, into, p, out, across).toReversed())
        elif fixed_in is not None:
            across = (b_rect.width() if SIDES[into][0] == 0 else b_rect.height()) / 2
            self.setPath(entering(p, out, q, into, across))
        else:
            self.setPath(curve(p, out, q, into))
        v = SIDES[into]
        arrow = self._dir_pointer
        arrow.setScale(1.0)
        arrow.setVisible(True)
        arrow.setRotation(math.degrees(math.atan2(-v[1], -v[0])) + 90)
        arrow.setPos(QtCore.QPointF(q.x() + v[0] * 6, q.y() + v[1] * 6))
        return True

    # ---- the label (D37) -----------------------------------------------------------------
    def set_label(self, text: str, always: bool) -> None:
        if self.graphkit_label is None:
            self.graphkit_label = PipeText(self, text, always)
        else:
            self.graphkit_label.set_text(text, always)
        self.graphkit_label.place()

    def _label_changed(self) -> None:
        if self.graphkit_label is not None:
            self.graphkit_label.update()


class GraphkitViewer(_NodeViewer):
    """NodeGraphQt's viewer, drawing connections as ``GraphkitLine``; a person's zoom or pan
    (the wheel, a drag) calls ``taken`` (D65: the view stops following)."""

    taken: Callable[[], None] | None = None
    _resizing = False  # NodeGraphQt zooms as the window resizes: not the person's zoom

    def _set_viewer_zoom(self, value, sensitivity=None, pos=None) -> None:
        if self.taken is not None and not self._resizing:
            self.taken()
        super()._set_viewer_zoom(value, sensitivity, pos)

    def _set_viewer_pan(self, pos_x, pos_y) -> None:
        if self.taken is not None:
            self.taken()
        super()._set_viewer_pan(pos_x, pos_y)

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt's name
        self._resizing = True
        try:
            super().resizeEvent(event)
        finally:
            self._resizing = False

    def establish_connection(self, start_port, end_port) -> None:
        line = GraphkitLine()
        self.scene().addItem(line)
        line.set_connections(start_port, end_port)
        line.draw_path(line.input_port, line.output_port)
        if start_port.node.selected or end_port.node.selected:
            line.highlight()
        if not start_port.node.visible or not end_port.node.visible:
            line.hide()


def new_node_graph() -> NodeGraphQt.NodeGraph:
    """A NodeGraphQt graph whose connections are ours."""
    undo = _UndoStack()
    graph = NodeGraphQt.NodeGraph(undo_stack=undo, viewer=GraphkitViewer(undo_stack=undo))
    undo.setParent(graph)
    return graph
