"""The talk panel: Speaking, Listening and Selecting, each off, on or once (D40). The rules are
``graphkit_core.talk``.

A small panel over the whole window. Each row shows three things apart: the person's choice (the
pressed button), what it is doing now, and whether it is ready. On a row that is not ready a
pressed button is only outlined, so Listening never looks as if it hears when it cannot.

Under Speaking, a part that folds away (``show_how``) says how it speaks (D42): the pace, for every
voice; the summary or all of a callout; whether questions are read; and, when the settings have
voices, which speaks first, the last line in another voice, and which of the two was better.

Under Listening, the trigger word (D52): its switch, and the word in a field; beside it, whether the
callout on the screen may be answered by voice (D54).

It is dragged by anything that is not a button, and keeps its place as a share of the room it has
(``share``), so it stays inside the window, and in its corner, when the window is resized. Until the
person has dragged it (``by_hand``) it may step aside for what it would cover (``aside``). Its own
clicks never mark anything, and they do not pause a guide. Each button is a target
(``talk.<row>.<choice>``) that is the person's alone to press.

Its lines can be rearranged by the person (``arrange``, an MWidget card's items, qt-graphkit D63):
Speaking, Listening, Selecting and the trigger-word line in any order, each shown or left out;
Voice and Pin go with their lines; each can be renamed.
"""

from __future__ import annotations

from collections.abc import Callable

from graphkit_core.talk import (
    ALL,
    CHOICES,
    HEARING,
    IDLE,
    LISTENING,
    ONCE,
    PACES,
    ROWS,
    SELECTING,
    SPEAKING,
    SUMMARY,
    TALKING,
    WORKING,
    Talk,
)
from graphkit_core.talk.triggers import ANSWER, LONGEST, SEND

from qt_graphkit._qt import Qt, QtCore, QtGui, QtWidgets, Signal
from qt_graphkit.widgets.overlays import window_room

MARGIN = 10  # px to the window's edge
PLACE = (1.0, 0.9)  # at first: bottom right, above a status bar
STATUS_WIDTH = 13  # em: longer words wrap
TITLES = {SPEAKING: "Speaking", LISTENING: "Listening", SELECTING: "Selecting"}
TIPS = {
    SPEAKING: (
        "The app says nothing",
        "The app reads every callout aloud",
        "The app reads the open callout, or the next one, then goes off",
    ),
    LISTENING: (
        "The app hears nothing",
        "The app hears you until you turn it off",
        "The app hears one remark, then goes off",
    ),
    SELECTING: (
        "Your clicks work as usual (Esc also turns Selecting off)",
        "Every click marks what is under the mouse; with Shift, the list or panel around it",
        "One click marks what is under the mouse, then Selecting goes off",
    ),
}
PACE_STEP = 5  # percent
DETAIL_TITLES = {SUMMARY: "Summary", ALL: "All"}
DETAIL_TIPS = {
    SUMMARY: "One sentence of each callout; Space or its More button reads the rest",
    ALL: "Everything the agent wrote to be spoken",
}
AGAIN, PREFER = "Say it again as", "I prefer this one"
COLOURS = {IDLE: "", TALKING: "#ff9f1c", HEARING: "#e5484d", WORKING: "#4c9be8"}
TRIGGER, VOICE, PIN = "trigger", "voice", "pin"  # the parts ``arrange`` knows besides the rows
LINES = (SPEAKING, LISTENING, TRIGGER, SELECTING)  # the lines, in their first order


