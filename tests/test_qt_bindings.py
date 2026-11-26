from qt_graphkit import _qt


def test_qtpy_uses_pyside6_in_dev():
    assert _qt.API_NAME == "PySide6"


def test_nodegraphqt_shares_the_binding(qtbot):
    from qt_graphkit.view._engine import NodeGraphQt

    assert _qt.check_bindings() == {"qtpy": "PySide6", "Qt.py": "PySide6"}
    graph = NodeGraphQt.NodeGraph()
    qtbot.addWidget(graph.widget)
    assert graph.widget is not None


def test_mismatch_is_reported(monkeypatch):
    import sys
    import types

    fake = types.ModuleType("Qt")
    fake.__binding__ = "PyQt5"
    monkeypatch.setitem(sys.modules, "Qt", fake)
    try:
        _qt.check_bindings()
    except _qt.BindingMismatchError as exc:
        assert "Qt.py=PyQt5" in str(exc)
    else:
        raise AssertionError("expected BindingMismatchError")
