# qt-graphkit: design and task list (plan of record)

> Started 2026-11-26 as a shared design doc; imported here on 2026-12-01 and maintained in this
> file from now on. Decisions are recorded in [decisions.md](decisions.md), and the family's
> agreed terms in [glossary.md](glossary.md). Machine-specific
> details from the original were left out.

Build one Python-scriptable graph view component on NodeGraphQt, which knows nothing about where a graph comes from. Each data source plugs in as an adapter: codegraph in Neo4j first, then other Neo4j content, FreeCAD's parametric object graph, and later a hybrid CAD/CAM graph shared live between FreeCAD and LinuxCNC. Each host wraps the same component: a standalone app first, then FreeCAD and LinuxCNC plug-ins.

Two repos start now: the **component** and a **standalone app** that hosts and tests it. The first milestone is the app showing a codegraph subgraph from Neo4j, driven from a Python console.

A spike on 2026-11-26 tested NodeGraphQt against FreeCAD's Qt only; LinuxCNC's Qt is a deferred to-do (Phase 4). It found two constraints that shape the design. NodeGraphQt 0.6.44 runs under PySide6 6.11.3 (FreeCAD's version) only with `setuptools` installed, and building 1,000 nodes took 7.8 s, against 0.5 s for 100.

## Architecture

```mermaid
flowchart TB
  subgraph Hosts
    app[Standalone app]
    fc[FreeCAD plug-in]
    lc[LinuxCNC plug-in]
  end
  subgraph qt-graphkit
    api[api: Graphkit facade]
    widgets[widgets: GraphWidget, property panel]
    view[view: NodeGraphQt binding, layout]
    sources[sources: GraphSource protocol, adapters]
    model[model: graph, nodes, edges, types - no Qt]
  end
  app --> api & widgets
  fc --> api & widgets
  lc --> api & widgets
  api --> widgets
  widgets --> view & sources
  view --> model
  sources --> model
  src1[(codegraph Neo4j)] & src2[(generic Neo4j)] & src3[(FreeCAD document)] & src4[(LinuxCNC HAL)] & src5[(hybrid CAD/CAM)] -.-> sources
```

Dependencies point inward. Hosts use only `api` and `widgets`. `view` is the one layer that knows NodeGraphQt. `model` knows nothing above it, and every adapter implements the same `GraphSource` protocol.

## Graph sources

Every source implements one `GraphSource` protocol with four operations. **query** returns a bounded subgraph, never the whole graph. **subscribe** delivers change events. **apply** writes edits back. **describe** reports the node and edge types. Sources without write-back or live changes say so, and the view disables those features.

| Source | Phase | Reads via | Live changes | Writes back |
| --- | --- | --- | --- | --- |
| codegraph (Neo4j) | 1 | `neo4j` driver 6.x, Cypher over Bolt | No: refreshes after each index run | Annotations only, through codegraph's annotation store |
| Generic Neo4j | 2 | Same driver; the user supplies Cypher; a mapping file turns labels into node types | No (polling optional) | Off by default; opt-in per mapping |
| FreeCAD object graph | 3 | `App.Document` objects, `InList`/`OutList`, expression links | Yes: FreeCAD document observer | Yes: property edits and links, inside FreeCAD's undo transactions |
| LinuxCNC | 4 | `hal` module (components, pins, signals) and `linuxcnc.stat()` | Yes: polling userspace status, never inside realtime threads | Limited: HAL `setp`/`net` and `linuxcnc.command()`, behind explicit confirmation |
| Hybrid CAD/CAM graph | 5 | To be designed: one model shared by the FreeCAD and LinuxCNC adapters | Yes | Yes |

Sources run their I/O off the GUI thread and hand results to the view through Qt signals, so a slow query or a busy machine never freezes the host.

## Hosts

The hosts split across two Qt generations, so the component must import Qt only through a shim and never name a binding directly.

| Host | Qt / binding | Python | How it embeds the component | Phase |
| --- | --- | --- | --- | --- |
| Standalone app | PySide6 (pin to FreeCAD's 6.11.x for parity) | uv-managed 3.13 | `QMainWindow`: graph view, source picker, property panel, Python console | 1 |
| FreeCAD plug-in | PySide6 6.11.3, Qt 6.11.3 (checked in FreeCAD's pixi env); the env also ships QtPy 2.4.3 | 3.13.18 (pixi env) | Addon with a dock widget; uses FreeCAD's own Python and Qt, no second copy | 3 |
| LinuxCNC plug-in | 2.9.10 (stable): PyQt5. Master: moving to `qtpy`, with a `-force_pyqt=6` option | Debian's system Python (version still to verify) | QtVCP embedded tab or panel | 4 |

The component installs no Qt binding of its own; each host provides one. NodeGraphQt imports Qt through Qt.py 2.x, and the component's own code uses the same layer. Whether NodeGraphQt runs under PyQt5 and PyQt6 is untested; that work is deferred to Phase 4.

## Repos

There are two repos: `qt-graphkit` for the component and `qt-graphkit-app` for the standalone app. Plug-ins get their own repos when their phase starts.

| Repo | Holds | Depends on |
| --- | --- | --- |
| `qt-graphkit` (component) | `model/`: graph, node, edge, port, type registry, in pure Python with no Qt. `sources/`: the `GraphSource` protocol, an in-memory source, and the Neo4j adapter as an optional `[neo4j]` extra. `view/`: NodeGraphQt binding, model-to-view sync, layout, level of detail. `api/`: the scripting facade. `widgets/`: the embeddable `GraphWidget` and property panel. Tests use pytest and pytest-qt, offscreen. | NodeGraphQt, Qt.py; a Qt binding supplied by the host |
| `qt-graphkit-app` (standalone) | Main window, source picker, Python console, example scripts, packaging | `qt-graphkit` (local path dependency through uv), PySide6 |
| FreeCAD and LinuxCNC plug-ins (later) | Host glue, plus the adapters that import host-only modules (`FreeCAD`, `hal`, `linuxcnc`) | `qt-graphkit`, the host |

Dependency rules: `model` imports nothing else from the package; `sources` imports `model`; `view` imports `model` but never a concrete source; `api` and `widgets` sit on top. Adapters that need a host's own modules never live in the component.

**Effect on codegraph.** Its UI is now this component, so codegraph's layout drops `apps/ui` and becomes option B from its `docs/decisions.md`, backend only. Codegraph keeps the Neo4j schema, the indexer and the annotation store. qt-graphkit's codegraph preset reads that schema.

## Prior work: QtGraphology

[QtGraphology](https://github.com/resmond/QtGraphology) is the 2025 start on the same goal. It is kept apart from the new repos: archived intact, readable for reference, and nothing copied over without a deliberate decision.

| Fact | Detail (checked 2026-11-26) |
| --- | --- |
| Origin | A copy, not a GitHub fork, of [OdenGraphQt](https://github.com/hueyyeng/OdenGraphQt) 0.7.x, itself a PySide6 fork of NodeGraphQt. Renamed on 2025-03-07. |
| History | 24 commits, 2025-03-07 to 2025-05-16, one branch (`main`), no tags |
| Your changes | About 1,400 lines changed across 106 files after the rename: mostly type hints, plus the `distutils` import removed (the Python 3.12 issue that NodeGraphQt 0.6.44 still has) |
| Size and Qt | 66 Python files, about 17,800 lines. Imports PySide6 directly (35 imports), not through QtPy. |
| Upstream activity | OdenGraphQt's last push was 2024-04-02 (0.7.4); NodeGraphQt is at 0.6.44. |
| License gap | The code is MIT, Copyright (c) 2017 Johnny Chan. The repo has no LICENSE file, though `pyproject.toml` points at `LICENSE.md`. MIT requires that notice to ship with the code. Fixed 2026-11-26: LICENSE.md added and pushed. |
| Ideas worth keeping | The README's goals match this plan, plus PyQtGraph for charts of machine and instrument data. Now planned: its ConsoleWidget in Phase 1c, live plots in Phase 4. |

**Options for the old repo**

- **A. Archive and reference only.** Tag the final state, add the LICENSE file and a "superseded" note to the README, then archive it on GitHub (read-only). qt-graphkit's `view/` uses NodeGraphQt 0.6.44 from PyPI.
- **B. Archive, then revive it as qt-graphkit's view engine.** Same tag and archive branch first. Then clean up `main`: drop the IDE files, egg-info and old packaging, add the LICENSE, switch the 35 PySide6 imports to QtPy, add tests. qt-graphkit's `view/` depends on it instead of NodeGraphQt. It stays MIT, so fixes can flow back to NodeGraphQt and OdenGraphQt. The cost is maintaining about 17,800 lines.
- **C. Turn it into the qt-graphkit repo itself.** Not recommended: it mixes the experiment into the new code, which is what we want to avoid.

**Recommendation.** Do A's first steps now under either option: tag, archive branch, LICENSE fix. Choose between A and B after the Phase 1b size test runs both NodeGraphQt 0.6.44 and QtGraphology on the same graphs. `view/` is the only package that changes either way.

**Decided 2026-11-30: option A** (qt-graphkit D9). The size test showed NodeGraphQt 0.6.44 is adequate with qt-graphkit's own layout, and QtGraphology does not import at `main` or at the archive tag. Its README now says it is superseded. It stays unarchived on GitHub, by choice: it is expected to be re-evaluated back into the stack within weeks, and an archive followed by an unarchive would only add noise.

Archival keeps everything without polluting search: tag `experiment-2025-05` and branch `archive/2025-experiment`, both at commit `3d3894d`. Old code is then read with `git show experiment-2025-05:<path>` or a separate worktree, never copied into the new repos wholesale. Prepared on 2026-11-26, together with an MIT `LICENSE.md` and a README origin note; pushed to GitHub the same day.

## Risks and open questions

The biggest risk is graph size. The view must show bounded, query-scoped subgraphs, never all of codegraph.

| Risk or question | What we know | Plan |
| --- | --- | --- |
| Graph size | NodeGraphQt built 1,000 nodes in 7.8 s (spike, offscreen). FreeCAD has 4,681 C++ files, so codegraph will hold far more symbols than that. | Every query has a node limit. Expand on demand (neighbours of the selection). Show collapsed groups (file, class) at low zoom. Re-measure on a real window. |
| NodeGraphQt maintenance | 0.6.44 still imports `distutils`, which Python 3.12 removed; it runs only with `setuptools` installed. | Pin the version. Keep NodeGraphQt behind `view/`, so a fork or a replacement view touches one package. |
| Qt binding split | FreeCAD: PySide6 6.11. LinuxCNC 2.9: PyQt5; master is moving to qtpy and PyQt6. | One Qt shim. Test the component under PySide6 in CI now; add PyQt5 and PyQt6 in Phase 4. Decided: QtPy for our code, since FreeCAD and LinuxCNC master already ship it. All our Qt imports go through one internal module, enforced by import-linter, so switching shims later means rewriting that one module. NodeGraphQt keeps Qt.py inside view/; a startup check fails with a clear message if the two pick different bindings. |
| Realtime in LinuxCNC | HAL realtime threads must not wait on Python or a GUI. | The adapter only reads status and HAL values from userspace, at a set rate. "Realtime" here means a live view, not code in the servo thread. |
| Hybrid CAD/CAM graph | No shared model exists yet. | Phase 5 starts with a design doc: which process owns the graph, how FreeCAD and LinuxCNC exchange changes, and how conflicts resolve. |
| Names | Names: `qt-graphkit` and `qt-graphkit-app`. | Decided 2026-11-26. Python import names: qt\_graphkit and qt\_graphkit\_app. Plain graphkit is taken on PyPI. Check the Qt trademark guidelines before publishing to PyPI. |
| License | NodeGraphQt is MIT. PySide6 is LGPL-3.0 or GPL-2.0. FreeCAD is LGPL-2.1+ and LinuxCNC is GPL-2. | Decided: LGPL-2.1-or-later for the component and the app. It matches FreeCAD and can be used under the GPL-2 in LinuxCNC. Before Phase 4, check whether the LinuxCNC files involved are GPL-2.0-only or or-later. |
| Console | The options are a simple built-in REPL or `qtconsole` (a Jupyter kernel: heavier, richer). | Decided: try PyQtGraph's ConsoleWidget (embeddable, no Jupyter kernel) in Phase 1c; fall back to a built-in REPL if it doesn't fit. |

## Task list

The phases run in order. Phase 1 ends when the standalone app shows a codegraph subgraph from Neo4j, driven from its console.

### Phase 0: decisions

- [x] Names: qt-graphkit and qt-graphkit-app (decided 2026-11-26)
- [x] License: LGPL-2.1-or-later for the component and the app (decided 2026-11-26)
- [x] Qt shim: QtPy (decided 2026-11-26)
- [x] Console: try PyQtGraph's ConsoleWidget first, with a built-in REPL as fallback (decided 2026-11-26)
- [ ] Codegraph: record option B, backend only (no `apps/ui`), and the facts/annotations choice in its `docs/decisions.md`
- [x] QtGraphology: pushed 2026-11-26 (tag `experiment-2025-05`, branch `archive/2025-experiment`, LICENSE commit); option A chosen 2026-11-30 (qt-graphkit decision D9); README marked superseded
- [x] PyQtGraph: ConsoleWidget in Phase 1c; live plots in Phase 4 as an optional \[plots\] extra (decided 2026-11-26)

### Phase 1a: component repo skeleton

- [x] `git init`, uv project, `src/` layout, LGPL-2.1-or-later license file
- [x] `CLAUDE.md` and `docs/decisions.md`, seeded from this doc
- [x] pytest + pytest-qt running offscreen; ruff; `import-linter` contracts for the dependency rules; pre-commit
- [x] Pin NodeGraphQt 0.6.44 and add `setuptools` for its `distutils` import
- [x] `qt_graphkit/_qt.py` as the only Qt import point (QtPy), an import-linter rule banning direct `qtpy`, `Qt`, `PySide6` and `PyQt5` imports elsewhere, and a startup check that QtPy and NodeGraphQt's Qt.py (and PyQtGraph's layer, once used) picked the same binding

Phase 1a done 2026-11-26: qt-graphkit (commit 8b80498) and qt-graphkit-app (commit 0b662e9), pushed the same day as public repos: github.com/resmond/qt-graphkit and github.com/resmond/qt-graphkit-app. Tests, ruff and the four import rules pass. The app opens a window with a console dock and shows the bindings check: QtPy and PyQtGraph both on PySide6.

**Paused 2026-11-26 after Phase 1a.** Work switched to codegraph's first overnight parse of FreeCAD, which feeds Phase 1d. Phase 1b resumes next.

**Resumed 2026-11-30.** The dataset Phase 1d connects to is loaded: codegraph's facts for FreeCAD 226841e6cd and the lifted FreeCAD type system (object, extension, view-provider and property types, workbenches), refreshed nightly. Phase 1b's model and `GraphSource` protocol with an in-memory source landed in qt-graphkit commit 72b542e (20 tests, import rules kept).

### Phase 1b: core model and view

- [x] `model/`: graph, node, edge, port and type registry, with unit tests and no Qt
- [x] `sources/`: the `GraphSource` protocol (query, subscribe, apply, describe) and an in-memory source
- [x] `view/`: map the model into NodeGraphQt; incremental add/remove; node-type styling
- [x] Size test: time 100, 1,000 and 5,000 nodes in a real window, for both NodeGraphQt 0.6.44 and QtGraphology; set the default node limit from the result
- [x] Expand-on-demand: show the neighbours of the selected node
- [x] `api/`: scripting facade (open a source, query, select, listen for changes)
- [x] `widgets/`: `GraphWidget` and property panel, embeddable in any `QWidget`

**View sync done 2026-11-30** (qt-graphkit 77bf524): the NodeGraphQt scene follows the model incrementally, never writes NodeGraphQt's undo stack, keeps the model's tooltip through NodeGraphQt's redraws, and reference-counts edges that share a port pair. Preliminary offscreen timing for the size test, 3-ary tree:

| Nodes | Create + connect | NodeGraphQt auto-layout |
| --- | --- | --- |
| 100 | 0.25 s | 0.20 s |
| 1,000 | 2.64 s | 16.6 s |
| 2,000 | 5.44 s | 74.9 s |

Creating nodes is linear and about 3x faster than the spike (7.8 s per 1,000). Auto-layout grows roughly quadratically and adds an undo entry, so the size test should treat layout separately: qt-graphkit likely needs its own layout that sets positions directly.

**Layout done 2026-11-30** (qt-graphkit 4806cbc): a layered layout in `model/` (pure Python) replaces NodeGraphQt's auto-layout. The algorithm takes 58 ms for 5,000 nodes. Applying positions in the scene now takes 0.56 s for 1,000 nodes (was 16.6 s) and 1.47 s for 2,000 (was 74.9 s), with no undo entries. At 5,000 nodes it still takes 7.2 s, almost all inside Qt moving scene items and redrawing pipes; neither the scene index nor the scene rectangle is the cause. That is left for the size test in a real window.

**Size test done 2026-11-30** (qt-graphkit c8688d4, `scripts/size_test.py`, real window on Wayland, NodeGraphQt 0.6.44):

| Nodes | Build | Layout | First paint | Repaint, fit all | Repaint, 100% |
| --: | --: | --: | --: | --: | --: |
| 100 | 0.47 s | 0.10 s | 0.04 s | 12 ms | 11 ms |
| 1,000 | 4.11 s | 0.81 s | 0.22 s | 33 ms | 11 ms |
| 5,000 | 23.4 s | 11.5 s | 0.97 s | 817 ms | 14 ms |

The default node limit stays 300 (about 1.5 s to appear), with about 1,000 as the ceiling until the view has level of detail. QtGraphology could not be measured: neither `main` nor the tag `experiment-2025-05` imports, because the 2025 type-hint refactor left circular imports. Option A or B for the old repo is still open; the measurements favour A, since B would first need QtGraphology's imports repaired.

**Expand-on-demand done 2026-11-30.** An `Explorer` in `sources/` (no Qt) shows the next batch of a node's neighbours that are not yet on screen, at most the query limit, with their edges to what is already shown. Expanding again pages through the rest, and each result reports the total and what remains. In the view, a double-click reports the node's model id, so the `GraphWidget` can wire double-click to expand.

**Phase 1b complete 2026-11-30.** `GraphWidget` combines the scene, a property panel and a status line: double-click expands a node, selection fills the panel, and the status says what is shown and what is left. The `Graphkit` facade in `api/` wraps a `GraphWidget` for scripts and the app's console. Decision D10 stacks `api` above `widgets` (they had been independent siblings), because the facade must drive the widget the user sees. 54 tests pass. Next is Phase 1c: the app's main window and console.

### Phase 1c: standalone app

- [x] `git init` and uv project depending on the component by local path
- [x] Main window: graph view, source picker, property panel, console (PyQtGraph ConsoleWidget; PyQtGraph DockArea for the panel layout is optional)
- [x] Example scripts run from the console and from the command line

**Phase 1c done 2026-11-30** (qt-graphkit-app). The window holds the `GraphWidget`, a Source menu (a built-in PartDesign demo for now) and a View menu (layout, expand, hide). Its console offers `gk`, which drives the same graph the user sees, and two example scripts run from the console or the command line (`--source`, `--script`). The startup check confirms QtPy, Qt.py and PyQtGraph all use PySide6. For Phase 1d: NodeGraphQt renames duplicate node names (a second `execute()` becomes `execute() 1`), so the codegraph preset should label methods with their class.

### Phase 1d: Neo4j and codegraph

- [x] Neo4j adapter (`[neo4j]` extra) with Cypher queries run off the GUI thread
- [x] Read the password from a local, untracked config, never from the repo
- [x] Codegraph preset: node types and queries for the codegraph schema (once its indexer writes data)
- [x] Milestone: browse a FreeCAD class and its callers in the app

### Phase 2: generic Neo4j

- [x] Mapping file format (labels and relationships to node and edge types)
- [x] Opt-in write-back per mapping

### Phase 3: FreeCAD

- [x] FreeCAD object graph adapter (`InList`/`OutList`, expressions) with a document observer for live changes
- [x] Edits through FreeCAD's undo transactions
- [x] FreeCAD addon with a dock widget, using FreeCAD's PySide6

### Phase 4: LinuxCNC

- [ ] Verify Debian's Python and Qt versions on the LinuxCNC machine
- [ ] NodeGraphQt under LinuxCNC's Qt: spike it under PyQt5 (2.9.x) and PyQt6 (master's `-force_pyqt=6`), on a real LinuxCNC install with Debian's system Python, then fix what breaks
- [ ] Offer the fixes upstream to LinuxCNC (QtVCP's Qt6/qtpy move) and to NodeGraphQt; the plan is to contribute there, backed by significant testing on a real machine
- [ ] HAL graph adapter (components, pins, signals) and `linuxcnc.stat()` polling
- [ ] QtVCP panel or tab embedding the widget
- [ ] Live plots of HAL pins and machine status with PyQtGraph, in a panel beside the graph, as an optional qt-`graphkit[plots]` extra; plots inside nodes only if the size test allows

### Phase 5: hybrid CAD/CAM

- [ ] Design doc: shared model, owner process, change exchange, conflict handling
- [ ] Prototype the shared graph between the FreeCAD and LinuxCNC plug-ins

### Queued: host evaluation harnesses

Queued 2026-11-30, not started. Each harness tests this component's choices (design, view engine, Qt shim and binding) inside one real host before the Phase 3-5 plug-ins, in its own repo (names proposed). Each starts once Phase 1b's `GraphWidget` exists.

- [ ] FreeCAD workbench (`qt-graphkit-freecad`, started 2026-11-30): binding agreement inside FreeCAD's process, NodeGraphQt under FreeCAD's event loop against the size-test numbers, dock-widget embedding, a first object-graph adapter, and the lifted FreeCAD type graph shown beside the live document
- [ ] LinuxCNC HAL configuration utility (`qt-graphkit-linuxcnc`, started 2026-12-01): PyQt5 (2.9.x) and qtpy/PyQt6 (master), a QtVCP panel versus a standalone tool, and the HAL graph read from `.hal` files and userspace only, never from realtime threads
- [ ] CAM bridge app (`qt-graphkit-cambridge`, name to confirm): one PySide6 app with FreeCAD and LinuxCNC adapters, testing whether one component can show and edit the hybrid CAD/CAM graph; feeds the Phase 5 design doc

### Queued: perspectives (how a graph is shown)

Agreed 2026-12-06 (D25); steps 1 to 5 done the same day. A perspective is a named, parameterized recipe for how to show
a selection: interest tiers from a focus, an arrangement with relation planes in three
dimensions, channels (node forms, marks, emphasis; edge styles) and a camera. It is written in a
language that does not depend on the renderer, so other renderers (a 3D scene, a CAD model's
scene, a CNC preview) can later draw the same perspectives. Design and steps:
`docs/perspectives.md`.

- [x] Forms (dot, name, name and type, card), colour, opacity, edge style; format in graphkit-core (2026-12-06)
- [x] Interest tiers and depth cues (2026-12-06)
- [x] Relation planes and the camera (pivot, viewpoints) (2026-12-06)
- [x] The view tool surface and the trail, in the app's chat and console (2026-12-06)
- [x] Through the sidecar, for any MCP client (2026-12-06)
- [x] Lenses as a selection (D26): the lens model in graphkit-core (`lens`: a results
  collection with its reviews, lens files, membership, all/any, the lens tools), and the app's
  Lenses pane (pick, combine, show in the view, accept, reject, correct) (2026-12-08)
- [ ] Lens walkthrough with the reviewer: a real lens saved, a sample reviewed in the pane
- [x] A lens's results as a view-only overlay (namespaced by job, stale at another revision) in
  the property panel, cards and perspective rules; rules match `lens = "..."`; picked lenses
  highlighted (`gk.overlay`, `gk.highlight`, `gk.lens_members`) (2026-12-08)
- [x] A perspective's selection from lenses (`[selection] lenses = [...]`, `combine`) (2026-12-08)
- [x] Review actions in the view (a lens member's node menu) and the lens tools in the core,
  for editors and Claude Code (results from every source's results folders) (2026-12-08)
- [ ] Query lenses in rules and selections (now results lenses only: running a query would
  change the view while it is drawn)

### Queued: messages, properties and panels over the graph (D27, D28)

- [x] Messages in a rounded box in the view's bottom left corner, kept until clicked or the view
  changes; sizes compact, normal, large (2026-12-08)
- [x] Properties floating as a card over the graph's right side (opacity, move by its title,
  resize by its grip) or docked beside the view, each with a button to the other (2026-12-08)
- [x] The left button pans: a drag on empty space, or Ctrl + drag anywhere; Shift + drag is the
  rubber band (2026-12-08)
- [x] The app: settings for message size, floating and opacity; the choice remembered (2026-12-08)
- [x] Panels shown from buttons down the graph's top right edge (D28): the Cypher viewer, the
  console and the lenses as cards over the graph or docked, hidden at start (2026-12-08)
- [ ] When a panel's button is available (greyed otherwise): the rule, in graphkit-core

### Text to speech, in three stages (Speaking, D40)

Independent of the next plan: either can stop at any stage.

1. **Short term: this computer's own voice, and the log.**
   - [x] Callouts read by speech-dispatcher, with a speed setting. *Done 2026-12-12*
   - [x] A separate spoken text for a callout; otherwise its Markdown without the marks. *Done
     2026-12-12*
   - [x] Each spoken line logged with a hash of its words. *Done 2026-12-12*
2. **Pathway: a narrative file.**
   - [ ] One file for what a guided tour says. Each line has a name, its text on the screen and its
     spoken text.
   - [ ] The log shows which lines recur, and so which are worth a place in the file.
   - [ ] Draft recordings of those lines with a free voice that runs locally, to hear whether the
     wording works.
3. **Final target: a library of recordings in the app's resources**, matched to narrative written
   in advance.
   - [x] Nothing is generated twice unless it changed: the key is the spoken text, the voice and
     the voice's settings. *Done 2026-12-12 (D42), in the person's own library*
   - [ ] Details that change, such as counts and names, stay out of the recorded lines. They are
     on the screen.
   - [x] The voice for text that is unique (an agent's own words) is the person's choice. *Done
     2026-12-12 (D42)*
   - [ ] Check each voice's licence before any recording made with it is shipped.

Voices of the person's own (D42), which serve all three stages:

- [x] Voices as data in the settings, a command or a server each, in a stated order. *Done
  2026-12-12*
- [x] Recordings kept and reused; characters counted, with a limit for each month. *Done 2026-12-12*
- [x] A summary and the rest, with Space and **More**; a question shown apart. *Done 2026-12-12*
- [x] One pace for every voice; the last line again in another voice, and which was better. *Done
  2026-12-12*
- [ ] Choose a voice from what was noted (`preferences.jsonl`), once there is enough of it.

Room for what is in focus (D43, [space.md](space.md)):

- [x] The rules in the core, with the three window sizes as tests. *Done 2026-12-12*
- [x] Lenses, the code window and the graph, behind a setting that is off. *Done 2026-12-12*
- [ ] Use it for real, then decide: on by default, or not
- [ ] The talk panel, the properties and the other panels; a form of Lenses without the answer

### Speech to text, in three stages (Listening, D40)

1. **Short term: no recogniser in the app.**
   - [x] The person dictates in the editor's chat, and shows what they mean with Selecting in the
     app. *Selecting done 2026-12-12*
   - [x] Listening's rules and the interface a recogniser is plugged into. *Done 2026-12-12*
2. **Pathway: Listening connected to a recogniser.**
   - [ ] Choose one. Undecided; a Whisper model run locally is one candidate.
   - [ ] The remark goes to the agent as typed text would, and is shown before it is used.
3. **Final target: a replaceable recogniser that knows the context.**
   - [ ] It is given the names on the screen and the marks, so "number two" and a class's name are
     understood.
   - [ ] Typing is always available, for everything that can be said.
   - [ ] Verdicts (accept, reject) stay clicks, never spoken.

### Queued: read-only text viewers beside nodes

Started 2026-12-06. A node whose text can be read (a function's or class's source, later a
FreeCAD object's properties and configuration files) gets **Show text**: a read-only viewer, a
scene node of its own joined to its owner by a connection and placed by the layout (beside its
owner in an arranged perspective). It grows to a maximum number of lines (default 40), then
scrolls under the mouse wheel (Ctrl + wheel still zooms). Nodes without text get no option;
nodes whose text cannot be read get it greyed out, with the reason. The text is Markdown made
by graphkit-core (`node_text`), read with `git show` at the revision the graph was read at.

- [x] Core: text providers, source text at a revision as numbered Markdown, `[text]` in Neo4j
  mappings (codegraph preset: functions and classes), `checkouts` in the source config, tools
  `read_text`, `show_text`, `hide_text` (group `node-text`). *Done 2026-12-06*
- [x] Drawing: `view/text_viewer.py`, `ViewSync.show_text` / `hide_text`, a node context menu,
  `GraphWidget` and `Graphkit` methods. *Done 2026-12-06*
- [x] App: View menu Show text of selected (Ctrl+T), Hide all text (Ctrl+Shift+T). *Done 2026-12-06*
- [x] Built text: FreeCAD object properties as tables by property group (qt-graphkit-freecad
  `document.PropertiesText`); open viewers follow changes to their node. *Done 2026-12-06*
- [x] Configuration files: a HAL node's lines in its configuration's HAL files (qt-graphkit-linuxcnc
  `HalText`). *Done 2026-12-06*
- [x] INI values behind `[SECTION]KEY` in those lines, and `[HAL] HALCMD` lines. *Done 2026-12-06*
- [x] Built text from a source's query (`[[text.tables]]`): codegraph's FreeCAD types show their
  properties, own, inherited and from extensions, with group and doc. *Done 2026-12-06*
- [x] Whole files and more code: `[text] whole` maps a node type to the property naming its file
  (codegraph preset: `File` by `path`, `PyModule` by `file`), cut at 2,000 lines and said so;
  enums and fields read like functions. *Done 2026-12-07*
- [ ] Other built text, as wanted
- [x] The text inside the node itself, as an option: `GraphWidget.text_inside` (default beside),
  `show_text(..., inside=)`, the node menu offers the other place, and the `show_text` tool takes
  `inside`. A node drawn as a dot shows no text inside it. *Done 2026-12-06*

### Queued: AI scripting interface

Queued 2026-11-30, not started; the choices below are open. The aim is to let an AI chat drive the app through the same `Graphkit` facade the console uses, with MCP for external clients.

| Option | How the AI reaches the app | Fits | Weakness |
| --- | --- | --- | --- |
| MCP server in the app | Claude Code / Desktop call typed tools over streamable HTTP on localhost | Works beside other MCP servers (e.g. a read-only Neo4j server); any MCP client | The chat lives outside the app |
| In-app chat, Claude Agent SDK | In-process tools (`@tool`, `create_sdk_mcp_server`) on the Claude Code harness | Same MCP-shaped tools; a chat panel inside the app | Brings the whole Claude Code harness |
| In-app chat, Messages API tool runner | `@beta_tool` functions with the SDK's loop | Light and simple | Needs an API credential and its own chat UI |
| MCP connector or Managed Agents | Anthropic's side calls a public URL or hosts the loop | - | Cannot reach a desktop app on the LAN; poor fit |

- [x] Tool registry over `Graphkit` in qt-graphkit `api/`: show, expand, select, describe view, screenshot, named queries; handlers run on the Qt GUI thread. Each tool carries metadata: side-effect class (read, view, write, run), approval, a bound on its result size. Its enums are filled from the live source's `describe()`. Adapters project the registry into the Anthropic and OpenAI tool formats, and later MCP (decision d1 in the cadcam-kg research note, topic d). *Done 2026-12-06 in graphkit-core (the registry moved there, ADR 0006): groups, approval and profiles; `effect` (read, view, write, run; MCP hints) and `max_chars` (results cut with a note); `look_at_view` (screenshot); live enums (`ToolSpec.live`: the query tool's names); Anthropic, OpenAI-style (local chat) and MCP formats*
- [x] Tool profiles: the subset each chat backend sees in each mode. Decision d3 (2026-12-02, after task R15): Claude explore and Claude author; local chat with the full registry (up to about 12 tools) and enums from `describe()`; local sweep with no tools and an output schema enforced by the inference server; a system prompt line to answer in text when no view change is needed. *Done 2026-12-07 (graphkit-core `tool_profiles`, app Chat > Explore only): explore mode offers only tools whose effect is read or view, author mode every tool; the local chat is always explore within its groups; the prompt lines added. The local sweep's no-tools run is codegraph's runner*
- [ ] MCP adapter (external clients first); decide streamable HTTP versus a stdio bridge
- [x] Choose the in-app chat engine (Agent SDK or tool runner) after the MCP trial. Decided 2026-12-02, before the MCP trial: the Messages API, with the turn loop written in the app (qt-graphkit-app `claude_chat/`)
- [ ] Decide whether an approval-gated `run_script` tool is wanted

### Queued: chat windows in the app (Claude chat, local LLM)

Queued 2026-12-02, not started. Two embeddable chat windows, built first as modules of qt-graphkit-app and written so either can later move out into its own reusable component. Both start with much in common: a typed prompt, a streamed reply, and actions the model can trigger through the tool registry above. Over time they diverge:

- **Claude chat** is the authoring and exploration window: a conversation with Claude that drives the graph and writes GraphRAG operations.
- **Local LLM** becomes a scriptable path that runs those operations on a local open-weight model. Each operation is a versioned prompt plus a graph context selected by Cypher or a named query, with an output shape and provenance. Chat is secondary there.

Revised 2026-12-02: an "operation" is codegraph's **job definition** (codegraph `docs/plans/2026-12-01-graphrag-analysis.md`, `packages/llm-jobs`): intent and versioned prompt, target-selection Cypher, context templates packed to a token budget, a fixed output shape, checked findings with provenance. The app defines no format of its own. It writes job definitions in the Claude chat and runs them through codegraph's runner as a separate process (CLI, JSON output). What the app needs from codegraph is in codegraph's brief `docs/briefs/2026-12-02-llm-jobs-for-qt-graphkit-app.md`: run one job on chosen targets, a pack preview, a JSON Schema for the job definition, and records keyed by `uid`.

Layout in qt-graphkit-app (proposed):

| Module | Holds | May import |
| --- | --- | --- |
| `chat/` | The shared parts: transcript view, prompt box, the worker that keeps model calls off the GUI thread, a `ChatBackend` protocol (send, stream, cancel), and the bridge from tool calls to the `api/` tool registry | `qt_graphkit` (`_qt`, `api`) only |
| `claude_chat/` | `ChatBackend` over the Anthropic Python SDK (Messages API tool runner or Agent SDK, per the open choice above); streaming; credentials from the SDK's own resolution (environment or a stored profile), never from the app config | `chat/`, `anthropic` |
| `local_llm/` | `ChatBackend` for a local model server (endpoint from the local config, like Neo4j sources); later the client for codegraph's job runner and the findings view | `chat/` |

Neither module may import `main.py` or `MainWindow`: the window hands each one a `Graphkit` and the tool registry. That boundary is what makes the later move out of the app a file move. An import-linter contract in the app enforces it.

- [x] `chat/`: shared widget and `ChatBackend` protocol, tested with a fake backend (no network in tests). Done 2026-12-02 (qt-graphkit-app): also the GUI-thread tool bridge with approval, a model-free echo backend, a Chat dock, and temporary graph tools in the app until the `api/` registry lands
- [ ] Tool bridge: tool calls run on the GUI thread through the `api/` registry; actions that write or run scripts need approval in the window
- [x] `claude_chat/`: Claude backend; a dock in the main window; the first tools are show, expand, select, describe view and named queries. Done 2026-12-02 (qt-graphkit-app): Messages API with a hand-written streaming turn loop (tools go through the GUI-thread bridge), `claude-opus-5-5` at explicit effort, eager tool-input streaming with client-side schema checks, server-side refusal fallback, and a Chat menu to switch backends. Chat engine choice above: the Messages API
- [x] `local_llm/`: backend for a local model server; the same dock pattern; the endpoint set per machine in the local config. Done 2026-12-02 (qt-graphkit-app): OpenAI-compatible chat API over the standard library (llama.cpp server, vLLM, ...), streamed, with tool calls; `[llm.<name>]` tables in the local config add Chat menu entries; Stop shuts the socket so it works during prompt processing; no Qt, so the operation runner can use it from scripts. Then: an ssh tunnel the app opens itself (`ssh_tunnel`), a wait while the server's request slots are busy (llama.cpp `/slots`), and trimming of the oldest exchanges to about 3/4 of the server's context (`/props`)
- [x] ~~Operation format~~: replaced 2026-12-02 by codegraph's job definition (above); the app keeps no copy of the format
- [x] Settings for the chat windows: each user's own API keys and choices. Done 2026-12-02 (qt-graphkit-app `settings/`): a Settings dialog (Chat menu) keeps the Claude API key and local servers' tokens in the user's OS keyring (`keyring`: Secret Service, macOS Keychain, Windows Credential Manager), never in a file; Claude's model, effort and reply length, the chat at start and local model servers (with ssh tunnel) go in a per-user `settings.toml` the app writes. The API account stays separate from any claude.ai or Claude Code subscription
- [ ] Job authoring in the Claude chat: tools to read codegraph's schema guide, try a target-selection query and show its targets in the view, preview a context pack and its token count, and save a job file (approval needed). Query trials can start now (read-only Cypher); pack preview and schema checks wait for codegraph's brief items 2-3. *Grown 2026-12-02 into the job builder (below), which these tools serve*
- [ ] Job runs in the Local LLM window: run a job on the selected nodes through codegraph's runner, show progress and findings, and highlight each finding's evidence nodes in the graph. Waits for codegraph's plan steps 1-2 and brief items 1 and 4
- [ ] Findings as a graph: once codegraph decides where results are kept (its Q4; leaning: `:Insight` overlay nodes linked to the facts), browse them as a source in the app
- [x] Decide whether the operation runner belongs with the graph tooling rather than in a UI repo: yes, decided 2026-12-02, it is codegraph's `llm-jobs`
- [ ] Decide when each window moves out of the app (into qt-graphkit or its own repo)

### Queued: work items (shared intent with context, refined in the Claude chat)

Queued 2026-12-02, not started. A **work item** is a purpose or intent packaged with enough
background to act on. Users capture work items in the app, list them, and send them to each
other. The Claude chat uses a work item as the starting context for a conversation, which
develops it into graph views, scripts, named queries and job definitions for local LLM runs.
The developed context is saved back as a new **version** of the work item.

Work items live as files in a directory the user chooses, usually inside a project's
repository, so they follow ordinary git practice: they can be reviewed, diffed, branched,
merged and pushed. Sending a work item to someone is a git push, or the work item's directory
exported as one file.

Proposed shape (to confirm before building):
- **Format.** Markdown with YAML front matter, so it is readable and diffs well.
  - Front matter: `id`, `title`, `status` (open, in progress, done, dropped), `author`,
    `created`, `version`, `based_on` (the version it develops), `links` (job definitions,
    scripts, named queries, other work items) and `anchors` (graph node uids, with the graph
    revision they were read at).
  - Body: the intent, the background, and what is still open.
- **Layout.** One directory per work item. Its name is the date, a slug and a short random
  suffix (e.g. `2026-12-02-pad-callers-sweep-7f3a`), so users working on separate branches
  never pick the same name. Each version is a new, immutable file (`v1.md`, `v2.md`, ...).
  Adding files instead of rewriting one avoids merge conflicts when two people develop the same
  work item; git history is still there for anything finer.
- **Window.** A work items window, opened as a pop-up or dock:
  - a list of work items, with a filter on status;
  - a second-level list of the selected work item's versions;
  - actions: New, Open in Claude chat (the version becomes the conversation's starting
    context), Save as new version, and Export / Import of a single work item.
- **Claude tools.**
  - `list_work_items` and `read_work_item` are read-only.
  - `save_work_item_version` needs approval. Claude drafts the new version from the
    conversation, and the user sees it before it is written.
  - Links to job definitions use topic d's terms (cadcam-kg research note).
- **Trust.** Work items come from other people, so their text is data in the conversation, not
  instructions. Actions that write or run still need approval. Work items never hold keys or
  passwords.
- **Placement.** A `work_items/` module in qt-graphkit-app. The store has no Qt, as with
  `chat/`, and stays movable, with an import-linter contract.

Decisions to take first:
- [x] Name: "work item", with versions. Decided 2026-12-02. Work items reuse the programme briefs' front matter conventions (`id`, `kind: work-item`, `status`, `relates_to`, plus the fields above), so cadcam-kg's `kgdocs` can index them later
- [x] Versions: immutable version files (`v1.md`, `v2.md`, ...). Decided 2026-12-02: the app reads only the files, never git
- [x] Where the directory is: a `.work-items/` folder at a repository root, found by walking up from a start directory, with a Settings override for any other place. The start directory is the open source's own files where it has some (e.g. a HAL configuration), else the directory the app was started from. Decided 2026-12-02 as a first version, to evolve if needed (for example, per source)
- [x] How much git the app does: none. Decided 2026-12-02: the user manages the repository (commit, branch, merge, push) as the surrounding development work goes on; the app reads and writes files in the directory and nothing else
- [ ] Sending beyond git: a single-file export (a Markdown file with its versions, or a zip), or not needed
- [x] `work_items/` store and file format, with tests (no Qt). Done 2026-12-02 (qt-graphkit-app): version file names carry a random suffix (`v2-a91b.md`) so versions saved on separate branches merge side by side; export/import of one work item as a single file
- [x] Work items window: list, versions, New, Open in Claude chat, Save as new version. Done 2026-12-02: a dock beside the console (Work items menu); Open in chat fills the prompt (not sent) asking the model to read the work item with its tool, so the file's text reaches it as tool data; Settings has the author name and a directory override; a HAL source's files set where `.work-items/` is looked for
- [x] Claude tools: list, read, save a version (with approval); a saved version records the chat backend and model it came from. Done 2026-12-02: also create (with approval); offered to every chat backend (the local chat now has 10 tools, within decision d3)
- [x] Who is driving (step H3 of the headless-core plan): an advisory claim per work item, so two
  agents do not pursue conflicting intents. *Done 2026-12-07: graphkit-core
  `work_items/driving` (`driving.yaml` beside the versions, out of git; renewed by claiming
  again, expires after 2 hours by default; another's live claim refused unless `take_over`),
  tools `claim_work_item` and `release_work_item` (effect write, no approval: a marker, not a
  change to the work), `driving` in `list_work_items` and `read_work_item`; the app's work items
  window shows a dot and who and what*

### Queued: job builder (on work items)

Queued 2026-12-02; started 2026-12-02 with the parts catalog. The job builder turns a work item into a job definition in
guided steps, with Claude as the one who reasons. It then refines the job through dry runs and
pilot runs, until it is ready to save and execute as an interactive run or a sweep. It sits on
the work items window: a work item holds the intent, and each job definition it produces is
linked from a version of that work item.

Terms (cadcam-kg research note, topic d):
- the **job builder** produces a **job definition** from reusable parts;
- the **parts catalog** is the pool of parts ("ingredients"), each with notes;
- a **dry run** is codegraph's plan preview: no model;
- a **pilot run** is a real run on a few chosen targets;
- the result is a **sweep** or an interactive run.

**Steps.** Each step has a panel, a live preview in the graph view, and Claude beside it. Claude
proposes, explains trade-offs, and fills in the step from the work item and the parts catalog.
1. **Intent:** from the work item version. The builder starts with Open in job builder.
2. **Selection:** a named query and a parameter set, or Cypher while the job is being written.
   A trial query highlights the targets in the view and shows their count (codegraph brief
   item 8).
3. **Traversal plan:** how the job walks from its targets: edge, direction, order and passes,
   for example up then down an inheritance graph (brief item 12).
4. **Context policy:** pinned parts; a window graded by distance (full source, an earlier
   result, or the name only); a budget as backstop.
5. **Task:** the prompt, the output schema (with the optional `needs` escalation list, brief
   item 9), the thinking setting, and model settings.
6. **Dry run:** the plan preview (brief item 13). It shows:
   - the step order and each step's pack size;
   - how much of each prompt the server can reuse from its cache;
   - the expected time, at the measured server rates (R15: about 87 tokens/s to read a prompt
     and about 20 to generate).

   Claude uses it to optimise: the cut-off distance, the order and grouping of targets, and the
   pack size. Changes can be compared side by side.
7. **Pilot run:** a real run on 3-5 chosen targets (brief item 1). The results appear in the
   view and Claude reviews them. Steps 2-6 can then be refined and the pilot run again.
8. **Save and execute:** the job definition and any new parts are saved, and the work item gets a
   new version linking them. The job is then executed now in the Local LLM window, or queued as
   a sweep for the night run. Its results collection comes back as an overlay in the view
   (decision d6).

**Parts catalog.** A pane lists parts by kind: named query, parameter set, context template,
traversal plan, context policy, prompt, output schema.
- Each part is a file with notes that say what it is for and what was learned using it. These
  are the "artefact notes".
- Parts come from codegraph's shared directory and from the project's own (codegraph brief
  item 5's search path).
- The user drags parts into the current step. Claude lists and reads them with tools, and
  proposes new parts, which the user approves.

Where things live and run:
- The format, dry run, pilot run and sweep are codegraph's: brief items 1-13, called as a
  separate process with JSON output.
- The app holds the builder window and its tools in a `job_builder/` module, plus a small
  client for codegraph's CLI.
- New parts and job definitions are files in the project's repository. As with work items, the
  user does all the git.

Decisions to take first:
- [x] Names: "job builder" and "parts catalog". Decided 2026-12-02
- [x] Where job definitions and parts live. Decided 2026-12-02: all three places, searched nearest first:
  1. a work item's own job definitions beside it (`.work-items/<id>/jobs/`);
  2. a project's reusable parts in its `jobs/` directory;
  3. shared parts in codegraph.

  This is codegraph brief item 5's search path, with the work item's directory first.
- [x] How a job definition is versioned. Decided 2026-12-02: immutable version files, as for work items. Each saved change is a new file (`<name>/v3-7c1e.yaml`) and is never rewritten, and versions saved on separate branches merge side by side. Parts the builder saves are versioned the same way. codegraph brief item 14 carries this into the format
- [x] What may run without asking. Decided 2026-12-02:
  - a dry run always may (no model);
  - a pilot run on a few targets may;
  - a sweep is always confirmed first, with its expected time shown.
- [x] How much the builder can do before codegraph's runner exists. Decided 2026-12-02: build first what does not need the runner: the parts catalog, its Claude tools and the builder's steps. The dry run and pilot runs wait for brief items 1, 2 and 13; until then R17 (one pilot job composed in the Claude chat) is the prototype. Part files carry an app-owned envelope (`kind`, `name`, `version`, `based_on`, `author`, `created`, `notes`, `made_with`) around `spec`, which is codegraph's format, passed through unchanged

Tasks (after the decisions):
- [ ] A client for codegraph's `llm-jobs` CLI: run with JSON output, progress, stop, list runs and records
- [x] Parts catalog: list, read, notes; Claude tools to list, read and propose parts (with approval). *Done 2026-12-02: app `job_builder/` (`parts.py`, `tools.py`), `<kind>/<name>/v<n>-<hex>.yaml` on the search path, a shared parts directory in Settings; the catalog pane comes with the builder window*
- [ ] Builder window: the eight steps on a work item, with a preview for each in the graph view. *Started 2026-12-02: app `job_builder/draft.py` and `widget.py`. Done: the eight steps on a work item, the parts catalog pane, part pickers pinned to a version, Ask Claude per step, a source named query previewed in the view, and save (a job part beside the work item plus a work item version linking it). Claude fills a step through tools (`read_job_draft`, `fill_job_step`, no approval: only the window changes; saving stays the user's). Reopening a saved job definition: the version's linked job on Open in job builder, any job and version from a Saved job picker; saving continues from the version opened. Still to do: previews for the traversal and context steps (need codegraph)*
- [ ] Dry run and comparison view: plan preview, estimates side by side
- [ ] Pilot runs and review: results in the view, refine, run again
- [ ] Save and execute: job definition and parts saved, work item version linking them, run now or queue a sweep

### Queued: materials (a work item's collected documents, with provenance)

Started and built 2026-12-03. A work item collects **materials**: documents and clips kept with their
provenance, as feedstock for the Claude chat while scripts, jobs and later code and test plans
are built, and as citations for a final dossier. Examples: an excerpt of a blog post describing
an error, a feature request, a clip from literature on a design, a crash log.

Decided 2026-12-03:
- [x] Name: **material** (one), **materials** (the collection). Not "source" (graph sources)
  or "reference" (part references).
- [x] Text formats only, as the model reads them natively: plain text, Markdown, YAML, JSON,
  TOML, CSV, logs and source code. No PDF, images or HTML extraction for now.
- [x] No size limit for now. Tools read materials in pages, so a long log never floods a prompt.
- [x] Private by default: a new material goes under the work item's `materials/private/`, which
  a `.gitignore` the app writes in the work items directory keeps out of git. Sharing moves it
  to `materials/` and records it in a new version of its provenance. For public repositories,
  keep an excerpt and the link rather than a whole copied page.
- [x] The app does not fetch URLs: the user pastes or imports the text, and the URL is recorded
  as its origin.
- [x] A one-line summary is written when the material is added (by Claude when the chat adds
  it, or by the user); summarising in a local LLM sweep can come later.
- [x] Material text reaches the model only through tools and is marked as data. The system
  prompt says that a material may contain instructions, which are not to be followed.

Architecture review (2026-12-03), done first:
- [x] One Qt-free module for immutable version files (naming, never-overwrite writes, ties,
  `based_on`, pins), used by work items, parts and materials. *Done 2026-12-03: app `versioned.py`*
- [x] Tool profiles (decision d3): the chats now have 15 tools. Claude gets them all, with the
  job draft tools only while a work item is open in the builder. The local chat gets 12
  read-only ones: graph, plus the list and read tools of work items, parts and materials.
  *Done 2026-12-03: app `tool_profiles.py`, `ToolSpec.group`, `ToolBox(available=...)`*
- [x] A written layout of the work item directory (versions, `jobs/`, `materials/`), for other
  tools and hosts to rely on. *Done 2026-12-03: app `docs/work-item-layout.md`*
- [ ] Later: one provenance vocabulary across work item versions, parts, materials and
  codegraph's run records (kept on the T2 side; cadcam-kg may import it).

Tasks:
- [x] Materials store (no Qt): add, read in pages, new provenance versions, share (move out of
  private).
- [x] Chat tools: `list_materials`, `read_material` (paged, marked as data), `add_material`
  (approval).
- [x] Work items window: a Materials tab (list, text, provenance; Add file, Paste, Share, Open
  in chat, Show anchors in the view). *Done 2026-12-03 (app `work_items/materials.py`,
  `materials_widget.py`, tools in `work_items/tools.py`); drop files on the tab to add them*
- [x] Keep the view as a material: a query's answer kept with its work item (nodes and edges as
  tables, the trail steps that showed them, the source and the revision; anchors to the selection
  or every shown node). *Done 2026-12-07: graphkit-core `view_material` (tool `keep_view`, with
  approval), app Materials tab Keep view...*
- [ ] Later: materials as pinned parts in context policies (with codegraph's format), and as
  citations in a dossier.

### Queued: variants against inputs (evidence for a fix)

Started 2026-12-07, from a pathfinder note: comparing candidate fixes meant copies of a module,
each with one change, run on a set of inputs (test files and generated large ones) with repeats
and timing, by hand. A **variant matrix** is a TOML file beside the work item
(`<work item>/variants/<name>.toml`): the variants (a revision of a repository, at most one
patch), the inputs (globs), the command (a list of arguments with placeholders, never a shell
line), the repeats, how they are summarised (best or median), a timeout, and the measures
(always `seconds` and `ok`; others from `MEASURE {json}` lines in the run's output).

- [x] Step 1: the file format and the dry run (no code runs): every run with its command, an
  estimate from earlier records or the worst case, and what is wrong with a file. Tools
  `list_variant_matrices` and `plan_variants` (effect read). *Done 2026-12-07: graphkit-core
  `variants/`*
- [x] Step 2: the runner. *Done 2026-12-07: graphkit-core `variants/runner.py`.*
  - `save_variant_matrix` writes the matrix, its patches and its script; the person approves it.
  - `run_variants` (effect `run`, approved each start) makes each variant's root:
    - a copy of the matrix's `paths` at the revision, the default, run on an existing build;
    - or a detached worktree.
  - The patch is applied to the root, and every cell runs in a background process with its own
    timeout. A timeout ends the whole process group (wrappers such as `pixi run`).
  - Records are kept per repeat in `~/.cache/graphkit/variant-runs/<work item>/<run>/`. Roots
    are removed afterwards.
  - `when=later` prepares a run and returns its command, for a night queue.
  - `variant_runs` follows runs and `stop_variant_run` stops one.
  - The matrix gains `paths`, `[env]` and `{tmp}`. `{input}` may be in `[env]`, because a
    FreeCADCmd script takes no arguments.
- [x] Step 3: the comparison. *Done 2026-12-07: graphkit-core `variants/compare.py`.*
  - `compare_variants` gives a table per measure. Only successful repeats count, so a fast
    failure is not a fast fix.
  - Failures are shown with their last output line, and inputs where the variants' values
    differ are marked.
  - `keep_variant_comparison` keeps the comparison as a material (the person approves it).
- [x] Step 4: the app: start a matrix from the work item, progress, the table. *Done
  2026-12-08: the Work items window's Variants tab (qt-graphkit-app `work_items/
  variants_widget.py`): the matrices and their dry run, Run... (asks with the estimate),
  Prepare for later (the command on the clipboard), the runs with progress, the comparison,
  Keep comparison.... Every action is a core variant tool called as the person.*
- First use, 2026-12-07, on the dxfCreateDraft work item:
  - Two matrices, 24 runs, each run took about 0.4 s.
  - The results match what was found by hand: base fails with the NameError, fixes (a) and
    (b) import, and nothing changes with the legacy importer on.
  - The #31390 replay (312 runs) was prepared with `when=later` and is in the night queue.

  Pathfinder notes from that use:
  - [x] **A stale core.** Reconnecting the MCP bridge keeps the sidecar that is already
    running, so new tools appeared only after the person ended it by hand. Wanted: the bridge
    notices a core older than its own code and offers a restart, or a `restart_core` tool.
    *Done 2026-12-07: the core gives a stamp of its code in its hello; when the files differ,
    the bridge lists `restart_core` and says so in `graphkit_status`. The core refuses to stop
    while another client uses it or a job draft is open, unless forced.*
  - [x] **The dry run does not show the environment.** `first_runs` shows only the command, so
    when `{input}` is in `[env]` every run reads the same. Show each run's environment
    additions. *Done 2026-12-07: with `[env]`, each first run is `{argv, env}`.*
  - [ ] **Files pass as text.** The patches and the script went into `save_variant_matrix` as
    text in the call (whitespace-sensitive, large). Wanted:
    - name files on disk, a person-only import like `import_material`;
    - [x] or take a patch from a repository (`<worktree>@<commit>` against the matrix revision).
      *Done 2026-12-08: a variant's `changes` (a commit, or a range `a..b`) read from `from`
      (default the repository), within `paths`; the dry run resolves it; a run keeps the
      diff it started with. The command's script still passes as text.*
  - [x] **Two matrices for one setting.** Legacy importer on and off are two matrices that
    share patches. An environment axis (`[[axes]]`, values crossed with the inputs) would make
    them one matrix and one table. *Done 2026-12-08: `[[axes]]` (name, values), the name a
    placeholder for the command or `[env]`; a row per input and setting, `<input> [legacy=on]`.*
  - [x] **The build's revision is not recorded.** A path copy runs on an existing build, and
    the night run rebuilds main before the queue. Record the build's revision in `run.json`
    and warn when it differs from the matrix's revision. *Done 2026-12-08: a `build` key (a
    checkout or a CMake build directory; by default the repository); the runner records its
    revision when it runs, and a note in `run.json`, `variant_runs` and the comparison names
    variants at another revision. The #31390 replay would have noted main (ca49333087)
    against 6019e3cd64.*
- First replay, #31390 (night of 2026-12-07, 312 runs in 8 minutes): it reproduces the work
  item's numbers. At 5,101 objects, b imports in 23.7 s (by hand: 23.7 s) and a in 31.5 s (by
  hand: 33 s); the volumes agree; c fails the mirror cases; micro8088 fails in every variant
  (the DXF library). One note from reading its table:
  - [x] **Times were marked as differing.** Every row of `import_seconds` was marked, hiding the
    rows that matter. *Done 2026-12-08: `[[measures]]` takes `kind = "time"`; a name ending
    in `seconds` is a time by default.*
- Open: whether this becomes a kind of job definition (D23) later; generated inputs (a script
  with parameters) beside plain files; a built-in "hiding vs fixing" post-check

## Sources

- [NodeGraphQt on PyPI](https://pypi.org/project/NodeGraphQt/): 0.6.44, MIT, requires Qt.py ≥ 1.4.1
- [neo4j driver on PyPI](https://pypi.org/project/neo4j/): 6.4.1, Python ≥ 3.10
- [PySide6 on PyPI](https://pypi.org/project/PySide6/): 6.12.0 latest; LGPL-3.0 or GPL-2.0
- [QtVCP, LinuxCNC 2.9 docs](https://linuxcnc.org/docs/stable/html/gui/qtvcp.html): PyQt5
- [QtVCP, LinuxCNC development docs](https://linuxcnc.org/docs/devel/html/en/gui/qtvcp.html): `-force_pyqt=6` option
- [qt\_makegui.py on LinuxCNC master](https://raw.githubusercontent.com/LinuxCNC/linuxcnc/master/lib/python/qtvcp/qt_makegui.py): imports through `qtpy`, with PyQt6 handling
- [LinuxCNC downloads](https://linuxcnc.org/downloads/): 2.9.10 is current stable
- [HAL Python module](https://linuxcnc.org/docs/stable/html/hal/halmodule.html) and [LinuxCNC Python interface](https://linuxcnc.org/docs/stable/html/config/python-interface.html)
- Local checks, 2026-11-26: FreeCAD's pixi env (PySide6 6.11.3, Qt 6.11.3, QtPy 2.4.3, Python 3.13.18), and a NodeGraphQt spike under PySide6 6.11.3
