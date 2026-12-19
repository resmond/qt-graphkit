"""The Qt import point for OpenGL, apart from ``_qt`` so that importing qt_graphkit never loads it
(D70; FreeCAD boundaries S7: Qt only through our import points, one binding).

Only ``qt_graphkit.planes`` imports this (import-linter enforces it). Importing it fails where
the binding has no OpenGL modules; the planes report that as the reason a stack is unavailable.
"""

from __future__ import annotations

from qtpy import QtOpenGL, QtOpenGLWidgets

__all__ = ["QtOpenGL", "QtOpenGLWidgets"]
