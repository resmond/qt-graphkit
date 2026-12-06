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
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Iterable

from graphkit_core.model import (
    Edge,
    Graph,
    GraphChange,
    Node,
    NodeType,
    PortDirection,
    TypeRegistry,
    layered_layout,
)
from graphkit_core.perspective import Looks, Perspective, resolve

from qt_graphkit._qt import QtCore
from qt_graphkit.view._engine import NodeGraphQt
from qt_graphkit.view.items import GraphkitNodeItem, desaturated, rgba, style_pipe
from qt_graphkit.view.pan import RightDragPan

IDENTIFIER = "qt_graphkit"


class GraphkitNode(NodeGraphQt.BaseNode):
    """One generic scene node; its ports, title and colour come from the model's NodeType."""

    __identifier__ = IDENTIFIER
    NODE_NAME = "node"

    def __init__(self, qgraphics_item=None):
        super().__init__(qgraphics_item or GraphkitNodeItem)


NODE_TYPE = f"{IDENTIFIER}.{GraphkitNode.__name__}"


class ViewSync:
    def __init__(
        self,
        graph: Graph,
        types: TypeRegistry | None = None,
        node_graph: NodeGraphQt.NodeGraph | None = None,
        auto_layout: bool = True,
        animate_ms: int = 0,
    ) -> None:
        self.graph = graph
        self.types = types or TypeRegistry()
        self.node_graph = node_graph or NodeGraphQt.NodeGraph()
        # Code graphs have cycles (recursion, mutual calls). NodeGraphQt's acyclic mode drops
        # cycle-closing edges, and its check (no visited set) never returns once the graph
        # downstream already has a cycle, so it is off for every graph we show.
        self.node_graph.set_acyclic(False)
        if NODE_TYPE not in self.node_graph.registered_nodes():
            self.node_graph.register_node(GraphkitNode)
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
        self._selection_listeners: list[Callable[[list[str]], None]] = []
        self.perspective: Perspective | None = None
        self.looks: Looks | None = None
        self._defaults: dict[str, dict] = {}  # model node id -> NodeGraphQt's own colours
        # Right-drag on empty space pans, beside NodeGraphQt's middle / Alt+left drag (D17).
        self.pan = RightDragPan.install(self.node_graph.viewer())
        self.node_graph.node_selection_changed.connect(self._notify_selection)
        self._unsubscribe = graph.subscribe(self.apply)
        # Show what the graph already holds.
        self.apply(
            GraphChange(
                added_nodes=list(graph.nodes.values()), added_edges=list(graph.edges.values())
            )
        )

    # ---- reading -----------------------------------------------------------------------
    def scene_node(self, node_id: str) -> GraphkitNode:
        return self._scene[node_id]

    def selected_ids(self) -> list[str]:
        """Model ids of the nodes selected in the scene."""
        return [
            self._model_of[n.id] for n in self.node_graph.selected_nodes() if n.id in self._model_of
        ]

    def connection_count(self) -> int:
        return len(self._pair_count)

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

    def _notify_selection(self, *_args) -> None:
        ids = self.selected_ids()
        if self.perspective is not None and self.perspective.uses_selection:
            self.restyle()
        for callback in list(self._selection_listeners):
            callback(ids)

    def select(self, node_ids: Iterable[str], replace: bool = True) -> None:
        """Select nodes in the scene by model id (unknown ids are ignored)."""
        wanted = set(node_ids)
        for model_id, scene in self._scene.items():
            if model_id in wanted:
                scene.set_selected(True)
            elif replace:
                scene.set_selected(False)
        self._notify_selection()

    # ---- applying changes --------------------------------------------------------------
    def apply(self, change: GraphChange) -> None:
        for edge_id in change.removed_edges:
            self._remove_edge(edge_id)
        for node_id in change.removed_nodes:
            self._remove_node(node_id)
        added = [self._add_node(n) for n in change.added_nodes]
        for node in change.updated_nodes:
            self._update_node(node)
        for edge in change.added_edges:
            self._add_edge(edge)
        resized = self.restyle() if change else False
        if (added or resized) and self.auto_layout:
            self.layout()  # whole graph: fast, and new nodes find their place among the old

    # ---- perspectives (D25) ------------------------------------------------------------
    def set_perspective(self, perspective: Perspective | None) -> Looks:
        """Show the graph under ``perspective`` (bound: parameters filled in), or under the
        types' styles alone with None. Returns what was drawn."""
        self.perspective = perspective
        if self.restyle() and self.auto_layout:
            self.layout()
        return self.looks

    def restyle(self) -> bool:
        """Resolve the perspective again and draw it; True if a node changed size."""
        self.looks = resolve(self.perspective, self.graph, self.types, self.selected_ids())
        resized = False
        glide: list[tuple] = []  # (item, opacity, scale) to reach
        for mid, look in self.looks.nodes.items():
            scene = self._scene.get(mid)
            if scene is None:
                continue
            base = self._defaults[mid]
            for key in ("color", "border_color", "text_color"):
                value = getattr(look, key)
                want = desaturated(rgba(value) if value else base[key], look.desaturate)
                if tuple(scene.get_property(key)) != tuple(want):
                    scene.set_property(key, want, push_undo=False)
            resized |= scene.view.set_form(look.form, look.lines)
            scene.view.set_depth(look.depth)
            glide.append((scene.view, look.opacity, look.scale))
        drawn: dict[tuple, object] = {}
        for eid, look in self.looks.edges.items():
            ports = self._edge_ports.get(eid)
            if ports is not None and ports not in drawn:  # one drawn pipe per port pair
                drawn[ports] = look
                pipe = self._pipe(*ports)
                if pipe is not None:
                    style_pipe(pipe, look.color, look.style, pipe.opacity())
                    glide.append((pipe, look.opacity, None))
        self._move_to(glide)
        return resized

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
        """Fit these nodes in the view; none given (or none shown): every node."""
        views = [self._scene[i].view for i in node_ids if i in self._scene]
        if not views:
            views = [scene.view for scene in self._scene.values()]
        if views:
            self.node_graph.viewer().zoom_to_nodes(views)

    @staticmethod
    def _pipe(out_port, in_port):
        for pipe in out_port.view.connected_pipes:
            if pipe.input_port is in_port.view:
                return pipe
        return None

    def layout(self) -> None:
        """Lay out every node with the layered layout (model.layout), using the drawn node
        sizes. NodeGraphQt's auto_layout_nodes is not used: it grows roughly quadratically
        and writes its undo stack."""
        items = {mid: scene.view for mid, scene in self._scene.items()}
        positions = layered_layout(
            items,
            ((e.source, e.target) for e in self.graph.edges.values()),
            size=lambda mid: (items[mid].width, items[mid].height),
        )
        for mid, (x, y) in positions.items():
            # set_pos() pushes onto the undo stack; display must not.
            self._scene[mid].set_property("pos", [x, y], push_undo=False)

    def close(self) -> None:
        self._unsubscribe()

    def _add_node(self, node: Node) -> GraphkitNode:
        if node.id in self._scene:  # re-added: treat as an update
            self._update_node(node)
            return self._scene[node.id]
        t = self.types.node_type(node.type)
        scene = self.node_graph.create_node(
            NODE_TYPE, name=self._claim_name(node, t), selected=False, push_undo=False
        )
        self._defaults[node.id] = {
            k: tuple(scene.get_property(k)) for k in ("color", "border_color", "text_color")
        }
        self._style(scene, t, node)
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
        props = ", ".join(f"{k}={v}" for k, v in list(node.properties.items())[:6])
        scene.view.graphkit_tooltip = f"{t.title}: {node.label}" + (f"\n{props}" if props else "")
        scene.view._tooltip_disable(scene.disabled())

    def _remove_node(self, node_id: str) -> None:
        scene = self._scene.pop(node_id, None)
        if scene is None:
            return
        self._release_name(node_id)
        self._defaults.pop(node_id, None)
        self._model_of.pop(scene.id, None)
        self.node_graph.delete_node(scene, push_undo=False)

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
        return src.outputs()[out_name], dst.inputs()[in_name]

    def _add_edge(self, edge: Edge) -> None:
        if edge.id in self._edge_ports:
            self._remove_edge(edge.id)
        ports = self._ports(edge)
        if ports is None:
            return
        out_port, in_port = ports
        if self._pair_count[ports] == 0:
            out_port.connect_to(in_port, push_undo=False, emit_signal=False)
        self._pair_count[ports] += 1
        self._edge_ports[edge.id] = ports

    def _remove_edge(self, edge_id: str) -> None:
        ports = self._edge_ports.pop(edge_id, None)
        if ports is None:
            return
        self._pair_count[ports] -= 1
        if self._pair_count[ports] <= 0:
            del self._pair_count[ports]
            out_port, in_port = ports
            if out_port.node().id in self._model_of and in_port.node().id in self._model_of:
                out_port.disconnect_from(in_port, push_undo=False, emit_signal=False)
