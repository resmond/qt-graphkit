"""The speaking box itself (unit 6 of the live reviews; D101 to D108): what is said beside what it
is said of, with the question that is asked and the answers that are offered. The guide's display
has one (``GuideDisplay.speaking_box``), for an agent's own guiding and for a guide script alike.

- **While a voice leads a guide script** it shows the voice's own words, which glide along with it
  (``speak``), under the voice's name and a mark that moves with how loud it is.
- **Its form is the person's choice:** full, or shrunk to a face and a few bars that move with the
  voice (``shrunk``; the rule when it may be is ``graphkit_core.speaking_box.forms``). What the
  small form shows is a person's setting (``small_shows``).
- **It is dragged by the person** (``grabs``, ``drags``, ``drops``: whoever leads it says what
  that does), and Ctrl + right-click asks for its settings (``asks``), as on all that floats.
  Dragging is carried over as built: it has not been reviewed yet.

It only draws and says what the person did. Where it stands, its line and its labels are led by
``widgets.box_leader`` while a script leads; an agent's own guiding places it by the display's
older rules.
"""

from __future__ import annotations

import html as html_
import math
import re
import time
from collections.abc import Callable, Sequence

from graphkit_core.floating import DRAGS, LEFT, MOVE, OPTIONS, RIGHT, press
from graphkit_core.mwidget import design as D
from graphkit_core.options.entries import Entry
from graphkit_core.sequence.telling import EXPLAIN
from graphkit_core.speaking_box import notes as N
from graphkit_core.speaking_box import offers as O
from graphkit_core.speaking_box.forms import BOTH, NEXT, ONLY_BARS, ONLY_FACE, SIZE, may_shrink
from graphkit_core.speaking_box.notes import width as notes_width
from graphkit_core.speaking_box.settings import MENU, MENU_TIP
from graphkit_core.talk import STOP_READING

from qt_graphkit._qt import Qt, QtCore, QtGui, QtWidgets
from qt_graphkit.widgets.look import scheme_at
from qt_graphkit.widgets.markdown import markdown_html
from qt_graphkit.widgets.script_notes import ScriptNotes
from qt_graphkit.widgets.sequence import blend
from qt_graphkit.widgets.spoken import BRIGHTER, Page
from qt_graphkit.widgets.voice_mark import AvatarFace, VoiceBars, VoiceMark

# design's agent role (D69): not the selection's colour, so the guide is never taken for one
ACCENT = D.colour("dark", "agent")
MARGIN = 10  # px between the guide's parts, and to the window's edge
BOX_WIDTH = 24  # em, at most
MARK = 1.5  # the voice's mark, against the height of its name
SMALL = (2.1, 0.67)  # em: the bars of the box in its small form
FACE, PLUS = 1.07, 1.35  # there, against the text: the face, and the button that opens it again
SPOKEN = 1.15  # the voice's words, against the box's text
TALLEST = 0.5  # of the window: how high they stand at most; longer ones scroll along
BOX_WIDEST = 38  # em: for a long piece of code, before it is broken
DEAF_MS = 400  # a new box's choices take no click for so long: a double click is one answer


class Part(QtWidgets.QFrame):
    """A part the person can click; its clicks go no further (they are not the window's)."""

    def __init__(self, window: QtWidgets.QWidget, name: str) -> None:
        super().__init__(window)
        self.setObjectName(name)
        self.setAttribute(Qt.WidgetAttribute.WA_NoMousePropagation)
        self.setAutoFillBackground(True)
        self.setStyleSheet(
            f"QFrame#{name} {{ background: palette(window); border: 2px solid {ACCENT};"
            " border-radius: 8px; }"
        )
        self.hide()


def _clear(row: QtWidgets.QLayout) -> None:
    while row.count():
        w = row.takeAt(0).widget()
        if w is not None:
            w.hide()
            w.deleteLater()


