"""Scene items that draw a perspective's channels (D25) on NodeGraphQt.

``GraphkitNodeItem`` draws a node in one of the forms: **dot** (a small circle, no text),
**name** (NodeGraphQt's own look), **name-type** and **card** (the name, then text lines the
core made). ``style_pipe`` sets a connection's colour, line style and opacity so that they
survive NodeGraphQt's hover and selection resets.
"""

from __future__ import annotations

from graphkit_core.model import SHOW_AT_SCALE

from qt_graphkit._qt import QtCore, QtGui, QtWidgets
from qt_graphkit.view._engine import NodeGraphQt

DOT = 18.0  # diameter of a node drawn as a dot
LINE_PAD = 6.0
EDGE_BAND = 12.0  # NodeGraphQt's band along a vertical node's top and bottom edges, and a gap
_NodeItem = NodeGraphQt.qgraphics.node_base.NodeItem
_Pipe = NodeGraphQt.constants.PipeEnum
PIPE_STYLE = {
    "solid": _Pipe.DRAW_TYPE_DEFAULT.value,
    "dashed": _Pipe.DRAW_TYPE_DASHED.value,
    "dotted": _Pipe.DRAW_TYPE_DOTTED.value,
}
PIPE_COLOR = tuple(_Pipe.COLOR.value)
VERTICAL = NodeGraphQt.constants.LayoutDirectionEnum.VERTICAL.value
HORIZONTAL = NodeGraphQt.constants.LayoutDirectionEnum.HORIZONTAL.value
# a node type's fixed port sides (style "port_sides", D37) -> NodeGraphQt's direction
PORT_SIDES = {"top-bottom": VERTICAL, "left-right": HORIZONTAL}
SLOT_LABEL_PAD = 4.0
HALO = 7.0  # how far a halo reaches beyond the node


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
    graphkit_size: tuple[float | None, float | None] = (None, None)  # a pose's size (D30)
    graphkit_slots: tuple[str, ...] = ()  # a posed focus's ports, in slot order on its face
    graphkit_slot_at: tuple[float, ...] = ()  # where each stands along the face, 0 to 1
    text_panel = None  # a TextPanel when the node's text is shown inside it
    graphkit_emphasis: str = "none"  # strong, halo, dashed, bold (D33)
    editor = None  # a QGraphicsProxyWidget: controls drawn inside the node (D33)

    # ---- emphasis (D33) ------------------------------------------------------------------
    def set_emphasis(self, emphasis: str) -> bool:
        """Stand out besides colour: "strong" (a heavy border), "halo" (a glow around the
        node), "dashed" (a dashed border), "bold" (a bold name), "none"; True if changed."""
        if emphasis == self.graphkit_emphasis:
            return False
        self.prepareGeometryChange()  # a halo reaches beyond the node
        self.graphkit_emphasis = emphasis
        font = self._text_item.font()
        if font.bold() != (emphasis == "bold"):
            font.setBold(emphasis == "bold")
            self._text_item.setFont(font)
            self.draw_node()
        self.update()
        return True

    _base_rect = False  # True while NodeGraphQt paints: it draws its body over boundingRect()

    def boundingRect(self):  # noqa: N802 - Qt's name
        rect = super().boundingRect()
        if self.graphkit_emphasis == "halo" and not self._base_rect:
            return rect.adjusted(-HALO, -HALO, HALO, HALO)
        return rect

    def _paint_emphasis(self, painter: QtGui.QPainter, behind: bool) -> None:
        e = self.graphkit_emphasis
        if e not in ("strong", "halo", "dashed") or (e == "halo") != behind:
            return
        painter.save()
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing, True)
        painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
        rect = QtCore.QRectF(0.0, 0.0, self._width, self._height)
        color = QtGui.QColor(*self.border_color[:3])
        if e == "halo":
            for k, alpha in ((HALO, 40), (HALO * 0.6, 70), (HALO * 0.3, 110)):
                c = QtGui.QColor(color)
                c.setAlpha(alpha)
                painter.setPen(QtGui.QPen(c, k))
                painter.drawRoundedRect(rect.adjusted(-k / 2, -k / 2, k / 2, k / 2), 6, 6)
        else:
            pen = QtGui.QPen(color, 3.5 if e == "strong" else 2.0)
            if e == "dashed":
                pen.setStyle(QtCore.Qt.PenStyle.DashLine)
            painter.setPen(pen)
            painter.drawRoundedRect(rect.adjusted(1.5, 1.5, -1.5, -1.5), 4, 4)
        painter.restore()

    # ---- controls inside the node (D33) --------------------------------------------------
    def set_editor(self, widget: QtWidgets.QWidget | None) -> None:
        """Show ``widget`` inside the node, below its name, in place of its lines (None: take
        it away). The node grows to hold it; the widget gets the mouse and the keyboard."""
        if self.editor is not None:
            old = self.editor
            self.editor = None
            w = old.widget()
            if w is not None:
                old.setWidget(None)
                w.deleteLater()
            if old.scene() is not None:
                old.scene().removeItem(old)
        if widget is not None:
            proxy = QtWidgets.QGraphicsProxyWidget(self)
            proxy.setWidget(widget)
            proxy.setZValue(5)
            self.editor = proxy
        self.prepareGeometryChange()
        self.draw_node()

    def _editor_size(self) -> tuple[float, float]:
        if self.editor is None or self.editor.widget() is None:
            return 0.0, 0.0
        widget = self.editor.widget()
        hint = widget.sizeHint().expandedTo(widget.minimumSize())  # never narrower than it can be
        return float(hint.width()), float(hint.height())

    def refit_editor(self) -> None:
        """The editor's content changed size: grow or shrink the node to it."""
        self.prepareGeometryChange()
        self.draw_node()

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

    # ---- shape (D30) ---------------------------------------------------------------------
    @property
    def vertical(self) -> bool:
        return self.layout_direction == VERTICAL

    def set_shape(
        self,
        width: float | None,
        height: float | None,
        slots: tuple[str, ...] = (),
        at: tuple[float, ...] = (),
    ) -> bool:
        """A size the layout asks for (None: the node's own), the ports that stand in slots
        along its face and where (0 to 1; none: equal slots); True when it was redrawn."""
        shape = ((width, height), slots, at)
        if shape == (self.graphkit_size, self.graphkit_slots, self.graphkit_slot_at):
            return False
        self.graphkit_size, self.graphkit_slots, self.graphkit_slot_at = shape
        self.prepareGeometryChange()
        self.draw_node()
        return True

    @property
    def _bottom_band(self) -> float:
        """The strip a vertical node keeps clear above its bottom edge, where its output
        ports stand (NodeGraphQt draws a band there); lines and controls stay above it."""
        return EDGE_BAND if self.vertical and self._output_items else 0.0

    def align_icon(self, h_offset=0.0, v_offset=0.0):
        # NodeGraphQt puts a vertical node's icon outside it, to the right: keep it inside
        if self.vertical:
            self._icon_item.setPos(6.0, 12.0)
            return
        super().align_icon(h_offset, v_offset)

    def align_label(self, h_offset=0.0, v_offset=0.0):
        if not self.vertical:
            super().align_label(h_offset, v_offset)
            return
        # NodeGraphQt puts a vertical node's name outside it, to the right: keep it inside,
        # centred below the top edge, so nodes side by side do not cover each other's names;
        # above the bottom edge when named slots stand on the top edge (a pose at the bottom)
        r = self._text_item.boundingRect()
        y = 10.0
        if self.graphkit_slots and not self._slots_on_bottom():
            y = max(10.0, self._height - r.height() - 6.0)
        self._text_item.setPos((self._width - r.width()) / 2, y)

    def _slots_on_bottom(self) -> bool:
        return any(p.name in self.graphkit_slots for p in self._output_items)

    def _slot_ports(self):
        """(port, its text item, slot index or None) for every port, outputs first."""
        index = {name: k for k, name in enumerate(self.graphkit_slots)}
        for items in (self._output_items, self._input_items):
            for port, text in items.items():
                yield port, text, index.get(port.name)

    def _slot_centres(self) -> list[float]:
        """Where each slot's port stands along the face, 0 to 1."""
        n = len(self.graphkit_slots)
        if len(self.graphkit_slot_at) == n:
            return list(self.graphkit_slot_at)
        return [(k + 0.5) / n for k in range(n)]

    def _align_slots(self) -> None:
        """Slotted ports at their slots' centres along the face; the others in a corner."""
        at = self._slot_centres()
        w, h = self._width, self._height
        for port, text, k in self._slot_ports():
            r = port.boundingRect()
            out = port in self._output_items
            if self.vertical:
                x = at[k] * w if k is not None else (w - 8 if out else 8)
                port.setPos(x - r.width() / 2, port.y())
                continue
            y = at[k] * h if k is not None else h - 8
            port.setPos(port.x(), y - r.height() / 2)
            t = text.boundingRect()
            tx = port.x() - t.width() + 2 if out else port.x() + r.width() - 2
            text.setPos(tx, y - t.height() / 2)

    def _paint_slots(self, painter: QtGui.QPainter) -> None:
        """Faint dividers between the slots and, sideways (vertical layout), the slots' names
        on the face their ports stand on (NodeGraphQt hides port names there)."""
        at = self._slot_centres()
        bounds = [0.0, *((a + b) / 2 for a, b in zip(at, at[1:], strict=False)), 1.0]
        painter.save()
        color = QtGui.QColor(*self.text_color)
        color.setAlpha(60)
        painter.setPen(QtGui.QPen(color, 1.0, QtCore.Qt.PenStyle.DashLine))
        w, h = self._width, self._height
        for b in bounds[1:-1]:
            if self.vertical:
                y0, y1 = (h * 0.45, h) if self._slots_on_bottom() else (0.0, h * 0.55)
                painter.drawLine(QtCore.QPointF(b * w, y0), QtCore.QPointF(b * w, y1))
            else:
                painter.drawLine(QtCore.QPointF(w * 0.4, b * h), QtCore.QPointF(w, b * h))
        if self.vertical:
            font = self._line_font()
            fm = QtGui.QFontMetricsF(font)
            painter.setFont(font)
            painter.setPen(QtGui.QColor(*self.text_color))
            on_bottom = self._slots_on_bottom()
            y = h - SLOT_LABEL_PAD - fm.descent() - 6 if on_bottom else fm.ascent() + 10
            for k, name in enumerate(self.graphkit_slots):
                room = (bounds[k + 1] - bounds[k]) * w - 6
                text = fm.elidedText(name, QtCore.Qt.TextElideMode.ElideRight, room)
                cx = at[k] * w
                painter.drawText(QtCore.QPointF(cx - fm.horizontalAdvance(text) / 2, y), text)
        painter.restore()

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
        if self.editor is not None:
            ew, eh = self._editor_size()
            self.editor.setGeometry(
                QtCore.QRectF(
                    LINE_PAD,
                    self._height - eh - LINE_PAD - self._bottom_band,
                    self._width - 2 * LINE_PAD,
                    eh,
                )
            )

    def _show_parts(self) -> None:
        """What a form shows: a dot has no title, icon or port labels, and its ports are
        transparent (still there, so the pipes end on the dot)."""
        dot = self.graphkit_form == "dot"
        shown = not dot and not self._proxy_mode
        self._text_item.setVisible(shown)
        self._icon_item.setVisible(shown)
        for port, text in [*self._input_items.items(), *self._output_items.items()]:
            port.setOpacity(0.0 if dot else 1.0)
            # sideways (vertical layout) NodeGraphQt hides port names: they would overlap
            text.setVisible(shown and port.display_name and not self.vertical)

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
        if self.vertical:  # NodeGraphQt sizes a vertical node by its ports alone
            w = max(w, self._text_item.boundingRect().width() + 16)
            h = max(h, self._text_item.boundingRect().height() + 22)
            if self.graphkit_slots:
                h += QtGui.QFontMetricsF(self._line_font()).height() + SLOT_LABEL_PAD
        lw, lh = self._lines_size() if self.editor is None else self._editor_size()
        if self.editor is not None:
            lw, lh = lw + 2 * LINE_PAD, lh + LINE_PAD
        if lh:
            lh += self._bottom_band
        w, h = max(w, lw), h + lh
        want_w, want_h = self.graphkit_size
        w, h = max(w, want_w or 0.0), max(h, want_h or 0.0)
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
            if self.graphkit_slots:
                self._align_slots()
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
        self._paint_emphasis(painter, behind=True)
        self._base_rect = True
        try:
            super().paint(painter, option, widget)
        finally:
            self._base_rect = False
        self._paint_emphasis(painter, behind=False)
        if self._proxy_mode:
            return
        panel_h = 0.0
        if self.text_panel is not None:
            panel_h = self.text_panel.size()[1] + LINE_PAD
            self.text_panel.paint(painter, self._width, self._height, self.text_color)
        if self.graphkit_lines and self.editor is None:
            self._paint_lines(painter, panel_h)
        if self.graphkit_slots:
            self._paint_slots(painter)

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
        y = self._height - above - self._bottom_band
        y -= len(self.graphkit_lines) * fm.height() + LINE_PAD / 2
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


