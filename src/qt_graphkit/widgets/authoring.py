"""The authoring view (D67): a query authored on the schema by choosing offers, drawn as cards,
tabs snuggled inside rims, and phantoms; the view moves like a magnifier over a stamp.

``AuthoringView`` draws the core's query (``graphkit_core.authoring``) in a light scene of its
own (``view.authoring``'s items): the variables as a packed tree (``model.packed``), the rich
nodes (the cursor, unless a rule makes others rich) with their offers as tabs inside a rim, the
cursor's busiest steps as phantoms where they would land. It decides no rule itself.

- **Choosing**: a click on a phantom adds it; a click on a tab opens its offer card (add it, add
  it "if any"); a click on a corner's "+n more" lists the rest; a click on a card moves the
  cursor there; the if-any corner switches the clause between MATCH and OPTIONAL MATCH.
- **Pointing**: the tab or phantom comes up in place; after the hover wait a **callout** fades in
  beside the node, tied to it by a faint cone (the default), or a **lens** grows over it. The view
  does not move.
- **A focus change** is shown in named steps (the core's ``focus_change``): each node is pictured
  before and after; the pictures travel and change look; edges and phantoms fade in; the view
  glides (along, by default) to the core's frame (``model.framing``). A step can be held.
- **The camera**: a pan or zoom by hand is the person's (``camera_taken``); the view moves by
  itself again only after the next click on something.

``Overview`` is the mini-map; ``FocusSteps`` lists the focus change's steps. The app makes them
MWidget cards (D63).
"""

from __future__ import annotations

from collections.abc import Callable, Sequence

from graphkit_core.authoring import (
    HOLDABLE,
    IF_ANY,
    STEPS,
    WAYS,
    Offer,
    Preferences,
    Query,
    Trail,
    arrival,
    busy_ms,
    motion,
    outline_of,
    rich_nodes,
    short,
    snuggle,
    tab_widths,
    try_move,
    verb,
    view_moves,
)
from graphkit_core.authoring.looks import HEADER_BAND
from graphkit_core.authoring.preferences import AFTER, FLOOR, FRAMES, LABELS, POINTING
from graphkit_core.authoring.rich import EXAMPLES
from graphkit_core.authoring.snuggle import CORNERS, SIDE_NAMES, more
from graphkit_core.model.framing import Rect, frame, reading_floor
from graphkit_core.model.packed import PHANTOM_ROOM, packed_tree
from graphkit_core.mwidget import design as D
from graphkit_core.perspective import Rule

from qt_graphkit._qt import Qt, QtCore, QtGui, QtWidgets, Signal
from qt_graphkit.view.authoring import (
    AMBER,
    BACK,
    BLUE,
    LOOKS,
    SCHEME,
    WHITE,
    BoxItem,
    GhostItem,
    PhantomItem,
    WireItem,
    arrow_head,
    callout_side,
    cone,
    font,
    leaving,
    lerp_rect,
    route,
    towards_middle,
    wrap,
)

P, R = QtCore.QPointF, QtCore.QRectF
PHANTOMS = 3  # the cursor's busiest steps, shown as phantoms always
PHANTOM_STEP = 150.0  # one phantom's height in the room kept for them
PHANTOM_WIDTH = 300.0
GAP = 4.0  # between tabs
QUICK_MS = 400  # moving on from one detail to the next within this shows the next at once
ZOOM_STEP = 1.0015  # per unit of wheel turn


def _ease(t: float) -> float:
    return QtCore.QEasingCurve(QtCore.QEasingCurve.Type.InOutCubic).valueForProgress(
        min(max(t, 0.0), 1.0)
    )


def _rect(r: QtCore.QRectF) -> Rect:
    return Rect(r.x(), r.y(), r.width(), r.height())


class NodeGroup(QtWidgets.QGraphicsObject):
    """A variable's items together (card, tabs, rim, ports): placed as one."""

    def __init__(self, name: str) -> None:
        super().__init__()
        self.name = name
        self.setFlag(QtWidgets.QGraphicsItem.GraphicsItemFlag.ItemHasNoContents, True)
        self.setZValue(1)  # over the edges: nothing passes under a card or a tab
        self.card: BoxItem | None = None
        self.outer = R()  # the outline edges end on: the rim, or the card (own coordinates)
        self.ports: dict[Offer, tuple[QtCore.QPointF, str]] = {}  # offer -> (point, side)
        self.tabs: dict[Offer, tuple[BoxItem, str]] = {}  # offer -> (tab, side)
        self.rim: BoxItem | None = None
        self.corners: dict[str, BoxItem] = {}  # corner -> its "+n more" (or "if any") tab

    def boundingRect(self) -> QtCore.QRectF:  # noqa: N802 - Qt's name
        return R()

    def paint(self, *_args) -> None:
        pass

    def scene_outer(self) -> QtCore.QRectF:
        return self.outer.translated(self.pos())

    def scene_card(self) -> QtCore.QRectF:
        assert self.card is not None
        return self.card.rect.translated(self.card.pos() + self.pos())

    def light(self, on: bool) -> None:
        (self.rim or self.card).light(on)  # type: ignore[union-attr]


