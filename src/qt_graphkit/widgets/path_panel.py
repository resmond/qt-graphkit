"""The scriptpath-control in the main window (D105), for as long as a script runs. It has the same
track as the presenter's window.

It is only there for a while, so it gives way: while it covers something, that shows through it,
blurred if the person wants it so, and clicks go through too. The mouse resting on it brings it back
(the rule is ``graphkit_core.see_through``). Or it stays in front, or lies behind the boxes of the
graph (``see_through.DEPTH``): then these are cut out of it, so that they are seen whole and take
their own clicks.

**It is the first with the mouse moves of all that floats** (D106, ``graphkit_core.floating``): drag
it by its title or its free ground, Ctrl + wheel scales it, Ctrl + right-click opens its options,
Alt + wheel changes how much shows through. It begins at the bottom left of the graph, beside an
open card. Where the person put it, it stays (``floats``, which the host keeps).
"""

from __future__ import annotations

import time
from collections.abc import Callable

from graphkit_core import floating as F
from graphkit_core import see_through as T
from graphkit_core.avatar import fold
from graphkit_core.mwidget import design as D
from graphkit_core.sequence import Track
from graphkit_core.space import clear_place

from qt_graphkit._qt import Qt, QtCore, QtGui, QtWidgets, Signal
from qt_graphkit.widgets.guide import GuideDisplay
from qt_graphkit.widgets.look import scheme_at
from qt_graphkit.widgets.mwidget import MWidgetCardBody
from qt_graphkit.widgets.options_bubble import FOLDS_MS, HOLDS_MS, OptionsBubble
from qt_graphkit.widgets.overlays import FloatingCard, room_above
from qt_graphkit.widgets.pointing import drawn, plain
from qt_graphkit.widgets.scriptpath import ScriptpathControl, ground, shade

TEXT = 0.8  # its text, against the window's
WIDE = 46  # em
LOOKS_MS = 60  # how often it looks where the mouse is
COVERS_MS = 400  # and what lies under it
FADES_MS = 180
TUNES = 1.2  # s after the wheel: so long one sees how clear it is now, though the mouse is on it
NOTCH = 120  # of the wheel, as Qt counts
COARSE = 14  # px that become one when what is behind is blurred


