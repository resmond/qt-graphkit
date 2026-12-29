"""What a guide script's step refers to beside its target (D104): the secondary targets, each with a
label close against the speaking box, and the veil over all that is not referred to.

A label says what its target is and has a check box: ticked it means "got it". Label, line and light
then go, and the target is dimmed with the rest. It is no gate: what is left goes with the step, and
is there again when the person comes back to it. Where the labels stand is graphkit-core's
(``avatar.snuggle``). The veil lifts while the guide is not driving, so that the person sees all of
the window whenever it is theirs.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING

from graphkit_core import avatar as rules
from graphkit_core import screen_map as M
from graphkit_core.guide import DRIVING
from graphkit_core.mwidget import design as D
from graphkit_core.space import Rect

from qt_graphkit._qt import Qt, QtCore, QtGui, QtWidgets
from qt_graphkit.widgets.pointing import RING, Light, Tether, Veil, plain

if TYPE_CHECKING:
    from qt_graphkit.widgets.avatar import Avatar

TICKED_MS = 300  # the tick is seen before its label goes


class GotIt(QtWidgets.QFrame):
    """One secondary target: its label, its line and its light."""

    def __init__(self, window: QtWidgets.QWidget, also: rules.Also, got: Callable[[], None]):
        super().__init__(window)
        self.also = also
        self.setObjectName("guide-got-it")
        self.setAttribute(Qt.WidgetAttribute.WA_NoMousePropagation)
        self.setAutoFillBackground(True)
        amber = D.colour("dark", "agent")
        self.setStyleSheet(
            f"#guide-got-it {{ background: palette(window); border-radius: {D.RADII['medium']}px; "
            f"border: {D.BORDER['thin']}px solid {amber}; }}"
        )
        self.tick = QtWidgets.QCheckBox(also.says.replace("&", "&&"))
        self.tick.setToolTip("Got it: tick, and it is dimmed with the rest")
        self.tick.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.tick.toggled.connect(lambda on: got() if on else None)
        row = QtWidgets.QHBoxLayout(self)
        row.setContentsMargins(D.SPACE[1], D.SPACE[0], D.SPACE[1], D.SPACE[0])
        row.addWidget(self.tick)
        self.line, self.light = Tether(window, rules.SECOND), Light(window, rules.SECOND)
        self.hide()

    def fit(self, font: QtGui.QFont) -> None:
        self.setFont(font)
        self.tick.setFont(font)
        self.layout().invalidate()
        self.layout().activate()
        self.resize(self.sizeHint())

    @property
    def parts(self) -> tuple[QtWidgets.QWidget, ...]:
        return self.light, self.line, self

    def away(self) -> None:
        for part in self.parts:
            part.hide()
            part.deleteLater()


class Referred(QtCore.QObject):
    def __init__(self, avatar: Avatar) -> None:
        super().__init__(avatar)
        self.avatar, self.display = avatar, avatar.display
        self.veil = Veil(avatar.display.window)
        self.around = rules.ALONE
        self.labels: list[GotIt] = []
        self.got: set[str] = set()  # ticked in this step
        self._last: tuple[rules.Around, set[str]] | None = None  # as it was before a pause
        self._beside: Rect | None = None  # where the box was when the labels got their places
        self._was: object = None  # what the veil was open for

    def refer(self, around: rules.Around) -> None:
        """A step begins, or the same one goes on."""
        last, self._last = self._last, None
        if last is not None and last[0] == around:  # a pause was between: what they got they got
            self.got = last[1]
        elif around != self.around:
            self.got = set()
        self.around = around
        self._drop()
        for also in around.also:
            if also.target not in self.got:
                self.labels.append(self._label(also))

    def _label(self, also: rules.Also) -> GotIt:
        def got() -> None:
            if self.display.glide_ms > 0:
                QtCore.QTimer.singleShot(TICKED_MS, label, lambda: self._relax(label))
            else:
                self._relax(label)

        label = GotIt(self.display.window, also, got)
        return label

    def _relax(self, label: GotIt) -> None:
        """They have got it: its target goes back to how it is when nobody speaks of it."""
        if label in self.labels:
            self.labels.remove(label)
            self.got.add(label.also.target)
            label.away()
            self.follow()

    def _drop(self) -> None:
        for label in self.labels:
            label.away()
        self.labels, self._beside = [], None

    def done(self) -> None:
        """Nothing is referred to any more: the veil fades."""
        self._drop()
        if self.around != rules.ALONE:
            self._last = self.around, self.got
        self.around, self.got = rules.ALONE, set()
        self.dim()

    def off(self) -> None:
        self._drop()
        self.around, self.got, self._was, self._last = rules.ALONE, set(), None, None
        self.veil.off()

    @property
    def _leads(self) -> bool:
        guide = self.display.guide
        return guide.scripted and guide.state == DRIVING

    # ---- keeping up ----------------------------------------------------------------------------
    def follow(self) -> None:
        """The labels, lines and lights where the box and the targets are now, and the veil."""
        self.point()
        self.dim()

    def point(self) -> None:
        d, box = self.display, self.display.callout_box
        stands = self._leads and box.isVisible() and not self.avatar.moving
        if stands and self.labels and self._beside != plain(box.geometry()):
            self._place()
        for label in self.labels:
            rect = d._rect(label.also.target)
            shown = stands and rect is not None
            new = shown and not label.isVisible()
            if shown:
                start, tip = rules.line(plain(label.geometry()), plain(rect))
                label.line.go(start, tip)
                ring, open_at = d._ring(label.also.target, rect)
                label.light.around(ring, open_at)
            for part in label.parts:
                part.setVisible(shown)
                if new:
                    part.raise_()
        if stands and self.labels:
            box.raise_()

    def _place(self) -> None:
        """All of them; those that stay when one goes keep their places."""
        d, box = self.display, plain(self.display.callout_box.geometry())
        self._beside = box
        rects = []
        for label in self.labels:
            label.line.look = self.avatar.tether.look
            label.fit(d.callout_box.font())
            rects.append(d._rect(label.also.target) or d.callout_box.geometry())
        sizes = [
            ((x.width(), x.height()), plain(r)) for x, r in zip(self.labels, rects, strict=True)
        ]
        places = rules.snuggle(box, sizes, self.avatar.measure(d._at), self.avatar.start)
        for label, at in zip(self.labels, places, strict=True):
            label.move(at.x, at.y)

    # ---- the veil ------------------------------------------------------------------------------
    def names(self) -> list[str]:
        """What is referred to now."""
        d = self.display
        some = ([d._at] if d._at is not None else []) + list(d._keep) + list(self.around.names)
        return [n for n in dict.fromkeys(some) if n not in self.got]

    def dim(self) -> None:
        d, dim = self.display, self.around.dim
        names = self.names()
        openings = self._openings(names) if self._leads else None
        level = (rules.DIM if dim is None else dim) if openings is not None else 0.0
        what = tuple(names), level
        came = self.veil.cover(level, openings or QtGui.QRegion(), what != self._was)
        self._was = what
        if came:
            self.veil.raise_()
            d.raise_parts()

    def _openings(self, names: list[str]) -> QtGui.QRegion | None:
        """Where the window is seen as it is (None: everywhere, for nothing in it is meant)."""
        d, out = self.display, QtGui.QRegion()
        room = M.area(plain(d.window.rect()))
        for name in names:
            rect = d._rect(name)
            if rect is None:
                continue
            pages = d._pages(d._meant(name))
            if pages is not None and (frame := pages.frame(d._meant(name))) is not None:
                rect = rect.united(frame)
            out += d._ring(name, rect)[0].adjusted(-RING, -RING, RING, RING)
            if name == d._at:  # with the panel it is in, unless that is large itself
                for panel in self.avatar.panels():
                    at = QtCore.QRect(panel.mapTo(d.window, QtCore.QPoint(0, 0)), panel.size())
                    if at.contains(rect) and M.area(plain(at)) < M.LARGE * room:
                        out += at
        if out.isEmpty():
            return None
        if d.cue_layer is not None and d.cue_layer.isVisible():  # it has a veil of its own there
            port = d.cue_layer.parentWidget()
            out += QtCore.QRect(port.mapTo(d.window, QtCore.QPoint(0, 0)), port.size())
        for where in d.in_use:
            if (rect := where()) is not None:
                out += rect
        return out


__all__ = ["GotIt", "Referred"]
