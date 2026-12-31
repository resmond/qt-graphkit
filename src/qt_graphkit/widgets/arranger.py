"""The one place where something waits, glides or looks again (D89, pattern 6): components ask for
it here and keep no timer or animation of their own.

- ``later`` and ``soon`` (once the event at hand is over): one wait for each name an owner gives,
  so many asks in a burst lead to one act. It ends with its owner. ``forget`` gives a name back.
- ``every``: something is looked at again and again, such as the pointer near a card.
- ``when_free``: moves things only when nothing keeps them where they are (``space.may_move``: a
  pressed mouse, a key in a box for typing), else tries again a moment later.
- ``glide``: a widget moves to its new place in the one length and the one curve of the window
  (``design.MOTION_MS``, slowing at the end); at once with "reduced motion" (``set_motion``), or
  when it is not in sight. It stands still under a pressed mouse, and goes on afterwards.
- ``run``: a share runs from nothing to all over a time, for a way that is no glide of a widget's
  geometry: the speaking box's travel with its line ahead, an unfolding, a fade. Whoever asks says
  what each share looks like (``step``) and what follows (``done``). It stands still under a pressed
  mouse and is at its end at once with "reduced motion", as a glide is. ``finish`` brings it to its
  end now (a picture is wanted), ``cancel`` leaves it where it is.
"""

from __future__ import annotations

from collections.abc import Callable

from graphkit_core.mwidget import design as D
from graphkit_core.space import may_move

from qt_graphkit._qt import Qt, QtCore, QtWidgets

AGAIN_MS = 120  # until it is tried again, when nothing may move now
GLIDE, MOTION, RUN = "arrange:glide", "motion", "arrange:run:"
# how a share goes over its time: steadily; slowing at the end, as a glide; gently at both ends
STEADY, SLOWING, GENTLE = "steady", "slowing", "gentle"
_CURVES = {
    STEADY: QtCore.QEasingCurve.Type.Linear,
    SLOWING: QtCore.QEasingCurve.Type.OutCubic,
    GENTLE: QtCore.QEasingCurve.Type.InOutCubic,
}


def kept(owner: QtCore.QObject, name: str, make: Callable[[], object] | None = None):
    """What ``owner`` keeps under that name, made when it is first asked for."""
    own = vars(owner)
    if name not in own and make is not None:
        own[name] = make()
    return own.get(name)


class _Wait(QtCore.QTimer):
    def __init__(self, owner: QtCore.QObject) -> None:
        super().__init__(owner)
        self.act: Callable[[], object] = lambda: None
        self.timeout.connect(lambda: self.act())


def _wait(owner: QtCore.QObject, name: str) -> _Wait:
    return kept(owner, f"arrange:{name}", lambda: _Wait(owner))


def later(
    owner: QtCore.QObject, name: str, ms: int, act: Callable[[], object], precise: bool = False
) -> None:
    """``act()`` once, after ``ms``. ``precise``: to the millisecond, for what goes along with a
    voice."""
    wait = _wait(owner, name)
    wait.act = act
    wait.setSingleShot(True)
    if precise:
        wait.setTimerType(Qt.TimerType.PreciseTimer)
    wait.start(ms)


def soon(owner: QtCore.QObject, name: str, act: Callable[[], object]) -> None:
    """Once the event at hand is over. Posted, not timed: it comes before Qt lays out and paints
    what the event at hand changed, where a timer would come after."""
    due = _due(owner)
    asked = name in due
    due[name] = act
    if not asked:
        QtCore.QTimer.singleShot(0, owner, lambda: due.pop(name, lambda: None)())


def _due(owner: QtCore.QObject) -> dict[str, Callable[[], object]]:
    return kept(owner, "arrange:due", dict)


def cancel(owner: QtCore.QObject, name: str) -> None:
    """What waits under that name does not come, and what runs under it stays where it is."""
    _due(owner).pop(name, None)
    if (wait := kept(owner, f"arrange:{name}")) is not None:
        wait.stop()
    if (move := kept(owner, RUN + name)) is not None:
        _halt(move)


