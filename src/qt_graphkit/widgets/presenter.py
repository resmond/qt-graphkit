"""The presenter's window (D49, proposed): a window of its own for the second screen. It shows the
scriptpath-control (D97) of what is on the main window, the present step large with its words, what
comes next, the words of the voice, the time, and what was last pressed. Its moves are the
sequence's own, so the main window follows, and the other way round.

It is private: a top-level window, in no picture of the main window and with no target a guide can
point at. It has no button for a verdict; it says that one is awaited and which one came.

A host gives the sequence (``find``), the voice's words (``aloud``) and says when to look again
(``follow``). What to say is ``graphkit_core.sequence``.

**Answers** (2026-12-19): when the host's ``asks()`` names a question for the present step, a box
under the words takes the person's answer (Enter keeps it, Shift+Enter starts a new line) and
``answered(key, text)`` is emitted; ``answer_for(key)`` fills the box with the last one kept. What
was typed is kept without Enter too, when the person goes on or closes the window. The same answer
is kept once, however often Enter is pressed. Enter also takes the cursor out of
the box, so that the space bar goes on.

**The large button** saves what is typed and not saved yet, and goes on once it is (D100);
``Clear comment`` empties the box, and takes a kept answer back (``answered(key, "")``).

**While the voice reads** (D98) its own words stand large, and the ones around the
word that is heard stand out (D99).

**One thing is amber** (D96), in the guide's own colour: the words while they are read
aloud, then what the person is to do. The rule is
``graphkit_core.sequence.presenting.attention``; here it is drawn.
"""

from __future__ import annotations

import html
import time
from collections.abc import Callable

from graphkit_core.mwidget import design as D
from graphkit_core.sequence import Notes, Presenting, Track
from graphkit_core.sequence.presenting import (
    ANSWER,
    CLEAR,
    DO,
    GO_ON,
    GO_ON_LEVEL,
    NOWHERE,
    RISES,
    RISES_SLOWLY,
    TYPING,
    WORDS,
    attention,
    go_on_says,
    read_along,
    voice_head,
)
from graphkit_core.talk import Aloud
from graphkit_core.talk.controls import SAYING, SILENT

from qt_graphkit._qt import Qt, QtCore, QtGui, QtWidgets, Signal
from qt_graphkit.widgets.guide import markdown_html
from qt_graphkit.widgets.look import scheme_at
from qt_graphkit.widgets.scriptpath import LookChoice, ScriptpathControl, ground
from qt_graphkit.widgets.sequence import blend
from qt_graphkit.widgets.spoken import SpokenWords

EMPTY = (
    "Nothing is being shown yet",
    "This window is for you, on your second screen. During a review in the main window it shows "
    "the steps, the words and what comes next, and its buttons move the review. Nothing that is "
    "here is ever drawn on the main window.",
)
LARGER = 1.25  # the words of the present step, beside the rest of the window
GOES_ON = 1.5  # the button that goes on
FADES = 0.2  # s for its amber to go
SAVES = 1.15  # the same one while it saves: it has more to say
ROOM = (56, 42)  # em: the window's size, until the person gives it another
LINES = 4  # of the words, at least
BEAT_MS = 16  # between looks at which word is said
BRIGHTER = 0.75  # the word that is said: how far from amber to the strongest text
NO_LIMIT = 16777215  # Qt's own largest size


def _html(text: str, font: QtGui.QFont) -> str:
    """Markdown from a file or an agent as a piece of a page: no HTML, links or pictures of its."""
    page, _ = markdown_html(text, font)
    body = page.partition("<body")[2].partition(">")[2].rpartition("</body>")[0]
    return body.replace("margin-top:12px", "margin-top:0px", 1).strip()  # close to its heading


