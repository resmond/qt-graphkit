"""The talk panel at rest, and how it opens (D48): the first MWidget card (D63, ``card``).

At rest there is a small **chip** (the card's label) that says what is on (``Talk.short``). It
stands at the right end of the window's status bar, where nothing else is covered; without one,
where the panel would, out of the way of code and of the buttons a person answers with. The panel
opens when asked (a click on the chip, its key, a guide), never because the pointer passes by; a
second click on the chip rests it. It opens above the chip, or around its place, and moves nothing.
"""

from __future__ import annotations

from graphkit_core.presence import TALK

from qt_graphkit._qt import Qt, QtGui, QtWidgets
from qt_graphkit.widgets.card import MWidgetCard
from qt_graphkit.widgets.talk import COLOURS, TalkPanel

NAME = "talk"  # the panel's target, and the first part of those in it


class Chip(QtWidgets.QLabel):
    """What is on, in one line."""

    def __init__(self, window: QtWidgets.QWidget) -> None:
        super().__init__(window)
        self.setObjectName("talk-chip")
        self.setTextFormat(Qt.TextFormat.RichText)  # only words of ours
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setStyleSheet(
            "QLabel#talk-chip { background: palette(window); color: palette(window-text);"
            " border: 1px solid palette(mid); border-radius: 6px; padding: 1px 8px; }"
        )
        self.hide()

    def say(self, pieces: list[tuple[str, str]]) -> None:
        words = []
        for activity, text in pieces:
            colour = COLOURS[activity]
            dot = f'<span style="color: {colour}">●</span> ' if colour else ""
            words.append(dot + text.replace("&", "&amp;").replace("<", "&lt;"))
        self.setText(" &nbsp;·&nbsp; ".join(words))
        self.adjustSize()


class Receding(MWidgetCard):
    """The talk panel as a card: its chip says what is on; the guide's ``talk.*`` are in it."""

    def __init__(self, panel: TalkPanel) -> None:
        super().__init__(panel, Chip(panel.parentWidget()), TALK)
        panel.talk.watch(self._say)
        panel.closed.connect(lambda: self.show(False))  # its ×

    def focus_in(self) -> None:
        chosen = [b for (name, _), b in self.panel.buttons.items() if b.isChecked()]
        chosen[0].setFocus(Qt.FocusReason.ShortcutFocusReason)

    def present(self, name: str | None) -> None:  # type: ignore[override]
        """The guide goes to this target now (None: to none); folded away, it is unfolded."""
        here = name is not None and name.partition(".")[0] == NAME
        if here:
            self.panel.reveal(name)
        super().present(here)

    def set_font(self, font: QtGui.QFont) -> None:
        self.chip.setFont(font)
        self._say()

    def _say(self) -> None:
        self.chip.say(self.panel.talk.short())
        self.place()


__all__ = ["Chip", "Receding"]
