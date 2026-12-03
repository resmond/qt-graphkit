"""Phase 1b size test in a real window: build, layout, first paint, and repaint time at
"fit all" and at 100% zoom, for a 3-ary tree of N nodes. Opens a window on the desktop.

    uv run python scripts/size_test.py 100 1000 5000     (one process per size)

First run 2026-11-30 (NUC, Wayland, NodeGraphQt 0.6.44), see docs/decisions.md D8:
    n=100   build 0.47 s  layout 0.10 s  first paint 0.04 s  repaint fit-all 12 ms   100% 11 ms
    n=1000  build 4.11 s  layout 0.81 s  first paint 0.22 s  repaint fit-all 33 ms   100% 11 ms
    n=5000  build 23.4 s  layout 11.5 s  first paint 0.97 s  repaint fit-all 817 ms  100% 14 ms
"""

import statistics
import sys
import time

from graphkit_core.model import Edge, Graph, Node, NodeType, Subgraph, TypeRegistry

from qt_graphkit._qt import Qt, QtWidgets
from qt_graphkit.view import ViewSync

if len(sys.argv) > 2:  # several sizes: one fresh process each
    import subprocess

    for arg in sys.argv[1:]:
        subprocess.run([sys.executable, __file__, arg], check=False)
    sys.exit(0)

app = QtWidgets.QApplication(sys.argv[:1])
n = int(sys.argv[1])
types = TypeRegistry([NodeType("Class", style={"color": "#3a6ea5"})])
nodes = tuple(Node(f"n{i}", "Class", f"Class{i}") for i in range(n))
edges = tuple(Edge(f"e{i}", "INHERITS", f"n{i}", f"n{(i - 1) // 3}") for i in range(1, n))
g = Graph()
sync = ViewSync(g, types, auto_layout=False)
w = sync.node_graph.widget
w.resize(1600, 1000)
w.setWindowTitle(f"qt-graphkit size test: {n} nodes")
w.show()
for _ in range(5):
    app.processEvents()
viewer = sync.node_graph.viewer()
scene = viewer.scene()
vp = viewer.viewport()


def timed(f):
    t = time.perf_counter()
    f()
    app.processEvents()
    return time.perf_counter() - t


def repaints(k=8):
    ts = []
    for _ in range(k):
        t = time.perf_counter()
        vp.repaint()
        ts.append(time.perf_counter() - t)
    return statistics.median(ts)


build = timed(lambda: g.merge(Subgraph(nodes, edges)))
layout = timed(sync.layout)
first = timed(
    lambda: (
        viewer.fitInView(scene.itemsBoundingRect(), Qt.AspectRatioMode.KeepAspectRatio),
        vp.repaint(),
    )
)
fit_ms = repaints() * 1000
viewer.resetTransform()
viewer.centerOn(0, 0)
app.processEvents()
one_ms = repaints() * 1000
print(
    f"RESULT n={n} platform={app.platformName()} build={build:.2f}s layout={layout:.2f}s "
    f"first_paint={first:.2f}s repaint_fit_all={fit_ms:.0f}ms repaint_100pct={one_ms:.0f}ms",
    flush=True,
)
w.close()
