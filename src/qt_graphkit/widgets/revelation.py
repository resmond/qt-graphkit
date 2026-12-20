"""The Revelation-renderer's view (D66): code as lines in a light scene, painted from the core's
``Reveal`` state (graphkit-core ``revelation``), deciding nothing itself.

One item per line, in a monospace font, with a gutter of line numbers; the token colours, the
emphasis (a band behind the line, or behind and bold over the characters named) and the
visibility (a hidden line fades out, in its place) are the state's. The **trail** of a move is
drawn in the left margin: a vertical line with a corner at each end, a dot at the origin and an
arrowhead at the destination. A new state glides there: lines that move slide to their new rows,
the lines between shift, faded lines fade, and the trail's ends follow their lines (about
600 ms). NodeGraphQt's node items are not used: they are far too heavy for lines of code.
"""

from __future__ import annotations

from collections.abc import Mapping

from graphkit_core.mwidget import design as D
from graphkit_core.revelation import Reveal, Trail, background, text_colour

from qt_graphkit._qt import QtCore, QtGui, QtWidgets

GLIDE_MS = 600
SCHEME = "dark"  # the marks over the code: design's roles (D69) in this scheme
_YELLOW = D.colour(SCHEME, "selected")  # the highlighter: the selection's yellow
EMPHASIS = QtGui.QColor(*D.rgba_of(_YELLOW, 60))  # the band behind an emphasised line
EMPHASIS_EDGE = QtGui.QColor(*D.rgba_of(_YELLOW, 200))
TRAIL = QtGui.QColor(_YELLOW)
GUTTER_TEXT = QtGui.QColor(D.colour(SCHEME, "text-dim"))
PAD = 8.0  # around the code


class _Metrics:
    def __init__(self, font: QtGui.QFont, digits: int) -> None:
        fm = QtGui.QFontMetricsF(font)
        self.char = fm.horizontalAdvance("M")
        self.height = fm.height() + 2
        self.ascent = fm.ascent() + 1
        self.gutter = PAD + self.char * max(digits, 3) + PAD  # line numbers
        self.trail_x = self.gutter + 6  # the trail's vertical line
        self.code_x = self.gutter + 22  # where the code starts


class CodeLineItem(QtWidgets.QGraphicsItem):
    """One line of code: its number, its coloured runs, its emphasis."""

    def __init__(self, view: RevelationView, key: int) -> None:
        super().__init__()
        self.view, self.key = view, key
        self.setCacheMode(QtWidgets.QGraphicsItem.CacheMode.DeviceCoordinateCache)
        self.setAcceptedMouseButtons(QtCore.Qt.MouseButton.LeftButton)
        self.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)

    @property
    def line(self):
        return self.view.reveal.lines[self.key]

    def boundingRect(self) -> QtCore.QRectF:  # noqa: N802 - Qt's name
        m = self.view.metrics
        return QtCore.QRectF(0, 0, self.view.width_px, m.height)

    def paint(self, painter: QtGui.QPainter, _option, _widget=None) -> None:
        r, m = self.view.reveal, self.view.metrics
        line = self.line
        chars = r.emphasis.get(self.key, False)
        if chars is not False:  # a band: the whole line, or the characters named
            if chars is None:
                band = QtCore.QRectF(m.code_x - 4, 0, self.view.width_px - m.code_x, m.height)
            else:
                a, b = chars
                band = QtCore.QRectF(m.code_x + (a - 1) * m.char, 0, (b - a + 1) * m.char, m.height)
            painter.fillRect(band, EMPHASIS)
            painter.fillRect(QtCore.QRectF(band.left(), 0, 2, m.height), EMPHASIS_EDGE)
        painter.setFont(self.view.font_code)
        painter.setPen(GUTTER_TEXT)
        number = str(r.numbers.get(self.key, self.key))
        painter.drawText(
            QtCore.QRectF(0, 0, m.gutter - PAD, m.height),
            QtCore.Qt.AlignmentFlag.AlignRight | QtCore.Qt.AlignmentFlag.AlignVCenter,
            number,
        )
        plain = QtGui.QColor(text_colour())
        bold_font = QtGui.QFont(self.view.font_code)
        bold_font.setBold(True)
        runs = line.runs or ()
        at = 0
        pieces = []
        for run in runs:
            if run.start > at:
                pieces.append((at, run.start, None, False))
            pieces.append((run.start, run.end, run.colour, run.bold))
            at = run.end
        if at < len(line.text):
            pieces.append((at, len(line.text), None, False))
        for start, end, colour, bold in pieces:
            text = line.text[start:end]
            if not text.strip():
                continue
            strong = bold or (chars not in (False, None) and chars[0] - 1 <= start < chars[1])
            painter.setFont(bold_font if strong else self.view.font_code)
            painter.setPen(QtGui.QColor(colour) if colour else plain)
            painter.drawText(QtCore.QPointF(m.code_x + start * m.char, m.ascent), text)

    def mousePressEvent(self, event) -> None:  # noqa: N802 - Qt's name
        self.view.line_clicked.emit(self.key)
        event.accept()


