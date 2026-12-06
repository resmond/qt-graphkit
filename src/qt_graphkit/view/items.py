"""Scene items that draw a perspective's channels (D25) on NodeGraphQt.

``GraphkitNodeItem`` draws a node in one of the forms: **dot** (a small circle, no text),
**name** (NodeGraphQt's own look), **name-type** and **card** (the name, then text lines the
core made). ``style_pipe`` sets a connection's colour, line style and opacity so that they
survive NodeGraphQt's hover and selection resets.
"""

from __future__ import annotations

from qt_graphkit._qt import QtCore, QtGui
from qt_graphkit.view._engine import NodeGraphQt

DOT = 18.0  # diameter of a node drawn as a dot
LINE_PAD = 6.0
_NodeItem = NodeGraphQt.qgraphics.node_base.NodeItem
_Pipe = NodeGraphQt.constants.PipeEnum
PIPE_STYLE = {
    "solid": _Pipe.DRAW_TYPE_DEFAULT.value,
    "dashed": _Pipe.DRAW_TYPE_DASHED.value,
    "dotted": _Pipe.DRAW_TYPE_DOTTED.value,
}
PIPE_COLOR = tuple(_Pipe.COLOR.value)


Z_NODE = NodeGraphQt.constants.Z_VAL_NODE
Z_DEPTH = 0.8  # a node at depth 1 is drawn this much below one at depth 0 (pipes stay below)
Z_VIEW = 0.15  # the farthest node from the camera is drawn this much below the nearest


def rgba(color: str, alpha: int = 255) -> tuple[int, int, int, int]:
    c = color.lstrip("#")
    if len(c) == 3:
        c = "".join(ch * 2 for ch in c)
    return int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16), alpha


def desaturated(color: tuple, amount: float) -> tuple[int, int, int, int]:
    """``color`` (r, g, b[, a]) with its saturation cut by ``amount`` (0 to 1)."""
    if amount <= 0:
        return tuple(color)
    c = QtGui.QColor(*color)
    h, sat, v, a = c.getHsv()
    c.setHsv(max(h, 0), round(sat * (1 - amount)), v, a)
    return c.red(), c.green(), c.blue(), c.alpha()


