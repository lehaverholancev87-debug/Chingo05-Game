"""Маленький 3D-движок для офиса: объёмные модели, солнце с мягкими тенями, лампы, свечение.

Рисует видеокарта (OpenGL 3.3) в невидимый буфер, готовый кадр возвращается как QImage,
и поверх него обычный QPainter рисует подписи. Кроме PySide6 ничего не нужно.
В игре кадр в память не копируется: его текстуру показывает glview.py.

Кадр: карта теней -> уменьшенный буфер мест и нормалей -> затенение углов (SSAO) -> сама сцена
со сглаживанием -> ореолы светящихся предметов. Одинаковые модели рисуются одним вызовом.

Оси: x — вправо по карте офиса, y — вниз по карте, z — вверх; единица — клетка.
"""

import atexit
import functools
import math
import sys
import statistics
import struct
import threading
import time
import types
from array import array

from PySide6.QtCore import QAbstractEventDispatcher, QCoreApplication, QSize
from PySide6.QtGui import (QColor, QImage, QMatrix4x4, QOffscreenSurface, QOpenGLContext, QSurfaceFormat, QVector3D,
                           QVector4D)
from PySide6.QtOpenGL import (QOpenGLBuffer, QOpenGLFramebufferObject, QOpenGLFramebufferObjectFormat,
                              QOpenGLShader, QOpenGLShaderProgram, QOpenGLTexture, QOpenGLTimerQuery,
                              QOpenGLVertexArrayObject)

from ..i18n import tr

MAX_LIGHTS = 8
LIGHT_POS, LIGHT_COLOR = ([f"uLight{what}[{i}]" for i in range(MAX_LIGHTS)] for what in ("Pos", "Color"))
# Больше точек не считаем (по качеству): на огромном экране кадр растянется, зато слабая видеокарта успеет.
MAX_PIXELS = (2560 * 1440, 2560 * 1440, 3840 * 2160)

# Качество: 2 — всё, 1 — дешёвые тени и затенение углов, 0 — без затенения углов и ореолов.
QUALITY = 2
SLOW_FRAME = 0.016                  # кадр дольше (секунды) — качество само снижается
SLOW_COUNT = 40                     # по стольким кадрам судим
SHADOW_SIZE = (1024, 2048, 3072)
SHADOW_TAPS, SHADOW_FEW = 12, 6     # выборок на размытие тени: при лучшем качестве и при остальных
SHADOW_FIND = 7                     # выборок на поиск того, кто отбрасывает тень (только при лучшем качестве)
SHADOW_SOFT = (0.010, 0.055)        # полутень у самого предмета и самая широкая, в клетках
SHADOW_GROW = 0.040                 # насколько тень мягче с каждой клеткой до предмета
AO_SAMPLES = (0, 6, 9)
SAMPLES = (4, 4, 4)                 # сглаживание краёв; при лучшем качестве его добавляет RENDER_SCALE
SHARP = 0.75                        # резкость при переносе на экран: 0.5 — нейтрально, 1 — уже видна кайма
RENDER_SCALE = (1.0, 1.0, 1.5)      # во столько раз кадр внутри больше экрана: мелкое выходит чётче

GL_TRIANGLE_STRIP = 0x0005
GL_TRIANGLES, GL_FLOAT, GL_UNSIGNED_BYTE, GL_BGRA = 0x0004, 0x1406, 0x1401, 0x80E1
GL_COLOR, GL_DEPTH = 0x4000, 0x0100
GL_DEPTH_TEST, GL_BLEND, GL_CULL_FACE, GL_MULTISAMPLE = 0x0B71, 0x0BE2, 0x0B44, 0x809D
GL_ONE, GL_ONE_MINUS_SRC_COLOR, GL_ONE_MINUS_SRC_ALPHA = 1, 0x0301, 0x0303
GL_TEXTURE_2D, GL_TEXTURE_BUFFER, GL_TEXTURE0 = 0x0DE1, 0x8C2A, 0x84C0
GL_MIN_FILTER, GL_MAG_FILTER, GL_LINEAR = 0x2801, 0x2800, 0x2601
GL_FRAMEBUFFER, GL_DEPTH_ATTACHMENT, GL_COLOR0 = 0x8D40, 0x8D00, 0x8CE0
GL_RGBA8, GL_R8, GL_RGBA16F, GL_RGBA32F, GL_RENDERER = 0x8058, 0x8229, 0x881A, 0x8814, 0x1F01
GL_R32F, GL_NEAREST, GL_DRAW_FRAMEBUFFER = 0x822E, 0x2600, 0x8CA9
T_TEX, T_SHADOW, T_INST, T_AO, T_GEOM, T_BLOCK = range(6)         # номера текстурных входов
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
    vSun = (uSunProj * vec4(w.xyz + vNormal * 0.012, 1.0)).xyz * 0.5 + 0.5;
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


def _spiral(name, n):
    """Точки круга по спирали: край тени размывается ровно, без ступенек и без шума.

    Число точек вписано в шейдер: цикл известной длины видеокарта разворачивает, это в полтора раза быстрее.
    """
    pts = ((math.sqrt((i + 0.5) / n), i * 2.39996) for i in range(n))
    return f"const int {name}_N = {n};\nconst vec2 {name}[{n}] = vec2[](" + ", ".join(
        f"vec2({r * math.cos(a):.5f}, {r * math.sin(a):.5f})" for r, a in pts) + ");\n"


SPIRALS = _spiral("SOFT", SHADOW_TAPS) + _spiral("FEW", SHADOW_FEW) + _spiral("FIND", SHADOW_FIND)

