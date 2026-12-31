"""Quick notes in the window (D68): the card, the offer a rule makes, the bubbles of the notes
said since the card opened, and the bridge that hears spoken words off the UI thread. The notes,
the queue and the rules are graphkit-core's (``notes``); the microphone and the speech server
``talk.dictation`` (the settings' ``[hearing]``); the optional cleaner ``talk.cleaning``.

The card is made for a series of notes (the owner, 2026-12-18): it opens **Ready**; Ctrl tapped
alone turns the microphone on and off; with it on, Space saves; with it off, Enter saves
(Shift+Enter: a new line). After a save it is Ready again; an empty note is not saved. **Pick**
(⌖, on by default) makes a click on a field of a card attach that field instead of changing it
(the host picks: ``toggle_target``). With **Close on save** ticked a note closes once it is saved
(D86); without, it is Ready for the next. ⤢ grows the card into **super-notes** (``supernotes``).
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable

from graphkit_core.emblems import Emblems, sign, things
from graphkit_core.mwidget import design as D
from graphkit_core.notes import (
    AROUND,
    TAGS,
    Folder,
    Note,
    Offer,
    amend,
    make_note,
    parse,
    target_name,
)
from graphkit_core.notes.statement import Op
from graphkit_core.talk.cleaning import NAME as CLEANER_NAME
from graphkit_core.talk.cleaning import CleanerConfig, clean
from graphkit_core.talk.dictation import Dictation, Speech, level, microphone, transcribe
from graphkit_core.talk.hearing import HearingConfig

from qt_graphkit._qt import Qt, QtCore, QtGui, QtWidgets, Signal
from qt_graphkit.widgets import arranger
from qt_graphkit.widgets.emblems import EmblemLayer
from qt_graphkit.widgets.look import follow, scheme_at, text_k, wear_icon
from qt_graphkit.widgets.overlays import window_room
from qt_graphkit.widgets.unfolding import strip_style

FOLD_LEAST = 80  # px of what is behind ⋯ that always show
LOOKS_MS = 200  # how often it looks at what is selected, and where what has a letter is


def note_style(scheme: str) -> str:
    """The note card's sheet, in design's roles, corners, borders and spacing."""
    c = D.COLOURS[D.scheme_of(scheme)]
    dim, info, ok = c["text-dim"], c["info"], c["ok"]
    thin, s1 = D.BORDER["thin"], D.space(1)
    big, tiny = D.radius("xlarge"), D.radius("tiny")
    quiet = D.rgba(dim, 60)

    def pt(n: float) -> float:
        return round(n * text_k(), 1)

    return f"""
QFrame#note {{ background: palette(window); border: {thin}px solid palette(mid);
    border-radius: {D.radius("large")}px; }}
{D.controls_qss(scheme, "QFrame#note")}
{D.popup_qss(scheme, within="QFrame#note")}
QFrame#note QWidget {{ font-size: {pt(15)}pt; }}
QLabel#notetitle {{ font-weight: bold; font-size: {pt(16)}pt; }}
QLabel#keys {{ color: {dim}; font-size: {pt(11)}pt; }}
{strip_style(1.5 * text_k(), scheme)}
QLabel#pill {{ border-radius: {big}px; padding: {thin}px {s1}px; background: {quiet}; }}
QLabel#pill[state="edit"] {{ background: {D.rgba(info, 90)}; }}
QLabel#pill[state="listening"] {{ background: {D.rgba(ok, 90)}; }}
QLabel#ctx {{ color: {dim}; font-size: {pt(12)}pt; }}
QPushButton#mic:checked {{ background: {D.rgba(ok, 90)}; border: {thin}px solid {ok}; }}
QProgressBar#level {{ border: {thin}px solid palette(mid); border-radius: {tiny}px; }}
QProgressBar#level::chunk {{ background: {ok}; }}
QProgressBar#level[clip="true"]::chunk {{ background: {c["error"]}; }}
"""


def bubble_style(scheme: str) -> str:
    """The bubbles' sheet: see-through raised surfaces, the one being changed outlined."""
    c = D.COLOURS[D.scheme_of(scheme)]
    thin, thick, s0, s2 = D.BORDER["thin"], D.BORDER["thick"], D.space(0), D.space(2)
    return f"""
QLabel#bubble {{ background: {D.rgba(c["surface-raised"], 205)}; color: {c["title"]};
    border-radius: {D.radius("xlarge")}px; border: {thin}px solid {c["border-strong"]};
    padding: {s0}px {s2}px; font-size: {10.5 * text_k():.1f}pt; }}
QLabel#bubble[editing="true"] {{ border: {thick}px solid {c["info"]};
    background: {D.rgba(c["accent-soft"], 235)}; }}
QLabel#bubble:hover {{ background: {D.rgba(c["pressed"], 235)}; border-color: {c["accent"]}; }}
"""


def polish(w: QtWidgets.QWidget) -> None:
    w.style().unpolish(w)
    w.style().polish(w)


