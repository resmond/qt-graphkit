# qt-graphkit

Python-scriptable, source-agnostic graph view component on NodeGraphQt. Hosts: the standalone
app (`~/src/qt-graphkit-app`), later FreeCAD and LinuxCNC plug-ins.
Design doc and phased task list (the plan of record): `docs/plan.md` (imported 2026-12-01 from
the original shared doc; keep it current here). Decisions are recorded in `docs/decisions.md`.
The graph model and the sources (`GraphSource`, adapters, mapping files) live in graphkit-core
(`../graphkit-core`, no Qt, D20); change them there.

## Layout (src/qt_graphkit)
| Package | Holds | May import |
|---|---|---|
| `model/`, `sources/` | re-exports of `graphkit_core.model` and `graphkit_core.sources` (moved, D20), for other packages until they switch | `_moved` |
| `view/` | NodeGraphQt binding, model-to-view sync, layout | `graphkit_core.model`, `_qt`, NodeGraphQt |
| `widgets/` | embeddable `GraphWidget` (scene, property panel, status; double-click expands) | `view`, `graphkit_core`, `_qt` |
| `api/` | `Graphkit` scripting facade, wraps a `GraphWidget` (D10) | everything below, incl. `widgets` |
| `_qt.py` | the single Qt import point (QtPy) + `check_bindings()` | qtpy |

## Rules for Claude
1. Import Qt only from `qt_graphkit._qt`. Never import `qtpy`, `PySide6`, `PyQt5`, `PyQt6` or `Qt`
   elsewhere. Only `view/` may import NodeGraphQt, and via `view/_engine.py`.
2. `uv run lint-imports`, `uv run ruff check`, `uv run ruff format --check .` and `uv run pytest`
   must pass before every commit (pre-commit runs the first three).
3. Don't add a Qt binding to `[project].dependencies`; hosts supply it. PySide6 is a dev dependency only.
4. Adapters that import host-only modules (`FreeCAD`, `hal`, `linuxcnc`) live in the plug-in repos,
   not here.
5. Queries are bounded: never load a whole source graph into the view (1,000 NodeGraphQt nodes took
   7.8 s in the 2026-11-26 spike).
6. Prior work: `~/src/QtGraphology` (tag `experiment-2025-05`). Read it for reference; don't copy
   code from it without an explicit decision.
7. Commit with a clear message after each working change.
