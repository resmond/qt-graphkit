"""MPanels in Qt (D69): the thin host of ``graphkit_core.mwidget.desk``.

``MPanels`` is the desk: it is given a ``Desk`` (the rules, no Qt) and a widget for each section,
draws each surface as a panel, and turns the person's drags and clicks into the desk's ops (an
agent's ops come in by the same door, ``op``). It knows nothing of any app.

- a panel's bar: drag to move (a docked one comes loose; near the left, right or bottom edge, or
  over a docked panel, an outline shows where it docks when let go), ◱ shrink / ◳ grow, ⇱ float / ⇲
  dock, × hide, ⋯ its options (text size, attention, its sections' own options), right-click for
  more
- a section's header (when a panel holds more than its own one section): ▾ fold / ▸ unfold,
  ⇗ tear out, ⌂ back home, drag it onto any panel (beside, near a column's side; else into it)
- the grip in a floating panel's corner resizes it; the gaps between docked areas move them,
  and the gaps between panels in one area share its room between them
- the text of a panel: Ctrl+wheel over it, or Ctrl+plus and Ctrl+minus while working in it (a plain
  panel, such as the graph, does its own: ``steps``)
- the desk zooms and pans: Ctrl+wheel on the empty desk zooms at the pointer, Ctrl+Shift+wheel
  zooms from anywhere, the wheel or a drag on the empty desk pans, a double-click there fits
  everything; text follows a moment after the wheel stops. Not at 100%, the home area is drawn as
  an outline.

Looks (colours, radius, spacing, shadows, attention, tones) all come from
``graphkit_core.mwidget.design``; this module only applies them. A floating panel also takes
part in ``MakeRoom`` (D43) as a card does (``grant``, ``keep_grant``, ``by_hand``).
"""

from __future__ import annotations

from collections.abc import Callable

from graphkit_core.components import words as W
from graphkit_core.components.events import Event
from graphkit_core.components.levels import Shown
from graphkit_core.mwidget import design as D
from graphkit_core.mwidget.desk import (
    ATTENTION,
    LOOK,
    SIDES,
    THEME,
    ZOOM_STEP,
    Desk,
    LayoutError,
    Rect,
    Refused,
    Turning,
)
from graphkit_core.mwidget.spec import Spec
from graphkit_core.mwidget.telling import events, shown

from qt_graphkit._qt import Qt, QtCore, QtGui, QtWidgets, Signal
from qt_graphkit.widgets.accordion import FOLDED, OPEN
from qt_graphkit.widgets.arranger import glide, halt, later, set_motion, soon
from qt_graphkit.widgets.channel import CONTROL, mark, tell
from qt_graphkit.widgets.look import SIGNS, calm_wheel, wear_icon
from qt_graphkit.widgets.refused import say_refused

MIME = "application/x-mpanel-section"
TEXT_MS = 140  # after a zoom, until the text follows (one restyle when the wheel stops)
GAP = 3  # px between docked panels: also where an area's edge is dragged


def _tool(text: str, tip: str, fn, name: str = "mpanel-button") -> QtWidgets.QToolButton:
    b = QtWidgets.QToolButton()
    b.setObjectName(name)
    b.setText(text)
    if text in SIGNS:
        wear_icon(b)
    b.setToolTip(tip)
    b.setFocusPolicy(Qt.FocusPolicy.TabFocus)
    b.clicked.connect(lambda _=False: fn())
    return b


class _Header(QtWidgets.QWidget):
    def __init__(self, frame: SectionFrame) -> None:
        super().__init__()
        self.frame = frame
        self.setObjectName("mpanel-header")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.press: QtCore.QPoint | None = None

    def mousePressEvent(self, e) -> None:  # noqa: N802 - Qt override
        self.press = e.position().toPoint()

    def mouseMoveEvent(self, e) -> None:  # noqa: N802 - Qt override
        if self.press is None or (e.position().toPoint() - self.press).manhattanLength() < 8:
            return
        self.press = None
        drag = QtGui.QDrag(self)
        data = QtCore.QMimeData()
        data.setData(MIME, self.frame.id.encode())
        drag.setMimeData(data)
        drag.setPixmap(self.grab())
        drag.exec(Qt.DropAction.MoveAction)

    def mouseReleaseEvent(self, e) -> None:  # noqa: N802 - Qt override
        self.press = None

    def mouseDoubleClickEvent(self, e) -> None:  # noqa: N802 - Qt override
        self.frame.desk_view.toggle_fold(self.frame.id)

    def contextMenuEvent(self, e) -> None:  # noqa: N802 - Qt override
        self.frame.desk_view.section_menu(self.frame.id, e.globalPos())


class SectionFrame(QtWidgets.QFrame):
    """One section: its header (fold, tear out, home) over its content."""

    def __init__(self, dv: MPanels, id: str, content: QtWidgets.QWidget) -> None:
        super().__init__()
        self.desk_view, self.id, self.content = dv, id, content
        self.setObjectName("mpanel-section")
        mark(self, id)
        v = QtWidgets.QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(D.space(0))
        self.header = _Header(self)
        h = QtWidgets.QHBoxLayout(self.header)
        half = D.space(0) // 2
        h.setContentsMargins(D.space(0), half, half, half)
        self.arrow = _tool(
            OPEN, "Fold or unfold it (or double-click the header)", lambda: dv.toggle_fold(id)
        )
        self.title = QtWidgets.QLabel()
        self.title.setObjectName("mpanel-section-title")
        self.context = QtWidgets.QLabel()
        self.context.setObjectName("mpanel-context")
        self.home_b = _tool("⌂", "Back home", lambda: dv.op({"op": "home", "section": id}))
        self.tear_b = _tool(
            "⇗", "Tear it out into a panel of its own", lambda: dv.op({"op": "tear", "section": id})
        )
        for w in (self.arrow, self.title, self.context):
            h.addWidget(w)
        h.addStretch()
        h.addWidget(self.home_b)
        h.addWidget(self.tear_b)
        v.addWidget(self.header)
        v.addWidget(content, 1)

    def refresh(self, show_header: bool) -> None:
        desk = self.desk_view.desk
        sec = desk.sections[self.id]
        is_open = sec.fold == "open"
        self.header.setVisible(show_header)
        self.content.setVisible(is_open or not show_header)
        self.arrow.setText(OPEN if is_open else FOLDED)
        self.title.setText(sec.title)
        away = desk.away(self.id)
        ctx = self.desk_view.context_text(sec.context) if sec.context else ""
        self.context.setText(f"· {ctx}" if ctx and away else "")
        self.home_b.setVisible(away)
        here = desk.where(self.id)[0]
        self.tear_b.setVisible(not (here.made and len(here.sections()) == 1))


class _Bar(QtWidgets.QWidget):
    """A panel's title bar: drag to move, double-click to shrink or grow."""

    def __init__(self, panel: Panel) -> None:
        super().__init__()
        self.panel = panel
        self.setObjectName("mpanel-bar")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.press: QtCore.QPoint | None = None
        self.start = QtCore.QPoint()
        self.loose = False

    def mousePressEvent(self, e) -> None:  # noqa: N802 - Qt override
        if e.button() != Qt.MouseButton.LeftButton:
            return
        self.panel.desk_view.op({"op": "raise", "surface": self.panel.id}, quiet=True)
        self.press = e.globalPosition().toPoint()
        self.start = self.panel.pos()
        self.loose = False

    def mouseMoveEvent(self, e) -> None:  # noqa: N802 - Qt override
        if self.press is None:
            return
        d = e.globalPosition().toPoint() - self.press
        if not self.loose and d.manhattanLength() < 6:
            return
        dv = self.panel.desk_view
        if not self.loose:
            self.loose = True
            if dv.desk.surface(self.panel.id).placement == "docked":
                held = self.mapFromGlobal(self.press)
                along = held.x() / max(1, self.width())
                dv.op({"op": "float", "surface": self.panel.id}, animate=False)
                # it may float smaller, elsewhere: the pointer keeps hold of the bar
                at = QtCore.QPoint(round(along * self.panel.width()), held.y())
                self.start = dv.mapFromGlobal(self.press) - at
            self.panel.raise_()
        self.panel.move(self.start + d)
        dv.mark_landing(self.panel, e.globalPosition().toPoint())

    def mouseReleaseEvent(self, e) -> None:  # noqa: N802 - Qt override
        if self.press is not None and self.loose:
            self.panel.desk_view.let_go(self.panel)
        self.press = None

    def mouseDoubleClickEvent(self, e) -> None:  # noqa: N802 - Qt override
        self.panel.toggle_size()

    def contextMenuEvent(self, e) -> None:  # noqa: N802 - Qt override
        self.panel.desk_view.surface_menu(self.panel.id, e.globalPos())


