"""Marks, drawn: the person numbers things on the screen to talk about them (the rules are
``graphkit_core.marks``).

**Ctrl+Alt+click** marks what is under the mouse: a button, a list's row, a node, a text box, a
menu. A bubble names it for a few seconds; then a number and a thin outline stay. The same click
again takes the mark away. With **Shift** too, it marks the whole part around it (the list, the
panel). **Esc** clears every mark. The click never reaches what is marked.

With **Selecting** on (``graphkit_core.talk``, D40) a plain left click marks too, and Shift+click
marks the part around it; the cursor is a cross and the window has a coloured edge. The guide's own
parts (a callout's buttons, Stop, the talk panel) work as ever. Esc then only turns Selecting off;
Esc again clears the marks. The talk panel is never marked, by either gesture.

The gesture is caught at the window's native window, before any widget: Ctrl+Alt+click means
nothing to Qt's own widgets, and Alt+Shift+click, which it might have been, is NodeGraphQt's
connection cutter.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from graphkit_core.mwidget import design as D
from graphkit_core.talk import OFF, SELECTING

from qt_graphkit._qt import Qt, QtCore, QtGui, QtWidgets
from qt_graphkit.widgets.mpanels import Panel
from qt_graphkit.widgets.overlays import FloatingCard

COLOUR = "#1fb6a6"  # the person's marks; the agent's pointer is orange, a selection blue
AGENT_COLOUR = D.colour("dark", "agent")  # design's agent role (D69)
NAMED_MS = 3500  # how long the bubble names a new mark
FADE_MS = 500
FOLLOW_MS = 150
EDGE = 5  # px: the window's edge while Selecting is on
SPOT = 46  # px: the square marked where there is nothing but background
MAX_TITLE, MAX_TEXT = 60, 600
_MOD = Qt.KeyboardModifier
_HELD = _MOD.ControlModifier | _MOD.AltModifier


def _short(text: str, longest: int = MAX_TITLE) -> str:
    text = " ".join(str(text).split())
    return text if len(text) <= longest else text[: longest - 3] + "..."


@dataclass
class _Spot:
    """Something marked that the host gave no name: a widget, or a row or a place in it."""

    widget: QtWidgets.QWidget
    title: str
    kind: str
    index: QtCore.QPersistentModelIndex | None = None
    text: str = ""
    rect: QtCore.QRect | None = None  # a fixed part of the widget

    def same(self, other: _Spot) -> bool:
        near = self.rect is other.rect or (
            self.rect is not None and other.rect is not None and self.rect.intersects(other.rect)
        )
        return (
            self.widget is other.widget
            and self.kind == other.kind
            and self.index == other.index
            and near
        )


class _Outline(QtWidgets.QWidget):
    """The thin frame and the number of one mark, with its name at first."""

    def __init__(
        self, window: QtWidgets.QWidget, number: int, title: str, colour: str, font: QtGui.QFont
    ) -> None:
        super().__init__(window)
        self.label_font = font
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setObjectName("mark-outline")
        self.colour = colour
        self.badge = self._label(str(number))
        self.bubble = self._label(f"{number}  {title}")
        self.effect = QtWidgets.QGraphicsOpacityEffect(self.bubble)
        self.bubble.setGraphicsEffect(self.effect)
        self.fade = QtCore.QPropertyAnimation(self.effect, b"opacity", self)
        self.fade.setDuration(FADE_MS)
        self.fade.setStartValue(1.0)
        self.fade.setEndValue(0.0)
        self.fade.finished.connect(self._named)
        self.named = False  # the bubble has had its time
        QtCore.QTimer.singleShot(NAMED_MS, self, self.fade.start)

    def _label(self, text: str) -> QtWidgets.QLabel:
        label = QtWidgets.QLabel(self.parentWidget())
        label.setTextFormat(Qt.TextFormat.PlainText)
        label.setText(text)
        label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        label.setObjectName("mark-label")
        label.setFont(self.label_font)
        label.setStyleSheet(
            f"QLabel#mark-label {{ background: {self.colour}; color: #101010; border: 1px solid"
            " white; border-radius: 7px; padding: 1px 6px; font-weight: bold; }"
        )
        label.hide()
        return label

    def _named(self) -> None:
        self.named = True
        self.bubble.hide()
        self.badge.setVisible(self.isVisible())

    def place(self, rect: QtCore.QRect | None, room: QtCore.QRect) -> None:
        for part in (self, self.badge, self.bubble):
            part.setVisible(rect is not None)
        if rect is None:
            return
        self.badge.setVisible(self.named)
        self.bubble.setVisible(not self.named)
        ring = rect.adjusted(-2, -2, 2, 2).intersected(room)
        if ring != self.geometry():
            self.setGeometry(ring)
        self.raise_()
        for label in (self.badge, self.bubble):
            label.adjustSize()
            # on the outline's top left corner, where it hides little
            x = min(max(ring.left() - 6, room.left()), room.right() - label.width())
            y = min(max(ring.top() - label.height() * 2 // 3, room.top()), room.bottom())
            label.move(x, y)
            label.raise_()

    def drop(self) -> None:
        self.fade.stop()
        for part in (self.badge, self.bubble, self):
            part.hide()
            part.deleteLater()

    def paintEvent(self, _event) -> None:  # noqa: N802 - Qt override
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        p.setPen(QtGui.QPen(QtGui.QColor(self.colour), 1.5))
        p.drawRoundedRect(QtCore.QRectF(self.rect()).adjusted(1, 1, -1, -1), 4, 4)
        p.end()


class _Edge(QtWidgets.QWidget):
    """The coloured edge around the window while Selecting is on."""

    def __init__(self, window: QtWidgets.QWidget) -> None:
        super().__init__(window)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setObjectName("selecting-edge")
        self.hide()

    def place(self) -> None:
        rect = self.parentWidget().rect()
        self.setGeometry(rect)
        inner = rect.adjusted(EDGE, EDGE, -EDGE, -EDGE)
        self.setMask(QtGui.QRegion(rect) - QtGui.QRegion(inner))  # nothing else is drawn again

    def paintEvent(self, _event) -> None:  # noqa: N802 - Qt override
        p = QtGui.QPainter(self)
        p.fillRect(self.rect(), QtGui.QColor(COLOUR))
        p.end()


class MarkLayer(QtCore.QObject):
    """The marks over one window, for its ``GuideDisplay``."""

    def __init__(self, display) -> None:
        super().__init__(display)
        self.display = display
        self.window = display.window
        self.marks = display.guide.marks
        self.marks.on_change = self._changed
        self.spots: dict[str, _Spot] = {}
        self._drawn: dict[int, _Outline] = {}
        self.font = QtGui.QFont(QtWidgets.QApplication.font())  # of the next marks
        self._native: QtGui.QWindow | None = None
        self._swallow = False  # the release of a marking click
        self._last: tuple[int, QtCore.QPoint] | None = None  # when and where a plain click marked
        self._mouse: QtCore.QPoint | None = None  # where the mouse is in the window
        self._cross = False  # the cursor is the marking one
        self.edge = _Edge(self.window)
        self.talk = display.guide.talk
        self.talk.watch(self._talk_changed)
        self._follow = QtCore.QTimer(self)
        self._follow.setInterval(FOLLOW_MS)
        self._follow.timeout.connect(self._place)
        self.window.installEventFilter(self)
        self._attach()

    # ---- the gesture ---------------------------------------------------------------------
    def _attach(self) -> None:
        native = self.window.window().windowHandle()
        if native is not None and native is not self._native:
            self._native = native
            native.installEventFilter(self)

    def eventFilter(self, obj, event) -> bool:  # noqa: N802 - Qt override
        kind = event.type()
        types = QtCore.QEvent.Type
        if obj is self.window:
            if kind in (types.Show, types.WinIdChange):
                QtCore.QTimer.singleShot(0, self, self._attach)
            elif kind == types.Resize:
                self.edge.place()
            elif kind in (types.Hide, types.Close):
                self._point(None)
            return False
        if obj is not self._native:
            return False
        if kind in (types.MouseButtonPress, types.MouseButtonDblClick):
            self._mouse = self._pos(event.position().toPoint())
            return event.button() == Qt.MouseButton.LeftButton and self._clicked(event)
        elif kind in (types.MouseMove, types.Enter):
            self._point(self._pos(event.position().toPoint()))
        elif kind == types.Leave:
            self._point(None)
        elif kind == types.MouseButtonRelease and self._swallow:
            self._swallow = False
            return True
        elif kind == types.KeyPress and event.key() == Qt.Key.Key_Escape:
            if self.selecting:  # the marks stay: Esc again clears them
                self.talk.choose(SELECTING, OFF)
                return True
            if len(self.marks):
                self.marks.clear()
                return True
        return False

    def _clicked(self, event) -> bool:
        """A left press: mark what is there if it is a marking one (True: it goes no further)."""
        at = self._pos(event.position().toPoint())
        part = self.display.own_part_at(at)
        if part is self.display.talk_panel:
            return False
        held = event.modifiers() & _HELD == _HELD
        if not held and self._second(event, at):
            self._swallow = True
            return True
        if not held and (part is not None or not self.selecting):
            return False
        self._swallow = True
        self._last = None if held else (event.timestamp(), at)
        self.mark_at(at, bool(event.modifiers() & _MOD.ShiftModifier))
        self.talk.marked()
        return True

    def _second(self, event, at: QtCore.QPoint) -> bool:
        """The second click of a double click, after a plain click marked: it would take the mark
        away again, or, after *once*, reach the window."""
        if self._last is None:
            return False
        when, where = self._last
        hints = QtGui.QGuiApplication.styleHints()
        near = (at - where).manhattanLength() <= hints.startDragDistance()
        return near and event.timestamp() - when <= hints.mouseDoubleClickInterval()

    # ---- Selecting -----------------------------------------------------------------------------
    @property
    def selecting(self) -> bool:
        return self.talk.row(SELECTING).choice != OFF

    def _talk_changed(self) -> None:
        on = self.selecting
        if on != self.edge.isVisibleTo(self.window):
            self.edge.setVisible(on)
            self.edge.place()
            self.edge.raise_()
            self.display.raise_parts()
        self._point(self._mouse)

    def _point(self, at: QtCore.QPoint | None) -> None:
        """The mouse is at ``at`` in the window (None: not in it): a cross where a click marks."""
        self._mouse = at
        on = at is not None and self.selecting and self.display.own_part_at(at) is None
        if on and not self._cross:
            QtWidgets.QApplication.setOverrideCursor(Qt.CursorShape.CrossCursor)
        elif self._cross and not on:
            QtWidgets.QApplication.restoreOverrideCursor()
        self._cross = on

    def _pos(self, at: QtCore.QPoint) -> QtCore.QPoint:
        top = self.window.window()
        return at if top is self.window else self.window.mapFrom(top, at)

    def mark_at(self, pos: QtCore.QPoint, whole: bool = False) -> None:
        """Mark (or unmark) what is at ``pos`` in the window; ``whole``: the part around it."""
        found = self._find(pos, whole)
        if isinstance(found, str):
            name, title = found, self.display.target(found).title
        else:
            known = next((n for n, s in self.spots.items() if s.same(found)), None)
            name = known or f"spot:{max((int(n[5:]) for n in self.spots), default=0) + 1}"
            self.spots.setdefault(name, found)
            title = found.title
        self.marks.toggle(name, _short(title))

    # ---- what is there -----------------------------------------------------------------------
    def _find(self, pos: QtCore.QPoint, whole: bool) -> str | _Spot:
        """A target's name where the host named it, else a spot."""
        w = self.window.childAt(pos) or self.window
        if whole:
            return self._around(w)
        for places in self.display._places:
            if (name := places.at(w, w.mapFrom(self.window, pos))) is not None:
                return name
        graph = self.display._graph
        if graph is not None and w is graph.sync.node_graph.viewer().viewport():
            at = w.mapFrom(self.window, pos)
            for node_id in graph.graph.nodes:
                rect = graph.node_rect(node_id)
                if rect is not None and rect.contains(at):
                    return f"node:{node_id}"
            box = QtCore.QRect(0, 0, SPOT, SPOT)
            box.moveCenter(at)
            return _Spot(w, "A place in the graph", "place", rect=box.intersected(w.rect()))
        if isinstance(w, QtWidgets.QMenuBar):
            action = w.actionAt(w.mapFrom(self.window, pos))
            if action is not None:
                text = action.text().replace("&", "")
                return _Spot(w, f"Menu {text}", "menu", text=text, rect=w.actionGeometry(action))
        view = w.parentWidget()
        if isinstance(view, QtWidgets.QAbstractItemView) and w is view.viewport():
            index = view.indexAt(w.mapFrom(self.window, pos))
            if index.isValid():
                text = str(index.data() or "")
                for name, entry in self.display._lists.items():
                    row = self.display._row(f"{name}:{text}") if entry.widget is view else None
                    if row is not None and entry.widget.row(row[1]) == index.row():
                        return f"{name}:{text}"
                title = text or "An empty cell"
                return _Spot(view, title, "row", QtCore.QPersistentModelIndex(index), text)
        return self._named(self._scrolled(w))

    @staticmethod
    def _scrolled(w: QtWidgets.QWidget) -> QtWidgets.QWidget:
        """The list or text box, not the inner part of it that takes the clicks."""
        p = w.parentWidget()
        inner = isinstance(p, QtWidgets.QAbstractScrollArea) and w is p.viewport()
        return p if inner else w

    def _named(self, w: QtWidgets.QWidget) -> str | _Spot:
        for name, entry in self.display._entries.items():
            if entry.widget is w:
                return name
        return _Spot(w, title_of(w), kind_of(w))

    def _around(self, w: QtWidgets.QWidget) -> str | _Spot:
        """The list or box the mouse is over if it is one, else the panel."""
        outer = self._scrolled(w)
        if outer is not w:
            return self._named(outer)
        while w is not self.window and w.parentWidget() is not None:
            if isinstance(w, FloatingCard | Panel | QtWidgets.QDockWidget):
                break
            w = w.parentWidget()
        return self._named(w)

    # ---- for the display: where a spot is, and what ---------------------------------------
    def rect_of(self, spot: _Spot) -> QtCore.QRect | None:
        """Where it is now, in the window's coordinates; None when it cannot be seen."""
        try:
            w = spot.widget
            if not self.display._on_screen(w)[0]:
                return None
            at, rect = w, QtCore.QRect(w.rect())
            if spot.index is not None:
                if not spot.index.isValid():
                    return None  # its list was filled again
                at = w.viewport()
                rect = w.visualRect(QtCore.QModelIndex(spot.index)).intersected(at.rect())
            elif spot.rect is not None:
                rect = QtCore.QRect(spot.rect)
            if rect.isEmpty():
                return None
            return QtCore.QRect(at.mapTo(self.window, rect.topLeft()), rect.size())
        except RuntimeError:  # the widget is gone
            return None

    def facts(self, name: str) -> dict[str, Any]:
        """What a marked thing is, for an agent: enough to find it in the host's code."""
        spot = self.spots.get(name)
        w, out = None, {"target": name}
        if spot is not None:
            w = spot.widget
            out |= {"kind": spot.kind, "text": spot.text}
        else:
            t = self.display.target(name)
            if t is None:
                return out | {"gone": True}
            out["kind"] = t.kind
            pages = self.display._pages(name)
            if pages is not None:
                out |= pages.facts(name)
            entry = self.display._entries.get(name) or self.display._lists.get(name.split(":")[0])
            if t.kind == "row":
                out["text"] = t.title
            w = pages.widget(name) if pages else entry.widget if entry is not None else None
        rect = self.display._rect(name)
        if rect is None:
            out["visible"] = False
        else:
            out["size"] = [rect.width(), rect.height()]
        if w is not None:
            try:
                out["class"] = type(w).__name__
                out["object_name"] = w.objectName()
                out["inside"] = inside(w)
                out["font_px"] = QtGui.QFontInfo(w.font()).pixelSize()
                if not out.get("text"):
                    out["text"] = _short(text_of(w), MAX_TEXT)
            except RuntimeError:
                return {"target": name, "gone": True}
        return out

    # ---- drawing -----------------------------------------------------------------------------
    def _changed(self) -> None:
        now = {m.number: m for m in self.marks}
        for number in [n for n in self._drawn if n not in now]:
            self._drawn.pop(number).drop()
        for number, m in now.items():
            if number not in self._drawn:
                colour = COLOUR if m.by == "person" else AGENT_COLOUR
                self._drawn[number] = _Outline(self.window, number, m.title, colour, self.font)
        used = {m.target for m in now.values()}
        self.spots = {n: s for n, s in self.spots.items() if n in used}
        if now:
            self._follow.start()
        else:
            self._follow.stop()
        self._place()
        for places in self.display._places:
            places.marks_changed()

    def _place(self) -> None:
        for m in self.marks:
            self._drawn[m.number].place(self.display._rect(m.target), self.window.rect())
        self.display.raise_parts()  # the agent's parts stay above the marks


