"""MWidgets in Qt (D63): bars drawn from graphkit-core's ``mwidget`` model, and the editor that
changes them in place.

The host keeps one ``MWidgets`` for its window. It hands in the specs, the person's ``Store`` (the
in-presentation layer), the shared ``Defaults`` (the presentation rules) and a check for
publishing authority, then **offers** the parts the items stand for, by ``<mwidget id>/<key>``:

- an ``action`` or ``toggle`` item: a ``QAction`` (its button follows the action: enabled,
  checkable, checked);
- a ``part`` or ``status`` item: a ``QWidget`` the host keeps up to date.

``bar(id)`` gives the bar to put in a slot of the window: a row (the bottom bar) or, when the
spec's ``direction`` is ``column``, a column (the strip down the graph's top right edge).
``menu_bar(id, bar)`` draws a ``menu``-shaped MWidget into the window's own ``QMenuBar``: its
items are the host's menus (offered as ``menu.menuAction()``) and commands. An item
whose part is not offered shows as a greyed button that says so. Right-click a bar, or call
``edit(id)``, for the editor (the bar's expanded state): move, hide, rename, send to another
bar; reset the person's own layout; publish it to the defaults, with authority.

A card that the host draws itself (the talk panel) is **followed**: ``follow(id, arrange)``
calls ``arrange`` with its items in order, each ``(key, label, hidden)``, now and after every
change; ``edit(id)`` is its editor too. A card's items stay in it. Its states (label, peek, open,
expanded) are an ``MWidgetCard``'s (``widgets.card``); ``card(id, card)`` keeps its pin as the
kept state (open or label) and shows it expanded while its editor is open.
"""

from __future__ import annotations

from collections.abc import Callable

from graphkit_core.mwidget import (
    LABEL,
    OPEN,
    Defaults,
    Layout,
    Spec,
    Store,
    arranged,
    move_item,
    pinned_by,
)
from graphkit_core.mwidget.layout import HOME, Placed

from qt_graphkit._qt import Qt, QtCore, QtGui, QtWidgets, Signal

Part = QtWidgets.QWidget  # what a part item stands for
Allowed = Callable[[], tuple[bool, str]]


def _no_authority() -> tuple[bool, str]:
    return False, "no publishing authority is set up here"


