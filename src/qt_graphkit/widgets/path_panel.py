"""The scriptpath-control in the main window (D105): at the bottom right, where the cards of the
bottom bar open, for as long as a script runs. It has the same track as the presenter's window.

It is only there for a while, so it gives way: while it covers something, that shows through it,
blurred if the person wants it so, and clicks go through too. The mouse resting on it brings it back
(the rule is ``graphkit_core.see_through``). An open card has its own place, and this stands beside
it.
"""

from __future__ import annotations

import time
from collections.abc import Callable

from graphkit_core import see_through as T
from graphkit_core.mwidget import design as D
from graphkit_core.sequence import Track
from graphkit_core.space import clear_place

from qt_graphkit._qt import Qt, QtCore, QtGui, QtWidgets, Signal
from qt_graphkit.widgets.guide import GuideDisplay
from qt_graphkit.widgets.look import scheme_at
from qt_graphkit.widgets.mwidget import MWidgetCardBody
from qt_graphkit.widgets.overlays import FloatingCard, room_above
from qt_graphkit.widgets.pointing import drawn, plain
from qt_graphkit.widgets.scriptpath import ScriptpathControl, ground, shade

TEXT = 0.8  # its text, against the window's
WIDE = 46  # em
LOOKS_MS = 60  # how often it looks where the mouse is
COVERS_MS = 400  # and what lies under it
FADES_MS = 180
COARSE = 14  # px that become one when what is behind is blurred


