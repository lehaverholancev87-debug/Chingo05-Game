"""Кадр офиса прямо на экран: видеокарта сама накладывает фон, сцену и подписи.

Раньше готовый кадр копировался из видеокарты в память и обратно, и это занимало больше
времени, чем сама отрисовка. SceneView лежит под плашками и окнами рабочего стола; Canvas
притворяется QPainter'ом ровно настолько, насколько нужно подписям: это готовые картинки
в нужных местах. Без видеокарты всё рисует обычный QPainter (officeview.py).
"""

import os
import sys

from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QOpenGLContext, QSurfaceFormat, QTransform
from PySide6.QtOpenGL import QOpenGLTexture, QOpenGLVertexArrayObject

from ..i18n import tr
from . import gl3d as G, sky

try:
    from PySide6.QtOpenGLWidgets import QOpenGLWidget
except ImportError:                     # Qt собран без этого модуля: кадр пойдёт через память
    QOpenGLWidget = None

KEEP_FRAMES = 600                       # столько кадров храним картинку подписи, которая не нужна

QUAD = """#version 330 core
uniform vec4 uRect;              // левый верхний угол и размер, доли экрана
out vec2 vUV;
void main() {
    vUV = vec2(gl_VertexID & 1, gl_VertexID >> 1);
    vec2 p = uRect.xy + vUV * uRect.zw;
    gl_Position = vec4(p.x * 2.0 - 1.0, 1.0 - p.y * 2.0, 0.0, 1.0);
}
"""

QUAD_FRAG = """#version 330 core
in vec2 vUV;
uniform sampler2D uTex;
uniform float uAlpha;
out vec4 frag;
void main() { frag = texture(uTex, vUV) * uAlpha; }
"""


def prepare():
    """До создания QApplication: общие текстуры у всех окон и кадры без ожидания монитора."""
    if os.environ.get("OFFICE_VIEW", "3d") != "3d" or os.environ.get("QT_QPA_PLATFORM") == "offscreen":
        return
    from PySide6.QtCore import QCoreApplication
    fmt = QSurfaceFormat.defaultFormat()
    fmt.setVersion(3, 3)
    fmt.setProfile(QSurfaceFormat.CoreProfile)
    fmt.setSwapInterval(0)
    QSurfaceFormat.setDefaultFormat(fmt)
    QCoreApplication.setAttribute(Qt.AA_ShareOpenGLContexts)


def usable(dev):
    """Можно ли показывать кадры этого устройства без копирования в память."""
    return (QOpenGLWidget is not None and isinstance(dev, G.Device) and os.environ.get("OFFICE_GL") != "copy"
            and QOpenGLContext.globalShareContext() is not None
            and QOpenGLContext.areSharing(dev.ctx, QOpenGLContext.globalShareContext()))


def premultiplied(img):
    """QImage -> текстура с умноженной прозрачностью: иначе у сглаженных краёв тёмная кайма."""
    img = img.convertToFormat(QImage.Format_RGBA8888_Premultiplied)
    img.reinterpretAsFormat(QImage.Format_RGBA8888)
    t = QOpenGLTexture(img, QOpenGLTexture.DontGenerateMipMaps)
    t.setMinMagFilters(QOpenGLTexture.Linear, QOpenGLTexture.Linear)
    t.setWrapMode(QOpenGLTexture.ClampToEdge)
    return t


class Canvas:
    """Что умеет QPainter из нужного подписям: сдвиг, прозрачность и готовые картинки."""

    def __init__(self, view, w, h, dpr):
        self.view, self.size, self.dpr = view, (w, h), dpr
        self.pw, self.ph = max(1, round(w * dpr)), max(1, round(h * dpr))
        self.k, self.dx, self.dy, self.alpha = dpr, 0.0, 0.0, 1.0       # масштаб и сдвиг в пикселях экрана
        self.stack = []

    def save(self):
        self.stack.append((self.k, self.dx, self.dy, self.alpha))

    def restore(self):
        self.k, self.dx, self.dy, self.alpha = self.stack.pop()

    def translate(self, x, y):
        self.dx += x * self.k
        self.dy += y * self.k

    def scale(self, k, _k=None):
        self.k *= k

    def setOpacity(self, a):
        self.alpha = a

    def setRenderHints(self, *_a):
        pass

    def deviceTransform(self):
        return QTransform(self.k, 0, 0, self.k, self.dx, self.dy)

    def drawPixmap(self, at, pm):
        self.put(pm, at.x(), at.y())

    def put(self, pm, x, y):
        """Картинка подписи. В своём масштабе она ложится точка в точку, без размытия."""
        self.view.sprite(pm, round(self.k * x + self.dx), round(self.k * y + self.dy),
                         self.k / pm.devicePixelRatio(), self.alpha)

    def scene(self, dev, view_proj, *args):
        """Сама 3D-сцена на весь экран. False — видеокарта не отвечает."""
        return self.view.show_scene(dev, self.pw, self.ph, view_proj, args)


