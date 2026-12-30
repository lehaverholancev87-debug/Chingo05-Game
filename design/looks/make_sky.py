"""Фоны вокруг офиса и снимок офиса для карточек «Кастомизации»: сцены из 3D-моделей на движке самой игры.

    python design/looks/make_sky.py [ключ ...]

Пишет в office_game/looks. Нужна видеокарта, поэтому, как и роботы (make.py), фоны готовятся заранее.
Сцена: небо и свет рисует QPainter, поверх слои моделей от дальних к ближним. Дальние бледнее и чуть размыты.

Файлы: sky_day.jpg вся сцена одной картинкой, sky_day_0.jpg только небо, sky_day_45.jpg слой, который сдвигается
за камерой на 45% от самого ближнего. У слоя сверху цвет, а под ним прозрачность."""

import itertools
import math
import pathlib
import random
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import numpy as np                                                      # noqa: E402
from PIL import Image, ImageFilter                                      # noqa: E402
from PySide6.QtCore import QPointF, QRectF, Qt                                                  # noqa: E402
from PySide6.QtGui import QColor, QImage, QLinearGradient, QMatrix4x4, QPainter, QRadialGradient, QVector3D     # noqa: E402

from office_game.engine import World                                    # noqa: E402
from office_game.qt import app as A, gl3d as G, models_3d as M          # noqa: E402
from office_game.qt.office_3d import Office3DRenderer                   # noqa: E402

OUT = ROOT / "office_game" / "looks"
W, H = 2560, 1440
M_ = 1.60                               # во сколько раз картинка больше окна: запас на сдвиг, как sky.MARGIN
LW, LH = 2176, 1224                     # размер слоя в файле
WIDE, NARROW = 0.36, 0.14               # тангенс половины угла обзора по высоте; узкий не растягивает шары по краям
NUMBER = itertools.count()              # ключи моделей: у каждой свой
SUN = (0.42, 0.62, 0.66)
PREMULT = QImage.Format_ARGB32_Premultiplied


def c(color, alpha=255):
    q = QColor(color)
    q.setAlpha(int(alpha))
    return q


# ------------------------------------------------------------------ модели
def cloud(m, seed, puffs=7, col="#ffffff"):
    """Игрушечное облако шириной около 2: шары с плоским низом."""
    rnd = random.Random(seed)
    for i in range(puffs):
        u = i / (puffs - 1) * 2 - 1
        r = (0.24 + 0.30 * (1 - u * u)) * rnd.uniform(0.85, 1.15)
        M.ball(m, u * 0.85, rnd.uniform(-0.12, 0.12), r * 0.35, (r, r * 0.9, r * 0.92), col, 26, floor=0.0)
    for _ in range(3):
        r = rnd.uniform(0.20, 0.30)
        M.ball(m, rnd.uniform(-0.5, 0.5), 0.30, r * 0.4, (r * 1.2, r, r), col, 22, floor=0.0)


def rock(m, seed, r, depth, top, col="#9a7558", dark="#6f5243"):
    """Скала под островком: гранёный перевёрнутый конус."""
    rnd, n = random.Random(seed), 11
    rows = []
    for k, (rr, z) in enumerate(((1.0, 0), (0.93, 0.16), (0.70, 0.42), (0.42, 0.72), (0.14, 0.95), (0.0, 1.0))):
        j = 0.0 if k == 0 else 0.13
        rows.append([(math.cos(i * math.tau / n) * r * rr * rnd.uniform(1 - j, 1 + j), math.sin(i * math.tau / n) * r * rr * rnd.uniform(1 - j, 1 + j),
                      top - depth * z * rnd.uniform(1 - j / 2, 1 + j / 2)) for i in range(n)])
    for k, (a, b) in enumerate(zip(rows, rows[1:])):
        for i in range(n):
            j = (i + 1) % n
            mid = [(a[i][q] + a[j][q]) / 2 for q in (0, 1)]
            shade = col if (i + k) % 3 else dark
            for tri in ((a[i], a[j], b[i]), (a[j], b[j], b[i])):
                if M.math.dist(tri[1], tri[2]) > 1e-6 and M.math.dist(tri[0], tri[2]) > 1e-6:
                    M.face(m, tri, shade, (*mid, -0.3 * r))


def isle(m, seed, plants=("tree",), r=1.0, depth=1.5, grass="#7cc653", house=False, stone="#9a7558", dark="#6f5243"):
    rnd = random.Random(seed)
    rock(m, seed, r * 0.97, depth, -0.10, stone, dark)
    M.spin(m, (0, 0, 0), [(0, -0.17), (r * 0.96, -0.17), (r * 1.02, -0.10), (r * 0.97, -0.02), (r * 0.80, 0.03), (0, 0.03)], grass, 28)
    spots = [(-0.45, -0.25), (0.42, -0.38), (0.05, -0.55), (-0.62, 0.22), (0.62, 0.12), (0.0, 0.1)]
    if house:
        build(m, 0.12 * r, -0.05 * r)
        spots = [(-0.58, -0.12), (0.66, -0.30), (-0.30, -0.58), (-0.62, 0.36)]
    for (x, y), kind in zip(spots, plants):
        fn = {"tree": M.tree, "pine": M.pine, "bush": M.bush, "palm": palm}[kind]
        M.stamp(m, M.proto(fn), x * r, y * r, 0.02, rnd.random() * 6, rnd.uniform(0.85, 1.15))