# Материалы: узор считается по месту на карте, поэтому годится только неподвижным моделям.
# Мелкое гаснет раньше, чем станет мельче пары точек экрана, — иначе оно рябило бы.
SURFACE = """
float hash(vec2 p) {
    vec3 q = fract(vec3(p.xyx) * 0.1031);
    q += dot(q, q.yzx + 33.33);
    return fract((q.x + q.y) * q.z);
}
float noise(vec2 p) {
    vec2 i = floor(p), f = fract(p);
    f *= f * (3.0 - 2.0 * f);
    return mix(mix(hash(i), hash(i + vec2(1, 0)), f.x), mix(hash(i + vec2(0, 1)), hash(i + vec2(1, 1)), f.x), f.y);
}
float seen(float freq, float px) { return smoothstep(1.8, 4.0, 1.0 / (freq * px)); }
void surface(int kind, vec3 pos, vec3 n, float px, inout vec3 base, inout float gloss) {
    vec3 a = abs(n);
    vec2 p = a.z > 0.6 ? pos.xy : a.x > a.y ? pos.yz : pos.xz;
    float k = 1.0, seed = fract(dot(base, vec3(91.7, 37.1, 53.3)));
    if (kind <= 2) {                                // дерево: волокна вдоль доски
        vec2 q = kind == 1 ? p : p.yx;
        q += seed * 40.0;
        float bend = noise(q * vec2(1.1, 5.0));
        float ring = abs(fract(q.y * 6.0 + bend * 1.7) * 2.0 - 1.0);
        k += (smoothstep(0.55, 1.0, ring) * -0.17 + 0.05) * seen(12.0, px);
        k += (noise(q * vec2(3.0, 46.0)) - 0.5) * 0.22 * seen(46.0, px);
        k += (noise(q * vec2(0.9, 2.5)) - 0.5) * 0.20;
        gloss *= 1.3;
    } else if (kind == 3) {                         // бетон: разводы, крапинки, царапины
        k += (noise(p * 1.7) - 0.5) * 0.16 + (noise(p * 6.0 + 9.0) - 0.5) * 0.10;
        k -= smoothstep(0.80, 0.90, noise(p * 17.0)) * 0.08 * seen(17.0, px);
        k += (noise(p * 55.0) - 0.5) * 0.16 * seen(55.0, px);
    } else if (kind == 4) {                         // глазурованная плитка: светлая фаска внутри клетки
        vec2 e = abs(fract(p) - 0.5);
        float d = max(e.x, e.y);
        k += 0.10 * smoothstep(0.385, 0.385 + px, d) * (1.0 - smoothstep(0.405, 0.405 + px, d)) * seen(25.0, px);
        k += (noise(p * 2.3) - 0.5) * 0.08 + 0.05 * (0.5 - d);
        gloss *= 1.3;
    } else if (kind == 5) {                         // ковёр: ворс и строчка по краю клетки
        vec2 e = abs(fract(p) - 0.5);
        float d = max(e.x, e.y), run = e.x > e.y ? p.y : p.x;
        k += (noise(p * 24.0) - 0.5) * 0.20 * seen(24.0, px) + (noise(p * 70.0) - 0.5) * 0.22 * seen(70.0, px);
        k += (noise(p * 2.0) - 0.5) * 0.10;
        k += 0.22 * step(0.41, d) * step(d, 0.43) * step(0.4, fract(run * 12.0)) * seen(24.0, px);
        gloss = 0.0;
    } else if (kind == 6) {                         // трава: пятна, полянки посветлее, травинки
        float big = noise(p * 0.9 + 4.0), mid = noise(p * 3.1);
        base = mix(base * vec3(0.62, 0.78, 0.86), base * vec3(1.16, 1.0, 0.86), smoothstep(0.2, 0.8, big * 0.6 + mid * 0.4));
        k += (noise(p * vec2(34.0, 13.0)) - 0.5) * 0.34 * seen(34.0, px) + (noise(p * 11.0) - 0.5) * 0.18;
        gloss = 0.0;
    } else if (kind == 7) {                         // мрамор: прожилки
        vec2 q = p + seed * 17.0;
        float v = abs(noise(q * 1.6 + noise(q * 3.7) * 1.4) - 0.5);
        base *= mix(vec3(0.80, 0.74, 0.70), vec3(1.03), smoothstep(0.0, 0.055, v) * 0.7 + 0.3);
        k += (noise(q * 5.0) - 0.5) * 0.07;
        gloss *= 3.2;
    } else if (kind == 8) {                         // земля и камень: слои и зерно
        k += (noise(vec2(p.x * 1.2, p.y * 9.0)) - 0.5) * 0.36 + (noise(p * 7.0) - 0.5) * 0.24;
        k += (noise(p * 30.0) - 0.5) * 0.20 * seen(30.0, px);
        gloss = 0.0;
    } else if (kind == 9) {                         // листва: светлые и тёмные пряди
        float leaf = noise(p * 13.0 + pos.z * 5.0);
        k += (leaf - 0.5) * 0.50 * seen(13.0, px) + (noise(p * 31.0) - 0.5) * 0.30 * seen(31.0, px);
        k *= 0.80 + 0.26 * smoothstep(-0.7, 0.9, n.z);
        gloss *= 0.4;
    } else if (kind == 10) {                        // техно: панель с тонкими дорожками
        vec2 c = fract(p) - 0.5, e = abs(c), id = floor(p);
        float d = max(e.x, e.y), w = max(0.010, px * 0.75);
        float line = 1.0 - smoothstep(w, w + px, abs(d - 0.40));
        float side = hash(id + 3.0) > 0.5 ? c.x : c.y, along = hash(id + 3.0) > 0.5 ? c.y : c.x;
        line = max(line, (1.0 - smoothstep(w, w + px, abs(side - 0.18))) * step(-0.4, along) * step(along, 0.40));
        base = mix(base, base * vec3(0.42, 0.80, 0.80), line * 0.75);
        k += (noise(p * 2.0) - 0.5) * 0.06;
        gloss *= 2.8;
    }
    base *= k;
}
"""

