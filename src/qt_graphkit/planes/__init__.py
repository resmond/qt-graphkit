"""Planes in space: the stack arrangement's OpenGL painter and its usable planes (D70, provisional).

Everything here that knows OpenGL is behind this one door. Nothing else in qt_graphkit imports
this package by name (import-linter enforces it); ``qt_graphkit.widgets.arrangement`` reaches it
through ``importlib`` only when a stack is asked for, so with OpenGL or numpy missing, or the
settings' ``arrangements_space`` off, every other view works and a stack falls back to flat.
Taking planes in space out later is deleting this package.

Importing this module loads nothing heavy: ``why_not()`` tries the parts, ``make_stack()`` builds.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any


def why_not() -> str:
    """Why planes cannot be drawn here ("" when they can)."""
    try:
        import numpy  # noqa: F401

        from qt_graphkit import _qt_gl  # noqa: F401
    except Exception as exc:  # noqa: BLE001 - any failure means no planes, with its reason
        return f"no OpenGL painter here ({type(exc).__name__}: {exc})"
    return ""


def make_stack(arranger, views: Sequence[Any], tints: Sequence[str], parent=None):
    """The stack's widget: one plane per layer, each showing ``views[depth]``."""
    from qt_graphkit.planes.stack import StackView

    return StackView(arranger, views, tints, parent)