class Hearer(QtCore.QObject):
    """Speech for one note: the microphone runs while ``listening``; every 1.5 s the sound so far
    is heard again (one request at a time), and once more, whole, when it stops."""

    heard = Signal(str, bool)  # words, final
    failed = Signal(str)

    def __init__(self, config: HearingConfig, parent: QtCore.QObject | None = None) -> None:
        super().__init__(parent)
        self.config = config
        self.dictation = Dictation(config)
        self.listening = False
        self.busy = False
        self.timer = QtCore.QTimer(self)
        self.timer.setInterval(1500)
        self.timer.timeout.connect(self._partial)
        self.hear: Callable[[bytes], str] = lambda sound: transcribe(self.config, sound)

    def start(self) -> None:
        try:
            self.dictation.start()
        except Exception as e:  # noqa: BLE001 - said in the card; the note goes on typed
            self.failed.emit(str(e))
            return
        self.listening = True
        self.timer.start()

    def stop(self) -> None:
        if not self.listening:
            return
        self.listening = False
        self.timer.stop()
        self._hear(self.dictation.stop(), True)

    def drop(self) -> None:
        self.listening = False
        self.timer.stop()
        self.dictation.stop()

    def _partial(self) -> None:
        if not self.busy:
            self._hear(self.dictation.sound(), False)

    def _hear(self, sound: bytes, final: bool) -> None:
        self.busy = True

        def work() -> None:
            try:
                self.heard.emit(self.hear(sound), final)
            except Exception as e:  # noqa: BLE001 - said in the card
                self.failed.emit(str(e))
            finally:
                self.busy = False

        threading.Thread(target=work, daemon=True).start()


