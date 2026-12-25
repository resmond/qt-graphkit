"""What asks the person something (D80): a question that waits in a card, its item in the bar, and
one helper for the dialogs that follow the person's own click.

``ApprovalCard`` shows the first of the questions waiting in ``graphkit_core.approvals``: who asks,
what, the details, and two buttons that say what they do. It stands above the bottom bar at the
right, over the graph, and blocks nothing.

- It never takes the keyboard: typing goes on where it was. Tab reaches its buttons, and Escape in
  it sets it aside (``rest``). Neither ever answers.
- For its first half second a click on it does nothing: it was meant for what stood there before.
- It stays until the question is answered or withdrawn. Set aside, it leaves ``WaitingItem`` in the
  bar ("1 question waiting"), whose click brings it back. A new question opens it again.
- All text in it is plain text: some of it is a model's.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from typing import TYPE_CHECKING

from graphkit_core.approvals import GUARD_SECONDS, WAITING, Approvals, Question, cut
from graphkit_core.mwidget import design as D
from graphkit_core.tools import counted

from qt_graphkit._qt import Qt, QtCore, QtGui, QtWidgets, Signal
from qt_graphkit.widgets.look import follow, text_k, wear_icon
from qt_graphkit.widgets.overlays import MARGIN, StatusBarWatch, window_room

if TYPE_CHECKING:
    from qt_graphkit.widgets.bottom import Bottom

NAME = "approval-card"
WIDTH = 480  # px, in a window that has them
CARD_PT = 15  # the text's size, as in the other cards at their usual zoom
NARROW = 1200  # px: a window this wide has room for "1 question waiting" in its bar
DETAIL_LINES = 12  # more scroll
CHECK_MS = 1000  # how often a limit is looked at


def _plain(text: str, name: str) -> QtWidgets.QLabel:
    lab = QtWidgets.QLabel()
    lab.setObjectName(name)
    lab.setTextFormat(Qt.TextFormat.PlainText)
    lab.setWordWrap(True)
    lab.setText(text)
    return lab


class ApprovalCard(QtWidgets.QFrame):
    turned = Signal()  # it opened, was set aside, or shows another question

    def __init__(
        self,
        window: QtWidgets.QWidget,
        approvals: Approvals,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        super().__init__(window)
        self.window_, self.approvals, self.clock = window, approvals, clock
        self.question: Question | None = None
        self.rested = False
        self._since = 0.0
        self._bottom: Bottom | None = None
        self.setObjectName(NAME)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setAccessibleName("A question from the assistant")

        self.who = _plain("", "approval-who")
        self.who.setWordWrap(False)
        self.count = _plain("", "approval-count")
        self.count.setWordWrap(False)
        self.rest_button = QtWidgets.QToolButton()
        self.rest_button.setObjectName("approval-rest")
        self.rest_button.setText("\u2212")
        wear_icon(self.rest_button)
        self.rest_button.setAccessibleName("Set it aside")
        self.rest_button.setToolTip("Set it aside: it waits in the bar (Esc)")
        self.rest_button.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.rest_button.clicked.connect(lambda _=False: self.rest())
        self.asks = _plain("", "approval-question")
        self.details = QtWidgets.QWidget()
        self.details.setObjectName("approval-details")
        self._lines = QtWidgets.QVBoxLayout(self.details)
        self._lines.setContentsMargins(0, 0, 0, 0)
        self.scroll = QtWidgets.QScrollArea()
        self.scroll.setObjectName("approval-scroll")
        self.scroll.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.scroll.setWidget(self.details)
        self.all_button = QtWidgets.QToolButton()
        self.all_button.setObjectName("approval-all")
        self.all_button.setText("Show all")
        self.all_button.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.all_button.clicked.connect(lambda _=False: self._details(whole=True))
        self.no, self.yes = QtWidgets.QPushButton(), QtWidgets.QPushButton()
        for b, answer in ((self.no, False), (self.yes, True)):
            b.setFocusPolicy(Qt.FocusPolicy.TabFocus)
            b.setAutoDefault(False)  # Enter elsewhere can never press it
            b.clicked.connect(lambda _=False, yes=answer: self._reply(yes))

        head = QtWidgets.QHBoxLayout()
        head.setSpacing(D.space(1))
        head.addWidget(self.who)
        head.addWidget(self.count, 1)
        head.addWidget(self.rest_button)
        buttons = QtWidgets.QHBoxLayout()
        buttons.setContentsMargins(D.STEP, D.space(1), D.STEP, 0)  # equally from both sides
        buttons.setSpacing(D.space(1))
        buttons.addWidget(self.no, 1)
        buttons.addWidget(self.yes, 1)
        box = QtWidgets.QVBoxLayout(self)
        box.setContentsMargins(D.space(3), D.space(2), D.space(3), D.space(3))
        box.setSpacing(D.space(1))
        box.addLayout(head)
        box.addWidget(self.asks)
        box.addWidget(self.scroll)
        box.addWidget(self.all_button, 0, Qt.AlignmentFlag.AlignLeft)
        box.addLayout(buttons)
        QtWidgets.QWidget.setTabOrder(self.no, self.yes)

        esc = QtGui.QShortcut(QtGui.QKeySequence(Qt.Key.Key_Escape), self)
        esc.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        esc.activated.connect(self.rest)
        self._look = follow(self, self._dress)
        self._watch = StatusBarWatch(window, self)
        self._watch.changed.connect(self.place)
        window.installEventFilter(self)
        self._timer = QtCore.QTimer(self)  # a client may give up without a word
        self._timer.setInterval(CHECK_MS)
        self._timer.timeout.connect(approvals.expire)
        approvals.subscribe(self._changed)
        self.hide()

    # ---- the host ------------------------------------------------------------------------------
    def stand_along(self, bottom: Bottom, name: str = "question") -> None:
        """Stand above the bottom bar in the host's order, beside what is open there."""
        if bottom.lists(name):
            self._bottom, self._name = bottom, name
            bottom.add(name, self, True)

    def open(self) -> None:
        """Back from the bar."""
        self.rested = False
        self._show()

    def rest(self) -> None:
        """Set aside, unanswered: it waits in the bar."""
        if self.question is None:
            return
        self.rested = True
        inside = QtWidgets.QApplication.focusWidget()
        self.hide()
        if inside is not None and self.isAncestorOf(inside):
            self.window_.setFocus()
        self.turned.emit()

    def where(self) -> QtCore.QRect | None:
        """While it is open, in the window's coordinates."""
        return self.geometry() if self.isVisible() else None

    # ---- what waits ----------------------------------------------------------------------------
    def _changed(self, q: Question) -> None:
        if q.state == WAITING:
            self.rested = False  # a new question comes into sight by itself
        waiting = bool(self.approvals.waiting)
        self._timer.start() if waiting else self._timer.stop()
        self._show()

    def _show(self) -> None:
        q, n = self.approvals.first, len(self.approvals.waiting)
        if q is None:
            self.question = None
            self.hide()
            self.turned.emit()
            return
        if q is not self.question:
            self.question, self._since = q, self.clock()
            self.who.setText(q.who)
            self.asks.setText(q.words.question)
            self.no.setText(q.words.no.replace("&", "&&"))
            self.yes.setText(q.words.yes.replace("&", "&&"))
            self._details()
        self.count.setText(f"1 of {n}" if n > 1 else "asks")
        if not self.rested:
            if self.isHidden():
                self._since = self.clock()
            self.show()
            self.place()
        self.turned.emit()

    def _details(self, whole: bool = False) -> None:
        while (it := self._lines.takeAt(0)) is not None:
            it.widget().setParent(None)
        lines = [cut(x) for x in self.question.words.details] if self.question else []
        for i, (text, _more) in enumerate(lines):
            shown = self.question.words.details[i] if whole else text
            self._lines.addWidget(_plain(shown, "approval-detail"))
        self.all_button.setVisible(not whole and any(more for _, more in lines))
        self.scroll.setVisible(bool(lines))
        self.place()

    def _reply(self, yes: bool) -> None:
        if self.question is None or self.clock() - self._since < GUARD_SECONDS:
            return
        self.approvals.reply(self.question, yes)

    # ---- how it looks, and where ---------------------------------------------------------------
    def _dress(self, scheme: str) -> None:
        c = D.COLOURS[scheme]
        own = f"QFrame#{NAME}"
        self.setStyleSheet(
            f"{own} QWidget {{ font-size: {CARD_PT * text_k():.1f}pt; }}"
            f" {own} {{ background: {c['surface']}; border: {D.BORDER['thin']}px solid {c['mark']};"
            f" border-radius: {D.radius('large')}px; }}"
            f" {own} QLabel, {own} QScrollArea, {own} QWidget#approval-details"
            f" {{ background: transparent; color: {c['text']}; }}"
            f" {own} QLabel#approval-who, {own} QLabel#approval-question"
            f" {{ color: {c['title']}; font-weight: 700; }}"
            f" {own} QLabel#approval-count, {own} QLabel#approval-detail"
            f" {{ color: {c['text-dim']}; }}"
            f" {own} QToolButton {{ background: transparent; border: none;"
            f" color: {c['accent-text']}; padding: {D.space(0)}px; }}"
            f" {own} QToolButton:hover, {own} QToolButton:focus {{ background: {c['hover']}; }}"
            + D.controls_qss(scheme, own)
        )
        if self.isVisible():
            self.place()

    def sizeHint(self) -> QtCore.QSize:  # noqa: N802 - Qt override
        return QtCore.QSize(self._width(), super().sizeHint().height())

    def _width(self) -> int:
        room = window_room(self.window_).width() - 2 * MARGIN
        return min(WIDTH, room)

    def place(self) -> None:
        if self.question is None:
            return
        inner = self._width() - 2 * D.space(3) - D.space(1)
        least = self._lines.heightForWidth(inner) if self._lines.count() else 0
        most = DETAIL_LINES * self.asks.fontMetrics().lineSpacing()
        self.scroll.setFixedHeight(max(0, min(least, most)))
        room = window_room(self.window_).adjusted(MARGIN, MARGIN, -MARGIN, -MARGIN)
        self.layout().activate()
        height = self.layout().totalHeightForWidth(self._width())
        self.resize(self._width(), min(height, room.height()))
        if self._bottom is not None:
            self.move(self._bottom.where(self._name, self.size(), True))
        else:
            self.move(room.right() + 1 - self.width(), room.bottom() + 1 - self.height())
        self.raise_()

    def eventFilter(self, obj, event) -> bool:  # noqa: N802 - Qt override
        if obj is self.window_ and event.type() == QtCore.QEvent.Type.Resize:
            QtCore.QTimer.singleShot(0, self, self.place)
        return False


