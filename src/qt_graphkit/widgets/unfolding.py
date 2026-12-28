"""Unfolding cards (D68): an MWidget card (D63) drawn the unfolding way, from the core's rules
(``graphkit_core.mwidget.unfolding``).

``MWidgets.make_card(id, window, body=UnfoldingBody)`` builds one. Its items are drawn by
``widget_for``: a two-ended switch with the **road not taken** lifted (the end not chosen in amber
and bold, its line in a framed box below, with a pointer up to it), radios with a line of detail
under each (the default first), segments, checkboxes, sliders; an item that does not apply now is
greyed. Items stand under their **section strips**. A slider with the ``pace`` look is the
**Revelation Pace** section: its value and ``…`` in the section's bar, then − / the slider at the
full width / +, each press ×0.8 or ×1.2 to the nearest 5 ms; ``…`` rolls out the card's **next
level** (the items with level 3: Tuning's fine tuning) and back.

With ``cursor_rows`` (Tuning), the choices have a **row cursor**: one row unfolded and ready to
change, the rest folded to one line ("Nodes: slide"); a click puts the cursor on a row; Up and
Down move it, Left and Right change its value.

The title is a **grip** (the owner, 2026-12-18): hold it and pull into the card's corner and it
shrinks (to 0.8×, then halts); pull it away and it grows (to 2.25×); pull further and it tears
free and follows the pointer; let go near another corner and it lands there (one card per
corner: the one there goes to rest), over the status bar and it goes to rest, anywhere else it
springs back. − shrinks a level, + unfolds one, × puts it to rest. Every card is drawn at 1.5×
by default (greedy), and keeps its own size. Each widget a person might pick for a quick note
carries a ``field`` property (the item's key, ``§`` and a section's name for a strip).
"""

from __future__ import annotations

from collections.abc import Callable

from graphkit_core.components import words as W
from graphkit_core.mwidget import Item, placing
from graphkit_core.mwidget import design as D
from graphkit_core.mwidget import unfolding as U

from qt_graphkit._qt import Qt, QtCore, QtGui, QtWidgets, Signal
from qt_graphkit.widgets.arranger import soon
from qt_graphkit.widgets.card import OwnUnfolding
from qt_graphkit.widgets.channel import CONTROL
from qt_graphkit.widgets.look import follow, scheme_at, text_k, wear_icon
from qt_graphkit.widgets.mwidget import CORNERS, MWidgetCardBody, MWidgets, SpecCard, _quietly
from qt_graphkit.widgets.overlays import window_room

SHARES = {**CORNERS, "bottom-right": (1.0, 1.0)}
NAMED = "named"  # an item's look: the host's part with the item's label before it
_DIRECT = Qt.FindChildOption.FindDirectChildrenOnly
CARD_PT = 10  # points: a card's text before its zoom, the same on every card
TYPE = 1.0  # the card's own type size, before its zoom
CELL = (10, 20)  # px: a wide character and a line of a card's text at 1x, for its least size


def strip_style(z: float, scheme: str) -> str:
    """The label over a card's items, the same on every card (the talk panel's too): strong, at
    the left edge, with space above it and nothing behind it (D79)."""
    s0, s1 = max(1, round(D.space(0) * z)), round(D.space(1) * z)
    return (
        f"QLabel#strip {{ background: transparent; color: {D.colour(scheme, 'title')};"
        f" font-weight: bold; padding: {s1}px 0 {s0}px 0; }}"
    )


def zoom_style(z: float, type_k: float = 1.0, scheme: str = "dark") -> str:
    """A card's own sheet: every size in it scaled by its zoom (and its type by ``type_k``)."""

    def px(n: float) -> int:
        return max(1, round(n * z * type_k))

    c = D.COLOURS[D.scheme_of(scheme)]
    blue, quiet, thick = c["accent"], c["text-dim"], D.BORDER["thick"]
    rt = D.radius("tiny", z * type_k)
    glow = D.rgba(blue, 40)
    return f"""
{D.controls_qss(scheme, "", z * type_k)}
{D.popup_qss(scheme)}
QWidget {{ font-size: {px(CARD_PT)}pt; }}
QLabel#grip {{ font-size: {px(11)}pt; font-weight: bold; padding-right: {px(4)}px; }}
QLabel#dots {{ font-size: {px(8)}pt; color: {quiet}; }}
QLabel#detail {{ font-size: {px(8.5)}pt; color: {quiet}; padding-left: {px(20)}px;
    padding-bottom: {px(2)}px; }}
QLabel#detail:disabled {{ color: {c["faded"]}; }}
QLabel#explain {{ font-size: {px(9)}pt; border-left: {px(3)}px solid {blue};
    border-radius: {rt}px; padding: {px(3)}px {px(7)}px; background: {glow}; }}
QRadioButton#end {{ color: {quiet}; }}
QRadioButton#end[other="true"] {{ color: {c["accent-text"]}; font-weight: bold; }}
{strip_style(z * type_k, scheme)}
QLabel#row {{ padding: {px(2)}px {px(7)}px; }}
QLabel#row:hover {{ background: {c["hover"]}; border-radius: {rt}px; }}
QFrame#cursorrow {{ border-left: {px(3)}px solid {blue}; border-radius: {rt}px;
    background: {c["accent-soft"]}; }}
QLabel#rowtitle {{ font-weight: bold; }}
QLabel#here {{ color: {c["accent-text"]}; font-weight: bold; }}
QLabel#pacetitle {{ color: {c["title"]}; font-weight: bold; }}
QLabel#name {{ color: {c["text"]}; }}
QLabel#name:disabled {{ color: {c["faded"]}; }}
QPushButton#seg {{ padding: {px(2)}px {px(9)}px; }}
QToolButton {{ min-width: {px(16)}px; min-height: {px(16)}px; padding: {px(1)}px {px(3)}px;
    background: transparent; border: none; border-radius: {rt}px; color: {quiet}; }}
QToolButton:hover {{ background: {c["hover"]}; color: {c["title"]}; }}
QToolButton:checked {{ background: {c["accent-soft"]}; color: {c["accent-text"]}; }}
QToolButton:disabled {{ color: {c["faded"]}; }}
[picked="true"] {{ border: {thick}px dashed {blue}; border-radius: {D.radius("small")}px; }}
"""


