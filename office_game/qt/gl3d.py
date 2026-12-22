"""Маленький 3D-движок для офиса: объёмные модели, солнце с мягкими тенями, лампы, свечение.

Рисует видеокарта (OpenGL 3.3) в невидимый буфер, готовый кадр возвращается как QImage,
и поверх него обычный QPainter рисует подписи. Кроме PySide6 ничего не нужно.

Кадр: карта теней -> уменьшенный буфер мест и нормалей -> затенение углов (SSAO) -> сама сцена
со сглаживанием -> ореолы светящихся предметов. Одинаковые модели рисуются одним вызовом.

Оси: x — вправо по карте офиса, y — вниз по карте, z — вверх; единица — клетка.
"""

import functools
import math
import sys
import statistics
import threading
import time
from array import array

from PySide6.QtCore import QAbstractEventDispatcher, QCoreApplication, QSize
from PySide6.QtGui import (QColor, QImage, QMatrix4x4, QOffscreenSurface, QOpenGLContext, QSurfaceFormat, QVector2D,
                           QVector3D, QVector4D)
from PySide6.QtOpenGL import (QOpenGLBuffer, QOpenGLFramebufferObject, QOpenGLFramebufferObjectFormat,
                              QOpenGLShader, QOpenGLShaderProgram, QOpenGLTexture, QOpenGLVertexArrayObject)

from ..i18n import tr

MAX_LIGHTS = 8
MAX_PIXELS = 2560 * 1440            # больше не считаем: кадр растянется, зато не будет тормозить

# Качество: 2 — всё, 1 — дешёвые тени и затенение углов, 0 — без затенения углов и ореолов.
QUALITY = 2
SLOW_FRAME = 0.024                  # кадр дольше (секунды) — качество само снижается
SLOW_COUNT = 40                     # по стольким кадрам судим
SHADOW_SIZE = (1024, 1536, 2048)
SHADOW_TAPS = (1, 2, 3)             # радиус размытия тени в выборках
SHADOW_SOFT = 0.0055                # ширина полутени в долях карты теней
AO_SAMPLES = (0, 8, 14)
SAMPLES = (4, 4, 8)                 # сглаживание краёв

GL_TRIANGLES, GL_FLOAT, GL_UNSIGNED_BYTE, GL_BGRA = 0x0004, 0x1406, 0x1401, 0x80E1
GL_COLOR, GL_DEPTH = 0x4000, 0x0100
GL_DEPTH_TEST, GL_BLEND, GL_CULL_FACE, GL_MULTISAMPLE = 0x0B71, 0x0BE2, 0x0B44, 0x809D
GL_ONE, GL_ONE_MINUS_SRC_COLOR, GL_ONE_MINUS_SRC_ALPHA = 1, 0x0301, 0x0303
GL_TEXTURE_2D, GL_TEXTURE_BUFFER, GL_TEXTURE0 = 0x0DE1, 0x8C2A, 0x84C0
GL_MIN_FILTER, GL_MAG_FILTER, GL_LINEAR = 0x2801, 0x2800, 0x2601
GL_FRAMEBUFFER, GL_DEPTH_ATTACHMENT, GL_COLOR0 = 0x8D40, 0x8D00, 0x8CE0
GL_RGBA8, GL_R8, GL_RGBA16F, GL_RGBA32F, GL_RENDERER = 0x8058, 0x8229, 0x881A, 0x8814, 0x1F01
T_TEX, T_SHADOW, T_INST, T_AO, T_GEOM = range(5)         # номера текстурных входов
SOFTWARE = ("llvmpipe", "softpipe", "swiftshader", "gdi generic", "basic render", "software")


class GLError(RuntimeError):
    """3D недоступно: нет OpenGL 3.3 или его считает процессор."""


# Данные каждой копии модели (матрица, цвет, блеск) лежат в одном буфере на весь кадр.
INSTANCE = """#version 330 core
layout(location=0) in vec3 aPos;
layout(location=1) in vec3 aNormal;
layout(location=2) in vec4 aColor;
uniform samplerBuffer uInst;
uniform int uBase;
mat4 model() {
    int i = (uBase + gl_InstanceID) * 6;
    return mat4(texelFetch(uInst, i), texelFetch(uInst, i + 1), texelFetch(uInst, i + 2), texelFetch(uInst, i + 3));
}
vec4 extra(int k) { return texelFetch(uInst, (uBase + gl_InstanceID) * 6 + k); }
vec3 turned(mat4 m) {            // нормаль верна и для сплющенных моделей
    return normalize(mat3(cross(m[1].xyz, m[2].xyz), cross(m[2].xyz, m[0].xyz), cross(m[0].xyz, m[1].xyz)) * aNormal);
}
"""

