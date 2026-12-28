"""``Graphkit``: the scripting facade for consoles, scripts and hosts.

    gk = Graphkit(source=InMemorySource(graph))   # or Graphkit(widget=existing_widget)
    gk.show("PartDesign::Pad")                    # what to start from
    gk.expand("PartDesign::Pad")                  # next batch of neighbours
    gk.select("PartDesign::FeatureExtrude")
    gk.on_selection(print)                        # react to the user's clicks
    gk.use("mutators.toml", module="src/App/")    # a perspective: how the graph is shown
    gk.frame(*gk.selected)                        # fit nodes in the view
    gk.viewpoint("face-zy"); gk.pivot(yaw=-30)    # turn an arranged perspective
    gk.trail.describe(); gk.back(2)               # the steps so far; undo two
    gk.save("calls into DocumentObject", tags=["test-bed"])   # needs gk.perspectives
    gk.show_text("Function:...")                  # its source in a read-only viewer beside it
    gk.overlay(values); gk.highlight(*ids)        # results on nodes, a lens marked (D26)
    gk.load_schema(); gk.use_walk({"focus": {"label": "Function"}, "steps": [...]})   # D35
    gk.rule_sets(); gk.show_rule_set("check-then-do")   # D65: an intent; composite rules run

Every call goes through the wrapped ``GraphWidget`` (decision D10), so what a script does and
what a user does in the window stay one and the same state.

Each operation (show, query, expand, select, use, viewpoint, pivot, frame) is a step in
``gk.trail`` (graphkit-core's ``Trail``), with the selection and the perspective after it, so
``back`` can undo steps and ``save`` keeps where a session got to. graphkit-core's
``graph_tools`` offer the same operations to a model.
"""

from __future__ import annotations

import threading
from collections.abc import Callable, Iterable, Mapping
from dataclasses import replace
from pathlib import Path
from typing import Any

from graphkit_core.backstage import (
    Backstage,
    EdgeWhy,
    TemplateStore,
    Trace,
    Tuning,
    TuningStore,
    WalkTemplate,
    Why,
    template_from,
    trace,
    tune,
)
from graphkit_core.model import Direction, Graph, GraphChange, Node, TypeRegistry
from graphkit_core.node_text import NodeText, TextProvider, TextState
from graphkit_core.perspective import (
    Camera,
    Looks,
    Outcome,
    Perspective,
    PerspectiveStore,
    RuleSet,
    Selection,
    Trail,
    composed,
    load,
    parse,
    show_in,
    to_dict,
)
from graphkit_core.perspective.compose_rules import PRESENTED
from graphkit_core.perspective.compose_rules import copy as copy_graph
from graphkit_core.schema import Schema, SchemaStore, parse_walk
from graphkit_core.sources import DEFAULT_LIMIT, Expansion, GraphEdit, GraphSource

from qt_graphkit.widgets import GraphWidget