# ---- the editors, by ``widget_for`` ----------------------------------------------------------


class Ends(QtWidgets.QWidget):
    """The two-ended switch, and a pointer drawn from the line explaining the end not chosen up
    to that end (the owner: the line describes the path not taken - point at it)."""

    def __init__(self, item: Item, value, put: Callable[[int], None]) -> None:
        super().__init__()
        col = QtWidgets.QVBoxLayout(self)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(D.space(0))
        row = QtWidgets.QHBoxLayout()
        self.group = QtWidgets.QButtonGroup(self)
        now = item.choices.index(U.chosen(item, value))
        labels = item.labels or item.choices
        self.ends: list[QtWidgets.QRadioButton] = []
        for i, label in enumerate(labels):
            r = QtWidgets.QRadioButton(label)
            r.setObjectName("end")
            if i == 1:
                r.setLayoutDirection(Qt.LayoutDirection.RightToLeft)  # its dot at the far right
            r.setChecked(i == now)
            r.setProperty("other", i != now)  # the end not chosen: lifted
            self.group.addButton(r, i)
            r.toggled.connect(lambda on, i=i: on and put(i))
            row.addWidget(r)
            self.ends.append(r)
            if i == 0:
                row.addSpacing(40)
                row.addStretch(1)
        col.addLayout(row)
        self.label: QtWidgets.QLabel | None = None
        other = U.explain_other(item, value)
        self.side = 0
        if other is None:
            return
        text, self.side = other
        self.label = QtWidgets.QLabel(text)
        self.label.setObjectName("explain")
        self.label.setWordWrap(True)
        line = QtWidgets.QHBoxLayout()
        line.setContentsMargins(0, 0, 0, 0)
        if self.side == 1:
            line.addStretch(1)
            line.addWidget(self.label, 5)
            line.addSpacing(20)  # room for the pointer's elbow
        else:
            line.addSpacing(20)
            line.addWidget(self.label, 5)
            line.addStretch(1)
        col.addLayout(line)

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt override
        super().paintEvent(event)
        if self.label is None:
            return
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        blue = QtGui.QColor(D.colour(scheme_at(), "accent"))
        p.setPen(QtGui.QPen(blue, 1.4))
        lab = self.label.geometry()
        dot = self.ends[self.side].geometry()
        x = dot.right() - 7 if self.side == 1 else dot.left() + 7  # under the other end's dot
        y = lab.center().y()
        edge = lab.right() + 4 if self.side == 1 else lab.left() - 4
        top = dot.bottom() + 2
        P = QtCore.QPointF
        p.drawPolyline([P(edge, y), P(x, y), P(x, top)])
        p.setBrush(blue)
        p.drawPolygon(QtGui.QPolygonF([P(x, top - 1), P(x - 4, top + 6), P(x + 4, top + 6)]))
        p.end()


def radios(item: Item, value, put: Callable[[int], None]) -> QtWidgets.QWidget:
    """A radio for each choice, the default first; with its line of detail under it if any."""
    box = QtWidgets.QWidget()
    now = item.choices.index(U.chosen(item, value))
    long = bool(item.details) or sum(len(c) for c in item.choices) > 26
    lay: QtWidgets.QBoxLayout = QtWidgets.QVBoxLayout(box) if long else QtWidgets.QHBoxLayout(box)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(1 if long else D.space(2))
    group = QtWidgets.QButtonGroup(box)
    for i in U.ordered(item):
        r = QtWidgets.QRadioButton(item.choices[i])
        r.setChecked(i == now)
        group.addButton(r, i)
        r.toggled.connect(lambda on, i=i: on and put(i))
        lay.addWidget(r)
        if item.details:
            d = QtWidgets.QLabel(item.details[i])
            d.setObjectName("detail")
            d.setWordWrap(True)
            lay.addWidget(d)
    if not long:
        lay.addStretch(1)
    box.group = group  # type: ignore[attr-defined]
    return box