def orient_pipe(pipe) -> None:
    """Curve ``pipe`` to suit its ends: when both nodes put their ports on the same sides
    (a type with fixed port sides, D37), the pipe leaves and enters on those sides;
    otherwise it follows the view's direction (NodeGraphQt's pipes only know the view's)."""
    base = type(pipe).viewer_layout_direction

    def direction(self):
        a, b = self.output_port, self.input_port
        if a is not None and b is not None:
            da, db = a.node.layout_direction, b.node.layout_direction
            if da == db:
                return da
        return base(self)

    pipe.viewer_layout_direction = direction.__get__(pipe)
    if pipe.input_port is not None and pipe.output_port is not None:
        pipe.draw_path(pipe.input_port, pipe.output_port)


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
        if self.always or self.pipe.active() or self.pipe.highlighted():
            return True
        views = self.scene().views() if self.scene() is not None else []
        return bool(views) and views[0].transform().m11() >= SHOW_AT_SCALE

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


def label_pipe(pipe, text: str, always: bool) -> None:
    """Give ``pipe`` this label (D37), kept at its middle as it is redrawn and redrawn as it
    is hovered, selected or let go."""
    label = getattr(pipe, "graphkit_label", None)
    if label is not None:
        label.set_text(text, always)
        label.place()
        return
    label = pipe.graphkit_label = PipeText(pipe, text, always)
    cls = type(pipe)

    def after(name: str, then) -> None:
        method = getattr(cls, name)

        def wrapped(self, *args, **kwargs):
            out = method(self, *args, **kwargs)
            then()
            return out

        setattr(pipe, name, wrapped.__get__(pipe))

    after("draw_path", label.place)
    for name in ("activate", "highlight", "reset"):
        after(name, label.update)
    label.place()
