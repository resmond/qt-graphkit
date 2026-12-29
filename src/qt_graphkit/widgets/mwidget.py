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

``make_card(id, window)`` builds a card from its spec's own items, over ``window``, in the corner
its spec names (``place``): a slider, a choice, a toggle and an action each get their control; a
status text or a part is the host's widget. Its label says its title and its ``summary`` values.
Values not tied to the host's actions are kept in the person's store; ``value_changed`` says when
the person changed one.

With a ``Bottom`` (``stand_along``, D72) the cards its order lists stand along the bottom of the
window instead, open upwards and only when asked: a click on the label, a key, a guide.
"""

from __future__ import annotations

from collections.abc import Callable

from graphkit_core.components import words as W
from graphkit_core.mwidget import (
    LABEL,
    OPEN,
    Defaults,
    Layout,
    LayoutError,
    Refused,
    Spec,
    Store,
    arranged,
    asks,
    pinned_by,
    placing,
)
from graphkit_core.mwidget.kinds import described, opening_as
from graphkit_core.mwidget.layout import HOME, Placed

from qt_graphkit._qt import Qt, QtCore, QtGui, QtWidgets, Signal
from qt_graphkit.widgets.arranger import soon
from qt_graphkit.widgets.bottom import Bottom
from qt_graphkit.widgets.card import MWidgetCard
from qt_graphkit.widgets.look import wear_icon
from qt_graphkit.widgets.overlays import MARGIN, label_sheet, window_room
from qt_graphkit.widgets.refused import say_refused

Part = QtWidgets.QWidget  # what a part item stands for
Allowed = Callable[[], tuple[bool, str]]
GROUP = "bar-group"  # the box around a bar's items of one group


def _no_authority() -> tuple[bool, str]:
    return False, "no publishing authority is set up here"


class MWidgets(QtCore.QObject):
    """A window's MWidgets: their specs, layers and the parts the host offers."""

    changed = Signal()  # some MWidget was re-arranged (its bars have been rebuilt)
    value_changed = Signal(str, str, object)  # mwidget, key, value: the person changed it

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
        self.choosers: dict[str, tuple[Callable[[], str], Callable[[str], None]]] = {}
        self.bars: dict[str, MWidgetBar] = {}
        self.menus: dict[str, MWidgetMenuBar] = {}
        self.cards: dict[str, QtCore.QObject] = {}  # MWidgetCard by id
        self.facts: dict[str, Callable[[], str]] = {}  # "<card>/<section>": the quiet fact
        self.bodies: dict[str, MWidgetCardBody] = {}  # cards built from their spec's items
        self.editors: dict[str, MWidgetEditor] = {}  # those open now
        self.followers: dict[str, list[Callable[[list[tuple[str, str, bool]]], None]]] = {}
        self.bottom: Bottom | None = None  # where the cards it lists stand (``stand_along``)
        self.asked: dict[str, Layout] = {}  # what a script or an agent asked of an MWidget
        self._tips: dict[str, str] = {}  # a part's tool tip as offered

    # ---- what the host offers
    def stand_along(self, bottom: Bottom) -> None:
        """The cards that ``bottom``'s order lists stand along the bottom of the window (D72) and
        open only when asked. Call it before the cards are made."""
        self.bottom = bottom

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

    def offer_choice(self, ref: str, now: Callable[[], str], put: Callable[[str], None]) -> None:
        """Offer what a choice stands for: ``now()`` is the choice that holds, by its name, and
        ``put(name)`` makes another one hold. The value is the host's, not kept here; tell it with
        ``refresh`` when it changed elsewhere."""
        home, _, key = ref.partition("/")
        if home not in self.specs or self.specs[home].item(key).kind != "choice":
            raise KeyError(f"no choice {ref!r}")
        self.choosers[ref] = (now, put)

    def refresh(self, mwidget: str) -> None:
        """Draw a card's rows again once the event at hand is over: the host's values changed."""
        body = self.bodies.get(mwidget)
        if body is not None:
            soon(body, "rebuild", body.rebuild)

    def offer_fact(self, ref: str, say: Callable[[], str]) -> None:
        """The quiet fact after a section's label ("4 nodes"), ``ref`` ``<card>/<section>``; ""
        when there is nothing to say. ``refresh_facts`` after it may have changed."""
        self.facts[ref] = say

    def refresh_facts(self) -> None:
        for body in self.bodies.values():
            if body.isVisible() and hasattr(body, "refresh_facts"):
                body.refresh_facts()

    def tip_of(self, ref: str) -> str:
        """A part's own tool tip, as the host gave it (a renamed part shows its new name)."""
        return self._tips.get(ref, "")

    # ---- layers
    def own(self, mwidget: str) -> Layout:
        return self.store.state(mwidget).layout

    def arranged(self) -> dict[str, list[Placed]]:
        shown = {k: self.rules.shown(k, self.store, self.asked.get(k)) for k in self.specs}
        return arranged(self.specs, shown)

    # ---- the one door (D89)
    def op(self, op: dict, strict: bool = False) -> bool:
        """What an MWidget is asked, as the desk is: by the person's hand unless it says who it is
        ``by``. ``{"op": "show", "mwidget": "view-card", "to": "open", "by": "agent"}`` for a card,
        ``{"op": "move", "mwidget": "bottom-bar", "item": "undo", "places": -1}`` for a bar or a
        menu (``graphkit_core.mwidget.asks``). What a script or an agent asks of a bar is not kept,
        and stands under the person's own changes. False: it cannot be done, or the person's own
        stands (``strict``: raises)."""
        mwidget = op.get("mwidget")
        card = self.cards.get(mwidget)
        if card is not None and op.get("op") not in (*asks.ITEM_OPS, asks.RESET):
            return card.op(op, strict)
        try:
            if mwidget not in self.specs:
                raise LayoutError(f"no MWidget {mwidget!r}")
            self._item_op(mwidget, op)
        except LayoutError as err:
            if isinstance(err, Refused) and (window := self._window_of(mwidget)) is not None:
                say_refused(window, err, lambda op=err.allowed: self.op(op))
            if strict:
                raise
            return False
        return True

    def apply_strict(self, op: dict) -> None:
        """For agents and scripts: one op, raising ``LayoutError`` when it is not done."""
        self.op(op, strict=True)

    def _item_op(self, mwidget: str, op: dict) -> None:
        placed = self.arranged()[mwidget]
        op, hand = asks.read_item(mwidget, op, placed), asks.who(op) == W.HAND
        if op["op"] == asks.RESET:
            self.asked.pop(mwidget, None)
            if hand:
                self.store.reset(mwidget)
                self.store.save()
            self._rebuild()
            return
        at = next(p for p in placed if p.ref == op["item"])
        away = op["op"] == "send"  # that is said where the item comes from
        home, key = (at.home, at.item.key) if away else (mwidget, at.ref)
        if away and op["to"] not in self.targets(at):
            raise LayoutError(f"{at.label} cannot go to {op['to']!r}")
        said = asks.item_refusal(home, self.own(home), {**op, "item": key})
        if said is not None:
            raise Refused(said, op, f"{at.label or key} in {self.specs[mwidget].title}")
        if hand:
            self.change(home, lambda lay: asks.change(lay, op, placed))
        else:
            asks.change(self.asked.setdefault(home, Layout()), op, placed)
            self._rebuild()

    def _window_of(self, mwidget: str) -> QtWidgets.QWidget | None:
        if mwidget in self.bars:
            return self.bars[mwidget].window()
        if mwidget in self.menus:
            return self.menus[mwidget].bar.window()
        card = self.cards.get(mwidget)
        return card.window if card is not None else None

    def change(self, mwidget: str, do: Callable[[Layout], None]) -> None:
        """Change the person's own layout of ``mwidget``, keep it and redraw."""
        do(self.own(mwidget))
        self.store.save()
        self._rebuild()

    def move(self, mwidget: str, ref: str, by: int) -> None:
        self.op({"op": "move", "mwidget": mwidget, "item": ref, "places": by})

    def set_hidden(self, mwidget: str, ref: str, hidden: bool) -> None:
        self.op({"op": "hide" if hidden else "unhide", "mwidget": mwidget, "item": ref})

    def rename(self, mwidget: str, ref: str, label: str) -> None:
        self.op({"op": "rename", "mwidget": mwidget, "item": ref, "label": label})

    def send(self, placed: Placed, target: str) -> None:
        """Send an item to another MWidget (``HOME`` or its own id: back home)."""
        target = HOME if target == placed.home else target
        self.change(placed.home, lambda lay: lay.away.__setitem__(placed.item.key, target))

    def reset(self, mwidget: str) -> None:
        self.op({"op": asks.RESET, "mwidget": mwidget})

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
        (open or label), and it is expanded while its editor is open. A body with ``unfold``
        unfolds by the spec from now on (the talk panel, D68)."""
        if self.specs[mwidget].shape != "card":
            raise ValueError(f"{mwidget} is a {self.specs[mwidget].shape}, not a card")
        self.cards[mwidget] = card
        unfold = getattr(getattr(card, "panel", None), "unfold", None)
        if unfold is not None:  # a body that unfolds by its spec (the talk panel, D68)
            unfold(self.store, self.specs[mwidget])
        card.pinned.connect(lambda on: self._keep(mwidget, OPEN if on else LABEL))
        if self.bottom is not None and isinstance(card, MWidgetCard):
            card.stand_along(self.bottom, mwidget)
        edited = getattr(getattr(card, "panel", None), "edited", None)
        if edited is not None:  # its own button for the editor (the talk panel's ⋯)
            edited.connect(lambda: self.edit(mwidget, card.window))
        return card

    def seat(self, mwidget: str, ref: str, sign: str = "") -> None:
        """The label of ``mwidget``'s card is the part ``ref`` of a bar from now on (D73): the
        card opens above it by a click, and the person moves it as any item of that bar.
        ``sign``: what it shows instead of the card's title, in a bubble of its own (⋯)."""
        card = self.cards[mwidget]
        card.sign = sign
        card.sit()
        card._say()
        self.changed.connect(card.settle)
        self.offer(ref, card.chip)

    def place_of(self, ref: str, window: QtWidgets.QWidget) -> QtCore.QRect | None:
        """Where the item ``ref`` stands now, in ``window``'s coordinates (None: in no bar)."""
        home, _, key = ref.partition("/")
        for name, bar in self.bars.items():
            w = bar.shown.get(key if name == home else ref)
            if w is not None and w.isVisible() and window.isAncestorOf(w):
                return QtCore.QRect(w.mapTo(window, QtCore.QPoint(0, 0)), w.size())
        return None

    def make_card(
        self,
        mwidget: str,
        window: QtWidgets.QWidget,
        body: type | None = None,
        asked: bool = False,
    ) -> MWidgetCard:
        """A card built from ``mwidget``'s items, resting as its label in its corner of
        ``window``; open if it was left open. ``body``: another kind of body (an
        ``unfolding.UnfoldingBody``, D68). ``asked``: it opens by a click alone, as those along
        the bottom do; else also by the pointer coming near."""
        if self.specs[mwidget].shape != "card":
            raise ValueError(f"{mwidget} is a {self.specs[mwidget].shape}, not a card")
        body = self.bodies[mwidget] = (body or MWidgetCardBody)(self, mwidget, window)
        card = SpecCard(self, mwidget, body, asked)
        self.card(mwidget, card)
        card.start(True, self.kept_open(mwidget))
        return card

    # ---- values
    def value(self, mwidget: str, key: str):
        """An item's value: the host's action for a toggle it offered, else the person's kept
        value, else the spec's default."""
        item = self.specs[mwidget].item(key)
        action = self.actions.get(f"{mwidget}/{key}")
        if item.kind == "toggle" and action is not None:
            return action.isChecked()
        chooser = self.choosers.get(f"{mwidget}/{key}")
        if chooser is not None:
            return item.choices.index(chooser[0]())
        return self.store.value(mwidget, key, item.default)

    def set_value(self, mwidget: str, key: str, value) -> None:
        """The person changed an item: the host's action for a toggle it offered does it, else the
        value is kept."""
        action = self.actions.get(f"{mwidget}/{key}")
        if self.specs[mwidget].item(key).kind == "toggle" and action is not None:
            if action.isChecked() != bool(value):
                action.trigger()
        elif f"{mwidget}/{key}" in self.choosers:
            choices = self.specs[mwidget].item(key).choices
            self.choosers[f"{mwidget}/{key}"][1](choices[int(value)])
        else:
            self.store.set_value(mwidget, key, value)
            self.store.save()
        self.value_changed.emit(mwidget, key, value)
        card = self.cards.get(mwidget)
        if isinstance(card, SpecCard):
            card._say()

    def card_text(self, mwidget: str) -> str:
        """What a card's label says: its title and its summary values."""
        spec = self.specs[mwidget]
        words = spec.summary_text({k: self.value(mwidget, k) for k in spec.summary})
        return f"{spec.title} · {words}" if words else spec.title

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
        """Its editor, beside the window: what it changes can be tried, and undone, meanwhile."""
        dialog = self.editors.get(mwidget)
        if dialog is not None:  # open already: one of each
            dialog.raise_()
            dialog.activateWindow()
            return dialog
        dialog = self.editors[mwidget] = MWidgetEditor(self, mwidget, parent)
        dialog.finished.connect(lambda _=0: self.editors.pop(mwidget, None))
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
        for body in self.bodies.values():
            body.rebuild()
        shown = {w for b in (*self.bars.values(), *self.bodies.values()) for w in b.shown.values()}
        for part in self.parts.values():
            if part not in shown and not any(w.isAncestorOf(part) for w in shown):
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
        self.colours: QtGui.QPalette | None = None  # the host's for this bar (``set_colours``)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self._menu)
        self.setToolTip(f"{mw.specs[mwidget].title}: right-click to change it")
        self.rebuild()

    def rebuild(self) -> None:
        old, boxes = [], []
        while self.row.count():
            w = self.row.takeAt(0).widget()
            if w is not None and w.objectName() == GROUP:
                boxes.append(w)
                while w.layout().count():
                    old.append(w.layout().takeAt(0).widget())
            else:
                old.append(w)
        for w in old:
            if w is None:
                continue
            if w in self.mw.parts.values():
                w.hide()
                w.setParent(None)  # the host's part: kept alive by the host, placed again below
            else:
                w.hide()  # gone now, not when the deferred delete comes
                w.deleteLater()
        for box in boxes:  # empty by now: the host's parts have left it
            box.hide()
            box.deleteLater()
        self.shown = {}
        group, into = "", self.row
        for p in self.mw.arranged()[self.id]:
            if p.hidden:
                continue
            w = self._make(p)
            if w is not None:
                if p.item.group != group:
                    group = p.item.group
                    into = self._box() if group else self.row
                into.addWidget(w)
                w.show()
                self.shown[p.ref] = w
        self._give_font()
        self._give_colours()
        self.rebuilt.emit()

    def set_colours(self, palette: QtGui.QPalette | None) -> None:
        """What stands in the bar in these colours (None: the application's), for a host that
        draws the bar's ground itself: the desktop's palette may be dark on a light bar. Given to
        each of them, now and when the bar is drawn again: a style sheet above the bar takes a
        palette set on the bar away as the window shows."""
        self.colours = palette
        self._give_colours()

    def _give_colours(self) -> None:
        for w in self.shown.values():
            w.setPalette(self.colours if self.colours is not None else QtGui.QPalette())

    def _box(self) -> QtWidgets.QBoxLayout:
        """A box for neighbours of one group; how it looks is the host's (``box_sheet``)."""
        box = QtWidgets.QFrame()
        box.setObjectName(GROUP)
        policy = QtWidgets.QSizePolicy.Policy
        box.setSizePolicy(policy.Maximum, policy.Preferred)  # no gaps between what belongs together
        inner = QtWidgets.QBoxLayout(self.row.direction(), box)
        inner.setContentsMargins(0, 0, 0, 0)
        inner.setSpacing(self.row.spacing())
        self.row.addWidget(box)
        box.show()
        return inner

    def _give_font(self) -> None:
        """The bar's own buttons in the font its host gives it (``setFont``, or a style sheet such
        as the status bar's). Qt hands a style sheet's font on to them only with an attribute of
        the application, and never to buttons made after. Without one they keep their own; the
        host's parts are the host's, unless they ask for it (the property ``bar-font``)."""
        given = self.font() != QtWidgets.QApplication.font(self)
        for w in self.shown.values():
            if w not in self.mw.parts.values() or w.property("bar-font"):
                w.setFont(self.font() if given else QtGui.QFont())
                w.adjustSize()

    def changeEvent(self, event) -> None:  # noqa: N802 - Qt override
        super().changeEvent(event)
        if event.type() == QtCore.QEvent.Type.FontChange and hasattr(self, "shown"):
            self._give_font()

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


