"""Embeddable widgets: ``GraphWidget`` (scene, property panel, status) and ``PropertyPanel``, and a
``WorkingsWindow`` (D32)."""

from qt_graphkit.widgets.graph_widget import GraphWidget, describe_expansion, describe_load
from qt_graphkit.widgets.property_panel import PropertyPanel
from qt_graphkit.widgets.workings import WorkingsWindow

__all__ = [
    "GraphWidget",
    "PropertyPanel",
    "WorkingsWindow",
    "describe_expansion",
    "describe_load",
]
