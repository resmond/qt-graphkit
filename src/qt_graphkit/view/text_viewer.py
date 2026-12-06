"""Read-only text viewers: a node of its own, joined to the node whose text it shows, or the
text drawn inside that node (``TextPanel``, used by both).

The text comes from graphkit-core (``node_text``) as Markdown; Qt renders it (``QTextDocument``),
drawn inside a NodeGraphQt node so the layout places it, the user can move it, and a connection
joins it to its owner. It grows with its text up to ``max_lines`` lines and then scrolls: the
mouse wheel over a viewer scrolls it (Ctrl + wheel still zooms the view). Nothing edits it.
"""

from __future__ import annotations

from qt_graphkit._qt import QtCore, QtGui
from qt_graphkit.view._engine import NodeGraphQt

IDENTIFIER = "qt_graphkit"
MAX_WIDTH = 720.0  # wider text wraps
PAD = 6.0
WHEEL_LINES = 3  # lines scrolled per wheel step
PANEL = (24, 26, 30, 255)  # behind the text
_NodeItem = NodeGraphQt.qgraphics.node_base.NodeItem


def _mono() -> QtGui.QFont:
    font = QtGui.QFontDatabase.systemFont(QtGui.QFontDatabase.SystemFont.FixedFont)
    font.setPointSizeF(9.0)
    return font


class TextPanel:
    """Markdown text in a scrolling panel, drawn by a node item: a viewer node's whole body,
    or the lower part of the node itself (text shown inside the node)."""

    def __init__(self, item) -> None:
        self.item = item  # repainted when the panel scrolls
        self.doc = QtGui.QTextDocument()
        self.doc.setDocumentMargin(PAD)
        self.doc.setDefaultFont(_mono())
        self.max_lines = 40
        self.scroll = 0.0

    def set_text(self, markdown: str, max_lines: int) -> None:
        self.max_lines = max(1, max_lines)
        self.doc.setMarkdown(markdown)
        self.doc.setTextWidth(-1)
        self.doc.setTextWidth(min(self.doc.idealWidth() + 1, MAX_WIDTH))
        self.scroll = 0.0

    def line_height(self) -> float:
        return QtGui.QFontMetricsF(self.doc.defaultFont()).lineSpacing()

    def size(self) -> tuple[float, float]:
        """The shown part of the text: all of it, or ``max_lines`` lines (plus the heading
        the core puts above source text) when it is longer."""
        if self.doc.isEmpty():
            return 0.0, 0.0
        size = self.doc.size()
        cap = (self.max_lines + 3) * self.line_height() + 2 * PAD
        return size.width(), min(size.height(), cap)

    @property
    def overflow(self) -> float:
        """How far the text reaches past the panel (0: it all fits)."""
        return max(0.0, self.doc.size().height() - self.size()[1])

    def scroll_by(self, lines: float) -> bool:
        """Scroll by ``lines`` (negative: up); False when already at that end."""
        new = min(max(self.scroll + lines * self.line_height(), 0.0), self.overflow)
        if abs(new - self.scroll) < 0.5:
            return False
        self.scroll = new
        self.item.update()
        return True

    def paint(self, painter, width: float, bottom: float, text_color) -> None:
        """Draw the panel ``width`` wide (the node's width) ending ``PAD`` above ``bottom``."""
        if self.doc.isEmpty():
            return
        pw, ph = self.size()
        x, y = PAD, bottom - ph - PAD
        painter.save()
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing, True)
        painter.setPen(QtCore.Qt.PenStyle.NoPen)
        painter.setBrush(QtGui.QColor(*PANEL))
        painter.drawRoundedRect(QtCore.QRectF(x, y, width - 2 * PAD, ph), 3, 3)
        painter.setClipRect(QtCore.QRectF(x, y, pw, ph))
        painter.translate(x, y - self.scroll)
        ctx = QtGui.QAbstractTextDocumentLayout.PaintContext()
        palette = ctx.palette
        palette.setColor(QtGui.QPalette.ColorRole.Text, QtGui.QColor(*text_color))
        ctx.palette = palette
        ctx.clip = QtCore.QRectF(0, self.scroll, pw, ph)
        self.doc.documentLayout().draw(painter, ctx)
        painter.restore()
        if self.overflow > 0:  # where in the text the panel is
            total = self.doc.size().height()
            bar_h = max(12.0, ph * ph / total)
            bar_y = y + (ph - bar_h) * (self.scroll / self.overflow)
            painter.save()
            painter.setPen(QtCore.Qt.PenStyle.NoPen)
            painter.setBrush(QtGui.QColor(160, 160, 160, 120))
            painter.drawRoundedRect(QtCore.QRectF(width - PAD - 4, bar_y, 3, bar_h), 1, 1)
            painter.restore()