CORNERS = {"top-left": (0.0, 0.0), "top-right": (1.0, 0.0), "bottom-left": (0.0, 1.0)}


class MWidgetCardBody(QtWidgets.QFrame):
    """A card's open body, built from its spec's items: its title, Pin and a button for its
    editor, then a row for each item shown. It stands in its spec's corner of the window."""

    sent_away = Signal()  # Escape in it
    kind = "card"  # what a card with this body is described as (``mwidget.kinds``)

    def __init__(self, mw: MWidgets, mwidget: str, window: QtWidgets.QWidget) -> None:
        super().__init__(window)
        self.mw, self.id = mw, mwidget
        spec = mw.specs[mwidget]
        self.describes = spec.describes or described(self.kind, at=spec.place)
        self.share = CORNERS.get(spec.place, (1.0, 1.0))
        self.aside: Callable[[QtCore.QRect], QtCore.QPoint] = QtCore.QRect.topLeft
        self.setObjectName("mwidget-card")
        self.setAutoFillBackground(True)
        self.setFrameShape(QtWidgets.QFrame.Shape.StyledPanel)
        self.setStyleSheet(
            "QFrame#mwidget-card { background: palette(window); border: 1px solid palette(mid);"
            " border-radius: 8px; }"
        )
        outer = QtWidgets.QVBoxLayout(self)
        outer.setContentsMargins(12, 8, 12, 10)
        outer.setSpacing(6)
        head = QtWidgets.QHBoxLayout()
        self.title = QtWidgets.QLabel(spec.title)
        bold = self.title.font()
        bold.setBold(True)
        self.title.setFont(bold)
        head.addWidget(self.title)
        head.addStretch(1)
        self.edit_button = QtWidgets.QToolButton()
        self.edit_button.setText("⋯")
        wear_icon(self.edit_button)
        self.edit_button.setAutoRaise(True)
        self.edit_button.setToolTip(f"Change {spec.title.lower()}: its items, their order, names")
        self.edit_button.clicked.connect(lambda _=False: mw.edit(mwidget, self.window()))
        head.addWidget(self.edit_button)
        self.pin = QtWidgets.QToolButton()
        self.pin.setText("Pin")
        self.pin.setCheckable(True)
        self.pin.setToolTip("Keep it open; else it rests as one line while you are away")
        self.pin.hide()
        head.addWidget(self.pin)
        outer.addLayout(head)
        self.form = QtWidgets.QGridLayout()
        self.form.setHorizontalSpacing(8)
        self.form.setVerticalSpacing(5)
        outer.addLayout(self.form)
        self.shown: dict[str, QtWidgets.QWidget] = {}
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(lambda _at: mw.edit(mwidget, self.window()))
        self.hide()
        self.rebuild()

    # ---- the card's body protocol (``widgets.card``)
    def offer_pin(self) -> None:
        self.pin.show()

    def at_share(self, size: QtCore.QSize) -> QtCore.QPoint:
        room = window_room(self.parentWidget()).adjusted(MARGIN, MARGIN, -MARGIN, -MARGIN)
        at = placing.at_share(self.share, (size.width(), size.height()), room.getRect())
        return QtCore.QPoint(*at)

    def place(self) -> None:
        self.adjustSize()
        at = self.at_share(self.size())
        self.move(self.aside(QtCore.QRect(at, self.size())))

    def keyPressEvent(self, event) -> None:  # noqa: N802 - Qt override
        if event.key() == Qt.Key.Key_Escape:
            self.sent_away.emit()
            return
        super().keyPressEvent(event)

    # ---- its items
    def rebuild(self) -> None:
        while self.form.count():
            w = self.form.takeAt(0).widget()
            if w is None:
                continue
            w.hide()
            if w in self.mw.parts.values():
                w.setParent(None)  # the host's part: kept alive by the host
            else:
                w.deleteLater()
        self.shown = {}
        row = 0
        for p in self.mw.arranged()[self.id]:
            if p.hidden:
                continue
            control = self._control(p)
            if control is None:
                continue
            if p.item.kind in ("action", "toggle"):
                self.form.addWidget(control, row, 0, 1, 2)
            else:
                name = QtWidgets.QLabel(p.label)
                name.setToolTip(p.item.tip)
                self.form.addWidget(name, row, 0)
                self.form.addWidget(control, row, 1)
                name.show()
            control.show()
            self.shown[p.ref] = control
            row += 1
        if self.isVisible():
            self.place()

    def _control(self, p: Placed) -> QtWidgets.QWidget | None:
        item, home, key = p.item, p.home, p.item.key
        action = self.mw.actions.get(f"{home}/{key}")
        if item.kind in ("part", "status"):
            return self.mw.parts.get(f"{home}/{key}")
        if item.kind in ("action", "toggle"):
            b = QtWidgets.QPushButton(p.label)
            b.setAutoDefault(False)
            b.setToolTip(item.tip or (action.toolTip() if action else ""))
            if item.kind == "toggle":
                b.setCheckable(True)
            if action is not None:

                def follow() -> None:
                    b.setEnabled(action.isEnabled())
                    b.setChecked(action.isChecked())
                    card = self.mw.cards.get(self.id)
                    if isinstance(card, SpecCard):
                        card._say()

                follow()
                action.changed.connect(follow)
                b.destroyed.connect(lambda *_: _quietly(action.changed.disconnect, follow))
                b.clicked.connect(lambda _=False: action.trigger())
            elif item.kind == "toggle":
                b.setChecked(bool(self.mw.value(home, key)))
                b.toggled.connect(lambda on: self.mw.set_value(home, key, on))
            else:
                b.setEnabled(False)
                b.setToolTip(f"{item.tip}\n(not offered here)".strip())
            return b
        if item.kind == "choice":
            combo = QtWidgets.QComboBox()
            combo.addItems(list(item.choices))
            combo.setCurrentIndex(int(self.mw.value(home, key) or 0))
            combo.activated.connect(lambda i: self.mw.set_value(home, key, i))
            combo.setToolTip(item.tip)
            return combo
        # a slider: a number from lo to hi in steps, its value in words beside it
        box = QtWidgets.QWidget()
        line = QtWidgets.QHBoxLayout(box)
        line.setContentsMargins(0, 0, 0, 0)
        slider = QtWidgets.QSlider(Qt.Orientation.Horizontal)
        steps = max(round((item.hi - item.lo) / item.step), 1)
        slider.setRange(0, steps)
        now = self.mw.value(home, key)
        now = item.lo if now is None else float(now)
        slider.setValue(round((now - item.lo) / item.step))
        slider.setToolTip(item.tip)
        said = QtWidgets.QLabel(f"{now:g}{item.unit}")

        def moved(i: int) -> None:
            v = round(item.lo + i * item.step, 6)
            said.setText(f"{v:g}{item.unit}")
            self.mw.set_value(home, key, v)

        slider.valueChanged.connect(moved)
        line.addWidget(slider, 1)
        line.addWidget(said)
        box.slider = slider  # type: ignore[attr-defined]
        return box


