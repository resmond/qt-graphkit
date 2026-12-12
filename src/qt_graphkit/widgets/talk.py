"""The talk panel: Speaking, Listening and Selecting, each off, on or once (D40). The rules are
``graphkit_core.talk``.

A small panel over the whole window. Each row shows three things apart: the person's choice (the
pressed button), what it is doing now, and whether it is ready. On a row that is not ready a
pressed button is only outlined, so Listening never looks as if it hears when it cannot.

It is dragged by anything that is not a button, and keeps its place as a share of the room it has
(``share``), so it stays inside the window, and in its corner, when the window is resized. Its own
clicks never mark anything, and they do not pause a guide. Each button is a target
(``talk.<row>.<choice>``) that is the person's alone to press.
"""

from __future__ import annotations

from collections.abc import Callable

from graphkit_core.talk import (
    CHOICES,
    HEARING,
    IDLE,
    LISTENING,
    ONCE,
    ROWS,
    SELECTING,
    SPEAKING,
    TALKING,
    WORKING,
    Talk,
)

from qt_graphkit._qt import Qt, QtCore, QtGui, QtWidgets, Signal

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
COLOURS = {IDLE: "", TALKING: "#ff9f1c", HEARING: "#e5484d", WORKING: "#4c9be8"}


def _style(palette: QtGui.QPalette) -> str:
    """The panel's looks in these colours. The pressed Off is a step from the panel's own colour
    toward its text's (a dark palette's ``mid`` may be light)."""
    back, text = palette.window().color(), palette.windowText().color()
    off = QtGui.QColor(
        *(round(b + (t - b) * 0.25) for b, t in zip(back.getRgb(), text.getRgb(), strict=True))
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
    )


class TalkPanel(QtWidgets.QFrame):
    placed = Signal(float, float)  # the person moved it: its ``share``

    def __init__(self, window: QtWidgets.QWidget, talk: Talk) -> None:
        super().__init__(window)
        self.talk = talk
        self.share = PLACE
        self._grab: QtCore.QPoint | None = None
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
        for y, name in enumerate(ROWS):
            title = self.names[name] = self._label(TITLES[name])
            grid.addWidget(title, y, 0)
            for x, choice in enumerate(CHOICES):
                b = QtWidgets.QPushButton(choice.capitalize())
                b.setObjectName("talk-choice")
                b.setCheckable(True)
                b.setAutoDefault(False)
                b.setFocusPolicy(Qt.FocusPolicy.TabFocus)  # a click leaves the focus alone
                b.setCursor(Qt.CursorShape.PointingHandCursor)
                b.setToolTip(TIPS[name][x])
                b.setAccessibleName(f"{TITLES[name]} {choice}")
                b.clicked.connect(lambda _=False, n=name, c=choice: self._pressed(n, c))
                grid.addWidget(b, y, x + 1)
                self.buttons[name, choice] = b
            doing = self.activities[name] = self._label()
            doing.setTextFormat(Qt.TextFormat.RichText)  # only the words below
            doing.setIndent(8)
            self.statuses[name] = self._label()
            self.statuses[name].setWordWrap(True)
            grid.addWidget(self.activities[name], y, 4)
            grid.addWidget(self.statuses[name], y, 5)
        window.installEventFilter(self)
        talk.watch(self.refresh)
        self.refresh()
        self.hide()

    @staticmethod
    def _label(text: str = "") -> QtWidgets.QLabel:
        label = QtWidgets.QLabel(text)
        label.setTextFormat(Qt.TextFormat.PlainText)
        label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)  # it drags the panel
        return label

    def _pressed(self, name: str, choice: str) -> None:
        self.talk.choose(name, choice)
        self.refresh()  # a second press on the same button unchecks it otherwise

    # ---- what it shows -----------------------------------------------------------------------
    def refresh(self) -> None:
        for row in self.talk.rows():
            for choice in CHOICES:
                b, chosen = self.buttons[row.name, choice], row.choice == choice
                b.setChecked(chosen)
                look = ""
                if chosen:
                    look = "off" if choice == "off" else "on" if row.ready else "waiting"
                if b.property("look") != look:
                    b.setProperty("look", look)
                    b.style().unpolish(b)
                    b.style().polish(b)
            doing = self.activities[row.name]
            colour = COLOURS[row.activity]
            dot = f'<span style="color: {colour}">●</span> <b>{row.activity}</b>'
            doing.setText(dot if colour else row.activity)
            self.statuses[row.name].setText(row.status)
            self.statuses[row.name].setToolTip(row.why)
        self._fit()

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
        for part in (*self.buttons.values(), *self.activities.values(), *self.statuses.values()):
            part.setFont(self.font())  # a button else keeps the desktop's size for buttons
        for label in self.activities.values():  # as wide as its longest word: nothing jumps
            label.setMinimumWidth(round(6.5 * em))
        texts = [label.text() for label in self.statuses.values()]
        longest = max(self.fontMetrics().horizontalAdvance(t) for t in texts) + 4
        width = min(longest, STATUS_WIDTH * em)
        for label in self.statuses.values():  # a wrapped label needs its width to know its height
            label.setMinimumSize(0, 0)
            label.setFixedWidth(width)
            label.setFixedHeight(label.heightForWidth(width))
        self.layout().invalidate()
        self.layout().activate()
        self.resize(self.sizeHint())
        self.place()

    # ---- where it is ---------------------------------------------------------------------------
    def _room(self) -> QtCore.QRect:
        """Where its top left corner may be."""
        room = self.parentWidget().rect().adjusted(MARGIN, MARGIN, -MARGIN, -MARGIN)
        width, height = room.width() - self.width(), room.height() - self.height()
        return QtCore.QRect(room.left(), room.top(), max(width, 0), max(height, 0))

    def place(self) -> None:
        room = self._room()
        x, y = self.share
        self.move(room.left() + round(x * room.width()), room.top() + round(y * room.height()))

    def set_share(self, x: float, y: float) -> None:
        """Its place: 0, 0 is the window's top left corner, 1, 1 its bottom right."""
        self.share = (min(max(x, 0.0), 1.0), min(max(y, 0.0), 1.0))
        self.place()

    def move_to(self, pos: QtCore.QPoint) -> None:
        room = self._room()
        self.set_share(
            (pos.x() - room.left()) / max(room.width(), 1),
            (pos.y() - room.top()) / max(room.height(), 1),
        )

    def mousePressEvent(self, event) -> None:  # noqa: N802 - Qt override
        if event.button() == Qt.MouseButton.LeftButton:
            self._grab = event.globalPosition().toPoint() - self.pos()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802 - Qt override
        if self._grab is not None:
            self.move_to(event.globalPosition().toPoint() - self._grab)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802 - Qt override
        if self._grab is not None and event.button() == Qt.MouseButton.LeftButton:
            self._grab = None
            self.setCursor(Qt.CursorShape.OpenHandCursor)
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