def forget(owner: QtCore.QObject, name: str) -> None:
    """What waits under that name does not come, and the name is free again: for one who asks
    under ever new names."""
    cancel(owner, name)
    if (wait := vars(owner).pop(f"arrange:{name}", None)) is not None:
        wait.deleteLater()


def waits(owner: QtCore.QObject, name: str) -> bool:
    wait = kept(owner, f"arrange:{name}")
    return name in _due(owner) or wait is not None and wait.isActive()


def every(
    owner: QtCore.QObject, name: str, ms: int, act: Callable[[], object], precise: bool = False
) -> QtCore.QTimer:
    """Looks again every ``ms`` once it is started. ``precise``: to the millisecond, for what goes
    along with a voice."""
    wait = _wait(owner, name)
    wait.act = act
    wait.setInterval(ms)
    if precise:
        wait.setTimerType(Qt.TimerType.PreciseTimer)
    return wait


def pressed() -> bool:
    return QtWidgets.QApplication.mouseButtons() != Qt.MouseButton.NoButton


def when_free(
    owner: QtCore.QObject,
    name: str,
    act: Callable[[], object],
    typing: Callable[[], tuple[bool, float]] = lambda: (False, 0.0),
) -> None:
    """``typing()``: whether the keyboard is in a box for typing, and the seconds since a key."""

    def look() -> None:
        if may_move(pressed(), *typing()):
            act()
        else:
            later(owner, name, AGAIN_MS, look)

    soon(owner, name, look)


# ---- gliding ---------------------------------------------------------------------------------
class _Glides(QtCore.QObject):
    """What glides now, held still while the mouse is pressed."""

    def __init__(self, app: QtCore.QObject) -> None:
        super().__init__(app)
        self.now: dict[int, _Glide] = {}

    def add(self, glide: _Glide) -> None:
        if not self.now:
            self.parent().installEventFilter(self)
        self.now[id(glide)] = glide

    def gone(self, key: int) -> None:
        """It is there, or was destroyed with its widget."""
        if self.now.pop(key, None) is not None and not self.now:
            self.parent().removeEventFilter(self)

    def eventFilter(self, _obj, event) -> bool:  # noqa: N802 - Qt override
        kind, kinds = event.type(), QtCore.QEvent.Type
        if kind == kinds.MouseButtonPress:
            for glide in list(self.now.values()):
                glide.pause()
        elif kind == kinds.MouseButtonRelease:
            for glide in list(self.now.values()):  # one that began since the press is not held
                if glide.state() == QtCore.QAbstractAnimation.State.Paused:
                    glide.resume()
        return False


class _Glide(QtCore.QPropertyAnimation):
    def __init__(self, widget: QtWidgets.QWidget) -> None:
        super().__init__(widget, b"geometry", widget)
        self.setEasingCurve(QtCore.QEasingCurve.Type.OutCubic)


def _glides() -> _Glides:
    app = QtWidgets.QApplication.instance()
    return kept(app, "arrange:glides", lambda: _Glides(app))


def set_motion(widget: QtWidgets.QWidget, motion: str) -> None:
    """The look of ``widget``'s window: "on", or "reduced" (nothing glides in it)."""
    widget.window().setProperty(MOTION, motion)


def motion_ms(widget: QtWidgets.QWidget) -> int:
    return D.MOTION_MS[widget.window().property(MOTION) or "on"]


def halt(widget: QtWidgets.QWidget) -> None:
    """It glides no further: it stays where it is."""
    glide = kept(widget, GLIDE)
    if glide is not None:
        glide.stop()
        _glides().gone(id(glide))


def gliding(widget: QtWidgets.QWidget) -> bool:
    glide = kept(widget, GLIDE)
    return glide is not None and glide.state() != QtCore.QAbstractAnimation.State.Stopped