class MWidgets(QtCore.QObject):
    """A window's MWidgets: their specs, layers and the parts the host offers."""

    changed = Signal()  # some MWidget was re-arranged (its bars have been rebuilt)

    def __init__(
        self,
        specs: dict[str, Spec],
        store: Store,
        rules: Defaults,
        allowed: Allowed | None = None,
        parent: QtCore.QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self.specs, self.store, self.rules = specs, store, rules
        self.allowed = allowed or _no_authority
        self.actions: dict[str, QtGui.QAction] = {}
        self.parts: dict[str, Part] = {}
        self.bars: dict[str, MWidgetBar] = {}
        self.menus: dict[str, MWidgetMenuBar] = {}
        self.cards: dict[str, QtCore.QObject] = {}  # MWidgetCard by id
        self.followers: dict[str, list[Callable[[list[tuple[str, str, bool]]], None]]] = {}
        self._tips: dict[str, str] = {}  # a part's tool tip as offered

    # ---- what the host offers
    def offer(self, ref: str, part: QtGui.QAction | Part) -> None:
        """Offer what item ``<mwidget id>/<key>`` stands for (see the module's text)."""
        home, _, key = ref.partition("/")
        if home not in self.specs or key not in self.specs[home].keys:
            raise KeyError(f"no item {ref!r}")
        if isinstance(part, QtGui.QAction):
            self.actions[ref] = part
        else:
            self.parts[ref] = part
            self._tips[ref] = part.toolTip()
        self._rebuild()

    def tip_of(self, ref: str) -> str:
        """A part's own tool tip, as the host gave it (a renamed part shows its new name)."""
        return self._tips.get(ref, "")

    # ---- layers
    def own(self, mwidget: str) -> Layout:
        return self.store.state(mwidget).layout

    def arranged(self) -> dict[str, list[Placed]]:
        return arranged(self.specs, {k: self.rules.shown(k, self.store) for k in self.specs})

    def change(self, mwidget: str, do: Callable[[Layout], None]) -> None:
        """Change the person's own layout of ``mwidget``, keep it and redraw."""
        do(self.own(mwidget))
        self.store.save()
        self._rebuild()

    def move(self, mwidget: str, ref: str, by: int) -> None:
        refs = [p.ref for p in self.arranged()[mwidget]]
        self.change(mwidget, lambda lay: move_item(lay, refs, ref, by))

    def set_hidden(self, mwidget: str, ref: str, hidden: bool) -> None:
        shown = {p.ref: p.hidden for p in self.arranged()[mwidget]}

        def do(lay: Layout) -> None:
            now = [r for r, h in shown.items() if h]
            lay.hidden = sorted({*now, ref} if hidden else set(now) - {ref})

        self.change(mwidget, do)

    def rename(self, mwidget: str, ref: str, label: str) -> None:
        placed = next(p for p in self.arranged()[mwidget] if p.ref == ref)

        def do(lay: Layout) -> None:
            if label and label != placed.item.label:
                lay.labels[ref] = label
            else:
                lay.labels.pop(ref, None)

        self.change(mwidget, do)

    def send(self, placed: Placed, target: str) -> None:
        """Send an item to another MWidget (``HOME`` or its own id: back home)."""
        target = HOME if target == placed.home else target
        self.change(placed.home, lambda lay: lay.away.__setitem__(placed.item.key, target))

    def reset(self, mwidget: str) -> None:
        self.store.reset(mwidget)
        self.store.save()
        self._rebuild()

    def publish(self, mwidget: str) -> None:
        """The person's own layout into the presentation rules; PermissionError says why not."""
        self.rules.publish(mwidget, self.store, self.allowed)
        self._rebuild()

    # ---- drawing
    def bar(self, mwidget: str, parent: QtWidgets.QWidget | None = None) -> MWidgetBar:
        if self.specs[mwidget].shape != "bar":
            raise ValueError(f"{mwidget} is a {self.specs[mwidget].shape}, not a bar")
        b = self.bars.get(mwidget)
        if b is None:
            b = self.bars[mwidget] = MWidgetBar(self, mwidget, parent)
        return b

    def menu_bar(self, mwidget: str, bar: QtWidgets.QMenuBar) -> MWidgetMenuBar:
        """Draw a menu-shaped MWidget into ``bar`` (a window's menu bar): its items in order."""
        if self.specs[mwidget].shape != "menu":
            raise ValueError(f"{mwidget} is a {self.specs[mwidget].shape}, not a menu")
        m = self.menus.get(mwidget)
        if m is None:
            m = self.menus[mwidget] = MWidgetMenuBar(self, mwidget, bar)
        return m

    def follow(self, mwidget: str, arrange: Callable[[list[tuple[str, str, bool]]], None]) -> None:
        """Let the host draw ``mwidget`` itself: ``arrange`` gets its items, now and after each
        change, as (key, label, hidden) in order."""
        self.followers.setdefault(mwidget, []).append(arrange)
        arrange(self._lines(mwidget))

    def _lines(self, mwidget: str) -> list[tuple[str, str, bool]]:
        return [(p.item.key, p.label, p.hidden) for p in self.arranged()[mwidget]]

    def card(self, mwidget: str, card: QtCore.QObject) -> QtCore.QObject:
        """Let ``card`` (an ``MWidgetCard``) be ``mwidget``'s: its pin is kept as its state
        (open or label), and it is expanded while its editor is open."""
        if self.specs[mwidget].shape != "card":
            raise ValueError(f"{mwidget} is a {self.specs[mwidget].shape}, not a card")
        self.cards[mwidget] = card
        card.pinned.connect(lambda on: self._keep(mwidget, OPEN if on else LABEL))
        return card

    def kept_open(self, mwidget: str) -> bool:
        """Whether the card was left open (pinned) last time."""
        return pinned_by(self.store.state(mwidget).state)

    def _keep(self, mwidget: str, state: str) -> None:
        self.store.set_state(mwidget, state)
        self.store.save()

    def targets(self, placed: Placed) -> list[str]:
        """Where an item may be sent: the bars and menu bars that can hold it (its home first);
        a card's items stay in it (its host draws them)."""
        out = [placed.home]
        if self.specs[placed.home].shape == "card":
            return out
        for k, s in self.specs.items():
            if k != placed.home and s.shape in ("bar", "menu") and s.accepts(placed.item):
                out.append(k)
        return out

    def edit(self, mwidget: str, parent: QtWidgets.QWidget | None = None) -> MWidgetEditor:
        dialog = MWidgetEditor(self, mwidget, parent)
        card = self.cards.get(mwidget)
        if card is not None:  # expanded while its editor is open
            card.set_editing(True)
            dialog.finished.connect(lambda _=0: card.set_editing(False))
        dialog.show()
        return dialog

    def _rebuild(self) -> None:
        for b in self.bars.values():
            b.rebuild()
        for m in self.menus.values():
            m.rebuild()
        for mwidget, arrangers in self.followers.items():
            for arrange in arrangers:
                arrange(self._lines(mwidget))
        shown = {w for b in self.bars.values() for w in b.shown.values()}
        for part in self.parts.values():
            if part not in shown:
                part.hide()  # hidden by a layer, or its bar is not drawn: not left where it was
        self.changed.emit()


class MWidgetBar(QtWidgets.QWidget):
    """One bar-shaped MWidget as a row (or a column) of buttons and parts."""

    rebuilt = Signal()  # drawn again: what holds the bar may need to place it again

    def __init__(self, mw: MWidgets, mwidget: str, parent: QtWidgets.QWidget | None = None) -> None:
        super().__init__(parent)
        self.mw, self.id = mw, mwidget
        self.setObjectName(f"mwidget:{mwidget}")
        column = mw.specs[mwidget].direction == "column"
        Box = QtWidgets.QBoxLayout.Direction
        self.row = QtWidgets.QBoxLayout(Box.TopToBottom if column else Box.LeftToRight, self)
        self.row.setContentsMargins(0, 0, 0, 0)
        self.row.setSpacing(4)
        self.shown: dict[str, QtWidgets.QWidget] = {}  # ref -> what stands for it now
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self._menu)
        self.setToolTip(f"{mw.specs[mwidget].title}: right-click to change it")
        self.rebuild()

    def rebuild(self) -> None:
        while self.row.count():
            w = self.row.takeAt(0).widget()
            if w is None:
                continue
            if w in self.mw.parts.values():
                w.hide()
                w.setParent(None)  # the host's part: kept alive by the host, placed again below
            else:
                w.hide()  # gone now, not when the deferred delete comes
                w.deleteLater()
        self.shown = {}
        for p in self.mw.arranged()[self.id]:
            if p.hidden:
                continue
            w = self._make(p)
            if w is not None:
                self.row.addWidget(w)
                w.show()
                self.shown[p.ref] = w
        self.rebuilt.emit()

    def _make(self, p: Placed) -> QtWidgets.QWidget | None:
        full = f"{p.home}/{p.item.key}"
        tip = p.item.tip
        if p.item.kind in ("part", "status"):
            part = self.mw.parts.get(full)
            if part is not None:
                if p.width:
                    part.setFixedWidth(p.width)
                own = self.mw.tip_of(full)
                part.setToolTip(own if p.label == p.item.label else p.label)
            return part
        button = QtWidgets.QToolButton()
        button.setAutoRaise(True)
        button.setText(p.label)
        if p.width:
            button.setFixedWidth(p.width)
        action = self.mw.actions.get(full)
        if action is None:
            button.setEnabled(False)
            button.setToolTip(f"{tip}\n(not offered here)".strip())
            return button
        button.setToolTip(tip or action.toolTip())
        if p.label == p.item.label and action.menu() is not None:
            button.setText(action.text().replace("&", ""))

        def follow() -> None:
            button.setEnabled(action.isEnabled())
            button.setCheckable(action.isCheckable())
            button.setChecked(action.isChecked())

        follow()
        action.changed.connect(follow)
        button.destroyed.connect(lambda *_: _quietly(action.changed.disconnect, follow))
        if action.menu() is not None:  # a menu sent here from the menu bar: a drop-down button
            button.setMenu(action.menu())
            button.setPopupMode(QtWidgets.QToolButton.ToolButtonPopupMode.InstantPopup)
            button.setCheckable(False)
        else:
            button.clicked.connect(lambda _=False: action.trigger())
        return button

    def _menu(self, at: QtCore.QPoint) -> None:
        menu = QtWidgets.QMenu(self)
        menu.addAction(f"Edit {self.mw.specs[self.id].title.lower()}...").triggered.connect(
            lambda _=False: self.mw.edit(self.id, self.window())
        )
        menu.exec(self.mapToGlobal(at))


