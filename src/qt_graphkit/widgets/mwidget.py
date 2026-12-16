"""MWidgets in Qt (D63): bars drawn from graphkit-core's ``mwidget`` model, and the editor that
changes them in place.

The host keeps one ``MWidgets`` for its window. It hands in the specs, the person's ``Store`` (the
in-presentation layer), the shared ``Defaults`` (the presentation rules) and a check for
publishing authority, then **offers** the parts the items stand for, by ``<mwidget id>/<key>``:

- an ``action`` or ``toggle`` item: a ``QAction`` (its button follows the action: enabled,
  checkable, checked);
- a ``part`` or ``status`` item: a ``QWidget`` the host keeps up to date.

``bar(id)`` gives the bar to put in a slot of the window: a row (the bottom bar) or, when the
spec's ``direction`` is ``column``, a column (the strip down the graph's top right edge). An item
whose part is not offered shows as a greyed button that says so. Right-click a bar, or call
``edit(id)``, for the editor (the bar's expanded state): move, hide, rename, send to another
bar; reset the person's own layout; publish it to the defaults, with authority.

Cards (an MWidget standing in a corner) are a later part.
"""

from __future__ import annotations

from collections.abc import Callable

from graphkit_core.mwidget import Defaults, Layout, Spec, Store, arranged, move_item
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

    def edit(self, mwidget: str, parent: QtWidgets.QWidget | None = None) -> MWidgetEditor:
        dialog = MWidgetEditor(self, mwidget, parent)
        dialog.show()
        return dialog

    def _rebuild(self) -> None:
        for b in self.bars.values():
            b.rebuild()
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

        def follow() -> None:
            button.setEnabled(action.isEnabled())
            button.setCheckable(action.isCheckable())
            button.setChecked(action.isChecked())

        follow()
        action.changed.connect(follow)
        button.destroyed.connect(lambda *_: _quietly(action.changed.disconnect, follow))
        button.clicked.connect(lambda _=False: action.trigger())
        return button

    def _menu(self, at: QtCore.QPoint) -> None:
        menu = QtWidgets.QMenu(self)
        menu.addAction(f"Edit {self.mw.specs[self.id].title.lower()}...").triggered.connect(
            lambda _=False: self.mw.edit(self.id, self.window())
        )
        menu.exec(self.mapToGlobal(at))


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
        bars = [k for k, s in self.mw.specs.items() if s.shape == "bar"]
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
            where.addItems([self.mw.specs[b].title for b in bars])
            where.setCurrentIndex(bars.index(self.id))
            where.setToolTip("the bar it stands in")
            where.activated.connect(lambda j, p=p: self.mw.send(p, bars[j]))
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


__all__ = ["MWidgetBar", "MWidgetEditor", "MWidgets"]