class TextViewerItem(_NodeItem):
    """A node item with a scrolling Markdown panel below its title."""

    def __init__(self, name: str = "text", parent=None) -> None:
        self.text_panel = TextPanel(self)
        super().__init__(name, parent)

    # ---- text ----------------------------------------------------------------------------
    @property
    def doc(self) -> QtGui.QTextDocument:
        return self.text_panel.doc

    @property
    def scroll(self) -> float:
        return self.text_panel.scroll

    @property
    def overflow(self) -> float:
        return self.text_panel.overflow

    def set_text(self, markdown: str, max_lines: int) -> None:
        self.text_panel.set_text(markdown, max_lines)
        self.prepareGeometryChange()  # the scene's index must learn the new size
        self.draw_node()

    def _line_height(self) -> float:
        return self.text_panel.line_height()

    def panel_size(self) -> tuple[float, float]:
        return self.text_panel.size()

    def scroll_by(self, lines: float) -> bool:
        return self.text_panel.scroll_by(lines)

    # ---- NodeGraphQt hooks -----------------------------------------------------------------
    def calc_size(self, add_w=0.0, add_h=0.0):
        w, h = super().calc_size(add_w, add_h)
        pw, ph = self.text_panel.size()
        return max(w, pw + 2 * PAD), h + ph + PAD

    def paint(self, painter, option, widget):
        super().paint(painter, option, widget)
        if not self._proxy_mode:
            self.text_panel.paint(painter, self._width, self._height, self.text_color)


class TextViewerNode(NodeGraphQt.BaseNode):
    """A text viewer in the scene: one input, from the node whose text it shows."""

    __identifier__ = IDENTIFIER
    NODE_NAME = "text"

    def __init__(self, qgraphics_item=None):
        super().__init__(qgraphics_item or TextViewerItem)
        self.add_input("of", multi_input=False, display_name=False)


VIEWER_TYPE = f"{IDENTIFIER}.{TextViewerNode.__name__}"


def panel_at(view, pos: QtCore.QPoint) -> TextPanel | None:
    """The text panel under a point: a viewer's, or one drawn inside a node."""
    for item in view.items(pos):
        panel = getattr(item.topLevelItem(), "text_panel", None)
        if panel is not None:
            return panel
    return None


class WheelScroll(QtCore.QObject):
    """Event filter on the viewer's viewport: the wheel over a text viewer scrolls its text
    (while there is more that way); Ctrl + wheel, and the wheel elsewhere, zoom as before."""

    def __init__(self, view) -> None:
        super().__init__(view)
        self.view = view

    @classmethod
    def install(cls, view) -> WheelScroll:
        f = cls(view)
        view.viewport().installEventFilter(f)
        return f

    def eventFilter(self, obj, event) -> bool:  # noqa: N802 - Qt's name
        if event.type() != QtCore.QEvent.Type.Wheel:
            return False
        if event.modifiers() & QtCore.Qt.KeyboardModifier.ControlModifier:
            return False
        panel = panel_at(self.view, event.position().toPoint())
        if panel is None or panel.overflow <= 0:
            return False
        steps = event.angleDelta().y() / 120.0
        panel.scroll_by(-steps * WHEEL_LINES)
        return True  # over a scrolling viewer the wheel never zooms, even at an end
