"""A colour wheel over the palette (D33): pick a named colour, or a role, never any colour.

    wheel = ColorWheel(palette(), current="azure")
    wheel.chosen.connect(print)          # "azure", or a role: "2nd level - key"
    wheel.pop_at(QtGui.QCursor.pos())

The palette's colours stand around a ring in hue order, the neutrals in the middle. Pointing at
one shows its name and its roles in the centre; a click chooses its name. Below the wheel, each
role (an alias) is a chip in its colour: a click chooses the role, so the rule follows the role
wherever the palette puts it. Escape or a click outside closes it.
"""

from __future__ import annotations

import math

from graphkit_core.mwidget import design as D
from graphkit_core.perspective.palette import Palette, Swatch

from qt_graphkit._qt import QtCore, QtGui, QtWidgets

SIZE = 260  # the wheel's side
DOT = 30  # a swatch's diameter
ROLE_H = 26
CAPTION = 22  # the name (and roles) of the colour pointed at, under the wheel
# the wheel's own chrome: design's roles (D69) in this scheme; the swatches' colours are the
# palette's, the content, never written here
SCHEME = "dark"
C = D.COLOURS[SCHEME]


class ColorWheel(QtWidgets.QWidget):
    chosen = QtCore.Signal(str)

    def __init__(
        self, palette: Palette, current: str | None = None, parent: QtWidgets.QWidget | None = None
    ) -> None:
        super().__init__(parent, QtCore.Qt.WindowType.Popup)
        self.palette = palette
        self.current = palette.swatch(current) if current else None
        self.current_text = current
        self.hover: Swatch | None = None
        self.setMouseTracking(True)
        self._spots: list[tuple[QtCore.QPointF, Swatch]] = []
        self._place()
        roles = palette.roles
        self.role_box = QtWidgets.QWidget(self)
        flow = QtWidgets.QGridLayout(self.role_box)
        s0, s1 = D.space(0), D.space(1)
        flow.setContentsMargins(s1, 0, s1, s1)
        flow.setSpacing(s0)
        self.role_buttons: dict[str, QtWidgets.QPushButton] = {}
        for i, (alias, sw) in enumerate(roles):
            b = QtWidgets.QPushButton(alias)
            b.setToolTip(f"the role: now {sw.name} ({sw.hex})")
            fg = C["on-mark"] if QtGui.QColor(sw.hex).lightness() > 150 else C["title"]
            picked = current and _same(current, alias)
            ring = (
                f"{D.BORDER['thick']}px solid {C['title']}"
                if picked
                else f"{D.BORDER['thin']}px solid {C['window']}"
            )
            b.setStyleSheet(
                f"QPushButton {{ background: {sw.hex}; color: {fg}; border: {ring};"
                f" border-radius: {D.radius('xlarge')}px; padding: {s0 // 2}px {s1}px; }}"
            )
            b.clicked.connect(lambda _=False, a=alias: self._choose(a))
            flow.addWidget(b, i // 2, i % 2)
            self.role_buttons[alias] = b
        rows = (len(roles) + 1) // 2
        self.role_box.setGeometry(0, SIZE + CAPTION, SIZE, rows * (ROLE_H + 4) + 8)
        self.setFixedSize(SIZE, SIZE + CAPTION + (rows * (ROLE_H + 4) + 8 if roles else 0))

    def _place(self) -> None:
        ring = [s for s in self.palette.swatches if not s.neutral]
        middle = [s for s in self.palette.swatches if s.neutral]
        c = QtCore.QPointF(SIZE / 2, SIZE / 2)
        r = SIZE / 2 - DOT / 2 - 6
        for i, s in enumerate(ring):
            a = -math.pi / 2 + 2 * math.pi * i / max(len(ring), 1)
            self._spots.append((c + QtCore.QPointF(r * math.cos(a), r * math.sin(a)), s))
        r2 = r * 0.42
        for i, s in enumerate(middle):
            a = -math.pi / 2 + 2 * math.pi * i / max(len(middle), 1)
            self._spots.append((c + QtCore.QPointF(r2 * math.cos(a), r2 * math.sin(a)), s))

    def spot_of(self, name: str) -> QtCore.QPointF | None:
        """Where a swatch is drawn (for tests and scripts)."""
        for p, s in self._spots:
            if s.name == name:
                return p
        return None

    def _at(self, pos: QtCore.QPointF) -> Swatch | None:
        for p, s in self._spots:
            if (pos - p).manhattanLength() < DOT * 0.75:
                return s
        return None

    def pop_at(self, pos: QtCore.QPoint) -> None:
        """Show it with its centre near ``pos`` (global), kept on the screen."""
        screen = QtGui.QGuiApplication.screenAt(pos) or QtGui.QGuiApplication.primaryScreen()
        area = screen.availableGeometry()
        x = min(max(pos.x() - SIZE // 2, area.left()), area.right() - self.width())
        y = min(max(pos.y() - SIZE // 2, area.top()), area.bottom() - self.height())
        self.move(x, y)
        self.show()

    def _choose(self, value: str) -> None:
        self.chosen.emit(value)
        self.close()

    # ---- events ------------------------------------------------------------------------------
    def mouseMoveEvent(self, event) -> None:  # noqa: N802 - Qt's name
        s = self._at(QtCore.QPointF(event.position()))
        if s is not self.hover:
            self.hover = s
            self.update()

    def mousePressEvent(self, event) -> None:  # noqa: N802 - Qt's name
        s = self._at(QtCore.QPointF(event.position()))
        if s is not None:
            self._choose(s.name)
        elif not self.rect().contains(event.position().toPoint()):
            self.close()

    def keyPressEvent(self, event) -> None:  # noqa: N802 - Qt's name
        if event.key() == QtCore.Qt.Key.Key_Escape:
            self.close()
        else:
            super().keyPressEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt's name
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing, True)
        p.fillRect(self.rect(), QtGui.QColor(C["surface"]))
        for spot, s in self._spots:
            r = DOT / 2 + (3 if s is self.hover else 0)
            mark = s is self.current
            edge = QtGui.QColor(C["title"] if mark else C["canvas"])
            p.setPen(QtGui.QPen(edge, 2.5 if mark else 1))
            p.setBrush(QtGui.QColor(s.hex))
            p.drawEllipse(spot, r, r)
        shown = self.hover or self.current
        if shown is not None:
            p.setPen(QtGui.QColor(C["title"]))
            text = shown.name + (f"  ·  {', '.join(shown.aliases)}" if shown.aliases else "")
            box = QtCore.QRectF(4, SIZE, SIZE - 8, CAPTION)
            p.drawText(box, QtCore.Qt.AlignmentFlag.AlignCenter, text)
        p.end()


def _same(a: str, b: str) -> bool:
    return " ".join(a.lower().split()) == " ".join(b.lower().split())