class MWidgetMenuBar(QtCore.QObject):
    """A menu-shaped MWidget drawn into a window's ``QMenuBar``: a stand-in action for each item
    shown (the host's own menu, or a command that triggers the host's action), so a rename is the
    person's and never changes the host's action. Right-click the menu bar for its editor.

    Qt makes a stand-in that carries a menu that menu's ``menuAction()`` while it lives: change a
    menu through the menu itself (``setEnabled``, ``setTitle``), not through an action kept from
    before."""

    rebuilt = Signal()

    def __init__(self, mw: MWidgets, mwidget: str, bar: QtWidgets.QMenuBar) -> None:
        super().__init__(bar)
        self.mw, self.id, self.bar = mw, mwidget, bar
        self.shown: dict[str, QtGui.QAction] = {}
        bar.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        bar.customContextMenuRequested.connect(self._menu)
        self.rebuild()

    def rebuild(self) -> None:
        offered = set(self.mw.actions.values())
        for a in self.bar.actions():
            if a in offered or a in self.shown.values():
                self.bar.removeAction(a)
        for a in self.shown.values():
            a.deleteLater()
        self.shown = {}
        for p in self.mw.arranged()[self.id]:
            if not p.hidden:
                a = self._make(p)
                self.bar.addAction(a)
                self.shown[p.ref] = a
        self.rebuilt.emit()

    def _make(self, p: Placed) -> QtGui.QAction:
        host = self.mw.actions.get(f"{p.home}/{p.item.key}")
        a = QtGui.QAction(p.label, self)
        if host is None:
            a.setEnabled(False)
            a.setToolTip(f"{p.item.tip}\n(not offered here)".strip())
            return a
        if p.label == p.item.label:
            a.setText(host.text())  # the host's own text, with its keyboard letter
        if host.menu() is not None:
            a.setMenu(host.menu())
        else:
            a.triggered.connect(lambda _=False: host.trigger())

        def follow() -> None:
            a.setEnabled(host.isEnabled())
            a.setCheckable(host.isCheckable() and host.menu() is None)
            a.setChecked(host.isChecked())
            a.setToolTip(p.item.tip or host.toolTip())

        follow()
        host.changed.connect(follow)
        a.destroyed.connect(lambda *_: _quietly(host.changed.disconnect, follow))
        return a

    def _menu(self, at: QtCore.QPoint) -> None:
        menu = QtWidgets.QMenu(self.bar)
        menu.addAction(f"Edit {self.mw.specs[self.id].title.lower()}...").triggered.connect(
            lambda _=False: self.mw.edit(self.id, self.bar.window())
        )
        window = self.bar.window()
        if isinstance(window, QtWidgets.QMainWindow) and (own := window.createPopupMenu()):
            menu.addSeparator()  # the window's own list of panels, as a right-click gave before
            for a in own.actions():
                menu.addAction(a)
        menu.exec(self.bar.mapToGlobal(at))