def _style(palette: QtGui.QPalette) -> str:
    """The panel's looks in these colours. The pressed Off is a step from the panel's own colour
    toward its text's (a dark palette's ``mid`` may be light)."""
    back, text = palette.window().color(), palette.windowText().color()
    off = QtGui.QColor(
        *(round(b + (t - b) * 0.25) for b, t in zip(back.getRgb(), text.getRgb(), strict=True))
    ).name()
    pale = QtGui.QColor(
        *(round(b + (t - b) * 0.5) for b, t in zip(back.getRgb(), text.getRgb(), strict=True))
    ).name()
    button = "QPushButton#talk-choice"
    return (
        "QFrame#talk-panel { background: palette(window); border: 1px solid palette(mid);"
        " border-radius: 8px; }"
        f" {button} {{ background: palette(button); color: palette(button-text);"
        " border: 1px solid palette(mid); border-radius: 5px; padding: 3px 10px; }"
        f" {button}:hover, {button}:focus {{ border-color: palette(highlight); }}"
        f' {button}[look="off"] {{ background: {off}; color: palette(window-text);'
        " font-weight: bold; }"
        f' {button}[look="on"] {{ background: palette(highlight);'
        " color: palette(highlighted-text); border-color: palette(highlight); font-weight: bold; }"
        f' {button}[look="waiting"] {{ background: transparent; color: palette(window-text);'
        " border: 2px dashed palette(window-text); padding: 2px 9px; font-weight: bold; }"
        " QToolButton#talk-more { background: palette(button); color: palette(button-text);"
        " border: 1px solid palette(mid); border-radius: 5px; padding: 3px 8px; }"
        " QToolButton#talk-more:checked { font-weight: bold; border-color: palette(highlight); }"
        " QToolButton#talk-more:hover, QToolButton#talk-more:focus"
        " { border-color: palette(highlight); }"
        f" QToolButton#talk-more:disabled {{ color: {pale}; }}"
        " QToolButton#talk-more::menu-indicator { image: none; }"
    )


