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

Given its MWidget spec and the person's store (``unfold``, done by ``MWidgets.card``), it unfolds
as the other cards do (qt-graphkit D68, the rules in ``graphkit_core.mwidget.unfolding``): drawn at
1.5× by default and keeping its own size; its title a grip that shrinks it when pulled into its
corner and grows it when pulled away, but never tears it free (``tears: false``: it is home);
− / + / × beside the title and its level in dots. At its low level each line is folded to its
state (its name, what it is doing, whether it is ready); open, the lines have their buttons; at
its next level, Voice, the trigger word and Pin as well. A guide pointing at something folded away
unfolds it as far as needed (``reveal``), without keeping that level. × hides it (``closed``).
Without a spec it is drawn whole, as before.
"""

from __future__ import annotations

from collections.abc import Callable

from graphkit_core.components import words as W
from graphkit_core.mwidget import Spec, Store
from graphkit_core.mwidget import design as D
from graphkit_core.mwidget import unfolding as U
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
from qt_graphkit.widgets.card import OwnUnfolding
from qt_graphkit.widgets.look import SIGNS, scheme_at, scheme_of, text_k, wear_icon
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
DOTS = {IDLE: "", TALKING: "agent", HEARING: "hearing", WORKING: "working"}  # design's roles (D69)
TRIGGER, VOICE, PIN = "trigger", "voice", "pin"  # the parts ``arrange`` knows besides the rows
LINES = (SPEAKING, LISTENING, TRIGGER, SELECTING)  # the lines, in their first order
# a guide's target (``talk.<name>...``) -> the line or part it is in, for ``reveal``
TARGET_PARTS = {
    **{name: name for name in ROWS},
    "trigger": TRIGGER,
    "answers": TRIGGER,
    "pin": PIN,
    **dict.fromkeys(("how", "pace", "detail", "questions", "voice", "again", "prefer"), VOICE),
}
GRIP_TIP = "Hold and pull: into its corner shrinks it, away grows it"


def activity_colour(activity: str) -> str:
    """The colour of an activity's dot in the scheme worn now, "" for none."""
    return D.colour(scheme_at(), DOTS[activity]) if DOTS[activity] else ""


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
    thin, thick, s0, s1 = D.BORDER["thin"], D.BORDER["thick"], D.space(0), D.space(1)
    rl, rs = D.radius("large"), D.radius("small")
    return (
        "QFrame#talk-panel { background: palette(window);"
        f" border: {thin}px solid palette(mid); border-radius: {rl}px; }}"
        f" {D.button_qss(scheme_of(palette), button)}"
        f' {button}[look="off"] {{ background: {off}; color: palette(window-text);'
        " font-weight: bold; }"
        f' {button}[look="on"] {{ background: palette(highlight);'
        " color: palette(highlighted-text); border-color: palette(link); font-weight: bold; }"
        f' {button}[look="waiting"] {{ background: transparent; color: palette(window-text);'
        f" border: {thick}px dashed palette(window-text);"
        f" padding: {s0 - thick + thin}px {s1 - thick + thin}px; font-weight: bold; }}"
        " QToolButton#talk-more { background: palette(button); color: palette(button-text);"
        f" border: {thin}px solid palette(mid); border-radius: {rs}px;"
        f" padding: {s0}px {s1}px; }}"
        " QToolButton#talk-more:checked { font-weight: bold; border-color: palette(link); }"
        " QToolButton#talk-more:hover, QToolButton#talk-more:focus"
        " { border-color: palette(link); }"
        f" QToolButton#talk-more:disabled {{ color: {pale}; }}"
        " QToolButton#talk-more::menu-indicator { image: none; }"
    )