class TrailItem(QtWidgets.QGraphicsItem):
    """A move's trail in the left margin: a bracket from a dot (origin) to an arrow."""

    def __init__(self, view: RevelationView) -> None:
        super().__init__()
        self.view = view
        self.ends: tuple[float, float] = (0.0, 0.0)  # the origin's y, the destination's y
        self.setZValue(2)

    def set_ends(self, origin: float, destination: float) -> None:
        if (origin, destination) != self.ends:
            self.prepareGeometryChange()
            self.ends = (origin, destination)

    def boundingRect(self) -> QtCore.QRectF:  # noqa: N802 - Qt's name
        m = self.view.metrics
        top, bottom = sorted(self.ends)
        return QtCore.QRectF(m.trail_x - 6, top - 6, m.code_x - m.trail_x + 12, bottom - top + 12)

    def paint(self, painter: QtGui.QPainter, _option, _widget=None) -> None:
        m = self.view.metrics
        y0, y1 = self.ends
        x, tip = m.trail_x, m.code_x - 5
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        pen = QtGui.QPen(TRAIL, 1.6)
        painter.setPen(pen)
        path = QtGui.QPainterPath(QtCore.QPointF(tip - 4, y0))
        path.lineTo(x, y0)  # the corner at the origin
        path.lineTo(x, y1)
        path.lineTo(tip - 4, y1)  # the corner at the destination
        painter.drawPath(path)
        painter.setBrush(TRAIL)
        painter.setPen(QtCore.Qt.PenStyle.NoPen)
        painter.drawEllipse(QtCore.QPointF(tip - 3, y0), 3.2, 3.2)  # the dot: where from
        arrow = QtGui.QPolygonF(
            [
                QtCore.QPointF(tip + 1, y1),
                QtCore.QPointF(tip - 6, y1 - 4),
                QtCore.QPointF(tip - 6, y1 + 4),
            ]
        )
        painter.drawPolygon(arrow)  # the arrow: where to


