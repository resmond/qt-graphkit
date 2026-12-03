"""qt_graphkit.model and qt_graphkit.sources re-export graphkit-core (D20) for older imports."""


def test_old_names_are_the_same_modules():
    import graphkit_core.model
    import graphkit_core.sources.neo4j
    import qt_graphkit.sources.neo4j
    from qt_graphkit.model.graph import Graph
    from qt_graphkit.sources.presets import CODEGRAPH

    import qt_graphkit.model
    from qt_graphkit.sources import InMemorySource, QuerySpec

    assert qt_graphkit.model is graphkit_core.model
    assert qt_graphkit.sources.neo4j is graphkit_core.sources.neo4j
    assert Graph is graphkit_core.model.Graph
    assert InMemorySource is graphkit_core.sources.InMemorySource
    assert QuerySpec is graphkit_core.sources.QuerySpec
    assert CODEGRAPH is graphkit_core.sources.presets.CODEGRAPH
