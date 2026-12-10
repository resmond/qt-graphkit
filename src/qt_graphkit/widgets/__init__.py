"""Embeddable widgets: ``GraphWidget`` (scene, property panel, status) and ``PropertyPanel``, and a
``BackstageWindow`` (D32)."""

from qt_graphkit.widgets.backstage import BackstageWindow
from qt_graphkit.widgets.graph_widget import GraphWidget, describe_expansion, describe_load
from qt_graphkit.widgets.property_panel import PropertyPanel

__all__ = [
    "GraphWidget",
    "PropertyPanel",
    "BackstageWindow",
    "describe_expansion",
    "describe_load",
]
