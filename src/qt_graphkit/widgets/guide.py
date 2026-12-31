"""Guided display, drawn (the rules are ``graphkit_core.guide``): an agent's own pointer, the light
around what it points at, its callout, and the marker that says it is driving.

``GuideDisplay`` draws them over a host's window and keeps the window's **named targets**. A host
registers what can be pointed at:

    display = GuideDisplay(window)
    guide = display.guide                      # graphkit_core.guide.Guide; guide_tools(guide)
    display.add("lenses.show", "Show in view", pane.show_button, safe=True)
    display.add("lenses.accept", "The claim is right", pane.accept_button)  # the person's to press
    display.add_list("lenses.members", "Members", pane.members, safe=True)
    display.add_nodes(graph_widget)

    display.add_places(evidence_windows)                            # lines of the code shown

``safe`` says that pressing it only changes what is shown; left out, only the person may press.
A list's rows are targets too (``lenses.members:<row>``), and so are the shown nodes
(``node:<id>``), and the places of a host's pages (``code:lines=1758``; ``Places``), which the
guide scrolls to by itself. At such a place the pointer stands in the page's margin and points
right, so it covers no code.

The parts are small child widgets of the window, so they cover its docks and cards alike. The
pointer and the light let every click through. ``talk_panel`` (``widgets.talk``, D40) has the
person's choices for Speaking, Listening and Selecting; a host shows it, and gives
``guide.talk`` a voice. While the open callout has a rest to be spoken (D42), its More button and
the **Space** key read it or stop it. The key then presses no button and does not pause the guide;
in a box for typing it stays a space. What is in another window (a detached panel, a
dialog) cannot be pointed at.

**While a voice leads a guide script** (D101) the callout shows the voice's own words, and they
glide along with it, as in the presenter's window. Above them stand the voice's name and a mark that
moves with how loud it is (D102). An agent's callout keeps its text: what the
voice says of that may be only a summary.

**While a script leads** the box goes along from step to step and points by itself
(``widgets.box_leader``, D103). It holds the explanation; the question stands in the window that
leads, if one is open (``lead_from``). The person can shrink it to a few bars that move with the
voice.
"""

from __future__ import annotations

import html as html_
import math
import re
import time
from collections.abc import Callable, Iterable, Iterator, Sequence
from contextlib import AbstractContextManager, nullcontext
from dataclasses import dataclass, replace
from typing import Protocol

from graphkit_core import screen_map as M
from graphkit_core.components import words as W
from graphkit_core.components.events import Event
from graphkit_core.cues import Cue
from graphkit_core.floating import DRAGS, LEFT, MOVE, OPTIONS, RIGHT, press
from graphkit_core.guide import (
    AN_AGENT,
    CLOSED,
    HIDDEN,
    IDLE,
    OFFERED,
    PAUSED,
    STOPPED,
    Guide,
    Target,
)
from graphkit_core.mwidget import design as D
from graphkit_core.options import Choices
from graphkit_core.screen_map import LARGE, ScreenMap, area, framed
from graphkit_core.space import Rect, clear_place
from graphkit_core.speaking_box.forms import BOTH, NEXT, ONLY_BARS, ONLY_FACE, SIZE, may_shrink
from graphkit_core.speaking_box.lines import things
from graphkit_core.speaking_box.referred import ALONE, INSTEAD, Around
from graphkit_core.spoken_answers import SpokenAnswers
from graphkit_core.talk import STOP_READING
from graphkit_core.talk.controls import SAID

from qt_graphkit._qt import Qt, QtCore, QtGui, QtWidgets
from qt_graphkit.widgets.accordion import Accordion
from qt_graphkit.widgets.box_leader import BoxLeader
from qt_graphkit.widgets.channel import WINDOW, channel, component_of, tell, way_back
from qt_graphkit.widgets.cues import CueLayer
from qt_graphkit.widgets.look import scheme_at
from qt_graphkit.widgets.marks import MarkLayer
from qt_graphkit.widgets.mpanels import Panel
from qt_graphkit.widgets.mwidget import MWidgetCardBody
from qt_graphkit.widgets.options import Options
from qt_graphkit.widgets.overlays import FloatingCard, room_above, window_room
from qt_graphkit.widgets.pointing import Light, Through, drawn, plain
from qt_graphkit.widgets.receding import Receding
from qt_graphkit.widgets.sequence import blend
from qt_graphkit.widgets.spoken import BEAT_MS, BRIGHTER, Page
from qt_graphkit.widgets.talk import TalkPanel, add_targets
from qt_graphkit.widgets.voice_mark import AvatarFace, VoiceBars, VoiceMark

# design's agent role (D69): not the selection's colour, so the guide is never taken for one
ACCENT = D.colour("dark", "agent")
MARGIN = 10  # px between the guide's parts, and to the window's edge
GLIDE_MS = 450
FOLLOW_MS = 100  # how often the light checks where its target is now
BOX_WIDTH = 24  # em, at most
MARK = 1.5  # the voice's mark, against the height of its name
SMALL = (2.1, 0.67)  # em: the bars of the box in its small form
FACE, PLUS = 1.07, 1.35  # there, against the text: the face, and the button that opens it again
SPOKEN = 1.15  # the voice's words, against the callout's text
TALLEST = 0.5  # of the window: how high they stand at most; longer ones scroll along
BOX_WIDEST = 38  # em: for a long piece of code, before it is broken
LONG_WORD = 14  # characters: a longer one may be broken, so that nothing is cut off
MOST_NODES = 1500  # looked at for the map of the window: of more, each is too small to matter
DEAF_MS = 400  # a new callout's choices take no click for so long: a double click is one answer
SETTLE_MS = 150  # after a page's panel last moved, before the talk panel steps aside
LEAST_SEEN = 60  # pixels that differ before a person sees that something changed
FAINT = 24  # of 255: a smaller difference in a pixel is not seen
BREAK = "\u200b"  # takes no room; a line may break there
_MODIFIERS = (
    Qt.Key.Key_Control,
    Qt.Key.Key_Shift,
    Qt.Key.Key_Alt,
    Qt.Key.Key_AltGr,
    Qt.Key.Key_Meta,
    Qt.Key.Key_CapsLock,
    Qt.Key.Key_Print,
)


def typed_into(w: QtWidgets.QWidget) -> bool:
    """Whether keys typed at ``w`` are text: a box for typing, or a text being edited in a view."""
    if isinstance(w, QtWidgets.QLineEdit | QtWidgets.QTextEdit | QtWidgets.QPlainTextEdit):
        return not w.isReadOnly()
    if isinstance(w, QtWidgets.QComboBox):
        return w.isEditable()
    if isinstance(w, QtWidgets.QGraphicsView) and w.scene() is not None:
        item = w.scene().focusItem()
        if isinstance(item, QtWidgets.QGraphicsProxyWidget):
            inner = item.widget().focusWidget() if item.widget() is not None else None
            return inner is not None and typed_into(inner)
        editable = Qt.TextInteractionFlag.TextEditable
        return isinstance(item, QtWidgets.QGraphicsTextItem) and bool(
            item.textInteractionFlags() & editable
        )
    return isinstance(w, QtWidgets.QAbstractSpinBox)