def segments(item: Item, value, put: Callable[[int], None]) -> QtWidgets.QWidget:
    box = QtWidgets.QWidget()
    lay = QtWidgets.QHBoxLayout(box)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(0)
    group = QtWidgets.QButtonGroup(box)
    now = item.choices.index(U.chosen(item, value))
    for i, c in enumerate(item.choices):
        b = QtWidgets.QPushButton(c)
        b.setObjectName("seg")
        b.setCheckable(True)
        b.setChecked(i == now)
        group.addButton(b, i)
        b.clicked.connect(lambda _=False, i=i: put(i))
        lay.addWidget(b)
    return box


def slider(item: Item, value, put: Callable[[float], None]) -> QtWidgets.QWidget:
    box = QtWidgets.QWidget()
    line = QtWidgets.QHBoxLayout(box)
    line.setContentsMargins(0, 0, 0, 0)
    s = QtWidgets.QSlider(Qt.Orientation.Horizontal)
    steps = max(round((item.hi - item.lo) / item.step), 1)
    s.setRange(0, steps)
    now = float(item.default if value is None else value)
    s.setValue(round((now - item.lo) / item.step))
    said = QtWidgets.QLabel(f"{now:g}{item.unit}")
    said.setMinimumWidth(said.fontMetrics().horizontalAdvance("0000 ms"))

    def moved(i: int) -> None:
        v = round(item.lo + i * item.step, 6)
        said.setText(f"{v:g}{item.unit}")
        put(v)

    s.valueChanged.connect(moved)
    line.addWidget(s, 1)
    line.addWidget(said)
    box.slider = s  # type: ignore[attr-defined]
    return box


def editor(item: Item, value, put: Callable[[object], None]) -> QtWidgets.QWidget:
    """The widget for an item, as ``widget_for`` says (not for parts, actions or the pace)."""
    how = U.widget_for(item)
    if how == "ends" and len(item.choices) == 2:
        return Ends(item, value, put)
    if how == "checkbox":
        w = QtWidgets.QCheckBox(item.label)
        w.setChecked(bool(item.default if value is None else value))
        w.toggled.connect(put)
        return w
    if how == "segments":
        return segments(item, value, put)
    if how in ("radios", "ends"):
        return radios(item, value, put)
    if how == "dropdown":
        combo = QtWidgets.QComboBox()
        order = U.ordered(item)
        combo.addItems([item.choices[i] for i in order])
        combo.setCurrentIndex(order.index(item.choices.index(U.chosen(item, value))))
        combo.activated.connect(lambda k: put(order[k]))
        return combo
    return slider(item, value, put)


class Scroll(QtWidgets.QScrollArea):
    """A card's rows: as tall as they want, scrolled only when the window has less room."""

    def __init__(self) -> None:
        super().__init__()
        self.setWidgetResizable(True)
        self.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        inner = QtWidgets.QWidget()
        inner.setObjectName("rows")
        self.setWidget(inner)
        self.viewport().setAutoFillBackground(False)
        inner.setAutoFillBackground(False)

    def sizeHint(self) -> QtCore.QSize:  # noqa: N802 - Qt override
        inner = self.widget().sizeHint()
        bar = self.verticalScrollBar().sizeHint().width()
        return QtCore.QSize(inner.width() + bar, inner.height())

    def minimumSizeHint(self) -> QtCore.QSize:  # noqa: N802 - Qt override
        return QtCore.QSize(self.widget().minimumSizeHint().width(), 60)


class Grip(QtWidgets.QLabel):
    """A card's title, to hold: pull into the corner to shrink, away to grow, further to tear it
    free."""

    def __init__(self, body: UnfoldingBody, title: str) -> None:
        super().__init__(title)
        self.body = body
        self.setObjectName("grip")
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.setToolTip(
            "Hold and pull: into the corner shrinks, away grows; pull further and it tears free - "
            "drop it near another corner, or on the status bar to put it away"
        )

    def mousePressEvent(self, e) -> None:  # noqa: N802 - Qt override
        if e.button() == Qt.MouseButton.LeftButton:
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            self.body.grab_start(e.globalPosition())

    def mouseMoveEvent(self, e) -> None:  # noqa: N802 - Qt override
        self.body.grab_move(e.globalPosition())

    def mouseReleaseEvent(self, e) -> None:  # noqa: N802 - Qt override
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.body.grab_end(e.globalPosition())


class Name(QtWidgets.QLabel):
    """A setting's name, left of its value; a click on it ticks its box."""

    def __init__(self, text: str, box: QtWidgets.QCheckBox | None = None) -> None:
        super().__init__(text)
        self.setObjectName("name")
        self.box = box
        self.setBuddy(box) if box is not None else None

    def mouseReleaseEvent(self, e) -> None:  # noqa: N802 - Qt override
        if self.box is not None and self.rect().contains(e.position().toPoint()):
            self.box.click()


class Row(QtWidgets.QLabel):
    """A folded row: one line; a click puts the cursor on it."""

    def __init__(self, text: str, on_click: Callable[[], None]) -> None:
        super().__init__(text)
        self.setObjectName("row")
        self.on_click = on_click
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def mousePressEvent(self, e) -> None:  # noqa: N802 - Qt override
        self.on_click()


# ---- the card's body -------------------------------------------------------------------------


