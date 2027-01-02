# qt-graphkit

A Python-scriptable graph view component built on [NodeGraphQt](https://github.com/jchanvfx/NodeGraphQt).
It knows nothing about where a graph comes from: each source plugs in as an adapter —
codegraph in Neo4j first, then other Neo4j content, FreeCAD's parametric object graph, and later
a hybrid CAD/CAM graph shared live between FreeCAD and LinuxCNC. Hosts embed the same widget:
the standalone app [qt-graphkit-app](https://github.com/resmond/qt-graphkit-app), then FreeCAD and LinuxCNC plug-ins.

Status: Phase 2. Sources: in-memory, and any Neo4j database through a mapping file (labels and
relationships to node and edge types, named Cypher queries, opt-in write-back); codegraph's
mapping ships as a preset. Decisions: `docs/decisions.md`; agreed terms: `docs/glossary.md`; how surfaces look: `docs/style-guide.md`; rows built from rules that are edited on the panel: `docs/cascades.md`.

## Browsing a Neo4j database

```python
from graphkit_core.sources import Neo4jSource, load_mapping
from qt_graphkit.api import Graphkit

# The mapping format, and this example, are in graphkit-core (D20).
mapping = load_mapping("../graphkit-core/examples/mappings/movies.toml")
gk = Graphkit(source=Neo4jSource("bolt://localhost:7687", ("neo4j", password), mapping))
gk.query("person", name="Keanu Reeves")
gk.expand("Person:Keanu Reeves")
```

Read-only unless the mapping's `[write]` table lists a property and the source is opened with
`writable=True`; then `gk.set("Person:Keanu Reeves", born=1964)` or an edit in the property
panel writes it back (`pip install qt-graphkit[neo4j]` for the driver).

The graph model and the sources live in [graphkit-core](../graphkit-core), with no Qt (D20).

## Development

```
uv sync                 # Python 3.13 + PySide6 6.11.3 (dev binding) + tools
uv run pytest           # offscreen Qt
uv run ruff check && uv run ruff format --check .
uv run lint-imports     # layer and Qt-import rules
uv run pre-commit install
```

The package installs no Qt binding; the host provides one (PySide6, PyQt5 or PyQt6).

## License

LGPL-2.1-or-later. See [LICENSE](LICENSE).
