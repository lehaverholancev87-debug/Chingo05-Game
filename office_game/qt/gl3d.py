"""Маленький 3D-движок для офиса: объёмные модели, солнце с мягкими тенями, лампы.

Рисует видеокарта (OpenGL 3.3) в невидимый буфер, готовый кадр возвращается как QImage,
и поверх него обычный QPainter рисует подписи. Кроме PySide6 ничего не нужно.

Оси: x — вправо по карте офиса, y — вниз по карте, z — вверх; единица — клетка.
"""

import functools
import math
from array import array

from PySide6.QtCore import QCoreApplication
from PySide6.QtGui import (QColor, QMatrix4x4, QOffscreenSurface, QOpenGLContext, QSurfaceFormat, QVector3D,
                           QVector4D)
from PySide6.QtOpenGL import (QOpenGLBuffer, QOpenGLFramebufferObject, QOpenGLFramebufferObjectFormat,
                              QOpenGLShader, QOpenGLShaderProgram, QOpenGLTexture, QOpenGLVertexArrayObject)

SHADOW_SIZE = 2048
MAX_LIGHTS = 8
MAX_PIXELS = 2560 * 1440            # больше не считаем: кадр растянется, зато не будет тормозить

GL_TRIANGLES, GL_FLOAT = 0x0004, 0x1406
GL_COLOR_DEPTH = 0x4000 | 0x0100
GL_DEPTH_TEST, GL_BLEND, GL_CULL_FACE, GL_MULTISAMPLE = 0x0B71, 0x0BE2, 0x0B44, 0x809D
GL_ONE, GL_ONE_MINUS_SRC_ALPHA = 1, 0x0303
GL_TEXTURE_2D, GL_TEXTURE0 = 0x0DE1, 0x84C0
GL_RGBA8, GL_R32F, GL_RENDERER = 0x8058, 0x822E, 0x1F01
SOFTWARE = ("llvmpipe", "softpipe", "swiftshader", "gdi generic", "basic render", "software")


class GLError(RuntimeError):
    """3D недоступно: нет OpenGL 3.3 или его считает процессор."""


VERT = """#version 330 core
layout(location=0) in vec3 aPos;
layout(location=1) in vec3 aNormal;
layout(location=2) in vec4 aColor;
uniform mat4 uViewProj, uModel, uSunProj;
out vec3 vPos, vNormal;
out vec4 vColor, vSun;
void main() {
    vec4 w = uModel * vec4(aPos, 1.0);
    vPos = w.xyz;
    vNormal = mat3(uModel) * aNormal;
    vColor = aColor;
    vSun = uSunProj * vec4(w.xyz + normalize(vNormal) * 0.03, 1.0);
    gl_Position = uViewProj * w;
}
"""

FRAG = """#version 330 core
in vec3 vPos, vNormal;
in vec4 vColor, vSun;            // vColor: цвет (или координаты картинки) и собственное свечение
uniform sampler2D uShadow, uTex;
uniform bool uTextured;
uniform vec4 uTint;
uniform float uGloss;
uniform vec3 uEye, uSunDir;
uniform int uLights;
uniform vec4 uLightPos[8];       // xyz и сила
uniform vec3 uLightColor[8];
out vec4 frag;

float sunlight() {
    vec3 s = vSun.xyz * 0.5 + 0.5;
    if (any(lessThan(s, vec3(0.0))) || any(greaterThan(s, vec3(1.0)))) return 1.0;
    float texel = 1.3 / float(textureSize(uShadow, 0).x), lit = 0.0;
    for (int y = -2; y <= 2; y++)
        for (int x = -2; x <= 2; x++)
            lit += step(s.z - 0.0012, texture(uShadow, s.xy + vec2(x, y) * texel).r);
    return lit / 25.0;
}

void main() {
    vec3 base = vColor.rgb;
    float alpha = uTint.a;
    if (uTextured) {
        vec4 t = texture(uTex, vColor.xy);
        base = pow(t.rgb, vec3(2.2));
        alpha *= t.a;
    }
    base *= uTint.rgb;
    vec3 n = normalize(vNormal), v = normalize(uEye - vPos);
    float ndl = max(dot(n, uSunDir), 0.0);
    float sun = ndl > 0.0 ? ndl * sunlight() : 0.0;
    vec3 light = mix(vec3(0.24, 0.23, 0.30), vec3(0.42, 0.47, 0.60), n.z * 0.5 + 0.5)
               + vec3(1.0, 0.92, 0.78) * 0.92 * sun;
    for (int i = 0; i < uLights; i++) {
        vec3 d = uLightPos[i].xyz - vPos;
        float r2 = dot(d, d);
        light += uLightColor[i] * uLightPos[i].w * max(dot(n, d) / sqrt(r2 + 1e-4), 0.0) / (1.0 + 7.0 * r2);
    }
    vec3 col = base * light;
    float spec = pow(max(dot(n, normalize(uSunDir + v)), 0.0), 48.0) * sun;
    float rim = pow(1.0 - max(dot(n, v), 0.0), 4.0);
    col += uGloss * (vec3(0.55) * spec + vec3(0.10, 0.13, 0.20) * rim);
    col = mix(col, base, vColor.a);
    frag = vec4(pow(clamp(col, 0.0, 1.0), vec3(1.0 / 2.2)) * alpha, alpha);
}
"""

