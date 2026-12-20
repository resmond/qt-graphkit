"""What a cue lights up in the graph (D53; the rules are ``graphkit_core.cues``).

``CueLayer`` lies over the graph, under its cards, and lets every click through. It draws a veil
in the graph's own background colour with a hole for each node that is lit, a glow around those
nodes, and the links of the cue. Nothing of the graph is touched: no opacity, colour, selection or
lens. When the layer goes, all is as it was.
"""

from __future__ import annotations

from collections.abc import Sequence

from graphkit_core.mwidget import design as D

from qt_graphkit._qt import Qt, QtCore, QtGui, QtWidgets

COLOR = D.colour("dark", "agent")  # the guide's: design's agent role (D69)
VEIL = 0.5  # of the background, over what is not lit
STRONG, FAINT = 1.0, 0.5
FADE_MS = 260
FOLLOW_MS = 40  # how often it looks whether the nodes have moved


class CueLayer(QtWidgets.QWidget):
    def __init__(self, graph) -> None:
        """``graph``: the ``GraphWidget`` it lies over."""
        self.graph, self.view = graph, graph.sync.node_graph.viewer()
        super().__init__(self.view)
        self.setObjectName("guide-cues")
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.hide()
        self.fade_ms = FADE_MS
        self.nodes: dict[str, float] = {}  # id -> how strongly it is lit, at the end of the fade
        self.links: dict[str, float] = {}  # an edge's id -> the same
        self.target = ""  # the callout's own node: not veiled, and the guide's ring is around it
        self._veil = 0.0
        self._from: tuple[dict[str, float], dict[str, float], float] = ({}, {}, 0.0)
        self._share = 1.0
        self._seen: object = None
        self._fade = QtCore.QVariantAnimation(self)
        self._fade.setStartValue(0.0)
        self._fade.setEndValue(1.0)
        self._fade.valueChanged.connect(self._faded)
        self._fade.finished.connect(self._done)
        self._follow = QtCore.QTimer(self)
        self._follow.setInterval(FOLLOW_MS)
        self._follow.timeout.connect(self._keep_up)

    # ---- what is lit -----------------------------------------------------------------------
    def light(self, cues: Sequence[tuple[Sequence[str], bool]], target: str = "") -> None:
        """``cues``: the nodes of each cue begun so far and whether their links to ``target`` (a
        node, or empty) are lit too. The last is strong. None: the layer goes."""
        was = self._levels()
        nodes: dict[str, float] = {}
        links: dict[str, float] = {}
        for i, (ids, linked) in enumerate(cues):
            level = STRONG if i == len(cues) - 1 else FAINT
            for n in ids:
                nodes[n] = max(level, nodes.get(n, 0.0))
            if linked and target:
                ends = set(ids) - {target}
                for e in self.graph.graph.edges.values():
                    other = {e.source: e.target, e.target: e.source}.get(target)
                    if other in ends:
                        links[e.id] = max(level, links.get(e.id, 0.0))
        self._from = was
        self.nodes, self.links, self._veil = nodes, links, VEIL if cues else 0.0
        if cues:
            self.target = target
            last = cues[-1][0]
            self.graph.sync.bring(last, also=[target] if target else [], ms=2 * self.fade_ms)
            self._place()
            self.show()
            self._follow.start()
        self._fade.stop()
        if self.fade_ms <= 0 or not self.isVisible():
            self._faded(1.0)
            self._done()
        else:
            self._share = 0.0
            self._fade.setDuration(self.fade_ms)
            self._fade.start()

    def _levels(self) -> tuple[dict[str, float], dict[str, float], float]:
        """How strongly each is lit at this moment of the fade."""
        nodes, links, veil = self._from
        t = self._share

        def between(a: dict[str, float], b: dict[str, float]) -> dict[str, float]:
            return {k: a.get(k, 0.0) * (1 - t) + b.get(k, 0.0) * t for k in {**a, **b}}

        return (
            between(nodes, self.nodes),
            between(links, self.links),
            veil * (1 - t) + self._veil * t,
        )

    def _faded(self, share) -> None:
        self._share = float(share)
        self.update()

    def _done(self) -> None:
        if not self.nodes:
            self._follow.stop()
            self._from, self.target = ({}, {}, 0.0), ""
            self.hide()

    # ---- keeping up with the graph -----------------------------------------------------------
    def _place(self) -> None:
        self.setGeometry(self.view.viewport().geometry())
        self.raise_()

    def _keep_up(self) -> None:
        rects = [self.graph.node_rect(n) for n in (*self.nodes, self.target) if n]
        now = (rects, self.view.viewport().geometry())
        if now != self._seen:
            self._seen = now
            self._place()
            self.update()

    def _rects(self, ids) -> dict[str, QtCore.QRect]:
        """Where these are in the view, those that are."""
        port, out = self.rect(), {}
        for n in ids:
            r = self.graph.node_rect(n) if n else None
            if r is not None and r.intersects(port):
                out[n] = r
        return out

    def paintEvent(self, _event) -> None:  # noqa: N802 - Qt override
        nodes, links, veil = self._levels()
        lit, own = self._rects(nodes), self._rects([self.target])
        p = QtGui.QPainter(self)
        ground = QtGui.QColor(*self.view.scene().background_color[:3])
        ground.setAlphaF(min(veil, 1.0))
        open_ = QtGui.QRegion(self.rect())
        for r in (*lit.values(), *own.values()):
            open_ -= QtGui.QRegion(r)
        p.save()
        p.setClipRegion(open_)
        p.fillRect(self.rect(), ground)
        p.restore()  # not setClipping(False): no later clip would work
        for n, r in lit.items():
            if n not in own and nodes[n] < 1:
                ground.setAlphaF(veil * (1 - nodes[n]))
                p.fillRect(r, ground)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        if links:
            self._paint_links(p, links)
        for n, r in lit.items():
            self._glow(p, r, nodes[n])
        p.end()

    def _paint_links(self, p: QtGui.QPainter, links: dict[str, float]) -> None:
        """They run behind the nodes, as in the graph."""
        around = QtGui.QRegion(self.rect())
        for r in self._rects(self.graph.graph.nodes).values():
            around -= QtGui.QRegion(r)
        p.save()
        p.setClipRegion(around)
        to_view = self.view.viewportTransform()
        for edge, level in links.items():
            path = self.graph.sync.edge_path(edge)
            if path is None:
                continue
            color = QtGui.QColor(COLOR)
            color.setAlphaF(0.95 * level if level > FAINT else 0.6 * level)
            pen = QtGui.QPen(color, 1 + 1.6 * level)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            p.strokePath(to_view.map(path), pen)
        p.restore()

    @staticmethod
    def _glow(p: QtGui.QPainter, rect: QtCore.QRect, level: float) -> None:
        box = QtCore.QRectF(rect)
        strong = max((level - FAINT) / (STRONG - FAINT), 0.0)
        ring = 110 * min(level / FAINT, 1.0) + 145 * strong
        p.setBrush(Qt.BrushStyle.NoBrush)
        for wide, alpha in ((11, 45 * strong), (6, 90 * strong), (1.5 + strong, ring)):
            color = QtGui.QColor(COLOR)
            color.setAlpha(min(round(alpha), 255))
            p.setPen(QtGui.QPen(color, wide))
            by = wide / 2 - 1
            p.drawRoundedRect(box.adjusted(-by, -by, by, by), 5 + by, 5 + by)
