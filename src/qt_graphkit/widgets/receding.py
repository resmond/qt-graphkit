"""The talk panel at rest, and how it opens (D48): the first MWidget card (D63, ``card``).

At rest there is a small **chip** (the card's label) that says what is on (``Talk.short``). It
stands at the right end of the window's status bar, where nothing else is covered; without one,
where the panel would, out of the way of code and of the buttons a person answers with. The panel
opens when asked (a click on the chip, its key, a guide), never because the pointer passes by; a
second click on the chip rests it. It opens above the chip, or around its place, and moves nothing.
"""

from __future__ import annotations

from graphkit_core.components import words as W
from graphkit_core.mwidget import design as D
from graphkit_core.talk.controls import LISTENING, OFF, ON, ROWS, SELECTING, SPEAKING, Talk

from qt_graphkit._qt import Qt, QtGui, QtWidgets
from qt_graphkit.widgets.card import SELF, MWidgetCard
from qt_graphkit.widgets.channel import mark
from qt_graphkit.widgets.overlays import box_sheet, label_sheet
from qt_graphkit.widgets.talk import TalkPanel, activity_colour

NAME = "talk"  # the panel's target, and the first part of those in it


class Chip(QtWidgets.QLabel):
    """What is on, in one line."""

    def __init__(self, window: QtWidgets.QWidget) -> None:
        super().__init__(window)
        self.setObjectName("talk-chip")
        self.setTextFormat(Qt.TextFormat.RichText)  # only words of ours
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setStyleSheet(label_sheet("talk-chip"))
        self.hide()

    def say(self, pieces: list[tuple[str, str]]) -> None:
        words = []
        for activity, text in pieces:
            colour = activity_colour(activity)
            dot = f'<span style="color: {colour}">●</span> ' if colour else ""
            words.append(dot + text.replace("&", "&amp;").replace("<", "&lt;"))
        self.setText(" &nbsp;·&nbsp; ".join(words))
        self.adjustSize()


OFF_SHORT = {SPEAKING: "Speech", LISTENING: "Listening", SELECTING: "Selecting"}
OFF_WORDS = {SPEAKING: "Speech off", LISTENING: "Listening off", SELECTING: "Selecting off"}


def switches_sheet(colours: dict[str, str]) -> str:
    """The look of the talk panel's switches in a bar of these colours (``design.COLOURS``): on is
    bold and green, on but not able to is bold in the waiting colour, off is plain. One rounded box
    is around them all; its ⋯ looks like a button, filled while the card is open."""
    thin, s0, s1 = D.BORDER["thin"], D.space(0), D.space(1)
    word = "QToolButton#talk-switch"
    opener, small = "QLabel#talk-opener", D.radius("small")
    return (
        f"{box_sheet('talk-switches', colours)}"
        f" {opener} {{ border: {thin}px solid {colours['border-strong']};"
        f" border-radius: {small}px; padding: 0 {s1}px; color: {colours['title']}; }}"
        f" {opener}:hover {{ background: {colours['hover']}; }}"
        f' {opener}[open="true"] {{ background: {colours["accent-soft"]};'
        f" color: {colours['accent-text']}; border-color: {colours['accent']}; }}"
        f" {word} {{ border: {thin}px solid transparent; border-radius: {D.radius('small')}px;"
        f" padding: {s0}px {s1}px; background: transparent; color: {colours['title']}; }}"
        f" {word}:hover {{ background: {colours['hover']}; }}"
        f' {word}[look="on"] {{ color: {colours["ok"]}; font-weight: bold; }}'
        f' {word}[look="waiting"] {{ color: {colours["mark"]}; font-weight: bold; }}'
    )