class NoteCard(QtWidgets.QFrame):
    """A quick note (see the module's text). ``context()`` gives what goes with a note: nodes,
    where, state, source, activity, titles (names of what may be picked).

    Each thing the note is about (a selected node, a part that was picked) has a letter in a
    circle on it and before its name on the card, and the note keeps which letter stood for
    which thing (``graphkit_core.emblems``; D121). The host says where a thing is in the
    window (``where``: a node as "node:<id>", a picked part by its name)."""

    saved = Signal(object)  # Note (with an existing id when a bubble's note was changed)
    closed = Signal()
    cleaned = Signal(str, str)  # heard, cleaned (or "\\x00why" when it could not be)
    edit_left = Signal()  # a bubble's note is no longer being changed
    expanded = Signal(bool)  # super-notes on or off
    super_sent = Signal(str)  # a statement, as Markdown
    took = Signal(object)  # ops from spoken words, cleaned (super-notes)
    close_on_save_changed = Signal(bool)  # ticked or not, by the person
    resized = Signal()  # something in it folded out or in: its host places it again

    def __init__(
        self,
        parent: QtWidgets.QWidget,
        context: Callable[[], dict],
        speech: Speech,
        hearing: HearingConfig,
        listen_at_once: bool = False,
        cleaner: CleanerConfig | None = None,
        folder: Folder | None = None,
        close_on_save: bool = False,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("note")
        self.setAutoFillBackground(True)
        self._scheme = follow(self, lambda scheme: self.setStyleSheet(note_style(scheme)))
        self.context, self.speech = context, speech
        self.cleaner = cleaner if cleaner is not None and cleaner.ready else None
        self.folder, self.supers, self.big, self.relisten = folder, None, False, False
        self.by_hand = False  # the person dragged it elsewhere
        self.trigger = "by hand"
        self.count = 0  # notes saved since the card opened
        self.ctrl_down, self.ctrl_alone, self.save_when_heard = 0.0, False, False
        self.cleaned.connect(self._cleaned)
        self.took.connect(self._took)
        self.hearer = Hearer(hearing, self)
        self.hearer.heard.connect(self._heard)
        self.hearer.failed.connect(self._failed)
        self.targets: list[str] = []
        self.editing: Note | None = None  # the note a bubble handed back to change
        self.picking = True
        # the letters of what the note is about: which, where each is, and their circles
        self.emblems = Emblems()
        self.where: Callable[[str], QtCore.QRect | None] = lambda _thing: None
        self.layer = EmblemLayer(parent.window())
        self.layer.where = lambda thing: self.where(thing)
        self._lettered: dict[str, str] = {}
        self._attached_high: int | None = None  # of the list of what is attached, when last set
        self._looks = arranger.every(self, "emblems", LOOKS_MS, self._look_again)
        self._reset()

        col = QtWidgets.QVBoxLayout(self)
        s1, s2 = D.space(1), D.space(2)
        col.setContentsMargins(s2, s1, s2, s2)
        col.setSpacing(s1)
        top = QtWidgets.QHBoxLayout()
        title = QtWidgets.QLabel("Quick note")
        title.setObjectName("notetitle")
        self.pill = QtWidgets.QLabel()
        self.pill.setObjectName("pill")
        self.why = QtWidgets.QLabel("")
        self._look = follow(
            self.why, lambda s: self.why.setStyleSheet(f"color: {D.colour(s, 'mark')}")
        )
        self.why.setWordWrap(True)
        top.setSpacing(s1)
        top.addWidget(title)
        self.more = QtWidgets.QToolButton()
        self.more.setText("⋯")
        self.more.setCheckable(True)
        self.more.setToolTip("Tags, the context that goes with the note, and the options")
        self.more.toggled.connect(self._more)
        top.addWidget(self.more)
        self.grow = QtWidgets.QToolButton()
        self.grow.setText("⤢")
        self.grow.setCheckable(True)
        self.grow.setToolTip(
            "Super-notes: build a whole statement - points, levels, a cursor - then send it once"
        )
        self.grow.setVisible(folder is not None)
        self.grow.toggled.connect(self._grow)
        top.addWidget(self.grow)
        close = QtWidgets.QToolButton()
        close.setText("×")
        close.setToolTip("Close (Esc)")
        close.clicked.connect(self.cancel)
        top.addWidget(close)
        for b in (self.more, self.grow, close):  # flat, as in every card's title row
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            b.setAutoRaise(True)
            wear_icon(b)
            b.setIconSize(QtCore.QSize(D.space(3) + 2, D.space(3) + 2))
        top.addWidget(self.pill)
        top.addWidget(self.why, 1)
        col.addLayout(top)
        col.addWidget(self.band("Note"))

        self.text = QtWidgets.QPlainTextEdit()
        self.text.setPlaceholderText("Ctrl to speak, or type…")
        self.text.setFixedHeight(64)
        self.text.installEventFilter(self)
        self.text.textChanged.connect(self._can_save)
        col.addWidget(self.text)

        self.nodes = QtWidgets.QLabel()
        self.nodes.setObjectName("attached")
        self.nodes.setWordWrap(True)
        col.addWidget(self.nodes)
        self.pick = QtWidgets.QCheckBox("Pick: a click on a card's field attaches it")
        self.pick.setChecked(True)
        self.pick.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.pick.setToolTip("Pick: while on, a click on a card's field attaches it instead")
        self.pick.toggled.connect(self._pick)
        col.addWidget(self.pick)

        self.extra = QtWidgets.QWidget()  # folded behind ⋯
        ex = QtWidgets.QVBoxLayout(self.extra)
        ex.setContentsMargins(0, 0, 0, 0)
        ex.setSpacing(s1)
        ex.addWidget(self.band("Tags"))
        chips = QtWidgets.QHBoxLayout()
        self.tags: dict[str, QtWidgets.QPushButton] = {}
        for tg in TAGS:
            b = QtWidgets.QPushButton(tg)
            b.setCheckable(True)
            b.setObjectName("tag")
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            chips.addWidget(b)
            self.tags[tg] = b
        ex.addLayout(chips)
        ex.addWidget(self.band("Goes with it"))
        self.ctx = QtWidgets.QLabel()
        self.ctx.setObjectName("ctx")
        self.ctx.setWordWrap(True)
        ex.addWidget(self.ctx)
        self.options = QtWidgets.QVBoxLayout()  # the host's (``set_options``)
        ex.addLayout(self.options)
        self.fold = QtWidgets.QScrollArea()  # scrolls where the window is too low for all of it
        self.fold.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
        self.fold.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.fold.setWidgetResizable(True)
        self.fold.setWidget(self.extra)
        for w in (self.fold.viewport(), self.extra):
            w.setAutoFillBackground(False)
        self.fold.hide()
        col.addWidget(self.fold)

        self.status = QtWidgets.QLabel(
            "" if speech.can else f"Speaking is off here: {speech.why}. Type instead."
        )
        self.status.setObjectName("ctx")
        self.status.setWordWrap(True)
        self.status.setVisible(not speech.can)
        col.addWidget(self.status)

        bottom = QtWidgets.QHBoxLayout()
        self.level = QtWidgets.QProgressBar()
        self.level.setObjectName("level")
        self.level.setRange(0, 100)
        self.level.setTextVisible(False)
        self.level.setFixedHeight(6)
        self.level.setVisible(speech.can)
        if speech.can:
            self.level.setToolTip(f"🎙 {microphone() or 'the default microphone'}")
        self.close_on_save = QtWidgets.QCheckBox("Close on save")
        self.close_on_save.setChecked(close_on_save)
        self.close_on_save.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.close_on_save.setToolTip("Off: the note stays open, ready for the next one")
        self.close_on_save.toggled.connect(self.close_on_save_changed)
        bottom.addWidget(self.close_on_save)
        bottom.addWidget(self.level, 1)
        self.mic = QtWidgets.QPushButton("Speak")
        self.mic.setObjectName("mic")
        self.mic.setCheckable(True)
        self.mic.setEnabled(speech.can)
        self.mic.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.mic.setToolTip(
            "Ctrl (tapped alone) turns the microphone on and off"
            if speech.can
            else f"Speaking is off here: {speech.why}"
        )
        self.mic.toggled.connect(self._mic)
        bottom.addWidget(self.mic)
        self.keep = QtWidgets.QPushButton("Save")
        self.keep.setObjectName("save")
        self.keep.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.keep.clicked.connect(self.save)
        bottom.addWidget(self.keep)
        col.addLayout(bottom)
        self.keys = QtWidgets.QLabel()
        self.keys.setObjectName("keys")
        self.keys.setWordWrap(True)
        col.addWidget(self.keys)
        self.meter = QtCore.QTimer(self)
        self.meter.setInterval(100)
        self.meter.timeout.connect(self._meter)
        QtWidgets.QApplication.instance().installEventFilter(self)  # Ctrl taps, wherever focus is
        self.listen_at_once = listen_at_once and speech.can
        self.ready("Ready")

    def set_options(self, rows: list[QtWidgets.QWidget]) -> None:
        """The host's options for quick notes, behind ⋯ under the context: one place for all."""
        for w in (self.band("Options"), *rows):
            self.options.addWidget(w)

    @staticmethod
    def band(text: str) -> QtWidgets.QLabel:
        """The band over a group, as on every card."""
        label = QtWidgets.QLabel(text)
        label.setObjectName("strip")
        return label

    def use(self, listen_at_once: bool, cleaner: CleanerConfig | None) -> None:
        """The options as they are now: listening from the next note on, cleaning at once."""
        self.listen_at_once = listen_at_once and self.speech.can
        self.cleaner = cleaner if cleaner is not None and cleaner.ready else None

    # ---- state
    def _reset(self) -> None:
        self.typed, self.heard_raw, self.heard_any = "", [], False

    def edit(self, note: Note, add: bool = False) -> None:
        """Take a saved note back to change it (``add``: the cursor at its end, to say more)."""
        self.editing = note
        self.text.setPlainText(note.text + (" " if add and note.text else ""))
        self.text.moveCursor(
            QtGui.QTextCursor.MoveOperation.End if add else QtGui.QTextCursor.MoveOperation.Start
        )
        self.targets = list(note.targets)
        self.emblems = Emblems(note.letters)  # it goes on from the letters it had
        for t, b in self.tags.items():
            b.setChecked(t in note.tags)
        when = note.when[11:16]
        self.why.setText(
            ("adding to" if add else "changing") + f" the note of {when} · Esc: leave it"
        )
        self.ready("Adding" if add else "Editing")
        self.text.setFocus()

    def leave_edit(self) -> None:
        self.editing = None
        self.edit_left.emit()
        self.text.clear()
        self.targets = []
        self.emblems = Emblems()
        for b in self.tags.values():
            b.setChecked(False)
        self.why.setText("")
        self.ready("Ready")

    def ready(self, pill: str = "Ready") -> None:
        self.pill.setText(pill)
        self.pill.setVisible(pill != "Ready")  # ready is what an open note is
        self.pill.setProperty("state", "edit" if pill in ("Editing", "Adding") else "ready")
        polish(self.pill)
        self._keys()
        self.refresh()

    def _keys(self) -> None:
        on = self.hearer.listening
        if self.big:
            self.keys.setText(
                (
                    "Ctrl: mic off  ·  Space: add, keep listening"
                    if on
                    else "Ctrl: mic on  ·  Enter: add  ·  Shift+Enter: new line"
                )
                + "  ·  Tab / Shift+Tab: level  ·  ↑↓: cursor  ·  Alt+↑↓: move  ·  Del"
                "  ·  Home / End  ·  click: edit  ·  ⇤ ⇥ ○ at the left: rows, several at once"
                "  ·  Ctrl+Z / Ctrl+Shift+Z  ·  Ctrl +/−: size  ·  Ctrl+Enter: send"
                "  ·  Esc: smaller"
            )
            return
        self.keys.setText(
            ("Ctrl: mic off  ·  Space: save" if on else "Ctrl: mic on  ·  Enter: save")
            + "  ·  Shift+Enter: new line  ·  Esc: close"
        )

    def _more(self, on: bool) -> None:
        self.fold.setVisible(on)
        self.refresh()
        self._fit_fold(self.width())
        if not self.big:
            self.resized.emit()

    def _can_save(self) -> None:
        self.keep.setEnabled(self.big or self.has_something())

    def has_something(self) -> bool:
        return bool(self.text.toPlainText().strip() or self.targets or self.context()["nodes"])

    # ---- filling
    def open(self, trigger: str = "by hand", why: str = "", text: str = "") -> None:
        self.trigger = trigger
        self.why.setText(why)
        if text:
            self.text.setPlainText(text)
            self.text.moveCursor(QtGui.QTextCursor.MoveOperation.End)
        self.refresh()
        self.text.setFocus()
        if self.listen_at_once:
            self.mic.setChecked(True)

    def _pick(self, on: bool) -> None:
        self.picking = on
        self.refresh()

    def toggle_target(self, target: str) -> None:
        if target in self.targets:
            self.targets.remove(target)
        else:
            self.targets.append(target)
        self.refresh()

    def lettered(self) -> dict[str, str]:
        """What the note is about now, each thing with its letter."""
        return self.emblems.follow(things(self.context()["nodes"], self.targets))

    def _kept_letters(self) -> dict[str, str]:
        """What the note keeps: letter to thing, of what it is about now."""
        self.lettered()
        return self.emblems.kept()

    def _look_again(self) -> None:
        """What is selected may be another thing now, and what has a letter may have moved."""
        if self.lettered() != self._lettered:
            self.refresh()
        else:
            self.layer.place()

    def showEvent(self, event) -> None:  # noqa: N802 - Qt override
        super().showEvent(event)
        self._looks.start()

    def hideEvent(self, event) -> None:  # noqa: N802 - Qt override
        super().hideEvent(event)
        self._looks.stop()
        self.layer.clear()
        self._lettered = {}

    def refresh(self) -> None:
        c = self.context()
        letters = self._lettered = self.lettered()
        if self.isVisible():
            self.layer.show(letters)
        names = [target_name(x, c.get("titles", {})) for x in self.targets]
        attached = list(c["nodes"]) + names
        attached = [
            f"{sign(at)} {name}" for at, name in zip(letters.values(), attached, strict=True)
        ]
        self.nodes.setText(
            "📎 "
            + (", ".join(attached) if attached else "nothing attached: select nodes to attach them")
        )
        high = self.nodes.heightForWidth(max(self.nodes.width(), 1))
        if high != self._attached_high:  # the list takes more lines, or fewer: the card follows
            grew, self._attached_high = self._attached_high is not None, high
            if grew and self.isVisible() and not self.big:
                self.resized.emit()
        activity = c.get("activity")
        doing = " → ".join(activity.last(3)) if activity else ""
        state = c.get("state", {})
        around = " · ".join(str(state[k]) for k in AROUND if state.get(k))
        lines = (f"doing: {doing or 'nothing yet'}", f"where: {c.get('where', '')}", around)
        self.ctx.setText("\n".join((*(x for x in lines if x), c.get("source", ""))))
        self._can_save()
        self.fit()

    def needed(self, width: int) -> int:
        """The height the card wants at ``width`` (styled first, or it is guessed short). What is
        behind ⋯ gets what the window has left, and scrolls."""
        self.ensurePolished()
        self._fit_fold(width)
        return self._wants(width)

    def _fit_fold(self, width: int) -> None:
        if self.fold.isHidden():
            return
        sides = self.layout().contentsMargins()
        inner = width - sides.left() - sides.right()
        self.extra.ensurePolished()
        lay = self.extra.layout()
        lay.activate()
        full = max(lay.heightForWidth(inner), self.extra.minimumSizeHint().height())
        if self.big:
            room = self.height() // 3
        else:
            self.fold.setFixedHeight(0)
            room = window_room(self.window()).height() - 2 * D.space(2) - self._wants(width)
        self.fold.setFixedHeight(min(full, max(room, FOLD_LEAST)))

    def _wants(self, width: int) -> int:
        lay = self.layout()
        lay.activate()
        hfw = lay.heightForWidth(width) if lay.hasHeightForWidth() else 0
        return max(hfw, self.sizeHint().height())

    def fit(self) -> None:
        if self.big or not self.isVisible() or self.layout() is None:
            return
        self.layout().activate()
        g = self.geometry()
        g.setHeight(self.needed(g.width()))
        self.setGeometry(g)

    # ---- super-notes: the card grows into the statement, the speak/type box, the repeat-back
    def _grow(self, on: bool) -> None:
        if on and self.supers is None:
            from qt_graphkit.widgets.supernotes import SuperPanels

            self.supers = SuperPanels(self.folder, self)
            self.supers.sent.connect(self.super_sent)
            self.supers.changed.connect(self._keys)
            self.supers.repeat_shown.connect(lambda _shown: self.big and self.expanded.emit(True))
            self.supers.zoomed.connect(self._zoomed)
            self.supers.editor_closed = self.text.setFocus
            self.layout().insertWidget(1, self.supers, 1)
        self.big = on
        if self.supers is not None:
            self.supers.setVisible(on)
        self.text.setFixedHeight(96 if on else 64)
        self._zoomed(self.supers.k if on and self.supers else 1.0)
        self.text.setPlaceholderText(
            'Ctrl to speak, or type; say "tab", "untab", "next point", "go to start"…'
            if on
            else "Ctrl to speak, or type…"
        )
        self.fold.setVisible(False)
        self.close_on_save.setVisible(not on)  # a statement is sent, not saved
        self.more.setChecked(False)
        self.keep.setText("Add" if on else "Save")
        self.keep.setToolTip("Add what is typed to the statement (Enter)" if on else "Save (Enter)")
        self.ready("Statement" if on else "Ready")
        self.expanded.emit(on)
        self.text.setFocus()

    def _zoomed(self, k: float) -> None:
        self.text.setStyleSheet(f"font-size: {round(16 * k)}px" if self.big else "")

    def _take_typed(self) -> None:
        words = self.text.toPlainText().strip()
        if words and self.supers is not None:
            self.supers.take(words, spoken=False)
            self.text.clear()
            self.typed = ""
            self.ready("Added ✓")

    def _took(self, ops: list[Op]) -> None:
        if self.supers is None:
            return
        if self.typed:
            self.supers.take(self.typed, spoken=False)
        self.supers.take_ops(ops, spoken=True)
        self.text.clear()
        self.typed = ""
        self.ready("Added ✓" if ops else "Statement")
        if self.relisten:
            self.relisten = False
            self.mic.setChecked(True)

    # ---- keys: Ctrl tapped alone, Space and Enter, and super-notes' keys
    def eventFilter(self, obj, e) -> bool:  # noqa: N802 - Qt override
        kind = e.type()
        if kind == QtCore.QEvent.Type.KeyPress:
            if e.key() == Qt.Key.Key_Control:
                if not e.isAutoRepeat():
                    self.ctrl_down, self.ctrl_alone = time.monotonic(), True
                return False
            self.ctrl_alone = False
            if obj is self.text and e.key() == Qt.Key.Key_Escape:
                self._escape()
                return True
            if obj is self.text and self.big:
                return self._super_key(e)
            if obj is self.text:
                if e.key() == Qt.Key.Key_Space and self.hearer.listening:
                    self.save()  # mic on: Space saves
                    return True
                if e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                    if e.modifiers() & Qt.KeyboardModifier.ShiftModifier:
                        return False  # a new line
                    self.save()
                    return True
        elif (
            kind == QtCore.QEvent.Type.KeyRelease
            and e.key() == Qt.Key.Key_Control
            and not e.isAutoRepeat()
        ):
            if self.ctrl_alone and time.monotonic() - self.ctrl_down < 0.6 and self.speech.can:
                self.mic.setChecked(not self.mic.isChecked())
            self.ctrl_alone = False
        elif kind == QtCore.QEvent.Type.MouseButtonPress:
            self.ctrl_alone = False
        return False

    def _super_key(self, e) -> bool:
        k, mods = e.key(), e.modifiers()
        ctrl = mods & Qt.KeyboardModifier.ControlModifier
        supers = self.supers
        if ctrl and k in (Qt.Key.Key_Plus, Qt.Key.Key_Equal):
            supers.zoom(1)
            return True
        if ctrl and k == Qt.Key.Key_Minus:
            supers.zoom(-1)
            return True
        if ctrl and k == Qt.Key.Key_0:
            supers.zoom_reset()
            return True
        if ctrl and k in (Qt.Key.Key_Z, Qt.Key.Key_Y) and not self.text.toPlainText().strip():
            redo = k == Qt.Key.Key_Y or bool(mods & Qt.KeyboardModifier.ShiftModifier)
            if supers.undo_step(back=not redo):
                self.ready("Redone" if redo else "Undone")
            else:
                self.ready("Nothing to redo" if redo else "Nothing to undo")
            return True
        if k in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and ctrl:
            supers.send()
            return True
        if k == Qt.Key.Key_Space and self.hearer.listening:
            self.relisten = True  # take what was said, and go on listening
            self.mic.setChecked(False)
            return True
        if (
            k in (Qt.Key.Key_Return, Qt.Key.Key_Enter)
            and not mods & Qt.KeyboardModifier.ShiftModifier
        ):
            self.save()
            return True
        if k in (
            Qt.Key.Key_Tab,
            Qt.Key.Key_Backtab,
            Qt.Key.Key_Up,
            Qt.Key.Key_Down,
            Qt.Key.Key_Delete,
            Qt.Key.Key_Home,
            Qt.Key.Key_End,
        ):
            return supers.key(e, not self.text.toPlainText().strip())
        return False

    def _mic(self, on: bool) -> None:
        if on:
            self.typed = self.text.toPlainText().rstrip()
            self.hearer.start()
            if not self.hearer.listening:
                with QtCore.QSignalBlocker(self.mic):
                    self.mic.setChecked(False)
                return
            self.meter.start()
            self.mic.setText("❚❚ Pause")
            self.pill.setText("Listening")
            self.pill.show()
            self.pill.setProperty("state", "listening")
            self._status("", "text-dim")
        else:
            self.hearer.stop()
            self.meter.stop()
            self.level.setValue(0)
            self.mic.setText("Speak")
            self.pill.setText("Hearing…")
            self.pill.show()
            self.pill.setProperty("state", "ready")
        polish(self.pill)
        self._keys()
        self.text.setFocus()

    def _meter(self) -> None:
        lv, clipped = level(self.hearer.dictation.sound())
        self.level.setValue(int(lv * 100))
        self.level.setProperty("clip", clipped)
        polish(self.level)
        if clipped:
            self._status("too loud - the microphone clips; lower its input level", "error")

    def _failed(self, why: str) -> None:
        self._status(f"not heard: {why}", "error")
        if self.save_when_heard:
            self.save_when_heard = False
            self._save_now()

    def _heard(self, words: str, final: bool) -> None:
        if words:
            self.heard_any = True
            self.text.setPlainText((self.typed + " " + words).strip())
            self.text.moveCursor(QtGui.QTextCursor.MoveOperation.End)
        if not final:
            return
        if self.big:  # super-notes: commands taken out by rule before any cleaning
            self.text.setPlainText(self.typed)
            ops = parse(words) if words else []
            if self.cleaner is not None and any(o.kind == "text" for o in ops):
                cleaner = self.cleaner

                def work(ops=ops) -> None:
                    out = []
                    for o in ops:
                        if o.kind == "text":
                            try:
                                o = Op("text", clean(cleaner, o.text), o.flag)
                            except Exception:  # noqa: BLE001 - the words stay as heard
                                pass
                        out.append(o)
                    self.took.emit(out)

                threading.Thread(target=work, daemon=True).start()
            else:
                self.took.emit(ops)
            return
        if words and self.cleaner is not None:
            cleaner = self.cleaner

            def work(words=words) -> None:
                try:
                    self.cleaned.emit(words, clean(cleaner, words))
                except Exception as e:  # noqa: BLE001 - the words stay as heard
                    self.cleaned.emit(words, f"\x00{e}")

            threading.Thread(target=work, daemon=True).start()
            return
        if words:
            self.heard_raw.append(words)
        self._after_hearing("" if words else "no speech heard")

    def _cleaned(self, words: str, cleaned: str) -> None:
        self.heard_raw.append(words)
        if cleaned.startswith("\x00"):
            note = f"not cleaned ({cleaned[1:][:50]})"
        else:
            text = self.text.toPlainText()
            if words in text:
                self.text.setPlainText(text.replace(words, cleaned))
                self.text.moveCursor(QtGui.QTextCursor.MoveOperation.End)
            note = f"cleaned by {CLEANER_NAME}"
        self._after_hearing(note)

    def _after_hearing(self, note: str) -> None:
        self._status(note, "text-dim")
        if self.save_when_heard:
            self.save_when_heard = False
            self._save_now()
        else:
            self.ready("Ready")

    def _status(self, text: str, color: str) -> None:
        self.status.setText(text)
        self.status.setStyleSheet(f"color: {color}")
        self.status.setVisible(bool(text))
        self.fit()

    # ---- ending a note, and the card
    def save(self) -> None:
        if self.big:
            if self.hearer.listening:
                self.relisten = False
                self.mic.setChecked(False)  # what was heard goes in when it is heard
            else:
                self._take_typed()
            return
        if self.hearer.listening:
            self.save_when_heard = True  # the last words first
            self.mic.setChecked(False)
            return
        self._save_now()

    def _save_now(self) -> None:
        if not self.has_something():
            self.ready("Nothing to save")
            return
        c = self.context()
        note = make_note(
            self.text.toPlainText(),
            nodes=c["nodes"],
            tags=[t for t, b in self.tags.items() if b.isChecked()],
            activity=c.get("activity"),
            where=c.get("where", ""),
            state=c.get("state", {}),
            source=c.get("source", ""),
            trigger=self.trigger,
            spoken=self.heard_any,
            targets=self.targets,
            heard=" / ".join(self.heard_raw),
            letters=self._kept_letters(),
        )
        changed = self.editing is not None
        if changed:
            note = amend(self.editing, note)
            self.editing = None
        self.saved.emit(note)
        self.count += 0 if changed else 1
        if self.close_on_save.isChecked():
            self.cancel()
            return
        # ready for the next one: the words, attachments and tags go; the card stays
        self.text.clear()
        self.targets = []
        self.emblems = Emblems()  # and its letters begin again
        for b in self.tags.values():
            b.setChecked(False)
        self._reset()
        self.why.setText("")
        self.trigger = "by hand"
        self.ready("Changed ✓" if changed else f"Saved ✓ {self.count}")
        QtCore.QTimer.singleShot(
            1500,
            self,
            lambda: self.pill.text().startswith(("Saved", "Changed")) and self.ready("Ready"),
        )

    def _escape(self) -> None:
        if self.big:
            self.grow.setChecked(False)
        elif self.editing is not None:
            self.leave_edit()
        else:
            self.cancel()

    def cancel(self) -> None:
        self.hearer.drop()
        QtWidgets.QApplication.instance().removeEventFilter(self)
        self.closed.emit()

    # ---- moving it by its empty parts
    def mousePressEvent(self, e) -> None:  # noqa: N802 - Qt override
        self._drag = e.globalPosition() - QtCore.QPointF(self.pos())

    def mouseMoveEvent(self, e) -> None:  # noqa: N802 - Qt override
        if getattr(self, "_drag", None) is not None:
            to = (e.globalPosition() - self._drag).toPoint()
            far = (to - self.pos()).manhattanLength() >= QtWidgets.QApplication.startDragDistance()
            if self.by_hand or far:  # a click that trembles is no drag
                self.by_hand = True
                self.move(to)

    def mouseReleaseEvent(self, e) -> None:  # noqa: N802 - Qt override
        self._drag = None


class OfferToast(QtWidgets.QFrame):
    """The app offering a note: a line at the top centre, gone by itself after a while."""

    accepted = Signal(object)  # Offer

    def __init__(self, parent: QtWidgets.QWidget, offer: Offer, seconds: float = 9) -> None:
        super().__init__(parent)
        self.setObjectName("offer")
        self.setAutoFillBackground(True)
        self.setStyleSheet(
            f"QFrame#offer {{ border: {D.BORDER['thin']}px solid {D.colour(scheme_at(), 'mark')};"
            f" border-radius: {D.radius('large')}px;"
            " background: palette(window); }"
            f" QFrame#offer QWidget {{ font-size: {12 * text_k():.1f}pt; }}"
        )
        self.offer = offer
        row = QtWidgets.QHBoxLayout(self)
        row.setContentsMargins(D.space(2), D.space(0), D.space(1), D.space(0))
        row.addWidget(QtWidgets.QLabel("✎  " + offer.prompt), 1)
        yes = QtWidgets.QPushButton("Note it")
        yes.clicked.connect(lambda: (self.accepted.emit(offer), self.deleteLater()))
        row.addWidget(yes)
        no = QtWidgets.QToolButton()
        no.setText("×")
        no.clicked.connect(self.deleteLater)
        row.addWidget(no)
        QtCore.QTimer.singleShot(int(seconds * 1000), self, self.deleteLater)


class Bubbles(QtWidgets.QWidget):
    """The notes said since the card opened, as a stack of see-through bubbles (the newest at
    the bottom, older ones pushed up and fainter). A click offers: add to it, change it, delete
    it; hovering shows all its words. Gone when the card closes."""

    chosen = Signal(str, object)  # "add" | "edit" | "delete", Note
    MAX = 7

    def __init__(self, parent: QtWidgets.QWidget) -> None:
        super().__init__(parent)
        self.setObjectName("bubbles")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self._scheme = follow(self, lambda scheme: self.setStyleSheet(bubble_style(scheme)))
        self.notes: list[Note] = []
        self.col = QtWidgets.QVBoxLayout(self)
        self.col.setContentsMargins(0, 0, 0, 0)
        self.col.setSpacing(D.space(0))
        self.bottom_left = QtCore.QPoint(14, 0)
        self.ms = 0
        self.marked: str | None = None  # the note being changed, outlined
        self.w = 320
        self.hide()

    def mark(self, note_id: str | None) -> None:
        self.marked = note_id
        self._build(rise=False)

    def put(self, note: Note) -> None:
        """A new note rises in at the bottom; a changed one stays where it was."""
        for i, n in enumerate(self.notes):
            if n.id == note.id:
                self.notes[i] = note
                self._build(rise=False)
                return
        self.notes.append(note)
        self._build(rise=True)

    def drop(self, note_id: str) -> None:
        self.notes = [n for n in self.notes if n.id != note_id]
        self._build(rise=False)

    def anchor(self, bottom_left: QtCore.QPoint, ms: int, width: int = 320) -> None:
        self.bottom_left, self.ms = bottom_left, ms
        if width != self.w:
            self.w = width
            self._build(rise=False)
            return
        self._place(False)

    def bubbles(self) -> list[QtWidgets.QLabel]:
        out = [self.col.itemAt(i).widget() for i in range(self.col.count())]
        return [b for b in out if b is not None]

    def _build(self, rise: bool) -> None:
        while self.col.count():
            w = self.col.takeAt(0).widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()
        shown = self.notes[-self.MAX :]
        for age, n in enumerate(reversed(shown)):  # age 0: the newest
            b = QtWidgets.QLabel(self._words(n))
            b.setObjectName("bubble")
            b.setProperty("editing", n.id == self.marked)
            b.setWordWrap(True)
            b.setFixedWidth(self.w)
            changed = " · changed" if n.edited else ""
            b.setToolTip(f"{n.when[11:16]}{changed}\n{n.text or '(no words)'}")
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            fade = QtWidgets.QGraphicsOpacityEffect(b)
            fade.setOpacity(max(0.35, 0.92 - 0.1 * age))
            b.setGraphicsEffect(fade)
            b.note = n  # type: ignore[attr-defined]
            b.mousePressEvent = lambda e, n=n, b=b: self._menu(n, b)
            self.col.insertWidget(0, b)
            b.ensurePolished()  # its padding counts in its height
        self.setVisible(bool(shown))
        self._place(rise)

    @staticmethod
    def _words(n: Note) -> str:
        t = n.text or "(no words) " + ", ".join(n.targets or n.nodes)
        return (t[:110] + "…") if len(t) > 110 else t

    def height_needed(self) -> int:
        self.ensurePolished()  # the bubbles' padding counts
        bs = self.bubbles()
        return sum(b.heightForWidth(self.w) for b in bs) + self.col.spacing() * max(0, len(bs) - 1)

    def _place(self, rise: bool) -> None:
        h = self.height_needed()
        end = QtCore.QRect(self.bottom_left.x(), self.bottom_left.y() - h, self.w, h)
        if rise and self.ms and self.isVisible():
            a = QtCore.QPropertyAnimation(self, b"geometry", self)
            a.setDuration(self.ms)
            a.setEasingCurve(QtCore.QEasingCurve.Type.OutCubic)
            a.setStartValue(end.translated(0, 40))
            a.setEndValue(end)
            a.start(QtCore.QAbstractAnimation.DeletionPolicy.DeleteWhenStopped)
        else:
            self.setGeometry(end)
        self.raise_()

    def _menu(self, n: Note, b: QtWidgets.QWidget) -> None:
        m = QtWidgets.QMenu(self)
        for kind, label in (("add", "Add to it"), ("edit", "Change it"), ("delete", "Delete it")):
            m.addAction(label).triggered.connect(
                lambda _=False, kind=kind: self.chosen.emit(kind, n)
            )
        m.exec(b.mapToGlobal(QtCore.QPoint(b.width() + 4, 0)))


__all__ = ["Bubbles", "Hearer", "NoteCard", "OfferToast"]
