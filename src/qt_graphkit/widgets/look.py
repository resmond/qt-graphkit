"""How the design table reaches Qt (D79, ``docs/style-guide.md``).

A host gives its application one palette made from ``design.COLOURS`` (``wear``); whatever asks Qt's
palette then follows the app, not the desktop. A widget with a sheet of its own takes its colours
from the scheme it stands in (``scheme_at``) and draws again when that changes (``follow``), so it
also fits a host with colours of its own, such as FreeCAD.

The size of all text around the graph comes the same way (``set_text``, ``text_k``): who follows the
scheme draws again when it changes. ``calm_wheel`` is the rule for the wheel over a control.
"""

from __future__ import annotations

from collections.abc import Callable
from functools import cache
from pathlib import Path

from graphkit_core.mwidget import design as D

from qt_graphkit._qt import QtCore, QtGui, QtWidgets, Signal

ICONS = Path(__file__).parents[1] / "icons"  # Lucide's, with its licence beside them
SIZES = (16, 20, 24, 32, 48)  # px an icon is drawn at: sharp at the sizes in use
LINE = 1.75  # an icon's line, of 24: one width for all of them
# the signs our buttons are written with (their text, kept for a screen reader), as icons
SIGNS = {
    "⋯": "ellipsis", "×": "x", "−": "minus", "+": "plus", "◱": "minimize-2", "◳": "maximize-2",
    "⇱": "picture-in-picture-2", "⇲": "panel-left", "⌂": "house", "⇗": "external-link",
    "⤢": "expand", "↻": "rotate-cw", "⇡": "arrow-up",
}  # fmt: skip
DARK_BELOW = 128  # a ground less light than this is a dark one


class _Text(QtCore.QObject):
    changed = Signal()
    k = 1.0


_TEXT = _Text()


def text_k() -> float:
    """The size of text around the graph, against the usual one."""
    return _TEXT.k


def set_text(k: float) -> None:
    """Another size for all text around the graph; whoever follows the look draws again."""
    if k != _TEXT.k:
        _TEXT.k = k
        _TEXT.changed.emit()


def calm_wheel(widget: QtWidgets.QWidget, event: QtCore.QEvent) -> bool:
    """For an event filter: the wheel turns a drop-down, a number or a slider only once it was
    clicked on; else it goes to what is around it, which scrolls. True: the event is dealt with."""
    if not isinstance(
        widget, QtWidgets.QComboBox | QtWidgets.QAbstractSpinBox | QtWidgets.QAbstractSlider
    ) or isinstance(widget, QtWidgets.QScrollBar):
        return False
    if event.type() == QtCore.QEvent.Type.Wheel and not widget.hasFocus():
        event.ignore()
        return True
    policy = QtCore.Qt.FocusPolicy
    if event.type() == QtCore.QEvent.Type.Show and widget.focusPolicy() == policy.WheelFocus:
        widget.setFocusPolicy(policy.StrongFocus)  # else the wheel itself gives it the focus
    return False


def qt_palette(scheme: str) -> QtGui.QPalette:
    """Qt's palette in a scheme of the table; what is not available is faded."""
    roles, group = QtGui.QPalette.ColorRole, QtGui.QPalette.ColorGroup
    made = QtGui.QPalette()
    for name, colour in D.qt_roles(scheme).items():
        role = getattr(roles, name, None)  # ``Accent`` came with Qt 6.6
        if role is not None:
            made.setColor(role, QtGui.QColor(colour))
    faded = QtGui.QColor(D.colour(scheme, "faded"))
    for role in (roles.WindowText, roles.Text, roles.ButtonText, roles.HighlightedText):
        made.setColor(group.Disabled, role, faded)
    return made


def app_sheet(scheme: str, density: str = "comfortable") -> str:
    """The sheet for a whole application: menus, tool tips, buttons, tick boxes. Panels and cards
    have nearer ones."""
    return D.app_qss(scheme, density) + D.controls_qss(scheme)


def wear(app: QtWidgets.QApplication, scheme: str, more: str = "") -> None:
    """The whole application in one scheme, whatever the desktop's own colours are. ``more`` is
    the host's own sheet. Nothing happens when it is worn already: a sheet costs every widget."""
    sheet = app_sheet(scheme) + more
    if app.property("worn") == scheme and app.styleSheet() == sheet:
        return
    app.setStyleSheet("")
    app.setStyle("Fusion")  # the same shapes on every desktop
    app.setPalette(qt_palette(scheme))
    app.setStyleSheet(sheet)
    app.setProperty("worn", scheme)


