"""Preset for codegraph's Neo4j (github.com/resmond/codegraph): C++/Python facts, the lifted
FreeCAD type system, refactor proposals. Schema: cadcam-kg core/schema/code_analysis.yaml and
targets/freecad/schema/freecad.yaml. cadcam-kg's documentation layer (:KgDoc) is left out.
"""

from __future__ import annotations

from qt_graphkit.model import EdgeType
from qt_graphkit.sources.neo4j import LabelMap, NamedQuery, Neo4jMapping
from qt_graphkit.sources.protocol import QuerySpec

CPP, PY, FC, FILE, META = "#a06030", "#5a7ab0", "#3a6ea5", "#6a6a6a", "#8a5a9a"

LABELS = (
    # C/C++ symbols: one kind label each, on top of :Symbol (most specific first)
    LabelMap("Function", "Function", "usr", "qname", CPP),
    LabelMap("Class", "Class", "usr", "qname", "#b0703a"),
    LabelMap("Namespace", "Namespace", "usr", "qname", "#7a6040"),
    LabelMap("Field", "Field", "usr", "qname", "#906848"),
    LabelMap("Variable", "Variable", "usr", "qname", "#906848"),
    LabelMap("Type", "Type", "usr", "qname", "#906848"),
    LabelMap("Enum", "Enum", "usr", "qname", "#906848"),
    LabelMap("External", "External", "usr", "name", "#5a5a5a"),
    LabelMap("Symbol", "Symbol", "usr", "qname", CPP),
    # FreeCAD type system (cg-lift-types, cg-scan-types)
    LabelMap("DocumentObjectType", "DocumentObjectType", "type_name", "type_name", FC),
    LabelMap("ExtensionType", "ExtensionType", "type_name", "type_name", "#4a8aa5"),
    LabelMap("ViewProviderType", "ViewProviderType", "type_name", "type_name", "#3a8a7a"),
    LabelMap("PropertyType", "PropertyType", "type_name", "type_name", "#5a8a3a"),
    LabelMap("Workbench", "Workbench", "name", "menu_text", "#2a5a95"),
    # Python
    LabelMap("PyFunc", "PyFunc", "id", "id", PY),
    LabelMap("PyClass", "PyClass", "id", "id", "#4a6aa0"),
    LabelMap("PyModule", "PyModule", "id", "id", "#3a5a90"),
    LabelMap("PyExternal", "PyExternal", "id", "id", "#5a5a5a"),
    # files, modules, runs, proposals
    LabelMap("File", "File", "path", "path", FILE),
    LabelMap("Module", "Module", "name", "name", FILE),
    LabelMap("Run", "Run", "id", "id", META),
    # cg-annotations overlay: :Annotation:RefactorProposal -[:PROPOSAL_TARGETS]-> :Symbol
    LabelMap("RefactorProposal", "RefactorProposal", "id", "symbol", META),
)

EDGES = tuple(
    EdgeType(t)
    for t in (
        "CALLS",
        "CONTAINS",
        "INHERITS",
        "OVERRIDES",
        "USES_TYPE",
        "DECLARED_IN",
        "INCLUDES",
        "IMPORTS",
        "CO_CHANGED",
        "DERIVES_FROM",
        "HAS_EXTENSION",
        "DECLARES_PROPERTY",
        "HAS_VIEW_PROVIDER",
        "IMPLEMENTED_BY",
        "BASED_ON",
        "PROVIDES_TYPE",
        "PROPOSAL_TARGETS",
        "GUI_CLASS",
    )
)


def _q(name: str, title: str, params: tuple[str, ...], doc: str, cypher: str) -> NamedQuery:
    return NamedQuery(QuerySpec(name, title, params, doc), cypher.strip())


QUERIES = (
    _q(
        "class",
        "Class by name",
        ("name",),
        "A defined C++ class by qualified name.",
        """
MATCH (n:Class) WHERE n.qname = $name AND n.def RETURN n LIMIT $limit""",
    ),
    _q(
        "search",
        "Find symbols",
        ("text",),
        "Defined C++ symbols whose name contains text.",
        """
MATCH (n:Symbol) WHERE n.def AND n.qname CONTAINS $text
RETURN n ORDER BY size(n.qname), n.qname LIMIT $limit""",
    ),
    _q(
        "callers",
        "Callers of a function",
        ("qname",),
        "A function (all overloads) and its callers.",
        """
MATCH (f:Function) WHERE f.qname = $qname
OPTIONAL MATCH (c:Function)-[:CALLS]->(f)
WITH collect(DISTINCT f) + collect(DISTINCT c) AS ns
UNWIND ns AS n RETURN DISTINCT n LIMIT $limit""",
    ),
    _q(
        "class_callers",
        "A class, its methods and their callers",
        ("name",),
        "The Phase 1d milestone view: a class, its member functions and who calls them.",
        """
MATCH (k:Class) WHERE k.qname = $name AND k.def
OPTIONAL MATCH (k)-[:CONTAINS]->(m:Function)
OPTIONAL MATCH (c:Function)-[:CALLS]->(m)
WITH collect(DISTINCT k) + collect(DISTINCT m) + collect(DISTINCT c) AS ns
UNWIND ns AS n RETURN DISTINCT n LIMIT $limit""",
    ),
    _q(
        "type_hierarchy",
        "FreeCAD type hierarchy",
        ("type",),
        "A FreeCAD object type and its DERIVES_FROM ancestors.",
        """
MATCH p = (t:DocumentObjectType {type_name: $type})-[:DERIVES_FROM*0..]->(:DocumentObjectType)
UNWIND nodes(p) AS n RETURN DISTINCT n LIMIT $limit""",
    ),
    _q(
        "properties",
        "Properties of a FreeCAD type",
        ("type",),
        "A FreeCAD type and the property types it and its ancestors declare.",
        """
MATCH (t {type_name: $type}) WHERE t:DocumentObjectType OR t:ViewProviderType OR t:ExtensionType
OPTIONAL MATCH (t)-[:DERIVES_FROM*0..]->()-[:DECLARES_PROPERTY]->(p:PropertyType)
WITH collect(DISTINCT t) + collect(DISTINCT p) AS ns
UNWIND ns AS n RETURN DISTINCT n LIMIT $limit""",
    ),
    _q(
        "workbench",
        "Workbench and its object types",
        ("name",),
        "A workbench (registered name, e.g. PartDesignWorkbench) and the types it provides.",
        """
MATCH (w:Workbench {name: $name})
OPTIONAL MATCH (w)-[:PROVIDES_TYPE]->(t)
WITH collect(DISTINCT w) + collect(DISTINCT t) AS ns
UNWIND ns AS n RETURN DISTINCT n LIMIT $limit""",
    ),
)

CODEGRAPH = Neo4jMapping(
    name="codegraph",
    labels=LABELS,
    edge_types=EDGES,
    exclude_labels=frozenset({"KgDoc"}),
    queries=QUERIES,
)