class WaitingItem(QtWidgets.QToolButton):
    """The card's item in a bar: "1 question waiting", there while a question waits."""

    def __init__(self, card: ApprovalCard) -> None:
        super().__init__()
        self.card = card
        self.setObjectName("question-item")
        self.setProperty("bar-font", True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.clicked.connect(lambda _=False: card.open() if card.isHidden() else card.rest())
        self._look = follow(self, self._dress)
        card.turned.connect(self._say)
        card.window_.installEventFilter(self)
        self._say()

    def eventFilter(self, obj, event) -> bool:  # noqa: N802 - Qt override
        if event.type() == QtCore.QEvent.Type.Resize:
            self._name()
        return False

    def _name(self) -> None:
        n = len(self.card.approvals.waiting)
        wide = self.card.window_.width() >= NARROW
        self.setText(f"{counted(n, 'question')} waiting" if wide else f"? {n}")
        self.setAccessibleName(f"{counted(n, 'question')} waiting")

    def _say(self) -> None:
        self._name()
        aside = self.card.isHidden()
        self.setToolTip("Click to see the question" if aside else "Click to set it aside")
        self.setVisible(True)

    def setVisible(self, on: bool) -> None:  # noqa: N802 - Qt's name
        """Whoever shows it (its bar does, when it is drawn again): only while a question waits."""
        held = self.parentWidget() is not None  # in no bar: it would be a window of its own
        super().setVisible(on and held and bool(self.card.approvals.waiting))

    def _dress(self, scheme: str) -> None:
        c = D.COLOURS[scheme]
        me = "QToolButton#question-item"
        self.setStyleSheet(
            f"{me} {{ background: {c['mark']}; color: {c['on-mark']};"
            f" border: {D.BORDER['thin']}px solid {c['mark']}; border-radius:"
            f" {D.radius('small')}px; padding: {D.space(0)}px {D.space(1)}px; }}"
            f" {me}:focus, {me}:hover {{ border-color: {c['title']}; }}"
        )


def ask(
    parent: QtWidgets.QWidget | None,
    title: str,
    question: str,
    yes: str,
    no: str,
    details: str = "",
    keep: bool = False,
) -> bool:
    """A question after the person's own click, in a dialog: True for the ``yes`` button. Both say
    what they do. Escape and closing it always mean ``no``; ``keep``: Enter too."""
    box = QtWidgets.QMessageBox(parent)
    box.setIcon(QtWidgets.QMessageBox.Icon.NoIcon)
    box.setWindowTitle(title)
    box.setTextFormat(Qt.TextFormat.PlainText)
    box.setText(question)
    box.setInformativeText(details)
    role = QtWidgets.QMessageBox.ButtonRole
    first, second = box.addButton(yes, role.AcceptRole), box.addButton(no, role.RejectRole)
    box.setEscapeButton(second)
    box.setDefaultButton(second if keep else first)
    box.exec()
    return box.clickedButton() is first


def dialog_buttons(
    dialog: QtWidgets.QDialog,
    yes: str,
    no: str = "Cancel",
    accept: Callable[[], object] | None = None,
) -> QtWidgets.QDialogButtonBox:
    """The two buttons of a dialog, wired to it; the first says what it does (never "OK")."""
    buttons = QtWidgets.QDialogButtonBox()
    role = QtWidgets.QDialogButtonBox.ButtonRole
    buttons.addButton(yes, role.AcceptRole).setDefault(True)
    buttons.addButton(no, role.RejectRole)
    buttons.accepted.connect(accept or dialog.accept)
    buttons.rejected.connect(dialog.reject)
    return buttons


__all__ = ["dialog_buttons", "ApprovalCard", "WaitingItem", "ask"]