class UnfoldingBody(OwnUnfolding, MWidgetCardBody):
    """An MWidget card's open body, unfolding (see the module's text)."""

    level_changed = Signal()
    did = Signal(str, object)  # the person changed its level, zoom or corner: the verb, to what
    cursor_rows = False  # one row unfolded at a time (Tuning)
    kind = "unfolding card"
    type_k = TYPE

    def __init__(self, mw: MWidgets, mwidget: str, window: QtWidgets.QWidget) -> None:
        self._ready = False
        super().__init__(mw, mwidget, window)
        spec = mw.specs[mwidget]
        self.setProperty("mwidget", mwidget)
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        u = self.own = U.Unfolded.read(mw.store, mwidget)
        self.zoom, self.level, self.corner = u.zoom, u.level, u.corner or spec.place
        self.share = SHARES.get(self.corner, (1.0, 1.0))
        self.grab: dict | None = None
        self.biggest = placing.Largest()  # it has been at this zoom: no jumps
        self._text_k = text_k()
        outer = self.layout()
        head = outer.itemAt(0).layout()
        self.title.hide()
        self.grip = Grip(self, spec.title)
        head.insertWidget(0, self.grip)
        self.dots = QtWidgets.QLabel()
        self.dots.setObjectName("dots")
        head.insertWidget(1, self.dots)
        self.buttons: dict[str, QtWidgets.QToolButton] = {}
        for key, text, tip, do in (
            ("less", "−", "Shrink one level", self.less),
            ("more", "+", "Unfold one level", self.more),
            ("away", "×", "Put it to rest", self.put_away),
        ):
            b = QtWidgets.QToolButton()
            b.setText(text)
            wear_icon(b)
            b.setToolTip(tip)
            b.setAutoRaise(True)
            b.clicked.connect(lambda _=False, do=do: do())
            head.addWidget(b)
            b.setProperty(CONTROL, {"less": "shrink", "away": "close"}.get(key, ""))
            self.buttons[key] = b
        self.scroll = Scroll()  # taller than the window: the rows keep their size and scroll
        self.body = QtWidgets.QVBoxLayout(self.scroll.widget())
        self.body.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(self.scroll, 1)
        self._ready = True
        mw.value_changed.connect(self._value_changed)
        self.rebuild()
        self._scheme = follow(self, self._drawn)

    # ---- levels
    @property
    def top(self) -> int:
        return U.top_level(self.mw.specs[self.id])

    def levels(self) -> tuple[int, int]:
        """Its lowest and highest level when open."""
        return U.OPEN_LEVEL, self.top

    def set_level(self, level: int, keep: bool = True) -> None:
        """``keep``: the person asked for it."""
        self.level = max(U.OPEN_LEVEL, min(level, self.top))
        self.biggest.again()
        if keep:
            self._keep(level=self.level)
        self.rebuild()
        self.level_changed.emit()
        if keep:
            self.did.emit(W.SHOW, self.level)

    def more(self) -> None:
        self.set_level(self.level + 1)

    def less(self) -> None:
        if self.level > U.OPEN_LEVEL:
            self.set_level(self.level - 1)
        else:
            self.put_away()

    def put_away(self) -> None:
        """To rest: the card's label only (unpinned)."""
        self.pin.setChecked(False)
        card = self.mw.cards.get(self.id)
        if card is not None:
            card.rest()

    def _kept_in(self):
        return self.mw.store, self.id

    def back_to_own(self) -> None:
        self._stand(self.own.corner or self.mw.specs[self.id].place)
        self.zoom = self.own.zoom
        self.set_level(self.own.level, keep=False)  # draws it again, its size worked out anew

    # ---- what it shows
    def name_of(self, key: str) -> str:
        return U.chosen(self.mw.specs[self.id].item(key), self.mw.value(self.id, key))

    def applies(self, item: Item) -> bool:
        spec = self.mw.specs[self.id]
        return U.applies(item, lambda k: self.name_of(k) if k in spec.keys else "")

    def rows(self) -> list[str]:
        """The rows the cursor moves over: the choices shown now."""
        return [
            i.key
            for i in self.items()
            if i.kind == "choice" and U.widget_for(i) not in ("pace",) and i.level <= self.level
        ]

    def cursor(self) -> str:
        rows = self.rows()
        kept = self.mw.store.value(self.id, "card.cursor")
        return kept if kept in rows else (rows[0] if rows else "")

    def put_cursor(self, key: str) -> None:
        self.mw.store.set_value(self.id, "card.cursor", key)
        self.mw.store.save()
        self.setFocus()
        self.rebuild()

    def items(self) -> list[Item]:
        """The items shown, in the person's order (their own layer and the rules')."""
        return [p.item for p in self.mw.arranged()[self.id] if not p.hidden]

    def rebuild(self) -> None:
        if not getattr(self, "_ready", False):
            return
        while self.body.count():
            it = self.body.takeAt(0)
            w = it.widget()
            if w is None:
                continue
            w.hide()
            parts = [w, *w.findChildren(QtWidgets.QWidget)]
            for x in parts:
                if x in self.mw.parts.values():
                    x.setParent(None)  # the host's part: kept alive by the host
            w.setParent(None)  # gone from the card at once, deleted when the click is over
            if w not in self.mw.parts.values():
                w.deleteLater()
        self.shown = {}
        level = self.level
        self.dots.setText("".join("●" if n <= level else "○" for n in range(1, self.top + 1)))
        self.dots.setToolTip(f"level {level} of {self.top}")
        self.buttons["more"].setEnabled(level < self.top)
        items = [i for i in self.items() if i.level <= level]
        for section, group in U.sections(items).items():
            pace = [i for i in group if U.widget_for(i) == "pace"]
            rest = [i for i in group if i not in pace]
            if rest:
                self.body.addWidget(self._strip(section or "Options"))
                self._group(rest)
            for i in pace:
                self.body.addWidget(self._pace(i))
        self._dress(scheme_at())
        lay = self.layout()
        m = round(8 * self.zoom)
        lay.setContentsMargins(m, round(5 * self.zoom), m, m)
        lay.setSpacing(round(5 * self.zoom))
        side = round(D.space(2) * self.zoom * self.type_now)
        for b in (self.edit_button, *self.buttons.values()):
            b.setIconSize(QtCore.QSize(side, side))
        for i in range(self.body.count()):
            w = self.body.itemAt(i).widget()
            if w is not None:
                w.show()
                for x in w.findChildren(QtWidgets.QWidget, options=_DIRECT):
                    x.show()
        if self.isVisible():
            self.place()
        self._mark()

    def _group(self, items: list[Item]) -> None:
        tries: list[Item] = []
        kids = QtWidgets.QWidget()  # what belongs to the label above: stepped in under it
        kids.setObjectName("kids")
        grid = QtWidgets.QGridLayout(kids)
        step = round(D.STEP * self.zoom)
        grid.setContentsMargins(step, 0, step, 0)  # both sides: symmetric under the label
        grid.setHorizontalSpacing(round(D.space(2) * self.zoom))
        grid.setVerticalSpacing(round(D.space(1) * self.zoom * 0.75))
        grid.setColumnStretch(1, 1)
        cur = self.cursor() if self.cursor_rows else ""
        for item in items:
            if item.kind in ("action", "status") and item.key in ("back", "try", "here"):
                tries.append(item)
                continue
            w = self._row(item, cur)
            if w is not None:
                w.setProperty("field", item.key)
                at = grid.rowCount()
                name = self._name(item, w)
                if name is None:
                    grid.addWidget(w, at, 0, 1, 2)
                else:
                    grid.addWidget(name, at, 0)
                    grid.addWidget(w, at, 1)
                self.shown[f"{self.id}/{item.key}"] = w
        if tries:
            grid.addWidget(self._tries(tries), grid.rowCount(), 0, 1, 2)
        self.body.addWidget(kids)

    def _name(self, item: Item, value: QtWidgets.QWidget) -> Name | None:
        """The name on the left of a value, for the settings that stand in one row; the values of
        a section stand in one column. None: the row says its own name."""
        if self.cursor_rows or item.kind in ("action", "status"):
            return None
        toggle = item.kind != "part" and U.widget_for(item) == "checkbox"
        if not toggle and item.look != NAMED:
            return None
        name = Name(item.label.rstrip(":"), value.findChild(QtWidgets.QCheckBox))
        name.setToolTip(item.tip)
        name.setEnabled(self.applies(item))
        action = self.mw.actions.get(f"{self.id}/{item.key}")
        if toggle and action is not None:
            self._greyed_with(name, item, action)
        return name

    def _greyed_with(self, w: QtWidgets.QWidget, item: Item, action: QtGui.QAction) -> None:
        """Grey ``w`` while the host's action is; its tip then is the action's, which can say
        why."""

        def follow() -> None:
            on = action.isEnabled()
            w.setEnabled(on and self.applies(item))
            w.setToolTip(item.tip if on else action.toolTip() or item.tip)

        action.changed.connect(follow)
        w.destroyed.connect(lambda *_: _quietly(action.changed.disconnect, follow))
        follow()

    def _fact(self, section: str) -> str:
        """What the host says about a section now ("4 nodes"), "" for nothing."""
        say = self.mw.facts.get(f"{self.id}/{section}")
        return say() if say is not None else ""

    def _strip(self, section: str) -> QtWidgets.QLabel:
        return self.strip(section, self._label(section, self._fact(section)))

    def showEvent(self, e) -> None:  # noqa: N802 - Qt override
        super().showEvent(e)
        self.refresh_facts()  # they may have changed while it was away

    def refresh_facts(self) -> None:
        for lab in self.findChildren(QtWidgets.QLabel, "strip"):
            section = str(lab.property("section") or "")
            lab.setText(self._label(section, self._fact(section)))

    def _label(self, text: str, fact: str = "") -> str:
        points = CARD_PT * self.zoom * self.type_now
        size = max(1, round(points * self.logicalDpiY() / 72))
        return D.label_html(text, fact, scheme_at(), size)

    def _dress(self, scheme: str) -> None:
        c = D.COLOURS[scheme]
        self.setStyleSheet(
            f"QFrame#mwidget-card {{ background: {c['surface']}; color: {c['text']};"
            f" border: {D.BORDER['thin']}px solid {c['border-strong']};"
            f" border-radius: {D.radius('large')}px; }}"
            + zoom_style(self.zoom, self.type_now, scheme)
        )

    @property
    def type_now(self) -> float:
        """Its type before its zoom: its own, by the size of all text around the graph."""
        return self.type_k * text_k()

    def _drawn(self, scheme: str) -> None:
        """The application changed its scheme or its text size: the sheet and the labels' own
        colours; another size needs its rows laid out again."""
        if self._text_k != text_k():
            self._text_k = text_k()
            self.biggest.again()
            self.rebuild()
            return
        self._dress(scheme)
        self.refresh_facts()

    def _row(self, item: Item, cur: str) -> QtWidgets.QWidget | None:
        key, ok = item.key, self.applies(item)
        ref = f"{self.id}/{key}"
        if item.kind in ("part", "status"):
            part = self.mw.parts.get(ref)
            if part is not None:
                part.setEnabled(ok)
                if item.look == NAMED and self.cursor_rows:
                    return self._named(item, part)
            return part
        if item.kind == "action":
            return self._action(item)
        value = self.mw.value(self.id, key)
        if item.kind == "choice" and item.look == NAMED:
            pick = segments(item, value, lambda v, k=key: self.mw.set_value(self.id, k, v))
            pick.setEnabled(ok)
            pick.setToolTip(item.tip)
            return self._named(item, pick) if self.cursor_rows else pick
        if self.cursor_rows and item.kind == "choice" and key != cur:
            row = Row(U.compact(item, value), lambda k=key: self.put_cursor(k))
            row.setEnabled(ok)
            row.setToolTip(item.tip)
            return row
        box = QtWidgets.QFrame()
        box.setObjectName("cursorrow" if self.cursor_rows and key == cur else "item")
        col = QtWidgets.QVBoxLayout(box)
        m = round(5 * self.zoom) if key == cur else 0
        col.setContentsMargins(m, m, m, m)
        col.setSpacing(2)
        if U.widget_for(item) not in ("ends", "checkbox"):
            head = QtWidgets.QLabel(item.label)
            head.setObjectName("rowtitle")
            head.setToolTip(item.tip)
            head.setEnabled(ok)
            col.addWidget(head)
        ed = editor(item, value, lambda v, k=key: self.mw.set_value(self.id, k, v))
        ed.setEnabled(ok)
        ed.setToolTip(item.tip)
        if isinstance(ed, QtWidgets.QCheckBox) and not self.cursor_rows:
            ed.setText("")  # its name stands on the left, in the names' column
            ed.setAccessibleName(item.label)
        if self.cursor_rows:
            for b in ed.findChildren(QtWidgets.QAbstractButton):
                b.setFocusPolicy(Qt.FocusPolicy.NoFocus)  # the arrows belong to the cursor
        col.addWidget(ed)
        action = self.mw.actions.get(ref)
        if isinstance(ed, QtWidgets.QCheckBox) and action is not None:
            self._follow(ed, action)
            self._greyed_with(ed, item, action)
        return box

    def _follow(self, box: QtWidgets.QCheckBox, action: QtGui.QAction) -> None:
        """A toggle the host offered: it shows what its action is, whoever changed that."""

        def follow() -> None:
            with QtCore.QSignalBlocker(box):
                box.setChecked(action.isChecked())
            card = self.mw.cards.get(self.id)
            if isinstance(card, SpecCard):
                card._say()

        action.changed.connect(follow)
        box.destroyed.connect(lambda *_: _quietly(action.changed.disconnect, follow))
        with QtCore.QSignalBlocker(box):
            box.setChecked(action.isChecked())

    def _named(self, item: Item, part: QtWidgets.QWidget) -> QtWidgets.QWidget:
        """The host's part, or a choice's buttons, with the item's label before it. The labels of
        choices are as wide as the widest of them, so their buttons stand in a column."""
        box = QtWidgets.QWidget()
        row = QtWidgets.QHBoxLayout(box)
        row.setContentsMargins(0, 0, 0, 0)
        name = QtWidgets.QLabel(item.label)
        name.setToolTip(item.tip)
        row.addWidget(name)
        if item.kind == "choice":
            name.setObjectName("rowtitle")
            name.ensurePolished()
            bold = QtGui.QFont(self.font())
            bold.setPointSizeF(CARD_PT * self.zoom * self.type_now)
            bold.setBold(True)
            named = [i.label for i in self.items() if i.kind == "choice" and i.look == NAMED]
            wide = max(QtGui.QFontMetrics(bold).horizontalAdvance(n) for n in named)
            name.setFixedWidth(wide + round(D.space(2) * self.zoom))
            row.addWidget(part)
            row.addStretch(1)
        else:
            row.addWidget(part, 1)
        part.show()
        return box

    def _action(self, item: Item) -> QtWidgets.QWidget:
        b = QtWidgets.QPushButton(item.label)
        b.setAutoDefault(False)
        b.setToolTip(item.tip)
        action = self.mw.actions.get(f"{self.id}/{item.key}")
        if action is None:
            b.setEnabled(False)
            b.setToolTip(f"{item.tip}\n(not offered here)".strip())
            return b

        def follow() -> None:
            b.setEnabled(action.isEnabled())

        follow()
        action.changed.connect(follow)
        b.destroyed.connect(lambda *_: _quietly(action.changed.disconnect, follow))
        b.clicked.connect(lambda _=False: action.trigger())
        return b

    def _tries(self, items: list[Item]) -> QtWidgets.QWidget:
        """Back, the focus now, Try a move: in one row."""
        box = QtWidgets.QWidget()
        box.setProperty("field", "try")
        row = QtWidgets.QHBoxLayout(box)
        row.setContentsMargins(round(6 * self.zoom), round(3 * self.zoom), 0, 0)
        for item in items:
            ref = f"{self.id}/{item.key}"
            if item.kind == "status":
                part = self.mw.parts.get(ref)
                if part is not None:
                    part.setObjectName("here")
                    row.addWidget(part, 1, Qt.AlignmentFlag.AlignCenter)
                    self.shown[ref] = part
                continue
            b = self._action(item)
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            if item.key == "try":
                b.setObjectName("try")
            row.addWidget(b)
            self.shown[ref] = b
        return box

    def _pace(self, item: Item) -> QtWidgets.QWidget:
        """The Revelation Pace: its bar (title, value, ``…`` for the next level), then the slider
        at the full width between − and +."""
        box = QtWidgets.QWidget()
        box.setProperty("field", item.key)
        col = QtWidgets.QVBoxLayout(box)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(3)
        bar = QtWidgets.QHBoxLayout()
        title = QtWidgets.QLabel(item.label)
        title.setObjectName("pacetitle")
        value = QtWidgets.QLabel()
        bar.addWidget(title)
        bar.addWidget(value)
        bar.addStretch(1)
        fine = QtWidgets.QToolButton()
        fine.setText("…")
        fine.setCheckable(True)
        fine.setChecked(self.level >= U.NEXT_LEVEL)
        fine.setEnabled(self.top >= U.NEXT_LEVEL)
        fine.setToolTip("Fine tuning: each step of a focus change")
        fine.clicked.connect(lambda on: self.set_level(U.NEXT_LEVEL if on else U.OPEN_LEVEL))
        bar.addWidget(fine)
        col.addLayout(bar)
        row = QtWidgets.QHBoxLayout()
        minus, plus = QtWidgets.QToolButton(), QtWidgets.QToolButton()
        minus.setText("−")
        plus.setText("+")
        s = QtWidgets.QSlider(Qt.Orientation.Horizontal)
        s.setRange(int(item.lo), int(item.hi))
        now = self.mw.value(self.id, item.key)
        s.setValue(int(float(item.default if now is None else now)))
        s.setSingleStep(int(item.step) or 1)

        def show(n: int) -> None:
            value.setText(f"{n:g}{item.unit}")

        def put(n: int) -> None:
            show(n)
            self.mw.set_value(self.id, item.key, n)

        show(s.value())
        s.valueChanged.connect(put)
        minus.clicked.connect(lambda: s.setValue(U.nudge(s.value(), False, item.lo, item.hi)))
        plus.clicked.connect(lambda: s.setValue(U.nudge(s.value(), True, item.lo, item.hi)))
        for b in (minus, plus):
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        row.addWidget(minus)
        row.addWidget(s, 1)
        row.addWidget(plus)
        col.addLayout(row)
        ok = self.applies(item)
        for w in (title, value, minus, s, plus):
            w.setEnabled(ok)  # greyed while animation is disabled; ``…`` stays
        box.slider, box.minus, box.plus, box.fine = s, minus, plus, fine  # type: ignore[attr-defined]
        self.shown[f"{self.id}/{item.key}"] = box
        return box

    @staticmethod
    def strip(text: str, said: str = "") -> QtWidgets.QLabel:
        """The label over what belongs to it; ``said``: with its fact, as ``label_html`` has it."""
        lab = QtWidgets.QLabel(said or text)
        lab.setObjectName("strip")
        lab.setProperty("section", text)
        lab.setProperty("field", "§" + text)
        return lab

    def _value_changed(self, mwidget: str, key: str, _value) -> None:
        if mwidget != self.id or key not in self.mw.specs[mwidget].keys:
            return
        spec = self.mw.specs[mwidget]
        needed = any(key == k for i in spec.items for k, _v in i.only_when)
        if needed or spec.item(key).kind == "choice":
            # the rows that depend on it, the road not taken, the folded rows' words: drawn
            # again after the click is over (a slider being dragged is left alone)
            soon(self, "rebuild", self.rebuild)

    def _mark(self) -> None:
        """Outline what a quick note has picked (``picked`` is set by whoever picks)."""
        for w in self.findChildren(QtWidgets.QWidget):
            if w.property("field") is not None:
                w.style().unpolish(w)
                w.style().polish(w)

    # ---- where it stands
    def place(self) -> None:
        if not getattr(self, "_ready", False):
            super().place()
            return
        self.layout().activate()
        k = self.zoom * text_k()
        (wide, _), _ = self.describes.pixels((CELL[0] * k, CELL[1] * k))
        hint, least = self.sizeHint(), (wide, CELL[1] * self.describes.least[1])
        room = window_room(self.parentWidget()).adjusted(12, 12, -12, -12)
        wanted = (hint.width(), hint.height())
        self.resize(*self.biggest.fit(wanted, least, (room.width(), room.height())))
        if self.grab and self.grab.get("torn"):
            return
        at = self.at_share(self.size())
        self.move(self.aside(QtCore.QRect(at, self.size())))

    def apply_zoom(self, z: float) -> None:
        self.zoom = z
        self.biggest.again()
        self.rebuild()

    # ---- the title is a grip
    def grab_start(self, gp: QtCore.QPointF) -> None:
        self.grab = {
            "g0": gp,
            "z0": self.zoom,
            "torn": False,
            "off": gp - QtCore.QPointF(self.mapToGlobal(QtCore.QPoint(0, 0))),
        }

    def grab_move(self, gp: QtCore.QPointF) -> None:
        g = self.grab
        if not g:
            return
        d = gp - g["g0"]
        if not g["torn"]:
            pl = U.pull(self.corner, d.x(), d.y(), g["z0"])
            if not pl.torn:
                if pl.zoom != self.zoom:
                    self.apply_zoom(pl.zoom)
                return
            g["torn"] = True
            self.did.emit(W.STAND, W.FLOATING)
            self.apply_zoom(g["z0"])  # torn free: back to its own size as it comes away
            self.raise_()
        self.move(self.parentWidget().mapFromGlobal((gp - g["off"]).toPoint()))

    def grab_end(self, gp: QtCore.QPointF) -> None:
        g, self.grab = self.grab, None
        if not g:
            return
        if not g["torn"]:
            self._keep(zoom=self.zoom)
            self.did.emit(W.ZOOM_TO, self.zoom)
            return
        window = self.parentWidget()
        room = window_room(window)
        c = self.geometry().center() - room.topLeft()
        bar = window.statusBar() if isinstance(window, QtWidgets.QMainWindow) else None
        over_bar = (
            bar is not None
            and bar.isVisible()
            and bar.rect().contains(bar.mapFromGlobal(gp.toPoint()))
        )
        where = U.landing(c.x(), c.y(), room.width(), room.height(), over_bar, U.CORNERS)
        if where is None or where == U.HOME:
            self.did.emit(W.STAND, "")
        if where == U.HOME:
            self.place()
            self.put_away()
        elif where is None:
            self.place()  # springs back to its own corner
        else:
            self.land(where)

    def _others(self) -> dict[str, str]:
        """The other cards that are open, and the corners they stand in."""
        return {
            k: b.corner
            for k, b in self.mw.bodies.items()
            if isinstance(b, UnfoldingBody) and k != self.id and b.isVisible()
        }

    def standing_in(self, corner: str) -> QtCore.QObject | None:
        """The other card that is open in ``corner``."""
        there = next((k for k, c in self._others().items() if c == corner), None)
        return self.mw.cards.get(there) if there is not None else None

    def land(self, corner: str, keep: bool = True) -> None:
        """Stand in ``corner``; a card already there goes to rest. ``keep``: the person's."""
        there = self.standing_in(corner)
        if keep:
            place = self.mw.specs[self.id].place
            U.send_to(self.mw.store, self.id, corner, self._others(), place)
            self.own = U.Unfolded.read(self.mw.store, self.id)
        self._stand(corner)
        if there is not None:
            there.give_way(W.HAND if keep else W.RULE)
        card = self.mw.cards.get(self.id)
        if isinstance(card, SpecCard):
            card.place()
        self.place()
        if keep:
            self.did.emit(W.PLACE, corner)

    def home(self) -> str:
        return self.mw.specs[self.id].place

    def _stand(self, corner: str) -> None:
        self.corner = corner
        self.share = SHARES.get(corner, (1.0, 1.0))

    # ---- keys: the row cursor
    def keyPressEvent(self, event) -> None:  # noqa: N802 - Qt override
        if not self.cursor_rows:
            super().keyPressEvent(event)
            return
        k = event.key()
        if k in (Qt.Key.Key_Up, Qt.Key.Key_Down):
            step = -1 if k == Qt.Key.Key_Up else 1
            self.put_cursor(U.move_cursor(self.rows(), self.cursor(), step))
        elif k in (Qt.Key.Key_Left, Qt.Key.Key_Right):
            key = self.cursor()
            if not key:
                return
            item = self.mw.specs[self.id].item(key)
            if not self.applies(item):
                return
            order = list(range(len(item.choices))) if item.look == "ends" else U.ordered(item)
            now = item.choices.index(self.name_of(key))
            at = order.index(now) + (1 if k == Qt.Key.Key_Right else -1)
            new = order[max(0, min(len(order) - 1, at))]
            if new != now:
                self.mw.set_value(self.id, key, new)
        else:
            super().keyPressEvent(event)


class CursorBody(UnfoldingBody):
    """An unfolding body with the row cursor, a little wider and its type a size up (Tuning:
    the owner's note, "wider, bigger type")."""

    cursor_rows = True
    kind = "cursor card"
    type_k = 1.18


__all__ = ["CursorBody", "Ends", "UnfoldingBody", "editor", "zoom_style"]
