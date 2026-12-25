"""Lazily loaded Qt OpenGL canvas. The worker has normalized positions to a unit sphere."""

from dataclasses import dataclass

from PySide6.QtCore import QPointF, Qt, Signal
from PySide6.QtGui import QKeyEvent, QMatrix4x4, QMouseEvent, QSurfaceFormat, QWheelEvent
from PySide6.QtOpenGL import QOpenGLBuffer, QOpenGLShader, QOpenGLShaderProgram
from PySide6.QtOpenGLWidgets import QOpenGLWidget

from makerhub.domain.previews import PITCH, STRIDE, YAW

_VERTEX = """
attribute vec3 position;
attribute vec3 normal;
uniform mat4 frame;
uniform mat4 rotation;
varying vec3 color;
void main() {
    gl_Position = frame * rotation * vec4(position, 1.0);
    vec3 n = normalize((rotation * vec4(normal, 0.0)).xyz);
    if (n.z < 0.0) n = -n;
    float diffuse = max(dot(n, normalize(vec3(-0.45, 0.65, 0.61))), 0.0);
    float sheen = pow(max(dot(n, normalize(vec3(-0.2, 0.4, 1.0))), 0.0), 24.0);
    color = vec3(0.10, 0.32, 0.43) + vec3(0.32, 0.52, 0.51) * diffuse + 0.14 * sheen;
}
"""
_FRAGMENT = """
varying vec3 color;
void main() { gl_FragColor = vec4(color, 1.0); }
"""


@dataclass
class Camera:
    yaw: float = YAW
    pitch: float = PITCH
    zoom: float = 0.9
    x: float = 0
    y: float = 0

    def fit(self) -> None:
        self.x = self.y = 0
        self.zoom = 0.9

    def rotate(self, x: float, y: float) -> None:
        self.yaw = (self.yaw + x) % 360
        self.pitch = (self.pitch + y) % 360

    def pan(self, x: float, y: float) -> None:
        self.x += x
        self.y += y

    def magnify(self, steps: float) -> None:
        factor = 1.2 ** max(-20, min(20, steps))
        self.zoom = min(32.0, max(0.05, self.zoom * factor))

    def matrices(self, w: int, h: int) -> tuple[QMatrix4x4, QMatrix4x4]:
        frame = QMatrix4x4()
        size = min(w, h) * self.zoom
        frame.translate(2 * self.x / w, -2 * self.y / h, 0)
        frame.scale(size / w, size / h, -0.5)
        rotation = QMatrix4x4()
        rotation.rotate(self.pitch, 1, 0, 0)
        rotation.rotate(self.yaw, 0, 0, 1)
        return frame, rotation