class Page(QtWidgets.QTextBrowser):
    """Text to read: nothing is opened or fetched, and the keys stay the strip's."""

    def __init__(self) -> None:
        super().__init__()
        self.setOpenLinks(False)
        self.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.viewport().setAutoFillBackground(False)
        self._shown = self._of = ""
        self.spoken = SpokenWords(self)

    def loadResource(self, _kind, _name):  # noqa: N802 - Qt override
        return None

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt override
        super().paintEvent(event)
        self.spoken.paint()

    def show_html(self, page: str, of: str = "") -> None:
        """Another page starts at its top; the same one stays where it was scrolled to, also in
        other colours (``of``: what it is about, when that did not change)."""
        if page != self._shown:
            bar = self.verticalScrollBar()
            at = bar.value() if of and of == self._of else 0
            if of != self._of:  # else the last words go out in the new colours
                self.spoken.out()
            self._shown, self._of = page, of
            self.document().setDocumentMargin(3)  # its words begin where the heading above does
            self.setHtml(page)
            bar.setValue(at)


KEPT = "Saved. The space bar goes on."
CHANGED = "Not saved yet: Enter saves it, and so does going on"
CLEARED = "Cleared: the answer you had saved no longer counts."
STAYS = f"Your saved answer still counts. “{CLEAR}” takes it back."


class AnswerBox(QtWidgets.QPlainTextEdit):
    """Enter keeps the answer, Shift+Enter starts a new line."""

    kept = Signal(str)

    def keyPressEvent(self, event) -> None:  # noqa: N802 - Qt override
        enter = event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter)
        if enter and not event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
            self.kept.emit(self.toPlainText())
            return
        super().keyPressEvent(event)


class GlowButton(QtWidgets.QPushButton):
    """A button that turns amber as far as it is told to, in the time it is told to take."""

    def __init__(self) -> None:
        super().__init__()
        self.level = self.aim = 0.0
        self._until = 0.0  # when it is there
        self._moves = QtCore.QVariantAnimation(self)
        self._moves.setEasingCurve(QtCore.QEasingCurve.Type.InOutSine)
        self._moves.valueChanged.connect(self._at)

    def glow(self, aim: float, seconds: float) -> None:
        """Told again on the way there, it only ever gets quicker."""
        until = time.monotonic() + seconds
        if aim == self.aim and (self.level == aim or until >= self._until):
            return
        self.aim, self._until = aim, until
        self._moves.stop()
        self._moves.setDuration(round(1000 * seconds))
        self._moves.setStartValue(self.level)
        self._moves.setEndValue(float(aim))
        self._moves.start()

    def _at(self, level: float) -> None:
        self.level = level
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt override
        super().paintEvent(event)
        if not self.level:
            return
        scheme = scheme_at()
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        amber = QtGui.QColor(D.colour(scheme, "agent"))
        amber.setAlphaF(self.level)
        p.setBrush(amber)
        p.drawRoundedRect(self.rect(), D.RADII["small"], D.RADII["small"])
        p.setPen(QtGui.QColor(D.colour(scheme, "title")))
        p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self.text())


