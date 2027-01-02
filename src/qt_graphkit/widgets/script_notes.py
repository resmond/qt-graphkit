"""The answer box of the speaking box (unit 6 of the live reviews; after them, 2026-12-31): one
line that is not in use until it is clicked, then three, with the line below the typed one always
empty and the button that clears it in that line. How high it is and when it folds is
graphkit-core's (``speaking_box.notes``); this only draws it and says what was typed.
"""

from __future__ import annotations

from collections.abc import Callable

from graphkit_core.mwidget import design as D
from graphkit_core.speaking_box import notes as N

from qt_graphkit._qt import Qt, QtGui, QtWidgets, Signal
from qt_graphkit.widgets.look import scheme_at


class ScriptNotes(QtWidgets.QPlainTextEdit):
    """``kept``: Enter was pressed, with what was in it; it is then empty, one line, and says
    "Saved"; ``done`` tells that it is. Taken up again it is empty and says nothing: each Enter
    is another note.
    ``cleared``: the person emptied it with its button. ``folded``: it is one line or three now,
    or an answer is being typed or no longer (``typing``), so what holds it has another size.
    ``keep`` is Enter for who has a button for it; ``take_up`` puts it in use, empty."""

    kept = Signal(str)
    done = Signal()
    cleared = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("guide-notes")
        self.open = False
        self.typing = False  # an answer is being typed: what holds it is wider meanwhile
        self.saved = ""  # the answer that is kept: the box says so while it is put away
        self.folded: Callable[[], None] = lambda: None
        self.setPlaceholderText(N.WAITS)
        self.setTabChangesFocus(True)
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)  # only a click puts it in use
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
        self.document().setDocumentMargin(D.SPACE[1])
        self.clear_button = QtWidgets.QToolButton(self)  # inside the box, in its spare line
        self.clear_button.setObjectName("guide-notes-clear")
        self.clear_button.setText(N.CLEAR)
        self.clear_button.setToolTip(N.CLEAR_TIP)
        self.clear_button.setAutoRaise(True)
        self.clear_button.setCursor(Qt.CursorShape.ArrowCursor)
        self.clear_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.clear_button.clicked.connect(self._clear)
        self.clear_button.hide()
        self.textChanged.connect(self._follow)
        self.fit()

    # ---- its form ------------------------------------------------------------------------------
    def _line(self) -> int:
        return QtGui.QFontMetrics(self.font()).lineSpacing()

    def fit(self) -> None:
        """As high as its lines, with the spare one kept free of text while it is open."""
        line, edge = self._line(), 2 * round(self.document().documentMargin())
        spare = N.SPARE * line if self.open else 0
        self.setViewportMargins(0, 0, 0, spare)
        self.setFixedHeight(N.lines(self.open) * line + edge)
        self.clear_button.setFont(self.font())
        self.clear_button.setVisible(self.open)
        self._dress()
        self._place_button()

    def _dress(self) -> None:
        c = D.COLOURS[scheme_at()]
        words = c["text"] if self.open else c["text-dim"]
        self.setStyleSheet(
            f"#guide-notes {{ background: {c['surface-raised']}; color: {words}; "
            f"border: {D.BORDER['thin']}px solid {c['control-edge']}; "
            f"border-radius: {D.RADII['small']}px; }}"
            f"#guide-notes-clear {{ color: {c['text-dim']}; border: none; "
            f"padding: 0 {D.SPACE[1]}px; }}"
            f"#guide-notes-clear:hover {{ color: {c['title']}; }}"
        )

    def _place_button(self) -> None:
        b = self.clear_button
        b.setFixedHeight(self._line())
        b.adjustSize()
        edge = D.BORDER["thin"]  # in the spare line, clear of the lines that take text
        b.move(self.width() - b.width() - edge - D.SPACE[0], self.height() - b.height() - edge)

    def set_open(self, on: bool) -> None:
        if on != self.open:
            self.open = on
            self.setPlaceholderText(N.says(self.saved, on))
            self.fit()
            self.folded()

    def _follow(self) -> None:
        """The typed line stays above the spare one: the view never lets text into it. Typing
        has begun, or all of it was taken out again."""
        self.ensureCursorVisible()
        typing = self.open and self.hasFocus() and bool(self.toPlainText())
        if typing != self.typing:
            self.typing = typing
            self.folded()

    def _put(self, text: str) -> None:
        self.blockSignals(True)
        self.setPlainText(text)
        self.blockSignals(False)

    # ---- the person ----------------------------------------------------------------------------
    def show_text(self, text: str) -> None:
        """What is kept for the question that is asked now: the box is put away, and says so."""
        self.saved, self.typing = text.strip(), False
        self._put("")
        self.open = False
        self.setPlaceholderText(N.says(self.saved, self.open))
        self.fit()
        self.folded()

    def _take_up(self) -> None:
        """It is in use: three lines, empty, for a note; it no longer says that one is kept."""
        self.set_open(True)

    def take_up(self) -> None:
        """In use and empty, with the cursor in it: something is to be typed here now."""
        self._put("")
        self.setFocus()  # which takes it up
        self._take_up()  # also where the window is not the active one
        self._follow()

    def _clear(self) -> None:
        """What is typed goes; a note that was kept stays kept."""
        self.clear()
        self.cleared.emit()
        self.setFocus()

    def keep(self) -> bool:
        """Enter: the answer is kept, and the box is put away. False: nothing was typed."""
        text = self.toPlainText().strip()
        if not text:
            return False
        self.kept.emit(text)
        self.clearFocus()
        self.show_text(text)
        self.done.emit()  # last: who hears it may go on to the next question
        return True

    def mousePressEvent(self, event) -> None:  # noqa: N802 - Qt override
        self._take_up()
        super().mousePressEvent(event)

    def focusInEvent(self, event) -> None:  # noqa: N802 - Qt override
        self._take_up()
        super().focusInEvent(event)

    def focusOutEvent(self, event) -> None:  # noqa: N802 - Qt override
        super().focusOutEvent(event)
        if self.typing:
            self.typing = False
            self.folded()
        if N.folds(self.toPlainText(), False):
            self.set_open(False)

    def keyPressEvent(self, event) -> None:  # noqa: N802 - Qt override
        enter = event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter)
        if enter and not event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
            self.keep()
            return
        super().keyPressEvent(event)

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt override
        super().resizeEvent(event)
        self._place_button()


__all__ = ["ScriptNotes"]