class SpeakingBox(Part):
    """What the agent says (Markdown), beside what it points at, with the question it asks and the
    answers it offers. ``more`` reads the rest aloud, while there is one (``offer_more``). A choice
    pressed within ``deaf_ms`` of the callout's appearing is no answer: it was the second click of a
    double click on the last one, or meant for what was there before."""

    deaf_ms = DEAF_MS

    def __init__(self, window: QtWidgets.QWidget) -> None:
        super().__init__(window, "guide-callout")
        self.answer: Callable[[str, str], None] | None = None
        self.look = D.PATH_LOOKS[D.PATH_LOOK]
        # whether another window shows the question, and has the way to go on (D103)
        self.elsewhere: Callable[[], bool] = lambda: False
        self.formed: Callable[[], None] = lambda: None  # told: the person chose the other form
        self.shrunk = False  # the person's choice; ``small``: how it is now
        self.small = self._travels = False
        self._small_shows = BOTH  # as the person set it (D107)
        self.asks: Callable[[], None] = lambda: None  # told: they ask for its settings (D106)
        # the person drags it: whether it can be now, to where, and that they let go
        self.grabs: Callable[[], bool] = lambda: False
        self.drags: Callable[[QtCore.QPoint], None] = lambda _to: None
        self.drops: Callable[[], None] = lambda: None
        self._drag: tuple[QtCore.QPoint, QtCore.QPoint] | None = None  # the mouse, the box
        self._dragging = False
        self._offers: tuple[str, ...] = ()
        self._replies = False
        self.has_options = False
        # its menu ("⋯"): whether there is one now, and told that they ask for it, at this button
        self.has_menu = False
        self.menus: Callable[[QtWidgets.QWidget], None] = lambda _at: None
        self.markdown = ""  # as the agent wrote it
        self._appeared = 0.0
        self._early = False  # the last press on a choice came too soon
        self.text = QtWidgets.QLabel()
        self.text.setTextFormat(Qt.TextFormat.RichText)  # only what ``markdown_html`` lets through
        self.text.setTextInteractionFlags(Qt.TextInteractionFlag.NoTextInteraction)
        self.text.setWordWrap(True)
        self.voice = QtWidgets.QWidget()  # who speaks: the mark and the name (D102)
        self.mark, self.name = VoiceMark(), QtWidgets.QLabel()
        self.name.setTextFormat(Qt.TextFormat.PlainText)
        who = QtWidgets.QHBoxLayout(self.voice)
        who.setContentsMargins(0, 0, 0, 0)
        who.setSpacing(D.SPACE[1])
        who.addWidget(self.mark)
        who.addWidget(self.name, 1)
        self.shrink, self.grow = QtWidgets.QToolButton(), QtWidgets.QToolButton()
        self.grow.setObjectName("guide-grow")
        for button, sign, says in (
            (self.shrink, "\u2013", "Shrink it: the words stay in the presenter's window"),
            (self.grow, "+", "Show the words here again"),
        ):
            button.setText(sign)
            button.setToolTip(says)
            button.setAccessibleName(says)
            button.setAutoRaise(True)
            button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            button.clicked.connect(self._other_form)
        # one in each place the box may be worked from: beside its name, in its small form, and
        # in its last row where no voice speaks and the name is not there
        self.dots = tuple(self._dots() for _ in range(3))
        who.addWidget(self.dots[0])
        who.addWidget(self.shrink)
        self.voice.hide()
        self.pill = QtWidgets.QWidget()  # all there is of it in the small form (D103)
        self.face, self.bars = AvatarFace(), VoiceBars()
        moves = QtWidgets.QHBoxLayout(self.pill)
        moves.setContentsMargins(0, 0, 0, 0)
        moves.setSpacing(D.SPACE[2])  # the same on both sides of the bars
        moves.addWidget(self.face)
        moves.addWidget(self.bars)
        moves.addWidget(self.grow)
        moves.addWidget(self.dots[1])
        self.pill.hide()
        self.words = Page()  # the voice's own, in place of the text (D101)
        self.words.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.words.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.words.hide()
        self.speaks, self._reads = "", False  # they, and whether they are still being read
        self.line = QtWidgets.QFrame()
        self.line.setObjectName("guide-line")
        self.line.setFixedHeight(1)
        self.line.setStyleSheet("QFrame#guide-line { background: palette(mid); border: none; }")
        self.question = QtWidgets.QLabel()  # apart from what explains it
        self.question.setTextFormat(Qt.TextFormat.RichText)
        self.question.setTextInteractionFlags(Qt.TextInteractionFlag.NoTextInteraction)
        self.question.setWordWrap(True)
        self.asked = ""  # the question as the agent wrote it
        # the answer to it is typed here, where the question stands here and a host keeps answers
        # (``speaking_box.notes``); told: this answer is kept
        self.notes = ScriptNotes()
        self.notes.hide()
        self.takes_notes = False
        self.noted: Callable[[str], None] = lambda _text: None
        self.resized: Callable[[], None] = lambda: None  # told: it is another size, by itself
        self.notes.kept.connect(lambda text: self._kept(text.strip()))
        self.notes.done.connect(self._entered)
        self.notes.folded = self._notes_folded
        self.notes.textChanged.connect(self._word_go_on)
        # an offered answer was chosen (``speaking_box.offers``); told: it is kept, with the
        # comment typed to it (""). ``chosen``: the one that counts for the question asked now,
        # ``marks``: told that it is another. ``_comments``: the one that what is typed goes with
        self.chose: Callable[[str, str], None] = lambda _chosen, _comment: None
        self.chosen = ""
        self.marks: Callable[[], None] = lambda: None
        self._comments = ""
        # the pencil beside the offered answers is on: a comment goes with the one clicked next
        self.refines = False
        # told: the person types an answer here (True), or is done with it (False)
        self.attends: Callable[[bool], None] = lambda _on: None
        self._attended = False
        self.options = QtWidgets.QPushButton("Options")  # they fold out of the box (D105)
        self.options.setCheckable(True)
        self.options.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.options.hide()
        self.more = QtWidgets.QPushButton()
        self.more.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.more.hide()
        # a repeat left something out of the step, and the person may ask for it (``telling``)
        self.again = QtWidgets.QPushButton(EXPLAIN)
        self.again.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.again.setToolTip("Say this step once more, with what a first pass explains")
        self.again.hide()
        self._again = False
        self.said = QtWidgets.QLabel()
        self.said.setTextFormat(Qt.TextFormat.PlainText)
        self.said.setWordWrap(True)
        self.said.setEnabled(False)  # greyed: it is over
        self.reply = QtWidgets.QLineEdit()
        self.reply.setPlaceholderText("Type an answer, then Enter")
        self.reply.setObjectName("guide-reply")
        self.reply.returnPressed.connect(self._replied)
        self.aloud = QtWidgets.QLabel()  # what may be said instead of a button (D54)
        self.aloud.setTextFormat(Qt.TextFormat.PlainText)
        self.aloud.setForegroundRole(QtGui.QPalette.ColorRole.PlaceholderText)  # only a hint
        self.aloud.hide()
        self.buttons: dict[str, QtWidgets.QPushButton] = {}
        self.row = QtWidgets.QHBoxLayout()
        self.box = QtWidgets.QVBoxLayout(self)
        self.box.setContentsMargins(12, 10, 12, 10)
        for part in (
            self.pill,
            self.voice,
            self.text,
            self.words,
            self.line,
            self.question,
            self.notes,
            self.said,
            self.reply,
        ):
            self.box.addWidget(part)
        last = QtWidgets.QHBoxLayout()
        last.addWidget(self.dots[2])
        last.addWidget(self.options)
        last.addWidget(self.more)
        last.addWidget(self.again)
        last.addLayout(self.row, 1)
        self.box.addLayout(last)
        self.box.addWidget(self.aloud, 0, Qt.AlignmentFlag.AlignRight)
        self.last = last

    def _dots(self) -> QtWidgets.QToolButton:
        b = QtWidgets.QToolButton()
        b.setObjectName("guide-dots")
        b.setText(MENU)
        b.setToolTip(MENU_TIP)
        b.setAccessibleName(MENU_TIP)
        b.setAutoRaise(True)
        b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        b.clicked.connect(lambda _=False: self.menus(b))
        b.hide()
        return b

    def say(
        self,
        text: str,
        choices: Sequence[str],
        reply: bool,
        answer: Callable[[str, str], None] | None,
        question: str = "",
    ) -> None:
        self.answer = answer
        self._offers, self._replies = tuple(choices), reply
        self._appeared = time.monotonic()
        another = question != self.asked  # question: the pencil is off again
        if another:
            self._comments, self.refines = "", False
        self.markdown, self.asked, self.speaks = text, question, ""
        if another:
            self.marks()
        self.words.spoken.out()
        self.said.clear()
        self.said.hide()
        self.reply.clear()
        _clear(self.row)
        self.buttons = {}
        if choices:
            self.row.addStretch(1)
        for choice in choices:
            b = QtWidgets.QPushButton(choice.replace("&", "&&"))
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            b.setEnabled(answer is not None)  # on its way it takes no answer yet, and shows it
            b.pressed.connect(self._choice_pressed)
            b.clicked.connect(lambda _=False, c=choice: self._chosen(c))
            self.row.addWidget(b)
            b.show()  # now: in a callout that is on the screen it has no size else
            self.buttons[choice] = b
        self.fit()

    @property
    def offers(self) -> tuple[str, ...]:
        """The choices it offers now."""
        return self._offers

    # ---- its form (D103) -----------------------------------------------------------------------
    def _other_form(self) -> None:
        self.shrunk = not self.shrunk
        self.fit()
        self.formed()

    def travel(self, on: bool) -> None:
        """It only goes to press something: small, with nothing to read."""
        if on != self._travels:
            self._travels = on
            self.fit()

    def small_shows(self, shows: str) -> bool:
        """What the small form shows (``forms.SHOWN``); whether it is small now and changed."""
        if shows == self._small_shows:
            return False
        self._small_shows = shows
        self.fit()
        return self.small

    # ---- dragged by the person (D107) ----------------------------------------------------------
    def mousePressEvent(self, event) -> None:  # noqa: N802 - Qt override
        mods = event.modifiers()
        held = Qt.KeyboardModifier
        names = {Qt.MouseButton.LeftButton: LEFT, Qt.MouseButton.RightButton: RIGHT}
        what = press(
            names.get(event.button(), ""),
            bool(mods & held.ControlModifier),
            bool(mods & held.AltModifier),
            bool(mods & held.ShiftModifier),
        )
        if what == OPTIONS:
            self.asks()
        elif what == MOVE and self.grabs():
            self._drag = event.globalPosition().toPoint(), self.pos()
        event.accept()

    def mouseMoveEvent(self, event) -> None:  # noqa: N802 - Qt override
        if self._drag is None or not event.buttons() & Qt.MouseButton.LeftButton:
            return
        began, was = self._drag
        way = event.globalPosition().toPoint() - began
        if not self._dragging and way.manhattanLength() >= DRAGS:
            self._dragging = True
            self.setCursor(Qt.CursorShape.SizeAllCursor)
        if self._dragging:
            self.drags(was + way)

    def mouseReleaseEvent(self, _event) -> None:  # noqa: N802 - Qt override
        if self._drag is not None:
            self._drag, self._dragging = None, False
            self.unsetCursor()
            self.drops()

    def dress(self, led: bool) -> None:
        """Its ground has a little of the voice's colour while a script leads."""
        palette = QtGui.QPalette(self.parentWidget().palette())
        role = QtGui.QPalette.ColorRole.Window
        if led:
            palette.setColor(role, blend(palette.color(role), self.mark.colour(), self.look.box))
        if palette.color(role) != self.palette().color(role):
            self.setPalette(palette)
            if self.speaks:
                self.fit()

    @property
    def reads(self) -> bool:
        """The voice's own words are in it, and are still being read."""
        return self._reads

    @property
    def explains(self) -> bool:
        """There is nothing in it to choose but to go on, and a script leads elsewhere: so the
        question stands there, and here is only what explains it."""
        only = set(self._offers) <= {NEXT} and not self._replies
        return only and bool(self.markdown or self.speaks) and self.elsewhere()

    def speak(self, said: str, reads: bool, who: str = "") -> bool:
        """Show the voice's own words instead of the text ("": the text), in amber until they were
        read, under the name of ``who`` speaks; whether the size may have changed."""
        who = who or self.name.text()
        if (said, reads, who) == (self.speaks, self._reads, self.name.text()):
            return False
        other, self.speaks, self._reads = said != self.speaks, said, reads
        self.name.setText(who)
        if other:
            self.fit()
        else:
            self._write()
        return other

    def _write(self) -> None:
        c, plain = D.COLOURS[scheme_at()], self.palette().windowText().color()
        amber, title = QtGui.QColor(c["agent"]), QtGui.QColor(c["title"])
        colour = amber if self._reads else plain
        said = html_.escape(self.speaks)
        self.words.show_html(f'<p style="margin:0;color:{colour.name()}">{said}</p>', self.speaks)
        self.words.spoken.read(self.speaks, colour, blend(amber, title, BRIGHTER))

    def offer_more(self, now: str) -> bool:
        """The rest can be read aloud, or stopped (``Talk.more_now``); whether that changed."""
        words = "" if not now else "Stop (Space)" if now == STOP_READING else "More (Space)"
        if words == self.more.text():
            return False
        self.more.setText(words)
        self.more.setToolTip("" if now == STOP_READING else "Read the rest aloud")
        self.fit()
        return True

    # ---- the answer box ------------------------------------------------------------------------
    @property
    def notes_on(self) -> bool:
        """The answer is typed here: a host keeps answers, and the question stands here."""
        return self.takes_notes and bool(self.asked) and not self.explains and not self.small

    def show_note(self, text: str, chosen: str = "") -> None:
        """The answer that is kept for the question asked now ("": none), and the offered answer
        it chose ("": it was typed)."""
        self._comments, self.refines = "", False
        self.notes.show_text(text)
        self.chosen = chosen
        self.marks()

    def _mark(self, chosen: str) -> None:
        if chosen != self.chosen:
            self.chosen = chosen
            self.marks()

    def refine(self, on: bool) -> None:
        """The person turned the pencil beside the offered answers on, or off."""
        self.refines = on
        self.marks()

    @property
    def saves(self) -> bool:
        """Something is typed in the answer box that is not kept: the button that goes on keeps
        it first (``speaking_box.notes``)."""
        return self.notes_on and N.saves(self.notes.toPlainText(), self.notes.saved)

    def _word_go_on(self) -> None:
        """The button that goes on reads Save while it would keep an answer first."""
        if (b := self.buttons.get(NEXT)) is not None:
            typed = self.notes.toPlainText() if self.notes_on else ""
            says = N.button(NEXT, typed, self.notes.saved)
            if says != b.text():
                b.setText(says)
                b.setToolTip(N.SAVE_TIP if says == N.SAVE else "")

    def _kept(self, text: str) -> None:
        """A note is kept: by itself, or as the comment to the offered answer that was chosen."""
        if self._comments:
            self.chose(self._comments, text)
        else:
            self._mark("")  # a typed answer counts now
            self.noted(text)

    def _entered(self) -> None:
        """Enter, or the button while it reads Save: the answer is kept and the answer box put
        away, and it goes on where the box offers that (``speaking_box.notes``)."""
        if N.goes_on(self._offers, NEXT) and self.answer is not None:
            self._answered("choice", NEXT)

    def keep_typed(self) -> bool:
        """What is typed and not kept is kept now, for a host that does so before the question
        goes. False: there was nothing."""
        if not (text := self.unkept()):
            return False
        self._kept(text)
        return True

    @property
    def deaf(self) -> bool:
        """It appeared so shortly ago that a click on a choice or an offered answer is no answer
        yet: the second click of a double click on the step before."""
        return (time.monotonic() - self._appeared) * 1000 < self.deaf_ms

    def choose(self, entry: Entry) -> None:
        """The person clicked an answer that the step offers."""
        if not self.deaf:
            self.take(entry)

    def take(self, entry: Entry, comment: bool | None = None) -> None:
        """An answer that the step offers is the person's: it is kept. It goes on where the box
        offers that; with a ``comment`` (left out: as the pencil says) the step stays, the
        answer box is put in use, and what is typed there is kept with the answer."""
        comment = self.refines if comment is None else comment
        self._comments = entry.says if comment else ""
        self._mark(entry.says)
        self.chose(entry.says, "")
        if comment:
            if self.notes_on:
                self.notes.take_up()
        elif O.goes_on(False, self._offers) and self.answer is not None:
            self._answered("choice", NEXT)

    def unkept(self) -> str:
        """What is typed in the answer box now and differs from what is kept, for a host that
        keeps it before the question goes ("": nothing)."""
        text = self.notes.toPlainText().strip()
        return text if text != self.notes.saved else ""

    def _notes_folded(self) -> None:
        self._word_go_on()
        if self.notes.typing != self._attended:  # first: what follows may depend on it
            self._attended = self.notes.typing
            self.attends(self._attended)
        if self.isVisible():
            self.fit()
            self.resized()

    def offer_again(self, on: bool) -> bool:
        """What it says left out what only a first pass says, and that can be asked for again
        (``sequence.telling``); whether that changed."""
        if on == self._again:
            return False
        self._again = on
        self.fit()
        return True

    def offer_aloud(self, hint: str) -> bool:
        """What the person may say instead; whether that changed."""
        if hint == self.aloud.text():
            return False
        self.aloud.setText(hint)
        self.fit()
        return True

    def settle(self, said: str) -> None:
        """The question is answered: its controls go, the text stays until the next step. With
        nothing ``said`` (a press, a verdict) it all goes: what it spoke about is done."""
        self.answer = None
        self._offers, self._replies = (), False
        _clear(self.row)
        self.buttons = {}
        self.said.setText(f"You: {said}" if said else "")
        self.fit()
        if not said:
            self.hide()

    def fit(self) -> None:
        """Its parts and its size, for what it holds and the form it has now."""
        self.ensurePolished()
        may = may_shrink(bool(self.speaks), self._offers, self._replies)
        # given to each part: a new button else starts with the desktop's size for buttons
        parts = (self.text, self.question, self.said, self.reply, self.more, self.again, self.aloud)
        self.options.setFont(self.font())
        self.options.setVisible(self.has_options and not (self._travels or self.shrunk and may))
        for part in (*parts, self.shrink, *self.dots):
            part.setFont(self.font())
        for part in self.buttons.values():
            part.setFont(self.font())
        small = self.small = self._travels or (self.shrunk and may)
        if (b := self.buttons.get(NEXT)) is not None and self.notes_on:
            wide = b.fontMetrics().horizontalAdvance  # as wide for either word: nothing moves
            room = b.sizeHint().width() - wide(b.text())
            b.setMinimumWidth(room + max(wide(NEXT), wide(N.SAVE)))
            self._word_go_on()
        asks = bool(self.asked) and not self.explains
        self.pill.setVisible(small)
        self.grow.setVisible(not self._travels)
        self.shrink.setVisible(may)
        self.text.setVisible(bool(self.markdown) and not self.speaks and not small)
        self.words.setVisible(bool(self.speaks) and not small)
        self.voice.setVisible(bool(self.speaks) and not small)
        self.question.setVisible(asks and not small)
        self.line.setVisible(asks and bool(self.markdown or self.speaks) and not small)
        self.said.setVisible(bool(self.said.text()) and not small)
        self.reply.setVisible(self._replies and not small)
        self.notes.setFont(self.font())
        self.notes.fit()
        self.notes.setVisible(self.takes_notes and asks and not small)
        self.more.setVisible(bool(self.more.text()) and not small)
        self.again.setVisible(self._again and not small)
        for dots in self.dots[:2]:  # beside the name, and in the small form: with their rows
            dots.setVisible(self.has_menu)
        self.dots[2].setVisible(self.has_menu and not self.speaks and not small)
        self.aloud.setVisible(bool(self.aloud.text()) and not small)
        for part in self.buttons.values():  # small, the way to go on stays where it is the only one
            part.setVisible(not small or not (self._travels or self.elsewhere()))
        em = self.fontMetrics().height()
        self.face.setVisible(self._small_shows != ONLY_BARS)
        self.bars.setVisible(self._small_shows != ONLY_FACE)
        own, em = em, em * SIZE
        self.bars.setFixedSize(round(SMALL[0] * em), round(SMALL[1] * em))
        self.face.setFixedSize(round(FACE * em), round(FACE * em))
        bold = QtGui.QFont(self.font())
        bold.setBold(True)
        bold.setPointSizeF(QtGui.QFontInfo(bold).pointSizeF() * SIZE)
        self.grow.setFont(bold)
        self.grow.setFixedSize(round(PLUS * em), round(PLUS * em))
        em = own
        c = D.COLOURS[scheme_at()]
        self.grow.setStyleSheet(  # it looks like the button that it is (D105)
            f"#guide-grow {{ background: {c['surface-raised']}; color: {c['title']}; "
            f"border: {D.BORDER['thin']}px solid {c['control-edge']}; "
            f"border-radius: {D.RADII['small']}px; }}"
            f"#guide-grow:hover {{ background: {c['hover']}; }}"
        )
        self.dots[1].setFont(bold)  # in the small form it is a button like the plus beside it
        self.dots[1].setFixedSize(round(PLUS * em), round(PLUS * em))
        self.dots[1].setStyleSheet(self.grow.styleSheet().replace("guide-grow", "guide-dots"))
        html, longest = markdown_html(self.markdown, self.font())
        self.text.setText(html)
        bold = QtGui.QFont(self.font())
        bold.setBold(True)
        html, wide = markdown_html(self.asked, bold)
        self.question.setText(html)
        longest = max(longest, wide)
        em = self.fontMetrics().horizontalAdvance("M")
        # code is easier to read on one line: the callout is wider for a long piece of it
        pieces = re.findall(r"`([^`\n]+)`", f"{self.markdown}\n{self.asked}")
        code = max((self.fontMetrics().horizontalAdvance(p) for p in pieces), default=0) * 1.2
        widest = min(max(BOX_WIDTH * em, round(code) + 7 * em), BOX_WIDEST * em)
        typing = self.notes.typing and self.notes.isVisible()
        widest = round(notes_width(widest, typing))  # an answer that is typed has more room
        width = min(widest, self.parentWidget().width() - 2 * MARGIN)
        sides = self.box.contentsMargins()
        inner = width - sides.left() - sides.right() - 2 * self.frameWidth()
        said = self.fontMetrics().horizontalAdvance(self.said.text())
        longest = max(longest, said)
        for label in (
            self.text,
            self.question,
            self.said,
        ):  # a wrapped label needs its width to know its height
            label.setMinimumSize(0, 0)  # else the last text's height is the least it answers
            label.setFixedWidth(min(inner, max(longest + 8, 10 * em)))
            label.setFixedHeight(max(label.heightForWidth(label.width()), 0))
        self.notes.setFixedWidth(inner if typing else self.question.width())
        if self.speaks:
            self._fit_words(inner)
        self.last.invalidate()
        self.row.invalidate()  # its buttons came or went: the old size is kept otherwise
        self.box.invalidate()
        self.box.activate()
        self.resize(self.sizeHint())

    def _fit_words(self, wide: int) -> None:
        font = QtGui.QFont(self.font())
        font.setPointSizeF(QtGui.QFontInfo(font).pointSizeF() * SPOKEN)
        self.words.setFont(font)
        bold = QtGui.QFont(self.font())
        bold.setBold(True)
        self.name.setFont(bold)
        palette = QtGui.QPalette(self.palette())
        palette.setColor(QtGui.QPalette.ColorRole.WindowText, self.mark.colour())
        self.name.setPalette(palette)
        side = round(MARK * self.name.fontMetrics().height())
        self.mark.setFixedSize(side, side)
        self.voice.setFixedHeight(side)  # else its layout says so only later
        palette = QtGui.QPalette(self.palette())
        palette.setColor(QtGui.QPalette.ColorRole.Base, palette.window().color())
        self.words.setPalette(palette)
        self._write()
        self.words.setFixedWidth(wide)
        self.words.document().setTextWidth(wide)
        high = math.ceil(self.words.document().size().height())
        self.words.setFixedHeight(min(high, round(TALLEST * self.parentWidget().height())))

    def _choice_pressed(self) -> None:
        self._early = (time.monotonic() - self._appeared) * 1000 < self.deaf_ms

    def _chosen(self, choice: str) -> None:
        if self._early:  # when it was pressed counts, not when it was let go
            return
        if choice == NEXT and self.saves:  # it reads Save: the note is kept, and it goes on
            self.notes.keep()
            return
        self._answered("choice", choice)

    def _answered(self, kind: str, value: str) -> None:
        if self.answer is not None:
            self.answer(kind, value)

    def _replied(self) -> None:
        if text := self.reply.text().strip():
            self._answered("reply", text)


__all__ = ["ACCENT", "MARGIN", "Part", "SpeakingBox"]