VERT = INSTANCE + """
uniform mat4 uViewProj, uSunProj;
centroid out vec3 vPos, vNormal, vSun;
centroid out vec4 vColor;
flat out vec4 vTint;
flat out float vGloss;
void main() {
    mat4 m = model();
    vec4 w = m * vec4(aPos, 1.0);
    vPos = w.xyz;
    vNormal = turned(m);
    vColor = aColor;
    vTint = extra(4);
    vGloss = extra(5).x;
    vSun = (uSunProj * vec4(w.xyz + vNormal * 0.02, 1.0)).xyz * 0.5 + 0.5;
    gl_Position = uViewProj * w;
}
"""

# Нормаль, упакованная в одно число: 0 остаётся признаком пустого места.
PACK = """
float pack(vec3 n) {
    n /= abs(n.x) + abs(n.y) + abs(n.z);
    vec2 e = n.z >= 0.0 ? n.xy : (1.0 - abs(n.yx)) * vec2(n.x >= 0.0 ? 1.0 : -1.0, n.y >= 0.0 ? 1.0 : -1.0);
    e = floor((e * 0.5 + 0.5) * 4094.0 + 0.5);
    return 1.0 + e.x + e.y * 4096.0;
}
vec3 unpack(float w) {
    w -= 1.0;
    float y = floor(w / 4096.0);
    vec2 e = vec2(w - y * 4096.0, y) / 4094.0 * 2.0 - 1.0;
    vec3 n = vec3(e, 1.0 - abs(e.x) - abs(e.y));
    float t = max(-n.z, 0.0);
    n.xy -= vec2(n.x >= 0.0 ? t : -t, n.y >= 0.0 ? t : -t);
    return normalize(n);
}
"""

FRAG = "#version 330 core\n" + PACK + """
centroid in vec3 vPos, vNormal, vSun;
centroid in vec4 vColor;         // цвет (или координаты картинки) и собственное свечение
flat in vec4 vTint;
flat in float vGloss;
uniform sampler2D uTex, uAO, uGeom;
uniform sampler2DShadow uShadow;
uniform mat3 uSunNormal;
uniform bool uTextured;
uniform vec3 uEye, uSunDir, uBounce;
uniform int uLights, uTaps;
uniform float uSpread, uAOScale; // шаг выборок тени; размер буфера затенения относительно кадра (0 — его нет)
uniform vec4 uLightPos[8];       // xyz и сила
uniform vec3 uLightColor[8];
out vec4 frag;

float sunlight(vec3 n) {
    if (any(lessThan(vSun, vec3(0.0))) || any(greaterThan(vSun, vec3(1.0)))) return 1.0;
    vec3 sn = uSunNormal * n;                       // наклон поверхности: без него на склонах полосы
    vec2 slope = clamp(-sn.xy / min(sn.z, -1e-4), -3.0, 3.0);
    float lit = 0.0, sum = 0.0;
    for (int y = -uTaps; y <= uTaps; y++)
        for (int x = -uTaps; x <= uTaps; x++) {
            vec2 o = vec2(x, y);
            float w = exp(-dot(o, o) / float(uTaps * uTaps + 1));
            o *= uSpread;
            lit += w * texture(uShadow, vec3(vSun.xy + o, vSun.z + dot(slope, o) - 0.0006));
            sum += w;
        }
    return lit / sum;
}

float corners(vec3 n) {          // затенение углов: из уменьшенного буфера берём точки той же поверхности
    if (uAOScale == 0.0) return 1.0;
    vec2 p = gl_FragCoord.xy * uAOScale - 0.5, f = fract(p);
    ivec2 c = ivec2(floor(p)), top = textureSize(uAO, 0) - 1;
    float ao = 0.0, sum = 0.0;
    for (int i = 0; i < 4; i++) {
        ivec2 o = ivec2(i & 1, i >> 1), q = clamp(c + o, ivec2(0), top);
        vec4 g = texelFetch(uGeom, q, 0);
        if (g.w == 0.0) continue;
        vec2 b = mix(1.0 - f, f, vec2(o));
        float w = (b.x * b.y + 0.01) * (1e-3 + exp(-60.0 * abs(dot(n, g.xyz - vPos)))
                                        * pow(max(dot(n, unpack(g.w)), 0.0), 4.0));
        ao += w * texelFetch(uAO, q, 0).r;
        sum += w;
    }
    return sum > 0.0 ? ao / sum : 1.0;
}

vec3 tone(vec3 c) {              // мягкий потолок яркости: белое не выгорает, цвет не бледнеет
    c = max(mix(vec3(dot(c, vec3(0.2126, 0.7152, 0.0722))), c, 1.12), 0.0);
    float top = max(max(c.r, c.g), max(c.b, 1e-4));
    float t = top < 0.55 ? top : 0.55 + 0.45 * (1.0 - exp((0.55 - top) / 0.45));
    c *= t / top;
    return mix(c, vec3(t), 0.25 * smoothstep(0.9, 2.5, top));
}

void main() {
    vec3 base = vColor.rgb;
    float alpha = vTint.a;
    if (uTextured) {
        vec4 t = texture(uTex, vColor.xy);
        base = pow(t.rgb / max(t.a, 1e-3), vec3(2.2));
        alpha *= t.a;
    }
    base *= vTint.rgb;
    vec3 n = normalize(vNormal), v = normalize(uEye - vPos);
    float ao = corners(n), ndl = max(dot(n, uSunDir), 0.0);
    float sun = ndl > 0.0 ? ndl * sunlight(n) : 0.0;
    vec3 shade = pow(vec3(ao), 1.0 - 0.45 * base);              // отражённый свет подкрашивает углы
    float up = n.z * 0.5 + 0.5, low = smoothstep(-1.0, -0.1, vPos.z);
    vec3 light = (mix(uBounce, vec3(0.32, 0.39, 0.57), up) * mix(0.55, 1.0, low)) * shade
               + vec3(1.16, 1.02, 0.80) * sun * mix(0.75, 1.0, ao);
    for (int i = 0; i < uLights; i++) {
        vec3 d = uLightPos[i].xyz - vPos;
        float r2 = dot(d, d);
        light += uLightColor[i] * uLightPos[i].w * ao * max(dot(n, d) / sqrt(r2 + 1e-4), 0.0) / (1.0 + 7.0 * r2);
    }
    vec3 col = base * light;
    float spec = pow(max(dot(n, normalize(uSunDir + v)), 0.0), 60.0) * sun;
    float rim = pow(1.0 - max(dot(n, v), 0.0), 3.0) * up * ao;
    col += vGloss * (vec3(0.60, 0.56, 0.48) * spec + vec3(0.16, 0.21, 0.32) * rim);
    col = mix(tone(col), min(base, 1.0), vColor.a);
    frag = vec4(pow(col, vec3(1.0 / 2.2)) * alpha, alpha);
}
"""