class TalkPanel(QtWidgets.QFrame):
    placed = Signal(float, float)  # the person moved it: its ``share``
    sent_away = Signal()  # Escape in it: the person is done here
    how_shown = Signal(bool)  # the person folded or unfolded how it speaks

    def __init__(self, window: QtWidgets.QWidget, talk: Talk) -> None:
        super().__init__(window)
        self.talk = talk
        self.share = PLACE
        self.by_hand = False  # the person gave it its place
        # its own place, in the window -> where it stands now, while it is not placed by hand
        self.aside: Callable[[QtCore.QRect], QtCore.QPoint] = QtCore.QRect.topLeft
        self._grab: QtCore.QPoint | None = None
        self._dragged = False
        self.setObjectName("talk-panel")
        self.setAttribute(Qt.WidgetAttribute.WA_NoMousePropagation)
        self.setAutoFillBackground(True)
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.setToolTip("Drag it to where it is out of your way")
        self._colours: tuple[str, str] | None = None  # the style sheet was made for
        self._restyle()
        grid = QtWidgets.QGridLayout(self)
        grid.setContentsMargins(12, 8, 12, 8)
        grid.setHorizontalSpacing(6)
        grid.setVerticalSpacing(5)
        self.buttons: dict[tuple[str, str], QtWidgets.QPushButton] = {}
        self.names: dict[str, QtWidgets.QLabel] = {}
        self.activities: dict[str, QtWidgets.QLabel] = {}
        self.statuses: dict[str, QtWidgets.QLabel] = {}
        self.order: list[str] = list(LINES)  # the lines, top to bottom (``arrange``)
        self.left_out: set[str] = set()  # lines and parts the person left out
        self.pin_offered = False  # only where it recedes (``receding``)
        for name in ROWS:
            self.names[name] = self._label(TITLES[name])
            for x, choice in enumerate(CHOICES):
                b = self._choice(choice.capitalize(), TIPS[name][x])
                b.setAccessibleName(f"{TITLES[name]} {choice}")
                b.clicked.connect(lambda _=False, n=name, c=choice: self._pressed(n, c))
                self.buttons[name, choice] = b
            doing = self.activities[name] = self._label()
            doing.setTextFormat(Qt.TextFormat.RichText)  # only the words below
            doing.setIndent(8)
            self.statuses[name] = self._label()
            self.statuses[name].setWordWrap(True)
        self.fold = self._small("Voice", "How it speaks: pace, detail and voice")
        self.fold.setCheckable(True)
        self.fold.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.fold.setArrowType(Qt.ArrowType.RightArrow)
        self.fold.clicked.connect(self._folded)
        self.pin = self._small("Pin", "Keep it open; else it rests as one line while you are away")
        self.pin.setCheckable(True)
        self.pin.hide()
        self.trigger = self._choice(
            "Trigger word", "Said by itself, after a pause, this word sends the line as Go does"
        )
        self.trigger.clicked.connect(lambda on: self.talk.set_trigger(SEND, on=on))
        self.word = QtWidgets.QLineEdit()
        self.word.setObjectName("talk-word")
        self.word.setAccessibleName("The trigger word")
        self.word.setMaxLength(LONGEST)
        self.word.setCursor(Qt.CursorShape.IBeamCursor)
        self.word.editingFinished.connect(self._worded)
        self.trigger_line = QtWidgets.QWidget()
        row = QtWidgets.QHBoxLayout(self.trigger_line)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)
        row.addWidget(self.trigger)
        row.addWidget(self.word)
        self.answers = self._choice(
            "Spoken answers",
            "Answer the callout on the screen by saying yes, no, one of its choices, next or more. "
            "A verdict is always given by hand",
        )
        self.answers.clicked.connect(lambda on: self.talk.set_trigger(ANSWER, on=on))
        row.addWidget(self.answers)
        row.addStretch(1)
        self.how = self._how()
        self.how.hide()
        self.because = self._label()  # why not the first voice
        self.because.setWordWrap(True)
        self.because.hide()
        self.titles = {**TITLES, TRIGGER: "Trigger word", VOICE: "Voice", PIN: "Pin"}
        self._lay_out()
        window.installEventFilter(self)
        talk.watch(self.refresh)
        self.refresh()
        self.hide()

    # ---- its lines, as the person arranged them (D63) -------------------------------------------
    def arrange(self, lines: list[tuple[str, str, bool]]) -> None:
        """(key, label, hidden) for its lines and parts, in order: ``LINES``, ``VOICE``, ``PIN``.
        Keys it does not know are passed over; lines not named keep their place at the end."""
        known = {*LINES, VOICE, PIN}
        given = [k for k, _, _ in lines if k in LINES]
        self.order = given + [k for k in LINES if k not in given]
        self.left_out = {k for k, _, hidden in lines if hidden and k in known}
        titles = {**TITLES, TRIGGER: "Trigger word", VOICE: "Voice", PIN: "Pin"}
        self.titles = {**titles, **{k: label for k, label, _ in lines if k in known and label}}
        self._lay_out()
        self.refresh()

    def _lay_out(self) -> None:
        grid = self.layout()
        parts = [
            *self.names.values(),
            *self.buttons.values(),
            *self.activities.values(),
            *self.statuses.values(),
            *(self.fold, self.pin, self.trigger_line, self.how, self.because),
        ]
        for w in parts:
            grid.removeWidget(w)
        y = 0
        for line in self.order:
            shown = line not in self.left_out
            if line == TRIGGER:
                grid.addWidget(self.trigger_line, y, 1, 1, 6)
                self.trigger_line.setVisible(shown)
                self.trigger.setText(self.titles[TRIGGER])
                y += 1
                continue
            self.names[line].setText(self.titles[line])
            grid.addWidget(self.names[line], y, 0)
            for x, choice in enumerate(CHOICES):
                grid.addWidget(self.buttons[line, choice], y, x + 1)
            grid.addWidget(self.activities[line], y, 4)
            grid.addWidget(self.statuses[line], y, 5)
            for w in (
                self.names[line],
                *(self.buttons[line, c] for c in CHOICES),
                self.activities[line],
                self.statuses[line],
            ):
                w.setVisible(shown)
            if line == SPEAKING:  # its Voice, why another voice, and how it speaks, below it
                grid.addWidget(self.fold, y, 6)
                self.fold.setText(self.titles[VOICE])
                self.fold.setVisible(shown and VOICE not in self.left_out)
                grid.addWidget(self.because, y + 1, 0, 1, 7)
                grid.addWidget(self.how, y + 2, 0, 1, 7)
                self.how.setVisible(self.fold.isVisibleTo(self) and self.fold.isChecked())
                y += 3
                continue
            if line == SELECTING:
                grid.addWidget(self.pin, y, 6)
                self.pin.setText(self.titles[PIN])
                self.pin.setVisible(self.pin_offered and shown and PIN not in self.left_out)
            y += 1

    def offer_pin(self) -> None:
        """Where it recedes, it has a pin (unless the person left it out)."""
        self.pin_offered = True
        self._lay_out()

    @staticmethod
    def _label(text: str = "") -> QtWidgets.QLabel:
        label = QtWidgets.QLabel(text)
        label.setTextFormat(Qt.TextFormat.PlainText)
        label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)  # it drags the panel
        return label

    @staticmethod
    def _choice(text: str, tip: str) -> QtWidgets.QPushButton:
        """One of a few, pressed while it is chosen."""
        b = QtWidgets.QPushButton(text)
        b.setObjectName("talk-choice")
        b.setCheckable(True)
        b.setAutoDefault(False)
        b.setFocusPolicy(Qt.FocusPolicy.TabFocus)  # a click leaves the focus alone
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.setToolTip(tip)
        return b

    @staticmethod
    def _small(text: str, tip: str) -> QtWidgets.QToolButton:
        b = QtWidgets.QToolButton()
        b.setObjectName("talk-more")
        b.setText(text)
        b.setToolTip(tip)
        b.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        return b

    # ---- how it speaks -------------------------------------------------------------------------
    def _how(self) -> QtWidgets.QWidget:
        part = QtWidgets.QWidget()
        box = QtWidgets.QGridLayout(part)
        box.setContentsMargins(14, 0, 0, 4)
        box.setHorizontalSpacing(8)
        box.setVerticalSpacing(5)
        box.setColumnStretch(3, 1)
        low, high = (round(100 * p) for p in PACES)
        self.pace = QtWidgets.QSlider(Qt.Orientation.Horizontal)
        self.pace.setRange(low, high)
        self.pace.setSingleStep(PACE_STEP)
        self.pace.setPageStep(5 * PACE_STEP)
        self.pace.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.pace.setCursor(Qt.CursorShape.ArrowCursor)
        self.pace.setToolTip("How fast every voice speaks, from the next line on")
        self.pace.setAccessibleName("Pace of speaking")
        self.pace.valueChanged.connect(self._paced)
        self.pace_text = self._label()
        self.details = {d: self._choice(DETAIL_TITLES[d], DETAIL_TIPS[d]) for d in DETAIL_TITLES}
        for detail, b in self.details.items():
            b.clicked.connect(lambda _=False, d=detail: self._detailed(d))
        self.questions = self._choice(
            "Speak questions", "Also read the question a callout asks; it is always on the screen"
        )
        self.questions.clicked.connect(self.talk.set_questions)
        menu = QtWidgets.QToolButton.ToolButtonPopupMode.InstantPopup
        self.voice = self._small("", "Who speaks first; another speaks when this one cannot")
        self.again = self._small(f"{AGAIN} ▾", "The last line once more, in another voice")
        for b, chosen in (
            (self.voice, self.talk.set_voice),
            (self.again, self.talk.say_again),
        ):
            b.setPopupMode(menu)
            b.setMenu(QtWidgets.QMenu(b))
            b.menu().aboutToShow.connect(lambda b=b, c=chosen: self._voices(b, c))
        self.prefer = self._small(
            PREFER, "Note that you like the voice you just heard better, for this line"
        )
        self.prefer.clicked.connect(self._preferred)
        self.how_labels = [self._label(t) for t in ("Pace", "Detail", "First")]
        for y, label in enumerate(self.how_labels):
            box.addWidget(label, y, 0)
        box.addWidget(self.pace, 0, 1, 1, 3)
        box.addWidget(self.pace_text, 0, 4)
        box.addWidget(self.details[SUMMARY], 1, 1)
        box.addWidget(self.details[ALL], 1, 2)
        box.addWidget(self.questions, 1, 3, 1, 2, Qt.AlignmentFlag.AlignRight)
        box.addWidget(self.voice, 2, 1, 1, 2)
        row = QtWidgets.QHBoxLayout()
        row.setSpacing(8)
        row.addWidget(self.again)
        row.addWidget(self.prefer)
        row.addStretch(1)
        box.addLayout(row, 3, 1, 1, 4)
        return part

    def show_how(self, shown: bool) -> None:
        self.fold.setChecked(shown)
        self.fold.setArrowType(Qt.ArrowType.DownArrow if shown else Qt.ArrowType.RightArrow)
        self.how.setVisible(shown and self.fold.isVisibleTo(self))
        self._fit()

    def _folded(self, shown: bool) -> None:
        self.show_how(shown)
        self.how_shown.emit(shown)

    def _paced(self, percent: int) -> None:
        self.talk.set_pace(PACE_STEP * round(percent / PACE_STEP) / 100)

    def _detailed(self, detail: str) -> None:
        self.talk.set_detail(detail)
        self.refresh()  # a second press on the same button unchecks it otherwise

    def _voices(self, button: QtWidgets.QToolButton, chosen: Callable[[str], None]) -> None:
        """The menu's voices as they are now; of ``again`` without the one just heard."""
        speaker, menu = self.talk.speaker, button.menu()
        menu.clear()
        menu.setFont(self.font())
        last = self.talk.last[1] if self.talk.last is not None else ""
        for name in speaker.names():
            if button is self.again and name == last:
                continue
            act = menu.addAction(speaker.title(name).replace("&", "&&"))
            if button is self.voice:
                act.setCheckable(True)
                act.setChecked(name == speaker.first)
            act.triggered.connect(lambda _=False, n=name: chosen(n))

    def _worded(self) -> None:
        """One that will not do (empty, a whole sentence) gives way to the last."""
        if self.word.text() != self.talk.triggers[SEND].phrase:
            self.talk.set_trigger(SEND, phrase=self.word.text())
        self.word.setText(self.talk.triggers[SEND].phrase)

    def _preferred(self) -> None:
        liked = self.talk.prefer()
        self.prefer.setText(f"Noted: {liked}" if liked else "Could not be noted")
        self._fit()

    def _show_how_now(self) -> None:
        talk, speaker = self.talk, self.talk.speaker
        with QtCore.QSignalBlocker(self.pace):
            self.pace.setValue(round(100 * speaker.pace))
        self.pace_text.setText(f"{speaker.pace:.2f} ×")
        for detail, b in self.details.items():
            self._look(b, talk.detail == detail, "on")
        self._look(self.questions, talk.questions, "on")
        several = bool(speaker.voices)
        for part in (self.how_labels[2], self.voice, self.again, self.prefer):
            part.setVisible(several)
        if several:
            self.voice.setText(f"{speaker.title(speaker.first)} ▾")
        self.again.setEnabled(talk.last is not None)
        if talk.pair is not None:
            self.prefer.setText(PREFER)
        elif self.prefer.isEnabled() and talk.last is None:
            self.prefer.setText(PREFER)
        self.prefer.setEnabled(talk.pair is not None)

    def _pressed(self, name: str, choice: str) -> None:
        self.talk.choose(name, choice)
        self.refresh()  # a second press on the same button unchecks it otherwise

    # ---- what it shows -----------------------------------------------------------------------
    def refresh(self) -> None:
        for row in self.talk.rows():
            for choice in CHOICES:
                b, chosen = self.buttons[row.name, choice], row.choice == choice
                self._look(
                    b, chosen, "off" if choice == "off" else "on" if row.ready else "waiting"
                )
            doing = self.activities[row.name]
            colour = COLOURS[row.activity]
            dot = f'<span style="color: {colour}">●</span> <b>{row.activity}</b>'
            doing.setText(dot if colour else row.activity)
            self.statuses[row.name].setText(row.status if row.why else row.note or "ready")
            self.statuses[row.name].setToolTip(row.why)
            if row.name == SPEAKING:
                self.because.setText("" if row.why else row.because)
                self.because.setVisible(bool(self.because.text()) and SPEAKING not in self.left_out)
        trigger = self.talk.triggers[SEND]
        self._look(self.trigger, trigger.on, "on")
        self._look(self.answers, self.talk.triggers[ANSWER].on, "on")
        if not self.word.hasFocus():  # else the person may be typing
            self.word.setText(trigger.phrase)
        self._show_how_now()
        self._fit()

    @staticmethod
    def _look(b: QtWidgets.QPushButton, chosen: bool, look: str) -> None:
        b.setChecked(chosen)
        look = look if chosen else ""
        if b.property("look") != look:
            b.setProperty("look", look)
            b.style().unpolish(b)
            b.style().polish(b)

    def _restyle(self) -> None:
        now = (self.palette().window().color().name(), self.palette().windowText().color().name())
        if now != self._colours:
            self._colours = now
            self.setStyleSheet(_style(self.palette()))

    def changeEvent(self, event) -> None:  # noqa: N802 - Qt override
        super().changeEvent(event)
        if event.type() == QtCore.QEvent.Type.PaletteChange:
            QtCore.QTimer.singleShot(0, self, self._restyle)  # not while Qt applies it

    def set_font(self, font) -> None:
        self.setFont(font)
        self._fit()

    def _fit(self) -> None:
        self.ensurePolished()
        em = self.fontMetrics().horizontalAdvance("M")
        bold = self.font()
        bold.setBold(True)
        for label in self.names.values():
            label.setFont(bold)
        how = (
            *(self.pace_text, *self.how_labels, *self.details.values(), self.questions),
            *(self.fold, self.pin, self.voice, self.again, self.prefer, self.because),
            *(self.trigger, self.word, self.answers),
        )
        for part in (
            *(*self.buttons.values(), *self.activities.values(), *self.statuses.values()),
            *how,
        ):
            part.setFont(self.font())  # a button else keeps the desktop's size for buttons
        for label in self.activities.values():  # as wide as its longest word: nothing jumps
            label.setMinimumWidth(round(6.5 * em))
        self.pace_text.setMinimumWidth(self.fontMetrics().horizontalAdvance("0.00 ×") + 2)
        texts = [label.text() for label in self.statuses.values()]
        longest = max(self.fontMetrics().horizontalAdvance(t) for t in texts) + 4
        width = min(longest, STATUS_WIDTH * em)
        for label in self.statuses.values():  # a wrapped label needs its width to know its height
            label.setMinimumSize(0, 0)
            label.setFixedWidth(width)
            label.setFixedHeight(label.heightForWidth(width))
        self.word.setFixedWidth(9 * em)
        # the chosen one is bold
        for b in (*self.details.values(), self.questions, self.trigger, self.answers):
            b.setMinimumWidth(QtGui.QFontMetrics(bold).horizontalAdvance(b.text()) + 26)
        self.how.layout().invalidate()
        self.how.layout().activate()
        self.layout().invalidate()
        self.layout().activate()
        size = self.sizeHint()
        if self.because.isVisibleTo(self):  # as wide as the rest: its height follows from that
            sides = self.layout().contentsMargins()
            self.because.setMinimumSize(0, 0)
            self.because.setFixedWidth(size.width() - sides.left() - sides.right() - 2)
            self.because.setFixedHeight(self.because.heightForWidth(self.because.width()))
            self.layout().activate()
            size = self.sizeHint()
        self.resize(size)
        self.place()

    # ---- where it is ---------------------------------------------------------------------------
    def _room(self, size: QtCore.QSize | None = None) -> QtCore.QRect:
        """Where the top left corner of something that large (the panel) may be."""
        size = size or self.size()
        room = window_room(self.parentWidget()).adjusted(MARGIN, MARGIN, -MARGIN, -MARGIN)
        width, height = room.width() - size.width(), room.height() - size.height()
        return QtCore.QRect(room.left(), room.top(), max(width, 0), max(height, 0))

    def at_share(self, size: QtCore.QSize) -> QtCore.QPoint:
        """The place for something that large: a small one's is within a large one's."""
        room, (x, y) = self._room(size), self.share
        return room.topLeft() + QtCore.QPoint(round(x * room.width()), round(y * room.height()))

    def place(self) -> None:
        at = self.at_share(self.size())
        self.move(at if self.by_hand else self.aside(QtCore.QRect(at, self.size())))

    def set_share(self, x: float, y: float) -> None:
        """Its place, from the person: 0, 0 is the window's top left corner, 1, 1 its bottom
        right."""
        self.by_hand = True
        self.share = (min(max(x, 0.0), 1.0), min(max(y, 0.0), 1.0))
        self.place()

    def move_to(self, pos: QtCore.QPoint) -> None:
        room = self._room()
        self.set_share(
            (pos.x() - room.left()) / max(room.width(), 1),
            (pos.y() - room.top()) / max(room.height(), 1),
        )

    def keyPressEvent(self, event) -> None:  # noqa: N802 - Qt override
        if event.key() == Qt.Key.Key_Escape:
            self.sent_away.emit()
        else:
            super().keyPressEvent(event)

    def mousePressEvent(self, event) -> None:  # noqa: N802 - Qt override
        if event.button() == Qt.MouseButton.LeftButton:
            self._grab = event.globalPosition().toPoint() - self.pos()
            self._dragged = False
            self.setCursor(Qt.CursorShape.ClosedHandCursor)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802 - Qt override
        if self._grab is not None:
            to = event.globalPosition().toPoint() - self._grab
            far = (to - self.pos()).manhattanLength() >= QtWidgets.QApplication.startDragDistance()
            if self._dragged or far:  # a click that trembles is no drag
                self._dragged = True
                self.move_to(to)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802 - Qt override
        if self._grab is not None and event.button() == Qt.MouseButton.LeftButton:
            self._grab = None
            self.setCursor(Qt.CursorShape.OpenHandCursor)
            if self._dragged:
                self.placed.emit(*self.share)

    def eventFilter(self, obj, event) -> bool:  # noqa: N802 - Qt override
        if obj is self.parentWidget() and event.type() == QtCore.QEvent.Type.Resize:
            self.place()
        return False