class TalkPanel(OwnUnfolding, QtWidgets.QFrame):
    placed = Signal(float, float)  # the person moved it: its ``share``
    sent_away = Signal()  # Escape in it: the person is done here
    level_changed = Signal()  # it shows more or less of itself (``level``)
    did = Signal(str, object)  # the person changed its level, zoom or place: the verb, to what
    how_shown = Signal(bool)  # the person folded or unfolded how it speaks
    closed = Signal()  # its × : hidden, or to rest where its label sits in a bar
    edited = Signal()  # its ⋯ : the person changes its lines

    def __init__(self, window: QtWidgets.QWidget, talk: Talk) -> None:
        super().__init__(window)
        self.talk = talk
        self.share = PLACE
        self.by_hand = False  # the person gave it its place
        # its own place, in the window -> where it stands now, while it is not placed by hand
        self.aside: Callable[[QtCore.QRect], QtCore.QPoint] = QtCore.QRect.topLeft
        # the place the person gave it -> beside its label, where that is to stay in reach
        self.clear: Callable[[QtCore.QRect], QtCore.QPoint] = QtCore.QRect.topLeft
        self._grab: QtCore.QPoint | None = None
        self._dragged = False
        # unfolding (``unfold``): None while it has no spec, and is drawn whole
        self.spec: Spec | None = None
        self.store: Store | None = None
        self.zoom, self.level = 1.0, U.NEXT_LEVEL
        self._pull: dict | None = None
        self._base_font: QtGui.QFont | None = None
        self.setObjectName("talk-panel")
        self.setAttribute(Qt.WidgetAttribute.WA_NoMousePropagation)
        self.setAutoFillBackground(True)
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.setToolTip("Drag it to where it is out of your way")
        self._colours: tuple[str, str] | None = None  # the style sheet was made for
        self._restyle()
        grid = QtWidgets.QGridLayout(self)
        grid.setContentsMargins(D.space(2), D.space(1), D.space(2), D.space(1))
        grid.setHorizontalSpacing(6)
        grid.setVerticalSpacing(5)
        self.head = self._head()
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
        row.setSpacing(D.space(0))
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

    # ---- unfolding (D68) -------------------------------------------------------------------------
    def _head(self) -> QtWidgets.QWidget:
        """The grip (its title), its level in dots, and − / + / ×; shown once it unfolds."""
        from qt_graphkit.widgets.unfolding import Grip, UnfoldingBody  # noqa: PLC0415 - no cycle at import

        head = QtWidgets.QWidget()
        row = QtWidgets.QHBoxLayout(head)
        row.setContentsMargins(0, 0, 0, 0)  # the grid spaces the rows
        row.setSpacing(D.space(0))
        self.grip = Grip(self, "Talk panel")  # type: ignore[arg-type] - it has the grab_* calls
        self.grip.setToolTip(GRIP_TIP)
        self.dots = QtWidgets.QLabel()
        self.dots.setForegroundRole(QtGui.QPalette.ColorRole.PlaceholderText)  # quiet
        row.addWidget(self.grip)
        row.addWidget(self.dots)
        self.edit_button = QtWidgets.QToolButton()
        self.edit_button.setText("⋯")
        wear_icon(self.edit_button)
        self.edit_button.setAutoRaise(True)
        self.edit_button.setToolTip("Change it: its lines, their order, names")
        self.edit_button.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.edit_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.edit_button.clicked.connect(lambda _=False: self.edited.emit())
        row.addWidget(self.edit_button)
        self.strip = UnfoldingBody.strip("Options")  # as on the other cards
        # The panel's from the start: a label of its own outlives a discarded window, and Python
        # deletes it whenever it collects, even while Qt goes through all widgets for a new sheet.
        self.strip.setParent(self)
        self.strip.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)  # it drags
        self.strip.hide()
        self.level_buttons: dict[str, QtWidgets.QToolButton] = {}
        for key, text, tip, do in (
            ("less", "−", "Shrink one level", self.less),
            ("more", "+", "Unfold one level", self.more),
            ("away", "×", "Put it away", self.closed.emit),
        ):
            b = QtWidgets.QToolButton()
            b.setText(text)
            if text in SIGNS:
                wear_icon(b)
            b.setToolTip(tip)
            b.setAutoRaise(True)
            b.setFocusPolicy(Qt.FocusPolicy.TabFocus)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _=False, do=do: do())
            row.addWidget(b)
            self.level_buttons[key] = b
        row.addStretch(1)
        head.hide()
        return head

    def unfold(self, store: Store, spec: Spec) -> None:
        """From now on it unfolds by ``spec``'s levels, its zoom and level kept in ``store``."""
        if self._base_font is None:
            self._base_font = QtGui.QFont(self.font())
        self.spec, self.store = spec, store
        u = self.own = U.Unfolded.read(store, spec.id, U.bottom_level(spec))
        self.zoom, self.level = u.zoom, u.level
        self.grip.setText(spec.title)
        self.head.show()
        self.strip.show()
        self.head.layout().insertWidget(3, self.pin)  # its Pin in the title row, as every card's
        self._zoomed()

    def drawn(self, key: str) -> str:
        """How a line or part is drawn at its level now: "open", "folded" or ""."""
        if self.spec is None or key not in self.spec.keys:
            return "open"
        return U.drawn_as(self.spec.item(key), self.level)

    def set_level(self, level: int, keep: bool = True) -> None:
        if self.spec is None:
            return
        self.level = U.clamp_level(self.spec, level)
        if keep:
            self._keep(level=self.level)
        self._lay_out()
        self.refresh()
        self.level_changed.emit()
        if keep:
            self.did.emit(W.SHOW, self.level)

    def levels(self) -> tuple[int, ...]:
        """Its lowest and highest level when open (none: it does not unfold)."""
        return () if self.spec is None else (U.bottom_level(self.spec), U.top_level(self.spec))

    def more(self) -> None:
        self.set_level(self.level + 1)

    def less(self) -> None:
        """One level down; at its lowest, to rest."""
        if self.spec is not None and self.level > U.bottom_level(self.spec):
            self.set_level(self.level - 1)
        else:
            self.pin.setChecked(False)
            self.sent_away.emit()

    def reveal(self, target: str) -> None:
        """A guide points at ``target`` (``talk.…``): unfold as far as it needs, not kept."""
        name, _, rest = target.partition(".")
        key = TARGET_PARTS.get(rest.partition(".")[0]) if name == "talk" else None
        if self.spec is None or key is None or key not in self.spec.keys:
            return
        need = self.spec.item(key).level
        if need > self.level:
            self.set_level(need, keep=False)

    def home(self) -> None:
        """No place it is dragged to is its own."""

    def _kept_in(self):
        return (None, "") if self.spec is None else (self.store, self.spec.id)

    def back_to_own(self) -> None:
        if self.zoom != self.own.zoom:
            self.apply_zoom(self.own.zoom)
        if self.level != self.own.level:
            self.set_level(self.own.level, keep=False)

    def apply_zoom(self, z: float) -> None:
        self.zoom = z
        self._zoomed()

    def _zoomed(self) -> None:
        base = QtGui.QFont(self.text_font())
        font = QtGui.QFont(base)
        if self.spec is not None:  # every card's own text size, by its zoom
            from qt_graphkit.widgets.unfolding import CARD_PT, strip_style  # noqa: PLC0415

            font.setPointSizeF(max(CARD_PT * self.zoom * text_k(), 4.0))
            self.strip.setStyleSheet(strip_style(self.zoom * text_k(), scheme_at()))
        super().setFont(font)
        bold = QtGui.QFont(font)
        bold.setBold(True)
        bold.setPointSizeF(font.pointSizeF() * 1.1)
        self.grip.setFont(bold)
        for w in (self.dots, self.edit_button, self.strip, *self.level_buttons.values()):
            w.setFont(font)
        z = self.zoom if self.spec is not None else 1.0
        side = round(D.space(1 if self.spec is not None else 2) * z)
        self.layout().setContentsMargins(side, round(D.space(1) * z), side, round(D.space(1) * z))
        self._lay_out()
        self.refresh()

    def text_font(self) -> QtGui.QFont:
        """Its type before its zoom (the host's panel text)."""
        return self._base_font if self._base_font is not None else self.font()

    def _corner(self) -> str:
        """The window's corner it stands nearest to."""
        room = window_room(self.parentWidget())
        c = self.geometry().center()
        y = "bottom" if c.y() >= room.center().y() else "top"
        return f"{y}-{'right' if c.x() >= room.center().x() else 'left'}"

    def grab_start(self, gp: QtCore.QPointF) -> None:
        if self.spec is not None:
            self._pull = {"g0": gp, "z0": self.zoom, "corner": self._corner()}

    def grab_move(self, gp: QtCore.QPointF) -> None:
        g = self._pull
        if not g or self.spec is None:
            return
        d = gp - g["g0"]
        pl = U.pull(g["corner"], d.x(), d.y(), g["z0"], can_tear=self.spec.tears)
        if pl.zoom != self.zoom:  # torn or not, it stays: a card that tears is drawn by its body
            self.apply_zoom(pl.zoom)

    def grab_end(self, _gp: QtCore.QPointF) -> None:
        if self._pull:
            self._pull = None
            self._keep(zoom=self.zoom)
            self.did.emit(W.ZOOM_TO, self.zoom)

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
            self.head,
            *self.names.values(),
            *self.buttons.values(),
            *self.activities.values(),
            *self.statuses.values(),
            *(self.fold, self.pin, self.trigger_line, self.how, self.because),
        ]
        for w in (*parts, self.strip):
            if w is not self.pin or self.spec is None:
                grid.removeWidget(w)
        grid.addWidget(self.head, 0, 0, 1, 7)
        if self.spec is not None:
            top = U.top_level(self.spec)
            self.dots.setText("".join("●" if n <= self.level else "○" for n in range(1, top + 1)))
            self.dots.setToolTip(f"level {self.level} of {top}")
            self.level_buttons["more"].setEnabled(self.level < top)
            grid.addWidget(self.strip, 1, 0, 1, 7)
        y = 1 if self.spec is None else 2
        for line in self.order:
            drawn = self.drawn(line)
            shown = line not in self.left_out and drawn != ""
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
            for w in (self.names[line], self.activities[line], self.statuses[line]):
                w.setVisible(shown)
            for c in CHOICES:  # folded: its state only
                self.buttons[line, c].setVisible(shown and drawn == "open")
            if line == SPEAKING:  # its Voice, why another voice, and how it speaks, below it
                grid.addWidget(self.fold, y, 6)
                self.fold.setText(self.titles[VOICE])
                self.fold.setVisible(
                    shown and VOICE not in self.left_out and self.drawn(VOICE) == "open"
                )
                grid.addWidget(self.because, y + 1, 0, 1, 7)
                grid.addWidget(self.how, y + 2, 0, 1, 7)
                self.how.setVisible(self.fold.isVisibleTo(self) and self.fold.isChecked())
                y += 3
                continue
            if line == SELECTING:
                if self.spec is None:
                    grid.addWidget(self.pin, y, 6)
                self.pin.setText(self.titles[PIN])
                self.pin.setVisible(
                    self.pin_offered
                    and (shown or self.spec is not None)
                    and PIN not in self.left_out
                    and self.drawn(PIN) == "open"
                )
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
        if text in SIGNS:
            wear_icon(b)
        b.setToolTip(tip)
        b.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        return b

    # ---- how it speaks -------------------------------------------------------------------------
    def _how(self) -> QtWidgets.QWidget:
        part = QtWidgets.QWidget()
        box = QtWidgets.QGridLayout(part)
        box.setContentsMargins(D.space(2), 0, 0, D.space(0))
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
        row.setSpacing(D.space(1))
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
            colour = activity_colour(row.activity)
            dot = f'<span style="color: {colour}">●</span> <b>{row.activity}</b>'
            doing.setText(dot if colour else row.activity)
            self.statuses[row.name].setText(row.status if row.why else row.note or "ready")
            self.statuses[row.name].setToolTip(row.why)
            if row.name == SPEAKING:
                self.because.setText("" if row.why else row.because)
                self.because.setVisible(
                    bool(self.because.text())
                    and SPEAKING not in self.left_out
                    and self.drawn(SPEAKING) == "open"
                )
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
            if getattr(self, "strip", None) is not None:
                self._fit()  # its label's colour

    def changeEvent(self, event) -> None:  # noqa: N802 - Qt override
        super().changeEvent(event)
        if event.type() == QtCore.QEvent.Type.PaletteChange:
            QtCore.QTimer.singleShot(0, self, self._restyle)  # not while Qt applies it

    def set_font(self, font) -> None:
        """Its type (the host's panel text), drawn at its zoom once it unfolds."""
        self._base_font = QtGui.QFont(font)
        self._zoomed()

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
        home = QtCore.QRect(self.at_share(self.size()), self.size())
        self.move(self.clear(home) if self.by_hand else self.aside(home))

    def set_share(self, x: float, y: float) -> None:
        """Its place, from the person: 0, 0 is the window's top left corner, 1, 1 its bottom
        right."""
        self.by_hand = True
        self.share = (min(max(x, 0.0), 1.0), min(max(y, 0.0), 1.0))
        self.did.emit(W.PLACE, self.share)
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
