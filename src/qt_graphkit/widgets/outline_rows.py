"""An outline's rows, painted from graphkit-core's frozen ``RowsState`` (``graphkit_core.outline``).
It decides nothing: which rows there are, what stands on each and where, what answers to a click and
which rows changed is the state's. This says how it is drawn, and tells which piece was clicked
(``pressed``).

- The pieces stand at their five places: the far left and the gutter in columns of their own, those
  before the label in a column for each role, so that the labels of a tier stand in line.
- A tier stands under the piece that the state names (the fold mark of the row above), or a fixed
  step further in where it names none.
- A definition shows its first line beside the label while the pointer is on the row (the peek),
  and stands under the label when the state says that it is open.
- The colours are design's roles: what was chosen or can be edited here is blue (the "@", a ticked
  box, the ground of the rows a clause takes); a row that changed is lit in amber: look here.
- The rows follow the size of the panel's text.
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from dataclasses import dataclass

from graphkit_core.cascade import rows as R
from graphkit_core.mwidget import design as D
from graphkit_core.outline.state import REACHED, TAKEN, WORDS, OutlineRow, RowsState

from qt_graphkit._qt import Qt, QtCore, QtGui, QtWidgets, Signal
from qt_graphkit.widgets import arranger
from qt_graphkit.widgets.gliding_rows import GlidingRows, RowItem
from qt_graphkit.widgets.look import follow

LIT = "lit"  # what the arranger runs for it
# a piece's colour, a role of design's: by what it is and how it stands, else by what it is
COLOURS = {
    (R.ID, ""): "text",
    (R.ANCHOR, ""): "accent-text",
    (R.BOX, "on"): "accent",
    (R.STANDING, "agreed"): "ok",
    (R.STANDING, "proposed"): "mark",
    (R.STANDING, "yours"): "info",
}
QUIET = "text-dim"
# the ground of a row: a role of design's, and how much of it
GROUNDS = {TAKEN: ("accent-soft", 255), REACHED: ("accent-soft", 110)}
LIT_MOST, HOVERED = 90, 130  # of 255: a row that changed; the row under the pointer
STEADY_SHARE = 0.45  # a row that changed stays fully lit for this much of its time, then fades
MID = Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft


class Measures:
    """What is measured from the text's size."""

    def __init__(self, font: QtGui.QFont, px: int) -> None:
        self.px = px
        self.font, self.bold, self.small = (QtGui.QFont(font) for _ in range(3))
        self.font.setPixelSize(px)
        self.bold.setPixelSize(px)
        self.bold.setBold(True)
        self.small.setPixelSize(round(px * 0.93))
        self.fm = QtGui.QFontMetricsF(self.font)
        self.fm_bold = QtGui.QFontMetricsF(self.bold)
        self.fm_small = QtGui.QFontMetricsF(self.small)
        self.row = round(self.fm.height() * 1.55)
        self.step = round(self.fm.height() * 1.25)  # of a tier, where the state names no piece
        self.line = self.fm_small.height() * 1.25  # of a definition
        self.gap = round(px * 0.45)  # between two pieces
        self.edge = D.space(1)

    def wide(self, piece: R.Piece) -> float:
        return self.fm.horizontalAdvance(piece.text) + self.gap

    def run(self, pieces: Sequence[R.Piece]) -> float:
        return sum(map(self.wide, pieces))


@dataclass(frozen=True)
class Columns:
    """Where things stand, the same for all rows of a state."""

    gutter: float  # its right edge
    before: dict[str, tuple[float, float]]  # by role: where its column begins, and its width
    label: float  # from where a tier begins
    step: float  # from one tier to the next


@dataclass(frozen=True)
class Spot:
    """A piece where it stands in its row."""

    piece: R.Piece
    x: float
    width: float


def columns(state: RowsState, m: Measures) -> Columns:
    def widest(place: str) -> float:
        return max((m.run(r.pieces[place]) for r in state.rows if place in r.pieces), default=0.0)

    gutter = widest(R.LEFT) + widest(R.GUTTER)
    wide: dict[str, float] = {}
    for r in state.rows:
        for p in r.pieces.get(R.BEFORE, ()):
            wide[p.role] = max(wide.get(p.role, 0.0), m.wide(p))
    at, before = 0.0, {}
    for role in sorted(wide, key=R.ROLES.index):  # the mini-id, the fold mark, the anchor
        before[role] = (at, wide[role])
        at += wide[role]
    step = before[state.under][0] if state.under in before else m.step
    return Columns(m.edge + gutter + (m.gap if gutter else 0), before, at, step)


def wrapped(text: str, fm: QtGui.QFontMetricsF, room: float) -> list[str]:
    out, line = [], ""
    for word in text.split():
        longer = f"{line} {word}".strip()
        if line and fm.horizontalAdvance(longer) > room:
            out.append(line)
            line = word
        else:
            line = longer
    return [*out, line] if line else out