class AuthoringView(QtWidgets.QGraphicsView):
    """A query on the schema, authored by choosing offers (see the module's text)."""

    changed = Signal()  # the query changed (a choice, a move, an undo, start again)
    said = Signal(str)  # a line for the status bar
    step_reached = Signal(str)  # the focus change reached a step (``focus_change.STEPS``)
    held = Signal(str)  # the focus change is held at a step ("" when it goes on)

    def __init__(
        self,
        query: Query,
        preferences: Preferences | None = None,
        parent: QtWidgets.QWidget | None = None,
    ) -> None:
        self._scene = QtWidgets.QGraphicsScene()
        self._scene.setBackgroundBrush(QtGui.QColor(BACK))
        super().__init__(self._scene, parent)
        self.query = query
        self.prefs = preferences or Preferences()
        self.rules: tuple[Rule, ...] | None = None  # rich rules of a kind of view (None: prefs)
        self.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        self.setDragMode(QtWidgets.QGraphicsView.DragMode.ScrollHandDrag)
        self.setTransformationAnchor(QtWidgets.QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setMinimumSize(320, 240)
        self.groups: dict[str, NodeGroup] = {}
        self.wires: dict[str, WireItem] = {}
        self.phantoms: list[tuple[PhantomItem, Offer]] = []
        self.room: tuple[float, float] | None = None
        self.opened: object = None  # the tab opened into its card: an offer, or (corner, var)
        self.camera_taken = False  # the person panned or zoomed by hand since the last click
        self.slow = 1.0  # a change shown this many times slower
        self.hold: str | None = None  # the step the next change holds at
        self._lit: str | None = None
        self._preview: list[QtWidgets.QGraphicsItem] = []
        self._detail: list[QtWidgets.QGraphicsItem] = []
        self._detail_for: tuple | None = None
        self._detail_gone = 0
        self._detail_anim: QtCore.QVariantAnimation | None = None
        self._wait = QtCore.QTimer(self, singleShot=True, timeout=self._show_detail)
        self._clock: QtCore.QVariantAnimation | None = None
        self._run: dict | None = None
        self._glide: QtCore.QVariantAnimation | None = None
        self._drawn = False
        self._framed = False  # framed once while on the screen (before: its size is not known)
        self._overviews: list[Overview] = []
        self.trail = Trail([query.cursor])  # the foci visited by moves (D68: Back, Try a move)
        self.draw()

    # ---- what the person does ------------------------------------------------------------
    def set_preferences(self, prefs: Preferences) -> None:
        """New preferences: drawn again in place, nothing moves."""
        self.prefs = prefs
        self.draw()

    def set_rules(self, rules: Sequence[Rule] | None) -> None:
        """Rules that make nodes rich for a kind of view (None: the person's preference)."""
        self.rules = None if rules is None else tuple(rules)
        self.change(lambda: None)

    def choose(self, offer: Offer, optional: bool = False) -> None:
        def do() -> None:
            rank = [o for o in self.query.offers(offer.at) if o.kind == offer.kind].index(offer)
            new = self.query.choose(offer, optional=optional)
            after = self.prefs.after
            stay = after == AFTER[1] or (
                after == AFTER[2] and offer.step is not None and offer.step.direction == "in"
            )
            if new is not None and stay:
                self.query.move(offer.at)
            self.said.emit(f"chose '{offer.text()}' (offer {rank + 1} of its kind)")

        self.change(do)

    def move(self, name: str) -> None:
        if name != self.query.cursor:
            self.trail.go(self.query.cursor)
            self.trail.go(name)
            self.change(lambda: self.query.move(name))

    def try_move(self) -> str | None:
        """Tuning's "Try a move" (D68): forward on the trail, else to the next variable not
        visited, played as the person's Node Transition Behaviors say."""
        to = try_move(self.query, self.trail)
        if to is not None and to != self.query.cursor:
            self.change(lambda: self.query.move(to))
            self.said.emit(f"moved to {to}: {self.query.label_of(to)}")
        return to

    def back(self) -> str | None:
        """Back to the focus before (Alt+Left)."""
        if not self.trail.stops or self.trail.here() != self.query.cursor:
            self.trail.go(self.query.cursor)
        to = self.trail.back()
        if to is not None and to in {v.name for v in self.query.vars}:
            self.change(lambda: self.query.move(to))
        return to

    def forward(self) -> str | None:
        """Forward again (Alt+Right)."""
        to = self.trail.forward()
        if to is not None and to in {v.name for v in self.query.vars}:
            self.change(lambda: self.query.move(to))
        return to

    def undo(self) -> None:
        self.change(lambda: self.query.undo() or self.said.emit("nothing to undo"))

    def start_again(self) -> None:
        self.change(self.query.start_again)

    def toggle_optional(self, name: str) -> None:
        self.query.toggle_optional(name)
        self.changed.emit()
        self.draw(keep_view=True)

    def toggle_open(self, key: object) -> None:
        self.opened = None if self.opened == key else key
        self.draw(keep_view=True)

    def change(self, do: Callable[[], object]) -> None:
        """Change the query and show the change (the focus change's steps)."""
        self._finish()
        self.opened = None
        self.camera_taken = False  # a click on something: the magnifier acts again
        animate = self._drawn and self.isVisible() and self.prefs.revelations
        before = self._pictures() if animate else None
        self._reach("selected")
        do()
        self.changed.emit()
        if before is not None:
            self._reach("pictured")
        self.draw(keep_view=True)
        self._reach("laid-out")
        if before is None:
            if view_moves(self.prefs.glide):  # disabled: framed at once, unless it stays put
                self.aim(glide=False)
            self._reach("done")
            return
        self._show_change(before)

    def rich(self) -> list[str]:
        rules = self.rules if self.rules is not None else EXAMPLES.get(self.prefs.rich)
        return rich_nodes(self.query, rules or EXAMPLES["cursor"])

    # ---- drawing -------------------------------------------------------------------------
    def _scale(self, key: str) -> float:
        return self.prefs.tuned(key)

    def _looks(self):
        return LOOKS["soft" if self.prefs.contrast != "strong: near-white on dark" else "strong"]

    def draw(self, keep_view: bool = False) -> None:
        """Draw the query as it is now: the packed tree, rims, wires, phantoms."""
        self._drop_detail()
        self._drop_preview()
        self._scene.clear()
        self.groups, self.wires, self.phantoms = {}, {}, []
        self._lit = None
        q = self.query
        rich = self.rich()
        for v in q.vars:
            self.groups[v.name] = self._node(v.name, v.name in rich)
        k = self._scale("phantom")
        room = (PHANTOM_WIDTH * k, PHANTOMS * PHANTOM_STEP * k)
        centres = packed_tree(
            q.vars[0].name,
            q.tree(),
            lambda n: (self.groups[n].outer.width(), self.groups[n].outer.height()),
            rich=rich,
            cursor=q.cursor,
            phantom_room=room,
        )
        self.room = centres.get(PHANTOM_ROOM)
        for name, (x, y) in centres.items():
            g = self.groups.get(name)
            if g is not None:
                g.setPos(P(x, y) - g.outer.center())
        for c in q.clauses:
            self._wire(c.new)
        steps = [o for o in q.offers() if o.kind == "step"][:PHANTOMS]
        for i, o in enumerate(steps):
            self._phantom(o, i)
        whole = self._scene.itemsBoundingRect().adjusted(-60, -60, 60, 60)
        self._scene.setSceneRect(whole.adjusted(-2000, -2000, 2000, 2000))
        if self.opened is not None:
            self._open_card()
        self._drawn = True
        for o in self._overviews:
            o.refit(whole)
        if not keep_view:
            self.aim(glide=False)

    def _title(self, name: str, width: float) -> str:
        q, labels = self.query, self.prefs.labels
        if labels == LABELS[2]:
            said = [
                (f"is {f.prop}" if f.yes else f"is not {f.prop}")
                if f.flag
                else f"{f.prop} = ${f.prop}"
                for f in q.filters
                if f.var == name
            ]
            return "\n".join([f"{name} · {q.label_of(name)}", *said])
        text = q.title(name, nested=labels == LABELS[1])
        return wrap(text, font(11 * self._scale("card"), True), width - 24)

    def _body(self, name: str, width: float) -> str:
        """A rich card's lines under its title: its statement and what is on offer."""
        q = self.query
        said = dict(q.statements()).get(name, "")
        offers = q.offers(name)
        steps = sum(1 for o in offers if o.kind == "step")
        label = q.label_of(name)
        lines = [
            said,
            f"{label}: {q.terrain.counts.get(label, 0):,} nodes · offers {steps} steps, "
            f"{len(offers) - steps} filters",
        ]
        f = font((self._looks()["chosen"].size - 1.5) * self._scale("card"))
        return wrap("\n".join(x for x in lines if x), f, width - 30)

    def _node(self, name: str, rich: bool) -> NodeGroup:
        q, looks = self.query, self._looks()
        g = NodeGroup(name)
        self._scene.addItem(g)
        width = (420.0 if rich else 320.0) * self._scale("card")
        label = q.label_of(name)
        counts = q.terrain.counts.get(label, 0)
        card = BoxItem(
            self._title(name, width),
            looks["chosen"],
            scale=self._scale("card"),
            width=width,
            cursor=name == q.cursor and not rich,
            tip=f"{name} names {label}: {counts:,} nodes",
            z=2,
            body=self._body(name, width) if rich else "",
        ).set_clicked(lambda: self.move(name))
        card.hovered = lambda on: self.light(name if on else None)
        card.setParentItem(g)
        g.card = card
        g.outer = card.rect
        if rich:
            self._tabs(g, self.prefs.per_side if name == q.cursor else 3)
        return g

    def _tabs(self, g: NodeGroup, per_side: int) -> None:
        """The offers as tabs inside a rim around the card, ports on the rim's edge."""
        q, looks, name = self.query, self._looks(), g.name
        assert g.card is not None
        core = g.card.rect
        sides = snuggle(q.offers(name), per_side)
        k = self._scale("tab")
        m = QtGui.QFontMetricsF(font(looks["step"].size * k))
        words = {s: [m.horizontalAdvance(o.tab()) for o in sides[s]] for s in SIDE_NAMES}
        widths = tab_widths(words, self.prefs.tab_sizes)
        tab_h = m.height() + 10
        placed: list[tuple[Offer, BoxItem, str]] = []
        column = max(
            (len(sides[s]) * tab_h + GAP * max(len(sides[s]) - 1, 0) for s in ("left", "right")),
            default=0.0,
        )
        g.card.grow_to(column)  # the columns of tabs stand beside the card, not past it
        core = g.card.rect
        reach = core.width() / 2  # how far the rows run from the centre
        for side in SIDE_NAMES:
            tabs = []
            for o, w in zip(sides[side], widths.get(side, []), strict=False):
                kind = "step" if o.kind == "step" else "filter"
                tab = BoxItem(
                    o.tab(),
                    looks[kind],
                    scale=k,
                    width=w,
                    height=tab_h,
                    left=True,
                    emphasis=q.emphasis(o),
                    cursor=self.opened == o,
                    tip=o.text(),
                ).set_clicked(lambda o=o: self.toggle_open(o))
                tab.hovered = lambda on, o=o, tab=tab: self.pointing(on, tab, o)
                tab.setParentItem(g)
                tabs.append((o, tab))
            if side in ("right", "left"):
                total = sum(t.rect.height() for _, t in tabs) + GAP * max(len(tabs) - 1, 0)
                y = core.center().y() - total / 2
                for _o, t in tabs:
                    h, w = t.rect.height(), t.rect.width()
                    x = core.right() + w / 2 + 1 if side == "right" else core.left() - w / 2 - 1
                    t.setPos(x, y + h / 2)
                    y += h + GAP
            else:
                total = sum(t.rect.width() for _, t in tabs) + GAP * max(len(tabs) - 1, 0)
                reach = max(reach, total / 2)
                x = core.center().x() - total / 2
                for _o, t in tabs:
                    h, w = t.rect.height(), t.rect.width()
                    y = core.top() - h / 2 - 1 if side == "top" else core.bottom() + h / 2 + 1
                    t.setPos(x + w / 2, y)
                    x += w + GAP
            placed += [(o, t, side) for o, t in tabs]
            for o, t in tabs:
                g.tabs[o] = (t, side)
        left, right = core.center().x() - reach, core.center().x() + reach
        out_l = core.left() - (widths["left"][0] + 1 if sides["left"] else 0)
        out_r = core.right() + (widths["right"][0] + 1 if sides["right"] else 0)
        fill = self.prefs.corners == "fill their row"
        corner_items = []
        for corner in CORNERS:
            sx = 1 if "right" in corner else -1
            sy = -1 if "top" in corner else 1
            cx = (right if sx > 0 else left) + 3 * sx
            cy = core.top() if sy < 0 else core.bottom()
            room = (out_r - (right + 4)) if sx > 0 else ((left - 4) - out_l)
            width = room if fill and room > 40 else 0.0
            if corner == IF_ANY:
                clause = q.clause_of(name)
                if clause is None:
                    continue
                box = BoxItem(
                    "if any ✓" if clause.optional else "if any ✗",
                    looks["mod"],
                    scale=k,
                    width=width,
                    tip="the clause that brought this variable in: "
                    + ("OPTIONAL MATCH" if clause.optional else "MATCH")
                    + " (click to change)",
                ).set_clicked(lambda: self.toggle_optional(name))
            else:
                rest = sides[corner]
                if not rest:
                    continue
                key = (corner, name)
                box = BoxItem(
                    more(len(rest)),
                    looks["more"],
                    scale=k,
                    width=width,
                    emphasis=0.6,
                    cursor=self.opened == key,
                    tip="; ".join(o.text() for o in rest),
                ).set_clicked(lambda key=key: self.toggle_open(key))
            box.setParentItem(g)
            g.corners[corner] = box
            box.setPos(cx + sx * (box.rect.width() / 2 + 1), cy + sy * (box.rect.height() / 2 + 1))
            corner_items.append(box)
        self._rim(g, core, placed, corner_items)

    def _rim(self, g: NodeGroup, core: QtCore.QRectF, placed, corners) -> None:
        r = R(core)
        for _o, t, _s in placed:
            r = r.united(t.rect.translated(t.pos()))
        for b in corners:
            r = r.united(b.rect.translated(b.pos()))
        r = r.adjusted(-10, -10, 10, 10)
        rim = BoxItem(
            "",
            self._looks()["rim"],
            width=r.width(),
            height=r.height(),
            z=-1,
            cursor=g.name == self.query.cursor,
        )
        rim.hovered = lambda on: self.light(g.name if on else None)
        rim.setParentItem(g)
        rim.setPos(r.center())
        g.rim, g.outer = rim, r
        for o, t, side in placed:
            tr = t.rect.translated(t.pos())
            point = {
                "right": P(r.right(), tr.center().y()),
                "left": P(r.left(), tr.center().y()),
                "top": P(tr.center().x(), r.top()),
                "bottom": P(tr.center().x(), r.bottom()),
            }[side]
            end = {
                "right": P(tr.right(), point.y()),
                "left": P(tr.left(), point.y()),
                "top": P(point.x(), tr.top()),
                "bottom": P(point.x(), tr.bottom()),
            }[side]
            g.ports[o] = (point, side)
            colour = QtGui.QColor(self._looks()["step" if o.kind == "step" else "filter"].border)
            line = QtWidgets.QGraphicsLineItem(QtCore.QLineF(point, end), g)
            line.setPen(QtGui.QPen(colour, 1))
            line.setZValue(-0.5)
            dot = QtWidgets.QGraphicsEllipseItem(point.x() - 4, point.y() - 4, 8, 8, g)
            dot.setPen(QtGui.QPen(colour, 1.4))
            dot.setBrush(QtGui.QColor(BACK))
            dot.setZValue(3)
        y = core.center().y()
        for x in (r.left(), r.right()):  # where chosen clauses come in and go out
            dot = QtWidgets.QGraphicsEllipseItem(x - 5, y - 5, 10, 10, g)
            dot.setPen(QtGui.QPen(QtGui.QColor(BLUE), 1.5))
            dot.setBrush(QtGui.QColor(BLUE))
            dot.setZValue(3)

    def _wire(self, child: str) -> None:
        q = self.query
        c = q.clause_of(child)
        parent = q.var(child).parent
        if c is None or parent is None:
            return
        pg, kg = self.groups[parent], self.groups[child]
        p0 = P(pg.scene_outer().right(), pg.scene_card().center().y())
        p1 = P(kg.scene_outer().left(), kg.scene_card().center().y())
        pen = QtGui.QPen(QtGui.QColor(BLUE), 2.0)
        if c.optional:
            pen.setStyle(Qt.PenStyle.DashLine)
        path = route(p0, p1)
        w = WireItem(path, pen)
        w.hovered = lambda on: self.light(child if on else None)
        self._scene.addItem(w)
        self.wires[child] = w
        tip, back = (
            (p1, path.pointAtPercent(0.97)) if c.new == c.b else (p0, path.pointAtPercent(0.03))
        )
        head = self._scene.addPolygon(
            arrow_head(tip, back), QtGui.QPen(QtGui.QColor(BLUE)), QtGui.QColor(BLUE)
        )
        head.setZValue(0.5)
        t = self._scene.addSimpleText(verb(c.rel) + ("  (if any)" if c.optional else ""), font(10))
        t.setBrush(QtGui.QColor(D.colour(SCHEME, "text")))
        mid = path.pointAtPercent(0.5)
        t.setPos(mid.x() - t.boundingRect().width() / 2, mid.y() - 18)

    def _phantom_lines(self, o: Offer) -> tuple[str, str, list[str]]:
        q = self.query
        s = o.step
        assert s is not None
        new, phrase = q.would_be(o)
        props = [p.name for p in q.terrain.filters_of(s.target)]
        lines = [
            f"{short(s.count)} edges · {short(q.terrain.counts.get(s.target, 0))} {s.target} nodes",
            f"per {s.label}: median {s.median:g}, 95% ≤ {s.p95:g}, most {s.most:,}",
            ("has " + ", ".join(props[:4]) + (f" (+{len(props) - 4})" if len(props) > 4 else ""))
            if props
            else "",
        ]
        return f"{new}? · {s.target}", phrase, lines

    def _make_phantom(self, o: Offer, strong: bool = False, scale: float = 1.0) -> PhantomItem:
        assert o.step is not None
        title, phrase, lines = self._phantom_lines(o)
        outline = outline_of(o.step.target)
        return PhantomItem(
            title,
            phrase,
            lines,
            outline,
            band=outline in HEADER_BAND,
            scale=self._scale("phantom") * scale,
            strong=strong,
            soft=self.prefs.contrast == "soft",
        )

    def _phantom(self, o: Offer, slot: int, strong: bool = False) -> list[QtWidgets.QGraphicsItem]:
        """A phantom where the step's new variable would land, its dashed edge from its port."""
        q = self.query
        ph = self._make_phantom(o, strong)
        step_h = PHANTOM_STEP * self._scale("phantom")
        cg = self.groups[q.cursor]
        if self.room is not None:
            x = self.room[0]
            y = self.room[1] - PHANTOMS / 2 * step_h + (slot + 0.5) * step_h
        else:
            r = cg.scene_outer()
            x, y = r.right() + 260, r.center().y() + slot * step_h
        ph.setPos(x, y)
        ph.clicked = lambda o=o: self.choose(o)
        ph.hovered = lambda on, ph=ph, o=o: self.pointing(on, ph, o)
        self._scene.addItem(ph)
        made: list[QtWidgets.QGraphicsItem] = [ph]
        if o in cg.ports:
            point, side = cg.ports[o]
            p0 = point + cg.pos()
        else:
            p0, side = P(cg.scene_outer().right(), cg.scene_card().center().y()), "right"
        b = ph.rect.translated(ph.pos())
        p1 = P(b.left(), b.center().y())
        colour = QtGui.QColor(*D.rgba_of(BLUE, 255 if strong else 200))
        pen = QtGui.QPen(colour, 1.6)
        pen.setStyle(Qt.PenStyle.DashLine)
        path = leaving(p0, side, p1)
        made.append(self._scene.addPath(path, pen))
        out = o.step is not None and o.step.direction == "out"
        tip, back = (p1, path.pointAtPercent(0.97)) if out else (p0, path.pointAtPercent(0.03))
        made.append(self._scene.addPolygon(arrow_head(tip, back), QtGui.QPen(colour), colour))
        assert o.step is not None
        t = self._scene.addSimpleText(verb(o.step.rel), font(9))
        t.setBrush(colour)
        mid = path.pointAtPercent(0.6)
        t.setPos(mid.x() - t.boundingRect().width() / 2, mid.y() - 17)
        made.append(t)
        for item in made[1:]:
            item.setZValue(0.5)
        self.phantoms.append((ph, o))
        return made

    # ---- lighting ------------------------------------------------------------------------
    def light(self, name: str | None) -> None:
        if name == self._lit:
            return
        for n, on in ((self._lit, False), (name, True)):
            if n is None:
                continue
            g = self.groups.get(n)
            if g is not None:
                g.light(on)
            if n in self.wires:
                self.wires[n].light(on)
        self._lit = name

    # ---- an opened tab: its offer card ---------------------------------------------------
    def _open_card(self) -> None:
        key = self.opened
        if isinstance(key, Offer):
            g = self.groups.get(key.at)
            if g is None or key not in g.tabs:
                self.opened = None
                return
            tab, side = g.tabs[key]
            frame = self._offer_card(key)
        else:
            corner, name = key  # type: ignore[misc]
            g = self.groups.get(name)
            rest = (
                snuggle(
                    self.query.offers(name), self.prefs.per_side if name == self.query.cursor else 3
                )[corner]
                if g
                else []
            )
            tab = g.corners.get(corner) if g is not None else None
            if tab is None or not rest:
                self.opened = None
                return
            side, frame = corner, self._more_card(rest)
        frame.adjustSize()
        cw, ch = frame.width(), frame.height()
        t = tab.rect.translated(tab.pos())
        at = {
            "right": (t.right() + 3, t.top()),
            "left": (t.left() - cw - 3, t.top()),
            "top": (t.left(), t.top() - ch - 3),
            "bottom": (t.left(), t.bottom() + 3),
            "top-right": (t.right() + 3, t.top() - ch + t.height()),
            "top-left": (t.left() - cw - 3, t.top() - ch + t.height()),
            "bottom-right": (t.right() + 3, t.top()),
        }[side]
        proxy = QtWidgets.QGraphicsProxyWidget(tab)
        proxy.setWidget(frame)
        proxy.setFlag(QtWidgets.QGraphicsItem.GraphicsItemFlag.ItemIgnoresParentOpacity, True)
        proxy.setPos(tab.mapFromParent(P(*at)))
        tab.z = 10
        tab.setZValue(10)
        tab.rest = 1.0
        tab.setOpacity(1.0)

    def _card_frame(self, html: str) -> tuple[QtWidgets.QFrame, QtWidgets.QVBoxLayout]:
        frame = QtWidgets.QFrame()
        c = D.COLOURS[D.scheme_of(SCHEME)]
        thin, s0, s1 = D.BORDER["thin"], D.space(0), D.space(1)
        frame.setStyleSheet(
            f"QFrame {{ background: {c['surface']}; border: {thin}px solid {AMBER};"
            f" border-radius: {D.radius('medium')}px; }}"
            f"QLabel {{ border: none; background: transparent; color: {WHITE}; }}"
            f"QPushButton {{ background: {c['surface-raised']}; color: {WHITE};"
            f" border: {thin}px solid {c['border-strong']}; border-radius: {D.radius('small')}px;"
            f" padding: {s0}px {s1}px; }} QPushButton:hover {{ background: {c['hover']}; }}"
            f"QListWidget {{ background: {c['input']}; color: {WHITE};"
            f" border: {thin}px solid {c['border-strong']}; }}"
            f"QListWidget::item:hover {{ background: {c['accent-soft']}; }}"
        )
        lay = QtWidgets.QVBoxLayout(frame)
        lay.setContentsMargins(s1, s1, s1, s1)
        label = QtWidgets.QLabel(html)
        label.setWordWrap(True)
        label.setMinimumWidth(300)
        lay.addWidget(label)
        return frame, lay

    def _buttons(self, lay: QtWidgets.QVBoxLayout, pairs) -> None:
        row = QtWidgets.QHBoxLayout()
        for text, do in pairs:
            b = QtWidgets.QPushButton(text)
            b.clicked.connect(lambda _=False, do=do: QtCore.QTimer.singleShot(0, do))
            row.addWidget(b)
        lay.addLayout(row)

    def _offer_card(self, o: Offer) -> QtWidgets.QFrame:
        q = self.query
        mono = f"<span style='font-family:monospace; color:{BLUE}'>"
        if o.step is not None:
            s = o.step
            new, phrase = q.would_be(o)
            pattern = (
                f"({o.at})-[:{s.rel}]->({new}:{s.target})"
                if s.direction == "out"
                else f"({new}:{s.target})-[:{s.rel}]->({o.at})"
            )
            html = (
                f"<b>{new}: {phrase}</b><br>{s.count:,} such edges in the whole graph; "
                f"{q.terrain.counts.get(s.target, 0):,} {s.target} nodes<br>"
                f"{mono}MATCH {pattern}</span>"
            )
            frame, lay = self._card_frame(html)
            self._buttons(
                lay,
                [
                    ("Add this clause", lambda: self.choose(o)),
                    ("Add, if any", lambda: self.choose(o, optional=True)),
                    ("Close", lambda: self.toggle_open(o)),
                ],
            )
            return frame
        assert o.prop is not None
        p = o.prop
        cond = f"{o.at}.{p.name}" if p.flag else f"{o.at}.{p.name} = ${p.name}"
        html = (
            f"<b>{o.text()}</b><br>on {p.present:,} of the sampled nodes, {p.distinct:,} "
            f"value{'s' if p.distinct != 1 else ''}<br>{mono}WHERE {cond}</span>"
        )
        frame, lay = self._card_frame(html)
        self._buttons(
            lay,
            [("Add this filter", lambda: self.choose(o)), ("Close", lambda: self.toggle_open(o))],
        )
        return frame

    def _more_card(self, rest: list[Offer]) -> QtWidgets.QFrame:
        frame, lay = self._card_frame(f"<b>{len(rest)} more</b> (click one to add it)")
        box = QtWidgets.QListWidget()
        for o in rest:
            box.addItem(
                o.text(with_var=False) + (f"   {short(o.count)}" if o.kind == "step" else "")
            )
        box.setMaximumHeight(min(26 * len(rest) + 8, 290))
        box.setMinimumWidth(300)
        box.itemClicked.connect(
            lambda item: QtCore.QTimer.singleShot(0, lambda: self.choose(rest[box.row(item)]))
        )
        lay.addWidget(box)
        self._buttons(lay, [("Close", lambda: self.toggle_open(self.opened))])
        return frame

    # ---- pointing ------------------------------------------------------------------------
    def pointing(self, on: bool, item: QtWidgets.QGraphicsItem, offer: Offer) -> None:
        """The pointer came onto (or left) a tab or a phantom: after the hover wait, its detail."""
        if on:
            self._detail_for = (item, offer)
            quick = QtCore.QDateTime.currentMSecsSinceEpoch() - self._detail_gone < QUICK_MS
            if isinstance(item, BoxItem):
                self.preview(offer)
            self._wait.start(0 if quick else int(self._scale("hover")))
            return
        if self._detail_for and self._detail_for[0] is item:
            self._wait.stop()
            self._detail_for = None
            if self._detail:
                self._detail_gone = QtCore.QDateTime.currentMSecsSinceEpoch()
            self._drop_detail()
            if isinstance(item, BoxItem):
                self._drop_preview()

    def point(self, offer: Offer) -> None:
        """Point at an offer's tab (or its phantom) as the pointer would, at once: for scripts,
        tests and agents."""
        g = self.groups.get(offer.at)
        item = g.tabs[offer][0] if g is not None and offer in g.tabs else None
        if item is None:
            item = next((ph for ph, o in self.phantoms if o == offer), None)
        if item is None:
            raise KeyError(f"{offer.text()} is not on the screen")
        self._detail_for = (item, offer)
        if isinstance(item, BoxItem):
            item.setOpacity(1.0)
            self.preview(offer)
        self._show_detail(animate=False)

    def preview(self, offer: Offer | None) -> None:
        """While a tab is pointed at: its phantom (or the filter it would add) beside the card."""
        self._drop_preview()
        if offer is None:
            return
        if offer.step is not None:
            if any(o == offer for _, o in self.phantoms):
                return  # already shown
            self._preview = self._phantom(offer, PHANTOMS, strong=True)
            self.phantoms = [(ph, o) for ph, o in self.phantoms if ph is not self._preview[0]]
            return
        g = self.groups.get(offer.at)
        if g is None:
            return
        r = g.scene_outer()
        b = BoxItem(
            "+ " + offer.tab(), self._looks()["filter"], scale=self._scale("tab"), tip=offer.text()
        )
        b.setOpacity(0.95)
        b.setPos(r.left() - b.rect.width() / 2 - 14, r.bottom() - b.rect.height() / 2)
        self._scene.addItem(b)
        self._preview = [b]

    def _drop_preview(self) -> None:
        for item in self._preview:
            if item.scene() is self._scene:
                self._scene.removeItem(item)
        self._preview = []

    def _drop_detail(self) -> None:
        if self._detail_anim is not None:
            self._detail_anim.stop()
            self._detail_anim = None
        for item in self._detail:
            if item.scene() is self._scene:
                self._scene.removeItem(item)
        self._detail = []
        for g in self.groups.values():
            for tab, _ in g.tabs.values():
                if tab.lit:
                    tab.light(False)
        for ph, _ in self.phantoms:
            if ph.lit:
                ph.light(False)

    def _detail_item(self, item, o: Offer, scale: float) -> PhantomItem:
        q = self.query
        if isinstance(item, PhantomItem) or o.step is not None:
            title, phrase, lines = self._phantom_lines(o)
            if isinstance(item, BoxItem):
                title = o.tab()
            lines = [x for x in lines if x and not x.startswith("has ")]
            assert o.step is not None
            props = [p.name for p in q.terrain.filters_of(o.step.target)]
            if props:
                lines.append(
                    "has "
                    + ", ".join(props[:8])
                    + (f" (+{len(props) - 8})" if len(props) > 8 else "")
                )
            lines.append(
                "click: add it" if isinstance(item, PhantomItem) else "click: open its card"
            )
            outline = outline_of(o.step.target)
        else:
            assert o.prop is not None
            p = o.prop
            n = q.terrain.counts.get(q.label_of(o.at), 0)
            title, phrase = o.tab(), o.text()
            lines = [
                f"on {p.present:,} of {n:,} {q.label_of(o.at)} nodes",
                f"{p.distinct:,} distinct values",
                "click: open its card",
            ]
            outline = "box"
        return PhantomItem(
            title,
            phrase,
            lines,
            outline,
            band=outline in HEADER_BAND,
            scale=self._scale("phantom") * scale,
            strong=True,
        ).as_detail()

    def _seen(self, inset: float) -> QtCore.QRectF:
        return (
            self.mapToScene(self.viewport().rect())
            .boundingRect()
            .adjusted(inset, inset, -inset, -inset)
        )

    def _show_detail(self, animate: bool = True) -> None:
        if not self._detail_for:
            return
        item, o = self._detail_for
        if item.scene() is not self._scene:
            return
        self._drop_detail()
        if self.prefs.pointing == POINTING[1]:
            self._lens(item, o, animate)
        else:
            self._callout(item, o, animate)

    def _lens(self, item, o: Offer, animate: bool) -> None:
        """Grown over what is pointed at, kept on the screen."""
        lens = self._detail_item(item, o, 1.3)
        r = item.sceneBoundingRect()
        seen = self._seen(8)
        hw, hh = lens.rect.width() / 2, lens.rect.height() / 2
        x = min(max(r.center().x(), seen.left() + hw), seen.right() - hw)
        y = min(max(r.center().y(), seen.top() + hh), seen.bottom() - hh)
        self._scene.addItem(lens)
        self._detail = [lens]
        start = min(r.width() / lens.rect.width(), r.height() / lens.rect.height(), 1.0)
        c0, c1 = r.center(), P(x, y)

        def step(t: float) -> None:
            lens.setScale(start + (1 - start) * t)
            lens.setPos(c0 + (c1 - c0) * t)

        self._animate(step, animate)

    def _callout(self, item, o: Offer, animate: bool) -> None:
        """The detail beside the node, on the tab's own side (a phantom's: towards the middle
        of the view), tied by a faint cone; what is pointed at stays in sight and glows."""
        detail = self._detail_item(item, o, 1.15)
        r = item.sceneBoundingRect()
        seen = self._seen(10)
        hw, hh = detail.rect.width() / 2, detail.rect.height() / 2
        gap = 26.0
        if isinstance(item, BoxItem):
            g = self.groups[o.at]
            side = g.tabs[o][1] if o in g.tabs else "right"
            node = g.scene_outer()
        else:
            side, node = towards_middle(r, seen), r

        def place(s: str) -> QtCore.QRectF:
            x, y = {
                "right": (node.right() + gap + hw, r.center().y()),
                "left": (node.left() - gap - hw, r.center().y()),
                "top": (r.center().x(), node.top() - gap - hh),
                "bottom": (r.center().x(), node.bottom() + gap + hh),
            }[s]
            x = min(max(x, seen.left() + hw), seen.right() - hw)
            y = min(max(y, seen.top() + hh), seen.bottom() - hh)
            return detail.rect.translated(x, y)

        def crowded(c: QtCore.QRectF) -> bool:
            return any(
                c.intersects(g.scene_outer())
                for n, g in self.groups.items()
                if g.scene_outer() != node
            )

        side = callout_side(side, place, crowded, r, node)
        at = place(side)
        detail.setPos(at.center())
        poly, grad = cone(r, at, side)
        tie = self._scene.addPolygon(
            poly, QtGui.QPen(QtGui.QColor(*D.rgba_of(AMBER, 70)), 1), QtGui.QBrush(grad)
        )
        tie.setZValue(39)
        tie.setAcceptHoverEvents(False)
        tie.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
        self._scene.addItem(detail)
        item.light(True)
        self._detail = [detail, tie]
        c0, c1 = r.center() + (at.center() - r.center()) * 0.8, at.center()

        def step(t: float) -> None:  # a quick fade in, sliding the last bit out from the node
            detail.setOpacity(0.97 * t)
            tie.setOpacity(t)
            detail.setPos(c0 + (c1 - c0) * t)

        self._animate(step, animate)

    def _animate(self, step: Callable[[float], None], animate: bool) -> None:
        ms = int(self._scale("grow"))
        if not animate or ms <= 0:
            step(1.0)
            return
        a = QtCore.QVariantAnimation(self, duration=ms, startValue=0.0, endValue=1.0)
        a.setEasingCurve(QtCore.QEasingCurve.Type.OutCubic)
        a.valueChanged.connect(lambda t: step(float(t)))
        step(0.0)
        self._detail_anim = a
        a.start()

    # ---- the magnifier: where the view goes ----------------------------------------------
    def frame(self):
        """The core's next frame for what is drawn now (D62's framing)."""
        q = self.query
        vp = self.viewport().rect()
        zoom = self.transform().m11() if self._framed else 1.0  # the first frame: from 1
        if self.prefs.frames == FRAMES[1]:
            whole = self._scene.itemsBoundingRect().adjusted(-60, -60, 60, 60)
            return frame((vp.width(), vp.height()), zoom, _rect(whole), whole=_rect(whole))
        floor = 0.55
        if self.prefs.floor == FLOOR[1]:
            floor = reading_floor(self._looks()["step"].size * self._scale("tab"))
        cursor = self.groups[q.cursor].scene_outer()
        phantoms = [_rect(ph.sceneBoundingRect()) for ph, _ in self.phantoms]
        others = [_rect(self.groups[n].scene_outer()) for n in self.rich() if n != q.cursor]
        return frame((vp.width(), vp.height()), zoom, _rect(cursor), phantoms, others, floor=floor)

    def _view_at(self, scale: float, centre: QtCore.QPointF) -> None:
        self._framed = self._framed or self.isVisible()
        self.resetTransform()
        self.scale(scale, scale)
        self.centerOn(centre)
        for o in self._overviews:
            o.viewport().update()

    def _target(self) -> tuple[float, QtCore.QPointF]:
        f = self.frame()
        return f.zoom, P(*f.centre)

    def aim(self, glide: bool = True) -> None:
        """Frame what matters now: glide there (or go at once)."""
        s1, c1 = self._target()
        ms = int(self._scale("glide") * self.slow)
        if not glide or ms <= 0 or not self.isVisible():
            self._view_at(s1, c1)
            return
        self._glide_to(s1, c1, ms)

    def _glide_to(self, s1: float, c1: QtCore.QPointF, ms: int) -> None:
        if self._glide is not None:
            self._glide.stop()
        s0 = self.transform().m11() or 1.0
        c0 = self.mapToScene(self.viewport().rect().center())
        a = QtCore.QVariantAnimation(self, duration=ms, startValue=0.0, endValue=1.0)
        a.setEasingCurve(QtCore.QEasingCurve.Type.InOutCubic)
        a.valueChanged.connect(
            lambda t: self._view_at(s0 * (s1 / s0) ** float(t), c0 + (c1 - c0) * float(t))
        )
        self._glide = a
        a.start()

    # ---- the focus change ----------------------------------------------------------------
    def _picture(self, r: QtCore.QRectF) -> QtGui.QPixmap:
        k = max(self.transform().m11(), 0.5) * self.devicePixelRatioF()
        pix = QtGui.QPixmap(max(1, int(r.width() * k)), max(1, int(r.height() * k)))
        pix.fill(Qt.GlobalColor.transparent)
        back = self._scene.backgroundBrush()
        self._scene.setBackgroundBrush(Qt.BrushStyle.NoBrush)
        p = QtGui.QPainter(pix)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QtGui.QPainter.RenderHint.SmoothPixmapTransform)
        self._scene.render(
            p, R(0, 0, pix.width(), pix.height()), r, Qt.AspectRatioMode.IgnoreAspectRatio
        )
        p.end()
        self._scene.setBackgroundBrush(back)
        return pix

    def _pictures(self) -> dict[str, tuple[QtCore.QRectF, QtGui.QPixmap]]:
        self._drop_detail()
        self._drop_preview()
        return {
            n: (g.scene_outer(), self._picture(g.scene_outer())) for n, g in self.groups.items()
        }

    def _show_change(self, before: dict[str, tuple[QtCore.QRectF, QtGui.QPixmap]]) -> None:
        prefs = self.prefs
        phases = prefs.timeline(self.slow)  # one timing model (D68)
        after = {
            n: (g.scene_outer(), self._picture(g.scene_outer())) for n, g in self.groups.items()
        }
        nodes = list(self.groups.values())
        rest = [
            (i, i.opacity())
            for i in self._scene.items()
            if i.parentItem() is None and not isinstance(i, NodeGroup)
        ]
        for g in nodes:
            g.setOpacity(0.0)
        for i, _ in rest:
            i.setOpacity(0.0)
        ghosts = []
        popping = prefs.way == WAYS[2]
        if not popping:
            for n in set(before) | set(after):
                r0, p0 = before.get(n, (None, None))
                r1, p1 = after.get(n, (None, None))
                g0 = GhostItem(p0) if p0 is not None else None
                g1 = GhostItem(p1) if p1 is not None else None
                for gh in (g0, g1):
                    if gh is not None:
                        self._scene.addItem(gh)
                ghosts.append((g0, g1, r0 or r1, r1 or r0))
        s0 = self.transform().m11() or 1.0
        c0 = self.mapToScene(self.viewport().rect().center())
        s1, c1 = self._target()
        self._run = {
            "phases": phases,
            "ghosts": ghosts,
            "nodes": nodes,
            "rest": rest,
            "reached": set(),
            "arrived": False,
            "view": (s0, c0, s1, c1),
        }
        total = max(busy_ms(phases), 1.0)
        clock = QtCore.QVariantAnimation(
            self, duration=int(total), startValue=0.0, endValue=float(total)
        )
        clock.valueChanged.connect(lambda ms: self._tick(float(ms)))
        clock.finished.connect(self._finish)
        self._clock = clock
        clock.start()
        if self._clock is clock and clock.state() == QtCore.QAbstractAnimation.State.Running:
            self._tick(0.0)

    def _tick(self, ms: float) -> None:
        run = self._run
        if run is None:
            return
        phases = {p.step: p for p in run["phases"]}
        travel, look = phases["travel"], phases["look"]
        t = _ease(ms / travel.end) if travel.end > travel.start else 1.0
        if look.end > look.start:
            f = _ease((ms - look.start) / (look.end - look.start))
        else:
            f = 1.0 if ms >= look.start else 0.0
        if self.prefs.way == WAYS[0]:
            f = t
        for g0, g1, r0, r1 in run["ghosts"]:
            r = lerp_rect(r0, r1, t)
            if g0 is not None:
                g0.at(r)
                g0.setOpacity(1.0 - f if g1 is not None else 1.0 - t)
            if g1 is not None:
                g1.at(r)
                g1.setOpacity(f if g0 is not None else t)
        land = arrival(run["phases"])
        if ms >= land and not run["arrived"]:
            run["arrived"] = True
            for g0, g1, *_ in run["ghosts"]:
                for gh in (g0, g1):
                    if gh is not None and gh.scene() is self._scene:
                        self._scene.removeItem(gh)
            run["ghosts"] = []
            for g in run["nodes"]:
                g.setOpacity(1.0)
            self._reach("arrived")
        fade = phases["fade-in"]
        if run["arrived"]:
            k = (
                1.0
                if fade.end <= fade.start
                else min(max((ms - fade.start) / (fade.end - fade.start), 0.0), 1.0)
            )
            for i, o in run["rest"]:
                if i.scene() is self._scene:
                    i.setOpacity(o * k)
        glide = phases["glide"]
        if not self.camera_taken and view_moves(self.prefs.glide) and ms >= glide.start:
            s0, c0, s1, c1 = run["view"]
            g = (
                _ease((ms - glide.start) / (glide.end - glide.start))
                if glide.end > glide.start
                else 1.0
            )
            self._view_at(s0 * (s1 / s0) ** g, c0 + (c1 - c0) * g)
        # the steps this moment has reached, after it is drawn: a step held shows its start
        for key in ("travel", "look", "fade-in", "glide"):
            p = phases.get(key)
            due = run["arrived"] if key == "fade-in" else p is not None and ms >= p.start
            if due and key not in run["reached"]:
                run["reached"].add(key)
                if self._reach(key):
                    return

    def _reach(self, key: str) -> bool:
        """The change reached a step: say so; hold there if asked. True when held."""
        self.step_reached.emit(key)
        if key in HOLDABLE and key == self.hold and self._clock is not None:
            self._clock.pause()
            self.held.emit(key)
            return True
        return False

    def go_on(self) -> None:
        """Go on from the step the change is held at."""
        if (
            self._clock is not None
            and self._clock.state() == QtCore.QAbstractAnimation.State.Paused
        ):
            self.held.emit("")
            self._clock.resume()
            self._tick(float(self._clock.currentValue() or 0.0))

    def _finish(self) -> None:
        """End a change being shown: everything where it ends."""
        clock, run = self._clock, self._run
        self._clock, self._run = None, None
        if clock is not None:
            clock.stop()
            try:
                clock.valueChanged.disconnect()
                clock.finished.disconnect()
            except (RuntimeError, TypeError):
                pass
            clock.deleteLater()
        if run is None:
            return
        for g0, g1, *_ in run["ghosts"]:
            for gh in (g0, g1):
                if gh is not None and gh.scene() is self._scene:
                    self._scene.removeItem(gh)
        for g in run["nodes"]:
            if g.scene() is self._scene:
                g.setOpacity(1.0)
        for i, o in run["rest"]:
            if i.scene() is self._scene:
                i.setOpacity(o)
        if not self.camera_taken and view_moves(self.prefs.glide):
            s0, c0, s1, c1 = run["view"]
            self._view_at(s1, c1)
        self.step_reached.emit("done")

    @property
    def busy(self) -> bool:
        """A focus change is being shown."""
        return self._run is not None

    # ---- the person's hand on the camera (C5) --------------------------------------------
    def _take_camera(self) -> None:
        self.camera_taken = True
        if self._glide is not None:
            self._glide.stop()

    def wheelEvent(self, event) -> None:  # noqa: N802 - Qt's name
        self._take_camera()
        s = ZOOM_STEP ** event.angleDelta().y()
        self.scale(s, s)
        for o in self._overviews:
            o.viewport().update()

    def mousePressEvent(self, event) -> None:  # noqa: N802 - Qt's name
        if self.itemAt(event.position().toPoint()) is None:
            self._take_camera()  # a drag on the background: a pan by hand
        super().mousePressEvent(event)

    def scrollContentsBy(self, dx: int, dy: int) -> None:  # noqa: N802 - Qt's name
        super().scrollContentsBy(dx, dy)
        for o in self._overviews:
            o.viewport().update()

    def pan_to(self, at: QtCore.QPointF) -> None:
        """Centre on ``at`` by hand (the overview): the camera is the person's."""
        self._take_camera()
        self.centerOn(at)

    def showEvent(self, event) -> None:  # noqa: N802 - Qt's name
        super().showEvent(event)
        if not self._framed:  # its size is known now: the first frame
            QtCore.QTimer.singleShot(0, lambda: self._framed or self.aim(glide=False))

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt's name
        super().resizeEvent(event)
        if not self._framed and self.isVisible():
            self.aim(glide=False)

    def closeEvent(self, event) -> None:  # noqa: N802 - Qt's name
        self._finish()
        self._wait.stop()
        self._drop_detail()
        super().closeEvent(event)

    def overview(self, parent: QtWidgets.QWidget | None = None) -> Overview:
        o = Overview(self, parent)
        self._overviews.append(o)
        o.destroyed.connect(lambda *_: self._overviews.remove(o) if o in self._overviews else None)
        return o