class _Grip(QtWidgets.QLabel):
    def __init__(self, panel: Panel) -> None:
        super().__init__("◢", panel)
        self.panel = panel
        self.setObjectName("mpanel-grip")
        self.setCursor(Qt.CursorShape.SizeFDiagCursor)
        self.press: QtCore.QPoint | None = None
        self.size0 = QtCore.QSize()

    def mousePressEvent(self, e) -> None:  # noqa: N802 - Qt override
        self.press = e.globalPosition().toPoint()
        self.size0 = self.panel.size()

    def mouseMoveEvent(self, e) -> None:  # noqa: N802 - Qt override
        if self.press is not None:
            d = e.globalPosition().toPoint() - self.press
            z = self.panel.desk_view.desk.view["zoom"]
            self.panel.resize(
                max(round(160 * z), self.size0.width() + d.x()),
                max(round(80 * z), self.size0.height() + d.y()),
            )

    def mouseReleaseEvent(self, e) -> None:  # noqa: N802 - Qt override
        if self.press is not None:
            self.panel.desk_view.sized(self.panel)
        self.press = None


class _Column(QtWidgets.QScrollArea):
    """Scrolls up and down only: its sections take the column's width, never push past it."""

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("mpanel-column")
        self.setWidgetResizable(True)
        self.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

    def resizeEvent(self, e) -> None:  # noqa: N802 - Qt override
        super().resizeEvent(e)
        if self.widget():
            self.widget().setFixedWidth(self.viewport().width())