class OutlineRowItem(RowItem):
    view: OutlineRows

    def __init__(self, view: OutlineRows, key: str) -> None:
        super().__init__(view, key)
        self.row = OutlineRow(key, 0, "", "", "")
        self.spots: list[Spot] = []
        self.label_x = self.after_x = self.end_x = 0.0
        self.lines: list[str] = []
        self.lit, self.hovered = 0.0, False
        self.setAcceptHoverEvents(True)

    def lay_out(self, row: OutlineRow) -> None:
        """Where each piece of the row stands, and how high it is."""
        m, c, width = self.view.measures, self.view.columns, self.view.row_width
        self.row, self.spots = row, []
        get = row.pieces.get
        begins = c.gutter + row.depth * c.step

        def put(pieces: Sequence[R.Piece], x: float) -> float:
            for p in pieces:
                self.spots.append(Spot(p, x, m.wide(p)))
                x += m.wide(p)
            return x

        put(get(R.LEFT, ()), m.edge)
        put(get(R.GUTTER, ()), c.gutter - m.gap - m.run(get(R.GUTTER, ())))
        for p in get(R.BEFORE, ()):
            put((p,), begins + c.before[p.role][0])
        self.label_x = begins + c.label
        end = m.run(get(R.END, ()))
        self.end_x = width - end - (m.edge if end else 0)
        put(get(R.END, ()), self.end_x)
        room = self.end_x - self.label_x - m.edge - m.run(get(R.AFTER, ()))
        said = min(self.metrics.horizontalAdvance(row.label), max(room, 0.0))
        self.after_x = put(get(R.AFTER, ()), self.label_x + said + m.gap)
        self.lines = []
        if row.opened:
            least = m.px * 6
            room = max(width - self.label_x - m.edge, least)
            self.lines = wrapped(row.definition, m.fm_small, room)
        self.set_height(m.row + len(self.lines) * m.line + (m.gap if self.lines else 0))
        self.update()

    @property
    def metrics(self) -> QtGui.QFontMetricsF:
        return self.view.measures.fm_bold if self.row.strong else self.view.measures.fm

    def spots_of(self, role: str) -> Iterator[QtCore.QRectF]:
        for s in self.spots:
            if s.piece.role == role and s.piece.drawn:
                yield QtCore.QRectF(s.x, 0, s.width, self.view.measures.row)

    def role_at(self, at: QtCore.QPointF) -> str:
        """What is at a point: a piece's role, the open definition, or the row itself."""
        m = self.view.measures
        if at.y() > m.row:
            return WORDS
        half = m.gap / 2  # the room between two pieces is shared
        for s in self.spots:
            if s.piece.drawn and s.x - half <= at.x() < s.x + s.width - half:
                return s.piece.role
        return R.ROW

    # ---- drawing
    def paint(self, painter: QtGui.QPainter, _option, _widget=None) -> None:
        m, view, row = self.view.measures, self.view, self.row
        painter.setRenderHint(QtGui.QPainter.RenderHint.TextAntialiasing)
        whole = self.boundingRect()
        if self.hovered:
            painter.fillRect(whole, view.ink("hover", HOVERED))
        if row.wash:
            painter.fillRect(whole, view.ink(*GROUNDS[row.wash]))
        if self.lit:
            share = min(1.0, self.lit / (1.0 - STEADY_SHARE))
            painter.fillRect(whole, view.ink("mark", round(LIT_MOST * share)))
        peeks = self.hovered and bool(row.definition) and not row.opened
        for s in self.spots:
            if not s.piece.drawn or (peeks and s.piece.role == R.HINT):
                continue
            known = COLOURS.get((s.piece.role, s.piece.state), QUIET)
            painter.setPen(view.ink(known))
            painter.setFont(m.bold if s.piece.role == R.ANCHOR else m.font)
            painter.drawText(QtCore.QRectF(s.x, 0, s.width + m.gap, m.row), MID, s.piece.text)
        painter.setPen(view.ink("title" if row.strong else "text"))
        painter.setFont(m.bold if row.strong else m.font)
        room = self.after_x - self.label_x - m.run(row.pieces.get(R.AFTER, ()))
        self._say(painter, self.metrics, row.label, self.label_x, room, 0, m.row)
        painter.setFont(m.small)
        painter.setPen(view.ink(QUIET))
        if peeks:
            hints = [s.x for s in self.spots if s.piece.role == R.HINT and s.x < self.end_x]
            x = min(hints, default=self.after_x)
            self._say(painter, m.fm_small, row.definition, x, self.end_x - x - m.edge, 0, m.row)
        for n, line in enumerate(self.lines):
            at = QtCore.QRectF(self.label_x, m.row + n * m.line, whole.width(), m.line)
            painter.drawText(at, MID, line)

    @staticmethod
    def _say(painter, fm, text: str, x: float, room: float, y: float, height: float) -> None:
        said = fm.elidedText(text, Qt.TextElideMode.ElideRight, room + 1)
        painter.drawText(QtCore.QRectF(x, y, room + 1, height), MID, said)

    # ---- the mouse
    def hoverEnterEvent(self, _e) -> None:  # noqa: N802 - Qt's name
        self.hovered = True
        self.update()

    def hoverLeaveEvent(self, _e) -> None:  # noqa: N802 - Qt's name
        self.hovered = False
        self.update()

    def hoverMoveEvent(self, e) -> None:  # noqa: N802 - Qt's name
        role = self.role_at(e.pos())
        self.setToolTip(self.row.tips.get(role, ""))
        shapes = Qt.CursorShape
        answers = role in self.row.answers
        self.setCursor(shapes.PointingHandCursor if answers else shapes.ArrowCursor)

    def mousePressEvent(self, e) -> None:  # noqa: N802 - Qt's name
        if e.button() != Qt.MouseButton.LeftButton:
            e.ignore()
            return
        e.accept()
        held, keys = e.modifiers(), Qt.KeyboardModifier
        shift, ctrl = bool(held & keys.ShiftModifier), bool(held & keys.ControlModifier)
        self.view.pressed.emit(self.key, self.role_at(e.pos()), shift, ctrl)