def png_bytes(image: QtGui.QImage, max_side: int) -> bytes:
    """``image`` as PNG, scaled so its longer side is at most ``max_side`` pixels."""
    if max(image.width(), image.height()) > max_side:
        image = image.scaled(
            max_side,
            max_side,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
    buf = QtCore.QBuffer()
    buf.open(QtCore.QIODevice.OpenModeFlag.WriteOnly)
    image.save(buf, "PNG")
    return bytes(buf.data())


def seen_apart(before: QtGui.QImage, after: QtGui.QImage) -> bool:
    """Whether a person sees a difference between two pictures of the same thing."""
    if before.size() != after.size():
        return True
    kind = QtGui.QImage.Format.Format_RGB32
    # as wide as whole groups of four: a row of the grey picture then has no unused bytes at its
    # end, which hold anything and would count as a change
    apart = QtGui.QImage((before.width() + 3) // 4 * 4, before.height(), kind)
    apart.fill(QtGui.QColor("black"))
    p = QtGui.QPainter(apart)
    p.drawImage(0, 0, before.convertToFormat(kind))
    p.setCompositionMode(QtGui.QPainter.CompositionMode.CompositionMode_Difference)
    p.drawImage(0, 0, after.convertToFormat(kind))
    p.end()
    image = apart.convertToFormat(QtGui.QImage.Format.Format_Grayscale8)
    grey = bytes(image.constBits())  # ``image`` is kept: its bits go with it
    return len(grey) - len(grey.translate(None, bytes(range(FAINT, 256)))) >= LEAST_SEEN


class Places(Protocol):
    """Places on a host's pages, as targets: names that begin with ``prefix`` (a page of code's
    lines: ``widgets.evidence``). Rectangles are in the window's coordinates."""

    prefix: str
    moved: QtCore.Signal  # a page scrolled
    stands: QtCore.Signal  # a page's panel came, went, moved or has another size

    def targets(self, limit: int) -> list[Target]: ...
    def summary(self) -> Target | None: ...  # the one that stands for all of them
    def target(self, name: str) -> Target | None: ...
    def widget(self, name: str) -> QtWidgets.QWidget | None: ...
    def rect(self, name: str, clamp: bool = False) -> QtCore.QRect | None: ...
    def tip(self, name: str, rect: QtCore.QRect) -> QtCore.QPoint: ...
    def frame(self, name: str) -> QtCore.QRect | None: ...  # the page's panel
    def stand(self) -> tuple[list[QtCore.QRect], list[QtCore.QRect]]: ...  # panels, their buttons
    def page_rect(self, name: str) -> QtCore.QRect | None: ...  # the part of it that scrolls
    def keep_clear(self, name: str) -> list[QtCore.QRect]: ...  # what no callout should cover
    def bring(self, name: str, ms: int) -> None: ...  # scroll there
    def halt(self) -> None: ...
    def at(self, widget: QtWidgets.QWidget, pos: QtCore.QPoint) -> str | None: ...
    def facts(self, name: str) -> dict: ...
    def watch(self, name: str, pressed: Callable[[], None]) -> Callable[[], None]: ...
    def marks_changed(self) -> None: ...
    def own(self, obj: QtWidgets.QWidget) -> bool: ...  # a click there keeps the guide going


class Pointer(Through):
    """The agent's pointer: an arrow whose tip is at ``tip()``. ``sideways``: it points right,
    from the margin of a page, beside a line."""

    EDGE = 3  # px around the arrow, for its outline
    SHAPE = ((0, 0), (0, 25), (6, 19), (11, 29), (15, 27), (11, 18), (19, 18))
    RIGHT = ((24, 9), (13, 0), (13, 5), (0, 5), (0, 13), (13, 13), (13, 18))

    def __init__(self, window: QtWidgets.QWidget) -> None:
        super().__init__(window)
        self.setObjectName("guide-pointer")
        self.sideways = False
        self._fit()

    def _fit(self) -> None:
        shape = self.RIGHT if self.sideways else self.SHAPE
        width, height = (max(p[i] for p in shape) + 2 * self.EDGE for i in (0, 1))
        self.resize(width, height)

    def _tip(self) -> QtCore.QPoint:
        x, y = (self.RIGHT if self.sideways else self.SHAPE)[0]
        return QtCore.QPoint(x + self.EDGE, y + self.EDGE)

    def tip(self) -> QtCore.QPoint:
        return self.pos() + self._tip()

    def move_tip(self, at: QtCore.QPoint) -> None:
        self.move(at - self._tip())

    def turn(self, sideways: bool) -> None:
        if sideways != self.sideways:
            at = self.tip()
            self.sideways = sideways
            self._fit()
            self.move_tip(at)
            self.update()

    def paintEvent(self, _event) -> None:  # noqa: N802 - Qt override
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        p.translate(self.EDGE, self.EDGE)
        shape = self.RIGHT if self.sideways else self.SHAPE
        pen = QtGui.QPen(QtGui.QColor("white"), 2)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        p.setBrush(QtGui.QColor(ACCENT))
        p.drawPolygon(QtGui.QPolygonF([QtCore.QPointF(x, y) for x, y in shape]))
        p.end()


class _Part(QtWidgets.QFrame):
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


def markdown_html(text: str, font: QtGui.QFont) -> tuple[str, int]:
    """An agent's Markdown as rich text in ``font``, and how wide it is unwrapped. HTML in it is
    shown as written; a picture becomes its description and a link its words, so nothing is
    fetched or opened."""
    doc = QtGui.QTextDocument()
    doc.setDefaultFont(font)
    feature = QtGui.QTextDocument.MarkdownFeature
    doc.setMarkdown(text, feature.MarkdownDialectCommonMark | feature.MarkdownNoHTML)
    pieces = []
    block = doc.begin()
    while block.isValid():
        it = block.begin()
        while not it.atEnd():
            piece = it.fragment()
            form = piece.charFormat()
            if form.isImageFormat() or form.isAnchor():
                pieces.append((piece.position(), piece.length(), form))
            it += 1
        block = block.next()
    cursor = QtGui.QTextCursor(doc)
    for start, length, form in reversed(pieces):  # from the end: the places before stay
        cursor.setPosition(start)
        cursor.setPosition(start + length, QtGui.QTextCursor.MoveMode.KeepAnchor)
        if form.isImageFormat():
            said = form.property(QtGui.QTextFormat.Property.ImageAltText)
            cursor.insertText(str(said or "(a picture)"), QtGui.QTextCharFormat())
        else:
            plain = QtGui.QTextCharFormat(form)
            for prop in (
                QtGui.QTextFormat.Property.IsAnchor,
                QtGui.QTextFormat.Property.AnchorHref,
                QtGui.QTextFormat.Property.AnchorName,
                QtGui.QTextFormat.Property.TextUnderlineStyle,
                QtGui.QTextFormat.Property.FontUnderline,
                QtGui.QTextFormat.Property.ForegroundBrush,
            ):
                plain.clearProperty(prop)
            cursor.setCharFormat(plain)
    _breakable(doc)
    html = doc.toHtml()
    doc.setTextWidth(-1)
    return html, round(doc.idealWidth() - 2 * doc.documentMargin())


def _breakable(doc: QtGui.QTextDocument) -> None:
    """Let every line of ``doc`` be wrapped: a block of code too, and a word longer than
    ``LONG_WORD`` after its punctuation, or anywhere if it has none."""
    whole = QtGui.QTextBlockFormat()
    whole.setNonBreakableLines(False)
    block, breaks = doc.begin(), []
    while block.isValid():
        QtGui.QTextCursor(block).mergeBlockFormat(whole)
        text, run = block.text(), 0  # UTF-16 is near enough: a break is only an offer
        if text.isascii():  # in other text a position may not be a character's
            word = 0
            for i, c in enumerate(text):
                if c.isspace():
                    word = run = 0
                    continue
                word, run = word + 1, run + 1
                ahead = len(text[i + 1 :].split(None, 1)[0]) if text[i + 1 : i + 2].strip() else 0
                if (
                    word + ahead > LONG_WORD
                    and ahead
                    and ((run >= 4 and c in "_(),.:;/\\<>=-+&|") or run >= LONG_WORD)
                ):
                    breaks.append(block.position() + i + 1)
                    run = 0
        block = block.next()
    cursor = QtGui.QTextCursor(doc)
    for at in reversed(breaks):
        cursor.setPosition(at)
        cursor.insertText(BREAK)


def _parents(w: QtWidgets.QWidget) -> Iterator[QtWidgets.QWidget]:
    while (w := w.parentWidget()) is not None:
        yield w


class _Stirs(QtCore.QObject):
    """Says when a widget came, went, moved or has another size."""

    def __init__(self, parent: QtCore.QObject, say: Callable[[], None]) -> None:
        super().__init__(parent)
        self.say = say

    def eventFilter(self, _obj, event) -> bool:  # noqa: N802 - Qt override
        types = QtCore.QEvent.Type
        if event.type() in (types.Move, types.Resize, types.Show, types.Hide):
            self.say()
        return False


class SpeakingBox(_Part):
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
        self.options = QtWidgets.QPushButton("Options")  # they fold out of the box (D105)
        self.options.setCheckable(True)
        self.options.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.options.hide()
        self.more = QtWidgets.QPushButton()
        self.more.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.more.hide()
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
            self.said,
            self.reply,
        ):
            self.box.addWidget(part)
        last = QtWidgets.QHBoxLayout()
        last.addWidget(self.options)
        last.addWidget(self.more)
        last.addLayout(self.row, 1)
        self.box.addLayout(last)
        self.box.addWidget(self.aloud, 0, Qt.AlignmentFlag.AlignRight)
        self.last = last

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
        self.markdown, self.asked, self.speaks = text, question, ""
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
        self._fit()

    # ---- its form (D103) -----------------------------------------------------------------------
    def _other_form(self) -> None:
        self.shrunk = not self.shrunk
        self._fit()
        self.formed()

    def travel(self, on: bool) -> None:
        """It only goes to press something: small, with nothing to read."""
        if on != self._travels:
            self._travels = on
            self._fit()

    def small_shows(self, shows: str) -> bool:
        """What the small form shows (``forms.SHOWN``); whether it is small now and changed."""
        if shows == self._small_shows:
            return False
        self._small_shows = shows
        self._fit()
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
                self._fit()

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
            self._fit()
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
        self._fit()
        return True

    def offer_aloud(self, hint: str) -> bool:
        """What the person may say instead; whether that changed."""
        if hint == self.aloud.text():
            return False
        self.aloud.setText(hint)
        self._fit()
        return True

    def settle(self, said: str) -> None:
        """The question is answered: its controls go, the text stays until the next step. With
        nothing ``said`` (a press, a verdict) it all goes: what it spoke about is done."""
        self.answer = None
        self._offers, self._replies = (), False
        _clear(self.row)
        self.buttons = {}
        self.said.setText(f"You: {said}" if said else "")
        self._fit()
        if not said:
            self.hide()

    def _fit(self) -> None:
        self.ensurePolished()
        may = may_shrink(bool(self.speaks), self._offers, self._replies)
        # given to each part: a new button else starts with the desktop's size for buttons
        parts = (self.text, self.question, self.said, self.reply, self.more, self.aloud)
        self.options.setFont(self.font())
        self.options.setVisible(self.has_options and not (self._travels or self.shrunk and may))
        for part in (*parts, self.shrink):
            part.setFont(self.font())
        for part in self.buttons.values():
            part.setFont(self.font())
        small = self.small = self._travels or (self.shrunk and may)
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
        self.more.setVisible(bool(self.more.text()) and not small)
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
        if not self._early:  # when it was pressed counts, not when it was let go
            self._answered("choice", choice)

    def _answered(self, kind: str, value: str) -> None:
        if self.answer is not None:
            self.answer(kind, value)

    def _replied(self) -> None:
        if text := self.reply.text().strip():
            self._answered("reply", text)


class Marker(_Part):
    """Says that an agent is driving, with the person's way to stop it and to let it go on, and to
    pause a guide script (D59)."""

    def __init__(self, window: QtWidgets.QWidget) -> None:
        super().__init__(window, "guide-marker")
        self.label = QtWidgets.QLabel()
        self.label.setTextFormat(Qt.TextFormat.PlainText)
        self.pause = QtWidgets.QPushButton("Pause")
        self.pause.setToolTip("Stop here for a while, to look or to ask (Esc)")
        self.carry_on = QtWidgets.QPushButton("Carry on")
        self.stop = QtWidgets.QPushButton("Stop")
        row = QtWidgets.QHBoxLayout(self)
        row.setContentsMargins(12, 4, 6, 4)
        row.addWidget(self.label)
        for b in (self.pause, self.carry_on, self.stop):
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            row.addWidget(b)

    def show_state(
        self, state: str, title: str, by: str = AN_AGENT, can_pause: bool = False
    ) -> None:
        paused = state == PAUSED
        why = "Paused while you use the window" if by == AN_AGENT else "Paused"
        self.label.setText(f"{why}: {title}" if paused else f"{by} is driving: {title}")
        self.pause.setVisible(can_pause)
        self.carry_on.setVisible(paused)
        for part in (self.label, self.pause, self.carry_on, self.stop):
            part.setFont(self.font())
        self.layout().activate()
        self.resize(self.sizeHint())
        self.show()


def text_rects(page: QtWidgets.QTextEdit) -> list[QtCore.QRect]:
    """Where a page has words, in its viewport: each paragraph in view, as wide as it is."""
    port, out = page.viewport().rect(), []
    lay = page.document().documentLayout()
    shift = QtCore.QPointF(page.horizontalScrollBar().value(), page.verticalScrollBar().value())
    block = page.cursorForPosition(QtCore.QPoint(0, 0)).block()
    while block.isValid():
        at = lay.blockBoundingRect(block).translated(-shift)
        if at.top() > port.bottom():
            break
        lines = block.layout()
        wide = max(
            (lines.lineAt(i).naturalTextRect().right() for i in range(lines.lineCount())), default=0
        )
        if block.text().strip() and block.isVisible():
            rect = QtCore.QRect(int(at.left()), int(at.top()), int(wide) + 4, int(at.height()) + 1)
            if not (rect := rect.intersected(port)).isEmpty():
                out.append(rect)
        block = block.next()
    return out


@dataclass
class _Entry:
    """A registered target: what it is, where it is, and how it is pressed."""

    name: str
    title: str
    kind: str
    safe: bool
    widget: QtWidgets.QWidget
    press: Callable[[], None] | None = None
    checked: Callable[[], bool] | None = None  # whether it is so already; else the button says
    stands: str = ""  # what stands in the way of using it (``graphkit_core.guide.STANDS``)
    mend: tuple[str, Callable[[], None]] | None = None


@dataclass(frozen=True)
class Found:
    """One of a family of targets that a host draws again and again: what it is now."""

    title: str
    widget: QtWidgets.QWidget
    press: Callable[[], None] | None = None  # only for what changes no more than the view
    checked: bool | None = None  # what opens and folds: whether it is open
    bring: Callable[[], None] | None = None  # scrolls to it
    stands: str = ""  # what stands in the way of using it (``graphkit_core.guide.STANDS``)
    # how the person puts that right, by one press: the words on the button, and what it does
    mend: tuple[str, Callable[[], None]] | None = None
    # for what is no button and yet the person's to press (a card's label): what a press does, and
    # the signal that says it was pressed
    hand: tuple[Callable[[], None], QtCore.SignalInstance] | None = None


class GuideDisplay(QtCore.QObject):
    """``graphkit_core.guide.Display`` over one window (a ``QMainWindow`` or any widget)."""

    ALL_NODES = "graph.nodes"  # the target that is all the nodes together (D104)
    USUAL_MS = GLIDE_MS  # of a short way, where no host is in a hurry

    def __init__(self, window: QtWidgets.QWidget) -> None:
        super().__init__(window)
        self.window = window
        self.glide_ms = GLIDE_MS
        # what a press runs in (a host marks in its trail that an agent made the step)
        # what a host opens round a press, given who presses (hand, script, agent): the steps the
        # press makes are theirs in its trail
        self.pressing: Callable[[str], AbstractContextManager] = lambda by: nullcontext()
        # for what is off stage (D47): its stage's name and what brings that back (None: it is on)
        self.off_stage: Callable[[QtWidgets.QWidget], tuple[str, Callable[[], None]] | None] = (
            lambda widget: None
        )
        # what brings up the panel that holds a target, when it is hidden (the host's; 2026-12-19):
        # (the target's name, its widget or None) -> whether it did (then wait for its motion)
        self.revealer: Callable[[str, QtWidgets.QWidget | None], bool] = lambda name, w: False
        # told which target the guide is at (None: at none any more): a host's cards stay open
        # while it points at something in them
        self.presents: list[Callable[[str | None], None]] = []
        self._entries: dict[str, _Entry] = {}
        self._lists: dict[str, _Entry] = {}
        # prefix -> (one by its name behind that, their names)
        self._finders: dict[str, tuple[Callable, Callable]] = {}
        self._graph = None
        self.cue_layer: CueLayer | None = None  # over the graph (D53)
        self._keep: tuple[str, ...] = ()  # what the callout's cues show: rather not covered
        # what opens over the window for the person to work in (a note, a question): where it is
        # now, in the window's coordinates, or None. No callout stands on it while there is room;
        # the light and the pointer go behind it (``_behind``)
        self.in_use: list[Callable[[], QtCore.QRect | None]] = []
        self._places: list[Places] = []
        self._folds: list[Accordion] = []
        self.light = Light(window)
        self.speaking_box = SpeakingBox(window)
        self.marker_bar = Marker(window)
        self.pointer = Pointer(window)
        self._at: str | None = None  # the target the pointer is at
        self._beside: str | None = None  # the target the callout is beside
        self._glide = QtCore.QVariantAnimation(self)
        self._glide.setEasingCurve(QtCore.QEasingCurve.Type.InOutCubic)
        self._glide.valueChanged.connect(self._glided)
        self._glide.finished.connect(self._arrive)
        self._from = QtCore.QPointF()
        self._arrived: Callable[[], None] | None = None
        self._follow = QtCore.QTimer(self)
        self._follow.setInterval(FOLLOW_MS)
        self._follow.timeout.connect(self._keep_up)
        self._listening = False
        window.installEventFilter(self)
        self.guide = Guide(self)
        self.leader = BoxLeader(self)  # the callout, while it goes along with a script (D103)
        self.speaking_box.elsewhere = self._led_elsewhere
        self.speaking_box.formed = self._formed
        # told whether the person has shrunk the callout: the words then glide only in the window
        # that leads (D103)
        self.shrinks: list[Callable[[bool], None]] = []
        self.talk_panel = TalkPanel(window, self.guide.talk)  # hidden until the host shows it
        self.talk_panel.aside = self._talk_aside
        self.receding = Receding(self.talk_panel)  # once a host starts it, it rests as a chip
        channel().told.connect(self._told)
        self._aside = QtCore.QTimer(self)
        self._aside.setSingleShot(True)
        self._aside.setInterval(SETTLE_MS)
        self._aside.timeout.connect(self._step_aside)
        self._texts: list[QtWidgets.QTextEdit] = []
        self._clear: list[tuple[QtWidgets.QWidget, QtWidgets.QWidget]] = []
        self.leading: list[QtWidgets.QWidget] = []  # what leads the guide: ``lead_from``
        self._asking: list[QtWidgets.QWidget] = []  # those of them that show a script's questions
        # what a host has in front of the window for a while (``PathPanel``): above the veil, and
        # the box stands off it (D105)
        self.fronts: list[QtWidgets.QWidget] = []
        self.keep_off: list[Callable[[], QtCore.QRect | None]] = []
        # where one of them opens, which is free until then: the box does not stand there (D107)
        self.kept_free: list[Callable[[], QtCore.QRect | None]] = []
        self.options: Choices | None = None  # what a person may choose at a step (``offer``)
        self.presser = W.HAND  # who presses, while a target is pressed (``press``)
        self.things: tuple[Rect, ...] = ()  # what a line should not run over, when last measured
        self._stirs = _Stirs(self, self._aside.start)
        add_targets(self.talk_panel, self.add)
        self.mark_layer = MarkLayer(self)  # the person's own numbered marks
        self._space = False  # the key is down, and went to the rest of a callout
        self.speaking_box.more.clicked.connect(lambda: self.guide.talk.more())
        self.answers = SpokenAnswers(self.guide)  # a host gives it to its line (D54)
        self._beat = QtCore.QTimer(self)
        self._beat.setTimerType(Qt.TimerType.PreciseTimer)
        self._beat.setInterval(BEAT_MS)
        self._beat.timeout.connect(self._follow_voice)
        self.guide.talk.watch(self._offer_more)
        self.marker_bar.stop.clicked.connect(lambda: self.guide.stop())
        self.marker_bar.carry_on.clicked.connect(lambda: self.guide.carry_on())
        self.marker_bar.pause.clicked.connect(lambda: self.guide.pause())

    # ---- what can be pointed at (the host registers it) --------------------------------------
    def add(
        self,
        name: str,
        title: str,
        widget: QtWidgets.QWidget,
        *,
        safe: bool = False,
        press: Callable[[], None] | None = None,
        kind: str = "",
        checked: Callable[[], bool] | None = None,
    ) -> None:
        """``widget`` as the target ``name``. ``safe``: pressing it only changes what is shown.
        ``press``: how (default: a button is clicked; anything else cannot be pressed).
        ``checked``: whether what it does is so already (default: a button that stays down)."""
        button = isinstance(widget, QtWidgets.QAbstractButton)
        if press is None and button:
            press = widget.click
        kind = kind or ("button" if button else "area")
        entry = _Entry(name, title, kind, safe and press is not None, widget, press, checked)
        self._entries[name] = entry

    def add_found(
        self,
        prefix: str,
        find: Callable[[str], Found | None],
        names: Callable[[], Iterable[str]],
    ) -> None:
        """``<prefix>:<name>`` for every one of ``names()``, looked up each time: rows that are
        drawn again, and come and go."""
        self._finders[prefix] = find, names

    def _found(self, name: str) -> Found | None:
        prefix, sep, rest = name.partition(":")
        return self._finders[prefix][0](rest) if sep and prefix in self._finders else None

    def _entry(self, name: str) -> _Entry | None:
        if (entry := self._entries.get(name)) is not None:
            return entry
        f = self._found(name)
        if f is None:
            return None
        checked = None if f.checked is None else lambda: f.checked
        press = f.press  # a button that is not safe is the person's: a stand-in for them clicks it
        if press is None and f.hand is not None:
            press = f.hand[0]
        elif press is None and isinstance(f.widget, QtWidgets.QAbstractButton):
            press = f.widget.click
        safe = f.press is not None
        return _Entry(name, f.title, "row", safe, f.widget, press, checked, f.stands, f.mend)

    def remove(self, name: str) -> None:
        """``name`` is no target any more."""
        self._entries.pop(name, None)

    def add_list(
        self, name: str, title: str, widget: QtWidgets.QListWidget, *, safe: bool = False
    ) -> None:
        """A list: the target ``name``, and each row ``<name>:<text>``. Pressing a row picks
        it (``safe``: that only changes what is shown)."""
        self.add(name, title, widget, kind="list")
        self._lists[name] = _Entry(name, title, "row", safe, widget)

    def add_nodes(self, graph) -> None:
        """The nodes a ``GraphWidget`` shows: ``node:<id>``. Pressing one selects it. All of them
        together are ``graph.nodes``, with a frame around them as far as the view shows them."""
        self._graph = graph
        self.cue_layer = CueLayer(graph)

    def _told(self, event: Event, widget: QtWidgets.QWidget | None) -> None:
        if widget is self.talk_panel and event.what in (W.OPENED, W.CLOSED, W.CHANGED):
            self.raise_parts()  # it came in front of what is drawn over the window

    def add_places(self, places: Places) -> None:
        """The places of a host's pages: every name that begins with their ``prefix``."""
        self._places.append(places)
        places.display = self
        places.moved.connect(self._keep_up)
        places.stands.connect(self._aside.start)

    def add_folds(self, folds: Accordion) -> None:
        """Lists that fold: a target in a folded one is there, and its list opens for it."""
        self._folds.append(folds)

    def _fold_of(self, w: QtWidgets.QWidget) -> Accordion | None:
        return next((f for f in self._folds if f.folds(w)), None)

    def stand_clear(self, frame: QtWidgets.QWidget, keep: QtWidgets.QWidget) -> None:
        """The talk panel covers nothing of ``frame`` if it can, and never ``keep`` in it (where
        the person answers) while there is any other place."""
        self._clear.append((frame, keep))
        for widget in (frame, keep):
            widget.installEventFilter(self._stirs)

    def offer(self, choices: Choices) -> None:
        """What a person may choose at a step (D105): the host's."""
        self.options = self.leader.showing.choices = choices
        choices.watch(self.leader.counts)
        self.leader.dress_small()
        self.leader.wear()

    def is_large(self, rect: QtCore.QRect) -> bool:
        """Whether this is so much of the window that things have to stand on it."""
        return area(plain(rect)) >= LARGE * area(plain(self.window.rect()))

    def lead_from(self, window: QtWidgets.QWidget, asks: bool = True) -> None:
        """A window the person leads the guide from (a presenter's): a click there is not one on the
        host's window, so it does not pause the guide. Nothing in it is a target. While it is open
        it has a script's questions, and the callout only what explains them (D103), unless it
        does not ask."""
        self.leading.append(window)
        if asks:
            self._asking.append(window)

    def _formed(self) -> None:
        self._place_callout()
        for told in self.shrinks:
            told(self.speaking_box.shrunk)

    def _led_elsewhere(self) -> bool:
        return self.guide.scripted and any(w.isVisible() for w in self._asking)

    def add_text(self, page: QtWidgets.QTextEdit) -> None:
        """A page of words that no callout should cover while there is room elsewhere."""
        self._texts.append(page)

    def _words(self) -> list[QtCore.QRect]:
        """Where there is something to read, in the window."""
        out = []
        pages = [w.page for places in self._places for w in getattr(places, "windows", ())]
        for page in (*self._texts, *pages):
            if self._drawn(page):
                port = page.viewport()
                by = port.mapTo(self.window, QtCore.QPoint(0, 0))
                out += [r.translated(by) for r in text_rects(page)]
        for name in self._lists:
            if (r := self._rect(name)) is not None:
                out.append(r)
        out += self._labels()
        return out

    def _labels(self) -> list[QtCore.QRect]:
        """Titles, other labels, buttons and fields to write in, each as wide as its words."""
        out, mine = (
            [],
            (*self.leader.referred.parts, *self.fronts, self.speaking_box, self.marker_bar),
        )
        kinds = (QtWidgets.QLabel, QtWidgets.QLineEdit, QtWidgets.QAbstractButton)
        for part in (p for kind in kinds for p in self.window.findChildren(kind)):
            if part.window() is not self.window or not self._drawn(part):
                continue
            if any(m.isAncestorOf(part) for m in mine):
                continue
            size = part.size()
            if isinstance(part, QtWidgets.QLabel):
                if not part.text().strip():
                    continue
                if not part.wordWrap() and part.alignment() & Qt.AlignmentFlag.AlignLeft:
                    size = size.boundedTo(QtCore.QSize(part.sizeHint().width(), size.height()))
            out.append(QtCore.QRect(part.mapTo(self.window, QtCore.QPoint(0, 0)), size))
        return out

    def _free_spot(self, size, room, spot, taken) -> QtCore.QPoint | None:
        """The nearest place to ``spot`` for a box of ``size`` that covers none of ``taken``."""
        w, h = size.width(), size.height()
        far = 900
        near = [r for r in taken if abs(r.center().y() - spot.y()) < far + r.height()]
        xs, ys = {spot.x() - w // 2, room.left(), room.right() - w}, {spot.y() - h // 3}
        for r in near:
            xs |= {r.left() - MARGIN - w, r.right() + MARGIN}
            ys |= {r.top() - MARGIN - h, r.bottom() + MARGIN}
        xs = [x for x in xs if room.left() <= x <= room.right() - w]
        ys = [y for y in ys if room.top() <= y <= room.bottom() - h]

        def off(x: int, y: int) -> int:
            return abs(x + w // 2 - spot.x()) + abs(y + h // 2 - spot.y())

        for x, y in sorted(((x, y) for x in xs for y in ys), key=lambda at: off(*at)):
            if off(x, y) > far:
                break
            at = QtCore.QRect(x, y, w, h)
            if not any(at.intersects(r) for r in near):
                return at.topLeft()
        return None

    def _pages(self, name: str) -> Places | None:
        return next((p for p in self._places if name.startswith(p.prefix)), None)

    def _row(self, name: str) -> tuple[_Entry, QtWidgets.QListWidgetItem] | None:
        head, sep, text = name.partition(":")
        entry = self._lists.get(head) if sep else None
        if entry is None:
            return None
        rows = [entry.widget.item(i) for i in range(entry.widget.count())]
        for said in (lambda r: r.text(), lambda r: r.text().partition("  ")[0]):
            if (row := next((r for r in rows if said(r) == text), None)) is not None:
                return entry, row  # without what stands behind its name, which may change
        return None

    def targets(self, within: str = "", limit: int = 100) -> list[Target]:
        found: list[Target] = []
        for name in self._entries:
            if name.startswith(within) and (t := self.target(name)) is not None:
                found.append(t)
        for name, entry in self._lists.items():
            if within.startswith(name):
                rows = entry.widget
                names = (f"{name}:{rows.item(i).text()}" for i in range(rows.count()))
                found += self._some(names, within, limit - len(found))
        for prefix, (_, names) in self._finders.items():
            if within.startswith(prefix):
                every = (f"{prefix}:{n}" for n in names())
                found += self._some(every, within, limit - len(found))
        if self.ALL_NODES.startswith(within) and (t := self.target(self.ALL_NODES)) is not None:
            found.append(t)
        if self._graph is not None and within.startswith("node"):
            names = (f"node:{n}" for n in self._graph.graph.nodes)
            found += self._some(names, within, limit - len(found))
        elif self._graph is not None and not within:
            n = len(self._graph.graph.nodes)
            found.append(
                Target("node:", "The shown nodes", "nodes", note=f"{n} nodes: within 'node:'")
            )
        for places in self._places:
            if within.startswith(places.prefix):
                found += [t for t in places.targets(limit) if t.name.startswith(within)]
                if not found and (t := self.target(within)) is not None:
                    found.append(t)  # a place by its full name
            elif places.prefix.startswith(within) and (t := places.summary()) is not None:
                found.append(t)
        return found[:limit]

    def _some(self, names: Iterable[str], within: str, limit: int) -> list[Target]:
        out: list[Target] = []
        for name in names:
            if len(out) >= limit:
                break
            if name.startswith(within) and (t := self.target(name)) is not None:
                out.append(t)
        return out

    def _meant(self, name: str) -> str:
        """What ``mark:<number>`` stands for; any other name as it is."""
        if not name.startswith("mark:"):
            return name
        mark = self.guide.marks.get(int(name[5:])) if name[5:].isdigit() else None
        return mark.target if mark is not None else name

    def about(self, name: str) -> dict:
        return self.mark_layer.facts(name)

    def set_text_scale(self, scale: float) -> None:
        """The text size of the guide's own parts, as a share of the application's."""
        font = QtGui.QFont(QtWidgets.QApplication.font())
        font.setPointSizeF(max(font.pointSizeF() * scale, 6.0))
        for part in (self.speaking_box, self.marker_bar):
            part.setFont(font)
        self.talk_panel.set_font(font)
        self.receding.set_font(font)
        self.mark_layer.font = font
        if self.marker_bar.isVisible():
            self._show_marker(self.guide.state, self.guide.title)
        if self.speaking_box.isVisible():
            self.speaking_box._fit()
            self._place_callout()

    def target(self, name: str) -> Target | None:
        if (meant := self._meant(name)) != name:
            t = self.target(meant)
            return None if t is None else replace(t, name=name)
        if (pages := self._pages(name)) is not None:
            t = pages.target(name)
            if t is None:
                return None
            on, note = self._on_screen(pages.widget(name))
            return replace(t, visible=on, note=note)
        if (spot := self.mark_layer.spots.get(name)) is not None:
            on = self._rect(name) is not None
            return Target(name, spot.title, spot.kind, visible=on)
        if name.startswith("node:") and self._graph is not None:
            node = self._graph.graph.nodes.get(name[5:])
            if node is None:
                return None
            view = self._graph.sync.node_graph.viewer()
            on, note = self._rect(name) is not None, ""
            if self.off_stage(view) is not None:
                on, note = self._on_screen(view)
            elif not on:
                note = "outside the view: frame it first"
            return Target(name, node.label, "node", True, on, note=note)
        if name == self.ALL_NODES and self._graph is not None:
            on, note = self._on_screen(self._graph.sync.node_graph.viewer())
            if on and not note and self._rect(name) is None:
                on, note = False, "outside the view: frame them first"
            return Target(name, "All the shown nodes", "nodes", visible=on, note=note)
        if (row := self._row(name)) is not None:
            entry, item = row
            on, note = self._on_screen(entry.widget)
            usable = entry.widget.isEnabled()
            return Target(name, item.text(), "row", entry.safe, on, usable, item.isSelected(), note)
        entry = self._entry(name)
        if entry is None:
            return None
        w = entry.widget
        on, note = self._on_screen(w)
        if entry.stands in (HIDDEN, CLOSED):
            on, note = False, note or entry.stands
        down = isinstance(w, QtWidgets.QAbstractButton) and w.isCheckable()
        if name in self._lists:
            note = note or f"{w.count()} rows: within '{name}:'"
        return Target(
            name,
            entry.title,
            entry.kind,
            entry.safe,
            on,
            w.isEnabled(),
            entry.checked() if entry.checked is not None else w.isChecked() if down else None,
            note,
            stands=entry.stands,
            mend=entry.mend[0] if entry.mend is not None else "",
        )

    def _on_screen(self, w: QtWidgets.QWidget) -> tuple[bool, str]:
        if w.window() is not self.window.window():
            return False, "in a window of its own"
        if (away := self.off_stage(w)) is not None:
            return True, f"off stage ({away[0]}), and comes back when you go there"
        if not w.isVisible() and (strip := way_back(w)):
            return False, f"its panel is folded: press {strip} first"
        if self.receding.resting(w):
            return True, "the talk panel rests, and opens when you go there"
        if self._fold_of(w) is not None:
            return True, "in a folded list, which opens when you go there"
        if not w.isVisible() or w.visibleRegion().isEmpty():
            return False, "its panel is closed"
        return True, ""

    def _drawn(self, w: QtWidgets.QWidget) -> bool:
        return w.isVisible() and self._on_screen(w)[0] and self.off_stage(w) is None

    def _rect(self, name: str) -> QtCore.QRect | None:
        """Where a target is now, in the window's coordinates (None: not on the screen)."""
        name = self._meant(name)
        if (pages := self._pages(name)) is not None:
            page = pages.widget(name)
            on = page is not None and self._on_screen(page)[0]
            return pages.rect(name, clamp=self._arrived is not None) if on else None
        if (spot := self.mark_layer.spots.get(name)) is not None:
            return self.mark_layer.rect_of(spot)
        if name.startswith("node:") and self._graph is not None:
            port = self._graph.sync.node_graph.viewer().viewport()
            rect = self._graph.node_rect(name[5:])
            if rect is None or not self._drawn(port):
                return None
            rect = rect.intersected(port.rect())
            if rect.isEmpty():
                return None
            return QtCore.QRect(port.mapTo(self.window, rect.topLeft()), rect.size())
        if name == self.ALL_NODES:
            around = self._around_nodes()
            return around[0] if around is not None else None
        if (row := self._row(name)) is not None:
            entry, item = row
            port = entry.widget.viewport()
            rect = entry.widget.visualItemRect(item).intersected(port.rect())
            if rect.isEmpty() or not self._drawn(entry.widget):
                return None
            return QtCore.QRect(port.mapTo(self.window, rect.topLeft()), rect.size())
        entry = self._entry(name)
        if entry is None or entry.stands in (HIDDEN, CLOSED) or not self._drawn(entry.widget):
            return None
        w = entry.widget
        return QtCore.QRect(w.mapTo(self.window, QtCore.QPoint(0, 0)), w.size())

    def _around_nodes(self) -> tuple[QtCore.QRect, frozenset[str]] | None:
        """The frame around all the nodes, and the sides at which they go on beyond the view."""
        if self._graph is None:
            return None
        port = self._graph.sync.node_graph.viewer().viewport()
        whole = self._graph.nodes_rect() if self._drawn(port) else None
        if whole is None:
            return None
        m = D.SPACE[3] + D.SPACE[0]
        found = framed(plain(whole.adjusted(-m, -m, m, m)), plain(port.rect()))
        if found is None:
            return None
        return drawn(found[0]).translated(port.mapTo(self.window, QtCore.QPoint(0, 0))), found[1]

    def _ring(self, name: str, rect: QtCore.QRect) -> tuple[QtCore.QRect, frozenset[str] | None]:
        """Where the light around a target is, and where it is open (None: it is a ring)."""
        if self._meant(name) == self.ALL_NODES:
            around = self._around_nodes()
            return rect, around[1] if around is not None else frozenset()
        by = 2 if self._pages(self._meant(name)) is not None else 5  # lines are close together
        return rect.adjusted(-by, -by, by, by).intersected(self.window.rect()), None

    def _spot(self, rect: QtCore.QRect, name: str | None = None) -> QtCore.QPoint:
        """Where in a target the pointer's tip goes: the middle of a button; toward the end of
        a wide row, so its text stays readable; near the top of something tall; in the margin
        beside a line of a page."""
        if name is not None and (pages := self._pages(self._meant(name))) is not None:
            return pages.tip(self._meant(name), rect)
        x = rect.left() + rect.width() * (0.5 if rect.width() < 160 else 0.75)
        y = rect.center().y() if rect.height() < 90 else rect.top() + 45
        return QtCore.QPoint(round(x), round(y))

    # ---- what goes along with a script asks the display (D103 to D108) --------------------
    # The speaking box's leader, the labels, the veil and the scriptpath use these, and nothing
    # private: where a named target is, the room, the graph, what must be kept clear, the text
    # size (``speaking_box.font()``), and whether things glide (``glide_ms``).
    def where(self, name: str) -> QtCore.QRect | None:
        """Where a named target is now, in the window's coordinates (None: not on the screen)."""
        return self._rect(name)

    @property
    def spoken_of(self) -> str | None:
        """The target that is spoken of now."""
        return self._at

    def speaks_of(self, widget: QtWidgets.QWidget) -> bool:
        """Whether what is spoken of now is this widget, or in it."""
        meant = self._widget(self._at) if self._at is not None else None
        return meant is not None and (meant is widget or widget.isAncestorOf(meant))

    def panels(self) -> list[QtWidgets.QWidget]:
        """The window's panels that are seen now."""
        kinds = (FloatingCard, MWidgetCardBody, Panel, QtWidgets.QDockWidget)  # what is one thing
        return [p for kind in kinds for p in self.window.findChildren(kind) if self._drawn(p)]

    def nodes(self) -> list[QtCore.QRect]:
        """The boxes of the graph that are seen now, in the window's coordinates."""
        graph = self._graph
        if graph is None:
            return []
        port = graph.sync.node_graph.viewer().viewport()
        if not self._drawn(port):
            return []
        to, seen, out = port.mapTo(self.window, QtCore.QPoint(0, 0)), port.rect(), []
        for node_id in graph.graph.nodes:
            rect = graph.node_rect(node_id)
            if rect is not None and not (rect := rect.intersected(seen)).isEmpty():
                out.append(rect.translated(to))
                if len(out) == MOST_NODES:
                    break
        return out

    def graph_picture(self, rect: QtCore.QRect) -> tuple[QtCore.QPoint, QtGui.QPixmap] | None:
        """The graph as it is drawn under ``rect`` (in the window's coordinates): where in
        ``rect`` its picture begins, and the picture (None: the graph is not there)."""
        if self._graph is None:
            return None
        port = self._graph.sync.node_graph.viewer().viewport()
        to = port.mapFrom(self.window, rect.topLeft())
        part = QtCore.QRect(to, rect.size()).intersected(port.rect())
        if not port.isVisible() or part.isEmpty():
            return None
        return part.topLeft() - to, port.grab(part)

    def measure(self, name: str | None) -> ScreenMap:
        """The map of the window as it is now (``graphkit_core.screen_map``; D103): its panels,
        buttons, words and boxes, what is in use and what is kept free, and what is in scope.
        ``name``: the target that is in focus."""
        window, parts = self.window, []

        def add(kind: str, rects) -> None:
            parts.extend(M.Part(plain(r), kind) for r in rects if not r.isEmpty())

        zero = QtCore.QPoint(0, 0)
        cards = [QtCore.QRect(p.mapTo(window, zero), p.size()) for p in self.panels()]
        add(M.PANEL, [*cards, self._talk_rect()])
        entries = [e for e in self._entries.values() if e.kind == "button"]
        add(M.BUTTON, [r for e in entries if (r := self._rect(e.name)) is not None])
        in_use = [where() for where in (*self.in_use, *self.keep_off)]
        in_use = [r for r in in_use if r is not None]
        add(M.KEPT, [r for where in self.kept_free if (r := where()) is not None])
        if self.marker_bar.isVisible():
            in_use.append(self.marker_bar.geometry())
        add(M.IN_USE, in_use)
        add(M.WORDS, self._words())
        add(M.NODE, self.nodes())
        rect = self._rect(name) if name is not None else None
        kind = M.NODE if (name or "").startswith("node:") else M.BUTTON
        kind = M.AREA if name == self.ALL_NODES else kind
        focus = M.Part(plain(rect), kind, M.FOCUS, name or "") if rect is not None else None
        scope = [plain(r) for r in map(self._rect, self._keep) if r is not None]
        margin = D.SPACE[1]
        room = room_above(window).adjusted(margin, margin, -margin, -margin)
        inch = M.inch_of(window.screen().physicalDotsPerInch())
        equal = [a.target for a in self.leader.referred.around.also if a.kind == INSTEAD]
        toward = M.around_all([plain(r) for r in map(self._rect, equal) if r is not None])
        screen = M.picture(plain(room), parts, focus, scope, inch, toward)
        self.things = things(screen)
        return screen

    @property
    def box_options(self) -> Options:
        """The options that fold out of the speaking box (``widgets.options``): a host says what
        they declare about themselves (``describes``)."""
        return self.leader.referred.options

    def box_parts(self) -> tuple[QtWidgets.QWidget, ...]:
        """The speaking box and what stands at it: its labels and its options."""
        return (self.speaking_box, *self.leader.referred.parts)

    def dim_again(self) -> None:
        """Something came or went in front of the window: what is dimmed is looked at again."""
        self.leader.referred.dim()

    # ---- graphkit_core.guide.Display -----------------------------------------------------
    def move_to(self, name: str, arrived: Callable[[], None]) -> None:
        name = self._meant(name)
        self.halt()
        goes = self.leader.leads(name)
        if not goes:
            self.leader.away()
            self.speaking_box.hide()  # what it said was about the last target
        self._beside = None
        self._present(name)
        there = self._widget(name)
        if there is not None and (away := self.off_stage(there)) is not None:
            away[1]()
            for part in (there, *_parents(there)):  # it has its place only now
                QtWidgets.QApplication.sendPostedEvents(part, QtCore.QEvent.Type.LayoutRequest)
        row, entry = self._row(name), self._entry(name)
        if (f := self._found(name)) is not None and f.bring is not None:
            f.bring()
        w = row[0].widget if row is not None else entry.widget if entry is not None else None
        if w is not None and (folds := self._fold_of(w)) is not None:
            folds.bring(w)
            # the list has its place and size only now
            for part in (w, *_parents(w)):
                QtWidgets.QApplication.sendPostedEvents(part, QtCore.QEvent.Type.LayoutRequest)
        if row is not None:
            row[0].widget.scrollToItem(row[1])
        pages = self._pages(name)
        self.pointer.turn(pages is not None)
        self._at, self._arrived = name, arrived
        if pages is not None:  # the page scrolls while the pointer is on its way
            still = self.glide_ms <= 0 or not self.window.isVisible()
            pages.bring(name, 0 if still else round(self.glide_ms * 0.9))
        self.light.hide()
        curve = QtCore.QEasingCurve.Type  # the box's own course says how it starts and stops
        self._glide.setEasingCurve(curve.Linear if goes else curve.InOutCubic)
        if goes:
            self.pointer.hide()
            ms = self.leader.set_out(name)
            self._follow.start()
            self._set_out(ms if self.glide_ms > 0 else 0)
            return
        self.pointer.clearMask()
        if not self.pointer.isVisible():
            self.pointer.move_tip(self.window.rect().center())
            self.pointer.show()
        self.pointer.raise_()
        self._from = QtCore.QPointF(self.pointer.tip())
        self._follow.start()
        self._set_out(self.glide_ms)

    def _set_out(self, ms: int) -> None:
        if ms <= 0 or not self.window.isVisible():
            self._glided(1.0)
            self._arrive()
            return
        self._glide.setDuration(ms)
        self._glide.setStartValue(0.0)
        self._glide.setEndValue(1.0)
        self._glide.start()

    def _present(self, name: str | None) -> None:
        self.receding.present(name)
        for told in self.presents:
            told(name)

    def halt(self) -> None:
        self._arrived = None
        self._glide.stop()
        for places in self._places:
            places.halt()

    def prepare(
        self,
        text: str,
        choices: Sequence[str],
        question: str,
        keep: Sequence[str],
        around: Around = ALONE,
    ) -> None:
        """What the callout will hold at the target that comes next: it goes there with it."""
        self.leader.next = text, tuple(choices), question, tuple(keep), around

    def _glided(self, share) -> None:
        if self.leader.travels:
            self.leader.moved(share)
            return
        rect = self._rect(self._at) if self._at else None
        if rect is None:
            return
        to = QtCore.QPointF(self._spot(rect, self._at))  # read again each step: the target may move
        self.pointer.move_tip((self._from + (to - self._from) * float(share)).toPoint())

    def _arrive(self) -> None:
        arrived, self._arrived = self._arrived, None
        if arrived is None:  # halted
            return
        if self.leader.travels:
            self.leader.arrived()
            self._beside = self._at
        self._keep_up()
        arrived()
        if self._at is not None and (widget := self._widget(self._at)) is not None:
            where = component_of(widget) or WINDOW
            tell(Event(W.ENTERS, where, W.SCRIPT, "pointer"), widget)

    def reveal(self, name: str) -> bool:
        """Bring up what holds ``name`` when it is not on the screen: the host's ``revealer``
        shows the hidden panel it is in. True: something is coming, look again in a moment.
        Only what is shown changes."""
        meant = self._meant(name)
        try:
            widget = self._widget(meant)
        except (KeyError, ValueError):
            widget = None
        return bool(self.revealer(meant, widget))

    def _widget(self, name: str) -> QtWidgets.QWidget | None:
        """The widget a target is in."""
        if (pages := self._pages(name)) is not None:
            return pages.widget(name)
        if (row := self._row(name)) is not None:
            return row[0].widget
        if (name.startswith("node:") or name == self.ALL_NODES) and self._graph is not None:
            return self._graph.sync.node_graph.viewer()
        entry = self._entry(name)
        return entry.widget if entry is not None else None

    def press(self, name: str, by: str = W.HAND) -> None:
        """Run the target's real action. ``by``: who presses, a script, an agent, or the person's
        hand (a stand-in for the person, and whoever does not say). A target that is a component's
        switch reads it from ``presser``, and asks that component as whoever presses."""
        name = self._meant(name)
        self.light.flash()
        before, self.presser = self.presser, by
        try:
            self._press(name, by)
        finally:
            self.presser = before

    def _press(self, name: str, by: str) -> None:
        with self.pressing(by):
            if name.startswith("node:") and self._graph is not None:
                self._graph.select([name[5:]])
            elif (row := self._row(name)) is not None:
                flag = QtCore.QItemSelectionModel.SelectionFlag.ClearAndSelect
                row[0].widget.setCurrentItem(row[1], flag)
                for folds in self._folds:
                    folds.finish(row[0].widget)
            else:
                entry = self._entry(name)
                press = entry.press if entry is not None else None
                if press is None:
                    raise ValueError(f"{name} cannot be pressed")
                press()

    def callout(
        self,
        text: str,
        at: str | None,
        choices: Sequence[str],
        reply: bool,
        answer: Callable[[str, str], None] | None,
        question: str = "",
        keep: Sequence[str] = (),
    ) -> None:
        self._beside, self._keep = at, tuple(keep)
        if (coming := self.leader.next) is not None:  # it did not glide there
            self.leader.next = None
            self.leader.referred.refer(coming[4])
        if at is None:
            self._present(None)
            self._at = None
            self.light.hide()
            self.pointer.hide()
        self._listen(True)  # for Space, also before the person let the guide start
        self.speaking_box.travel(False)
        self.speaking_box.dress(self.guide.scripted)
        self.speaking_box.say(text, choices, reply, answer, question)
        self._speak()  # its words may be the voice's: then it has its size at once
        self._place_callout()
        self.speaking_box.show()
        self.speaking_box.raise_()
        self.pointer.raise_()
        self.leader.point()
        if choices or reply:
            QtWidgets.QApplication.alert(self.window.window())  # if they are elsewhere

    def show_cues(self, begun: Sequence[Cue]) -> None:
        """Light up what the words said until now name. Only nodes yet (``cues.KINDS``)."""
        if self.cue_layer is None:
            return
        at = self._meant(self._beside) if self._beside else ""
        lit = [([n[5:] for n in cue.show], cue.links) for cue in begun]
        self.cue_layer.light(lit, at[5:] if at.startswith("node:") else "")

    def expects_words(self) -> bool:
        """The open question is answered with words."""
        box = self.speaking_box
        return box.answer is not None and box.isVisible() and box.reply.isVisibleTo(box)

    def reply(self, text: str) -> None:
        """``text`` as the person's answer."""
        if self.expects_words():
            self.speaking_box.answer("reply", text)

    def choose(self, choice: str) -> None:
        """One of the choices the callout offers now, as the person's answer: what a stand-in for
        the person asks (a script's test), in place of pressing the callout's own button."""
        box = self.speaking_box
        if box.answer is None or choice not in box.buttons:
            offered = ", ".join(box.buttons) or "none"
            raise ValueError(f"the callout does not offer {choice!r} now (it offers: {offered})")
        box.answer("choice", choice)

    def _offer_more(self) -> None:
        more = self.speaking_box.offer_more(self.guide.talk.more_now())
        words = self._speak()
        if self.speaking_box.offer_aloud(self.answers.hint) or more or words:
            self._place_callout()

    def _speak(self) -> bool:
        """The voice's own words in the box, while a guide script leads (D101)."""
        box, talk = self.speaking_box, self.guide.talk
        said = talk.own_words(box.markdown) if self.guide.scripted else None
        if said is None:
            if box.speaks:  # it was answered, or something else is asked: they stay as they are
                return box.speak(box.speaks, False)
            return False
        aloud = talk.aloud()
        reads = aloud.state != SAID and not aloud.asks
        if said and aloud.state != SAID and not self._beat.isActive():
            self._beat.start()
        return box.speak(said, bool(said) and reads, talk.speaker.who() or "Guide")

    def _follow_voice(self) -> None:
        box, aloud = self.speaking_box, self.guide.talk.aloud()
        reads = box.speaks and box._reads and aloud is not None and aloud.text == box.speaks
        sounds = reads or (box.speaks and aloud is not None and aloud.asks)
        lit = box.words.spoken.light(aloud.lit if reads else None)
        loud = aloud.loud if sounds else None
        moves = [box.mark.follow(loud), box.bars.follow(loud)]  # both: the form may change
        if not (lit or any(moves) or sounds):
            self._beat.stop()

    def settle(self, said: str) -> None:
        if not said:
            self.leader.leaves()
        self.speaking_box.settle(said)
        if said:
            self._place_callout()
            return
        self._at = self._beside = None  # it is done: nothing points at it any more
        self._keep = ()
        self._present(None)
        self.light.hide()
        self.pointer.hide()

    def watch(self, name: str, pressed: Callable[[], None]) -> Callable[[], None]:
        """``pressed()`` when the person presses the target (the agent cannot meanwhile)."""
        name = self._meant(name)
        if (pages := self._pages(name)) is not None:
            return pages.watch(name, pressed)
        if name.startswith("node:") and self._graph is not None:
            signal = self._graph.selection_changed

            def heard(ids) -> None:
                if name[5:] in ids:
                    pressed()
        elif (row := self._row(name)) is not None:
            signal, text = row[0].widget.itemClicked, row[1].text()

            def heard(item) -> None:
                if item.text() == text:
                    pressed()
        else:
            entry, found = self._entry(name), self._found(name)
            if found is not None and found.hand is not None:
                signal = found.hand[1]
            elif entry is not None and isinstance(entry.widget, QtWidgets.QAbstractButton):
                signal = entry.widget.clicked
            else:
                raise ValueError(f"{name} is not something the person can press")

            def heard(*_) -> None:
                pressed()

        signal.connect(heard)

        def stop() -> None:
            try:
                signal.disconnect(heard)
            except RuntimeError:  # the button is gone: its card was drawn again without it
                pass

        return stop

    def marker(self, state: str, title: str) -> None:
        self._show_marker(state, title)
        self.marker_bar.raise_()
        self._listen(state not in (IDLE, STOPPED))
        self.leader.referred.follow()  # the veil lifts while the window is the person's

    def _show_marker(self, state: str, title: str) -> None:
        self.marker_bar.show_state(state, title, self.guide.by, self.guide.can_pause)
        self._place_marker()

    def after(self, seconds: float, call: Callable[[], None]) -> Callable[[], None]:
        timer = QtCore.QTimer(self)
        timer.setSingleShot(True)
        timer.setTimerType(Qt.TimerType.PreciseTimer)  # else late by a twentieth: a word or two

        def over() -> None:
            timer.deleteLater()
            call()

        def cancel() -> None:
            timer.stop()
            timer.deleteLater()

        timer.timeout.connect(over)
        timer.start(round(seconds * 1000))
        return cancel

    def picture(self, max_side: int) -> bytes:
        return png_bytes(self.window.grab().toImage(), max_side)

    def mend(self, name: str) -> None:
        """The person chose to put right what stands in the way of a target."""
        entry = self._entry(self._meant(name))
        if entry is not None and entry.mend is not None:
            entry.mend[1]()

    def look(self, name: str) -> QtGui.QImage | None:
        """The target as it is drawn now, without what lies over it: the guide's own parts would
        else make every step look like a change."""
        widget = self._widget(self._meant(name))
        if widget is None or not self._drawn(widget):
            return None
        return QtWidgets.QWidget.grab(widget).toImage()  # a card has a ``grab`` of its own

    def differ(self, before: object, after: object) -> bool:
        if before is None or after is None:
            return before is not after
        return seen_apart(before, after)

    def clear(self) -> None:
        self.halt()
        self._follow.stop()
        self._listen(False)
        self._at = self._beside = None
        self._present(None)
        self.leader.away()
        self.leader.referred.forget()
        for part in (self.pointer, self.light, self.speaking_box, self.marker_bar):
            part.hide()

    # ---- keeping up with the window --------------------------------------------------------
    def _keep_up(self) -> None:
        """The target may have moved (a pan, a resize, a scroll): the parts go with it."""
        self.leader.referred.follow()
        if self._at is None or self._arrived is not None:
            return
        rect, goes = self._rect(self._at), self.leader.leads(self._at)
        self.light.setVisible(rect is not None)
        self.pointer.setVisible(rect is not None and not goes)
        if goes:
            self.leader.point()
        if rect is None:
            return
        ring, open_at = self._ring(self._at, rect)
        if ring != self.light.geometry() or open_at != self.light.open_at:
            self.light.around(ring, open_at)
            self.light.raise_()
            for part in self.fronts:
                part.raise_()
            self.marker_bar.raise_()
            self.speaking_box.raise_()
            self.pointer.move_tip(self._spot(rect, self._at))
            self.pointer.raise_()
            if self._beside is not None:
                self._place_callout()
        self._behind(rect)

    def _behind(self, target: QtCore.QRect) -> None:
        """The light and the pointer are not drawn over what the person works in, unless that holds
        the target itself."""
        over = [r for where in self.in_use if (r := where()) is not None]
        over = [r for r in over if not r.contains(target)]
        parts = (self.light, self.leader.tether if self.leader.leads(self._at) else self.pointer)
        for part in parts:
            left = QtGui.QRegion(part.geometry())
            for r in over:
                left -= QtGui.QRegion(r)
            if left == QtGui.QRegion(part.geometry()):
                part.clearMask()
            elif left.isEmpty():
                part.hide()  # an empty mask would be none; ``_keep_up`` shows it again
            else:
                part.setMask(left.translated(-part.pos()))

    def room_changed(self) -> None:
        """A line came or went at the window's top, or other things are in view."""
        self._place_marker()
        self._step_aside()
        self._keep_up()
        if self.speaking_box.isVisible():
            self._place_callout()
            self.leader.referred.tidy()

    def raise_parts(self) -> None:
        """The guide's parts above everything else in the window, the pointer on top."""
        labels = self.leader.referred.labels
        parts = (
            self.leader.referred.veil,
            self.leader.layer,
            *(x.light for x in labels),
            self.light,
            *self.fronts,  # the frame of what lies under them does not run over them
            self.receding.chip,
            self.talk_panel,
            self.marker_bar,
            *(x.line for x in labels),
            self.leader.tether,
            *labels,
            self.leader.referred.options,
            self.speaking_box,
            self.pointer,
        )
        for part in parts:
            if part.isVisible():
                part.raise_()

    def _place_marker(self) -> None:
        """In the middle of the top line, off the sign in its corner; right of the middle while the
        line of stages stands below it (D47)."""
        bar, window = self.marker_bar, self.window
        x, right = (window.width() - bar.width()) // 2, window.width() - MARGIN
        menu = window.menuWidget() if isinstance(window, QtWidgets.QMainWindow) else None
        if isinstance(menu, QtWidgets.QMenuBar):
            sign = menu.cornerWidget()
            if sign is not None and sign.isVisible():
                right = sign.mapTo(window, QtCore.QPoint(0, 0)).x() - MARGIN
            if window_room(window).top() > menu.geometry().bottom() + 1:
                x = right
        x = max(min(x, right - bar.width()), 0)
        at, top = QtCore.QRect(x, 4, bar.width(), bar.height()), window_room(window).top()
        for e in self._entries.values():  # off the buttons in the line of stages
            r = self._rect(e.name) if e.kind == "button" else None
            if r is not None and r.top() < top and r.intersects(at) and r.left() > at.width():
                at.moveRight(r.left() - MARGIN)
        bar.move(at.topLeft())

    def _place_callout(self) -> None:
        """Beside its target, on the first side with room; never over the target if it can be
        helped. Without a target: in the middle of the window, below its centre. While a script
        leads its own rules say where (``box_leader``)."""
        if self.guide.state not in (OFFERED, IDLE) and self.leader.leads(self._beside):
            self.leader.place()
            return
        box, window = self.speaking_box, self.window
        w, h = box.width(), box.height()
        room = room_above(window).adjusted(MARGIN, MARGIN, -MARGIN, -MARGIN)
        rect = self._rect(self._beside) if self._beside is not None else None
        if rect is None:
            if self._beside is None:
                y = round(window.height() * 0.62) - h // 2
                at = QtCore.QRect((window.width() - w) // 2, y, w, h)
                if at.bottom() > room.bottom():  # the line to speak into is there
                    at.moveTop(max(room.bottom() - h, room.top()))
                panel = self._talk_rect()
                if at.intersects(panel):  # above it, or else below it
                    above = panel.top() - MARGIN - h
                    at.moveTop(above if above >= room.top() else panel.bottom() + MARGIN)
                box.move(at.topLeft())
            return
        gap = MARGIN + 8
        spot = self._spot(rect, self._beside)
        name = self._meant(self._beside)
        pages = self._pages(name)
        frame = pages.frame(name) if pages is not None else None
        clear = pages.keep_clear(name) if pages is not None else []
        beside = []
        if frame is not None:  # beside the page, on the side with room
            beside = [
                (frame.right() + gap, spot.y() - h // 3),
                (frame.left() - gap - w, spot.y() - h // 3),
                (spot.x(), frame.bottom() + gap),
                (spot.x(), frame.top() - gap - h),
            ]
        places = [
            (rect.right() + gap, spot.y() - h // 3),
            (rect.left() - gap - w, spot.y() - h // 3),
            (spot.x() - w // 3, rect.bottom() + gap + 16),  # clear of the pointer's arrow
            (spot.x() - w // 3, rect.top() - gap - h),
        ]
        marker = self.marker_bar.geometry() if self.marker_bar.isVisible() else QtCore.QRect()
        buttons = [
            r
            for e in self._entries.values()
            if e.kind == "button" and (r := self._rect(e.name)) is not None
        ]
        buttons.append(self._talk_rect())
        in_use = [r for where in self.in_use if (r := where()) is not None and r != rect]
        buttons += in_use
        words = self._words()
        words += [r for r in map(self._rect, self._keep) if r is not None]
        page = pages.page_rect(name) if pages is not None else None
        if page is not None:  # a place on a page: in that page, before it lies over another panel
            target = rect.intersected(clear[0]) if clear else rect
            for other in clear[1:]:
                if rect.contains(other.center()):
                    target = target.united(other)
            arrow = QtCore.QRect(spot.x() - 34, spot.y() - 16, 44, 40)
            firm = [marker, *buttons, *clear, arrow]
            panels = [p.geometry() for p in window.findChildren(FloatingCard) if self._drawn(p)]
            docks = window.findChildren(QtWidgets.QDockWidget)
            docks = [d.geometry() for d in docks if d.isVisible()]
            docks += [  # MPanels (D69): in the window's coordinates
                QtCore.QRect(p.mapTo(window, QtCore.QPoint(0, 0)), p.size())
                for p in window.findChildren(Panel)
                if p.isVisible()
            ]
            if self._stand([(beside, [*firm, *panels, *docks, *words])], room, rect, marker):
                return
            at = self._by_place(room.intersected(page), target, firm, words)
            if at is None:  # a small page: then over another marked line, never over this one
                at = self._by_place(
                    room.intersected(page), target, [marker, *buttons, arrow], [*words, *clear]
                )
            if at is not None:
                box.move(at)
                return
        tries = [(beside, [*buttons, frame, *clear, *words])] if frame is not None else []
        tries.append((places, [*buttons, *clear, *words]))
        if self._stand(tries, room, rect, marker):
            return
        ring = rect.adjusted(-gap, -gap, gap, gap) if rect.height() < 90 else rect
        taken = [ring, marker, *buttons, *clear, *words]
        at = None
        if frame is not None:  # in the window it speaks of, before a neighbour
            at = self._free_spot(box.size(), room.intersected(frame), spot, taken)
        at = at or self._free_spot(box.size(), room, spot, taken)
        if at is not None:
            box.move(at)
            return
        tries = [(beside, [*buttons, frame, *clear])] if frame is not None else []
        if self._stand([*tries, (places, [*buttons, *clear])], room, rect, marker):
            return
        if self._stand([(places, [*in_use, *clear])], room, rect, marker):
            return
        box.move(self._least_cover(box.size(), room, spot, rect, clear, [*buttons, marker]))

    def _by_place(self, room, target, firm, words) -> QtCore.QPoint | None:
        """Near a place on a page, within ``room``: over nothing of ``firm``, and over words only
        when no free part is near. Right of the place is as good as below it."""
        box = self.speaking_box
        w, h, gap = box.width(), box.height(), MARGIN + 4
        firm = [r for r in (*firm, target) if not r.isEmpty()]
        words = [r for r in words if r.intersects(room)]
        xs = {target.left() + 60, room.left(), room.right() - w}
        ys = {target.center().y() - h // 2, target.top(), room.top(), room.bottom() - h}
        for r in (*firm, *words):
            xs |= {r.right() + gap, r.left() - gap - w}
            ys |= {r.top() - gap - h, r.bottom() + gap}
        near = target.center().y()
        spots = []
        for x in (x for x in xs if room.left() <= x <= room.right() - w):
            aside = max(x - target.right(), target.left() - x - w, 0)
            for y in (y for y in ys if room.top() <= y <= room.bottom() - h):
                above = max(y - target.bottom(), target.top() - y - h, 0)
                spots.append((aside + above + abs(y + h // 2 - near) * 0.2, x, y))
        best = None
        for cost, x, y in sorted(spots):  # the nearest first: most are never looked at
            if best is not None and cost >= best[0]:
                break
            at = QtCore.QRect(x, y, w, h)
            if any(at.intersects(r) for r in firm):
                continue
            over = sum(o.width() * o.height() for r in words if (o := at & r).isValid())
            cost += 300 + over / 150 if over else 0
            if best is None or cost < best[0]:
                best = cost, at.topLeft()
        return best[1] if best else None

    def _stand(self, tries, room, rect, marker) -> bool:
        """The callout at the first place of ``tries`` (places, what to avoid) that is free."""
        box = self.speaking_box
        w, h = box.width(), box.height()
        for some, avoid in tries:  # rather not over the other buttons either
            for x, y in some:
                # along the target's side it may slide to fit; toward the target it may not
                x2 = min(max(x, room.left()), room.right() - w)
                y2 = min(max(y, room.top()), room.bottom() - h)
                at = QtCore.QRect(x2, y2, w, h)
                if not any(at.intersects(r) for r in (rect, marker, *avoid)):
                    box.move(x2, y2)
                    return True
        return False

    def _least_cover(self, size, room, spot, rect, clear, others) -> QtCore.QPoint:
        """Where a box of ``size`` covers the least: first of the target, then of the lines to
        keep clear, then of the other parts; the nearest such place. Free room, if there is
        any, touches the edge of something, so only those places are looked at."""
        w, h = size.width(), size.height()
        gap = MARGIN
        weights = [(rect, 100.0), *((r, 20.0) for r in clear), *((r, 1.0) for r in others)]
        weights = [(r, k) for r, k in weights if not r.isEmpty()]
        edges = [rect, *clear, *others[-6:]]
        xs = {room.left(), room.right() - w, spot.x() - w // 2}
        ys = {room.top(), room.bottom() - h, spot.y() + gap + 30}
        for r in edges:
            xs |= {r.left() - gap - w, r.right() + gap}
            ys |= {r.top() - gap - h, r.bottom() + gap}
        xs = {min(max(x, room.left()), max(room.right() - w, room.left())) for x in xs}
        ys = {min(max(y, room.top()), max(room.bottom() - h, room.top())) for y in ys}

        def cost(x: int, y: int) -> float:
            total = 0.0
            for r, weight in weights:
                wide = min(x + w, r.right()) - max(x, r.left())
                high = min(y + h, r.bottom()) - max(y, r.top())
                if wide > 0 and high > 0:
                    total += weight * wide * high
            return total + abs(x + w / 2 - spot.x()) + abs(y + h / 2 - spot.y())

        return QtCore.QPoint(*min(((x, y) for x in xs for y in ys), key=lambda at: cost(*at)))

    def _talk_rect(self) -> QtCore.QRect:
        if self.receding.on:
            return self.receding.rect()
        return self.talk_panel.geometry() if self.talk_panel.isVisible() else QtCore.QRect()

    def _step_aside(self) -> None:
        """The talk panel's place again, now that the pages' panels stand still."""
        if QtWidgets.QApplication.mouseButtons() != Qt.MouseButton.NoButton:
            self._aside.start()  # nothing moves under a pressed mouse
            return
        before = self._talk_rect()
        self.receding.place() if self.receding.on else self.talk_panel.place()
        if self._talk_rect() != before and self.speaking_box.isVisible():
            self._place_callout()

    def _talk_aside(self, home: QtCore.QRect) -> QtCore.QPoint:
        """Where the talk panel stands when the person has not placed it: its own place, or the
        nearest one that covers no page's panel, above all not the buttons in it."""

        frames: list[Rect] = []
        keep: list[Rect] = []
        for places in self._places:
            panels, buttons = places.stand()
            frames += map(plain, panels)
            keep += map(plain, buttons)
        for pair in self._clear:
            for widget, some in zip(pair, (frames, keep), strict=True):
                if widget.isVisible() and widget.window() is self.window.window():
                    at = widget.mapTo(self.window, QtCore.QPoint(0, 0))
                    some.append(plain(QtCore.QRect(at, widget.size())))
        if not frames:
            return home.topLeft()
        others = [
            plain(r)
            for e in self._entries.values()
            if e.kind == "button"
            and not self.talk_panel.isAncestorOf(e.widget)
            and (r := self._rect(e.name)) is not None
        ]
        room = plain(room_above(self.window).adjusted(MARGIN, MARGIN, -MARGIN, -MARGIN))
        at = clear_place(room, plain(home), keep, frames, others)
        return QtCore.QPoint(at.x, at.y)

    # ---- the person's own clicks and keys ----------------------------------------------------
    def _listen(self, on: bool) -> None:
        if on == self._listening:
            return
        app = QtWidgets.QApplication.instance()
        self._listening = on
        if on:
            app.installEventFilter(self)  # every window of the host, only while driving
        else:
            app.removeEventFilter(self)

    def _own_parts(self) -> tuple[QtWidgets.QWidget, ...]:
        """What the person works the guide with: a click there is not one on the window."""
        more = self.leader.referred.parts
        return self.speaking_box, self.marker_bar, self.talk_panel, self.receding.chip, *more

    def _own(self, obj: QtWidgets.QWidget) -> bool:
        parts, above = self._own_parts(), obj
        while above is not None:  # also a menu of theirs, which is a window of its own
            if above in parts or above in self.leading:
                return True
            above = above.parentWidget()
        return any(places.own(obj) for places in self._places)

    def _takes_space(self, obj: QtWidgets.QWidget) -> bool:
        """Whether a Space typed at ``obj`` is for the rest of the callout: not in a box for
        typing, nor in a window or menu of its own."""
        return (
            self.speaking_box.isVisible()
            and obj.window() is self.window.window()
            and not typed_into(obj)
            and bool(self.guide.talk.more_now())
        )

    def _space_key(self, obj: QtWidgets.QWidget, event: QtGui.QKeyEvent) -> bool:
        """Space for the rest of a callout: pressed and let go it reaches nothing else."""
        if event.type() == QtCore.QEvent.Type.KeyRelease:
            if self._space and not event.isAutoRepeat():
                self._space = False
                return True
            return self._space
        if self._space and event.isAutoRepeat():
            return True
        self._space = event.modifiers() == Qt.KeyboardModifier.NoModifier and self._takes_space(obj)
        if self._space:
            self.guide.talk.more()
        return self._space

    def _pauses(self, obj: QtWidgets.QWidget, event: QtGui.QKeyEvent) -> bool:
        """Escape in the window is a script's Pause, and reaches nothing else."""
        mine = obj.window() is self.window.window() and not typed_into(obj)
        if event.key() != Qt.Key.Key_Escape or not mine or not self.guide.can_pause:
            return False
        self.guide.pause()
        return True

    def own_part_at(self, pos: QtCore.QPoint) -> QtWidgets.QWidget | None:
        return next(
            (p for p in self._own_parts() if p.isVisible() and p.geometry().contains(pos)), None
        )

    def eventFilter(self, obj, event) -> bool:  # noqa: N802 - Qt override
        kind = event.type()
        if obj is self.window and kind == QtCore.QEvent.Type.Resize:
            self._place_marker()
            if self.speaking_box.isVisible():
                self._place_callout()
        elif obj is self.window and kind == QtCore.QEvent.Type.ChildAdded:
            # a panel docked again goes to the top of the window's children
            QtCore.QTimer.singleShot(0, self, self.raise_parts)
        elif (
            self._listening
            and kind in (QtCore.QEvent.Type.KeyPress, QtCore.QEvent.Type.KeyRelease)
            and event.key() == Qt.Key.Key_Space
            and isinstance(obj, QtWidgets.QWidget)
            and self._space_key(obj, event)
        ):
            return True
        elif (
            self._listening
            and kind == QtCore.QEvent.Type.KeyPress
            and isinstance(obj, QtWidgets.QWidget)
            and self._pauses(obj, event)
        ):
            return True
        elif (
            self._listening
            and kind in (QtCore.QEvent.Type.MouseButtonPress, QtCore.QEvent.Type.KeyPress)
            and event.spontaneous()  # from the person, not made by the program
            and isinstance(obj, QtWidgets.QWidget)
            and not (kind == QtCore.QEvent.Type.KeyPress and event.key() in _MODIFIERS)
            and not self._own(obj)
        ):
            self.guide.person_acted()
        return False
