# Decisions

Plan of record: [plan.md](plan.md) (design doc and task list; imported 2026-12-01 from the original
shared doc).
Each entry: the decision, then why. Dates are when decided.

## D1. Names — 2026-11-26
`qt-graphkit` (component, import `qt_graphkit`) and `qt-graphkit-app` (standalone, import
`qt_graphkit_app`). Why: plain `graphkit` is taken on PyPI (a computation-graph library).
Before publishing to PyPI, check the Qt trademark guidelines.

## D2. License — 2026-11-26
LGPL-2.1-or-later for the component and the app. Why: open source and compatible with both hosts —
the same license as FreeCAD, and usable under the GPL-2 in LinuxCNC. MIT dependencies
(NodeGraphQt, PyQtGraph) are compatible. Before Phase 4, check whether the LinuxCNC files
involved are GPL-2.0-only or or-later.

## D3. Qt shim: QtPy, through one module — 2026-11-26
All Qt imports go through `qt_graphkit/_qt.py` (QtPy); import-linter blocks direct binding imports.
NodeGraphQt keeps Qt.py inside `view/`; `_qt` sets `QT_PREFERRED_BINDING` so Qt.py follows QtPy,
and `check_bindings()` fails clearly if QtPy, Qt.py or PyQtGraph picked different bindings.
Why: FreeCAD's env and LinuxCNC master's QtVCP already ship QtPy; one import point makes a later
switch a one-module change.

## D4. Console: PyQtGraph ConsoleWidget — 2026-11-26
Try PyQtGraph's `ConsoleWidget` in the app (Phase 1c), with a built-in REPL as fallback.
PyQtGraph live plots come in Phase 4 as the optional `qt-graphkit[plots]` extra.
Why: an embeddable console without a Jupyter kernel; plots earn their cost with live machine data.

## D5. View engine: NodeGraphQt 0.6.44, pinned — 2026-11-26
Needs `setuptools` on Python ≥ 3.12 (it still imports `distutils`). Kept behind `view/`.
Revisit after the Phase 1b size test, which also runs QtGraphology (option B in the design doc).
*Settled by D9 (2026-11-30): option A, NodeGraphQt 0.6.44 stays.*

## D6. Host bindings — facts, 2026-11-26
FreeCAD (NUC pixi env): PySide6 6.11.3, Qt 6.11.3, QtPy 2.4.3, Python 3.13.18 — tested.
LinuxCNC 2.9.10: PyQt5; master moving to qtpy/PyQt6 — **not tested; deferred to Phase 4**, where
the plan is to contribute fixes upstream and test on a real machine.

## D7. Python support
`requires-python >= 3.11` (keeps Debian 12 LinuxCNC hosts possible); development on 3.13.

## D8. Size test and default query limit — 2026-11-30
Real window (NUC, Wayland), NodeGraphQt 0.6.44, 3-ary tree, `scripts/size_test.py`:

| Nodes | Build | Layout | First paint | Repaint, fit all | Repaint, 100% |
|---:|---:|---:|---:|---:|---:|
| 100 | 0.47 s | 0.10 s | 0.04 s | 12 ms | 11 ms |
| 1,000 | 4.11 s | 0.81 s | 0.22 s | 33 ms | 11 ms |
| 5,000 | 23.4 s | 11.5 s | 0.97 s | 817 ms | 14 ms |