class ModelCanvas(QOpenGLWidget):
    failed = Signal()

    def __init__(self, vertices: bytes) -> None:
        super().__init__()
        self.vertices = vertices
        self.camera = Camera()
        self.start = QPointF()
        self.ready = False
        self.shader: QOpenGLShaderProgram | None = None
        self.buffer: QOpenGLBuffer | None = None
        fmt = QSurfaceFormat()
        fmt.setDepthBufferSize(24)
        fmt.setSamples(4)
        self.setFormat(fmt)
        self.setMinimumSize(260, 200)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.setAccessibleName("3D model")
        self.setAccessibleDescription("Arrow keys rotate. Shift and arrows pan. Plus and minus zoom. F fits. R resets.")

    def initializeGL(self) -> None:
        try:
            self.context().aboutToBeDestroyed.connect(self.release)
            shader = self.shader = QOpenGLShaderProgram()
            if not (shader.addShaderFromSourceCode(QOpenGLShader.Vertex, _VERTEX)
                    and shader.addShaderFromSourceCode(QOpenGLShader.Fragment, _FRAGMENT)):
                raise RuntimeError("Shader unavailable")
            shader.bindAttributeLocation("position", 0)
            shader.bindAttributeLocation("normal", 1)
            if not shader.link():
                raise RuntimeError("Shader link failed")
            buffer = self.buffer = QOpenGLBuffer()
            if not buffer.create() or not buffer.bind():
                raise RuntimeError("No OpenGL buffer")
            buffer.allocate(self.vertices, len(self.vertices))
            if buffer.size() != len(self.vertices):
                raise RuntimeError("Incomplete buffer")
            buffer.release()
            self.context().functions().glEnable(0x0B71)  # GL_DEPTH_TEST
            self.ready = True
        except (RuntimeError, ValueError, TypeError, MemoryError):
            self.failed.emit()

    def release(self) -> None:
        if self.buffer is not None or self.shader is not None:
            self.makeCurrent()
            if self.buffer is not None:
                self.buffer.destroy()
                self.buffer = None
            self.shader = None
            self.ready = False
            self.doneCurrent()

    def paintGL(self) -> None:
        if not self.ready or self.shader is None or self.buffer is None:
            return
        try:
            gl = self.context().functions()
            gl.glClearColor(*self.palette().alternateBase().color().getRgbF())
            gl.glClear(0x4000 | 0x0100)  # GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT
            if not self.shader.bind() or not self.buffer.bind():
                raise RuntimeError("Cannot bind model data")
            frame, rotation = self.camera.matrices(max(1, self.width()), max(1, self.height()))
            self.shader.setUniformValue("frame", frame)
            self.shader.setUniformValue("rotation", rotation)
            for index in (0, 1):
                self.shader.enableAttributeArray(index)
                self.shader.setAttributeBuffer(index, 0x1406, index * 12, 3, STRIDE)  # GL_FLOAT
            gl.glDrawArrays(4, 0, len(self.vertices) // STRIDE)  # GL_TRIANGLES
            self.buffer.release()
            self.shader.release()
            if gl.glGetError():
                raise RuntimeError("OpenGL draw failed")
        except (RuntimeError, ValueError, TypeError, MemoryError):
            self.ready = False
            self.failed.emit()

    def command(self, name: str) -> None:
        match name:
            case "Reset":
                self.camera = Camera()
            case "Fit":
                self.camera.fit()
            case "Zoom in":
                self.camera.magnify(1)
            case "Zoom out":
                self.camera.magnify(-1)
        self.setFocus()
        self.update()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        self.start = event.position()
        self.setFocus()
        self.setCursor(Qt.CursorShape.ClosedHandCursor)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        self.setCursor(Qt.CursorShape.OpenHandCursor)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        delta = event.position() - self.start
        self.start = event.position()
        if event.buttons() & (Qt.MouseButton.RightButton | Qt.MouseButton.MiddleButton):
            self.camera.pan(delta.x(), delta.y())
        elif event.buttons() & Qt.MouseButton.LeftButton:
            self.camera.rotate(delta.x() * 0.5, delta.y() * 0.5)
        self.update()

    def wheelEvent(self, event: QWheelEvent) -> None:
        self.camera.magnify(event.angleDelta().y() / 120 or event.pixelDelta().y() / 60)
        self.update()
        event.accept()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        key = event.key()
        directions = {Qt.Key.Key_Left: (-1, 0), Qt.Key.Key_Right: (1, 0),
                      Qt.Key.Key_Up: (0, -1), Qt.Key.Key_Down: (0, 1)}
        commands = {Qt.Key.Key_R: "Reset", Qt.Key.Key_F: "Fit", Qt.Key.Key_Plus: "Zoom in",
                    Qt.Key.Key_Equal: "Zoom in", Qt.Key.Key_Minus: "Zoom out"}
        if key in directions:
            x, y = directions[key]
            if event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
                self.camera.pan(x * 16, y * 16)
            else:
                self.camera.rotate(x * 10, y * 10)
            self.update()
        elif key in commands:
            self.command(commands[key])
        else:
            super().keyPressEvent(event)