FRAG = "#version 330 core\n" + SPIRALS + SURFACE + """
centroid in vec3 vPos, vNormal, vSun;
centroid in vec4 vColor;         // цвет (или координаты картинки) и собственное свечение; меньше нуля — номер материала
flat in vec4 vTint;
flat in float vGloss;
uniform sampler2D uTex, uAO, uGeom, uBlock;
uniform sampler2DShadow uShadow;
uniform mat3 uSunNormal;
uniform bool uTextured;
uniform vec3 uEye, uSunDir, uBounce;
uniform int uLights;
uniform bool uFine;              // лучшее качество: полутень зависит от расстояния до предмета
uniform vec3 uSunScale;          // долей карты теней на клетку: вбок, вверх и в глубину
uniform vec3 uSoft;              // полутень: самая узкая, самая широкая и рост с расстоянием
uniform float uAOScale;          // размер буфера затенения относительно кадра (0 — его нет)
uniform vec4 uLightPos[8];       // xyz и сила
uniform vec3 uLightColor[8];
out vec4 frag;

float sunlight(vec3 n) {
    if (any(lessThan(vSun, vec3(0.0))) || any(greaterThan(vSun, vec3(1.0)))) return 1.0;
    vec3 sn = uSunNormal * n;                       // наклон поверхности: без него на склонах полосы
    vec2 slope = clamp(-sn.xy / min(sn.z, -1e-4), -3.0, 3.0);
    float z = vSun.z - 0.0005, lit = 0.0;
    if (!uFine) {
        for (int i = 0; i < FEW_N; i++) {
            vec2 o = FEW[i] * uSoft.x * 2.5 * uSunScale.xy;
            lit += texture(uShadow, vec3(vSun.xy + o, z + dot(slope, o)));
        }
        return lit / float(FEW_N);
    }
    float gap = 0.0, count = 0.0;                   // чем дальше предмет от своей тени, тем она мягче
    for (int i = 0; i < FIND_N; i++) {
        vec2 o = FIND[i] * uSoft.y * uSunScale.xy;
        float d = z + dot(slope, o) - textureLod(uBlock, vSun.xy + o, 0.0).r;
        gap += max(d, 0.0);
        count += step(0.0, d);
    }
    if (count == 0.0) return 1.0;
    vec2 wide = clamp(gap / count / uSunScale.z * uSoft.z, uSoft.x, uSoft.y) * uSunScale.xy;
    for (int i = 0; i < SOFT_N; i++) {
        vec2 o = SOFT[i] * wide;
        lit += texture(uShadow, vec3(vSun.xy + o, z + dot(slope, o)));
    }
    return lit / float(SOFT_N);
}

float corners(vec3 n) {          // затенение углов: из уменьшенного буфера берём точки той же поверхности
    if (uAOScale == 0.0) return 1.0;
    vec2 p = gl_FragCoord.xy * uAOScale - 0.5, f = fract(p);
    ivec2 c = ivec2(floor(p)), top = textureSize(uAO, 0) - 1;
    ivec2 q[4] = ivec2[](clamp(c, ivec2(0), top), clamp(c + ivec2(1, 0), ivec2(0), top),
                         clamp(c + ivec2(0, 1), ivec2(0), top), clamp(c + ivec2(1), ivec2(0), top));
    vec4 a = vec4(texelFetch(uAO, q[0], 0).r, texelFetch(uAO, q[1], 0).r, texelFetch(uAO, q[2], 0).r,
                  texelFetch(uAO, q[3], 0).r);
    vec4 part = vec4((1.0 - f.x) * (1.0 - f.y), f.x * (1.0 - f.y), (1.0 - f.x) * f.y, f.x * f.y);
    if (max(max(a.x, a.y), max(a.z, a.w)) - min(min(a.x, a.y), min(a.z, a.w)) < 0.05) return dot(a, part);
    float ao = 0.0, sum = 0.0;                      // рядом край: чужие точки почти не в счёт
    for (int i = 0; i < 4; i++) {
        vec4 g = texelFetch(uGeom, q[i], 0);
        float w = step(0.5, g.w) * (part[i] + 0.01) * (1e-3 + exp(-60.0 * abs(dot(n, g.xyz - vPos))));
        ao += w * a[i];
        sum += w;
    }
    return sum > 0.0 ? ao / sum : 1.0;
}

vec3 tone(vec3 c) {              // мягкий потолок яркости: белое не выгорает, цвет не бледнеет
    c = max(mix(vec3(dot(c, vec3(0.2126, 0.7152, 0.0722))), c, 1.10), 0.0);
    float top = max(max(c.r, c.g), max(c.b, 1e-4));
    float t = top < 0.55 ? top : 0.55 + 0.45 * (1.0 - exp((0.55 - top) / 0.45));
    c *= t / top;
    return mix(c, vec3(t), 0.25 * smoothstep(0.9, 2.5, top));
}

void main() {
    vec3 base = vColor.rgb;
    float alpha = vTint.a, gloss = vGloss, px = length(fwidth(vPos)) * 0.7;
    vec3 n = normalize(vNormal), v = normalize(uEye - vPos), bend = fwidth(n);
    if (uTextured) {
        vec4 t = texture(uTex, vColor.xy, -0.7);    // чуть резче обычного: кадр всё равно сглажен
        base = pow(t.rgb / max(t.a, 1e-3), vec3(2.2));
        alpha *= t.a;
    } else if (vColor.a < -0.5) surface(int(0.5 - vColor.a), vPos, n, px, base, gloss);
    base *= vTint.rgb;
    float ao = corners(n), ndl = max(dot(n, uSunDir), 0.0), ndv = max(dot(n, v), 0.0);
    float sun = ndl > 0.0 ? ndl * sunlight(n) : 0.0;
    float toy = smoothstep(0.5, 0.7, vGloss);                   // глянцевые боты и техника
    base *= mix(vec3(1.0), 0.40 + 0.25 * base, toy * (1.0 - smoothstep(0.08, 0.45, ndv)));      // тёмный контур
    vec3 shade = ao * (1.0 + 0.55 * (1.0 - ao) * base);         // отражённый свет подкрашивает углы
    float up = n.z * 0.5 + 0.5, low = smoothstep(-1.0, -0.1, vPos.z);
    vec3 light = (mix(uBounce, vec3(0.23, 0.31, 0.52), up) * mix(1.15, 1.0, low)) * shade
               + vec3(1.22, 1.04, 0.78) * sun * mix(0.70, 1.0, ao);
    light += vec3(0.20, 0.30, 0.55) * (1.0 - low) * max(dot(n, vec3(-0.45, 0.80, -0.35)), 0.0);     // холодный свет снизу
    for (int i = 0; i < uLights; i++) {
        vec3 d = uLightPos[i].xyz - vPos;
        float r2 = dot(d, d);
        light += uLightColor[i] * uLightPos[i].w * ao * max(dot(n, d) / sqrt(r2 + 1e-4), 0.0) / (1.0 + 7.0 * r2);
    }
    vec3 col = base * light;
    // блик солнца; на крутых изгибах он шире и слабее, поэтому не мигает
    float rough = mix(0.62, 0.40, min(gloss, 1.0)), a2 = rough * rough;
    a2 = min(a2 * a2 + min(dot(bend, bend) * 0.5, 0.2), 1.0);
    float h = max(dot(n, normalize(uSunDir + v)), 0.0), q = h * h * (a2 - 1.0) + 1.0;
    float spec = a2 * a2 / (q * q) * mix(0.10, 2.6, min(gloss * gloss * 1.3, 1.0)) * sun;
    float side = 1.0 - ndv, edge = side * side * side * side;
    vec3 r = reflect(-v, n);
    float glass = smoothstep(0.1, 0.9, r.z) * (0.03 + 0.5 * edge) * mix(0.4, 1.0, ao);
    float rim = side * side * side * 1.2 * max(dot(n, vec3(0.45, -0.62, 0.64)), 0.0) * ao;
    col += min(gloss, 1.2) * (vec3(1.0, 0.93, 0.80) * spec + vec3(0.42, 0.52, 0.72) * glass)
         + vec3(0.55, 0.68, 0.95) * rim * (0.15 + 0.75 * toy);
    vec3 shown = pow(tone(col), vec3(1.0 / 2.2));
    shown = mix(shown, shown * shown * (3.0 - 2.0 * shown), 0.28);          // контраст
    shown = mix(shown, pow(min(base, 1.0), vec3(1.0 / 2.2)), max(vColor.a, 0.0));
    frag = vec4(shown * alpha, alpha);
}
"""