# ---- names for what nobody named ---------------------------------------------------------
_KINDS = (
    (QtWidgets.QAbstractButton, "button"),
    (QtWidgets.QComboBox, "choice"),
    (QtWidgets.QLineEdit, "input"),
    (QtWidgets.QAbstractItemView, "list"),
    (QtWidgets.QTextEdit, "text box"),
    (QtWidgets.QPlainTextEdit, "text box"),
    (QtWidgets.QLabel, "text"),
    (FloatingCard, "panel"),
    (Panel, "panel"),
    (QtWidgets.QDockWidget, "panel"),
    (QtWidgets.QMainWindow, "window"),
    (QtWidgets.QSplitterHandle, "divider"),
    (QtWidgets.QScrollBar, "scroll bar"),
)


def kind_of(w: QtWidgets.QWidget) -> str:
    return next((kind for cls, kind in _KINDS if isinstance(w, cls)), "area")


def text_of(w: QtWidgets.QWidget) -> str:
    """The text a widget shows."""
    if isinstance(w, QtWidgets.QComboBox):
        return w.currentText()
    if isinstance(w, QtWidgets.QAbstractButton):
        return w.text().replace("&", "")
    if isinstance(w, QtWidgets.QLineEdit):
        hidden = w.echoMode() != QtWidgets.QLineEdit.EchoMode.Normal
        return "" if hidden else w.text() or w.placeholderText()
    if isinstance(w, QtWidgets.QTextEdit | QtWidgets.QPlainTextEdit):
        return w.toPlainText()
    if isinstance(w, QtWidgets.QLabel):
        if w.textFormat() == Qt.TextFormat.RichText:
            plain = QtGui.QTextDocumentFragment.fromHtml(w.text()).toPlainText()
            return plain.replace("\u200b", "")  # where a callout's long words may break
        return w.text()
    return ""


def title_of(w: QtWidgets.QWidget) -> str:
    if isinstance(w, FloatingCard | Panel):
        return f"Panel {w.title.text()}"
    if isinstance(w, QtWidgets.QDockWidget | QtWidgets.QMainWindow):
        return w.windowTitle() or "The window"
    said = text_of(w) or w.toolTip().split("\n")[0] or w.accessibleName()
    if said and not isinstance(w, QtWidgets.QTextEdit | QtWidgets.QPlainTextEdit):
        return _short(said)
    kind = kind_of(w)
    around = inside(w)
    return f"{kind.capitalize()} in {around}" if around else kind.capitalize()


def inside(w: QtWidgets.QWidget) -> str:
    """The panel a widget is in."""
    p = w.parentWidget()
    while p is not None:
        if isinstance(p, FloatingCard | Panel):
            return p.title.text()
        if isinstance(p, QtWidgets.QDockWidget):
            return p.windowTitle()
        p = p.parentWidget()
    return ""
