"""Keep a NodeGraphQt scene in step with a model ``Graph``, incrementally.

``ViewSync`` subscribes to the graph and applies each ``GraphChange`` to the scene: nodes are
created with their type's ports, colour and title; edges become port connections; removals
undo exactly what was added. The model stays the source of truth - the scene is a projection
of it, so nothing here pushes onto NodeGraphQt's undo stack (``push_undo=False``).

NodeGraphQt connects ports, not typed edges: two edges between the same pair of ports share
one drawn connection. The sync counts edges per port pair, so a connection is removed only
when its last edge goes.

A perspective (D25) sets how nodes and edges look: ``set_perspective`` resolves it against the
graph with graphkit-core and draws the result; every change to the graph (and, when a rule
matches on it, to the selection) is resolved again. Without one, the types' styles apply.
A perspective with an arrangement gives every node a world position (x, y, z); the sync
projects them through the camera (graphkit-core's ``project``) in place of the layered layout,
and ``set_camera`` pivots, re-projecting each frame of the move. It draws the arrangement's
labels (axis titles, band names, rank steps), and fades edges and an axis's labels as they
turn to point at the viewer. When the focus or the perspective changes, nodes glide to their
new places.

A node's text (graphkit-core's ``node_text``) can be shown beside it in a read-only text viewer
(``show_text``): a scene node of its own, joined to its owner, placed by the layout. It is not
in the model graph: tools, queries and perspectives see only the source's nodes.

Lenses (D26): ``set_overlay`` gives nodes values that are not theirs (a results collection's
answers, named by job), which rules and cards see as properties and the model graph never holds;
``lens_members`` (set by the host) finds the members of the lenses a perspective's rules name;
``set_highlight`` draws nodes with a highlight border. All three may name a node by its id or by
its bare key (a codegraph ``uid``, where the id is ``<type>:<key>``).
"""

from __future__ import annotations

import time
from bisect import bisect_left, bisect_right
from collections import Counter
from collections.abc import Callable, Iterable, Mapping
from itertools import pairwise
from typing import Any

from graphkit_core.live import LiveChange, LiveGraph
from graphkit_core.model import (
    Edge,
    Graph,
    GraphChange,
    Node,
    NodeType,
    PortDirection,
    TypeRegistry,
    brief,
    edge_label,
    layered_layout,
)
from graphkit_core.model.framing import FLOOR, Frame, Rect
from graphkit_core.model.framing import frame as choose_frame
from graphkit_core.perspective import (
    Camera,
    Detail,
    Label,
    Looks,
    NodeLook,
    Perspective,
    ViewSettings,
    detail_lines,
    end_on_opacity,
    foreshortening,
    project,
    rolled_out,
)
from graphkit_core.segments import Shape, flow

from qt_graphkit._qt import QtCore, QtGui, QtWidgets
from qt_graphkit.view._engine import NodeGraphQt
from qt_graphkit.view.items import (
    PORT_SIDES,
    GraphkitNodeItem,
)
from qt_graphkit.view.lines import Route, new_node_graph
from qt_graphkit.view.pan import DragPan
from qt_graphkit.view.pick import EdgePick
from qt_graphkit.view.text_viewer import VIEWER_TYPE, TextPanel, TextViewerNode, WheelScroll

IDENTIFIER = "qt_graphkit"
VIEWER_GAP = 60.0  # between a node and its text viewer, in an arranged view
LABEL_COLOR = (170, 170, 170)
Z_LABEL = -10.0  # below pipes and nodes
Z_BOX = -30.0  # containers below labels, the inner ones above the outer (D30)
BOX_RADIUS = 10.0
NO_GRID = NodeGraphQt.constants.ViewerEnum.GRID_DISPLAY_NONE.value  # a plane's picture: no grid
# A host's layout: (each node's drawn size) -> (top-left corners, boxes in scene coordinates)
Placer = Callable[
    [Callable[[str], tuple[float, float]]],
    tuple[Mapping[str, tuple[float, float]], Iterable[Any]],
]
FIT_MARGIN = 24  # px between everything shown and the view's edge, when fitting it all
ZOOM_KEY_STEP = 1.12  # one press of Ctrl+plus over the graph: one turn of the wheel
FIT_MAX_SCALE = 1.5  # fitting a few nodes never zooms in further than this
# A change, animated: the nodes leaving fade out, then the rest move to their new places (and
# the view to fit them), then the new nodes fade in where they belong.
PROXY_BELOW = 70.0  # NodeGraphQt's own threshold
FOLLOW_MS = 900  # follow(): the glide to the next frame (D62)
PHASE_MS = (1000, 1000, 1000)  # out, move, in: each step's length (ViewSync.phase_ms)
# each step starts this far (a fraction of the step before) before the one before it ends, so
# the change flows on rather than pausing while the last of a fade or a glide plays out
PHASE_OVERLAP = 0.35
ASIDE = 5.0  # lines that share a course run at most this far beside it (D92)
RANK_GAP, NODE_GAP = 170.0, 44.0  # the layered layout: between ranks, between nodes
_DIRECTION = NodeGraphQt.constants.LayoutDirectionEnum


class GraphkitNode(NodeGraphQt.BaseNode):
    """One generic scene node; its ports, title and colour come from the model's NodeType."""

    __identifier__ = IDENTIFIER
    NODE_NAME = "node"

    def __init__(self, qgraphics_item=None):
        super().__init__(qgraphics_item or GraphkitNodeItem)

    def get_property(self, name):
        if name in ("color", "border_color", "text_color"):  # the look's, not a copy of it
            return getattr(self.view, name)
        return super().get_property(name)

    def color(self):
        return self.view.color[:3]


NODE_TYPE = f"{IDENTIFIER}.{GraphkitNode.__name__}"


class NodeMenu(QtCore.QObject):
    """Event filter on the viewport: a right click on a node opens the menu the sync's
    fillers build (``ViewSync.on_node_menu``); elsewhere NodeGraphQt's own menus apply."""

    def __init__(self, sync: ViewSync) -> None:
        viewer = sync.node_graph.viewer()
        super().__init__(viewer)
        self.sync, self.viewer = sync, viewer

    @classmethod
    def install(cls, sync: ViewSync) -> NodeMenu:
        f = cls(sync)
        f.viewer.viewport().installEventFilter(f)
        return f

    def menu_for(self, pos: QtCore.QPoint) -> QtWidgets.QMenu | None:
        for item in self.viewer.items(pos):
            mid = self.sync.model_id_at(item)
            if mid is not None:
                menu = QtWidgets.QMenu(self.viewer)
                menu.setToolTipsVisible(True)
                for fill in list(self.sync._menu_fillers):
                    fill(menu, mid)
                return menu if menu.actions() else None
        return None

    def eventFilter(self, obj, event) -> bool:  # noqa: N802 - Qt's name
        if event.type() != QtCore.QEvent.Type.ContextMenu:
            return False
        menu = self.menu_for(event.pos())
        if menu is None:
            return False
        menu.exec(event.globalPos())
        menu.deleteLater()
        return True


def _text_key(owner: str) -> str:
    """A text viewer's name in the layout: it is no node of the model."""
    return f"\0text:{owner}"


def _routes(
    shape: Shape, node_gap: float, shared: Iterable[tuple[str, str]]
) -> dict[tuple[str, str], Route]:
    """Each link's way in ``shape`` (D92). ``shared``: the links that several lines draw. They may
    run ``aside`` to either side of it: less than half way to the next link in the same gap, or to
    a node beside it (never nearer than the next link would be)."""
    out = {
        (c.source, c.target): Route(c.via, shape.items[c.source], shape.items[c.target])
        for c in shape.courses
    }
    shared = [link for link in shared if link in out]
    if not shared:
        return out

    def levels(points):
        """(a column's left, the height it is passed at) for each level piece."""
        return [(min(x, x2), y) for (x, y), (x2, y2) in pairwise(points) if y == y2]

    heights: dict[float, list[float]] = {}
    for route in out.values():
        for x, y in levels(route.points):
            heights.setdefault(x, []).append(y)
    for ys in heights.values():
        ys.sort()
    for link in shared:
        room = [2.5 * ASIDE, node_gap / 2]
        for x, y in levels(out[link].points):
            ys = heights[x]
            i, j = bisect_left(ys, y), bisect_right(ys, y)
            room += [y - o for o in ys[max(i - 1, 0) : i]] + [o - y for o in ys[j : j + 1]]
        out[link] = out[link]._replace(aside=0.4 * min(room))
    return out