class PresenterWindow(QtWidgets.QWidget):
    closed = Signal()
    answered = Signal(str, str)  # (the host's key for the question, the answer)

    def __init__(
        self,
        find: Callable[[], Track | None],
        aloud: Callable[[], Aloud | None],
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        super().__init__(None, Qt.WindowType.Window)
        self.setObjectName("presenter-window")
        self.setWindowTitle("Presenter's window")
        self.find, self.aloud, self.clock = find, aloud, clock
        self.presenting = Presenting()
        self._of = ""  # the sequence the time belongs to
        self._told = ""
        # the present step's question: (a key, the question), or None (the host's)
        self.asks: Callable[[], tuple[str, str] | None] = lambda: None
        self.answer_for: Callable[[str], str] = lambda key: ""  # the last answer kept
        self._asked: tuple[str, str] | None = None
        self._kept = ""  # the answer to it that the host has
        self._typed = False  # the person did, at this question
        self.attention = NOWHERE  # what is amber
        self._voiced = False  # the last callout was read aloud
        self._font = QtGui.QFont(self.font())
        self._said = ""  # the voice's own words, when they are the ones shown large

        self.path = ScriptpathControl()
        self.strip, self.menu = self.path.strip, self.path.menu
        self.looks = LookChoice(self.path)  # until the settings have it (D99)
        self.title, self.time, self.again = self.path.title, self.path.time, self.path.again
        self.step = QtWidgets.QLabel()
        self.step.setTextFormat(Qt.TextFormat.PlainText)
        self.step.setWordWrap(True)
        self.step.setContentsMargins(3, 0, 3, 0)  # a large J reaches left of where it begins
        self.words, self.beside = Page(), Page()
        self.go_on = GlowButton()
        self.go_on.setObjectName("presenter-go-on")
        self.go_on.setAutoDefault(False)
        self.go_on.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.pressed = QtWidgets.QLabel()
        self.pressed.setTextFormat(Qt.TextFormat.PlainText)
        self.answer_part = QtWidgets.QWidget()
        self.question = QtWidgets.QLabel()
        self.question.setTextFormat(Qt.TextFormat.PlainText)
        self.question.setWordWrap(True)
        self.answer = AnswerBox()
        self.answer.setObjectName("presenter-answer")
        self.answer.setPlaceholderText("Your answer (Enter saves it, Shift+Enter: a new line)")
        self.answer.setTabChangesFocus(True)
        self.answer_state = QtWidgets.QLabel()
        self.answer_state.setTextFormat(Qt.TextFormat.PlainText)
        self.clear = QtWidgets.QPushButton(CLEAR)
        self.clear.setObjectName("presenter-clear")
        self.clear.setAutoDefault(False)
        self.clear.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        foot = QtWidgets.QHBoxLayout()
        foot.addWidget(self.answer_state, 1)
        foot.addWidget(self.clear)
        ask = QtWidgets.QVBoxLayout(self.answer_part)
        ask.setContentsMargins(0, 6, 0, 0)
        ask.setSpacing(4)
        ask.addWidget(self.question)
        ask.addWidget(self.answer)
        ask.addLayout(foot)
        self.answer_part.hide()
        left = QtWidgets.QVBoxLayout()
        left.addWidget(self.step)
        left.addWidget(self.words, 1)
        left.addWidget(self.go_on, 0, Qt.AlignmentFlag.AlignRight)
        body = QtWidgets.QHBoxLayout()
        body.setSpacing(28)
        body.addLayout(left, 5)
        body.addWidget(self.beside, 3)
        self.parts = QtWidgets.QWidget()
        inside = QtWidgets.QVBoxLayout(self.parts)
        inside.setContentsMargins(0, 0, 0, 0)
        inside.setSpacing(18)
        inside.addLayout(body, 1)
        inside.addWidget(self.answer_part)
        self.empty = QtWidgets.QLabel()
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty.setWordWrap(True)
        self.empty.setTextFormat(Qt.TextFormat.RichText)
        self.empty.setSizePolicy(  # its margins grow with the window: they must not hold it open
            QtWidgets.QSizePolicy.Policy.Ignored, QtWidgets.QSizePolicy.Policy.Preferred
        )
        self.pages = QtWidgets.QStackedWidget()
        self.pages.addWidget(self.empty)
        self.pages.addWidget(self.parts)
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(22, 14, 22, 12)
        layout.setSpacing(14)
        layout.addWidget(self.path)
        layout.addWidget(self.looks)
        layout.addWidget(self.pages, 1)
        layout.addWidget(self.pressed)

        self.again.clicked.connect(self._again)
        self.answer.kept.connect(self._entered)
        self.answer.textChanged.connect(self._answer_edited)
        self.strip.changed.connect(self._show)
        self.go_on.clicked.connect(self._press_go_on)
        self.clear.clicked.connect(self._clear)
        self._pause = QtCore.QTimer(self)
        self._pause.setSingleShot(True)
        self._pause.setInterval(round(1000 * TYPING))
        self._pause.timeout.connect(self._attend)
        self._beat = QtCore.QTimer(self)
        self._beat.setTimerType(Qt.TimerType.PreciseTimer)
        self._beat.setInterval(BEAT_MS)
        self._beat.timeout.connect(self._follow_voice)
        self._tick = QtCore.QTimer(self)
        self._tick.setInterval(1000)
        self._tick.timeout.connect(self._show_time)
        for keys, does in (
            ("F11", self.toggle_full_screen),
            ("Escape", self._leave_full_screen),
        ):
            QtGui.QShortcut(QtGui.QKeySequence(keys), self).activated.connect(does)
        self.setFocusProxy(self.strip)
        self._was_shown = False
        self.set_font(self.font())

    # ---- what is shown --------------------------------------------------------------------------
    def follow(self) -> None:
        """Look again at what the main window shows."""
        track = self.find()
        if track is not self.strip.track:
            self.strip.show_track(track)  # which says that it changed
        else:
            self.strip.refresh()

    def note_press(self, what: str) -> None:
        """What the person pressed in the main window just now."""
        self.presenting.press(what, self.clock())
        self._show_time()

    def tell(self, what: str) -> None:
        """Something the host has to say ("": no more)."""
        self._told = what
        self._show_time()

    def _show(self) -> None:
        track = self.strip.track
        self.pages.setCurrentWidget(self.empty if track is None else self.parts)
        if track is None:
            self._of = ""
            self.presenting.restart()
            self.title.setText("Presenter's window")
        else:
            strip, notes = track.strip(), track.notes()
            if strip.title != self._of:
                self._of = strip.title
                self.presenting.restart()
            self.presenting.step(strip.number, self.clock())
            self.title.setText(strip.title)
            self.step.setText(notes.title)
        self._show_question()
        self._attend()
        self._show_time()

    # ---- the one thing that has the attention ---------------------------------------------------
    def _attend(self) -> None:
        """Draw what is to be read and done, with the one thing amber that the eye belongs to."""
        track = self.strip.track
        if track is None:
            self.attention = NOWHERE
            return
        notes, strip = track.notes(), track.strip()
        unsaved = self._unsaved()
        said, can = go_on_says(strip, notes, unsaved)
        aloud = self.aloud()
        if aloud is not None:
            self._voiced = aloud.state != SILENT
        self._said = read_along(notes, aloud, self._voiced)
        self.attention = attention(
            notes,
            aloud,
            can,
            self._asked[1] if self._asked else "",
            typing=self._pause.isActive(),
            typed=self._typed,
            answered=bool(self.answer.toPlainText().strip()),
        )
        self.go_on.setText(said)
        self.go_on.setFont(self._sized(SAVES if unsaved else GOES_ON, bold=True))
        self.go_on.setEnabled(can)
        keeps = self.go_on.sizePolicy()  # its room stays, so that the words above do not move
        keeps.setRetainSizeWhenHidden(True)
        self.go_on.setSizePolicy(keeps)
        self.go_on.setVisible(bool(said))
        self.words.show_html(self._words_page(notes), f"{strip.at}|{notes.title}|{strip.ended}")
        self.beside.show_html(self._beside_page(notes), f"{strip.at}|{strip.ended}")
        self._light_words(aloud)
        scheme, on = scheme_at(), self.attention
        amber, asks = D.colour(scheme, "agent"), on == ANSWER or (on == DO and self._asked)
        palette = QtGui.QPalette(self.palette())
        if asks:
            palette.setColor(QtGui.QPalette.ColorRole.WindowText, QtGui.QColor(amber))
        self.question.setPalette(palette)
        edge = amber if on == ANSWER else D.colour(scheme, "control-edge")
        self._dress(
            self.answer,
            f"#presenter-answer {{ border: {D.BORDER['thick']}px solid {edge}; "
            f"border-radius: {D.RADII['medium']}px; }}",
        )
        self.clear.setEnabled(bool(self._kept or self.answer.toPlainText()))
        if on == GO_ON:  # what is typed and not saved: they only stopped, so it comes slowly
            self.go_on.glow(GO_ON_LEVEL, RISES_SLOWLY if unsaved else RISES)
        else:
            self.go_on.glow(0.0, FADES)

    def _light_words(self, aloud: Aloud | None) -> None:
        """While the voice reads the large words, those around the one it says stand out (D99)."""
        spoken, c = self.words.spoken, D.COLOURS[scheme_at()]
        reads = self.attention == WORDS and aloud is not None and aloud.state == SAYING
        if not self._said or not (reads or spoken.lit):
            return
        amber, title = QtGui.QColor(c["agent"]), QtGui.QColor(c["title"])
        plain = amber if self.attention == WORDS else self.palette().windowText().color()
        spoken.read(self._said, plain, blend(amber, title, BRIGHTER))
        if not self._beat.isActive():
            self._beat.start()

    def _follow_voice(self) -> None:
        aloud = self.aloud() if self.attention == WORDS and self._said else None
        reads = aloud is not None and aloud.state == SAYING
        if not self.words.spoken.light(aloud.lit if reads else None) and not reads:
            self._beat.stop()

    @staticmethod
    def _dress(widget: QtWidgets.QWidget, sheet: str) -> None:
        if widget.styleSheet() != sheet:  # a sheet costs, and the voice tells often
            widget.setStyleSheet(sheet)

    def keyPressEvent(self, event) -> None:  # noqa: N802 - Qt override
        """What the part with the focus did not use: the answer box and a button use Space."""
        if event.key() == Qt.Key.Key_Space and not event.isAutoRepeat():
            if self.strip.track is not None and self.go_on.isEnabled():
                self._press_go_on()
            return
        super().keyPressEvent(event)

    def _press_go_on(self) -> None:
        """What it says: save, or go on."""
        if self._unsaved():
            self._entered(self.answer.toPlainText())
        else:
            self.strip.move_by("next")

    # ---- the answer to the present step's question ---------------------------------------------
    def _show_question(self) -> None:
        asked = self.asks() if self.strip.track is not None else None
        if asked == self._asked:
            return
        self.keep()
        self._asked, self._typed = asked, False
        self._pause.stop()
        if self.answer.hasFocus():  # else the space bar would type into the next answer
            self.strip.setFocus()
        self.answer_part.setVisible(asked is not None)
        if asked is None:
            return
        key, question = asked
        self.question.setText(question)
        last = self._kept = self.answer_for(key)
        self.answer.blockSignals(True)
        self.answer.setPlainText(last)
        self.answer.blockSignals(False)
        self.answer_state.setText(KEPT if last else "")

    def keep(self) -> None:
        """What was typed and not kept yet, before the question goes."""
        if self._asked is not None and self.answer.toPlainText().strip():
            self._keep_answer(self.answer.toPlainText())

    def _unsaved(self) -> bool:
        """Something is typed that the host does not have yet."""
        text = self.answer.toPlainText().strip()
        return self._asked is not None and bool(text) and text != self._kept

    def _clear(self) -> None:
        """An empty box to type in; what was kept is taken back."""
        if self._asked is None:
            return
        self.answer.clear()
        if self._kept:
            self._kept = ""
            self.answered.emit(self._asked[0], "")
            self.answer_state.setText(CLEARED)
        self._attend()
        self.answer.setFocus()

    def _entered(self, text: str) -> None:
        """Enter: they are done with it, and the space bar goes on."""
        self._keep_answer(text)
        if text.strip():
            self._pause.stop()
            self.strip.setFocus()
            self._attend()

    def _keep_answer(self, text: str) -> None:
        if self._asked is None:
            return
        if not text.strip():
            self.answer_state.setText("Nothing to save yet")
            return
        if text.strip() != self._kept:
            self._kept = text.strip()
            self.answered.emit(self._asked[0], self._kept)
        self.answer_state.setText(KEPT)

    def _answer_edited(self) -> None:
        text = self.answer.toPlainText().strip()
        empty = STAYS if self._kept else ""
        self.answer_state.setText(empty if not text else KEPT if text == self._kept else CHANGED)
        self._typed = bool(text)
        if text:
            self._pause.start()
        else:
            self._pause.stop()
        self._attend()

    def _words_page(self, notes: Notes) -> str:
        """The question is left out where it stands above the answer box. What is read aloud is the
        voice's own words, if they are known, in the place of the text on the main window (D98);
        else the words without a heading of ours, if there are any."""
        quiet, parts = self._quiet(), []
        amber = D.colour(scheme_at(), "agent") if self.attention == WORDS else ""
        own = bool(self._said) or any(not p.head for p in notes.words)
        if self._said:
            colour = f"color:{amber};" if amber else ""
            parts.append(f'<p style="{colour}margin:0">{html.escape(self._said)}</p>')
        for piece in notes.words:
            if self._said and not piece.head:
                continue
            if self._asked is not None and piece.text == self._asked[1]:
                continue
            if piece.head:
                gap = 22 if parts else 0
                parts.append(
                    f'<p style="margin-top:{gap}px;margin-bottom:2px;color:{quiet}">'
                    f"{html.escape(piece.head)}</p>"
                )
            text = _html(piece.text, self.words.font())
            read = amber and not (own and piece.head)
            parts.append(f'<div style="color:{amber}">{text}</div>' if read else text)
        return "".join(parts)

    def _beside_page(self, notes: Notes) -> str:
        """Always in one order, so that nothing jumps: what is awaited, what is next, the voice."""
        quiet, font, out = self._quiet(), self.beside.font(), []

        def part(head: str, body: str) -> None:
            gap = 18 if out else 0
            out.append(
                f'<p style="margin-top:{gap}px;margin-bottom:2px;color:{quiet}">'
                f"{html.escape(head)}</p>{body}"
            )

        def plain(words: str) -> str:
            return f'<p style="margin:0">{html.escape(words)}</p>'

        if notes.problem:
            part("It cannot be shown", plain(notes.problem))
        if notes.came:
            part("The verdict came", f"<b>{plain(notes.came)}</b>")
        elif notes.waits:
            here = self.attention == DO and self._asked is None
            colour = f' style="color:{D.colour(scheme_at(), "agent")}"' if here else ""
            part("Waiting for", f"<div{colour}><b>{plain(notes.waits)}</b></div>")
        if notes.next_title:
            some = _html(notes.next_words, font) if notes.next_words else ""
            part("Next", f"<b>{plain(notes.next_title)}</b>{some}")
        elif not notes.over:
            part("Next", plain("This is the last step"))
        aloud = self.aloud()
        said = plain(aloud.text) if aloud and not self._said else ""  # it stands large already
        if aloud and aloud.rest:
            said += (
                f'<p style="margin-top:8px;margin-bottom:2px;color:{quiet}">'
                "If they ask for more</p>" + plain(aloud.rest)
            )
        if aloud or not notes.over:
            part(voice_head(aloud), said)
        return "".join(out)

    def _quiet(self) -> str:
        p = self.palette()
        return blend(p.windowText().color(), p.window().color(), 0.4).name()

    def _show_time(self) -> None:
        now = self.clock()
        said = self.presenting.time(now)
        self.time.setText(said)
        self.again.setVisible(bool(said))
        last = self.presenting.pressed(now)
        last = f"Last pressed in the main window: {last}" if last else ""
        self.pressed.setText(self._told or last)

    def _again(self) -> None:
        self.presenting.restart(self.clock())
        self._show_time()

    # ---- its looks and its place ----------------------------------------------------------------
    def _sized(self, share: float, bold: bool = False) -> QtGui.QFont:
        f = QtGui.QFont(self._font)
        f.setPointSizeF(self._font.pointSizeF() * share)
        f.setBold(bold)
        return f

    def set_font(self, font: QtGui.QFont) -> None:
        self._font, sized = QtGui.QFont(font), self._sized
        self.setFont(font)
        self.step.setFont(sized(1.9, True))
        self.words.setFont(sized(LARGER))
        self.beside.setFont(font)
        self.question.setFont(sized(LARGER, True))
        self.answer.setFont(sized(LARGER))
        line = self.answer.fontMetrics().lineSpacing()
        self.words.setMinimumHeight(LINES * line)
        self.answer.setMinimumHeight(2 * line)
        self.answer.setMaximumHeight(5 * line)
        if not self._was_shown:
            em = self.fontMetrics().height()
            self.resize(ROOM[0] * em, ROOM[1] * em)
        self.answer_state.setFont(sized(0.85))
        self.path.set_font(font)
        for part in (self.looks, *self.looks.findChildren(QtWidgets.QWidget)):
            part.setFont(font)
        self.clear.setFont(font)
        self.go_on.setFont(sized(GOES_ON, True))
        self.go_on.setMinimumHeight(0)  # the same, whatever it says: the words above stay
        self.go_on.setMinimumHeight(self.go_on.sizeHint().height())
        self.pressed.setFont(sized(0.85))
        head, says = EMPTY
        self.empty.setFont(font)
        self.empty.setText(f'<p style="font-size:x-large"><b>{head}</b></p><p>{says}</p>')
        self._paint()
        self._show()

    def _paint(self) -> None:
        """The window is the ground that the card stands on, and the pages have it too."""
        own = QtGui.QPalette()
        own.setColor(QtGui.QPalette.ColorRole.Window, QtGui.QColor(ground(scheme_at())))
        self.setPalette(own)
        p = QtGui.QPalette(self.palette())
        p.setColor(QtGui.QPalette.ColorRole.Base, p.window().color())
        p.setColor(QtGui.QPalette.ColorRole.Text, p.windowText().color())
        for page in (self.words, self.beside):
            page.setPalette(p)
        quiet = QtGui.QPalette(self.palette())
        quiet.setColor(QtGui.QPalette.ColorRole.WindowText, QtGui.QColor(self._quiet()))
        self.pressed.setPalette(quiet)

    def changeEvent(self, event) -> None:  # noqa: N802 - Qt override
        super().changeEvent(event)
        if event.type() == QtCore.QEvent.Type.PaletteChange and hasattr(self, "_tick"):
            QtCore.QTimer.singleShot(0, self, self._repaint)
        elif event.type() == QtCore.QEvent.Type.WindowStateChange:
            self._answer_room()

    def _repaint(self) -> None:
        self._paint()
        self._show()

    def toggle_full_screen(self) -> None:
        self.setWindowState(self.windowState() ^ Qt.WindowState.WindowFullScreen)

    def _leave_full_screen(self) -> None:
        if self.isFullScreen():
            self.toggle_full_screen()

    def _answer_room(self) -> None:
        """As wide as the window; in one that fills the screen half of it, in the middle."""
        full = self.isMaximized() or self.isFullScreen()
        self.answer_part.setMaximumWidth(self.width() // 2 if full else NO_LIMIT)

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt override
        super().resizeEvent(event)
        self._answer_room()
        side = max((self.width() - 34 * self.empty.fontMetrics().height()) // 2, 0)
        self.empty.setContentsMargins(side, 0, side, 0)

    def showEvent(self, event) -> None:  # noqa: N802 - Qt override
        super().showEvent(event)
        self._was_shown = True
        self._tick.start()
        self.strip.setFocus()

    def closeEvent(self, event) -> None:  # noqa: N802 - Qt override
        self._tick.stop()
        self._pause.stop()
        self._beat.stop()
        self.strip.show_track(None)
        super().closeEvent(event)
        self.closed.emit()


__all__ = ["PresenterWindow"]
