"""Scene items that draw a perspective's channels (D25) on NodeGraphQt.

``GraphkitNodeItem`` draws a node in one of the forms: **dot** (a small circle, no text),
**name** (NodeGraphQt's own look), **name-type** and **card** (the name, then text lines the
core made), and **repeat** (a composite rule's box with a row per member, D65). A node with an
**outline** (box, cylinder, pill, diamond, hexagon; D65) is drawn as that outline around its
name; its **note** shows below it when the view is zoomed in close or it is selected.
Connections are drawn by ``lines.GraphkitLine``.

The item reads its colours from its live node (``graphkit_core.live``, D58) while it paints, and
keeps none of its own. What decides its size or what Qt must know beforehand (form, lines,
emphasis, shape, depth, scale, opacity) is handed to it when it changed.
"""

from __future__ import annotations

from collections.abc import Callable

from graphkit_core.live import LiveNode
from graphkit_core.model import NOTE_AT_SCALE
from graphkit_core.mwidget import design as D
from graphkit_core.perspective import Row

from qt_graphkit._qt import QtCore, QtGui, QtWidgets
from qt_graphkit.view._engine import NodeGraphQt
from qt_graphkit.view.repeat import RepeatForm
from qt_graphkit.view.shapes import (
    CENTRE,
    LEFT,
    R,
    outline_path,
    outline_size,
    text_area,
    text_size,
)

DOT = 18.0  # diameter of a node drawn as a dot
LINE_PAD = 6.0
EDGE_BAND = 12.0  # NodeGraphQt's band along a vertical node's top and bottom edges, and a gap
_NodeItem = NodeGraphQt.qgraphics.node_base.NodeItem
VERTICAL = NodeGraphQt.constants.LayoutDirectionEnum.VERTICAL.value
HORIZONTAL = NodeGraphQt.constants.LayoutDirectionEnum.HORIZONTAL.value
# a node type's fixed port sides (style "port_sides", D37) -> NodeGraphQt's direction
PORT_SIDES = {"top-bottom": VERTICAL, "left-right": HORIZONTAL}
SLOT_LABEL_PAD = 4.0
HALO = 7.0  # how far a halo reaches beyond the node
SCHEME = "dark"  # the scene's own colours: design's roles (D69) in this scheme
SELECTED_EDGE = D.rgba_of(D.colour(SCHEME, "selected"), 255)[:3]  # a selected node's outline
NOTE_BACK = D.rgba_of(D.colour(SCHEME, "canvas"), 240)  # a note card: see-through canvas
NOTE_KIND = D.mix(D.colour(SCHEME, "text-dim"), D.colour(SCHEME, "text"), 0.5)
NOTE_TEXT = D.colour(SCHEME, "title")
CLICK = 4  # a press and release closer than this (px) is a click, not a drag


def _scale_of(item: QtWidgets.QGraphicsItem) -> float:
    """How far the first view of the item's scene is zoomed in (1: the scene's own size)."""
    views = item.scene().views() if item.scene() is not None else []
    return views[0].transform().m11() if views else 1.0


class NoteItem(QtWidgets.QGraphicsItem):
    """A node's note (D65), below it: shown when the view is zoomed in to ``NOTE_AT_SCALE`` or
    the node is selected. It never takes a click."""

    WIDE = 200.0

    def __init__(self, node: GraphkitNodeItem) -> None:
        super().__init__(node)
        self.node = node
        self.setZValue(6)
        self.setAcceptedMouseButtons(QtCore.Qt.MouseButton.NoButton)
        self.h = 0.0
        self.fit()

    def _font(self, bold: bool = False) -> QtGui.QFont:
        font = QtGui.QFont(self.node._text_item.font())
        font.setPointSizeF(max(6.0, font.pointSizeF() - 1.5))
        font.setBold(bold)
        return font

    def fit(self) -> None:
        self.prepareGeometryChange()
        body = self.node.graphkit_note
        self.h = 22 + (text_size(body, self._font(), self.WIDE - 16)[1] + 4 if body else 0)
        self.setPos((self.node._width - self.WIDE) / 2, self.node._height + 5)

    def shown(self) -> bool:
        node = self.node
        if not node.graphkit_note or node.live is None or node.graphkit_form == "repeat":
            return False  # a repeat form's rows say it already
        return node.selected or _scale_of(self) >= NOTE_AT_SCALE

    def shape(self) -> QtGui.QPainterPath:  # never in the way of a click
        return QtGui.QPainterPath()

    def boundingRect(self) -> QtCore.QRectF:  # noqa: N802 - Qt's name
        return R(-1, -1, self.WIDE + 2, self.h + 2)

    def paint(self, painter, option, widget=None) -> None:
        if not self.shown():
            return
        painter.save()
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing, True)
        painter.setPen(QtGui.QPen(QtGui.QColor(*self.node.border_color[:3]).lighter(135), 1))
        painter.setBrush(QtGui.QColor(*NOTE_BACK))
        corner = D.radius("small")
        painter.drawRoundedRect(R(0, 0, self.WIDE, self.h), corner, corner)
        painter.setPen(QtGui.QColor(NOTE_KIND))
        painter.setFont(self._font(bold=True))
        painter.drawText(R(8, 3, self.WIDE - 16, 16), LEFT, self.node.live.fact.type)
        painter.setPen(QtGui.QColor(NOTE_TEXT))
        painter.setFont(self._font())
        painter.drawText(R(8, 20, self.WIDE - 16, self.h), LEFT, self.node.graphkit_note)
        painter.restore()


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