class OutlineRows(GlidingRows[str]):
    """``set_state`` shows another state, and glides to it."""

    pressed = Signal(str, str, bool, bool)  # the row, the piece's role, and Shift and Ctrl

    def __init__(self, parent: QtWidgets.QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("outline-rows")
        self.state = RowsState()
        self.scheme = "dark"
        self._lit: frozenset[str] = frozenset()
        self.measures = Measures(self.font(), self._px())
        self.columns = columns(self.state, self.measures)
        follow(self, self._wear)

    def _wear(self, scheme: str) -> None:
        self.scheme = scheme
        self.setBackgroundBrush(self.ink("surface"))
        self.viewport().update()

    def ink(self, role: str, alpha: int = 255) -> QtGui.QColor:
        return QtGui.QColor(*D.rgba_of(D.colour(self.scheme, role), alpha))

    def _px(self) -> int:
        """The rows' text: a step larger than the panel's."""
        return D.px(self.fontInfo().pixelSize(), "title")

    def make(self, key: str) -> OutlineRowItem:
        return OutlineRowItem(self, key)

    # ---- the state
    def set_state(self, state: RowsState, seen: bool = True) -> None:
        self.state = state
        self.columns = columns(state, self.measures)
        for row in state.rows:
            self.item(row.key).lay_out(row)
        self.arrange_to([r.key for r in state.rows], D.space(0), seen)
        if state.lit and seen:
            self._light(state.lit)

    def _light(self, keys: frozenset[str]) -> None:
        self._dim(0.0)
        self._lit, ms = keys, D.LENGTHS_MS["changed row is lit"]
        if arranger.motion_ms(self):
            arranger.run(self, LIT, ms, lambda share: self._dim(1.0 - share))
        else:  # nothing fades: it is lit for as long, and then not
            self._dim(1.0)
            arranger.later(self, LIT, ms, lambda: self._dim(0.0))

    def _dim(self, share: float) -> None:
        for key in self._lit & self.items.keys():
            self.items[key].lit = share
            self.items[key].update()

    def _again(self) -> None:
        self.set_state(self.state, seen=False)

    def press(self, key: str, role: str = R.ROW, shift: bool = False, ctrl: bool = False) -> None:
        """As a click on that piece."""
        self.pressed.emit(key, role, shift, ctrl)

    # ---- where things are
    def spot(self, key: str, role: str = R.ROW) -> QtCore.QRect:
        """A piece of a row in the viewport, where it is or glides to; ``ROW``: the whole row. An
        empty one: it is not there."""
        if key not in self.items:
            return QtCore.QRect()
        if role == R.ROW:
            return self.part_rect(key)
        found = next(self.items[key].spots_of(role), None)
        return self.part_rect(key, found) if found is not None else QtCore.QRect()

    def words(self) -> list[QtCore.QRect]:
        """Where there is something to read: each row that is in sight, in the viewport, from its
        first piece to the end of its words."""
        out, port = [], self.viewport().rect()
        for key in self.order:
            item = self.items[key]
            left = min((s.x for s in item.spots), default=item.label_x)
            part = QtCore.QRectF(left, 0, item.after_x - left, item.height)
            out.append(self.part_rect(key, part).intersected(port))
        return [r for r in out if not r.isEmpty()]

    def name_at(self, at: QtCore.QPoint) -> str:
        """The row at a point of the viewport, in words (its mini-id and its label; "": none)."""
        row = self.state.row(self.key_at(at) or "")
        return row.name if row is not None else ""

    # ---- Qt's
    def changeEvent(self, e) -> None:  # noqa: N802 - Qt's name
        """The panel's text was made larger or smaller: the rows follow."""
        super().changeEvent(e)
        if e.type() == QtCore.QEvent.Type.FontChange and "measures" in vars(self):
            if self._px() != self.measures.px:
                self.measures = Measures(self.font(), self._px())
                self._again()

    def resizeEvent(self, e) -> None:  # noqa: N802 - Qt's name
        super().resizeEvent(e)
        self._again()


__all__ = ["OutlineRowItem", "OutlineRows"]
