"""The **clause card**: one clause of a panel's cascade, edited beside that panel. It paints what
graphkit-core says the card shows (``graphkit_core.cascade.card.ClauseShown``) and decides nothing:
a click is told (``selected``, ``chosen``, ``accepted``, ``cancelled``), and its owner shows it
what it is then.

- **A strip** on top: which rows the clause takes, then a bubble for each slot, with what this
  clause says there. The bubble that is selected has the **palette** under it: the choices of each
  part.
- A choice this clause takes is filled; one that reaches it from above has the same colour round
  it and says where it comes from; the others are plain. The colour is blue, which means "chosen".
- **It is a described component** of the kind "clause card" (``graphkit_core.mwidget.kinds``; D88
  to D90), with one door (``op``) and its events on the one channel. It holds work: a script or an
  agent does not put it away when the person opened it.
- **Esc in it cancels the edit,** as the cards' own Esc puts a card away: the key goes to what
  has the keyboard, and this card takes the keyboard when it opens.

Where it stands is its owner's to say (``stand``).
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from graphkit_core.cascade.card import ABOVE, TAKEN, Bubble, ClauseShown
from graphkit_core.components import words as W
from graphkit_core.components.describe import Description
from graphkit_core.components.door import Ask, Door
from graphkit_core.components.events import Event
from graphkit_core.mwidget import LayoutError, Refused, asks
from graphkit_core.mwidget import design as D
from graphkit_core.mwidget.kinds import described

from qt_graphkit._qt import Qt, QtCore, QtGui, QtWidgets, Signal
from qt_graphkit.widgets.channel import mark, tell
from qt_graphkit.widgets.flow import FlowLayout
from qt_graphkit.widgets.look import follow
from qt_graphkit.widgets.refused import say_refused

NAME = "clause-card"  # as a component
SELF = "self"  # itself, in its own door
ACCEPT, CANCEL = "accept", "cancel"  # its two buttons, as parts
STATES = {TAKEN: "on", ABOVE: "above"}  # how the sheet knows a bubble's state
WORDS_MOST = 30  # characters on one line of a bubble, where its words can be parted


class ClauseCard(QtWidgets.QFrame):
    selected = Signal(str)  # a bubble of the strip: the slot, or which rows
    chosen = Signal(str, str)  # the part, the choice
    accepted = Signal()
    cancelled = Signal()

    def __init__(
        self,
        window: QtWidgets.QWidget,
        name: str = NAME,
        describes: Description | None = None,
    ) -> None:
        super().__init__(window)
        self.name, self.describes = name, describes or described("clause card")
        self.setObjectName(NAME)
        mark(self, name)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoMousePropagation)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName("The clause card")
        self.door = Door()  # who asked for it
        self.shown: ClauseShown | None = None
        self.strip: dict[str, QtWidgets.QPushButton] = {}
        self.choices: dict[tuple[str, str], QtWidgets.QPushButton] = {}
        self._built: tuple = ()  # the bubbles that are there now
        self._open = False  # the level that was last told

        rows = QtWidgets.QVBoxLayout(self)
        rows.setContentsMargins(D.SPACE[2], D.SPACE[1], D.SPACE[2], D.SPACE[2])
        rows.setSpacing(D.SPACE[1])
        self.title, self.note = QtWidgets.QLabel(), QtWidgets.QLabel()
        for label, what in ((self.title, "clause-title"), (self.note, "clause-note")):
            label.setObjectName(what)
            label.setTextFormat(Qt.TextFormat.PlainText)
            label.setWordWrap(True)
            rows.addWidget(label)
        self._strip = QtWidgets.QWidget()
        rows.addWidget(self._strip)
        self.scroll = QtWidgets.QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        rows.addWidget(self.scroll, 1)
        foot = QtWidgets.QHBoxLayout()
        foot.addStretch(1)
        self.cancel = self._button("Cancel", "clause-plain", "Nothing is kept (Esc)")
        self.cancel.clicked.connect(lambda _=False: self.cancelled.emit())
        self.accept = self._button("Accept", "clause-accept", "Keep what the panel shows now")
        self.accept.clicked.connect(lambda _=False: self.accepted.emit())
        foot.addWidget(self.cancel)
        foot.addWidget(self.accept)
        rows.addLayout(foot)
        follow(self, self._dress)
        self.hide()

    # ---- the one door --------------------------------------------------------------------------
    def op(self, op: Mapping[str, Any], strict: bool = False) -> bool:
        """What it is asked, as a desk's op: ``{"op": "show", "to": "hidden", "by": "script"}``
        cancels the edit. It is opened at a design anchor and nowhere else, so ``"open"`` is done
        only while a clause is open. A script's ask counts as the person's, who runs it (D90).
        False: it was not done (``strict``: raises)."""
        try:
            ask = asks.read_float(self.name, self.describes, op)
            by = W.HAND if ask.by == W.SCRIPT else ask.by
            tell(Event(W.ASKED, self.name, ask.by), self)
            if ask.to == W.OPEN and self.shown is None:
                raise LayoutError("a clause is opened at its design anchor, the @ on a panel")
            level = W.OPEN if self.shown is not None else W.HIDDEN
            said = self.door.ask(Ask(W.SHOW, SELF, ask.to, by, W.WORK_MOVES_ON), level)
            if said is not None:
                raise Refused(said, dict(op), "the clause card")
            if ask.to == W.HIDDEN and self.shown is not None:
                self.cancelled.emit()
        except LayoutError as err:
            if isinstance(err, Refused):
                say_refused(self.window(), err, lambda op=err.allowed: self.op(op))
            if strict:
                raise
            return False
        return True

    # ---- what it shows
    def show_clause(self, shown: ClauseShown, by: str = W.HAND) -> None:
        """This clause, as it is now. ``by``: who opened it."""
        if self.shown is None:
            self.door.ask(Ask(W.SHOW, SELF, W.OPEN, by, W.WORK_MOVES_ON), W.HIDDEN)
        self.shown = shown
        self.title.setText(f"A clause for {shown.about}" if shown.about else "A clause")
        self.note.setText(shown.note)
        built = (
            tuple(b.key for b in shown.strip),
            tuple((p.key, tuple(c.key for c in p.choices)) for p in shown.palettes),
        )
        if built != self._built:
            self._build(shown)
            self._built = built
        for bubble in shown.strip:
            self._paint(self.strip[bubble.key], bubble, bubble.selected)
        for palette in shown.palettes:
            for bubble in palette.choices:
                self._paint(self.choices[palette.key, bubble.key], bubble)

    def put_away(self) -> None:
        """No clause is open."""
        self.shown = None
        self.door.release(SELF, W.SHOW, W.WORK_MOVES_ON)
        self.away()

    def _build(self, shown: ClauseShown) -> None:
        if tuple(self.strip) != tuple(b.key for b in shown.strip):
            old, self._strip = self._strip, QtWidgets.QWidget()
            self.layout().replaceWidget(old, self._strip)
            old.hide()
            old.deleteLater()
            line, self.strip = FlowLayout(self._strip, D.SPACE[1]), {}
            for n, b in enumerate(shown.strip):
                if n:
                    then = QtWidgets.QLabel("→")
                    then.setObjectName("clause-note")
                    line.addWidget(then)
                key = b.key
                button = self.strip[key] = self._button(b.title, "clause-slot", b.tip)
                button.clicked.connect(lambda _=False, k=key: self._told(self.selected, k))
                line.addWidget(button)
        inside, self.choices = QtWidgets.QWidget(), {}
        inside.setObjectName("clause-palette")
        rows = QtWidgets.QVBoxLayout(inside)
        rows.setContentsMargins(0, 0, 0, 0)
        rows.setSpacing(D.SPACE[0])
        for palette in shown.palettes:
            title = QtWidgets.QLabel(
                f"{palette.title}  (one or several)" if palette.many else palette.title
            )
            title.setObjectName("clause-part")
            rows.addWidget(title)
            held = QtWidgets.QWidget()
            line = FlowLayout(held, D.SPACE[0])
            for c in palette.choices:
                at = palette.key, c.key
                button = self.choices[at] = self._button(c.title, "clause-choice", c.tip)
                button.clicked.connect(lambda _=False, a=at: self._told(self.chosen, *a))
                line.addWidget(button)
            rows.addWidget(held)
        rows.addStretch(1)
        self.scroll.setWidget(inside)

    def _told(self, signal, *about: str) -> None:
        """A click marks nothing by itself: what is chosen is told, and shown from the state."""
        shown = self.shown
        signal.emit(*about)
        if self.shown is shown and shown is not None:  # nothing came of it
            self.show_clause(shown)

    @staticmethod
    def _button(words: str, what: str, tip: str) -> QtWidgets.QPushButton:
        b = QtWidgets.QPushButton(words.replace("&", "&&"))
        b.setObjectName(what)
        b.setToolTip(tip)
        b.setAutoDefault(False)
        b.setFocusPolicy(Qt.FocusPolicy.TabFocus)  # a click leaves the keyboard with the card
        return b

    @staticmethod
    def _paint(button: QtWidgets.QPushButton, bubble: Bubble, selected: bool = False) -> None:
        words = "\n".join(x for x in (bubble.title, parted(bubble.words)) if x)
        button.setText(words.replace("&", "&&"))
        state = STATES.get(bubble.state, "off")
        if (button.property("state"), button.property("selected")) != (state, selected):
            button.setProperty("state", state)
            button.setProperty("selected", selected)
            button.style().unpolish(button)
            button.style().polish(button)
        button.updateGeometry()

    # ---- its parts, for who points at them
    def part(self, name: str) -> QtWidgets.QPushButton | None:
        """A bubble of the strip by its slot (``match``: which rows), a choice by its part and
        itself (``mini-id.sequence=numbers``), or one of the two buttons (``accept``,
        ``cancel``)."""
        if name in (ACCEPT, CANCEL):
            return self.accept if name == ACCEPT else self.cancel
        part, sign, choice = name.partition("=")
        return self.choices.get((part, choice)) if sign else self.strip.get(name)

    def parts(self) -> list[str]:
        return [*self.strip, *(f"{p}={c}" for p, c in self.choices), ACCEPT, CANCEL]

    # ---- where it stands: its owner says it ----------------------------------------------------
    def sizes(self) -> tuple[tuple[int, int], tuple[int, int]]:
        """The size that is wished and the least, in px: its description has them in characters and
        lines of its text."""
        fm = QtGui.QFontMetrics(self.font())
        wide, high = fm.averageCharWidth(), fm.lineSpacing()
        return tuple((w * wide, h * high) for w, h in (self.describes.wished, self.describes.least))

    def stand(self, at: QtCore.QRect) -> None:
        opens = not self.isVisible()
        self.setGeometry(at)
        self.show()
        if opens:
            self.raise_()
            self.setFocus(Qt.FocusReason.PopupFocusReason)
        self._levelled()

    def away(self) -> None:
        """Out of sight: its clause is closed, or its panel does not stand now."""
        self.hide()
        self._levelled()

    def _levelled(self) -> None:
        now = self.isVisible()
        if now != self._open:
            self._open = now
            by = self.door.set_by(SELF, W.SHOW) or W.HAND
            tell(Event(W.OPENED if now else W.CLOSED, self.name, by), self)

    def keyPressEvent(self, event) -> None:  # noqa: N802 - Qt override
        if event.key() == Qt.Key.Key_Escape and not event.modifiers():
            self.cancelled.emit()
            return
        super().keyPressEvent(event)

    # ---- its look
    def _dress(self, scheme: str) -> None:
        c, thin, thick = D.COLOURS[scheme], D.BORDER["thin"], D.BORDER["thick"]
        pad = f"padding: {D.SPACE[0]}px {D.SPACE[1]}px"
        here = "#clause-slot, #clause-choice, #clause-plain, #clause-accept"
        self.setStyleSheet(
            f"#{NAME} {{ background: {c['surface-raised']}; border: {thin}px solid {c['border']}; "
            f"border-radius: {D.RADII['large']}px; }}"
            f"#clause-palette {{ background: {c['surface-raised']}; }}"
            f"QScrollArea {{ background: {c['surface-raised']}; }}"
            f"#clause-title, #clause-part {{ color: {c['title']}; font-weight: bold; }}"
            f"#clause-note {{ color: {c['text-dim']}; }}"
            f"{here} {{ background: transparent; color: {c['text']}; {pad}; text-align: left; "
            f"border: {thick}px solid {c['control-edge']}; "
            f"border-radius: {D.RADII['xlarge']}px; }}"
            "#clause-slot:hover, #clause-choice:hover, #clause-plain:hover "
            f"{{ background: {c['hover']}; }}"
            f'#clause-choice[state="above"] {{ border-color: {c["accent"]}; }}'
            f'#clause-choice[state="on"], #clause-accept {{ background: {c["accent"]}; '
            f"color: {c['surface']}; border-color: {c['accent']}; }}"
            f'#clause-slot[state="on"] {{ background: {c["accent-soft"]}; }}'
            f'#clause-slot[selected="true"] {{ border-color: {c["accent"]}; }}'
            f"#clause-accept:focus, #clause-plain:focus, #clause-slot:focus, "
            f"#clause-choice:focus {{ border-color: {c['title']}; }}"
        )


def parted(words: str, most: int = WORDS_MOST) -> str:
    """Words in several lines, parted where they say several things."""
    lines: list[str] = []
    for bit in words.split(" · ") if words else ():
        longer = f"{lines[-1]} · {bit}" if lines else bit
        if lines and len(longer) <= most:
            lines[-1] = longer
        else:
            lines.append(bit)
    return "\n".join(lines)


__all__ = ["ClauseCard"]
