"""The sequence strip (unit 1 of the live reviews; D49): a line with a start, steps and an end, the
present step on it, and the four moves below, together in the middle: [Start] (Previous) (Next)
[End]. What a step is, and what a move does, is the sequence's: ``graphkit_core.sequence``
(``Track``). A click on a step goes there, and so do the keys (Left, Right, Page Up and Page Down,
which is what a presenter's remote sends, Home, End).

``StripLine`` is the line alone. A step's sign says its state, not only its colour: a number for
what is ahead, a tick for what is done, a filled disc for where one is. A test's failed step is a
square with a cross and its word. Red and green are not used: in a review they mean removed and
added.

A host may draw the moves larger than the line (``larger``, D96). Where the window is too narrow
for that they are as large as fits, and they do not move about as the words between them change.

**In a card** (``in_card``, D97; ``scriptpath.ScriptpathControl``) the steps' names have a
band of their own between two rules, the moves have a box, and there may be colour: each lane its
own, and what is done (``look``, D99). With ``one_path`` the steps stand on one line whoever acts,
and one that the person does in the main window has a small pointer at its disc.
"""

from __future__ import annotations

from collections.abc import Callable

from graphkit_core.mwidget import design as D
from graphkit_core.sequence import DONE, FAILED, NOW, ORDER, PASSED, Strip, Track, positions
from graphkit_core.sequence.model import CLOCK, lanes_of

from qt_graphkit._qt import Qt, QtCore, QtGui, QtWidgets, Signal
from qt_graphkit.widgets.look import scheme_at

TICK, CROSS, DASH = "✓", "✗", "–"
SIGNS = {PASSED: TICK, FAILED: CROSS}
NEXTS = ("Next", "Finish", "Begin", "Go on")  # what the button may say: room for each
NAMES = 4 / 3  # in a card, the steps' names against the text of the path (D100)
TIGHT = 4.5  # em between two steps: with less, only the present step has its label
AXES = {
    ORDER: "In order. The distances say nothing about time.",
    CLOCK: "Distance is time.",
}


def blend(a: QtGui.QColor, b: QtGui.QColor, share: float) -> QtGui.QColor:
    """``a`` with ``share`` of ``b`` in it."""
    parts = zip(a.getRgbF()[:3], b.getRgbF()[:3], strict=True)
    return QtGui.QColor.fromRgbF(*(x * (1 - share) + y * share for x, y in parts))


def ink_on(ground: QtGui.QColor) -> str:
    """White on a full colour, black on a light one."""
    parts = (x / 12.92 if x <= 0.04 else ((x + 0.055) / 1.055) ** 2.4 for x in ground.getRgbF()[:3])
    light = sum(x * share for x, share in zip(parts, (0.2126, 0.7152, 0.0722), strict=True))
    return "white" if 1.05 / (light + 0.05) >= 3.5 else "black"


