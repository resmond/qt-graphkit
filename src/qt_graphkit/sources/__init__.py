"""Graph sources: the ``GraphSource`` protocol and adapters (in-memory now; Neo4j in Phase 1d).

Adapters that need a host's own modules (FreeCAD, hal, linuxcnc) live in the plug-in repos.
"""

from qt_graphkit.sources.explore import Expansion, Explorer
from qt_graphkit.sources.memory import InMemorySource
from qt_graphkit.sources.protocol import (
    DEFAULT_LIMIT,
    Capability,
    GraphEdit,
    GraphQuery,
    GraphSource,
    NotSupported,
    QuerySpec,
    SourceDescription,
)

__all__ = [
    "DEFAULT_LIMIT",
    "Capability",
    "Expansion",
    "Explorer",
    "GraphEdit",
    "GraphQuery",
    "GraphSource",
    "InMemorySource",
    "NotSupported",
    "QuerySpec",
    "SourceDescription",
]
