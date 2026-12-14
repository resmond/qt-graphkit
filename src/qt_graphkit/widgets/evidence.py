"""The evidence window: a code exhibit in a floating panel (decision D41). What it shows, how the
page is made, the places and the comments are ``graphkit_core.exhibit``; this draws them and tells
the desk what the person does.

``EvidenceWindows`` is the desk's ``Windows``: one window for what is shown next, and one more for
each that the person pinned (or is writing a comment in). It is also how the guided display points
into them (``GuideDisplay.add_places``): a place is a target, ``code:lines=1758``.

- **The page** (``CodePage``) is a ``QTextBrowser`` with one paragraph per line. Shades are extra
  selections, so they change without making the page again.
- **Whose movement is it?** The view is moved by us only in ``go`` (a glide, or at once). Every
  wheel turn, press and key on the page or its scroll bars is the person's: it ends a glide where
  it is, and *Back to line N* appears.
- **Where the mouse rests** is kept only while the person shares it, as the line it is on now.
"""

from __future__ import annotations

from collections.abc import Callable, Container, Iterator, Sequence
from dataclasses import replace

from graphkit_core.exhibit import (
    Author,
    Checkouts,
    CommentError,
    Desk,
    Exhibit,
    ExhibitError,
    Lines,
    Look,
    PlaceError,
    parse_place,
)
from graphkit_core.exhibit.comments import PURPOSES
from graphkit_core.exhibit.desk import NAMES, PREFIX, origin_words, shade_words
from graphkit_core.exhibit.page import (
    MARGIN,
    SHADES,
    Colours,
    code_column,
    code_page,
    colours,
    event_of,
)
from graphkit_core.exhibit.places import find_word, line
from graphkit_core.exhibit.sources import editor_step, find_editor
from graphkit_core.guide import Target

from qt_graphkit._qt import Qt, QtCore, QtGui, QtWidgets, Signal
from qt_graphkit.widgets.overlays import FloatingCard, window_room

AT = 0.4  # of the page's height: where a line that is gone to stands
DWELL_MS = 600  # the mouse has to stay on a line this long to rest there
ZOOM = (0.6, 3.0)
GAP = 12  # pixels between a window and what it stands beside
FIRST = (100, 30)  # characters and lines it should show at first, where the window allows it
PLACE = (0.02, 0.12, 0.5, 0.68)  # x, y, width, height at first, as shares of the window
FOUND = ("#ffb454", "#8a5a00")  # the word found now, on a light and a dark page
CLICKED = ("#e4e7eb", "#34373f")
_KEYS = (
    Qt.Key.Key_Up,
    Qt.Key.Key_Down,
    Qt.Key.Key_PageUp,
    Qt.Key.Key_PageDown,
    Qt.Key.Key_Home,
    Qt.Key.Key_End,
    Qt.Key.Key_Space,
)


def _units(text: str) -> int:
    """How many positions ``text`` takes in a Qt document (UTF-16)."""
    return len(text) + sum(ord(c) > 0xFFFF for c in text)


