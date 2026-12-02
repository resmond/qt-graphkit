"""The single Qt import point for qt_graphkit (decision D3: QtPy).

Every other module imports Qt classes from here, never from ``qtpy``, ``PySide6``,
``PyQt5``, ``PyQt6`` or ``Qt`` directly (import-linter enforces this), so switching
shims later means rewriting this one module.

Importing this module before NodeGraphQt also tells Qt.py (NodeGraphQt's shim) to use
the binding QtPy picked, unless QT_PREFERRED_BINDING is already set.
"""

from __future__ import annotations

import os
import sys

import qtpy
from qtpy import QtCore, QtGui, QtNetwork, QtWidgets
from qtpy.QtCore import Qt, Signal, Slot

API_NAME: str = qtpy.API_NAME
os.environ.setdefault("QT_PREFERRED_BINDING", API_NAME)

__all__ = [
    "API_NAME",
    "BindingMismatchError",
    "Qt",
    "QtCore",
    "QtGui",
    "QtNetwork",  # hosts' local sockets (qt-graphkit-app's editor link, D18)
    "QtWidgets",
    "Signal",
    "Slot",
    "check_bindings",
]


class BindingMismatchError(RuntimeError):
    """Two Qt compatibility layers in this process picked different bindings."""


def check_bindings() -> dict[str, str]:
    """Return the binding used by each loaded Qt layer; raise if they differ.

    Layers checked: QtPy (ours), Qt.py (NodeGraphQt's) and PyQtGraph's, when loaded.
    """
    found = {"qtpy": API_NAME}
    qt_dot_py = sys.modules.get("Qt")
    if qt_dot_py is not None and getattr(qt_dot_py, "__binding__", None):
        found["Qt.py"] = qt_dot_py.__binding__
    pg_qt = sys.modules.get("pyqtgraph.Qt")
    if pg_qt is not None and getattr(pg_qt, "QT_LIB", None):
        found["pyqtgraph"] = pg_qt.QT_LIB
    if len(set(found.values())) > 1:
        detail = ", ".join(f"{layer}={binding}" for layer, binding in found.items())
        raise BindingMismatchError(
            f"Qt layers disagree on the binding ({detail}). Set QT_API and "
            "QT_PREFERRED_BINDING to the host's binding before importing qt_graphkit."
        )
    return found