def build(m, x, y):
    """Домик с тёплыми окнами."""
    M.slab(m, x - 0.26, y - 0.20, 0, x + 0.26, y + 0.20, 0.34, "#fff1dc", 0.03, 0.015)
    a, b, z0, z1 = x - 0.33, x + 0.33, 0.33, 0.62
    for s in (-1, 1):
        M.face(m, [(a, y + s * 0.28, z0), (b, y + s * 0.28, z0), (b, y, z1), (a, y, z1)], "#e8604f", (0, s, 1))
    for q in (x - 0.26, x + 0.26):
        M.face(m, [(q, y - 0.21, z0), (q, y + 0.21, z0), (q, y, z1 - 0.03)], "#fff1dc", (q - x, 0, 0))
    for wx in (x - 0.14, x + 0.13):
        M.slab(m, wx - 0.06, y + 0.195, 0.14, wx + 0.06, y + 0.215, 0.27, "#ffd36b", 0.01, 0.004, axis="y", glow=0.9)


def palm(m):
    pts = [(0.10 * (i / 6) ** 2 * 3, 0, i / 6 * 0.95) for i in range(7)]
    for i, (p, q) in enumerate(zip(pts, pts[1:])):
        M.tube(m, p, q, 0.055 - i * 0.004, "#b98a5e" if i % 2 else "#a5764c", n=9)
    x, _, z = pts[-1]
    for i in range(8):
        a = i * math.tau / 8 + 0.2
        for k in range(4):
            r0, r1 = k * 0.15, (k + 1) * 0.15
            z0, z1 = z + 0.10 * math.sin(k * 0.9) - 0.02 * k * k, z + 0.10 * math.sin((k + 1) * 0.9) - 0.02 * (k + 1) ** 2
            w0, w1 = 0.075 * math.sin(math.pi * (k + 0.4) / 4.4), 0.075 * math.sin(math.pi * (k + 1.4) / 4.6)
            ca, sa = math.cos(a), math.sin(a)
            M.face(m, [(x + ca * r0 - sa * w0, sa * r0 + ca * w0, z0), (x + ca * r1 - sa * w1, sa * r1 + ca * w1, z1),
                       (x + ca * r1 + sa * w1, sa * r1 - ca * w1, z1), (x + ca * r0 + sa * w0, sa * r0 - ca * w0, z0)],
                   "#4fb85a" if i % 2 else "#3da052", (0, 0, 1))
    for a in (0.3, 2.2, 4.4):
        M.ball(m, x + 0.05 * math.cos(a), 0.05 * math.sin(a), z - 0.05, 0.04, "#7a5238", 8)


def balloon(m, cols=("#ff7a6b", "#fff4e2")):
    """Воздушный шар: дольки двух цветов и корзина."""
    prof = [(0.13, -0.62), (0.30, -0.42), (0.47, -0.14), (0.52, 0.10), (0.45, 0.32), (0.28, 0.48), (0.0, 0.55)]
    prof = [(a[0] + (b[0] - a[0]) * t / 3, a[1] + (b[1] - a[1]) * t / 3) for a, b in zip(prof, prof[1:]) for t in range(3)] + prof[-1:]
    n = 12
    for i in range(n):
        tail = (*M._rgb(cols[i % 2]), 0.0)
        rows = []
        for r, z in prof:
            row = []
            for k in range(4):
                u = k / 3
                a, puff = (i + u) * math.tau / n, 1 + 0.045 * math.sin(math.pi * u)
                x, y = math.cos(a) * r * puff, math.sin(a) * r * puff
                ln = math.sqrt(x * x + y * y + (z * 0.85) ** 2) or 1
                row.append((x, y, z, x / ln, y / ln, z * 0.85 / ln) + tail)
            rows.append(row)
        M.grid(m, rows)
    for a in range(4):
        q = a * math.pi / 2 + 0.78
        M.tube(m, (0.12 * math.cos(q), 0.12 * math.sin(q), -0.62), (0.09 * math.cos(q), 0.09 * math.sin(q), -0.86), 0.008, "#6b4a35", n=5)
    M.spin(m, (0, 0, -1.02), [(0, 0), (0.10, 0), (0.13, 0.17), (0.105, 0.17), (0.09, 0.05)], "#b9824f", 16)


def moon(m, col="#f4ecd4", spot="#d9cfae"):
    b = M.Blob((0, 0, 0), (1, 1, 1), 2.0)
    b.fill(m, col, 48)
    for az, el, r in ((-0.35, 0.35, 0.24), (0.42, 0.10, 0.17), (-0.05, -0.38, 0.20), (0.50, 0.62, 0.11), (-0.80, -0.10, 0.13), (0.70, -0.45, 0.12)):
        b.patch(m, az, el, r, r, spot, 2, (0.006, -0.03), 0.0, 28, 4)


