"""The scriptpath-control in the main window (D105), for as long as a script runs. It has the same
track as the presenter's window.

It is only there for a while, so it gives way: while it covers something, that shows through it,
blurred (``see_through.BLUR``), and clicks go through too. The mouse resting on it brings it back
(the rule is ``graphkit_core.see_through``). Or it stays in front, or lies behind the boxes of the
graph (``see_through.DEPTH``): then these are cut out of it, so that they are seen whole and take
their own clicks.

**It is the first with the mouse moves of all that floats** (D106, ``graphkit_core.floating``): drag
it by its title or its free ground, Ctrl + wheel scales it, Ctrl + right-click opens its options,
Alt + wheel changes how much shows through. It begins at the bottom left of the graph, beside an
open card. Where the person put it, it stays (``floats``, which the host keeps).

**It folds sideways** (D107, ``floating.Folds``): it begins as a narrow bar (``path_bar``). The
mouse resting on the bar opens it, a click pins it open, a click on its icon folds it. The bar is
always within the open one, so the mouse that opened it is on it. The speaking box keeps off the
place where it opens, so that it does not go away each time the mouse comes by.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import replace

from graphkit_core import floating as F
from graphkit_core import see_through as T
from graphkit_core.mwidget import design as D
from graphkit_core.options.showing import HOLD, HOLDS, Showing
from graphkit_core.sequence import Track
from graphkit_core.space import clear_place
from graphkit_core.speaking_box import settings as S
from graphkit_core.speaking_box.stand import beside

from qt_graphkit._qt import Qt, QtCore, QtGui, QtWidgets, Signal
from qt_graphkit.widgets.guide import GuideDisplay
from qt_graphkit.widgets.look import scheme_at
from qt_graphkit.widgets.mwidget import MWidgetCardBody
from qt_graphkit.widgets.options_bubble import FOLDS_MS, OptionsBubble
from qt_graphkit.widgets.overlays import FloatingCard, room_above
from qt_graphkit.widgets.path_bar import FoldedPath, fit_icon, path_icon
from qt_graphkit.widgets.pointing import drawn, plain
from qt_graphkit.widgets.scriptpath import ScriptpathControl, ground, shade

TEXT = 0.8  # its text, against the window's
WIDE = 46  # em
LOOKS_MS = 60  # how often it looks where the mouse is
COVERS_MS = 400  # and what lies under it
FADES_MS = 180
UNFOLDS_MS = 200
TUNES = 1.2  # s after the wheel: so long one sees how clear it is now, though the mouse is on it
NOTCH = 120  # of the wheel, as Qt counts
COARSE = 14  # px that become one when what is behind is blurred


class PathPanel(QtWidgets.QWidget):
    shown_changed = Signal(bool)
    floated = Signal()  # the person moved, scaled or pinned it, or made it clearer
    done = Signal()  # they are done with the script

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
        self.icon = path_icon()
        self.icon.setToolTip("Fold the scriptpath to a narrow bar")
        self.control.bar.layout().insertWidget(0, self.icon)
        self.folded = FoldedPath(self.control)
        self.folded.setCursor(Qt.CursorShape.SizeAllCursor)
        self.folded.buttons["done"].clicked.connect(lambda _=False: self.done.emit())
        for part in (*self.folded.buttons.values(), self.icon, self.folded.icon):
            part.setCursor(Qt.CursorShape.ArrowCursor)
        self.icon.clicked.connect(lambda _=False: self.pin(False))
        self.folded.icon.clicked.connect(lambda _=False: self.pin(True))
        self.folds = F.Folds()
        self.unfolded = False  # what is seen: the whole control, or the bar
        self._opened = self._bar = QtCore.QRect()  # where each of them is, or would be
        self._unfolds = QtCore.QVariantAnimation(self)
        self._unfolds.setEasingCurve(QtCore.QEasingCurve.Type.OutCubic)
        self._unfolds.setDuration(UNFOLDS_MS)
        self._unfolds.valueChanged.connect(lambda _much: self._shape())
        self._unfolds.finished.connect(self._unfolding_ended)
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
        self.showing = Showing(display.options)  # "Compare": the rule is graphkit-core's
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
        around.addWidget(self.folded)
        self.control.hide()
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
        display.kept_free.append(self._opens_at)
        if display.options is not None:
            display.options.watch(self._picked)
            self.wear()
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
            self.folded.show_strip(strip)
        if wanted == self.isVisible():
            return
        self.setVisible(wanted)
        if wanted:
            self.folds = F.Folds()
            self._unfold(self.floats.pinned, at_once=True)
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

    def wear(self) -> None:
        """The look as the person set it (``settings.LOOK``): the same as the speaking box's."""
        choices = self.display.options
        look = choices.now(S.LOOK.name) if S.LOOK.name in choices.spreads else S.LOOK.first
        if look != self.control.look:
            self.control.set_look(look)
            self.folded.wear()

    def set_font(self, font: QtGui.QFont) -> None:
        self._base = QtGui.QFont(font)
        own = QtGui.QFont(font)
        share = TEXT * self.floats.scale
        own.setPointSizeF(max(QtGui.QFontInfo(font).pointSizeF() * share, 6.0))
        self.setFont(own)
        self.control.set_font(own)
        self.folded.set_font(own)
        fit_icon(self.icon, own)
        self.place()

    # ---- where it is ---------------------------------------------------------------------------
    def where(self) -> QtCore.QRect | None:
        return self.geometry() if self.isVisible() else None

    def _opens_at(self) -> QtCore.QRect | None:
        return self._opened if self.isVisible() else None

    def place(self) -> None:
        window = self.display.window
        gap = D.SPACE[1]
        room = room_above(window).adjusted(gap, gap, -gap, -gap)
        wide = min(WIDE * self.fontMetrics().height(), room.width())
        self.control.strip.moves.setMinimumWidth(0)
        air = 2 * self.inside.layout().contentsMargins().left()
        self.folded.layout().invalidate()  # a smaller font is else not seen
        self.folded.layout().activate()
        high = self._high(wide - air) + air
        size = QtCore.QSize(wide, min(high, room.height()))
        bar = self.folded.sizeHint()
        bar = bar.width() + air, bar.height() + air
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
        opened = clear_place(plain(room), plain(home), cards) if cards else plain(home)
        share = self.floats.share or (0.0, 1.0)
        self._opened = drawn(opened)
        self._bar = drawn(F.folded_in(opened, bar, share, plain(room)))
        at = self._opened if self.unfolded else self._bar
        if at != self.geometry():
            by = at.topLeft() - self.pos()
            self.setGeometry(at)
            self._looked = -1.0
            self._shape()
            if self.options.isVisible():
                if self._drags:
                    self.options.shift(by)
                else:
                    self._fold_out()

    def _high(self, wide: int) -> int:
        """How high the control is at this width. It may be hidden: then Qt does not fit it."""
        control, strip = self.control, self.control.strip
        control.resize(wide, control.height())
        for again in (False, True):
            for part in (strip.box, strip.moves, strip, control):
                part.layout().invalidate()
            for part in (control, strip, strip.moves, strip.box):
                part.layout().activate()
            if not again:
                strip._fit()
        return control.sizeHint().height()

    def _begins(self, size: QtCore.QSize) -> tuple[float, float]:
        """At the bottom left of the graph."""
        port = self.display._widget("graph")
        left = 0.0
        if port is not None and port.isVisible():
            x = port.mapTo(self.display.window, QtCore.QPoint(0, 0)).x() + D.SPACE[1]
            left = (x - self._room.x) / max(self._room.width - size.width(), 1)
        return min(max(left, 0.0), 1.0), 1.0

    # ---- the bar and the whole of it (D107) ----------------------------------------------------
    def pin(self, on: bool) -> None:
        """The person wants it open until they fold it; or it folds now."""
        if not on:
            self.folds.fold()
            self.options.hide()
        if on != self.floats.pinned:
            self._keep(replace(self.floats, pinned=on))
        self._show_pin()
        self.look()

    def _show_pin(self) -> None:
        for icon in (self.icon, self.folded.icon):
            icon.setChecked(self.floats.pinned)

    def _unfold(self, on: bool, at_once: bool = False) -> None:
        """Show the whole of it, or the bar. It grows out of the bar, and back into it."""
        self._show_pin()
        runs = self._unfolds.state() == QtCore.QAbstractAnimation.State.Running
        aim = bool(self._unfolds.endValue()) if runs else self.unfolded
        if on == aim and not at_once:
            return
        now = float(self._unfolds.currentValue()) if runs else float(self.unfolded)
        self._unfolds.stop()
        if at_once or self.display.glide_ms <= 0:
            self._show_whole(on)
            return
        self._unfolds.setStartValue(now)
        self._unfolds.setEndValue(float(on))
        self._unfolds.start()
        self._show_whole(True)

    def _show_whole(self, on: bool) -> None:
        self.unfolded = on
        self.control.setVisible(on)
        self.folded.setVisible(not on)
        self.place()
        self._shape()
        if self.through:
            self._look_behind()
        if self.isVisible():
            self.display.leader.referred.dim()  # the rest is not dimmed where it is
            if on:
                self._make_room()

    def _make_room(self) -> None:
        """What had to stand where it opens goes from there."""
        d = self.display
        parts = (d.speaking_box, *d.leader.referred.parts)
        if any(p.isVisible() and p.geometry().intersects(self.geometry()) for p in parts):
            d.room_changed()

    def _unfolding_ended(self) -> None:
        if not self._unfolds.endValue():
            self._show_whole(False)
        self._shape()

    def _shape(self) -> None:
        """So much of it is seen: without the boxes that are in front of it, and as far as it is
        unfolded."""
        whole = QtGui.QRegion(self.rect())
        seen = self._cut if self._cut is not None else whole
        if self._unfolds.state() == QtCore.QAbstractAnimation.State.Running:
            much, bar = float(self._unfolds.currentValue()), self._bar.translated(-self.pos())
            a, b = QtCore.QRectF(bar), QtCore.QRectF(self.rect())
            part = QtCore.QRectF(
                a.topLeft() + (b.topLeft() - a.topLeft()) * much,
                a.bottomRight() + (b.bottomRight() - a.bottomRight()) * much,
            )
            seen = seen & QtGui.QRegion(part.toAlignedRect())
        if seen == whole:
            self.clearMask()
        else:
            self.setMask(seen)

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
        was, moved = self._drag, self._drags
        self._drag, self._drags = None, False
        if moved:
            self.floated.emit()
            if self.options.isVisible():
                self._fold_out()
            self.display.room_changed()
        elif was is not None and not self.floats.pinned:
            self.pin(True)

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
        if not self.floats.pinned:
            self.folds.fold()
        if self._base is not None:
            self.set_font(self._base)

    def reset(self) -> None:
        self._keep(F.Floating())
        self._tuned = -TUNES
        if self._base is not None:
            self.set_font(self._base)
        self.pin(False)
        self.display.room_changed()
        if self.isVisible():
            self.look()

    # ---- its options ---------------------------------------------------------------------------
    def turn_options(self) -> None:
        choices = self.display.options
        if self.options.isVisible() or choices is None:
            self.options.hide()
            return
        names = [s.name for s in S.OF_THE_SCRIPTPATH if s.name in choices.spreads]
        font = self._base or self.font()
        self.options.fill(names, choices, moves=False, font=font, rounds=False, resets=True)
        self._fold_out()

    def _fold_out(self) -> None:
        box = plain(self.geometry())
        size = self.options.size().width(), self.options.size().height()
        inside, edge = self.options.inside.size(), 2 * D.BORDER["thick"]
        size = inside.width() + edge, inside.height() + edge
        at = beside(box, size, self.display.leader.measure(None), None)
        ms = FOLDS_MS if self.display.glide_ms > 0 and not self.options.isVisible() else 0
        self.options.unfold(drawn(at), drawn(box), ms)
        self.options.raise_()

    def _options_at(self) -> QtCore.QRect | None:
        return self.options.geometry() if self.options.isVisible() else None

    def _compare(self, name: str) -> None:
        """The pick before, for a moment, and then this one again."""
        self._compared()
        self.showing.choices = self.display.options
        if self.showing.compare(name) == HOLD:
            self._compares.start(round(1000 * HOLDS))

    def _compared(self) -> None:
        self._compares.stop()
        self.showing.end()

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
        mouse, depth = self.mouse(), self._depth()
        self._look_at_the_fold(self.display.window.mapFromGlobal(mouse), now)
        spot = self.mapFromGlobal(mouse)
        seen = self.rect().contains(spot) and (self._cut is None or self._cut.contains(spot))
        here = (spot.x(), spot.y()) if seen else None
        covers = self._covers and depth != T.FRONT
        on = self.state.follow(covers, here, now)
        self._behind_boxes(on and depth == T.BEHIND)
        gives = on and depth == T.GIVES and self.unfolded  # the bar takes its clicks at once
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, gives)
        clear = on or depth == T.FRONT or now - self._tuned < TUNES
        self._to(self.floats.clear_in(depth, T.THROUGH[depth]) if clear else 0.0)

    def _look_at_the_fold(self, spot: QtCore.QPoint, now: float) -> None:
        """Whether it is open now. ``spot``: the mouse, in the window."""
        inside = self.geometry().contains(spot)
        if self.folds.open:  # it may be lower than the bar was: there the mouse is on it too
            inside = inside or self._bar.contains(spot)
        elif inside:
            inside = not self.folded.on_a_button(self.folded.mapFrom(self.display.window, spot))
        held = self._drag is not None or self.options.isVisible()
        if self._drag is not None and not self.folds.open:
            return  # a bar that is dragged stays one
        at = (spot.x(), spot.y()) if inside else None
        self._unfold(self.folds.follow(at, now, self.floats.pinned, held))

    def _behind_boxes(self, on: bool) -> None:
        """The boxes of the graph are cut out of it, so that they are in front."""
        cut = None
        if on:
            cut = QtGui.QRegion(self.rect())
            for node in self.display.leader._nodes():
                if node.intersects(self.geometry()):
                    cut -= node.translated(-self.pos())
        if cut == self._cut:
            return
        self._cut = cut
        self._shape()

    def _depth(self) -> str:
        choices = self.display.options
        known = choices is not None and T.DEPTH.name in choices.spreads
        return choices.now(T.DEPTH.name) if known else T.DEPTH.first

    def _in_the_way(self) -> bool:
        d = self.display
        meant = d._widget(d._at) if d._at is not None else None
        if meant is not None and (meant is self or self.isAncestorOf(meant)):
            return False  # it is what is spoken of
        return T.in_the_way(plain(self.geometry()), d.leader.measure(d._at))

    def _picked(self, name: str) -> None:
        if name not in [s.name for s in S.OF_THE_SCRIPTPATH]:
            return
        if self.options.isVisible():
            self.options.mark()
        if name == S.LOOK.name:
            self.wear()
            return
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
        if self._unfolds.state() == QtCore.QAbstractAnimation.State.Running:
            on = bool(self._unfolds.endValue())
            self._unfolds.stop()
            self._show_whole(on)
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
        if not self.through or self._behind is None:
            return
        p = QtGui.QPainter(self)
        p.setRenderHints(
            QtGui.QPainter.RenderHint.Antialiasing | QtGui.QPainter.RenderHint.SmoothPixmapTransform
        )
        card = QtGui.QPainterPath()
        at = QtCore.QRectF((self.control if self.unfolded else self.folded).geometry())
        card.addRoundedRect(at, D.RADII["xlarge"], D.RADII["xlarge"])
        p.setClipPath(card)
        p.fillPath(card, QtGui.QColor(shade(scheme_at())))
        p.drawImage(QtCore.QRectF(self.rect()), self._behind)
        p.end()


__all__ = ["PathPanel"]