def _from_look(channel: str) -> property:
    """A colour read from the live node's look. NodeGraphQt's own (what it wrote when it made
    the item) shows where the look says nothing."""

    def read(item: GraphkitNodeItem) -> tuple[int, int, int, int]:
        own = item._properties[channel]
        look = item.live.look if item.live is not None else None
        if look is None:
            return own
        value = getattr(look, channel)
        return desaturated(rgba(value) if value else own, look.desaturate)

    def write(item: GraphkitNodeItem, color) -> None:
        item._properties[channel] = tuple(color)

    return property(read, write)


class GraphkitNodeItem(_NodeItem):
    """NodeGraphQt's node item, with the model's tooltip and the perspective's forms."""

    live: LiveNode | None = None
    _seen: tuple | None = None  # the colours it was last told to paint
    color = _from_look("color")
    border_color = _from_look("border_color")
    text_color = _from_look("text_color")

    def look_changed(self) -> None:
        """Paint again if the live node's colours are others than before (Qt asks for a paint
        only when told to)."""
        colors = (self.color, self.border_color, self.text_color)
        if colors != self._seen:
            self._seen = colors
            self._set_text_color(colors[2])  # the name and port labels are Qt's text items
            self.update()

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
    graphkit_outline: str | None = None  # D65: box, cylinder, pill, diamond, hexagon
    graphkit_note: str = ""  # D65: shown below when close or selected
    graphkit_rows: tuple[Row, ...] = ()  # D65: the repeat form's rows
    graphkit_entry: str = "facing"  # D65: where lines come in: facing, top, left, right, bottom
    graphkit_exit: str = "facing"  # D65: where lines leave
    open_rows: frozenset[int] = frozenset()  # rows shown open (view state, not facts)
    note_item: NoteItem | None = None
    # called when the node grew or shrank by itself (a row opened): the view makes room
    resized: Callable[[], None] | None = None
    # called with a row's index when a row of the repeat form is clicked (D66: its code shows)
    row_clicked: Callable[[int], None] | None = None
    _pressed_at: QtCore.QPointF | None = None

    # ---- outlines, notes and the repeat form (D65) ---------------------------------------
    @property
    def drawn_own(self) -> bool:
        """Whether the item draws itself (an outline or the repeat form) rather than as
        NodeGraphQt does; text shown inside it, or controls, keep NodeGraphQt's box."""
        if self.text_panel is not None or self.editor is not None:
            return False
        return self.graphkit_form == "repeat" or (
            self.graphkit_outline is not None and self.graphkit_form != "dot"
        )

    def set_presentation(self, outline: str | None, note: str, rows: tuple[Row, ...]) -> bool:
        """Its outline, its note and (repeat form) its rows; True when it was redrawn."""
        if (outline, note, rows) == (self.graphkit_outline, self.graphkit_note, self.graphkit_rows):
            return False
        if rows != self.graphkit_rows:
            self.open_rows = frozenset()
        self.graphkit_outline, self.graphkit_note, self.graphkit_rows = outline, note, rows
        self.prepareGeometryChange()
        self.draw_node()
        return True

    def set_entry(self, entry: str, exit: str = "facing") -> None:  # noqa: A002 - the channel
        """The sides where lines come into it and leave it (D65); its lines are redrawn when
        either changes."""
        if (entry, exit) != (self.graphkit_entry, self.graphkit_exit):
            self.graphkit_entry, self.graphkit_exit = entry, exit
            for port in [*self.inputs, *self.outputs]:
                port.redraw_connected_pipes()

    @property
    def label(self) -> str:
        return self.live.fact.label if self.live is not None else self.name

    def _repeat(self) -> RepeatForm:
        return RepeatForm(self.label, self.graphkit_rows, self.open_rows, self._text_item.font())

    def outline(self) -> QtGui.QPainterPath | None:
        """The drawn outline in the item's coordinates (None: NodeGraphQt's own box)."""
        if not self.drawn_own:
            return None
        if self.graphkit_form == "repeat":
            path = QtGui.QPainterPath()
            corner = D.radius("medium")  # as the repeat form draws it
            path.addRoundedRect(R(0, 0, self._width, self._height), corner, corner)
            return path
        return outline_path(self.graphkit_outline, self._width, self._height)

    def shape(self) -> QtGui.QPainterPath:
        path = self.outline()
        return path if path is not None else super().shape()

    def toggle_row(self, i: int) -> None:
        """Open or close row ``i`` of the repeat form, in place; the view makes room."""
        if not 0 <= i < len(self.graphkit_rows) or not self.graphkit_rows[i].folds:
            return
        self.open_rows = self.open_rows ^ {i}
        self.prepareGeometryChange()
        self.draw_node()
        if self.resized is not None:
            self.resized()
        for port in [*self.inputs, *self.outputs]:
            port.redraw_connected_pipes()
        self.update()

    def _own_size(self) -> tuple[float, float]:
        if self.graphkit_form == "repeat":
            form = self._repeat()
            return form.width, form.height
        tw, th = text_size(self.label, self._text_item.font())
        return outline_size(self.graphkit_outline, tw, th)

    def _paint_own(self, painter: QtGui.QPainter) -> None:
        fill, edge = QtGui.QColor(*self.color), QtGui.QColor(*self.border_color)
        ink = QtGui.QColor(*self.text_color)
        words = not self._proxy_mode
        if self.graphkit_form == "repeat":
            self._repeat().paint(painter, fill, edge, ink, self.selected, words)
            return
        w, h, path = self._width, self._height, self.outline()
        e = self.graphkit_emphasis
        painter.save()
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing, True)
        if e == "halo":
            for k, alpha in ((HALO, 40), (HALO * 0.6, 70), (HALO * 0.3, 110)):
                c = QtGui.QColor(edge)
                c.setAlpha(alpha)
                painter.setPen(QtGui.QPen(c, k))
                painter.drawPath(path)
        pen = QtGui.QPen(edge, 2.2 if e in ("strong", "dashed") else 1.2)
        if self.selected:
            pen = QtGui.QPen(QtGui.QColor(*SELECTED_EDGE), 2.6)
        elif e == "dashed":
            pen.setStyle(QtCore.Qt.PenStyle.DashLine)
        painter.setPen(pen)
        painter.setBrush(fill)
        painter.drawPath(path)
        if self.graphkit_outline == "cylinder":  # the near rim of its top
            painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
            painter.drawArc(R(0, 0, w, 16), 180 * 16, 180 * 16)
        if words:
            font = QtGui.QFont(self._text_item.font())
            font.setBold(e == "bold")
            painter.setFont(font)
            painter.setPen(ink)
            area = text_area(self.graphkit_outline, w, h)
            tw, _ = text_size(self.label, font)  # as wide as measured: it wraps at the same words
            area = R(area.center().x() - tw / 2 - 1, area.y(), tw + 2, area.height())
            painter.drawText(area, CENTRE, self.label)
        painter.restore()

    def _fit_note(self) -> None:
        if self.graphkit_note and self.note_item is None:
            self.note_item = NoteItem(self)
        if self.note_item is not None:
            self.note_item.setVisible(bool(self.graphkit_note))
            self.note_item.fit()

    def mousePressEvent(self, event):  # noqa: N802 - Qt's name
        self._pressed_at = event.pos() if self.graphkit_form == "repeat" else None
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):  # noqa: N802 - Qt's name
        at, self._pressed_at = self._pressed_at, None
        super().mouseReleaseEvent(event)
        if at is not None and (event.pos() - at).manhattanLength() < CLICK and self.drawn_own:
            row = self._repeat().row_at(event.pos().y())
            if row is not None:
                self.toggle_row(row)
                if self.row_clicked is not None:
                    self.row_clicked(row)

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
                corner = D.radius("medium")
                painter.drawRoundedRect(rect.adjusted(-k / 2, -k / 2, k / 2, k / 2), corner, corner)
        else:
            pen = QtGui.QPen(color, 3.5 if e == "strong" else 2.0)
            if e == "dashed":
                pen.setStyle(QtCore.Qt.PenStyle.DashLine)
            painter.setPen(pen)
            corner = D.radius("small")
            painter.drawRoundedRect(rect.adjusted(1.5, 1.5, -1.5, -1.5), corner, corner)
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
            if self.note_item is not None:
                self.note_item.update()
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
        self._fit_note()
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
        dot = self.graphkit_form == "dot" or self.drawn_own  # drawn by itself: its own words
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
        if self.drawn_own:
            self._width, self._height = self._own_size()
            return
        super()._set_base_size(add_w, add_h)

    def align_ports(self, v_offset=0.0):
        if self.graphkit_form != "dot" and not self.drawn_own:
            super().align_ports(v_offset)
            if self.graphkit_slots:
                self._align_slots()
            return
        w, h = (DOT, DOT) if self.graphkit_form == "dot" else (self._width, self._height)
        for ports, x in ((self.inputs, 0.0), (self.outputs, w)):  # mid-side, unseen
            for port in ports:
                r = port.boundingRect()
                port.setPos(x - r.width() / 2, (h - r.height()) / 2)

    def set_proxy_mode(self, mode):
        changed = mode is not self._proxy_mode
        super().set_proxy_mode(mode)
        if changed and (self.graphkit_form == "dot" or self.drawn_own):
            self._show_parts()

    def paint(self, painter, option, widget):
        if self.graphkit_form == "dot":
            self._paint_dot(painter)
            return
        if self.drawn_own:
            self.auto_switch_mode()
            self._paint_own(painter)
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