def planet(m, bands, ring=None):
    """bands: цвета полос с юга на север."""
    n, rows = len(bands), 5
    for i, col in enumerate(bands):
        tail, g = (*M._rgb(col), 0.0), []
        for k in range(rows + 1):
            el = -math.pi / 2 + math.pi * (i + k / rows) / n
            g.append([(math.cos(a) * math.cos(el), math.sin(a) * math.cos(el), math.sin(el)) * 2 + tail for a in (j * math.tau / 56 for j in range(57))])
        M.grid(m, g)
    for r0, r1, col in ring or ():
        M.spin(m, (0, 0, 0), [(r0, 0.0), (r1, 0.0), (r1, 0.02), (r0, 0.02), (r0, 0.0)], col, 80, glow=0.2)


def asteroid(m, seed, col="#8d7fb8"):
    rnd = random.Random(seed)
    n, rows = 9, []
    for k in range(7):
        el = -math.pi / 2 + math.pi * k / 6
        rows.append([[v * rnd.uniform(0.80, 1.12) for v in (math.cos(i * math.tau / n) * math.cos(el), math.sin(i * math.tau / n) * math.cos(el) * 0.8,
                                                           math.sin(el) * 0.75)] for i in range(n)])
    rows[0], rows[-1] = [rows[0][0]] * n, [rows[-1][0]] * n
    for a, b in zip(rows, rows[1:]):
        for i in range(n):
            j = (i + 1) % n
            for t in ((a[i], a[j], b[j]), (a[i], b[j], b[i])):
                if len({tuple(v) for v in t}) == 3:
                    M.face(m, t, col, tuple(sum(v[q] for v in t) for q in range(3)))


def boat(m, sail="#ffffff", hull="#e8604f"):
    M.ball(m, 0, 0, 0.05, (0.52, 0.19, 0.15), hull, 26, 2.3)
    M.slab(m, -0.36, -0.12, 0.13, 0.36, 0.12, 0.19, "#fff1dc", 0.10, 0.01)
    M.tube(m, (0.04, 0, 0.15), (0.04, 0, 1.12), 0.018, "#8a5a38", n=8)
    for pts, col in ((((0.07, 0, 0.28), (0.50, 0, 0.28), (0.07, 0, 1.06)), sail), (((0.0, 0, 0.30), (-0.42, 0, 0.30), (0.0, 0, 0.92)), "#ffd36b")):
        for s in (-1, 1):
            M.face(m, [(x, s * 0.004, z) for x, _, z in pts], col, (0, s, 0.05), 0.15)


def sea(m, seed, x0, x1, y0, y1, step, isles):
    """Гранёная вода; у островков мель светлее."""
    rnd = random.Random(seed)
    nx, ny = int((x1 - x0) / step), int((y1 - y0) / step)
    pts = [[(x0 + (i + rnd.uniform(-0.3, 0.3)) * step, y0 + (j + rnd.uniform(-0.3, 0.3)) * step,
             0.10 * math.sin(i * 0.55 + j * 0.3) + 0.07 * math.sin(j * 0.8 - i * 0.2) + rnd.uniform(-0.05, 0.05)) for i in range(nx + 1)] for j in range(ny + 1)]
    for j in range(ny):
        for i in range(nx):
            a, b, d, e = pts[j][i], pts[j][i + 1], pts[j + 1][i + 1], pts[j + 1][i]
            for t in ((a, b, d), (a, d, e)):
                x, y = sum(v[0] for v in t) / 3, sum(v[1] for v in t) / 3
                near = min(math.hypot(x - ix, y - iy) - r for ix, iy, r in isles)
                k = max(0.0, min(1.0, near / 3.2))
                col = M.mix("#6fe6d6", "#1f8fc4", k ** 0.6)
                M.face(m, t, M.mix(col, "#ffffff", 0.75) if near < 0.22 else M.mix(col, "#1676ad", rnd.uniform(0, 0.25)), (0, 0, 1))


def sand(m, r):
    M.spin(m, (0, 0, 0), [(r * 1.08, -0.12), (r * 0.8, 0.14), (r * 0.45, 0.30), (0, 0.34)], "#f6dea6", 30)
    M.spin(m, (0, 0, 0.0), [(r * 0.60, 0.18), (r * 0.58, 0.27), (r * 0.36, 0.40), (0, 0.44)], "#83cc5c", 26)


