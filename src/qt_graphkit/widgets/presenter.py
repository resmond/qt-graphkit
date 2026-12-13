"""The presenter's window (D49, proposed): a window of its own for the second screen. It shows the
sequence strip of what is on the main window, the present step large with its words, what comes
next, the words of the voice, the time, and what was last pressed. Its moves are the sequence's
own, so the main window follows, and the other way round.

It is private: a top-level window, in no picture of the main window and with no target a guide can
point at. It has no button for a verdict; it says that one is awaited and which one came.

A host gives the sequence (``find``), the voice's words (``aloud``) and says when to look again
(``follow``). What to say is ``graphkit_core.sequence``.
"""

from __future__ import annotations

import html
import time
from collections.abc import Callable

from graphkit_core.sequence import Notes, Presenting, Track
from graphkit_core.sequence.presenting import voice_head
from graphkit_core.talk import Aloud

from qt_graphkit._qt import Qt, QtCore, QtGui, QtWidgets, Signal
from qt_graphkit.widgets.guide import markdown_html
from qt_graphkit.widgets.sequence import SequenceStrip, blend

EMPTY = (
    "Nothing is being shown yet",
    "This window is for you, on your second screen. During a review in the main window it shows "
    "the steps, the words and what comes next, and its buttons move the review. Nothing that is "
    "here is ever drawn on the main window.",
)
LARGER = 1.25  # the words of the present step, beside the rest of the window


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
        self._shown = ""

    def loadResource(self, _kind, _name):  # noqa: N802 - Qt override
        return None

    def show_html(self, page: str) -> None:
        """Another page starts at its top; the same one stays where it was scrolled to."""
        if page != self._shown:
            self._shown = page
            self.document().setDocumentMargin(3)  # its words begin where the heading above does
            self.setHtml(page)


class PresenterWindow(QtWidgets.QWidget):
    closed = Signal()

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

        self.title = QtWidgets.QLabel()
        self.title.setTextFormat(Qt.TextFormat.PlainText)
        self.time = QtWidgets.QLabel()
        self.time.setToolTip("Since the first step")
        self.again = QtWidgets.QPushButton("From 0")
        self.again.setToolTip("Start the time again")
        self.menu = QtWidgets.QMenu(self)  # the host's: what can be presented
        self.menu_button = QtWidgets.QToolButton()
        self.menu_button.setText("Script")
        self.menu_button.setToolTip("Present a guide script")
        self.menu_button.setPopupMode(QtWidgets.QToolButton.ToolButtonPopupMode.InstantPopup)
        self.menu_button.setMenu(self.menu)
        for b in (self.again, self.menu_button):
            b.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        head = QtWidgets.QHBoxLayout()
        head.addWidget(self.title, 1)
        for w in (self.time, self.again, self.menu_button):
            head.addWidget(w)

        self.strip = SequenceStrip()
        self.step = QtWidgets.QLabel()
        self.step.setTextFormat(Qt.TextFormat.PlainText)
        self.step.setWordWrap(True)
        for label in (self.title, self.step):
            label.setContentsMargins(3, 0, 3, 0)  # a large J reaches left of where it begins
        self.words, self.beside = Page(), Page()
        self.pressed = QtWidgets.QLabel()
        self.pressed.setTextFormat(Qt.TextFormat.PlainText)
        left = QtWidgets.QVBoxLayout()
        left.addWidget(self.step)
        left.addWidget(self.words, 1)
        body = QtWidgets.QHBoxLayout()
        body.setSpacing(28)
        body.addLayout(left, 5)
        body.addWidget(self.beside, 3)
        self.parts = QtWidgets.QWidget()
        inside = QtWidgets.QVBoxLayout(self.parts)
        inside.setContentsMargins(0, 0, 0, 0)
        inside.setSpacing(18)
        inside.addWidget(self.strip)
        inside.addLayout(body, 1)
        self.empty = QtWidgets.QLabel()
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty.setWordWrap(True)
        self.empty.setTextFormat(Qt.TextFormat.RichText)
        self.pages = QtWidgets.QStackedWidget()
        self.pages.addWidget(self.empty)
        self.pages.addWidget(self.parts)
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(22, 14, 22, 12)
        layout.setSpacing(14)
        layout.addLayout(head)
        layout.addWidget(self.pages, 1)
        layout.addWidget(self.pressed)

        self.again.clicked.connect(self._again)
        self.strip.changed.connect(self._show)
        self._tick = QtCore.QTimer(self)
        self._tick.setInterval(1000)
        self._tick.timeout.connect(self._show_time)
        for keys, does in (
            ("F11", self.toggle_full_screen),
            ("Escape", self._leave_full_screen),
        ):
            QtGui.QShortcut(QtGui.QKeySequence(keys), self).activated.connect(does)
        self.setFocusProxy(self.strip)
        self.set_font(self.font())
        self.resize(1100, 720)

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
            self.words.show_html(self._words_page(notes))
            self.beside.show_html(self._beside_page(notes))
        self._show_time()

    def _words_page(self, notes: Notes) -> str:
        quiet, parts = self._quiet(), []
        for piece in notes.words:
            if piece.head:
                gap = 22 if parts else 0
                parts.append(
                    f'<p style="margin-top:{gap}px;margin-bottom:2px;color:{quiet}">'
                    f"{html.escape(piece.head)}</p>"
                )
            parts.append(_html(piece.text, self.words.font()))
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
            part("Waiting for", f"<b>{plain(notes.waits)}</b>")
        if notes.next_title:
            some = _html(notes.next_words, font) if notes.next_words else ""
            part("Next", f"<b>{plain(notes.next_title)}</b>{some}")
        elif not notes.over:
            part("Next", plain("This is the last step"))
        aloud = self.aloud()
        said = plain(aloud.text) if aloud else ""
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
    def set_font(self, font: QtGui.QFont) -> None:
        self.setFont(font)

        def sized(share: float, bold: bool = False) -> QtGui.QFont:
            f = QtGui.QFont(font)
            f.setPointSizeF(font.pointSizeF() * share)
            f.setBold(bold)
            return f

        self.title.setFont(sized(1.0, True))
        self.time.setFont(sized(1.5, True))
        self.step.setFont(sized(1.9, True))
        self.words.setFont(sized(LARGER))
        self.beside.setFont(font)
        for w in self.strip.findChildren(QtWidgets.QWidget):
            w.setFont(font)
        for w in (self.again, self.menu_button, self.pressed):
            w.setFont(sized(0.85))
        head, says = EMPTY
        self.empty.setFont(font)
        self.empty.setText(f'<p style="font-size:x-large"><b>{head}</b></p><p>{says}</p>')
        self._paint()
        self._show()

    def _paint(self) -> None:
        """The pages have the window's own ground."""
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

    def _repaint(self) -> None:
        self._paint()
        self._show()

    def toggle_full_screen(self) -> None:
        self.setWindowState(self.windowState() ^ Qt.WindowState.WindowFullScreen)

    def _leave_full_screen(self) -> None:
        if self.isFullScreen():
            self.toggle_full_screen()

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt override
        super().resizeEvent(event)
        side = max((self.width() - 34 * self.empty.fontMetrics().height()) // 2, 0)
        self.empty.setContentsMargins(side, 0, side, 0)

    def showEvent(self, event) -> None:  # noqa: N802 - Qt override
        super().showEvent(event)
        self._tick.start()
        self.strip.setFocus()

    def closeEvent(self, event) -> None:  # noqa: N802 - Qt override
        self._tick.stop()
        self.strip.show_track(None)
        super().closeEvent(event)
        self.closed.emit()


__all__ = ["PresenterWindow"]
