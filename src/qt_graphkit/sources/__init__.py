"""Moved to ``graphkit_core.sources`` (D20): this name re-exports it, for older imports."""

from qt_graphkit._moved import alias

alias(
    __name__,
    "graphkit_core.sources",
    (
        "explore",
        "mapping_file",
        "memory",
        "neo4j",
        "protocol",
        "presets",
        "presets.codegraph",
    ),
)