class StripLine(QtWidgets.QWidget):
    chosen = Signal(str)  # a step was clicked
    moved = Signal(str)  # a key: "start", "previous", "next" or "end"
    KEYS = {
        Qt.Key.Key_Left: "previous",
        Qt.Key.Key_PageUp: "previous",
        Qt.Key.Key_Right: "next",
        Qt.Key.Key_PageDown: "next",
        Qt.Key.Key_Home: "start",
        Qt.Key.Key_End: "end",
    }

    def __init__(self, parent: QtWidgets.QWidget | None = None, in_card: bool = False) -> None:
        super().__init__(parent)
        self.in_card, self.one_path = in_card, False
        self.look = D.PATH_LOOKS["plain"]
        self.setObjectName("sequence-line")
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMouseTracking(True)
        self.setSizePolicy(
            QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Fixed
        )
        self.strip: Strip | None = None
        self.spots: dict[str, QtCore.QRect] = {}  # what a click on each step reaches

    def show_strip(self, strip: Strip | None) -> None:
        self.strip = strip
        self.setAccessibleName(f"{strip.title}. {strip.says}" if strip else "")
        self.updateGeometry()
        self._place()
        self.update()

    # ---- where things are -----------------------------------------------------------------------
    def _em(self) -> int:
        return self.fontMetrics().height()

    def _names(self, bold: bool = False) -> QtGui.QFont:
        """The font of the steps' names."""
        font = QtGui.QFont(self.font())
        if self.in_card and font.pointSizeF() > 0:
            font.setPointSizeF(font.pointSizeF() * NAMES)
        font.setBold(bold)
        return font

    def _name_em(self) -> int:
        return QtGui.QFontMetrics(self._names()).height()

    def _lanes(self):
        return lanes_of(self.strip) if self.strip and not self.one_path else ()

    def _rows(self) -> int:
        return max(len(self._lanes()), 1)

    def _row(self) -> float:
        """How high a row of steps is; in a card with some air."""
        air = self.in_card and not self._lanes()
        return (2.8 if air else 2.2) * self._em()

    def _aside(self) -> int:
        """How far the lanes' names stand from the edge."""
        return D.SPACE[2] if self.in_card else 0

    def _own(self, what: str) -> QtGui.QColor | None:
        """The colour of a lane or of what is done, when there are colours."""
        if not self.look.line or what not in D.PATH_SWATCH:
            return None
        return QtGui.QColor(D.path_colour(what, scheme_at()))

    def _accent(self) -> QtGui.QColor:
        """Where one is: with colours around it the full blue, so that it still leads."""
        if self.look.line:
            return QtGui.QColor(D.colour(scheme_at(), "accent"))
        return self.palette().highlight().color()

    def _band(self) -> int:
        """How high the room of the steps' names is, and of the results under them."""
        em, own = self._em(), self._name_em()
        air = 0.6 if self.in_card else 0.2
        return round(1.4 * own + air * em) + (em if self._results() else 0)

    def _names_at(self) -> int:
        """Where the names begin, from the top."""
        return round(self._row() * self._rows() + (0.3 * self._em() if self.in_card else 0))

    def _results(self) -> bool:
        return self.strip is not None and any(m.result for m in self.strip.marks)

    def sizeHint(self) -> QtCore.QSize:  # noqa: N802 - Qt override
        return QtCore.QSize(36 * self._em(), round(self._row() * self._rows()) + self._band())

    def minimumSizeHint(self) -> QtCore.QSize:  # noqa: N802 - Qt override
        return QtCore.QSize(16 * self._em(), self.sizeHint().height())

    def _place(self) -> None:
        """The ends, each step's middle and its label's room, for the width there is."""
        self.spots, self._at = {}, {}
        s, em, fm = self.strip, self._em(), self.fontMetrics()
        if s is None:
            return
        lanes = self._lanes()
        names = max((fm.horizontalAdvance(name) for _, name in lanes), default=0)
        bold, own = QtGui.QFontMetrics(self._names(bold=True)), self._name_em()
        half = [min(bold.horizontalAdvance(t), 9 * own) // 2 for t in (s.start, s.end)]
        side = em if self.in_card else em // 2
        self._left = (self._aside() + names + em if names else 0) + half[0] + side
        self._right = max(self.width() - half[1] - side, self._left + em)
        self._half = half
        rows = {lane: n for n, (lane, _) in enumerate(lanes)}
        wide = (self._right - self._left) / (len(s.marks) + 1)
        for mark, share in zip(s.marks, positions(s), strict=True):
            x = round(self._left + share * (self._right - self._left))
            y = self._row_y(rows.get(mark.lane, 0))
            self._at[mark.key] = QtCore.QPoint(x, y)
            self._tight = wide < TIGHT * own
            self.spots[mark.key] = QtCore.QRect(
                round(x - wide / 2) + 3, 0, max(round(wide) - 6, em), self.height()
            )

    def _row_y(self, row: int) -> int:
        return round(self._row() * (row + 0.5))

    def _bold(self) -> QtGui.QFont:
        font = QtGui.QFont(self.font())
        font.setBold(True)
        return font

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt override
        super().resizeEvent(event)
        self._place()

    def changeEvent(self, event) -> None:  # noqa: N802 - Qt override
        super().changeEvent(event)
        if event.type() == QtCore.QEvent.Type.FontChange and hasattr(self, "strip"):
            self.updateGeometry()
            self._place()

    # ---- drawing --------------------------------------------------------------------------------
    def paintEvent(self, _event) -> None:  # noqa: N802 - Qt override
        s = self.strip
        if s is None:
            return
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        em, pal = self._em(), self.palette()
        text, back = pal.windowText().color(), pal.window().color()
        accent = self._accent()
        quiet, faint = blend(text, back, 0.4), blend(text, back, 0.78)
        lanes = self._lanes()
        if self.in_card:  # the names between two rules, from edge to edge
            p.setPen(QtGui.QPen(QtGui.QColor(D.colour(scheme_at(), "border-strong")), 1))
            for y in (round(self._row() * self._rows()), self.height() - 1):
                p.drawLine(0, y, self.width(), y)
        for n, (lane, name) in enumerate(lanes):
            y = self._row_y(n)
            own = self._own(lane)
            if own is not None and self.look.lane:
                high = round(self._row())
                band = QtCore.QRect(0, round(n * self._row()), self.width(), high)
                p.fillRect(band, blend(back, own, self.look.lane))
            p.setPen(quiet if own is None else blend(quiet, own, self.look.line))
            p.drawText(
                QtCore.QRect(self._aside(), y - em, self._left, 2 * em),
                Qt.AlignmentFlag.AlignVCenter,
                name,
            )
            line = faint if own is None else blend(faint, own, self.look.line / 2)
            p.setPen(QtGui.QPen(line, 1, Qt.PenStyle.DotLine))
            p.drawLine(self._left, y, self._right, y)
        # the way through the steps, and how far one is on it
        first = QtCore.QPoint(self._left, self._row_y(0))
        points = [first, *self._at.values()]
        last = QtCore.QPoint(self._right, points[-1].y())
        points.append(last)
        here = len(points) - 1 if s.ended else s.number
        p.setPen(QtGui.QPen(faint, max(em // 7, 2)))
        p.drawPolyline(points)
        if here:
            p.setPen(QtGui.QPen(blend(accent, back, 0.35), max(em // 5, 3)))
            p.drawPolyline(points[: here + 1])
        base = self._names_at()
        self._end(p, first, s.start, self._half[0], base, not s.at and not s.ended, accent)
        self._end(p, last, s.end, self._half[1], base, bool(s.ended or s.reached), accent)
        for number, mark in enumerate(s.marks, 1):
            self._step(p, number, mark, base, (text, back, accent, quiet))
        if self.hasFocus() and s.number:
            now = next(m for m in s.marks if m.key == s.at)
            box = self._label_room(now, base)
            p.setPen(QtGui.QPen(quiet, 1, Qt.PenStyle.DotLine))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(box.adjusted(0, 0, -1, -2), 4, 4)

    def _end(self, p, at, words, half, base, here, accent) -> None:
        """A bar for where it starts or ends."""
        em, pal = self._em(), self.palette()
        text, back = pal.windowText().color(), pal.window().color()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(accent if here else blend(text, back, 0.4))
        thick, high = max(em // 3, 5), round(1.1 * em)
        p.drawRoundedRect(at.x() - thick // 2, at.y() - high // 2, thick, high, 2, 2)
        p.setFont(self._names(bold=here))
        p.setPen(text if here else blend(text, back, 0.4))
        room = QtCore.QRect(at.x() - half - 2, base, 2 * half + 4, round(1.4 * self._name_em()))
        words = p.fontMetrics().elidedText(words, Qt.TextElideMode.ElideRight, room.width())
        p.drawText(room, Qt.AlignmentFlag.AlignCenter, words)

    def _step(self, p, number, mark, base, colours) -> None:
        text, back, accent, quiet = colours
        em, at, now = self._em(), self._at[mark.key], mark.state == NOW
        radius = em * (0.85 if mark.is_key else 0.68)
        disc = QtCore.QRectF(at.x() - radius, at.y() - radius, 2 * radius, 2 * radius)
        sign, pen, fill, ink = str(number), quiet, back, quiet
        if mark.state == DONE:
            sign, pen, fill, ink = TICK, blend(accent, back, 0.35), blend(back, accent, 0.22), text
        if (own := self._own("done" if mark.state == DONE else mark.lane)) is not None:
            pen, fill = blend(pen, own, self.look.line), blend(back, own, self.look.disc)
            ink = blend(ink, text, self.look.line)
            if self.look.disc > 0.5:  # a full ground: what is written on it has to be read
                ink = QtGui.QColor(ink_on(fill))
        if mark.result:
            sign = SIGNS.get(mark.result, DASH)
        if mark.result == FAILED:
            pen, fill, ink = text, text, back
        if now:
            pen, fill, ink = accent, accent, self.palette().highlightedText().color()
            if self.look.line:
                ink = QtGui.QColor(ink_on(accent))
            p.setPen(QtGui.QPen(blend(accent, back, 0.45), 2))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(disc.adjusted(-4, -4, 4, 4))
        p.setPen(QtGui.QPen(pen, 1.6))
        p.setBrush(fill)
        if mark.result == FAILED:
            p.drawRoundedRect(disc, 3, 3)
        else:
            p.drawEllipse(disc)
        if self.one_path and mark.waits:
            self._pointer(p, disc, text, back)
        strong = now or mark.result == FAILED
        if self._tight and not strong:
            return  # a word or two letters long says nothing: its tool tip has it
        p.setFont(self._bold())
        p.setPen(ink)
        p.drawText(disc, Qt.AlignmentFlag.AlignCenter, sign)
        p.setFont(self._names(bold=strong))
        p.setPen(text if strong or mark.state == DONE else quiet)
        room = self._label_room(mark, base)
        words = p.fontMetrics().elidedText(
            mark.title, Qt.TextElideMode.ElideRight, room.width() - 4
        )
        p.drawText(room, Qt.AlignmentFlag.AlignCenter, words)
        if mark.result:
            p.setPen(text if mark.result == FAILED else quiet)
            p.setFont(self._bold() if strong else self.font())
            room = QtCore.QRect(room.left(), room.bottom() - em // 4, room.width(), round(1.4 * em))
            p.drawText(room, Qt.AlignmentFlag.AlignCenter, mark.result)

    def _pointer(self, p, disc: QtCore.QRectF, text, back) -> None:
        """A small mouse pointer at the disc's lower right: this step is done by a click."""
        k, at = self._em() / 16, disc.center() + QtCore.QPointF(disc.width(), disc.height()) * 0.3
        shape = [(0, 0), (0, 11), (2.9, 8.4), (4.8, 12.4), (6.8, 11.5), (4.9, 7.6), (8.6, 7.4)]
        p.setPen(QtGui.QPen(back, 1.4 * k))
        p.setBrush(text)
        p.drawPolygon(QtGui.QPolygonF([at + QtCore.QPointF(x * k, y * k) for x, y in shape]))

    def _label_room(self, mark, base: int) -> QtCore.QRect:
        """Under its step. On a tight line, where only few labels are drawn, as much as it needs."""
        em, room = self._name_em(), QtCore.QRect(self.spots[mark.key])
        if self._tight:
            wide = min(
                QtGui.QFontMetrics(self._names(bold=True)).horizontalAdvance(mark.title) + 8,
                14 * em,
            )
            least, most = (
                self._left + self._half[0] + em // 2,
                self._right - self._half[1] - em // 2,
            )
            room.setLeft(max(min(room.center().x() - wide // 2, most - wide), least))
            room.setWidth(min(wide, max(most - least, em)))
        return QtCore.QRect(room.left(), base, room.width(), round(1.4 * em))

    # ---- the person -----------------------------------------------------------------------------
    def step_at(self, pos: QtCore.QPoint) -> str:
        return next((key for key, spot in self.spots.items() if spot.contains(pos)), "")

    def mouseMoveEvent(self, event) -> None:  # noqa: N802 - Qt override
        over = self.step_at(event.position().toPoint())
        shape = Qt.CursorShape.PointingHandCursor if over else Qt.CursorShape.ArrowCursor
        self.setCursor(shape)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802 - Qt override
        if event.button() == Qt.MouseButton.LeftButton:
            if key := self.step_at(event.position().toPoint()):
                self.chosen.emit(key)

    def keyPressEvent(self, event) -> None:  # noqa: N802 - Qt override
        if (move := self.KEYS.get(Qt.Key(event.key()))) is not None:
            self.moved.emit(move)
        else:
            super().keyPressEvent(event)

    def event(self, event) -> bool:
        if event.type() == QtCore.QEvent.Type.ToolTip and self.strip is not None:
            mark = next((m for m in self.strip.marks if m.key == self.step_at(event.pos())), None)
            words = AXES[self.strip.axis]
            if mark is not None:
                words = f"{mark.title}: {mark.result or mark.state}"
                words += "\nYou do this one in the main window" if mark.waits else ""
                words += f"\n{mark.tip}" if mark.tip else ""
            QtWidgets.QToolTip.showText(event.globalPos(), words, self)
            return True
        return super().event(event)


WIDER, LOWER = 1.2, 0.86  # a card's moves: so much wider, in heights of a line; so much less tall


class SequenceStrip(QtWidgets.QWidget):
    """The line and its four moves, for one ``Track`` at a time."""

    changed = Signal()  # the track moved, or another one is shown

    def __init__(self, parent: QtWidgets.QWidget | None = None, in_card: bool = False) -> None:
        super().__init__(parent)
        self.setObjectName("sequence-strip")
        self.setSizePolicy(  # no higher than its parts: the room is for what stands below it
            QtWidgets.QSizePolicy.Policy.Preferred, QtWidgets.QSizePolicy.Policy.Maximum
        )
        self.track: Track | None = None
        self._unwatch: Callable[[], None] = lambda: None
        self.line = StripLine(in_card=in_card)
        self.says = QtWidgets.QLabel()
        self.says.setTextFormat(Qt.TextFormat.PlainText)
        self.says.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.buttons: dict[str, QtWidgets.QPushButton] = {}
        self.larger = 1.0  # the moves, against the line's text
        self.moves = QtWidgets.QWidget()  # narrower than its words need: they are drawn smaller
        self.moves.setSizePolicy(
            QtWidgets.QSizePolicy.Policy.Ignored, QtWidgets.QSizePolicy.Policy.Fixed
        )
        self.moves.setObjectName("sequence-band")  # what the box lies on; a card draws both
        self.moves.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.box = QtWidgets.QFrame()  # around the moves
        self.box.setObjectName("sequence-moves")
        self.wide = in_card  # stretched out, where there is room (D100)
        around = QtWidgets.QHBoxLayout(self.moves)
        row = self._row = QtWidgets.QHBoxLayout(self.box)
        for both in (around, row):
            both.setContentsMargins(0, 0, 0, 0)
        gap = D.SPACE[2]
        if in_card:
            around.setContentsMargins(gap, gap, gap, gap)
            row.setContentsMargins(gap, D.SPACE[2], gap, D.SPACE[2])
        around.addStretch(1)
        around.addWidget(self.box)
        around.addStretch(1)
        for move, words, tip in (
            ("start", "Start", "To the start (Home)"),
            ("previous", "Previous", "One step back (Left, Page Up)"),
            ("", "", ""),
            ("next", "Next", "One step on (Right, Page Down)"),
            ("end", "End", "To the last step (End)"),
        ):
            if not move:
                row.addWidget(self.says)
                continue
            b = self.buttons[move] = QtWidgets.QPushButton(words)
            b.setAutoDefault(False)
            b.setToolTip(tip)
            b.setFocusPolicy(Qt.FocusPolicy.TabFocus)
            b.clicked.connect(lambda _=False, m=move: self.move_by(m))
            row.addWidget(b)
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.line)
        layout.addWidget(self.moves)
        self.line.chosen.connect(self._go)
        self.line.moved.connect(self.move_by)
        self.setFocusProxy(self.line)

    def show_track(self, track: Track | None) -> None:
        if track is self.track:
            return
        self._unwatch()
        self._unwatch = lambda: None
        self.track = track
        if track is not None:
            self._unwatch = track.watch(lambda _what: self.refresh())
        self.refresh()

    def refresh(self) -> None:
        strip = self.track.strip() if self.track is not None else None
        self.line.show_strip(strip)
        if strip is not None:
            self.says.setText(" · ".join(x for x in (strip.says, strip.about) if x))
            b = self.buttons
            b["start"].setEnabled(bool(strip.at or strip.ended))
            b["previous"].setEnabled(strip.can_previous)
            b["next"].setEnabled(strip.can_next)
            b["next"].setText(strip.next_says)
            b["end"].setEnabled(bool(strip.marks) and strip.number != len(strip.marks))
            self.fit()
        self.changed.emit()

    # ---- how large the moves are ----------------------------------------------------------------
    def set_font(self, font: QtGui.QFont, larger: float = 1.0) -> None:
        """The line's text, and the moves ``larger`` than it."""
        self.line.setFont(font)
        self.larger = larger
        self.fit()

    def fit(self) -> None:
        """As large as asked for, or as the width allows; as wide as the longest words they get."""
        line, strip = self.line.font(), self.line.strip
        size = line.pointSizeF()
        if size <= 0:  # a font given in px
            size = QtGui.QFontInfo(line).pointSizeF()
        room = max(self.width(), 1)
        for share in range(20):
            k = max(self.larger * (1 - share / 20), 0.7)
            font = QtGui.QFont(line)
            font.setPointSizeF(size * k)
            airs = (True, False) if self.wide else (False,)
            if any(self._sized(font, strip, air) <= room for air in airs) or k <= 0.7:
                break  # narrower between the buttons first, then smaller

    def _sized(self, font: QtGui.QFont, strip: Strip | None, air: bool = False) -> int:
        """Draw the moves in this font, with more ``air`` or without; how wide they are then."""
        fm = QtGui.QFontMetrics(font)
        self.says.setFont(font)
        words = [self.says.text()]
        if strip is not None and strip.marks:
            count = len(strip.marks)
            words.append(" · ".join(x for x in (f"Step {count} of {count}", strip.about) if x))
        self.says.setMinimumWidth(max(map(fm.horizontalAdvance, words)) + fm.height())
        for b in self.buttons.values():
            b.setFont(font)
            b.setMinimumWidth(0)
            b.ensurePolished()
            b.setMinimumWidth(b.sizeHint().width() + (round(WIDER * fm.height()) if air else 0))
            if self.wide:  # a bit less tall than a button is, never less than its words
                b.setFixedHeight(max(round(LOWER * b.sizeHint().height()), fm.height() + 2))
        b = self.buttons["next"]
        b.setMinimumWidth(0)
        b.ensurePolished()
        spare = b.sizeHint().width() - fm.horizontalAdvance(b.text())
        more = round(WIDER * fm.height()) if air else 0
        b.setMinimumWidth(spare + max(map(fm.horizontalAdvance, NEXTS)) + more)
        gap = max(round(fm.height() * (0.8 if air else 1 / 3)), D.SPACE[0])
        self._row.setSpacing(gap)
        if self.wide:
            side = fm.height() if air else D.SPACE[2]
            self._row.setContentsMargins(side, D.SPACE[2], side, D.SPACE[2])
        self._row.invalidate()
        sides = self.moves.layout().contentsMargins()
        return self._row.minimumSize().width() + sides.left() + sides.right()

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt override
        super().resizeEvent(event)
        self.fit()

    def showEvent(self, event) -> None:  # noqa: N802 - Qt override
        super().showEvent(event)
        self.fit()  # in the sheet of the window it is in now

    def move_by(self, move: str) -> None:
        """One of the four moves, if it can be made now."""
        if self.track is not None and self.buttons[move].isEnabled():
            getattr(self.track, move)()

    def _go(self, key: str) -> None:
        if self.track is not None:
            self.track.go(key)


__all__ = ["SequenceStrip", "StripLine", "blend", "ink_on"]