class PathPanel(QtWidgets.QWidget):
    shown_changed = Signal(bool)
    floated = Signal()  # the person moved or scaled it, or made it clearer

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
        self.control.bar.setCursor(Qt.CursorShape.SizeAllCursor)
        self.floats = F.Floating()
        self._base: QtGui.QFont | None = None  # before it is scaled
        self._drag: tuple[QtCore.QPoint, QtCore.QPoint] | None = None  # the mouse, the panel
        self._drags = False
        self._turned = 0  # of the wheel, less than a notch
        self._tuned = -TUNES  # when the wheel last changed how clear it is
        self._cut: QtGui.QRegion | None = None  # what is seen of it behind the boxes
        self.options = OptionsBubble(display.window)
        self.options.compares.connect(self._compare)
        self.options.resets.connect(self.reset)
        self._compares = QtCore.QTimer(self)
        self._compares.setSingleShot(True)
        self._compares.timeout.connect(self._compared)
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
        for part in (self, self.options):
            display.lead_from(part, asks=False)
            display.fronts.append(part)
        display.keep_off.append(self.where)
        display.keep_off.append(self._options_at)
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
            self._behind_boxes(False)
            self.options.hide()
        self.display.room_changed()
        self.shown_changed.emit(wanted)

    def set_font(self, font: QtGui.QFont) -> None:
        self._base = QtGui.QFont(font)
        own = QtGui.QFont(font)
        share = TEXT * self.floats.scale
        own.setPointSizeF(max(QtGui.QFontInfo(font).pointSizeF() * share, 6.0))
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
        self._room = plain(room)
        home = drawn(self.floats.at(self._room, (size.width(), size.height()), self._begins(size)))
        cards = (
            []
            if self.floats.share is not None
            else [
                plain(QtCore.QRect(c.mapTo(window, QtCore.QPoint(0, 0)), c.size()))
                for kind in (FloatingCard, MWidgetCardBody)
                for c in window.findChildren(kind)
                if c.isVisible() and c.window() is window
            ]
        )
        at = drawn(clear_place(plain(room), plain(home), cards)) if cards else home
        if at != self.geometry():
            self.setGeometry(at)
            self._looked = -1.0
            if self.options.isVisible():
                self._fold_out()

    def _begins(self, size: QtCore.QSize) -> tuple[float, float]:
        """At the bottom left of the graph."""
        port = self.display._widget("graph")
        left = 0.0
        if port is not None and port.isVisible():
            x = port.mapTo(self.display.window, QtCore.QPoint(0, 0)).x() + D.SPACE[1]
            left = (x - self._room.x) / max(self._room.width - size.width(), 1)
        return min(max(left, 0.0), 1.0), 1.0

    # ---- the mouse moves of all that floats ----------------------------------------------------
    def _keep(self, floats: F.Floating) -> None:
        self.floats = floats
        self.floated.emit()

    @staticmethod
    def _held(event) -> dict[str, bool]:
        mods, held = event.modifiers(), Qt.KeyboardModifier
        return {
            "ctrl": bool(mods & held.ControlModifier),
            "alt": bool(mods & held.AltModifier),
            "shift": bool(mods & held.ShiftModifier),
        }

    def mousePressEvent(self, event) -> None:  # noqa: N802 - Qt override
        names = {Qt.MouseButton.LeftButton: F.LEFT, Qt.MouseButton.RightButton: F.RIGHT}
        what = F.press(names.get(event.button(), ""), **self._held(event))
        if what == F.OPTIONS:
            self.turn_options()
        elif what == F.MOVE and not self._on_a_step(event.position().toPoint()):
            self._drag = event.globalPosition().toPoint(), self.pos()
        event.accept()

    def _on_a_step(self, spot: QtCore.QPoint) -> bool:
        line = self.control.strip.line
        here = line.mapFrom(self, spot)
        return line.rect().contains(here) and bool(line.step_at(here))

    def mouseMoveEvent(self, event) -> None:  # noqa: N802 - Qt override
        if self._drag is None or not event.buttons() & Qt.MouseButton.LeftButton:
            return
        began, was = self._drag
        way = event.globalPosition().toPoint() - began
        self._drags = self._drags or way.manhattanLength() >= F.DRAGS
        if self._drags:
            to = plain(QtCore.QRect(was + way, self.size()))
            self.floats = self.floats.moved(self._room, to)
            self.place()

    def mouseReleaseEvent(self, _event) -> None:  # noqa: N802 - Qt override
        moved, self._drag, self._drags = self._drags, None, False
        if moved:
            self.floated.emit()
            self.display.room_changed()

    def wheelEvent(self, event) -> None:  # noqa: N802 - Qt override
        what = F.wheel(**self._held(event))
        event.accept()
        if not what:
            return
        turn = event.angleDelta()
        self._turned += turn.y() or turn.x()  # with Alt some desktops turn it on its side
        steps = int(self._turned / NOTCH)
        self._turned -= steps * NOTCH
        if what == F.SCALE:
            self.scale(steps)
        else:
            self.clearer(steps)
            self._alt_is_used(event)

    def _alt_is_used(self, event) -> None:
        """A menu bar takes Alt alone for its own. A move of the mouse tells it otherwise, the
        wheel does not."""
        moved = QtGui.QMouseEvent(
            QtCore.QEvent.Type.MouseMove,
            event.position(),
            event.globalPosition(),
            Qt.MouseButton.NoButton,
            Qt.MouseButton.NoButton,
            event.modifiers(),
        )
        QtWidgets.QApplication.sendEvent(self, moved)

    def scale(self, steps: int) -> None:
        if (floats := self.floats.scaled(steps)) == self.floats:
            return
        self._keep(floats)
        if self._base is not None:
            self.set_font(self._base)
        self.display.room_changed()

    def clearer(self, steps: int) -> None:
        if steps:
            depth = self._depth()
            self._keep(self.floats.clearer(depth, T.THROUGH[depth], steps))
            self._tuned = self.clock()
            self.look()

    def restore(self, kept: object) -> None:
        """As the host kept it (``floats.to_json()``)."""
        self.floats = F.Floating.from_json(kept)
        if self._base is not None:
            self.set_font(self._base)

    def reset(self) -> None:
        self._keep(F.Floating())
        self._tuned = -TUNES
        if self._base is not None:
            self.set_font(self._base)
        self.display.room_changed()
        if self.isVisible():
            self.look()

    # ---- its options ---------------------------------------------------------------------------
    def turn_options(self) -> None:
        choices = self.display.options
        if self.options.isVisible() or choices is None:
            self.options.hide()
            return
        names = [s.name for s in (T.DEPTH, T.BLUR) if s.name in choices.spreads]
        font = self._base or self.font()
        self.options.fill(names, choices, moves=False, font=font, rounds=False, resets=True)
        self._fold_out()

    def _fold_out(self) -> None:
        box = plain(self.geometry())
        size = self.options.size().width(), self.options.size().height()
        inside, edge = self.options.inside.size(), 2 * D.BORDER["thick"]
        size = inside.width() + edge, inside.height() + edge
        at = fold(box, size, self.display.avatar.measure(None), None)
        ms = FOLDS_MS if self.display.glide_ms > 0 and not self.options.isVisible() else 0
        self.options.unfold(drawn(at), drawn(box), ms)
        self.options.raise_()

    def _options_at(self) -> QtCore.QRect | None:
        return self.options.geometry() if self.options.isVisible() else None

    def _compare(self, name: str) -> None:
        choices = self.display.options
        self._compared()
        if (before := choices.before(name)) is not None:
            self._compared_now = name
            choices.show(name, before)
            self._compares.start(HOLDS_MS)

    _compared_now = ""

    def _compared(self) -> None:
        name, self._compared_now = self._compared_now, ""
        self._compares.stop()
        if name:
            self.display.options.show(name, None)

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
        spot, depth = self.mapFromGlobal(self.mouse()), self._depth()
        seen = self.rect().contains(spot) and (self._cut is None or self._cut.contains(spot))
        here = (spot.x(), spot.y()) if seen else None
        covers = self._covers and depth != T.FRONT
        on = self.state.follow(covers, here, now)
        self._behind_boxes(on and depth == T.BEHIND)
        gives = on and depth == T.GIVES
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, gives)
        clear = on or depth == T.FRONT or now - self._tuned < TUNES
        self._to(self.floats.clear_in(depth, T.THROUGH[depth]) if clear else 0.0)

    def _behind_boxes(self, on: bool) -> None:
        """The boxes of the graph are cut out of it, so that they are in front."""
        cut = None
        if on:
            cut = QtGui.QRegion(self.rect())
            for node in self.display.avatar._nodes():
                if node.intersects(self.geometry()):
                    cut -= node.translated(-self.pos())
        if cut == self._cut:
            return
        self._cut = cut
        if cut is None:
            self.clearMask()
        else:
            self.setMask(cut)

    def _depth(self) -> str:
        choices = self.display.options
        known = choices is not None and T.DEPTH.name in choices.spreads
        return choices.now(T.DEPTH.name) if known else T.DEPTH.first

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
        if name not in (T.DEPTH.name, T.BLUR.name):
            return
        if self.options.isVisible():
            self.options.mark()
        if self.isVisible():
            self.state = T.SeeThrough()  # one sees it at once, wherever the mouse is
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
        self.options.settle()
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