Decided: `DEFAULT_LIMIT = 300` nodes per query (about 1.5 s to appear), about 1,000 at most until
the view has level of detail. Why: creating a NodeGraphQt node item costs about 4 ms; at 100% zoom
repaints stay near 11 ms at every size, but zoomed out to fit 5,000 nodes a repaint takes 0.8 s.
Layout uses `model.layered_layout` (NodeGraphQt's auto-layout took 75 s for 2,000 nodes).

QtGraphology could not be measured: neither `main` nor the tag `experiment-2025-05` imports
(circular imports from the 2025 type-hint refactor; a test-only repair of two type-only imports
then hit runtime re-exports between modules). The view-engine choice (design doc option A, keep
NodeGraphQt 0.6.44, vs B, revive QtGraphology) is still open; the measurements favour A, since B
would first need QtGraphology's import structure repaired. *Decided in D9: option A.*

## D9. View engine: option A, NodeGraphQt 0.6.44 from PyPI — 2026-11-30
Keep NodeGraphQt 0.6.44 (pinned, D5) as the view engine. QtGraphology stays archived for
reference only (tag `experiment-2025-05`, branch `archive/2025-experiment`), with a "superseded"
note in its README; nothing is copied from it without a separate decision (CLAUDE.md rule 6).
Why: the size test (D8) shows NodeGraphQt is adequate once layout is our own; QtGraphology does
not import at `main` or at its archive tag, so reviving it (option B) would start with repairing
its import structure and then maintaining about 17,800 lines. Only `view/` knows the engine, so
the choice can be revisited later, e.g. from the host evaluation harnesses.
QtGraphology is not archived on GitHub (owner's choice, 2026-11-30): it is expected to be
re-evaluated back into the stack within weeks, and archiving then unarchiving would only add noise.

## D10. `api` above `widgets`; engine rule counts direct imports only — 2026-11-30
The layers contract now stacks `api` above `widgets` (it had them as independent siblings).
`GraphWidget` does the wiring - double-click to `Explorer.expand`, selection to the property
panel, status text - and the `Graphkit` facade wraps a `GraphWidget`. Why: both need the same
wiring, and the facade must drive the widget the user sees ("select these nodes"); as siblings,
the wiring would be duplicated or the facade could not name the widget. Hosts still use only
`api` and `widgets`.
"NodeGraphQt only inside view" now forbids direct imports only (`allow_indirect_imports`), like
the Qt-import rule: `widgets` and `api` reach NodeGraphQt through `view` by design, and a direct
import outside `view/` still breaks the contract (checked with a probe module).

## D11. Neo4j adapter: mappings, stable ids, one query worker — 2026-11-30
`Neo4jSource` (extra `qt-graphkit[neo4j]`) is read-only and generic; what a database looks like
to the view is a `Neo4jMapping`: label to node type (most specific label first), key and display
property per label, excluded labels, and named Cypher queries. codegraph's mapping is a preset
(`sources/presets/codegraph.py`, checked against the live database: every mapped label has its
key and text property; documentation nodes labelled `:KgDoc` are excluded). Node ids are `"<type>:<key>"`
(e.g. `Function:<usr>`), not Neo4j elementIds, so ids in scripts and saved views survive a
`cg-load`; the source caches elementIds and looks up an unknown id by its key. Neighbourhood
queries return a bounded page plus the total and skip shown nodes, as `InMemorySource` does
(an 8,589-neighbour hub expands in 0.14 s).
Threads: `Explorer` actions are split into build-query / run / merge halves. `GraphWidget` runs
the source call on a single worker thread and merges on the GUI thread (double-click,
`load_async`, `expand_async`); one query at a time, a request while busy is refused, and a result
that arrives after `set_source` is dropped. Synchronous `load`/`expand` remain for scripts and the
`Graphkit` facade, so a script reads its results on the next line. The password never enters the
repo: the source takes `auth` as a pair or a callable (the app reads it from a local command).

## D12. NodeGraphQt acyclic mode off — 2026-11-30
`ViewSync` calls `set_acyclic(False)` on every NodeGraph it drives. Why: code graphs have cycles
(recursion, mutual calls). In acyclic mode NodeGraphQt drops cycle-closing edges, and its check
(`NodeViewer.acyclic_check`, no visited set) never returns when the nodes downstream of a new
edge already form a cycle. That hung the app on its first live codegraph query
(`PartDesign::FeatureExtrude`'s callers); `test_cycles_and_self_loops_are_shown` reproduces it.

## D13. Neo4j mapping files (TOML) and two-key write-back — 2026-11-30
A `Neo4jMapping` can be a file (`qt-graphkit/neo4j-mapping/1`, read by
`sources/mapping_file.py`): labels (key, display property, colour), relationships mapped to edge
types, excluded labels, hidden properties, named Cypher queries, and an optional `[write]`
table. TOML because Python reads it without a dependency, multi-line Cypher fits in `'''`
strings, and the app's sources config is already TOML. Unknown keys, unused or reserved query
parameters, queries that do not return column `n`, and write rules on a key or an unmapped
label are errors that name their place. codegraph's preset is now such a file
(`presets/codegraph.toml`, generated from the Python preset and checked equal), so the format
is used by the one mapping we depend on daily.
Write-back takes two keys: the mapping lists the properties that may be set per label (never
the key), and the source is opened `writable=True` (the app: `write = true` in the local
config). Otherwise `apply` raises `NotSupported` and the panel shows no editable cells. An edit
is checked before anything is sent (allowed property, a value Neo4j can store; `None` would
delete and is refused), runs in a write transaction that matches elementId and key, and fails
if the node changed meanwhile. `SourceDescription.editable` / `can_edit` tell the view what it
may offer. The codegraph preset has no `[write]`: its facts are rebuilt on every `cg-load`
(annotations go through codegraph's annotation files, not the graph).

## D14. Live sources, GUI-thread sources, per-node editability — 2026-11-30
For Phase 3 (FreeCAD) the widget follows live sources: when a source has
`Capability.SUBSCRIBE`, `GraphWidget` subscribes and applies each change on the GUI thread
(`Explorer.follow`): shown nodes are updated or removed, edges between shown nodes follow, new
nodes appear (`show_new`), unshown nodes stay unshown; events from a previous source are
dropped. `SourceDescription.gui_thread` marks a source that must only be called on the GUI
thread (FreeCAD documents are not thread-safe); the widget then calls it inline instead of on
the worker. `SourceDescription.node_editable` refines `editable` per node (FreeCAD's read-only
modes and expression-bound properties differ per object); the panel asks `can_edit_node`.

## D15. Unique scene names: label, then "label [Type]", then "label [id]" — 2026-12-01
NodeGraphQt requires unique node names and silently renames a twin "name 1" (scanning every
node to do so). Real sources have twins: codegraph's many `execute()` methods, and in LinuxCNC
HAL a signal and a component both called `charge-pump`. `ViewSync` keeps the names itself: a
node shows its label; a second node with the same label shows "label [Type title]"; a third of
the same type "label [node id]" (ids are unique). Names are claimed and released as nodes come
and go, so no shown node is renamed under the user; `ViewSync.shown_name(id)` returns it.
Labels in the model are unchanged; sources may still choose distinct labels where that reads
better (qt-graphkit-linuxcnc labels modules "loadrt pid" and functions "pid.0.do-pid-calcs()").

## D16. Mapping query defaults; codegraph keyed on uid (schema 0.4) — 2026-12-01
codegraph's database now holds several projects (FreeCAD, OpenSCAD, NodeGraphQt): its fact
nodes carry `project` and are unique by `uid` (`<project>:<usr|id|path|name>`), while `usr`,
`id`, `path` and `name` repeat across projects. The codegraph preset keys those labels on
`uid` (node ids stay stable and are unique across projects; on a graph from before 0.4 the
key is missing and the source falls back to element ids, as for any unkeyed node). Mapping
files gain a `[defaults]` table: parameters every named query gets unless given. The
codegraph preset's code queries filter by `$project`, default `freecad`, so the Query menu
does not ask for it; a source overrides defaults (`Neo4jSource(..., defaults=...)`, in the
app `query_defaults = {project = "openscad"}`) and an explicit query parameter overrides both.

## D17. Right-drag on empty space pans — 2026-12-02
NodeGraphQt pans with a middle-button drag or Alt + left drag; on KDE (and other window
managers) Alt + left drag moves the window and never reaches the view. `view/pan.py`'s
`RightDragPan`, an event filter `ViewSync` installs on the viewer's viewport, makes a right-button
drag that starts on empty space (no node, port or connection under it) pan too, using
NodeGraphQt's own pan step (`NodeViewer._set_viewer_pan`, private; NodeGraphQt is pinned). A right
click that stays within the platform's drag distance is still a click: the context menu
(NodeGraphQt's graph menu, Undo/Redo) is held back on menu-on-press platforms and shown on
release, and on menu-on-release platforms the menu after a drag is dropped. Right presses on
nodes and connections go to NodeGraphQt unchanged. Every host gets it. D27 adds the left button
(the class is now `DragPan`; `RightDragPan` stays as an alias).

## D18. Editor link: JSON-RPC over a local socket, from the tool registry — 2026-12-02
An editor (first VS Code, through a new `qt-graphkit-vscode` extension) works with a running
qt-graphkit-app over **JSON-RPC 2.0, one JSON message per line, on a local socket**
(`QLocalServer`: a Unix socket on Linux, a named pipe on Windows). The app listens only when
the user turns it on (`--editor-link`, or `editor_link = true` in its settings). Each instance
writes a discovery file (pid, socket, token, protocol version, work items directory) in the
user's runtime directory (`$XDG_RUNTIME_DIR/qt-graphkit-app/`, mode 0700); a client's first
call is `rpc.hello` with the token. The extension picks the instance whose work items
directory belongs to the open repository, or starts one. Version 1 needs the app running; a
headless fallback comes with graphkit-core (below).
- **Methods are the tool registry:** `tools.list` and `tools.call` serve the same `ToolSpec`s
  the chats use; the host adds UI methods (show, reveal, select) and sends notifications
  (work items changed, selection changed). One registry, several transports: the chats, the
  socket, and later MCP, as a stdio shim that forwards to the socket for Claude Code.
- **Initiator decides approval:** each call says `initiator: user` (the person clicked in the
  editor: no dialog) or `agent` (a model asked: the app's approval dialog, and the agent's
  tool profile). Credentials stay in the app; a client never sees the database password.
- **Provenance of repository files:** a material captured from a file inside the repository
  records its repository-relative path, lines and commit; files from outside it keep their
  name only (as before).
- **Where the code goes:** the dispatcher and protocol are Qt-free (beside `chat/`, enforced by
  import-linter); only the socket transport is app glue. They start in qt-graphkit-app and move
  in steps, without copies, into **graphkit-core**: the headless components (qt-graphkit's
  model and sources, the app's work items, materials, job builder, tool registry and RPC) that
  qt-graphkit-app then imports, and that a headless server, FreeCAD and LinuxCNC hosts and the
  editor extension (as a sidecar process) reuse. Programme plan:
  cadcam-kg `program/plans/2026-12-02-headless-core-and-front-ends.md`.
- **Query and job building:** the job draft stays in the app as shared state, changed only
  through the draft tools; any UI (the Qt builder, the editor) is a view of it, notified when
  it changes. Queries run in the app. Part files are edited in the editor as new versions
  (`based_on`), never in place.

## D19. A work item is a charter and its iterations — 2026-12-02

**Context.** A work item was one series of versions, each repeating the whole text. Intent,
background and related work (about 40 of the #31390 item's 105 lines) were copied unchanged
into every version: noisy diffs, and the same text sent to a model again and again.

**Decision.** Split by how often it changes. The charter (`charter-v<n>-<hex>.md`, at the work
item's root) holds the title, intent, background, related work and credit, and graph anchors; it
is revised only when the intent changes (`revise_charter`). Iterations
(`iterations/v<n>-<hex>.md`) each re-envision where things stand (status, plan, open questions,
notes, links to jobs) as a whole picture, not a diff, and name the charter they were written
against (`save_iteration`). Both stay immutable version files, so branches merge side by side
and authorship is kept. Models read the charter and the latest iteration.

**Consequences.** The earlier layout (`v<n>-<hex>.md` at the root) is not read; the few existing
work items were split once by hand. A charter can go stale while iterations drift: Claude is
told to propose a charter revision when the plan no longer fits the intent.

## D20. graphkit-core: the logic moves out of the hosts — 2026-12-02

**Context.** Programme ADR 0006: logic, rules, policies, state and file writes go in Python
modules with no UI toolkit, and every host (the Qt app, the VS Code extension, later FreeCAD and
LinuxCNC) renders what they describe. The plan's step H1 and proposal B's step B1 (qt-graphkit-vscode
`docs/design/core-and-projectors/`) extract those modules into graphkit-core.

**Decision.** A new repository, `graphkit-core` (import `graphkit_core`, LGPL-2.1-or-later, T2),
with no UI toolkit and no host, which an import-linter contract checks. The name drops the "qt-"
because nothing in it is Qt. Code moves in increments, without copies: each host imports the
moved module in the same change, and the tests move with it (tests that need a window stay in
the host). Behaviour, tool names and their descriptions do not change during the moves.

- **Increment 1 (done):** from qt-graphkit-app, the tool registry (`chat/tools.py` becomes
  `graphkit_core.tools`), `tool_profiles`, `versioned`, `work_items` (store, materials, native,
  tools), `job_builder` (parts, draft, tools) and `viewer` (model, tools). Their panels stay in
  the app.
- **Increment 2 (done):** the editor link, `graphkit_core.rpc` (protocol, discovery, client,
  focus, and the MCP server with its `qt-graphkit-mcp` command). The Qt transport (`rpc.server`)
  stays in the app.
- **Increment 3 (done):** qt-graphkit's `model` and `sources` (with codegraph's preset and the
  movies example mapping) became `graphkit_core.model` and `graphkit_core.sources`. qt-graphkit
  depends on graphkit-core, and its own code imports from it. For increment 5,
  `qt_graphkit.model` and `qt_graphkit.sources` re-exported them: the very same module objects, so a class has one
  identity whichever name imported it. The re-exports stay while qt-graphkit-freecad and
  qt-graphkit-linuxcnc switch their imports, one repository at a time, and then go. Every
  environment that installs qt-graphkit names graphkit-core's path in `[tool.uv.sources]`; the
  FreeCAD addon's `dev-install.sh` links `graphkit_core` beside `qt_graphkit`.
- **Increment 4 (done, decided 2026-12-03):** the chat backend protocol and echo
  (`graphkit_core.chat`), the model backends (`claude_chat`, extra `[claude]`; `local_llm`),
  `settings` (store, keys) and the source config (`graphkit_core.source_config`), so any host
  can run a model with the core's tools. Source kinds other than `neo4j` come from plug-ins
  through `register_kind`: the app registers LinuxCNC's `hal`.
- **Left in the app:** the window, panels, dialogs, the chat session and approval bridge (Qt),
  the editor link's Qt transport, `graph_tools` (they drive the Qt graph through
  `qt_graphkit.api`) and the app state file.
- **Increment 5 (done):** qt-graphkit-freecad and qt-graphkit-linuxcnc import `graphkit_core`,
  and the re-exports are gone. qt-graphkit-linuxcnc now depends on graphkit-core alone, with no
  Qt; the FreeCAD addon keeps qt-graphkit for its dock. B1 is complete.

**Consequences.** Each host's environment installs graphkit-core (an editable path dependency in
development, like qt-graphkit). Decisions for graphkit-core are recorded here, beside the
component's. The app's paths for its files (the XDG directories named `qt-graphkit-app`) stay
as they are until the core runs as its own process (B2).

## D21. graphkit-core runs as a sidecar, one per repository — 2026-12-03

**Context.** Proposal B (qt-graphkit-vscode `docs/design/core-and-projectors/`), step B2:
graphkit-core becomes the hub that holds the state and does the writes, and hosts are
projectors. Its questions 1 and 2 were decided on 2026-12-02: one core per repository, shared by
every VS Code window on it, and the core reads its own facts.

**Decision.**
- **A process per repository:** `graphkit-core --directory <repo>` (`graphkit_core.sidecar`).
  - It serves the core's tools over the editor link's protocol (D18), on a Unix socket only
    this user can open. Clients find it through `$XDG_RUNTIME_DIR/graphkit-core/<pid>.json`,
    a directory of its own, so it is never mistaken for the app.
  - The tools are work items, materials, parts, viewer pages and the editor focus.
- **Sockets only, no stdio.** Every client connects the same way, so a second VS Code window,
  Claude Code's bridge and scripts can attach to the core that the first one started.
- **One per repository:** a lock file named after the work items directory. A second start
  prints where the first listens and exits.
- **Lifetime:**
  - It stops 10 s after its last client leaves (`--idle`), or if no client comes within 60 s
    (`--wait`). `--stay` keeps it running.
  - It prints one JSON line when ready, or `{"error"}` when it cannot listen, so whoever
    started it can say why.
- **Who asks:**
  - `user` gets every tool.
  - `host-agent` gets Claude's profile, approved in Claude Code.
  - `agent` gets the same profile, but tools that need approval are refused: the core has no
    window to ask in.
- **The MCP bridge** starts the core if none runs and splits the tools.
  - Work items, materials and parts go to the core, even when the app offers them too.
  - The editor focus goes to the core too. The VS Code extension (0.0.7, B2c) starts or finds
    the core and reports the focus to it, and to the app while it is open.
  - The graph, sources, job draft and viewer go to the app while it runs. The viewer goes there
    because the app shows the pages; that changes when the app becomes a presenter (B5).
  - `graphkit_status` is always offered and says what runs.

**Consequences.**
- Until B5 the app still writes when the person uses its own panels or its own chat.
  Claude Code's writes and the editor's go through the core.
- Unix sockets only: Windows waits for a named-pipe transport.
- A runtime directory deeper than the socket path limit (about 100 characters) makes the core
  refuse to start. It says so, and the bridge reports it.

## D22. The core describes panels and forms; hosts draw them — 2026-12-03

**Context.** Proposal B, step B3 (qt-graphkit-vscode `docs/design/core-and-projectors/`). Until
now the VS Code extension decided for itself how work items and materials are shown: the
material categories, short names, icons and tooltips, the capture questions and their defaults,
and the target work item, kept per window. That is logic in TypeScript, which ADR 0006 puts in
the core.

**Decision.**
- **Panels as data.** `graphkit_core.projection` describes each panel's rows: label,
  description, codicon, Markdown tooltip with people's text escaped, the file a click opens, a
  decoration, lazy children and the actions on offer. The first panel is `workItems`.
- **Forms as data.** A form is a list of fields: text or choice, with a default, `required` and
  `max`. The first two are `capture` (keep a selection, the clipboard or a file) and `target`.
  The host sends the facts only it has (file name, lines) and, on submit, the payload (the text
  or path, and the git provenance).
- **Methods on the editor link:**
  - `describe.tree {panel, node?}` and `describe.form {form, facts?}`;
  - `events.select`, which also sets the editor focus, `events.action` and `events.submit`;
  - `session.state`, giving the version and the target;
  - a `describe.changed {panels, version}` notification, sent on every write or new target.
- **One generic submit.** `events.submit {form, values, context, payload}` replaces the
  proposal's `events.capture`. The core checks every value again and writes through the same
  tool a model uses (`add_material`, `import_material`), so the logging and notifications are
  the same.
- **The target is the core's.** It is kept in `$XDG_STATE_HOME/graphkit-core/<key>.json`,
  outside the repository, so every window and Claude see the same one. Extension 0.0.8 hands
  over a target remembered by 0.0.7 once.
- **The renderer:** a native tree view, and one input box or quick pick per field (decision 3
  of proposal B). Actions are offered through one generic **Actions...** context menu, because
  VS Code menus are declared statically.

**Consequences.**
- Adding a row kind, a field or an action changes only Python.
- The extension 0.0.8 needs a core with these methods. With an older core, the view says the
  core is too old.
- Versions are carried, but no edit is refused as stale yet. That comes with B4's edits.

## D23. The scan model's rules in the core; the Job Builder as a described panel — 2026-12-03

**Context.** Proposal B, step B4 (qt-graphkit-vscode `docs/design/core-and-projectors/`,
`scan-model.yaml`). The job builder's draft and its step checks were in graphkit-core, but only
qt-graphkit-app's Qt window showed them, as eight flat steps. The proposal puts the hierarchy of
an executable scan in a VS Code panel, with the rules in the core.

**Decision.**
- **The rules:** `graphkit_core.job_builder.scan` gives every node of a job (job, intent,
  selection, traversal and each pass, context, task, runs, dry run, pilot) a state (empty,
  filled, problem), a summary, its problems, what is still missing, and what it could not
  check. Missing is not wrong: a new job is empty, not red. Saving needs the job, intent,
  selection, task and every pass to have nothing missing and no problem.
- **The draft grows the scan model's fields:** source, sample, traversal passes (provisional
  until codegraph's job definition schema), context budget, pilot targets. Each is written to
  the job's spec only when set, so jobs saved before read the same.
- **One job per core,** held in memory by `projection.builder.JobBuilder`. Every window on the
  repository and Claude Code (`read_job_draft`, `fill_job_step`, offered while a job is open)
  see and change the same one. Only the person saves; no tool does.
- **The panel** `builder`: nodes name their form (`job-node`); a "menu" form lists the fields
  with their values, for editing something that exists. Field kinds add number, flag and
  readonly. Work items gain **Open in Job Builder**; an action may answer `{show: panel}`.
- **Stale edits:** a node's form keeps the values it showed. On submit only the fields the
  person changed are applied; if someone else changed one of them meanwhile, the core refuses
  with "changed meanwhile".
- **Facts without connecting:** the rules learn a source's named queries and relationship types
  from the source config and its mapping (`SourceEntry.describe`), never by opening it, so no
  password is asked for. Kinds the core alone cannot read (LinuxCNC's `hal`) are listed but not
  described.
- **Defaults for the proposal's open questions:** one selection per job (no union); runs under
  the job.

**Consequences.**
- qt-graphkit-app's builder window keeps its own draft until B5 makes the app a presenter; the
  two do not share a job meanwhile.
- Not yet: fan-out and token-budget estimates (they need counts from a connection or
  codegraph's runner), node ids filled by clicks in the graph (B5).
- Amended the same day: the webview form came with extension 0.0.10 ("Job Builder: Values",
  the selected node's fields on one page; forms with one field keep their quick pick).

## D24. graphkit-core presents to qt-graphkit-app; the app sends only events of note — 2026-12-03

**Context.** Proposal B, step B5. Until now the VS Code extension kept a link of its own to the
app, only to pass on the editor focus, and the app knew nothing of the job built in VS Code
(D23).

**Decision.**
- **The core is the client.** When the app's editor link is open on the same repository, the
  core finds it by its discovery file (it looks every 2 s) and connects as a client
  (`graphkit_core.presenter`, `rpc.peer`). Nothing requires the app: without it every
  `present.*` is dropped, and `session.state` says `graph: false`.
- **Core to app (requests):** `present.query` (a source's named query; the app opens that
  source first if another is open), `present.select` (show and select nodes),
  `present.input` (a prompt with Done and Cancel in the status bar), `present.clear`, and
  `editor.focus`. They go out in order on one thread, so an editor's event never waits for the
  app.
- **App to core (notifications on the same link):** `events.selection` (the last of a burst,
  after 300 ms of quiet; never for a selection the core asked for), `events.input` (Done's
  selected nodes), `events.query` (the outcome, not the rows) and `events.closing`.
- **What the builder does with it:** selecting Selection runs its named query and selects its
  sample; a pass shows where it stops; Pilot shows its targets. **Pick in Graph...** fills
  sample, a pass's stop_at or the pilot targets from the app's selection.
- **Prompt context:** the graph selection and the last ten events of note are read with
  `editor_focus` (`graph_selection`, `recent_events`), never pushed into a conversation.
- **The extension stops talking to the app** (0.0.11); the core passes the focus on.

**Consequences.**
- The app's builder window still exists, with its own draft; retiring it is the rest of B5.
- Amended the same day, retiring it, step 1: the window keeps no draft. It shows the core's job
  read-only (nodes, states, what is set) beside the parts catalog, and selecting a node tells
  the core. Its Open in job builder opens the job in the core, which it finds or starts with
  its own Python (`sidecar.ensure_running`). Its chat's `read_job_draft` and `fill_job_step`
  are the core's, called over its link; `session.state` names the open job (`job`) so they
  are offered while one is. Step 2, removing the window, waits for a parts browser in VS Code
  or for the owner deciding none is needed.
- Not yet: `present.highlight` (a pass's walk, a context pack), `present.page`, and
  `events.focus` from the app.

## D25. Perspectives: a renderer-neutral language for how a graph is shown — 2026-12-06

**Context.** The view draws every node the same way. qt-graphkit sets only a node's colour from
its type. Edge styles in the model are ignored, and the layout is one fixed layered
arrangement. NodeGraphQt itself offers little more:
- graph-wide pipe style and layout direction;
- per-node colour, size, icon and visibility;
- unsaved per-pipe colour and dash.

It has no edge labels, opacity, depth or camera, and its session file does not save how a view
looks. To understand a large code graph, a person or a model must be able to change, in
conversation:
- which nodes come forward and in what form;
- how they are arranged along meaningful axes;
- where the camera looks.

They must also be able to keep a setting that worked, under a name. The same language should
later drive other renderers: a 3D scene such as Coin3D, a CAD model's own scene, or a CNC
preview. So it cannot be NodeGraphQt's vocabulary. Design: `docs/perspectives.md`.

**Decision.**
- **Terms.**
  - A **lens** says *which* nodes matter: a named, reviewed selection.
  - A **perspective** says *how* to show them: a named, parameterized recipe of selection,
    interest, arrangement, channels and camera. A perspective may use a lens as its selection
    but does not need one.
  - The **view tool surface** is the set of operations a person or model uses to change a
    perspective.
  - A **trail** is the recorded sequence of those operations in a session. A trail's end
    state can be saved as a perspective.
- **Six parts, none tied to a renderer:**
  1. **Selection**: a named query with parameters, a lens, and the **focus**.
  2. **Interest**: a score per node from the focus (graph distance, edge families followed,
     lens membership, structural measures), grouped into **interest tiers** (first: focus,
     context, background).
  3. **Arrangement**:
     - each spatial axis (x, y, z) is bound to a dimension: rank along an edge family, a band
       by property, a measure, or time;
     - each node has **one position** (x, y, z);
     - a **relation plane** is the plane two axes span, where one family of edges reads best.
       For example, y = module, x = rank along type use, z = rank along calls: face-on to x-y
       shows type use, and a 90° pivot about y shows the calls.
  4. **Channels**: a node's **form** (dot, name, name and type, card with chosen properties,
     expanded with sub-nodes, aggregate), its marks (colour, border, text, font, icon, shape,
     badges, size) and its emphasis (opacity, desaturation, scale). For edges: style, width,
     colour, label, arrow, bundling, form. Rules set channels, keyed on tier, type, lens,
     relation plane or properties.
  5. **Camera**: target, orientation with named **viewpoints**, projection and zoom. Its moves
     are **pivot** (orbit the target), fly to and next viewpoint.
  6. **Trail and saved perspective**.
- **The core describes, renderers draw** (as D22 for panels).
  - graphkit-core holds the perspective format, its validation and parameters, the interest
    scoring, the arrangements and the trail, with no UI toolkit (D20).
  - The core resolves a perspective into a **resolved perspective**: plain data with the
    camera, each node's position and tier, and each node's and edge's channel values.
  - A renderer declares which channels it supports and how it falls back on the rest. qt-graphkit
    is the first renderer: it projects the positions with the camera and shows depth by draw
    order, opacity, scale and desaturation. Face-on to one plane, that is today's 2D view.
- **Files and code.** A perspective is a text file (TOML, like the source mappings) with a
  name, tags, parameters and declarative rules. Computation beyond the rules comes only from
  named Python functions registered in a repository. A perspective file never holds code, so an
  agent-written perspective is safe to load.
- **Order.**
  1. Forms, on the 2D renderer.
  2. Interest tiers and depth.
  3. Relation planes and the camera.
  4. The tool surface with the trail, in the app's chat and console.
  5. The same tools through the sidecar, for any MCP client.
  6. Lenses, as a kind of selection, once reviewed tags exist.

**Consequences.**
- The app's agent graph tools (`graph_tools.py`) move into graphkit-core as part of the view tool
  surface, and the core's `present.*` grows to carry resolved perspectives (`present.highlight`
  was already planned).
- qt-graphkit needs its own node and edge drawing for the card, expanded and aggregate forms,
  edge labels and per-edge style. NodeGraphQt stays unchanged.
- `layered_layout` gains axes (rank along chosen edge families, bands, direction) and a third
  coordinate.
- Small fixes found on the way: `present.select` does not frame the nodes its docstring promises,
  and `EdgeType.style` is never applied.
- Animated pivots are realistic for a few hundred nodes; larger graphs cut between viewpoints.

## D26. Lenses: named selections over results, reviewed in the view — 2026-12-06

**Context.** D25 left lenses to its sixth step: the selection that says *which* nodes matter.
The first tags now exist. codegraph's first focused job (what directly mutates the dependency
graph?) writes one record per function to a **results collection** (a run directory of JSONL
records). Each record has:
- the node's `uid` and the project **revision** it was judged at;
- the job's answer fields (`directness`, `mutates`, `confidence`...);
- provenance (job, prompt and pack hashes, model) and an empty `review`.

The tags are probabilistic until a person has reviewed them, so the view must be the review
tool: precision is measured by hand-checking a sample. Research topic e (Lens layers) puts lenses
in the Lenses layer (L3): logic in graphkit-core (ADR 0006), the view only projects, and notes
kept as codegraph annotations. Decision d6 shows a results collection first as an overlay in the
view, keyed by uid and revision. The lenses brief (cadcam-kg) asks for this decision first.

**Decision.**
- **Overlay first.** A results collection is read as an **overlay**: for each record whose uid
  is shown, its answer fields become overlay values on that node, namespaced by job
  (`dag-mutation.directness`), never merged into the node's facts.
  - A record judged at another revision than the graph's is **stale**: shown, and marked so.
  - A record's **review state** is `unreviewed`, `accepted`, `rejected` or `corrected`.
  - Perspective rules and the properties panel see overlay values like properties, so a
    perspective can colour nodes by an answer without a lens.
- **A lens** is a named, saved selection of node uids, defined by one of:
  - a named query with parameters (as a perspective's selection);
  - a results collection with conditions on its fields, in the `where` form perspectives use
    (`{directness = "direct", confidence = {in = ["high", "medium"]}}`), and a review filter:
    `accepted` (the default once reviews exist), `not-rejected` or `any`.
  - Lens files are TOML with name, description and tags, kept in `lenses/` with the job
    definitions and parts, on d4's search path: the repository's work items folder first, then
    the user's shared folder.
  - Members are keyed by uid and revision. A lens resolves against a graph to the members it
    shows, and reports members it cannot show (not loaded, or stale).
- **Combining.** A perspective's selection may name lenses (`lenses = [...]`, with `combine =
  "all"`, intersection, the default, or `"any"`, union). Its rules may match on lens membership
  (`match = { lens = "dag-mutators" }`), so lenses highlight. Interest tiers may count lens
  membership later (D25).
- **Review actions in the view:**
  - **accept**, **reject**, or **correct** one field, each with an optional note, by the
    person;
  - a model may propose a review action, which the person approves (as other writes, H3).
  - Each action is a **review record**: uid, symbol, anchor (file, line, snippet hash), job,
    record hashes (prompt, pack), revision, verdict, corrected fields, reviewer, note, date.
  - Review records are files in codegraph's `annotations/reviews/<job>/` (codegraph decision
    2: annotations are files keyed by stable symbol, loaded as an overlay). The folder is set
    per source in the source config, so graphkit stays source-agnostic. Review records never
    go into source files and never edit the results collection: a run's output stays as the
    model wrote it.
  - graphkit-core reads a job's review records with its results and applies the latest per
    uid.
- **Where the code goes.** Results overlay, lens model and file format, membership,
  combination and review records: graphkit-core (a `lens` package, no UI toolkit). The lens
  picker, the highlight and the review actions: qt-graphkit and qt-graphkit-app, as calls to the
  core. The review tools also go in the view tool surface (D25 step 4), so a chat or an MCP
  client can walk a reviewer through a sample.

**Consequences.**
- The hand check of a pilot's sample (30 to 50 records) becomes a walk through the view: a
  lens of the sample, each record shown as a card beside its source, accept or reject. The
  precision is read off the review records.
- codegraph loads review records into Neo4j later, with its overlay (R9). Until then, the view
  joins them in memory.
- Writing lenses back into Neo4j stays out of scope (the lenses brief).
- The source config gains a per-source `reviews` folder and a list of results collections, or
  a folder of runs to choose from.

## D27. Messages and properties over the graph; the left button pans — 2026-12-08

**Context.** The graph widget had a status line under the view ("28 nodes shown") and the
property panel in a splitter beside it. Both took room from the graph, and the status line kept
old news on screen. The reviewer asked for messages in a rounded box in the view's bottom left
corner, kept until clicked or until the view changes, and for the properties as a card over the
graph's right side that can be docked back into a panel. Dragging the card by its title with the
left button made the left button the natural pan button too.

**Decision.**
- **Overlays are child widgets of the view**, not scene nodes: they stay put on screen while the
  graph pans and zooms, and never take part in layout or selection (`widgets/overlays.py`).
- **Messages** (`GraphWidget.status`, a `MessageBubble`): a rounded box in the bottom left
  corner, shown when a message is set. It stays until clicked, or until the next change of the
  view (a graph change or a new perspective); a change of selection does not dismiss it. Sizes:
  `compact` (the default), `normal`, `large`. The last text stays readable as `status.text()`.
- **Properties are floating or docked** (`GraphWidget.set_properties_mode`, signal
  `properties_mode_changed`). Floating: a card (`FloatingCard`) over the view's right edge,
  opaque by default (opacity is a setting, never below 0.2), shown while a node is selected,
  sized to its rows, moved by dragging its title bar with the left button, resized by its
  corner grip; once moved it stays where it was put. Its title bar has a button to dock it.
  Docked: the panel beside the view, as before, with a button to float it. The component
  defaults to docked (hosts opt in); qt-graphkit-app defaults to floating and remembers the
  choice.
- **The left button pans** (`view/pan.py`, extends D17):
  - a left drag that starts on empty space pans;
  - a Ctrl + left drag pans wherever it starts, so over small, dense nodes it never grabs one;
  - a left click that does not move is given back to NodeGraphQt as it was (a click on empty
    space clears the selection, Ctrl + click toggles a node);
  - Shift + left drag on empty space is NodeGraphQt's rubber band selection, unchanged; a left
    press on a node without Ctrl selects or moves the node, unchanged;
  - the right-button pan of D17 stays.

**Consequences.**
- Rubber band selection moves from a plain left drag to Shift + left drag.
- Hosts that showed the status line read `status.text()` instead.
- The core's settings gain `message_size`, `properties_floating` and `properties_opacity`.

## D28. Panels shown from buttons over the graph — 2026-12-08

**Context.** With messages and properties over the graph (D27), the bottom row (Cypher viewer,
console) and the Lenses panel still took room whether used or not. The reviewer asked for them
to start hidden, each shown from a medium button at the graph's top right, the buttons in a
column with a small gap between them rather than a toolbar, greyed out when a panel cannot be
used, and each panel shown as a card over the graph or docked, as properties are.

**Decision.**
- **qt-graphkit gives the pieces:**
  - `ButtonColumn` (`GraphWidget.panel_buttons`, `add_panel_button`): checkable buttons, 40 px,
    a 6 px gap, each with its own rounded frame, down the view's top right edge;
    `set_available(name, available, why)` greys one out, with the reason in its tool tip.
  - `GraphWidget.add_card`: a `FloatingCard` with an `anchor` corner, a first `size` as
    fractions of the view, the panel's own controls in its title row (`add_controls`) and a
    close button (`closable`). Cards keep clear of the button column, and a card in the bottom
    left corner keeps clear of the message bubble.
- **The host wires them** (qt-graphkit-app's `PanelSwitch`): a button shows and hides its panel
  where it was last put, a card's arrow docks it, the dock's arrow floats it again, and the
  choice is remembered. Nothing is shown at start. Which panels can be used when is still open;
  for now every button is available (the rule belongs in graphkit-core when it comes).

**Consequences.**
- The app's Cypher viewer, console and Lenses panel start hidden; the View menu and Ctrl+`
  still show the console, Ctrl+Shift+L the lenses.
- Overlays place themselves again one event after the view is resized (the viewport takes its
  size after the view's resize event).


## D29. Journeys and guesses: thought experiments shown from buttons (experimental) — 2026-12-09

**Context.** The reviewer wants to explore how the view can reveal meaning, both to the person
and to the chat session, through **journeys**: a starting view, then steps towards a purpose
(`[x]`), such as understanding the render loop or finding where to add a capability. Open
questions are explored by showing best guesses and discussing them. A journey's design is kept
in qt-graphkit-app's `docs/journeys.md`, sorted three ways: context saved as parameters, new
code, and what stays with the chat.

**Decision.**
- **graphkit-core:**
  - A named query may return a **derived graph** (`returns = "graph"`): nodes and edges the
    query computes, for example components and how often one includes another. A derived node
    is its own model id, and has nothing stored to expand.
  - The codegraph preset gains `components` (FreeCAD's components in layers).
  - **Journey files** (`graphkit_core.journey`, experimental): guesses, each a best-guess answer
    with the view that shows it. That view is a perspective and its parameters, the nodes
    selected and the panels shown. Each guess also says what the chat would be told and what
    is not built yet.
- **qt-graphkit:** `ButtonRow` (`GraphWidget.set_choices`, `choices.chosen`, `choices.check`).
  Text buttons along the view's bottom edge, centred, with one checked. The message bubble and
  bottom cards stand above the row.
- **The host** reads a journey and shows its guesses as choices. Pressing one shows its view and
  a card with the guess.

**Consequences.**
- Neither the format nor the names are settled. Both change as the guesses are discussed.

## D30. Poses, nests and mutations: the focus moves, containers hold, buttons offer (experimental) — 2026-12-09

**Context.** The guesses of D29 change the whole view at once. The reviewer wants to try changes
that start from one node and keep it in sight: choose Coin3D and ask who calls it, or what its
rendering pathway is, and see the node move to where the answer has room. They also want
containment (nodes within nodes, some of them virtual, like a layer) and buttons around the
selected node that stay out of the way. Port categories (resource allocation, compute,
threading and flow control, communication) are part of the experiment.

**Decision.**
- **graphkit-core:**
  - A perspective has one of `[arrangement]`, `[pose]` or `[nest]`.
  - A **pose** puts the focus on one face. Its ports are the edges' `source_port` or
    `target_port` (a derived graph's categories), each with a slot as wide as the lines of nodes
    under it; a node stands under the port its heaviest edges use. The focus gets a size and
    its ports' order and places (`NodeLook.width`, `height`, `ports`, `port_at`).
  - A **nest** draws boxes (`Looks.boxes`): virtual containers by property (`by`), real ones by
    containment edges (`contains`), each level laid out as a row or a column.
  - **Mutations** (`graphkit_core.journey.mutations`): which nodes offer one (type, properties,
    id, label), when it is greyed out and why, and the perspective with parameters from the
    node.
  - A replacing load keeps the nodes both results show, with the properties the new result
    leaves out, so a node stays where it is drawn and glides to its new place.
  - The codegraph preset gains `uses_by_kind`, `library_callers` and `component_inside`.
- **qt-graphkit:**
  - A pose on the top or bottom face switches NodeGraphQt to vertical layout; names stay inside
    the nodes. The focus takes its size; its ports stand at their places, with dividers and
    names.
  - Ports an edge names but its type does not declare are added, and taken away with their
    last edge.
  - A nest's boxes are drawn behind the nodes, the inner ones lighter, a virtual one titled.
  - Nodes new to an arranged view glide out from the focus.
  - `ActionRing` (`GraphWidget.set_action_provider`, `action_chosen`). Buttons stand around the
    selected node: in a row above a wide node, in columns beside a small one. They fade in
    within 120 ms while the cursor is near, and out within 160 ms when it leaves or one is
    chosen. They come back when the cursor returns. A faded button is hidden, so clicks reach
    the graph.
- **The host** offers a mutations file's mutations while a journey is open. Choosing one shows
  its perspective and keeps the node selected.

**Consequences.**
- The port categories are guesses written as name patterns in perspectives and mutations; tags
  or lenses should give them later.
- NodeGraphQt's layout direction is global, so a pose on the top or bottom face turns every
  node vertical.
- Next, once these have been used: a graph of the current presentation choices (query, lens,
  pose, rules), to change them and watch the view, then save the result as a pattern.

## D31. A change in three steps; layout for the room; detail for the room (experimental) — 2026-12-09

**Context.** After D30 the reviewer asked for wider gaps between nodes, a layout that uses the
room the view has, and the transition of a graph viewer they built in about 2015 in HTML5 and
TypeScript. In that viewer, a change ran in steps: nodes leaving went away quickly; the focus
and the nodes that stayed moved to their new places; then the new nodes, already measured and
placed while hidden, faded in. Nodes in both results never disappeared. They also asked for a
policy: few nodes with room to spare show more (properties, labelled ports), and many nodes stay
at a readable floor, so the view zooms out rather than shrink them.

**Decision.**
- **qt-graphkit, `ViewSync`:** a change runs in three steps.
  1. Out, 140 ms: removed nodes and pipes fade, then are deleted. Until then they are ghosts,
     renamed so a node drawn again under the same id is a new one.
  2. Move, 500 ms: the nodes that stay glide to their places. With `auto_fit` (on in
     `GraphWidget`) the view moves with them, scale and centre together, to fit the result.
  3. In, 220 ms: new nodes and pipes, drawn at opacity 0 at their final places, fade in.
  - `settle()` ends every step at once (tests, scripts). With `animate_ms` 0 there are no steps.
  - `GraphWidget.fit_after_next_load` is gone: every change now ends fitted.
- **graphkit-core:**
  - `layered_layout(..., aspect=)`. A layer longer than the room's shape allows wraps into
    columns, and the layout tries the row counts that suit the room's width-to-height ratio.
  - `perspective.detail`: `Detail` and `rolled_out()`. Without a perspective, when the layout
    would fit at 1.3 times or larger and at most 24 nodes are shown, nodes become cards with
    their first properties. They go back to names below 0.9 times; the gap between the two
    scales stops the view from switching back and forth. Names are the floor.
- Gaps between layers and between nodes are wider (170 and 44).

**Consequences.**
- NodeGraphQt allowed all of it: each item has its own opacity, and a delete can wait.
- Labelled ports as a roll-out are not done yet. Perspectives keep their own spacing and do not
  roll out.
- The camera and the nodes move as one, so a delayed frame of the result is no longer needed.

**Addendum (same day).** After a first use:
- Each step now takes 1 s (`ViewSync.phase_ms`, out, move, in); 1.5 s was tried and was too slow. The first timings came from
  memory and were too quick.
- A pose is composed from the nodes' drawn sizes, in the order the earlier viewer used: draw,
  measure, then lay out. Nodes stand apart by the widest and tallest node plus `clear`, a new
  pose key. On a pose at the bottom, the focus's name goes below its slot names.

## D32. Workings windows: the view's own state as an editable graph — 2026-12-09

**Status.** Accepted 2026-12-09, when the reviewer asked to start; slice 1 (the presentation
chain) built the same day. Slices 2 and 3 wait on its use.

**Context.** Tuning a view now takes four slow steps: say in a chat what should change, edit
code, restart and look, then report what happened. Most of these changes are values the core
already holds as checked objects:
- a named query's parameter set;
- a perspective's rules and interest tiers;
- a pose's spacing and `clear`;
- the roll-out policy (`Detail`);
- the change steps' lengths.

The reviewer wants this state drawn with the view's own means, in floating windows that can sit
on a second monitor, and edited there through guided controls, live. Each change should be
logged, and named collections of changes kept. A chat then works from that log rather than from
descriptions.

**Proposal.**
- **Terms.**
  - A **workings graph** is the app's own state as a graph.
  - A **workings window** is a floating, top-level window that shows one workings graph.
  - A **tuning** is one change to that state made in a workings window.
  - A **tuning set** is a named, saved collection of tunings.
  - A **view script** is Python run against `gk` (console or file); there was no term before.
- **The systems a workings graph can show**, in the order they act:
  1. the named query and its parameter set, and the derived graph it gives;
  2. the mapping, from records to nodes and edges;
  3. lenses;
  4. the perspective: rules, interest tiers, forms, and then a pose, nest or arrangement;
  5. roll-out, change steps and camera;
  6. the tool surface, and view scripts.
- **graphkit-core** builds the workings graph from the state objects (`to_dict`, the parsers'
  ranges and choices), with no UI toolkit.
  - A tuning is an operation: target, key, before, after.
  - A tuning goes through the same parser as a perspective file, so a guided control cannot
    make invalid state. Ranges become sliders, choices become buttons.
  - Each tuning is a trail step. A tuning set is saved as ordinary perspective or
    parameter-set files, with the trail steps beside them.
- **Explanation.** With a node selected in the main view, the workings graph marks what decided
  its look:
  - the rules that matched it;
  - its interest tier;
  - the port it stands under;
  - whether it was rolled out.

  The core records this while resolving (a "why" per node), so the window only shows it.
- **qt-graphkit** offers a workings window as a top-level window with its own `GraphWidget`, fed
  by an in-memory source of the workings graph.
  - The window's own state is never in its graph, so it does not feed back on itself.
  - Edits use the existing overlays (action ring, cards).
- **The host** opens and closes workings windows and remembers each one's place and screen.

**Order of slices.**
1. **The presentation chain.** One workings window shows the current view's chain, from
   parameter set to change steps, as cards with the values in effect.
   - The values can be edited within the parsers' ranges and are applied live.
   - Each edit is logged in the trail.
   - "Save tuning set" keeps the result.
   - The explanation of a selected node is part of this slice.
2. **Cypher as a graph.**
   - MATCH patterns are drawn as nodes and relationships; WHERE conditions are attached to what
     they test; parameters are inputs.
   - The query text stays the source of truth: an edit rewrites only the span it came from, so
     comments and layout survive.
   - The parser covers the subset the named queries use first; the openCypher grammar later, if
     needed.
3. **Tool surface and view scripts.**
   - The registry and profile are shown as nodes.
   - View scripts are shown and can be run. They are not edited through guided controls, which
     cannot make code safe.

**Consequences.**
- An agent can read the workings graph through the view tool surface, and a tuning proposed by
  an agent is the same operation as one made in the window, so approval has one shape.
- Tuning sets and the trail give code sessions a precise record of what was changed by hand
  and how often. Repeated tunings become defaults or code.
- Risk: scope. Each slice must be usable on its own, and the second and third wait on the use
  of the first.

**Slice 1, as built (2026-12-09).**
- **graphkit-core:**
  - `perspective.settings.ViewSettings`: change steps, layered gaps and the roll-out policy, with
    a checked dict form.
  - `NodeLook.rules` and `NodeLook.port`: the why of a node's look.
  - `graphkit_core.workings`: `workings_graph`, `fields`, `tune`, `Tuning`, `TuningStore`.
  - Paths name values: `pose.gap`, `rules[2].opacity`, `selection.args.members`,
    `view.steps.move`.
- **qt-graphkit:**
  - `WorkingsWindow`: cards, a column of controls for the selected part, Save tuning set.
  - `Graphkit.tune`, `why`, `workings`, `tuning_sets`, `save_tunings`.
  - `ViewSync.settings` and `set_settings`.
  - `ViewSync.proxy_below`: the window keeps text on small cards.
- **The app:** View > Workings window (Ctrl+Shift+K). Its place is remembered, and tuning sets
  are kept in the work items folder.
- **Not yet:**
  - adding a channel a rule does not set;
  - editing a rule's match;
  - loading a tuning set back from the window (the core can read one);
  - parameters of a bound perspective, which are shown with the query's arguments.

## D33. Editing inside the cards; a palette with roles; emphasis; guideposts — 2026-12-09

**Context.** After using the first workings window (D32), the reviewer asked for four things:
- the editing done inside the cards themselves, not in a column beside the graph;
- colours chosen from a colour wheel over a finite list of named colours. Each colour has
  aliases for the roles it plays ("1st level - key", "2nd level - key", filled in over time),
  as a first, small step towards themes;
- several kinds of emphasis besides colour (a strong border and others);
- floating buttons around the selected card as guideposts, where they help.

**Decision.**
- **graphkit-core:**
  - `perspective.palette`: `Palette` of `Swatch`es (name, colour, aliases).
    - Colour channels take a `#hex`, a swatch's name or an alias. These are resolved when a
      perspective is resolved, so moving a role to another swatch moves every rule that names
      it.
    - The default palette has 16 colours around the wheel and 5 neutrals, with first roles:
      1st, 2nd and 3rd level key, context, background and highlight.
    - `use_palette` and `load_palette` let a host use its own palette.
  - A node channel **emphasis**: `strong` (a heavy border), `halo` (a glow around the node),
    `dashed` (a dashed border), `bold` (a bold name), or `none`.
  - Workings:
    - A rule's card offers every channel of its kind (`Field.set` says which it sets). A tuning
      to None takes a channel away, but the last one stays.
    - `view.<section>` takes a whole section at once (a preset).
    - **Guideposts** (`guideposts`) are of two kinds:
      - ways on: the stage before and after, the rules, and what a Why names;
      - quick settings: a rule's emphasis, the face of a pose, and the pace of the change
        steps.
- **qt-graphkit:**
  - `GraphkitNodeItem.set_editor` puts a widget inside a node, in place of its lines, and the
    node grows to hold it. Clicks and keys reach it through the graph view.
  - The workings window opens the selected card's controls inside the card, lays the chain
    out again to make room, and moves the view to the card. Escape closes the card.
  - Inside a card:
    - the channels a rule sets are listed, each with × to take it away;
    - the channels it could set are offered under *Add*.
  - `ColorWheel` is a popup with the palette's colours in hue order around a ring and the
    neutrals in the middle. The colour pointed at shows its name and roles, and the roles are
    chips below the wheel. A click chooses a name or a role, never an arbitrary colour.
  - Guideposts stand around the selected card in the action ring of D30.
  - `ViewSync.look_at` is an animated move of the view to some nodes.
  - Emphasis is drawn by the node item. A halo is drawn outside the node's body, which keeps
    its own size.

**Consequences.**
- A rule that names a role follows the palette. Themes need only more roles and palettes, not
  new channels.
- A card being edited is large, so the view moves to it. The chain is seen whole again when the
  card is closed.
- Not yet:
  - a palette file in the app;
  - editing a rule's match;
  - adding or removing rules.

**Renamed (2026-12-09).** The workings graph and window are now the **backstage graph** and
**backstage window**: `graphkit_core.backstage`, `Backstage`, `backstage_graph`,
`BackstageWindow`, `Graphkit.backstage`. D32 and D33 above keep the old name. Tuning sets are
unchanged; the app reads the window's remembered place under its old key too.

**Change steps overlap (2026-12-10).** The steps of a change ran one after another, each to its
end. Between them was a short stretch where nothing seemed to move: the last of a fade, then the
slow start of a cubic glide. The owner saw it as a hesitation. Now each step starts when the one
before is about two-thirds through (`PHASE_OVERLAP = 0.35`), and the glide eases with a sine,
which starts and stops more gently. With the default 1 s per step, a change takes about 2.3 s.

## D34. Layer, ring, rank: one word for each sense (agreed, not yet in code) — 2026-12-10

**Context.** "Layer" had come to mean three things:
- (a) a software layer (App, Gui, Base; the presentation layer), as in the nests that show
  layers as containers (D30) and the lens layers;
- (b) how far a node is from a focal node: one step out, two steps out;
- (c) a row of the layered layout, as in `layer_gap`.

Nearby words were already taken. An **interest tier** (D25) is a named group of distances, and
**depth** is the visual channel that makes nodes recede.

**Decision (agreed with the owner).**
- **layer** keeps only sense (a).
- **ring** is sense (b): ring 0 is the focus, ring 1 the nodes one step out, and so on. An
  interest tier is a named group of rings.
- **rank** is sense (c), as in Graphviz and the layered-layout literature. `layer_gap` becomes
  `rank_gap`, and tuning sets that say `layer_gap` keep loading.

**Still under discussion (before any code).**
- **walk** and **step**: the route out from the focus, as a list of steps, each with its
  relationship types and direction; ring *n* is what step *n* reaches. These are proposed as the
  shape of a Cypher query edited in the backstage window: a focus card, then a card per step.
- How rings are measured: along the walk's steps and directions (proposed default), or by the
  shortest distance in any direction (an option).
- Whether the palette roles "1st level - key" and "2nd level - key" mean ring 1 and ring 2 (they
  would become "ring 1 - key"), or levels of importance unrelated to distance.

**Consequences.**
- Code, docs and settings are renamed: `layer_gap` → `rank_gap`, and the layered layout's
  rows are called ranks (done 2026-12-10; settings that say `layer_gap` still load). Older
  decisions keep their wording.

## D35. Queries built on the schema graph, with probes, results and traces — 2026-12-10

**Context.** The owner described how a query should be built in the backstage window, in loose
terms. These are refined with them into the terms below, now in the glossary.
- The **schema graph** of the source is the map.
- A query is a **walk** over it: **steps** (a relationship type and a direction) with
  **filters**.
- It starts from scratch, from a template, or (most often) from a template chosen and taken
  further by reasoning: user and AI in **tandem**. Each edit by either is entered in the same
  trail.
- While a query is built, the view plays the **results** role, as the **plain view** (no
  perspective). Each change shows at once, which is the shortest feedback loop for building a
  query.
- **Probes** count, in silence, what exists:
  - instances per label and per relationship type;
  - distinct values per property;
  - each step's fan-out, classed as a **cardinality class**.
- The probes say what each step can bear, and so they inform the presentation.
- Selecting a node in the view shows its **trace**, and the backstage cards it passed through
  are emphasised. Selecting a step card lights up its ring in the view.

**Decision.**
1. **Cardinality classes**, from a step's fan-out (edges per node, for each label, relationship
   type and direction). Each class has a treatment it suggests:

   | Class | Fan-out | Suggested treatment |
   |---|---|---|
   | **none** | always 0 | not offered as a step |
   | **one** | exactly 1 | shown on the node itself (a property or a port) |
   | **optional** | 0 or 1 | like one, drawn as optional |
   | **few** | 1 to about 10 | expanded as nodes |
   | **many** | about 10 to about 1000 | an aggregate node with a count, opened in pages |
   | **huge** | over about 1000 | never expanded; a summary and a sample |

   The class boundaries (10, 1000) are a start. They are **left open for discussion over time**,
   and kept as named constants so they can be changed and later tuned.
2. Probes run after a load and are cached with it. They run again on demand only when a filter
   narrows what is counted. Probes live in graphkit-core, with no UI.
3. The **trace** is shown for now as a strip of its own along the bottom of the backstage
   window, separate from its graph.
   - Its nodes carry guideposts (`+ rule for this type`, `+ step from here`, `exclude this`).
   - The cards it passed through are emphasised.
   - Once more of the three graphs (schema graph, backstage graph, results) is settled, the
     strip may move into a single backstage graph with emphasis and interest-focus modes.
4. **Order of work**, each slice useful on its own:
   1. the schema graph and probes in the core;
   2. walk cards in the backstage window, with the plain view showing results live;
   3. the trace strip, and linking both ways;
   4. templates and the tandem loop with the chat.
5. When the walk cards write the query, each step's results are marked, so that a trace can
   name its step. A hand-written query is shown as one card, "query (as written)", and its
   trace starts there.

**Consequences.**
- Every slice is experimental until it has been used.
- D34's open points: walk and step are agreed here. For now rings are measured along the walk,
  and the shortest distance in any direction stays an option.
- The palette roles question (D34) stays open.

**D35, slices 1 and 2 built (2026-12-10).**
- **Slice 1:** `graphkit_core.schema` holds the schema and probes, cached per revision.
  codegraph's FreeCAD project probes in about 7 s.
- **Slice 2:** walks, built in the core and wired into the backstage window and the session.
  - Their dict form is checked against the schema, written as Cypher (about 0.1 s on FreeCAD)
    or run in memory, with each node's ring.
  - Focus and step cards offer only what the schema allows. Changing a step's relationship
    fits its direction and kept label, and drops later steps that no longer fit.
  - Guideposts start a walk (from the selected node or a label), offer the next steps busiest
    first with their class, reverse a step, keep one label, take a step away, or end the walk.
  - The main view shows the results in the plain view. Another query ends the walk.
- **Not yet:**
  - a walk is not a step that `back` can undo, and tuning sets do not replay it;
  - a layout by ring.

**D35, slice 3 built (2026-12-10).**
- **Traces:** `graphkit_core.backstage.trace` finds a node's way back through the graph shown,
  one ring at a time along each step's relationship, to the walk's focus. Where a cap held the
  way back, it shows a gap. Without a walk, the trace starts at the query as written. It ends in
  the node's look (its Why).
- **The trace strip** sits at the bottom of the backstage window, in a splitter. Each step is
  named on its edge (an always-shown label, D37). The cards the trace passed through are
  emphasised.
- **Linking both ways:**
  - a walk card chosen lights its ring in the main view;
  - a stop chosen in the strip lights its node;
  - the window puts out only what it lit itself.
- **A stop's guideposts:** its card, walk from here, a step on (from the last ring only),
  exclude this (a walk's new `skip`: nodes never brought in nor walked through, in memory and
  in Cypher), and its type's rule.
- **Not yet:** a trace for a node reached by two routes shows only the first; the strip is not
  merged into the backstage graph (D35's single graph with modes, later).

**D35, slice 4 built (2026-12-10).**
- **Walk templates:** `graphkit_core.backstage.templates`. A template is a walk with named
  `$placeholders` in its focus, each with a default; `bind` fills them and checks the walk
  against the schema. A host gives `gk.walk_templates` a `TemplateStore`: the person's folder
  (writable) over read-only built-in folders; a saved template hides a built-in of the same
  name. `template_from` turns the walk in use into one (its focus values become parameters,
  its skips are dropped).
- **Starting from one:** with no walk, the query card's guideposts offer the templates that
  fit the source's schema, first. *Save walk as template…* in the window keeps the walk in use.
- **Tandem:** `graphkit_core.walk_tools` gives a model the walk: describe the schema and the
  walk, set or change it, list and use templates, save one (asks first), trace a node. Its
  edits go through `gk.tune` like the person's and land in the same trail, each step with
  `by` (empty for the person, "chat" for a model). The window's count line says when the last
  change was the model's.
- **Not yet:** template parameters only in the focus.

**D35, tandem through MCP (2026-12-10).**
- **Who made a step:** `graphkit_core.perspective.trail` names the marks: `PERSON` (""), `CHAT`
  and `AGENT`. `by_initiator` maps an editor-link caller to them (`user` is the person; `agent`
  and `host-agent`, which includes Claude Code through the MCP bridge, are an agent).
- **`gk.driver`:** the host sets it around each tool call (the app's chat, or a link call by its
  initiator) and clears it after. Every trail step recorded meanwhile carries it, so the marks
  cover perspective changes too, not only tunings. The backstage window's status line names
  the last step's maker, whatever its op.
- **`gk.open_card`:** the backstage window says which card it has open. The read tool
  `describe_open_card` gives it to a model, with its values and its guideposts.
- **Fixed:** a walk edit that came while an earlier one's load was running was never loaded,
  and that earlier load's results then ended the walk as if another query had come. A model
  editing quickly hit it. The view now loads the walk again once the running load lands.

## D36. The backstage window's layout: a rules chain, boxes, and which numbers slide — 2026-12-10

**Context.** The owner used the backstage window and asked for these changes:
- sliders that stay inside their card;
- a whole number typed or stepped rather than slid;
- the rules shown as a chain inside the Rules card;
- a similar box around the stages that place the nodes.

**Decision.**
1. **Which numbers slide.** A measure with a range (spacing, gap, clearance, scale, opacity)
   gets a text box with up and down buttons plus a slider of fixed width (200 px).
   A whole number (a count, a limit, a weight, milliseconds) gets the text box and buttons only.
   - The core says which (`Field.slider`).
   - A card is never narrower than its controls need.
2. **The rules are a chain.**
   - The first rule has a `next` port only: it belongs to the rules by being in their box, and
     no edge says so.
   - Each later rule has `previous` and `next` ports, and a NEXT edge joins each rule to the
     one after it. They stand top-down in the order they apply.
   - The Why card no longer points at the rules that matched: those rules are emphasised.
3. **Boxes.** `graphkit_core.backstage.backstage_layout` places the chain left to right from
   the cards' drawn sizes, and returns the boxes:
   - the Rules box, headed by the Rules card, holds the rules;
   - a titled box holds shape, camera, roll-out and change steps. Its title, "Staging", is a
     working name: the owner chooses.

   The view takes a host's layout through `ViewSync.placer` when no perspective is in use,
   and draws its boxes in scene coordinates. An opened card grows, and its box grows with it.
4. **Branching rules (later).** A conditional rule might have edges to several rules: its
   `next` port would fan out. This is not built yet. Rules apply in order today, each later
   rule overriding the earlier.

**Consequences.**
- The rule ports sit left and right, as on every card, while the rules stand in a column. Each
  NEXT edge therefore loops from the right edge back to the left edge of the card below.
  Ports on the top and bottom for the rules alone would need ports per node in the view;
  this question is open.

## D37. Port sides, edge labels and guideposts on a selected edge — 2026-12-10

**Context.** After D36 the owner chose:
- ports on the top and bottom of the rule cards, with pipes that curve to match;
- edge labels off by default;
- guideposts as the first use of selecting an edge.

**Decision.**
1. **Port sides.** A node type may fix its port sides with the style `port_sides`
   (`top-bottom` or `left-right`). It keeps them whatever the view's direction. The backstage
   rules use `top-bottom`: `previous` on top, `next` at the bottom.
   - NodeGraphQt already lets each node have its own direction (`NodeObject.set_layout_direction`),
     but its pipes curve by the view's direction. qt-graphkit curves a pipe by its two ends
     when they agree, on each pipe it draws, without changing NodeGraphQt.
   - Upstream (NodeGraphQt, checked 2026-12-10): no issue or pull request asks for pipes that
     follow their nodes' direction. #272 gave per-graph and per-node directions; #303 asked
     for an input and an output on the same side, with no answer. Once this has been used, it
     is a candidate for a small upstream pull request (pipes that follow their ends).
   - A vertical card keeps its icon, lines and controls inside it, clear of the port bands.
   - **Count and labels:** a port per role, not per edge. Labels only where they say
     something: on a vertical card, the side says it, and the tooltip gives the name.
2. **Edge labels.** Off by default. Shown on hover, on selection and when zoomed in far
   enough. Always shown where the label is the point:
   - a walk step (its relationship and class);
   - a branch (its condition, once rules can branch);
   - a pipe that carries several edges: a count.
3. **Selecting an edge** offers guideposts first:
   - walk along its relationship;
   - a rule for its type;
   - hide its type.

   An edge version of the Why card comes later.

**D37, built (2026-12-10).**
- **Port sides:** the rule cards keep `previous` on top and `next` at the bottom, and their
  pipes run straight down.
- **Edge labels:** `graphkit_core.model.edge_label` decides what a label says and when it
  shows. A type can say `always` or `never`; the backstage chain's THEN and NEXT edges say
  `never`. Each pipe carries its label at its middle, the same size on screen at any zoom.
- **Picking an edge:** a left click on a pipe selects its edge, and a left click on a port
  selects its node.
  - Before this, a left press on a pipe or a port started NodeGraphQt's drag, which pulls a
    connection off its port, and the pipe left the scene while the edge stayed in the model.
    The view shows the model, so no connection is made or broken by hand.
  - `gk.selected_edges`, `gk.select_edges`, `gk.edge_why` and `gk.on_edge_selection` carry
    the selected edge to the backstage window.
- **The Edge card:** the window adds an Edge card for the selected edge and chooses it, so its
  guideposts stand by it:
  - walk along the relationship, out from the source or back from the target, or go on with
    the walk in use;
  - the type's rule (go to it, or add one);
  - hide the type.

  The card has nothing to tune. Its "why" (the rules that styled the edge) comes later.

## D39. Guided display: an agent points, explains and asks in the window (experimental) — 2026-12-12

**Context.** The owner tried the lens walkthrough from written steps and got lost. They asked for
the reverse: the agent performs the steps in the window, and they watch, with explanations beside
the elements and buttons to answer with. (D38 is kept for the naming conversation about "focus".)

**Decision.**
1. **The parts.** A pointer of the agent's own, apart from the mouse; a light on what it points
   at; a callout beside it, with buttons, a reply box or neither; a marker that says an agent is
   driving, with Stop.
2. **Named targets, not screen positions.** A host registers widgets, lists and the graph's
   nodes by name. Pressing one runs its real action.
3. **What saves is the person's.** A target is the person's alone to press unless the host
   registers it as safe, meaning that it only changes what is shown. The agent may point at any.
4. **The person is in charge.** They accept the start. Their own click or key press pauses the
   guide and only they carry on. After Stop, every agent call that changes the view is refused
   until they accept another start.
5. **Answers come back to the call.** A tool may answer later (`graphkit_core.tools.Later`), so
   waiting for a person does not hold up the window.
6. **Where it lives.** The rules are `graphkit_core.guide` (no Qt), the drawing
   `qt_graphkit.widgets.guide`, and the names of the targets the host's. FreeCAD and LinuxCNC
   hosts can use the first two as they are.
7. **Who drives.** An agent outside, over the editor link. The app's own chat comes later.

8. **Marks** (added after the first walkthrough, when "the sub-panel below the second list" was the
   best way to say where). The person numbers things on the screen and writes "#1 is too small";
   the agent reads what each number is (`graphkit_core.marks`).
   - **Ctrl+Alt+click** marks. Alt+Shift+click was the first idea, but it is NodeGraphQt's
     connection cutter, and Alt+Shift often switches keyboard layouts.
   - The name fades after a few seconds; the number and a thin outline stay.
   - A number keeps its meaning until all marks are cleared.

**Also changed, from the same walkthrough.**
- Panels have a text size of their own (140 % of the desktop's at first), and floating panels keep
  their share of the view.
- The Lenses panel shows one formatted page, about the picked lens or the picked member.
- Nodes without edges wrap into a block shaped like the room, instead of one tall column.
- What is fitted stays beside a tall panel over the graph, not under it.

**Not yet.** Menus, dialogs and detached panels as targets; a walkthrough saved as a help script
(cadcam-kg roadmap 23).

## D40. The talk panel: Speaking, Listening and Selecting, each off, on or once (experimental) — 2026-12-12

**Context.** In a guided display (D39) the person reads each callout while looking at what it is
about, and answers by clicking or in a chat in another window. The owner wants to try voice in both
directions, and an easier way to mark things than holding Ctrl+Alt. These are three choices a
person makes about one conversation, so they belong together, in reach and always visible.

**Decision.**
1. **One small panel over the window**, three rows by three buttons. The words are from the app's
   side: **Speaking** (the app reads callouts aloud), **Listening** (the app hears the person),
   **Selecting** (clicks mark things). It is dragged anywhere in the window and shown by default.
2. **Off, on, once.** Once does it one time and goes back to off: one callout, one remark, one
   click.
3. **Three facts are kept and shown apart**: the choice, the activity now (idle, talking, hearing,
   working), and whether the row is ready, with the reason if not. A choice alone never looks like
   activity: without a recogniser, Listening's pressed button is only outlined, the activity is
   *idle*, and the row says "no recogniser yet".
4. **The person's alone.** An agent reads the three rows (`guide_targets`) and may point at the
   buttons. No tool changes a row, and the buttons are never registered as safe. This matters most
   for Listening, which will open a microphone.
5. **What is remembered.** The panel's place, whether it shows, and Speaking. Selecting and
   Listening always start off.
6. **Speaking waits for hearing, not for Listening.** The app stops talking while the person
   speaks, then reads the open callout from its start. Listening being on is no reason to be quiet.
7. **Stop** (on the guide's marker) ends the speech at once and turns Listening off. Speaking's
   choice stays: it says how the person wants callouts, and none come until they accept another
   start. A *once* that was being read is used up.
8. **Selecting.** A plain left click marks and reaches nothing; with Shift, the list or panel
   around. The cursor is a cross and the window has a coloured edge. The panel and the guide's own
   parts (a callout's answers, Stop) keep working. Esc first only turns Selecting off; Esc again
   clears the marks. Ctrl+Alt+click still works.
9. **Voices and recognisers are replaceable** (`graphkit_core.talk`: `Voice`, `Recogniser`). The
   first voice is the computer's own, through speech-dispatcher's `spd-say`. It only ever cancels
   its own speech, and gives way to another program that is speaking.
10. **Text for the ear.** An agent may give a callout a separate `spoken` text. Otherwise the
    callout's Markdown is read without its marks, code names taken apart. The answers on the
    buttons are not read.
11. **A log of what was said**, on this computer only and kept small: the text as shown and as
    spoken, the voice and its settings, and a hash of the spoken text. It shows which lines recur.

**Also.** Callouts show their Markdown (bold, italics, code, paragraphs, lists). HTML in an agent's
text is shown as written, and pictures and links become their words, so nothing is fetched.

**Where it lives.** The rules, the text for the ear, the voice and the log are
`graphkit_core.talk`; the panel is `qt_graphkit.widgets.talk`; Selecting is in
`qt_graphkit.widgets.marks`.

**Not yet.** A recogniser (which one is undecided; a first one: D51); Selecting in windows of their own (a detached
panel, a dialog). The plans for both directions are in `plan.md` ("Text to speech", "Speech to
text"), and thoughts on where voice makes sense in `voice-notes.md`.

## D41. Exhibits: code in a window, pointed at, commented on and reviewed in steps (experimental) — 2026-12-12

**Context.** Reviewing a model's answer in the Lenses panel (D26) needs the code it is about, at the
revision it was judged at. An agent's guided display (D39) could point at buttons and nodes, but not
at a line of code. And other models' answers to the same question were there, unused, next to the
one being reviewed.

**Decision.** *Exhibit* is a working name; the strategy and the kinds to come are in `exhibits.md`.

1. **Exhibit first.** Something shown to look at, point at and comment on, never changed through it.
   An editor is for when changing the thing is the purpose. Only the kind *code* is built.
2. **A floating window, not an editor.** Qt's own page widget, at level 2 of `rendered-pages.md`. It
   shows the function with some lines around it, at most 400 lines at once. **Open in VS Code**
   opens the working copy, and says when that differs from what is shown.
3. **The origin line is always there:** file, lines, the revision shown, and whether the graph's
   revision has the same lines, has them elsewhere, or differs.
4. **One grammar for places** (`lines=1757-1759`, `lines=1758;text=word`), used by shades, comments,
   marks, the agent's tools and the guide's pointer (`code:lines=1758`).
5. **One pointer.** The guide's pointer goes into the window. It stands in an empty margin beside
   the line; a word gets a ring. A scroll, press or key of the person's ends a glide where it is,
   and **Back to line N** appears. Only what they do counts as theirs: the events of their
   mouse and keyboard, never the scroll bar's value.
6. **What the person looks at is asked for, not sent.** One tool tells the lines in view, the
   clicked line and the selection as of now. Where the mouse rests is shared only after the person
   turns it on, with a sign, and it is off again at the next start. Nothing is logged.
7. **Comments are kept apart from the code**, as files in the host's own data folder. Each keeps
   the text it is about. When the file changed, a comment moves only to the same text near the old
   place, and says so; otherwise it is *detached* and shows what it was about. An agent may
   comment and answer under its own name. Only a person resolves, edits or drops.
8. **Guided review:** claim, code, doubt, verdict. The doubt opens once the code has been on the
   screen, so that agreement among models does not stop someone from looking. (D44 adds the
   rule, similar earlier verdicts, and what the verdict buttons say. D50 has no closed step: the
   verdict says what was not seen.)
9. **Doubt is stated reasons, never a score.** Who answers differently, on which field, with what
   value; evidence that is missing or outside the function. The model's own confidence is not used:
   on real runs it was "high" for wrong answers. Agreement is called what it is: not proof.
10. **Who counts as another opinion** is read from the records' provenance, not from folder names.
    One a model, as several prompts of one model are not independent; all static analyses together
    are one. The person can untick any.
11. **Verdicts stay the person's.** Nothing in the review steps gives or suggests one, and an agent
    cannot press them, nor *Show doubt*. (Since D50 an agent may go to the step Doubt.)

**Where it lives.** `graphkit_core.exhibit` (model, places, page, comments, desk, tools) and
`graphkit_core.lens` (`doubt`, `steps`, `exhibits`); the window is `qt_graphkit.widgets.evidence`.
A host says where the files are, who is writing and where comments are kept.

**Not yet.** The kinds besides code; suggesting or making changes; comments as a list across files or
as an export; sharing them; checking now and then a claim that nobody doubts.

## D42. Voices of the person's own, recordings made once, and two tiers (experimental) — 2026-12-12

**Context.** Speaking (D40) had one voice, this computer's own. It is free and always there, and not
pleasant to listen to for long. The owner wants to try better voices, one from a service that costs
money and one that runs on their own hardware, without the app knowing either of them, and without
paying twice for the same words. They also found whole callouts too long to hear.

**Decision.**
1. **Voices are data.** The settings hold any number, each with a name that is shown, of two
   generic kinds: a **command** (text in, sound file out) and an **http** server that speaks the
   usual `/v1/audio/speech`. The app names no service and keeps no key: a service that needs one is
   reached by a command, which keeps it to itself.
2. **Nothing is made twice.** A recording is kept by the spoken text, the voice's name and the
   voice's own settings. The pace is not part of that.
3. **Nothing paid is lost.** The app never deletes a recording by itself. Past a stated size it
   warns, plays what free voices make without keeping it, and still keeps what was paid for. Only
   the person can delete, and only recordings that cost nothing.
4. **What is sent is counted first,** per voice and month, and shown in Settings. A voice can have a
   limit for the month; past it nothing more is sent. If the count cannot be written, a voice that
   costs money is not asked.
5. **A stated order.** When a voice is missing, over its limit, too slow or fails, the next one says
   the same line, and the Speaking row says which voice speaks and why. This computer's own is
   always the last. A slow voice's recording is still kept for the next time. A voice the person
   picks goes first, and those after it in the order follow, never those before it.
6. **A remote voice gets only what an agent wrote to be spoken** (`spoken`, `spoken_more`). Text
   made from a callout, a question, a comment or code never goes out; the next voice says it. A
   voice counts as remote unless the settings say it is not. The check is where the request is made.
7. **Made ahead, played here.** The recording is made while the pointer is on its way. It is played
   by a program that is on this computer, without a shell, and stops at once.
8. **One pace for all,** a slider in the talk panel, applied when playing, without changing the
   pitch. It takes the place of the speed in Settings and starts from its value.
9. **Two tiers.** An agent writes a summary (one sentence) and the rest. **Summary** reads the
   first; **Space**, or **More** in the callout, reads the rest, and again stops it. **All** reads
   both. Space is an ordinary space in a box for typing; otherwise, while there is a rest, it
   presses no button and does not pause the guide. A voice that costs money makes the rest only when
   it is asked for.
10. **A question stands apart** from what explains it (`question`), and is not read unless the
    person turns that on: it is for the eyes, beside its answers.
11. **Comparing.** *Say it again as* repeats the last line in another voice, and one click notes
    which was better: the line's key, both voices, the choice, the time. On this computer only.
12. **A settings file can be shared by two versions.** A key that this version does not know changes
    nothing and is kept.

**Where it lives.** `graphkit_core.talk`: `voices` (the settings), `making`, `recordings`, `players`,
`speaker` (who says a line, and what may be sent), `controls` (the tiers). The panel and Space are
in `qt_graphkit.widgets`.

**Not yet.** Editing voices in the Settings dialog; a key for an http voice; sound that starts
before the whole recording is there.

## D43. Room for what is in focus: forms, bids and grants, a first step (experimental) — 2026-12-12

**Context.** A code view opened far too small to read while the rest of the window kept its size.
Each panel chose its own size, so one that mattered now could not get room from those that did not.
[space.md](space.md) explores it.

**Decision.** Its steps 1 and 2, behind a setting that is **off** until the person turns it on
(*Make room for what is in focus*), and for three things only: the Lenses panel, the code window and
the graph.
1. **Forms, bids, one choice, grants.** Each panel offers a few forms with a least size, a wished
   size and how useful it is. The best set that fits is chosen at once, and no panel answers back.
2. **The focus is served first,** whatever the others are worth together. If its full form does not
   fit, the answer that comes nearest to it wins.
3. **Folded panels stand on a strip** at the left edge, as buttons with their names. One click
   unfolds them. An agent is told that a panel is folded and which button shows it.
4. **The graph is the ground.** It is never moved or zoomed for this; it gets what the others leave
   free. Its full form is 800 by 480 pixels without a panel on it.
5. **The focus is an act:** a click in a panel or on the graph, a panel opened, a strip pressed, the
   guide's pointer arriving. A mouse passing over is none.
6. **The person's hand wins.** A panel they move, resize or pin keeps its place until it is closed;
   the others share the room beside it. So does a window with a comment that is being written.
7. **Nothing moves** under a pressed mouse, nor for a moment after a key in a box for typing.
8. **Back again.** When the panel in focus closes, or the setting goes off, the person's own
   arrangement returns. What was granted is never saved as theirs.
9. **The movement is short** (a sixth of a second) and has its own switch.
10. **Apart from the setting,** the code window's first size now shows 100 characters by 30 lines at
    the person's text size, where the window has the room, until the person gives it another.

**Where it lives.** `graphkit_core.space` (rules, arithmetic and the plan, no UI),
`qt_graphkit.widgets.room` (when, and applying it), and the host says what is open and how large.

**Not yet.** The talk panel (it only steps aside for the code window: D44), the properties and the other panels stay where they are, also over the
code. Lenses has no form between full and strip. More than one code window: the last one takes
part, pinned ones stay.

## D44. What stands beside a verdict: the claim, its rule, earlier verdicts (experimental) — 2026-12-12

**Context.** In the first real guided review (D41) the person accepted a claim of a kind they had
rejected twice before. Three causes: after the doubt, "Accept" could mean the claim or the doubt; the
rule the claim is judged by was never shown; and their own earlier verdicts on similar claims were
mentioned only afterwards.

**Decision.**
1. **A verdict's button says what it is about:** *The claim is right*, *The claim is wrong*, *Partly
   right...*. Just above them stands the claim in one line, made from the model's own answer. What is
   stored (accepted, rejected, corrected) and the buttons' target names stay as they were.
2. **The rule is on the member's page,** folded: the instructions the model was given, as plain text.
   They are shown only from a file whose hash is the one in the record, so nobody judges by another
   version. It is looked for in the collection, in the folder the collection is in, then in the
   folders of the setting `rule_folders`. Parts under headings that name no field of the claim are
   left out, and their headings are named. If it is not found, one line says so.
3. **Earlier verdicts on similar claims open the doubt step,** before the other opinions. Similar is
   made of facts only: the same kind of function (both constructors, both destructors, else the same
   class) and the same answer fields with the same values, where two lists need one value in common.
   The page states this rule and that it does not mean the same case. At most five are listed, the
   most alike first, with a count of all of them; also when every one agrees with the claim.
4. **Changing one's mind is ordinary.** A judged member shows its verdict and says that it can be judged
   again. The later line counts and the earlier one stays. A second correction keeps the first.
5. **A double click answers one question.** A choice in a callout that is pressed within 0.4 s of the
   callout's appearing is ignored.
6. **The talk panel steps aside** for the code window, above all for its buttons, and comes back when
   that closes. Where the person has dragged it, it stays.

**Where it lives.** `graphkit_core.lens` (`similar`, `rules`, `page`), `graphkit_core.space`
(`clear_place`); the callout and the talk panel in `qt_graphkit.widgets`.

**Not yet.** Verdicts of other collections; more exact kinds of function than the name tells; a check
that a verdict and the earlier ones on similar claims go together.

## D45. Judging a proposed change: two orders, one diff, the person's verdict (provisional strategy) — 2026-12-12

**Context.** The guided review (D41, D44) judges a *finding*: is this claim right? A *proposed change*
asks something else: should this be made? It needs the change itself on the screen, as people know it
from review pages, and the reasons beside it. People differ in what they want to see first.

**Decision.** A provisional strategy, to be judged by using it. The screens say so too.
1. **Two kinds of subject.** A proposed change has *Approve*, *Request changes* and *Comment*, the last
   two with a note. A finding keeps the Lenses review of D44; moving it to these steps is for later
   (done: D50).
2. **Two orders.** *Change first*: Change, Reason, Evidence, Doubt, Verdict. *Reasons first*: Reason,
   Evidence, Change, Doubt, Verdict. Doubt comes just before the verdict in both. The person chooses; it
   is remembered, and it can be changed at any step without losing the place.
3. **Nothing blocks.** First, Previous, Next, Final, and every step's name. Final says which steps were not
   seen. The order and the steps seen are saved with the verdict.
4. **An introduction first:** what is judged, how large and where, and what the verdict does. It is a
   recommendation; nothing is merged.
5. **Red and green mean removed and added, and nothing else.** Evidence and doubt are a bar in the margin
   (whole, broken) and a word. Signs and words always say what a colour says. A setting
   (`change_colours`) has orange and blue instead.
6. **One column,** as on the usual review pages: file headers with a *Viewed* box, hunk headers, both line
   numbers, the changed words stronger, links for more lines. Comments stand under their line, on its side.
7. **No opinion in the first look.** Evidence is marked in the diff from its step on, doubt from its own.
8. **The subject is a file** in a folder the source names (`changes`). Its text is data: no HTML, links or
   pictures of its are used. Verdicts are lines in files beside it, with the fingerprint of the diff
   they are about.
9. **Only the person's press writes a verdict.** An agent may choose the order, go through the steps and point
   at any line (`change:src/a.h;new=49`). It can wait for the verdict (`guide_ask` with `until_verdict`);
   then there is no button for it, and the callout goes when the verdict is given.
10. **Room for the code.** The property panel stays away while code or a change is on the screen. The talk
    panel also steps aside for the place where the verdict is given.

**Play-pen.** With the setting `play_pen` the window says that it is only for trying things out, and every
verdict and log line says `play_pen: true`.

**Where it lives.** `graphkit_core.review` (files, steps, pages, verdicts), `graphkit_core.exhibit.change*`
(git's diff as an exhibit, its page, its places and comments), `qt_graphkit.widgets.change` (drawing), the
Review panel in the host.

**Not yet.** Side by side; findings in these steps; an agent's own verbs to read a diff and comment on it
(it points, and reads the commits by itself); more than one change on the screen.

**After use** (2026-12-13). A callout about a line of code never covers the words in the panel beside it: it looks
for a free place beside the window, then one within the code over nothing that is marked, and only then one over
another marked line. The change's title is written once: the line of stages (D47) has it, the folded list says
`Change 1 of 1` (D46), and the head of the diff says its size and its commits.

## D46. Lists that fold once something is picked (experimental) — 2026-12-12

**Context.** The Lenses panel drills down by position: the lenses, the members, the page. Once a member is
picked the two lists still took half the height, and the page with the claim was what one had to scroll.

**Decision.**
1. **Picking folds a list to one title line** and opens the next one; after the last, the page has all the
   room. One list is open at a time, and one in which nothing is picked stays open.
2. **The title keeps what matters:** the name, the review state, which of how many, a filter that is on. Only
   the name is shortened, at its front, and the whole line is in the tool tip. *Previous* and *next* stand
   beside the members' title, so that a sample can be walked with the list folded.
3. **A click on the title, or Enter,** opens the list again in place and folds the other. Picking or Escape
   folds it.
4. **Nothing folds under the hand.** A pick is done on the mouse's release, on Enter, or when the focus leaves
   the list; not while an arrow key goes through it, and not with Ctrl or Shift held, when more may be picked.
   The second half of a double click picks nothing in the list that has just opened.
5. **The guide opens the list its target is in.** `lenses.members:<name>` keeps working, and
   `guide_targets` says that the list is folded.

**Where it lives.** `graphkit_core.fold` (the rule and the titles), `qt_graphkit.widgets.accordion`. The
Review panel's list of changes uses the same (D45).

**Not yet.** A movement: lists open and fold at once.

## D47. One stage at a time, and the way back (experimental) — 2026-12-12

**Context.** The graph shown at startup stayed behind a review like a screenshot. It had nothing to do with
what was being judged, and it took a part of the window that the change could have used.

**Decision.** A provisional strategy, like D45, to be judged by using it.
1. **What the window is about is its stage:** the graph, a proposed change, or the code of a lens's member.
   One at a time. A new subject takes the stage and the old one leaves the view whole, with its buttons,
   its count, its windows and its property panel. Behind the panels is one plain ground.
2. **Browsing a lens keeps the graph,** as its members are nodes. The code of the picked member takes the
   stage. Closing that code, or *Show in view*, brings the graph back.
3. **Nothing is cleared and no query runs again.** The graph is covered and shown again: positions, zoom,
   middle, selection, highlights and open windows are as they were.
4. **What needs the graph brings it back by itself:** loading, expanding, selecting, framing, a journey,
   another source. The guide's targets that are off the stage say so, and pointing at one returns to it.
5. **Not tied to making room** (D43): the rule is about clutter, not sizes, and holds with that setting off.
6. **The way back is a line of stages** at the top, in a height of its own, shown from the second stage on.
   A click, or Alt+Left and Alt+Right, goes to a stage. The later ones stay, dimmed, until something new is
   opened. Long titles are shortened in the middle; past eight pieces the rest is in a "..." menu.

**Why not the trail** (D25). The trail records the operations on the graph. Going back takes the last step off
it, so there is no way forward; it restores how nodes look, not what was loaded; and it knows nothing of
panels. A stage is left and entered, never undone. So the path of stages is kept apart, holds no operations,
and is not saved. The trail stays the one record of what was done.

**Where it lives.** `graphkit_core.stage` (whose stage it is, the path, the pieces of the line),
`GraphWidget.set_aside` and `EvidenceWindows.rest` (leaving and coming back), `qt_graphkit.widgets.stage`
(the ground, the line), and the host, which says what is open.

**Not yet.** One graph is one stage: another perspective or query does not make a new piece. Console and
Cypher cards that are open stay over any stage. Of two reviews opened after each other, the first comes back
at its step, but its diff from the top.

## D48. How much of itself a panel shows (experimental) — 2026-12-12

**Context.** The talk panel is used for a moment and stood in the way all the time, over the diff's lower right.

**Decision.** Panels have **traits** and a small number of **states**, as data. Only the talk panel uses them now.
1. **States:** hidden, *resting* (small, saying what matters), *near* (the person is at it: all of it) and
   *presented* (a guide points at something in it: all of it, until the guide moves on).
2. **Traits:** what wakes it (pointer, guide, key), whether it opens over the others or they make room, after
   how long it recedes, what holds it open, and what it always shows.
3. **Types** give the defaults: *tool* (beside the work), *workspace* (the work), *reference* (looked up),
   *signal* (says something by itself). Their numbers are a first guess.
4. **The talk panel rests as one line in the status bar:** speaking, listening, and the voice's name while
   speaking is on. It opens when the pointer comes within 40 px, over the others and moving none of them, and
   recedes 1.5 s after the pointer left. A held button, an open menu or the keyboard in it holds it open.
5. **A pin keeps it open,** and is remembered. Alt+T opens it and moves the keyboard into it; Escape sends it to
   rest. Where the person dragged it is its place in both sizes.

This keeps the rule of D43 that a pointer passing over never moves a panel: coming near changes only the
panel's own size, over the others.

**Where it lives.** `graphkit_core.presence` (states, traits, types; it is told the time),
`qt_graphkit.widgets.receding` (the line and the panel).

**Not yet.** The other panels; switching speaking off in the line itself, as the panel opens before the
click could land.

**Amended 2026-12-22: the talk panel opens when asked.** It kept opening as the pointer crossed the bottom of the
window, so point 4's pointer no longer wakes it: a click on its line, Alt+T, a guide or its pin does. The pointer
on the panel or its line only keeps it open. A second click on the line rests it; so that there is a line to click,
it stays and the panel stands above it (below it, at the window's top), also at the place the person gave it. Other cards still open as the pointer comes near.

## D49. Sequences: one cursor, a strip of steps, a presenter's window, guide scripts (accepted; replaced by D109 and D110) — 2026-12-12

**Context.** The second screen so far has only the backstage window. A demo needs a place that shows the one
who presents where they are, what comes next and the words. Separately, a guided display (D39) should be something
that can be written down, shown again, and checked.

**Proposal,** not decided; a prototype to try. [sequences.md](sequences.md) has the reasons.
1. **A sequence** has a start, steps, key steps, an end and one cursor, which the core owns. However many
   windows show it, either moves it and all follow.
2. **The line says its kind,** order or clock. Steps without times are never drawn as if they had them.
3. **Lanes say who acts.** Done means that it happened, wherever the cursor is.
4. **The presenter's window** is for the second screen: the strip, the present step with its words, what comes
   next, the voice's words, the time, the last press. It moves the main window's review, has no button for a verdict,
   and is never drawn on the main window. Nothing of it exists until it is opened.
5. **A guide script** is a file of steps that a guide follows, with no more rights than a guide: presented to a
   person, or run as a hidden test that checks what each step expects.
6. **In a test** a stand-in plays the person, in a play-pen only. An app cannot do that.

7. **A script in the app** (2026-12-13) comes from the folder `scripts` of the source's entry and runs over that
   source. The person starts it, leaves it at any step, and takes it up again at the step in view. It follows when they
   move the review by hand, and says so if it has no step for that place. Its recordings are made ahead on request.
8. **The person accepts who leads.** While a script leads, an agent may look but take no step, not answer, and not
   end it. Once the script is left, it asks with `guide_start`.

**Where it lives.** `graphkit_core.sequence`, `graphkit_core.review.track`, `qt_graphkit.widgets.sequence` and
`.presenter`; the host opens the window and names the scripts.

**To decide after trying it.** Whether it is a component (what the two uses share is in the note), and the open
questions there.

## D50. Findings on the same steps as a proposed change (provisional strategy) — 2026-12-13

**Context.** D45 gave a proposed change an introduction, steps with names, two orders and a verdict that says what
was not seen. A finding (a claim about the code, in the Lenses panel) still had the older review of D41 and D44: two
ways to learn for one and the same act.

**Decision.** Provisional, like D45.
1. **A finding is judged like a proposed change:** the introduction ("You judge a finding. Is this true?"), a
   button for each step, First, Previous, Next, Final, and the verdict at its own step.
2. **Two orders, with names of their own.** *Claim first*: Claim, Evidence, Doubt, Verdict. *Evidence first*:
   Evidence, Claim, Doubt, Verdict. The order is remembered, apart from that of proposed changes.
3. **The verdicts are Right, Wrong and Partly right,** with the claim in one line just above them (D44). Stored
   are accepted, rejected and corrected as before.
4. **No step is closed,** to the person or to a guide. D41 opened the doubt only after the code had been seen, and only
   for the person. Now the verdict says what was not
   seen, as for a change. Evidence opens the code by itself.
5. **Saved with the verdict:** the order, the steps seen and those not seen, in fields that are new. Older lines are
   read as before, and an older reader passes over the new fields.
6. **The kinds differ in data only** (`review/kinds.py`): what is asked, orders, steps, questions, verdicts. The
   walk, the frame of a page, the panel, the targets and the steps of a guide script are one set of code.
7. **The lists stay** as they were: filters, sorting, folding (D46), and the next member after a verdict.

**Where it lives.** `graphkit_core.review` (`kinds`, `steps`, `frame`), `graphkit_core.lens.finding`; in the app
`judging.py`, used by both panels.

**Not yet.** The presenter's window (D49) shows no finding. Every finding starts at its introduction, which may be
one press too many when judging a long list: to be seen in use.

## D51. The capture window: the person's words wait in a line for Go (provisional) — 2026-12-13

**Context.** Listening (D40) had its rules and no recogniser. Speech is heard wrong now and then, and people stop in the
middle of a sentence. So nothing heard should act before the person has seen it.

**Decision.** A first, simple version, to be changed by using it.
1. **One line low in the window,** half as wide as it (480 to 900 px), with microphone and discard on the left and
   Go on the right. It is there while the app listens or the line holds words. The guide's callouts stand above it; it
   stands above the talk panel while that is open, and above the row of buttons at the graph's bottom.
2. **The words appear while one speaks.** A word is settled when two looks in a row at the same sound agree on it,
   or after a pause. The others are fainter. The last word of a look is held back, as it may be cut in half.
3. **It is an ordinary text field.** What the person edits is never overwritten; words heard later come at the end.
   Enter is Go, Escape discards and asks nothing.
4. **Nothing leaves the line without Go.** A pause only settles words. Go waits for what was already said, for three
   seconds at most. It answers the guide's question if that expects words; else it reaches the agent that listens
   (9); else it copies the line.
5. **The recogniser is a command and a server:** a recorder that writes plain sound, and a server with the Wyoming
   protocol, which gets the stretch so far again and again. Stretches are cut at pauses by loudness; silence is not sent,
   because a recogniser invents words in it.
6. **The app does not hear itself:** nothing is heard while it speaks, and it does not speak while the person does
   (D40).
7. **Each Go is logged** on this computer: what was heard, what was sent, when. Text only; no sound is kept.
8. **The buttons are the person's.** An agent can point at them and press none.
9. **An agent hears only while it listens** (second round, same day: the person asked the app something, and nobody was
   there). `guide_heard` waits for the next sentence, and gives it with the time, the person's marks and what is shown.
   An agent listens while such a call waits and for a minute after one; up to ten sentences are kept for it. It only
   reads: to show something, the agent still asks with `guide_start`.
10. **The line says who listens and what became of a sentence:** before one speaks, whether an agent listens or Go
   copies; after Go, that it was sent, until a callout or an offer comes, or that nobody listens and it was copied. What
   was only copied is not given to an agent later.

**Where it lives.** `graphkit_core.talk` (`hearing`, `capture`) and `graphkit_core.heard`; `qt_graphkit.widgets.capture`.

**Not yet.** Other readings of a word, names the recogniser should know, spoken commands, a choice of microphone in the
app, a line over other programs; the app's own chat as the one who listens.

## D52. A trigger word: sending by voice alone (provisional) — 2026-12-13

**Context.** Go (D51) needs a hand. Someone who speaks wants to send the line by speaking, but "go" is also an
ordinary word.

**Decision.**
1. **A trigger counts only when it is said by itself:** a whole stretch between two pauses, capitals and punctuation
   ignored. "Go back to the evidence" sends nothing. The word is never part of what is sent. After a short pause the
   recogniser often writes one stretch, "Tell me about Part. Go.": at the end of a finished stretch, a last sentence
   that is only the trigger word counts too. The recogniser's own full stop decides; a comma, or no mark, before the
   word is not enough.
2. **It does what pressing Go does,** and goes to the same place. With an empty line it does nothing.
3. **What the person has just changed by hand is not sent by voice.** The line says so; Go is pressed, or more is said
   first.
4. **Off at first.** The switch and the word (one to three words) are beside Listening in the talk panel, are the
   person's alone, and are remembered.
5. **A small table** (`graphkit_core.talk.triggers`) has each trigger's phrase, what it does and its switch. Answers to
   the callout on the screen joined it (D54); menu items may, later. **A verdict never will.**
6. **The log says** whether Go was pressed or spoken.

**Seen so far.** With made-up voices, four of five were understood saying "go"; one was heard as "goals". "Send it" was
understood from all five. A real voice decides.

A real voice then said "Tell me about Part ... go" with a shorter pause, and twice nothing was sent: hence the last
sentence (point 1). With made-up voices and silences of 0.2, 0.35 and 0.5 s, 8, 9 and 9 of 10 were sent, none of them by
a whole stretch. Three misses were "goals" again, one had a comma. "Tell me where it should go.", "Ready, set, go.",
"Where should this go?" and "Go back to the evidence." sent nothing, from five voices each.

## D53. Cues: a narration that points as it speaks (provisional) — 2026-12-13

**Context.** An explanation names several things ("thirteen other modules build on it"), while the guide points at one.
The listener has to find the others by themselves.

**Decision.** A first, simple version, to be changed by using it.
1. **A cue ties words to nodes:** a phrase of what is spoken, the nodes it shows, and whether their links to the
   callout's own target show too. `guide_ask`, `guide_point` and a script's step take a list of them. A phrase that is
   not spoken, or a node that is not there, is refused by name. Lines of code and panels may follow.
2. **One cue is strong at a time.** The rest of the graph steps back; what was named before stays faintly lit until
   the callout ends. The callout's target keeps its ring.
3. **It is drawn over the graph, not in it:** a veil with holes, a glow, the links. Opacity, colours, selection,
   highlight, lenses and places are never touched, so there is nothing to put back.
4. **The view moves only when nothing of a cue is in it,** once, no farther than needed, and it does not zoom in. It is
   not moved back afterwards: that would be a second movement.
5. **The voice says when.** A speech server that tells when each word begins (`/dev/captioned_speech`) is asked for
   that; the times are kept with the recording, and follow the pace. Other voices are estimated from the characters before
   the phrase. A voice that costs money is never asked twice for this.
6. **Without sound they come at reading pace,** those of the rest included, as nothing offers More then.
7. **Speech that is stopped stops them,** and what is lit stays. More goes on with the cues of the rest.

**Seen so far.** With a local voice that tells the times, a cue begins 0.14 to 0.21 s before its word is heard and is
full about 0.1 s after: the player needs 0.12 s to start, and the voice gives a word's beginning a little early. It was
left so, since a light just before the word reads as together with it. Estimated, a cue came up to 0.6 s late.
Measured without a sound card, whose own delay would add to the lead.

**Where it lives.** `graphkit_core.cues` (what, and when to begin), `graphkit_core.talk.timing` (when a word is said),
`qt_graphkit.widgets.cues` (the drawing), `ViewSync.bring`.

## D54. Spoken answers: the callout on the screen answered by voice (provisional) — 2026-12-13

**Context.** At "would like to show you: ..." it is natural to say "yes", but only the Start button counted.

**Decision.** The second kind in the triggers table (D52), with a switch of its own beside Trigger word.
1. **Off at first, remembered, the person's alone.** Only words from the microphone count: never a tool's, never typed
   ones.
2. **What counts.** At an offer "yes", "yes please", "start" and "okay" accept; "no", "not now" and "no thanks"
   decline. At a question with choices, exactly the words of one of them, so "next" where Next is offered, and "yes"
   only if there is such a choice. "More" while the rest can be read aloud. Two choices that sound the same are for the
   hand.
3. **A whole stretch between two pauses,** and no trigger word after it. The words do not stay in the line; anything
   else does, as before. While the line holds earlier words it is dictation, and nothing is answered.
4. **A stretch that began before the callout appeared does not answer it.** It was meant for what was there before.
5. **Never a verdict,** whatever its button is called. Nothing is answered while a verdict, or a press in a review, is
   waited for; a choice called like a verdict (Approve, Right, ...) is for the hand; and at a review's last step only
   Next can be said. An answer presses a callout's button and nothing else in the window.
6. **It is said back:** the line shows "Yes: Start" for a while. An offer's callout says that it can be answered so,
   while the switch is on and the microphone is open.

The rules are `graphkit_core.spoken_answers`. While the app itself speaks it hears nothing, so an answer waits for the
end of the sentence, or for the button.

**Seen so far.** With made-up voices and a real recogniser, 45 of 50 answers were understood ("okay" came as "low K",
"no" as "now"). The other five answered nothing, and none was taken for another answer. A misheard word stays in the
line, so the line has to be emptied before the answer is said again. "Approve" and "Right" answered nothing.

## D55. Our own connections and viewer: no pictures kept of lines (provisional) — 2026-12-13

**Context.** Most of the time of a pan or a selection went to the lines. NodeGraphQt lets Qt keep a picture of every
item, so that it need not be painted again. A line's picture is the whole rectangle between its ends; a few hundred long
lines need hundreds of MB, and Qt's store holds 10. So every line was painted each time, and its picture made as well.
And each reset of a pipe found the arrow's place along the curve again, changed or not.

**Decision.** `view/lines.py` holds our pipe, `GraphkitLine`, and the viewer that makes it, `GraphkitViewer`, which is
given to `NodeGraph` when it is made. NodeGraphQt offers that way in; no file of it is changed.
1. **No picture is kept of a line.** Nodes keep theirs: without them, panning was slower.
2. **A line remembers the styling it has** and leaves its pens alone when nothing changed.
3. **The arrow is placed when the path is drawn,** not at each reset.
4. **Orientation (D37) and labels (D37) are methods of the line.** They were patched onto each pipe after it was made.

`ViewSync` makes its own graph and no longer takes one (nobody passed any): the lines have to be ours.

**Seen so far** (off screen, 300 nodes, 900 edges between nodes at random, ms, before and after): restyle 50 and 9;
selecting a node, painting included, 155 and 43; a small pan 100 and 30, zoomed in 329 and 149; dragging a node one
step 326 and 144. The pictures are the same to the pixel as NodeGraphQt's with its stored pictures switched off.
Against the stored pictures, lines can lie a fraction of a pixel elsewhere.

**Upstream.** NodeGraphQt's issue 443 asks for a way to name another class for the pipes; with it, `GraphkitViewer`
would not be needed. Whether to answer it is the owner's choice.

## D56. Facts kept whole, or marked as incomplete (provisional) — 2026-12-13

**Context.** The Neo4j adapter cut long texts and lists while it made a node, for the property panel's sake. Rules, ids
taken from a property and edits then worked on cut values, and nothing said so. All labels but one were dropped, and how
many neighbours were left out was known for a moment and forgotten.

**Decision.**
1. **A node keeps what the source said:** whole values and every label (`Node.labels`).
2. **What is not there is named.** `Node.missing` holds the names of the properties the source has and did not give;
   `None` means some, not known which. `Node.computed` says that a query made the node.
3. **An incomplete or computed node never takes facts away.** Merged into the graph it adds to what was known. A
   complete one replaces: what it does not have is gone in the source too.
4. **Left-out neighbours.** `Graph.left_out(node)` answers from the total the source gave when the node was expanded,
   for that direction and those edge types, and stays right as neighbours come and go. Before anything was asked it is
   `None`, not 0.
5. **Cutting is for showing.** `brief` cuts in the property panel, tooltips, cards and what the `node` tool returns. A
   cell that can be edited shows the whole value, because that is what is written back.
6. **No objects in between.** The queries ask for id, labels and properties, so the driver makes no node objects. A
   mapping's own query may still return the node itself.

A node that came and went within one batch was reported as added, and stayed drawn. That is mended too.

**Seen so far.** Old and new code gave the same nodes, edges and order for every named query, the neighbourhoods and a
walk on the live graph, apart from the values that are now whole.

**Not yet.** Every property is still fetched. Asking only for the fields that rules and forms need belongs to the feeder.

## D57. Live nodes and the first rules, in the core (provisional) — 2026-12-13

**Context.** `perspective.resolve` works out every node's distance, tier and look again after each change, however small.
We want rules that ask only the nodes a change reached.

**Decision.** `graphkit_core.live`, with no Qt and not yet used by a host.
1. **A live node refers to its edges, and they to their ends.** It holds the graph's own `Node` as its facts, not a
   copy, and conclusions beside them. Rules write conclusions, never facts.
2. **A rule says what it needs** of a node (its facts, its edges, whether it is in the focus, another rule's conclusion)
   and what it uses of the situation. The order of the rules follows from that, and rules that need each other are
   refused.
3. **Only what a change reached is asked,** and a conclusion that comes out the same stops there.
4. **One message per change,** naming the nodes it reached and what is different about each. Nothing different, no
   message.
5. **The first rules are distance and tier.** The tier's groups are `resolve`'s own function, not a second one. Another
   focus moves most distances, so they are then worked out afresh. After a change of edges only what it reaches is:
   first whatever no longer leads to the focus loses its distance, so that a circle cannot keep itself alive, and then
   the shortest ways are found from what is left.
6. **The graph's events are not replayed.** They do not say in which order things happened, so each node and edge they
   name is made as the graph has it now.

**Seen so far.** The same distances and tiers as `resolve`, after each of 150 steps in 60 random histories (circles,
loops, removals, batches, other directions, edge types and focuses), and from every third node of three class views of
the live graph. In ms, for 300 nodes and 900 edges: another focus 0.27, one more edge 0.02. Working out just these two
afresh takes 0.21, so for another focus they gain nothing by themselves; the gain is that the rules after them, and the
painting, are asked only where the outcome differs. `resolve` takes 6.5 for all it does, looks included.

**Next.** Looks as the third rule, and painted nodes and lines that read them.

## D58. Painted nodes and lines read the live objects (provisional) — 2026-12-13

**Context.** After each change the view resolved the whole perspective and went over every node and line, comparing each
colour with a copy that NodeGraphQt keeps. Most of the time nothing about them had changed.

**Decision.**
1. **A look is a rule's conclusion** (D57), for a node and for an edge. An edge's rule goes by the edge's own facts and
   the opacity of its ends. `resolve` works from the same functions, so there is one answer.
2. **A painted node reads its three colours from its live node** while it paints, and a line its colour and style from
   the first of its live edges. NodeGraphQt's own record of a node's colour is no longer written; `color()` and
   `get_property` on a scene node answer from the look.
3. **What Qt must know beforehand is handed over,** when it changed: form, text lines, emphasis, size, depth, scale and
   opacity. They decide how large an item is or where it lies, so they cannot wait until it paints.
4. **The view visits what the live graph names.** All of them only when it has to: another perspective, rolling out, the
   view's own settings, and arranged views, where each node has its place.
5. **`ViewSync.looks` is put together when asked for,** and kept until something changes.

**Seen so far** (off screen, 300 nodes, 900 edges, a perspective with five rules; ms, before and after): another target
20 and 4, its painting included 70 and 48; one node's facts 16 and 0.2; the highlight 16 and 0.2; setting the
perspective 16 and 5. Painting is now nearly all of it. Panning and dragging are as they were.

The drawn state and the pictures are the same as before in 14 situations of that graph, and in 128 of nine real
perspectives (arranged, posed, nested, with and without animation). Where only a part of the view is painted again, the
soft edges of lines can differ a little from a whole repaint, as they did before; NodeGraphQt repainted the whole scene
at each change of a colour, and that is gone.

**Not yet.** Arranged views still go over every node. Looks are worked out at once for all nodes, not first for those in
view.

## D59. How a walkthrough advances: step by step or continuous, with one Pause (provisional) — 2026-12-13

**Context.** A guide script (D49) waited for Next at every step. That gives room to think and to ask, but a longer
walkthrough became a row of presses. The person wanted a second way: it runs, and one simple control stops it.

**Decision.**
1. **The advance is the person's choice, not the script's:** *step by step* (each step waits for Next) or *continuous*
   (a step that only tells something goes on by itself). It is kept between runs, and can be changed at any step. The
   set can grow; stopping at key steps only is a likely third.
2. **Continuous goes by the words.** A step is over when its words were said and a short rest has passed. If nobody
   speaks there is time to read. More, or the person's own voice, holds it.
3. **It never acts for the person.** A step with a question, a press or a verdict waits in either way, and so does the
   last step.
4. **One control, Pause,** on the marker (Escape does the same), also while a question is open. A click in the window
   pauses as before. The callout stays, with the ways on below it: carry on, back, ask, the other way to advance, stop.
5. **Carrying on begins at the sentence that was being said,** where the voice can begin there, else at the start of what
   was being read.
6. **What the person asks during a script pauses it, and the agent may answer in the window** until they carry on: it
   may point, ask and mark, not press, start or stop. A pause alone lets no agent in. This changes D49, point 8, under
   which the agent could not answer at all.

7. **A script gets the view it needs.** The perspectives in the folder `perspectives` beside a script can be pressed
   (`perspective:<file>`), and a button that stays down can be let up (`"panel.lenses off"`). What is so already is not
   pressed again, so carrying on undoes nothing. The guide waits up to two seconds for a target to come into view.

**Where it lives.** `graphkit_core.sequence.advance` (the rules), `sequence.run`, `guide` (`pause`, `aside`,
`may_answer`), `talk` (`hold`, `go_on_at`, `over`); the marker's button in `widgets.guide`; the choice in the app's
Journey menu and the presenter's Script menu.

**In a review.** The introduction, the claim and the evidence can run; the doubt and the verdict wait. The same script
is the hidden test, in both ways (`script_check --continuous`).

**Not yet tried** with a person, a real voice or a real question to an agent.

## D62. Packed tree layout and framing, in the core; the words for authoring a query (provisional) — 2026-12-16

**Context.** The authoring-meld draft builds a query one offer at a time from a cursor, with a few large rich cards
among compact ones. A grid of equal cells pushed the rich cards far apart, and framing the whole query made every word
unreadable. The owner chose this part as the first promotion from the drafts (the pathfinder, setting precedents), and
settled its words before it moved, as the promotion precedents ask.

**Decision.**
1. **Packed tree layout** (`graphkit_core.model.packed.packed_tree`): children right of their parent, one row per
   leaf; columns and rows sized to their own nodes; a child that leads to a rich card goes first among its siblings,
   so rich cards stand in a row as a clause reads; room kept beside the cursor for its phantoms.
2. **Framing** (`graphkit_core.model.framing.frame`): should (cursor, phantoms with room to grow, other rich cards),
   only panning if that fits at the zoom now; else zoom to fit it if readable (the floor); else must (cursor and
   phantoms); else the cursor alone, keeping the zoom. Never past the ceiling (1.1). *Whole* frames everything.
3. **Words** (glossary, "Authoring a query"): cursor (of a query), offer, rich card and compact card (node forms),
   phantom, framing and frame. *Focus* keeps its meaning (where a walk starts).
4. **Written afresh, not copied** (ADR 0008): the draft stays as history. On its 20-variable query the new layout
   gives the same positions as the draft.

5. **In the view** (qt-graphkit): `ViewSync.follow(cursor, phantoms, rich)` asks the core for the frame and glides
   there with the glide the view already had (`_glide_view`: ease in-out cubic, zoom even to the eye; the draft had
   made the same again), over `follow_ms` (900 ms). `GraphWidget.packed(root, children, rich=, cursor=)` lays the
   shown nodes out as a packed tree through the view's placer (`graphkit_core.model.packed_placer`); `packed(None)`
   goes back to the layered layout. Both are on the session API (`gk.follow`, `gk.packed`).

**Not yet:** the cards, tabs and phantoms the layout was made for (today's nodes stand in; phantoms are any nodes
named as such); the choices around framing (after a choice, zoom floor, overview) stay presentation data.

## D63. MWidgets: malleable widgets, in the core and as bars; their words (provisional) — 2026-12-16

**Context.** The authoring-meld draft made forms that change shape in use: a few rows of editors standing in a corner,
shrinking to a label, their layout changed by the person using them and kept, and made the defaults by someone allowed
to. The owner chose to promote them and to make the window's own bars of the same kind, starting with the bottom bar,
after dropping the row of journey buttons that sat there unused. The words were settled first (promotion precedent P2).

**Decision.**
1. **Words** (glossary, "Malleable widgets"): MWidget (card or bar); its states label, peek, open, expanded (not
   D43's panel forms); in-presentation layer; publish to the defaults (not *promote*, which is for code); publishing
   authority.
2. **The model** (graphkit-core `graphkit_core.mwidget`, no Qt): a spec (YAML: id, title, shape, place, items,
   summary); three layers, code < presentation rules (`Defaults`, a shared file) < in-presentation layer (`Store`, the
   person's file); an item can be sent to another MWidget and back; publishing asks an authority check at that moment;
   authorities come from a local roles file (`roles_path(app)`, TOML; no file, no authority).
3. **Bars** (qt-graphkit `widgets.mwidget`): `MWidgets` holds a window's specs and layers; the host *offers* the parts
   items stand for (`QAction` for actions and toggles, its own `QWidget` for parts and status texts) by
   `<mwidget>/<key>`; `bar(id)` is a row for a slot; an item not offered shows greyed and says so. Right-click a bar for
   its editor (its expanded state): move, show or hide, rename, send to another bar; reset; publish.
4. **Written afresh, not copied** (ADR 0008).

**Not yet (named parts):** cards (the draft's corner forms: label, peek, open, expanded, in qt-graphkit; a `c` part);
re-aligning the core's other kept-state patterns with MWidgets (`projection.forms` for VS Code forms, `presence` for a
panel's resting and near, D48; `d` parts).

**Amended the same day: the top-right strip.** A bar runs as a row or, with `direction: column` in its spec, a
column. The graph widget's panel buttons stand in such a column once the host calls `set_panel_bar(bar)` and offers
each button as a part: the person moves, hides or renames them (a renamed icon button shows its name as its tool tip).
A part that no bar shows is hidden, not left where it was.

**Amended the same day: the top menu bar.** A third shape, `menu`: a window's menu bar, which holds only commands
and menus (actions and toggles; what each shape holds is the core's rule, and an item sent where it cannot stand stays
home). `MWidgets.menu_bar(id, bar)` draws it into the window's own `QMenuBar`, offered menus as `menu.menuAction()`:
the person reorders, hides and renames menus (a stand-in action each, so the host's own is never renamed), sends a
command from a bar into the menu bar, or a menu to a bar, where it is a drop-down button. The editor offers only the
bars that can hold an item. Right-click the menu bar for its editor; the window's own list of panels follows below it.

**Amended the same day: the talk panel's lines.** The owner chose its lines now and the card next. The talk panel is
a `card`-shaped MWidget whose host draws it: `MWidgets.follow(id, arrange)` hands it the items in order as (key,
label, hidden), now and after each change. Its lines (Speaking, Listening, the trigger-word line, Selecting) go in any
order, each shown or left out; Voice goes with Speaking and Pin with Selecting; each can be renamed. A card's items
stay in it. Its resting, dragging and place are unchanged (D48). Next: the card itself, with its four states, the talk
panel the first, its resting line the label state.

**Amended the same day: the card, the talk panel first.** A card's state is named from its presence (D48;
`graphkit_core.mwidget.card`): resting is **label**, opened by itself (pointer, key, guide) is **peek**, pinned is
**open**, its editor open is **expanded**; hidden is no state. Only label and open are kept: the pin, in the person's
MWidget store. In qt-graphkit, `MWidgetCard` (`widgets.card`) is the receding machinery made general: a label widget
and a body that places itself; `Receding` is the talk panel's card. `MWidgets.card(id, card)` keeps its pin and shows
it expanded while its editor is open. This re-aligns presence for this panel (a `d` part): presence says when, the
MWidget states name what is shown. The meaning of peek and open moved from the draft's (peek: not taking input) to
this; the owner confirmed it the same day.

**Amended the same day: cards built from a spec's items** (the draft's corner forms, the `c` part). `MWidgets.make_card(id,
window)` builds a card's body from its items: a slider (lo to hi in steps, its value in words), a choice, a toggle and
an action each get a control; a status text or a part is the host's widget. A toggle or action the host offered
follows and triggers the host's action; other values are kept in the person's store and `value_changed` tells the
host. The card rests as its label (title and summary values) in its spec's corner, peeks, is pinned open and is
expanded by its "⋯" button or a right-click; it is the same `MWidgetCard` as the talk panel, its label resting in its
corner rather than in the status bar.

## D65. Composite rules: rule sets and composite rules for how the graph view is presented, with no model in the loop (provisional) — 2026-12-17

**Context.** The node-looks and flow-looks drafts drew Materials.add's control flow with outlines by family, lines that
meet the outline, and detail by zoom, and then folded alike nodes into one box found by a pattern (the sanity checks
at the start, every way it fails). Each intent the person had ("check, then do", "main path", "fail fast") became a
set of such rules, and one of them proposed the code change that would match its order. The owner judged the whole
collection ready to define and promote (2026-12-17), and brought four parts of their earlier rules strategy, where rules
came from dozens of sources that knew nothing of each other: specificity for anchored rules, intent in the situation,
provenance, and a loop guard. The owner named this decision "composite rules" (2026-12-17), so "presentation rules" keeps its one
meaning from D63: the MWidget layer between code and the person's own changes.

**Decision.**
1. **Words** (glossary, "Composite rules"): rule set, composite rule (provisional; "rules composition" if the code
   shows that fits better), repeat form, intent, exception hook, near miss, order-free, anchored rule, specificity,
   provenance, loop guard, steering rule; no-model-in-loop, model-in-loop and model-on-exception for where reasoning
   sits.
2. **Rule sets live inside perspectives: one file.** A perspective's own `[[rules]]` are its graph type's; each
   `[[rule_sets]]` entry has a name, a title, an `intent` (words), `applies_to` (node types that must all be present
   for it to be offered), a layer, `from` (provenance), look rules of its own, the composite rules it runs (`compose`),
   and optionally `propose`. Which intent to use stays the person's choice (the "Show:" choice); nothing chooses it.
3. **The outline is a node channel** (box, cylinder, pill, diamond, hexagon), and so is the note (a property shown
   under a node when zoomed in to 1.5 or selected). Families of types are ordinary rules (`match type = [...]`). The
   quiet look of the draft is this graph's rule set, not everyone's.
4. **Composite rules** (graphkit-core `perspective.compose_rules`, no Qt): **match** (a named pattern: `guard`,
   `of-type`) -> **gather** (`leading-run`, `adjacent-run`, `before-first-change`, `each`) -> **present** (the
   `repeat` form: a label, a row per member named by a property or by its `cause`, a mark, `order: cheapest-first`
   marking moved rows); `like:` builds one on another. A pure function on a copy: the facts stay whole (D56). It
   gives the graph to show, what each rule did (with its provenance) and the near misses.
5. **A sanity check is anything that can refuse before the first change** (the owner, 2026-12-17): the gathering
   `before-first-change`, where what counts as a change is configurable. What the control-flow graph cannot see
   (raises inside called functions) is a known limit, shown in the row's fold, and a model-on-exception case.
6. **Order-free, with specificity, as CSS** (the owner chose it over "type before conditions", 2026-12-17). A rule
   anchored to an id beats one with a condition (`where`, `tier`, `lens`, `selected`, `intent`), a condition beats a
   type, a type beats a supertype (a type's `supertype` style, or another label of the node), a supertype beats any;
   a rule counts by its most specific part (no adding up, so it stays easy to predict by eye); between equals the layer
   decides (graph type < intent < the person), never the load order. Composite rules in one pass are all asked of
   the same graph; gatherings that claim the same nodes are settled by size, then by the rules' names.
7. **Intent in the situation.** The chosen rule set is a field of the live `Situation`; a look rule may match
   `intent`, and every look is asked again when it changes.
8. **Loop guard.** A composite rule never matches a node its own pass made, and the passes stop at a limit (4), the
   stop said in the outcome.
9. **The exception hook.** Near misses are journalled once (rule, node, why) in the app's state; `near_misses` and
   `review_near_miss` (keep-out, widen-rule, or a note) serve the app and agents alike, over the same tool registry.
10. **Views that propose code.** A rule set may `propose = {kind = "code-order", file, function}`: a unified diff that
    moves the rows marked up, and a sentence saying what moved. It is shown in a pane and never applied.
11. **Painting** (qt-graphkit): the five outlines; a line between two of them leaves the side facing the other and ends
    at its outline; words on lines go below 0.6 unless the line is hovered or selected; the repeat form's box, a
    click on a row opening its folds in place (view state). **A layout that knows heights:** an arrangement with
    `room = true` pushes what is below a tall node down, so a row opened in place makes room.
12. **Written afresh, not copied** (ADR 0008): the drafts patched classes at run time; this is written into them.
    Materials.add's control flow is a fixture (graphkit-core tests, qt-graphkit-app's example), not a live source.
13. **The path comes into a decision at its top** (the owner, 2026-12-17), or at its left when the flow runs left to
    right, as flowcharts draw it. It is a look rule, not drawing code: the node channel `entry` (facing, the
    default, or top, left, right, bottom) names the side a node's lines come in at, and the example's perspective
    sets `entry = "top"` for decisions. A line from beside or below swings round the node to come down into that
    point. Note lines keep the facing side: the edge channel `attach = "facing"` (the trace points' `at` lines)
    ignores the end's entry, since such a line points at a block and is not part of the path.
13a. **A step on the path leaves at its bottom** (the owner, 2026-12-17, of `self.ensure_gitignore()`): the node
    channel `exit` (facing, the default, or top, left, right, bottom) names the side a node's lines leave at, as
    `entry` names where they come in. The control flow's steps take `entry = "top"` and `exit = "bottom"`;
    decisions keep facing exits (yes and no leave at the diamond's points), and so do raises and handlers. Reflow
    puts what follows a bottom exit into a top entry below that node's bottom, so a side step gets a row of its
    own and the path reads downward. A line still swings round a node when what it joins is behind a fixed side.
14. **The layout follows the presentation** (the owner, 2026-12-17: "the spacing and distance should update when
    node presentation states change"). When what is shown changes shape, the view settles again by itself. The
    triggers are a composite rule folding nodes, a rule set switched, a row opened or closed in a repeat form,
    text shown inside nodes and a node's form changing. Each automatic behaviour has four parts: a trigger, a
    rule in the core, a visible effect and a switch to turn it off.
    - **Reflow** (graphkit-core `arrange.reflow`, no Qt) lays out the presented graph, not the facts. Along an
      axis whose places the data gives (a measure with `unit`), places with no shown node collapse: the order is
      kept and no step is wider than one spacing. A tall node takes the height it needs and no more, and a row
      a full spacing below it keeps the normal gap. `room` is the switch: by default on for an arrangement with
      a `unit` axis, off for the rest, whose places are not the data's. Nodes that stay keep their order and
      glide to their new places (D62), so the reader keeps their place.
    - **Follow framing** (qt-graphkit) fits the view to the graph again after a reflow, so a smaller graph zooms
      in a little. It stops when the person takes the camera: a zoom or pan by hand sets
      `Situation.camera_taken` in the core. Any framing asked for (a fit, a frame, a walkthrough's or a tool's
      glide) clears it.
    - **"Follow changes"** in the View card turns both off (`Situation.follow`).
    - **Prior art:** Graphviz's rank compaction (dot closes empty ranks), and the "mental map" of dynamic
      graph drawing (Misue et al. 1995: a change should keep the relative positions people have learned).

**Not yet (named parts):** a model writing rules, or a matcher from CodeQL (after the deep dive); choosing an intent
automatically (the wisdom part); patterns beyond `guard` and `of-type` (trace-point tags and mirrored branches are the
repeat form's next tests); a live control flow of a function from codegraph (open with the owner); the Perspective
menu offering only the perspectives that fit the open graph. **Steering rules** (rules whose conclusion is a further
traversal) are parked: traversal is the walk's job (D35).

**Changed for everyone:** look rules were applied in file order, later over earlier; now specificity and layer come
first, and the file's order decides only between rules equal in both. Because a condition beats a type, the usual
way of writing (a type's rule first, narrower `where` or `tier` rules after it) looks as before: the journeys'
`components.toml` keeps its cards. A perspective looks different only where a broader rule came after a narrower
one that sets the same channel.

## D66. Revelation-renderer, first slice: code as spans, a change as moves, revealed beside the graph (provisional) — 2026-12-17

**Context.** D65's Fail fast proposes a change to the code as a unified diff in a plain pane. The owner wants the
code-change window in scope with more to it: actual code shown well, and animation and visualisation as tools
(the design capture, kept outside the repositories: its journal, posts 0-5). The owner's name for it is the
"Revelation-enhanced structured information Renderer", the **Revelation-renderer** for short; on 2026-12-17 they
asked for a first slice folded into the composite-rules branch before the merge.

**Decision.**
1. **Words** (the owner, 2026-12-17; glossary, "Revelation-renderer"): **span**, an addressable piece of code;
   **stable identity address**, a span is addressed by the id the graph uses for that block or statement, and line
   and character ranges are worked out when drawing because line numbers drift; **trail** (for now), a move drawn
   as a bracket in the margin, a dot at the origin and an arrow at the destination; **history / proposal** (for
   now), the tense of a view of a change.
2. **The core holds it all, with no Qt** (graphkit-core `revelation`): a function's source as spans (function,
   statement, line, token). A statement is addressed by its ast field path inside the function (`body-7`,
   `body-6-body-0-handlers-0`); the graph's flow blocks are keyed the same way (codegraph's basic blocks, by
   their first statement), so `span:body-7` is the code of the graph's node `body-7`: one fact. Addresses also
   name lines and characters (`span:<file>#L5-L11`, `span:<file>#L6:42-80`). A change is moves (which span,
   from where, to where); the state a renderer draws (lines in the tense's order, emphasis, visibility, the trail)
   is the core's, so the app, walkthroughs and agents drive the same thing.
3. **The scene, not node items.** qt-graphkit's `RevelationView` is a light graphics scene, one item per line, a
   monospace font and a gutter of line numbers; NodeGraphQt's node items are far too heavy for code. It paints the
   state and decides nothing.
4. **Pygments stands in** for token colours, behind a small seam (`revelation.colours`), until the library survey
   chooses (tree-sitter, LSP semantic tokens, TextMate grammars, libcst and others are named in the journal).
5. **The record is kept apart from the reveal** (the owner's post 0a): the unified diff stays the record, shown
   in its own tab; the moves are what the renderer reveals.
6. **The two tenses.** In a **proposal** the code is as it is: the trail's dot is at the span, its arrow at the gap
   it would go into. In **history** the code is as it is after the change: the dot marks where the span was, the
   arrow where it is. Switching glides: the moving lines slide, the lines between shift, the trail's ends follow
   their lines (600 ms). The direction of the trail is the move's in both; which end holds the code changes.
7. **Linked selection.** Selecting a block in the graph emphasises its code; clicking a line selects its block (or
   the box a composite rule made that holds it); clicking a row of a repeat box emphasises that row's blocks.
8. **One tool for all:** `reveal` (group `revelation`) emphasises spans by address, sets the tense and shows or
   hides the trail, for the app and for agents alike.

9. **Formatting for display only** (the owner, 2026-12-17: "vertically aligning the start of each parameter
   value"): a display formatter in the core (`revelation.display`, behind the same kind of seam as the colours)
   gives lines a drawn text and a column map. The first is "Align parameters", a preference on by default: in a
   run of parameter lines the annotations start in one column and the `= default` parts in another. The code,
   the spans' identities and the record are untouched; colours and emphasised characters move with their
   characters, which is why character ranges are worked out when drawing.

**Not yet (left for the design capture):** the library survey and the purposes listed before it; preference-based
formatting; boxes and breadcrumbs beyond the one trail; several moves at once; walkthroughs that point with
spans; character-level fades and moves; other languages; the VS Code side; the merge tools' and
`git diff --color-moved`'s prior art; whether "revelation" clashes with its use in the stack-and-meld draft.

## D67. The authoring graph: cards, snuggles and phantoms, pointing, focus changes, overview (provisional) — 2026-12-18

**Context.** D62 promoted the authoring-meld draft's layout and framing and left its cards, tabs and phantoms for
later. On 2026-12-18 the owner asked to promote the rest of the graph before moving on ("option 1"), with four
defaults of their own (a-d below) and each alternative kept as a per-person preference; the unfolding ladder is a
separate draft. The plan is the authoring-meld draft's promotion plan, kept outside the repositories; the draft stays as history and the
behaviour reference.

**Decision.**
1. **Words** (glossary, "Authoring a query"): **offered** and **chosen** (an offer before and after it is in the
   query), **offer set** (all the offers from the cursor), **rich node** (a node a rule makes rich; it is drawn as a
   rich card), **snuggle** (tabs set against a card's sides), **rim** (the outline round a card and its tabs),
   **port** (where an edge meets a rim), **tab**, **callout** (here: the bubble beside a pointed tab or phantom,
   tied by a cone), **focus change** and its **steps**, **held step**, **overview**.
2. **The query in the core, with no Qt** (graphkit-core `authoring`, its own import contract): the schema probe's
   schema (D35) as terrain (counts, steps and filters per label); a `Query` of variables and clauses with the offer
   set from the cursor, choosing (an optional choice is "if any"), moving the cursor, undo and start again; Cypher
   and one statement per clause written from it; noun phrases for variables ("f2: Functions that call f"), nested
   on request. The draft's naming of variables (first letter, then numbers) is kept. Written afresh; on the draft's
   recipes the Cypher is the same.
3. **Rich is a perspective channel** (`rich`, a boolean, D65's look rules): the default perspective makes the
   cursor rich and nothing else (**default c**). "Cursor + parent" and "cursor + parent + first child" are kept
   as example rule sets, offered as choices.
4. **Snuggles, sides and corners are core data** (`authoring.snuggle`): which kind of offer goes on which side,
   the corners (more, if any), how many tabs a side shows before "+n more", and the tab sizings. Outlines by kind
   (`authoring.looks`); D65's outline channel gained `slanted`.
5. **The scene, not node items** (D66's precedent): qt-graphkit's `AuthoringView` is a light graphics scene of
   cards, tabs, rims, ports, wires, phantoms and ghosts; NodeGraphQt's node items cannot snuggle tabs or end edges
   on a rim. It paints the core's state and decides nothing. The top three offers stand as phantoms in D62's room
   beside the cursor.
6. **Pointing** (**default b**): a pointed tab or phantom grows in place; a callout then stands beside it, tied by
   a cone, with the offer's statement and counts. The lens is the alternative choice.
7. **The focus change as named steps** (`authoring.focus_change`): Selected, Pictured, Laid out, Travel, Change look,
   Arrived, Edges and phantoms, View glides, Done, each with its motion and time, as a timeline the core works out.
   The default is move and change look, the view gliding along (**default a**); "move, then change look on
   arrival", "none (pop)" and "glide after arrival" are choices. Any step can be held and gone on from; the Focus
   change card shows the steps as they are reached.
8. **Hand pan stays with the person**: zooming or panning by hand takes the camera, as D65's follow framing; the
   next choice or move gives it back.
9. **Four MWidget cards** (**default d**, D63's spec-built cards): Options (bottom right: the choices, undo and
   start again), Tuning (bottom left: the times and sizes), Focus change (top right: the steps) and Overview (top
   left: the mini-map, small or large; click or drag pans). Each grows and shrinks, the person's last state is
   kept, and a switch in Options turns each of the other three off. The specs are the core's; the preferences live
   as the person's MWidget values, not in settings.
10. **In the app**: View, "Author a query on the schema" opens the authoring window over the schema (the source's
    if it is codegraph, else the cached probe); `examples/authoring/authoring.py` opens it on the draft's
    eight-variable query. The window's cards share the main window's MWidget store.

**Not yet:** the card editors (B8: choosing is by phantom, tab, the "+n more" list and the corner tabs; a rich
card shows its statement and counts where the draft had editors); rewind, step and play over a focus change (D5,
parked; holding a step is kept); placeholders and the other parked query parts (A3-A5); the sentence and Cypher
panes (written, not shown: the pattern-grammar brief's experiment); the corner forms (the unfolding draft, which
may later replace default d).

## D68. Unfolding cards, Tuning with the focus change folded in, quick notes and super-notes (provisional) — 2026-12-18

**Context.** The owner's unfolding draft (2026-12-18, kept outside the repositories with its promotion brief) asked
whether one *unfolding ladder* can serve every floating panel, and grew quick notes and super-notes on the way. On
2026-12-18 the owner asked to promote it on top of D67, with three gates: a) every nugget is past culling (each is
in production or listed below as staying behind), b) what is sliced off is listed, c) it can evolve without
disruption (Qt-free rules with tests in graphkit-core; each widget behind one entry point). The draft stays as
history and the behaviour reference; nothing was copied from it (ADR 0008), its tests were ported.

**Decision.**
1. **Words** (glossary, "Unfolding cards" and "Quick notes and super-notes"): **unfolding card**, **level** and
   **next level**, **road not taken**, **row cursor**, **grip** (pull, tear, land), **Revelation Pace**, **fine
   tuning**, **Node Transition Behaviors**, **try a move**; **quick note**, **offer** (of a note), **pick**,
   **bubble**, **super-notes**, **statement**, **point**, **command word**, **exception** (of a rule),
   **repeat-back**, **stripe**, **selection mark**. *Ladder*, *home* and *docks* stay draft words.
2. **The unfolding rules are core data** (graphkit-core `mwidget.unfolding`, no Qt): which widget an item gets
   (`widget_for`: a toggle is a checkbox; off/on/once segments; up to four choices radios; more a drop-down), our
   default first (`ordered`), the road not taken (`explain_other`), the row cursor's moves, the pace nudge (×0.8 /
   ×1.2 to 5 ms), sections and levels, the grip's pull and landing numbers, one card per corner (`send_to`), and a
   card's zoom, corner and level kept in the person's MWidget store (`Unfolded`). D63's `Item` gained `section`,
   `details`, `labels`, `needs`, `look` and `level`, read from YAML too.
3. **One card body, two ways** (qt-graphkit `widgets.unfolding`): `UnfoldingBody` draws any MWidget card the
   unfolding way (1.5× by default, the title a grip, − / + / × beside it, levels by dots); `CursorBody` adds the row
   cursor (only the row under the cursor is unfolded; Up/Down/Left/Right change it). `MWidgets.make_card` takes the
   body to use; D63's `SpecCard` is unchanged and still the default.
4. **The focus change folded into Tuning** (owner's nugget): D67's Focus change card is gone; Tuning holds the
   choices (Pointing shows, Rich nodes, Revelations, Nodes, Their look, The view, the Revelation Pace) and, at its
   next level, the steps (D67's `FocusSteps`), each step's share of the pace and the other waits and sizes. Pointing
   and Rich nodes moved from Options to Tuning. Options and Overview are unfolding cards; Tuning has the row cursor.
5. **One timing model** (`authoring.focus_change`): the times come from one Revelation Pace (default 600 ms) and
   each step's share of it (0-3×); **Revelations: disabled** puts everything in place at once; **The view**
   glides along, glides after arrival, or **stays put** (the draft's third choice, kept: the view neither moves nor
   zooms). A time given outright (a script, a test) still wins over the pace.
6. **Try a move** (`authoring.moves`, no Qt): Back, the focus now and Try a move ▶ sit on one row in Tuning's
   Revelation section (Alt+Left / Alt+Right). A move goes forward on the trail, else to the next variable not
   visited (children, then the parent), and is played on D67's `AuthoringView` as the person's Node Transition
   Behaviors say.
7. **Quick notes in the core** (graphkit-core `notes`, its own import contract: no Qt, no model, no talk): a
   `Note` with its context (what was being done, where, state, who, when, source and revision, trigger, the
   words as heard), the JSONL `Queue` the design loop reads (`graphkit-notes`, `--take ID...`), `amend` (a note
   changed from its bubble keeps its id and time), the rules that **offer** a note (`Reversal`: a choice set back
   within 5 s; `Failure`: an error) and the person's notes folder (`$GRAPHKIT_NOTES`, else under
   `$XDG_DATA_HOME/qt-graphkit-app/notes`). Speech is `talk.dictation` over the settings' `[hearing]` server;
   no address is in the code.
8. **Super-notes in the core** (`notes.statement`): a statement of points with a cursor, shaped by **command
   words** said or typed alone in a sentence (tab, untab, next point, go to start, go to end; caught before any
   cleaning); a sentence that only starts with one is kept as text and flagged, an **exception** the person
   settles and that is logged, so a kind that keeps coming can become a rule; checks before sending; undo by
   snapshots; numbering on sending. The owner's stripe (2026-12-18) is core behaviour too: `indent_many`,
   `outdent_many`, `delete_many`, `move_many` and `shift_many` act on several points at once, with tests.
9. **The widgets** (qt-graphkit `widgets.quicknote`, `widgets.supernotes`): `NoteCard` (opens Ready; Ctrl tapped
   alone turns the microphone on and off; Space saves with it on, Enter with it off; Shift+Enter a new line; no
   empty notes; **Pick** ⌖, on and blue, makes a click on a card's field attach it; tags behind ⋯; ⤢ grows it into
   super-notes), `Bubbles` (the notes said since the card opened; a click offers add to it, change it, delete it),
   `OfferToast`, and `SuperPanels` (the statement with the **stripe** at its left: per row a **selection mark**,
   outdent and indent; Shift marks a range; the buttons, Delete, Alt+Up/Down and a drag act on all marked rows;
   a click on a point edits it in place; Ctrl + / − / 0 size the type, kept; Ctrl+Z / Ctrl+Shift+Z; Send checks
   first, then sends once to the queue and the clipboard; the repeat-back takes room only once it is written).
10. **One entry point in the app**: **Quick note** (Ctrl+Alt+N) in the View menu, on the bottom bar and on the
    Quick notes card (top right, an unfolding card: offers on, listen at once off, clean off). An error inside the
    app or a choice set back at once offers a note at the top. A super-notes statement goes to the queue as one
    note tagged `super`.
11. **Cleaning is optional and off** (`talk.cleaning`): S1-mini by Superwhisper runs only when the person sets a
    `[cleaner]` url in the settings and turns "Clean spoken words (S1-mini by Superwhisper)" on; the words as heard
    are always kept beside the cleaned ones. Off by default until its licence terms are reviewed.

**Deviations from the draft, with reasons.**
- The Revelation Pace defaults to 600 ms (D67's slowest step was 800); shares of the pace replace D67's per-step
  millisecond sliders, which stay only as times a script may give outright. One timing model, as the brief asked.
- "Glides after arrival" waits for the fade-in, as D67 had it; the draft's own phase list was not ported, since
  D67's named steps already carry the same moments.
- D67's choice names changed: the view "glides along", "glides after arrival", "stays put".
- Moves are played on the authoring view's query, not on a slice of a code graph and not on the main graph view:
  the draft's slice reader, its Neo4j access and its cache stay behind (below); D67's view already plays a focus
  change through named steps.
- A card never shrinks while open (it keeps the biggest size it reached) in place of the draft's measuring of
  every variant on every rebuild; the bounce on tearing and the speeding draw-in on landing were dropped (a torn
  card lands at once).
- Landing may choose any of the four corners (the draft had three); colours follow the window's palette plus the
  amber accent, so the cards follow the app's theme.
- Deleting the point under the cursor keeps the cursor on the point before (or on its own point when it is not
  deleted); indenting does not change the next point's depth (it follows the cursor's point).
- Alt+Up/Down on several marked rows moves them as one block (their first one place up or down), not each by one.
- Quick note's shortcut is **Ctrl+Alt+N**: Ctrl+Shift+N is the app's Presenter's window.
- The draft's window-wide picking overlay is the host's job: the app picks fields of unfolding cards only (the
  main graph's nodes go with a note as the selection, as before).
- Speech and the cleaner are read from the settings; the draft named its servers in code.

**Stays behind** (gate b): the draft's stand-in scene, its Neo4j slice reader and slice cache; the offscreen
picture harness (`--shots`); the hand-written repeat-back file as the long-term route (it stays the file the panel
reads; an MCP route is later); S1-mini on by default; of Speak & Listen's own ladder, the settings page inside
the window, the launch row, "send the others to the corners" from it and hover-near peeking (its unfolding is
built: below); the 320 ms glide of a card unfolding from its chip; quick notes in the authoring window (they
are the main window's for now).

**Settled by the owner (2026-12-19):** when Speak & Listen and the Overview overlap at 1.5×, the panel desk decides
(D69's attention rule: the covered card goes low and comes back on hover; no rule of its own); "stays put" is kept;
the pace's default stays 600 ms; the main graph view does not play moves yet (looked at again with the scriptlets
that exercise the panels); Speak & Listen unfolds the same way as the other cards - built
(2026-12-19): the talk panel, given its spec by `MWidgets.card`, is drawn at 1.5× with its own kept size, its title a
grip that grows and shrinks it but never tears it free (the spec's `tears: false`: it is home), − / + / × and its
level in dots; at its **low level** (1, core `unfolding.drawn_as` for items with the `line` look) each line shows only
its state, open (2) the lines have their buttons, at its next level (3) Voice, the trigger word and Pin; a guide
pointing at something folded away unfolds it that far without keeping the level; × hides it as the View menu's
Talk panel does. Without a spec (other hosts) it is drawn whole, as before.

**Gates.** a) every nugget of the draft's card is in production or listed above; b) the list above; c) the rules
are graphkit-core's with tests (`test_notes.py`, `test_unfolding.py`, `test_authoring.py`), the widgets are
qt-graphkit's with offscreen checks of the draft's pictured stages (`test_unfolding_card.py`,
`test_quick_notes.py`, `test_authoring_view.py`), and each widget is behind one entry point: the authoring window's
cards (View, "Author a query on the schema") and Quick note (View menu, bottom bar, Quick notes card).

**Changed 2026-12-20: Item.needs renamed only_when.** A spec item's condition (the `(key, choice)` pairs while
which it applies, else it is greyed) is `only_when`, in YAML too, freeing the word "needs" for what an item requires
of the metadata (the owner's ruling). The old YAML key `needs` is still read as `only_when`.

## D69. MPanels: the window's panels on one desk, promoted from the whiteboard draft (provisional) — 2026-12-18

**Context.** The whiteboard draft (Sentences & Cypher over a read-only capture) grew "floaties": panels that dock,
float and shrink, with folding sections that tear out and dock inside other panels, then attention and tones, a
desk that zooms and pans, and the touch-ups (design values, type scale, depth, hover and focus). The owner, on
2026-12-18: "This is getting really close. I think we are ready to do the promotion into a branch and then another
review in the morning before the merge." They chose main as the base (apart from the unmerged D67/D68 work) and
the scope "Framework + all panels": every panel of the app moves onto the desk. Promoted from the draft as it
stood at its commit b1deb51 and before; rewritten, not copied (ADR 0008), with the draft's checks as acceptance
tests.

**Decision.**
1. **The model is the core's, with no Qt** (graphkit-core `mwidget.desk`): a `Desk` of surfaces and sections.
   A surface's **placement** (docked, floating, shrunk) is a setting beside the MWidget states, not one of them.
   Areas: left, centre, right, bottom (the bottom spans the width, the sides stand above it, the centre between;
   a hidden surface gives up its room; a registered surface whose sections are all away hides until one comes
   home). Sections fold, tear out, go beside or below in another surface, go home (they travel as items do,
   `Layout.away`); `standard` puts everything back. Every change is one logged op that replays; per-surface
   options (text size) and per-section preferences; `to_json` / `restore` keep the layout (never a guide's step).
2. **Attention in three layers** (the person's choice over a guide's step, `guide_focus {surfaces, active}` and
   `guide_clear`, over the rule: mostly covered by the front floating surface is low). **Tones** follow it (the
   owner: light for the focus panel(s), medium for the active ones): low dark, medium medium, high light;
   `TONE_LOW_OPACITY` 0.8 fades a low one. Tone *one* keeps every panel in the desk's scheme.
3. **The desk view:** zoom 20% to 200%, pan, fit, a view op; kept with the layout, reset by `standard` (the owner:
   "zoom out pan around and reposition panels then zoom back in and scroll as needed ... I want to hold onto that
   with a high bias").
4. **Design values** (`mwidget.design`, on the palette): dark / medium / light schemes, radius, spacing,
   elevation, a type scale, motion, densities (comfortable, compact), family accents, the tones, and the style
   sheets (chrome, content, app). Look ops: density, motion, scheme, tone; subject (emphasis).
5. **Agents use the same ops** (`mwidget.tools`, group `layout`): `layout_state` and `layout_op`. The app lists
   them among its editor-link tools, so the MCP bridge routes them with no change of its own; the guide's named
   targets include every panel and its options button (`desk.<id>`, `desk.<id>.options`, `desk.zoom`), so a
   guide can point while it focuses, zooms and fits.
6. **The Qt host knows no app** (qt-graphkit `widgets.mpanels`): `MPanels` draws a `Desk` (bars with ⋯ ◱ ⇱ ×,
   section headers with ▾ ⇗ ⌂, scrolling columns, drop marks, area edges, grips; a fade or a shadow per panel;
   a style sheet per panel in its tone). Ctrl+wheel on the empty desk and Ctrl+Shift+wheel anywhere zoom (Ctrl+
   wheel alone stays with the widget under it: the graph keeps its own zoom); the wheel or a drag on the empty desk
   pans; a double-click there fits; text catches up a moment after the wheel stops; not at 100%, the home area is
   outlined. Surfaces can be added one by one, a kept layout restored, and each has a dock-like handle (show,
   hide, raise, title) for hosts leaving `QDockWidget`. A floating panel takes part in MakeRoom (D43) as a card
   does, and MakeRoom's strips hold a panel out of sight without hiding it in the model. The ⋯ menu: text size,
   the panel's own options, then Attention. Of D46's accordion only the fold glyphs are reused (the Accordion is a
   pick-list widget, not a container).
7. **The app is one desk** (qt-graphkit-app): the graph in the centre (drawn plain: no effect over its view),
   work items on the left, Lenses, Review and the Revelation-renderer on the right, the Cypher viewer, the chat,
   the job builder and the console along the bottom. The panel buttons over the graph (D28) show and hide them,
   floating by default or docked as last chosen. A Layout menu (standard, Make room, zoom, density, motion,
   scheme, tone, the panels), − 100% + Fit all in the bottom bar, Ctrl+Shift+− / + / 0 / 9. The appearance
   setting's light and dark pick the desk's scheme. Panel text (Settings, 140% by default) sets the desk's text
   size, so the whiteboard's doubling is not needed. The layout is kept between runs; panels start shown or
   hidden as before.

**Sliced off:** the whiteboard itself (capture, board, the pattern language) stays a draft.

**Not yet (deferred, noted with the owner's touch-up picks):** icons for the bar buttons (touch-up 5) and the
table and list touches (6); the talk panel and the View card stay overlays of the graph (not surfaces); the chat
is a panel beside the Cypher viewer rather than a tab behind it; the area sizes, `COVERED` and the default text
size are guesses to try.

**Changed 2026-12-19: the boundary between intent and presentation** (the owner's morning talk; agreed fixes 1-4).
1. The desk's `look` holds intent only (density, motion); scheme and tone moved to `Desk.theme`, which the desk keeps and logs but its rules never read. A layout kept before keeps its scheme and tone.
2. `Desk.intent(id)` gives what is meant for a surface in closed words (placement, area, attention, folds, family, font, density, motion), and `design.tone` / `design.opacity` take the theme.
3. `Desk.emphasis(item, related)` gives an item's emphasis state (subject, related, faded, plain); `design.EMPHASIS_ROLE` / `emphasis_colour` draw it.
4. An import contract keeps the intent modules (desk, layout, state, spec, tools, unfolding) from importing `design` or the palette, and a test finds no colour spelt in them.

**Changed 2026-12-20: a styling ratchet, and the hottest widgets on design's tokens** (the owner's pick: ratchet and move).
1. Ratchet: `tests/test_styling_ratchet.py` counts the hard-coded colours, px sizes, margins and radii in `src/qt_graphkit`, per file and kind, as the night run's styling hook counts them (`graphkit_core.mwidget.hard_coded`), and fails when any count rises above `tests/styling_baseline.json`; a fall passes with a warning to lower the baseline (`uv run python tests/test_styling_ratchet.py`).
2. Design gained corner radii by kind (`RADII`: tiny 3, small 4, medium 6, large 8, xlarge 10, pill; `radius(kind, zoom)`), border widths (`BORDER`), `rgba()` / `rgba_of()` for colours with alpha, and the signal roles mark (amber), on-mark, info (blue), ok (green) and error (red) in every scheme. The intent modules still import neither design nor the palette.
3. Moved onto the tokens (dark scheme, where a widget knows no other): `widgets/backstage.py`, `widgets/quicknote.py`, `widgets/unfolding.py`, `view/authoring.py`, `widgets/authoring.py`, `widgets/supernotes.py`. The look moved to the nearest token: Nord-toned neutrals, one amber (#e0a43a) for the marks, spacing on the 4 px scale. The authoring cards' hand-tuned looks (`STRONG`, `SOFT`) stay as they are; overlays and the talk panel are not moved yet.

**Changed 2026-12-20, round 2: the rest of the widgets, the cards' looks as data, counting by value.**
1. Moved onto the tokens: `widgets/talk.py`, `widgets/overlays.py`, `widgets/mpanels.py`, `view/repeat.py`, `view/items.py`, `widgets/revelation.py`, `widgets/color_wheel.py` (its chrome only: the swatches' colours are the palette's, the content), and the agent's colour in `widgets/guide.py`, `widgets/cues.py`, `widgets/marks.py`, `widgets/capture.py`. Design gained the agent's roles `agent` (it talks and points, #ff9f1c), `hearing` (an open microphone, #e5484d) and `working` (it thinks, #4c9be8), and `selected` (the graph's selection yellow, #fecf2a), in every scheme.
2. The authoring cards' hand-tuned looks (`STRONG`, `SOFT`) are design data in graphkit-core (`mwidget.card_looks`: `CardLook`, `CARD_LOOKS`), read by `view/authoring.py`; the look is unchanged.
3. `hard_coded` counts **real values**: a colour is `#` and 3, 4, 6 or 8 hex digits, not in a name or a selector (`QFrame#mpanel`, `#add {`, `#add-channel`); margins and radii count only a non-zero literal (not a token, not zero). The night hook's own patterns are kept as `--method hook`; the hook itself is unchanged for now (the owner: leave tonight's run as is) and can follow later. The baseline was rewritten by value.
4. Visible changes, small: corners on the radius scale (7 -> 6 or 8, 5 -> 4, 11 -> 12), paddings and spacing on the 4 px scale, the repeat form's raise red and amber from design (#e5484d, #e0a43a), the colour wheel's chrome and the gutter numbers in Nord tones. Each commit lists its own.

## D70. Arrangements: one layered graph flat, melded or as a stack of planes in space, which can be switched off (provisional) — 2026-12-19

**Context.** Four 3D drafts (stack-and-meld, layers-in-space, focus-stage, layer-walk; 2026-12-14/15, kept outside
the repositories with their promotion plan) tried showing the layers a thing comes from (presentation, return
type, query, schema, lineage) as planes in space, flat, and two at once. Weighed on 2026-12-19 for added
complexity against wider presentation options, for interfaces that fit our strategies (ADR 0006, the painter
boundary for a later move into FreeCAD) and for the dependencies they burden or relieve, half of their value
turned out not to be 3D at all. The owner: "Go with your suggestions or all the 2D value capture moved forward and
my acknowledgement of the constraints moving forward. My motivation here is to retain the key-ability within our
development tooling to show multiplanar views of graph data throwing different aspects up as a powerful way for
human insight to reveal itself... look at something this way, then that way, realize you're misunderstanding
something, change how it's aligned, look again... In time as our panel of 2D revelations grow in sophistication the
3D use-cases may narrow to zero. ... I just want to promote the basic options into the platform with architectural
consideration that we wish to retain the option to disable them in the future."

**Decision.**
1. **Words** (provisional; glossary, "Arrangements"): an **arrangement** in the D70 sense is how a layered graph is
   laid out and drawn: **flat** (one layer), **meld** (two layers in one flat view, **stacked** or **woven**) and
   **stack** (each layer on a plane in space). The **painter contract** is what a stack's painter may be asked.
   "Arrangement" already means D25's binding of dimensions to axes: the clash is open for the owner (below).
2. **The rules are core data** (graphkit-core `arrangement`, no Qt, its own import contract): a **layered graph**
   (elements on layers, links from what is derived to its source; any graph whose nodes say their layer can be
   arranged); **one set of places** for every arrangement, each element over the mean of what it is derived from,
   rows folding after seven; melds; moves made in a flat view **carried back** to every arrangement; a node's
   **own lines** through every layer; what is not shown **counted** ("+14 more"); the **kind of step decides the
   move** (same kind slides, another turns) and the way back; and `Arranger`, the state with a log of who asked for
   each change.
3. **Picking is the core's.** A stack's camera (`StackCamera`) and "which point of which plane is under the mouse"
   are plain Python, so any painter (OpenGL now, Coin inside FreeCAD later) answers the same and tests need no
   window. The painter contract (`arrangement.painter`): a picture per plane, rows of lines, planes shown or not,
   the camera.
4. **Flat and meld are ordinary graph views.** qt-graphkit's `ArrangedView` shows them in a `GraphWidget` at the
   arrangement's places (through a host placer), with the links as edges; one box size for every element, measured
   from the largest drawn, so places never overlap. The words of an element are told in the title line when it is
   chosen. Views change at once (no fades) so an arrangement switches whole.
5. **Planes in space behind one door.** Everything that knows OpenGL is in `qt_graphkit.planes` (the painter and
   usable planes), with its own Qt import point (`_qt_gl`); `ArrangedView` reaches it through `importlib` only, and
   import contracts forbid any other route and forbid the planes to import widgets. A plane holds a hidden view of
   its layer; `GraphWidget` gained the public hooks for that (a picture without the grid, the node under a point,
   mouse and keys delivered as if on screen, centres, sizes, edges faded), so no method is replaced at run time.
   numpy is the `planes` extra.
6. **Switching it off.** The settings' `arrangements_space` (default on) and a painter's presence decide whether a
   stack is offered (`available`); asking for one that is not gives a flat view with the same places and a reason
   to show. With OpenGL or numpy missing, everything else works (a test runs with OpenGL blocked). Removing planes
   in space later is deleting `planes/`.
7. **Agents ask the same way** (graphkit-core `arrangement.tools`, group `arrangement`): `describe_arrangement`,
   `set_arrangement`, `choose_element`; each change is logged as the model's.

**Stays behind** (gate b): the focus room and the layer walk as ways of navigating (bearings over many steps
untested); pencil and ink (to the showing-state draft and the Approved writes milestone); the drafts' own Neo4j
readers and lineage queries (live layered graphs from a source are a later step; the example reads a fixture
exported once); a Coin painter inside FreeCAD; a 2.5D painter (planes by Qt's projective transforms, untried);
right-click menus and hover on a plane; thousands of nodes; the camera kept inside a room; the drafts' temporary
words "revelation" and "3dsp".

**Accepted by the owner (2026-12-19), after trying it:** the planar view and the pivot into and out of it are a keeper: dragging is kept across the arrangements (some tweaking may remain), and going into and out of the stack shows how things do and don't line up, and where new ideas could be tried. The focus room's planes meeting at a corner (one plane per kind of node) did not make this cut; it may be tried again someday, and stays a draft.

**Open, for the owner:** the word "arrangement" clashes with D25's; "layer" here is a layer of the layer stack
(presentation, query, schema...), near D34's software layer; whether the stack or a flat view opens first (the
stack does, as in the drafts).

**Gates.** a) four drafts tried and pictured, the owner keeps multiplanar views as a lasting ability; b) the list
above; c) the rules are graphkit-core's with tests (`test_arrangement.py`: places, melds, moves carried back, own
lines, counts, steps, the switch, picking, the tools), the views qt-graphkit's with offscreen checks
(`test_arrangement_view.py`: places, moves, own lines, counts, the switch, OpenGL blocked, a click on a plane, keys,
lines, the painter drawing), and one entry point each: the app's View > Arrangement and the arrangement tools.

## D71. A lens of one group: the working-graph engine's groupings as lenses (provisional) — 2026-12-21

**Context.** D26 gave lenses two kinds of definition: a named query and a results collection (model tags, reviewed).
The lenses brief (cadcam-kg) asks for one real lens walked through for someone who does not know FreeCAD. The only real
lens so far, DAG mutators, rests on model tags with two verdicts. The working-graph engine (graphkit-core
`graphkit_core.working`, second slice) now groups a module's files from facts, by links and by shared commits, and keeps
a grouping as a **candidate lens**: its rule, settings and revision, rebuilt from the facts and saying when it is stale.
For PartDesign the grouping by links shows feature families across the App and Gui folders. The owner chose a lens of one
such group for the walkthrough (2026-12-21).

**Decision.**
1. **A third kind, `[grouping]`.** A lens file may name one group of a candidate lens: `candidate` (the candidate lens's
   YAML, beside the lens file in `lenses/` or a path), and either `holding` (a unit or file the group holds) or `group`
   (its number, 1 the largest). `holding` keeps its meaning when a rebuild renumbers the groups.
2. **Members as saved.** The members are the group's files as the candidate lens kept them when it was made, so a lens
   resolves without the facts or the clustering library. Working the grouping out again stays the candidate lens's
   (`rebuild`), which says whether it is stale and how much still holds.
3. **Keys.** `key` (default `"{id}"`) turns the engine's member ids into the source's uids, e.g. `"freecad:{id}"` for
   codegraph, so graphkit stays source-agnostic.
4. **Said as what it is.** A grouping lens's membership says which group of how many, its size, its most linked units,
   the revision it was worked out at and how firm it is across seeds, and that it is a way of looking, not a fact
   (`Membership.about`, and `read_lens` for agents).
5. **Combining** is unchanged (D26: intersection or union by uid). Lenses of different node types (files and functions)
   meet only through containment, which is not done yet.
6. **Review.** A grouping lens has no verdicts of its own yet; the walkthrough's judgement is the person's (does the
   group make sense to someone who does not know FreeCAD?).

**Where it lives.** `graphkit_core.lens.format` (the kind, `members`, `candidate_for`) and
`graphkit_core.working.candidate` (each unit's files, the stability and the most linked units kept with the candidate).
The app needs no change: its lens picker, highlight and Show in view work on uids.

## D72. The controls stand along the bottom of the window, in an order that is data (provisional) — 2026-12-24

**Context.** The systemic controls (the View card, the message bubble, the talk panel, Quick notes, the capture line,
the guide's marker...) were made at different times. Each placed itself, by its own rule, in its own look: the View
card's label covered the message bubble, the talk panel's body covered the bottom bar, one card opened as the pointer
passed and another only by a click. The trial of the First perspective was hindered by such flaws. The owner chose
(2026-12-24) to sweep through all of them, rebuild them the current way, and anchor them **from the bottom of the
window**, with defaults that are data; first the rebuilding, with little weight on the order from left to right, then
the order together, then the last changes while trying it on real work.

**Decision.**
1. **One rule places them all**: graphkit-core `mwidget.bottom.arrange` (no Qt). Labels and messages rest side by side
   on one line; open bodies stand above what rests under them, over their own label, and grow towards their zone's
   side; one that would cover another is set beside it, else above it.
2. **The order is a file of the host's** (the app's `bottom.yaml`): three zones, each read left to right. For now:
   left the view, centre the work, right the person and the assistant.
3. **`widgets.Bottom`** is the Qt side, one per window: a control asks it where it stands and the others are moved to
   fit. A control the order does not list places itself as before, so the controls come over one at a time and other
   hosts change nothing. One the person dragged elsewhere stays there.
4. **They open when asked** (a click on the label, a key, a guide), as the talk panel does since 2026-12-21, not as the
   pointer passes (`mwidget.ASKED`).
5. **One look at rest** (`overlays.label_sheet`), from design's values. The message bubble keeps its text sizes.
6. **The message bubble's room is the graph's view.** The line is as high as that room needs, also while there is no
   message, so nothing moves as messages come and go.
7. **The talk panel's label stays in the status bar**; its body stands above the bar.

**The pilot** is the View card (now an `UnfoldingBody`, D68), the message bubble and the talk panel. Two faults of the
unfolding body came to light and are mended: a toggle that stands for a host's action now changes and follows that
action, and a part lent by the host outlives a redraw. A part may show its item's label (`look: named`).

**Open, for the owner:** the order; whether a label may cover the lower edge of a panel docked at the left (it does, as
before); which items of the main menu join the bottom bar.

## D73. The bottom bar is where the controls rest; their cards open above it (provisional) — 2026-12-24

**Context.** The owner tried D72's pilot the same day: the View card's refreshed look is the standard, but a line of
labels over the graph beside a bar with buttons is one row too many. A "Talk panel" button showed a chip that opened
the panel; Quick notes had a card at the top right and a note at the bottom left; the count of nodes stood in a bubble
of its own. The owner asked to fold them into the bar, and agreed to fold View in too.

**Decision.**
1. **A card's label may be an item of a bar** (`MWidgets.seat`): it looks like a button there, a click opens the card
   above it, a second click rests it. The person moves, renames or hides it as any item of that bar. D72's rule still
   places what opens; its line of labels stays for hosts without a bar.
2. **The talk panel has one item**, its label ("Speaking on · Listening off"), in place of a button and a chip. Its ×
   rests it; the View menu takes it out of the bar.
3. **The messages of the graph's view stand at the far left of the status bar** (`GraphWidget.seat_status`): the count
   of nodes shown at rest, another message for ten seconds, or for as long as something is going on. The bar's own
   messages take the same place. They leave with the graph when something else has the stage.
4. **Quick notes is one thing**: its button opens the note, ready for typing; its options are behind the note's ⋯ with
   the tags and the context. A second click closes a note with nothing in it, never one with words in it.
5. **One look for the cards**: the text size (`unfolding.CARD_PT`), title row (level, ⋯, Pin, − + ×), band and frame
   are the same on the View card, the talk panel and, where they apply, the note. The talk panel's text therefore no
   longer follows the panels' text size; its grip zooms it, as every card.
6. **Where the window is narrow a label shortens** ("Talk ●○") and no button is dropped (the app's `BarFit`).

**Given up:** the Quick notes card at the top right, and picking one of its options as what a note is about.

## D74. The order of the bottom bar, and its switches (provisional) — 2026-12-24

**Context.** The owner tried D73 the same day and gave the order. The count of nodes is not important enough for a
place; "Speaking on · Listening off" should be switches, and Quick note was still in an older look.

**Decision.**
1. **From the left: the talk panel's switches, Quick note, messages; at the right: View, Console, the desk's zoom.**
   The order is data (the app's `bottom-bar.yaml`).
2. **Each word is a switch** (`receding.Switches`): on is the word alone, bold and green ("Speaking"); on but not able to
   is bold in the waiting colour; off is plain ("Speech off"). A click on the word switches it, ⋯ opens the talk panel's
   card. One rounded box is around them (the owner, after trying it). The card always opens above them: where it was
   dragged lasts until it rests, and is no longer kept between runs. Selecting shows only while it is on. A word keeps its width, so nothing beside it moves.
3. **One place for messages** (`MessageBubble.sit_in`): the view's own, for ten seconds or as long as something is going
   on, and the bar's (`showMessage`), which go first. The count of nodes is kept as `text()` but not said. The place is
   the window's, so it stays when something else has the stage.
4. **The quick note has the look of the cards**: flat buttons in the title row, bands over its groups, plain buttons. In
   a low window what is behind ⋯ scrolls, so Save stays in sight.
5. **A card opens lined up with its button**, as a menu does: left edges in the left zone, right edges in the right.
6. **In a narrow window** the off words lose their "off" (`Receding.shorten`); a message keeps a little room.

**Changes D73:** 2 (one label for the talk panel), 3 (the count at the far left) and 6 ("Talk ●○").

**Open, for the owner:** which items of the main menu join the bar.

## D75. Layout is a card beside View, in one box with the desk's zoom (provisional) — 2026-12-24

**Context.** The owner wanted the Layout menu folded into the bottom bar. None of its ten entries was in the View card;
four (the desk's zoom) were in the bar already.

**Options.** (a) Everything in the View card, in bands. (b) A card of its own beside View. The owner chose (b): View is
how the graph is shown, Layout is how the panels stand, and the View card keeps its size.

**Decision.**
1. **One box holds View, Layout and the desk's zoom, in that order**: the zoom acts on the panels, as Layout does. An
   item of a bar may name a `group`; neighbours of one group share a box (`overlays.box_sheet`, as the switches').
2. **The Layout card** has Standard layout and Make room (Panels), Density, Motion, Scheme and Tone (Look). The zoom is
   not repeated there; its keys are as before. The Layout menu is gone.
3. **A choice may be the host's** (`MWidgets.offer_choice`): the card shows and changes the desk's own value and keeps
   none, so it is right whoever changed it (`refresh`). `look: named` draws a choice on one line, its label before it.
4. **Names:** what acts on the graph says so: "Fit graph" and "Arrange graph" (the card and the View menu). "Fit all"
   is the panels'.
5. **Console leaves the bar for now** (hidden there, for the person to bring back): its button is over the graph.

## D76. The View menu goes: its cards have its entries, Windows keeps the rest (provisional) — 2026-12-24

**Context.** 12 of the View menu's 22 entries were in the bottom bar, its cards or the buttons over the graph already.

**Decision.**
1. **The View card has two bands**: Graph (rule set, text inside, follow, fit, arrange, hide all text) and Selected nodes
   (Expand, Hide, Show text).
2. **The Layout card has Show panels**: a drop-down with every panel, ticked while it shows.
3. **The menu is now Windows**: authoring, Backstage, the presenter's window, Preview, Arrangement - what opens now and
   then.
4. **A command needs no menu for its key** (the app's `_command`): every key works as before.
5. **"Talk panel" as an entry is gone**: its label is an item of the bar, left out or brought back there as any item.
   Whether it shows is no longer kept apart from that.

**Ruled out:** a Listen button in the talk panel. It turns Listening on or off, as the word in the bar does; the word's
tip says the key.

## D77. The Perspective menu goes into the View card, and Save keeps the nodes too (provisional) — 2026-12-24

**Context.** Saving was at the bottom of a menu, greyed with no perspective in use, and kept only the look: a view found
by expanding and hiding could not be opened again. The owner: keep both the look and which nodes are shown.

**Decision.**
1. **A Perspective band at the top of the View card**: a drop-down (Plain look, the saved ones, Open file...), Save and
   Step back; behind the card's + the viewpoint and the turns. It stands above "Show:", which picks a rule set within
   the perspective. No item of its own in the bar: a small window has no room for one.
2. **Save works whenever something is shown** (`gk.save(..., nodes=True)`). With no perspective in use it makes one that
   only says which nodes; that draws as the plain look (`Perspective.plain`).
3. **A selection may be nodes**: `nodes` and the `source` they were kept from, beside a query or lenses. While what is
   shown is just what the perspective's own query or lenses brought, that is kept instead, so new nodes come too.
4. **Nodes gone from the source are counted and said; with none of them there, what is shown stays.** Sources answer
   `known(ids)`, in Neo4j with one query per node type.
5. **The rule set chosen is kept** (`chosen`), and shown again once the nodes are there.
6. **One dialog** asks for name and tags and says what is kept; its button says Replace when the name is taken.
7. **Forward has no button** (the line of stages goes there); every key works as before.

**Not kept:** places moved by hand, opened texts, and nodes a query computed (they are in no database). The dialog says so.

**Unchanged:** a model's `save_perspective` keeps the look and the perspective's own selection.

**Afterwards, the same day:** on a dark desktop with the app set to light, the bar's words were white on white. A host that
draws a bar's ground gives what stands in it its colours too (`MWidgetBar.set_colours`).

## D78. The Explorer: repositories, one card open, and a chat that follows — 2026-12-24

**Context.** The owner works in several repositories at once and tried two rounds of a mock.

**Decision.**
1. **One list of repositories and plain folders, one card open.** Its repository is the active one. The order is the owner's.
2. **The core decides, the host carries out.** `graphkit_core.explorer` holds state, rules, texts and the command lines, without
   threads or a clock. The app runs git on threads; the widgets draw a view and say what was clicked.
3. **Git is the `git` command, and never waits for a password.** Nothing forces, discards, stashes, rebases or skips a hook.
   Fetch is never automatic. A push sends exactly the commit that was shown.
4. **The chat follows on the next message**, with a new conversation. A running reply keeps its repository. The policy is one
   module, `follow.py`. The graph, the work items and the perspective do not follow.
5. **Agents may read, and after approval stage, commit and switch.** They have no tool to push, fetch, pull or change the list.
   Ignored files and files named like secrets are not read.
6. **Differences have their own panel** and look as in Review. The graph is never replaced.
7. **Repositories have their own colours**, never a panel family's.

**Left out on purpose:** discard, force push, merge, rebase, stash, deleting branches, resolving conflicts, amending.

**Open, for the owner:** a review of how the chat follows, right after the merge.

## D79. One style for all surfaces: quiet surroundings, raised buttons, strong and soft labels — 2026-12-24

**Context.** Colours came from three places (the design table, the desktop's palette, a fixed dark scheme), so cards and panels did not
match, and amber meant several things. The owner compared pictures of our window with products known for a clean look (Linear, JetBrains
Islands, Qt Creator) and chose from mock-ups.

**Decision.** `docs/style-guide.md` is the rule for every surface around the graph. In short:
1. **Dark is the main look**, light is kept in step; all colours from `design.COLOURS`, warm gray.
2. **Blue means chosen, amber means "look here"**, each only that.
3. **What can be pressed looks raised.** Chosen and not available are flat. The owner preferred today's raised buttons to the flat ones
   of the first mock-up.
4. **Labels are bold with a quiet fact after them**, and what belongs to them is stepped in, as in the Explorer (D78).
5. **Title bars are plain** with a coloured mark. This replaces the tinted bars of 2026-12-19 ("never plain grey").
6. **All panels have the same shade.** This replaces the tones that follow attention as the usual look (D69, point 2).

**Unchanged:** the graph, its nodes and its colours.

**Applied** on the `one-style` branch (qt-graphkit-app `docs/briefs/2026-12-24-one-style-and-last-menus.md`).

## D80. Questions wait on a card; a panel says it has news; a problem stays — 2026-12-24

**Context.** A question from a chat or an editor stopped the whole app with a dialog, and several could stack up. A message passed by in the
bar whether it mattered or not. Brief: qt-graphkit-app `docs/briefs/2026-12-24-approvals-and-messages.md`.

**Decision.**
1. **Questions wait** in one card at the bottom right (`ApprovalCard`). It says who asks, what in one sentence, and names each button for
   what it does. Nothing takes the focus; the graph stays usable. Resting, it is one item in the bottom bar.
2. **The words and the queue are graphkit-core's** (`tools.Words`, `approvals.Approvals`). A request from an editor lapses after ten
   minutes. Only a tool that must answer at once on the window's own thread still refuses instead of waiting.
3. **A panel button carries a mark**: news, or a question waiting. Its tool tip says why.
4. **Messages have a kind.** A report leaves by itself; a problem stays until it is dismissed, or the same action succeeds.
5. **No Yes / No / OK** on the app's own dialogs: `ask(parent, title, question, yes, no)`.

## D81. The Explorer holds Perspectives and Work items; four menus are left — 2026-12-24

**Context.** With the Explorer in place (D78), the owner wanted saved perspectives at its bottom, and the work items too as VS Code shows them.

**Decision.**
1. **Two sections stand still under the repositories** (`ExplorerPanel.foot`). Folded, each is one line with one fact. Open, they take what
   they need, up to six tenths of the panel, and scroll by themselves.
2. **The rows are graphkit-core's** (`projection.sections`), made from the projections VS Code draws.
3. **They follow the open source, not the active repository**, so the title line says whose they are.
4. **On a work item the arrow unfolds and the line opens it** in the Work items panel (`Row.fold`). Folders do both with either.
5. **The View card loses its Perspective section** (D77). Step back, viewpoint and turns are under Graph; Open in editor is under Selected
   nodes.
6. **Menus left:** Source, Windows, Query, Journey. The Chat menu is in the Chat panel's ⋯; Settings, Agent writes and Editor link are in
   Windows. Every key works as before.
7. **The Explorer is open at the start**, wide enough for its title lines.

## D82. Two menus are left; Settings under ⋯; Journey and Frontiers in the Explorer — 2026-12-25

**Context.** The last round of bringing the older controls together (D73 to D81). The owner went through the remaining menus: Windows
held things of four kinds, and Journey belonged beside the perspectives.

**Decision.**
1. **The menu bar keeps Source and Query** for now. Later the developer of a Chart chooses what it shows.
2. **Settings is a card under ⋯** at the right end of the menu bar (`MWidgets.seat(..., sign="⋯")`). Its switches act at once; *All
   settings...* opens the window for the rest, which moves here bit by bit. Editor link and Agent writes are in it.
3. **Light or dark is chosen in Layout only.** The settings file's `theme` still counts for a window with no kept layout.
4. **Journey is a section of the Explorer:** the journeys, the open one unfolding to its guesses, and the guide scripts under a heading.
5. **Frontiers is a section for unfinished work** until it has its own place. Each line says where it is heading. Now: Author a query,
   Backstage, Presenter's window, Preview, Arrangement.
6. **Frontiers replaces Backstage as the name for where experiments live** (cadcam-kg ADR 0008). Backstage is only the window, on its way
   to a debugger for the rules.
7. **These two sections are the app's own** and stay the same whichever source is open. Their rows are graphkit-core's
   (`projection.app_sections`). Every key works as before.

## D83. A panel docks where it is let go — 2026-12-25

**Context.** Since D69 a panel could only be docked by ⇲, back in the area it was registered in, and panels sharing an area always split
it evenly. The owner tried to dock floating panels by dragging them and nothing happened.

**Decision.**
1. **Drag a panel by its title** near the left, right or bottom edge, or over a docked panel (before or after it). An outline shows the
   place; let go to dock there, anywhere else it floats. A docked panel that is pulled loose stays under the pointer.
2. **The rule is graphkit-core's** (`Desk.landing`): it answers with the op that docks it and the place it would take, so the outline is
   exactly where the panel goes, and an agent uses the same op (`dock` with `area` and `before`).
3. **⇲ docks it where it was docked last.** The title's right-click menu offers the three sides. *Standard layout* brings every panel home.
4. **Panels sharing a side have a line between them to drag** (op `split`). Neither goes under 15% of their room, the others keep theirs.
5. **The graph keeps the centre;** nothing else docks there.
6. **At 100%, past an edge counts as at the edge.** Zoomed out, that space is for parking panels.

## D84. One size for the text around the graph, and one rule for the wheel — 2026-12-25

**Context.** Text sizes had grown apart: menus as the desktop has them, the bottom bar at 1.3 times the panels, its messages at twice.
Cards did not follow the panels' text size at all. The owner wanted text larger or smaller apart from the zoom.

**Decision.**
1. **One base size;** each kind of text is a fixed step from it (`design.TYPE`): the bars 1.3, panel titles 1.15, body 1, small print 0.85.
   The menu bar and its ⋯ have the bottom bar's size, and so have its messages.
2. **Text − 100% + in Layout** changes all of it (the desk's `text`, op `text`), cards, callouts and windows too (`look.set_text`,
   `follow`). 100% is what was 140% of the desktop's before. It is kept with the layout and left the Settings window; the settings file's
   `panel_text` still counts for a window with no kept layout.
3. **One panel's text is on top of that:** Ctrl+wheel over it, Ctrl and + or − while working in it, or its ⋯. Over the graph both zoom
   the graph. Ctrl+0 still fits it.
4. **The wheel:** alone it scrolls, and over the graph zooms it. Ctrl+Shift+wheel zooms the desk from anywhere in the window.
5. **The wheel turns no drop-down, number or slider that was not clicked on** (`look.calm_wheel`); what is around it scrolls instead.
   Only in the desk's window and its dialogs, so another host's windows keep their ways.

## D85. A quick note takes the moment with it, and a guide points at rows and questions — 2026-12-25

**Context.** Notes are sorted after the work, by someone who has to ask what each was about. Both notes kept so far had nothing in "doing".
The first guided walk with the owner also needed two things a guide could not point at: the Explorer's rows and a question that waits.

**Decision.**
1. **A note keeps what was around it** (`notes.AROUND`): the development mood of the day, the guide and its step, the picked work item,
   the perspective, and the panel in use. "Doing" is the last five things done, each older than a minute with how long before.
2. **A picture of the window goes with it,** taken before the note opens and kept beside the queue on this computer. It is an option of the
   note, on at first. It goes when its note is deleted.
3. **The mood has no switch in the app.** `python -m graphkit_core.notes mood toolbuilding` sets it, for that day only.
4. **A note that had to be asked about is marked** (`--wanting ID "what was missing"`). Those marks are what a fuller capture is designed
   from later.
5. **Families of targets** (`GuideDisplay.add_found`) are looked up by name each time, for rows that are drawn again:
   `explorer:<row key>` and `bar:<item>`. A guide may fold a section and show a saved perspective. `question` and its buttons can be
   pointed at, and only the person presses them.
6. **A script's step may wait for something to appear** (`until = "question"`): it goes on by itself when that is there. Next stays, for
   when it never comes.
7. **A callout stands clear of what the person works in** (`GuideDisplay.in_use`): an open note and a waiting question. It moves aside when
   one opens beside it.

## D86. A quick note starts with what it is about, and saved views go with their graph — 2026-12-25

**Context.** The owner's first guided walk left four quick notes. Three had nothing in "doing", because clicks in the Explorer were not
heard. The view saved during it landed beside the app's own code: a database source did not say where its files are.

**Decision.**
1. **Choose first, then write.** Quick note turns to the attention colour and says **Select item**. A click on anything is attached, not
   carried out; in the graph it selects a node as ever. That click, Esc or the button again opens the note. An offered note opens at once.
2. **The note is about twice as wide** (1100 px, or what the window has), and narrower
   while another card stands open beside it.
3. **Close on save** stands at the note's foot, on at first, and is kept. Unticked, the note stays ready for the next one.
4. **What is done in the Explorer is heard,** as what was done and to what; a file is named without its folder.
5. **A graph read from several checkouts has a home:** the project its queries take by default, else the first one listed. Work items and
   saved perspectives go there, and the question that saves says whose they will be.
6. **An example journey of another copy of the app** opens as this copy's own when the two are the same, so it is listed once.

## D87. The approach to a guide script, and no dead ends in one — 2026-12-25

**Context.** The owner had to ask how a walk is started, and twice came to a step that could not be shown, because nothing had been saved or
asked before it. The desk had also slid up during both walks: a wheel turn at the end of a list went on to the desk, which panned.

**Decision.**
1. **A section of the Explorer may lead** (`SectionView.leads`): it stands over the repositories, with an edge in the colour that asks for
   attention. Journey leads while a guide script is open and not finished, with the scripts before the journeys. Moving any section by
   hand is for later.
2. **The approach** is how one is led to a script: the pointer goes to Journey, Guide scripts and the script's own line, and the question
   whether to start stands beside that line. `--guide NAME` does this at the app's start. After a click on the line only the last part
   is left.
3. **A step says what it needs** (`needs`, `missing`): Next then says that it is not there yet, and the person waits or goes on without
   it. A step with `only_if` is left out when that is not there. `view:saved` is there while the perspective in use is a saved one.
4. **The light and the pointer go behind what the person works in** (an open note, a waiting question), unless that is the target.
5. **Only the empty desk moves the desk.** What a panel leaves to its parents does not, and a start at 100% shows the whole desk.

## D88. Components described in their spec, and an engine that arranges them — 2026-12-27

**Context.** The components grew piece by piece. A scan found fourteen ways in graphkit-core to declare something about a component, in
two families that never met (cards in YAML, panels registered in Python); nine sets of words for how much of a component shows; what the
person set by hand held in five or six unlike ways, with no value saying who set it; and the same arranging rule coded again and again
inside widgets. A slice in the sketch pad then ran four panels on six operations over what each panel declares, in place of a table that
named each panel, and gave the table's answer in every run of events. This is graphkit-core's part (its
`docs/briefs/2026-12-27-component-descriptions-and-arranging-engine.md`), rewritten from the slice's record. No host changed.

**Decision.**
1. **A component says what the engine reads about it in its MWidget spec,** in the block `describes` (`graphkit_core.components.describe`):
   its role; whether one works in it (`holds_work`) and whether it wants room (`wants_room`); the levels of showing it can take (`shows`)
   and the one it starts at (`starts`); how it can stand and where (`stands`, `at`); its least and wished size (`size`) and where its
   bands end (`bands`); what it opens on and after how long it goes back (`opens_on`, `goes_back_after`); whether what is asked for in
   it lets go when the work moves on (`lets_go`); what it says more about and what it holds (`details`, `owns`); the verbs it takes and
   the events it tells of (`takes`, `tells`). The keys are joined with underscores, as the spec's `only_when` is; the values are the term
   sheet's words as written. A bad block names the file and the word.
2. **A spec without the block gets what today's code implies for its shape,** and a block says only where the component differs. A card
   rests as its label, opens as a tool does and stands over the window; a bar and the menu bar are docked and open. Nothing today says
   which verbs a component takes or which events it tells of, so those are empty until declared.
3. **Sizes are in characters wide by lines high.** They follow the text size; a host turns them into pixels from its font. Room (none,
   tight, enough, spare) is worked out from the least and the wished size.
4. **Cards and panels are one kind.** Every surface on the desk has a spec with a description: built from what `Desk.register` is given,
   or the spec itself (`Desk.register_spec`). `Desk.components` gives an engine all of them, sections included. The bridge that had no
   caller (`Desk.layouts`) is not used for this.
5. **One set of words for how much shows:** hidden, away, strip, small, open, full (`components.words`). One place maps them to and from
   the words in use (`components.levels`): the card's states, presence, the desk's shown, shrunk and held, the room maker's forms,
   unfolding's numbered levels, a fold. A peek is the level open taken for a moment. *Away* is what the panels' host calls held and what
   stages and code windows call aside or resting; *small* is shrunk, part and narrow. The room maker's own "held" (a code window with a
   draft or a pin) is not a level: it is a value set by hand. The old words stay as what a host is told; no rule reads them.
6. **A value a rule can change carries who set it** (rule, script, agent, hand) **and, set by hand, what releases it** (the activity ends,
   the work moves on, asked again, let go): `components.values`. The order: nobody else changes what the person set until it is released;
   a script ranks as an agent, and either may change what a rule set; what follows from the person's act is set by the rule, with no
   hold; while the person has paused a script an agent changes nothing; a refused change is said, with its reason.
7. **A desk op may say who it is by** (the hand unless said), and the layout tools say "agent" whatever the caller says. The desk keeps
   who set what last in memory only: the kept layout and an op without it are as before. `mwidget.set_by` reads the desk's attention
   layers and an MWidget's layout layers as such values: the person's choice is set by hand until asked again, a guide's step is a
   script's, the shared rules and the code are the rule's. An agent's attention op is no longer read as the person's.
8. **Events have one shape** (`components.events`): what happened, in which component, by whom, through what. A press on a component's own
   controls (close, float, shrink) is told as that, not as work in it.
9. **The engine** (`components.engine`) keeps the situation (where and how the person works, who leads, what is picked, the focus window)
   and answers an event with verbs for the host, the operation that gave each, and what must be said because a change was not made. An
   operation is Python; it says when it applies, what it needs, what it uses and what it gives, and names no component. The first six are
   the slice's: the work moves, opens what is needed, keeps a way back, details follow, gives way, one at a time.
10. **Forms decide, the desk places.** The engine picks each component's level; sizes come from its least and wished size, as in
    `space`; the desk keeps where docked panels stand, their order and what the person set by hand. Neither `space.decide` nor
    `Desk.docked` changed here.
11. **Of what was declared and never read:** the form ladder's least lines are a panel's least size; a pin of the room maker is a value
    set by hand until asked again; the placements are `stands`, with shrunk as the level small; whether a panel opens over the others or
    makes room has no word of its own (`stands` says it). Not carried, and left as they are: what a panel always shows, three of the four
    presence types, `Desk.intent`, `Desk.layouts`, `Desk.prefs`, `card.kept_state`. Nothing was removed: that is for the hosts' briefs.

**Checked.** The slice's four panels and nine events are a fixture, and the engine gives the table's answer in every run of up to five
events from the start (66,429 runs). Checks on source: no operation names a component or an event, spells a word of its own, or reads
what it does not say it needs. An import contract keeps `components` from the desk, cards, presence and the room maker.

**Of the 25 recurring rules that are the acceptance list,** these are now possible in logic: 3 opens what is needed, 10 reveals more (for
what is picked), 16 keeps a way back, 18 lets the person's hand win, 19 gives way, 22 keeps to one at a time, 23 treats person, agent and
script differently; and in part 2 follows (the work follows where the person acts), 7 starts well (the level a component starts at) and
25 keeps the last good (a description that cannot be read changes nothing). The other fifteen wait for the hosts: components have to
tell of events first (4, 13, 17, and 10 for the pointer), sizes have to be given as numbers (11, 12), attention needs an operation
(8), the trail is not built (9), and the rest need content, time or scripts (1, 5, 6, 14, 15, 20, 21, 24).

**Left open.**
- Settled 2026-12-27 by the owner: what follows from the person's own act may change what a script or an agent set, and still carries no
  hold of its own (graphkit-core `2a01bf3`). So a panel an agent opened goes when the person asks for another at its place. What follows
  from an agent's or a script's act is a rule's, as before.
- Of the four releases, the engine itself sees "the work moves on" and "asked again". "The activity ends" and "let go" are told by the
  host (`Engine.release`) until an event is agreed for each.
- One least and one wished size per component. If a level needs its own, that is for the qt-graphkit brief.
- A spec for a panel still has the shape "card"; its `stands` says that it docks.

## D89. Panels and cards follow the patterns — 2026-12-27

**Context.** D88 gave the description, the values that know who set them, and the engine. This makes the panels and cards of qt-graphkit
use them, one pattern at a time (`docs/briefs/2026-12-27-panels-and-cards-follow-the-patterns.md`).

**Decided by the owner before it began.** A change refused because the person set it moves nothing; one quiet line says why, with a
button to allow it, and pressing that is the person's own act. One glide for all, the desk's (220 ms, slowing at the end), none with
"reduced motion"; a card glides only when something moves it aside.

**Done.**
1. **A component declares itself, and one built on another says "as X, but"** (graphkit-core `58007ff`). `mwidget.kinds` describes each kind
   of component once, on the kind it is like: the talk card is an asked card, but; an asked card is a card, but. A spec's `describes`
   block may name the kind it differs from (`as: asked card`) in place of its shape's. What a card opens on, after how long it goes back
   and how narrow an unfolding card may be are read from there; `CARD`, `ASKED`, `TALK` and the two `min_width`s are gone, and so is
   `Traits.always_shows`, which nothing read.
   - A character of a card's text counts as 10 by 20 px at 1x for its least size, so the cards are as wide as they were.
   - Where a host puts a card where a passing pointer must not open it (`make_card(asked=True)`, the bottom's order), it opens as an
     asked card does, whatever its spec says, as before.
   - The app's spec files have no blocks yet: that is its own brief's.
   - Which verbs a component takes and which events it tells of stays empty until it does (patterns 3 and 4).
2. **One set of words for how much shows: telling.** A card (`showing`, `showing_changed`), the desk (`MPanels.showing`), the room maker and
   the folding lists say it in the sheet's levels, through graphkit-core's one mapping. An open card with levels of its own says which
   (small, open, full). The signal `state_changed`, which had no listener, is gone. The card's own words stay for the pin kept in the
   store, whose file does not change. **Taking a level comes with the door (pattern 3):** a card opened for good presses its pin, and that
   is kept as the person's own choice, so who asked must be known first.
3. **One door for verbs** (graphkit-core `components.door`, `mwidget.asks`). The desk's op is the shape for all: a card takes `show` (a
   level, `for_a_moment` or to stay), and one that says so in its description also `place` and `zoom` (`MWidgetCard.op`); a bar's or a
   menu's items take `move`, `hide`, `unhide`, `rename`, `send` and `reset` (`MWidgets.op`); the room maker takes `show` (`MakeRoom.op`).
   Each op says who it is `by`, the person's hand unless said. A click on a label, the card's key and its pin go through the same door.
   - **What the person set is not changed by a script or an agent.** The desk raises `Refused`, a card, a bar and the room maker too;
     nothing moves, and one quiet line above the bottom bar offers "Allow" (`widgets.refused`). The same op by the hand is what allowing
     does, so the value is the person's again. Saying again what is so is let through and changes no owner. The layout tool goes on with
     its other ops and lists the refused ones.
   - **What holds, and until when.** A pin: until it is let go. A card opened by a click or a key: until it goes back by itself. A card
     sent to rest (Escape, ×, a second click), a zoom, a corner, a panel's place, size or fold: until the person changes it or asks for
     the default. The panel the person works in keeps the room until they work elsewhere.
   - **What a script or an agent sets on a card is not kept as the person's:** its pin, level, zoom and corner last until the card is at
     rest. What it asks of a bar is a layer between the shared rules and the person's own, in memory only.
   - An agent's card does not send away one the person opened in the same corner: that is refused as well.
   - **Changed on purpose:** "everything as registered" (`standard`) by an agent is refused while the person has set anything on the desk.
   - Not through the door, as before: a guide that points into a card or a panel opens it, since the person runs the guide.
   - The dock-like handle was already a view of the desk's surface (it keeps no state of its own), and stays one.
   - **For the app's brief:** its own ops do not say who they are by, so they count as the person's, a guide's steps among them. And no
     tool offers `MWidgets.op` to an agent yet.
4. **One channel for events** (`widgets.channel`; the events themselves: graphkit-core `mwidget.telling`). A card, the desk, the room
   maker and a folding list tell what happened, where, by whom and through what. A widget says which component it is (`mark`); a
   component's own close, float and shrink buttons say so (`control`), so a press there is not work in it. The guide's `pointed` and
   `folded`, the card's `drawn` and the callable the bottom line asked of each card are gone. `Bottom.add(here=...)` still takes a
   callable, for the app's note card.
5. **The hand is reported, not judged.** The door says who set a value and until when; the private flags are gone, `by_hand_before` too.
   `Panel.by_hand` is a signal, an event. `TalkPanel.by_hand` stays, since that file is not in this cut and the app reads it.
6. **Nothing arranges itself** (`widgets.arranger`). Waiting until the event at hand is over, looking again, trying again when nothing is
   pressed or typed, and gliding are asked for there. What waits for the event at hand is posted, not timed: a timer comes after Qt
   has laid out and painted. A glide stands still under a pressed mouse.
7. **It draws; the logic is in graphkit-core** (`bc82b2f`): a card's place by its label, the size it keeps, when a pick is done, the title that
   is cut, the path line's ladder, what counts as an act of focus, and what the wheel does.

**Behaviours the inventory cites for these files (share W1, 83 of them).** Checked by reading the change against each and by the tests, not yet by
eye in the running app. They hold, except these, changed on purpose:
- W0054, W0140, W0141: the room maker glides as the desk does (220 ms, slowing at the end; it was 160 ms), and not with reduced motion.
- W0163: what the bottom line moves aside is seen to go there; when the window has another size it stands there at once.
- W0133: a press on a panel's own close, float or shrink button gives that panel no focus.
- What the person set is refused to a script or an agent (item 3).

**Found on the way.** A widget without a parent, kept by a window that is thrown away, is deleted by Python whenever it collects. When that
fell while Qt went through all widgets for a new style sheet, the program crashed. The talk panel's "Options" label was one, and now
belongs to the panel. **So a widget gets its parent when it is made.** The tests must also run in one process: file by file they passed.

## D90. The app's rules between panels become operations — 2026-12-27

**Context.** D88 gave the description and the engine, D89 made panels and cards take what they are asked through one door. The app's
main window still held the rules between its panels: three routes showed a panel and did not do the same, sizes and first places were
constants in code, who drives was one global, and where the person works was worked out in one place only. This is the app's part
(qt-graphkit-app `docs/briefs/2026-12-27-the-windows-rules-become-operations.md`), with what it needed in graphkit-core and here. **It is
not finished:** what is done is listed first, what waits and why after it.

**Decided by the owner before it began (2026-12-27).** All 73 of the window's rules are still wanted unless a reason is found. Two change
on purpose: the docked property panel balances against whatever stands docked on the left, not Work items by name; and a guide at start
waits for the first picture, with a longest wait, not a fixed 2.5 s. "Safe to press" is declared by the component, as the effect of each
control in the tools' words. "Later cut", "its own" and "wiring" count as outcomes of a rule.

**Decided by the owner on the way (2026-12-27).**
- **A guide script's press through the desk's door counts as the person's,** who runs the script: a walkthrough does not stall on
  something they closed. The trail still records the step as the script's.
- **The engine's other three operations run on the app's panels after the room maker's cut,** not now.
- **A component says in what it opens on whether what arrives opens it:** `arrival`, beside pointer, key, press and script. One that
  leaves it out stays as it is, and a sign says that something waits there.

**Done.**
1. **A panel is a kind, and its spec says how it is registered** (graphkit-core `mwidget.kinds`: `panel`; `Desk.register_spec`). A spec
   says `as: panel`: it stays until closed, stands docked or floating and takes the desk's ops, so no panel inherits a card's going back.
   The way of standing named first in `stands` is how it starts, and what "Standard layout" goes back to. A spec's `register` block
   carries what a description has no word for: the desk reads `family`, `float_at`, `shrink` and `anchor`, a host the rest.
   `MPanels.add_spec` puts a panel on the desk from its spec. The app's thirteen files are `mwidgets/panels/`; the constants for sizes,
   first places, families and floating places are gone from its code.
2. **One route to show a panel.** `show` and `raise` through the desk's door tell `asked`, with who it is by, also when the panel shows
   already (`MPanels._tell_asked`); what a rule does is no ask. The room maker gives a folded panel its room back on that, by its own
   door, so a fold is known on every route; hiding a panel ends a hold on it. In the app the switch, the dock-like handle, the Panels
   menu and a bare op are the same op (`panels.show_panel`), and the switch keeps nothing of its own.
3. **Who it is by is said with each ask.** A tool's outcome that opens a panel asks as an agent, or as the person when they called from
   their editor; so what the person closed stays closed, and D89's line offers to allow it. The guide tells its display who presses: the
   script when one leads, else an agent; a stand-in for the person presses as the hand. The trail knows a script as a maker of steps
   (graphkit-core `perspective.trail`: `SCRIPT`, `asks_as`, `step_by`), so **a script's press is no longer recorded as an agent's.**
4. **Where the person works is the engine's situation** (`widgets.arranging.Arranging.work`). `Arranging` keeps graphkit-core's engine
   over the desk's panels as they describe themselves, hears what happens through the one channel and carries out what the operations
   give through the desk's door, as the rule's. The app's quick notes ask it, and keep no focus listener of their own.
5. **The engine goes by where components stand now** (graphkit-core `Engine.put`, `operations._place`). What is docked shares its side;
   a place for one is where something floats. So `one_at_a_time` gives the app's "one review at a time" (Lenses and Review float at one
   corner), on every route, and leaves the bottom row alone. Of a component whose standing no host has said, the declared place counts,
   as in D88. `Desk.release` lets go of what the person set when the engine saw what releases it. `ON_A_DESK` names the operations a host
   of desk panels runs today.
6. **The window's sizing arithmetic is logic** (graphkit-core `mwidget.sharing`): the balance of what is docked on either side of the
   centre, the share a side takes at the start, when a bar's words shorten, a card in the middle and one that narrows beside another.
   **Waiting for events with a longest wait** is `components.waiting` (the harvest's rule 21).
7. **What a script or an agent may press is declared** (graphkit-core `Item.effect`, `others_may_press`): an item of a spec says what
   pressing it does, in the tools' words (read, view, write, run); only "view" may be pressed by others, and what does not say is the
   person's. The app's Lenses and Review panels declare their controls so; its hand-written list keeps what is made from what is shown
   (a review's orders, steps and verdicts, rows, nodes, lines) and the panels themselves.
8. **A panel's placement is remembered once,** in the desk's kept layout. **The script check asks through the door:** its stand-in for
   the person answers by `GuideDisplay.choose` and presses by `press`, and reaches into no widget.
9. **Says what waits** (graphkit-core `operations.says_what_waits`, the harvest's rule 1; `words.ON_ARRIVAL`). What arrives in a
   component that does not open on arrival and is not open waits there, and that is said until it is opened; `opens_what_is_needed`
   opens only what names `arrival`. `Arranging.waits` tells the host, which puts the sign on the control that shows the panel. In the
   app the Console's and the Chat's buttons go by it (neither names arrival; the Cypher viewer does), so the Console's sign now also
   goes when the console is opened. **Found on the way:** `words.WAITING` was overwritten by the last of the words for who leads
   ("script: waiting"), so the sign was spelt wrong; that word is `SCRIPT_WAITING` now.

**Changed on purpose.**
- The two the owner decided (above).
- "Standard layout" puts each panel back as its spec says it starts, so the Cypher viewer, the console, Lenses and Review float. Before,
  it docked every panel, which no first start ever showed.
- The side that grows for the Explorer at the first show is set by the rule, not as if by the person's hand.
- An agent's published view does not open a viewer the person closed: nothing moves, and a line offers to allow it (D89, 3).

**Not done, and why.**
- **The other three operations do not run on the app's panels** (`keeps_a_way_back`, `gives_way`, `details_follow`), by the owner's
  word above. Run as they are, every panel would shrink when the person clicks in the graph, and a closed panel would come back small.
  The room maker shares out the room over the graph by its own plan (D43); joining the two is the room maker's cut.
- **Three new operations wait:** *stays fresh* (the Preview: "says more about, while it shows" has no word), *the person takes the
  lead by working* and *acts only where it shows* (Delete: the graph set aside is not a level the desk knows). The taskbar's alert for a
  question is still the window's: whether the window is the active one is not in the situation.
- **The graph view's trail still learns who made a step from a value the host sets round each call** (`Graphkit.driver`): a tool's
  handler does not carry its caller. With the graph view's cut.
- **The window still guards against the order it is built in** in two places (the centring timer in `resizeEvent`, the console's menu
  action), and the engine is made after the layout is restored.
- Sections are described to the engine and not moved by it. The desk's `by` and the engine's values are two records of who set what:
  the host carries one to the other, and the desk is the stricter (it does not know "until the work moves on").

**Checked.** By tests in the three repositories, and the sketch pad's own hidden start check (`drafts/sketch/check_begin.py`); not yet by
eye in the running app. The guide's targets were compared before and after: the same 175 names, titles and "may press", in the same order.

## D91. Layout segments, and layered flow with clear links (experimental) — 2026-12-28

graphkit-core's `segments` holds placing methods that all answer in one form (`Shape`: each item's rectangle, the room taken, the
item that stands for the whole, where something else may attach, and each link's course), so that one can later stand inside another.
Layered flow is the first. From a trial of five in the drafts, rewritten; brief `2026-12-28-layout-segments` in graphkit-core.

**Decided by the owner.**
- **Layered flow first,** for the graph view's layered layout. Labelled columns, boxes in boxes, the tree and the spine wait in the
  drafts until something needs them.
- **A package of its own,** which knows the model and nothing else of the core (an import contract).
- **Clear links are on request.** Without it the places are `layered_layout`'s, exactly.
- **Long links run through the gaps between items,** not through lanes kept free for them. Lanes gave each link a course of its own,
  but made the trial's layout 307 high instead of 192, and were no promise where a layer wraps into several columns.

**How.** Items of a part that share an x are a column; a layer that wraps is several. For each column it passes, a link takes the gap
nearest to its straight way and runs level through it; between columns it may slant. Links in one gap are spread over it. Links always
leave on the right and enter on the left, so one that goes back turns round beside its source.

**What it does not do.** Many links in one gap lie close together and may be hard to tell apart. Crossings between links are not
counted. The gap is chosen for each link by itself.

**Not used yet.** No host calls it: qt-graphkit draws links through these points in a brief of its own.

**Checked.** On 300 random graphs with loops, links to oneself, several parts, wrapped layers and mixed sizes, no link runs behind an
item. The tests of qt-graphkit and qt-graphkit-app pass unchanged against this core. Not seen in the app.

## D92. Clear links in the graph view (experimental) — 2026-12-28

In the layered layout a link that skips a layer ran behind whatever stands there. With the view setting `clear_links` on, the graph view
takes its places from graphkit-core's `flow(..., clear=True)` (D91) and draws each line along its course. Brief
`2026-12-28-clear-links-in-the-graph-view`.

**Decided by the owner.**
- **Straight pieces with slightly rounded corners,** not today's long curve, which would leave the gaps again.
- **A view setting for now,** off by default: `gk.tune("view.layout.clear_links", True)`, or the tick in the backstage window's settings.
  Off, places and paths are what they were.
- **Then a tick on the app's View card,** once seen in use: `gk.clear_links(on)`, which leaves no step in the trail and no tuning, so
  that Step back does not stop at it. It is not remembered between starts. Where the layered layout does not place the nodes
  (`gk.layered`) it is greyed, and its tip says why.
- **The arrow stands at the end of such a line,** just short of the port, not in the middle: there, in a busy graph, the arrows of all the
  lines in a gap lay on each other. Said on seeing it in the app on a real graph. Lines drawn as before keep theirs in the middle.
- **Half a second for a layout at 1,000 nodes is fine** for something one turns on.

**How.**
- `ViewSync` turns each course into a `Route`: the points, and the places of the two nodes that they hold for. A line follows its route
  only while both nodes stand there at that size, so moving one lets go of it, and putting it back takes it up again. While nodes
  glide, lines are drawn as before; they take their routes as the glide ends.
- A corner is rounded wholly in the free room between columns, never beside a node, so rounding cannot cut into one.
- Ports on the top and bottom, and outlines with an entry or exit on another side (D65), are drawn as before.
- Lines that share a course (other ports of the same two nodes) run up to 5 to either side of it, less where the gap is full.
- The pointer meets such a line only on the line. Qt's own rule takes in everything between a path and the straight way from its start to
  its end, which on a way round is much of the graph.

**What it does not do.**
- Arrangements, poses, nests, a host's own places and the authoring view are as before.
- An edge that arrives between two nodes already shown brings no new layout (as before), so it is drawn as before until the next one.
- Another node dragged onto a line's way does not move the line.
- In a busy graph many lines share a gap and lie close together and can be hard to tell apart.

**Checked.** On the drawn path, corners included, no line runs behind a node: chains with skips, one that goes back and one to itself, a
layer that wraps, and 25 random graphs. On the imports between this package's own 48 modules, 56 of 109 lines ran behind a node before
and none do now (`docs/pictures/clear-links-*.png`). At 1,000 nodes and 2,000 links, offscreen, a layout takes 0.45 to 0.6 s with it, and
under 0.02 s without when nothing moves; turning it on takes 0.6 to 0.9 s and off 0.15 to 0.4 s.

## D93. What a live review needs of a guide (replaced by D109 and D117) — 2026-12-28

A live review is a person looking at something new in the running app and saying what they think of it. The first one, of the Clear links
tick (D92), went by a panel of written instructions, and the person got lost: they hid the row they were looking for, took the card's
editor for its settings, and could not see what Step back had done. Now it is a guide script (D49) that was rehearsed first. Brief
`2026-12-28-guided-live-review` in qt-graphkit-app.

**Decided by the owner.**
- **Every live review is a guide script,** never a panel made for the occasion, and is **rehearsed** before the person is asked.
- **Each step says what should be seen to change,** and the rehearsal fails if nothing visibly does.
- **Detours are noticed, with the way back:** the row is hidden, the control is greyed, the card is closed or its editor is open.
- **The answers are typed in the presenter's window** and read from there.
- **The editor of a card says what it is:** "Arrange the View card", "show this row", and "This changes the card, not the settings on
  it." It is no longer modal, so a guide can speak while it is open.

**How.**
- The rules are graphkit-core's (`[step.expect]` with `changes` and `sees`, `[[step.detour]]`). The display here supplies `look` (a
  picture of a target without the guide's own pointer, outline and callout), `differ` (`seen_apart`: at least 60 pixels that differ by
  more than a faint shade) and `mend` (the one press that puts a detour right).
- What is typed in the answer box is kept when the person goes on, ends the script or closes the window, not only with Enter; the same
  answer is kept once. In the first review it was lost without Enter, and written again at each Enter.
- A change counts only once nothing moves any more. A first frame, or a flicker, is none.
- `GuideDisplay.presents` tells a host which target the guide is at, so it can keep a card open. `Found` says what stands in a target's
  way (`stands`, `mend`), and by which signal the person's own press is heard (`hand`).
- `ViewSync.fitting` is what is being fitted while `fit_sides` and `fit_bottom` are asked, so that a host can choose the free side by the
  shape that is coming and not by the one that is going.

**What it does not do.** `differ` sees that something changed, not that it is the right thing: somebody looks at the rehearsal's pictures.
Of the ways to get lost, only those four are noticed.

## D94. A rehearsal checks the voice too (replaced by D117) — 2026-12-28

A live review (D93) may be read aloud by a voice of the settings (D42). If that voice fails, the next one speaks, and at the last this
computer's own. That is right while a person listens, but a rehearsal is silent and would pass.

**Decided by the owner.** The rehearsal records every line ahead, and fails if the chosen voice did not say one. Each recording is
heard back by a speech server and compared with the line.

**How.**
- graphkit-core `talk/proof.py` holds the rules, without Qt and without a sound. Only the voice that is asked first counts. A silent
  recording fails, and one with less than nine words in ten right. Every difference is printed.
- `script_check --voices` with `--screen` does it; `--hearing` names the speech server. With `--recordings` the recordings are kept,
  so the person hears the ones that were checked.
- A detour has `spoken` too, and its line is recorded ahead like the others.

**What it does not do.** It cannot tell whether the voice is pleasant, nor what the loudspeaker does with it.

## D95. Cards of the right zone open at the window's right edge (provisional) — 2026-12-29

**Context.** View and Layout stood left of the zoom in the bottom bar, and their cards lined up with them (D74), so an open card stood some
way into the graph.

**Decided by the owner.** View and Layout go all the way to the right of the bar, and their cards open as far to the right as they can, to
cover as little of the graph as possible.

**How.**
1. **The order in the bar** (the app's `bottom-bar.yaml`): zoom, View, Layout, still in one box.
2. **An open card of the right zone has its right edge at the room's edge**, wherever its label is (`mwidget.bottom.arrange`). Of two that
   are open, the last in the order has the edge and the other stands beside it.
3. **What stands over the graph is kept clear** (`Bottom.keep_clear`): in a low window a card stands left of the column of panel buttons
   and not over it, where there is room.

**Changes:** D74, point 5, for the right zone (the left zone is as it was), and the order in D75, point 1.

## D96. The presenter's window: one thing is amber, and the space bar goes on (replaced by D110) — 2026-12-29

**Context.** In the live review of D95 the person kept the presenter's window (D49) and its steps along the top, and asked for more: the
answer box was narrow, the moves were small and far apart, and nothing showed whether to listen, to answer or to go on.

**Decided by the owner.**
- **Amber marks where the attention belongs, and only one thing in the window is amber at a time:** the words while they are read aloud;
  then what is to be done in the main window ("Click View"), or the question and its answer box; then the button that goes on.
- **A large button, Continue… (space bar),** stands at the bottom right of the words. The space bar does the same, except while the
  cursor is in the answer box. While a step waits for a click in the main window the button is greyed and says for which one.
- **The answer box is as wide as the window,** and half the screen in a window that fills the screen.
- **The moves stand together in the middle, twice as large.** Next in the callout stays: one can go on from either window.

**How.**
1. **The rule is graphkit-core's** (`sequence.presenting.attention` and `go_on_says`), without Qt. `Notes` has `do`, what waits in the
   main window as the person would be told, and `coming`, a step whose words are not there yet, so that nothing flashes before them.
2. **Who types is done** when no key came for 1.2 seconds, or at Enter. Who types while the voice still reads is not called back to it.
3. **Enter takes the cursor out of the box,** so that the space bar goes on. So does the next step: a space would land in its answer.
4. **Only a text with a question mark is a question.** "Press Next to go on." has an answer box too, but the button has the amber.
5. **The amber is the guide's own colour** (`agent` in the design table), which has a darker one for the light scheme.
6. The window opens in a size that follows its text, and the words always keep four lines. In a narrow window the moves are as large as fits, and they stay where they are while the words between them change.

## D97. The scriptpath-control is a card of its own (replaced by D112) — 2026-12-29

**Context.** In the live review of D96 the size of the moves was fine, but the top of the presenter's window was loose parts: a line of
title and time, the steps, their names, the moves.

**Decided by the owner.**
- **The top becomes one widget, the scriptpath-control:** a card with a rounded border all around.
- **Its title bar** has the Script list at the far left and the time at the far right.
- **Two straight rules** cross the card, above and below the names of the steps. None stands under the title bar (D79).
- **The moves and the words between them** have a rounded box of their own.
- **One path:** the rows Guide and Person become one straight line, and a step that waits for a click has a small pointer instead.
  (D99 brings the two lanes back.)
- **The small script control** planned for the bottom bar is the same thing with less room, and follows the same rules.

**How.**
1. `widgets/scriptpath.py` (`ScriptpathControl`) puts the parts together, over any `Track`; a host fills the list and says the time.
   `SequenceStrip(in_card=True)` draws the steps and the moves this way. A strip outside a card looks as it did, with its lanes.
2. `Mark.waits` (graphkit-core) says that the person does a step in the main window. Its tip says so in words.
3. Border, rules and box are one thin grey (`border-strong`). Blue stays with the present step, amber with the attention (D96).
4. The card is as high at every step. In a test of a script, results stand under the names and make it a line higher.

**After the first look** (the same day, decided by the owner): it did not look like one of our cards yet.
- **The whole card stands out from the window:** a lighter shade than the ground around it, a border and a soft shadow. The window's ground
  is the table's `window`; the card is `surface-raised`, in the light scheme `surface`.
- **The whole title bar has one size, the timer's,** with the coloured mark of the talk family at its left.
- **The moves are about 30% smaller** than D96 had them: 1.4 times the path's text. Their box is sunk to the shade of the window's ground.

## D98. The word that is heard is lit (replaced by D111) — 2026-12-29

**Context.** While the voice reads, the presenter's window shows the words in amber (D96). The person wants to follow along word by word.
Speech servers that tell when each word is said are asked for it since D53, and the times are kept with the recording.

**Decided by the owner.**
- **The word being said is brighter and bolder,** and this moves along the text with the voice.
- **The voice's own words stand large** in the presenter's window. The text of the step stays in the callout in the main window.

**How.**
1. **graphkit-core says which word** (`talk.timing.stretches`, `Speaker.heard`, `Aloud.now`). A voice that does not tell its times is followed
   by sentence: an estimate was up to 0.6 s late (D53), too much for a word.
2. **Nothing moves.** Real bold is wider and would shift the line at every word. `widgets/spoken.py` draws the word over itself with
   thicker letters. In the light scheme it gets darker, since brighter would fade there.
3. **A word comes in 0.06 s and goes in 0.16 s.** The shortest words last 0.06 s. Those already said stay amber like the rest.
4. **It waits for the loudspeaker:** 0.12 s for the player to start (D53), and `speech_delay` of the settings for a wireless one. Cues (D53)
   and the place where a held voice goes on wait for `speech_delay` too.
5. **Who types before the voice is done** has the amber in the answer box (D96), and no word is lit any more.
6. **A rehearsal says** how many lines can be followed word by word.

**What it does not do.** The callout in the main window is as it was. The delay of a loudspeaker is not measured, but set by hand.

## D99. The emphasis glides, two lanes again, and colour (replaced by D111 and D112) — 2026-12-29

**Context.** In the live review of D98 the lit word was exactly on time. The person asked for a softer movement, for the two lanes they had
liked, and for more than one colour: the window looked "overly antiseptic".

**Decided by the owner.**
- **Up to four words stand out, and this window glides with the voice:** the next word rises, the heard one is full, the last two sink.
- **The two lanes are back** (this takes back the "one path" of D97): the voice under its own name, and "You".
- **More colour,** with amber still only for where to look. There are three versions, and the person chooses with radio buttons under the
  card. They are likely to become a setting later.

**How.**
1. **graphkit-core says how strongly each word stands out** (`talk.emphasis`; `Speaker.lit` and `Aloud.lit` take the place of `heard` and
   `now`): next 0.4, heard 1.0, last 0.5, the one before 0.25, eased over 0.18 s.
2. **At a pause** the last word stays full until the pause begins, and the next one rises just before it is said. At the end the words go
   out one after another, the weakest first; the window does this itself, since the player has ended by then.
3. **Thickness and colour go together** by that number. The line still does not move (D98).
4. **The versions** are rows of one table (`mwidget.design.PATH_LOOKS`): `restrained` colours edges and names, `middle` also tints the steps
   and the title bar, `rich` fills the steps, the lanes and the Next button. Teal is the voice, violet the person, green what is done, blue
   the present step. `ScriptpathControl.set_look` changes it, `LookChoice` is the radio buttons, and the host keeps the
   choice. A click on one leaves the space bar with the window.
5. **A step tells its lane by its place too,** and a done one by its tick, never by colour alone.

## D100. A longer trail, a button that saves first, a wider control bar (replaced by D110 to D112) — 2026-12-29

**Context.** The live review of D99. The gliding words and the lanes were liked; what was left were finer points.

**Decided by the owner.**
- **The heard word is a little weaker, and three words trail instead of two,** each a quarter weaker than the one before.
- **Rich colours** are the ones to begin with. The radio buttons stay until there is a setting.
- **The large button does not hurry who is typing.** It waits 20 s after the last key, then rises slowly, to half the amber it had. Enter
  brings it there quickly.
- **While something typed is not saved, the button saves it** ("Save comment?"), and it does not go on in the same press.
- **`Clear comment`** empties the box, and a kept answer no longer counts.
- **The control bar** is less tall and wider, with more room at its sides. **The names of the steps** are a third larger.
- **A step with a question stands in the person's lane,** since they are the one who acts.

**How.**
1. **Strengths** (`talk.emphasis`): next 0.4, heard 0.85, then 0.64, 0.43 and 0.21. So up to five words stand out.
2. **The times and strengths of the button** are the core's (`sequence.presenting`: `TYPING`, `RISES`, `RISES_SLOWLY`, `GO_ON_LEVEL`). It has
   the same half strength at every step. `GlowButton` draws it; told twice, it only gets quicker.
3. **Nothing is deleted from the answers file:** `AnswerLog.withdraw` adds an empty answer, and the last one counts.
4. **Where the window is narrow** the control bar first gives up its extra width, and only then its size.
5. **Leaving a step** still keeps what was typed (as before), so nothing is lost by going on another way.

## D101. The voice's words glide in the main window (replaced by D111 and D114) — 2026-12-29

**Context.** The words of the voice glide in the presenter's window (D98 to D100), so the eye is there and not on what is explained. The box
in the main window showed a text of its own. It is to grow, in small steps, into a speaking avatar: an anchor for an explanation
that speaks, and that reveals and stresses things as it goes.

**Decided by the owner.**
- **First step:** the voice's own words glide in the box beside what they are about. The box keeps its question and its Next button.
- **The main window is where the eye belongs.** In the presenter's window the same words are smaller, for reference.
- **It starts as a speaking card,** not as a figure. The voice's name and a small mark that moves with it are a later step, and so
  is pointing at things in time with the words.

**How.**
1. **Only while a voice reads a guide script,** and only words that were written for it (`spoken`). With Speaking off the box shows the
   step's `text`, as before (this changes D98: with a voice, `text` is no longer on the screen).
2. **An agent's callout keeps its text.** What is spoken of that may be only a summary, and the rest would be lost.
3. **`Talk.own_words`** (graphkit-core) says what the box shows; nothing about time or strength is new (D99, D100).
4. **When the voice has ended the words stay** and lose their amber, so the box does not change its size under the pointer.
5. **`widgets.spoken.Page`** is the page of text of both windows. In the box it lets clicks through, and a very long text scrolls along.
6. **A rehearsal shows the words** in its pictures if it is given voices, and fails if the box then covers what it points at.

## D102. The box says who speaks, and a mark moves with the voice (replaced by D111 and D114) — 2026-12-29

**Context.** The second step of the speaking avatar (D101): the box becomes a speaking card.

**Decided by the owner.**
- **The voice's name and a small mark that moves with it** stand above its words.

**How.**
1. **The mark follows the real loudness of the recording** (`talk.loudness`, `Aloud.loud`), so it is still in a pause and strong at a stressed
   word. Each recording is measured against its own loud parts. It rises quickly and falls slowly.
2. **It is a disc with a ring that widens** (`widgets.voice_mark`), in the teal of the voice's lane on the path (D99). Amber stays with where
   to look.
3. **The same delays as the words** (D98): the mark, the words and the sound go together.
4. **A voice without a recording that can be looked at** (this computer's own, or an MP3 file) has a ring of one width while it speaks. The
   computer's own has no name of a person: the box says "Guide", as the lane does.
5. **`Speaker.who`** gives the name to the box and to the lane.

## D103. The speaking box moves, points and shrinks, on a map of the window (replaced by D113, D114 and D116) — 2026-12-29

**Context.** The third step of the speaking avatar (D101, D102). In the live review the box was liked, but not where it stood, and it held
an explanation and a question at once.

**Decided by the owner.**
- **A map of the window is part of the architecture:** panels, elements, what is in focus and in scope, and the quiet zones. It is there now,
  is used wherever it gives value, and its limits are mended as they are met.
- **The box goes along from step to step,** at a leisurely pace and never while the person reads. It stands about an inch from its target, on
  the side away from the near edges, with a line from its corner to an arrow. This replaces the loose pointer. A large target has a frame.
- **It covers nothing in scope.** Where it is crowded the line gets longer.
- **It holds the explanation only.** The question is asked aloud, and its words stand in the presenter's window.
- **The person can shrink it** to a few bars that move with the voice. It still points, and the words are large in the presenter's window.
- **The quiet zones can be shown,** by a switch in the presenter's window that is off to begin with. Whether it stays is open.
- **A look is found in rounds:** the last pick in the middle and one small step to either side. An end that is picked is the next middle.

**How.**
1. **The script says what, the window says where:** a step's `scope` names targets, and each step begins with a new measurement
   (`Avatar.measure`). The panel that holds the target is in scope by itself.
2. **The rules have no toolkit** (graphkit-core `screen_map`, `avatar`). Every place is weighed in inches: what it covers, how long the line is
   and what that runs over, a wrong side, and the way there. While the person reads, only a place in scope makes it move.
3. **Form and content are two things.** The form is the person's choice (`Callout.shrunk`); what it holds follows from the script. Without a
   voice, or with something to choose or type, it is always full. On its way to press something it is small.
4. **`spoken_question`** is the question for the ear, a line of its own after the rest. With no presenter's window open the box shows the
   question, and the small form keeps its Next button: else there would be no way on.
5. **The looks** (`PATH_LOOKS`: calmer, rich, stronger) are for the card and the box together.
6. **A rehearsal checks both forms** at the size of the screen: over nothing in scope, near enough, and the line in front of the card.

**Not yet.** An agent's callout, and a place on a page of code or text, keep the loose pointer and the old rules. The map is of the main window
only: a program is not always told where its windows stand, so no line goes from one to the other. A target that lies under a card
is not noticed.

## D104. What a step refers to, and the rest dimmed (replaced by D112 and D115) — 2026-12-29

**Context.** In the live review of D103 the box stood where it should. Several things at once could not be pointed at, a whole graph was
framed by its window, and the small form still held too much.

**Decided by the owner.**
- **A secondary target has a label with a check box,** close against the box, and its line runs from there. A tick means "got it": label and
  line go, and the target goes back to how it is when nobody speaks of it. The main target has none.
- **What is not referred to is dimmed,** as a trial.
- **All of a graph has a frame around its nodes,** like a selection, and not around its window.
- **The small form is a face, a few calm bars and a larger plus sign.** Less is more here.
- **The control strip has wider and less tall buttons, with more room above and below.** The presenter's radio buttons are now for the colours
  of this strip and what it lies on, and for nothing else. The card and the box keep the rich look of D103.
- **The box moves slowly for now,** so that one sees how it does (`avatar.LEISURE`).

**How.**
1. **The script says it:** `also = [{ target, says }]`, at most three, and `dim` from 0 to 0.6 (left out: 0.3). graphkit-core has the rules
   (`avatar.Around`, `avatar.snuggle`).
2. **A tick is no gate.** What is left goes with the step, and is there again when the person comes back to it. After a pause what was ticked
   stays ticked. A click on a label does not pause the guide.
3. **The veil (`widgets.referred`) has the window's own ground,** with an opening for the target, the panel it is in, what is in scope, and each
   secondary target that is not ticked. Clicks go through it. It lifts while the guide is paused, and a step that refers to nothing in
   the window dims nothing.
4. **`graph.nodes` is a target.** Its frame is dashed, and open at a side where the graph goes on beyond the view. The box stands outside it
   where there is room.
5. **Five schemes for the strip** (`design.STRIP_LOOKS`): as now, teal, blue, violet, lines only. None is amber, which says where to look.
6. **A rehearsal checks the labels:** each has a place of its own, a tick takes away that one only, and the rest is dimmed as the step says.

## D105. How the box goes is picked in the box, and the scriptpath is in the main window too (replaced by D112 and D114 to D116) — 2026-12-29

**Context.** In the live review of D104 the box still went far too fast to follow. One kind of label had three uses. The strip's colours were
settled (blue), so there was room for the next thing to choose.

**Decided by the owner.**
- **The control strip is blue,** its radio buttons are gone, and a line in that colour runs around the whole control.
- **What is still being found out is picked in an options bubble** that folds out of the speaking box. Each round has one or more spreads,
  with a range of options in each.
- **There are three kinds of label.** *Together*: goes with the main target. *Instead*: several equal ones, numbered, with strong lines and no
  main one. *Standing*: nothing to do with the step, a little apart, calm and dotted; it stays from step to step until it is ticked.
- **The scriptpath control is in the main window too,** at the bottom right. Where it covers something it lets that show through, and what
  lies behind is blurred, so its own buttons stay readable. The mouse resting on it brings it back. That is an exception to the rule that
  no panel opens because the pointer passes by, and only for a panel that shows what is behind it.
- **The small form:** the face a third smaller, equal gaps beside the bars, and a plus that looks like a button.
- **The frame around a whole graph has a bit more room,** and the box stands off from it and points at it.

**How.**
1. **The rules are graphkit-core's:** `moving` (pace and way), `options` (spreads and what is picked), `see_through` (when a panel lets
   things show through), `avatar` (kinds of label, where the bubble folds out).
2. **A pace is a factor and a top speed.** The time still depends on the way, but a long way is never faster than the top speed. The speed is
   steady but for a short start and end.
3. **Four ways to go:** glide; small on the way and open where it arrives; the line first and then the box; fade out and in.
4. **The bubble has "Show me":** the box goes away and comes back as it was just picked. It holds up nothing.
5. **The host gives the spreads** (`GuideDisplay.options`) and keeps the picks. A script that names one the host does not have is stopped
   with that problem, and does not run without it.
6. **Moved by the person, the box goes on from where it was.** Before this, a click on the strip put it away and it appeared at the next step.
7. **`PathPanel` leaves the question in the box.** Only the presenter's window takes the question over.

## D106. Options in rounds, ends of the line, and one set of mouse moves for what floats (replaced by D112 and D114 to D116) — 2026-12-29

**Context.** The live review of D105. The options beside the box were liked, with a wish to go on choosing on the spot. The line needed an end
that fits what it leads to. The scriptpath in the main window was there to try out windows that move, scale and let things show through.

**Decided by the owner.**
- **The line goes first and the box follows.** The pace that was picked was the fastest on offer, so it is now the middle of the range.
- **Options are asked in rounds.** After "Show me" the bubble offers a new range around the pick. "Settled" closes a question and brings in
  the next one; those still open stay. The last two picks can be compared.
- **A label has a check box only where it is needed:** if it stays beyond its step, or if the script asks for one (`tick = true`).
- **What a line leads to decides how it ends:** an arrow at one thing, a ball on the edge of a frame, a bracket at a row or a line of text.
  From a frame the box stands farther away.
- **One set of mouse moves for all that floats:** drag moves, Ctrl + wheel scales, Ctrl + right-click opens the options, Alt + wheel changes
  how much shows through. The scriptpath has them first; other windows get them once they are liked.
- **In the small form only the bars shrink,** by a third.

**How.**
1. **The rules are graphkit-core's:** `options.Choices` has the rounds, `avatar.end_for` the ends, `floating` the mouse moves and what is
   kept of a floating window, `see_through.DEPTH` the three depths to try.
2. **Not Ctrl + left-click for the options:** in graphs and lists it picks one more. That left-click keeps its meaning everywhere.
3. **A drag begins at the title or on free ground,** never on a button or a step.
4. **How clear it is belongs to its depth,** so that the one always in front can be firm and the one that gives way half clear. While the
   wheel turns, one sees it at once, though the mouse is on the panel.
5. **Behind the boxes** means that these are cut out of the panel: they are seen whole, and take their own clicks. Lines still run under it.
6. **While it gives way, clicks and the wheel go to what is under it.** The mouse has to rest on it before the moves above work.
7. **It begins at the bottom left of the graph,** and stays where it was dragged, in the same share of a window of another size.

## D107. Two distances, a box that can be dragged, and a scriptpath that folds to a bar (replaced by D112 and D114 to D116) — 2026-12-30

**Context.** The live review of D106. The bracket was liked best, but the distance from a target was one slanted length. The scriptpath took
much room for what is needed most of the time. And things moved when nobody expected it: letting go of the scriptpath on the speaking box
made the box jump, and letting go of it on a label or on the options left them lying on each other.

**Decided by the owner.**
- **The distance to the side and the distance above or below are two things.** The box takes one of the four corners around its target, the
  one that faces away from the window's edges, and keeps both. Another corner is taken only if that one is covered or has no room. Labels
  follow the same rule with smaller distances.
- **The bracket is where a line ends;** the arrow, the ball and "as it fits" stay as picks.
- **See-through and blurred is how a panel gives way;** "behind the boxes" stays as a pick.
- **The scriptpath folds sideways to a narrow bar:** icon, "step 3 [12]", Prev, Next, Done. It begins folded. The mouse resting on it opens
  it, and it folds when the mouse has left. A click on free ground pins it open, a click on the icon folds it.
- **The speaking box can be dragged.** Labels, options and lines go with it, and it stays where it was put until the next step. Moving the
  scriptpath sends it off only if the two would lie on each other.
- **A check box has two uses,** "got it" and choosing things, and says which. The second is built when a query needs it.

**How.**
1. **The rules are graphkit-core's:** `avatar.ACROSS`, `DOWN`, `SIZE` and `SHOWS` (spreads), `avatar.stand` (corners first, then straight
   beside), `floating.Folds` (rest, leave, pin), `floating.folded_in` (where the bar is).
2. **The two distances count for every target,** not only for a frame. Straight beside or above costs extra, so it is what is left where no
   corner has room, as at a row that is as wide as the window.
3. **Resting on Prev, Next or Done does not open the bar:** the button would go from under the hand.
4. **The bar is always within the open control,** at the same edges, so the mouse that opened it is on it, wherever it stands.
5. **The box keeps off the place where the control opens** (`GuideDisplay.kept_free`), though not at any price. Else it would go away each
   time the mouse comes by.
6. **After the icon folded it, the mouse has to leave** before resting opens it again.
7. **Done leaves the script;** it can be taken up again. The panel only says so (`PathPanel.done`), the host does it.
8. **The options try more places:** where no corner of the box is free, the bubble slides along its sides.

## D108. A line leaves the box where it is cleanest, a bracket lies along the whole edge, and labels come before options (replaced by D114 to D116) — 2026-12-30

**Context.** The live review of D107. The folding bar was liked as it is. Three things about the lines were not right. A line began only
at a corner of the box, where the middle of a side would often have looked better. A bracket above or below a box was a short piece near
one end and said nothing of how wide the box is, while a bracket at its side had its whole height. And the options took the place below
the speaking box, so that a label for a target below it stood beside the options, with its line to the top of its target.

**Decided by the owner.**
- **A line may leave the box at eight places:** its four corners and the middle of each side. It takes the one that gives the cleanest
  line. Labels follow the same rule.
- **A line meets its target at a side sooner than at the top or bottom.** It goes to the top or bottom only where it comes from almost
  straight above or below, or where the way to a side runs over something.
- **A bracket above or below lies along the whole width,** with the line at its middle. A row, or something very wide, keeps a short one.
- **Labels have their places before the options,** each on the side of its own target; the options take what is left.
- **The quickest pace of the last round is the middle of the next,** and the two distances begin at 1.5 and 0.75 inch.
- **The small form** stays as it was, with face and bars. **Dragging** stays as built; nothing was said about it yet.
- **After its live review:** the lines, the brackets and the places of the labels look right as built. The pace that was picked, 0.45
  times as long, was not the quickest on offer for the first time; the box begins with it.

**How.**
1. **The rules are graphkit-core's:** `avatar.line` (which pair of places), `avatar.starts` and `tips` (the places), `avatar.bracket` (how
   much of the edge), `avatar.START` and `SPAN` (spreads), `avatar.things` (what a line should not run over). The bracket's shape was the
   drawing's before; `Tether` now only draws what `bracket` gives.
2. **Cleanest means:** short; going away from the edge it leaves and from the edge it meets, not along them; not back along the box from
   a corner; and over no box, button or words, if another way is not much longer.
3. **A label is low,** so its corners stand back for the middles of its ends. The same holds for the box in its small form.
4. **One line rule for all that is drawn and weighed:** where the box stands, where a label stands and where the options fold out all ask
   `line` with the same pick, so the line that is weighed is the one that is seen.
5. **Lines keep out of each other's way.** A label's line crosses no other line and runs over no label, where that can be helped; the
   options keep off the labels' lines as off the main one, and may stand beyond a label where nothing beside the box is free.
6. **A pick moves nothing under the hand.** Picking where the line leaves, or how wide the bracket is, redraws the lines at once; labels
   and options keep their places until the next step.
7. **A rehearsal checks the lines** (`script_check.lines_that_fail`): each leaves where it should, runs over neither the box nor a label
   nor the options, and its bracket has the length the rule gives.

## D109. Guide scripts and their run: rehearsed, told for a level and a pass — 2026-12-31

D109 to D117 are the nine units of the promotion of 30 and 31 December: one text per unit, each the end state. What grew in the
live reviews of D93 to D108 was built again where it stood beside the component patterns (D88 to D90), with its behaviour kept,
and merged on 31 December. The brief and the build's report are in qt-graphkit-app
(`docs/briefs/2026-12-30-live-reviews-promoted.md` and the folder of that name). "Decided by the owner" holds what the owner
decided; what grew while building is under "How". D95 is not about live reviews and is not touched by any of them.

**Context.** D49 proposed sequences and guide scripts, and D93 made every live review a rehearsed guide script. Both were
tried in nine walkthroughs.

**Decided by the owner.**
- **D49 is accepted as proposed,** all eight points. An agent does not ask for the lead while a script runs: the person
  leaves the script first.
- **Every live review is a guide script,** rehearsed before the person is asked. Each step says what should be seen to
  change. Detours are noticed, with the way back. The answers are typed in the presenter's window, or in the speaking box
  where no presenter's window is open.
- **A step names the picks it is about and folds nothing out.** It names only picks that are still open. A script that
  names a fixed pick or a person's setting is refused when it is read, with the file, the step and the reason.
- **A step's `options` are entries.** Four kinds are defined as data: a setting; an offered answer, with room for a
  comment; "more about this"; a jump to a document, a view or another script. Only settings are built; naming another
  kind is refused with "not built yet".
- **A script is told for a comprehension level and a pass.** The level is one of `pleb`, `able-seaman`, `journeyman`,
  `shipwright`; a script says for whom it was written, and whoever runs it says who is there. It is only labelled: nothing
  follows from it yet. The pass is about the work the script is a part of, not about the person: the context above the
  script says whether this is the first trip through it or a repeat.
- **What explains is marked for the first pass only,** where it is written. A repeat leaves it out, and the person can
  ask to have a step explained again.
- **Three modes are named and nothing is built for them:** review, tutoring, rehearsal. The pass is the first thing that
  tells two runs of a script apart.

**How.** graphkit-core `sequence/` (the script, the run, the track), `sequence/telling.py` (`read_script` takes what the
context above says, `Telling`) and `options/entries.py`. A script marks what only a first pass says with
`<first>...</first>`.

**What it does not do.** Only four ways of getting lost are noticed. The run is one class and is not split yet.

**Takes the place of** D49 (no longer proposed) and D93 (no longer provisional). **Amends** D105, point 5: a pick that is
not open is refused when the script is read, not when its step is reached.

## D110. The presenter's window is for the second screen — 2026-12-31

**Context.** D49 proposed it; D96 and D100 shaped it in live reviews.

**Decided by the owner.**
- **It is for the second screen** and is never drawn on the main window: the scriptpath, the present step with its words,
  what comes next, the voice's words, the time, the answer box. It has no button for a verdict.
- **One thing is amber at a time:** the words while they are read, then what is to be done or the question with its
  answer box, then the button that goes on.
- **A large button goes on, and so does the space bar,** except in the answer box. The button does not hurry who types,
  and saves first while something typed is not saved. "Clear comment" empties the box.
- **A step with a question stands in the person's lane.**
- **The switch for the quiet zones is here for now.** The menu of the speaking box has one too (D114), and both say the
  same.

**How.** graphkit-core `sequence/presenting.py` (the attention, the button's times); qt-graphkit `widgets/presenter.py`;
the host opens it. Its card wears the look the person chose, the same as the box (chosen in the build). There are no radio
buttons for it.

**What it does not do.** It was not tried on a real second screen yet.

**Takes the place of** D49, point 4, D96 and D100. **Amends** D99 and D103: the look is a person's setting, reached from
the options of the box or of the scriptpath.

## D111. Words that follow the voice — 2026-12-31

**Context.** D98 to D102 grew this in five steps.

**Decided by the owner.**
- **The emphasis glides with the voice:** the next word rises, the heard one is strongest, and three behind it sink.
- **The voice's own words glide in the box in the main window,** where the eye belongs. In the presenter's window they
  are smaller, for reference.
- **The box says who speaks, and a mark moves with the voice.**
- **Amber is only for where to look.**

**How.** graphkit-core `talk/` (timing, emphasis, loudness) and `speaking_box/forms.py` (the bars of the small form).
qt-graphkit `widgets/spoken.py` and `voice_mark.py`. Letters are thickened where they stand, so no line shifts. A voice
that tells no word times is followed sentence by sentence.

**What it does not do.** The delay of a loudspeaker is set by hand, not measured.

**Takes the place of** D98, D99 (the emphasis), D100 (the strengths), D101 and D102.

## D112. The scriptpath in both windows, a described component in the main window — 2026-12-31

**Context.** D97 made the top of the presenter's window one card; D105 to D107 put it into the main window, let it show
through, and folded it. There it was built beside the component patterns (D88 to D90).

**Decided by the owner.**
- **One card, the scriptpath,** in both windows: a title bar, two lanes (the voice's and the person's), the names of the
  steps, the moves in a box of their own. The strip is blue.
- **In the main window it is a described component** of the kind floating panel. It has three levels: hidden, a narrow
  bar (icon, "step 3 [12]", Prev, Next, Done), and open. It begins as the bar.
- **A resting pointer opens it,** not one that passes by. It folds when the pointer has left. A click on free ground
  pins it open; the icon folds it.
- **In the way, it lets what is behind show through, blurred.** "Always in front" and "behind the boxes of the graph" are
  a person's setting.
- **One set of mouse moves for what floats:** drag places it, Ctrl + wheel scales it, Alt + wheel sets how much shows
  through, Ctrl + right-click shows its options.

**How.** The spec is the host's (`mwidgets/scriptpath.yaml`). qt-graphkit `widgets/path_panel.py` goes by it, with
`path_bar.py` and the card `scriptpath.py`. The rules are graphkit-core's (`floating`, `see_through`). Each mouse move is
an ask through its one door, by the hand. It tells on the one channel, has no timer of its own, and what the person set
is a value set by hand until asked again. The pointer rests 0.35 s before it opens, and not on Prev, Next or Done; it
folds 0.8 s after the pointer has left. Done leaves the script, which can be taken up again. It begins at the bottom
left of the graph.

**What it does not do.** The engine's operations do not run on it. Its lengths are its own, not the desk's one glide.

**Takes the place of** D97, D99 (the lanes and the looks), D100 (the control bar), D104 and D105 (the strip's colour, the
scriptpath in the main window), D106 (the mouse moves and the depths) and D107 (the fold). **Amends** D88 to D90: a
description can say what a component does in the way and that it opens on a resting pointer.

## D113. The screen map — 2026-12-31

**Context.** D103 made a map of the window part of the architecture.

**Decided by the owner.**
- **A map of the window is part of the architecture:** panels, elements, what is in focus and in scope, and the quiet
  zones. It is used wherever it gives value, and its limits are mended as they are met.
- **The layer that shows the quiet zones stays.** Its switch is in the presenter's window for now.

**How.** graphkit-core `screen_map.py`, with no toolkit. The display measures the window anew at each step.

**What it does not do.** It is of one window. A target under a card is not noticed. Quiet zones are the largest free
rectangles on a grid; tiling was never compared with that.

**Takes the place of** D103, as far as it is about the map.

## D114. The speaking box — 2026-12-31

**Context.** D101 to D108 grew the box in live reviews, each amending the last.

**Decided by the owner.**
- **One name: the speaking box.** It goes along with a script from step to step, never while the person reads, and
  covers nothing in scope. It holds the explanation. The question stands in the presenter's window while that is open,
  and in the box otherwise.
- **It stands at a corner around its target,** the one that faces away from the window's edges, at two distances: to the
  side and above or below.
- **Its line leaves where it is cleanest,** of eight places, and meets a side sooner than the top or bottom. A bracket
  above or below lies along the whole width. Both are fixed.
- **Its lines are calm while it moves.** The lines of the step before go when it sets out, only the target is lit on the
  way, and its line comes out once it stands. This holds inside each way of moving.
- **The person can shrink it** to a face and a few bars that move with the voice. Its size is fixed.
- **Still open, and offered in rounds:** the pace (0.45 times as long) and the two distances (1.5 and 0.75 inch).
- **It has a menu,** where the person says what folds out of it: the picks that are still open, and the quiet zones.
- **A person's settings,** opened with Ctrl + right-click on the box: how it moves (four ways; "line first" and "glides"
  are the same now), where its line ends (a bracket), what the small form shows (face and bars), and the look (rich).
- **It takes the answer itself** where no presenter's window has the question: one line until it is clicked, then three,
  with the line below the typed one kept empty and the Clear button in it. While an answer is typed the box is twice as
  wide and stays where it is, and the script waits until Enter or Clear. Enter keeps the answer and puts the answer box
  away, which then says "Saved"; taken up again it is empty, for another note.
- **It offers "Explain again"** at a step that left out what only a first pass says.
- **It can be dragged,** and stays where it was put until the next step. This is as built and not yet reviewed.
- **Scripts only.** An agent's own guiding keeps its loose pointer and its older placing. That code is fenced, not
  promoted, and first to retire.

**How.** The rules are graphkit-core's package `speaking_box/`, one module per thing: `stand`, `lines`, `travel`,
`forms`, `settings`, `notes`. In qt-graphkit the box is `widgets/speaking_box.py`, with its answer box in
`widgets/script_notes.py`, and `widgets/box_leader.py` leads it against a small interface of the display
(`widgets/scene.py`). Its travel is the arranger's. The line takes the last quarter of the time to come out
(`travel.COMES_OUT`).

**What it does not do.** It has no spec: it stays a part of the guide's display. The weights of its placing were tuned
against rehearsal pictures and are not decided one by one. A rehearsal does not show its answer box, since a rehearsal
always has both windows.

**Takes the place of** D103 (the box), D105 (pace and way), D106 (the ends), D107 (two distances, dragging) and D108 (the
lines), and of D101 and D102 as far as they name the box.

## D115. What a step refers to — 2026-12-31

**Context.** D104 to D108 added labels for what a step refers to beside its main target, and dimmed the rest as a trial.

**Decided by the owner.**
- **A secondary target has a label close against the box,** with its own line. There are three kinds: with the main
  target; equal ones in its place, numbered and strong; standing apart, calm and dotted.
- **A check box only where it is needed.** A tick means "got it": label and line go. A label that stands apart stays
  from step to step until it is ticked.
- **What is not referred to is dimmed.** This is a rule, no longer a trial. A script can turn it down or off for a step.
- **All of a graph has a frame around its nodes.**
- **Labels have their places before the options that the person has folded out,** each on the side of its own target.

**How.** graphkit-core `speaking_box/referred.py` (the kinds, where labels stand, what is dimmed, which are ticked).
qt-graphkit `widgets/referred.py` and `pointing.py` (the veil, the frame, the lines). A tick is no gate, and what was
ticked stays ticked over a pause. A step has at most three labels. Without a word of the script the rest is dimmed by 0.3.
What the person adjusts stays with the box from step to step (`Referred.adjust`), and a step's own `options` only mark
the menu.

**What it does not do.** The second use of a check box, choosing things, is not built.

**Takes the place of** D104, and of D105 to D108 as far as they are about labels.

## D116. Options fold out of what they belong to, in rounds — 2026-12-31

**Context.** D103 found a look in rounds; D105 and D106 put that into options that fold out of the box.

**Decided by the owner.**
- **Options fold out of what they belong to:** the speaking box or the scriptpath. One kind of component for both.
- **What is still being found out is asked in rounds,** when the person chooses it in the menu of the box; a step names
  the picks it is about. After "Show me" there is a new range around the pick. "Settled" closes one and folds it away;
  the menu asks it again. The last two picks can be compared.
- **An option says what it does,** and not only a value and a unit: a pace against the one it began with, a distance
  with its direction.
- **Each pick has one of three ends:** open, fixed, or a person's setting.
- **They hold entries of four kinds;** settings are built.

**How.** graphkit-core's package `options/`: `rounds` (spreads and what is picked), `fold` (where it stands), `showing`
("Show me" and "Compare", once for both owners), `entries`. qt-graphkit `widgets/options.py`, a described component of
the kind fold-out with the host's spec (`mwidgets/options.yaml`). The host keeps the picks. A pick moves nothing
under the hand. A person's settings have "Show me" and "Compare", and no "Settled".

**What it does not do.** No answers, no "more about this", no jumps yet.

**Takes the place of** D105 (the bubble) and D106 (the rounds), and of D103, D107 and D108 as far as they are about
options. **Amends** D88: the kind fold-out.

## D117. The rehearsal: one check per unit — 2026-12-31

**Context.** D93 and D94 made the rehearsal the check before a person is asked. One check was added per round of
reviews, in one tool.

**Decided by the owner.**
- **A live review is rehearsed** at the size of the person's screen, hidden, by a stand-in, in a play-pen only.
- **It checks the voice:** every line is recorded ahead, said by the chosen voice, and heard back.
- **One check per unit:** the box, its lines, the labels, the options, the scriptpath and its fold, dragging, the mouse
  moves, the voice. A check asks only what a component offers in public.

**How.** The app's package `rehearsal/` (the tool, the play-pen, the stand-in, `checks/`); `python -m
qt_graphkit_app.script_check` starts it as before. The rules of the voice check are graphkit-core's (`talk/proof.py`).
At a step that names picks the stand-in chooses them in the menu of the box, as a person does, and it fails where
options are folded out that nobody asked for. At each step it looks whether the box offers "Explain again" where a
repeat left something out. A rehearsal can be run as a repeat pass.

**What it does not do.** It sees that something changed, not that it is the right thing: somebody looks at the pictures.
It does not compare pictures, and they are not the same from run to run. It needs KWin for the invisible desktop.

**Takes the place of** D94, and of D93 as far as it is about the rehearsal.

## D118. The Explorer's section Frontiers is called Workshop — 2026-12-28 (written 2026-12-31)

**Context.** On 2026-12-28 the owner took the word Frontier back for work at the leading edge, ours or others' (cadcam-kg glossary,
Maturity; ADR 0008's note of that day). The place where experiments live, and the Explorer's section that gathers unfinished work
(D82, points 5 and 6), needed another name.

**Decision.**
1. **The section is called Workshop.** A rename only: what it lists, what each line opens and every shortcut stay as they are.
2. **D82's points 5 and 6 are read with Workshop for Frontiers** from now on. D82 keeps its words.
3. **In graphkit-core** (`projection.app_sections`, `projection.sections`): `WORKSHOP`, `WorkshopPiece`, `workshop_rows`,
   `Sections(workshop=...)`; the acts `open-workshop` and `choose-workshop`; the rows' keys `workshop|<key>`.
4. **The old names stay only until qt-graphkit-app has followed:** `FRONTIERS`, `Frontier` and `frontier_rows` as aliases, and for a
   host that still passes its pieces as `frontiers` the acts and row keys it answers to. The last step of the app's brief of
   2026-12-28 takes them out.
5. **A section left unfolded and saved as `"frontiers"` is read as `"workshop"`** (`sections.kept_sections`), and this stays: it is a
   person's saved state, not a name in code. Only the new key is written.
6. **`frontier` for the edge of a search** in a graph walk is the ordinary word and is left alone.

## D119. The selected node's properties are off until they are switched on — 2026-12-31

**Context.** The Properties panel (D27) came up with every selected node, as a card over the graph or as a side panel. The owner wants
to come back and work on it; until then it is a distraction.

**Decided by the owner.**
1. **Off by default, in both forms.** Selecting a node shows no properties, neither the card nor the side panel.
2. **A tick brings it back:** *Show the selected node's properties* in the settings window, beside *Float over the graph*. It starts
   off for everyone; a settings file from before has no such line and reads as off.

**How.**
- **graphkit-core:** the setting `properties_shown`, false by default (`settings.store`).
- **qt-graphkit:** `GraphWidget(properties_shown=...)` and `set_properties_shown`. The component itself still shows the panel unless
  its host says otherwise, so the other hosts are as they were. Off, the panel still knows the selected node, and is there at once
  when it is switched on. Floating or docked (D27) and giving way to code or a change (`hold_properties`) work as before under it.
- **qt-graphkit-app:** passes the setting at the start and when the settings change, and has the tick.

**To look at again:** when the panel is worked on.

## D120. A step offers answers, and the button says Save while one is typed — 2026-12-31

**Context.** The owner went through two live reviews in one window and typed every answer into the speaking box. Most answers were
"yes", often with a refinement in a second note. Once an answer was typed and Next was pressed without Enter: the note was kept, but
nothing said so, and it was typed again at the next step.

**Decided by the owner.**
- **Offered answers are tried in the options of the speaking box,** first for questions that are answered with yes or no.
- **They fold out of the box by themselves,** when the question is asked, above any pick that is adjusted. This is an exception, for
  answers only, to "a step folds nothing out by itself" (D114): an answer behind the menu would be more work than typing it.
  Settings stay behind the menu.
- **One click keeps an answer and the script goes on:** one click for every yes.
- **The button Next reads Save once an answer is typed,** keeps it on a click without going on, and reads Next again.
- **After the live review of the first cut** (the same day), where one answer had a pencil after its words and took a comment:
  - **The pencil is a button of its own beside the answers, and it toggles.** While it is on, the answer that is clicked is kept, the
    answer box is put in use, and the step stays; what is typed then is kept with the answer. It is off again at each question. A
    script no longer says which answer takes a comment. What is typed without clicking an answer is the whole answer.
  - **What folds out of the box stands below it,** at its left end or its right end, else beside it, and not above. Answers and picks
    alike.
  - **The line comes out of the box one and a half times as fast.** The box's own travel is right as it is.

**How.**
1. **A step names its answers among its options:** `{ kind = "answer", says = "No" }` (graphkit-core `options.entries`; the kind is
   built now). An answer needs a question, and no two say the same. They are no setting: not asked in rounds, not remembered from
   step to step. An entry with `comment` is refused, with the reason.
2. **Only where the box takes the answer itself** (`speaking_box.offers`): a host keeps answers, and no other window has the question.
   While the presenter's window is open none are offered.
3. **What is kept** (`sequence.answers`): a line of the answers file as before, with two more fields, `chosen` and `comment`; `answer`
   is both, as a person would write it ("No: the letters are too small"). A typed note has neither field. An answer is kept when it
   is clicked, and again with its comment when that is kept, so nothing is lost if the script is left between the two; the last
   line counts, as with typed notes.
4. **The step stays** after an answer with the pencil on, and where the step waits for something else than Next.
5. **Save** (`speaking_box.notes`): the button reads it while the answer box holds words that are not kept. It is as wide for either
   word. Every other way of going on keeps what was typed, as before. The presenter's window had this rule already (D100), in its
   own words, and is left as it is.
6. **The chosen answer is marked,** in the colour of what it folds out of, also when the person comes back to the step.
7. **Where it stands** (`options.fold`): below the box; beside it where below is outside the window, on a label or a line, or over
   more than a little of what is there, and there not higher than the box; above it only at the last, where below and beside would
   lie on a line or on something that is meant.
8. **The line** (`speaking_box.travel.COMES_OUT`): two elevenths of the whole time, which is two ninths of the time the box travels;
   it was a third of that.
9. **A rehearsal can be run in one window** (`--one-window` with `--screen`): only then the box has the questions. It checks that
   the answers fold out by themselves, with a place of their own and not above the box, that each is kept as it says, that the
   pencil puts the answer box in use and goes off again, and the three states of the button. The stand-in takes the first answer,
   as a person who says yes does.

**What it does not do.** No offered answers in the presenter's window. "More about this" and jumps are still data only. A fold-out
as wide as the box ("across the bottom") is not built: nothing says yet when it would be that and not at one end. The owner's
thought of a whole card of answers (radio buttons, check boxes) is an idea for later.

**Reviewed.** The owner went through `examples/speaking-box/scripts/offered-answers.toml` twice on 2026-12-31, in one window, and
said after the second time that all of it is satisfied. Said then and not built: a question that is answered with one click
asks for one thing, so a script should not call its choices "two answers"; and going on by itself after Enter on a typed answer,
with a switch for it in the menu of the box.
**Amends** D114 (what folds out by itself, where it stands, the button of the answer box, the time the line takes to come out)
and D116 (answers are built).

**Changed by the owner (2027-01-02), after a live review in one window:** Enter on a typed answer keeps it and goes on to the next
step, and a click on Save does the same ("the save button still moves you to next"). This replaces "keeps it on a click without
going on" above. Where the step waits for something else than Next (a press in the window), the answer is kept and the step
stays, as point 4 says. With the pencil on, the step stays after the click on the answer and goes on at Enter or Save on the
comment. The rule is `speaking_box.notes.goes_on`. The presenter's window is not changed: there Enter and Save keep the answer
and the space bar goes on.

## D121. A letter in a circle on each thing a quick note is about — 2026-12-31

**Context.** A quick note takes several things with it: the nodes selected in the graph, and the parts of the window that were
chosen or picked (D85, D86). They were outlined and listed by name, so the words of a note could not point at one of them. In the
second live review of offered answers (D120) the owner asked for answers made of things on the screen and words about them.

**Decided by the owner.**
- **A baby step: the emblem, and quick notes only.** A guide script's question that asks the person to select things of one kind is
  the step after.
- **The emblem is a letter inside a circle with a modest pastel ground.** No brackets, so that it is not taken for one of the
  bracket notations.
- **The note keeps which letter stood for which thing.** A letter stays as given while the note is open, and is not handed out again
  when its thing is detached.

**How.**
1. **The rule is graphkit-core's** (`emblems`): letters in the order things are attached, a to z and then aa; a thing that is
   attached again has its letter back; a note that is taken up again goes on from the letters it had. `Note.letters` is letter to
   thing, a node as `node:<id>`, in the queue and in the Markdown the design loop reads.
2. **Drawn here** (`widgets/emblems.py`): a circle on the top left corner of its thing, half on it, whole in the window, and a click
   goes through it. Its colours are design values (`design.EMBLEM`), the same in every scheme.
3. **The note's card** lists what is attached with the letters, each in a circle as a character, looks five times a second at what
   is selected and where each thing is, and takes every circle away when it is put away. A host says where a thing is
   (`NoteCard.where`).
4. **Marks** (D39) are numbers that the person or an agent puts on things, and stay as they are.

**What it does not do.** A letter typed in the note is not a link, and nothing checks that the words use a letter that exists. A
thing that cannot be seen (a node that is scrolled away, a card that is closed) has no circle until it can.

## D122. A question asks the person to select some nodes, each with a letter — 2026-12-31

**Context.** D121 put a letter in a circle on each thing a quick note is about. The idea behind it was an answer made of things on
the screen and words about them, asked for by a guide script's question.

**Decided by the owner.**
- **One question of a script asks the person to select nodes** from a list the script gives, and those nodes are lit.
- **Exactly so many** as the script says, and the script goes on only then.
- **Each node that is selected has its letter in a circle,** the emblem of D121, and the answer refers to the nodes by letter.
- **Each selected node also has a label close against the speaking box** (added while the first cut was reviewed): on the side of
  its node, with a line to it, reading its letter, a bracket and its name ("a) Shapes"), and a cross that takes that one back.

**How.**
1. **In a step:** `select = { of = ["node:shapes", "node:sketch", "node:paths"], count = 2 }` (graphkit-core
   `speaking_box.selecting`). It needs a question and `wait = "next"`, and does not stand beside offered answers.
2. **Lit:** the nodes to select from are among what the step is about, so the veil leaves them as they are and dims the rest, and
   the speaking box covers none of them.
3. **A click in the graph is for the selection** while the script leads and such a question is asked: on a lit node it selects it or
   takes it back, elsewhere it does nothing. The graph's own selection is left alone, and the click does not pause the script. When
   as many are selected as are asked for, one more is not taken.
4. **Going on:** the step needs the target `selection:full` (D87). Until it is there, Next says what is asked, "Select 2 of the 4
   lit nodes first", with the choice to wait or to go on without. What was selected stays while that is said.
5. **What is kept** (`sequence.answers`): the answer's line has `selected`, letter to node. A host is told when the selection changes
   (`GuideDisplay.on_selected`) and asks what is selected (`selected`, `selected_says`); a stand-in selects through the same door
   (`selectable`, `select_node`).

6. **The labels** are a step's labels (D104) of one more kind (`widgets.referred.Chosen`): they have their places with the others,
   before the options, and a click on one does not pause the script.

7. **After the live review of the first cut** ("other than that this was perfect"): each node that may be selected has a thin amber
   outline, since leaving it undimmed did not say enough; and the emblem is the guide's own, for quick notes too: an amber letter
   on a dark ground with an amber edge, a box with round corners, 15% smaller. This changes D121's pale circle.

**What it does not do.** Only nodes can be selected, not rows or buttons. A letter typed in the answer is not checked against the
letters that exist.

**Reviewed.** The owner went through `examples/speaking-box/scripts/select-nodes.toml` in one window on 2026-12-31, asked for the
labels and for the changes of point 7, and then had the brief closed and "provisional" taken off this entry.
