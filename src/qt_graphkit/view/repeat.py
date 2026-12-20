"""The repeat form (D65): one box for the alike nodes a composite rule gathered.

The box has a label and a count, then a row per member (its text and its mark). A row moved
up from where the graph has it is marked with an amber ↑. A click on a row opens what was folded
into its mark (a raise) in place, under the row; a click again closes it. Which rows are open is
the view's state, never the facts.
"""

from __future__ import annotations

from collections.abc import Collection, Sequence
from dataclasses import dataclass

from graphkit_core.mwidget import design as D
from graphkit_core.perspective import Row

from qt_graphkit._qt import QtCore, QtGui
from qt_graphkit.view.shapes import LEFT, P, R, text_size

PAD = 12.0  # inside the box, at its sides
WIDE = 260.0  # a row's text wraps here
SCHEME = "dark"  # the scene's colours: design's roles (D69) in this scheme
MARKS = {"raise": D.colour(SCHEME, "danger")}  # a mark's colour
FOLD_FILL = {"raise": D.mix(D.colour(SCHEME, "surface"), MARKS["raise"], 0.45)}  # an open fold's
MOVED = D.colour(SCHEME, "mark")  # amber: a row shown earlier than the graph has it
SELECTED = D.rgba_of(D.colour(SCHEME, "selected"), 255)[:3]
NO_MARK, NO_FILL = D.colour(SCHEME, "text-dim"), D.colour(SCHEME, "border")
FOLD_TEXT = D.colour(SCHEME, "title")


@dataclass(frozen=True)
class Band:
    row: Row
    y: float
    height: float
    fold: str | None  # the folded text, when the row is open
    fold_height: float

    @property
    def bottom(self) -> float:
        return self.y + self.height + (self.fold_height + 6 if self.fold else 0)


class RepeatForm:
    """The repeat form's measures for one label, its rows and which of them are open."""

    def __init__(
        self, label: str, rows: Sequence[Row], open_rows: Collection[int], font: QtGui.QFont
    ) -> None:
        self.label, self.rows = label, tuple(rows)
        self.head_font = QtGui.QFont(font)
        self.head_font.setBold(True)
        self.row_font = QtGui.QFont(font)
        self.row_font.setPointSizeF(max(6.0, font.pointSizeF() - 0.5))
        self.fold_font = QtGui.QFont(font)
        self.fold_font.setPointSizeF(max(6.0, font.pointSizeF() - 1.5))
        hw, self.head = text_size(f"{label}  · {len(self.rows)}", self.head_font, 400)
        w, y = hw, self.head + 17
        bands = []
        for i, r in enumerate(self.rows):
            tw, th = text_size(r.text, self.row_font, WIDE)
            rh = max(th, 16.0)
            fold = "\n".join(r.folds) if i in open_rows and r.folds else None
            fh = text_size(fold, self.fold_font, WIDE)[1] + 10 if fold else 0.0
            bands.append(Band(r, y, rh, fold, fh))
            w = max(w, tw + 36 + (14 if r.moved else 0), (WIDE + 22) if fold else 0)
            y += rh + 8 + (fh + 6 if fold else 0)
        self.bands = tuple(bands)
        self.width, self.height = w + 2 * PAD, y + 6

    def row_at(self, y: float) -> int | None:
        """The row under ``y`` (in the box's own coordinates), its open fold included."""
        for i, b in enumerate(self.bands):
            if b.y - 4 <= y <= b.bottom + 4:
                return i
        return None

    def paint(
        self,
        painter: QtGui.QPainter,
        fill: QtGui.QColor,
        edge: QtGui.QColor,
        text: QtGui.QColor,
        selected: bool,
        words: bool = True,
    ) -> None:
        """Draw the box; ``words``: its texts too (not when it is too small on screen)."""
        w, h = self.width, self.height
        painter.save()
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing, True)
        pen = QtGui.QPen(QtGui.QColor(*SELECTED), 2.6) if selected else QtGui.QPen(edge, 2.2)
        painter.setPen(pen)
        painter.setBrush(fill)
        painter.drawRoundedRect(R(0, 0, w, h), D.radius("medium"), D.radius("medium"))
        if not words:
            painter.restore()
            return
        painter.setPen(text)
        painter.setFont(self.head_font)
        painter.drawText(R(PAD, 6, w - 2 * PAD, self.head), LEFT, self.label)
        soft = QtGui.QColor(text)
        soft.setAlpha(190)
        painter.setPen(soft)
        painter.drawText(
            R(PAD, 6, w - 2 * PAD, self.head),
            QtCore.Qt.AlignmentFlag.AlignRight,
            f"· {len(self.rows)}",
        )
        rule = QtGui.QColor(text)
        rule.setAlpha(80)
        painter.setPen(QtGui.QPen(rule, 1))
        painter.drawLine(P(6, self.head + 11), P(w - 6, self.head + 11))
        middle = LEFT | QtCore.Qt.AlignmentFlag.AlignVCenter
        for b in self.bands:
            r = b.row
            if r.mark in MARKS:
                painter.setPen(QtCore.Qt.PenStyle.NoPen)
                painter.setBrush(QtGui.QColor(MARKS[r.mark]))
                painter.drawEllipse(P(PAD + 5, b.y + b.height / 2 + 1), 4.5, 4.5)
            x0 = PAD + 18
            if r.moved == "up":  # earlier than the graph has it: the code would change
                painter.setPen(QtGui.QColor(MOVED))
                bold = QtGui.QFont(self.row_font)
                bold.setBold(True)
                painter.setFont(bold)
                painter.drawText(R(x0, b.y, 14, b.height + 2), middle, "↑")
                x0 += 14
            painter.setPen(QtGui.QColor(MOVED) if r.moved else text)
            painter.setFont(self.row_font)
            painter.drawText(R(x0, b.y, WIDE + 2, b.height + 2), middle, r.text)
            if r.folds:  # a small turn sign: open or closed
                painter.setPen(soft)
                painter.drawText(
                    R(w - PAD - 12, b.y, 14, b.height + 2),
                    QtCore.Qt.AlignmentFlag.AlignCenter,
                    "▾" if b.fold else "▸",
                )
            if b.fold:
                box = R(PAD + 14, b.y + b.height + 4, w - PAD * 2 - 14, b.fold_height)
                painter.setPen(QtGui.QPen(QtGui.QColor(MARKS.get(r.mark or "", NO_MARK)), 1))
                painter.setBrush(QtGui.QColor(FOLD_FILL.get(r.mark or "", NO_FILL)))
                painter.drawRoundedRect(box, D.radius("small"), D.radius("small"))
                painter.setPen(QtGui.QColor(FOLD_TEXT))
                painter.setFont(self.fold_font)
                painter.drawText(box.adjusted(7, 5, -7, -5), LEFT, b.fold)
        painter.restore()