SHADOW_VERT = """#version 330 core
layout(location=0) in vec3 aPos;
uniform mat4 uSunProj, uModel;
void main() { gl_Position = uSunProj * uModel * vec4(aPos, 1.0); }
"""

SHADOW_FRAG = """#version 330 core
out vec4 frag;
void main() { frag = vec4(gl_FragCoord.z, 0.0, 0.0, 1.0); }
"""


@functools.lru_cache(maxsize=512)
def lin(color):
    """'#rrggbb' -> линейные r, g, b: свет складывается в них, а не в экранных цветах."""
    c = QColor(color)
    return tuple(v ** 2.2 for v in (c.redF(), c.greenF(), c.blueF()))


def tint(color, alpha=1.0):
    return QVector4D(*lin(color), alpha)


# ------------------------------------------------------------------ модели
class Mesh:
    """Набор треугольников. Вершина: место, нормаль, цвет, свечение (0 — освещается, 1 — светится само)."""

    def __init__(self):
        self.data = array("f")

    def tri(self, pts, normals, col, glow=0.0):
        rgb = lin(col) if isinstance(col, str) else col
        for p, n in zip(pts, normals):
            self.data.extend((*p, *n, *rgb, glow))

    def quad(self, pts, normals, col, glow=0.0):
        self.tri((pts[0], pts[1], pts[2]), (normals[0], normals[1], normals[2]), col, glow)
        self.tri((pts[0], pts[2], pts[3]), (normals[0], normals[2], normals[3]), col, glow)

    def picture(self, pts, normal, glow=0.0):
        """Прямоугольник под картинку: углы — левый верхний, правый верхний, правый нижний, левый нижний."""
        uv = ((0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0))
        for i in (0, 1, 2, 0, 2, 3):
            self.data.extend((*pts[i], *normal, *uv[i], glow))
        return self

    def box(self, x0, y0, z0, x1, y1, z1, col, r=0.02, glow=0.0):
        """Коробка со скруглёнными рёбрами: скругление ловит свет, и предмет не выглядит бумажным."""
        lo, hi = (x0, y0, z0), (x1, y1, z1)
        r = min(r, *((hi[i] - lo[i]) * 0.45 for i in range(3)))
        col = lin(col)

        def corner(s, axis):                    # угол s, отодвинутый от рёбер в плоскости грани axis
            return tuple((hi[i] if s[i] > 0 else lo[i]) - (0 if i == axis else s[i] * r) for i in range(3))

        def normal(axis, sign):
            return tuple(float(sign) if i == axis else 0.0 for i in range(3))

        for ax in range(3):
            u, v = [i for i in range(3) if i != ax]
            for s in (-1, 1):
                cs = []
                for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                    c = [0, 0, 0]
                    c[ax], c[u], c[v] = s, a, b
                    cs.append(corner(c, ax))
                self.quad(cs, [normal(ax, s)] * 4, col, glow)
            # четыре ребра, параллельные оси ax
            for a in (-1, 1):
                for b in (-1, 1):
                    c0, c1 = [0, 0, 0], [0, 0, 0]
                    c0[ax], c1[ax] = -1, 1
                    c0[u] = c1[u] = a
                    c0[v] = c1[v] = b
                    nu, nv = normal(u, a), normal(v, b)
                    self.quad((corner(c0, u), corner(c1, u), corner(c1, v), corner(c0, v)), (nu, nu, nv, nv), col, glow)
        for sx in (-1, 1):
            for sy in (-1, 1):
                for sz in (-1, 1):
                    s = (sx, sy, sz)
                    self.tri([corner(s, i) for i in range(3)], [normal(i, s[i]) for i in range(3)], col, glow)
        return self

    def lathe(self, center, profile, col, n=24, axis="z", glow=0.0):
        """Тело вращения: profile — точки (радиус, высота). Плавные изгибы сглажены, резкие остаются рёбрами."""
        col = lin(col)
        seg = []
        for (r0, z0), (r1, z1) in zip(profile, profile[1:]):
            ln = math.hypot(r1 - r0, z1 - z0) or 1.0
            seg.append(((z1 - z0) / ln, (r0 - r1) / ln))

        def smooth(a, b):
            if a[0] * b[0] + a[1] * b[1] < 0.6:
                return a
            x, y = a[0] + b[0], a[1] + b[1]
            ln = math.hypot(x, y)
            return x / ln, y / ln

        def put(r, z, c, s, base=(0, 0, 0)):
            a, b = r * c, r * s
            v = {"z": (a, b, z), "x": (z, a, b), "y": (a, z, b)}[axis]
            return tuple(v[i] + base[i] for i in range(3))
        ring = [(math.cos(i * math.tau / n), math.sin(i * math.tau / n)) for i in range(n + 1)]
        for i, sn in enumerate(seg):
            n0 = smooth(sn, seg[i - 1]) if i else sn
            n1 = smooth(sn, seg[i + 1]) if i + 1 < len(seg) else sn
            (r0, z0), (r1, z1) = profile[i], profile[i + 1]
            for a, b in zip(ring, ring[1:]):
                self.quad((put(r0, z0, *a, center), put(r0, z0, *b, center), put(r1, z1, *b, center),
                           put(r1, z1, *a, center)),
                          (put(*n0, *a), put(*n0, *b), put(*n1, *b), put(*n1, *a)), col, glow)
        return self

    def ellipsoid(self, center, radii, col, n=18, glow=0.0, turn=0.0, tilt=0.0):
        """Эллипсоид; tilt наклоняет его ось z, turn поворачивает наклон вокруг вертикали (радианы)."""
        col = lin(col)
        ct, st, ca, sa = math.cos(tilt), math.sin(tilt), math.cos(turn), math.sin(turn)

        def rot(x, y, z):
            x, z = x * ct + z * st, z * ct - x * st
            return x * ca - y * sa, x * sa + y * ca, z

        def vert(i, j):
            th, ph = math.pi * i / m, math.tau * j / n
            d = (math.sin(th) * math.cos(ph), math.sin(th) * math.sin(ph), math.cos(th))
            p = rot(*(d[k] * radii[k] for k in range(3)))
            nn = [d[k] / radii[k] for k in range(3)]
            ln = math.hypot(*nn)
            return tuple(p[k] + center[k] for k in range(3)), rot(*(v / ln for v in nn))
        m = max(6, n // 2)
        grid = [[vert(i, j) for j in range(n + 1)] for i in range(m + 1)]
        for i in range(m):
            for j in range(n):
                q = (grid[i][j], grid[i][j + 1], grid[i + 1][j + 1], grid[i + 1][j])
                self.quad([v[0] for v in q], [v[1] for v in q], col, glow)
        return self


def place(x=0.0, y=0.0, z=0.0, turn=0.0, scale=None, roll=0.0, pitch=0.0):
    """Матрица модели: сдвиг, поворот вокруг вертикали (радианы), наклоны (градусы), размер."""
    m = QMatrix4x4()
    m.translate(x, y, z)
    if turn:
        m.rotate(math.degrees(turn), 0, 0, 1)
    if roll:
        m.rotate(roll, 0, 1, 0)
    if pitch:
        m.rotate(pitch, 1, 0, 0)
    if scale is not None:
        m.scale(*(scale if isinstance(scale, tuple) else (scale,) * 3))
    return m


WHITE = QVector4D(1, 1, 1, 1)


class Draw:
    """Одна модель в кадре."""
    __slots__ = ("mesh", "model", "tint", "tex", "shadow", "gloss")

    def __init__(self, mesh, model=None, tint=WHITE, tex=None, shadow=True, gloss=0.25):
        self.mesh, self.model = mesh, model if model is not None else QMatrix4x4()
        self.tint, self.tex, self.shadow, self.gloss = tint, tex, shadow, gloss


# ------------------------------------------------------------------ видеокарта
class Device:
    """Невидимый OpenGL: шейдеры, загруженные модели и картинки. Один на всю игру."""

    def __init__(self):
        fmt = QSurfaceFormat()
        fmt.setVersion(3, 3)
        fmt.setProfile(QSurfaceFormat.CoreProfile)
        self.ctx = QOpenGLContext()
        self.ctx.setFormat(fmt)
        if not self.ctx.create():
            raise GLError("не удалось создать контекст OpenGL")
        self.surface = QOffscreenSurface()
        self.surface.setFormat(self.ctx.format())
        self.surface.create()
        if not self.surface.isValid() or not self.ctx.makeCurrent(self.surface):
            raise GLError("не удалось включить OpenGL")
        got = self.ctx.format()
        self.gl = self.ctx.functions()
        self.name = str(self.gl.glGetString(GL_RENDERER))
        if (got.majorVersion(), got.minorVersion()) < (3, 3):
            raise GLError(f"нужен OpenGL 3.3, есть {got.majorVersion()}.{got.minorVersion()}")
        if any(s in self.name.lower() for s in SOFTWARE):
            raise GLError(f"OpenGL без видеокарты ({self.name})")
        self.meshes, self.textures, self.targets = {}, {}, {}
        self.main, self.u = self._program(VERT, FRAG, (
            "uViewProj", "uModel", "uSunProj", "uShadow", "uTex", "uTextured", "uTint", "uGloss", "uEye", "uSunDir",
            "uLights", *(f"{n}[{i}]" for n in ("uLightPos", "uLightColor") for i in range(MAX_LIGHTS))))
        self.depth, self.du = self._program(SHADOW_VERT, SHADOW_FRAG, ("uSunProj", "uModel"))
        f = QOpenGLFramebufferObjectFormat()
        f.setAttachment(QOpenGLFramebufferObject.Depth)
        f.setInternalTextureFormat(GL_R32F)
        self.shadow = QOpenGLFramebufferObject(SHADOW_SIZE, SHADOW_SIZE, f)
        if not self.shadow.isValid():
            raise GLError("видеокарта не поддерживает карту теней")

    @staticmethod
    def _program(vert, frag, uniforms):
        pr = QOpenGLShaderProgram()
        if not (pr.addShaderFromSourceCode(QOpenGLShader.Vertex, vert)
                and pr.addShaderFromSourceCode(QOpenGLShader.Fragment, frag) and pr.link()):
            raise GLError("шейдер не собрался: " + pr.log())
        return pr, {n: pr.uniformLocation(n) for n in uniforms}

    def mesh(self, key, build):
        """Модель по ключу; build() -> Mesh вызывается один раз."""
        hit = self.meshes.get(key)
        if hit is None:
            self.ctx.makeCurrent(self.surface)
            data = build().data
            vao = QOpenGLVertexArrayObject()
            vao.create()
            vao.bind()
            vbo = QOpenGLBuffer(QOpenGLBuffer.VertexBuffer)
            vbo.create()
            vbo.bind()
            raw = data.tobytes()
            vbo.allocate(raw, len(raw))
            self.main.bind()
            for loc, off, size in ((0, 0, 3), (1, 12, 3), (2, 24, 4)):
                self.main.enableAttributeArray(loc)
                self.main.setAttributeBuffer(loc, GL_FLOAT, off, size, 40)
            vao.release()
            vbo.release()
            hit = self.meshes[key] = (vao, vbo, len(data) // 10)
        return hit

    def texture(self, key, paint):
        """Картинка по ключу; paint() -> QImage вызывается один раз."""
        hit = self.textures.get(key)
        if hit is None:
            self.ctx.makeCurrent(self.surface)
            hit = QOpenGLTexture(paint())
            hit.setMinMagFilters(QOpenGLTexture.LinearMipMapLinear, QOpenGLTexture.Linear)
            hit.setWrapMode(QOpenGLTexture.ClampToEdge)
            hit.setMaximumAnisotropy(8)
            self.textures[key] = hit
        return hit

    @staticmethod
    def _free(item):
        for x in (item[:2] if isinstance(item, tuple) else (item,)):
            x.destroy()

    def _target(self, w, h):
        """Буферы кадра: со сглаживанием и обычный, из которого читаем картинку."""
        hit = self.targets.pop((w, h), None)
        if hit is None:
            f = QOpenGLFramebufferObjectFormat()
            f.setAttachment(QOpenGLFramebufferObject.Depth)
            f.setInternalTextureFormat(GL_RGBA8)
            f.setSamples(4)
            flat = QOpenGLFramebufferObjectFormat()
            flat.setInternalTextureFormat(GL_RGBA8)
            hit = QOpenGLFramebufferObject(w, h, f), QOpenGLFramebufferObject(w, h, flat)
        self.targets[(w, h)] = hit
        while len(self.targets) > 2:            # игра и меню; при растягивании окна старые не копим
            self.targets.pop(next(iter(self.targets)))
        return hit

    def render(self, w, h, view_proj, eye, sun_proj, sun_dir, solid, clear=(), lights=()):
        """Кадр w×h с прозрачным фоном. solid — обычные модели, clear — прозрачные, рисуются последними."""
        if not self.ctx.makeCurrent(self.surface):
            return None
        gl = self.gl
        gl.glDisable(GL_CULL_FACE)
        gl.glEnable(GL_DEPTH_TEST)
        gl.glDisable(GL_BLEND)
        gl.glDepthMask(True)

        self.shadow.bind()
        gl.glViewport(0, 0, SHADOW_SIZE, SHADOW_SIZE)
        gl.glClearColor(1, 1, 1, 1)
        gl.glClear(GL_COLOR_DEPTH)
        pr, u = self.depth, self.du
        pr.bind()
        pr.setUniformValue(u["uSunProj"], sun_proj)
        for d in solid:
            if d.shadow:
                pr.setUniformValue(u["uModel"], d.model)
                d.mesh[0].bind()
                gl.glDrawArrays(GL_TRIANGLES, 0, d.mesh[2])

        ms, flat = self._target(w, h)
        ms.bind()
        gl.glViewport(0, 0, w, h)
        gl.glEnable(GL_MULTISAMPLE)
        gl.glClearColor(0, 0, 0, 0)
        gl.glClear(GL_COLOR_DEPTH)
        pr, u = self.main, self.u
        pr.bind()
        pr.setUniformValue(u["uViewProj"], view_proj)
        pr.setUniformValue(u["uSunProj"], sun_proj)
        pr.setUniformValue(u["uEye"], QVector3D(*eye))
        pr.setUniformValue(u["uSunDir"], QVector3D(*sun_dir))
        lights = lights[:MAX_LIGHTS]
        pr.setUniformValue1i(u["uLights"], len(lights))
        for i, (pos, power, col) in enumerate(lights):
            pr.setUniformValue(u[f"uLightPos[{i}]"], QVector4D(*pos, power))
            pr.setUniformValue(u[f"uLightColor[{i}]"], QVector3D(*lin(col)))
        pr.setUniformValue1i(u["uShadow"], 1)
        pr.setUniformValue1i(u["uTex"], 0)
        gl.glActiveTexture(GL_TEXTURE0 + 1)
        gl.glBindTexture(GL_TEXTURE_2D, self.shadow.texture())
        gl.glActiveTexture(GL_TEXTURE0)
        gl.glEnable(GL_BLEND)
        gl.glBlendFunc(GL_ONE, GL_ONE_MINUS_SRC_ALPHA)
        for group in (solid, clear):
            gl.glDepthMask(group is solid)
            for d in group:
                pr.setUniformValue(u["uModel"], d.model)
                pr.setUniformValue(u["uTint"], d.tint)
                pr.setUniformValue1f(u["uGloss"], d.gloss)
                pr.setUniformValue1i(u["uTextured"], int(d.tex is not None))
                if d.tex is not None:
                    d.tex.bind()
                d.mesh[0].bind()
                gl.glDrawArrays(GL_TRIANGLES, 0, d.mesh[2])
        gl.glDepthMask(True)
        d.mesh[0].release()
        pr.release()
        QOpenGLFramebufferObject.blitFramebuffer(flat, ms)
        img = flat.toImage(True)
        flat.release()
        return img

    def close(self):
        if self.ctx.makeCurrent(self.surface):
            for store in (self.meshes, self.textures):
                for item in store.values():
                    self._free(item)
                store.clear()
            self.targets.clear()
            self.shadow = self.main = self.depth = None
            self.ctx.doneCurrent()


_device = None


def device():
    """Общее устройство; GLError, если 3D на этом компьютере не заработает (второй раз не пробуем)."""
    global _device
    if _device is None:
        try:
            _device = Device()
            QCoreApplication.instance().aboutToQuit.connect(_device.close)
        except GLError as e:
            _device = e
    if isinstance(_device, GLError):
        raise _device
    return _device