class Overview(QtWidgets.QGraphicsView):
    """The mini-map: the whole query, small, with the main view's frame on it; a click or a drag
    in it pans the main view (by hand: the magnifier waits for the next click on something)."""

    SIZES = {"small": (260, 170), "large": (420, 280)}

    def __init__(self, main: AuthoringView, parent: QtWidgets.QWidget | None = None) -> None:
        super().__init__(main.scene(), parent)
        self.main = main
        self.setInteractive(False)
        self.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        thin, c = D.BORDER["thin"], D.COLOURS[D.scheme_of(SCHEME)]
        self.setStyleSheet(f"border: {thin}px solid {c['faded']}; background: {c['canvas']};")
        self.whole = QtCore.QRectF()
        self.set_size("small")

    def set_size(self, size: str) -> None:
        w, h = self.SIZES.get(size, self.SIZES["small"])
        self.setFixedSize(w, h)
        if not self.whole.isEmpty():
            self.refit(self.whole)

    def refit(self, whole: QtCore.QRectF) -> None:
        self.whole = QtCore.QRectF(whole)
        self.fitInView(whole, Qt.AspectRatioMode.KeepAspectRatio)
        self.viewport().update()

    def showEvent(self, event) -> None:  # noqa: N802 - Qt's name
        super().showEvent(event)
        self.refit(self.main.scene().itemsBoundingRect().adjusted(-60, -60, 60, 60))

    def drawForeground(self, p: QtGui.QPainter, _rect) -> None:  # noqa: N802 - Qt's name
        seen = self.main.mapToScene(self.main.viewport().rect()).boundingRect()
        p.setPen(QtGui.QPen(QtGui.QColor(AMBER), 0))
        p.setBrush(QtGui.QColor(*D.rgba_of(AMBER, 30)))
        p.drawRect(seen)

    def mousePressEvent(self, event) -> None:  # noqa: N802 - Qt's name
        self.main.pan_to(self.mapToScene(event.position().toPoint()))

    def mouseMoveEvent(self, event) -> None:  # noqa: N802 - Qt's name
        if event.buttons():
            self.main.pan_to(self.mapToScene(event.position().toPoint()))