def mountains(m, seed, x0, x1, deep, peaks, tall, snow, rockc="#5f7fa6", snowc="#f4fbff", step=0.5):
    """Гранёные горы: снег выше линии snow."""
    rnd = random.Random(seed)
    tops = [(x0 + (x1 - x0) * (i + rnd.uniform(0.2, 0.8)) / peaks, rnd.uniform(-0.65, -0.35) * deep, tall * rnd.uniform(0.6, 1.0)) for i in range(peaks)]
    nx, ny = int((x1 - x0) / step), int(deep / step)

    def height(x, y):
        return max(0.0, max(t - math.hypot(x - tx, (y - ty) * 0.9) * tall * 0.27 for tx, ty, t in tops)) + rnd.uniform(-0.09, 0.09) * tall * 0.6
    pts = [[(x0 + (i + rnd.uniform(-0.25, 0.25)) * step, -deep + (j + rnd.uniform(-0.25, 0.25)) * step) for i in range(nx + 1)] for j in range(ny + 1)]
    pts = [[(x, y, height(x, y)) for x, y in row] for row in pts]
    for j in range(ny):
        for i in range(nx):
            a, b, d, e = pts[j][i], pts[j][i + 1], pts[j + 1][i + 1], pts[j + 1][i]
            for t in ((a, b, d), (a, d, e)):
                z = sum(v[2] for v in t) / 3
                col = snowc if z > snow + rnd.uniform(-0.3, 0.3) or z < 0.35 else M.mix(rockc, "#2d4468", rnd.uniform(0, 0.4))
                M.face(m, t, col, (0, 0, 1))


# ------------------------------------------------------------------ съёмка
def soft(img, radius):
    """Размытие вместе с прозрачностью: цвета умножены на неё, поэтому тёмной каймы по краям нет."""
    size = img.width(), img.height()
    out = Image.frombytes("RGBA", size, bytes(img.constBits())).filter(ImageFilter.GaussianBlur(radius))
    return QImage(out.tobytes(), *size, 4 * size[0], PREMULT).copy()