SHADOW_VERT = INSTANCE + """
uniform mat4 uSunProj;
void main() { gl_Position = uSunProj * model() * vec4(aPos, 1.0); }
"""

SHADOW_FRAG = """#version 330 core
void main() {}
"""

GEOM_FRAG = "#version 330 core\n" + PACK + """
centroid in vec3 vPos, vNormal;
centroid in vec4 vColor;
flat in vec4 vTint;
uniform sampler2D uTex;
uniform bool uTextured;
layout(location=0) out vec4 geom;
layout(location=1) out vec4 glow;
void main() {
    vec3 c = vColor.rgb;
    if (uTextured) {
        vec4 t = texture(uTex, vColor.xy);
        if (t.a < 0.5) discard;
        c = pow(t.rgb / t.a, vec3(2.2));
    }
    geom = vec4(vPos, pack(normalize(vNormal)));
    glow = vec4(c * vTint.rgb * vColor.a * vColor.a, 1.0);
}
"""

SCREEN = """#version 330 core
void main() { gl_Position = vec4(vec2(gl_VertexID & 1, gl_VertexID >> 1) * 4.0 - 1.0, 0.0, 1.0); }
"""

AO_FRAG = "#version 330 core\n" + PACK + """
uniform sampler2D uGeom;
uniform vec4 uDepth;             // строка матрицы: расстояние от камеры
uniform float uScale;            // точек буфера на единицу длины на расстоянии 1
uniform int uCount;
out vec4 frag;
const float R = 0.55;
void main() {
    ivec2 c = ivec2(gl_FragCoord.xy), top = textureSize(uGeom, 0) - 1;
    vec4 g = texelFetch(uGeom, c, 0);
    frag = vec4(1.0);
    if (g.w == 0.0) return;
    vec3 n = unpack(g.w);
    float px = min(R * uScale / dot(uDepth, vec4(g.xyz, 1.0)), 160.0);
    float a = 6.2832 * fract(52.9829189 * fract(dot(gl_FragCoord.xy, vec2(0.06711056, 0.00583715)))), occ = 0.0;
    float shift = fract(a * 7.31);
    for (int i = 0; i < uCount; i++) {
        float k = (float(i) + shift) / float(uCount);
        ivec2 q = c + ivec2(round(vec2(cos(a), sin(a)) * (1.0 + px * k * k)));
        a += 2.39996;
        if (any(lessThan(q, ivec2(0))) || any(greaterThan(q, top))) continue;
        vec4 s = texelFetch(uGeom, q, 0);
        if (s.w == 0.0) continue;
        vec3 d = s.xyz - g.xyz;
        float r2 = dot(d, d), fade = max(0.0, 1.0 - r2 / (R * R));
        occ += fade * max(dot(d, n) - 0.006, 0.0) / sqrt(r2 + 1e-4);
    }
    frag = vec4(pow(max(0.0, 1.0 - 1.5 * occ / float(uCount)), 1.5));
}
"""

