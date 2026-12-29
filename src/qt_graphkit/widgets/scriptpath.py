"""The scriptpath-control (D97): a card that shows the way through a script and moves along it.
From the top: a title bar (what can be presented, the title, the time), the path with its steps,
their names between two rules, and the moves in a box of their own.

It stands out as a panel does: a shade of its own against the darker ground around it
(``ground``, which the host gives its window), a border, a soft shadow, and the
coloured mark of its family.

It holds no rule: the path and the moves are ``SequenceStrip``'s, over any ``Track``. A host fills
``menu`` and says the time (``time``, ``again``). Without a track only the title bar is there,
so that one can pick a script.
"""

from __future__ import annotations

from graphkit_core.mwidget import design as D
from graphkit_core.sequence import Track

from qt_graphkit._qt import Qt, QtCore, QtGui, QtWidgets, Signal
from qt_graphkit.widgets.look import follow, scheme_at
from qt_graphkit.widgets.sequence import SequenceStrip, blend, ink_on

MOVES = 1.4  # the moves, against the text of the path
HEAD = 1.5  # all of the title bar, the time included


def ground(scheme: str) -> str:
    """What the card stands on, so that it is seen to stand on something."""
    return D.colour(scheme, "window")


def shade(scheme: str) -> str:
    """The card's own: lighter than the ground in each scheme."""
    return D.colour(scheme, "surface" if D.scheme_of(scheme) == "light" else "surface-raised")


class Title(QtWidgets.QLabel):
    """In a narrow card it is cut with an ellipsis, and its tip has the whole."""

    def minimumSizeHint(self) -> QtCore.QSize:  # noqa: N802 - Qt override
        return QtCore.QSize(3 * self.fontMetrics().height(), super().minimumSizeHint().height())

    def paintEvent(self, _event) -> None:  # noqa: N802 - Qt override
        room = self.contentsRect()
        words = self.fontMetrics().elidedText(
            self.text(), Qt.TextElideMode.ElideRight, room.width()
        )
        self.setToolTip(self.text() if words != self.text() else "")
        p = QtGui.QPainter(self)
        p.setPen(self.palette().windowText().color())
        p.drawText(room, Qt.AlignmentFlag.AlignVCenter, words)


