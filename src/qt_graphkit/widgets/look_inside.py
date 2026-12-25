"""The start of a file in a small card beside its row.

It takes no focus and moves nothing. Esc, a click elsewhere and the host (``hide``) close it.
"""

from __future__ import annotations

import html

from graphkit_core.exhibit.change_page import look as page_look
from graphkit_core.explorer.look import Look as Inside
from graphkit_core.mwidget import design as D

from qt_graphkit._qt import Qt, QtCore, QtGui, QtWidgets
from qt_graphkit.widgets.explorer_row import Look

SHARE = 0.5  # of the window's width and height, at most


class LookInside(QtWidgets.QFrame):
    def __init__(self, window: QtWidgets.QWidget) -> None:
        super().__init__(window)
        self.setObjectName("look-inside")
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.inside: Inside | None = None
        column = QtWidgets.QVBoxLayout(self)
        side = D.space(1)
        column.setContentsMargins(side, side, side, side)
        column.setSpacing(D.space(0))
        self.title = QtWidgets.QLabel()
        self.title.setTextFormat(Qt.TextFormat.RichText)
        self.page = QtWidgets.QTextBrowser()
        self.page.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.page.setOpenLinks(False)
        self.page.setLineWrapMode(QtWidgets.QTextEdit.LineWrapMode.NoWrap)
        self.page.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
        self.note = QtWidgets.QLabel()
        self.note.setTextFormat(Qt.TextFormat.PlainText)
        for w in (self.title, self.page, self.note):
            column.addWidget(w)
        self._shadow = QtWidgets.QGraphicsDropShadowEffect(self)
        self.setGraphicsEffect(self._shadow)
        self._filtering = False
        self.hide()

    def show_inside(
        self, inside: Inside, name: str, colour: str, look: Look, row: QtCore.QRect
    ) -> None:
        """``row``: the row's place on the screen."""
        self.inside = inside
        dim, text = look.colour("text-dim").name(), look.colour("text").name()
        dark = look.scheme != "light"
        page = page_look(dark).page
        self.setStyleSheet(
            f"QFrame#look-inside {{ background: {look.colour('surface').name()};"
            f" border: {D.BORDER['thin']}px solid {look.colour('border-strong').name()};"
            f" border-radius: {D.radius('large')}px; }}"
            f"QLabel {{ color: {text}; font-size: {look.px()}px; background: transparent; }}"
            f"QTextBrowser {{ background: {page.back}; color: {page.text}; }}"
        )
        blur, dy, alpha = D.shadow(2, look.scheme)
        self._shadow.setBlurRadius(blur)
        self._shadow.setOffset(0, dy)
        self._shadow.setColor(QtGui.QColor.fromRgbF(0.0, 0.0, 0.0, alpha / 255))
        self.title.setText(
            f"<span style='color:{colour}'>▌</span><b>{_text(name)}</b> &nbsp; "
            f"<b>{_text(inside.title)}</b> <span style='color:{dim}'>"
            f"{_text(' · '.join(x for x in (inside.detail, 'Esc closes') if x))}</span>"
        )
        self.page.setVisible(bool(inside.html))
        f = QtGui.QFont("monospace")
        f.setPixelSize(D.px(look.base_px, "mono"))
        self.page.document().setDefaultFont(f)
        self.page.setHtml(f"<div style='white-space:pre'>{inside.html}</div>")
        self.note.setText(inside.note)
        self.note.setVisible(bool(inside.note))
        self._place(row)
        self.show()
        self.raise_()
        self._filter(True)

    def _place(self, row: QtCore.QRect) -> None:
        """Below the row's right end, inside the window; above it when there is no room."""
        window, gap = self.parentWidget(), D.space(1)
        size = self.page.document().size().toSize()
        most = window.size() * SHARE
        bar = self.page.verticalScrollBar().sizeHint().width()
        self.page.setFixedSize(
            max(min(size.width() + bar, most.width()), self.title.sizeHint().width()),
            max(min(size.height() + bar, most.height()), D.space(3)),
        )
        self.layout().activate()
        self.adjustSize()
        at = window.mapFromGlobal(row.bottomRight()) + QtCore.QPoint(-2 * D.space(3), gap)
        if at.y() + self.height() > window.height() - gap:
            above = window.mapFromGlobal(row.topRight()).y() - gap - self.height()
            at.setY(above if above >= gap else max(window.height() - gap - self.height(), gap))
        at.setX(max(min(at.x(), window.width() - gap - self.width()), gap))
        self.move(at)

    def hideEvent(self, event) -> None:  # noqa: N802 - Qt override
        self._filter(False)
        super().hideEvent(event)

    def _filter(self, on: bool) -> None:
        app = QtWidgets.QApplication.instance()
        if on and not self._filtering:
            app.installEventFilter(self)
        elif not on and self._filtering:
            app.removeEventFilter(self)
        self._filtering = on

    def eventFilter(self, obj, event) -> bool:  # noqa: N802 - Qt override
        kind = event.type()
        if kind == QtCore.QEvent.Type.KeyPress and event.key() == Qt.Key.Key_Escape:
            self.hide()
            return True
        if kind == QtCore.QEvent.Type.MouseButtonPress and isinstance(obj, QtWidgets.QWidget):
            if obj is not self and not self.isAncestorOf(obj):
                self.hide()
        return super().eventFilter(obj, event)


def _text(text: str) -> str:
    return html.escape(text)