class RevelationView(QtWidgets.QGraphicsView):
    """Code painted from a ``Reveal``; ``set_reveal`` glides to a new state. ``line_clicked``
    gives a clicked line's key (its number in the code as it is)."""

    line_clicked = QtCore.Signal(int)

    def __init__(self, parent: QtWidgets.QWidget | None = None) -> None:
        super().__init__(parent)
        self.setScene(QtWidgets.QGraphicsScene(self))
        self.setBackgroundBrush(QtGui.QColor(background()))
        self.setAlignment(QtCore.Qt.AlignmentFlag.AlignLeft | QtCore.Qt.AlignmentFlag.AlignTop)
        self.setRenderHint(QtGui.QPainter.RenderHint.TextAntialiasing)
        self.font_code = QtGui.QFontDatabase.systemFont(QtGui.QFontDatabase.SystemFont.FixedFont)
        self.reveal: Reveal | None = None
        self.metrics = _Metrics(self.font_code, 3)
        self.width_px = 600.0
        self.items: dict[int, CodeLineItem] = {}
        self.trail = TrailItem(self)
        self.scene().addItem(self.trail)
        self.trail.hide()
        self._glide = QtCore.QVariantAnimation(self)
        self._glide.setDuration(GLIDE_MS)
        self._glide.setEasingCurve(QtCore.QEasingCurve.Type.InOutCubic)
        self._glide.valueChanged.connect(lambda t: self._step(float(t)))
        self._from: Mapping[int, tuple[float, float]] = {}  # key -> (y, opacity) at the start
        self._to: Mapping[int, tuple[float, float]] = {}

    # ---- the state -------------------------------------------------------------------------
    def set_reveal(self, reveal: Reveal, animate: bool = True) -> None:
        """Show ``reveal``: lines glide to their rows and fade as it says (``animate`` False,
        or the first state: at once)."""
        first = self.reveal is None or set(reveal.lines) != set(self.reveal.lines)
        self.reveal = reveal
        digits = len(str(max(reveal.numbers.values(), default=1)))
        self.metrics = m = _Metrics(self.font_code, digits)
        longest = max((len(c.text) for c in reveal.lines.values()), default=0)
        self.width_px = m.code_x + longest * m.char + PAD
        if first:
            for item in self.items.values():
                self.scene().removeItem(item)
            self.items = {k: CodeLineItem(self, k) for k in reveal.lines}
            for item in self.items.values():
                self.scene().addItem(item)
        self._glide.stop()
        self._from = {k: (it.y(), it.opacity()) for k, it in self.items.items()}
        self._to = {
            k: (PAD + reveal.row(k) * m.height, 0.0 if k in reveal.hidden else 1.0)
            for k in self.items
        }
        for item in self.items.values():
            item.prepareGeometryChange()
            item.update()
        height = PAD * 2 + len(reveal.order) * m.height
        self.scene().setSceneRect(0, 0, self.width_px, height)
        if first or not animate:
            self._step(1.0)
        else:
            self._glide.setStartValue(0.0)
            self._glide.setEndValue(1.0)
            self._glide.start()

    def settle(self) -> None:
        """Finish a glide at once (tests, pictures)."""
        if self._glide.state() == QtCore.QAbstractAnimation.State.Running:
            self._glide.stop()
            self._step(1.0)

    @property
    def gliding(self) -> bool:
        return self._glide.state() == QtCore.QAbstractAnimation.State.Running

    def _step(self, t: float) -> None:
        for k, item in self.items.items():
            (y0, o0), (y1, o1) = self._from.get(k, self._to[k]), self._to[k]
            item.setPos(0, y0 + (y1 - y0) * t)
            item.setOpacity(o0 + (o1 - o0) * t)
        self._place_trail(self.reveal.trail if self.reveal is not None else None)

    def _place_trail(self, trail: Trail | None) -> None:
        if trail is None or trail.origin.key not in self.items:
            self.trail.hide()
            return
        h = self.metrics.height

        def y(end) -> float:
            item = self.items.get(end.key)
            top = item.y() if item is not None else PAD
            return top + (h / 2 if end.at == "line" else 0.0)

        self.trail.set_ends(y(trail.origin), y(trail.destination))
        self.trail.show()
        self.trail.update()

    # ---- reading it back (tests, a host) ----------------------------------------------------
    def rows(self) -> list[int]:
        """The keys top to bottom, as drawn now."""
        return sorted(self.items, key=lambda k: self.items[k].y())

    def show_line(self, key: int) -> None:
        """Scroll so that a line is in view."""
        item = self.items.get(key)
        if item is not None:
            self.ensureVisible(item, 0, 40)