class ScriptpathControl(QtWidgets.QFrame):
    """``look``: how much colour it has, by its name in ``design.PATH_LOOKS``."""

    def __init__(self, parent: QtWidgets.QWidget | None = None, look: str = D.PATH_LOOK) -> None:
        super().__init__(parent)
        self.look, self.strip_look = look, D.STRIP_LOOK
        self.setObjectName("scriptpath-control")
        self.setSizePolicy(
            QtWidgets.QSizePolicy.Policy.Preferred, QtWidgets.QSizePolicy.Policy.Maximum
        )
        self.menu = QtWidgets.QMenu(self)  # the host's: what can be presented
        self.menu_button = QtWidgets.QToolButton()
        self.menu_button.setText("Script")
        self.menu_button.setToolTip("Present a guide script")
        self.menu_button.setPopupMode(QtWidgets.QToolButton.ToolButtonPopupMode.InstantPopup)
        self.menu_button.setMenu(self.menu)
        self.title = Title()
        self.title.setTextFormat(Qt.TextFormat.PlainText)
        self.again = QtWidgets.QPushButton("From 0")
        self.again.setToolTip("Start the time again")
        self.time = QtWidgets.QLabel()
        self.time.setToolTip("Since the first step")
        for b in (self.again, self.menu_button):
            b.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.bar = QtWidgets.QFrame()
        self.bar.setObjectName("scriptpath-bar")
        head = QtWidgets.QHBoxLayout(self.bar)
        side = D.SPACE[2]
        head.setContentsMargins(side, D.SPACE[1], side, D.SPACE[0])
        head.setSpacing(side)
        self.mark = QtWidgets.QFrame()  # which family it is of, as on a panel
        self.mark.setObjectName("scriptpath-mark")
        self.mark.setFixedWidth(D.SPACE[0])
        head.addWidget(self.mark)
        head.addWidget(self.menu_button)
        head.addWidget(self.title, 1)
        head.addWidget(self.again)
        head.addWidget(self.time)
        self.strip = SequenceStrip(in_card=True)
        layout = QtWidgets.QVBoxLayout(self)
        edge = D.BORDER["thin"]  # the rules reach the border and do not cross it
        layout.setContentsMargins(edge, edge, edge, edge)
        layout.setSpacing(0)
        layout.addWidget(self.bar)
        layout.addWidget(self.strip)
        self.strip.changed.connect(self._changed)
        self.setFocusProxy(self.strip)
        self._shadow = QtWidgets.QGraphicsDropShadowEffect(self)
        self.setGraphicsEffect(self._shadow)
        self._changed()
        follow(self, self._draw)

    def show_track(self, track: Track | None) -> None:
        self.strip.show_track(track)

    def _changed(self) -> None:
        self.strip.setVisible(self.strip.track is not None)

    def set_font(self, font: QtGui.QFont) -> None:
        def sized(share: float, bold: bool = False) -> QtGui.QFont:
            f = QtGui.QFont(font)
            f.setPointSizeF(font.pointSizeF() * share)
            f.setBold(bold)
            return f

        for w in (self.title, self.time):
            w.setFont(sized(HEAD, True))
        for w in (self.again, self.menu_button):
            w.setFont(sized(HEAD))
        self.strip.set_font(font, MOVES)

    def set_look(self, look: str) -> None:
        self.look = look
        self._draw(scheme_at())

    def set_strip_look(self, name: str) -> None:
        """The control strip and what it lies on, by its name in ``design.STRIP_LOOKS``."""
        self.strip_look = name
        self._draw(scheme_at())

    def _draw(self, scheme: str) -> None:
        look = self.strip.line.look = D.PATH_LOOKS[self.look]
        self.strip.line.update()
        own = QtGui.QPalette()  # what is drawn by hand inside blends with the card's shade
        own.setColor(QtGui.QPalette.ColorRole.Window, QtGui.QColor(shade(scheme)))
        self.setPalette(own)
        line = f"border: {D.BORDER['thin']}px solid {D.colour(scheme, 'border-strong')}"
        self.setStyleSheet(
            f"#scriptpath-control {{ background: {shade(scheme)}; {line}; "
            f"border-radius: {D.RADII['xlarge']}px; }}"
            f"#scriptpath-mark {{ background: {D.family('talk')}; "
            f"border-radius: {D.BORDER['thick']}px; }}"
        )
        self.bar.setStyleSheet(self._bar_sheet(scheme, look))
        self.strip.moves.setStyleSheet(self._strip_sheet(scheme))
        self.strip.buttons["next"].setStyleSheet(self._next_sheet(scheme, look))
        blur, down, alpha = D.shadow(1, scheme)
        self._shadow.setBlurRadius(blur)
        self._shadow.setOffset(0, down)
        dark = QtGui.QColor(Qt.GlobalColor.black)
        dark.setAlpha(alpha)
        self._shadow.setColor(dark)

    def _bar_sheet(self, scheme: str, look: D.PathLook) -> str:
        """The title bar in a tint of its family; its upper corners follow the card's."""
        if not look.bar:
            return ""
        tint = blend(QtGui.QColor(shade(scheme)), QtGui.QColor(D.family("talk")), look.bar).name()
        round_ = D.RADII["xlarge"] - D.BORDER["thin"]
        return (
            f"#scriptpath-bar {{ background: {tint}; border-top-left-radius: {round_}px; "
            f"border-top-right-radius: {round_}px; }}"
        )

    def _strip_sheet(self, scheme: str) -> str:
        """The band at the card's foot, the strip on it, and the strip's buttons."""
        s = D.STRIP_LOOKS[self.strip_look]
        own = QtGui.QColor(D.swatch_colour(s.swatch, scheme) if s.swatch else shade(scheme))
        card, under = QtGui.QColor(shade(scheme)), QtGui.QColor(ground(scheme))
        band = blend(card, own, s.band)
        box = band if s.flat else blend(under, own, s.box)
        edge = blend(QtGui.QColor(D.colour(scheme, "border-strong")), own, s.line)
        thin, foot = D.BORDER["thin"], D.RADII["xlarge"] - D.BORDER["thin"]
        sheet = (
            f"#sequence-band {{ background: {band.name()}; border-bottom-left-radius: {foot}px; "
            f"border-bottom-right-radius: {foot}px; }}"
            f"#sequence-moves {{ background: {box.name()}; border: {thin}px solid {edge.name()}; "
            f"border-radius: {D.RADII['large']}px; }}"
            f"#sequence-moves QLabel {{ color: {ink_on(box)}; background: transparent; }}"
        )
        if not s.swatch:
            return sheet
        face = box if s.flat else blend(under, own, s.button)
        off = blend(box, QtGui.QColor(ink_on(box)), 0.4)
        return sheet + (
            f"#sequence-moves QPushButton {{ background: {face.name()}; color: {ink_on(face)}; "
            f"border: {thin}px solid {edge.name()}; border-radius: {D.RADII['small']}px; }}"
            f"#sequence-moves QPushButton:hover {{ background: {blend(face, own, 0.4).name()}; }}"
            f"#sequence-moves QPushButton:disabled {{ color: {off.name()}; }}"
        )

    def _next_sheet(self, scheme: str, look: D.PathLook) -> str:
        """The move that goes on, in blue."""
        if not look.moves:
            return ""
        accent = QtGui.QColor(D.colour(scheme, "accent"))
        strip = D.STRIP_LOOKS[self.strip_look]
        if strip.swatch:  # the strip's own colour at full strength: the strongest thing in it
            accent = QtGui.QColor(D.swatch_colour(strip.swatch, scheme))
        fill = blend(QtGui.QColor(shade(scheme)), accent, look.moves)
        return f"QPushButton:enabled {{ background: {fill.name()}; color: {ink_on(fill)}; }}"


class LookChoice(QtWidgets.QWidget):
    """The colours of the control strip and what it lies on: one of ``design.STRIP_CHOICES`` (D104).
    ``chosen``: by the person."""

    chosen = Signal(str)

    def __init__(self, path: ScriptpathControl) -> None:
        super().__init__()
        self.path = path
        self.buttons: dict[str, QtWidgets.QRadioButton] = {}
        row = QtWidgets.QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(D.SPACE[2])
        row.addStretch(1)
        row.addWidget(QtWidgets.QLabel("Strip:"))
        for name, says in D.STRIP_CHOICES:
            b = self.buttons[name] = QtWidgets.QRadioButton(says)
            b.setFocusPolicy(Qt.FocusPolicy.TabFocus)  # a click leaves the space bar as it was
            b.clicked.connect(lambda _on, name=name: self._pick(name))
            row.addWidget(b)
        self.show_look(path.strip_look)

    def show_look(self, name: str) -> None:
        """This one now, if there is one of that name; the host has it from last time."""
        name = D.strip_look(name)
        self.buttons[name].setChecked(True)
        if name != self.path.strip_look:
            self.path.set_strip_look(name)

    def _pick(self, name: str) -> None:
        self.show_look(name)
        self.chosen.emit(name)


__all__ = ["LookChoice", "ScriptpathControl"]