BLUR_FRAG = "#version 330 core\n" + PACK + """
uniform sampler2D uAO, uGeom;
uniform vec2 uStep;
out vec4 frag;
void main() {
    ivec2 c = ivec2(gl_FragCoord.xy), top = textureSize(uAO, 0) - 1;
    vec4 g = texelFetch(uGeom, c, 0);
    frag = vec4(1.0);
    if (g.w == 0.0) return;
    vec3 n = unpack(g.w);
    float ao = 0.0, sum = 0.0;
    for (int i = -4; i <= 4; i++) {
        ivec2 q = clamp(c + i * ivec2(uStep), ivec2(0), top);
        vec4 s = texelFetch(uGeom, q, 0);
        if (s.w == 0.0) continue;
        float w = exp(-0.10 * float(i * i) - 40.0 * abs(dot(n, s.xyz - g.xyz))) * max(dot(n, unpack(s.w)), 0.0);
        ao += w * texelFetch(uAO, q, 0).r;
        sum += w;
    }
    frag = vec4(sum > 0.0 ? ao / sum : 1.0);
}
"""

# Ореол: свечение размывается в уменьшенных копиях и складывается с картинкой.
BLOOM_FRAG = """#version 330 core
uniform sampler2D uTex;
uniform vec2 uPixel;             // шаг выборки в координатах текстуры, на которую рисуем
uniform float uGain;
out vec4 frag;
void main() {
    vec2 p = gl_FragCoord.xy * uPixel;
    vec3 c = texture(uTex, p).rgb * 4.0;
    for (int i = 0; i < 4; i++) {
        vec2 o = vec2((i & 1) * 2 - 1, (i >> 1) * 2 - 1) * uPixel;
        c += texture(uTex, p + o * 0.5).rgb * 2.0 + texture(uTex, p + vec2(o.x, 0.0) * float(i & 1)
             + vec2(0.0, o.y) * float(1 - (i & 1))).rgb;
    }
    c *= uGain / 16.0;
    frag = vec4(c, max(c.r, max(c.g, c.b)));
}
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
class Program:
    """Шейдер; одинаковое значение второй раз не отправляется."""

    def __init__(self, vert, frag, **units):
        self.pr = pr = QOpenGLShaderProgram()
        if not (pr.addShaderFromSourceCode(QOpenGLShader.Vertex, vert)
                and pr.addShaderFromSourceCode(QOpenGLShader.Fragment, frag) and pr.link()):
            raise GLError(tr("шейдер не собрался: {log}", log=pr.log()))
        self.loc, self.last = {}, {}
        self.bind = pr.bind
        self.bind()
        for name, unit in units.items():
            self.int(name, unit)

    def _new(self, name, value):
        if self.last.get(name) == value:
            return None
        self.last[name] = value
        if name not in self.loc:
            self.loc[name] = self.pr.uniformLocation(name)
        return self.loc[name]

    def int(self, name, value):
        loc = self._new(name, value)
        if loc is not None:
            self.pr.setUniformValue1i(loc, value)

    def float(self, name, value):
        loc = self._new(name, value)
        if loc is not None:
            self.pr.setUniformValue1f(loc, value)

    def set(self, name, value):
        """Вектор или матрица."""
        loc = self._new(name, value)
        if loc is not None:
            self.pr.setUniformValue(loc, value)


class Target:
    """Буферы кадра одного размера и качества."""

    def __init__(self, gl, w, h, quality):
        fbo = self._fbo
        self.key, self.size = (w, h, quality), (w, h)
        self.ms = fbo(w, h, GL_RGBA8, SAMPLES[quality], True)
        self.flat = fbo(w, h, GL_RGBA8)
        self.image = QImage(w, h, QImage.Format_ARGB32_Premultiplied)
        self.geom, self.ao, self.bloom = None, (), []
        if not (self.ms.isValid() and self.flat.isValid()):
            raise GLError(tr("видеокарте не хватило памяти на кадр"))
        if quality:
            hw, hh = (w + 1) // 2, (h + 1) // 2
            self.geom = fbo(hw, hh, GL_RGBA32F, depth=True)
            self.geom.addColorAttachment(QSize(hw, hh), GL_RGBA16F)
            self.ao = fbo(hw, hh, GL_R8), fbo(hw, hh, GL_R8)
            for i in (2, 3, 4):
                self.bloom.append(fbo(max(1, w >> i), max(1, h >> i), GL_RGBA16F))
            for t in (self.geom.textures()[1], *(b.texture() for b in self.bloom)):
                gl.glBindTexture(GL_TEXTURE_2D, t)
                gl.glTexParameteri(GL_TEXTURE_2D, GL_MIN_FILTER, GL_LINEAR)
                gl.glTexParameteri(GL_TEXTURE_2D, GL_MAG_FILTER, GL_LINEAR)
        self.ok = all(f.isValid() for f in (self.geom, *self.ao, *self.bloom) if f)

    def read(self, gl):
        """Готовый кадр. Память картинки одна на все кадры: это вдвое быстрее, чем toImage()."""
        self.flat.bind()
        gl.glReadPixels(0, 0, *self.size, GL_BGRA, GL_UNSIGNED_BYTE, self.image.bits())
        self.flat.release()
        return QImage(self.image)               # если прошлый кадр ещё нужен, bits() сам сделает копию

    @staticmethod
    def _fbo(w, h, fmt, samples=0, depth=False):
        f = QOpenGLFramebufferObjectFormat()
        f.setInternalTextureFormat(fmt)
        f.setSamples(samples)
        if depth:
            f.setAttachment(QOpenGLFramebufferObject.Depth)
        return QOpenGLFramebufferObject(w, h, f)


FLIP = QMatrix4x4(1, 0, 0, 0, 0, -1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1)      # рисуем вверх ногами: так читает QImage


class Workshop:
    """Строит модели заранее в фоновом потоке, чтобы новый бот или ранг не задерживал кадр.

    Поток делит с интерфейсом один интерпретатор, поэтому пока интерфейс занят, он ждёт.
    """
    WAIT_S, GRACE_S = 0.03, 0.002       # дольше не ждём; столько работаем, если не дождались

    def __init__(self):
        self.lock = threading.Lock()
        self.queue, self.ready = {}, {}         # ключ -> build и ключ -> байты вершин
        self.now, self.done = None, None        # что строится сейчас и событие «построено»
        self.closed = False
        self.busy, self.free = False, threading.Event()
        self.urgent = False                     # модель нужна кадру прямо сейчас: не уступать
        self.grace = 0.0

    def ui_begin(self):
        self.free.clear()
        self.busy = True

    def ui_end(self):
        self.busy = False
        self.free.set()

    def _yield(self, _frame, _event, _arg):
        """Вызывается на входе в каждую функцию фонового потока (sys.settrace)."""
        if self.busy and not self.urgent and time.perf_counter() >= self.grace:
            if not self.free.wait(self.WAIT_S):
                self.grace = time.perf_counter() + self.GRACE_S

    def add(self, key, build):
        with self.lock:
            if self.closed or key in self.queue or key in self.ready or key == self.now:
                return
            self.queue[key] = build
            if self.done is None:               # поток живёт, только пока есть работа
                self.done = threading.Event()
                threading.Thread(target=self._work, name="models", daemon=True).start()

    def _work(self):
        sys.settrace(self._yield)
        while True:
            with self.lock:
                if self.closed or not self.queue:
                    self.now = self.done = None
                    return
                self.now = next(iter(self.queue))
                build, done = self.queue.pop(self.now), self.done
            try:
                raw = build().data.tobytes()
            except Exception:                   # ошибку покажет обычная сборка в кадре
                raw = None
            with self.lock:
                if raw is not None:
                    self.ready[self.now] = raw
                self.now, self.done = None, threading.Event()
            done.set()

    def take(self, key):
        """Готовые вершины или None, если модель ещё не начинали. Начатую дожидается."""
        with self.lock:
            self.queue.pop(key, None)
            done = self.done if key == self.now else None
        if done is not None:
            self.urgent = True
            self.free.set()
            done.wait()
            self.urgent = False
        with self.lock:
            return self.ready.pop(key, None)

    def close(self):
        with self.lock:
            self.closed = True
            self.free.set()
            self.queue.clear()
            self.ready.clear()


class Device:
    """Невидимый OpenGL: шейдеры, загруженные модели и картинки. Один на всю игру.

    quality можно менять в любой момент; при adaptive оно само снижается, если кадры медленные.
    """

    def __init__(self):
        fmt = QSurfaceFormat()
        fmt.setVersion(3, 3)
        fmt.setProfile(QSurfaceFormat.CoreProfile)
        self.ctx = QOpenGLContext()
        self.ctx.setFormat(fmt)
        if not self.ctx.create():
            raise GLError(tr("не удалось создать контекст OpenGL"))
        self.surface = QOffscreenSurface()
        self.surface.setFormat(self.ctx.format())
        self.surface.create()
        if not self.surface.isValid() or not self.ctx.makeCurrent(self.surface):
            raise GLError(tr("не удалось включить OpenGL"))
        got = self.ctx.format()
        self.gl, self.gx = self.ctx.functions(), self.ctx.extraFunctions()
        self.name = str(self.gl.glGetString(GL_RENDERER))
        if (got.majorVersion(), got.minorVersion()) < (3, 3):
            raise GLError(tr("нужен OpenGL 3.3, есть {major}.{minor}", major=got.majorVersion(),
                             minor=got.minorVersion()))
        if any(s in self.name.lower() for s in SOFTWARE):
            raise GLError(tr("OpenGL без видеокарты ({name})", name=self.name))
        self.quality, self.adaptive = QUALITY, True
        self.times, self.fresh = [], True       # длительность последних кадров; fresh — кадр с загрузкой, не в счёт
        self.meshes, self.textures, self.targets = {}, {}, {}
        self.workshop = Workshop()
        loop = QAbstractEventDispatcher.instance()
        if loop is not None:
            loop.awake.connect(self.workshop.ui_begin)
            loop.aboutToBlock.connect(self.workshop.ui_end)
        self.main = Program(VERT, FRAG, uTex=T_TEX, uShadow=T_SHADOW, uInst=T_INST, uAO=T_AO, uGeom=T_GEOM)
        self.depth = Program(SHADOW_VERT, SHADOW_FRAG, uInst=T_INST)
        self.geom = Program(VERT, GEOM_FRAG, uTex=T_TEX, uInst=T_INST)
        self.occlusion = Program(SCREEN, AO_FRAG, uGeom=T_GEOM)
        self.blur = Program(SCREEN, BLUR_FRAG, uAO=T_AO, uGeom=T_GEOM)
        self.bloom = Program(SCREEN, BLOOM_FRAG, uTex=T_TEX)
        self.empty = QOpenGLVertexArrayObject()
        self.empty.create()
        self.inst = QOpenGLBuffer(QOpenGLBuffer.VertexBuffer)
        self.inst.setUsagePattern(QOpenGLBuffer.StreamDraw)
        self.inst.create()
        self.inst_tex = QOpenGLTexture(QOpenGLTexture.TargetBuffer)
        self.inst_tex.create()
        self.shadow = self.shadow_tex = None
        self._shadow_map()

    def _shadow_map(self):
        size = SHADOW_SIZE[self.quality]
        if self.shadow is not None and self.shadow.width() == size:
            return
        if self.shadow_tex is not None:
            self.shadow_tex.destroy()
        t = self.shadow_tex = QOpenGLTexture(QOpenGLTexture.Target2D)
        t.setFormat(QOpenGLTexture.D32F)
        t.setSize(size, size)
        t.setMipLevels(1)
        t.allocateStorage(QOpenGLTexture.Depth, QOpenGLTexture.Float32)
        t.setMinMagFilters(QOpenGLTexture.Linear, QOpenGLTexture.Linear)    # сравнение сразу сглажено
        t.setWrapMode(QOpenGLTexture.ClampToEdge)
        t.setComparisonMode(QOpenGLTexture.CompareRefToTexture)
        t.setComparisonFunction(QOpenGLTexture.CompareLessEqual)
        self.shadow = Target._fbo(size, size, GL_R8)
        self.shadow.bind()
        self.gl.glFramebufferTexture2D(GL_FRAMEBUFFER, GL_DEPTH_ATTACHMENT, GL_TEXTURE_2D, t.textureId(), 0)
        if self.gl.glCheckFramebufferStatus(GL_FRAMEBUFFER) != 0x8CD5:
            raise GLError(tr("видеокарта не поддерживает карту теней"))

    def prepare(self, key, build):
        """Построить модель в фоне: она скоро понадобится."""
        if key not in self.meshes:
            self.workshop.add(key, build)

    def mesh(self, key, build):
        """Модель по ключу; build() -> Mesh вызывается один раз."""
        hit = self.meshes.get(key)
        if hit is None:
            raw = self.workshop.take(key) or build().data.tobytes()
            self.ctx.makeCurrent(self.surface)
            vao = QOpenGLVertexArrayObject()
            vao.create()
            vao.bind()
            vbo = QOpenGLBuffer(QOpenGLBuffer.VertexBuffer)
            vbo.create()
            vbo.bind()
            vbo.allocate(raw, len(raw))
            for loc, off, size in ((0, 0, 3), (1, 12, 3), (2, 24, 4)):
                self.main.pr.enableAttributeArray(loc)
                self.main.pr.setAttributeBuffer(loc, GL_FLOAT, off, size, 40)
            vao.release()
            vbo.release()
            hit = self.meshes[key] = (vao, vbo, len(raw) // 40)
            self.fresh = True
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
            self.fresh = True
        return hit

    @staticmethod
    def _free(item):
        for x in (item[:2] if isinstance(item, tuple) else (item,)):
            x.destroy()

    def _target(self, w, h):
        key = (w, h, self.quality)
        hit = self.targets.pop(key, None)
        if hit is None:
            self.fresh = True
            hit = Target(self.gl, w, h, self.quality)
            if not hit.ok:                      # нет нужных форматов: обойдёмся без затенения углов
                self.quality = 0
                return self._target(w, h)
        self.targets[key] = hit
        while len(self.targets) > 2:            # игра и меню; при растягивании окна старые не копим
            self.targets.pop(next(iter(self.targets)))
        return hit

    def _upload(self, solid, clear):
        """Складывает модели кадра в буфер и делит их на группы: (модель, картинка, тень, начало, сколько)."""
        groups = {}
        for d in solid:
            key = (d.tex is not None, id(d.mesh), id(d.tex), d.shadow)
            if key in groups:
                groups[key].append(d)
            else:
                groups[key] = [d]
        opaque = sorted(groups.items(), key=lambda g: g[0][0])      # картинки с прозрачностью — после моделей
        runs = [g for _, g in opaque]
        first_clear, last = len(runs), None
        for d in clear:                                             # прозрачные: порядок важен
            key = (id(d.mesh), id(d.tex))
            if key == last:
                runs[-1].append(d)
            else:
                runs.append([d])
                last = key
        data, out, n = array("f"), [], 0
        for run in runs:
            for d in run:
                data.extend(d.model.data())
                data.extend(d.tint.toTuple())
                data.extend((d.gloss, 0.0, 0.0, 0.0))
            d = run[0]
            out.append((d.mesh, d.tex, d.shadow, n, len(run)))
            n += len(run)
        raw = data.tobytes()
        self.inst.bind()
        self.inst.allocate(raw, len(raw))
        self.inst.release()
        self.gl.glActiveTexture(GL_TEXTURE0 + T_INST)
        self.inst_tex.bind()
        self.gx.glTexBuffer(GL_TEXTURE_BUFFER, GL_RGBA32F, self.inst.bufferId())
        self.gl.glActiveTexture(GL_TEXTURE0)
        return out[:first_clear], out[first_clear:]

    def _draw(self, pr, groups, shadow=False):
        draw = self.gx.glDrawArraysInstanced
        for mesh, tex, casts, base, count in groups:
            if shadow:
                if not casts:
                    continue
            else:
                pr.int("uTextured", int(tex is not None))
                if tex is not None:
                    tex.bind()
            pr.int("uBase", base)
            mesh[0].bind()
            draw(GL_TRIANGLES, 0, mesh[2], count)

    def _screen(self, target):
        """Проход по всем точкам буфера."""
        target.bind()
        self.gl.glViewport(0, 0, target.width(), target.height())
        self.gl.glDrawArrays(GL_TRIANGLES, 0, 3)

    def _bind(self, unit, texture):
        self.gl.glActiveTexture(GL_TEXTURE0 + unit)
        self.gl.glBindTexture(GL_TEXTURE_2D, texture)
        self.gl.glActiveTexture(GL_TEXTURE0)

    def _corners(self, tg, view_proj, groups):
        """Затенение углов: места и нормали -> SSAO -> размытие, не переходящее через края предметов."""
        gl = self.gl
        tg.geom.bind()
        self.gx.glDrawBuffers(2, [GL_COLOR0, GL_COLOR0 + 1])
        gl.glViewport(0, 0, tg.geom.width(), tg.geom.height())
        gl.glClear(GL_COLOR | GL_DEPTH)
        self.geom.bind()
        self.geom.set("uViewProj", view_proj)
        self._draw(self.geom, groups)
        gl.glDisable(GL_DEPTH_TEST)
        self.empty.bind()
        self._bind(T_GEOM, tg.geom.texture())
        x, w = view_proj.row(0), view_proj.row(3)
        skew = QVector3D.dotProduct(x.toVector3D(), w.toVector3D())
        self.occlusion.bind()
        self.occlusion.set("uDepth", w)
        self.occlusion.float("uScale", math.sqrt(max(0.0, x.toVector3D().lengthSquared() - skew * skew))
                             * tg.geom.width() / 2)
        self.occlusion.int("uCount", AO_SAMPLES[self.quality])
        self._screen(tg.ao[0])
        self.blur.bind()
        for src, dst, step in ((0, 1, (1, 0)), (1, 0, (0, 1))):
            self._bind(T_AO, tg.ao[src].texture())
            self.blur.set("uStep", QVector2D(*step))
            self._screen(tg.ao[dst])
        self._bind(T_AO, tg.ao[0].texture())
        gl.glEnable(GL_DEPTH_TEST)

    def _glow(self, tg):
        """Ореолы вокруг светящегося: поверх готового кадра, в том числе за краем острова."""
        gl, pr = self.gl, self.bloom
        gl.glDisable(GL_DEPTH_TEST)
        gl.glDisable(GL_BLEND)
        self.empty.bind()
        pr.bind()

        def step(src, dst, gain):
            gl.glBindTexture(GL_TEXTURE_2D, src)
            pr.set("uPixel", QVector2D(1 / dst.width(), 1 / dst.height()))
            pr.float("uGain", gain)
            self._screen(dst)
        src = tg.geom.textures()[1]
        for b in tg.bloom:
            step(src, b, 1.0)
            src = b.texture()
        gl.glEnable(GL_BLEND)
        gl.glBlendFunc(GL_ONE, GL_ONE)
        for a, b in ((2, 1), (1, 0)):
            step(tg.bloom[a].texture(), tg.bloom[b], 0.8)
        gl.glBlendFuncSeparate(GL_ONE, GL_ONE_MINUS_SRC_COLOR, GL_ONE, GL_ONE_MINUS_SRC_ALPHA)
        step(tg.bloom[0].texture(), tg.flat, 0.40)

    def render(self, w, h, view_proj, eye, sun_proj, sun_dir, solid, clear=(), lights=(), bounce="#a08c84"):
        """Кадр w×h с прозрачным фоном. solid — обычные модели, clear — прозрачные, рисуются последними.

        bounce — цвет света, отражённого от пола на бока и низ предметов.
        """
        start = time.perf_counter()
        if not self.ctx.makeCurrent(self.surface):
            return None
        gl = self.gl
        try:
            self._shadow_map()
            tg = self._target(w, h)
        except GLError:
            return None
        view_proj = FLIP * view_proj
        gl.glDisable(GL_CULL_FACE)
        gl.glEnable(GL_DEPTH_TEST)
        gl.glDisable(GL_BLEND)
        gl.glDepthMask(True)
        gl.glClearColor(0, 0, 0, 0)
        opaque, glass = self._upload(solid, clear)

        self.shadow.bind()
        size = self.shadow.width()
        gl.glViewport(0, 0, size, size)
        gl.glClear(GL_DEPTH)
        self.depth.bind()
        self.depth.set("uSunProj", sun_proj)
        self._draw(self.depth, opaque, shadow=True)
        if tg.geom is not None:
            self._corners(tg, view_proj, opaque)

        tg.ms.bind()
        gl.glViewport(0, 0, w, h)
        gl.glEnable(GL_MULTISAMPLE)
        gl.glClear(GL_COLOR | GL_DEPTH)
        pr, taps = self.main, SHADOW_TAPS[self.quality]
        pr.bind()
        pr.set("uViewProj", view_proj)
        pr.set("uSunProj", sun_proj)
        pr.set("uSunNormal", sun_proj.normalMatrix())
        pr.set("uEye", QVector3D(*eye))
        pr.set("uSunDir", QVector3D(*sun_dir))
        pr.set("uBounce", QVector3D(*lin(bounce)))
        pr.int("uTaps", taps)
        pr.float("uSpread", SHADOW_SOFT / taps)
        pr.float("uAOScale", 0.5 if tg.geom is not None else 0.0)
        lights = lights[:MAX_LIGHTS]
        pr.int("uLights", len(lights))
        for i, (pos, power, col) in enumerate(lights):
            pr.set(f"uLightPos[{i}]", QVector4D(*pos, power))
            pr.set(f"uLightColor[{i}]", QVector3D(*lin(col)))
        self._bind(T_SHADOW, self.shadow_tex.textureId())
        gl.glEnable(GL_BLEND)
        gl.glBlendFunc(GL_ONE, GL_ONE_MINUS_SRC_ALPHA)
        self._draw(pr, opaque)
        gl.glDepthMask(False)
        self._draw(pr, glass)
        gl.glDepthMask(True)
        QOpenGLFramebufferObject.blitFramebuffer(tg.flat, tg.ms)
        if tg.geom is not None:
            self._glow(tg)
        self.empty.bind()
        self.empty.release()
        img = tg.read(gl)
        self._watch(time.perf_counter() - start)
        return img

    def _watch(self, spent):
        """Медленная видеокарта: снижаем качество, пока кадры не станут быстрыми."""
        if self.fresh:
            self.fresh = False
            return
        self.times.append(spent)
        if len(self.times) >= SLOW_COUNT:
            if self.adaptive and self.quality and statistics.median(self.times) > SLOW_FRAME:
                self.quality -= 1
            self.times.clear()

    def close(self):
        self.workshop.close()
        if self.ctx.makeCurrent(self.surface):
            for store in (self.meshes, self.textures):
                for item in store.values():
                    self._free(item)
                store.clear()
            self.targets.clear()
            for x in (self.shadow_tex, self.inst_tex, self.inst, self.empty):
                x.destroy()
            self.shadow = self.main = self.depth = self.geom = self.occlusion = self.blur = self.bloom = None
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
