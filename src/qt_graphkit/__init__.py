"""qt-graphkit: a Python-scriptable, source-agnostic graph view component.

Layers (enforced by import-linter, see pyproject.toml):
    model    pure-Python graph model, no Qt
    sources  GraphSource protocol and adapters
    view     NodeGraphQt binding (the only user of NodeGraphQt)
    api      scripting facade
    widgets  embeddable widgets for host applications
All Qt imports go through ``qt_graphkit._qt``.
"""

__version__ = "0.0.1"
