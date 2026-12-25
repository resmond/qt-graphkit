"""The Diff panel: one file's difference, read only.

The page is the review's (``change.ChangePage`` with ``change_page``'s HTML), so a difference looks
the same in both; here it has one line over it that says which file and which difference it is.
"""

from __future__ import annotations

from graphkit_core.exhibit.change import ChangeExhibit
from graphkit_core.exhibit.change_page import STANDARD, look
from graphkit_core.explorer import diff as core
from graphkit_core.explorer.view import NO_EDITOR
from graphkit_core.mwidget import design as D

from qt_graphkit._qt import Qt, QtGui, QtWidgets, Signal
from qt_graphkit.widgets.change import ChangePage
from qt_graphkit.widgets.explorer_row import Look
from qt_graphkit.widgets.look_inside import _text


class DiffPanel(QtWidgets.QWidget):
    open_wanted = Signal(object)  # the DiffRef whose file is to be opened in the editor

    def __init__(self, parent: QtWidgets.QWidget | None = None) -> None:
        super().__init__(parent)
        self.look, self.colours, self.editor = Look(), STANDARD, True
        self.shown: core.Shown | None = None
        self.name, self.stripe = "", ""
        column = QtWidgets.QVBoxLayout(self)
        gap = D.space(0)
        column.setContentsMargins(gap, gap, gap, gap)
        column.setSpacing(gap)
        self.head = QtWidgets.QLabel()
        self.head.setTextFormat(Qt.TextFormat.RichText)
        self.head.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        column.addWidget(self.head)
        self.page = ChangePage()
        self.page.setReadOnly(True)
        self.page.setPlaceholderText("Click a changed file in the Explorer to see what changed")
        self.page.event_clicked.connect(self._event)
        column.addWidget(self.page, 1)
        self.instead = QtWidgets.QWidget()
        inner = QtWidgets.QVBoxLayout(self.instead)
        self.note = QtWidgets.QLabel()
        self.note.setTextFormat(Qt.TextFormat.PlainText)
        self.note.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.note.setWordWrap(True)
        self.open = QtWidgets.QPushButton("Open in VS Code")
        self.open.clicked.connect(lambda _=False: self.open_wanted.emit(self.ref))
        inner.addStretch(1)
        inner.addWidget(self.note)
        inner.addWidget(self.open, 0, Qt.AlignmentFlag.AlignHCenter)
        inner.addStretch(1)
        column.addWidget(self.instead, 1)
        self.instead.hide()

    @property
    def ref(self) -> core.DiffRef | None:
        return self.shown.ref if self.shown is not None else None

    @property
    def dark(self) -> bool:
        return self.look.scheme != "light"

    def set_look(self, scheme: str, base_px: int, colours: str = STANDARD) -> None:
        made = Look(D.scheme_of(scheme), base_px)
        if (made, colours) != (self.look, self.colours):
            self.look, self.colours = made, colours
            if self.shown is not None:
                self.show_diff(self.shown, self.name, self.stripe)

    def set_root(self, name: str, stripe: str) -> None:
        """The repository's name or colour is another now."""
        self.name, self.stripe = name, stripe
        if self.ref is None:
            return
        file, folder, what = core.head_words(self.ref)
        dim = self.look.colour("text-dim").name()
        rest = " · ".join(_text(x) for x in (folder, what) if x)
        self.head.setText(
            f"<span style='color:{stripe}'>▌</span><b>{_text(name)}</b> &nbsp; "
            f"<b>{_text(file)}</b> <span style='color:{dim}'>{rest}</span>"
        )

    def show_diff(self, shown: core.Shown, name: str, stripe: str, page: str = "") -> None:
        """``page``: its HTML, where the host has made it on another thread already."""
        same = self.shown is not None and self.shown.ref == shown.ref
        kept = [b.value() for b in self._bars()] if same and self.page.exhibit is not None else []
        self.shown = shown
        self.set_root(name, stripe)
        self.head.setStyleSheet(f"font-size: {self.look.px()}px;")
        exhibit = core.exhibit_of(shown)
        self.page.setVisible(exhibit is not None)
        self.instead.setVisible(exhibit is None)
        if exhibit is None:
            self.page.exhibit = None
            self.note.setText(shown.note)
            self.note.setToolTip(_text(shown.details))
            self.open.setVisible(shown.note == core.TOO_LARGE)
            self.open.setEnabled(self.editor)
            self.open.setToolTip("" if self.editor else NO_EDITOR)
            return
        self._draw(exhibit, page)
        for bar, value in zip(self._bars(), kept or (0, 0), strict=True):
            bar.setValue(value)

    def _bars(self) -> tuple[QtWidgets.QScrollBar, QtWidgets.QScrollBar]:
        return self.page.verticalScrollBar(), self.page.horizontalScrollBar()

    def _draw(self, exhibit: ChangeExhibit, page: str = "") -> None:
        f = QtGui.QFont("monospace")
        f.setPixelSize(D.px(self.look.base_px, "mono"))
        c = look(self.dark, self.colours).page
        self.page.colour_set = self.colours
        self.page.setStyleSheet(
            f"QTextBrowser {{ background: {c.back}; color: {c.text};"
            f" font-family: monospace; font-size: {D.px(self.look.base_px, 'mono')}px; }}"
        )
        self.page.document().setDefaultFont(f)
        html = page or core.page_of(exhibit, self.dark, self.colours)
        self.page.set_page(exhibit, html, self.dark)

    def _event(self, event) -> None:
        """More lines, or the file folded; a line's number has nothing to do here."""
        exhibit = self.page.exhibit
        if exhibit is None:
            return
        value = self._bars()[0].value()
        first, _, last = event.id.partition("-")
        if event.kind == "rows" and first.isdigit() and last.isdigit():
            self._draw(exhibit.with_rows(int(first), int(last)))
        elif event.kind == "fold" and first.isdigit():
            i = int(first)
            self._draw(exhibit.fold(i, i not in exhibit.folded))
        else:
            return
        self._bars()[0].setValue(value)
