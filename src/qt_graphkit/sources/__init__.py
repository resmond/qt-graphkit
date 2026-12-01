"""Graph sources: the ``GraphSource`` protocol and adapters (in-memory, Neo4j).

``Neo4jSource`` needs the optional extra ``qt-graphkit[neo4j]`` (the driver loads on first use).

Adapters that need a host's own modules (FreeCAD, hal, linuxcnc) live in the plug-in repos.
"""

from qt_graphkit.sources.explore import Expansion, Explorer
from qt_graphkit.sources.mapping_file import MappingError, load_mapping
from qt_graphkit.sources.memory import InMemorySource
from qt_graphkit.sources.neo4j import EdgeMap, LabelMap, NamedQuery, Neo4jMapping, Neo4jSource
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
    "EdgeMap",
    "LabelMap",
    "MappingError",
    "NamedQuery",
    "Neo4jMapping",
    "Neo4jSource",
    "load_mapping",
    "NotSupported",
    "QuerySpec",
    "SourceDescription",
]