def scheme_of(palette: QtGui.QPalette) -> str:
    """The scheme whose table a palette is nearest to: one of ours exactly, else dark or light."""
    ground = palette.window().color()
    for scheme in D.SCHEMES:
        if ground.name() == D.colour(scheme, "surface"):
            return scheme
    return "dark" if ground.lightness() < DARK_BELOW else "light"


def scheme_at(widget: QtWidgets.QWidget | None = None) -> str:
    """The scheme a widget stands in (None: the application's)."""
    return scheme_of(widget.palette() if widget is not None else QtWidgets.QApplication.palette())


class _Follow(QtCore.QObject):
    def __init__(self, widget: QtWidgets.QWidget, draw: Callable[[str], None]) -> None:
        super().__init__(widget)
        self.widget, self.draw, self.scheme = widget, draw, scheme_at()
        widget.installEventFilter(self)
        _TEXT.changed.connect(self._size)
        draw(self.scheme)

    def _size(self) -> None:
        QtCore.QTimer.singleShot(0, self, lambda: self.draw(self.scheme))  # not in a click on it

    def eventFilter(self, obj, event) -> bool:  # noqa: N802 - Qt override
        kinds = QtCore.QEvent.Type
        if event.type() in (kinds.PaletteChange, kinds.ApplicationPaletteChange):
            QtCore.QTimer.singleShot(0, self, self._look)  # not while Qt applies it
        return False

    def _look(self) -> None:
        now = scheme_at()
        if now != self.scheme:
            self.scheme = now
            self.draw(now)


def follow(widget: QtWidgets.QWidget, draw: Callable[[str], None]) -> _Follow:
    """Call ``draw(scheme)`` now, and whenever the application changes to another scheme or
    another text size."""
    return _Follow(widget, draw)


def _drawn(name: str, colour: str, size: int) -> QtGui.QPixmap:
    text = (ICONS / f"{name}.svg").read_text(encoding="utf-8")
    text = text.replace("currentColor", colour).replace(
        'stroke-width="2"', f'stroke-width="{LINE}"'
    )
    data = QtCore.QBuffer()
    data.setData(text.encode())
    data.open(QtCore.QIODevice.OpenModeFlag.ReadOnly)
    reader = QtGui.QImageReader(data, b"svg")
    reader.setScaledSize(QtCore.QSize(size, size))
    return QtGui.QPixmap.fromImage(reader.read())


@cache
def icon(name: str, scheme: str) -> QtGui.QIcon:
    """An outline icon of the one family: quiet, brighter under the pointer, blue when chosen."""
    made, modes, on = QtGui.QIcon(), QtGui.QIcon.Mode, QtGui.QIcon.State.On
    c = D.COLOURS[scheme]
    for size in SIZES:
        made.addPixmap(_drawn(name, c["text-dim"], size))
        made.addPixmap(_drawn(name, c["title"], size), modes.Active)
        made.addPixmap(_drawn(name, c["faded"], size), modes.Disabled)
        for mode in (modes.Normal, modes.Active):
            made.addPixmap(_drawn(name, c["accent-text"], size), mode, on)
    return made


def wear_icon(button: QtWidgets.QAbstractButton, name: str = "") -> None:
    """Show a button's sign (``SIGNS``) or the icon of this name, in the scheme worn now and
    after it changes. The button keeps its text, unseen. Call it again when the sign changes."""
    name = name or SIGNS[button.text()]
    known = button.property("icon-name") is not None
    button.setProperty("icon-name", name)
    if isinstance(button, QtWidgets.QToolButton):
        button.setToolButtonStyle(QtCore.Qt.ToolButtonStyle.ToolButtonIconOnly)
    if known:
        button.setIcon(icon(name, scheme_at()))
    else:
        follow(button, lambda s: button.setIcon(icon(str(button.property("icon-name")), s)))


__all__ = [
    "SIGNS",
    "app_sheet",
    "calm_wheel",
    "follow",
    "icon",
    "qt_palette",
    "scheme_at",
    "scheme_of",
    "set_text",
    "text_k",
    "wear",
    "wear_icon",
]