class CodePage(QtWidgets.QTextBrowser):
    event_clicked = Signal(object)  # graphkit_core.exhibit.page.Event
    person_moved = Signal()  # a wheel turn, a press or a key of the person's
    view_changed = Signal()  # another part may be in view (anyone's doing)
    rested = Signal(int)  # the line the mouse rests on, 0: none
    zoomed = Signal(int)  # Ctrl and the wheel: one step up or down

    def __init__(self, parent: QtWidgets.QWidget | None = None) -> None:
        super().__init__(parent)
        self.setOpenLinks(False)
        self.setLineWrapMode(QtWidgets.QTextEdit.LineWrapMode.NoWrap)
        self.setUndoRedoEnabled(False)
        self.exhibit: Exhibit | None = None
        self.moved_by = ""
        self.sharing = False
        self.resting = 0
        self._over = 0
        self._blocks: dict[int, QtGui.QTextBlock] = {}
        self._goal: Lines | None = None  # where a glide goes
        self._start = 0
        self._glide = QtCore.QVariantAnimation(self)
        self._glide.setStartValue(0.0)
        self._glide.setEndValue(1.0)
        self._glide.setEasingCurve(QtCore.QEasingCurve.Type.InOutCubic)
        self._glide.valueChanged.connect(self._glided)
        self._dwell = QtCore.QTimer(self)
        self._dwell.setSingleShot(True)
        self._dwell.setInterval(DWELL_MS)
        self._dwell.timeout.connect(self._rests)
        self.anchorClicked.connect(self._anchor)
        for bar in (self.verticalScrollBar(), self.horizontalScrollBar()):
            bar.installEventFilter(self)
            bar.valueChanged.connect(lambda _: self.view_changed.emit())

    # ---- what a kind of exhibit says about its page ------------------------------------------
    def column(self) -> int:
        """How many characters stand before the code on every line."""
        return code_column(self.exhibit) if self.exhibit is not None else 8

    def colours_of(self, dark: bool) -> Colours:
        return colours(dark)

    # ---- the page --------------------------------------------------------------------------
    def set_page(self, exhibit: Exhibit, html: str, dark: bool) -> None:
        """Show ``html``; what was at the top stays there if it is still on the page."""
        top, chosen = self._anchor_line(), self._selection_ends()
        if self.exhibit is None or self.exhibit.number != exhibit.number:
            chosen = []  # another exhibit: what was selected is gone
        self.exhibit = exhibit
        c = self.colours_of(dark)
        looks = self.palette()
        looks.setColor(QtGui.QPalette.ColorRole.Base, QtGui.QColor(c.back))
        looks.setColor(QtGui.QPalette.ColorRole.Text, QtGui.QColor(c.text))
        self.setPalette(looks)
        self._blocks = {}  # the old page's: what it says while it is replaced is not to be used
        self.setHtml(html)
        block = self.document().begin()
        while block.isValid():
            if block.userState() > 0:
                self._blocks[block.userState()] = block
            block = block.next()
        if len(chosen) == 2 and all(n in self._blocks for n, _ in chosen):
            cursor = self.textCursor()
            modes = (QtGui.QTextCursor.MoveMode.MoveAnchor, QtGui.QTextCursor.MoveMode.KeepAnchor)
            for (n, column), mode in zip(chosen, modes, strict=True):
                cursor.setPosition(self._blocks[n].position() + column, mode)
            self.setTextCursor(cursor)
        self._put_back(top)

    def _selection_ends(self) -> list[tuple[int, int]]:
        """Both ends of what is selected, as (line, place in its row); [] for nothing."""
        cursor = self.textCursor()
        if not cursor.hasSelection():
            return []
        blocks = [(self.document().findBlock(p), p) for p in (cursor.anchor(), cursor.position())]
        return [(b.userState(), p - b.position()) for b, p in blocks]

    def set_text_font(self, font: QtGui.QFont) -> None:
        """Another size: the line at the top stays there."""
        top = self._anchor_line()
        self.setFont(font)  # the document follows it
        self.document().setDefaultFont(font)
        self.setTabStopDistance(4 * QtGui.QFontMetricsF(font).horizontalAdvance(" "))
        self._put_back(top)

    def _anchor_line(self) -> tuple[int, int] | None:
        """The line to keep in place, and its distance from the top of the page: the one that is
        pointed at if it is in view, else the first in view."""
        view = self.in_view()
        if view is None:
            return None
        n = self._goal.first if self._goal and self._goal.first in view else view.first
        rect = self.line_rect(n)
        return (n, rect.top()) if rect is not None else None

    def _put_back(self, kept: tuple[int, int] | None) -> None:
        rect = self.line_rect(kept[0]) if kept else None
        if rect is not None:
            bar = self.verticalScrollBar()
            bar.setValue(bar.value() + rect.top() - kept[1])
        self.view_changed.emit()

    def columns(self) -> int:
        """How many characters fit on a line of the page."""
        wide = QtGui.QFontMetricsF(self.document().defaultFont()).horizontalAdvance("0")
        return int((self.viewport().width() - 2 * self.document().documentMargin()) / max(wide, 1))

    def clear_goal(self) -> None:
        self._goal = None
        self.stop()

    # ---- where things are --------------------------------------------------------------------
    def line_rect(self, n: int) -> QtCore.QRect | None:
        """A line's row on the page, as wide as the page (None: not on it)."""
        block = self._blocks.get(n)
        if block is None or not block.isValid():
            return None
        r = self.cursorRect(QtGui.QTextCursor(block))
        return QtCore.QRect(0, r.top(), self.viewport().width(), r.height())

    def said_rect(self, n: int) -> QtCore.QRect | None:
        """A line's row as far as it says something: its numbers, its code."""
        rect = self.line_rect(n)
        if rect is None:
            return None
        end = QtGui.QTextCursor(self._blocks[n])
        end.movePosition(QtGui.QTextCursor.MoveOperation.EndOfBlock)
        rect.setRight(min(self.cursorRect(end).right() + 4, rect.right()))
        return rect

    def place_rect(self, place: Lines) -> QtCore.QRect | None:
        """A place's lines, or its word, on the page."""
        if place.text:
            box = self._word_cursor(place)
            if box is None:
                return None
            start, end = QtGui.QTextCursor(box), QtGui.QTextCursor(box)
            start.setPosition(box.selectionStart())
            end.setPosition(box.selectionEnd())
            a, b = self.cursorRect(start), self.cursorRect(end)
            return QtCore.QRect(a.left(), a.top(), b.left() - a.left(), a.height())
        shown = [n for n in (place.first, place.last) if n in self._blocks]
        if not shown:
            return None
        return self.line_rect(shown[0]).united(self.line_rect(shown[-1]))

    def margin_tip(self, n: int) -> QtCore.QPoint:
        """Where a pointer's tip goes: just left of a line's number."""
        block = self._blocks[n]
        cursor = QtGui.QTextCursor(block)
        text = block.text()
        cursor.setPosition(block.position() + len(text) - len(text.lstrip(" ")) if text else 0)
        if not text[MARGIN:].strip():
            cursor.setPosition(block.position())
        r = self.cursorRect(cursor)
        return QtCore.QPoint(max(r.left() - 4, 0), r.center().y())

    def _span(self, n: int, start: int, end: int) -> QtGui.QTextCursor | None:
        """Columns ``start`` to ``end`` of a line's code, as a selection."""
        block = self._blocks.get(n)
        if block is None or self.exhibit is None:
            return None
        code = self.exhibit.content[n - 1]
        at = block.position() + self.column()
        cursor = QtGui.QTextCursor(block)
        cursor.setPosition(at + _units(code[:start]))
        cursor.setPosition(at + _units(code[:end]), QtGui.QTextCursor.MoveMode.KeepAnchor)
        return cursor

    def _word_cursor(self, place: Lines) -> QtGui.QTextCursor | None:
        found = find_word(self.exhibit.content, place) if self.exhibit else None
        return self._span(*found) if found else None

    def line_at(self, pos: QtCore.QPoint) -> int:
        """The line at a point of the page; on a note, the line it is under; else 0."""
        block = self.cursorForPosition(pos).block()
        r = self.cursorRect(QtGui.QTextCursor(block))
        bottom = r.top() + self.document().documentLayout().blockBoundingRect(block).height()
        return abs(block.userState()) if r.top() <= pos.y() <= bottom else 0

    def in_view(self) -> Lines | None:
        """The lines in view now."""
        room = self.viewport().rect()
        if self.exhibit is None or not self._blocks or room.height() < 4:
            return None
        seen = []
        block = self.cursorForPosition(QtCore.QPoint(2, 2)).block()
        while block.isValid():
            r = self.cursorRect(QtGui.QTextCursor(block))
            if r.center().y() > room.bottom():
                break
            if r.center().y() >= 0 and block.userState() > 0:
                seen.append(block.userState())
            block = block.next()
        return Lines(seen[0], seen[-1]) if seen else None

    # ---- what is selected ----------------------------------------------------------------------
    def _selected_parts(self) -> Iterator[tuple[int, str]]:
        """(line, the part of its code that is selected), from the file's own text."""
        cursor = self.textCursor()
        if not cursor.hasSelection() or self.exhibit is None:
            return
        first, last = cursor.selectionStart(), cursor.selectionEnd()
        for n, block in self._blocks.items():
            at = block.position() + self.column()
            if first > block.position() + block.length() - 1 or last <= block.position():
                continue
            raw = self.exhibit.content[n - 1].encode("utf-16-le", "replace")
            part = raw[2 * max(first - at, 0) : 2 * max(last - at, 0)]
            yield n, part.decode("utf-16-le", "replace")

    def selected(self) -> Lines | None:
        """The selected lines; a selection within one line is a word's place."""
        parts = list(self._selected_parts())
        if not parts:
            return None
        if len(parts) == 1:
            n, text = parts[0]
            whole = text.strip() == self.exhibit.content[n - 1].strip()
            return Lines(n, n, "" if whole else text.strip())
        return Lines(parts[0][0], parts[-1][0])

    def selected_code(self) -> str:
        return "\n".join(text for _, text in self._selected_parts())

    def createMimeDataFromSelection(self) -> QtCore.QMimeData:  # noqa: N802 - Qt override
        """Ctrl+C: the code itself, without the numbers and the notes."""
        # Qt's own object, filled anew. The clipboard may hold it until the program has ended, and
        # one made in Python is then destroyed without a Python: a crash at exit.
        data = super().createMimeDataFromSelection()
        data.text()  # it takes the page's text when first asked, and would do so later
        data.clear()
        data.setText(self.selected_code())
        return data

    # ---- shades ------------------------------------------------------------------------------
    def shade(
        self,
        dark: bool,
        clicked: Lines | None = None,
        found: list[tuple[int, int, int]] = (),
        now: int = -1,
    ) -> None:
        """The exhibit's shades, the clicked lines and the words found (``now``: which of them
        is the one gone to)."""
        made = []

        def rows(place: Lines, colour: str) -> None:
            for n in range(place.first, place.last + 1):
                if n in self._blocks:
                    look = QtWidgets.QTextEdit.ExtraSelection()
                    look.cursor = QtGui.QTextCursor(self._blocks[n])
                    look.format.setBackground(QtGui.QColor(colour))
                    look.format.setProperty(QtGui.QTextFormat.Property.FullWidthSelection, True)
                    made.append(look)

        def word(cursor: QtGui.QTextCursor | None, colour: str) -> None:
            if cursor is not None:
                look = QtWidgets.QTextEdit.ExtraSelection()
                look.cursor = cursor
                look.format.setBackground(QtGui.QColor(colour))
                made.append(look)

        if clicked is not None:
            rows(clicked, CLICKED[dark])
        for s in self.exhibit.shades if self.exhibit else ():
            colour = SHADES[s.role][dark]
            if s.place.text:
                word(self._word_cursor(s.place), colour)
            else:
                rows(s.place, colour)
        for i, (n, start, end) in enumerate(found):
            if n in self._blocks:
                word(self._span(n, start, end), FOUND[dark] if i == now else CLICKED[dark])
        self.setExtraSelections(made)

    # ---- our own movement ----------------------------------------------------------------------
    @property
    def gliding(self) -> bool:
        return self._glide.state() == QtCore.QAbstractAnimation.State.Running

    def go(self, place: Lines, ms: int = 0) -> None:
        """Bring ``place`` to ``AT`` of the page's height."""
        self.stop()
        self._goal, self._start = place, self.verticalScrollBar().value()
        self.moved_by = "agent"
        if ms > 0 and self.isVisible():
            self._glide.setDuration(ms)
            self._glide.start()
        else:
            self._glided(1.0)

    def _glided(self, share) -> None:
        rect = self.place_rect(self._goal) if self._goal else None
        if rect is None:
            return
        bar, room = self.verticalScrollBar(), self.viewport().rect()
        line_height = min(rect.height(), room.height() // 2)
        end = bar.value() + rect.top() + line_height // 2 - room.height() * AT
        end = min(max(end, bar.minimum()), bar.maximum())
        bar.setValue(round(self._start + (end - self._start) * float(share)))
        side = self.horizontalScrollBar()
        if self._goal.text and rect.right() + side.value() > room.width() - 20:
            side.setValue(side.value() + rect.right() - room.width() + 60)
        else:
            side.setValue(0)

    def stop(self) -> None:
        self._glide.stop()

    # ---- the person's ------------------------------------------------------------------------
    def _theirs(self) -> None:
        self.stop()
        self.moved_by = "person"
        self.person_moved.emit()

    def eventFilter(self, obj, event) -> bool:  # noqa: N802 - Qt override
        kind = event.type()
        if kind in (QtCore.QEvent.Type.Wheel, QtCore.QEvent.Type.MouseButtonPress):
            self._theirs()
        return False

    def wheelEvent(self, event) -> None:  # noqa: N802 - Qt override
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            if turn := event.angleDelta().y():
                self.zoomed.emit(1 if turn > 0 else -1)
            event.accept()
            return
        self._theirs()
        super().wheelEvent(event)
        event.accept()  # at its end the page still keeps the wheel: not the graph under it

    def mousePressEvent(self, event) -> None:  # noqa: N802 - Qt override
        self._theirs()
        super().mousePressEvent(event)

    def keyPressEvent(self, event) -> None:  # noqa: N802 - Qt override
        if event.key() in _KEYS:
            self._theirs()
        super().keyPressEvent(event)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802 - Qt override
        super().mouseMoveEvent(event)
        self._mouse_on(self.line_at(event.position().toPoint()) if self.sharing else 0)

    def leaveEvent(self, event) -> None:  # noqa: N802 - Qt override
        self._mouse_on(0)
        super().leaveEvent(event)

    def set_sharing(self, on: bool) -> None:
        self.sharing = on
        self.setMouseTracking(on)
        self.viewport().setMouseTracking(True)  # links under the mouse need it either way
        self._mouse_on(0)

    def _mouse_on(self, n: int) -> None:
        if n == self._over:
            return
        self._over = n
        self._dwell.stop()
        if self.resting:
            self.resting = 0
            self.rested.emit(0)
        if n and self.sharing:
            self._dwell.start()

    def _rests(self) -> None:
        if self.sharing and self._over:
            self.resting = self._over
            self.rested.emit(self.resting)

    def _anchor(self, url: QtCore.QUrl) -> None:
        event = event_of(url.toString(QtCore.QUrl.ComponentFormattingOption.FullyEncoded))
        if event is not None:
            self.event_clicked.emit(event)


def _tool(text: str, tip: str, slot: Callable[[], None]) -> QtWidgets.QPushButton:
    b = QtWidgets.QPushButton(text)
    b.setAutoDefault(False)
    b.setToolTip(tip)
    b.clicked.connect(lambda _=False: slot())
    return b


def _small(text: str, tip: str, slot: Callable[[], None]) -> QtWidgets.QToolButton:
    b = QtWidgets.QToolButton()
    b.setText(text)
    b.setToolTip(tip)
    b.clicked.connect(lambda _=False: slot())
    return b


class EvidenceWindow(FloatingCard):
    """One exhibit's window. ``EvidenceWindows`` makes them."""

    placed = Signal()  # the person moved, resized or zoomed it
    page_class = CodePage
    first_size = FIRST  # characters and lines

    def __init__(self, host: EvidenceWindows) -> None:
        super().__init__("", host.window, host.window, closable=True)
        self.host, self.desk = host, host.desk
        self.setObjectName("floating-card")
        self.setMinimumSize(360, 260)
        self.dock_button.hide()
        self.close_button.setToolTip("Close it (its comments stay saved)")
        self.number = 0
        self.resting = False  # off stage with what it belongs to (D47): as it is, but not seen
        self.at: tuple[float, float] = PLACE[:2]  # its place, as shares of the room there is
        self.zoom = 1.0
        self.clicked: Lines | None = None
        self.every = False  # resolved and dropped comments too
        self._step = None  # how to open the working copy in an editor
        self._away: Lines | None = None  # what Back goes to
        self._writing: tuple[str, str] | None = None  # ("new", place), ("edit" or "answer", id)
        self._room = 0  # characters there was for a note when the page was made
        self._refit = QtCore.QTimer(self)
        self._refit.setSingleShot(True)
        self._refit.setInterval(120)
        self._refit.timeout.connect(self._notes_fit)
        self._mark = 0  # the mark a new comment came from
        self._hits: list[tuple[int, int, int]] = []
        self._hit = -1

        self.pin = QtWidgets.QToolButton()
        self.pin.setText("Pin")
        self.pin.setCheckable(True)
        self.pin.setAutoRaise(True)
        self.pin.setToolTip("Keep this one open: what is shown next gets a window of its own")
        self.title_row.insertWidget(1, self.pin)

        def label(selectable: bool = False) -> QtWidgets.QLabel:
            made = QtWidgets.QLabel()
            made.setTextFormat(Qt.TextFormat.PlainText)
            made.setWordWrap(True)
            if selectable:
                made.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            return made

        self.origin = label(selectable=True)
        self.legend = label()
        self.legend.setTextFormat(Qt.TextFormat.RichText)  # only words of ours, escaped
        self.legend.linkActivated.connect(self._legend_clicked)
        self.find_text = QtWidgets.QLineEdit()
        self.find_text.setPlaceholderText("Find in this file")
        self.find_text.setClearButtonEnabled(True)
        self.find_text.setMinimumWidth(120)
        self.find_text.textChanged.connect(lambda _: self._look_for())
        self.find_text.installEventFilter(self)
        self.find_count = label()
        self.find_count.setWordWrap(False)
        self.smaller = _small("A−", "Smaller text (Ctrl and the wheel)", lambda: self.step(-1))
        self.larger = _small("A+", "Larger text (Ctrl and the wheel)", lambda: self.step(1))
        self.copy = _tool(
            "Copy code", "The selected lines, or the function: no numbers, no notes", self.copy_code
        )
        self.editor = _tool("Open in VS Code", "", self.open_editor)
        self.rest = QtWidgets.QPushButton("Share where my mouse rests")
        self.rest.setCheckable(True)
        self.rest.setAutoDefault(False)
        self.rest.setToolTip(
            "While this is on, an agent that asks is told which line your mouse rests on now.\n"
            "Nothing is kept. It is off whenever the app starts."
        )
        self.rest.clicked.connect(host.share)
        self.sign = label()
        self.sign.setStyleSheet("font-weight: bold;")
        self.sign.hide()

        self.page = self.page_class()
        self.page.event_clicked.connect(self._event)
        self.page.person_moved.connect(self._person_moved)
        self.page.view_changed.connect(self._view_changed)
        self.page.selectionChanged.connect(self._about_changed)
        self.page.rested.connect(lambda _: self._show_sign())
        self.page.zoomed.connect(self.step)
        self.back = QtWidgets.QPushButton(self.page)
        self.back.setAutoDefault(False)
        self.back.setCursor(Qt.CursorShape.PointingHandCursor)
        self.back.clicked.connect(lambda _=False: self.go_back())
        self.back.hide()

        self.comment = _tool("Comment...", "", lambda: self.write_comment())
        self.from_mark = _tool("", "Write a comment in place of this mark", self._comment_mark)
        self.from_mark.hide()
        self.said = label()  # what happened, what is elsewhere
        self.old = _tool("", "Show or hide resolved and dropped comments", self._toggle_every)
        self.old.setFlat(True)
        self.old.hide()

        # the box a comment is written in
        self.box = QtWidgets.QFrame()
        self.box.setFrameShape(QtWidgets.QFrame.Shape.StyledPanel)
        self.box_title = label()
        self.purpose = QtWidgets.QComboBox()
        for p in PURPOSES:
            self.purpose.addItem(NAMES[p], p)
        self.words = QtWidgets.QPlainTextEdit()
        self.words.setPlaceholderText("What do you want to say about it? (Ctrl+Enter saves)")
        self.words.setTabChangesFocus(True)
        self.words.installEventFilter(self)
        self.save = _tool("Save", "", self.save_comment)
        self.cancel = _tool("Cancel", "", self.cancel_comment)
        lines = QtWidgets.QVBoxLayout(self.box)
        lines.setContentsMargins(6, 4, 6, 4)
        lines.addWidget(self.box_title)
        lines.addWidget(self.words)
        self._row(lines, self.purpose, None, self.save, self.cancel)
        self.box.hide()

        self.body.setContentsMargins(8, 0, 8, 0)
        self.body.setSpacing(4)
        self.body.addWidget(self.origin)
        self.body.addWidget(self.legend)
        self._row(self.body, self.find_text, self.find_count, None, self.smaller, self.larger)
        self.body.addWidget(self.page, 1)
        self.body.addWidget(self.box)
        self._row(self.body, self.comment, self.from_mark, None, self.copy, self.editor)
        self._row(self.body, self.rest, self.sign, self.said, self.old)
        self.closed.connect(lambda: host.put_away(self))
        for keys, slot in (
            (QtGui.QKeySequence.StandardKey.Find, self._to_find),
            (QtGui.QKeySequence.StandardKey.ZoomIn, lambda: self.step(1)),
            (QtGui.QKeySequence.StandardKey.ZoomOut, lambda: self.step(-1)),
        ):
            s = QtGui.QShortcut(QtGui.QKeySequence(keys), self)
            s.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            s.activated.connect(slot)
        self._about_changed()

    @staticmethod
    def _row(column: QtWidgets.QBoxLayout, *parts) -> None:
        row = QtWidgets.QHBoxLayout()
        row.setSpacing(6)
        for part in parts:
            if part is None:
                row.addStretch(1)
            else:
                row.addWidget(part, int(isinstance(part, QtWidgets.QLabel) and part.wordWrap()))
        column.addLayout(row)

    # ---- the exhibit -------------------------------------------------------------------------
    @property
    def exhibit(self) -> Exhibit | None:
        return self.desk.exhibits.get(self.number)

    @property
    def dark(self) -> bool:
        return self.host.window.palette().window().color().lightness() < 128

    def show_exhibit(self, exhibit: Exhibit, place: Lines | None) -> None:
        """Another exhibit, or the same at another place."""
        new = exhibit.number != self.number
        self.number = exhibit.number
        if new:
            self.clicked, self._away = None, None
            self._hits, self._hit = [], -1
            self.page.exhibit = None
            self.page.clear_goal()
            self.page.moved_by = ""
            self.say("")
            self.back.hide()
        self.title.setText(f"{exhibit.number}  {exhibit.title}")
        self.title.setToolTip(exhibit.origin.uid or exhibit.title)
        standing = origin_words(exhibit, self.desk.standing(exhibit))
        note = self.host.checkouts().working_note(exhibit)
        self.origin.setText(f"{standing}." + (f" {note}" if note else ""))
        self.origin.setToolTip(f"Fingerprint of these lines: {exhibit.fingerprint}")
        self._step = editor_step(
            exhibit, exhibit.origin.first, self.host.checkouts(), self.host.find_editor()
        )
        self.editor.setEnabled(bool(self._step.command))
        self.editor.setToolTip(self._step.why or f"Opens the working copy. {note}".strip())
        self.refresh()
        first = [s.place for s in exhibit.shades][:1]
        if place is not None:
            self.page.go(place)
        elif new:
            goal = first[0] if first else line(exhibit.origin.first)
            # a function that fits with its evidence is shown from its first line
            self.page.go(line(min(exhibit.origin.first, goal.first)))
            view = self.page.in_view()
            if view is None or goal.first not in view:
                self.page.go(goal)
        if place is None:
            self.page.clear_goal()  # nothing is pointed at
            self.page.moved_by = ""
        self._look_for(keep=True)
        self.show_marks()

    def refresh(self) -> None:
        """The page again: another part, other notes, other shades, another theme."""
        ex = self.exhibit
        if ex is None:
            return
        notes, elsewhere = self.desk.notes(self.number, self.every)
        self._room = self._note_room()
        self.page.set_page(ex, code_page(ex, self.dark, notes, self._room), self.dark)
        self._shade()
        self.old.setVisible(bool(elsewhere) or self.every)
        self.old.setText("Hide resolved" if self.every else elsewhere)
        self.old.setEnabled(self.every or "resolved" in elsewhere)
        said = []
        for role, shades in shade_words(ex.shades):
            mark = f'<span style="background-color:{SHADES[role][self.dark]}">&nbsp;&nbsp;</span>'
            places = ", ".join(
                f'<a href="{s.place.first}">{_escape(s.place.words)}</a>'
                + (f" ({_escape(s.why)}{', by an agent' if s.by else ''})" if s.why else "")
                for s in shades
            )
            said.append(f"{mark} <b>{role.capitalize()}</b>: {places}")
        self.legend.setText("<br/>".join(said))
        self.legend.setVisible(bool(said))

    def _note_room(self) -> int:
        """Characters there are for a note."""
        return self.page.columns() - code_column(self.exhibit)

    def _shade(self) -> None:
        self.page.shade(self.dark, self.clicked, self._hits[:2000], self._hit)

    def _legend_clicked(self, first: str) -> None:
        if first.isdigit():
            self.go(line(int(first)))

    def go(self, place: Lines, ms: int = 0) -> None:
        """Show ``place``: the page grows to it, or moves there, when it is not on it."""
        ex = self.exhibit
        grown = ex.including(place)
        if grown.shown != ex.shown:
            self.desk.exhibits[self.number] = grown
            self.refresh()
        self._away = None
        self.page.go(place, ms)
        self._view_changed()

    # ---- scrolling, and back -------------------------------------------------------------------
    def _person_moved(self) -> None:
        """They took over the view: what was being gone to is one press away."""
        if self.page._goal is not None:
            self._away = self.page._goal
            QtCore.QTimer.singleShot(0, self, self._view_changed)

    def _view_changed(self) -> None:
        place = self._away
        rect = self.page.place_rect(place) if place is not None else None
        room = self.page.viewport().rect()
        away = place is not None and not (
            rect is not None and 0 <= rect.center().y() <= room.height()
        )
        if place is not None:
            self.back.setText(f"Back to {self.exhibit.words(line(place.first))}")
            self.back.adjustSize()
            spot = self.page.viewport().geometry()
            self.back.move(
                spot.center().x() - self.back.width() // 2,
                spot.bottom() - self.back.height() - 8,
            )
        self.back.setVisible(away)
        if away:
            self.back.raise_()
        self.host.page_moved()

    def go_back(self) -> None:
        if self._away is not None:
            self.go(self._away, 250)
            self.back.hide()

    # ---- what the person does on the page --------------------------------------------------------
    def _event(self, event) -> None:
        if event.kind == "more":
            ex = self.exhibit
            made = ex.more_above() if event.id == "above" else ex.more_below()
            self.desk.exhibits[self.number] = made
            self.refresh()
        elif event.kind == "line" and event.id.isdigit():
            n = int(event.id)
            more = QtWidgets.QApplication.keyboardModifiers() & Qt.KeyboardModifier.ShiftModifier
            if more and self.clicked is not None:
                ends = (self.clicked.first, self.clicked.last, n)
                self.clicked = Lines(min(ends), max(ends))
            else:
                self.clicked = line(n)
            self.page.setTextCursor(QtGui.QTextCursor(self.page._blocks[n]))  # nothing selected
            self._shade()
            self._about_changed()
            self.host.line_clicked.emit(self.number, n)
        elif event.kind == "note":
            self._note(event.id, event.action)

    def _note(self, ident: str, action: str) -> None:
        if action in ("answer", "edit"):
            self._write((action, ident))
            return
        self._do(lambda: self.desk.set_state(ident, action, self.host.person()))

    def _do(self, act: Callable[[], object]) -> bool:
        try:
            act()
        except (CommentError, ExhibitError, PlaceError, OSError) as exc:
            self.say(str(exc))
            return False
        return True

    def say(self, text: str) -> None:
        self.said.setText(text)

    def about(self) -> Lines | None:
        """What a comment would be about: what is selected, else the clicked lines."""
        return self.page.selected() or self.clicked

    def _about_changed(self) -> None:
        place = self.about()
        self.comment.setEnabled(place is not None)
        ex = self.exhibit
        if ex is None or place is None:
            words = ""
        else:
            words = ex.words(line(place.first) if place.text else place)
        self.comment.setText(f"Comment on {words}..." if place else "Comment...")
        self.comment.setToolTip(
            "Saved apart from the code, on this computer"
            if place
            else "First click a line's number (with Shift: up to there), or select some code"
        )

    def look(self) -> Look:
        sharing = self.host.sharing
        rests = self.page.resting if sharing else 0
        return Look(
            self.page.in_view(),
            self.clicked,
            self.page.selected(),
            line(rests) if rests else None,
            sharing,
            self.page.moved_by,
        )

    def show_sharing(self) -> None:
        self.rest.setChecked(self.host.sharing)
        self.page.set_sharing(self.host.sharing)
        self._show_sign()

    def _show_sign(self) -> None:
        self.sign.setVisible(self.host.sharing)
        n = self.page.resting
        now = f"line {n}" if n else "no line"
        self.sign.setText(f"● ON. An agent that asks is told: {now}")

    # ---- comments ------------------------------------------------------------------------------
    @property
    def has_draft(self) -> bool:
        return self._writing is not None and bool(self.words.toPlainText().strip())

    def write_comment(self, place: Lines | None = None) -> None:
        place = place or self.about()
        if place is not None:
            self._mark = 0
            self._write(("new", str(place)))

    def _write(self, what: tuple[str, str]) -> None:
        if self.has_draft:
            self.say("First save or cancel the comment you are writing.")
            return
        kind, about = what
        text, title = "", ""
        if kind == "new":
            title = f"Comment on {self.exhibit.words(self.exhibit.check(parse_place(about)))}"
        else:
            found = next(p.comment for p in self.desk.placed(self.number) if p.comment.id == about)
            if kind == "edit":
                title, text = "Edit your comment", found.text
            else:
                title = f"Answer {found.author}"
        self._writing = what
        self.box_title.setText(title)
        self.purpose.setVisible(kind == "new")
        self.purpose.setCurrentIndex(0)
        self.words.setPlainText(text)
        self.words.setFixedHeight(4 * self.words.fontMetrics().lineSpacing() + 12)
        self.box.show()
        self.words.setFocus()

    def save_comment(self) -> None:
        if self._writing is None:
            return
        (kind, about), text, who = self._writing, self.words.toPlainText(), self.host.person()
        acts = {
            "new": lambda: self.desk.comment(
                self.number, parse_place(about), text, who, self.purpose.currentData()
            ),
            "edit": lambda: self.desk.edit(about, text, who),
            "answer": lambda: self.desk.answer(about, text, who),
        }
        writing, self._writing = self._writing, None
        if not self._do(acts[kind]):
            self._writing = writing  # what they wrote stays
            return
        if self._mark:
            self.host.take_mark(self._mark)
        self.cancel_comment()
        self.say("Saved.")

    def cancel_comment(self) -> None:
        self._writing, self._mark = None, 0
        self.words.clear()
        self.box.hide()

    def _toggle_every(self) -> None:
        self.every = not self.every
        self.refresh()

    def show_marks(self) -> None:
        """The newest mark of the person's on a line here can become a comment."""
        marks = self.host.marks_on(self.number)
        self.from_mark.setVisible(bool(marks))
        if marks:
            number, place = marks[-1]
            self.from_mark.setText(f"#{number}: comment on {self.exhibit.words(place)}...")

    def _comment_mark(self) -> None:
        if marks := self.host.marks_on(self.number):
            number, place = marks[-1]
            self.write_comment(place)
            if self._writing == ("new", str(place)):
                self._mark = number

    # ---- find, zoom, copy, the editor ------------------------------------------------------------
    def _to_find(self) -> None:
        self.find_text.setFocus()
        self.find_text.selectAll()

    def _look_for(self, keep: bool = False) -> None:
        """The words found in the whole file; ``keep``: without going to one."""
        ex, text = self.exhibit, self.find_text.text()
        self._hits = ex.find(text) if ex is not None else []
        self._hit = -1
        if self._hits and not keep:
            view = self.page.in_view()
            first = view.first if view else 1
            self._hit = next((i for i, h in enumerate(self._hits) if h[0] >= first), 0)
            self._to_hit()
        else:
            self._shade()
        self._count()

    def find_next(self, by: int = 1) -> None:
        if self._hits:
            self._hit = (self._hit + by) % len(self._hits)
            self._to_hit()
            self._count()

    def _to_hit(self) -> None:
        n, start, end = self._hits[self._hit]
        place = line(n)
        view = self.page.in_view()
        if view is None or n not in view:
            self.go(place)
        self.page.clear_goal()
        self.page.moved_by = "person"
        self._shade()

    def _count(self) -> None:
        n = len(self._hits)
        if not self.find_text.text():
            self.find_count.setText("")
        elif not n:
            self.find_count.setText("not found")
        else:
            self.find_count.setText(f"{self._hit + 1} of {n}" if self._hit >= 0 else f"{n} found")

    def step(self, by: int) -> None:
        self.set_zoom(self.zoom * 1.1**by)
        self.placed.emit()

    def set_zoom(self, zoom: float) -> None:
        self.zoom = min(max(float(zoom), ZOOM[0]), ZOOM[1])
        font = QtGui.QFontDatabase.systemFont(QtGui.QFontDatabase.SystemFont.FixedFont)
        size = self.font().pointSizeF()
        font.setPointSizeF(max((size if size > 0 else 10.0) * self.zoom, 5.0))
        self.page.set_text_font(font)
        self._refit.start()

    def copy_code(self) -> None:
        """Whole lines from the file itself, not from the page."""
        place = self.about() or self.exhibit.origin.lines
        QtWidgets.QApplication.clipboard().setText(self.exhibit.code(place) + "\n")
        self.say(f"Copied {self.exhibit.words(replace(place, text=''))}.")

    def open_editor(self) -> None:
        place = self.about() or self.exhibit.origin.lines
        step = editor_step(
            self.exhibit, place.first, self.host.checkouts(), self.host.find_editor()
        )
        if not step.command:
            self.say(step.why)
        elif self.host.launch(list(step.command)):
            self.say(f"Opened in VS Code. {step.note}".strip())
        else:
            self.say("VS Code did not start.")

    # ---- the window itself -----------------------------------------------------------------------
    def place(self, height: int | None = None) -> None:
        """At its share of the host window's room, and as large as its share of it."""
        if self._granted is not None:
            self.setGeometry(self._granted)
            return
        room = window_room(self.parentWidget())
        if not self._sized and room.width() > 1:
            w, h = self.size_share or PLACE[2:]
            self.resize(round(room.width() * w), round(room.height() * h))
        self.resize(min(self.width(), room.width()), min(self.height(), room.height()))
        free_x, free_y = room.width() - self.width(), room.height() - self.height()
        x, y = self.at
        self.move(round(max(free_x, 0) * x), room.top() + round(max(free_y, 0) * y))

    def move_to(self, pos: QtCore.QPoint, moved: bool = False) -> None:
        super().move_to(pos, moved)
        room = window_room(self.parentWidget())
        free_x, free_y = room.width() - self.width(), room.height() - self.height()
        self.at = (
            min(max(self.x() / free_x, 0.0), 1.0) if free_x > 0 else 0.0,
            min(max((self.y() - room.top()) / free_y, 0.0), 1.0) if free_y > 0 else 0.0,
        )
        if moved:
            self.placed.emit()

    def size_for(self, columns: int, lines: int) -> QtCore.QSize:
        """The window's size that shows so much code at its text size, beside the line numbers.
        What is around the code is as it is now, so ask once the window has been laid out."""
        ex, page = self.exhibit, self.page
        metrics = QtGui.QFontMetricsF(page.document().defaultFont())
        rect = page.line_rect(ex.origin.first) if ex is not None else None
        high = rect.height() if rect is not None else metrics.lineSpacing()
        margin = self.page.column()
        edge = 2 * page.document().documentMargin()
        wide = (columns + margin) * metrics.horizontalAdvance("0") + edge
        around = self.size() - page.viewport().size()
        bar = page.horizontalScrollBar().sizeHint().height()
        if page.horizontalScrollBar().isVisible():
            bar = 0  # it is in what is around
        return QtCore.QSize(
            round(wide) + around.width() + 1, round(lines * high + edge) + around.height() + bar
        )

    def set_geometry_share(self, x: float, y: float, width: float, height: float) -> None:
        self.at = (x, y)
        self.set_share(width, height)

    def changeEvent(self, event) -> None:  # noqa: N802 - Qt override
        super().changeEvent(event)
        kind = event.type()
        if not hasattr(self, "page"):
            return
        if kind == QtCore.QEvent.Type.FontChange:
            self.set_zoom(self.zoom)
        elif kind == QtCore.QEvent.Type.PaletteChange:
            QtCore.QTimer.singleShot(0, self, self.refresh)

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt override
        super().resizeEvent(event)
        if hasattr(self, "page"):
            QtCore.QTimer.singleShot(0, self, self._view_changed)
            self._refit.start()

    def _notes_fit(self) -> None:
        """The notes' lines are broken for the page's width: again when that changed."""
        ex = self.exhibit
        if ex is not None and self._note_room() != self._room:
            if self.desk.notes(self.number, self.every)[0]:
                self.refresh()

    def eventFilter(self, obj, event) -> bool:  # noqa: N802 - Qt override
        if event.type() == QtCore.QEvent.Type.KeyPress:
            enter = event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter)
            mods = event.modifiers()
            if obj is self.find_text and enter:
                self.find_next(-1 if mods & Qt.KeyboardModifier.ShiftModifier else 1)
                return True
            if obj is self.words and enter and mods & Qt.KeyboardModifier.ControlModifier:
                self.save_comment()
                return True
        return super().eventFilter(obj, event)