def add_targets(panel: TalkPanel, add: Callable) -> None:
    """The panel and its buttons, to be pointed at; never ``safe``: they are the person's."""
    add("talk", "Speaking, Listening and Selecting", panel, kind="panel")
    for (name, choice), button in panel.buttons.items():
        title = f"{TITLES[name]}: {'one time' if choice == ONCE else choice}"
        add(f"talk.{name}.{choice}", title, button)
    add("talk.trigger", "Whether the trigger word sends the line", panel.trigger)
    add("talk.trigger.word", "The trigger word", panel.word)
    add("talk.answers", "Whether the callout may be answered by voice", panel.answers)
    add("talk.pin", "Keeps the panel open", panel.pin)
    add("talk.how", "Speaking: shows or hides its pace, detail and voice", panel.fold)
    add("talk.pace", "How fast it speaks", panel.pace, kind="slider")
    for detail, button in panel.details.items():
        add(f"talk.detail.{detail}", f"Read of a callout: {DETAIL_TITLES[detail]}", button)
    add("talk.questions", "Also speak the questions", panel.questions)
    add("talk.voice", "Which voice speaks first", panel.voice)
    add("talk.again", "The last line again, in another voice", panel.again)
    add("talk.prefer", "The voice just heard is the better one", panel.prefer)
