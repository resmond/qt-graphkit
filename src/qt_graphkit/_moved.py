"""Re-exports for modules that moved to graphkit-core (D20).

``qt_graphkit.model`` and ``qt_graphkit.sources`` (and their submodules) are the very same module
objects as ``graphkit_core.model`` and ``graphkit_core.sources``, so classes keep one identity
whichever name imported them. Kept while qt-graphkit-freecad and qt-graphkit-linuxcnc switch
their imports; then removed. New code imports ``graphkit_core``.
"""

from __future__ import annotations

import importlib
import sys
from types import ModuleType


def alias(old: str, new: str, submodules: tuple[str, ...]) -> ModuleType:
    """Make ``old`` and each ``old.<sub>`` name the modules ``new`` and ``new.<sub>``."""
    module = importlib.import_module(new)
    sys.modules[old] = module
    for sub in submodules:
        sys.modules[f"{old}.{sub}"] = importlib.import_module(f"{new}.{sub}")
    return module