class Switches(QtWidgets.QFrame):
    """The talk panel's label in a bar: a word for each line, a click on it switches that line on
    or off; Selecting only while it is on, as in the chip. The rest of it (⋯) opens the panel.
    Where the bar is narrow (``short``) off is said by the plain word alone."""

    def __init__(self, window: QtWidgets.QWidget, talk: Talk) -> None:
        super().__init__(window)
        self.talk, self.short = talk, False
        self.setObjectName("talk-switches")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        row = QtWidgets.QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        self.words: dict[str, QtWidgets.QToolButton] = {}
        self.keys: dict[str, str] = {}  # the host's key for a word, said in its tip
        for name in ROWS:
            b = self.words[name] = QtWidgets.QToolButton()
            b.setObjectName("talk-switch")
            b.setFocusPolicy(Qt.FocusPolicy.TabFocus)
            b.clicked.connect(lambda _=False, n=name: self.switch(n))
            row.addWidget(b)
        self.opener = QtWidgets.QLabel("⋯")
        self.opener.setObjectName("talk-opener")
        self.opener.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)  # it is mine
        row.addWidget(self.opener, 0, Qt.AlignmentFlag.AlignVCenter)
        row.addSpacing(D.space(0))
        self.hide()

    def switch(self, name: str) -> None:
        self.talk.choose(name, ON if self.talk.row(name).choice == OFF else OFF)

    def say(self, _pieces: list[tuple[str, str]]) -> None:
        for row in self.talk.rows():
            b, on = self.words[row.name], row.choice != OFF
            title = row.name.capitalize()
            off = OFF_SHORT if self.short else OFF_WORDS
            b.setText(title if on else off[row.name])
            b.setAccessibleName(f"{title} {row.choice}")
            state = f"{title} is {row.choice}"
            if on and not row.ready:
                state += f", but not ready: {row.why}"
            key = f" ({self.keys[row.name]})" if row.name in self.keys else ""
            b.setToolTip(f"{state}\nClick to turn it {'off' if on else 'on'}{key}")
            look = "" if not on else "on" if row.ready else "waiting"
            if b.property("look") != look:
                b.setProperty("look", look)
                b.style().unpolish(b)
                b.style().polish(b)
            b.setVisible(on or row.name != SELECTING)
        self.fit()

    def fit(self) -> None:
        """Each word as wide as its widest text: nothing beside it moves as it is switched."""
        for name, b in self.words.items():
            b.setFixedWidth(self._word_width(name, self.short))
        self.adjustSize()

    def _word_width(self, name: str, short: bool) -> int:
        b = self.words[name]
        plain, bold = QtGui.QFont(b.font()), QtGui.QFont(b.font())
        plain.setBold(False)
        bold.setBold(True)
        width = max(
            QtGui.QFontMetrics(bold).horizontalAdvance(name.capitalize()),
            QtGui.QFontMetrics(plain).horizontalAdvance((OFF_SHORT if short else OFF_WORDS)[name]),
        )
        return width + 2 * (D.space(1) + D.BORDER["thin"]) + D.space(0)

    def saved(self) -> int:
        """How much narrower it is when short."""
        shown = [n for n, b in self.words.items() if not b.isHidden()]
        return sum(self._word_width(n, False) - self._word_width(n, True) for n in shown)

    def setFont(self, font: QtGui.QFont) -> None:  # noqa: N802 - Qt's name
        super().setFont(font)
        for w in (*self.words.values(), self.opener):
            w.setFont(font)
        self.fit()


class Receding(MWidgetCard):
    """The talk panel as a card: its chip says what is on; the guide's ``talk.*`` are in it."""

    kind = "talk card"

    def __init__(self, panel: TalkPanel) -> None:
        super().__init__(panel, Chip(panel.parentWidget()))
        panel.talk.watch(self._say)
        panel.closed.connect(self._away)  # its ×

    @property
    def name(self) -> str:
        return NAME

    @property
    def title(self) -> str:
        return self.panel.spec.title if self.panel.spec is not None else "the talk panel"

    def _away(self) -> None:
        """Its ×: hidden; with its label in a bar, to rest, as every card there."""
        if self.seated:
            self.panel.pin.setChecked(False)
            self.rest()
        else:
            self.show(False, W.HAND)

    def sit(self) -> None:
        """In a bar its label is a switch for each line, and ⋯ for all of the panel (D74)."""
        old, self.chip = self.chip, Switches(self.window, self.panel.talk)
        old.removeEventFilter(self)
        mark(self.chip, self.name)
        old.deleteLater()
        self.chip.installEventFilter(self)
        super().sit()
        self.chip.setStyleSheet("")  # the bar's: ``switches_sheet``

    def _draw(self, by: str = W.RULE) -> None:
        """From a bar it always opens over its label: where the person dragged it lasts until it
        rests."""
        if self.seated:
            if self.presence.open and self.panel.isHidden():
                self.panel.by_hand = False
                self.door.release(SELF, W.PLACE, W.ASKED_AGAIN)
            opener = self.chip.opener
            if opener.property("open") != self.presence.open:
                opener.setProperty("open", self.presence.open)
                opener.style().unpolish(opener)
                opener.style().polish(opener)
        super()._draw(by)

    def shorten(self, on: bool) -> None:
        """Its words in the bar shorter from now on, or in full again: the bar's room decides."""
        if self.seated and on != self.chip.short:
            self.chip.short = on
            self._say()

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
        pieces = self.panel.talk.short()
        self.about = "Speak and listen: all of it" if self.seated else ""
        self.chip.say(pieces)
        self.place()


__all__ = ["Chip", "Receding"]