class GraphkitNodeItem(_NodeItem):
    """NodeGraphQt's node item, with the model's tooltip and the perspective's forms."""

    graphkit_tooltip: str = ""
    graphkit_form: str = "name"
    graphkit_lines: tuple[str, ...] = ()
    graphkit_depth: float = 0.0
    graphkit_view_depth: float = 0.0  # 0 nearest the camera, 1 farthest (arranged views)
    text_panel = None  # a TextPanel when the node's text is shown inside it

    # ---- depth -------------------------------------------------------------------------
    def set_depth(self, depth: float, view: float | None = None) -> None:
        """Draw order from depth: front (0) above back (1), then from the distance to the
        camera (``view``, 0 to 1) in an arranged view; the selected stay on top."""
        self.graphkit_depth = depth
        if view is not None:
            self.graphkit_view_depth = view
        self._place_z()

    def _place_z(self) -> None:
        z = Z_NODE - Z_DEPTH * self.graphkit_depth - Z_VIEW * self.graphkit_view_depth
        self.setZValue(z + (1 if self.selected else 0))

    def itemChange(self, change, value):
        result = super().itemChange(change, value)  # NodeGraphQt resets the z value here
        if change == self.GraphicsItemChange.ItemSelectedHasChanged:
            self._place_z()
        return result

    def set_scale(self, scale: float) -> None:
        self.setTransformOriginPoint(self._width / 2, self._height / 2)
        self.setScale(scale)

    # ---- tooltip -------------------------------------------------------------------------
    def _tooltip_disable(self, state):
        # NodeGraphQt regenerates the tooltip on every layout; supply the model's text.
        if self.graphkit_tooltip:
            self.setToolTip(self.graphkit_tooltip)
        else:
            super()._tooltip_disable(state)

    # ---- forms -------------------------------------------------------------------------
    def set_form(self, form: str, lines: tuple[str, ...]) -> bool:
        """Change the form and its text lines; returns True when the node was redrawn."""
        if (form, lines) == (self.graphkit_form, self.graphkit_lines):
            return False
        self.graphkit_form, self.graphkit_lines = form, lines
        self.draw_node()
        return True

    def draw_node(self):
        super().draw_node()  # sizes, then shows the port labels again
        self._show_parts()

    def _show_parts(self) -> None:
        """What a form shows: a dot has no title, icon or port labels, and its ports are
        transparent (still there, so the pipes end on the dot)."""
        dot = self.graphkit_form == "dot"
        shown = not dot and not self._proxy_mode
        self._text_item.setVisible(shown)
        self._icon_item.setVisible(shown)
        for port, text in [*self._input_items.items(), *self._output_items.items()]:
            port.setOpacity(0.0 if dot else 1.0)
            text.setVisible(shown and port.display_name)

    def _line_font(self) -> QtGui.QFont:
        font = QtGui.QFont(self._text_item.font())
        font.setPointSizeF(max(6.0, font.pointSizeF() - 1.0))
        return font

    def _lines_size(self) -> tuple[float, float]:
        if not self.graphkit_lines:
            return 0.0, 0.0
        fm = QtGui.QFontMetricsF(self._line_font())
        width = max(fm.horizontalAdvance(line) for line in self.graphkit_lines)
        return width + 2 * LINE_PAD, len(self.graphkit_lines) * fm.height() + LINE_PAD

    def set_text_panel(self, panel) -> None:
        """Show a text panel inside the node, below its lines (None: take it away)."""
        self.text_panel = panel
        self.prepareGeometryChange()  # the scene's index must learn the new size
        self.draw_node()

    def calc_size(self, add_w=0.0, add_h=0.0):
        w, h = super().calc_size(add_w, add_h)
        lw, lh = self._lines_size()
        w, h = max(w, lw), h + lh
        if self.text_panel is not None:
            pw, ph = self.text_panel.size()
            w, h = max(w, pw + 2 * LINE_PAD), h + ph + LINE_PAD
        return w, h

    def _set_base_size(self, add_w=0.0, add_h=0.0):
        if self.graphkit_form == "dot":
            self._width = self._height = DOT
            return
        super()._set_base_size(add_w, add_h)

    def align_ports(self, v_offset=0.0):
        if self.graphkit_form != "dot":
            super().align_ports(v_offset)
            return
        for ports, x in ((self.inputs, 0.0), (self.outputs, DOT)):
            for port in ports:
                r = port.boundingRect()
                port.setPos(x - r.width() / 2, (DOT - r.height()) / 2)

    def set_proxy_mode(self, mode):
        changed = mode is not self._proxy_mode
        super().set_proxy_mode(mode)
        if changed and self.graphkit_form == "dot":
            self._show_parts()

    def paint(self, painter, option, widget):
        if self.graphkit_form == "dot":
            self._paint_dot(painter)
            return
        super().paint(painter, option, widget)
        if self._proxy_mode:
            return
        panel_h = 0.0
        if self.text_panel is not None:
            panel_h = self.text_panel.size()[1] + LINE_PAD
            self.text_panel.paint(painter, self._width, self._height, self.text_color)
        if self.graphkit_lines:
            self._paint_lines(painter, panel_h)

    def _paint_dot(self, painter: QtGui.QPainter) -> None:
        painter.save()
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing, True)
        border = NodeGraphQt.constants.NodeEnum.SELECTED_BORDER_COLOR.value
        pen = QtGui.QPen(QtGui.QColor(*(border if self.selected else self.border_color)))
        pen.setWidthF(1.5 if self.selected else 1.0)
        painter.setPen(pen)
        painter.setBrush(QtGui.QColor(*self.color))
        painter.drawEllipse(QtCore.QRectF(0.5, 0.5, DOT - 1, DOT - 1))
        painter.restore()

    def _paint_lines(self, painter: QtGui.QPainter, above: float = 0.0) -> None:
        painter.save()
        font = self._line_font()
        fm = QtGui.QFontMetricsF(font)
        painter.setFont(font)
        painter.setPen(QtGui.QColor(*self.text_color))
        y = self._height - above - len(self.graphkit_lines) * fm.height() - LINE_PAD / 2
        for line in self.graphkit_lines:
            painter.drawText(QtCore.QPointF(LINE_PAD, y + fm.ascent()), line)
            y += fm.height()
        painter.restore()


def style_pipe(pipe, color: str | None, style: str, opacity: float) -> None:
    """Colour, line style and opacity of one drawn connection; kept through hover resets
    (NodeGraphQt's ``reset()`` restores ``pipe.color`` and ``pipe.style``)."""
    pipe.color = rgba(color) if color else PIPE_COLOR
    pipe.style = PIPE_STYLE.get(style, PIPE_STYLE["solid"])
    pipe.setOpacity(opacity)
    if not (pipe.active() or pipe.highlighted()):
        pipe.reset()