def pack(img, path, solid):
    """Слой в jpg: цвет, а под ним прозрачность. Цвет продолжен за края, чтобы сжатие не дало каймы."""
    img = img.scaled(LW, LH, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    b, g, r, a = Image.frombytes("RGBA", (LW, LH), bytes(img.convertToFormat(PREMULT).constBits())).split()
    pre = Image.merge("RGB", (r, g, b))
    if solid:
        pre.save(path, quality=90)
        return
    full = np.asarray(pre, np.float32), np.asarray(a, np.float32)[..., None]
    out = full[0] / np.maximum(full[1], 1) * 255
    for radius in (6, 40, 200):
        wide = [np.asarray(Image.merge("RGBA", (r, g, b, a)).filter(ImageFilter.BoxBlur(radius)), np.float32)][0]
        near = wide[..., :3] / np.maximum(wide[..., 3:], 0.5) * 255
        out = np.where(full[1] > 24, out, near) if radius == 6 else np.where((full[1] > 24) | (seen > 3), out, near)
        seen = wide[..., 3:] if radius == 6 else np.maximum(seen, wide[..., 3:])
    sheet = Image.new("RGB", (LW, LH * 2))
    sheet.paste(Image.fromarray(np.clip(out, 0, 255).astype(np.uint8)), (0, 0))
    sheet.paste(Image.merge("RGB", (a, a, a)), (0, LH))
    sheet.save(path, quality=88)


class Shot:
    """Кадр: p рисует небо, layer добавляет модели. Место модели: (u, v) от -1 до 1 по кадру и глубина."""

    def __init__(self, r, colors, pitch=0.0, half=NARROW):
        self.r, self.pitch, self.half = r, pitch, half
        self.sheets = {}                                # сдвиг в процентах -> слой
        self.sheet(0)
        g = QLinearGradient(0, 0, 0, H)
        for i, col in enumerate(colors):
            g.setColorAt(i / (len(colors) - 1), QColor(col))
        self.p.fillRect(0, 0, W, H, g)

    def sheet(self, depth):
        """Дальше рисуем на слое depth."""
        if depth not in self.sheets:
            img = QImage(W, H, PREMULT)
            img.fill(0)
            self.sheets[depth] = img
        if getattr(self, "p", None):
            self.p.end()
        self.p = QPainter(self.sheets[depth])
        self.p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        self.p.setPen(Qt.NoPen)

    def glow(self, u, v, r, color, alpha):
        """Мягкий свет вокруг точки кадра, r в долях высоты."""
        at = QPointF((u / M_ + 1) / 2 * W, (1 - v / M_) / 2 * H)
        g = QRadialGradient(at, r * H / M_)
        for k, a in ((0, 1), (0.2, 0.62), (0.45, 0.26), (0.7, 0.08), (1, 0)):
            g.setColorAt(k, c(color, alpha * a))
        self.p.fillRect(0, 0, W, H, g)

    def stars(self, n, top=1.0, seed=3, alpha=1.0):
        rnd = random.Random(seed)
        for _ in range(n):
            x, y, s = rnd.random() * W, rnd.random() * H * top, rnd.random() ** 5
            a = (90 + 150 * rnd.random()) * alpha * (1 - 0.6 * y / (H * top))
            r = 1.1 + 2.4 * s
            if s > 0.35:
                g = QRadialGradient(QPointF(x, y), r * 7)
                g.setColorAt(0, c("#cfe0ff", a * 0.5))
                g.setColorAt(1, c("#cfe0ff", 0))
                self.p.setBrush(g)
                self.p.drawEllipse(QPointF(x, y), r * 7, r * 7)
            self.p.setBrush(c("#ffffff", a))
            self.p.drawEllipse(QPointF(x, y), r, r)

    def at(self, u, v, d, s=1.0, turn=0.0, roll=0.0, pitch=0.0):
        """Модель в точке кадра (u, v) на глубине d; s: размер в долях высоты кадра."""
        d *= WIDE / self.half
        k = self.half * d
        return G.place(u * k * W / H, -d, v * k, turn, s * k * 2, roll, pitch)

    def layer(self, things, haze=None, blur=0.0, light=None, sun=SUN, depth=0, reach=None, middle=None, bounce="#a9b4c8"):
        """things: [(модель, матрица, блеск)]. haze: (цвет, доля). light: цвет, на который умножается слой."""
        self.sheet(depth)
        solid = []
        for fn, model, *gloss in things:
            m = G.Mesh()
            fn(m)
            solid.append(G.Draw(self.r.dev.mesh(("sky", next(NUMBER)), lambda m=m: m), model, gloss=gloss[0] if gloss else 0.15))
        spots = [d.model.column(3) for d in solid]
        middle = middle or [sum(getattr(s, q)() for s in spots) / len(spots) for q in "xyz"]
        reach = reach or max(math.dist(middle, (s.x(), s.y(), s.z())) + d.model.column(0).length() * 2 for s, d in zip(spots, solid))
        ln = math.sqrt(sum(v * v for v in sun))
        sun = tuple(v / ln for v in sun)
        sm = QMatrix4x4()
        sm.ortho(-reach, reach, -reach, reach, 1, 4 * reach + 2)
        sm.lookAt(QVector3D(*(middle[i] + sun[i] * (2 * reach + 1) for i in range(3))), QVector3D(*middle), QVector3D(0, 0, 1))
        view = QMatrix4x4()
        view.scale(-1, 1, 1)
        view.perspective(math.degrees(2 * math.atan(self.half * M_)), W / H, 4.0, 200)
        b = math.radians(self.pitch)
        view.lookAt(QVector3D(0, 0, 0), QVector3D(0, -math.cos(b), -math.sin(b)), QVector3D(0, 0, 1))
        img = self.r.dev.render(W, H, view, (0, 0, 0), sm, sun, solid, bounce=bounce)
        assert img is not None, "видеокарта не отвечает"
        img = img.convertToFormat(PREMULT)
        if light or haze:
            q = QPainter(img)
            if light:
                shape = img.copy()
                q.setCompositionMode(QPainter.CompositionMode_Multiply)
                q.fillRect(img.rect(), QColor(light))
                q.setCompositionMode(QPainter.CompositionMode_DestinationIn)
                q.drawImage(0, 0, shape)
            if haze:
                q.setCompositionMode(QPainter.CompositionMode_SourceAtop)
                q.fillRect(img.rect(), c(haze[0], 255 * haze[1]))
            q.end()
        if blur:
            img = soft(img, blur)
        self.p.drawImage(QRectF(0, 0, W, H), img)

    def save(self, key):
        self.p.end()
        for old in OUT.glob(f"{key}*.jpg"):
            old.unlink()
        flat = QImage(W, H, PREMULT)
        q = QPainter(flat)
        for depth in sorted(self.sheets):
            q.drawImage(0, 0, self.sheets[depth])
            pack(self.sheets[depth], OUT / f"{key}_{depth}.jpg", depth == 0)
        q.end()
        w, h = round(W / M_), round(H / M_)
        flat = flat.copy((W - w) // 2, (H - h) // 2, w, h).convertToFormat(QImage.Format_RGB32)
        assert flat.save(str(OUT / f"{key}.jpg"), None, 88), key


def clouds(s, spots, seed, col="#ffffff"):
    return [(lambda m, i=i: cloud(m, seed + i, 6 + i % 3, col), s.at(u, v, d, size, 0.3 * math.sin(i * 2.1)), 0.05) for i, (u, v, d, size) in enumerate(spots)]


FAR = ((-0.95, 0.18, 40, 0.10), (-0.62, 0.42, 42, 0.08), (-0.18, 0.62, 44, 0.09), (0.22, 0.30, 44, 0.08), (0.58, 0.72, 42, 0.09), (0.97, 0.22, 40, 0.10),
       (-0.40, -0.10, 40, 0.10), (0.45, -0.12, 40, 0.10), (-1.28, 0.50, 40, 0.10), (1.30, 0.62, 40, 0.10), (0.10, 1.15, 40, 0.09), (-0.80, 1.10, 40, 0.10), (0.95, 1.30, 40, 0.10), (-0.25, 1.42, 40, 0.09), (-1.55, 0.95, 40, 0.10), (1.60, 0.10, 40, 0.10), (-1.58, -0.05, 40, 0.10))
MID = ((-0.98, -0.42, 22, 0.17), (-0.55, -0.55, 22, 0.15), (-0.10, -0.50, 23, 0.16), (0.36, -0.56, 22, 0.15), (0.80, -0.44, 22, 0.17), (1.05, 0.52, 22, 0.13),
       (-0.42, 0.80, 22, 0.12), (-1.35, 0.05, 22, 0.15), (1.38, -0.20, 22, 0.16), (-0.95, 1.18, 22, 0.13), (0.70, 1.15, 22, 0.13), (-1.62, -0.48, 22, 0.16), (1.64, 0.62, 22, 0.14), (0.15, 1.45, 22, 0.13))
NEAR = ((-1.0, -0.98, 12, 0.27), (-0.60, -1.04, 12, 0.24), (-0.22, -0.98, 12, 0.25), (0.18, -1.05, 12, 0.24), (0.58, -0.98, 12, 0.27), (0.98, -0.94, 12, 0.29), (-1.36, -0.92, 12, 0.28), (1.38, -0.98, 12, 0.28), (-1.70, -0.98, 12, 0.28), (1.72, -0.94, 12, 0.28),
        *((-1.6 + i * 0.4, -1.30, 11.5, 0.28) for i in range(9)), *((-1.7 + i * 0.4, -1.62, 11, 0.30) for i in range(10)))


def day(r):
    s = Shot(r, ("#3f9be6", "#7cc4f3", "#c9ecfb"))
    s.glow(0.80, 0.85, 1.0, "#fff6cf", 210)
    s.layer(clouds(s, FAR, 10), ("#a6daf7", 0.50), 5, depth=20)
    s.layer([(lambda m: isle(m, 3, ("tree", "bush", "pine")), s.at(-0.80, 0.40, 26, 0.085, 0.4)),
             (lambda m: isle(m, 5, ("pine", "tree", "pine", "bush")), s.at(0.24, 0.66, 28, 0.075)),
             (lambda m: balloon(m), s.at(0.62, 0.60, 24, 0.15, 0.2))], ("#a6daf7", 0.24), 2, depth=40)
    s.layer(clouds(s, MID, 30), ("#a6daf7", 0.16), 3, depth=60)
    s.layer([(lambda m: isle(m, 8, ("tree", "bush", "tree", "bush"), house=True), s.at(0.87, 0.18, 15, 0.12, -0.3)),
             (lambda m: balloon(m, ("#ffd04f", "#5bbcf0")), s.at(-0.30, 0.55, 17, 0.12))], ("#a6daf7", 0.08), 0, depth=80)
    s.layer(clouds(s, NEAR, 50), None, 4, depth=100)
    return s


def sunset(r):
    s = Shot(r, ("#4b3f8f", "#b8629b", "#ff9d7e", "#ffd49a"))
    s.stars(90, 0.35, alpha=0.7)
    s.glow(0.66, 0.12, 1.2, "#ffd98f", 235)
    s.layer([(lambda m: M.ball(m, 0, 0, 0, 1, "#fff0b8", 48, glow=1.0), s.at(0.66, 0.12, 60, 0.13))], None, 2)
    s.layer(clouds(s, FAR, 11), ("#ff9f8c", 0.55), 5, "#ffb8b0", depth=20)
    s.layer([(lambda m: isle(m, 4, ("pine", "tree", "pine")), s.at(-0.82, 0.40, 26, 0.085)),
             (lambda m: isle(m, 6, ("tree", "bush", "tree")), s.at(0.20, 0.62, 28, 0.07)),
             (lambda m: balloon(m, ("#ff8a6b", "#ffe9c8")), s.at(0.40, 0.52, 24, 0.12))], ("#e98a96", 0.34), 2, "#ffc0a8", depth=40)
    s.layer(clouds(s, MID, 31), ("#e0789a", 0.22), 3, "#ffb4a6", depth=60)
    s.layer([(lambda m: isle(m, 9, ("pine", "bush", "tree", "bush"), house=True), s.at(0.88, 0.32, 15, 0.115, -0.3))], ("#c0668f", 0.16), 0, "#ffc3a6", depth=80)
    s.layer(clouds(s, NEAR, 51), ("#8a4f94", 0.22), 4, "#f59aa6", depth=100)
    return s


def night(r):
    s = Shot(r, ("#0d1230", "#182052", "#2b3a78"))
    s.stars(420, 0.9)
    s.glow(0.80, 0.58, 0.75, "#b9c8ff", 120)
    s.layer([(moon, s.at(0.80, 0.58, 50, 0.105, 0.0))], None, 1, "#fff8e6", (0.5, 0.8, 0.5))
    dim = "#7f92dc"
    s.layer(clouds(s, FAR, 12), ("#26346f", 0.60), 5, dim, depth=20)
    s.layer([(lambda m: isle(m, 4, ("pine", "tree", "pine")), s.at(-0.80, 0.42, 26, 0.085)),
             (lambda m: isle(m, 6, ("tree", "bush", "pine")), s.at(0.22, 0.66, 28, 0.07))], ("#26346f", 0.42), 2, dim, depth=40)
    s.layer(clouds(s, MID, 32), ("#1e2a60", 0.50), 3, dim, depth=60)
    s.layer([(lambda m: isle(m, 9, ("pine", "tree", "pine", "bush"), house=True), s.at(0.90, 0.06, 15, 0.115, -0.3))], ("#1c2659", 0.16), 0, "#93a4ea", depth=80)
    s.glow(0.905, 0.10, 0.10, "#ffcf6b", 120)
    s.layer(clouds(s, NEAR, 52), ("#131a42", 0.58), 4, "#6f80cc", depth=100)
    return s


def ocean(r):
    s = Shot(r, ("#58b7ee", "#a5e0f7", "#dff7f7"), pitch=17, half=WIDE)
    s.glow(0.78, 0.92, 0.9, "#fff6d6", 200)
    s.pitch = 0
    s.layer(clouds(s, ((-0.75, 0.86, 44, 0.10), (-0.2, 0.93, 44, 0.09), (0.35, 0.86, 44, 0.09), (0.93, 0.90, 42, 0.10)), 13), ("#bfe9f8", 0.35), 4, depth=20)
    s.pitch = 17
    z, isles = -7.0, ((-15.0, -31.0, 2.6), (13.5, -27.0, 2.4), (3.0, -40.0, 2.8), (-9.0, -15.5, 1.5), (10.2, -13.6, 1.5), (24.0, -42.0, 3.0))
    things = [(lambda m: sea(m, 5, -86, 86, -76, -5, 0.95, isles), G.place(0, 0, z), 0.55)]
    for i, (x, y, rad) in enumerate(isles):
        def land(m, rad=rad, i=i):
            sand(m, rad)
            for k in range(3 if rad > 2 else 2):
                a = i + k * 2.1
                M.stamp(m, M.proto(palm), math.cos(a) * rad * 0.28, math.sin(a) * rad * 0.28, 0.36, a, 1.25 if rad > 2 else 0.95)
            M.ball(m, rad * 0.55, rad * 0.3, 0.2, (0.3, 0.24, 0.2), "#9aa3b5", 7, 2.6)
        things.append((land, G.place(x, y, z)))
    for x, y, a, size, col in ((-4.5, -27, 0.4, 1.7, "#ffffff"), (17.0, -20.5, -0.5, 1.6, "#ffe9d6"), (-22, -44, 0.2, 2.0, "#ffffff"), (1.0, -13.0, 0.3, 1.1, "#ffffff")):
        things.append((lambda m, col=col: boat(m, col), G.place(x, y, z + 0.05, a, size, 4), 0.3))
    s.layer(things, None, 0.0, reach=60, middle=[0, -34, z], bounce="#7fc4d8", depth=70)
    g = QLinearGradient(0, H * 0.20, 0, H * 0.44)       # дымка у горизонта
    for k, a in ((0, 0), (0.24, 215), (0.5, 120), (1, 0)):
        g.setColorAt(k, c("#d3f3f8", a))
    s.p.fillRect(QRectF(0, H * 0.20, W, H * 0.24), g)
    return s


def aurora(r):
    s = Shot(r, ("#071029", "#0e2748", "#1f5670"), half=WIDE)
    s.stars(420, 0.7)
    s.glow(-0.1, 0.35, 1.0, "#1fae8a", 70)
    p = s.p
    p.setCompositionMode(QPainter.CompositionMode_Screen)
    for base, amp, col, top, seed in ((0.30, 0.06, "#8a5cff", "#d05cff", 4.1), (0.38, 0.07, "#2fb8ff", "#5a6bff", 1.9), (0.48, 0.08, "#3dffa6", "#2fc9d8", 0.0)):
        for x in range(0, W, 2):
            u = x / W
            y = H / M_ * ((M_ - 1) / 2 + base + amp * math.sin(u * 6 + seed) + amp * 0.45 * math.sin(u * 15 + seed * 2))
            ray = 0.5 + 0.5 * math.sin(u * 90 + 3 * math.sin(u * 31 + seed))
            tall = H / M_ * (0.42 + 0.06 * math.sin(u * 19 + seed) + 0.06 * ray)
            a = 170 * (0.6 + 0.4 * math.sin(u * 8 + seed * 3)) * (0.72 + 0.28 * ray)
            g = QLinearGradient(0, y - tall, 0, y + 30)
            for k, cc, f in ((0, top, 0), (0.5, top, 0.28), (0.86, col, 1), (1, col, 0)):
                g.setColorAt(k, c(cc, a * f))
            p.fillRect(QRectF(x, y - tall, 2, tall + 30), g)
    p.setCompositionMode(QPainter.CompositionMode_SourceOver)
    cold = "#8fd0e6"
    s.layer([(lambda m: mountains(m, 2, -54, 54, 12, 11, 9.0, 3.6, step=0.9), G.place(0, -44, -11.5))], ("#1f5b78", 0.48), 3, cold, depth=30)
    s.layer([(lambda m: mountains(m, 7, -29, 29, 8, 8, 4.8, 2.3, step=0.55), G.place(0, -22, -7.6))], ("#1a4a68", 0.26), 1, cold, depth=55)
    rnd, firs = random.Random(5), []

    def wood(m):
        for i in range(58):
            x = -16 + 32 * i / 57 + rnd.uniform(-0.2, 0.2)
            M.stamp(m, M.proto(M.pine), x, rnd.uniform(-1.2, 0.6), 0, rnd.random() * 6, rnd.uniform(1.0, 1.9))
        M.slab(m, -19, -2.5, -5, 19, 2.0, 0.03, "#eaf7ff", 0.1, 0.05)
    firs.append((wood, G.place(0, -13, -4.75)))
    s.layer(firs, ("#0c2a45", 0.52), 1.5, "#7fb6d8", depth=100)
    return s


def space(r):
    s = Shot(r, ("#0e0b2b", "#1d1650", "#35247a"))
    s.glow(0.9, 0.7, 1.1, "#7a3fc8", 120)
    s.glow(-0.9, -0.5, 1.1, "#2560c8", 120)
    s.glow(0.1, 0.9, 0.7, "#c8468f", 60)
    s.stars(620, 1.0)
    low = (0.75, 0.55, 0.45)
    s.layer([(lambda m: planet(m, ("#d9804f", "#f2a86b", "#ffd09a", "#e8935f", "#ffc684", "#f2a86b", "#c9704a"),
                              ((1.35, 1.62, "#e9c79a"), (1.66, 1.98, "#ffe6bf"), (2.02, 2.12, "#c9a27c"))), s.at(0.76, 0.54, 50, 0.105, 0, -20, 22), 0.2),
             (lambda m: planet(m, ("#2fa7a0", "#58cfc0", "#8df0dc", "#58cfc0", "#2fa7a0")), s.at(-0.16, 0.76, 55, 0.045, 0, 15), 0.3),
             (lambda m: planet(m, ("#c04f86", "#ef7fae", "#ffb0cb", "#ef7fae", "#d9639a", "#a83f76")), s.at(-0.86, 0.46, 52, 0.07, 0, 24), 0.3)],
            None, 0.8, None, low, bounce="#3a2f78", depth=35)
    s.layer([(lambda m, i=i: asteroid(m, i), s.at(u, v, 24, size, i, i * 30), 0.1) for i, (u, v, size) in enumerate(
        ((-0.55, 0.12, 0.020), (-0.46, 0.22, 0.012), (-0.62, 0.30, 0.015), (0.40, 0.84, 0.018), (0.47, 0.76, 0.010), (0.96, 0.10, 0.026),
         (0.90, -0.02, 0.013), (1.0, -0.12, 0.016), (-0.98, -0.06, 0.022), (-0.36, 0.55, 0.012)))], ("#2a1d66", 0.15), 1, None, low, bounce="#4a3c98", depth=65)
    s.sheet(100)
    s.glow(0.15, -1.0, 0.85, "#8f6bff", 120)

    def ground(m):
        b = M.Blob((0, 0, 0), (1, 1, 1), 2.0)
        b.fill(m, "#8b74e0", 120)
        rnd = random.Random(4)
        for _ in range(46):
            q = rnd.uniform(0.012, 0.045)
            b.patch(m, rnd.uniform(-1.2, 1.2), rnd.uniform(0.85, 1.35), q * 1.6, q, "#6a54c4", 2, (0.0015, -0.006), 0.0, 24, 4)
    s.layer([(ground, s.at(0.15, -2.42, 40, 0.9), 0.1)], None, 1.5, None, (0.6, 0.5, 0.7), bounce="#5a49b8", depth=100)
    return s


SKIES = {"sky_night": night, "sky_day": day, "sky_sunset": sunset, "sky_ocean": ocean, "sky_aurora": aurora, "sky_space": space}


def office(r):
    """Офис без фона: на карточках он стоит перед каждым небом, как в игре."""
    w, k = World(None), 1.0
    r.moments.on = False
    x0, y0, x1, y1 = r.room
    k = 520 / (x1 - x0)
    img = QImage(520, math.ceil((y1 - y0) * k), PREMULT)
    img.fill(0)
    p = QPainter(img)
    p.scale(k, k)
    p.translate(-x0, -y0)
    r.dt = 1.0
    r._track_desks(w, 5.0)
    r._track_desks(w, 9.0)
    solid, clear, lights, _ = r._scene(w, 1.0, 9.0, 9.0, None)
    r._draw_scene(p, solid, clear, lights)
    p.end()
    assert img.save(str(OUT / "office.png"))


def main():
    A.setup_qapp([])
    OUT.mkdir(exist_ok=True)
    r = Office3DRenderer()
    for key in sys.argv[1:] or [*SKIES, "office"]:
        office(r) if key == "office" else SKIES[key](r).save(key)
        print(key, flush=True)


if __name__ == "__main__":
    main()