def _quietly(f: Callable[..., object], *args: object) -> None:
    try:
        f(*args)
    except (RuntimeError, TypeError):
        pass


class MWidgetEditor(QtWidgets.QDialog):
    """A bar's expanded state: its items as rows, each moved, hidden, renamed or sent elsewhere.
    Every change is the person's own (the in-presentation layer) and shows at once."""

    def __init__(self, mw: MWidgets, mwidget: str, parent: QtWidgets.QWidget | None = None) -> None:
        super().__init__(parent)
        self.mw, self.id = mw, mwidget
        self.setWindowTitle(f"Edit: {mw.specs[mwidget].title}")
        self.setModal(True)
        self.setMinimumWidth(560)
        outer = QtWidgets.QVBoxLayout(self)
        self.grid = QtWidgets.QGridLayout()
        outer.addLayout(self.grid)
        outer.addStretch(1)
        foot = QtWidgets.QHBoxLayout()
        note = QtWidgets.QLabel(
            "Changes here are yours (the in-presentation layer), over the defaults."
        )
        note.setWordWrap(True)
        foot.addWidget(note, 1)
        self.reset_button = QtWidgets.QPushButton("Reset to the defaults")
        self.reset_button.clicked.connect(lambda _=False: self.mw.reset(self.id))
        foot.addWidget(self.reset_button)
        self.publish_button = QtWidgets.QPushButton("Publish to the defaults")
        self.publish_button.clicked.connect(self._publish)
        foot.addWidget(self.publish_button)
        close = QtWidgets.QPushButton("Close")
        close.clicked.connect(self.accept)
        foot.addWidget(close)
        outer.addLayout(foot)
        mw.changed.connect(self.fill)
        self.fill()

    def fill(self) -> None:
        while self.grid.count():
            w = self.grid.takeAt(0).widget()
            if w is not None:
                w.hide()
                w.deleteLater()
        rows = self.mw.arranged()[self.id]
        for i, p in enumerate(rows):
            name = QtWidgets.QLineEdit(p.label)
            name.setToolTip(f"{p.item.label} ({p.home})" if p.home != self.id else p.item.label)
            name.editingFinished.connect(lambda p=p, e=name: self._rename(p, e.text()))
            up, down = QtWidgets.QToolButton(), QtWidgets.QToolButton()
            up.setText("▲")
            down.setText("▼")
            up.setEnabled(i > 0)
            down.setEnabled(i < len(rows) - 1)
            up.clicked.connect(lambda _=False, r=p.ref: self.mw.move(self.id, r, -1))
            down.clicked.connect(lambda _=False, r=p.ref: self.mw.move(self.id, r, 1))
            shown = QtWidgets.QCheckBox("shown")
            shown.setChecked(not p.hidden)
            shown.toggled.connect(lambda on, r=p.ref: self.mw.set_hidden(self.id, r, not on))
            where = QtWidgets.QComboBox()
            bars = self.mw.targets(p)
            where.addItems([self.mw.specs[b].title for b in bars])
            where.setCurrentIndex(bars.index(self.id))
            where.setToolTip("the bar it stands in (only those that can hold it)")
            where.activated.connect(lambda j, p=p, bars=bars: self.mw.send(p, bars[j]))
            where.setEnabled(len(bars) > 1)
            for col, w in enumerate((name, up, down, shown, where)):
                self.grid.addWidget(w, i, col)
        ok, why = self.mw.allowed()
        own = self.mw.own(self.id)
        self.reset_button.setEnabled(not own.is_empty())
        self.publish_button.setEnabled(ok and not own.is_empty())
        self.publish_button.setToolTip(why)

    def _rename(self, p: Placed, text: str) -> None:
        if text != p.label:
            self.mw.rename(self.id, p.ref, text.strip())

    def _publish(self) -> None:
        try:
            self.mw.publish(self.id)
        except PermissionError as exc:
            QtWidgets.QToolTip.showText(
                self.publish_button.mapToGlobal(QtCore.QPoint()), str(exc), self
            )


__all__ = ["MWidgetBar", "MWidgetEditor", "MWidgetMenuBar", "MWidgets"]