class Panel(QtWidgets.QFrame):
    """One surface drawn: bar, columns of sections, grip; its look in its own tone."""

    by_hand = Signal()  # the person moved or resized it, and let go (MakeRoom)

    def __init__(self, dv: MPanels, id: str) -> None:
        super().__init__(dv)
        self.desk_view, self.id = dv, id
        self.setObjectName("mpanel")
        self.setAcceptDrops(True)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        v = QtWidgets.QVBoxLayout(self)
        edge = D.BORDER["thin"]  # room for the frame's own border
        v.setContentsMargins(edge, edge, edge, edge)
        v.setSpacing(0)
        self.bar = _Bar(self)
        h = self.bar_row = QtWidgets.QHBoxLayout(self.bar)
        half = D.space(0) // 2
        h.setContentsMargins(0, half, D.space(0), half)
        h.setSpacing(D.space(0))
        self.strip = QtWidgets.QFrame()  # the family accent, at the bar's left
        self.strip.setObjectName("mpanel-strip")
        self.strip.setFixedWidth(4)
        h.addWidget(self.strip)
        h.addSpacing(4)
        self.title = QtWidgets.QLabel()
        self.title.setObjectName("mpanel-title")
        h.addWidget(self.title)
        self.controls: QtWidgets.QWidget | None = None
        h.addStretch(1)
        self.more_b = _tool(
            "⋯",
            "Options for this panel: text size, attention and its own",
            self._more,
            "mpanel-more",
        )
        self.size_b = _tool("◱", "", self.toggle_size)
        self.dock_b = _tool("⇱", "", self._dock)
        self.hide_b = _tool(
            "×",
            "Hide it (the list of panels brings it back)",
            lambda: dv.op({"op": "hide", "surface": id}),
        )
        for b in (self.more_b, self.size_b, self.dock_b, self.hide_b):
            h.addWidget(b)
        for b, control in ((self.size_b, "shrink"), (self.dock_b, "float"), (self.hide_b, "close")):
            b.setProperty(CONTROL, control)
        mark(self, id)
        v.addWidget(self.bar)
        self.body = QtWidgets.QWidget()
        self.body.setObjectName("mpanel-inner")
        self.cols = QtWidgets.QHBoxLayout(self.body)
        v.addWidget(self.body, 1)
        self.grip = _Grip(self)
        self.mark = QtWidgets.QFrame(self)
        self.mark.setObjectName("mpanel-drop")
        self.mark.hide()
        self.shape: list[list[str]] | None = None
        self.columns: list[_Column] = []
        self.target = None
        self.granted: QtCore.QRect | None = None  # MakeRoom's place for it, while it has one
        self._fx = None

    # ---- drawing -------------------------------------------------------------------------------
    def set_controls(self, controls: QtWidgets.QWidget | None, show_title: bool = True) -> None:
        """A panel's own controls in its title row (one row instead of two)."""
        if self.controls is not None and self.controls is not controls:
            self.bar_row.removeWidget(self.controls)
            self.controls.setParent(None)
        self.controls = controls
        if controls is not None:
            self.bar_row.insertWidget(self.bar_row.indexOf(self.title) + 1, controls, 1)
            controls.show()
        self.title.setVisible(show_title)

    def rebuild(self) -> None:
        dv = self.desk_view
        desk = dv.desk
        s = desk.surface(self.id)
        frames = dv.frames
        shape = [list(c) for c in s.columns]
        if shape != self.shape:
            for col in self.columns:
                inner = col.widget()
                for fr in inner.findChildren(
                    SectionFrame, options=Qt.FindChildOption.FindDirectChildrenOnly
                ):
                    fr.setParent(dv)
                    fr.hide()
                self.cols.removeWidget(col)
                col.deleteLater()
            self.columns = []
            for col in shape:
                sa = _Column()
                w = QtWidgets.QWidget()
                w.setObjectName("mpanel-inner")
                lay = QtWidgets.QVBoxLayout(w)
                lay.setContentsMargins(0, 0, 0, 0)
                lay.setSpacing(D.space(0))
                for sec in col:
                    fr = frames[sec]
                    fr.setParent(w)
                    lay.addWidget(fr)
                    fr.show()
                sa.setWidget(w)
                self.cols.addWidget(sa, 1)
                self.columns.append(sa)
            self.shape = shape
        single = len(s.sections()) == 1 and not s.made
        for col, ids in zip(self.columns, shape, strict=False):
            lay = col.widget().layout()
            any_open = False
            for sec in ids:
                fr = frames[sec]
                fr.refresh(show_header=not single)
                is_open = desk.sections[sec].fold == "open" or single
                lay.setStretchFactor(fr, desk.sections[sec].weight if is_open else 0)
                any_open |= is_open
            if lay.count() and isinstance(lay.itemAt(lay.count() - 1), QtWidgets.QSpacerItem):
                lay.takeAt(lay.count() - 1)
            if not any_open:
                lay.addStretch(1)
        self._style(s)
        title = dv.titles.get(self.id, s.title)
        if s.made and len(s.sections()) == 1:
            sec = desk.sections[s.sections()[0]]
            ctx = dv.context_text(sec.context) if sec.context else ""
            title = sec.title + (f" · {ctx}" if ctx else "")
        elif s.made:
            title = " + ".join(desk.sections[x].title for x in s.sections())
        self.title.setText(title[:1].upper() + title[1:])  # capitalized (owner, 2026-12-19)
        shrunk = s.placement == "shrunk"
        self.size_b.setText("◳" if shrunk else "◱")
        wear_icon(self.size_b)
        self.size_b.setToolTip("Grow it" if shrunk else "Shrink it")
        self.dock_b.setVisible(not s.made)
        docked = s.placement == "docked"
        self.dock_b.setText("⇱" if docked else "⇲")
        wear_icon(self.dock_b)
        self.dock_b.setToolTip(
            "Float it" if docked else "Dock it again (or drag it by its title to an edge)"
        )
        self.grip.setVisible(not docked)
        self.hide_b.setVisible(id_closable(dv, self.id))

    def _style(self, s) -> None:
        dv = self.desk_view
        desk = dv.desk
        look = desk.look
        att = desk.attention(self.id, dv.hovered)
        scheme = D.tone(desk.theme, att)
        tone_moved = self.property("tone") != scheme
        self.setProperty("tone", scheme)
        px = max(6, round(dv.base_px * desk.font(self.id) * dv.text_zoom))
        fam = D.family(s.family)
        plain = self.id in dv.plain
        key = (px, scheme, look["density"], fam, plain)
        if self.property("sheetkey") != repr(key):
            # a style sheet, not setFont: an app style sheet would put the old font back on
            # every polish; the nearer sheet also beats the app's, so it carries the type scale
            self.setProperty("sheetkey", repr(key))
            sheet = D.chrome_qss(scheme, look["density"], px)
            if not plain:
                sheet += D.content_qss(scheme, look["density"], px)
                sheet += f"QFrame#mpanel QWidget {{ font-size: {px}px; }}"
            else:
                sheet += (
                    f"QFrame#mpanel QLabel#mpanel-title {{ font-size: {D.px(px, 'title')}px; }}"
                )
            sheet += (
                f"QFrame#mpanel QLabel#mpanel-title {{ font-size: {D.px(px, 'title')}px; }}"
                f"QFrame#mpanel-strip {{ background: {fam or 'transparent'}; border: none;"
                f" border-top-left-radius: {D.RADIUS}px; }}"
            )
            self.setStyleSheet(sheet)
        # the bar's glyph buttons as narrow as their glyphs allow: room for a panel's controls
        glyph = max(18, round(D.px(px, "title") * 1.3))
        for b in (self.size_b, self.dock_b, self.hide_b):
            b.setFixedWidth(glyph)
        side = QtCore.QSize(px + D.space(0) // 2, px + D.space(0) // 2)
        signs = [self.more_b, self.size_b, self.dock_b, self.hide_b]
        if self.controls is not None:
            signs += self.controls.findChildren(QtWidgets.QToolButton, "mpanel-button")
        for b in signs:
            b.setIconSize(side)
        d = look["density"]
        self.cols.setContentsMargins(D.space(1, d), D.space(0, d), D.space(1, d), D.space(1, d))
        self.cols.setSpacing(D.space(1, d))
        changed = self.property("placement") != s.placement or self.property("attention") != att
        self.setProperty("placement", s.placement)
        self.setProperty("attention", att)
        if changed:
            for w in (self, self.bar, self.title):
                w.style().unpolish(w)
                w.style().polish(w)
        self._effect(s.placement, att, scheme)
        if tone_moved:
            dv.tone_changed.emit(self.id)

    def _effect(self, placement: str, att: str, scheme: str) -> None:
        """One graphics effect per widget: low fades the panel; a floating or shrunk one at
        medium or high casts a shadow (stronger at high); a docked one sits flat. A plain panel
        (one with a view of its own, such as the graph) takes no effect."""
        dv = self.desk_view
        if self.id in dv.plain:
            want = None
        elif att == "low" and D.opacity(dv.desk.theme, att) < 1:
            want = ("fade", D.opacity(dv.desk.theme, att))
        elif placement != "docked" and D.ATTENTION_LOOK[att].elevation:
            want = ("shadow", D.ATTENTION_LOOK[att].elevation, scheme)
        else:
            want = None
        if self._fx == want:
            return
        self._fx = want
        if want is None:
            self.setGraphicsEffect(None)
        elif want[0] == "fade":
            fx = QtWidgets.QGraphicsOpacityEffect(self)
            fx.setOpacity(want[1])
            self.setGraphicsEffect(fx)
        else:
            blur, dy, alpha = D.shadow(want[1], want[2])
            fx = QtWidgets.QGraphicsDropShadowEffect(self)
            fx.setBlurRadius(blur)
            fx.setOffset(0, dy)
            shade = QtGui.QColor(Qt.GlobalColor.black)  # a shadow is black; design gives its alpha
            shade.setAlpha(alpha)
            fx.setColor(shade)
            self.setGraphicsEffect(fx)

    def resizeEvent(self, e) -> None:  # noqa: N802 - Qt override
        super().resizeEvent(e)
        self.grip.adjustSize()
        self.grip.move(self.width() - self.grip.width() - 3, self.height() - self.grip.height() - 1)
        self.grip.raise_()

    def enterEvent(self, e) -> None:  # noqa: N802 - Qt override
        self.desk_view.hover(self.id)
        super().enterEvent(e)

    def leaveEvent(self, e) -> None:  # noqa: N802 - Qt override
        self.desk_view.hover("", leaving=self.id)
        super().leaveEvent(e)

    def toggle_size(self) -> None:
        s = self.desk_view.desk.surface(self.id)
        op = "grow" if s.placement == "shrunk" else "shrink"
        self.desk_view.op({"op": op, "surface": self.id})

    def _dock(self) -> None:
        s = self.desk_view.desk.surface(self.id)
        op = "float" if s.placement == "docked" else "dock"
        self.desk_view.op({"op": op, "surface": self.id})

    def _more(self) -> None:
        self.desk_view.options_menu(
            self.id, self.more_b.mapToGlobal(QtCore.QPoint(0, self.more_b.height()))
        )

    def mousePressEvent(self, e) -> None:  # noqa: N802 - Qt override
        self.desk_view.op({"op": "raise", "surface": self.id}, quiet=True)
        super().mousePressEvent(e)

    # ---- MakeRoom (D43): a floating panel is placed as a card is --------------------------------
    def grant(self, rect: QtCore.QRect | None) -> None:
        """MakeRoom's place for it (in its parent's coordinates), or None: its own again."""
        self.granted = rect
        if rect is None:
            self.setGeometry(self.desk_view.px(self.desk_view.desk.rect(self.id)))
        else:
            self.setGeometry(rect)

    def keep_grant(self) -> None:
        """The person keeps it where MakeRoom put it: that becomes its own place."""
        if self.granted is not None:
            self.granted = None
            self.desk_view.moved(self)
            self.desk_view.sized(self)

    # ---- dropping a section here -----------------------------------------------------------------
    def _where(self, pos: QtCore.QPoint):
        """(column, row, beside) for a drop at pos, and the rect to mark."""
        if not self.columns:
            return (0, None, True), self.body.geometry()
        for c, col in enumerate(self.columns):
            g = col.geometry().translated(self.body.pos())
            if pos.x() > g.right() + 4 and c < len(self.columns) - 1:
                continue
            edge = max(24, g.width() // 6)
            if pos.x() < g.left() + edge:
                return (c, None, True), QtCore.QRect(g.left() - 5, g.top(), 8, g.height())
            if pos.x() > g.right() - edge:
                return (c + 1, None, True), QtCore.QRect(g.right() - 3, g.top(), 8, g.height())
            lay = col.widget().layout()
            frames = [lay.itemAt(k).widget() for k in range(lay.count())]
            frames = [f for f in frames if isinstance(f, SectionFrame)]

            def top(fr) -> int:
                return fr.mapTo(self, QtCore.QPoint(0, 0)).y()

            row = len(frames)
            for k, fr in enumerate(frames):
                if pos.y() < top(fr) + fr.height() // 2:
                    row = k
                    break
            if row < len(frames):
                y = top(frames[row])
            else:
                y = top(frames[-1]) + frames[-1].height() if frames else g.top()
            y = min(max(y, g.top()), g.bottom())
            return (c, row, False), QtCore.QRect(g.left(), y - 4, g.width(), 8)
        return (len(self.columns), None, True), self.body.geometry()

    def dragEnterEvent(self, e) -> None:  # noqa: N802 - Qt override
        if e.mimeData().hasFormat(MIME):
            e.acceptProposedAction()

    def dragMoveEvent(self, e) -> None:  # noqa: N802 - Qt override
        if not e.mimeData().hasFormat(MIME):
            return
        self.target, rect = self._where(e.position().toPoint())
        self.mark.setGeometry(rect)
        self.mark.show()
        self.mark.raise_()
        e.acceptProposedAction()

    def dragLeaveEvent(self, e) -> None:  # noqa: N802 - Qt override
        self.mark.hide()

    def dropEvent(self, e) -> None:  # noqa: N802 - Qt override
        self.mark.hide()
        sec = bytes(e.mimeData().data(MIME)).decode()
        (col, row, beside), _ = self._where(e.position().toPoint())
        e.acceptProposedAction()
        op = {
            "op": "put",
            "section": sec,
            "surface": self.id,
            "column": col,
            "row": row,
            "beside": beside,
        }
        soon(self.desk_view, "drop", lambda: self.desk_view.op(op))


def id_closable(dv: MPanels, sid: str) -> bool:
    return sid not in dv.fixed and not dv.desk.surface(sid).made


class _AreaEdge(QtWidgets.QWidget):
    """The gap between two docked areas: drag it to give one more room."""

    def __init__(self, dv: MPanels, area: str) -> None:
        super().__init__(dv)
        self.dv, self.area = dv, area
        across = area == "bottom"
        self.setCursor(Qt.CursorShape.SizeVerCursor if across else Qt.CursorShape.SizeHorCursor)
        self.press: QtCore.QPointF | None = None
        self.size0 = 0.0

    def mousePressEvent(self, e) -> None:  # noqa: N802 - Qt override
        self.press = e.globalPosition()
        self.size0 = self.dv.desk.sizes[self.area]

    def mouseMoveEvent(self, e) -> None:  # noqa: N802 - Qt override
        if self.press is None:
            return
        d = e.globalPosition() - self.press
        z = self.dv.desk.view["zoom"]
        if self.area == "bottom":
            share = -d.y() / max(1, self.dv.height()) / z
        elif self.area == "left":
            share = d.x() / max(1, self.dv.width()) / z
        else:
            share = -d.x() / max(1, self.dv.width()) / z
        self.dv.op({"op": "area", "area": self.area, "size": self.size0 + share}, animate=False)

    def mouseReleaseEvent(self, e) -> None:  # noqa: N802 - Qt override
        self.press = None


class _SplitEdge(QtWidgets.QWidget):
    """The gap between two panels docked in one area: drag it to give one more of their room."""

    def __init__(self, dv: MPanels, first: str, second: str) -> None:
        super().__init__(dv)
        self.dv, self.first, self.second = dv, first, second
        self.press: QtCore.QPointF | None = None
        self.across = False  # side by side: dragged left and right
        self.whole, self.part0 = 1.0, 0.0

    def place(self) -> None:
        a, b = (self.dv.px(self.dv.desk.rect(sid)) for sid in (self.first, self.second))
        self.across = self.dv.desk.surface(self.first).area == "bottom"
        t = 2 * GAP
        if self.across:
            self.setCursor(Qt.CursorShape.SizeHorCursor)
            self.setGeometry(b.left() - t, a.top(), t, a.height())
        else:
            self.setCursor(Qt.CursorShape.SizeVerCursor)
            self.setGeometry(a.left(), b.top() - t, a.width(), t)

    def mousePressEvent(self, e) -> None:  # noqa: N802 - Qt override
        self.press = e.globalPosition()
        a, b = (self.dv.desk.rect(sid) for sid in (self.first, self.second))
        self.part0 = a.w if self.across else a.h
        self.whole = self.part0 + (b.w if self.across else b.h)

    def mouseMoveEvent(self, e) -> None:  # noqa: N802 - Qt override
        if self.press is None:
            return
        d = e.globalPosition() - self.press
        z = self.dv.desk.view["zoom"]
        by = d.x() / max(1, self.dv.width()) if self.across else d.y() / max(1, self.dv.height())
        op = {"op": "split", "surface": self.first, "after": self.second}
        self.dv.op({**op, "share": (self.part0 + by / z) / self.whole}, animate=False)

    def mouseReleaseEvent(self, e) -> None:  # noqa: N802 - Qt override
        self.press = None


class MPanels(QtWidgets.QWidget):
    """The desk: panels drawn from a ``Desk``. ``op`` is the one way in, for people, guides and
    scripts alike.

    ``base_px``: the size of its text when the desk's ``text`` is 1. ``contents``: a widget for
    each section; ``plain``: surfaces drawn without content styling or graphics effects (a view
    with its own painting, such as the graph); ``fixed``: surfaces without a hide button;
    ``extras``: a section's own options for the ⋯ menu (``fn(menu)``), which travel with the
    section; ``context_text(name)``: what a section's data context shows as, when it stands away
    from home."""

    changed = Signal()  # after every op
    look_changed = Signal()  # density, motion, scheme, tone or the text size changed
    tone_changed = Signal(str)  # a panel took another scheme with its attention
    shown_changed = Signal(str, bool)  # a surface was shown or hidden

    def __init__(
        self,
        desk: Desk,
        contents: dict[str, QtWidgets.QWidget],
        *,
        base_px: float = 13,
        plain: tuple[str, ...] = (),
        fixed: tuple[str, ...] = (),
        extras: dict[str, Callable[[QtWidgets.QMenu], None]] | None = None,
        context_text: Callable[[str], str] = lambda name: "",
        parent: QtWidgets.QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("mpanel-desk")
        self.desk = desk
        self.full_px = base_px
        self.steps: dict[str, Callable[[int], None]] = {}  # a plain panel's own Ctrl+plus / minus
        self._turning = Turning()  # of the wheel, towards the next step of text
        self.plain, self.fixed = set(plain), set(fixed)
        self.extras = dict(extras or {})
        self.context_text = context_text
        self.titles: dict[str, str] = {}
        self.frames = {sid: SectionFrame(self, sid, w) for sid, w in contents.items()}
        for fr in self.frames.values():
            fr.setParent(self)
            fr.hide()
        self.panels: dict[str, Panel] = {}
        self._controls: dict[str, tuple[QtWidgets.QWidget, bool]] = {}
        self._handles: dict[str, SurfaceHandle] = {}
        self.edges = {a: _AreaEdge(self, a) for a in ("left", "right", "bottom")}
        self.splits: dict[tuple[str, str], _SplitEdge] = {}
        self.landing: tuple[dict, Rect] | None = None  # where the dragged panel would dock
        self.mark = QtWidgets.QFrame(self)
        self.mark.setObjectName("mpanel-drop")
        self.mark.hide()
        self.setAcceptDrops(True)
        self.hovered = ""  # the panel under the pointer: the attention rule spares it
        # surfaces kept out of sight without hiding them in the model (MakeRoom's strips)
        self.held: set[str] = set()
        self._look = self._look_now()
        self._shown = {s.id: s.shown for s in desk.surfaces}
        # geometry follows a zoom at once, text a moment later (one restyle when the wheel stops)
        self.text_zoom = desk.view["zoom"]
        self.pan_from: tuple[QtCore.QPointF, dict] | None = None
        QtWidgets.QApplication.instance().installEventFilter(self)
        self.sync(animate=False)

    @property
    def ms(self) -> int:  # reduced motion: no animation at all
        return D.MOTION_MS[self.desk.look["motion"]]

    @property
    def base_px(self) -> int:
        """The body text's size now, before a panel's own font and the zoom."""
        return max(6, round(self.full_px * self.desk.text))

    def _look_now(self) -> dict:
        return {**self.desk.look, **self.desk.theme, "text": self.desk.text}

    # ---- the one way in --------------------------------------------------------------------------
    def op(self, op: dict, animate: bool = True, quiet: bool = False, strict: bool = False) -> bool:
        """Apply one op and draw it, by whoever it says it is ``by`` (the person unless said). One
        that cannot be done shows why at the pointer and returns False (``strict``: raises
        ``LayoutError``, for agents). One that would change what the person set moves nothing, and a
        quiet line offers to allow it (``refused``)."""
        if quiet and op.get("op") == "raise":
            s = self.desk.surface(op["surface"])
            if s.placement == "docked" or self.desk.surfaces[-1] is s:
                self._tell_asked(op)
                return True
        was = shown(self.desk)
        try:
            self.desk.apply(op)
        except LayoutError as err:
            if isinstance(err, Refused):
                say_refused(self, err, lambda op=err.allowed: self.op(op, animate))
            if strict:
                raise
            if not isinstance(err, Refused):
                QtWidgets.QToolTip.showText(QtGui.QCursor.pos(), str(err))
            return False
        if self._look_now() != self._look:
            self._look = self._look_now()
            self.look_changed.emit()
        self.sync(animate)
        if self.text_zoom != self.desk.view["zoom"]:
            later(self, "text", TEXT_MS, self._catch_up_text)
        self.update()
        self._tell_shown()
        self.changed.emit()
        self._tell_asked(op)
        for event in events(op, was, shown(self.desk)):
            tell(event, self.panels.get(event.where) or self.frames.get(event.where) or self)
        return True

    def _tell_asked(self, op: dict) -> None:
        """A panel was asked for (shown, or brought to the front), by whoever the op is by: told
        on every route, also when it shows already, so that what keeps it folded lets it out
        (``MakeRoom``). What a rule does follows from something: it is no ask."""
        by = op.get("by", W.HAND)
        if op.get("op") in ("show", "raise") and by != W.RULE and op.get("surface") in self.panels:
            tell(Event(W.ASKED, op["surface"], by), self.panels[op["surface"]])

    def _tell_shown(self) -> None:
        now = {s.id: s.shown for s in self.desk.surfaces}
        for sid, on in now.items():
            if self._shown.get(sid) != on:
                if not on:
                    self.held.discard(sid)  # hidden: nothing keeps it out of sight any more
                self.shown_changed.emit(sid, on)
        self._shown = now

    def apply_strict(self, op: dict) -> None:
        """For agents and scripts: one op, raising ``LayoutError`` when refused."""
        self.op(op, strict=True)

    def toggle_fold(self, sec: str) -> None:
        f = self.desk.sections[sec].fold
        self.op({"op": "unfold" if f == "folded" else "fold", "section": sec})

    def set_title(self, surface: str, text: str) -> None:
        self.titles[surface] = text
        if surface in self.panels:
            self.panels[surface].rebuild()
        if surface in self._handles:
            self._handles[surface].windowTitleChanged.emit(text)

    def set_controls(self, surface: str, controls: QtWidgets.QWidget, show_title: bool = True):
        """A surface's own controls in its title row."""
        self._controls[surface] = (controls, show_title)
        if surface in self.panels:
            self.panels[surface].set_controls(controls, show_title)

    def panel(self, surface: str) -> Panel:
        return self.panels[surface]

    def showing(self, id: str) -> Shown:
        """How much of a panel or a section shows now, in the one set of words."""
        return Shown(self.desk.level(id, held=id in self.held))

    def add(
        self,
        id: str,
        title: str,
        content: QtWidgets.QWidget,
        *,
        plain: bool = False,
        fixed: bool = False,
        **register,
    ) -> Panel:
        """One more surface of one section, ``content``, after the desk was made (a host that
        builds its panels one by one); ``register``: the ``Desk.register`` options."""
        self.desk.register(id, title, **register)
        return self._added(id, content, plain, fixed)

    def add_spec(self, spec: Spec, content: QtWidgets.QWidget, **register) -> Panel:
        """One more surface from its MWidget spec (``Desk.register_spec``): its description says
        where it stands, how, and whether it shows at the start; its ``register`` block gives what
        a description has no word for, and whether it is drawn ``plain`` and is ``fixed``.
        ``register``: the same options, for what the host decides (a setting)."""
        plain = bool(register.pop("plain", spec.register.get("plain", False)))
        fixed = bool(register.pop("fixed", spec.register.get("fixed", False)))
        self.desk.register_spec(spec, **register)
        return self._added(spec.id, content, plain, fixed)

    def _added(self, id: str, content: QtWidgets.QWidget, plain: bool, fixed: bool) -> Panel:
        fr = SectionFrame(self, id, content)
        fr.setParent(self)
        fr.hide()
        self.frames[id] = fr
        if plain:
            self.plain.add(id)
        if fixed:
            self.fixed.add(id)
        self._shown[id] = self.desk.surface(id).shown
        self.sync(animate=False)
        return self.panels[id]

    def restore(self, data: dict | None) -> bool:
        """A kept layout (``Desk.to_json``), once every surface is added; False: it did not fit
        these surfaces and the layout stays as registered."""
        ok = self.desk.restore(data)
        if self.desk.view["zoom"] == 1:  # a start at 100% shows the whole desk, however it was left
            self.desk.apply({"op": "view"})
        self._look = self._look_now()
        self.text_zoom = self.desk.view["zoom"]
        self.sync(animate=False)
        self.look_changed.emit()
        self._tell_shown()
        self.changed.emit()
        return ok

    def handle(self, surface: str) -> SurfaceHandle:
        """A dock-like handle on a surface (show, hide, raise, title), for a host moving from
        ``QDockWidget``s; one per surface."""
        if surface not in self._handles:
            self._handles[surface] = SurfaceHandle(self, surface)
        return self._handles[surface]

    def hold(self, surface: str, held: bool) -> None:
        """Keep a shown surface out of sight (``held``) or let it be drawn again; the model is
        not changed, so a layout kept meanwhile still has it shown."""
        (self.held.add if held else self.held.discard)(surface)
        self.sync(animate=False)

    def panel_of(self, widget: QtWidgets.QWidget | None) -> str:
        """The surface a widget stands in ("" for none)."""
        while widget is not None:
            if isinstance(widget, Panel) and widget.desk_view is self:
                return widget.id
            widget = widget.parentWidget()
        return ""

    def refresh(self) -> None:
        for p in self.panels.values():
            p.rebuild()

    def hover(self, sid: str, leaving: str = "") -> None:
        if leaving and self.hovered != leaving:
            return
        if self.hovered != sid:
            self.hovered = sid
            for p in self.panels.values():
                p.rebuild()

    # ---- drawing ---------------------------------------------------------------------------------
    def px(self, r: Rect) -> QtCore.QRect:
        r = self.desk.to_screen(r)
        W, H = self.width(), self.height()  # noqa: N806
        return QtCore.QRect(
            round(r.x * W) + GAP,
            round(r.y * H) + GAP,
            max(40, round(r.w * W) - 2 * GAP),
            max(30, round(r.h * H) - 2 * GAP),
        )

    def sync(self, animate: bool = True) -> None:
        ids = [s.id for s in self.desk.surfaces]
        for sid in list(self.panels):
            if sid not in ids:
                p = self.panels.pop(sid)
                for fr in p.findChildren(SectionFrame):
                    fr.setParent(self)
                    fr.hide()
                p.deleteLater()
        for sid in ids:
            if sid not in self.panels:
                p = Panel(self, sid)
                self.panels[sid] = p
                if sid in self._controls:
                    p.set_controls(*self._controls[sid])
                p.setGeometry(self.px(self.desk.rect(sid)))
        for sid in ids:
            self.panels[sid].rebuild()
        set_motion(self, self.desk.look["motion"])
        for sid in ids:
            p, s = self.panels[sid], self.desk.surface(sid)
            p.setVisible(s.shown and sid not in self.held)
            if p.granted is not None:
                continue  # the room maker's to move
            if not s.shown or sid in self.held:
                halt(p)
                continue
            glide(p, self.px(self.desk.rect(sid)), animate and self.isVisible())
        # model order, then high attention in front of everything (the model is not changed)
        high = [sid for sid in ids if self.desk.attention(sid, self.hovered) == "high"]
        for sid in [x for x in ids if x not in high] + high:
            self.panels[sid].raise_()
        self._place_edges()

    def _place_edges(self) -> None:
        docked = self.desk.docked()
        areas = {self.desk.surface(s).area for s in docked}
        for area, edge in self.edges.items():
            on = area in areas and "centre" in areas or area in areas and area == "bottom"
            edge.setVisible(on)
            if not on:
                continue
            box = [self.desk.rect(s) for s in docked if self.desk.surface(s).area == area]
            x0 = min(r.x for r in box)
            y0 = min(r.y for r in box)
            x1 = max(r.x + r.w for r in box)
            g = self.px(Rect(x0, y0, x1 - x0, max(r.y + r.h for r in box) - y0))
            t = 2 * GAP + 2
            if area == "bottom":
                edge.setGeometry(g.left(), g.top() - t, g.width(), t)
            elif area == "left":
                edge.setGeometry(g.right() + 1, g.top(), t, g.height())
            else:
                edge.setGeometry(g.left() - t, g.top(), t, g.height())
            edge.raise_()
        pairs = []
        for area in self.edges:
            row = [sid for sid in self.desk.beside(area) if sid not in self.held]
            pairs += zip(row, row[1:], strict=False)
        for pair in [p for p in self.splits if p not in pairs]:
            self.splits.pop(pair).deleteLater()
        for pair in pairs:
            if pair not in self.splits:
                self.splits[pair] = _SplitEdge(self, *pair)
            self.splits[pair].place()
            self.splits[pair].show()
            self.splits[pair].raise_()
        for s in self.desk.surfaces:  # floating panels stay above the edges
            if s.shown and s.placement != "docked":
                self.panels[s.id].raise_()

    def resizeEvent(self, e) -> None:  # noqa: N802 - Qt override
        super().resizeEvent(e)
        self.sync(animate=False)

    def paintEvent(self, e) -> None:  # noqa: N802 - Qt override
        """The desk's background; not at 100%, the home area's outline (where "the screen" is)."""
        p = QtGui.QPainter(self)
        p.fillRect(self.rect(), QtGui.QColor(D.colour(self.desk.theme["scheme"], "window")))
        if self.desk.at_home():
            return
        home = self.desk.to_screen(Rect(0, 0, 1, 1))
        r = QtCore.QRectF(
            home.x * self.width(),
            home.y * self.height(),
            home.w * self.width(),
            home.h * self.height(),
        )
        scheme = self.desk.theme["scheme"]
        p.setPen(
            QtGui.QPen(QtGui.QColor(D.colour(scheme, "border-strong")), 1, Qt.PenStyle.DashLine)
        )
        p.setBrush(QtGui.QColor(D.colour(scheme, "canvas")))
        p.drawRoundedRect(r, D.RADIUS, D.RADIUS)
        p.setPen(QtGui.QColor(D.colour(scheme, "text-dim")))
        label = f"home · {round(self.desk.view['zoom'] * 100)}%"
        p.drawText(
            r.adjusted(8, 4, -8, -4),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignBottom,
            label,
        )

    # ---- zoom and pan ----------------------------------------------------------------------------
    def zoom_by(self, factor: float, at: QtCore.QPointF | None = None, animate: bool = False):
        at = at if at is not None else QtCore.QPointF(self.width() / 2, self.height() / 2)
        self.op(
            {
                "op": "zoom",
                "value": self.desk.view["zoom"] * factor,
                "at_x": at.x() / max(1, self.width()),
                "at_y": at.y() / max(1, self.height()),
            },
            animate=animate,
        )

    def zoom_in(self) -> None:
        self.zoom_by(ZOOM_STEP, animate=True)

    def zoom_out(self) -> None:
        self.zoom_by(1 / ZOOM_STEP, animate=True)

    def zoom_home(self) -> None:
        self.op({"op": "view"})

    def fit(self) -> None:
        self.op({"op": "fit"})

    def _catch_up_text(self) -> None:
        if self.text_zoom != self.desk.view["zoom"]:
            self.text_zoom = self.desk.view["zoom"]
            self.refresh()

    def eventFilter(self, obj, e) -> bool:  # noqa: N802 - Qt override
        """The one rule for the wheel, and the keys for a panel's text. Ctrl+Shift+wheel anywhere
        in the window zooms the desk; Ctrl+wheel over a panel sizes its text (a plain one, such as
        the graph, zooms itself); the wheel alone is the widget's, but turns no control that was
        not clicked on."""
        kind, types = e.type(), QtCore.QEvent.Type
        if kind not in (types.Wheel, types.Show, types.KeyPress):
            return False
        if not isinstance(obj, QtWidgets.QWidget):
            return False
        if kind == types.KeyPress:  # only what nothing in the window wanted
            return obj is self.window() and self._text_key(e)
        if kind == types.Show or not e.modifiers() & Qt.KeyboardModifier.ControlModifier:
            return self._ours(obj) and calm_wheel(obj, e)
        d = e.angleDelta()
        turn = d.y() or d.x()
        if e.modifiers() & Qt.KeyboardModifier.ShiftModifier:
            if obj.window() is not self.window():
                return False
            if turn:
                pos = self.mapFromGlobal(e.globalPosition().toPoint())
                self._wheel_zooms(turn, QtCore.QPointF(pos))
            return True
        sid = self.panel_of(obj)
        if not sid or sid in self.plain:
            return False
        if steps := self._turning.steps(turn):
            self.step_text(sid, steps)
        return True

    def _ours(self, widget: QtWidgets.QWidget) -> bool:
        """In this window or one of its dialogs: a host's other windows keep their ways."""
        mine, w = self.window(), widget
        while w is not None and w is not mine:
            w = w.parentWidget()
        return w is mine

    def step_text(self, sid: str, steps: int) -> None:
        """One panel's text larger or smaller by steps."""
        if sid not in self.plain:
            self.op(self.desk.font_step(sid, steps), animate=False)
        elif sid in self.steps:
            self.steps[sid](steps)

    def _text_key(self, e) -> bool:
        """Ctrl+plus / Ctrl+minus: the panel with the focus, else the one under the pointer."""
        mods = e.modifiers() & ~Qt.KeyboardModifier.KeypadModifier
        steps = {Qt.Key.Key_Plus: 1, Qt.Key.Key_Equal: 1, Qt.Key.Key_Minus: -1}.get(e.key())
        if steps is None or mods != Qt.KeyboardModifier.ControlModifier:
            return False
        sid = self.panel_of(QtWidgets.QApplication.focusWidget()) or self.hovered
        if not sid:
            return False
        self.step_text(sid, steps)
        return True

    def _empty_at(self, at: QtCore.QPointF) -> bool:
        """Whether ``at`` is the desk itself. What a panel leaves to its parents (the wheel at the
        end of a list, a press beside a button) comes here too, and must not move the desk."""
        return self.childAt(at.toPoint()) is None

    def wheelEvent(self, e) -> None:  # noqa: N802 - Qt override
        """On the empty desk: Ctrl+wheel zooms at the pointer, the wheel pans (Shift: sideways)."""
        if not self._empty_at(e.position()):
            return
        d = e.angleDelta()
        if e.modifiers() & Qt.KeyboardModifier.ControlModifier:
            step = d.y() or d.x()
            if step:
                self._wheel_zooms(step, e.position())
            return
        sideways = bool(e.modifiers() & Qt.KeyboardModifier.ShiftModifier)
        self.op(self.desk.wheel_pans(d.x(), d.y(), sideways), animate=False)

    def _wheel_zooms(self, turn: float, at: QtCore.QPointF) -> None:
        x, y = at.x() / max(1, self.width()), at.y() / max(1, self.height())
        self.op(self.desk.wheel(turn, x, y), animate=False)

    def mousePressEvent(self, e) -> None:  # noqa: N802 - Qt override
        buttons = (Qt.MouseButton.LeftButton, Qt.MouseButton.MiddleButton)
        if e.button() in buttons and self._empty_at(e.position()):
            self.pan_from = (e.position(), dict(self.desk.view))
            self.setCursor(Qt.CursorShape.ClosedHandCursor)

    def mouseMoveEvent(self, e) -> None:  # noqa: N802 - Qt override
        if self.pan_from is None:
            return
        at, v = self.pan_from
        d = e.position() - at
        z = v["zoom"]
        x = v["x"] - d.x() / max(1, self.width()) / z
        y = v["y"] - d.y() / max(1, self.height()) / z
        self.op({"op": "pan", "x": x, "y": y}, animate=False)

    def mouseReleaseEvent(self, e) -> None:  # noqa: N802 - Qt override
        self.pan_from = None
        self.unsetCursor()

    def mouseDoubleClickEvent(self, e) -> None:  # noqa: N802 - Qt override
        if self._empty_at(e.position()):
            self.fit()

    # ---- hand moves become ops -------------------------------------------------------------------
    def mark_landing(self, p: Panel, at: QtCore.QPoint) -> None:
        """While a panel is dragged (``at``: the pointer on the screen): outline where it would
        dock if it were let go now, under the panel itself."""
        pos = self.mapFromGlobal(at)
        x, y = self.desk.to_desk(pos.x() / max(1, self.width()), pos.y() / max(1, self.height()))
        self.landing = self.desk.landing(p.id, x, y)
        if self.landing is None:
            self.mark.hide()
            return
        look = self.desk.look
        self.mark.setStyleSheet(
            D.chrome_qss(self.desk.theme["scheme"], look["density"], self.base_px)
        )
        self.mark.setGeometry(self.px(self.landing[1]))
        self.mark.show()
        self.mark.raise_()
        p.raise_()

    def let_go(self, p: Panel) -> None:
        """A dragged panel let go: docked where the outline is, else floating there."""
        self.mark.hide()
        landing, self.landing = self.landing, None
        if landing is None:
            self.moved(p)
        else:
            self.op(landing[0])

    def moved(self, p: Panel) -> None:
        W, H = self.width(), self.height()  # noqa: N806
        g = p.geometry()
        x, y = self.desk.to_desk((g.x() - GAP) / max(1, W), (g.y() - GAP) / max(1, H))
        self.op(self.desk.let_go_at(p.id, x, y), animate=False)
        p.by_hand.emit()

    def sized(self, p: Panel) -> None:
        W, H = self.width(), self.height()  # noqa: N806
        z = self.desk.view["zoom"]
        self.op(
            {
                "op": "size",
                "surface": p.id,
                "w": round((p.width() + 2 * GAP) / max(1, W) / z, 4),
                "h": round((p.height() + 2 * GAP) / max(1, H) / z, 4),
            },
            animate=False,
        )
        p.by_hand.emit()

    # ---- menus (the same ops, for keyboard and mouse) --------------------------------------------
    def section_menu(self, sec: str, at: QtCore.QPoint) -> None:
        m = self.menu()
        folded = self.desk.sections[sec].fold == "folded"
        m.addAction("Unfold" if folded else "Fold", lambda: self.toggle_fold(sec))
        m.addAction(
            "Tear out into a panel of its own", lambda: self.op({"op": "tear", "section": sec})
        )
        self._put_menus(m, sec)
        if self.desk.away(sec):
            m.addAction("Back home", lambda: self.op({"op": "home", "section": sec}))
        m.exec(at)

    def _put_menus(self, m: QtWidgets.QMenu, sec: str) -> None:
        here = self.desk.where(sec)[0].id
        beside, below = m.addMenu("Put beside, in"), m.addMenu("Put below, in")
        for s in self.desk.surfaces:
            if (s.id == here and len(s.sections()) == 1) or not s.shown:
                continue
            name = self.panels[s.id].title.text() if s.id in self.panels else s.title
            beside.addAction(
                name,
                lambda s=s: self.op(
                    {
                        "op": "put",
                        "section": sec,
                        "surface": s.id,
                        "column": len(s.columns),
                        "beside": True,
                    }
                ),
            )
            below.addAction(
                name,
                lambda s=s: self.op(
                    {
                        "op": "put",
                        "section": sec,
                        "surface": s.id,
                        "column": max(0, len(s.columns) - 1),
                    }
                ),
            )

    def surface_menu(self, sid: str, at: QtCore.QPoint) -> None:
        s = self.desk.surface(sid)
        m = self.menu()
        shrunk = s.placement == "shrunk"
        m.addAction(
            "Grow" if shrunk else "Shrink",
            lambda: self.op({"op": "grow" if shrunk else "shrink", "surface": sid}),
        )
        if not s.made:
            docked = s.placement == "docked"
            m.addAction(
                "Float it" if docked else "Dock it again",
                lambda: self.op({"op": "float" if docked else "dock", "surface": sid}),
            )
            for area in SIDES if s.home_area in SIDES else ():
                if not (docked and s.area == area):
                    m.addAction(
                        f"Dock at the {area}",
                        lambda area=area: self.op({"op": "dock", "surface": sid, "area": area}),
                    )
        if len(s.sections()) == 1:
            self._put_menus(m, s.sections()[0])
        self._section_actions(m, s.sections())
        if id_closable(self, sid):
            m.addAction("Hide it", lambda: self.op({"op": "hide", "surface": sid}))
        m.exec(at)

    def _section_actions(self, m: QtWidgets.QMenu, secs: list[str]) -> None:
        if len(secs) > 1:
            m.addAction(
                "Fold every section", lambda: [self.op({"op": "fold", "section": x}) for x in secs]
            )  # noqa: E501
            m.addAction(
                "Unfold every section",
                lambda: [self.op({"op": "unfold", "section": x}) for x in secs],
            )  # noqa: E501
        away = [x for x in secs if self.desk.away(x)]
        if away:
            m.addAction(
                "Send its sections home",
                lambda: [self.op({"op": "home", "section": x}) for x in away],
            )  # noqa: E501

    def menu(self) -> QtWidgets.QMenu:
        """A menu in the desk's scheme (its own style sheet: a window-wide one would restyle
        every widget in every panel)."""
        m = QtWidgets.QMenu(self)
        look = self.desk.look
        m.setStyleSheet(D.app_qss(self.desk.theme["scheme"], look["density"], self.base_px))
        return m

    def options_menu(self, sid: str, at: QtCore.QPoint) -> None:
        self.build_options(sid).exec(at)

    def build_options(self, sid: str) -> QtWidgets.QMenu:
        """The ⋯ menu: text size, then each section's own options, then attention and what any
        panel offers."""
        s = self.desk.surface(sid)
        m = self.menu()
        row = QtWidgets.QWidget()
        h = QtWidgets.QHBoxLayout(row)
        h.setContentsMargins(D.space(2), D.space(0), D.space(2), D.space(0))
        h.addWidget(QtWidgets.QLabel("Text size"))
        value = QtWidgets.QLabel()
        value.setObjectName("mpanel-text-size")
        value.setMinimumWidth(row.fontMetrics().horizontalAdvance("000%") + 8)
        value.setAlignment(Qt.AlignmentFlag.AlignCenter)

        def show() -> None:
            value.setText(f"{round(self.desk.font(sid) * 100)}%")

        def step(n: int) -> None:
            self.op(
                self.desk.font_step(sid, n) if n else {"op": "font", "surface": sid, "scale": 1}
            )
            show()

        for text, n in (("−", -1), (None, 0), ("+", 1), ("reset", 0)):
            if text is None:
                h.addWidget(value)
                continue
            b = QtWidgets.QPushButton(text)
            b.setFocusPolicy(Qt.FocusPolicy.TabFocus)
            b.clicked.connect(lambda _=False, n=n: step(n))
            h.addWidget(b)
        show()
        wa = QtWidgets.QWidgetAction(m)
        wa.setDefaultWidget(row)
        m.addAction(wa)
        secs = s.sections()
        for sec in secs:
            if sec in self.extras:
                m.addSeparator()
                if len(secs) > 1:  # say whose options follow
                    head = m.addAction(self.desk.sections[sec].title)
                    head.setEnabled(False)
                    f = QtGui.QFont(m.font())
                    f.setBold(True)
                    head.setFont(f)
                self.extras[sec](m)
        m.addSeparator()
        m.addAction(self._attention_row(m, sid))
        m.addSeparator()
        self._section_actions(m, secs)
        if id_closable(self, sid):
            m.addAction("Hide it", lambda: self.op({"op": "hide", "surface": sid}))
        return m

    def _attention_row(self, m: QtWidgets.QMenu, sid: str) -> QtWidgets.QWidgetAction:
        """Attention: auto / low / medium / high (the person's layer; auto lets the guide and the
        covered-panel rule decide)."""
        row = QtWidgets.QWidget()
        h = QtWidgets.QHBoxLayout(row)
        half = D.space(0) // 2
        h.setContentsMargins(D.space(2), half, D.space(2), D.space(0))
        h.addWidget(QtWidgets.QLabel("Attention"))
        group = QtWidgets.QButtonGroup(row)
        now = self.desk.surface(sid).attention
        for level in ("auto", *ATTENTION):
            b = QtWidgets.QPushButton(level)
            b.setObjectName(f"mpanel-attention-{level}")
            b.setCheckable(True)
            b.setChecked(level == now)
            group.addButton(b)
            b.clicked.connect(
                lambda _=False, lv=level: self.op({"op": "attention", "surface": sid, "level": lv})
            )
            h.addWidget(b)
        wa = QtWidgets.QWidgetAction(m)
        wa.setDefaultWidget(row)
        return wa

    def look_menus(self, m: QtWidgets.QMenu) -> None:
        """Density and Motion (the look) and Scheme and Tone (the theme) for the whole desk, as
        checkable submenus."""
        for name, key in (
            ("Density", "density"),
            ("Motion", "motion"),
            ("Scheme", "scheme"),
            ("Tone", "tone"),
        ):
            sub = m.addMenu(name)
            group = QtGui.QActionGroup(sub)
            values, now = (LOOK, self.desk.look) if key in LOOK else (THEME, self.desk.theme)
            for v in values[key]:
                a = sub.addAction(v, lambda k=key, v=v: self.op({"op": k, "value": v}))
                a.setCheckable(True)
                a.setChecked(now[key] == v)
                group.addAction(a)

    def zoom_actions(self, m: QtWidgets.QMenu) -> None:
        """Zoom out, in, 100% and fit, with their keys (the host binds the keys)."""
        m.addAction("Zoom the desk out\tCtrl+Shift+−", self.zoom_out)
        m.addAction("Zoom the desk in\tCtrl+Shift++", self.zoom_in)
        m.addAction("Desk at 100%\tCtrl+Shift+0", self.zoom_home)
        m.addAction("Fit every panel in view\tCtrl+Shift+9", self.fit)

    def bind_keys(self, window: QtWidgets.QWidget) -> list[QtGui.QShortcut]:
        """Ctrl+Shift+− / + / 0 / 9 in ``window``: zoom out, in, 100%, fit."""
        out = []
        for keys, fn in (
            ("Ctrl+Shift+-", self.zoom_out),
            ("Ctrl+Shift+=", self.zoom_in),
            ("Ctrl+Shift++", self.zoom_in),
            ("Ctrl+Shift+0", self.zoom_home),
            ("Ctrl+Shift+9", self.fit),
        ):
            sc = QtGui.QShortcut(QtGui.QKeySequence(keys), window)
            sc.setContext(Qt.ShortcutContext.WindowShortcut)
            sc.activated.connect(fn)
            out.append(sc)
        return out


class SurfaceHandle(QtCore.QObject):
    """A surface seen as a dock was: ``show``, ``hide``, ``raise_``, ``isHidden``, its title.
    Every call is an op on the desk, so the layout is kept and logged as any other change."""

    visibilityChanged = Signal(bool)  # noqa: N815 - the QDockWidget name
    windowTitleChanged = Signal(str)  # noqa: N815 - the QDockWidget name

    def __init__(self, dv: MPanels, surface: str) -> None:
        super().__init__(dv)
        self.desk_view, self.id = dv, surface
        dv.shown_changed.connect(self._shown)

    def _shown(self, sid: str, on: bool) -> None:
        if sid == self.id:
            self.visibilityChanged.emit(on)

    def objectName(self) -> str:  # noqa: N802 - the QDockWidget name
        return f"{self.id}-panel"

    def widget(self) -> QtWidgets.QWidget:
        return self.desk_view.frames[self.id].content

    def panel(self) -> Panel:
        return self.desk_view.panel(self.id)

    def windowTitle(self) -> str:  # noqa: N802 - the QDockWidget name
        return self.desk_view.titles.get(self.id, self.desk_view.desk.surface(self.id).title)

    def setWindowTitle(self, text: str) -> None:  # noqa: N802 - the QDockWidget name
        if text != self.windowTitle():
            self.desk_view.set_title(self.id, text)

    def isHidden(self) -> bool:  # noqa: N802 - the QDockWidget name
        return not self.desk_view.desk.surface(self.id).shown

    def isVisible(self) -> bool:  # noqa: N802 - the QDockWidget name
        return self.panel().isVisible()

    def isVisibleTo(self, ancestor: QtWidgets.QWidget) -> bool:  # noqa: N802 - the Qt name
        return self.panel().isVisibleTo(ancestor)

    def isFloating(self) -> bool:  # noqa: N802 - the QDockWidget name
        return self.desk_view.desk.surface(self.id).placement != "docked"

    def setVisible(self, on: bool) -> None:  # noqa: N802 - the QDockWidget name
        if on != (not self.isHidden()):
            self.desk_view.op({"op": "show" if on else "hide", "surface": self.id})
        elif on and self.id in self.desk_view.held:  # shown, but folded away: asked for again
            self.desk_view.op({"op": "raise", "surface": self.id}, quiet=True)

    def show(self) -> None:
        self.setVisible(True)

    def hide(self) -> None:
        self.setVisible(False)

    def close(self) -> bool:
        self.hide()
        return True

    def raise_(self) -> None:
        self.desk_view.op({"op": "raise", "surface": self.id}, quiet=True)


class _Square(QtWidgets.QPushButton):
    """A button of one character, as wide as it is high: a style's least width is for words."""

    def sizeHint(self) -> QtCore.QSize:  # noqa: N802 - Qt override
        high = super().sizeHint().height()
        return QtCore.QSize(high, high)

    minimumSizeHint = sizeHint  # noqa: N815 - Qt override


class TextControls(QtWidgets.QWidget):
    """− 100% +: the size of all text around the graph (the desk's ``text``)."""

    def __init__(self, dv: MPanels, parent: QtWidgets.QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("mpanel-text")
        self.dv = dv
        h = QtWidgets.QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(D.space(0))
        self.smaller, self.level, self.larger = _Square("−"), QtWidgets.QPushButton(), _Square("+")
        for b, tip, step in (
            (self.smaller, "All text smaller", lambda: dv.desk.text_step(-1)),
            (self.level, "The usual size", lambda: {"op": "text", "scale": 1}),
            (self.larger, "All text larger", lambda: dv.desk.text_step(1)),
        ):
            b.setToolTip(tip)
            b.setAccessibleName(tip)
            b.setFocusPolicy(Qt.FocusPolicy.TabFocus)
            b.clicked.connect(lambda _=False, step=step: dv.op(step(), animate=False))
            h.addWidget(b)
        h.addStretch(1)
        dv.look_changed.connect(self._show)
        self._show()

    def _show(self) -> None:
        self.level.setText(f"{round(self.dv.desk.text * 100)}%")


class ZoomControls(QtWidgets.QWidget):
    """− 100% + Fit all, for a host's bar: the desk's zoom at a glance."""

    def __init__(self, dv: MPanels, parent: QtWidgets.QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("mpanel-zoom")
        self.dv = dv
        h = QtWidgets.QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(D.space(0))
        self.out_b = _Square("−")
        self.out_b.setToolTip("Zoom the desk out (Ctrl+Shift+−; Ctrl+Shift+wheel anywhere)")
        self.level = QtWidgets.QPushButton("100%")
        self.level.setToolTip("The desk at 100%, home in view (Ctrl+Shift+0)")
        self.in_b = _Square("+")
        self.in_b.setToolTip("Zoom the desk in (Ctrl+Shift++)")
        self.fit_b = QtWidgets.QPushButton("Fit all")
        self.fit_b.setToolTip("Every panel in view (Ctrl+Shift+9; double-click the empty desk)")
        for b, fn in (
            (self.out_b, dv.zoom_out),
            (self.level, dv.zoom_home),
            (self.in_b, dv.zoom_in),
            (self.fit_b, dv.fit),
        ):
            b.setFocusPolicy(Qt.FocusPolicy.TabFocus)
            b.clicked.connect(lambda _=False, fn=fn: fn())
            h.addWidget(b)
        self.setProperty("bar-font", True)  # in a bar: its text, not a size of its own
        policy = QtWidgets.QSizePolicy.Policy
        self.setSizePolicy(policy.Fixed, policy.Preferred)  # no wider than its buttons
        dv.changed.connect(self._show)
        self._show()

    def _show(self) -> None:
        self.level.setText(f"{round(self.dv.desk.view['zoom'] * 100)}%")


__all__ = ["MPanels", "Panel", "SectionFrame", "SurfaceHandle", "ZoomControls", "MIME"]