class Graphkit:
    def __init__(
        self,
        widget: GraphWidget | None = None,
        *,
        source: GraphSource | None = None,
        types: TypeRegistry | None = None,
        limit: int = DEFAULT_LIMIT,
    ) -> None:
        self.widget = widget if widget is not None else GraphWidget(types=types, limit=limit)
        self.trail = Trail()
        self.perspectives: PerspectiveStore | None = None  # where save() writes; set by a host
        self.tuning_sets: TuningStore | None = None  # where save_tunings() writes (D32)
        self.tunings: list[Tuning] = []  # made since the last save_tunings / clear
        self.schema: Schema | None = None  # the open source's, once loaded (D35)
        self.schema_store: SchemaStore | None = None  # where load_schema caches it
        self.walk_templates: TemplateStore | None = None  # walks to start from (D35, slice 4)
        # who drives the tool call running now: a host sets it around each call ("chat", or
        # "agent" through its editor link), so the trail marks the steps it makes (D35)
        self.driver: str = ""
        self.open_card: str | None = None  # the backstage card open in a backstage window
        self._fitting: tuple[tuple, tuple[WalkTemplate, ...]] = ((), ())
        self.walk: dict[str, Any] | None = None  # the walk in use (D35), its results shown
        self.rings: dict[str, int] = {}  # node id -> ring, from the walk's results
        self._walk_pending = False  # a walk's load is on its way: its results set the rings
        self._walk_again = False  # the walk changed while the view was busy: load it again
        self._backstage_listeners: list[Callable[[], None]] = []
        self._replaying = False
        # D65: while a rule set's composite rules show the graph, the facts they started from
        self._facts: Graph | None = None
        self.outcome: Outcome | None = None  # what the chosen rule set's rules did
        self._rule_set_listeners: list[Callable[[Outcome], None]] = []
        self.widget.loaded.connect(self._loaded)
        self.widget.schema_ready.connect(self._schema_ready)
        if source is not None:
            self.open(source)

    def __repr__(self) -> str:
        src = self.widget.explorer.source.describe().name if self.widget.explorer else "none"
        return f"<Graphkit source={src!r} nodes={len(self.graph)} selected={len(self.selected)}>"

    # ---- state -------------------------------------------------------------------------
    @property
    def graph(self) -> Graph:
        """The graph on screen (a bounded part of the source)."""
        return self.widget.graph

    @property
    def selected(self) -> list[str]:
        return self.widget.selected_ids()

    @property
    def selected_edges(self) -> list[str]:
        """The edges whose connections are selected (D37); one connection may draw several."""
        return self.widget.sync.selected_edges()

    def select_edges(self, *edge_ids: str) -> None:
        """Select the connections drawing these edges."""
        self.widget.sync.select_edges(edge_ids)

    def node(self, node_id: str) -> Node:
        return self.graph.node(node_id)

    def describe_source(self):
        """The open source's description (name, types, named queries), or None."""
        return self.widget.explorer.source.describe() if self.widget.explorer else None

    def nodes(self, type: str | None = None) -> list[Node]:  # noqa: A002 - reads naturally
        return [n for n in self.graph.nodes.values() if type is None or n.type == type]

    def neighbours(
        self, node_id: str, direction: Direction = "both", types: Iterable[str] | None = None
    ) -> list[str]:
        """Neighbours on screen; ``expand`` fetches more from the source."""
        return self.graph.neighbors(node_id, direction, types)

    # ---- actions -----------------------------------------------------------------------
    def open(self, source: GraphSource, text: TextProvider | None = None) -> Graphkit:
        """Show ``source``; ``text`` says which of its nodes have text (graphkit-core's
        ``node_text``; a source config entry's ``text`` builds one)."""
        self._facts, self.outcome = None, None
        self.widget.set_source(source, text)
        self.schema, self.walk, self.rings = None, None, {}
        self._walk_pending = self._walk_again = False
        self._backstage_changed()
        return self

    def canonical(self, node_id: str) -> str:
        """The model id for ``node_id``: as given when it is shown or the source cannot say,
        else what the source makes of it (a Neo4j source finds a bare key, such as a codegraph
        ``uid``, in any mapped label). KeyError when the source has no such node."""
        if node_id in self.graph:
            return node_id
        explorer = self.widget.explorer
        find = getattr(explorer.source if explorer is not None else None, "canonical", None)
        return find(node_id) if find is not None else node_id

    def _known(self, node_ids: Iterable[str]) -> list[str]:
        """``canonical`` for each id, keeping the ones the source cannot place as given."""
        out = []
        for i in node_ids:
            try:
                out.append(self.canonical(i))
            except KeyError:
                out.append(i)
        return out

    def show(self, *seeds: str, replace: bool = True, **kwargs) -> list[str]:
        """Show the seeds (and, with depth=, their surroundings); returns the ids shown.
        A seed may be a bare key the source knows (``canonical``)."""
        seeds = tuple(self.canonical(s) for s in seeds)
        kwargs.setdefault("depth", 0)
        self.widget.load(seeds, replace=replace, **kwargs)
        self._record("show", seeds=list(seeds), replace=replace, **kwargs)
        return list(self.graph.nodes)

    def query(self, name: str, **params) -> list[str]:
        """Run a source's named query (see the source's describe().queries)."""
        self.widget.load((), named=name, params=params)
        self._record("query", name=name, params=params)
        return list(self.graph.nodes)

    def expand(
        self,
        node_id: str,
        direction: Direction = "both",
        types: Iterable[str] | None = None,
        limit: int | None = None,
    ) -> Expansion:
        node_id = self._known([node_id])[0]
        expansion = self.widget.expand(node_id, direction=direction, edge_types=types, limit=limit)
        self._record("expand", node_id=node_id, direction=direction)
        return expansion

    def set(self, node_id: str, **properties) -> Node:
        """Write properties back to the source (where it allows them) and show them."""
        if node_id not in self.graph:
            raise KeyError(f"{node_id!r} is not shown")
        return self.widget.apply(GraphEdit(node_id, properties))

    def hide(self, *node_ids: str) -> None:
        self.widget.hide(node_ids)

    def select(self, *node_ids: str, replace: bool = True) -> None:
        node_ids = tuple(self._known(node_ids))
        self.widget.select(node_ids, replace)
        self._record("select", node_ids=list(node_ids), replace=replace)

    def layout(self) -> None:
        self.widget.layout_graph()

    # ---- lenses (D26) ------------------------------------------------------------------
    def overlay(self, values: Mapping[str, Mapping[str, Any]] | None) -> None:
        """Show values on nodes that are not theirs (node id -> values, e.g. a results
        collection's answers named by job; None clears). Rules, cards, the property panel
        and the ``node`` tool see them; the source and the model graph never do."""
        self.widget.set_overlay(values)

    def overlay_of(self, node_id: str) -> dict[str, Any]:
        return self.widget.overlay_of(node_id)

    def highlight(self, *node_ids: str) -> None:
        """Draw these nodes highlighted (none: no highlight)."""
        self.widget.set_highlight(node_ids)

    @property
    def highlighted(self) -> frozenset[str]:
        return self.widget.sync.highlighted

    def lens_members(self, find: Callable[[tuple[str, ...]], Mapping[str, Any]] | None) -> None:
        """How the host finds named lenses' members, for rules matching ``lens = "..."``."""
        self.widget.set_lens_members(find)

    def frame(self, *node_ids: str) -> None:
        """Fit these nodes in the view (none: everything shown)."""
        node_ids = tuple(self._known(node_ids))
        self.widget.frame(node_ids)
        self._record("frame", node_ids=list(node_ids))

    def fit_all(self) -> bool:
        """Zoom and pan so that everything shown fills the view, with a small margin."""
        fitted = self.widget.fit_all()
        self._record("fit_all")
        return fitted

    def follow_changes(self, on: bool | None = None) -> bool:
        """ "Follow changes" (D65): whether the layout reflows when what is shown changes
        shape and the view fits it again (until the person takes the camera); ``on`` sets
        it. Returns the setting."""
        sync = self.widget.sync
        if on is not None and on != sync.live.situation.follow:
            sync.set_follow(on)
            self._record("follow_changes", on=on)
        return sync.live.situation.follow

    def clear_links(self, on: bool | None = None) -> bool:
        """Whether lines run through the gaps between nodes, not behind them (D92; the view
        setting ``view.layout.clear_links``); ``on`` sets it. Returns the setting. For a switch:
        no step of the trail and no tuning, unlike ``tune``. It shows in the layered layout only
        (``layered``)."""
        sync = self.widget.sync
        if on is not None and bool(on) != sync.clear_links:
            sync.set_settings(replace(sync.settings, clear_links=bool(on)))
            self._backstage_changed()
        return sync.clear_links

    @property
    def layered(self) -> bool:
        """Whether the layered layout places the nodes now, not a perspective or the host; the
        widget's ``layered_changed`` tells when that turns."""
        return self.widget.sync.layered

    def follow(self, cursor: str, *phantoms: str, rich: Iterable[str] = (), whole: bool = False):
        """Glide to what matters now around the cursor (D62's framing): the cursor, the nodes
        standing for its phantoms, the other rich cards; the frame chosen, or None."""
        cursor = self.canonical(cursor)
        frame = self.widget.follow(cursor, self._known(phantoms), self._known(rich), whole=whole)
        self._record("follow", cursor=cursor, phantoms=list(phantoms), rich=list(rich), whole=whole)
        return frame

    def packed(
        self,
        root: str | None,
        children: Mapping[str, Iterable[str]] | None = None,
        *,
        rich: Iterable[str] = (),
        cursor: str | None = None,
    ) -> None:
        """Lay the shown nodes out as a packed tree from ``root`` (D62); None: the usual layout."""
        kids = {k: list(v) for k, v in (children or {}).items()}
        self.widget.packed(root, kids, rich=tuple(rich), cursor=cursor)
        self._record("packed", root=root, children=kids, rich=list(rich), cursor=cursor)

    # ---- text viewers ------------------------------------------------------------------
    def text_state(self, node_id: str) -> TextState:
        return self.widget.text_state(node_id)

    def node_text(self, node_id: str) -> NodeText:
        """A shown node's text (Markdown), e.g. a function's numbered source."""
        return self.widget.node_text(node_id)

    def show_text(self, *node_ids: str, inside: bool | None = None) -> dict[str, str]:
        """Show these nodes' text read-only (none given: the selected ones), in a viewer
        beside each or (``inside``) in the node itself (None: the widget's ``text_inside``);
        returns why not, for nodes without text."""
        ids = list(node_ids) or self.selected
        refused = self.widget.show_text(ids, inside)
        self._record("show_text", node_ids=ids, inside=inside)
        return refused

    def hide_text(self, *node_ids: str) -> None:
        """Close these nodes' text viewers (none given: all)."""
        self.widget.hide_text(node_ids)
        self._record("hide_text", node_ids=list(node_ids))

    @property
    def texts_shown(self) -> list[str]:
        return self.widget.texts_shown()

    def screenshot(self, max_side: int = 1280) -> bytes:
        """The graph view as PNG bytes, its longer side at most ``max_side`` pixels."""
        return self.widget.screenshot(max_side)

    # ---- perspectives (D25) ------------------------------------------------------------
    def use(
        self,
        perspective: Perspective | str | Path | Mapping[str, Any] | None,
        *,
        fetch: bool = True,
        **params,
    ) -> Looks:
        """Show the graph under a perspective: a ``Perspective``, a TOML file's path, a saved
        perspective's name (``gk.perspectives``), or its dict form; ``params`` fill its
        placeholders. None goes back to the types' styles. ``fetch=False`` restyles what is
        shown without running the perspective's selection. A perspective kept with a rule set
        chosen shows it, once its nodes are there. Returns the resolved looks."""
        if isinstance(perspective, str | Path):
            saved = self.perspectives
            if saved is not None and isinstance(perspective, str) and perspective in saved.names():
                perspective = saved.load(perspective)
            else:
                perspective = load(perspective)
        elif isinstance(perspective, Mapping):
            perspective = parse(perspective)
        self._back_to_facts()
        chosen = perspective.chosen if fetch and perspective is not None else None
        if chosen is not None:
            perspective = perspective.choose(None)  # its composites need the nodes first
        looks = self.widget.set_perspective(perspective, fetch=fetch, **params)
        name = perspective.name if perspective is not None else None
        self._record("use", perspective=name, **params)
        if chosen is not None:
            self.show_rule_set(chosen)
            return self.looks
        return looks

    # ---- rule sets (D65) ----------------------------------------------------------------
    @property
    def facts(self) -> Graph:
        """The graph as its source gave it: while composite rules show it, what they started
        from; otherwise the graph on screen."""
        return self._facts if self._facts is not None else self.graph

    def rule_sets(self) -> list[RuleSet]:
        """The perspective's rule sets that fit what is shown (every node type each applies to
        is present); the person chooses one (its intent)."""
        p = self.perspective
        types = {n.type for n in self.facts.nodes.values()}
        return [s for s in (p.rule_sets if p is not None else ()) if s.fits(types)]

    def show_rule_set(self, name: str | None) -> Outcome:
        """Choose the rule set ``name`` of the perspective in use (None: none): its look rules
        come into force and its composite rules show the facts, worked out on a copy (D56).
        Returns what they did, near misses included; listeners (``on_rule_set``) hear it."""
        p = self.perspective
        if p is None:
            raise RuntimeError("no perspective in use: no rule sets to choose from")
        chosen = p.choose(name)
        facts = self.facts if self._facts is not None else copy_graph(self.graph)
        rules = chosen.composing
        outcome = composed(facts, rules)
        self._facts = facts if rules else None
        show_in(self.graph, outcome.graph)
        self.widget.set_perspective(chosen, fetch=False)
        self.outcome = outcome
        self._record("rule_set", name=name)
        for listener in list(self._rule_set_listeners):
            listener(outcome)
        return outcome

    def on_rule_set(self, callback: Callable[[Outcome], None]) -> Callable[[], None]:
        """Call ``callback(outcome)`` after each ``show_rule_set``; returns an unsubscribe."""
        self._rule_set_listeners.append(callback)
        return lambda: self._rule_set_listeners.remove(callback)

    def on_row(self, callback: Callable[[str, int, list[str]], None]) -> Callable[[], None]:
        """Call ``callback(node_id, row, nodes)`` when a row of a repeat form is clicked:
        the box, the row's index and the nodes the row stands for (D66: a host shows their
        code). Returns an unsubscribe."""

        def heard(node_id: str, row: int) -> None:
            node = self.graph.nodes.get(node_id)
            presented = node.properties.get(PRESENTED) if node is not None else None
            rows = presented.get("rows") if isinstance(presented, Mapping) else None
            nodes = list(rows[row].get("nodes") or []) if rows and row < len(rows) else []
            callback(node_id, row, nodes)

        listeners = self.widget.sync.row_listeners
        listeners.append(heard)
        return lambda: listeners.remove(heard)

    def _back_to_facts(self) -> None:
        """Show the facts again, if composite rules were showing them."""
        if self._facts is not None:
            facts, self._facts, self.outcome = self._facts, None, None
            show_in(self.graph, facts)

    def viewpoint(self, name: str) -> bool:
        """Turn an arranged perspective to a named viewpoint: face-xy (x across, y down),
        face-zy (z across), face-xz (from above) or oblique. False when nothing is arranged."""
        turned = self.widget.viewpoint(name)
        if turned:
            self._record("viewpoint", name=name)
        return turned

    def pivot(self, yaw: float = 0.0, pitch: float = 0.0) -> bool:
        """Orbit the camera's target (the focus) by ``yaw`` / ``pitch`` degrees."""
        turned = self.widget.pivot(yaw, pitch)
        if turned:
            self._record("pivot", yaw=yaw, pitch=pitch)
        return turned

    # ---- backstage: the view's own state, tuned (D32) ------------------------------------
    @property
    def backstage(self) -> Backstage:
        """What a backstage window shows and tunes: the perspective in use (dict form, with the
        camera where the view is turned) and the view's settings."""
        p = self.perspective
        snap = to_dict(p, self.camera) if p is not None else None
        return Backstage(snap, self.widget.sync.settings, self.walk, self.schema, self._templates())

    def _templates(self) -> tuple[WalkTemplate, ...]:
        """The walk templates that fit the source's schema, read again only when the folders
        or the schema change."""
        store = self.walk_templates
        if store is None:
            return ()
        folders = [store.root, *store.builtin]
        key = (
            id(store),
            id(self.schema),
            tuple(f.stat().st_mtime_ns if f.is_dir() else 0 for f in folders),
        )
        if self._fitting[0] != key:
            self._fitting = (key, tuple(store.fitting(self.schema)))
        return self._fitting[1]

    def tune(self, path: str, value: Any, by: str = "") -> Tuning:
        """Set one value of the backstage (``pose.gap``, ``rules[2].opacity``,
        ``selection.args.members``, ``view.steps.move``, ``walk.steps[0].keep``), checked
        whole; the view follows at once and the change is a step of the trail, marked with who
        made it (``by``: "" the person, "chat" a model in tandem; left out, ``driver``). Raises
        TuningError saying what is allowed."""
        new, tuning = tune(self.backstage, path, value)
        if path == "walk" or path.startswith("walk."):
            self.use_walk(new.walk, record=False)
        elif path.startswith("view."):
            self.widget.sync.set_settings(new.settings)
        else:  # a changed argument runs the query again; anything else restyles what is shown
            fetch = path.startswith("selection.")
            self.widget.set_perspective(parse(new.perspective), fetch=fetch)
        self.tunings.append(tuning)
        self._record("tune", by, path=path, before=tuning.before, after=tuning.after)
        return tuning

    # ---- walks and the schema (D35) -----------------------------------------------------
    def use_walk(
        self, walk: Mapping[str, Any] | None, *, wait: bool = False, record: bool = True
    ) -> None:
        """Run a walk (its dict form) and show its results in the plain view, the view in its
        results role; None ends the walk (what it showed stays). Checked against the schema
        when it is loaded (raises WalkError). ``wait``: on this thread, before returning."""
        if walk is None:
            self.walk, self.rings = None, {}
            self._walk_pending = self._walk_again = False
        else:
            self.walk = parse_walk(walk, self.schema).to_dict()
            if self.perspective is not None:
                self.widget.set_perspective(None, fetch=False)
            self._walk_pending = True
            if wait:
                self.widget.load(walk=self.walk)
            elif not self.widget.load_async(walk=self.walk):
                self._walk_again = True  # busy (an earlier edit's load): run it once that lands
        if record:
            self._record("walk", walk=self.walk)
        self._backstage_changed()

    @property
    def ring_counts(self) -> list[int]:
        """How many nodes each ring of the walk's results holds (ring 0: the focus)."""
        out: list[int] = []
        for r in self.rings.values():
            out += [0] * (r + 1 - len(out))
            out[r] += 1
        return out

    def _loaded(self, sub) -> None:
        if self._walk_pending:
            self.rings = dict(sub.rings)
            if self._walk_again and self.walk is not None:  # a later edit waits: run it now
                self._walk_again = False
                if self.widget.load_async(walk=self.walk):
                    self._backstage_changed()
                    return
            self._walk_pending = self._walk_again = False
        elif self.walk is not None:  # another query replaced the walk's results
            self.walk, self.rings = None, {}
        else:
            return
        self._backstage_changed()

    def load_schema(self, *, wait: bool = False, refresh: bool = False) -> Schema | None:
        """The open source's schema (D35): from ``schema_store`` when it was probed at the
        source's revision, else probed (on a worker thread unless ``wait``) and cached.
        None when the source cannot be probed. Without ``wait`` it arrives later: listen with
        ``on_backstage``."""
        explorer = self.widget.explorer
        source = explorer.source if explorer is not None else None
        if source is None or not callable(getattr(source, "probe", None)):
            return None
        store = self.schema_store

        def fetch():
            name = source.describe().name
            project = str(getattr(source, "defaults", {}).get("project", ""))
            revision = getattr(source, "revision", None)
            rev = (revision() or "") if callable(revision) else ""
            if store is not None and not refresh:
                cached = store.load(name, project, rev)
                if cached is not None:
                    return cached
            schema = source.probe()
            if store is not None:
                store.save(schema)
            return schema

        if wait:
            self._schema_ready((source, fetch()))
            return self.schema

        def work() -> None:
            try:
                result = fetch()
            except Exception as exc:  # noqa: BLE001 - reported on the GUI thread
                result = exc
            self.widget.schema_ready.emit((source, result))

        threading.Thread(target=work, name="probe schema", daemon=True).start()
        return None

    def _schema_ready(self, delivered) -> None:
        source, result = delivered
        explorer = self.widget.explorer
        if explorer is None or explorer.source is not source:
            return  # another source was opened meanwhile
        if isinstance(result, Exception):
            self.widget.status.setText(f"schema: {type(result).__name__}: {result}")
            return
        self.schema = result
        self._backstage_changed()

    def on_backstage(self, callback: Callable[[], None]) -> Callable[[], None]:
        """Call ``callback()`` when the backstage changes without a step of the trail: a walk's
        results arrived, the schema loaded, another query replaced a walk, clear links were
        switched."""
        self._backstage_listeners.append(callback)
        return lambda: self._backstage_listeners.remove(callback)

    def _backstage_changed(self) -> None:
        for callback in list(self._backstage_listeners):
            callback()

    def why(self, node_id: str) -> Why | None:
        """How a shown node got its look: the rules that matched, its tier, its port, its form."""
        node = self.graph.nodes.get(node_id)
        if node is None:
            return None
        sync = self.widget.sync
        rolled = sync._rolled_out and sync.plain
        look = sync.looks.nodes.get(node_id) if sync.looks is not None else None
        if look is None:
            return Why(node_id, node.label, rolled_out=rolled)
        form = "card" if rolled else look.form
        return Why(
            node_id, node.label, look.rules, look.tier, look.distance, look.port, form, rolled
        )

    def trace(self, node_id: str) -> Trace | None:
        """How a shown node came to be shown as it is (D35): back along the walk to its focus
        (or from the query), then its look."""
        return trace(self.backstage, self.graph, self.rings, node_id, self.why(node_id))

    def edge_why(self, edge_ids: list[str]) -> EdgeWhy | None:
        """An edge selected in the view, for the backstage's Edge card and its guideposts:
        the first edge's type and ends, and how many of the given edges share them (D37)."""
        edges = [self.graph.edges[e] for e in edge_ids if e in self.graph.edges]
        if not edges:
            return None
        e = edges[0]
        same = [x for x in edges if (x.type, x.source, x.target) == (e.type, e.source, e.target)]
        a, b = self.graph.nodes.get(e.source), self.graph.nodes.get(e.target)
        return EdgeWhy(
            e.type,
            e.source,
            e.target,
            a.label if a else e.source,
            b.label if b else e.target,
            a.type if a else "",
            b.type if b else "",
            len(same),
        )

    def save_tunings(self, name: str, description: str = "", overwrite: bool = False) -> Path:
        """Keep the tunings made so far, and the state they reached, as a named tuning set in
        ``gk.tuning_sets``; returns its file. The list starts again empty."""
        if self.tuning_sets is None:
            raise RuntimeError("gk.tuning_sets is not set: no place to save tuning sets")
        path = self.tuning_sets.save(name, self.tunings, self.backstage, description, overwrite)
        self.tunings = []
        return path

    def save_walk_template(self, name: str, description: str = "", overwrite: bool = False) -> Path:
        """Keep the walk in use as a template in ``gk.walk_templates`` (the values its focus
        matches on become parameters); returns its file."""
        if self.walk is None:
            raise RuntimeError("no walk in use: nothing to keep")
        if self.walk_templates is None:
            raise RuntimeError("gk.walk_templates is not set: no place to save templates")
        return self.walk_templates.save(template_from(self.walk, name, description), overwrite)

    # ---- the trail ---------------------------------------------------------------------
    def back(self, steps: int = 1) -> Perspective | None:
        """Undo the last ``steps`` steps: the perspective, the camera and the selection go back
        to how they were after the step now last. The nodes loaded stay (nothing is fetched)."""
        step = self.trail.back(steps)
        self._replaying = True
        try:
            p = parse(step.perspective).bind() if step and step.perspective else None
            self.widget.set_perspective(p, fetch=False)
            self.widget.select(step.selected if step else ())
        finally:
            self._replaying = False
        return self.perspective

    def save(
        self,
        name: str | None = None,
        description: str | None = None,
        tags: Iterable[str] | None = None,
        overwrite: bool = False,
        *,
        nodes: bool = False,
        source: str = "",
    ) -> Path:
        """Keep the perspective in use, with the camera where the view is turned, in
        ``gk.perspectives``; returns the file. ``nodes``: keep which nodes are shown too, from
        ``source`` (D77); then it works with no perspective in use, under a ``name``."""
        if self.perspectives is None:
            raise RuntimeError("gk.perspectives is not set: no place to save perspectives")
        perspective = self.keeping(source, name or "") if nodes else self.perspective
        if perspective is None:
            raise RuntimeError("no perspective in use: nothing to save")
        path = self.perspectives.save(
            perspective,
            self.camera,
            name,
            description,
            list(tags) if tags is not None else None,
            overwrite,
        )
        if nodes:  # the view is now that perspective: nothing in it is drawn or placed again
            kept = self.perspectives.load(path.stem)
            self.widget.sync.perspective = replace(
                perspective, name=kept.name, description=kept.description, tags=kept.tags
            )
        return path

    def findable(self) -> tuple[list[str], int]:
        """The nodes shown that the source can show again, and how many it cannot (a query
        computed them)."""
        shown = list(self.facts.nodes)
        explorer = self.widget.explorer
        found = explorer.known(shown) if explorer is not None else []
        return found, len(shown) - len(found)

    def keeping(self, source: str = "", name: str = "") -> Perspective:
        """The perspective in use, or one named ``name`` when there is none, that shows the
        nodes shown now (D77). While they are just what its own query or lenses brought, it
        keeps those: they bring the same nodes, and new ones as the source grows."""
        p = self.perspective
        sel = p.selection if p is not None else None
        if sel is not None and self.widget.shows_fetched(sel, self.facts.nodes):
            return p
        found, _ = self.findable()
        if not found:
            if p is not None:
                return p  # its look, and what it selects itself
            raise RuntimeError("nothing is shown that can be kept")
        kept = Selection(nodes=tuple(found), source=source)
        if p is None:
            return Perspective(name or "untitled", selection=kept)
        return replace(p, selection=kept)

    def _record(self, op: str, by: str = "", **args) -> None:
        if self._replaying:
            return
        p = self.perspective
        snap = to_dict(p, self.camera) if p is not None else None
        self.trail.record(op, args, self.selected, snap, by or self.driver)

    @property
    def camera(self) -> Camera | None:
        """Where an arranged perspective is seen from now (None: nothing arranged)."""
        return self.widget.sync.camera

    @property
    def perspective(self) -> Perspective | None:
        """The perspective in use, with its parameters filled in."""
        return self.widget.sync.perspective

    @property
    def looks(self) -> Looks | None:
        """What each shown node and edge looks like now."""
        return self.widget.sync.looks

    # ---- listening ---------------------------------------------------------------------
    def on_selection(self, callback: Callable[[list[str]], None]) -> Callable[[], None]:
        """Call ``callback(selected ids)`` on every selection change; returns an unsubscribe."""
        self.widget.selection_changed.connect(callback)
        return lambda: self.widget.selection_changed.disconnect(callback)

    def on_edge_selection(self, callback: Callable[[list[str]], None]) -> Callable[[], None]:
        """Call ``callback(selected edge ids)`` when the selected connections change (D37)."""
        self.widget.edge_selection_changed.connect(callback)
        return lambda: self.widget.edge_selection_changed.disconnect(callback)

    def on_change(self, callback: Callable[[GraphChange], None]) -> Callable[[], None]:
        """Call ``callback(change)`` whenever the graph on screen changes."""
        return self.graph.subscribe(callback)
