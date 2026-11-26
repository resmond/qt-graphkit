"""Loads NodeGraphQt after qt_graphkit._qt, so Qt.py picks the host's binding."""
# ruff: noqa: I001  (import order is the point of this module)

from qt_graphkit import _qt  # noqa: F401  (must run before NodeGraphQt imports Qt.py)

import NodeGraphQt  # noqa: E402

__all__ = ["NodeGraphQt"]
