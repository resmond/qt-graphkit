"""The OpenGL painter of a stack: the only place that knows how planes and lines are drawn (D70).

It implements the core's painter contract (``graphkit_core.arrangement.painter``): a picture per
plane, rows of lines, planes shown or not, and the camera. Where the camera stands and which
point of which plane lies under the mouse are the core's ``StackCamera``, so another painter
(Coin, inside FreeCAD) draws the same. FreeCAD boundaries: OpenGL calls and shaders only here
(A4); the surface format is this widget's own, never the program's (A3); y down outside the
matrix (S6).

Mouse and keys go first to whoever uses the painter (``on_mouse``, ``on_key``): an event it
takes is for a node on a plane; else the camera has it (drag to turn, right button to move,
wheel for nearer).
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence

import numpy as np
from graphkit_core.arrangement import PlaneLine, StackCamera

from qt_graphkit._qt import QtCore, QtGui, QtWidgets, Signal
from qt_graphkit._qt_gl import QtOpenGL, QtOpenGLWidgets

GL_BLEND, GL_ONE, GL_ONE_MINUS_SRC_ALPHA, GL_DEPTH_TEST = 0x0BE2, 1, 0x0303, 0x0B71
GL_COLOR_BUFFER_BIT, GL_TRIANGLES, GL_FLOAT = 0x4000, 4, 0x1406
GLIDE_MS = 650

VERTEX = """#version 330 core
layout(location=0) in vec4 at; layout(location=1) in vec4 extra; uniform mat4 look;
out vec4 given;
void main() { gl_Position = look * at; given = extra; }"""
FRAGMENT = """#version 330 core
in vec4 given; out vec4 color; uniform sampler2D picture; uniform float plain;
uniform float strength; uniform vec4 tint;
void main() {
  if (plain > 0.5) { color = vec4(given.rgb * given.a, given.a); return; }
  vec4 p = texture(picture, given.xy); vec4 back = vec4(tint.rgb * tint.a, tint.a);
  color = (p + back * (1.0 - p.a)) * strength; }"""


def _matrix(m) -> QtGui.QMatrix4x4:
    return QtGui.QMatrix4x4(*(v for row in m for v in row))


class PlanePainter(QtOpenGLWidgets.QOpenGLWidget):
    """Planes one above the other, each with its layer's picture, and lines between them."""

    turned = Signal()  # the camera moved

    def __init__(
        self,
        names: Sequence[str],
        tints: Sequence[str],
        rect: QtCore.QRectF,
        parent: QtWidgets.QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        f = QtGui.QSurfaceFormat()
        f.setVersion(3, 3)
        f.setProfile(QtGui.QSurfaceFormat.OpenGLContextProfile.CoreProfile)
        f.setSamples(4)
        self.setFormat(f)  # this widget's own; the program's default is left alone (A3)
        self.count = len(names)
        self.rect_of = QtCore.QRectF(rect)
        self.tints = [QtGui.QColor(t) for t in tints]
        self.shown = [True] * self.count
        self.images: dict[int, QtGui.QImage] = {}
        self.textures: list = [None] * self.count
        self.given = np.zeros((0, 11))
        self.rows = np.zeros((0, 11))
        self.strength, self.back = 1.0, 0.16
        self._camera = StackCamera(target=(self.count - 1) / 2)
        self.on_mouse: Callable[[str, QtCore.QPointF, object], bool] = lambda *_: False
        self.on_key: Callable[[object], None] = lambda _e: None
        self.turning = None
        self.last = QtCore.QPointF()
        self.ready = False  # an OpenGL context was made and the shaders linked
        self.failed = ""  # why not, if it could not be
        self.setFocusPolicy(QtCore.Qt.FocusPolicy.StrongFocus)
        self.setMouseTracking(True)
        self.setMinimumSize(320, 240)
        self.names = []
        for name, tint in zip(names, self.tints, strict=True):
            label = QtWidgets.QLabel(name, self)
            label.setStyleSheet(
                f"color: {tint.lighter(150).name()}; background: transparent; font-weight: bold;"
            )
            label.setAttribute(QtCore.Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
            label.adjustSize()
            self.names.append(label)
        self.turned.connect(self.place_names)
        self._from = self._to = self._camera
        self.glide = QtCore.QVariantAnimation(self)
        self.glide.setEasingCurve(QtCore.QEasingCurve.Type.InOutCubic)
        self.glide.valueChanged.connect(lambda t: self._set(self._from.towards(self._to, float(t))))

    # ---- the contract ------------------------------------------------------------------------
    def put_picture(self, depth: int, image: QtGui.QImage) -> None:
        self.images[depth] = image
        self.update()

    def put_lines(self, lines: Sequence[PlaneLine]) -> None:
        self.given = np.asarray([ln.row() for ln in lines], float).reshape(-1, 11)
        self._cut()

    def show_plane(self, depth: int, shown: bool) -> None:
        self.shown[depth] = shown
        self._cut()
        self.place_names()

    def look_from(self, camera: StackCamera, ms: int = GLIDE_MS) -> None:
        self.glide.stop()
        if ms <= 0:
            self._set(camera)
            return
        self._from, self._to = self._camera, camera
        self.glide.setDuration(ms)
        self.glide.setStartValue(0.0)
        self.glide.setEndValue(1.0)
        self.glide.start()

    @property
    def camera(self) -> StackCamera:
        return self._camera

    # ---- helpers -----------------------------------------------------------------------------
    @property
    def rect_tuple(self) -> tuple[float, float, float, float]:
        r = self.rect_of
        return (r.left(), r.top(), r.width(), r.height())

    def _set(self, camera: StackCamera) -> None:
        self._camera = camera
        self.update()
        self.turned.emit()

    def face(self) -> float:
        """How far away a plane just fills the view."""
        return self._camera.face(self.rect_tuple, self.width(), self.height())

    def hits(self, pos: QtCore.QPointF) -> list[tuple[int, float, float]]:
        return self._camera.hits(
            pos.x(), pos.y(), self.shown, self.rect_tuple, self.width(), self.height()
        )

    def under(self, pos: QtCore.QPointF, depth: int) -> tuple[float, float] | None:
        return self._camera.under(
            pos.x(), pos.y(), depth, self.rect_tuple, self.width(), self.height()
        )

    def _cut(self) -> None:
        """A line that passes a plane is cut there: planes and lines are drawn in turn, from far
        to near, so each piece goes between the right two planes."""
        shown = np.array(self.shown, bool)
        if not len(self.given) or not self.count:
            self.rows = np.zeros((0, 11))
            self.update()
            return
        ends_at = np.floor(np.clip(self.given[:, [0, 3]], 0, self.count - 1)).astype(int)
        out = []
        for r in self.given[shown[ends_at[:, 0]] & shown[ends_at[:, 1]]]:
            a, b = r[0], r[3]
            ts = sorted((k - a) / (b - a) for k in range(self.count) if min(a, b) < k < max(a, b))
            points = [r[:3] + (r[3:6] - r[:3]) * t for t in (0, *ts, 1)]
            for k, t in enumerate(ts):  # exactly on the plane
                points[k + 1][0] = round(a + (b - a) * t)
            out.extend(
                np.concatenate([p, q, r[6:]]) for p, q in zip(points, points[1:], strict=False)
            )
        self.rows = np.array(out, float).reshape(-1, 11)
        self.update()

    # ---- drawing ---------------------------------------------------------------------------
    def initializeGL(self) -> None:  # noqa: N802 - Qt override
        try:
            self.gl = self.context().functions()
            self.program = QtOpenGL.QOpenGLShaderProgram(self)
            self.program.addShaderFromSourceCode(
                QtOpenGL.QOpenGLShader.ShaderTypeBit.Vertex, VERTEX
            )
            self.program.addShaderFromSourceCode(
                QtOpenGL.QOpenGLShader.ShaderTypeBit.Fragment, FRAGMENT
            )
            if not self.program.link():
                raise RuntimeError(self.program.log())
            self.array = QtOpenGL.QOpenGLVertexArrayObject(self)
            self.array.create()
            self.buffer = QtOpenGL.QOpenGLBuffer()
            self.buffer.create()
            self.context().aboutToBeDestroyed.connect(self._free)
            self.ready = True
        except Exception as exc:  # noqa: BLE001 - a missing driver must not end the program
            self.failed = str(exc) or type(exc).__name__

    def _free(self) -> None:
        """The textures go with their context, while it is still current."""
        self.makeCurrent()
        for k, t in enumerate(self.textures):
            if t is not None:
                t.destroy()
                self.textures[k] = None
        self.doneCurrent()

    def _triangles(self, rows) -> None:
        self.buffer.bind()
        raw = np.asarray(rows, np.float32).tobytes()
        self.buffer.allocate(raw, len(raw))
        for k in (0, 1):
            self.program.enableAttributeArray(k)
            self.program.setAttributeBuffer(k, GL_FLOAT, k * 16, 4, 32)
        self.gl.glDrawArrays(GL_TRIANGLES, 0, len(rows))

    def _lines(self, rows, m) -> None:
        """Lines of their own width: two triangles each, worked out on the screen."""
        if not len(rows):
            return
        c = self.rect_of.center()
        gap = self._camera.gap

        def seen(k):
            at = np.stack(
                [
                    rows[:, k + 1] - c.x(),
                    c.y() - rows[:, k + 2],
                    rows[:, k] * gap,
                    np.ones(len(rows)),
                ]
            )
            return (m @ at).T

        a, b = seen(0), seen(3)
        ok = (a[:, 3] > 25) & (b[:, 3] > 25)
        a, b, rows = a[ok], b[ok], rows[ok]
        if not len(rows):
            return
        a, b = a[:, :2] / a[:, 3:], b[:, :2] / b[:, 3:]
        size = np.array([self.width() / 2, self.height() / 2])
        d = (b - a) * size
        d /= np.maximum(np.hypot(d[:, 0], d[:, 1]), 1e-6)[:, None]
        n = np.stack([-d[:, 1], d[:, 0]], 1) * rows[:, 10:11] / 2 / size
        corners = [a - n, a + n, b + n, a - n, b + n, b - n]
        out = np.zeros((len(rows), 6, 8))
        for k, p in enumerate(corners):
            out[:, k, :2], out[:, k, 3], out[:, k, 4:] = p, 1, rows[:, 6:10]
        self.program.setUniformValue1f("plain", 1.0)
        self.program.setUniformValue("look", QtGui.QMatrix4x4())
        self._triangles(out.reshape(-1, 8))

    def _plane(self, depth: int, look: QtGui.QMatrix4x4) -> None:
        r, tint = self.rect_of, self.tints[depth]
        if depth in self.images:
            if self.textures[depth] is not None:
                self.textures[depth].destroy()
            image = self.images.pop(depth)
            # colours stay multiplied by their see-through part: Qt would undo that on the way up
            image.reinterpretAsFormat(QtGui.QImage.Format.Format_RGBA8888)
            t = QtOpenGL.QOpenGLTexture(
                image, QtOpenGL.QOpenGLTexture.MipMapGeneration.GenerateMipMaps
            )
            t.setMinMagFilters(
                QtOpenGL.QOpenGLTexture.Filter.LinearMipMapLinear,
                QtOpenGL.QOpenGLTexture.Filter.Linear,
            )
            t.setWrapMode(QtOpenGL.QOpenGLTexture.WrapMode.ClampToEdge)
            self.textures[depth] = t
        texture = self.textures[depth]
        if texture is None:
            return
        self.program.setUniformValue1f("plain", 0.0)
        self.program.setUniformValue1f("strength", self.strength)
        self.program.setUniformValue(
            "tint",
            QtGui.QVector4D(
                tint.redF() * 0.55, tint.greenF() * 0.55, tint.blueF() * 0.55, self.back
            ),
        )
        self.program.setUniformValue("look", look)
        texture.bind()
        corners = ((r.left(), r.top(), 0, 0), (r.right(), r.top(), 1, 0))
        corners += ((r.right(), r.bottom(), 1, 1), (r.left(), r.bottom(), 0, 1))
        rt = self.rect_tuple
        p = [(*self._camera.world(depth, x, y, rt), 1, u, v, 0, 0) for x, y, u, v in corners]
        self._triangles([p[0], p[1], p[2], p[0], p[2], p[3]])
        texture.release()

    def paintGL(self) -> None:  # noqa: N802 - Qt override
        if not self.ready:
            return
        gl = self.gl
        raw = self._camera.matrix(self.width(), self.height())
        look, m = _matrix(raw), np.array(raw, float)
        rows = self.rows
        gl.glClearColor(0.11, 0.12, 0.13, 1.0)
        gl.glClear(GL_COLOR_BUFFER_BIT)
        gl.glDisable(GL_DEPTH_TEST)
        gl.glEnable(GL_BLEND)
        gl.glBlendFunc(GL_ONE, GL_ONE_MINUS_SRC_ALPHA)
        self.array.bind()
        self.program.bind()
        order = self._camera.order(self.count, self.width(), self.height())
        for k, depth in enumerate(order):  # a plane, then the lines that leave it towards the eye
            if self.shown[depth]:
                self._plane(depth, look)
                on = (np.floor(rows[:, 0]) == depth) & (np.floor(rows[:, 3]) == depth)
                self._lines(rows[on], m)
            if self._camera.gap > 5:  # lines to a plane still to come
                later = np.isin(rows[:, 0], order[k + 1 :]) | np.isin(rows[:, 3], order[k + 1 :])
                self._lines(rows[((rows[:, 0] == depth) | (rows[:, 3] == depth)) & later], m)
        self.program.release()
        self.buffer.release()
        self.array.release()

    def place_names(self) -> None:
        """Each plane's name at its upper left corner."""
        front = max((k for k, on in enumerate(self.shown) if on), default=0)
        cam, rt = self._camera, self.rect_tuple
        turned = abs(cam.yaw) + abs(cam.pitch) > 6
        for depth, label in enumerate(self.names):
            at = cam.seen(depth, rt[0], rt[1], rt, self.width(), self.height())
            label.setVisible(
                self.shown[depth]
                and at is not None
                and (depth == front or (cam.gap > 60 and turned))
            )
            if at is not None:
                label.move(int(at[0]), int(at[1]) - label.height() - 2)

    def resizeEvent(self, e) -> None:  # noqa: N802 - Qt override
        super().resizeEvent(e)
        self.place_names()

    # ---- the mouse: first whoever uses the painter, then the camera ------------------------------
    def mousePressEvent(self, e) -> None:  # noqa: N802 - Qt override
        self.glide.stop()
        self.last = e.position()
        self.turning = None if self.on_mouse("press", e.position(), e) else e.button()

    def mouseMoveEvent(self, e) -> None:  # noqa: N802 - Qt override
        if self.turning is None:
            self.on_mouse("move", e.position(), e)
            return
        d, self.last = e.position() - self.last, e.position()
        cam = self._camera
        if self.turning == QtCore.Qt.MouseButton.LeftButton:
            self._set(cam.turned(d.x() * 0.3, d.y() * 0.3))
        else:
            per = 2 * cam.near * math.tan(math.radians(17.5)) / max(1, self.height())
            self._set(
                StackCamera(
                    cam.yaw,
                    cam.pitch,
                    cam.near,
                    cam.gap,
                    cam.target,
                    cam.pan_x + d.x() * per,
                    cam.pan_y - d.y() * per,
                )
            )

    def mouseReleaseEvent(self, e) -> None:  # noqa: N802 - Qt override
        self.turning = None
        self.on_mouse("release", e.position(), e)

    def wheelEvent(self, e) -> None:  # noqa: N802 - Qt override
        self._set(self._camera.nearer(0.9985 ** e.angleDelta().y()))

    def keyPressEvent(self, e) -> None:  # noqa: N802 - Qt override
        self.on_key(e)

    keyReleaseEvent = keyPressEvent  # noqa: N815 - Qt override