class FocusSteps(QtWidgets.QWidget):
    """The focus change's steps: each lights as a change passes it; a step with a motion can be
    selected to hold the next change there, and clicked there to go on. Each says the motion it
    does, as now chosen, and its time."""

    def __init__(self, view: AuthoringView, parent: QtWidgets.QWidget | None = None) -> None:
        super().__init__(parent)
        self.view = view
        grid = QtWidgets.QGridLayout(self)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setVerticalSpacing(3)
        self.buttons: dict[str, QtWidgets.QPushButton] = {}
        self.motions: dict[str, QtWidgets.QLabel] = {}
        self.times: dict[str, QtWidgets.QLabel] = {}
        c = D.COLOURS[D.scheme_of(SCHEME)]
        now = D.mix(c["surface"], AMBER, 0.35)
        self.setStyleSheet(
            f"QPushButton {{ text-align: left; padding: {D.space(0)}px {D.space(1)}px;"
            " min-width: 150px; }"
            f"QPushButton:checked {{ border: {D.BORDER['thick']}px solid {AMBER}; }}"
            f'QPushButton[state="past"] {{ background: {c["accent-soft"]}; color: {WHITE}; }}'
            f'QPushButton[state="now"] {{ background: {now}; color: {WHITE}; }}'
        )
        for row, (key, title, _tune, what) in enumerate(STEPS):
            b = QtWidgets.QPushButton(title)
            b.setCheckable(key in HOLDABLE)
            b.setToolTip(
                what + (" - select it to hold the next change here" if key in HOLDABLE else "")
            )
            b.clicked.connect(lambda _=False, key=key: self._clicked(key))
            said = QtWidgets.QLabel()
            said.setStyleSheet("font-style: italic;")
            time = QtWidgets.QLabel()
            grid.addWidget(b, row, 0)
            grid.addWidget(said, row, 1)
            grid.addWidget(time, row, 2)
            self.buttons[key], self.motions[key], self.times[key] = b, said, time
        view.step_reached.connect(self.reached)
        view.held.connect(lambda key: key and self.reached(key))
        self.refresh()

    def refresh(self) -> None:
        """The motions and times as now chosen."""
        prefs = self.view.prefs
        for key, _title, tune, _what in STEPS:
            full = motion(key, prefs.way, prefs.glide)
            label = self.motions[key]
            label.setText(label.fontMetrics().elidedText(full, Qt.TextElideMode.ElideRight, 230))
            label.setToolTip(full)
            self.times[key].setText(f"{prefs.tuned(tune):g} ms" if tune else "")
            self.buttons[key].setChecked(self.view.hold == key)

    def reached(self, key: str) -> None:
        order = [k for k, *_ in STEPS]
        at = order.index(key) if key in order else -1
        for i, k in enumerate(order):
            b = self.buttons[k]
            b.setProperty("state", "now" if i == at else "past" if i < at else "")
            b.style().unpolish(b)
            b.style().polish(b)

    def _clicked(self, key: str) -> None:
        view = self.view
        if view.busy and view.hold == key:  # held here: go on
            self.buttons[key].setChecked(True)
            view.go_on()
            return
        view.hold = key if self.buttons[key].isChecked() and key in HOLDABLE else None
        for k, b in self.buttons.items():
            if k != key:
                b.setChecked(False)
        if view.hold:
            view.said.emit(
                f"the next change will hold at {self.buttons[key].text()}; "
                "click it again there to go on"
            )