class ViewSync:
    def __init__(
        self,
        graph: Graph,
        types: TypeRegistry | None = None,
        auto_layout: bool = True,
        animate_ms: int = 0,
    ) -> None:
        self.graph = graph
        self.types = types or TypeRegistry()
        self.node_graph = new_node_graph()
        # Code graphs have cycles (recursion, mutual calls). NodeGraphQt's acyclic mode drops
        # cycle-closing edges, and its check (no visited set) never returns once the graph
        # downstream already has a cycle, so it is off for every graph we show.
        self.node_graph.set_acyclic(False)
        if NODE_TYPE not in self.node_graph.registered_nodes():
            self.node_graph.register_node(GraphkitNode)
        if VIEWER_TYPE not in self.node_graph.registered_nodes():
            self.node_graph.register_node(TextViewerNode)
        self.auto_layout = auto_layout
        # Opacity and scale glide to new values when the focus moves (0: at once).
        self.animate_ms = animate_ms
        self._anim: QtCore.QVariantAnimation | None = None
        self._glide: list[tuple] = []  # (item, opacity from, to, scale from, to)
        self._scene: dict[str, GraphkitNode] = {}  # model node id -> scene node
        self._model_of: dict[str, str] = {}  # scene node id -> model node id
        # Shown names, kept unique here (D15): NodeGraphQt would otherwise rename a twin
        # "name 1", scanning every node to do so.
        self._shown_name: dict[str, str] = {}  # model node id -> name in the scene
        self._name_owner: dict[str, str] = {}  # name in the scene -> model node id
        self._edge_ports: dict[str, tuple] = {}  # model edge id -> (out port, in port)
        self._pair_count: Counter = Counter()  # (out port, in port) -> edges drawn on it
        self._pair_edges: dict[tuple, list[str]] = {}  # (out port, in port) -> their edge ids
        self._added_ports: dict[str, set[tuple[bool, str]]] = {}  # (is output, name) (D30)
        self._selection_listeners: list[Callable[[list[str]], None]] = []
        # called with (node id, row) when a row of a repeat form is clicked (D66)
        self.row_listeners: list[Callable[[str, int], None]] = []
        self.perspective: Perspective | None = None
        # Live nodes and edges (D58): painted items read their looks from them, and say which
        # ones a change reached. Made before this view follows the graph, so it is told first.
        self.live = LiveGraph(graph)
        self._stop_news = self.live.subscribe(self._note_news)
        viewer = self.node_graph.viewer()
        if hasattr(viewer, "taken"):  # a person's zoom or pan takes the camera (D65)
            viewer.taken = self.take_camera
        self._news: set[str] = set()  # nodes to look at again when the view is restyled
        self._news_lines: set[tuple] = set()  # the same for connections, by their ports
        self._all_news = False  # look at everything again
        self._looks: Looks | None = None  # made when asked for
        # Lenses (D26): values shown on nodes without being theirs, lens members for rules
        # that match a lens (found by the host, on demand), and nodes drawn highlighted.
        self.overlay: dict[str, dict[str, Any]] = {}  # model node id -> overlay values
        self.lens_members: Callable[[tuple[str, ...]], Mapping[str, Any]] | None = None
        self.lenses: Mapping[str, Any] = {}  # lens name -> member ids, for the perspective
        self.highlighted: frozenset[str] = frozenset()
        self.camera: Camera | None = None  # arranged perspectives: where the view looks from
        self._proj_scale: dict[str, float] = {}  # model node id -> perspective projection size
        self._pivot: QtCore.QVariantAnimation | None = None
        self._slide: QtCore.QVariantAnimation | None = None  # nodes gliding to new places
        self._slide_wait: QtCore.QTimer | None = None  # the glide waits for the fade-out
        self._reveal_wait: QtCore.QTimer | None = None  # the fade-in, for the glide
        # The transition (animated changes): what is fading out, what waits to fade in.
        self._ghosts: list[GraphkitNode] = []  # nodes gone from the model, fading out
        self._ghost_pipes: set[tuple] = set()  # (out port, in port) of pipes fading out
        self._out_anim: QtCore.QVariantAnimation | None = None
        self._out_until = 0.0  # when the fade-out ends (time.monotonic)
        self._hidden: dict[Any, float] = {}  # new items waiting to fade in -> their opacity
        self._in_anim: QtCore.QVariantAnimation | None = None
        self._revealing: dict[Any, float] = {}  # items fading in -> the opacity they reach
        # Fit the view to what is shown after each change, moving with the nodes.
        self.auto_fit = False
        self.fit_bottom: Callable[[], int] = lambda: 0  # px kept free at the bottom
        self.fit_sides: Callable[[], tuple[int, int]] = lambda: (0, 0)  # px at left and right
        self.fitting = QtCore.QRectF()  # what is being fitted, while the two above are asked
        # Few nodes with room to spare show their properties (no perspective only).
        self.detail: Detail | None = Detail()
        self.phase_ms: tuple[int, int, int] = PHASE_MS  # a change's out, move and in steps
        self.rank_gap, self.node_gap = RANK_GAP, NODE_GAP
        self.clear_links = False  # links run between nodes, not behind them (D92)
        self._routes: dict[tuple[str, str], Route] = {}  # (from, to) -> its way, as last laid out
        self._routed = False  # whether lines have been given routes
        self.layered_changed: Callable[[bool], None] | None = None  # told when ``layered`` turns
        self._told_layered = True
        self._look: QtCore.QVariantAnimation | None = None  # look_at's move
        self.follow_ms = FOLLOW_MS  # follow's glide to the next frame (D62)
        # a node narrower than this on screen (px) drops its text (NodeGraphQt's proxy mode)
        self.proxy_below = PROXY_BELOW
        self._rolled_out = False
        self._labels: list[tuple[QtWidgets.QGraphicsSimpleTextItem, Label]] = []
        self._labels_of: tuple[Label, ...] | None = None  # the labels the items show
        self._boxes: list[tuple[QtWidgets.QGraphicsPathItem, Any]] = []  # (item, Box) (D30)
        self._boxes_of: tuple | None = None
        # A host's own layout (no perspective in use): given each node's drawn size, the
        # top-left corners and the boxes to draw around some of them (the Backstage window).
        self.placer: Placer | None = None
        self._placed_boxes: tuple = ()
        self._viewers: dict[str, TextViewerNode] = {}  # model node id -> its text viewer
        self._viewer_pipe: dict[str, tuple] = {}  # model node id -> (out port, in port) drawn
        self._inside: dict[str, TextPanel] = {}  # model node id -> text shown inside it
        # Left or right drag on empty space pans, Ctrl + left drag anywhere (D17, D27).
        self.pan = DragPan.install(self.node_graph.viewer())
        self.wheel = WheelScroll.install(self.node_graph.viewer())
        # A left click on a connection selects its edge, never pulls it off (D37).
        self.pick = EdgePick.install(self)
        self._edge_listeners: list[Callable[[list[str]], None]] = []
        self._edges_selected: list[str] = []
        self.node_graph.viewer().scene().selectionChanged.connect(self._notify_edges)
        self._menu_fillers: list[Callable[[QtWidgets.QMenu, str], None]] = []
        self.node_menu = NodeMenu.install(self)
        self.node_graph.node_selection_changed.connect(self._notify_selection)
        self._unsubscribe = graph.subscribe(self.apply)
        # Show what the graph already holds.
        self.apply(
            GraphChange(
                added_nodes=list(graph.nodes.values()), added_edges=list(graph.edges.values())
            )
        )

    # ---- reading -----------------------------------------------------------------------
    @property
    def looks(self) -> Looks:
        """How everything is drawn (the live looks together, and the nodes' places)."""
        if self._looks is None:
            self._looks = self.live.looks(self._drawn_size if self._sized else None)
        return self._looks

    @property
    def _sized(self) -> bool:
        """Whether the looks' places depend on the drawn sizes: a pose, or an arrangement that
        reflows (D65) while "Follow changes" is on."""
        p = self.perspective
        if p is None:
            return False
        if p.pose is not None:
            return True
        return p.arrangement is not None and p.arrangement.reflows and self.live.situation.follow

    @property
    def follows(self) -> bool:
        """Follow framing (D65): after the layout changes the view fits it again, unless the
        host fits by itself (``auto_fit`` off), "Follow changes" is off, or the person has
        taken the camera (zoomed or panned by hand since the last framing)."""
        return self.auto_fit and self.live.situation.follows

    def take_camera(self, taken: bool = True) -> None:
        """The person zoomed or panned by hand (follow framing waits), or a framing was asked
        for (False: it follows again). The fact is the core's (``Situation.camera_taken``)."""
        self.live.take_camera(taken)

    def set_follow(self, on: bool) -> None:
        """ "Follow changes" (D65): on, the layout reflows when what is shown changes shape and
        the view fits it; off, neither. The places settle again at once."""
        if on == self.live.situation.follow:
            return
        self.live.set_follow(on)
        self._looks = None
        self._all_news = True
        if self.auto_layout:
            self.restyle()
            self.layout(glide=True)

    def _grew(self, node_id: str) -> None:
        """A node grew or shrank by itself (a row of a repeat form opened, D65): the layout
        makes room, or takes back what it made."""
        if node_id not in self._scene:
            return
        self._looks = None
        if self.auto_layout:
            self.layout(glide=True)  # the reader's place kept: the rest glide to theirs

    def _row_clicked(self, node_id: str, row: int) -> None:
        for callback in list(self.row_listeners):
            callback(node_id, row)

    @property
    def _arranged(self) -> bool:
        return self.perspective is not None and self.perspective.arranges

    def scene_node(self, node_id: str) -> GraphkitNode:
        return self._scene[node_id]

    def selected_ids(self) -> list[str]:
        """Model ids of the nodes selected in the scene."""
        return [
            self._model_of[n.id] for n in self.node_graph.selected_nodes() if n.id in self._model_of
        ]

    def connection_count(self) -> int:
        return len(self._pair_count)

    # ---- edges selected (D37) ------------------------------------------------------------
    def _ports_of(self, pipe) -> tuple | None:
        for ports in self._pair_edges:
            if ports[0].view is pipe.output_port and ports[1].view is pipe.input_port:
                return ports
        return None

    def selected_edges(self) -> list[str]:
        """Model ids of the edges whose connections are selected (a connection drawing
        several edges gives them all)."""
        out: list[str] = []
        for pipe in self.node_graph.viewer().selected_pipes():
            ports = self._ports_of(pipe)
            if ports is not None:
                out += [e for e in self._pair_edges[ports] if e in self.graph.edges]
        return out

    def select_pipe(self, pipe) -> None:
        """Select this connection alone (nodes and other connections let go)."""
        self._select_pipes([pipe])

    def select_edges(self, edge_ids: Iterable[str]) -> None:
        """Select the connections drawing these edges (alone)."""
        pipes = []
        for eid in edge_ids:
            ports = self._edge_ports.get(eid)
            pipe = self._pipe(*ports) if ports is not None else None
            if pipe is not None:
                pipes.append(pipe)
        self._select_pipes(pipes)

    def _select_pipes(self, pipes: list) -> None:
        had_nodes = bool(self.selected_ids())
        self.node_graph.viewer().scene().clearSelection()
        for pipe in pipes:
            pipe.setSelected(True)
        if had_nodes:
            self._notify_selection()  # the nodes let go

    def on_edge_selection(self, callback: Callable[[list[str]], None]) -> Callable[[], None]:
        """Call ``callback(selected edge ids)`` whenever the edges selected change."""
        self._edge_listeners.append(callback)
        return lambda: (
            self._edge_listeners.remove(callback) if callback in self._edge_listeners else None
        )

    def _notify_edges(self) -> None:
        try:
            now = self.selected_edges()
        except RuntimeError:  # the scene is going
            return
        if now == self._edges_selected:
            return
        self._edges_selected = now
        for callback in list(self._edge_listeners):
            callback(now)

    def on_node_activated(self, callback: Callable[[str], None]) -> Callable[[], None]:
        """Call ``callback(model_id)`` when a node is double-clicked (e.g. to expand it).
        Returns a function that disconnects it."""

        def relay(scene_node) -> None:
            model_id = self._model_of.get(scene_node.id)
            if model_id is not None:
                callback(model_id)

        self.node_graph.node_double_clicked.connect(relay)
        return lambda: self.node_graph.node_double_clicked.disconnect(relay)

    def on_selection_changed(self, callback: Callable[[list[str]], None]) -> Callable[[], None]:
        """Call ``callback(selected model ids)`` whenever the selection changes - by mouse or by
        ``select()``. (NodeGraphQt itself signals only mouse-driven selection.)"""
        self._selection_listeners.append(callback)
        return lambda: (
            self._selection_listeners.remove(callback)
            if callback in self._selection_listeners
            else None
        )

    def on_node_menu(self, fill: Callable[[QtWidgets.QMenu, str], None]) -> Callable[[], None]:
        """Right-clicking a node (or its text viewer) opens a menu that ``fill(menu,
        model_id)`` adds to; nothing is shown when no filler adds anything."""
        self._menu_fillers.append(fill)
        return lambda: self._menu_fillers.remove(fill) if fill in self._menu_fillers else None

    def model_id_at(self, item) -> str | None:
        """The model node a scene item belongs to (a text viewer: the node it shows)."""
        top = item.topLevelItem()
        mid = self._model_of.get(getattr(top, "id", None))
        if mid is not None:
            return mid
        return next((o for o, v in self._viewers.items() if v.view is top), None)

    def _notify_selection(self, *_args) -> None:
        ids = self.selected_ids()
        if self.perspective is not None and self.perspective.uses_selection:
            self.restyle()
            if self._arranged and self.auto_layout:
                self.layout(glide=True)  # the focus moved: its neighbours take the first slots
        for callback in list(self._selection_listeners):
            callback(ids)

    def select(self, node_ids: Iterable[str], replace: bool = True) -> None:
        """Select nodes in the scene by model id (unknown ids are ignored)."""
        wanted = set(node_ids)
        if replace:  # connections selected let go too
            for pipe in self.node_graph.viewer().selected_pipes():
                pipe.setSelected(False)
        for model_id, scene in self._scene.items():
            if model_id in wanted:
                scene.set_selected(True)
            elif replace:
                scene.set_selected(False)
        self._notify_selection()

    # ---- applying changes --------------------------------------------------------------
    def apply(self, change: GraphChange) -> None:
        """Show a change. Animated (``animate_ms`` > 0) it is a transition: the nodes that
        leave fade out, then those that stay move to their new places, then the new ones fade
        in where they belong (laid out already, while hidden, from their drawn sizes)."""
        animated = self.animate_ms > 0
        for edge_id in change.removed_edges:
            self._remove_edge(edge_id, fade=animated)
        for node_id in change.removed_nodes:
            self._remove_node(node_id, fade=animated)
        if self._ghosts or self._ghost_pipes:
            self._fade_out()
        added = [self._add_node(n) for n in change.added_nodes]
        if animated:
            for scene in added:
                self._hide(scene.view)
        for node in change.updated_nodes:
            self._update_node(node)
        for edge in change.added_edges:
            self._add_edge(edge)
        pruned = self._prune_ports()
        resized = (self.restyle() or pruned) if change else False
        arranged = bool(change) and self._arranged
        gone = bool(change.removed_nodes) and animated  # the rest close up
        if (added or resized or arranged or gone) and self.auto_layout:
            # whole graph: fast, and new nodes find their place among the old
            self.layout(glide=animated)
        elif self._hidden:
            self._slide_to([], 0)  # nothing moves: reveal after the fade-out

    # ---- perspectives (D25) ------------------------------------------------------------
    def set_perspective(self, perspective: Perspective | None, fresh: Iterable[str] = ()) -> Looks:
        """Show the graph under ``perspective`` (bound: parameters filled in), or under the
        types' styles alone with None. Returns what was drawn. (``fresh`` is no longer used:
        new nodes fade in once the others have moved.)"""
        self.perspective = perspective
        self._tell_layered()
        self._rolled_out = False
        self._find_lenses()
        arranged = self._arranged
        self.camera = (perspective.camera or Camera()) if arranged else None
        self._proj_scale = {}
        self._looks = None
        self._all_news = True  # another camera, or none: every node's and line's place in it
        if (self.restyle() or arranged) and self.auto_layout:
            self.layout(glide=True)
        if not arranged:
            self._clear_labels()
            self._clear_boxes()
        return self.looks

    def set_camera(self, camera: Camera, animate_ms: int | None = None) -> bool:
        """Look from ``camera``, turning there over ``animate_ms`` (default: three glides);
        False when the perspective arranges nothing (no positions to project)."""
        if not self._arranged:
            return False
        if self._pivot is not None:
            self._pivot.stop()
        start, self.camera = self.camera or camera, camera
        ms = 3 * self.animate_ms if animate_ms is None else animate_ms
        if ms <= 0:
            self._project(camera, commit=True)
            return True
        self._pivot = QtCore.QVariantAnimation()
        self._pivot.setStartValue(0.0)
        self._pivot.setEndValue(1.0)
        self._pivot.setDuration(ms)
        self._pivot.setEasingCurve(QtCore.QEasingCurve.Type.InOutCubic)
        self._pivot.valueChanged.connect(
            lambda t: self._project(start.toward(camera, float(t)), commit=float(t) >= 1.0)
        )
        self._pivot.start()
        return True

    def _project(self, camera: Camera, commit: bool, glide_ms: int = 0) -> None:
        """Place every arranged node where ``camera`` sees it: its centre at the projected
        point, drawn nearer the front the nearer it is, and (perspective projection) larger.
        ``commit`` writes the positions to the nodes (between frames only the items move);
        ``glide_ms`` moves them there over that time. Labels and edges follow."""
        looks = self.looks
        self._place_labels(camera)
        self._place_boxes(camera)
        self._fade_edges(camera)
        seen = {}
        for mid, look in looks.nodes.items():
            scene = self._scene.get(mid)
            if scene is not None and look.position is not None:
                seen[mid] = (scene, look, project(look.position, camera, looks.target))
        if not seen:
            return
        depths = [p.depth for *_, p in seen.values()]
        lo, span = min(depths), (max(depths) - min(depths)) or 1.0
        moves, rects = [], []
        for mid, (scene, look, p) in seen.items():
            item = scene.view
            x, y = p.x - item.width / 2, p.y - item.height / 2
            rects.append(_scaled(QtCore.QRectF(x, y, item.width, item.height), item.scale()))
            if glide_ms > 0 and item not in self._hidden:
                moves.append((scene, item.pos(), QtCore.QPointF(x, y)))
            elif commit or glide_ms > 0:  # a hidden node is put where it belongs at once
                scene.set_property("pos", [x, y], push_undo=False)
            else:
                item.setPos(x, y)
            item.set_depth(look.depth, (p.depth - lo) / span)
            if abs(p.scale - self._proj_scale.get(mid, 1.0)) > 1e-6:
                self._proj_scale[mid] = p.scale
                item.set_scale(look.scale * p.scale)
        if glide_ms > 0:
            rects += [item.sceneBoundingRect() for item, _ in self._boxes]
            self._slide_to(moves, glide_ms, self._fit_glide(rects))
        for owner, viewer in self._viewers.items():  # beside its owner, where it will be
            if owner in seen:
                scene, _, p = seen[owner]
                x = p.x + scene.view.width / 2 + VIEWER_GAP
                y = p.y - scene.view.height / 2
                if commit or glide_ms > 0:
                    viewer.set_property("pos", [x, y], push_undo=False)
                else:
                    viewer.view.setPos(x, y)

    def _slide_to(self, moves: list[tuple], ms: int, view=None, routes=None) -> None:
        """Glide nodes from where they are to new places, then write the places; ``view``
        (t -> scale, centre) moves the view with them. It starts when the nodes leaving have
        faded out, and the new nodes fade in as it ends (the steps overlap: PHASE_OVERLAP).
        ``routes``: the ways the lines take once the nodes are there (D92)."""
        for old in (self._slide, self._slide_wait, self._reveal_wait):
            if old is not None:
                old.stop()

        def step(t: float) -> None:
            for scene, a, b in moves:
                try:
                    if scene.view.scene() is None:
                        continue  # removed while gliding
                    if t >= 1.0:
                        scene.set_property("pos", [b.x(), b.y()], push_undo=False)
                    else:
                        scene.view.setPos(a + (b - a) * t)
                except RuntimeError:  # its scene is gone (the view closed)
                    if self._slide is not None:
                        self._slide.stop()
                    return
            if view is not None or routes:
                try:
                    if t >= 1.0 and routes:
                        self._run_lines(routes)
                    if view is not None:
                        self._view_at(*view(t))
                except RuntimeError:  # the view is gone
                    if self._slide is not None:
                        self._slide.stop()

        if ms <= 0 and not moves:
            if routes:
                self._run_lines(routes)
            if view is not None:
                self._view_at(*view(1.0))
            self._after_out(self._reveal)
            return
        self._slide = slide = QtCore.QVariantAnimation()
        slide.setStartValue(0.0)
        slide.setEndValue(1.0)
        slide.setDuration(max(ms, 1))
        # a gentle ease: a cubic one barely moves for its first and last tenths, which read
        # as a pause between the steps
        slide.setEasingCurve(QtCore.QEasingCurve.Type.InOutSine)
        slide.valueChanged.connect(lambda t: step(float(t)))
        slide.finished.connect(self._reveal)  # at the latest (nothing if already revealed)

        def start() -> None:
            slide.start()
            self._reveal_wait = timer = QtCore.QTimer()
            timer.setSingleShot(True)
            timer.timeout.connect(self._reveal)
            timer.start(round(slide.duration() * (1 - PHASE_OVERLAP)))

        self._after_out(start)

    def _after_out(self, then: Callable[[], None]) -> None:
        """Run ``then`` as the nodes leaving finish fading out (now, if none are)."""
        early = PHASE_OVERLAP * self.phase_ms[0] / 1000
        wait = round(max(0.0, self._out_until - early - time.monotonic()) * 1000)
        if wait <= 0:
            self._slide_wait = None
            then()
            return
        self._slide_wait = timer = QtCore.QTimer()
        timer.setSingleShot(True)
        timer.timeout.connect(then)
        timer.start(wait)

    # ---- the transition: fading out, fading in ---------------------------------------------
    def _hide(self, item) -> None:
        """Keep a new item hidden (drawn, so its size is known) until the others have moved."""
        item.setOpacity(0.0)
        self._hidden[item] = 1.0

    def _fade_out(self) -> None:
        """Fade out the nodes and pipes leaving (all of them, from where they are now)."""
        if self._out_anim is not None:
            self._out_anim.stop()
        items = [g.view for g in self._ghosts]
        items += [p for p in (self._pipe(*ports) for ports in self._ghost_pipes) if p is not None]
        start = [(item, item.opacity()) for item in items]
        self._out_until = time.monotonic() + self.phase_ms[0] / 1000
        self._out_anim = anim = QtCore.QVariantAnimation()
        anim.setStartValue(1.0)
        anim.setEndValue(0.0)
        anim.setDuration(self.phase_ms[0])

        def step(v) -> None:
            for item, op in start:
                try:
                    item.setOpacity(op * float(v))
                except RuntimeError:
                    pass

        anim.valueChanged.connect(step)
        anim.finished.connect(self._finish_out)
        anim.start()

    def _finish_out(self) -> None:
        """Take away what has faded out: its pipes, then its nodes."""
        for ports in list(self._ghost_pipes):
            if self._pair_count.get(ports, 0) == 0:
                out_port, in_port = ports
                try:
                    out_port.disconnect_from(in_port, push_undo=False, emit_signal=False)
                except (RuntimeError, AttributeError):
                    pass
        self._ghost_pipes.clear()
        for scene in self._ghosts:
            try:
                self.node_graph.delete_node(scene, push_undo=False)
            except (RuntimeError, KeyError):
                pass
        self._ghosts = []

    def _reveal(self) -> None:
        """Fade in what was kept hidden, to the opacity its looks give it."""
        if not self._hidden:
            return
        if self._in_anim is not None:
            self._in_anim.stop()
            self._finish_in()
        self._revealing = dict(self._hidden)  # restyle may still change where they go
        self._hidden = {}
        self._in_anim = anim = QtCore.QVariantAnimation()
        anim.setStartValue(0.0)
        anim.setEndValue(1.0)
        anim.setDuration(self.phase_ms[2])

        def step(v) -> None:
            for item, op in list(self._revealing.items()):
                try:
                    item.setOpacity(op * float(v))
                except RuntimeError:
                    self._revealing.pop(item, None)

        anim.valueChanged.connect(step)
        anim.finished.connect(self._finish_in)
        anim.start()

    def _finish_in(self) -> None:
        for item, op in self._revealing.items():
            try:
                item.setOpacity(op)
            except RuntimeError:
                pass
        self._revealing = {}

    @property
    def settings(self) -> ViewSettings:
        """The view's own settings (D31, D32): change steps, layered gaps, roll-out policy."""
        detail = self.detail or Detail()
        return ViewSettings(self.phase_ms, self.rank_gap, self.node_gap, detail, self.clear_links)

    def set_settings(self, settings: ViewSettings) -> None:
        """Use ``settings`` from now on; the layout and the roll-out follow at once."""
        if settings == self.settings:
            return
        self.phase_ms = tuple(settings.phase_ms)
        self.rank_gap, self.node_gap = settings.rank_gap, settings.node_gap
        self.clear_links = settings.clear_links
        if self.detail is not None:
            self.detail = settings.detail
        self._all_news = True
        self.restyle()
        self.layout(glide=True)

    def settle(self) -> None:
        """Finish any transition at once (tests, screenshots)."""
        if self._out_anim is not None:
            self._out_anim.stop()
        self._finish_out()
        self._out_until = 0.0
        waiting = self._slide_wait is not None and self._slide_wait.isActive()
        if waiting:
            self._slide_wait.stop()
        self._slide_wait = None
        if self._reveal_wait is not None:
            self._reveal_wait.stop()
        slide = self._slide
        if slide is not None and (waiting or slide.state() == slide.State.Running):
            if waiting:
                slide.start()
            slide.setCurrentTime(slide.duration())
        for item, op in list(self._hidden.items()):
            item.setOpacity(op)
        self._hidden = {}
        if self._in_anim is not None:
            self._in_anim.stop()
        self._finish_in()

    # ---- labels and end-on edges ---------------------------------------------------------
    def _axis_fade(self, camera: Camera, axis: str) -> float:
        if not camera.fade_end_on:
            return 1.0
        t = self.looks.target
        end = list(t)
        end["xyz".index(axis)] += 100.0
        # labels fade out entirely: half-seen text pointing at the viewer only overlaps
        return foreshortening(t, (end[0], end[1], end[2]), camera, t) ** 2

    def _edge_fade(self, camera: Camera | None, eid: str) -> float:
        """How much an edge keeps of its opacity, seen from ``camera`` (1: across the view)."""
        if camera is None or not self._arranged or not camera.fade_end_on:
            return 1.0
        looks = self.looks
        edge = self.graph.edges.get(eid)
        a = looks.nodes.get(edge.source) if edge else None
        b = looks.nodes.get(edge.target) if edge else None
        if a is None or b is None or a.position is None or b.position is None:
            return 1.0
        return end_on_opacity(foreshortening(a.position, b.position, camera, looks.target))

    def _fade_edges(self, camera: Camera) -> None:
        drawn = set()
        for eid, look in self.looks.edges.items():
            ports = self._edge_ports.get(eid)
            if ports is None or ports in drawn:
                continue
            drawn.add(ports)
            pipe = self._pipe(*ports)
            if pipe is None:
                continue
            if pipe in self._hidden:  # waiting to fade in: to this opacity
                self._hidden[pipe] = look.opacity * self._edge_fade(camera, eid)
            elif pipe in self._revealing:
                self._revealing[pipe] = look.opacity * self._edge_fade(camera, eid)
            else:
                pipe.setOpacity(look.opacity * self._edge_fade(camera, eid))

    def _clear_labels(self) -> None:
        scene = self.node_graph.scene()
        for item, _ in self._labels:
            scene.removeItem(item)
        self._labels, self._labels_of = [], None

    def _place_labels(self, camera: Camera) -> None:
        looks = self.looks
        if looks.labels != self._labels_of:
            self._clear_labels()
            arrangement = self.perspective.arrangement if self.perspective else None
            spread = arrangement.spread if arrangement is not None else "y"
            scene = self.node_graph.scene()
            for label in looks.labels:
                item = QtWidgets.QGraphicsSimpleTextItem(label.text)
                font = QtGui.QFont(item.font())
                font.setPointSizeF(font.pointSizeF() + (3 if label.kind == "title" else 1))
                font.setBold(label.kind == "title")
                item.setFont(font)
                item.setBrush(QtGui.QColor(*LABEL_COLOR))
                item.setZValue(Z_LABEL)
                # the same size on screen at any zoom, like a map's labels
                item.setFlag(item.GraphicsItemFlag.ItemIgnoresTransformations, True)
                r = item.boundingRect()
                if label.kind == "step" and label.axis == spread:
                    dx = -r.width() - 6  # band names end where the rows start
                elif label.kind == "title":
                    dx = 0.0
                else:
                    dx = -r.width() / 2
                item.setTransform(QtGui.QTransform.fromTranslate(dx, -r.height() / 2))
                scene.addItem(item)
                self._labels.append((item, label))
            self._labels_of = looks.labels
        fades = {a: self._axis_fade(camera, a) for a in "xyz"}
        for item, label in self._labels:
            p = project(label.position, camera, looks.target)
            item.setPos(p.x, p.y)  # the anchor; the item's own transform aligns the text
            item.setOpacity(fades[label.axis])

    # ---- containers (D30) ------------------------------------------------------------------
    def _clear_boxes(self) -> None:
        scene = self.node_graph.scene()
        for item, _ in self._boxes:
            scene.removeItem(item)
        self._boxes, self._boxes_of = [], None

    def _place_boxes(self, camera: Camera) -> None:
        """Draw the nest's containers, projected through ``camera``."""
        looks = self.looks

        def corner(x: float, y: float) -> tuple[float, float]:
            p = project((x, y, 0.0), camera, looks.target)
            return p.x, p.y

        self._draw_boxes(looks.boxes, corner)

    def _draw_boxes(
        self, boxes: tuple, corner: Callable[[float, float], tuple[float, float]]
    ) -> None:
        """Draw containers behind their members: a rounded box each, a virtual one's title
        at its top left; the inner boxes a shade lighter than the outer. ``corner`` takes a
        box corner to the scene."""
        if boxes != self._boxes_of:
            self._clear_boxes()
            scene = self.node_graph.scene()
            for box in boxes:
                item = QtWidgets.QGraphicsPathItem()
                shade = 46 + 10 * min(box.depth, 5)
                item.setBrush(QtGui.QColor(shade, shade + 4, shade + 10, 150))
                pen = QtGui.QPen(QtGui.QColor(*LABEL_COLOR, 110), 1.2)
                pen.setCosmetic(True)
                item.setPen(pen)
                item.setZValue(Z_BOX + box.depth)
                if box.title:
                    title = QtWidgets.QGraphicsSimpleTextItem(box.title, item)
                    font = QtGui.QFont(title.font())
                    font.setPointSizeF(font.pointSizeF() + (2 if box.depth == 0 else 1))
                    font.setBold(True)
                    title.setFont(font)
                    title.setBrush(QtGui.QColor(*LABEL_COLOR))
                scene.addItem(item)
                self._boxes.append((item, box))
            self._boxes_of = boxes
        for item, box in self._boxes:
            a, b = corner(box.x0, box.y0), corner(box.x1, box.y1)
            rect = QtCore.QRectF(QtCore.QPointF(*a), QtCore.QPointF(*b)).normalized()
            path = QtGui.QPainterPath()
            path.addRoundedRect(rect, BOX_RADIUS, BOX_RADIUS)
            item.setPath(path)
            for child in item.childItems():
                child.setPos(rect.left() + 10, rect.top() + 6)

    def boxes_shown(self) -> list[tuple[str, QtCore.QRectF]]:
        """The containers drawn: (title, or the heading node's id; scene rectangle)."""
        return [
            (box.title or box.node or "", item.path().boundingRect()) for item, box in self._boxes
        ]

    def _find_lenses(self) -> None:
        names = self.perspective.lenses if self.perspective is not None else ()
        found = self.lens_members(names) if names and self.lens_members is not None else {}
        self.lenses = dict(found)

    def set_overlay(self, values: Mapping[str, Mapping[str, Any]] | None) -> None:
        """Values shown on nodes as if properties, for rules and cards (D26); None clears."""
        self.overlay = {k: dict(v) for k, v in (values or {}).items()}
        self.restyle()

    def set_highlight(self, node_ids: Iterable[str]) -> None:
        """Draw these nodes highlighted (a border over the perspective's); empty clears."""
        self.highlighted = frozenset(node_ids)
        self.restyle()

    def refresh_lenses(self) -> None:
        """Find the perspective's lenses' members again (a lens or a review changed)."""
        self._find_lenses()
        self.restyle()

    def _keys(self) -> dict[str, str]:
        """Bare key -> node id, for nodes whose id is ``<type>:<key>`` (a Neo4j source's)."""
        out = {}
        for n in self.graph.nodes.values():
            prefix = f"{n.type}:"
            if n.id.startswith(prefix):
                out[n.id[len(prefix) :]] = n.id
        return out

    def overlay_of(self, node_id: str) -> dict[str, Any]:
        """A shown node's overlay values, given under its id or its bare key."""
        if node_id in self.overlay:
            return dict(self.overlay[node_id])
        node = self.graph.nodes.get(node_id)
        prefix = f"{node.type}:" if node is not None else None
        if prefix and node_id.startswith(prefix):
            return dict(self.overlay.get(node_id[len(prefix) :], {}))
        return {}

    def restyle(self, _again: bool = False) -> bool:
        """Draw the nodes and lines whose looks changed since the last time (all of them in an
        arranged view, where each has its place); True if a node changed size.

        A pose is composed from the nodes' drawn sizes, so when drawing it changed a size,
        it is composed once more from the new ones."""
        alias = self._keys() if self.overlay or self.lenses or self.highlighted else {}
        self.live.look_from(
            self.perspective,
            self.selected_ids(),
            types=self.types,
            overlay={alias.get(k, k): v for k, v in self.overlay.items()},
            lenses={n: {alias.get(u, u) for u in m} for n, m in self.lenses.items()},
            highlight={alias.get(u, u) for u in self.highlighted},
        )
        everything, self._all_news = self._all_news or self._arranged, False
        news, self._news = self._news, set()
        lines, self._news_lines = self._news_lines, set()
        resized = False
        places: Mapping[str, NodeLook] = {}  # looks with the places and sizes of an arrangement
        if self._arranged:
            self._looks = None  # composed from the drawn sizes
            places = self.looks.nodes
            resized = self._set_direction(self.looks.direction)
        else:
            resized = self._set_direction(None)
        glide: list[tuple] = []  # (item, opacity, scale) to reach
        for mid in self._scene if everything else news:
            scene = self._scene.get(mid)
            if scene is None:
                continue
            item = scene.view
            look = places.get(mid) or item.live.look
            item.look_changed()
            form, text = look.form, look.lines
            if self._rolled_out and self.plain and self.detail is not None:
                form = "card"  # room to spare: the node shows its properties
                text = detail_lines(item.live.fact.properties, self.detail.fields)
            resized |= item.set_form(form, text)
            resized |= item.set_presentation(look.outline, look.note, look.rows)
            item.set_entry(look.entry, look.exit)
            resized |= item.set_shape(look.width, look.height, look.ports, look.port_at)
            item.set_depth(look.depth)
            resized |= item.set_emphasis(look.emphasis) and look.emphasis == "bold"
            scale = look.scale * self._proj_scale.get(mid, 1.0)
            if item in self._hidden:  # fades in later, to this opacity
                self._hidden[item] = look.opacity
                item.set_scale(scale)
            elif item in self._revealing:  # fading in now: to this opacity
                self._revealing[item] = look.opacity
                item.set_scale(scale)
            else:
                glide.append((item, look.opacity, scale))
        for ports in self._pair_edges if everything else lines:  # one drawn line per port pair
            pipe = self._pipe(*ports) if ports in self._pair_edges else None
            if pipe is None or not pipe.edges:
                continue
            pipe.look_changed()
            first = pipe.edges[0]
            op = first.look.opacity * self._edge_fade(self.camera, first.id)
            if pipe in self._hidden:
                self._hidden[pipe] = op
            elif pipe in self._revealing:
                self._revealing[pipe] = op
            elif ports not in self._ghost_pipes:
                glide.append((pipe, op, None))
        self._move_to(glide)
        if resized and self._sized and not _again:
            self.restyle(_again=True)
        return resized

    def _note_news(self, change: LiveChange) -> None:
        """The live graph says what a change reached; it is drawn when the view is restyled."""
        told = change.of("look", "distance", "fact", "edges", "focus")
        if told or change.edges or change.removed:
            self._looks = None
        self._news |= {n.id for n in change.of("look", "fact")}
        for edge in change.edges_of("look"):
            ports = self._edge_ports.get(edge.id)
            if ports is not None:
                self._news_lines.add(ports)

    def _drawn_size(self, node_id: str) -> tuple[float, float] | None:
        scene = self._scene.get(node_id)
        return None if scene is None else (scene.view.width, scene.view.height)

    def _set_direction(self, direction: str | None) -> bool:
        """Lay nodes and pipes out vertically (ports on top and bottom) when the looks ask for
        it (a pose on the top or bottom face, D30), otherwise horizontally; True if changed."""
        want = (_DIRECTION.VERTICAL if direction == "vertical" else _DIRECTION.HORIZONTAL).value
        if self.node_graph.layout_direction() == want:
            return False
        self.node_graph.set_layout_direction(want)  # every node: fixed sides again
        for mid, scene in self._scene.items():
            self._fix_sides(scene, self.types.node_type(self.graph.node(mid).type))
        return True

    @staticmethod
    def _fix_sides(scene: GraphkitNode, t: NodeType) -> None:
        """A type that fixes its port sides (style ``port_sides``: ``top-bottom`` or
        ``left-right``, D37) keeps them whatever the view's direction."""
        sides = PORT_SIDES.get(t.style.get("port_sides", ""))
        if sides is not None and scene.layout_direction() != sides:
            scene.set_layout_direction(sides)

    def _move_to(self, targets: list[tuple]) -> None:
        """Set opacity and scale, gliding over ``animate_ms`` when anything visible changes."""
        if self._anim is not None:
            self._anim.stop()
            self._step(1.0)  # finish the last glide first
        self._glide = [
            (item, item.opacity(), op, item.scale(), sc)
            for item, op, sc in targets
            if abs(item.opacity() - op) > 1e-3 or (sc is not None and abs(item.scale() - sc) > 1e-3)
        ]
        if not self._glide:
            return
        if self.animate_ms <= 0:
            self._step(1.0)
            return
        self._anim = QtCore.QVariantAnimation()
        self._anim.setStartValue(0.0)
        self._anim.setEndValue(1.0)
        self._anim.setDuration(self.animate_ms)
        self._anim.setEasingCurve(QtCore.QEasingCurve.Type.OutCubic)
        self._anim.valueChanged.connect(lambda t: self._step(float(t)))
        self._anim.start()

    def _step(self, t: float) -> None:
        for item, op0, op1, sc0, sc1 in self._glide:
            item.setOpacity(op0 + (op1 - op0) * t)
            if sc1 is not None:
                item.set_scale(sc0 + (sc1 - sc0) * t)
        if t >= 1.0:
            self._glide = []

    def frame(self, node_ids: Iterable[str] = ()) -> None:
        """Fit these nodes in the view; none given (or none shown): fit everything."""
        views = [self._scene[i].view for i in node_ids if i in self._scene]
        rect = QtCore.QRectF()
        for v in views:
            rect = rect.united(v.sceneBoundingRect())
        if views:
            self.take_camera(False)
            self._view_at(*self._fit_target(rect))
        else:
            self.fit_all()

    def _shown_rect(self) -> QtCore.QRectF:
        items = [scene.view for scene in self._scene.values()]
        items += [viewer.view for viewer in self._viewers.values()]
        items += [item for item, _ in self._boxes]
        rect = QtCore.QRectF()
        for item in items:
            rect = rect.united(item.sceneBoundingRect())
        return rect

    def _room(self, margin: int = FIT_MARGIN, bottom: int | None = None) -> tuple[int, int]:
        """The viewport's width and height less the margins, the bottom strip and the panels
        over its sides."""
        port = self.node_graph.viewer().viewport().rect()
        bottom = self.fit_bottom() if bottom is None else bottom
        width = port.width() - 2 * margin - sum(self.fit_sides())
        return max(width, 1), max(port.height() - 2 * margin - bottom, 1)

    def _fit_target(
        self, rect: QtCore.QRectF, margin: int = FIT_MARGIN, bottom: int | None = None
    ) -> tuple[float, QtCore.QPointF]:
        """The scale and the scene point at the viewport's centre that fit ``rect`` in the
        room, centred in it."""
        port = self.node_graph.viewer().viewport().rect()
        self.fitting = QtCore.QRectF(rect)
        room_w, room_h = self._room(margin, bottom)
        scale = min(room_w / max(rect.width(), 1), room_h / max(rect.height(), 1), FIT_MAX_SCALE)
        top = rect.center().y() - (margin + room_h / 2) / scale  # the viewport's top edge
        left = rect.center().x() - (self.fit_sides()[0] + margin + room_w / 2) / scale
        return scale, QtCore.QPointF(
            left + port.width() / scale / 2, top + port.height() / scale / 2
        )

    def _view_at(self, scale: float, centre: QtCore.QPointF) -> None:
        """Show the scene at ``scale`` with ``centre`` at the viewport's centre."""
        viewer = self.node_graph.viewer()
        port = viewer.viewport().rect()
        w, h = port.width() / scale, port.height() / scale
        region = QtCore.QRectF(centre.x() - w / 2, centre.y() - h / 2, w, h)
        viewer._scene_range = region  # NodeGraphQt pans and zooms within this range
        # the scene rect also holds every item, so centerOn() can still reach any of them
        viewer.setSceneRect(region.united(viewer.scene().itemsBoundingRect()))
        viewer.setTransform(QtGui.QTransform.fromScale(scale, scale))
        viewer.centerOn(centre)

    def _fit_glide(self, rects: Iterable[QtCore.QRectF]):
        """While the view follows (``follows``): t -> (scale, centre) from the view now to the
        view that fits ``rects`` (where the nodes are going); None otherwise."""
        if not self.follows:
            return None
        rect = QtCore.QRectF()
        for r in rects:
            rect = rect.united(r)
        if rect.isEmpty():
            return None
        viewer = self.node_graph.viewer()
        s0 = viewer.transform().m11() or 1.0
        c0 = viewer.mapToScene(viewer.viewport().rect().center())
        s1, c1 = self._fit_target(rect)
        return lambda t: (s0 * (s1 / s0) ** t, c0 + (c1 - c0) * t)

    def zoom_step(self, steps: int) -> None:
        """The person's zoom by key: nearer (or farther) about the middle, as a wheel's turns."""
        self.take_camera()
        s = ZOOM_KEY_STEP**steps
        self.node_graph.viewer().scale(s, s)

    def fit_all(self, margin: int = FIT_MARGIN, bottom: int | None = None) -> bool:
        """Zoom and pan so that everything shown (nodes, text viewers, containers) fills the
        view, ``margin`` px from each edge and ``bottom`` px more kept free at the bottom (a
        row of buttons over it; default ``fit_bottom()``). Never zooms in past
        ``FIT_MAX_SCALE``. False when nothing is shown."""
        self.take_camera(False)  # a fit asked for: the view follows again
        return self._fit_now(margin, bottom)

    def _fit_now(self, margin: int = FIT_MARGIN, bottom: int | None = None) -> bool:
        rect = self._shown_rect()
        if rect.isEmpty():
            return False
        self._view_at(*self._fit_target(rect, margin, bottom))
        return True

    def look_at(self, node_ids: Iterable[str] = (), ms: int = 400) -> bool:
        """Move the view, over ``ms``, to fit these nodes (none given, or none shown: all), no
        closer than ``FIT_MAX_SCALE``; False when there is nothing to look at."""
        views = [self._scene[i].view for i in node_ids if i in self._scene]
        rect = QtCore.QRectF()
        for v in views:
            rect = rect.united(v.sceneBoundingRect())
        if rect.isEmpty():
            rect = self._shown_rect()
        if rect.isEmpty():
            return False
        self._glide_view(*self._fit_target(rect), ms)
        return True

    def bring(self, node_ids: Iterable[str], also: Iterable[str] = (), ms: int = 400) -> bool:
        """Only if none of these nodes is in view: move the view, over ``ms``, no farther than
        needed to show them (with ``also``, if there is room), and zoom out only if they are too
        far apart. Whether it moved."""
        viewer = self.node_graph.viewer()
        port = viewer.viewport().rect()
        left, right = self.fit_sides()
        free = QtCore.QRectF(port).adjusted(left, 0, -right, -self.fit_bottom())
        scale = viewer.transform().m11() or 1.0

        def rects(ids: Iterable[str]) -> list[QtCore.QRectF]:
            shown = [self._scene[i].view for i in ids if i in self._scene]
            return [v.sceneBoundingRect() for v in shown]

        wanted = rects(node_ids)
        to_view = viewer.viewportTransform()
        for r in wanted:
            at = to_view.mapRect(r)
            seen = at & free
            if seen.width() * seen.height() > at.width() * at.height() / 2:
                return False
        if not wanted:
            return False
        whole = QtCore.QRectF()
        for r in wanted:
            whole = whole.united(r)
        with_also = QtCore.QRectF(whole)
        for r in rects(also):
            with_also = with_also.united(r)
        room_w, room_h = self._room()

        def fits(r: QtCore.QRectF) -> bool:
            return r.width() * scale <= room_w and r.height() * scale <= room_h

        if fits(with_also):
            whole = with_also
        to, centre = self._fit_target(whole)
        if fits(whole):  # it fits as it is: along each side no farther than needed
            at = to_view.mapRect(whole)
            near = free.adjusted(FIT_MARGIN, FIT_MARGIN, -FIT_MARGIN, -FIT_MARGIN)

            def off(low: float, high: float, least: float, most: float) -> float:
                return low - least if low < least else high - most if high > most else 0.0

            by = QtCore.QPointF(
                off(at.left(), at.right(), near.left(), near.right()),
                off(at.top(), at.bottom(), near.top(), near.bottom()),
            )
            to, centre = scale, viewer.mapToScene(port.center()) + by / scale
        self._glide_view(to, centre, ms)
        return True

    def follow(
        self,
        cursor: str,
        phantoms: Iterable[str] = (),
        rich: Iterable[str] = (),
        *,
        whole: bool = False,
        floor: float = FLOOR,
        ms: int | None = None,
    ) -> Frame | None:
        """Glide to the frame the core's framing chooses (D62) for the ``cursor`` node, the
        nodes standing for its ``phantoms`` and the other ``rich`` cards: only a pan while they
        fit at the zoom now, else zoom out no further than ``floor``, the cursor winning last.
        ``whole``: everything shown. Over ``ms`` (default ``follow_ms``); the frame, or None when
        the cursor is not shown."""
        if cursor not in self._scene:
            return None

        def rect(node_id: str) -> Rect | None:
            scene = self._scene.get(node_id)
            if scene is None:
                return None
            r = scene.view.sceneBoundingRect()
            return Rect(r.x(), r.y(), r.width(), r.height())

        def rects(ids: Iterable[str]) -> list[Rect]:
            found = (rect(i) for i in ids if i != cursor)
            return [r for r in found if r is not None]

        everything = None
        if whole:
            r = self._shown_rect()
            everything = Rect(r.x(), r.y(), r.width(), r.height())
        viewer = self.node_graph.viewer()
        chosen = choose_frame(
            self._room(0),
            viewer.transform().m11() or 1.0,
            rect(cursor),
            rects(phantoms),
            rects(rich),
            whole=everything,
            floor=floor,
        )
        centre = self._centre_for(chosen.zoom, QtCore.QPointF(*chosen.centre), margin=0)
        self._glide_view(chosen.zoom, centre, self.follow_ms if ms is None else ms)
        return chosen

    def _centre_for(self, scale: float, point: QtCore.QPointF, margin: int) -> QtCore.QPointF:
        """The scene point at the viewport's centre that puts ``point`` at the room's centre
        (the room: the viewport less the margins, the bottom strip and the side panels)."""
        port = self.node_graph.viewer().viewport().rect()
        room_w, room_h = self._room(margin)
        top = point.y() - (margin + room_h / 2) / scale
        left = point.x() - (self.fit_sides()[0] + margin + room_w / 2) / scale
        return QtCore.QPointF(left + port.width() / scale / 2, top + port.height() / scale / 2)

    def edge_path(self, edge_id: str) -> QtGui.QPainterPath | None:
        """How a shown edge is drawn, in the scene's coordinates (None: it is not)."""
        ports = self._edge_ports.get(edge_id)
        pipe = self._pipe(*ports) if ports is not None else None
        return pipe.mapToScene(pipe.path()) if pipe is not None else None

    def _glide_view(self, s1: float, c1: QtCore.QPointF, ms: int) -> None:
        """Move the view to scale ``s1`` with ``c1`` at its centre (a framing asked for, by
        the person, a walkthrough or a tool: the view follows again)."""
        self.take_camera(False)
        if self._look is not None:
            self._look.stop()
        viewer = self.node_graph.viewer()
        s0 = viewer.transform().m11() or 1.0
        c0 = viewer.mapToScene(viewer.viewport().rect().center())
        if ms <= 0 or self.animate_ms <= 0:
            self._view_at(s1, c1)
            return
        self._look = anim = QtCore.QVariantAnimation()
        anim.setStartValue(0.0)
        anim.setEndValue(1.0)
        anim.setDuration(ms)
        anim.setEasingCurve(QtCore.QEasingCurve.Type.InOutCubic)

        def step(t: float) -> None:
            try:
                self._view_at(s0 * (s1 / s0) ** t, c0 + (c1 - c0) * t)
            except RuntimeError:  # the viewer is gone
                anim.stop()

        anim.valueChanged.connect(lambda t: step(float(t)))
        anim.start()

    @staticmethod
    def _pipe(out_port, in_port):
        for pipe in out_port.view.connected_pipes:
            if pipe.input_port is in_port.view:
                return pipe
        return None

    # ---- arranged by the host (D70): places, own lines, a picture and events from a plane ---
    def centres(self) -> dict[str, tuple[float, float]]:
        """The centre of every node shown, in scene units (y down)."""
        out = {}
        for mid, scene in self._scene.items():
            item = scene.view
            out[mid] = (item.x() + item.width / 2, item.y() + item.height / 2)
        return out

    def node_sizes(self) -> dict[str, tuple[float, float]]:
        """The drawn width and height of every node shown, in scene units."""
        return {mid: (scene.view.width, scene.view.height) for mid, scene in self._scene.items()}

    def place_centres(self, centres: Mapping[str, tuple[float, float]] | None) -> None:
        """Every node at its given centre from now on (the host's places, while no perspective
        is in use); None: back to the layered layout."""
        if centres is None:
            self.placer = None
        else:
            wanted = dict(centres)

            def placer(size):
                at = {}
                for mid, (x, y) in wanted.items():
                    if mid in self._scene:
                        w, h = size(mid)
                        at[mid] = (x - w / 2, y - h / 2)
                return at, ()

            self.placer = placer
        self.layout(glide=False)

    def fade_edges(self, keep: Iterable[str] | None, faded: float = 0.08) -> None:
        """Connections drawing edges outside ``keep`` fade; None: every connection plain."""
        kept = None if keep is None else set(keep)
        for eid, ports in self._edge_ports.items():
            pipe = self._pipe(*ports)
            if pipe is not None:
                pipe.setOpacity(1.0 if kept is None or eid in kept else faded)

    def picture(self, rect: QtCore.QRectF, scale: float = 2.0) -> QtGui.QImage:
        """The scene inside ``rect`` drawn into a picture ``scale`` times its size, colours
        multiplied by their see-through part (what a painter of planes takes)."""
        image = QtGui.QImage(
            max(1, int(rect.width() * scale)),
            max(1, int(rect.height() * scale)),
            QtGui.QImage.Format.Format_RGBA8888_Premultiplied,
        )
        image.fill(0)
        scene = self.node_graph.viewer().scene()
        grid, brush = scene.grid_mode, scene.backgroundBrush()
        scene.grid_mode = NO_GRID  # a plane shows the nodes and lines alone, see-through
        scene.setBackgroundBrush(QtGui.QBrush(QtCore.Qt.BrushStyle.NoBrush))
        p = QtGui.QPainter(image)
        p.setRenderHints(
            QtGui.QPainter.RenderHint.Antialiasing | QtGui.QPainter.RenderHint.TextAntialiasing
        )
        try:
            scene.render(p, QtCore.QRectF(image.rect()), rect)
        finally:
            p.end()
            scene.grid_mode = grid
            scene.setBackgroundBrush(brush)
        return image

    def node_at(self, at: QtCore.QPointF) -> str | None:
        """The model node under a scene point, if any."""
        for item in self.node_graph.viewer().scene().items(at):
            mid = self.model_id_at(item)
            if mid is not None:
                return mid
        return None

    def send_mouse(self, kind: str, at: QtCore.QPointF, event) -> None:
        """A mouse event (``press``, ``move``, ``release``) at a scene point, delivered to the
        view as if it came from its own screen: a node on a plane cannot tell."""
        types = {
            "press": QtCore.QEvent.Type.MouseButtonPress,
            "move": QtCore.QEvent.Type.MouseMove,
            "release": QtCore.QEvent.Type.MouseButtonRelease,
        }
        viewer = self.node_graph.viewer()
        pos = QtCore.QPointF(viewer.mapFromScene(at))
        mouse = QtGui.QMouseEvent(
            types[kind],
            pos,
            viewer.viewport().mapToGlobal(pos),
            event.button(),
            event.buttons(),
            event.modifiers(),
        )
        QtWidgets.QApplication.sendEvent(viewer.viewport(), mouse)
        if kind == "press":  # Qt gives the keyboard only for a click of its own
            item = viewer.itemAt(viewer.mapFromScene(at))
            if isinstance(item, QtWidgets.QGraphicsProxyWidget):
                child = item.widget().childAt(item.mapFromScene(at).toPoint())
                if child is not None and child.focusPolicy() & QtCore.Qt.FocusPolicy.ClickFocus:
                    child.setFocus(QtCore.Qt.FocusReason.MouseFocusReason)

    def send_key(self, event) -> None:
        """A key event, delivered to the view's scene."""
        scene = self.node_graph.viewer().scene()
        QtWidgets.QApplication.sendEvent(
            scene, QtGui.QKeyEvent(event.type(), event.key(), event.modifiers(), event.text())
        )

    def activate(self) -> None:
        """The scene takes key focus as if its window were active (a hidden view on a plane)."""
        scene = self.node_graph.viewer().scene()
        QtWidgets.QApplication.sendEvent(scene, QtCore.QEvent(QtCore.QEvent.Type.WindowActivate))
        QtWidgets.QApplication.sendEvent(scene, QtGui.QFocusEvent(QtCore.QEvent.Type.FocusIn))

    def on_scene_changed(self, callback: Callable[[], None]) -> Callable[[], None]:
        """``callback()`` whenever anything drawn changes; returns the way to stop."""
        scene = self.node_graph.viewer().scene()

        def relay(*_args) -> None:
            callback()

        scene.changed.connect(relay)
        return lambda: scene.changed.disconnect(relay)

    def layout(self, glide: bool = False) -> None:
        """Place every node: projected through the camera when the perspective arranges the
        nodes, otherwise with the layered layout (model.layout), from the drawn node sizes
        and shaped to the room the view has. ``glide``: the nodes move there (after those
        leaving have faded out), and with ``auto_fit`` the view moves to fit them.
        NodeGraphQt's auto_layout_nodes is not used: it grows roughly quadratically and
        writes its undo stack."""
        glide = glide and self.animate_ms > 0
        self._tell_layered()
        if self._arranged and self.camera is not None:
            if self._pivot is not None:
                self._pivot.stop()
            if self._sized:
                self._looks = None  # placed from the sizes drawn now
            self._routes = {}
            self._run_lines({})
            self._project(self.camera, commit=True, glide_ms=self.phase_ms[1] if glide else 0)
            if not glide and self.follows:
                self._fit_now()
            return
        items, nodes, positions = self._layered()
        if (
            self.plain
            and self.detail is not None
            and self.node_graph.viewer().isVisible()  # the room is known
        ):
            # few nodes with room to spare show their properties; many go back to names
            fit = self._fit_scale(positions, items)
            want = rolled_out(self.detail, len(self._scene), fit, self._rolled_out)
            if want != self._rolled_out:
                self._rolled_out = want
                self._all_news = True
                self.restyle()
                items, nodes, positions = self._layered()
        moves, rects = [], []
        for mid, (x, y) in positions.items():
            item = items[mid]
            rects.append(QtCore.QRectF(x, y, item.width, item.height))
            if glide and item not in self._hidden:
                moves.append((nodes[mid], item.pos(), QtCore.QPointF(x, y)))
            else:
                # set_pos() pushes onto the undo stack; display must not.
                nodes[mid].set_property("pos", [x, y], push_undo=False)
        self._draw_boxes(self._placed_boxes, lambda x, y: (x, y))
        rects += [item.path().boundingRect() for item, _ in self._boxes]
        if glide:
            self._run_lines({})  # as ever on the way; their own way once the nodes are there
            self._slide_to(moves, self.phase_ms[1], self._fit_glide(rects), self._routes)
            return
        self._run_lines(self._routes)
        if self.follows:
            self._fit_now()

    def _run_lines(self, routes: Mapping[tuple[str, str], Route]) -> None:
        """Every line along its route (D92), those without one as ever. Lines between the same
        two nodes (from other ports) share a course: they run a little apart."""
        if not routes and not self._routed:
            return
        self._routed = bool(routes)
        lines = {(p.output_port, p.input_port): p for p in self.node_graph.viewer().all_pipes()}
        beside: dict[tuple[str, str], list] = {}
        for (out_port, in_port), ids in self._pair_edges.items():
            line = lines.pop((out_port.view, in_port.view), None)
            edge = self.graph.edges.get(ids[0]) if ids else None
            if line is not None and edge is not None:
                beside.setdefault((edge.source, edge.target), []).append(line)
            elif line is not None:
                line.take_route(None)
        for owner, (out_port, in_port) in self._viewer_pipe.items():
            line = lines.pop((out_port.view, in_port.view), None)
            if line is not None:
                beside[owner, _text_key(owner)] = [line]
        for line in lines.values():  # fading out with the nodes that leave
            line.take_route(None)
        for link, group in beside.items():
            route = routes.get(link)
            for k, line in enumerate(group):
                if route is None:
                    line.take_route(None)
                    continue
                aside = route.aside * (2 * k / (len(group) - 1) - 1) if len(group) > 1 else 0.0
                line.take_route(route._replace(aside=aside))

    @property
    def plain(self) -> bool:
        """Nothing says how the nodes look but their types (no perspective, or one that only
        says which nodes are shown)."""
        return self.perspective is None or self.perspective.plain

    @property
    def layered(self) -> bool:
        """Whether the layered layout places the nodes: not a perspective, nor the host."""
        return not self._arranged and not (self.placer is not None and self.plain)

    def _tell_layered(self) -> None:
        if self.layered != self._told_layered:
            self._told_layered = self.layered
            if self.layered_changed is not None:
                self.layered_changed(self._told_layered)

    def _layered(self) -> tuple[dict, dict, dict]:
        """(items, scene nodes, positions) of the layered layout, text viewers included, or
        of the host's ``placer`` when it has one and no perspective is in use."""
        items = {mid: scene.view for mid, scene in self._scene.items()}
        nodes = {mid: scene for mid, scene in self._scene.items()}
        self._placed_boxes: tuple = ()
        self._routes = {}
        if self.placer is not None and self.plain:
            positions, boxes = self.placer(lambda mid: (items[mid].width, items[mid].height))
            positions = {m: xy for m, xy in positions.items() if m in items}
            for m in items.keys() - positions.keys():  # the placer did not know it
                positions[m] = (0.0, max((y for _, y in positions.values()), default=0.0))
            for owner, viewer in self._viewers.items():  # a viewer to the right of its owner
                key = _text_key(owner)
                items[key], nodes[key] = viewer.view, viewer
                x, y = positions.get(owner, (0.0, 0.0))
                positions[key] = (x + items[owner].width + self.node_gap, y)
            self._placed_boxes = tuple(boxes)
            return items, nodes, positions
        edges = [(e.source, e.target) for e in self.graph.edges.values()]
        for owner, viewer in self._viewers.items():  # a viewer sits in the rank after its owner
            key = _text_key(owner)
            items[key], nodes[key] = viewer.view, viewer
            edges.append((owner, key))
        room_w, room_h = self._room()
        aspect = room_w / room_h if self.node_graph.viewer().isVisible() else None

        def size(mid: str) -> tuple[float, float]:
            return items[mid].width, items[mid].height

        if self.clear_links:
            links = [(a, b) for a, b in edges if a in items and b in items]
            shape = flow(
                items,
                links,
                size,
                clear=True,
                layer_gap=self.rank_gap,
                item_gap=self.node_gap,
                aspect=aspect,
            )
            ends = Counter(
                (e.source, e.target)
                for ids in self._pair_edges.values()
                if ids and (e := self.graph.edges.get(ids[0])) is not None
            )  # the lines between two nodes: one for each pair of ports
            shared = [link for link, lines in ends.items() if lines > 1]
            self._routes = _routes(shape, self.node_gap, shared)
            return items, nodes, {mid: (r.x, r.y) for mid, r in shape.items.items()}
        positions = layered_layout(
            items,
            edges,
            size=size,
            rank_gap=self.rank_gap,
            node_gap=self.node_gap,
            aspect=aspect,
        )
        return items, nodes, positions

    def _fit_scale(self, positions: Mapping[str, tuple[float, float]], items: Mapping) -> float:
        """The scale at which these positions would fill the room."""
        if not positions:
            return 0.0
        xs = [x for x, _ in positions.values()]
        ys = [y for _, y in positions.values()]
        x1 = max(x + items[m].width for m, (x, _) in positions.items())
        y1 = max(y + items[m].height for m, (_, y) in positions.items())
        self.fitting = QtCore.QRectF(min(xs), min(ys), x1 - min(xs), y1 - min(ys))
        room_w, room_h = self._room()
        return min(room_w / max(x1 - min(xs), 1), room_h / max(y1 - min(ys), 1))

    # ---- text viewers ----------------------------------------------------------------------
    def show_text(
        self,
        node_id: str,
        markdown: str,
        title: str,
        max_lines: int,
        inside: bool | None = None,
    ) -> None:
        """Show ``markdown`` read-only, in a viewer beside a shown node or (``inside``) in the
        node itself, replacing what it shows; it grows to ``max_lines`` lines, then scrolls.
        ``inside`` None keeps where the text is already shown (beside, at first)."""
        if inside is None:
            inside = node_id in self._inside
        if inside:
            self._drop_viewer(node_id)
            self._show_inside(node_id, markdown, max_lines)
            return
        self._drop_inside(node_id)
        owner = self._scene[node_id]
        viewer = self._viewers.get(node_id)
        before = (viewer.view.width, viewer.view.height) if viewer is not None else None
        if viewer is None:
            viewer = self.node_graph.create_node(
                VIEWER_TYPE, name=title, selected=False, push_undo=False
            )
            self._viewers[node_id] = viewer
            out = next(
                (p for p in owner.output_ports() if p.multi_connection()), None
            )  # a single-connection port keeps its own edge; the layout still pairs them
            if out is not None:
                pin = viewer.inputs()["of"]
                out.connect_to(pin, push_undo=False, emit_signal=False)
                self._viewer_pipe[node_id] = (out, pin)
        scroll = viewer.view.scroll if before is not None else 0.0
        viewer.view.set_text(markdown, max_lines)
        viewer.view.setToolTip(title)
        if before is not None:  # the same viewer, read again: keep the place in the text
            viewer.view.scroll_by(scroll / viewer.view._line_height())
        if self.auto_layout and before != (viewer.view.width, viewer.view.height):
            self.layout()  # placed, or its size changed

    def hide_text(self, node_ids: Iterable[str] = ()) -> None:
        """Close the viewers of these nodes (none given: every viewer)."""
        ids = list(node_ids) or self.texts_shown()
        for mid in ids:
            self._drop_viewer(mid)
            self._drop_inside(mid)
        if ids and self.auto_layout:
            self.layout()

    def texts_shown(self) -> list[str]:
        """The nodes whose text is shown (beside them, then inside them)."""
        return list(self._viewers) + list(self._inside)

    def text_inside(self, node_id: str) -> bool:
        """Whether this node's text is shown inside the node."""
        return node_id in self._inside

    def _show_inside(self, node_id: str, markdown: str, max_lines: int) -> None:
        item = self._scene[node_id].view
        panel = self._inside.get(node_id)
        before = (item.width, item.height)
        scroll = panel.scroll if panel is not None else 0.0
        if panel is None:
            panel = self._inside[node_id] = TextPanel(item)
        panel.set_text(markdown, max_lines)
        item.set_text_panel(panel)
        if scroll:  # the same text, read again: keep the place in it
            panel.scroll_by(scroll / panel.line_height())
        if self.auto_layout and before != (item.width, item.height):
            self.layout()

    def _drop_inside(self, node_id: str) -> None:
        if self._inside.pop(node_id, None) is None:
            return
        scene = self._scene.get(node_id)
        if scene is not None:
            scene.view.set_text_panel(None)

    def viewer(self, node_id: str) -> TextViewerNode:
        return self._viewers[node_id]

    def _drop_viewer(self, node_id: str) -> None:
        viewer = self._viewers.pop(node_id, None)
        if viewer is None:
            return
        pipe = self._viewer_pipe.pop(node_id, None)
        if pipe is not None:
            pipe[0].disconnect_from(pipe[1], push_undo=False, emit_signal=False)
        self.node_graph.delete_node(viewer, push_undo=False)

    def close(self) -> None:
        for anim in (
            self._anim,
            self._pivot,
            self._slide,
            self._slide_wait,
            self._reveal_wait,
            self._out_anim,
            self._in_anim,
            self._look,
        ):
            if anim is not None:
                anim.stop()
        self._unsubscribe()
        self._stop_news()
        self.live.close()

    def _add_node(self, node: Node) -> GraphkitNode:
        if node.id in self._scene:  # re-added: treat as an update
            self._update_node(node)
            return self._scene[node.id]
        t = self.types.node_type(node.type)
        scene = self.node_graph.create_node(
            NODE_TYPE, name=self._claim_name(node, t), selected=False, push_undo=False
        )
        scene.view.live = self.live.nodes[node.id]
        scene.view.resized = lambda mid=node.id: self._grew(mid)
        scene.view.row_clicked = lambda row, mid=node.id: self._row_clicked(mid, row)
        self._news.add(node.id)  # a new item has no look yet, whatever its node had
        scene.view._proxy_mode_threshold = self.proxy_below
        self._style(scene, t, node)
        self._fix_sides(scene, t)
        for p in t.ports:
            if p.direction is PortDirection.IN:
                scene.add_input(p.name, multi_input=p.multi)
            else:
                scene.add_output(p.name, multi_output=p.multi)
        self._scene[node.id] = scene
        self._model_of[scene.id] = node.id
        return scene

    def _update_node(self, node: Node) -> None:
        scene = self._scene.get(node.id)
        if scene is None:
            self._add_node(node)
            return
        t = self.types.node_type(node.type)
        name = self._claim_name(node, t)
        if scene.name() != name:
            # set_name() / set_color() push onto NodeGraphQt's undo stack; display must not.
            scene.set_property("name", name, push_undo=False)
        self._style(scene, t, node)

    def _claim_name(self, node: Node, t: NodeType) -> str:
        """The node's name in the scene: its label, or for a second node with the same label,
        "label [Type]", then "label [id]" (D15). Unique, so NodeGraphQt never renames it."""
        self._release_name(node.id)
        for candidate in (node.label, f"{node.label} [{t.title}]", f"{node.label} [{node.id}]"):
            name = " ".join(candidate.split())  # as NodeGraphQt normalises names
            if name and name not in self._name_owner:
                break
        else:
            name = node.id
        self._name_owner[name] = node.id
        self._shown_name[node.id] = name
        return name

    def _release_name(self, node_id: str) -> None:
        name = self._shown_name.pop(node_id, None)
        if name is not None and self._name_owner.get(name) == node_id:
            del self._name_owner[name]

    def shown_name(self, node_id: str) -> str:
        """The name a node has in the scene (its label, unless another node has it too)."""
        return self._shown_name[node_id]

    def _style(self, scene: GraphkitNode, t: NodeType, node: Node) -> None:
        # Colours and forms come from restyle(); here only the tooltip.
        props = ", ".join(f"{k}={brief(v)}" for k, v in list(node.properties.items())[:6])
        scene.view.graphkit_tooltip = f"{t.title}: {node.label}" + (f"\n{props}" if props else "")
        scene.view._tooltip_disable(scene.disabled())

    def _remove_node(self, node_id: str, fade: bool = False) -> None:
        """Take a node away: at once, or (``fade``) after it fades out with the others."""
        self._drop_viewer(node_id)
        self._inside.pop(node_id, None)
        scene = self._scene.pop(node_id, None)
        if scene is None:
            return
        self._release_name(node_id)
        self._added_ports.pop(node_id, None)
        self._model_of.pop(scene.id, None)
        self._hidden.pop(scene.view, None)
        self._revealing.pop(scene.view, None)
        if not fade:
            self.node_graph.delete_node(scene, push_undo=False)
            return
        # its name is free at once: a new node may take it while this one fades
        scene.model.name = f"\0gone:{scene.id}"
        scene.set_selected(False)
        self._ghosts.append(scene)

    def _ports(self, edge: Edge) -> tuple | None:
        src, dst = self._scene.get(edge.source), self._scene.get(edge.target)
        if src is None or dst is None:
            return None
        st, dt = (
            self.types.node_type(self.graph.node(edge.source).type),
            self.types.node_type(self.graph.node(edge.target).type),
        )
        out_name = edge.source_port or next(
            p.name for p in st.ports if p.direction is PortDirection.OUT
        )
        in_name = edge.target_port or next(
            p.name for p in dt.ports if p.direction is PortDirection.IN
        )
        # a port the type does not declare (a derived graph's category, D30) is added, and
        # taken away again when its last edge goes (_prune_ports)
        if out_name not in src.outputs():
            src.add_output(out_name, multi_output=True)
            self._added_ports.setdefault(edge.source, set()).add((True, out_name))
        if in_name not in dst.inputs():
            dst.add_input(in_name, multi_input=True)
            self._added_ports.setdefault(edge.target, set()).add((False, in_name))
        return src.outputs()[out_name], dst.inputs()[in_name]

    def _prune_ports(self) -> bool:
        """Take away added ports no edge uses any more; True if a node lost one."""
        used = {p for pair in self._pair_count for p in pair}
        pruned = False
        for mid, ports in list(self._added_ports.items()):
            scene = self._scene.get(mid)
            if scene is None:
                del self._added_ports[mid]
                continue
            for out, name in list(ports):
                port = (scene.outputs() if out else scene.inputs()).get(name)
                if port is not None and port in used:
                    continue
                ports.discard((out, name))
                if port is None:
                    continue
                for other in list(port.connected_ports()):  # (a text viewer's pipe)
                    port.disconnect_from(other, push_undo=False, emit_signal=False)
                scene.set_port_deletion_allowed(True)
                (scene.delete_output if out else scene.delete_input)(port)
                pruned = True
        return pruned

    def _add_edge(self, edge: Edge) -> None:
        if edge.id in self._edge_ports:
            self._remove_edge(edge.id)
        ports = self._ports(edge)
        if ports is None:
            return
        out_port, in_port = ports
        if ports in self._ghost_pipes:  # drawn again before it faded out: keep it
            self._ghost_pipes.discard(ports)
            pipe = self._pipe(*ports)
            if pipe is not None:
                pipe.setOpacity(1.0)
        elif self._pair_count[ports] == 0:
            out_port.connect_to(in_port, push_undo=False, emit_signal=False)
            if self.animate_ms > 0 and (
                out_port.node().view in self._hidden or in_port.node().view in self._hidden
            ):
                pipe = self._pipe(*ports)
                if pipe is not None:
                    self._hide(pipe)
        self._pair_count[ports] += 1
        self._edge_ports[edge.id] = ports
        self._pair_edges.setdefault(ports, []).append(edge.id)
        self._carry(ports)

    def _carry(self, ports: tuple) -> None:
        """Give the line between these ports the edges it stands for, and their label (D37:
        the core says what)."""
        pipe = self._pipe(*ports)
        if pipe is None:
            return
        live = self.live.edges
        pipe.edges = tuple(live[e] for e in self._pair_edges.get(ports, ()) if e in live)
        self._news_lines.add(ports)
        label = edge_label([e.fact for e in pipe.edges], self.types)
        pipe.set_label(label.text, label.always)

    def _remove_edge(self, edge_id: str, fade: bool = False) -> None:
        ports = self._edge_ports.pop(edge_id, None)
        if ports is None:
            return
        self._pair_count[ports] -= 1
        ids = self._pair_edges.get(ports, [])
        if edge_id in ids:
            ids.remove(edge_id)
        if self._pair_count[ports] > 0:
            self._carry(ports)
        else:
            del self._pair_count[ports]
            self._pair_edges.pop(ports, None)
            out_port, in_port = ports
            pipe = self._pipe(*ports) if fade else None
            if pipe is not None:
                self._hidden.pop(pipe, None)
                self._ghost_pipes.add(ports)  # fades out with the nodes leaving
            elif out_port.node().id in self._model_of and in_port.node().id in self._model_of:
                out_port.disconnect_from(in_port, push_undo=False, emit_signal=False)


def _scaled(rect: QtCore.QRectF, scale: float) -> QtCore.QRectF:
    """``rect`` scaled by ``scale`` about its centre (an item drawn larger or smaller)."""
    if abs(scale - 1.0) < 1e-6:
        return rect
    c = rect.center()
    w, h = rect.width() * scale, rect.height() * scale
    return QtCore.QRectF(c.x() - w / 2, c.y() - h / 2, w, h)
