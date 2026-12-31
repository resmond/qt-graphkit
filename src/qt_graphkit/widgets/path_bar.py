"""The scriptpath-control folded to a narrow bar (unit 4 of the live reviews; D107): its icon, "step
3 [12]", and the three moves that are needed most, one below the other. ``PathPanel`` shows either
this or the whole control.

**Done** leaves the script, which can be taken up again; the panel says so to its host.
"""

from __future__ import annotations

from graphkit_core.mwidget import design as D
from graphkit_core.sequence import Strip

from qt_graphkit._qt import Qt, QtCore, QtGui, QtWidgets
from qt_graphkit.widgets.look import follow, scheme_at, wear_icon
from qt_graphkit.widgets.scriptpath import ScriptpathControl, shade

ICON = 1.4  # em


def path_icon() -> QtWidgets.QToolButton:
    """The one icon of the scriptpath: it folds and unfolds it, and is down while that is pinned."""
    b = QtWidgets.QToolButton()
    b.setObjectName("scriptpath-icon")
    b.setText("Scriptpath")
    b.setCheckable(True)
    b.setAutoRaise(True)
    b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    wear_icon(b, "route")
    return b


def fit_icon(b: QtWidgets.QToolButton, font: QtGui.QFont) -> None:
    side = round(ICON * QtGui.QFontMetrics(font).height())
    b.setIconSize(QtCore.QSize(side, side))


class FoldedPath(QtWidgets.QFrame):
    def __init__(self, control: ScriptpathControl) -> None:
        super().__init__()
        self.control = control
        self.setObjectName("scriptpath-folded")
        self.icon = path_icon()
        self.icon.setToolTip("Open the scriptpath, and keep it open")
        self.step = QtWidgets.QLabel()
        self.step.setTextFormat(Qt.TextFormat.PlainText)
        self.step.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.buttons: dict[str, QtWidgets.QPushButton] = {}
        self.box = QtWidgets.QFrame()  # drawn like the control's own moves
        self.box.setObjectName("sequence-moves")
        moves = QtWidgets.QVBoxLayout(self.box)
        side = D.SPACE[1]
        moves.setContentsMargins(side, side, side, side)
        moves.setSpacing(side)
        for move, words, tip in (
            ("previous", "Prev", "One step back"),
            ("next", "Next", "One step on"),
            ("done", "Done", "Leave the script; it can be taken up again"),
        ):
            b = self.buttons[move] = QtWidgets.QPushButton(words)
            b.setAutoDefault(False)
            b.setToolTip(tip)
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            moves.addWidget(b)
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(side, side, side, side)
        layout.setSpacing(side)
        layout.addWidget(self.icon, 0, Qt.AlignmentFlag.AlignHCenter)
        layout.addWidget(self.step)
        layout.addWidget(self.box)
        for move in ("previous", "next"):
            self.buttons[move].clicked.connect(
                lambda _=False, m=move: self.control.strip.move_by(m)
            )
        follow(self, self._draw)

    def show_strip(self, strip: Strip) -> None:
        number = f"step {strip.number}" if strip.number else "start"
        self.step.setText(f"{number} [{len(strip.marks)}]")
        self.buttons["previous"].setEnabled(strip.can_previous)
        self.buttons["next"].setEnabled(strip.can_next)

    def set_font(self, font: QtGui.QFont) -> None:
        for part in (self.step, *self.buttons.values()):
            part.setFont(font)
        fit_icon(self.icon, font)

    def on_a_button(self, spot: QtCore.QPoint) -> bool:
        """``spot``: in this one's coordinates."""
        return any(b.rect().contains(b.mapFrom(self, spot)) for b in self.buttons.values())

    def wear(self) -> None:
        """The control has another look."""
        self._draw(scheme_at())

    def _draw(self, scheme: str) -> None:
        blue = D.swatch_colour(D.STRIP.swatch, scheme)
        self.setStyleSheet(
            f"#scriptpath-folded {{ background: {shade(scheme)}; "
            f"border: {D.BORDER['thick']}px solid {blue}; "
            f"border-radius: {D.RADII['xlarge']}px; }}"
        )
        self.box.setStyleSheet(self.control.strip_sheet(scheme))
        look = D.PATH_LOOKS[self.control.look]
        self.buttons["next"].setStyleSheet(self.control.next_sheet(scheme, look))


__all__ = ["FoldedPath", "fit_icon", "path_icon"]