class PathPanel(QtWidgets.QWidget):
    shown_changed = Signal(bool)

    def __init__(self, display: GuideDisplay, clock: Callable[[], float] = time.monotonic) -> None:
        super().__init__(display.window)
        self.display, self.clock = display, clock
        self.setObjectName("path-panel")
        self.setAttribute(Qt.WidgetAttribute.WA_NoMousePropagation)
        self.on = False  # the person or a script wants it
        self.find: Callable[[], Track | None] = lambda: None
        self.mouse: Callable[[], QtCore.QPoint] = QtGui.QCursor.pos  # on the screen
        self.control = ScriptpathControl()
        self.control.compact()
        room = QtWidgets.QVBoxLayout(self)
        room.setContentsMargins(0, 0, 0, 0)
        self.inside = (
            QtWidgets.QWidget()
        )  # what the opacity is of: the card has a shadow of its own
        around = QtWidgets.QVBoxLayout(self.inside)
        air = D.SPACE[1]  # for the shadow
        around.setContentsMargins(air, air, air, air)
        around.addWidget(self.control)
        room.addWidget(self.inside)
        self._clear = QtWidgets.QGraphicsOpacityEffect(self.inside)
        self._clear.setEnabled(False)
        self.inside.setGraphicsEffect(self._clear)
        self.state = T.SeeThrough()
        self.through, self._covers = 0.0, False  # how much shows through now
        self._looked = -1.0
        self._behind: QtGui.QImage | None = None
        self._fades = QtCore.QVariantAnimation(self)
        self._fades.valueChanged.connect(self._faded)
        self._timer = QtCore.QTimer(self)
        self._timer.setInterval(LOOKS_MS)
        self._timer.timeout.connect(self.look)
        self.control.strip.changed.connect(self._changed)
        display.lead_from(self, asks=False)
        display.fronts.append(self)
        display.keep_off.append(self.where)
        if display.options is not None:
            display.options.watch(self._picked)
        self.hide()

    # ---- what it shows -------------------------------------------------------------------------
    def turn(self, on: bool) -> None:
        self.on = on
        self.follow()

    def toggle(self) -> None:
        self.turn(not self.on)

    def follow(self) -> None:
        """Look again at which script runs."""
        track = self.find() if self.on else None
        self.control.show_track(track)
        self._changed()

    def _changed(self) -> None:
        track = self.control.strip.track
        strip = track.strip() if track is not None else None
        wanted = strip is not None and not strip.ended
        if strip is not None:
            self.control.title.setText(strip.title)
        if wanted == self.isVisible():
            return
        self.setVisible(wanted)
        if wanted:
            self.place()
            self._timer.start()
            self.display.raise_parts()
        else:
            self._timer.stop()
            self.state = T.SeeThrough()
            self._to(0.0, at_once=True)
        self.display.room_changed()
        self.shown_changed.emit(wanted)

    def set_font(self, font: QtGui.QFont) -> None:
        own = QtGui.QFont(font)
        own.setPointSizeF(max(QtGui.QFontInfo(font).pointSizeF() * TEXT, 6.0))
        self.setFont(own)
        self.control.set_font(own)
        self.place()

    # ---- where it is ---------------------------------------------------------------------------
    def where(self) -> QtCore.QRect | None:
        return self.geometry() if self.isVisible() else None

    def place(self) -> None:
        window = self.display.window
        gap = D.SPACE[1]
        room = room_above(window).adjusted(gap, gap, -gap, -gap)
        wide = min(WIDE * self.fontMetrics().height(), room.width())
        self.control.strip.moves.setMinimumWidth(0)
        self.layout().activate()
        size = QtCore.QSize(wide, min(self.sizeHint().height(), room.height()))
        home = QtCore.QRect(QtCore.QPoint(0, 0), size)
        home.moveBottomRight(room.bottomRight())
        cards = [
            plain(QtCore.QRect(c.mapTo(window, QtCore.QPoint(0, 0)), c.size()))
            for kind in (FloatingCard, MWidgetCardBody)
            for c in window.findChildren(kind)
            if c.isVisible() and c.window() is window
        ]
        at = drawn(clear_place(plain(room), plain(home), cards))
        if at != self.geometry():
            self.setGeometry(at)
            self._looked = -1.0

    # ---- giving way ----------------------------------------------------------------------------
    def look(self) -> None:
        """How it is now: what it covers, and where the mouse is."""
        now = self.clock()
        if self._looked < 0 or now - self._looked >= COVERS_MS / 1000:
            self._looked = now
            self.place()
            self._covers = self._in_the_way()
            if self.through:
                self._look_behind()
        spot = self.mapFromGlobal(self.mouse())
        here = (spot.x(), spot.y()) if self.rect().contains(spot) else None
        on = self.state.follow(self._covers, here, now)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, on)
        self._to(self._much() if on else 0.0)

    def _much(self) -> float:
        choices = self.display.options
        known = choices is not None and T.SEEN.name in choices.spreads
        return T.THROUGH[choices.now(T.SEEN.name) if known else T.SEEN.first]

    def _blurs(self) -> bool:
        choices = self.display.options
        known = choices is not None and T.BLUR.name in choices.spreads
        return (choices.now(T.BLUR.name) if known else T.BLUR.first) == T.BLURRED

    def _in_the_way(self) -> bool:
        d = self.display
        meant = d._widget(d._at) if d._at is not None else None
        if meant is not None and (meant is self or self.isAncestorOf(meant)):
            return False  # it is what is spoken of
        return T.in_the_way(plain(self.geometry()), d.avatar.measure(d._at))

    def _picked(self, name: str) -> None:
        if name in (T.SEEN.name, T.BLUR.name) and self.isVisible():
            self._looked = -1.0
            self.look()
            self.update()

    def _to(self, much: float, at_once: bool = False) -> None:
        going = self._fades.state() == QtCore.QAbstractAnimation.State.Running
        aim = self._fades.endValue() if going else self.through
        if much == aim and not at_once:
            return
        self._fades.stop()
        if much and self._behind is None:
            self._look_behind()
        if at_once or self.display.glide_ms <= 0:
            self._faded(much)
            return
        self._fades.setDuration(FADES_MS)
        self._fades.setStartValue(float(self.through))
        self._fades.setEndValue(float(much))
        self._fades.start()

    def _faded(self, much) -> None:
        self.through = float(much)
        self._clear.setEnabled(self.through > 0)
        self._clear.setOpacity(1 - self.through)
        if not self.through:
            self._behind = None
        self.update()

    def settle(self) -> None:
        """At once as it will be (a picture is wanted)."""
        self._looked = -1.0
        self.look()
        if self._fades.state() == QtCore.QAbstractAnimation.State.Running:
            much = float(self._fades.endValue())
            self._fades.stop()
            self._faded(much)

    def _look_behind(self) -> None:
        """A blurred picture of the graph where the panel is."""
        graph = self.display._graph
        image = QtGui.QImage(self.size(), QtGui.QImage.Format.Format_RGB32)
        image.fill(QtGui.QColor(ground(scheme_at())))
        if graph is not None:
            port = graph.sync.node_graph.viewer().viewport()
            to = port.mapFrom(self.display.window, self.pos())
            part = QtCore.QRect(to, self.size()).intersected(port.rect())
            if port.isVisible() and not part.isEmpty():
                p = QtGui.QPainter(image)
                p.drawPixmap(part.topLeft() - to, port.grab(part))
                p.end()
        how = Qt.TransformationMode.SmoothTransformation
        keep = Qt.AspectRatioMode.IgnoreAspectRatio
        small = image.scaled(self.size() / COARSE, keep, how)
        self._behind = small.scaled(self.size() / (COARSE // 4), keep, how)
        self.update()

    def paintEvent(self, _event) -> None:  # noqa: N802 - Qt override
        if not self.through or self._behind is None or not self._blurs():
            return
        p = QtGui.QPainter(self)
        p.setRenderHints(
            QtGui.QPainter.RenderHint.Antialiasing | QtGui.QPainter.RenderHint.SmoothPixmapTransform
        )
        card = QtGui.QPainterPath()
        at = QtCore.QRectF(self.control.geometry())
        card.addRoundedRect(at, D.RADII["xlarge"], D.RADII["xlarge"])
        p.setClipPath(card)
        p.fillPath(card, QtGui.QColor(shade(scheme_at())))
        p.drawImage(QtCore.QRectF(self.rect()), self._behind)
        p.end()


__all__ = ["PathPanel"]