class SpecCard(MWidgetCard):
    """A card built from its spec: its label says its title and summary values."""

    def __init__(
        self, mw: MWidgets, mwidget: str, body: MWidgetCardBody, asked: bool = False
    ) -> None:
        chip = QtWidgets.QLabel(body.parentWidget())
        chip.setObjectName("mwidget-card-label")
        chip.setCursor(Qt.CursorShape.PointingHandCursor)
        chip.setStyleSheet(label_sheet("mwidget-card-label"))
        chip.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        chip.customContextMenuRequested.connect(lambda _at: mw.edit(mwidget, chip.window()))
        chip.hide()
        along = mw.bottom is not None and mw.bottom.lists(mwidget)
        d = opening_as(body.describes, "asked card") if along or asked else body.describes
        super().__init__(body, chip, d, in_status_bar=False)
        self.mw, self.id = mw, mwidget

    @property
    def name(self) -> str:
        return self.panel.id

    @property
    def title(self) -> str:
        return self.mw.specs[self.id].title

    def at_home(self) -> bool:
        body = self.panel
        home = self.mw.specs[self.id].place
        return not self._dragged() and getattr(body, "corner", home) == home

    def _placed(self) -> bool:
        return False  # in a corner of the window, whoever chose which

    def _say(self) -> None:
        text = self.mw.card_text(self.id)
        self.about = text if self.seated else ""
        title = self.sign or self.mw.specs[self.id].title
        self.chip.setText(title if self.seated else text)
        self.chip.adjustSize()
        super()._say()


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
        spec = mw.specs[mwidget]
        own = spec.title.rpartition(" ")[2].lower()  # "Bottom bar" says what it is itself
        name = spec.title if own in ("bar", "panel", spec.shape) else f"{spec.title} {spec.shape}"
        self.setWindowTitle(f"Arrange the {name}")
        self.setMinimumWidth(560)
        outer = QtWidgets.QVBoxLayout(self)
        # first: its ticks were taken for the settings themselves
        self.about = QtWidgets.QLabel(f"This changes the {spec.shape}, not the settings on it.")
        outer.addWidget(self.about)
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
            shown = QtWidgets.QCheckBox("show this row")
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


__all__ = [
    "MWidgetBar",
    "MWidgetCardBody",
    "MWidgetEditor",
    "MWidgetMenuBar",
    "MWidgets",
    "SpecCard",
]
