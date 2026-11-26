# Decisions

Plan of record: https://claude.ai/artifact/CgX62Bsf13sPmqfjKStLvo (design doc and task list).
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

## D6. Host bindings — facts, 2026-11-26
FreeCAD (NUC pixi env): PySide6 6.11.3, Qt 6.11.3, QtPy 2.4.3, Python 3.13.18 — tested.
LinuxCNC 2.9.10: PyQt5; master moving to qtpy/PyQt6 — **not tested; deferred to Phase 4**, where
the plan is to contribute fixes upstream and test on a real machine.

## D7. Python support
`requires-python >= 3.11` (keeps Debian 12 LinuxCNC hosts possible); development on 3.13.
