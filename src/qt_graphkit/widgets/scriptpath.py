"""The scriptpath-control (D97): a card that shows the way through a script and moves along it.
From the top: a title bar (what can be presented, the title, the time), the path with its steps,
their names between two rules, and the moves in a box of their own.

It holds no rule: the path and the moves are ``SequenceStrip``'s, over any ``Track``. A host fills
``menu`` and says the time (``time``, ``again``). Without a track only the title bar is there,
so that one can pick a script.
"""

from __future__ import annotations

from graphkit_core.mwidget import design as D
from graphkit_core.sequence import Track

from qt_graphkit._qt import Qt, QtGui, QtWidgets
from qt_graphkit.widgets.look import follow
from qt_graphkit.widgets.sequence import SequenceStrip

MOVES = 2.0  # the moves, against the text of the path


class ScriptpathControl(QtWidgets.QFrame):
    def __init__(self, parent: QtWidgets.QWidget | None = None) -> None:
        super().__init__(parent)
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
        self.title = QtWidgets.QLabel()
        self.title.setTextFormat(Qt.TextFormat.PlainText)
        self.again = QtWidgets.QPushButton("From 0")
        self.again.setToolTip("Start the time again")
        self.time = QtWidgets.QLabel()
        self.time.setToolTip("Since the first step")
        for b in (self.again, self.menu_button):
            b.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        head = QtWidgets.QHBoxLayout()
        side = D.SPACE[2]
        head.setContentsMargins(side, D.SPACE[1], side, D.SPACE[0])
        head.setSpacing(side)
        head.addWidget(self.menu_button)
        head.addWidget(self.title, 1)
        head.addWidget(self.again)
        head.addWidget(self.time)
        self.strip = SequenceStrip(in_card=True)
        layout = QtWidgets.QVBoxLayout(self)
        edge = D.BORDER["thin"]  # the rules reach the border and do not cross it
        layout.setContentsMargins(edge, edge, edge, edge)
        layout.setSpacing(0)
        layout.addLayout(head)
        layout.addWidget(self.strip)
        self.strip.changed.connect(self._changed)
        self.setFocusProxy(self.strip)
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

        self.title.setFont(sized(1.0, True))
        self.time.setFont(sized(1.5, True))
        for w in (self.again, self.menu_button):
            w.setFont(sized(0.85))
        self.strip.set_font(font, MOVES)

    def _draw(self, scheme: str) -> None:
        line = f"border: {D.BORDER['thin']}px solid {D.colour(scheme, 'border-strong')}"
        self.setStyleSheet(
            f"#scriptpath-control {{ {line}; border-radius: {D.RADII['xlarge']}px; }}"
            f"#sequence-moves {{ {line}; border-radius: {D.RADII['large']}px; }}"
        )


__all__ = ["ScriptpathControl"]
