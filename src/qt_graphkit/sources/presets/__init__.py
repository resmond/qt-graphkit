"""Ready-made ``Neo4jMapping``s for known graph schemas, by name."""

from qt_graphkit.sources.presets.codegraph import CODEGRAPH

PRESETS = {CODEGRAPH.name: CODEGRAPH}

__all__ = ["CODEGRAPH", "PRESETS"]