if QOpenGLWidget is not None:
    class SceneView(QOpenGLWidget):
        """Нижний слой рабочего стола. Мышь проходит сквозь него."""

        def __init__(self, desk):
            super().__init__(desk)
            self.desk = desk
            self.setAttribute(Qt.WA_TransparentForMouseEvents)
            self.setFocusPolicy(Qt.NoFocus)
            self.setUpdateBehavior(QOpenGLWidget.NoPartialUpdate)
            self.quad = None
            self.failed = False
            self.n = 0
            self.lower()

        # --- жизнь контекста ---
        def initializeGL(self):
            try:
                self._start()
            except G.GLError as e:
                print(tr("3D на экране не заработало ({e})", e=e), file=sys.stderr)
                self.failed = True

        def _start(self):
            self.gl = self.context().functions()
            self.quad = G.Program(QUAD, QUAD_FRAG, uTex=0)
            self.shrink = G.Program(QUAD, G.SHRINK_FRAG, uTex=0)
            self.vao = QOpenGLVertexArrayObject()
            self.vao.create()
            self.sprites = {}                   # ключ QPixmap -> [текстура, когда рисовали]
            self.bg, self.bg_key = [], None     # слои неба: [(доля сдвига, текстура)]
            self.home = G.Home(self.context())
            self.context().aboutToBeDestroyed.connect(self.release)
            self.guests = self.desk.renderer.dev.guests
            self.guests.append(self.release)

        def release(self):
            """Вернуть видеопамять, пока контекст ещё жив."""
            if getattr(self, "quad", None) is None:
                return
            self.guests.remove(self.release)
            self.makeCurrent()
            for t, _ in self.sprites.values():
                t.destroy()
            self._drop_bg()
            self.vao.destroy()
            self.home.free()
            self.sprites, self.quad, self.shrink, self.home = {}, None, None, None
            self.doneCurrent()

        def _drop_bg(self):
            for _, t in self.bg:
                t.destroy()
            self.bg, self.bg_key = [], None

        def _load_bg(self):
            """Слои выбранного неба; нет файлов — одна картинка на весь экран."""
            desk, key = self.desk, self.desk.sky()
            if self.bg_key is not None and self.bg_key[0] == key and (self.bg_key[1] is None or self.bg_key[1] == desk.background().cacheKey()):
                return
            self._drop_bg()
            self.bg = [(d, premultiplied(img)) for d, img in sky.layers(key)]
            self.bg_key = key, None
            if not self.bg:
                bg = desk.background()
                self.bg, self.bg_key = [(None, premultiplied(bg.toImage()))], (key, bg.cacheKey())

        # --- кадр ---
        def paintGL(self):
            if self.failed or self.quad is None:
                self.desk.paint_scene(None)
                return
            self.n += 1
            self.canvas = Canvas(self, self.width(), self.height(), self.devicePixelRatioF())
            if self.n % KEEP_FRAMES == 0:
                self._forget()
            dev = self.desk.renderer.dev
            dev.use(self.home)                  # модели и сцена — сразу в контексте экрана
            try:
                self.desk.paint_scene(self.canvas)
            finally:
                dev.use(dev.own)

        def _forget(self):
            for k in [k for k, v in self.sprites.items() if self.n - v[1] > KEEP_FRAMES]:
                self.sprites.pop(k)[0].destroy()

        def _begin(self):
            """Обычное состояние для наложения картинок поверх кадра."""
            gl, c = self.gl, self.canvas
            gl.glViewport(0, 0, c.pw, c.ph)
            gl.glDisable(G.GL_DEPTH_TEST)
            gl.glDisable(G.GL_CULL_FACE)
            gl.glActiveTexture(G.GL_TEXTURE0)
            self.vao.bind()

        def _quad(self, pr, x, y, w, h):
            c = self.canvas         # место почти всегда новое: сравнивать с прошлым дольше, чем отправить
            self.gl.glUniform4f(pr.at("uRect"), x / c.pw, y / c.ph, w / c.pw, h / c.ph)
            self.gl.glDrawArrays(G.GL_TRIANGLE_STRIP, 0, 4)

        def show_scene(self, dev, w, h, view_proj, args):
            tg = dev.draw(w, h, view_proj, *args)
            if tg is None:
                return False
            self.gl.glBindFramebuffer(G.GL_FRAMEBUFFER, self.defaultFramebufferObject())
            self._begin()
            gl = self.gl
            self._load_bg()
            view, t = self.desk.sky_view(), self.desk.sky_time()
            gl.glDisable(G.GL_BLEND)
            gl.glBlendFunc(G.GL_ONE, G.GL_ONE_MINUS_SRC_ALPHA)
            self.quad.bind()
            self.quad.float("uAlpha", 1.0)
            for depth, tex in self.bg:
                tex.bind()
                self._quad(self.quad, *((0, 0, w, h) if depth is None else sky.shift(depth, w, h, view, t)))
                gl.glEnable(G.GL_BLEND)             # самый дальний слой сплошной, остальные поверх
            tg.shrink(self.shrink)
            gl.glBindTexture(G.GL_TEXTURE_2D, tg.flat.texture())
            self._quad(self.shrink, 0, 0, w, h)
            self.quad.bind()                    # дальше идут только подписи
            return True

        def sprite(self, pm, x, y, k, alpha):
            key = pm.cacheKey()
            hit = self.sprites.get(key)
            if hit is None:
                hit = self.sprites[key] = [premultiplied(pm.toImage()), 0]
            hit[1] = self.n
            hit[0].bind()
            self.quad.float("uAlpha", alpha)
            if abs(k - 1) < 0.002:
                k = 1.0
            self._quad(self.quad, x, y, pm.width() * k, pm.height() * k)
else:
    SceneView = None