def _escape(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _start(command: list[str]) -> bool:
    """Start a program on its own, without a shell."""
    out = QtCore.QProcess.startDetached(command[0], command[1:])
    return bool(out[0] if isinstance(out, tuple) else out)


class EvidenceWindows(QtCore.QObject):
    """The desk's windows over a host's main window, and its places for the guided display."""

    line_clicked = Signal(int, int)  # exhibit, line
    shown = Signal(object)  # an exhibit, now in front of the person
    remembered = Signal(object)  # the place, size and zoom the person gave a window
    gone = Signal(int)  # an exhibit's window was closed
    pinned = Signal(object)  # the person pinned this window
    moved = Signal()  # a page scrolled: what is drawn over a line goes with it
    rested = Signal(bool)  # windows left the view with their stage (True), or came back (D47)
    stands = Signal()  # a window came, went, moved or has another size

    prefix = PREFIX
    title = "Places in the code shown"
    window_class = EvidenceWindow

    def __init__(
        self,
        window: QtWidgets.QWidget,
        desk: Desk,
        checkouts: Callable[[], Checkouts],
        person: Callable[[], Author],
    ) -> None:
        super().__init__(window)
        self.window, self.desk = window, desk
        self.checkouts, self.person = checkouts, person
        self.find_editor: Callable[[], str] = find_editor
        self.launch: Callable[[list[str]], bool] = _start
        self.windows: list[EvidenceWindow] = []
        self.sharing = False  # where the mouse rests: the person's switch, off at every start
        self.kept = {"share": PLACE, "zoom": 1.0}
        # what a window stands beside until the person has placed one (in the host window), so
        # that the code does not cover the panel it was opened from
        self.beside: Callable[[], QtCore.QRect | None] = lambda: None
        # whether a window takes all the free width beside that (the graph is off stage, D47)
        self.fill: Callable[[], bool] = lambda: False
        self._by_person = False
        self.display = None  # the GuideDisplay, once it knows these places
        self.text_font: QtGui.QFont | None = None
        desk.windows = self

    # ---- graphkit_core.exhibit.desk.Windows ------------------------------------------------------
    def show(self, exhibit: Exhibit, place: Lines | None) -> None:
        w = self._of(exhibit.number) or self._free() or self._make()
        was = w.number
        w.resting = False
        if was and was != exhibit.number:
            self.desk.closed(was)
            w.cancel_comment()
        first = w.isHidden() and not was and not self._by_person  # (a folded one has its place)
        if first:
            self._stand_beside(w)
        w.show_exhibit(exhibit, place)
        w.show()
        w.raise_()
        if not was or was != exhibit.number:
            # the page has its size only now: the place again
            QtWidgets.QApplication.sendPostedEvents(w, QtCore.QEvent.Type.LayoutRequest)
            if first:  # what is around the code is known now
                self._stand_beside(w, w.size_for(*w.first_size))
                QtWidgets.QApplication.sendPostedEvents(w, QtCore.QEvent.Type.LayoutRequest)
            w.show_exhibit(exhibit, place) if place is not None else w.page.view_changed.emit()
        if self.display is not None:
            self.display.raise_parts()
        self.shown.emit(exhibit)

    def rest(self, on: bool, numbers: Container[int] | None = None) -> None:
        """Out of the view with the stage they belong to, or back: the exhibits stay open, and
        everything in their windows as it is (a comment that is being written too)."""
        some = [
            w
            for w in self.windows
            if w.number and w.resting != on and (numbers is None or w.number in numbers)
        ]
        for w in some:
            w.resting = on
            w.page.stop()
            w.setVisible(not on)
            if not on:
                w.place()
                w.raise_()
        if some:
            self.rested.emit(on)
            if self.display is not None:
                self.display.raise_parts()

    def stand_again(self) -> None:
        """The room changed (a line came at the window's top, the graph left its stage), the
        window's size did not."""
        for w in self.windows:
            if w.isVisible() and w.number:
                if not self._by_person and w._granted is None:
                    self._stand_beside(w, w.size_for(*w.first_size))
                w.place()

    def changed(self, number: int) -> None:
        if (w := self._of(number)) is not None:
            w.refresh()

    def look(self, number: int) -> Look:
        w = self._of(number)
        return w.look() if w is not None and not w.isHidden() else Look()  # folded: not in view

    def close(self, number: int) -> None:
        if (w := self._of(number)) is not None:
            self._hide(w)

    # ---- the windows ---------------------------------------------------------------------------
    def _of(self, number: int) -> EvidenceWindow | None:
        return next((w for w in self.windows if number and w.number == number), None)

    def _free(self) -> EvidenceWindow | None:
        return next((w for w in self.windows if not w.pin.isChecked() and not w.has_draft), None)

    def current(self) -> EvidenceWindow | None:
        """The window shown last, if it is open."""
        return self._of(self.desk.current)

    def _make(self) -> EvidenceWindow:
        w = self.window_class(self)
        if self.text_font is not None:
            w.setFont(self.text_font)
        x, y, width, height = self.kept["share"]
        by = 0.06 * len([o for o in self.windows if o.isVisible()])  # beside the others
        w.set_geometry_share((x + by) % 1.0, (y + by) % 1.0, width, height)
        w.set_zoom(self.kept["zoom"])
        w.show_sharing()
        w.placed.connect(lambda: self._placed(w))
        w.share_changed.connect(lambda *_: self._placed(w))
        w.pin.toggled.connect(lambda on: self.pinned.emit(w) if on else None)
        self.windows.append(w)
        w.installEventFilter(self)
        return w

    def eventFilter(self, obj, event) -> bool:  # noqa: N802 - Qt override
        types = QtCore.QEvent.Type
        if event.type() in (types.Move, types.Resize, types.Show, types.Hide):
            self.stands.emit()
        return False

    def _stand_beside(self, w: EvidenceWindow, useful: QtCore.QSize | None = None) -> None:
        """On the wider side of ``beside``, when there is room for a window there. ``useful``: the
        size that shows enough code; it gets that, as far as there is room."""
        rect, room = self.beside(), window_room(self.window)
        fill = self.fill()
        wish, high = round(room.width() * PLACE[2]), PLACE[3]
        if useful is not None:
            wish = max(wish, useful.width())
            most = (room.height() - 2 * GAP) / max(room.height(), 1)
            high = max(high, min(useful.height() / max(room.height(), 1), most))
        if fill:
            wish, high = room.width(), (room.height() - 2 * GAP) / max(room.height(), 1)
        alone = rect is None or any(o is not w and not o.isHidden() for o in self.windows)
        left = right = 0
        if not alone:
            left, right = rect.left() - 2 * GAP, room.right() - rect.right() - 2 * GAP
        width = min(wish, max(left, right))
        if alone or width < w.minimumWidth():
            if useful is not None:
                width = min(wish, room.width() - 2 * GAP)
                w.set_geometry_share(*w.at, width / room.width(), high)
            return
        x = rect.right() + GAP if right >= left else rect.left() - GAP - width
        free = max(room.width() - width, 1)
        w.set_geometry_share(x / free, 0.5 if fill else PLACE[1], width / room.width(), high)

    def _placed(self, w: EvidenceWindow) -> None:
        self._by_person = True
        self.kept = {"share": (*w.at, *(w.size_share or PLACE[2:])), "zoom": w.zoom}
        self.remembered.emit(dict(self.kept))

    def restore(self, share=None, zoom=None) -> None:
        """The place, size and zoom of the next window, as ``remembered`` gave them."""
        if share is not None:
            self.kept["share"], self._by_person = tuple(share), True
        if zoom is not None:
            self.kept["zoom"] = zoom

    def put_away(self, w: EvidenceWindow) -> None:
        """The person closed it. A comment they had not saved keeps it open."""
        if w.has_draft:
            w.say("First save or cancel the comment you are writing.")
            return
        number = w.number
        self._hide(w)
        self.desk.closed(number)

    def _hide(self, w: EvidenceWindow) -> None:
        number, w.number = w.number, 0
        w.resting = False
        w.hide()
        w.page.stop()
        w.pin.setChecked(False)
        w.cancel_comment()
        self.gone.emit(number)

    def share(self, on: bool) -> None:
        self.sharing = bool(on)
        for w in self.windows:
            w.show_sharing()

    def set_font(self, font: QtGui.QFont) -> None:
        self.text_font = QtGui.QFont(font)
        for w in self.windows:
            w.setFont(font)

    def page_moved(self) -> None:
        self.moved.emit()

    # ---- marks (graphkit_core.marks) -------------------------------------------------------------
    def marks_on(self, number: int) -> list[tuple[int, Lines]]:
        """The person's marks on lines of an exhibit: (the mark's number, the place)."""
        found = []
        for m in self.display.guide.marks if self.display is not None else ():
            if m.by == "person" and m.target.startswith(f"{PREFIX}{number}:"):
                try:
                    found.append((m.number, self.desk.resolve(m.target)[1]))
                except (ExhibitError, PlaceError):
                    continue
        return found

    def take_mark(self, number: int) -> None:
        mark = self.display.guide.marks.get(number) if self.display is not None else None
        if mark is not None:
            self.display.guide.marks.toggle(mark.target, mark.title)

    def marks_changed(self) -> None:
        for w in self.windows:
            if w.number:
                w.show_marks()

    # ---- places for the guided display (GuideDisplay.add_places) ---------------------------------
    def _meant(
        self, name: str, folded: bool = False
    ) -> tuple[EvidenceWindow, Exhibit, Lines] | None:
        """The window, exhibit and lines ``name`` stands for; ``folded``: also when that window is
        folded away now (``widgets.room``)."""
        try:
            ex, place = self.desk.resolve(name)
        except (ExhibitError, PlaceError):
            return None
        w = self._of(ex.number)
        return (w, ex, place) if w is not None and (folded or not w.isHidden()) else None

    def targets(self, limit: int) -> list[Target]:
        """Some places worth pointing at: what is shaded, what is commented on, the function."""
        ex = self.desk.exhibits.get(self.desk.current)
        if ex is None:
            return []
        places = [s.place for s in ex.shades]
        places += [p.found.place for p in self.desk.placed() if p.found.place is not None]
        places.append(ex.origin.lines)
        names = dict.fromkeys(f"{PREFIX}{p}" for p in places)
        return [t for n in names if (t := self.target(n)) is not None][:limit]

    def summary(self) -> Target | None:
        """The line that stands for all the places, when nobody asks for them."""
        ex = self.desk.exhibits.get(self.desk.current)
        if ex is None:
            return None
        note = f"any line of {ex.origin.file}: {PREFIX}lines=N, {PREFIX}lines=N;text=word"
        return Target(PREFIX, f"Places in exhibit {ex.number}, {ex.title}", "places", note=note)

    def target(self, name: str) -> Target | None:
        found = self._meant(name, folded=True)
        if found is None:
            return None
        w, ex, place = found
        kind = "word" if place.text else "line" if place.first == place.last else "lines"
        away = self.rect(name) is None
        return Target(name, self.desk.title(ex, place), kind, visible=True, away=away)

    def widget(self, name: str) -> QtWidgets.QWidget | None:
        found = self._meant(name, folded=True)
        return found[0].page if found else None

    def rect(self, name: str, clamp: bool = False) -> QtCore.QRect | None:
        """Where the place is in the host window now; None when it is out of view (``clamp``: at
        the edge of the page then, for a pointer that is on its way)."""
        found = self._meant(name)
        rect = found[0].page.place_rect(found[2]) if found else None
        if rect is None:
            return None
        port = found[0].page.viewport()
        room = port.rect()
        seen = rect.intersected(room)
        if seen.isEmpty() or seen.height() < min(rect.height(), 8):
            if not clamp:
                return None
            y = min(max(rect.top(), 0), room.height() - rect.height())
            seen = QtCore.QRect(rect.left(), y, rect.width(), rect.height())
        return QtCore.QRect(port.mapTo(self.window, seen.topLeft()), seen.size())

    def tip(self, name: str, rect: QtCore.QRect) -> QtCore.QPoint:
        """The pointer's tip: in the margin, beside the place's first line in view."""
        w, _, place = self._meant(name)
        port = w.page.viewport()
        x = port.mapTo(self.window, w.page.margin_tip(place.first)).x()
        row = w.page.line_rect(place.first)
        return QtCore.QPoint(x, rect.top() + min(row.height(), rect.height()) // 2)

    def frame(self, name: str) -> QtCore.QRect | None:
        """The window around the place: a callout is better beside it than over the code."""
        found = self._meant(name)
        return found[0].geometry() if found else None

    def stand(self) -> tuple[list[QtCore.QRect], list[QtCore.QRect]]:
        """Where the open windows are, and the buttons in them."""
        frames, buttons = [], []
        for w in self.windows:
            if w.isVisible():
                frames.append(w.geometry())
                for b in w.findChildren(QtWidgets.QAbstractButton):
                    if b.isVisible():
                        at = b.mapTo(self.window, QtCore.QPoint(0, 0))
                        buttons.append(QtCore.QRect(at, b.size()))
        return frames, buttons

    def keep_clear(self, name: str) -> list[QtCore.QRect]:
        """The lines in view that no callout should cover, each as far as its words go: the place
        (these first), what is shaded, what the person clicked."""
        found = self._meant(name)
        if found is None:
            return []
        w, ex, place = found
        wanted = [place, *(s.place for s in ex.shades), *([w.clicked] if w.clicked else [])]
        return self._said(w.page, [n for p in wanted for n in range(p.first, p.last + 1)])

    def _said(self, page: CodePage, rows: Sequence[int]) -> list[QtCore.QRect]:
        port, out = page.viewport(), []
        for n in dict.fromkeys(rows):
            rect = page.said_rect(n)
            rect = rect.intersected(port.rect()) if rect is not None else QtCore.QRect()
            if not rect.isEmpty():
                out.append(QtCore.QRect(port.mapTo(self.window, rect.topLeft()), rect.size()))
        return out

    def page_rect(self, name: str) -> QtCore.QRect | None:
        """The part of the window that scrolls, where the code is."""
        if (found := self._meant(name)) is None:
            return None
        port = found[0].page.viewport()
        return QtCore.QRect(port.mapTo(self.window, QtCore.QPoint(0, 0)), port.size())

    def bring(self, name: str, ms: int) -> None:
        """Scroll to the place, as our own movement."""
        if (found := self._meant(name)) is not None:
            found[0].raise_()
            found[0].go(found[2], ms)

    def halt(self) -> None:
        for w in self.windows:
            w.page.stop()

    def at(self, widget: QtWidgets.QWidget, pos: QtCore.QPoint) -> str | None:
        """The name of the line at a point of one of the pages."""
        for w in self.windows:
            if widget == w.page.viewport() and w.number:
                n = w.page.line_at(pos)
                return self.desk.name(w.number, line(n)) if n else None
        return None

    def facts(self, name: str) -> dict:
        found = self._meant(name)
        if found is None:
            return {"gone": True}
        _, ex, place = found
        return {
            "text": ex.code(place),
            "exhibit": ex.number,
            "place": ex.write(place),
            "file": ex.origin.file,
            "revision": ex.origin.revision,
        }

    def watch(self, name: str, pressed: Callable[[], None]) -> Callable[[], None]:
        """``pressed()`` when the person clicks the number of a line of the place."""
        _, ex, place = self._meant(name)

        def heard(number: int, n: int) -> None:
            if number == ex.number and n in place:
                pressed()

        self.line_clicked.connect(heard)
        return lambda: self.line_clicked.disconnect(heard)

    def own(self, obj: QtWidgets.QWidget) -> bool:
        """What goes along with the guide rather than away from it."""
        return any(obj is w.back for w in self.windows)