SHADOW_VERT = INSTANCE + """
uniform mat4 uSunProj;
void main() { gl_Position = uSunProj * model() * vec4(aPos, 1.0); }
"""

SHADOW_FRAG = """#version 330 core
out float depth;                 // та же глубина картинкой: из карты с проверкой её не прочесть
void main() { depth = gl_FragCoord.z; }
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
    glow = vec4(c * vTint.rgb * max(vColor.a, 0.0) * vColor.a, 1.0);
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
const float R = 0.42;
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
    frag = vec4(pow(max(0.0, 1.0 - 1.7 * occ / float(uCount)), 1.6));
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
    for (int i = -3; i <= 3; i++) {
        ivec2 q = clamp(c + i * ivec2(uStep), ivec2(0), top);
        vec4 s = texelFetch(uGeom, q, 0);
        if (s.w == 0.0) continue;
        float w = exp(-0.12 * float(i * i) - 60.0 * abs(dot(n, s.xyz - g.xyz))) * max(dot(n, unpack(s.w)), 0.0);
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
    if (uGain < 0.5) {               // последний шаг — на весь кадр: картинка уже размыта, хватает одной выборки
        vec3 last = texture(uTex, p).rgb * uGain;
        frag = vec4(last, max(last.r, max(last.g, last.b)));
        return;
    }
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

# Большой кадр в точки экрана. Обычное усреднение мылит, поэтому веса кубические: у соседей за краем
# они отрицательные, и это возвращает резкость. Ограничение по ближним точкам убирает светлую кайму.
SHRINK_FRAG = """#version 330 core
in vec2 vUV;
uniform sampler2D uTex;
uniform float uRatio;            // точек кадра на точку экрана; 1 — просто копия
uniform float uSharp;
out vec4 frag;
float weight(float x) {
    x = abs(x);
    return x < 1.0 ? ((2.0 - uSharp) * x - 3.0 + uSharp) * x * x + 1.0
         : x < 2.0 ? -uSharp * (((x - 5.0) * x + 8.0) * x - 4.0) : 0.0;
}
void main() {
    ivec2 size = textureSize(uTex, 0), top = size - 1;
    vec2 at = vUV * vec2(size);
    if (uRatio == 1.0) { frag = texelFetch(uTex, min(ivec2(at), top), 0); return; }
    ivec2 from = ivec2(ceil(at - 0.5 - 2.0 * uRatio)), to = ivec2(floor(at - 0.5 + 2.0 * uRatio));
    vec4 sum = vec4(0.0), lo = vec4(1.0), hi = vec4(0.0);
    float all = 0.0;
    for (int y = from.y; y <= to.y; y++) {
        float dy = (float(y) + 0.5 - at.y) / uRatio, wy = weight(dy);
        for (int x = from.x; x <= to.x; x++) {
            float dx = (float(x) + 0.5 - at.x) / uRatio, w = wy * weight(dx);
            vec4 c = texelFetch(uTex, clamp(ivec2(x, y), ivec2(0), top), 0);
            sum += w * c;
            all += w;
            if (abs(dx) < 1.0 && abs(dy) < 1.0) { lo = min(lo, c); hi = max(hi, c); }
        }
    }
    frag = clamp(sum / all, lo, hi);
}
"""

SHRINK = """#version 330 core
out vec2 vUV;
void main() {
    vUV = vec2(gl_VertexID & 1, gl_VertexID >> 1) * 2.0;
    gl_Position = vec4(vUV * 2.0 - 1.0, 0.0, 1.0);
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


def place(x=0.0, y=0.0, z=0.0, turn=0.0, scale=None, roll=0.0, pitch=0.0, on=None):
    """Матрица модели: сдвиг, поворот вокруг вертикали (радианы), наклоны (градусы), размер.
    on — матрица предмета, к которому модель приделана: это вдвое быстрее, чем on * place(...)."""
    m = QMatrix4x4() if on is None else QMatrix4x4(on)
    m.translate(x, y, z)
    if turn:
        m.rotate(math.degrees(turn), 0, 0, 1)
    if roll:
        m.rotate(roll, 0, 1, 0)
    if pitch:
        m.rotate(pitch, 1, 0, 0)
    if scale is not None:
        if isinstance(scale, tuple):
            m.scale(*scale)
        else:
            m.scale(scale)
    return m


WHITE = QVector4D(1, 1, 1, 1)
_row = struct.Struct("21f12x").pack


class Draw:
    """Одна модель в кадре. Готовый Draw не меняют: его строка для видеокарты собирается один раз."""
    __slots__ = ("mesh", "model", "tint", "tex", "shadow", "gloss", "_raw")

    def __init__(self, mesh, model=None, tint=WHITE, tex=None, shadow=True, gloss=0.25):
        self.mesh, self.model = mesh, model if model is not None else QMatrix4x4()
        self.tint, self.tex, self.shadow, self.gloss = tint, tex, shadow, gloss
        self._raw = None

    def raw(self):
        """Матрица, цвет и блеск байтами."""
        hit = self._raw
        if hit is None:
            hit = self._raw = _row(*self.model.data(), *self.tint.toTuple(), self.gloss)
        return hit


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

    def at(self, name):
        """Номер параметра, чтобы менять его напрямую много раз за кадр."""
        if name not in self.loc:
            self.loc[name] = self.pr.uniformLocation(name)
        return self.loc[name]

    def int(self, name, value):
        if self.last.get(name) != value:
            self.last[name] = value
            self.pr.setUniformValue1i(self.at(name), value)

    def float(self, name, value):
        if self.last.get(name) != value:
            self.last[name] = value
            self.pr.setUniformValue1f(self.at(name), value)

    def vec(self, name, *value):
        """Вектор из 2-4 чисел."""
        if self.last.get(name) != value:
            self.last[name] = value
            self.pr.setUniformValue(self.at(name), *value)

    def matrix(self, name, value):
        """Матрица. True, если она новая."""
        if self.last.get(name) == value:
            return False
        self.last[name] = value
        self.pr.setUniformValue(self.at(name), value)
        return True


class Target:
    """Буферы кадра одного размера и качества. w×h — кадр на экране, size — внутренний размер."""

    def __init__(self, gl, w, h, quality, scale=1.0):
        fbo = self._fbo
        self.key, self.out = (w, h, quality, scale), (w, h)
        self.size = w, h = max(1, round(w * scale)), max(1, round(h * scale))
        self.ms = fbo(w, h, GL_RGBA8, SAMPLES[quality], True)
        self.flat = fbo(w, h, GL_RGBA8)
        self.small = self.image = None          # нужны, только если кадр читают в память
        self.geom, self.ao, self.bloom = None, (), []
        if not (self.ms.isValid() and self.flat.isValid()):
            raise GLError(tr("видеокарте не хватило памяти на кадр"))
        smooth = []
        if quality:
            hw, hh = (w + 1) // 2, (h + 1) // 2
            self.geom = fbo(hw, hh, GL_RGBA32F, depth=True)
            self.geom.addColorAttachment(QSize(hw, hh), GL_RGBA16F)
            self.ao = fbo(hw, hh, GL_R8), fbo(hw, hh, GL_R8)
            for i in (2, 3, 4):
                self.bloom.append(fbo(max(1, w >> i), max(1, h >> i), GL_RGBA16F))
            smooth += [self.geom.textures()[1], *(b.texture() for b in self.bloom)]
        for t in smooth:
            gl.glBindTexture(GL_TEXTURE_2D, t)
            gl.glTexParameteri(GL_TEXTURE_2D, GL_MIN_FILTER, GL_LINEAR)
            gl.glTexParameteri(GL_TEXTURE_2D, GL_MAG_FILTER, GL_LINEAR)
        self.ok = all(f.isValid() for f in (self.geom, *self.ao, *self.bloom) if f)

    def shrink(self, pr):
        """Настроить SHRINK_FRAG на перенос flat в точки экрана."""
        pr.bind()
        ratio = self.size[0] / self.out[0]      # кадр меньше экрана растягиваем тем же плавным фильтром
        pr.float("uRatio", 1.0 if self.size == self.out else max(1.0001, ratio))
        pr.float("uSharp", SHARP)

    def read(self, dev):
        """Готовый кадр. Память картинки одна на все кадры: это вдвое быстрее, чем toImage()."""
        gl, src = dev.gl, self.flat
        if self.image is None:
            self.image = QImage(*self.out, QImage.Format_ARGB32_Premultiplied)
            if self.size != self.out:
                self.small = self._fbo(*self.out, GL_RGBA8)
        if self.small is not None:
            gl.glDisable(GL_DEPTH_TEST)
            gl.glDisable(GL_BLEND)
            dev.empty.bind()
            self.shrink(dev.shrink)
            gl.glBindTexture(GL_TEXTURE_2D, src.texture())
            dev._screen(self.small)
            dev.empty.release()
            src = self.small
        src.bind()
        gl.glReadPixels(0, 0, *self.out, GL_BGRA, GL_UNSIGNED_BYTE, self.image.bits())
        src.release()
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


class Home:
    """То, чем контексты OpenGL не делятся: буферы кадра и описания вершин. Свой набор есть у невидимого
    контекста и у слоя, который показывает офис на экране; модели, картинки и шейдеры у них общие."""

    def __init__(self, ctx):
        self.gl, self.gx = ctx.functions(), ctx.extraFunctions()
        self.empty = QOpenGLVertexArrayObject()
        self.empty.create()
        self.vaos = {}                          # номер буфера вершин -> его описание
        self.targets = {}
        self.shadow, self.shadow_of = None, None        # буфер тени и карта, к которой он привязан
        self.clock = GpuClock()

    def free(self):
        """Вызывать, пока контекст включён."""
        self.targets.clear()
        self.shadow = self.clock.query = None
        for v in (self.empty, *self.vaos.values()):
            v.destroy()
        self.vaos.clear()


class GpuClock:
    """Сколько секунд видеокарта рисует кадр. Ответа не ждём: он приходит через кадр-другой."""

    def __init__(self):
        self.spent = 0.0
        self.waiting = self.open = False
        self.query = QOpenGLTimerQuery()
        self.works = self.query.create()

    def begin(self):
        if self.waiting and self.query.isResultAvailable():
            self.spent = self.query.waitForResult() / 1e9
            self.waiting = False
        if self.works and not self.waiting:
            self.query.begin()
            self.open = True

    def end(self):
        if self.open:
            self.query.end()
            self.open, self.waiting = False, True


# Уступать интерфейсу фоновая постройка должна часто, на входе в каждую функцию. Python 3.12+: sys.monitoring
# включает события только в коде моделей. sys.settrace включает их во всей программе и, если поток закончился,
# не сняв слежку, не выключает: весь код интерфейса потом идёт в 2-3 раза медленнее.
_builders = {}                  # поток -> его Workshop
_sources = []                   # модули, код которых строит модели
_seen = set()                   # код, в котором события уже включены
_tool = None                    # номер инструмента sys.monitoring; None — работаем через sys.settrace


def watch(module):
    """Код этого модуля строит модели: пока интерфейс занят, он ждёт."""
    _sources.append(module)


def _on_start(_code, _offset, ident=threading.get_ident):
    shop = _builders.get(ident())
    if shop is not None:
        shop._yield()


def _start_monitoring():
    """Занять номер в sys.monitoring. False: Python старше 3.12 или номера заняты."""
    global _tool
    mon = getattr(sys, "monitoring", None)
    if mon is None or _tool is not None:
        return _tool is not None
    tool = next((n for n in (5, 3) if mon.get_tool(n) is None), None)       # 4 — для программ ботов, см. scripting.py
    if tool is None:
        return False
    mon.use_tool_id(tool, "office_game models")
    mon.register_callback(tool, mon.events.PY_START, _on_start)
    _tool = tool
    return True


def _watch_code(*things):
    """Включить события в функциях, методах классов и во всём, что в них вложено."""
    for x in things:
        x = getattr(x, "__wrapped__", x)
        if isinstance(x, type):
            _watch_code(*(f for f in vars(x).values() if hasattr(f, "__code__")))
            continue
        code = getattr(x, "__code__", x)
        if isinstance(code, types.CodeType) and code not in _seen:
            _seen.add(code)
            sys.monitoring.set_local_events(_tool, code, sys.monitoring.events.PY_START)
            _watch_code(*code.co_consts)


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

    def _yield(self, *_trace):
        """Вызывается на входе в каждую функцию, которая строит модель в фоновом потоке."""
        if (self.busy and not self.urgent and time.perf_counter() >= self.grace
                and not self.free.wait(self.WAIT_S)):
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
        ident = threading.get_ident()
        _builders[ident] = self
        traced = not _start_monitoring()
        try:
            if traced:
                sys.settrace(self._yield)
            else:
                own = [x for m in _sources for x in vars(m).values() if getattr(x, "__module__", None) == m.__name__]
                _watch_code(Mesh, *own)
            self._build_all()
        finally:
            if traced:
                sys.settrace(None)
            del _builders[ident]

    def _build_all(self):
        while True:
            with self.lock:
                if self.closed or not self.queue:
                    self.now = self.done = None
                    return
                self.now = next(iter(self.queue))
                build, done = self.queue.pop(self.now), self.done
            if _tool is not None:
                _watch_code(build)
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

    POOL = 32 << 20                     # размер общего буфера вершин, байт

    def __init__(self):
        fmt = QSurfaceFormat()
        fmt.setVersion(3, 3)
        fmt.setProfile(QSurfaceFormat.CoreProfile)
        self.ctx = QOpenGLContext()
        self.ctx.setFormat(fmt)
        if QOpenGLContext.globalShareContext() is not None:
            self.ctx.setShareContext(QOpenGLContext.globalShareContext())       # см. glview.py
        if not self.ctx.create():
            raise GLError(tr("не удалось создать контекст OpenGL"))
        self.surface = QOffscreenSurface()
        self.surface.setFormat(self.ctx.format())
        self.surface.create()
        if not self.surface.isValid() or not self.ctx.makeCurrent(self.surface):
            raise GLError(tr("не удалось включить OpenGL"))
        got = self.ctx.format()
        self.name = str(self.ctx.functions().glGetString(GL_RENDERER))
        if (got.majorVersion(), got.minorVersion()) < (3, 3):
            raise GLError(tr("нужен OpenGL 3.3, есть {major}.{minor}", major=got.majorVersion(),
                             minor=got.minorVersion()))
        if any(s in self.name.lower() for s in SOFTWARE):
            raise GLError(tr("OpenGL без видеокарты ({name})", name=self.name))
        self.closed, self.guests = False, []    # guests: как освободить слои на экране, пока всё живо
        self.own = Home(self.ctx)               # только после проверок: на негодном OpenGL это роняет программу
        self.use(self.own)
        try:
            self._build()
        except GLError:
            self.own.free()
            raise

    def _build(self):
        self.quality, self.adaptive = QUALITY, True
        self.times, self.fresh = [], True       # длительность последних кадров; fresh — кадр с загрузкой, не в счёт
        self.meshes, self.textures = {}, {}
        self.pools = []                         # буферы вершин: [буфер, занято, размер]
        self.workshop = Workshop()
        loop = QAbstractEventDispatcher.instance()
        if loop is not None:
            loop.awake.connect(self.workshop.ui_begin)
            loop.aboutToBlock.connect(self.workshop.ui_end)
        self.main = Program(VERT, FRAG, uTex=T_TEX, uShadow=T_SHADOW, uInst=T_INST, uAO=T_AO, uGeom=T_GEOM,
                            uBlock=T_BLOCK)
        self.depth = Program(SHADOW_VERT, SHADOW_FRAG, uInst=T_INST)
        self.geom = Program(VERT, GEOM_FRAG, uTex=T_TEX, uInst=T_INST)
        self.occlusion = Program(SCREEN, AO_FRAG, uGeom=T_GEOM)
        self.blur = Program(SCREEN, BLUR_FRAG, uAO=T_AO, uGeom=T_GEOM)
        self.bloom = Program(SCREEN, BLOOM_FRAG, uTex=T_TEX)
        self.shrink = Program(SHRINK, SHRINK_FRAG, uTex=T_TEX)
        self.inst = QOpenGLBuffer(QOpenGLBuffer.VertexBuffer)
        self.inst.setUsagePattern(QOpenGLBuffer.StreamDraw)
        self.inst.create()
        self.inst_tex = QOpenGLTexture(QOpenGLTexture.TargetBuffer)
        self.inst_tex.create()
        self.shadow_tex = None
        self._shadow_map()

    def use(self, home):
        """Дальше рисовать в этом контексте (он уже включён)."""
        self.home, self.gl, self.gx, self.empty = home, home.gl, home.gx, home.empty

    def _current(self):
        """Включить контекст. На экране он уже включён: переключение туда-обратно стоит треть миллисекунды."""
        return self.home is not self.own or self.ctx.makeCurrent(self.surface)

    def alive(self):
        """Отвечает ли видеокарта: после сброса драйвера контекст больше не включается."""
        ok = self.ctx.makeCurrent(self.surface)
        if ok:
            self.ctx.doneCurrent()
        return ok

    def _shadow_map(self):
        size, home = SHADOW_SIZE[self.quality], self.home
        if self.shadow_tex is None or self.shadow_tex.width() != size:
            self._new_shadow(size)
        if home.shadow_of is self.shadow_tex:
            return
        home.shadow, home.shadow_of = Target._fbo(size, size, GL_R32F), self.shadow_tex
        home.shadow.bind()
        self.gl.glFramebufferTexture2D(GL_FRAMEBUFFER, GL_DEPTH_ATTACHMENT, GL_TEXTURE_2D,
                                       self.shadow_tex.textureId(), 0)
        if self.gl.glCheckFramebufferStatus(GL_FRAMEBUFFER) != 0x8CD5:
            raise GLError(tr("видеокарта не поддерживает карту теней"))

    def _new_shadow(self, size):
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

    def prepare(self, key, build):
        """Построить модель в фоне: она скоро понадобится."""
        if key not in self.meshes:
            self.workshop.add(key, build)

    def mesh(self, key, build):
        """Модель по ключу; build() -> Mesh вызывается один раз."""
        hit = self.meshes.get(key)
        if hit is None:
            raw = self.workshop.take(key) or build().data.tobytes()
            self._current()
            hit = self.meshes[key] = self._store(raw)
            self.fresh = True
        return hit

    def _store(self, raw):
        """Вершины модели — в общий буфер: между моделями не надо переключать буферы, а это самая
        долгая часть кадра. Возвращает (номер буфера, первая вершина, сколько вершин)."""
        size = len(raw)
        n = next((i for i, (_, used, room) in enumerate(self.pools) if used + size <= room), None)
        if n is None:
            vbo = QOpenGLBuffer(QOpenGLBuffer.VertexBuffer)
            vbo.create()
            vbo.bind()
            room = max(self.POOL, size)
            vbo.allocate(room)
            n = len(self.pools)
            self.pools.append([vbo, 0, room])
        pool = self.pools[n]
        first = pool[1]
        pool[0].bind()
        pool[0].write(first, raw, size)
        pool[0].release()
        pool[1] += size
        return n, first // 40, size // 40

    def _vao(self, n):
        """Описание вершин буфера n в нынешнем контексте."""
        vao = self.home.vaos.get(n)
        if vao is None:
            vao = self.home.vaos[n] = QOpenGLVertexArrayObject()
            vao.create()
            vao.bind()
            self.pools[n][0].bind()
            for loc, off, size in ((0, 0, 3), (1, 12, 3), (2, 24, 4)):
                self.main.pr.enableAttributeArray(loc)
                self.main.pr.setAttributeBuffer(loc, GL_FLOAT, off, size, 40)
            self.pools[n][0].release()
        return vao

    def texture(self, key, paint):
        """Картинка по ключу; paint() -> QImage вызывается один раз."""
        hit = self.textures.get(key)
        if hit is None:
            self._current()
            hit = QOpenGLTexture(paint())
            hit.setMinMagFilters(QOpenGLTexture.LinearMipMapLinear, QOpenGLTexture.Linear)
            hit.setWrapMode(QOpenGLTexture.ClampToEdge)
            hit.setMaximumAnisotropy(8)
            self.textures[key] = hit
            self.fresh = True
        return hit

    def _target(self, w, h):
        scale = min(RENDER_SCALE[self.quality], math.sqrt(MAX_PIXELS[self.quality] / (w * h)))
        key = (w, h, self.quality, scale)
        targets = self.home.targets
        hit = targets.pop(key, None)
        if hit is None:
            self.fresh = True
            hit = Target(self.gl, w, h, self.quality, scale)
            if not hit.ok:                      # нет нужных форматов: обойдёмся без затенения углов
                self.quality = 0
                return self._target(w, h)
        targets[key] = hit
        while len(targets) > 2:                 # игра и меню; при растягивании окна старые не копим
            targets.pop(next(iter(targets)))
        return hit

    def _upload(self, solid, clear):
        """Складывает модели кадра в буфер и делит их на группы: (модель, картинка, тень, начало, сколько)."""
        groups = {}
        for d in solid:
            key = (d.mesh, d.tex, d.shadow)
            run = groups.get(key)
            if run is None:
                groups[key] = [d]
            else:
                run.append(d)
        runs = sorted(groups.values(), key=lambda g: g[0].tex is not None)      # картинки с прозрачностью — после моделей
        first_clear, last = len(runs), None
        for d in clear:                                             # прозрачные: порядок важен
            key = (d.mesh, d.tex)
            if key == last:
                runs[-1].append(d)
            else:
                runs.append([d])
                last = key
        rows, out, n = [], [], 0
        for run in runs:
            rows += [d.raw() for d in run]
            d = run[0]
            out.append((d.mesh, d.tex, d.shadow, n, len(run)))
            n += len(run)
        raw = b"".join(rows)
        self.inst.bind()
        self.inst.allocate(raw, len(raw))
        self.inst.release()
        self.gl.glActiveTexture(GL_TEXTURE0 + T_INST)
        self.inst_tex.bind()
        self.gx.glTexBuffer(GL_TEXTURE_BUFFER, GL_RGBA32F, self.inst.bufferId())
        self.gl.glActiveTexture(GL_TEXTURE0)
        return out[:first_clear], out[first_clear:]

    def _draw(self, pr, groups, shadow=False):
        draw, set_base, base_at = self.gx.glDrawArraysInstanced, self.gl.glUniform1i, pr.at("uBase")
        pool = textured = None
        for (n, first, size), tex, casts, base, count in groups:
            if shadow:
                if not casts:
                    continue
            else:
                if textured is not (tex is not None):
                    textured = tex is not None
                    pr.int("uTextured", int(textured))
                if textured:
                    tex.bind()
            if n != pool:
                self._vao(n).bind()
                pool = n
            set_base(base_at, base)
            draw(GL_TRIANGLES, first, size, count)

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
        self.geom.matrix("uViewProj", view_proj)
        self._draw(self.geom, groups)
        gl.glDisable(GL_DEPTH_TEST)
        self.empty.bind()
        self._bind(T_GEOM, tg.geom.texture())
        x, w = view_proj.row(0), view_proj.row(3)
        skew = QVector3D.dotProduct(x.toVector3D(), w.toVector3D())
        self.occlusion.bind()
        self.occlusion.vec("uDepth", *w.toTuple())
        self.occlusion.float("uScale", math.sqrt(max(0.0, x.toVector3D().lengthSquared() - skew * skew))
                             * tg.geom.width() / 2)
        self.occlusion.int("uCount", AO_SAMPLES[self.quality])
        self._screen(tg.ao[0])
        self.blur.bind()
        for src, dst, step in ((0, 1, (1.0, 0.0)), (1, 0, (0.0, 1.0))):
            self._bind(T_AO, tg.ao[src].texture())
            self.blur.vec("uStep", *step)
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
            pr.vec("uPixel", 1 / dst.width(), 1 / dst.height())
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

    def render(self, *args, **kw):
        """Кадр картинкой QImage; параметры как у draw. None — видеокарта не отвечает."""
        tg = self.draw(*args, **kw)
        return None if tg is None else tg.read(self)

    def draw(self, w, h, view_proj, eye, sun_proj, sun_dir, solid, clear=(), lights=(), bounce="#a08c84"):
        """Рисует кадр w×h с прозрачным фоном и возвращает его Target (сам кадр — в flat).

        solid — обычные модели, clear — прозрачные, рисуются последними.

        bounce — цвет света, отражённого от пола на бока и низ предметов.
        """
        start = time.perf_counter()
        if not self._current():
            return None
        gl, clock = self.gl, self.home.clock
        try:
            self._shadow_map()
            tg = self._target(w, h)
        except GLError:
            return None
        clock.begin()
        view_proj = FLIP * view_proj
        gl.glDisable(GL_CULL_FACE)
        gl.glEnable(GL_DEPTH_TEST)
        gl.glDisable(GL_BLEND)
        gl.glDepthMask(True)
        gl.glClearColor(0, 0, 0, 0)
        opaque, glass = self._upload(solid, clear)

        self.home.shadow.bind()
        size = SHADOW_SIZE[self.quality]
        gl.glViewport(0, 0, size, size)
        gl.glClearColor(1, 1, 1, 1)
        gl.glClear(GL_COLOR | GL_DEPTH)
        gl.glClearColor(0, 0, 0, 0)
        self.depth.bind()
        self.depth.matrix("uSunProj", sun_proj)
        self._draw(self.depth, opaque, shadow=True)
        if tg.geom is not None:
            self._corners(tg, view_proj, opaque)

        tg.ms.bind()
        gl.glViewport(0, 0, *tg.size)
        gl.glEnable(GL_MULTISAMPLE)
        gl.glClear(GL_COLOR | GL_DEPTH)
        pr = self.main
        pr.bind()
        pr.matrix("uViewProj", view_proj)
        if pr.matrix("uSunProj", sun_proj):
            pr.matrix("uSunNormal", sun_proj.normalMatrix())
            pr.vec("uSunScale", *(sun_proj.row(i).toVector3D().length() / 2 for i in range(3)))
        pr.vec("uEye", *map(float, eye))
        pr.vec("uSunDir", *map(float, sun_dir))
        pr.vec("uBounce", *lin(bounce))
        pr.int("uFine", int(self.quality == 2))
        pr.vec("uSoft", *SHADOW_SOFT, SHADOW_GROW)
        pr.float("uAOScale", 0.5 if tg.geom is not None else 0.0)
        lights = lights[:MAX_LIGHTS]
        pr.int("uLights", len(lights))
        for i, (pos, power, col) in enumerate(lights):
            pr.vec(LIGHT_POS[i], *map(float, pos), float(power))
            pr.vec(LIGHT_COLOR[i], *lin(col))
        self._bind(T_SHADOW, self.shadow_tex.textureId())
        self._bind(T_BLOCK, self.home.shadow.texture())
        gl.glEnable(GL_BLEND)
        gl.glBlendFunc(GL_ONE, GL_ONE_MINUS_SRC_ALPHA)
        self._draw(pr, opaque)
        gl.glDepthMask(False)
        self._draw(pr, glass)
        gl.glDepthMask(True)
        # не QOpenGLFramebufferObject.blitFramebuffer: он спрашивает у драйвера нынешний буфер и ждёт ответа
        gl.glBindFramebuffer(GL_DRAW_FRAMEBUFFER, tg.flat.handle())
        self.gx.glBlitFramebuffer(0, 0, *tg.size, 0, 0, *tg.size, GL_COLOR, GL_NEAREST)
        if tg.geom is not None:
            self._glow(tg)
        self.empty.bind()
        self.empty.release()
        clock.end()
        gl.glFlush()                            # кадр покажет другой контекст: ему нужны готовые команды
        self._watch(max(clock.spent, time.perf_counter() - start))
        return tg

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
        """Освободить видеопамять. Второй вызов ничего не делает."""
        self.workshop.close()
        if self.closed or QCoreApplication.instance() is None:
            return
        self.closed = True
        for release in list(self.guests):
            release()
        if self.ctx.makeCurrent(self.surface):
            self.use(self.own)
            self.own.free()
            for x in (*self.textures.values(), *(p[0] for p in self.pools), self.shadow_tex, self.inst_tex, self.inst):
                x.destroy()
            self.textures.clear()
            self.meshes.clear()
            self.pools.clear()
            self.main = self.depth = self.geom = self.occlusion = self.blur = self.bloom = self.shrink = None
            self.ctx.doneCurrent()


_device = None


def device():
    """Общее устройство; GLError, если 3D на этом компьютере не заработает (второй раз не пробуем)."""
    global _device
    if _device is None:
        try:
            _device = Device()
            QCoreApplication.instance().aboutToQuit.connect(_device.close)
            atexit.register(_device.close)      # программа закончилась без цикла событий (тесты, скрипты)
        except GLError as e:
            _device = GLError(*e.args)          # без следа вызовов: он держал бы негодный контекст до выхода
    if isinstance(_device, GLError):
        raise _device
    return _device