def glide(widget: QtWidgets.QWidget, to: QtCore.QRect, seen: bool = True) -> None:
    """``widget`` to ``to``; ``seen``: gliding, if it may."""
    halt(widget)
    ms = motion_ms(widget) if seen and widget.isVisible() else 0
    if not ms or widget.geometry() == to:
        widget.setGeometry(to)
        return
    move = kept(widget, GLIDE)
    if move is None:
        move = kept(widget, GLIDE, lambda: _Glide(widget))
        glides, key = _glides(), id(move)
        move.finished.connect(lambda: glides.gone(key))
        move.destroyed.connect(lambda: glides.gone(key))
    move.setDuration(ms)
    move.setStartValue(widget.geometry())
    move.setEndValue(QtCore.QRect(to))
    _glides().add(move)
    move.start()
    if pressed():
        move.pause()


# ---- a share from nothing to all over a time ---------------------------------------------------
class _Run(QtCore.QVariantAnimation):
    def __init__(self, owner: QtCore.QObject) -> None:
        super().__init__(owner)
        self.step: Callable[[float], object] = lambda share: None
        self.done: Callable[[], object] = lambda: None
        self.stepped = False  # since it began
        self.valueChanged.connect(self._step)
        self.finished.connect(lambda: self.done())

    def _step(self, share) -> None:
        self.stepped = True
        self.step(float(share))


def _halt(move: _Run) -> None:
    move.stop()
    _glides().gone(id(move))


def run(
    owner: QtCore.QObject,
    name: str,
    ms: int,
    step: Callable[[float], object],
    done: Callable[[], object] | None = None,
    *,
    within: QtWidgets.QWidget | None = None,
    how: str = STEADY,
    start: float = 0.0,
    to: float = 1.0,
) -> None:
    """``step(share)`` as a share runs from ``start`` to ``to`` over ``ms``, then ``done()``. It
    begins with ``step(start)``, before this returns. One run for each name an owner gives: asked
    again, it begins anew. ``within``: the widget whose window says whether things move (the
    owner, if that is a widget). With "reduced motion" there, or without a time, it is at its end
    at once: ``step(to)``, then ``done()``."""
    move = kept(owner, RUN + name)
    if move is None:
        move = kept(owner, RUN + name, lambda: _Run(owner))
        glides, key = _glides(), id(move)
        move.finished.connect(lambda: glides.gone(key))
        move.destroyed.connect(lambda: glides.gone(key))
    _halt(move)
    move.step, move.done = step, done or (lambda: None)
    widget = within or (owner if isinstance(owner, QtWidgets.QWidget) else None)
    if ms <= 0 or (widget is not None and not motion_ms(widget)):
        step(float(to))
        move.done()
        return
    with QtCore.QSignalBlocker(move):  # set up in silence: a value on the way says nothing yet
        move.setDuration(ms)
        move.setEasingCurve(_CURVES[how])
        move.setStartValue(float(start))
        move.setEndValue(float(to))
    _glides().add(move)
    move.stepped = False
    move.start()
    if not move.stepped:  # Qt says a value only when it is another one than the last
        move._step(float(start))
    if pressed():
        move.pause()


def running(owner: QtCore.QObject, name: str) -> bool:
    move = kept(owner, RUN + name)
    return move is not None and move.state() != QtCore.QAbstractAnimation.State.Stopped


def aim(owner: QtCore.QObject, name: str) -> float | None:
    """Where the share that runs under that name is going (None: none runs)."""
    return float(kept(owner, RUN + name).endValue()) if running(owner, name) else None


def share(owner: QtCore.QObject, name: str) -> float | None:
    """How far the share that runs under that name has got (None: none runs)."""
    return float(kept(owner, RUN + name).currentValue()) if running(owner, name) else None


def finish(owner: QtCore.QObject, name: str) -> bool:
    """What runs under that name is at its end now, with all that follows; whether one ran."""
    if not running(owner, name):
        return False
    move = kept(owner, RUN + name)
    to = float(move.endValue())
    _halt(move)
    move.step(to)
    move.done()
    return True


__all__ = [
    "GENTLE",
    "SLOWING",
    "STEADY",
    "aim",
    "cancel",
    "every",
    "finish",
    "forget",
    "glide",
    "gliding",
    "halt",
    "kept",
    "later",
    "motion_ms",
    "pressed",
    "run",
    "running",
    "set_motion",
    "share",
    "soon",
    "waits",
    "when_free",
]
