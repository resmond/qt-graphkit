"""What the person reads when a script or an agent asked for something they had set themselves
(D89): nothing moved; one quiet line says so, with a button that allows it. Pressing it is the
person's own act, so the change is then made.

There is one line in a window: a newer one takes its place. It blocks nothing and takes no keyboard,
and goes after a while (``STAYS_MS``), but not from under the pointer. The words are
``graphkit_core.components.door.line``.
"""

from __future__ import annotations

from collections.abc import Callable

from graphkit_core.components import words as W
from graphkit_core.components.door import line
from graphkit_core.mwidget import Refused
from graphkit_core.mwidget import design as D

from qt_graphkit._qt import Qt, QtCore, QtGui, QtWidgets
from qt_graphkit.widgets.look import follow, wear_icon
from qt_graphkit.widgets.overlays import MARGIN, room_above

NAME = "refused-line"
STAYS_MS = 12_000


class RefusedLine(QtWidgets.QFrame):
    def __init__(self, window: QtWidgets.QWidget) -> None:
        super().__init__(window)
        self.setObjectName(NAME)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self._allow: Callable[[], object] = lambda: None
        row = QtWidgets.QHBoxLayout(self)
        row.setContentsMargins(D.space(2), D.space(1), D.space(1), D.space(1))
        row.setSpacing(D.space(2))
        self.words = QtWidgets.QLabel()
        self.words.setTextFormat(Qt.TextFormat.PlainText)
        row.addWidget(self.words)
        self.allow = QtWidgets.QPushButton("Allow")
        self.allow.setAutoDefault(False)
        self.allow.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.allow.setToolTip("Make this one change after all")
        self.allow.clicked.connect(lambda _=False: self._allowed())
        row.addWidget(self.allow)
        self.close_button = QtWidgets.QToolButton()
        self.close_button.setText("×")
        wear_icon(self.close_button)
        self.close_button.setAutoRaise(True)
        self.close_button.setAccessibleName("Leave it as it is")
        self.close_button.setToolTip("Leave it as it is")
        self.close_button.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.close_button.clicked.connect(lambda _=False: self.hide())
        row.addWidget(self.close_button)
        self._gone = QtCore.QTimer(self)
        self._gone.setSingleShot(True)
        self._gone.setInterval(STAYS_MS)
        self._gone.timeout.connect(self._late)
        self._scheme = follow(self, self._dress)
        window.installEventFilter(self)
        self.hide()

    def _dress(self, scheme: str) -> None:
        c = D.COLOURS[scheme]
        self.setStyleSheet(
            f"QFrame#{NAME} {{ background: {c['surface']};"
            f" border: {D.BORDER['thin']}px solid {c['border-strong']};"
            f" border-radius: {D.radius('large')}px; }}"
            f" QFrame#{NAME} QLabel {{ color: {c['text']}; }}"
        )

    def say(self, words: str, allow: Callable[[], object]) -> None:
        self.words.setText(words)
        self._allow = allow
        self.show()
        self.place()
        self._gone.start()

    def place(self) -> None:
        self.adjustSize()
        room = room_above(self.parentWidget())
        x = room.center().x() - self.width() // 2
        self.move(max(room.left(), x), room.bottom() + 1 - MARGIN - self.height())
        self.raise_()

    def _allowed(self) -> None:
        allow = self._allow
        self.hide()
        allow()

    def _late(self) -> None:
        at = self.mapFromGlobal(QtGui.QCursor.pos())
        if self.underMouse() and self.rect().contains(at):  # being read, or about to be pressed
            self._gone.start()
        else:
            self.hide()

    def eventFilter(self, obj, event) -> bool:  # noqa: N802 - Qt override
        if event.type() == QtCore.QEvent.Type.Resize and not self.isHidden():
            self.place()
        return False


def say_refused(
    beside: QtWidgets.QWidget, no: Refused, allow: Callable[[], object]
) -> RefusedLine | None:
    """Say in ``beside``'s window that a change was refused; ``allow()`` makes it after all. What
    was refused for another reason than the person's hand is theirs neither to know nor allow."""
    if no.said.why != W.HAND:
        return None
    window = beside.window()
    here = window.findChild(RefusedLine, NAME, Qt.FindChildOption.FindDirectChildrenOnly)
    here = here or RefusedLine(window)
    here.say(line(no.said, no.by, no.title), allow)
    return here


__all__ = ["RefusedLine", "say_refused"]
