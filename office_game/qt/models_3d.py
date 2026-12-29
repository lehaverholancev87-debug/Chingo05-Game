"""Модели для офиса в 3D: остров, мебель, роботы и декор каждого ранга.

Всё собрано из треугольников прямо в коде. Предметы декора строятся один раз около начала координат
и «штампуются» на остров копированием, поэтому смена ранга не подвешивает игру.
Предмет стоит на z = 0 и смотрит в сторону +y (к зрителю при обычном повороте камеры).
"""

import functools
import math
import random
import struct
from array import array

from .. import config as C
from . import office as O
from . import theme as T
from .gl3d import Mesh, lin
from .office import INK, INK_2, PAPER, STEEL, THEMES, darken, lighten, mix

GW, GH = C.GRID_W, C.GRID_H
# Бортик вокруг клеток: сзади широкий (там стоят высокие вещи), спереди узкий и низкий
LEFT, RIGHT, BACK, FRONT = 1.10, 0.85, 1.50, 0.85
EDGE = (-LEFT, -BACK, GW + RIGHT, GH + FRONT)
MID = ((EDGE[0] + EDGE[2]) / 2, (EDGE[1] + EDGE[3]) / 2)
RIM_Z = 0.05
CORNER = 1.15                   # скругление углов острова
# Каменное тело: (высота, доля от верхнего контура)
ROCK = ((-0.90, 0.995), (-1.40, 0.965), (-1.85, 0.84), (-2.20, 0.58), (-2.42, 0.28))
TOP_Z = 0.44                    # высота столешницы
SCREEN = (0.19, TOP_Z + 0.135, 0.68, 0.44, 0.272)       # экран монитора: x, z, ширина, высота, y

# Цвета рангов в 3D: насыщеннее плоских, чтобы не выцветали на свету
LOOKS = {
    "garage": dict(fa="#dcb68c", fb="#c99c6f", seam="#6b4a35", kerb="#a8644a", rim="#839d55", soil="#94603f",
                   rock="#7d6a66", desk="#e2b276", grass=True),
    "startup": dict(fa="#c3dcf2", fb="#93c0e8", seam="#4c7fae", kerb="#f4f8fc", rim="#5da85c", soil="#a3683f",
                    rock="#77799a", desk="#f3f6fa", grass=True),
    "small": dict(fa="#f0c07e", fb="#d99a58", seam="#7d4d2b", kerb="#fbf1de", rim="#6aa350", soil="#8f5a3a",
                  rock="#85736a", desk="#fbf0dc", rug="#6fb08a", edge="#e9f3df", grass=True),
    "company": dict(fa="#d99a60", fb="#bd7c46", seam="#6a3f24", kerb="#e9eef6", rim="#4a9f6c", soil="#80563f",
                    rock="#66718f", desk="#f6efe3", rug="#5f8fe0", edge="#f5f8ff", grass=True),
    "corp": dict(fa="#a9b4e4", fb="#8f9bd6", seam="#474f8c", kerb="#e6e9fb", trim="#ffd166", rim="#4d5896",
                 soil="#3b4377",
                 rock="#5a5f8a", desk="#f4f5fb", rug="#8a63d8", edge="#ffd166"),
    "tech": dict(fa="#c2e9e4", fb="#84cfc9", seam="#19b8ad", kerb="#e4f7f4", trim="#4ff0df", rim="#256f7c",
                 soil="#174a57",
                 rock="#33506b", desk="#f4fdfc", glow=0.55),
    "top": dict(fa="#f3e6cc", fb="#e2c795", seam="#d59a2a", kerb="#f2bc42", rim="#ece0c8", soil="#d9a33a",
                rock="#7a6485", desk="#fff7e8", rug="#7a4fc4", edge="#f7c64f", glow=0.12),
}
FLAT = {"concrete": 0.05, "tiles": 0.03, "carpet": 0.02, "tech": 0.02, "marble": 0.03}     # разнобой цвета плиток
LAWN = 170                      # травинок на клетку бортика
FLOWERS = ("#ff7aa2", "#ffd34e", "#ffffff", "#b48cff", "#ff8a5c")
LEAVES = ("#58b65a", "#74cc5c", "#46a35a")
GOLD, WOOD, WATER = "#f5b93a", "#b5774a", "#6fd3f5"
# Материалы — отрицательное свечение; узор рисует шейдер (gl3d.SURFACE). WOOD_X и WOOD_Y — куда идут волокна.
WOOD_X, WOOD_Y, STONE, GLAZE, CARPET, GRASS, MARBLE, EARTH, LEAF, PANEL = (-float(i) for i in range(1, 11))
FLOORS = {"concrete": STONE, "tiles": GLAZE, "carpet": CARPET, "tech": PANEL, "marble": MARBLE}


def look(ti):
    return LOOKS[THEMES[ti]["name"]]


# ------------------------------------------------------------------ кирпичики
def _rgb(col):
    return lin(col) if isinstance(col, str) else col


_pack = struct.Struct("10f").pack                               # вершина -> байты, те же, что в array("f")


def grid(m, rows):
    """Лента четырёхугольников между рядами вершин; вершина — готовые 10 чисел.
    Вершина входит в шесть треугольников, поэтому в байты её переводим один раз."""
    rows, out = [[_pack(*v) for v in row] for row in rows], []
    for a, b in zip(rows, rows[1:]):
        for p, q, r, s in zip(a, a[1:], b[1:], b):
            out += p, q, r, p, r, s
    m.data.frombytes(b"".join(out))
    return m


def face(m, pts, col, out, glow=0.0):
    """Плоский многоугольник; нормаль смотрит в сторону out."""
    (ax, ay, az), (bx, by, bz), (cx, cy, cz) = pts[:3]
    ux, uy, uz, vx, vy, vz = bx - ax, by - ay, bz - az, cx - ax, cy - ay, cz - az
    n = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
    ln = math.hypot(*n) or 1.0
    if n[0] * out[0] + n[1] * out[1] + n[2] * out[2] < 0:
        ln = -ln
    tail = (n[0] / ln, n[1] / ln, n[2] / ln, *_rgb(col), glow)
    vs = [tuple(p) + tail for p in pts]
    for b, c in zip(vs[1:], vs[2:]):
        m.data.extend(vs[0] + b + c)
    return m


def contour(x0, y0, x1, y1, rad, seg=2):
    """Прямоугольник с круглыми углами: точки (x, y, нормаль x, нормаль y) по кругу."""
    out = []
    for i, (cx, cy) in enumerate(((x1 - rad, y1 - rad), (x0 + rad, y1 - rad), (x0 + rad, y0 + rad),
                                  (x1 - rad, y0 + rad))):
        for k in range(seg + 1):
            a = (i + k / seg) * math.pi / 2
            c, s = math.cos(a), math.sin(a)
            out.append((cx + rad * c, cy + rad * s, c, s))
    return out


def slab(m, x0, y0, z0, x1, y1, z1, col, rad=0.05, bev=0.02, seg=2, axis="z", glow=0.0):
    """Брусок со скруглёнными углами и мягкой кромкой; axis — куда смотрит его круглый торец."""
    if axis == "z":
        a0, b0, c0, a1, b1, c1 = x0, y0, z0, x1, y1, z1
    elif axis == "y":
        a0, b0, c0, a1, b1, c1 = x0, z0, y0, x1, z1, y1
    else:
        a0, b0, c0, a1, b1, c1 = y0, z0, x0, y1, z1, x1
    bev = min(bev, (c1 - c0) * 0.45)
    rad = min(max(rad, bev * 1.01), (a1 - a0) * 0.499, (b1 - b0) * 0.499)
    tail = (*_rgb(col), glow)
    ring = contour(a0, b0, a1, b1, rad, seg)
    ring.append(ring[0])
    k = 1 - math.sqrt(0.5)
    prof = [(0, c1 - bev, 1, 0), (bev * k, c1 - bev * k, 0.7071, 0.7071), (bev, c1, 0, 1)]
    if bev < 0.03:
        del prof[1]
    if axis == "z":
        prof.insert(0, (0, c0, 1, 0))
    else:
        prof = [(i, c0 + c1 - h, a, -b) for i, h, a, b in reversed(prof)] + prof

    def v(a, b, c, na, nb, nc):
        if axis == "z":
            return (a, b, c, na, nb, nc) + tail
        if axis == "y":
            return (a, c, b, na, nc, nb) + tail
        return (c, a, b, nc, na, nb) + tail
    rows = [[v(a - na * i, b - nb * i, h, na * p, nb * p, q) for a, b, na, nb in ring] for i, h, p, q in prof]
    grid(m, rows)
    ends = [(c1, 1.0)] if axis == "z" else [(c0, -1.0), (c1, 1.0)]
    for h, s in ends:                                   # торцы
        cap = [v(a - na * bev, b - nb * bev, h, 0.0, 0.0, s) for a, b, na, nb in ring]
        for p, q in zip(cap[1:], cap[2:-1]):
            m.data.extend(cap[0] + p + q)
    return m


def spin(m, center, profile, col, n=20, axis="z", glow=0.0):
    """Тело вращения: profile — точки (радиус, высота). Пологие изгибы сглажены, резкие остаются рёбрами."""
    seg = []
    for (r0, z0), (r1, z1) in zip(profile, profile[1:]):
        ln = math.hypot(r1 - r0, z1 - z0) or 1.0
        seg.append(((z1 - z0) / ln, (r0 - r1) / ln))

    def soft(a, b):
        if a[0] * b[0] + a[1] * b[1] < 0.6:
            return a
        x, y = a[0] + b[0], a[1] + b[1]
        ln = math.hypot(x, y)
        return x / ln, y / ln
    cx, cy, cz = center
    tail = (*_rgb(col), glow)
    ring = [(math.cos(i * math.tau / n), math.sin(i * math.tau / n)) for i in range(n + 1)]

    def row(r, z, nr, nz):
        if axis == "z":
            return [(cx + r * c, cy + r * s, cz + z, nr * c, nr * s, nz) + tail for c, s in ring]
        if axis == "y":
            return [(cx + r * c, cy + z, cz + r * s, nr * c, nz, nr * s) + tail for c, s in ring]
        return [(cx + z, cy + r * c, cz + r * s, nz, nr * c, nr * s) + tail for c, s in ring]
    for i, sn in enumerate(seg):
        n0 = soft(sn, seg[i - 1]) if i else sn
        n1 = soft(sn, seg[i + 1]) if i + 1 < len(seg) else sn
        grid(m, (row(*profile[i], *n0), row(*profile[i + 1], *n1)))
    return m


@functools.lru_cache(maxsize=None)
def _ball_rows(radii, e, n):
    """Сетка мягкой формы вокруг начала координат: одинаковых шаров, голов и туловищ много."""
    b, k = Blob((0.0, 0.0, 0.0), radii, e), max(6, n // 2)
    ring = [(math.cos(j * math.tau / n), math.sin(j * math.tau / n)) for j in range(n)]
    rows = []
    for i in range(k + 1):
        s, c = math.sin(math.pi * i / k), math.cos(math.pi * i / k)
        row = [b.at((s * x, s * y, c)) for x, y in ring]
        rows.append(row + row[:1])
    return rows


@functools.lru_cache(maxsize=None)
def _patch_rows(center, radii, e, az, el, ra, re, pe, off, inner, n, rings):
    b, dirs, rows = Blob(center, radii, e), [], []
    for j in range(n + 1):
        c, s = math.cos(j * math.tau / n), math.sin(j * math.tau / n)
        dirs.append((math.copysign(abs(c) ** (2 / pe), c), math.copysign(abs(s) ** (2 / pe), s)))
    for i in range(rings + 1):
        k = i / rings
        q, h = inner + (1 - inner) * k, off[0] + (off[1] - off[0]) * k * k
        rows.append([b.look(az + ra * q * c, el + re * q * s, h) for c, s in dirs])
    return rows


class Blob:
    """Мягкая форма между шаром (e = 2) и кубиком (e больше): головы, подушки, листва."""

    def __init__(self, center, radii, e=2.5):
        self.c, self.r, self.e = center, radii, e

    def at(self, d, off=0.0):
        """Точка поверхности в направлении d и нормаль в ней; off — приподнять над поверхностью."""
        e, (a, b, c), (x, y, z), (ox, oy, oz) = self.e, self.r, d, self.c
        k = (abs(x / a) ** e + abs(y / b) ** e + abs(z / c) ** e) ** (-1 / e)
        nx = math.copysign(abs(x * k / a) ** (e - 1) / a, x)
        ny = math.copysign(abs(y * k / b) ** (e - 1) / b, y)
        nz = math.copysign(abs(z * k / c) ** (e - 1) / c, z)
        ln = math.hypot(nx, ny, nz)
        nx, ny, nz = nx / ln, ny / ln, nz / ln
        return ox + x * k + nx * off, oy + y * k + ny * off, oz + z * k + nz * off, nx, ny, nz

    def look(self, az, el, off=0.0):
        """То же по углам: az — вбок от направления +y, el — вверх. Линия el = const идёт на одной высоте."""
        (a, b, _), e = self.r, self.e
        el = math.atan(math.tan(el) * b * (abs(math.sin(az) / a) ** e + abs(math.cos(az) / b) ** e) ** (1 / e))
        return self.at((math.sin(az) * math.cos(el), math.cos(az) * math.cos(el), math.sin(el)), off)

    def fill(self, m, col, n=18, glow=0.0, floor=None):
        tail, (cx, cy, cz) = (*_rgb(col), glow), self.c
        low = -math.inf if floor is None else floor     # подошва: ниже пола не опускается
        return grid(m, [[(x + cx, y + cy, max(low, z + cz), a, b, c) + tail for x, y, z, a, b, c in row]
                        for row in _ball_rows(self.r, self.e, n)])

    def patch(self, m, az, el, ra, re, col, e=2.6, off=(0.006, 0.006), inner=0.0, n=28, rings=5, glow=0.0):
        """Наклейка по форме поверхности: круглый прямоугольник ra × re радиан; off — высота в центре и у края."""
        tail = (*_rgb(col), glow)
        return grid(m, [[v + tail for v in row]
                        for row in _patch_rows(self.c, self.r, self.e, az, el, ra, re, e, off, inner, n, rings)])

    def band(self, m, w, a0, a1, col, off=0.012, n=14):
        """Полоса через макушку: a0 и a1 — от лба к затылку (радианы), w — ширина в долях радиуса."""
        tail, rows = (*_rgb(col), 0.0), []
        for i in range(n + 1):
            a = a0 + (a1 - a0) * i / n
            c, s = math.cos(a), math.sin(a)
            rows.append([self.at((x * w, c, s), h) + tail
                         for x, h in ((-1.15, 0.0), (-1, off), (0, off), (1, off), (1.15, 0.0))])
        return grid(m, rows)

    def stroke(self, m, pts, width, col, off=0.008, glow=0.0):
        """Линия по поверхности через точки (az, el), width — толщина в радианах."""
        tail = (*_rgb(col), glow)
        a, b = [], []
        for i, (x, y) in enumerate(pts):
            (px, py), (qx, qy) = pts[max(0, i - 1)], pts[min(len(pts) - 1, i + 1)]
            ln = math.hypot(qx - px, qy - py) * 2 / width
            dx, dy = (qy - py) / ln, (px - qx) / ln
            a.append(self.look(x + dx, y + dy, off) + tail)
            b.append(self.look(x - dx, y - dy, off) + tail)
        return grid(m, (a, b))


def ball(m, x, y, z, r, col, n=14, e=2.0, glow=0.0, floor=None):
    return Blob((x, y, z), r if isinstance(r, tuple) else (r, r, r), e).fill(m, col, n, glow, floor)


def tube(m, p, q, r, col, r1=None, n=8, glow=0.0):
    """Палка от точки p до точки q."""
    d = [q[i] - p[i] for i in range(3)]
    ln = math.hypot(*d)
    d = [v / ln for v in d]
    h = (0.0, 0.0, 1.0) if abs(d[2]) < 0.9 else (1.0, 0.0, 0.0)
    u = [d[1] * h[2] - d[2] * h[1], d[2] * h[0] - d[0] * h[2], d[0] * h[1] - d[1] * h[0]]
    lu = math.hypot(*u)
    u = [v / lu for v in u]
    w = [d[1] * u[2] - d[2] * u[1], d[2] * u[0] - d[0] * u[2], d[0] * u[1] - d[1] * u[0]]
    tail, r1 = (*_rgb(col), glow), r if r1 is None else r1
    rows = [[], []]
    for i in range(n + 1):
        c, s = math.cos(i * math.tau / n), math.sin(i * math.tau / n)
        nn = tuple(u[k] * c + w[k] * s for k in range(3))
        for row, o, rad in ((rows[0], p, r), (rows[1], q, r1)):
            row.append(tuple(o[k] + nn[k] * rad for k in range(3)) + nn + tail)
    return grid(m, rows)


def stamp(m, src, x, y, z=0.0, turn=0.0, s=1.0, col=None):
    """Копирует готовую модель src в m: сдвиг, поворот вокруг вертикали, размер, другой цвет."""
    d = array("f", src.data)
    n = len(d) // 10
    xs, ys = d[0::10], d[1::10]
    if turn:
        c, k = math.cos(turn), math.sin(turn)
        nx, ny = d[3::10], d[4::10]
        d[3::10] = array("f", [a * c - b * k for a, b in zip(nx, ny)])
        d[4::10] = array("f", [a * k + b * c for a, b in zip(nx, ny)])
        c, k = c * s, k * s
        d[0::10] = array("f", [a * c - b * k + x for a, b in zip(xs, ys)])
        d[1::10] = array("f", [a * k + b * c + y for a, b in zip(xs, ys)])
    else:
        d[0::10] = array("f", [a * s + x for a in xs])
        d[1::10] = array("f", [a * s + y for a in ys])
    if z or s != 1.0:
        d[2::10] = array("f", [a * s + z for a in d[2::10]])
    if col is not None:
        for i, v in enumerate(_rgb(col)):
            d[6 + i::10] = array("f", [v]) * n
    m.data.extend(d)
    return m


@functools.lru_cache(maxsize=None)
def proto(fn, *args):
    """Модель предмета, построенная один раз."""
    m = Mesh()
    fn(m, *args)
    return m


# ------------------------------------------------------------------ остров
def island(ti):
    """Остров: плитка на каждую клетку, бортик, каменное тело и декор. Не меняется, пока не сменится ранг."""
    th, lk = THEMES[ti], look(ti)
    rnd = random.Random(sum(map(ord, th["name"])))
    m = Mesh()
    _floor(m, th["floor"], lk, rnd)
    _body(m, lk, rnd)
    taken = [(SIGN_X - 0.9, GH + 0.2, SIGN_X + 0.9, GH + FRONT), (GW, 4.75, GW + RIGHT, 5.75)]
    for fn, x, y, turn, s, *args in DECOR[th["name"]]:
        src = proto(fn, *args)
        at = len(m.data)
        stamp(m, src, x, y, RIM_Z, turn, s)
        xs, ys = m.data[at::10], m.data[at + 1::10]
        taken.append((min(xs), min(ys), max(xs), max(ys)))
    if lk.get("grass"):
        brook(m, rnd)
        taken.append(BROOK)
        _meadow(m, rnd, taken, lk["rim"])
    return m


SIGN_X = 4.95                   # у вывески компании и киоска свои места: ничего другого там нет


def board(ti):
    """Щит с шестерёнкой, если он есть у этого ранга: (x, y, поворот, размер, цвет)."""
    return next(((x, y, turn, s, args[0]) for fn, x, y, turn, s, *args in DECOR[THEMES[ti]["name"]] if fn is sign), None)


def has_brook(ti):
    return bool(look(ti).get("grass"))


@functools.lru_cache(maxsize=None)
def moving(ti):
    """Что на острове движется: [(вид, x, y, поворот, размер, цвет)]; вид: flag или fountain."""
    return [("flag" if fn is flag else "fountain", x, y, turn, s, args[0]) for fn, x, y, turn, s, *args in
            DECOR[THEMES[ti]["name"]] if fn in (flag, fountain)]


LANES = ((-1.25, -0.28), (GH + 0.05, GH + FRONT + 0.10))      # где летают бабочки: дальний и ближний край, y от и до
SKY_STEP, SKY_X0 = 0.1, -1.5


@functools.lru_cache(maxsize=None)
def skyline(ti):
    """Высота предметов вдоль дальнего и ближнего края: два списка с шагом SKY_STEP, начиная с SKY_X0.
    Уже сглажена с запасом: кто летит выше неё, ни во что не врежется."""
    n = int((GW + 3) / SKY_STEP) + 1
    raw = [[RIM_Z] * n for _ in LANES]
    items = [(proto(fn, *args), x, y, turn, s) for fn, x, y, turn, s, *args in DECOR[THEMES[ti]["name"]]]
    for kind, x, y, turn, s, col in moving(ti):
        src = (flag_cloth, (col, 0)) if kind == "flag" else (fountain_water, (0,))
        items += [(proto(src[0], *src[1]), x, y, turn, s)]
        if kind == "flag":                              # полотнище в любой фазе
            items += [(proto(flag_cloth, col, i), x, y, turn, s) for i in range(4, FLAG_FRAMES, 4)]
    for src, x0, y0, turn, s in items:
        c, k, d = math.cos(turn) * s, math.sin(turn) * s, src.data
        for i in range(0, len(d), 30):                  # треугольник закрывает всю свою ширину
            xs = [d[i + q] * c - d[i + q + 1] * k + x0 for q in (0, 10, 20)]
            ys = [d[i + q] * k + d[i + q + 1] * c + y0 for q in (0, 10, 20)]
            z = max(d[i + 2], d[i + 12], d[i + 22]) * s + RIM_Z
            lo, hi = min(ys), max(ys)
            for lane, (a, b) in zip(raw, LANES):
                if lo < b and hi > a:
                    p, q = int((min(xs) - SKY_X0) / SKY_STEP), int((max(xs) - SKY_X0) / SKY_STEP) + 1
                    for j in range(max(0, p), min(n, q + 1)):
                        if z > lane[j]:
                            lane[j] = z
    out, near, wide = [], 3, 8                          # 0.3 клетки запаса и плавный подъём на 0.8
    for lane in raw:
        top = [max(lane[max(0, j - near - wide):j + near + wide + 1]) for j in range(n)]
        out.append([sum(top[max(0, j - wide):j + wide + 1]) / len(top[max(0, j - wide):j + wide + 1]) for j in range(n)])
    return out


def height_at(lane, x):
    """Высота линии skyline над точкой x."""
    k = max(0.0, min(len(lane) - 1.001, (x - SKY_X0) / SKY_STEP))
    i = int(k)
    return lane[i] + (lane[i + 1] - lane[i]) * (k - i)


def _tile(m, mat):
    slab(m, 0.016, 0.016, -0.12, 0.984, 0.984, 0, "#ffffff", 0.045, 0.022, glow=mat)


def _mat(m):
    """Клетка ковра: почти вплотную к соседней, между ними только шов."""
    slab(m, 0.005, 0.005, -0.10, 0.995, 0.995, 0.004, "#ffffff", 0.018, 0.012, 1, glow=CARPET)


def _plank(m, across):
    if across:
        slab(m, 0.0, 0.016, -0.12, 0.316, 0.984, 0, "#ffffff", 0.014, 0.011, 1, glow=WOOD_Y)
    else:
        slab(m, 0.016, 0.0, -0.12, 0.984, 0.316, 0, "#ffffff", 0.014, 0.011, 1, glow=WOOD_X)


def _floor(m, kind, lk, rnd):
    wood, rug = kind in ("wood", "parquet"), lk.get("rug")
    for y in range(GH):
        for x in range(GW):
            col = lk["fb"] if (x + y) % 2 else lk["fa"]
            soft = rug and 1 <= x < GW - 1 and 3 <= y <= 5
            if soft:                                    # ковёр: те же клетки, но мягкие и цветные
                col = lighten(rug, 0.16) if (x + y) % 2 == 0 else rug
            if wood and not soft:                       # три доски на клетку, в паркете через одну поперёк
                across = kind == "parquet" and (x + y) % 2 == 1
                for i in range(3):
                    a, c = 0.016 + i * 0.326, darken(col, rnd.uniform(0, 0.13))
                    stamp(m, proto(_plank, across), x + (a if across else 0), y + (0 if across else a), col=c)
            else:
                stamp(m, proto(_mat) if soft else proto(_tile, FLOORS.get(kind, STONE)), x, y,
                      col=darken(col, rnd.uniform(0, FLAT.get(kind, 0.02))))
    if rug:                                             # кайма ковра
        for x0, y0, x1, y1 in ((1, 3, GW - 1, 3.07), (1, 5.93, GW - 1, 6), (1, 3, 1.07, 6), (GW - 1.07, 3, GW - 1, 6)):
            slab(m, x0, y0, -0.05, x1, y1, 0.012, lk["edge"], 0.02, 0.008, 1, glow=CARPET)
    e = 0.05
    face(m, ((-e, -e, -0.09), (GW + e, -e, -0.09), (GW + e, GH + e, -0.09), (-e, GH + e, -0.09)), lk["seam"], (0, 0, 1),
         lk.get("glow", 0.0))
    k, h = 0.15, 0.09                                   # бордюр отделяет клетки от бортика
    for x0, y0, x1, y1 in ((-k, -k, GW + k, -0.015), (-k, GH + 0.015, GW + k, GH + k),
                           (-k, -0.015, -0.015, GH + 0.015), (GW + 0.015, -0.015, GW + k, GH + 0.015)):
        slab(m, x0, y0, -0.1, x1, y1, h, lk["kerb"], 0.03, 0.022, glow=STONE)


def _dense(step, seg=8):
    """Контур острова с точками не реже чем через step."""
    base, out = contour(*EDGE, CORNER, seg), []
    for p, q in zip(base, base[1:] + base[:1]):
        n = max(1, round(math.hypot(q[0] - p[0], q[1] - p[1]) / step))
        for i in range(n):
            k = i / n
            v = [p[j] + (q[j] - p[j]) * k for j in range(4)]
            ln = math.hypot(v[2], v[3])
            out.append((v[0], v[1], v[2] / ln, v[3] / ln))
    return out


def _body(m, lk, rnd):
    rim, soil, rock, grass = lk["rim"], lk["soil"], lk["rock"], lk.get("grass")
    hole = -0.10                                        # верх бортика — кольцо вокруг пола
    ring = _dense(0.6)
    bev, lip = (0.12, -0.26) if grass else (0.07, -0.22)
    top, mat = _rgb(rim), GRASS if grass else STONE
    rows = []
    for i, z, a, b in ((0, lip, 1, 0), (0, RIM_Z - bev, 1, 0), (bev * 0.293, RIM_Z - bev * 0.293, 0.707, 0.707),
                       (bev, RIM_Z, 0, 1)):
        rows.append([(x - nx * i, y - ny * i, z, nx * a, ny * a, float(b), *top, mat) for x, y, nx, ny in ring])
    rows.append([(min(max(x, hole), GW - hole), min(max(y, hole), GH - hole), RIM_Z, 0.0, 0.0, 1.0, *top, mat)
                 for x, y, _, _ in ring])
    for r in rows:
        r.append(r[0])
    grid(m, rows)
    if grass:                                           # трава свисает с края зубчиками
        edge = _dense(0.09)
        pts, deep = [], 0.1
        for i, v in enumerate(edge):
            if i % 4 == 0:
                deep = rnd.uniform(0.06, 0.30)
            pts.append((v, -0.34 - deep * math.sin((i % 4 + 0.5) / 4 * math.pi)))
        pts.append(pts[0])
        low = _rgb(darken(rim, 0.10))
        grid(m, [[(x, y, lip, nx, ny, 0.0, *top, GRASS) for (x, y, nx, ny), _ in pts],
                 [(x + nx * 0.012, y + ny * 0.012, z, nx, ny, 0.0, *low, GRASS) for (x, y, nx, ny), z in pts]])
        _strip(m, edge, lip, -0.80, 0.05, soil, EARTH)
    else:                                               # строгая окантовка с полосой
        edge = _dense(0.6)
        _strip(m, edge, lip, -0.34, 0.05, lk.get("trim", lk["kerb"]), 0.9 if lk.get("glow", 0) > 0.3 else 0.0)
        _strip(m, edge, -0.34, -0.80, 0.0, soil, EARTH)
    # камень: крупные грани, каждая своего оттенка
    ring = _dense(0.85, 3)
    n, levels = len(ring), []
    for j, (z, k) in enumerate(((-0.72, 0.998), *ROCK)):
        jit = 0.0 if j == 0 else 0.10 + 0.06 * j
        levels.append([(MID[0] + (x - MID[0]) * k + rnd.uniform(-jit, 0) * nx,
                        MID[1] + (y - MID[1]) * k + rnd.uniform(-jit, 0) * ny,
                        z + rnd.uniform(-1, 1) * jit * 0.5) for x, y, nx, ny in ring])
    for j, (a, b) in enumerate(zip(levels, levels[1:])):
        for i in range(n):
            p, q, r, s = a[i], a[(i + 1) % n], b[(i + 1) % n], b[i]
            out = (p[0] - MID[0], p[1] - MID[1], -3.0)
            base = mix(soil, rock, min(1.0, 0.45 + j * 0.4))
            if j == 2:                                  # светлая прослойка
                base = lighten(base, 0.13)
            for tri in (((p, q, r), (p, r, s)) if (i + j) % 2 else ((p, q, s), (q, r, s))):
                face(m, tri, lighten(base, rnd.uniform(0, 0.16)), out, EARTH)
    face(m, levels[-1], darken(rock, 0.2), (0, 0, -1))
    for _ in range(9):                                  # сосульки камня под островом
        a, k = rnd.uniform(0, math.tau), rnd.uniform(0.35, 0.72)
        x, y, r = MID[0] + math.cos(a) * 8 * k, MID[1] + math.sin(a) * 5.6 * k, rnd.uniform(0.35, 0.8)
        z = -1.55 - (0.75 - k)
        tip = (x, y, z - r * 1.3)
        pts = [(x + r * math.cos(i * math.tau / 6), y + r * math.sin(i * math.tau / 6), z) for i in range(7)]
        for p, q in zip(pts, pts[1:]):
            face(m, (p, q, tip), lighten(rock, rnd.uniform(0, 0.15)), (p[0] - x, p[1] - y, -0.3))
    _cliff(m, lk, rnd)


CHUNKS = ((1.6, 9.2, -2.05, 0.30), (12.9, 9.3, -1.95, 0.34), (14.1, 4.2, -2.15, 0.26), (-0.5, 5.6, -2.10, 0.24))     # осколки: x, y, z, размер


def _cliff(m, lk, rnd):
    """Обрыв вблизи: валуны, кристаллы или мох, плети зелени, а под краем парят осколки."""
    rock, soil, grass = lk["rock"], lk["soil"], lk.get("grass")
    edge = _dense(0.3)
    glow = "#ffd166" if lk is LOOKS["top"] else "#7dffe0" if lk is LOOKS["tech"] else "#a9b4ff"
    for i in range(34):
        x, y, nx, ny = rnd.choice(edge) if grass or i % 3 else edge[i * 47 % len(edge)]
        if y < MID[1] and rnd.random() < 0.6:           # сзади их почти не видно
            continue
        if grass and ny > 0.5 and abs(x - BROOK_X) < 0.8:
            continue                                    # здесь падает вода
        z = rnd.uniform(-0.98, -0.70)
        x, y = x - nx * 0.13, y - ny * 0.13
        if grass or i % 3:
            r = rnd.uniform(0.10, 0.20)
            ball(m, x, y, z, (r, r, r * 0.75), lighten(mix(soil, rock, 0.75), rnd.uniform(0, 0.18)), 7, 2.7, EARTH)
            if grass and i % 2:                         # мох сверху
                ball(m, x + nx * 0.01, y + ny * 0.01, z + r * 0.42, (r * 0.85, r * 0.85, r * 0.42), darken(lk["rim"], 0.05), 7, 2.4, LEAF)
        else:
            for k in range(5):                          # гроздь: длинный в середине, по бокам короче
                a, h = (k - 2) * 0.42, 0.42 - abs(k - 2) * 0.09
                p = (x - ny * a * 0.16, y + nx * a * 0.16, z)
                mid = (p[0] + (nx * 0.55 - ny * a * 0.6) * h, p[1] + (ny * 0.55 + nx * a * 0.6) * h, z - 0.55 * h)
                tip = (p[0] + (nx * 0.75 - ny * a * 0.9) * h, p[1] + (ny * 0.75 + nx * a * 0.9) * h, z - 0.85 * h)
                tube(m, p, mid, 0.050, darken(glow, 0.12), 0.042, 6, 0.40)
                tube(m, mid, tip, 0.042, glow, 0.003, 6, 0.55)
    if grass:
        for i in range(15):                             # плети свисают с края
            x, y, nx, ny = edge[(i * 37 + 11) % len(edge)]
            if y < 1 or ny > 0.5 and abs(x - BROOK_X) < 0.7:
                continue
            n = rnd.randint(4, 8)
            p = (x + nx * 0.03, y + ny * 0.03, -0.25)
            for k in range(n):
                q = (x + nx * 0.035 - ny * 0.05 * math.sin(k * 1.3 + i), y + ny * 0.035 + nx * 0.05 * math.sin(k * 1.3 + i), p[2] - 0.095)
                tube(m, p, q, 0.011, LEAVES[2], n=4)
                s = 1 if k % 2 else -1
                ball(m, q[0] - ny * 0.035 * s, q[1] + nx * 0.035 * s, q[2] + 0.02, (0.036, 0.036, 0.024), LEAVES[k % 3], 6)
                p = q
            if i % 3 == 0:
                ball(m, *p, 0.035, FLOWERS[i % len(FLOWERS)], 7)
    for x, y, z, r in CHUNKS:
        n = 7
        top = [(x + r * math.cos(k * math.tau / n) * rnd.uniform(0.8, 1.05), y + r * math.sin(k * math.tau / n) * rnd.uniform(0.8, 1.05), z)
               for k in range(n)]
        low = (x + 0.05, y, z - r * 1.35)
        face(m, top, lk["rim"], (0, 0, 1), GRASS if grass else STONE)
        for p, q in zip(top, top[1:] + top[:1]):
            a, b = [(v[0] + (v[0] - x) * 0.05, v[1] + (v[1] - y) * 0.05, z - r * 0.35) for v in (p, q)]
            out = (p[0] + q[0] - 2 * x, p[1] + q[1] - 2 * y, 0.0)
            face(m, (p, q, b, a), mix(soil, rock, 0.3), out, EARTH)
            face(m, (a, b, low), lighten(rock, rnd.uniform(0, 0.2)), (*out[:2], -0.3), EARTH)


def _strip(m, edge, z0, z1, inset, col, glow=0.0):
    tail = (*_rgb(col), glow)
    rows = [[(x - nx * inset, y - ny * inset, z, nx, ny, 0.0, *tail) for x, y, nx,
             ny in edge + edge[:1]] for z in (z0, z1)]
    grid(m, rows)


def _meadow(m, rnd, taken, rim):
    """Трава, цветы и камешки на свободных местах бортика."""
    lawn(m, rnd, rim)
    done = 0
    for _ in range(400):
        side = rnd.random()
        if side < 0.42:
            x, y = rnd.uniform(-0.6, GW + 0.5), rnd.uniform(-BACK + 0.25, -0.35)
        elif side < 0.68:
            x, y = rnd.uniform(-0.6, GW + 0.4), rnd.uniform(GH + 0.32, GH + FRONT - 0.2)
        elif side < 0.85:
            x, y = rnd.uniform(-LEFT + 0.25, -0.35), rnd.uniform(-0.4, GH + 0.2)
        else:
            x, y = rnd.uniform(GW + 0.32, GW + RIGHT - 0.2), rnd.uniform(-0.4, GH + 0.2)
        if any(a - 0.14 < x < c + 0.14 and b - 0.14 < y < d + 0.14 for a, b, c, d in taken):
            continue
        taken.append((x - 0.1, y - 0.1, x + 0.1, y + 0.1))
        fn = rnd.choices((tuft, flower, pebble), (6, 4, 1))[0]
        args = (rnd.choice(FLOWERS),) if fn is flower else ()
        stamp(m, proto(fn, *args), x, y, RIM_Z, rnd.uniform(0, 6), rnd.uniform(0.8, 1.2))
        done += 1
        if done == 60:
            break


def lawn(m, rnd, rim):
    """Стриженая трава: травинки по одному треугольнику, у земли темнее, к кончику светлее."""
    low, tones = _rgb(darken(rim, 0.22)), [_rgb(lighten(rim, k)) for k in (0.0, 0.10, 0.20, 0.30)]
    u, out = rnd.random, []
    k = 0.17                                            # до бордюра
    areas = ((-LEFT + 0.16, -BACK + 0.16, GW + RIGHT - 0.16, -k),
             (-LEFT + 0.16, GH + k, GW + RIGHT - 0.16, GH + FRONT - 0.13),
             (-LEFT + 0.13, -k, -k, GH + k), (GW + k, -k, GW + RIGHT - 0.13, GH + k))
    r = CORNER - 0.13
    corners = [(x, y) for x in (EDGE[0] + CORNER, EDGE[2] - CORNER) for y in (EDGE[1] + CORNER, EDGE[3] - CORNER)]
    for x0, y0, x1, y1 in areas:
        for _ in range(int((x1 - x0) * (y1 - y0) * LAWN)):
            x, y = x0 + (x1 - x0) * u(), y0 + (y1 - y0) * u()
            cx, cy = corners[(x > MID[0]) * 2 + (y > MID[1])]
            if (x - cx) * (cx - MID[0]) > 0 and (y - cy) * (cy - MID[1]) > 0 and math.hypot(x - cx, y - cy) > r:
                continue                                # за скруглённым углом острова
            if BROOK[0] < x < BROOK[2] and y > BROOK[1]:
                continue                                # здесь пруд
            thick = math.sin(x * 1.7 + 1) * math.sin(y * 2.3 + x * 0.6)     # островки травы повыше и посветлее
            a, h = u() * 6.283, 0.045 + 0.05 * u() + 0.03 * max(0.0, thick)
            tip = tones[min(3, max(0, int(1.6 + 1.6 * thick + u())))]
            dx, dy = math.cos(a) * 0.017, math.sin(a) * 0.017
            out += (x - dx, y - dy, RIM_Z, 0.0, 0.0, 1.0, *low, 0.0, x + dx, y + dy, RIM_Z, 0.0, 0.0, 1.0, *low, 0.0,
                    x + dy * 2 * u(), y - dx * 2 * u(), RIM_Z + h, 0.0, 0.0, 1.0, *tip, 0.0)
    m.data.extend(array("f", out))


# ------------------------------------------------------------------ декор: природа
def tuft(m):
    for i in range(5):
        a = i * 1.257
        x, y = math.cos(a) * 0.035, math.sin(a) * 0.035
        tube(m, (x, y, -0.01), (x * 2.8, y * 2.8, 0.13 + (i % 3) * 0.03), 0.022, LEAVES[i % 3], 0.002, 4)


def flower(m, col):
    eye = "#ffb02e" if col != "#ffd34e" else "#ff8a3c"
    for x, y, h in ((0, 0, 0.19), (0.09, 0.04, 0.13), (-0.05, 0.09, 0.15)):
        tube(m, (x, y, 0), (x, y, h), 0.010, LEAVES[2], n=4)
        for i in range(5):                              # лепестки — плоские, чуть приподняты к краю
            a = i * math.tau / 5
            pts = [(x + math.cos(a + d) * r, y + math.sin(a + d) * r, h + r * 0.25)
                   for d, r in ((-0.35, 0.02), (-0.50, 0.045), (0, 0.062), (0.50, 0.045), (0.35, 0.02))]
            face(m, pts, col if i % 2 else lighten(col, 0.12), (0, 0, 1))
        spin(m, (x, y, h), [(0.022, 0.004), (0.018, 0.02), (0, 0.026)], eye, 7)


def pebble(m):
    ball(m, 0, 0, 0.02, (0.10, 0.08, 0.06), "#a9adb8", 8, 2.4)
    ball(m, 0.11, 0.05, 0.01, (0.05, 0.05, 0.04), "#c1c5ce", 8, 2.4)


def leaves(m, blobs, n=14):
    for i, (x, y, z, r) in enumerate(blobs):
        ball(m, x, y, z, (r, r, r * 0.9), LEAVES[i % 3], n, 2.25, LEAF)


def tree(m):
    tube(m, (0, 0, -0.02), (0, 0, 0.55), 0.085, "#8d5f3f", 0.06, 10, WOOD_Y)
    leaves(m, ((0, 0, 0.92, 0.42), (0.24, 0.10, 0.70, 0.28), (-0.25, 0.04, 0.74, 0.27), (0.05, 0.02, 1.27, 0.26)), 18)


def pine(m):
    tube(m, (0, 0, -0.02), (0, 0, 0.3), 0.07, "#8d5f3f", n=8, glow=WOOD_Y)
    for i, (r, z) in enumerate(((0.40, 0.22), (0.32, 0.54), (0.23, 0.84))):
        spin(m, (0, 0, z), [(0, 0), (r * 0.92, 0), (r, 0.045), (0.05, 0.46), (0, 0.48)], LEAVES[(i + 2) % 3], 14, glow=LEAF)


def bush(m):
    leaves(m, ((0, 0, 0.17, 0.24), (0.22, 0.05, 0.12, 0.17), (-0.20, 0.06, 0.13, 0.18)))


def berry_bush(m, col):
    bush(m)
    for i in range(9):
        a, h = i * 2.4, 0.18 + (i % 3) * 0.08
        r = 0.235 * math.sqrt(max(0.1, 1 - ((h - 0.17) / 0.23) ** 2))
        ball(m, math.cos(a) * r, math.sin(a) * r, h, 0.032, col, 6)


def hedge(m, w):
    slab(m, -w / 2, -0.14, -0.02, w / 2, 0.14, 0.30, LEAVES[2], 0.12, 0.08, 3, glow=LEAF)
    for i in range(int(w * 7)):
        ball(m, -w / 2 + 0.08 + i / 7, 0.13 * (-1) ** i, 0.10 + (i * 7 % 5) * 0.035, 0.06,
             mix(LEAVES[2], LEAVES[1], 0.35), 6, glow=LEAF)
        ball(m, -w / 2 + 0.08 + i / 7, 0.07 * (-1) ** (i // 2), 0.29, 0.06, mix(LEAVES[2], LEAVES[1], 0.5), 6, glow=LEAF)


def topiary(m, pot):
    """Шарики на стволе в горшке."""
    _pot(m, pot, 0.22, 0.26)
    tube(m, (0, 0, 0.2), (0, 0, 0.9), 0.03, "#8d5f3f", n=8)
    leaves(m, ((0, 0, 0.56, 0.24), (0, 0, 0.98, 0.18)), 18)


def _pot(m, col, r, h):
    spin(m, (0, 0, 0), [(0, 0), (r * 0.72, 0), (r * 0.95, h - 0.06), (r * 1.08, h - 0.06), (r * 1.08, h), (r * 0.9, h),
                        (r * 0.88, h - 0.03)], col, 18)
    spin(m, (0, 0, h - 0.035), [(r * 0.9, 0), (0, 0.01)], "#5d4032", 18)


def palm(m, pot):
    """Комнатное растение с большими листьями."""
    _pot(m, pot, 0.22, 0.28)
    for i in range(9):
        a, k = i * 2.4, 0.55 + (i % 3) * 0.22
        c, s = math.cos(a), math.sin(a)
        mid, end = 0.17 * k + 0.05, 0.42 * k
        h0, h1 = 0.62 + (i % 3) * 0.14, 0.55 + (i % 3) * 0.16
        w = 0.075
        col = LEAVES[i % 3]
        for sg in (-1, 1):                              # лист сложен вдоль жилки
            p, q = (c * 0.03, s * 0.03, 0.26), (c * mid, s * mid, h0)
            e = (c * mid * 1.2 - s * w * sg, s * mid * 1.2 + c * w * sg, h0 - 0.03)
            t = (c * end, s * end, h1)
            face(m, (p, q, e), col, (0, 0, 1))
            face(m, (q, t, e), lighten(col, 0.08), (0, 0, 1))


def planter(m, w, col, flowers=True):
    slab(m, -w / 2, -0.15, 0, w / 2, 0.15, 0.17, col, 0.04, 0.02)
    slab(m, -w / 2 + 0.03, -0.12, 0.1, w / 2 - 0.03, 0.12, 0.175, "#5d4032", 0.03, 0.004)
    for i in range(max(2, int(w / 0.2))):
        x = -w / 2 + 0.13 + i * 0.2
        ball(m, x, 0.02 * (-1) ** i, 0.19, (0.12, 0.10, 0.08), LEAVES[i % 3], 10, glow=LEAF)
        if flowers:
            for dx, dy in ((0.03, 0.05), (-0.04, -0.02)):
                ball(m, x + dx, dy, 0.265, 0.038, FLOWERS[(i + (dx > 0)) % len(FLOWERS)], 7)


def fence(m, w):
    n = round(w / 0.24)
    for z in (0.10, 0.22):
        slab(m, -w / 2, -0.015, z, w / 2, 0.015, z + 0.045, "#fdf8ee", 0.005, 0.005, 1)
    for i in range(n):
        x = -w / 2 + (i + 0.5) * w / n
        slab(m, x - 0.045, -0.03, 0, x + 0.045, 0.03, 0.31, "#ffffff", 0.012, 0.012, 1)
        spin(m, (x, 0, 0.31), [(0.05, -0.01), (0, 0.05)], "#ffffff", 4)


# ------------------------------------------------------------------ декор: гараж
def crate(m):
    s, c = 0.25, "#cf9756"
    slab(m, -s + 0.02, -s + 0.02, 0.02, s - 0.02, s - 0.02, 2 * s - 0.02, darken(c, 0.12), 0.01, 0.01, 1)
    b, t = 0.075, 0.03
    for z in (0, 2 * s - b):                            # рама из досок
        for q in (-1, 1):
            y0, y1 = sorted((q * s, q * (s - t)))
            slab(m, -s, y0, z, s, y1, z + b, c, 0.01, 0.008, 1)
            slab(m, y0, -s, z, y1, s, z + b, c, 0.01, 0.008, 1)
    for x in (-1, 1):
        for y in (-1, 1):
            x0, x1 = sorted((x * s * 1.02, x * (s - b)))
            y0, y1 = sorted((y * s * 1.02, y * (s - b)))
            slab(m, x0, y0, 0, x1, y1, 2 * s, lighten(c, 0.12), 0.012, 0.01, 1)
    for i in range(3):
        slab(m, -s + 0.05, -s + 0.05 + i * 0.137, 2 * s - 0.03, s - 0.05, -s + 0.17 + i * 0.137, 2 * s - 0.006, c,
             0.01, 0.008, 1)


def crates(m):
    stamp(m, proto(crate), 0, 0, 0, 0.1)
    stamp(m, proto(crate), 0.60, 0.03, 0, -0.12)
    stamp(m, proto(crate), 0.27, 0, 0.5, 0.35, 0.9)


def barrel(m, col):
    spin(m, (0, 0, 0), [(0, 0), (0.21, 0), (0.235, 0.03), (0.25, 0.30), (0.235, 0.57), (0.21, 0.60), (0.19, 0.60),
                        (0.18, 0.575), (0, 0.575)], col, 22)
    for h in (0.17, 0.39):
        spin(m, (0, 0, h), [(0.245, -0.01), (0.268, 0), (0.268, 0.03), (0.245, 0.04)], lighten(col, 0.25), 22)
    spin(m, (0.09, 0.05, 0.575), [(0.035, 0), (0.035, 0.03), (0, 0.03)], STEEL, 10)


def tyre(m):
    """Шина без диска: тонкие боковины, а между ними пусто."""
    spin(m, (0, 0, 0), [(0.185, 0.022), (0.20, 0), (0.27, 0), (0.31, 0.045), (0.31, 0.115), (0.27, 0.16), (0.20, 0.16),
                        (0.185, 0.138)], "#3b404c", 24)
    spin(m, (0, 0, 0), [(0.185, 0.138), (0.20, 0.134), (0.265, 0.136), (0.287, 0.11), (0.287, 0.05), (0.265, 0.024),
                        (0.20, 0.026), (0.185, 0.022)], "#20242d", 24)         # изнанка
    for i in range(16):
        a = i * math.tau / 16
        ball(m, math.cos(a) * 0.30, math.sin(a) * 0.30, 0.08, (0.028, 0.028, 0.055), "#2c303a", 5, 4)


def tyres(m, n=3):
    for i in range(n):
        stamp(m, proto(tyre), (i % 2) * 0.03, (i % 3) * 0.02, i * 0.16)


def cone(m):
    slab(m, -0.15, -0.15, 0, 0.15, 0.15, 0.03, "#ff7a2f", 0.04, 0.012)
    for r0, z0, r1, z1, c in ((0.105, 0.03, 0.078, 0.14, "#ff7a2f"), (0.078, 0.14, 0.055, 0.23, "#ffffff"),
                              (0.055, 0.23, 0.026, 0.35, "#ff7a2f")):
        spin(m, (0, 0, 0), [(r0, z0), (r1, z1)], c, 16)
    ball(m, 0, 0, 0.35, (0.026, 0.026, 0.012), "#ff7a2f", 8)


def toolbox(m):
    slab(m, -0.22, -0.11, 0, 0.22, 0.11, 0.17, "#e5484d", 0.03, 0.015)
    slab(m, -0.23, -0.12, 0.17, 0.23, 0.12, 0.23, "#f2656a", 0.03, 0.025)
    slab(m, -0.05, 0.11, 0.13, 0.05, 0.13, 0.20, "#e8edf4", 0.01, 0.005, 1)
    for x in (-0.09, 0.09):
        tube(m, (x, 0, 0.22), (x, 0, 0.29), 0.014, INK_2, n=6)
    tube(m, (-0.10, 0, 0.29), (0.10, 0, 0.29), 0.02, INK_2, n=8)


def workbench(m):
    """Верстак и щит с инструментами."""
    slab(m, -0.85, -0.22, 0.42, 0.85, 0.22, 0.50, "#d99a58", 0.03, 0.02, glow=WOOD_X)
    for x in (-0.76, 0.76):
        for y in (-0.15, 0.15):
            slab(m, x - 0.045, y - 0.045, 0, x + 0.045, y + 0.045, 0.42, "#8a5c3a", 0.01, 0.01, 1)
    slab(m, -0.70, -0.17, 0.12, 0.70, 0.17, 0.16, "#b5774a", 0.02, 0.01)
    stamp(m, proto(toolbox), -0.35, 0, 0.16)
    slab(m, 0.1, -0.12, 0.16, 0.5, 0.12, 0.34, O.CARDBOARD, 0.01, 0.01)
    slab(m, -0.80, -0.26, 0.50, 0.80, -0.20, 1.28, "#3f7fb5", 0.04, 0.015, axis="y")
    y = -0.18
    tube(m, (-0.55, y, 0.78), (-0.55, y, 1.10), 0.022, "#f2c14e")                   # молоток
    slab(m, -0.65, y - 0.03, 1.08, -0.45, y + 0.03, 1.16, "#dfe5ee", 0.02, 0.01)
    tube(m, (-0.22, y, 0.80), (-0.22, y, 1.08), 0.022, "#dfe5ee")                   # ключ
    spin(m, (-0.22, y - 0.02, 1.12), [(0.035, 0), (0.075, 0), (0.075, 0.035), (0.035, 0.035)], "#dfe5ee", 12, axis="y")
    tube(m, (0.08, y, 0.80), (0.08, y, 0.95), 0.032, "#e5484d")                     # отвёртка
    tube(m, (0.08, y, 0.95), (0.08, y, 1.15), 0.012, "#dfe5ee")
    slab(m, 0.32, y - 0.01, 0.94, 0.66, y + 0.01, 1.08, "#dfe5ee", 0.02, 0.005, axis="y")   # пила
    slab(m, 0.55, y - 0.02, 0.86, 0.70, y + 0.02, 1.10, "#f2c14e", 0.04, 0.01, axis="y")
    slab(m, 0.42, -0.10, 0.50, 0.62, 0.08, 0.60, "#4c566a", 0.02, 0.015)            # тиски
    slab(m, 0.45, 0.02, 0.60, 0.59, 0.10, 0.68, "#5d6880", 0.02, 0.015)
    spin(m, (-0.2, 0.05, 0.50), [(0, 0), (0.06, 0), (0.06, 0.13), (0, 0.13)], "#8fd14f", 14)


def garage_door(m):
    """Ворота гаража, приоткрытые снизу."""
    w = 1.35
    slab(m, -w, -0.10, 0, -w + 0.22, 0.10, 1.42, "#c86f52", 0.03, 0.02)
    slab(m, w - 0.22, -0.10, 0, w, 0.10, 1.42, "#c86f52", 0.03, 0.02)
    slab(m, -w - 0.06, -0.14, 1.36, w + 0.06, 0.14, 1.62, "#e08a68", 0.05, 0.03)
    slab(m, -w + 0.2, -0.05, 0, w - 0.2, -0.03, 1.4, "#33394a", 0.01, 0.005, 1, "y")
    for i in range(6):
        z = 0.24 + i * 0.19
        slab(m, -w + 0.22, -0.03, z, w - 0.22, 0.05, z + 0.18, "#f2ede2" if i % 2 else "#e4ddcd", 0.02, 0.02, 1)
    for i in range(3):
        slab(m, -0.55 + i * 0.4, 0.045, 1.03, -0.25 + i * 0.4, 0.06, 1.15, "#8fd6f7", 0.02, 0.005, axis="y", glow=0.25)
    slab(m, -0.12, 0.05, 0.29, 0.12, 0.08, 0.33, INK_2, 0.01, 0.01, 1)
    slab(m, -0.32, 0.13, 1.41, 0.32, 0.17, 1.57, "#ffd34e", 0.05, 0.01, axis="y")
    for i in range(3):
        ball(m, -0.16 + i * 0.16, 0.17, 1.49, (0.04, 0.012, 0.04), INK_2, 8)


def car(m, col):
    """Пикап: кабина, кузов с коробкой, круглые фары."""
    slab(m, -0.98, -0.40, 0.16, 0.98, 0.40, 0.30, darken(col, 0.35), 0.10, 0.03)
    slab(m, -1.0, -0.42, 0.24, 1.0, 0.42, 0.47, col, 0.15, 0.07, 3)
    slab(m, -0.22, -0.38, 0.45, 0.48, 0.38, 0.84, col, 0.14, 0.10, 3)
    for y in (-1, 1):
        y0, y1 = sorted((y * 0.375, y * 0.392))
        slab(m, -0.14, y0, 0.52, 0.10, y1, 0.74, "#bfe9ff", 0.04, 0.005, axis="y")
        slab(m, 0.15, y0, 0.52, 0.40, y1, 0.74, "#bfe9ff", 0.04, 0.005, axis="y")
        for x in (-0.60, 0.62):
            y0, y1 = sorted((y * 0.30, y * 0.46))
            spin(m, (x, 0, 0.17), [(0, y0), (0.15, y0), (0.175, y0 + 0.03), (0.175, y1 - 0.03), (0.15, y1), (0, y1)],
                 "#333947", 20, "y")
            y0, y1 = sorted((y * 0.45, y * 0.475))
            spin(m, (x, 0, 0.17), [(0, y0), (0.09, y0), (0.09, y1), (0, y1)], "#e8edf4", 16, "y")
        ball(m, 0.985, y * 0.27, 0.38, (0.03, 0.065, 0.065), "#fff0b8", 12, glow=0.6)
        ball(m, -0.99, y * 0.30, 0.38, (0.02, 0.05, 0.05), "#ff5d5d", 10, glow=0.4)
        slab(m, -0.98, min(y * 0.42, y * 0.36), 0.45, -0.25, max(y * 0.42, y * 0.36), 0.56, col, 0.02, 0.02)
    slab(m, -1.0, -0.42, 0.45, -0.94, 0.42, 0.56, col, 0.02, 0.02)                              # задний борт
    slab(m, -1.012, -0.09, 0.485, -0.998, 0.09, 0.515, "#e8edf4", 0.008, 0.004, 1)
    slab(m, 0.47, -0.31, 0.53, 0.49, 0.31, 0.75, "#bfe9ff", 0.04, 0.005, axis="x")
    slab(m, 0.98, -0.40, 0.20, 1.04, 0.40, 0.28, "#e8edf4", 0.02, 0.02)
    slab(m, -0.96, -0.34, 0.44, -0.26, 0.34, 0.475, INK_2, 0.02, 0.005)
    stamp(m, proto(crate), -0.62, -0.05, 0.47, 0.2, 0.72)


# ------------------------------------------------------------------ декор: мебель
def beanbag(m, col):
    ball(m, 0, 0.02, 0.14, (0.31, 0.29, 0.17), col, 20, 2.3, floor=0)
    ball(m, 0, -0.13, 0.29, (0.23, 0.15, 0.20), lighten(col, 0.08), 18, 2.2)
    ball(m, 0, -0.16, 0.49, (0.035, 0.03, 0.03), darken(col, 0.2), 8)


def whiteboard(m):
    for x in (-0.55, 0.55):
        tube(m, (x, 0, 0), (x, 0, 1.25), 0.025, STEEL)
        slab(m, x - 0.03, -0.18, 0, x + 0.03, 0.18, 0.04, STEEL, 0.02, 0.01)
    slab(m, -0.68, -0.035, 0.42, 0.68, 0.035, 1.30, "#c9d3e0", 0.05, 0.015, axis="y")
    slab(m, -0.64, 0.03, 0.46, 0.64, 0.042, 1.26, "#ffffff", 0.03, 0.004, axis="y")
    y = 0.045
    for i, c in enumerate(("#ffd34e", "#ff8fb0", "#7fe0a4", "#8fc8ff", "#ffd34e", "#ff8fb0")):       # стикеры
        x, z = -0.55 + (i % 3) * 0.18, 1.02 - (i // 3) * 0.18
        slab(m, x, y - 0.005, z, x + 0.14, y + 0.004, z + 0.14, c, 0.01, 0.003, 1, "y")
    for i, h in enumerate((0.12, 0.2, 0.17, 0.32)):                                                  # график
        slab(m, 0.08 + i * 0.12, y - 0.005, 0.62, 0.16 + i * 0.12, y + 0.004, 0.62 + h, T.ACCENT, 0.01, 0.003, 1, "y")
    for i, w in enumerate((0.42, 0.3)):
        slab(m, -0.55, y - 0.005, 0.68 - i * 0.09, -0.55 + w, y + 0.003, 0.71 - i * 0.09, "#4c5b75", 0.01, 0.003, 1,
             "y")
    slab(m, -0.3, 0.03, 0.40, 0.3, 0.10, 0.43, STEEL, 0.01, 0.01, 1)


def pingpong(m):
    for x in (-0.55, 0.55):
        for y in (-0.22, 0.22):
            tube(m, (x, y, 0), (x, y, 0.36), 0.025, INK_2)
    slab(m, -0.72, -0.36, 0.35, 0.72, 0.36, 0.40, "#2f7fd0", 0.03, 0.012)
    slab(m, -0.70, -0.012, 0.40, 0.70, 0.012, 0.404, "#ffffff", 0.004, 0.002, 1)
    slab(m, -0.012, -0.38, 0.40, 0.012, 0.38, 0.50, "#f4f8ff", 0.004, 0.004, 1)
    for x, y, c in ((-0.45, 0.16, "#e5484d"), (0.42, -0.14, "#3a4353")):
        spin(m, (x, y, 0.40), [(0, 0), (0.085, 0), (0.085, 0.018), (0, 0.018)], c, 16)
        slab(m, x + 0.07, y - 0.018, 0.40, x + 0.17, y + 0.018, 0.42, WOOD, 0.01, 0.005, 1)
    ball(m, 0.15, 0.14, 0.43, 0.026, "#ffffff", 8)


def garland(m, w):
    """Гирлянда лампочек на двух столбах."""
    for x in (-w / 2, w / 2):
        tube(m, (x, 0, 0), (x, 0, 1.45), 0.035, "#8d5f3f", n=8)
        ball(m, x, 0, 1.47, 0.055, "#8d5f3f", 8)
    n = round(w * 3)
    pts = [(-w / 2 + w * i / n, 0, 1.40 - 1.2 * (i / n) * (1 - i / n)) for i in range(n + 1)]
    for p, q in zip(pts, pts[1:]):
        tube(m, p, q, 0.009, INK_2, n=4)
    for i, (x, _, z) in enumerate(pts[1:-1]):
        ball(m, x, 0, z - 0.06, (0.042, 0.042, 0.055), ("#ffe08a", "#ff9db5", "#9be7ff", "#b7f29b")[i % 4], 8, glow=0.8)


def sofa(m, col, w=1.2):
    h = w / 2
    slab(m, -h, -0.26, 0.05, h, 0.26, 0.22, darken(col, 0.12), 0.08, 0.03)
    slab(m, -h, -0.30, 0.10, h, -0.12, 0.58, col, 0.09, 0.07, 3)
    for x in (-1, 1):
        x0, x1 = sorted((x * h * 1.04, x * (h - 0.16)))
        slab(m, x0, -0.28, 0.05, x1, 0.28, 0.40, col, 0.08, 0.06, 3)
    n = max(1, round(w / 0.55))
    cw = (w - 0.34) / n
    for i in range(n):
        x = -h + 0.17 + i * cw
        slab(m, x + 0.01, -0.14, 0.2, x + cw - 0.01, 0.27, 0.31, lighten(col, 0.12), 0.07, 0.045, 3)
    ball(m, -h + 0.28, -0.06, 0.42, (0.13, 0.06, 0.12), "#ffd98a", 12, 3)
    for x in (-h + 0.08, h - 0.08):
        for y in (-0.2, 0.2):
            tube(m, (x, y, 0), (x, y, 0.06), 0.03, "#7a4d30", n=6)


def table(m, col):
    spin(m, (0, 0, 0), [(0, 0), (0.16, 0), (0.16, 0.025), (0.035, 0.05), (0.035, 0.24)], STEEL, 18)
    spin(m, (0, 0, 0.23), [(0, 0), (0.27, 0), (0.285, 0.015), (0.285, 0.035), (0.27, 0.05), (0, 0.05)], col, 26)
    slab(m, -0.16, -0.06, 0.28, 0.02, 0.08, 0.30, "#ff8a5c", 0.01, 0.005, 1)
    spin(m, (0.12, 0.05, 0.28), [(0, 0), (0.035, 0), (0.045, 0.08), (0.035, 0.08), (0.03, 0.06), (0, 0.06)],
         "#ffffff", 12)


def bookshelf(m, col, w=1.0):
    h, z1 = w / 2, 1.24
    slab(m, -h, -0.17, 0, h, -0.13, z1, darken(col, 0.2), 0.02, 0.01, axis="y", glow=WOOD_Y)
    for x in (-h, h - 0.05):
        slab(m, x, -0.17, 0, x + 0.05, 0.16, z1, col, 0.01, 0.01, 1, glow=WOOD_Y)
    rnd = random.Random(int(w * 100))
    pal = ("#e5686d", "#5fa8e8", "#ffd05a", "#6fc48a", "#a983e0", "#f5f0e6", "#ff9a5c")
    for i in range(4):
        z = 0.03 + i * 0.38
        slab(m, -h, -0.17, z, h, 0.16, z + 0.045, col, 0.01, 0.01, 1, glow=WOOD_X)
        x = -h + 0.08
        while i < 3 and x < h - 0.14:
            bw = rnd.uniform(0.045, 0.08)
            if rnd.random() < 0.12:
                x += 0.10
                continue
            slab(m, x, -0.12, z + 0.045, x + bw - 0.006, 0.09 + rnd.uniform(0, 0.04), z + rnd.uniform(0.24, 0.33),
                 rnd.choice(pal), 0.008, 0.008, 1)
            x += bw
    spin(m, (h * 0.5, 0, z1 - 0.03), [(0, 0), (0.07, 0), (0.09, 0.12), (0, 0.12)], "#ff9a5c", 12)
    leaves(m, ((h * 0.5, 0, z1 + 0.17, 0.12), (h * 0.5 + 0.09, 0.02, z1 + 0.12, 0.08)), 10)
    ball(m, -h * 0.5, 0, z1 + 0.10, 0.09, "#6fb7f0", 14)
    spin(m, (-h * 0.5, 0, z1 - 0.03), [(0.06, 0.03), (0.06, 0.05), (0.02, 0.06)], GOLD, 12)


def cabinet(m, col):
    slab(m, -0.20, -0.20, 0, 0.20, 0.18, 0.80, col, 0.03, 0.02)
    for i in range(3):
        z = 0.05 + i * 0.25
        slab(m, -0.175, 0.17, z, 0.175, 0.205, z + 0.22, lighten(col, 0.16), 0.02, 0.01, axis="y")
        slab(m, -0.06, 0.20, z + 0.13, 0.06, 0.225, z + 0.155, "#ffffff", 0.008, 0.008, 1)
    for i in range(3):
        slab(m, -0.13, -0.11, 0.80 + i * 0.03, 0.12 - i * 0.02, 0.08, 0.827 + i * 0.03, (PAPER, "#8fc8ff", PAPER)[i],
             0.01, 0.005, 1)


def cooler(m):
    slab(m, -0.16, -0.15, 0, 0.16, 0.15, 0.62, "#f3f7fb", 0.04, 0.025)
    slab(m, -0.10, 0.14, 0.30, 0.10, 0.165, 0.50, INK_2, 0.02, 0.008, axis="y")
    for x, c in ((-0.045, "#4ea3ff"), (0.045, "#ff6b6b")):
        slab(m, x - 0.02, 0.15, 0.43, x + 0.02, 0.20, 0.47, c, 0.01, 0.01, 1)
    spin(m, (0, 0, 0.62), [(0.07, 0), (0.07, 0.03), (0.14, 0.08), (0.14, 0.20), (0.13, 0.22), (0.14, 0.24),
                           (0.14, 0.34),
                           (0.10, 0.39), (0, 0.40)], "#8fdcff", 18, glow=0.2)


def bench(m, col=WOOD):
    for x in (-0.36, 0.36):
        slab(m, x - 0.03, -0.13, 0, x + 0.03, 0.15, 0.20, INK_2, 0.01, 0.01, 1)
        slab(m, x - 0.03, -0.16, 0, x + 0.03, -0.12, 0.46, INK_2, 0.01, 0.01, 1)
    for i in range(3):
        slab(m, -0.48, -0.10 + i * 0.09, 0.20, 0.48, -0.02 + i * 0.09, 0.235, col, 0.012, 0.01, 1)
    for i in range(2):
        slab(m, -0.48, -0.125, 0.29 + i * 0.10, 0.48, -0.095, 0.37 + i * 0.10, col, 0.012, 0.01, 1)


def street_lamp(m, col=INK_2):
    spin(m, (0, 0, 0), [(0, 0), (0.12, 0), (0.12, 0.05), (0.07, 0.08), (0.05, 0.18), (0.028, 0.22), (0.028, 1.18),
                        (0.07, 1.22),
                        (0.07, 1.25), (0, 1.25)], col, 14)
    ball(m, 0, 0, 1.37, 0.135, "#fff0c2", 16, glow=0.85)
    spin(m, (0, 0, 1.47), [(0.11, 0), (0.05, 0.06), (0, 0.09)], col, 14)


def sign(m, col):
    """Щит с шестерёнкой: знак фирмы."""
    for x in (-0.42, 0.42):
        slab(m, x - 0.05, -0.05, 0, x + 0.05, 0.05, 0.62, "#e9eef6", 0.02, 0.01)
    slab(m, -0.75, -0.06, 0.46, 0.75, 0.06, 1.14, col, 0.12, 0.03, 4, "y")
    slab(m, -0.69, 0.05, 0.52, 0.69, 0.068, 1.08, darken(col, 0.22), 0.09, 0.008, 4, "y")
    spin(m, (-0.40, 0.06, 0.80), [(0.075, 0), (0.15, 0), (0.15, 0.03), (0.075, 0.03)], "#ffffff", 20, "y")
    for i in range(8):
        a = i * math.tau / 8
        ball(m, -0.40 + math.cos(a) * 0.16, 0.075, 0.80 + math.sin(a) * 0.16, (0.036, 0.016, 0.036), "#ffffff", 6, 4)


def flag(m, col):
    """Древко; полотнище рисуется отдельно, см. flag_cloth."""
    spin(m, (0, 0, 0), [(0, 0), (0.13, 0), (0.13, 0.05), (0.025, 0.07), (0.025, 1.6), (0, 1.6)], "#e9eef6", 12)
    ball(m, 0, 0, 1.63, 0.05, GOLD, 10)


BOARD = (-0.17, 0.60, 0.80, 0.40)                       # где на щите с шестерёнкой название компании: x, z, ширина, высота
FLAG_FRAMES, WATER_FRAMES = 24, 16      # кадров в круге: полотнище и вода


def flag_cloth(m, col, i):
    """Полотнище в кадре i: волна бежит от древка и растёт к краю."""
    tail, rows, ph = (*_rgb(col), 0.0), [[], [], []], i * math.tau / FLAG_FRAMES
    for k in range(15):
        u = k / 14
        a, w = 0.085 * u ** 0.7, u * 7.0 - ph
        x, y = 0.02 + u * 0.68, a * math.sin(w)
        slope = 0.085 * 7.0 / 0.68 * u ** 0.7 * math.cos(w)
        ln = math.hypot(slope, 1)
        for row, z in zip(rows, (1.54, 1.32, 1.10)):
            row.append((x, y, z - u * 0.05 + 0.02 * math.sin(w * 0.5 + 1) * u * math.cos(ph), -slope / ln, 1 / ln, 0.0) + tail)
    grid(m, rows)


def fountain(m, stone, trim):
    spin(m, (0, 0, 0), [(0, 0), (0.50, 0), (0.52, 0.03), (0.52, 0.18), (0.55, 0.20), (0.55, 0.25), (0.45, 0.25),
                        (0.45, 0.14)],
         stone, 32)
    spin(m, (0, 0, 0.17), [(0.46, 0), (0, 0.001)], WATER, 32, glow=0.25)
    spin(m, (0, 0, 0.12), [(0.10, 0), (0.06, 0.12), (0.06, 0.32), (0.10, 0.36), (0.25, 0.44), (0.26, 0.48),
                           (0.21, 0.48)], stone, 24)
    spin(m, (0, 0, 0.58), [(0.22, 0), (0, 0.001)], WATER, 24, glow=0.25)
    spin(m, (0, 0, 0.58), [(0.05, 0), (0.03, 0.14), (0.06, 0.18), (0, 0.24)], trim, 14)


def fountain_water(m, i):
    """Вода фонтана в кадре i: струи из капель, всплеск наверху и круги в чаше."""
    f = i / WATER_FRAMES
    light, foam = "#bff0ff", "#f4fdff"

    def jet(u):                                         # от края верхней чаши до воды внизу
        return 0.235 + 0.16 * u, 0.60 + 0.16 * u - 0.585 * u * u
    for k in range(8):
        a = k * math.tau / 8
        c, s = math.cos(a), math.sin(a)
        pts = [(c * r, s * r, z) for r, z in (jet(q / 6) for q in range(7))]
        for p, q in zip(pts, pts[1:]):
            tube(m, p, q, 0.0085, light, n=5, glow=0.4)
        for j in range(4):
            u = (j + (f + k * 0.13) % 1) / 4
            r, z = jet(u)
            ball(m, c * r, s * r, z, (0.017, 0.017, 0.030), foam, 6, glow=0.5)
    for k in range(6):                                  # фонтанчик на макушке
        u, a = (f + k / 6) % 1, k * 2.4
        ball(m, math.cos(a) * 0.17 * u, math.sin(a) * 0.17 * u, 0.80 + 0.72 * u - 0.92 * u * u, 0.021 * (1 - 0.4 * u), foam, 6,
             glow=0.5)
    for k in range(2):                                  # круги по воде
        u = (f + k / 2) % 1
        r = 0.30 + 0.15 * u
        spin(m, (0, 0, 0.174), [(r, 0), (r - 0.018 * (1 - u) - 0.002, 0.004)], foam, 28, glow=0.4)


# ------------------------------------------------------------------ ручей с водопадом
BROOK_X = 8.65                  # на травяных островах он течёт с переднего края здесь
BROOK = (BROOK_X - 0.52, GH + 0.27, BROOK_X + 0.52, GH + FRONT)         # сколько места занимает на бортике
FALL_Z = -1.62                  # докуда падает вода


def brook(m, rnd):
    """Прудик на бортике: берег из камней, кувшинки. Сама вода — в brook_water."""
    x0, y0, x1, y1 = BROOK
    for i in range(22):
        a = math.pi * (0.92 + 1.16 * i / 21)
        x, y = BROOK_X + math.cos(a) * 0.47, y0 + 0.24 + math.sin(a) * 0.21
        r = rnd.uniform(0.045, 0.075)
        ball(m, x, y, RIM_Z + 0.01, (r, r * 0.85, r * 0.75), rnd.choice(("#a9adb8", "#c1c5ce", "#8f949f")), 7, 2.5)
    for s in (-1, 1):                                   # камни у самого слива
        for y, r in ((y1 - 0.20, 0.075), (y1 - 0.07, 0.095)):
            ball(m, BROOK_X + s * (0.33 + r * 0.4), y, RIM_Z, (r, r, r * 0.9), "#9a9fab" if r < 0.09 else "#b4b8c2", 8, 2.6)
    for x, y, r in ((-0.27, 0.20, 0.062), (0.29, 0.25, 0.05)):
        spin(m, (BROOK_X + x, y0 + y, RIM_Z + 0.022), [(r, 0), (0, 0.004)], LEAVES[1], 12)
    ball(m, BROOK_X - 0.27, y0 + 0.20, RIM_Z + 0.04, 0.022, "#ff9dbb", 7)
    for i in range(7):                                  # камыш
        x, y, h = BROOK_X + 0.40 + (i % 3) * 0.03, y0 + 0.06 + i * 0.022, 0.20 + (i * 5 % 4) * 0.04
        tube(m, (x, y, RIM_Z), (x + 0.02 * (i % 3 - 1), y, RIM_Z + h), 0.008, LEAVES[2], 0.004, 4)
        if i % 3 == 0:
            tube(m, (x, y, RIM_Z + h - 0.06), (x, y, RIM_Z + h), 0.016, "#8a5a36", n=6)


def _brook_path():
    y0, y1 = BROOK[1] + 0.05, BROOK[3]
    pts = [(y0, 0.0), (y1 - 0.10, 0.0), (y1 - 0.01, -0.006), (y1 + 0.045, -0.05), (y1 + 0.08, -0.14)]
    pts += [(y1 + 0.095 + 0.012 * i, -0.14 + (FALL_Z + 0.14) * i / 9) for i in range(1, 10)]
    return pts


def brook_water(m, i):
    """Вода в кадре i: светлые полосы бегут по течению и вниз."""
    f, path = i / WATER_FRAMES, _brook_path()
    z0 = RIM_Z + 0.016
    pond = _rgb("#3fa9de")
    ring = [(BROOK_X + 0.46 * math.cos(k * math.tau / 26), BROOK[1] + 0.24 + 0.20 * math.sin(k * math.tau / 26)) for k in range(27)]
    grid(m, ([(x, y, z0, 0.0, 0.0, 1.0, *pond, 0.18) for x, y in ring], [(BROOK_X, BROOK[1] + 0.24, z0, 0.0, 0.0, 1.0, *pond, 0.18)] * 27))
    for k in range(2):                                  # круги
        u = (f + k / 2) % 1
        spin(m, (BROOK_X - 0.05, BROOK[1] + 0.21, z0 + 0.002), [(0.05 + 0.11 * u, 0), (0.045 + 0.11 * u - 0.012 * (1 - u), 0.002)],
             "#c9f1ff", 18, glow=0.3)
    # полотно воды: мелкая сетка, цвет каждой вершины — бегущая волна
    far, rows = [0.0], []
    for (a, b), (c, d) in zip(path, path[1:]):
        far.append(far[-1] + math.hypot(c - a, d - b))
    n, cols, blue, foam = 30, 20, _rgb("#4ab4e6"), _rgb("#f2fcff")
    for r in range(n + 1):
        s = far[-1] * r / n
        k = max(j for j in range(len(far)) if far[j] <= s + 1e-9)
        k = min(k, len(path) - 2)
        q = (s - far[k]) / (far[k + 1] - far[k])
        (a, b), (c, d) = path[k], path[k + 1]
        y, z, ln = a + (c - a) * q, b + (d - b) * q, math.hypot(c - a, d - b)
        ny, nz = (b - d) / ln, (c - a) / ln
        half, row = 0.29 + 0.05 * s / far[-1], []
        for j in range(cols + 1):
            v = j / cols * 2 - 1
            w = math.sin(math.tau * (s * 0.95 - f + 0.45 * math.sin(j * 2.3))) * 0.5 + 0.5
            w = w ** 3 * (0.75 if j % 3 else 0.35) + 0.55 * max(0.0, abs(v) - 0.72) + 0.5 * max(0.0, s / far[-1] - 0.8) * 5 * 0.6
            w = min(1.0, w)
            row.append((BROOK_X + v * half, y + 0.02 * math.cos(v * 9), z0 + 0.004 + z, 0.0, ny, nz,
                        *(p + (o - p) * w for p, o in zip(blue, foam)), 0.12 + 0.25 * w))
        rows.append(row)
    grid(m, rows)
    y1 = path[-1][0]
    for k in range(20):                                 # внизу полотно рвётся на капли
        u = (f + k * 0.618) % 1
        x = BROOK_X + 0.33 * math.sin(k * 2.7)
        ball(m, x, y1 + 0.02 * math.sin(k), FALL_Z + 0.10 - 0.62 * u * (0.5 + 0.5 * u), (0.034 * (1 - 0.7 * u), 0.026, 0.075 * (1 - 0.6 * u)),
             "#d8f5ff", 6, glow=0.35)
    for k in range(7):                                  # пена на перегибе
        u = (f + k * 0.37) % 1
        ball(m, BROOK_X - 0.24 + k * 0.08, BROOK[3] - 0.02 + 0.05 * u, RIM_Z + 0.02 - 0.05 * u * u, 0.022 + 0.014 * math.sin(math.pi * u), "#ffffff", 6,
             glow=0.4)


# ------------------------------------------------------------------ декор: техника
def rack(m, col):
    slab(m, -0.24, -0.24, 0, 0.24, 0.24, 1.22, "#2f3850", 0.03, 0.025)
    slab(m, -0.20, 0.23, 0.05, 0.20, 0.25, 1.17, "#1d2438", 0.02, 0.006, axis="y")
    for i in range(6):
        z = 0.08 + i * 0.18
        slab(m, -0.18, 0.24, z, 0.18, 0.265, z + 0.14, "#46526f", 0.012, 0.008, 1, "y")
        slab(m, -0.15, 0.26, z + 0.055, 0.02 + (i * 5 % 3) * 0.03, 0.272, z + 0.085, col, 0.004, 0.003, 1, "y",
             glow=0.9)
        ball(m, 0.13, 0.267, z + 0.07, (0.018, 0.008, 0.018), "#ffd34e" if i % 3 == 1 else "#6dffb0", 6, glow=0.9)
    slab(m, 0.235, -0.16, 0.12, 0.25, -0.12, 1.10, col, 0.01, 0.004, axis="x", glow=0.8)


def racks(m, col, n=3):
    for i in range(n):
        stamp(m, proto(rack, col), (i - (n - 1) / 2) * 0.52, 0)


def dish(m):
    spin(m, (0, 0, 0), [(0, 0), (0.24, 0), (0.24, 0.08), (0.10, 0.12), (0.07, 0.5)], "#e6eaf5", 18)
    c, d = (0.0, 0.02, 0.72), (0.0, 0.62, 0.78)         # чаша смотрит вперёд и вверх
    u, w = (1.0, 0.0, 0.0), (0.0, -0.78, 0.62)
    for r0, r1, sg, col in ((0.0, 1.0, 1, "#ffffff"), (0.0, 1.0, -1, "#cfd6ea")):
        rows, tail = [], (*_rgb(col), 0.0)
        for i in range(6):
            r = r0 + (r1 - r0) * i / 5
            row = []
            for j in range(25):
                a = j * math.tau / 24
                ca, sa = math.cos(a), math.sin(a)
                h, rad, k = 0.20 * r * r - (0.02 if sg < 0 else 0), 0.46 * r, 0.87 * r
                rd = [u[q] * ca + w[q] * sa for q in range(3)]
                nn = [(d[q] - rd[q] * k) * sg for q in range(3)]
                ln = math.hypot(*nn)
                row.append(tuple(c[q] + rd[q] * rad + d[q] * h for q in range(3)) + tuple(v / ln for v in nn) + tail)
            rows.append(row)
        grid(m, rows)
    tip = tuple(c[q] + d[q] * 0.42 for q in range(3))
    for a in (0.5, 2.6, 4.7):
        p = tuple(c[q] + (u[q] * math.cos(a) + w[q] * math.sin(a)) * 0.36 + d[q] * 0.13 for q in range(3))
        tube(m, p, tip, 0.012, STEEL, n=5)
    ball(m, *tip, 0.05, "#ff6b6b", 10, glow=0.6)


def screen(m, col):
    """Большой экран с графиком роста."""
    slab(m, -0.35, -0.16, 0, 0.35, 0.16, 0.05, INK_2, 0.06, 0.02)
    tube(m, (0, 0, 0.03), (0, 0, 0.5), 0.05, STEEL)
    slab(m, -0.86, -0.05, 0.38, 0.86, 0.05, 1.36, "#242c42", 0.06, 0.02, 3, "y")
    slab(m, -0.80, 0.045, 0.44, 0.80, 0.056, 1.30, "#1b2a55", 0.03, 0.003, axis="y", glow=0.6)
    y = 0.056
    for i, h in enumerate((0.16, 0.24, 0.20, 0.34, 0.42, 0.56)):
        x = -0.68 + i * 0.17
        slab(m, x, y, 0.54, x + 0.11, y + 0.01, 0.54 + h, mix(col, "#ffffff", i * 0.08), 0.015, 0.004, 1, "y",
             glow=0.85)
    pts = [(-0.62 + i * 0.17, y + 0.015, 0.78 + h) for i, h in enumerate((0.0, 0.08, 0.05, 0.20, 0.26, 0.42))]
    for p, q in zip(pts, pts[1:]):
        tube(m, p, q, 0.013, "#ffd34e", n=5, glow=0.9)
    for i in range(3):
        slab(m, 0.44, y, 1.08 - i * 0.16, 0.70 - i * 0.05, y + 0.01, 1.14 - i * 0.16, "#dfe8ff", 0.02, 0.004, 1, "y",
             glow=0.8)


def tower(m, col, floors, w):
    """Макет небоскрёба."""
    slab(m, -w - 0.06, -w - 0.06, 0, w + 0.06, w + 0.06, 0.07, "#e6e9fb", 0.04, 0.02)
    h = floors * 0.15
    slab(m, -w, -w, 0.07, w, w, 0.10 + h, col, 0.04, 0.02)
    for i in range(floors):
        z = 0.13 + i * 0.15
        for k in range(3):
            a = -w + 0.05 + k * (2 * w - 0.1) / 3
            b, lit = a + (2 * w - 0.1) / 3 - 0.02, (i * 3 + k * 5) % 7 < 3
            c, g = ("#ffe7a0", 0.75) if lit else ("#bfe3ff", 0.15)
            a, d, z1 = a + 0.01, w + 0.004, z + 0.10
            face(m, ((a, d, z), (b, d, z), (b, d, z1), (a, d, z1)), c, (0, 1, 0), g)
            for sg in (-1, 1):
                face(m, ((sg * d, a, z), (sg * d, b, z), (sg * d, b, z1), (sg * d, a, z1)), c, (sg, 0, 0), g)
    slab(m, -w * 0.6, -w * 0.6, 0.10 + h, w * 0.6, w * 0.6, 0.18 + h, lighten(col, 0.2), 0.03, 0.02)
    tube(m, (0, 0, 0.18 + h), (0, 0, 0.42 + h), 0.015, "#e6e9fb", n=6)
    ball(m, 0, 0, 0.43 + h, 0.03, "#ff6b6b", 8, glow=0.9)


def city(m):
    for x, y, c, f, w in ((-0.52, 0, "#5b6fc0", 6, 0.20), (0, -0.1, "#7a63cf", 9, 0.22),
                          (0.50, 0.03, "#4f86d8", 5, 0.19)):
        stamp(m, proto(tower, c, f, w), x, y)


def globe(m, col):
    """Голограмма планеты над постаментом."""
    spin(m, (0, 0, 0), [(0, 0), (0.36, 0), (0.38, 0.03), (0.34, 0.16), (0.27, 0.20), (0, 0.20)], "#e9fbf9", 28)
    spin(m, (0, 0, 0.205), [(0.24, 0), (0.20, 0.004), (0.20, 0)], col, 28, glow=1.0)
    z = 0.80
    ball(m, 0, 0, z, 0.27, "#1c7f96", 24, glow=0.35)
    b = Blob((0, 0, z), (0.27, 0.27, 0.27), 2.0)
    for az, el, ra, re in ((0.2, 0.3, 0.45, 0.35), (-0.9, -0.2, 0.35, 0.45), (1.5, -0.1, 0.4, 0.3),
                           (2.7, 0.3, 0.5, 0.3), (0.5, -0.6, 0.3, 0.2)):
        b.patch(m, az, el, ra, re, "#7dffe0", 2.2, (0.012, 0.004), n=14, rings=3, glow=0.7)
    for k in (0.36, 0.41):
        spin(m, (0, 0, z), [(k, -0.008), (k + 0.018, 0), (k, 0.008)], col, 36, glow=0.95)


def robo_arm(m):
    """Промышленная рука держит кубик."""
    spin(m, (0, 0, 0), [(0, 0), (0.28, 0), (0.28, 0.08), (0.20, 0.12), (0.17, 0.26), (0, 0.27)], "#e9fbf9", 22)
    a, b, c = (0, 0, 0.32), (-0.24, 0, 0.92), (0.30, 0.05, 1.12)
    d = (0.42, 0.06, 0.86)
    for p, q, r in ((a, b, 0.085), (b, c, 0.065), (c, d, 0.05)):
        tube(m, p, q, r, "#ff9a3c", r * 0.8, 12)
    for p, r in ((a, 0.14), (b, 0.115), (c, 0.09)):
        spin(m, (p[0], p[1], p[2]), [(0, -r), (r * 0.9, -r), (r, -r * 0.8), (r, r * 0.8), (r * 0.9, r), (0, r)],
             "#33485e", 18, "y")
        spin(m, (p[0], p[1], p[2]), [(0, r), (r * 0.5, r), (r * 0.5, r + 0.012), (0, r + 0.012)], "#6dfbe6", 14, "y",
             0.8)
    for s in (-1, 1):
        slab(m, d[0] + s * 0.10 - 0.02, d[1] - 0.04, d[2] - 0.18, d[0] + s * 0.10 + 0.02, d[1] + 0.04, d[2] + 0.02,
             "#33485e", 0.01, 0.01, 1)
    slab(m, d[0] - 0.12, d[1] - 0.05, d[2] - 0.02, d[0] + 0.12, d[1] + 0.05, d[2] + 0.04, "#33485e", 0.02, 0.01)
    slab(m, d[0] - 0.08, d[1] - 0.08, d[2] - 0.20, d[0] + 0.08, d[1] + 0.08, d[2] - 0.05, "#6dfbe6", 0.02, 0.02,
         glow=0.6)


def solar(m):
    tube(m, (0, 0, 0), (0, 0, 0.32), 0.04, STEEL)
    y0, z0, y1, z1 = 0.26, 0.22, -0.26, 0.58
    n = (0, z1 - z0, y0 - y1)
    face(m, ((-0.42, y0, z0), (0.42, y0, z0), (0.42, y1, z1), (-0.42, y1, z1)), "#f0fbff", n)
    face(m, ((-0.42, y0, z0 - 0.03), (0.42, y0, z0 - 0.03), (0.42, y1, z1 - 0.03), (-0.42, y1, z1 - 0.03)), STEEL,
         (0, -1, -1))
    for i in range(4):
        for j in range(3):
            a, b = -0.40 + i * 0.202, 0.03 + j * 0.32
            pts = [(x, y0 + (y1 - y0) * k + 0.004, z0 + (z1 - z0) * k + 0.006)
                   for x, k in ((a, b), (a + 0.19, b), (a + 0.19, b + 0.29), (a, b + 0.29))]
            face(m, pts, "#2459b8" if (i + j) % 2 else "#2f6fd0", n)


def crystals(m, col, n=5):
    for i in range(n):
        a, r = i * 2.4, 0.0 if i == 0 else 0.13 + 0.02 * i
        h, w = (0.62 if i == 0 else 0.22 + (i * 3 % 4) * 0.08), 0.10 if i == 0 else 0.065
        x, y = math.cos(a) * r, math.sin(a) * r
        lx, ly = x * 0.9, y * 0.9
        ring = [(math.cos(k * math.tau / 6), math.sin(k * math.tau / 6)) for k in range(7)]
        for k, ((c0, s0), (c1, s1)) in enumerate(zip(ring, ring[1:])):
            p = ((x + c0 * w * 0.7, y + s0 * w * 0.7, -0.02), (x + c1 * w * 0.7, y + s1 * w * 0.7, -0.02))
            q = ((x + lx * 0.6 + c0 * w, y + ly * 0.6 + s0 * w, h * 0.7),
                 (x + lx * 0.6 + c1 * w, y + ly * 0.6 + s1 * w, h * 0.7))
            out = (c0 + c1, s0 + s1, 0.3)
            face(m, (p[0], p[1], q[1], q[0]), lighten(col, (k % 3) * 0.16), out, 0.35)
            face(m, (q[0], q[1], (x + lx, y + ly, h)), lighten(col, 0.25 + (k % 2) * 0.15), out, 0.45)


# ------------------------------------------------------------------ декор: роскошь
def column(m, h=1.5):
    slab(m, -0.22, -0.22, 0, 0.22, 0.22, 0.10, "#f6efe0", 0.03, 0.02, glow=MARBLE)
    spin(m, (0, 0, 0.10), [(0.19, 0), (0.19, 0.04), (0.145, 0.08)], GOLD, 20)
    spin(m, (0, 0, 0.17), [(0.145, 0), (0.125, h - 0.42)], "#fffaf0", 20, glow=MARBLE)
    for i in range(10):                                 # каннелюры
        a = i * math.tau / 10
        tube(m, (math.cos(a) * 0.142, math.sin(a) * 0.142, 0.19),
             (math.cos(a) * 0.124, math.sin(a) * 0.124, h - 0.26), 0.02,
             "#efe4cd", 0.017, 5)
    spin(m, (0, 0, h - 0.26), [(0.12, 0), (0.17, 0.07), (0.20, 0.10), (0.20, 0.13)], GOLD, 20)
    slab(m, -0.22, -0.22, h - 0.13, 0.22, 0.22, h, "#f6efe0", 0.03, 0.02, glow=MARBLE)


def trophy(m):
    """Большой кубок на постаменте."""
    slab(m, -0.30, -0.30, 0, 0.30, 0.30, 0.10, "#5b3f92", 0.05, 0.025)
    slab(m, -0.23, -0.23, 0.10, 0.23, 0.23, 0.42, "#7a4fc4", 0.04, 0.025)
    slab(m, -0.13, 0.22, 0.18, 0.13, 0.245, 0.34, GOLD, 0.02, 0.01, axis="y")
    spin(m, (0, 0, 0.42), [(0, 0), (0.17, 0), (0.17, 0.05), (0.05, 0.10), (0.04, 0.20), (0.07, 0.24), (0.05, 0.28),
                           (0.15, 0.36),
                           (0.24, 0.52), (0.27, 0.76), (0.29, 0.79), (0.26, 0.80), (0.23, 0.74), (0.12, 0.42),
                           (0, 0.40)], GOLD, 30)
    for s in (-1, 1):
        pts = [(s * (0.25 + 0.17 * math.sin(k * math.pi / 7)), 0, 0.42 + 0.70 - k * 0.036 * 1.35) for k in range(8)]
        for p, q in zip(pts, pts[1:]):
            tube(m, p, q, 0.026, GOLD, n=8)
    star = []
    for i in range(10):
        a, r = math.pi / 2 + i * math.pi / 5, 0.10 if i % 2 == 0 else 0.045
        star.append((math.cos(a) * r, 0.285, 1.0 + math.sin(a) * r))
    for p, q in zip(star, star[1:] + star[:1]):
        face(m, ((0, 0.30, 1.0), p, q), "#fff3c4", (0, 1, 0), 0.4)


def gold_bot(m):
    """Золотая статуя робота на постаменте."""
    spin(m, (0, 0, 0), [(0, 0), (0.40, 0), (0.40, 0.08), (0.33, 0.12), (0.31, 0.34), (0.35, 0.38), (0.35, 0.44),
                        (0, 0.44)],
         "#fffaf0", 30)
    spin(m, (0, 0, 0.17), [(0.325, 0), (0.335, 0.02), (0.325, 0.04)], GOLD, 30)
    for part in (proto(bot_torso, GOLD, 1, True, GOLD), proto(bot_head, GOLD, GOLD)):
        stamp(m, part, 0, 0, 0.44 + (HEAD_Z if part is proto(bot_head, GOLD, GOLD) else 0))
    stamp(m, proto(bot_arm, -1, GOLD, GOLD), -SHOULDER[0], 0, 0.44 + SHOULDER[1])
    ball(m, SHOULDER[0], 0, 0.44 + SHOULDER[1], 0.065, GOLD)                        # рука поднята вверх
    tube(m, (SHOULDER[0], 0, 0.86), (0.40, 0.03, 1.06), 0.04, GOLD)
    ball(m, 0.41, 0.03, 1.10, 0.062, GOLD, 12)
    ball(m, 0, 0, 0.44 + HEAD_Z + LAMP_Z, 0.045, "#fff3c4", 10, glow=0.6)


def gold_bars(m):
    for z, n in ((0, 3), (0.10, 2), (0.20, 1)):
        for i in range(n):
            x = (i - (n - 1) / 2) * 0.19
            a, b = [(x - 0.085, -0.17), (x + 0.085, -0.17), (x + 0.085, 0.17), (x - 0.085, 0.17)], z + 0.095
            top = [(x + (p - x) * 0.72, q * 0.88) for p, q in a]
            for k in range(4):
                p, q, r, s = a[k], a[(k + 1) % 4], top[(k + 1) % 4], top[k]
                face(m, ((*p, z), (*q, z), (*r, b), (*s, b)), GOLD, (p[0] + q[0] - 2 * x, p[1] + q[1], 0.2))
            face(m, [(*p, b) for p in top], lighten(GOLD, 0.25), (0, 0, 1))


def ropes(m, w, n=3):
    """Столбики с бархатным канатом."""
    xs = [-w / 2 + i * w / (n - 1) for i in range(n)]
    for x in xs:
        spin(m, (x, 0, 0), [(0, 0), (0.085, 0), (0.085, 0.02), (0.02, 0.04), (0.02, 0.32), (0.035, 0.33),
                            (0.035, 0.36), (0, 0.37)], GOLD, 12)
        ball(m, x, 0, 0.385, 0.035, GOLD, 8)
    for a, b in zip(xs, xs[1:]):
        pts = [(a + (b - a) * i / 8, 0, 0.32 - 0.46 * (i / 8) * (1 - i / 8)) for i in range(9)]
        for p, q in zip(pts, pts[1:]):
            tube(m, p, q, 0.020, "#d43d5c", n=6)


# ------------------------------------------------------------------ расстановка
_L, _R = -math.pi / 2, math.pi / 2      # лицом вправо и влево: для предметов на боковых сторонах
DECOR = {
    # высокое — сзади и слева, спереди и справа только то, что ниже колена
    "garage": [
        (garage_door, 3.4, -0.80, 0, 1.0), (car, 10.7, -0.82, 0.0, 1.0, "#e8604f"), (workbench, 6.45, -0.95, 0, 1.0),
        (crates, -0.55, -0.72, 0.1, 1.0), (barrel, 0.95, -0.95, 0, 1.0, "#4b8fdc"),
        (barrel, 1.45, -0.62, 0, 0.85, "#f2b13c"),
        (tyres, 8.45, -0.85, 0, 1.0), (tyre, 8.9, -0.42, 0.4, 0.8), (cone, 12.3, -0.55, 0, 1.0),
        (tree, 13.9, -0.70, 0, 1.0),
        (cone, 5.15, -0.5, 0.3, 1.0), (toolbox, -0.62, 2.0, _L, 1.0), (barrel, -0.62, 6.3, 0, 0.95, "#5fae5a"),
        (crate, -0.62, 6.95, 0.2, 0.95), (tyres, -0.62, 0.75, 0, 0.9, 2), (tree, -0.55, 9.15, 0.6, 0.62),
        (crate, 14.42, 7.4, 0.15, 0.62), (cone, 14.42, 1.6, 0, 0.85), (tyre, 3.2, 9.45, 0, 0.8),
        (toolbox, 9.6, 9.42, 0.1, 0.8),
        (bush, 14.2, 9.25, 0, 0.8), (bush, 6.6, 9.44, 0, 0.62), (cone, 12.2, 9.44, 0, 0.7)],
    "startup": [
        (whiteboard, 4.9, -0.80, 0, 1.0), (beanbag, 2.75, -0.72, 0.4, 1.0, "#ff8a5c"),
        (beanbag, 3.5, -0.95, -0.2, 1.0, "#ffd34e"),
        (beanbag, 6.35, -0.66, -0.5, 1.0, "#b48cff"), (pingpong, 10.2, -0.82, 0, 1.0),
        (garland, 10.4, -1.22, 0, 1.0, 3.6),
        (tree, -0.45, -0.75, 0, 1.05), (tree, 14.1, -0.75, 1.0, 0.95), (palm, 8.0, -0.85, 0, 1.0, "#ffffff"),
        (bush, 12.9, -0.85, 0, 1.0), (berry_bush, 0.75, -0.95, 0, 1.0, "#ff7aa2"), (palm, 1.7, -0.7, 0, 0.9, T.ACCENT),
        (cooler, 8.7, -0.95, 0, 1.0), (beanbag, -0.62, 6.6, _L, 0.95, T.ACCENT), (palm, -0.62, 7.4, 0, 0.8, "#ffffff"),
        (berry_bush, -0.6, 1.3, 1.6, 0.9, "#ffd34e"), (tree, -0.5, 9.1, 0.6, 0.6),
        (planter, 14.43, 6.9, _R, 1.0, 1.2, "#ffffff"),
        (planter, 14.43, 1.7, _R, 1.0, 1.2, "#ffffff"), (planter, 3.0, 9.44, 0, 1.0, 1.6, "#ffffff"),
        (planter, 11.0, 9.44, 0, 1.0, 1.6, "#ffffff"), (bush, 14.2, 9.25, 0, 0.8)],
    "small": [
        (bookshelf, 2.6, -0.95, 0, 1.0, "#c98a54", 1.2), (bookshelf, 3.85, -0.95, 0, 1.0, "#c98a54", 1.0),
        (sofa, 5.5, -0.85, 0, 1.0, "#ff9a5c", 1.3), (table, 6.55, -0.62, 0, 0.9, "#fdf3e0"),
        (cabinet, 8.35, -0.95, 0, 1.0, "#7fa8d8"),
        (cabinet, 8.82, -0.95, 0, 1.0, "#7fa8d8"), (cooler, 9.35, -0.95, 0, 1.0), (garland, 11.6, -1.05, 0, 1.0, 2.8),
        (bench, 11.6, -0.72, 0, 1.0), (tree, -0.45, -0.75, 0.4, 1.05), (tree, 14.05, -0.75, 1.4, 1.0),
        (berry_bush, 1.1, -0.9, 0, 1.0, "#ff6b6b"),
        (palm, 1.75, -0.75, 0, 0.9, "#ff9a5c"), (palm, 7.8, -0.9, 0, 1.0, "#6fb08a"), (bush, 13.2, -0.95, 0.5, 0.9),
        (street_lamp, -0.62, 1.0, 0, 1.0), (bench, -0.62, 2.2, _L, 0.95), (berry_bush, -0.6, 6.6, 1.6, 0.9, "#ffffff"),
        (street_lamp, -0.62, 7.6, 0, 1.0), (tree, -0.5, 9.1, 0.2, 0.6),
        # проёмы: вывеска, водопад и киоск
        (fence, 2.50, 9.62, 0, 0.85, 3.5), (fence, 6.98, 9.62, 0, 0.85, 2.3), (fence, 11.1, 9.62, 0, 0.85, 4.4),
        (fence, 14.64, 2.70, _R, 0.85, 4.6), (fence, 14.64, 6.95, _R, 0.85, 2.5),
        (berry_bush, 14.2, 9.2, 0, 0.7, "#ffd34e")],
    "company": [
        (sign, 5.0, -0.85, 0, 1.1, "#4f7fe0"), (flag, 3.1, -0.9, 0, 1.0, "#5f8fe0"),
        (flag, 6.6, -0.9, 0, 1.0, "#ffd166"),
        (fountain, 10.6, -0.82, 0, 1.0, "#e3e9f3", "#5f8fe0"), (hedge, 1.75, -0.95, 0, 1.0, 1.6),
        (hedge, 8.6, -1.0, 0, 1.0, 1.6),
        (hedge, 12.5, -1.0, 0, 1.0, 1.5), (pine, -0.45, -0.75, 0, 1.15), (pine, 0.3, -1.0, 0.5, 0.85),
        (pine, 14.05, -0.75, 0, 1.15),
        (bench, 12.45, -0.58, 0, 0.9), (bench, 8.5, -0.55, 0, 0.9), (topiary, 9.72, -0.62, 0, 0.8, "#f5f8ff"),
        (topiary, 11.5, -0.62, 0, 0.8, "#f5f8ff"),
        (street_lamp, -0.62, 0.7, 0, 1.0), (hedge, -0.62, 2.0, _L, 1.0, 1.8), (hedge, -0.62, 6.7, _L, 1.0, 1.8),
        (street_lamp, -0.62, 8.0, 0, 1.0),
        (pine, -0.5, 9.1, 0, 0.62), (hedge, 14.43, 7.0, _R, 0.85, 2.4), (hedge, 14.43, 1.8, _R, 0.85, 2.4),
        (hedge, 2.8, 9.44, 0, 0.85, 3.0),
        (hedge, 11.2, 9.44, 0, 0.85, 3.0), (planter, 7.0, 9.44, 0, 1.0, 1.6, "#e9eef6"),
        (berry_bush, 14.2, 9.22, 0, 0.7, "#ffffff")],
    "corp": [
        (city, 3.75, -0.80, 0, 1.0), (screen, 5.9, -0.85, 0, 1.0, "#8a8dff"),
        (racks, 9.2, -0.95, 0, 1.0, "#8fa4ff", 3), (dish, 11.4, -0.85, 0.35, 1.0),
        (sofa, 1.55, -0.85, 0, 1.0, "#8a63d8", 1.2), (table, 2.45, -0.62, 0, 0.8, "#ffffff"),
        (palm, 8.1, -0.85, 0, 1.0, "#ffd166"),
        (pine, -0.45, -0.75, 0, 1.1), (pine, 14.05, -0.75, 0, 1.1), (topiary, 12.6, -0.8, 0, 1.0, "#ffd166"),
        (topiary, 0.4, -0.95, 0, 1.0, "#ffd166"),
        (street_lamp, 13.3, -1.0, 0, 1.0, "#e6e9fb"), (street_lamp, -0.62, 0.7, 0, 1.0, "#e6e9fb"),
        (hedge, -0.62, 2.0, _L, 1.0, 1.7),
        (hedge, -0.62, 6.6, _L, 1.0, 1.7), (street_lamp, -0.62, 7.9, 0, 1.0, "#e6e9fb"),
        (topiary, -0.45, 9.05, 0, 0.6, "#ffd166"),
        (planter, 14.43, 7.0, _R, 1.0, 1.8, "#e6e9fb"), (planter, 14.43, 1.8, _R, 1.0, 1.8, "#e6e9fb"),
        (planter, 2.6, 9.44, 0, 1.0, 2.0, "#e6e9fb"),
        (planter, 7.0, 9.44, 0, 1.0, 2.0, "#e6e9fb"), (planter, 11.4, 9.44, 0, 1.0, 2.0, "#e6e9fb"),
        (bush, 14.15, 9.2, 0, 0.75)],
    "tech": [
        (globe, 4.6, -0.78, 0, 1.15, "#5ff5e2"), (racks, 2.7, -0.95, 0, 1.0, "#5ff5e2", 4),
        (robo_arm, 6.1, -0.85, 0, 1.0),
        (screen, 9.2, -0.9, 0, 1.0, "#3fe0cf"), (solar, 10.9, -0.85, 0, 1.0), (solar, 11.85, -0.85, 0, 1.0),
        (dish, 13.0, -0.9, -0.3, 0.95),
        (crystals, -0.45, -0.75, 0, 1.3, "#3fd6e8", 7), (crystals, 14.1, -0.75, 1, 1.2, "#8b7bff", 7),
        (palm, 0.7, -0.9, 0, 1.0, "#f2fffd"),
        (palm, 7.75, -0.85, 0, 1.0, "#f2fffd"), (rack, -0.62, 1.0, _L, 0.95, "#5ff5e2"),
        (crystals, -0.62, 2.1, 0.5, 0.9, "#3fd6e8"),
        (palm, -0.62, 6.5, 0, 0.9, "#f2fffd"), (rack, -0.62, 7.5, _L, 0.95, "#8b7bff"),
        (crystals, -0.5, 9.1, 2, 0.75, "#3fd6e8"),
        (crystals, 14.43, 1.6, 2, 0.6, "#3fd6e8"), (planter, 14.43, 7.0, _R, 1.0, 1.8, "#f2fffd", False),
        (planter, 3.0, 9.44, 0, 1.0, 2.0, "#f2fffd", False), (crystals, 7.0, 9.42, 0.3, 0.55, "#8b7bff"),
        (planter, 11.0, 9.44, 0, 1.0, 2.0, "#f2fffd", False), (crystals, 14.2, 9.2, 0.7, 0.7, "#8b7bff")],
    "top": [
        (gold_bot, 5.3, -0.80, 0, 1.1), (trophy, 3.6, -0.85, 0, 1.0), (trophy, 9.6, -0.85, 0, 1.0),
        (fountain, 11.4, -0.80, 0, 1.0, "#fffaf0", GOLD),
        (column, 0.45, -1.0, 0, 1.0), (column, 2.5, -1.0, 0, 1.0), (column, 6.75, -1.0, 0, 1.0),
        (column, 8.6, -1.0, 0, 1.0),
        (column, 13.2, -1.0, 0, 1.0), (gold_bars, 1.45, -0.72, 0.2, 1.1), (topiary, 7.65, -0.8, 0, 1.0, GOLD),
        (topiary, 12.4, -0.85, 0, 1.0, GOLD),
        (topiary, -0.5, -0.8, 0, 1.15, GOLD), (topiary, 14.1, -0.75, 0, 1.15, GOLD), (column, -0.65, 0.7, 0, 0.95),
        (ropes, -0.62, 2.1, _L, 1.0, 1.9),
        (ropes, -0.62, 6.7, _L, 1.0, 1.9), (column, -0.65, 8.1, 0, 0.95), (gold_bars, -0.45, 9.1, 0.5, 0.9),
        (ropes, 14.43, 7.0, _R, 0.8, 3.0, 4),
        (ropes, 14.43, 1.8, _R, 0.8, 3.0, 4), (planter, 2.4, 9.44, 0, 1.0, 2.0, GOLD),
        (planter, 7.0, 9.44, 0, 1.0, 2.0, GOLD),
        (planter, 11.6, 9.44, 0, 1.0, 2.0, GOLD), (gold_bars, 14.2, 9.2, -0.6, 0.8)],
}


# ------------------------------------------------------------------ рабочие места
# вид стола: (столешница, ножки, свечение кромки или None); обычный стол — цвета ранга
DESKS = {"desk_walnut": ("#6f4426", "#4a2c18", None), "desk_white": ("#ffffff", "#c9d3e2", None),
         "desk_black": ("#262a36", "#14171f", None), "desk_neon": ("#1c1a3a", "#2c2960", "#ff4fd8")}
# вид ПК и монитора: (корпус, перед, кнопки и решётки, свечение полоски или None: цвет задачи)
PCS = {"pc_plain": ("#dfe4ec", "#2c3448", "#c3cbd9", None), "pc_white": ("#ffffff", "#eef3fa", "#9fb0c8", "#8ef0ff"),
       "pc_pink": ("#ff9dc4", "#ffd3e4", "#ffffff", "#ff4f9a"), "pc_retro": ("#d9c9a3", "#c4b189", "#7a6d52", "#ff9a3c"),
       "pc_gold": ("#f5b93a", "#7a5a14", "#fff0b8", "#fff3c4")}


def desk(m, ti, kind, style="desk_plain", pc_style="pc_plain"):
    """Стол цвета ранга или купленного вида, а на нём вещи цвета задачи."""
    wood, col, z = look(ti)["desk"], T.TASK[kind], TOP_Z
    dark = neon = None
    if style in DESKS:
        wood, dark, neon = DESKS[style]
    leg = dark or mix(wood, "#8a93a6", 0.35)
    grain = WOOD_X if style == "desk_walnut" else 0.0 if dark else WOOD_X if THEMES[ti]["floor"] in ("concrete", "wood", "parquet") else 0.0
    slab(m, 0.08, 0.13, 0, 0.13, 0.60, z - 0.05, leg, 0.02, 0.012, axis="x")
    slab(m, 0.13, 0.14, 0.12, 0.64, 0.17, z - 0.05, mix(wood, col, 0.25), 0.01, 0.005, 1)      # задняя стенка
    slab(m, 0.63, 0.13, 0.02, 0.92, 0.60, z - 0.05, leg, 0.03, 0.012)                           # тумба
    slab(m, 0.02, 0.07, z - 0.045, 0.98, 0.675, z, wood, 0.08, 0.018, 3, glow=grain)
    if neon:                                            # светящаяся кромка и полоски на ножках
        slab(m, 0.012, 0.062, z - 0.034, 0.988, 0.683, z - 0.014, neon, 0.085, 0.004, 3, glow=0.95)
        slab(m, 0.075, 0.585, 0.02, 0.135, 0.606, z - 0.06, "#4ff0ff", 0.01, 0.004, 1, "y", glow=0.95)
        slab(m, 0.625, 0.597, 0.0, 0.925, 0.606, 0.02, "#4ff0ff", 0.004, 0.003, 1, "y", glow=0.95)
    stamp(m, proto(desk_things, kind, pc_style), 0, 0)


def desk_things(m, kind, pc_style="pc_plain"):
    col, z = T.TASK[kind], TOP_Z
    frame = "#2c3448" if pc_style == "pc_plain" else PCS[pc_style][0]
    for i in range(2):                                  # ящики цвета задачи
        h = 0.045 + i * 0.17
        slab(m, 0.65, 0.595, h, 0.90, 0.618, h + 0.155, col, 0.02, 0.01, axis="y")
        slab(m, 0.72, 0.615, h + 0.09, 0.83, 0.635, h + 0.115, "#ffffff", 0.008, 0.008, 1)
    slab(m, 0.03, 0.08, z - 0.06, 0.97, 0.665, z - 0.045, col, 0.07, 0.004)                     # цветной кант
    # монитор
    x0, zs, w, h, y = SCREEN
    spin(m, (x0 + w / 2, 0.24, z), [(0, 0), (0.12, 0), (0.12, 0.012), (0.03, 0.022), (0.022, 0.10)], "#dfe4ec", 20)
    slab(m, x0 - 0.035, 0.215, zs - 0.035, x0 + w + 0.035, 0.27, zs + h + 0.035, frame, 0.045, 0.014, 3, "y")
    slab(m, x0 + 0.12, 0.19, zs + 0.08, x0 + w - 0.12, 0.22, zs + h - 0.08, col, 0.04, 0.012, axis="y")
    # коврик, клавиатура по рядам и мышь
    slab(m, 0.27, 0.41, z, 0.83, 0.61, z + 0.006, mix(col, "#2c3448", 0.35), 0.03, 0.002)
    slab(m, 0.31, 0.44, z, 0.65, 0.58, z + 0.022, "#f4f6fa", 0.02, 0.006)
    for r in range(3):
        for i in range(7):
            cx, cy = 0.327 + i * 0.0445, 0.453 + r * 0.041
            accent = (r, i) in ((0, 0), (2, 6))
            face(m, [(cx + a, cy + b, z + 0.0255) for a, b in ((0, 0), (0.035, 0), (0.035, 0.031), (0, 0.031))],
                 col if accent else "#b9c3d4", (0, 0, 1))
    ball(m, 0.74, 0.515, z + 0.008, (0.034, 0.052, 0.028), "#ffffff", 12)
    if kind == "doc":                                   # бумаги в лотке и карандаши
        slab(m, 0.05, 0.33, z, 0.25, 0.60, z + 0.02, col, 0.02, 0.006)
        for i in range(4):
            slab(m, 0.065 + (i % 2) * 0.012, 0.345, z + 0.02 + i * 0.02, 0.225 + (i % 2) * 0.012, 0.585,
                 z + 0.038 + i * 0.02,
                 "#ffffff" if i % 2 else lighten(col, 0.6), 0.008, 0.005, 1)
        _mug(m, 0.90, 0.32, z, "#ffd34e")
        for i, c in enumerate(("#ff6b6b", "#4ecdc4", "#ffb02e")):
            tube(m, (0.895 + i * 0.008, 0.32, z + 0.05), (0.875 + i * 0.022, 0.315, z + 0.17), 0.009, c, n=6)
    elif kind == "code":                                # кружка, цветок и уточка
        _mug(m, 0.14, 0.50, z, col)
        spin(m, (0.90, 0.20, z), [(0, 0), (0.04, 0), (0.052, 0.07), (0, 0.07)], "#ffffff", 12)
        leaves(m, ((0.90, 0.20, z + 0.12, 0.062), (0.93, 0.22, z + 0.09, 0.042)), 8)
        ball(m, 0.88, 0.42, z + 0.03, (0.045, 0.035, 0.032), "#ffd34e", 10)
        ball(m, 0.86, 0.42, z + 0.075, 0.028, "#ffd34e", 8)
        ball(m, 0.832, 0.42, z + 0.072, (0.014, 0.012, 0.007), "#ff8a3c", 6)
    elif kind == "design":                              # планшет, веер цветов, лампа
        slab(m, 0.045, 0.37, z, 0.25, 0.61, z + 0.018, "#2c3448", 0.02, 0.006)
        slab(m, 0.065, 0.39, z + 0.01, 0.23, 0.59, z + 0.021, "#ffe4cf", 0.012, 0.002, glow=0.25)
        tube(m, (0.12, 0.55, z + 0.03), (0.21, 0.44, z + 0.05), 0.009, "#ffffff", n=6)
        for i, c in enumerate(("#ff6b6b", "#ffd166", "#4ecdc4", "#8f7bff")):
            slab(m, 0.86, 0.36 + i * 0.055, z, 0.95, 0.405 + i * 0.055, z + 0.014, c, 0.01, 0.004, 1)
        _desk_lamp(m, 0.08, 0.18, z, col)
    else:                                               # сервер
        slab(m, 0.045, 0.20, z, 0.165, 0.60, z + 0.38, "#2c3448", 0.03, 0.015)
        slab(m, 0.055, 0.59, z + 0.03, 0.155, 0.606, z + 0.35, "#1a2033", 0.012, 0.004, axis="y")
        slab(m, 0.07, 0.24, z + 0.375, 0.14, 0.56, z + 0.388, col, 0.01, 0.004, glow=0.5)
        _mug(m, 0.90, 0.34, z, col)
    _chair(m, 0.83, 0.84, col)


PC = (0.99, -0.12, 1.15, 0.34, 0.58)                    # игровой ПК справа от стола: x0, y0, x1, y1, высота
PC_FANS = 48                    # кадров подсветки: за круг цвета вентиляторы делают четыре оборота


def pc(m, style="pc_plain"):
    """Башня с RTX 5090: правая стенка стеклянная, за ней видно плату и огромную видеокарту."""
    x0, y0, x1, y1, h = PC
    case, inner = ("#262d3f", "#141927") if style == "pc_plain" else (PCS[style][0], darken(PCS[style][0], 0.45))
    for y in (y0 + 0.04, y1 - 0.08):
        slab(m, x0 + 0.01, y, 0, x1 - 0.01, y + 0.04, 0.03, "#11151f", 0.01, 0.005, 1)
    slab(m, x0, y0, 0.025, x0 + 0.05, y1, h, case, 0.012, 0.008, axis="x")                     # глухая стенка
    slab(m, x0 + 0.045, y0 + 0.02, 0.05, x0 + 0.055, y1 - 0.02, h - 0.03, inner, 0.01, 0.002, 1, "x")
    for z0, z1 in ((0.025, 0.055), (h - 0.03, h)):                                              # дно и крышка
        slab(m, x0, y0, z0, x1, y1, z1, case, 0.018, 0.008)
    slab(m, x0, y0, 0.03, x1, y0 + 0.025, h - 0.005, case, 0.012, 0.006, axis="y")
    slab(m, x0, y1 - 0.025, 0.03, x1, y1, h - 0.005, inner, 0.012, 0.006, axis="y")
    for i in range(5):                                                                          # решётка сверху
        slab(m, x0 + 0.03, y0 + 0.07 + i * 0.07, h - 0.002, x1 - 0.03, y0 + 0.10 + i * 0.07, h + 0.003, inner, 0.008,
             0.002, 1)
    x = x0 + 0.055
    slab(m, x, y0 + 0.05, 0.27, x + 0.012, y1 - 0.13, 0.53, "#2f5d57", 0.01, 0.004, 1, "x")     # плата
    for i in range(3):                                                                          # память
        slab(m, x, y1 - 0.115 + i * 0.022, 0.37, x + 0.04, y1 - 0.103 + i * 0.022, 0.53,
             ("#ff5fa2", "#8f7bff", "#4fd8ff")[i], 0.004, 0.003, 1, glow=0.7)
    slab(m, x, y0 + 0.045, 0.13, x1 - 0.012, y1 - 0.045, 0.27, "#c9d1de", 0.02, 0.012)          # видеокарта
    slab(m, x1 - 0.016, y0 + 0.055, 0.14, x1 - 0.008, y1 - 0.055, 0.26, "#1c212e", 0.02, 0.003, 1, "x")
    slab(m, x, y0 + 0.05, 0.268, x1 - 0.02, y1 - 0.05, 0.276, "#76e04a", 0.006, 0.003, 1, glow=0.9)
    slab(m, x, y0 + 0.03, 0.055, x1 - 0.03, y1 - 0.03, 0.105, "#343d52", 0.01, 0.006, 1)        # блок питания


def office_pc(m, kind, style="pc_plain"):
    """Обычный ПК у стола: светлый корпус с полоской цвета задачи, дисковод, кнопка, решётка. Провода с ним."""
    x0, y0, x1, y1, h = PC
    case, dark, bits, col = PCS[style]
    col = col or T.TASK[kind]
    slab(m, x0 + 0.015, y0 + 0.03, 0, x1 - 0.015, y1 - 0.03, 0.03, "#2c3448", 0.01, 0.005, 1)
    slab(m, x0, y0, 0.025, x1, y1 - 0.02, h, case, 0.018, 0.010)
    slab(m, x0 + 0.004, y1 - 0.03, 0.03, x1 - 0.004, y1, h - 0.006, dark, 0.014, 0.008, axis="y")       # лицо
    slab(m, x0 + 0.022, y1 - 0.002, 0.47, x1 - 0.022, y1 + 0.004, 0.51, bits, 0.006, 0.002, 1, "y")   # дисковод
    slab(m, x0 + 0.022, y1 - 0.002, 0.425, x1 - 0.022, y1 + 0.004, 0.445, col, 0.004, 0.002, 1, "y", glow=0.5)
    spin(m, ((x0 + x1) / 2, y1, 0.36), [(0.026, 0), (0.026, 0.006), (0, 0.008)], bits, 14, "y")
    spin(m, ((x0 + x1) / 2, y1 + 0.007, 0.36), [(0.012, 0), (0, 0.002)], "#7dffb0", 10, "y", 0.95)
    for i in range(5):                                                                          # решётка снизу
        slab(m, x0 + 0.03, y1 - 0.002, 0.08 + i * 0.036, x1 - 0.03, y1 + 0.003, 0.095 + i * 0.036, mix(dark, bits, 0.35), 0.004,
             0.001, 1, "y")
    for i in range(6):                                                                          # и на боку
        slab(m, x1 - 0.002, y0 + 0.10 + i * 0.04, 0.33, x1 + 0.0005, y0 + 0.118 + i * 0.04, 0.47, darken(case, 0.28), 0.005,
             0.0005, 1, "x")
    wires(m)


def cable(m, pts, col, r=0.010, steps=6):
    """Провод: плавная кривая через точки."""
    pts = [pts[0], *pts, pts[-1]]
    path = []
    for a, b, c, d in zip(pts, pts[1:], pts[2:], pts[3:]):
        for i in range(steps):
            s = i / steps
            path.append(tuple(0.5 * (2 * q + (r_ - p) * s + (2 * p - 5 * q + 4 * r_ - u) * s * s
                                     + (3 * q - p - 3 * r_ + u) * s ** 3) for p, q, r_, u in zip(a, b, c, d)))
    path = [(x, y, max(z, r + 0.001)) for x, y, z in (*path, pts[-1])]        # не ниже пола
    for p, q in zip(path, path[1:]):
        if math.dist(p, q) > 1e-6:
            tube(m, p, q, r, col, n=6)


def wires(m):
    """Провода стола: мышь и клавиатура, монитор, питание и удлинитель на полу за столом."""
    x0, y0, x1, y1, h = PC
    z, back, dark = TOP_Z + 0.010, y0 - 0.012, "#20273a"
    # мышь: по столу мимо вещей и сверху в корпус
    cable(m, [(0.74, 0.47, z + 0.008), (0.75, 0.38, z), (0.82, 0.275, z), (0.93, 0.262, z), (0.985, 0.25, z + 0.10),
              (1.03, 0.235, h + 0.05), (1.05, 0.225, h)], dark, 0.009)
    slab(m, 1.035, 0.208, h - 0.002, 1.065, 0.242, h + 0.022, "#3cc7b4", 0.006, 0.003, 1)
    # клавиатура: под монитор и назад
    cable(m, [(0.40, 0.445, z), (0.37, 0.37, z), (0.44, 0.31, z), (0.36, 0.22, z), (0.40, 0.09, z), (0.44, 0.045, z - 0.03),
              (0.60, 0.00, 0.24), (0.86, -0.06, 0.20), (1.02, back - 0.03, 0.30), (1.04, back + 0.01, 0.36)], "#59647a", 0.009)
    # монитор: видео в корпус и питание в удлинитель
    cable(m, [(0.58, 0.195, TOP_Z + 0.24), (0.60, 0.13, TOP_Z + 0.16), (0.62, 0.075, z), (0.66, 0.035, 0.36),
              (0.84, -0.03, 0.29), (1.02, back - 0.035, 0.40), (1.09, back + 0.01, 0.45)], "#4b7fd6", 0.012)
    cable(m, [(0.48, 0.195, TOP_Z + 0.24), (0.47, 0.12, TOP_Z + 0.14), (0.46, 0.055, z), (0.44, 0.02, 0.30),
              (0.40, -0.01, 0.12), (0.38, -0.035, 0.055)], dark)
    # питание ПК
    cable(m, [(1.07, back + 0.01, 0.10), (1.05, back - 0.04, 0.05), (0.92, -0.10, 0.014), (0.74, -0.07, 0.014),
              (0.60, -0.03, 0.05), (0.52, -0.035, 0.055)], dark, 0.012)
    # удлинитель и его шнур вдоль ножки
    slab(m, 0.28, -0.07, 0, 0.62, 0.0, 0.045, "#f4f6fa", 0.015, 0.008)
    for i in range(4):
        spin(m, (0.38 + i * 0.07, -0.035, 0.043), [(0.024, 0), (0.024, 0.004), (0, 0.004)], "#aab4c6", 10)
    slab(m, 0.295, -0.048, 0.043, 0.33, -0.022, 0.054, "#ff5d5d", 0.005, 0.003, 1, glow=0.8)
    for x in (0.38, 0.52):                                                                      # вилки
        slab(m, x - 0.018, -0.053, 0.045, x + 0.018, -0.017, 0.075, dark, 0.008, 0.004, 1)
    cable(m, [(0.28, -0.035, 0.02), (0.16, -0.05, 0.014), (0.05, 0.0, 0.014), (0.02, 0.14, 0.014), (0.035, 0.30, 0.014),
              (0.10, 0.36, 0.014)], "#f4f6fa", 0.011)


def _hue(t):
    """Цвет радужной подсветки, t по кругу от 0 до 1."""
    return tuple(0.12 + 0.88 * max(0.0, min(1.0, abs((t + s) % 1 * 6 - 3) - 1)) for s in (0, 2 / 3, 1 / 3))


def pc_fans(m, i):
    """Вентиляторы башни в кадре i: лопасти крутятся, цвета бегут по кругу."""
    x0, y0, x1, y1, h = PC
    mid, spots = (x0 + x1) / 2, []
    for k in range(3):                                  # спереди три больших
        spots.append((mid, y1 + 0.004, 0.125 + k * 0.165, 0.066, "y"))
    for k in range(3):                                  # три на видеокарте
        spots.append((x1 - 0.004, y0 + 0.108 + k * 0.122, 0.20, 0.050, "x"))
    spots.append((x0 + 0.075, y0 + 0.17, 0.42, 0.062, "x"))                                     # кулер процессора
    for k, (x, y, z, r, axis) in enumerate(spots):
        col, a0 = _hue(i / PC_FANS + k * 0.13), i * math.tau / 5 * 20 / PC_FANS
        spin(m, (x, y, z), [(r * 0.82, 0), (r * 0.86, 0.005), (r, 0.005), (r, 0)], col, 18, axis, glow=0.95)
        spin(m, (x, y, z), [(r * 0.24, 0.004), (0, 0.007)], "#e8edf4", 8, axis, glow=0.3)
        for b in range(5):
            pts = []
            for q, da in ((0.2, 0), (0.78, 0.25), (0.78, 0.85), (0.2, 0.7)):
                a = a0 + b * math.tau / 5 + da
                u, v = r * q * math.cos(a), r * q * math.sin(a)
                pts.append((x + u, y + 0.003, z + v) if axis == "y" else (x + 0.003, y + u, z + v))
            face(m, pts, col, (0, 1, 0) if axis == "y" else (1, 0, 0), 0.6)


def _mug(m, x, y, z, col):
    spin(m, (x, y, z), [(0, 0), (0.038, 0), (0.042, 0.09), (0.034, 0.09), (0.032, 0.07), (0, 0.07)], col, 14)
    slab(m, x + 0.036, y - 0.008, z + 0.02, x + 0.068, y + 0.008, z + 0.07, col, 0.012, 0.004, axis="y")


def _desk_lamp(m, x, y, z, col):
    spin(m, (x, y, z), [(0, 0), (0.055, 0), (0.055, 0.015), (0.012, 0.025)], col, 14)
    tube(m, (x, y, z + 0.02), (x - 0.02, y + 0.02, z + 0.26), 0.012, "#dfe4ec", n=6)
    tube(m, (x - 0.02, y + 0.02, z + 0.26), (x + 0.06, y + 0.13, z + 0.38), 0.012, "#dfe4ec", n=6)
    spin(m, (x + 0.07, y + 0.15, z + 0.30), [(0.075, 0), (0.035, 0.085), (0, 0.095)], col, 14)
    ball(m, x + 0.07, y + 0.15, z + 0.305, 0.036, "#fff0b8", 8, glow=0.9)


def _chair(m, x, y, col):
    """Кресло отодвинуто вбок: перед столом стоит бот."""
    for i in range(5):
        a = i * math.tau / 5 + 0.3
        tube(m, (x, y, 0.05), (x + math.cos(a) * 0.115, y + math.sin(a) * 0.115, 0.035), 0.016, "#454f66", n=5)
        ball(m, x + math.cos(a) * 0.115, y + math.sin(a) * 0.115, 0.022, 0.022, "#2c3448", 6)
    tube(m, (x, y, 0.04), (x, y, 0.2), 0.02, "#dfe4ec", n=8)
    slab(m, x - 0.125, y - 0.12, 0.19, x + 0.125, y + 0.12, 0.25, mix(col, "#2c3448", 0.12), 0.06, 0.028, 3)
    slab(m, x + 0.115, y - 0.105, 0.29, x + 0.155, y + 0.105, 0.52, mix(col, "#2c3448", 0.12), 0.06, 0.018, 3, "x")
    slab(m, x + 0.10, y - 0.02, 0.19, x + 0.125, y + 0.02, 0.36, "#454f66", 0.008, 0.008, 1)


def tray(m, kind):
    """Приём задач (in) и отправка готовых (out): тумбы с крупной стрелкой."""
    acc = T.ACCENT if kind == "in" else T.GOOD
    x0, x1 = (0.06, 0.68) if kind == "in" else (0.32, 0.94)
    dark, y0, y1 = mix(acc, INK, 0.45), 0.07, 0.93
    slab(m, x0 + 0.04, y0 + 0.04, 0, x1 - 0.04, y1 - 0.04, 0.05, INK_2, 0.06, 0.01)
    slab(m, x0, y0, 0.04, x1, y1, 0.36, acc, 0.09, 0.025, 3)
    slab(m, x0 - 0.012, y0 - 0.012, 0.13, x1 + 0.012, y1 + 0.012, 0.16, "#ffffff", 0.10, 0.006, 3)
    face(m, [(a, b, 0.385) for a, b in ((x0 + 0.03, y0 + 0.03), (x1 - 0.03, y0 + 0.03), (x1 - 0.03, y1 - 0.03),
                                        (x0 + 0.03, y1 - 0.03))],
         dark, (0, 0, 1))
    for a0, b0, a1, b1 in ((x0 - 0.02, y0 - 0.02, x1 + 0.02, y0 + 0.05), (x0 - 0.02, y1 - 0.05, x1 + 0.02, y1 + 0.02),
                           (x0 - 0.02, y0 - 0.02, x0 + 0.05, y1 + 0.02), (x1 - 0.05, y0 - 0.02, x1 + 0.02, y1 + 0.02)):
        slab(m, a0, b0, 0.34, a1, b1, 0.44, "#ffffff", 0.03, 0.018)
    if kind == "in":
        for y in (0.37, 0.63):                          # перегородки между стопками
            slab(m, x0 + 0.04, y - 0.008, 0.38, x1 - 0.04, y + 0.008, 0.42, "#ffffff", 0.004, 0.004, 1)
    else:
        spin(m, (0.63, 0.5, 0.385), [(0.27, 0), (0.25, 0.018), (0.21, 0.018), (0.19, 0)], GOLD, 32, glow=0.3)
        for q, (a, b) in enumerate(((0.44, 0.22), (0.80, 0.80))):
            slab(m, a - 0.08, b - 0.075, 0.385, a + 0.08, b + 0.075, 0.50, ("#d9a566", "#e6b679")[q], 0.01, 0.008, 1)
            slab(m, a - 0.018, b - 0.077, 0.39, a + 0.018, b + 0.077, 0.503, "#fff3d6", 0.003, 0.002, 1)
    # стрелка на передней и боковых стенках: вверх — забрать, вниз — отдать
    up = 1 if kind == "in" else -1
    cx, cz, y = (x0 + x1) / 2, 0.25, y1 + 0.004
    tri = [(-0.075, 0.0), (0.075, 0.0), (0.0, 0.06 * up)]
    stem = [(-0.026, 0.0), (0.026, 0.0), (0.026, -0.055 * up), (-0.026, -0.055 * up)]
    for shape in (tri, stem):
        face(m, [(cx + a, y, cz + b) for a, b in shape], "#ffffff", (0, 1, 0), 0.3)
        face(m, [(x1 + 0.004, 0.5 + a, cz + b) for a, b in shape], "#ffffff", (1, 0, 0), 0.3)
        face(m, [(x0 - 0.004, 0.5 + a, cz + b) for a, b in shape], "#ffffff", (-1, 0, 0), 0.3)


def coffee(m):
    slab(m, 0.06, 0.08, 0.04, 0.94, 0.55, 0.42, "#c98a54", 0.04, 0.015, glow=WOOD_X)
    slab(m, 0.09, 0.11, 0, 0.91, 0.52, 0.05, INK_2, 0.03, 0.01)
    for x in (0.09, 0.51):
        slab(m, x, 0.54, 0.08, x + 0.40, 0.562, 0.38, "#dda068", 0.03, 0.01, axis="y", glow=WOOD_Y)
        slab(m, x + (0.31 if x < 0.3 else 0.05), 0.555, 0.24, x + (0.35 if x < 0.3 else 0.09), 0.58, 0.33, "#fff6e6",
             0.008, 0.008, 1)
    slab(m, 0.03, 0.05, 0.42, 0.97, 0.60, 0.48, "#fffaf0", 0.06, 0.018, 3)
    z, red = 0.48, "#e5525c"                            # машина
    slab(m, 0.27, 0.10, z, 0.73, 0.50, z + 0.06, "#343d52", 0.06, 0.015, 3)
    slab(m, 0.29, 0.10, z + 0.05, 0.71, 0.27, z + 0.44, red, 0.05, 0.02, 3)
    slab(m, 0.26, 0.09, z + 0.34, 0.74, 0.50, z + 0.60, red, 0.08, 0.045, 4)
    slab(m, 0.25, 0.085, z + 0.36, 0.75, 0.507, z + 0.385, "#fff6e6", 0.08, 0.005, 4)
    slab(m, 0.31, 0.495, z + 0.42, 0.52, 0.512, z + 0.53, "#1f2740", 0.02, 0.005, axis="y")
    slab(m, 0.33, 0.508, z + 0.45, 0.46, 0.516, z + 0.47, "#8ef0ff", 0.005, 0.003, 1, "y", glow=0.9)
    slab(m, 0.33, 0.508, z + 0.485, 0.41, 0.516, z + 0.505, "#8ef0ff", 0.005, 0.003, 1, "y", glow=0.9)
    for i, c in enumerate((T.GOOD, "#ffb02e")):
        spin(m, (0.585 + i * 0.085, 0.49, z + 0.475), [(0.032, 0), (0.032, 0.022), (0, 0.026)], c, 12, "y", 0.5)
    spin(m, (0.5, 0.12 + 0.17, z + 0.60), [(0.13, -0.01), (0.15, 0.12), (0.155, 0.13)], "#7a4a2c", 18)     # зёрна
    spin(m, (0.5, 0.29, z + 0.72), [(0.16, 0), (0.16, 0.025), (0.05, 0.05), (0, 0.07)], "#343d52", 18)
    spin(m, (0.5, 0.38, z + 0.25), [(0.022, 0), (0.035, 0.03), (0.035, 0.10)], "#dfe4ec", 12)
    spin(m, (0.5, 0.38, z + 0.06), [(0, 0), (0.05, 0), (0.065, 0.11), (0.054, 0.11), (0.05, 0.09)], "#ffffff", 16)
    spin(m, (0.5, 0.38, z + 0.145), [(0.052, 0), (0, 0.001)], "#6b3f26", 16)
    for i in range(3):                                  # чистые чашки и банка печенья
        spin(m, (0.15, 0.24, z + i * 0.045), [(0, 0), (0.04, 0), (0.058, 0.09), (0.048, 0.09), (0, 0.03)],
             ("#8fd6f7", "#ffffff", "#ffd34e")[i], 14)
    spin(m, (0.86, 0.26, z), [(0, 0), (0.07, 0), (0.075, 0.12), (0.06, 0.14), (0, 0.14)], "#ffe2b8", 16)
    spin(m, (0.86, 0.26, z + 0.14), [(0.066, 0), (0.066, 0.025), (0.02, 0.035), (0.02, 0.055), (0, 0.06)], red, 16)
    for i in range(2):
        spin(m, (0.84 + i * 0.03, 0.46, z + i * 0.018), [(0, 0), (0.042, 0), (0.042, 0.018), (0, 0.02)], "#b9743c", 12)


def folder(m, kind):
    """Папка задачи: обложка, листы внутри и язычок."""
    col = T.TASK[kind]
    slab(m, -0.17, -0.115, 0, 0.17, 0.115, 0.014, darken(col, 0.12), 0.015, 0.005, 1)
    slab(m, -0.155, -0.10, 0.012, 0.165, 0.107, 0.034, "#ffffff", 0.008, 0.003, 1)
    slab(m, -0.17, -0.115, 0.032, 0.16, 0.115, 0.05, col, 0.015, 0.007, 1)
    slab(m, -0.15, 0.10, 0.02, -0.03, 0.135, 0.045, lighten(col, 0.25), 0.012, 0.006, 1)
    slab(m, -0.09, -0.04, 0.048, 0.09, 0.045, 0.053, "#ffffff", 0.01, 0.002, 1)


# ------------------------------------------------------------------ корабль с новым ботом и частицы
SHIP_PENCIL = (0.94, -0.02)      # карандаши-ускорители: насколько в стороны от середины и на какой высоте


def ship(m):
    """Корабль, собранный из самого офиса: корпус с лицом бота, крылья и киль из папок с задачами,
    вместо ракет два карандаша. Летит носом к -x, начало координат в середине корпуса."""
    coral, steel = "#ff7f6b", "#c3cad8"
    hull = Blob((0, 0, 0.06), (0.86, 0.56, 0.40), 2.5)
    hull.fill(m, SHELL, 40)
    nose = -math.pi / 2
    hull.patch(m, nose, 0.16, 1.02, 0.62, coral, 3.2, (0.030, 0.008), 0.80, 48, 4)      # рамка визора
    hull.patch(m, nose, 0.16, 0.91, 0.51, "#141b2e", 3.2, (0.012, 0.010), 0.0, 40, 5)
    for s in (-1, 1):
        hull.patch(m, nose + s * 0.30, 0.26, 0.11, 0.20, O.EYE, 2.4, (0.022, 0.020), 0, 20, 3, 0.9)     # глаза
        for i in range(2):                              # иллюминаторы
            az = s * (math.pi / 2 - 0.55 - i * 0.62) + (0 if s > 0 else math.pi)
            hull.patch(m, az, 0.12, 0.17, 0.17, steel, 2, (0.018, 0.0), 0.0, 20, 3)
            hull.patch(m, az, 0.12, 0.11, 0.11, "#8fdcf2", 2, (0.024, 0.022), 0.0, 18, 2, 0.4)
    hull.stroke(m, [(nose - 0.12 + i * 0.04, -0.03 - 0.07 * math.sin(i / 6 * math.pi)) for i in range(7)], 0.05,
                O.EYE, 0.022, 0.9)                      # улыбка
    side, z = SHIP_PENCIL
    for s, kind in ((-1, "doc"), (1, "code")):
        col = T.TASK[kind]

        def across(x0, y0, z0, x1, y1, z1, c, rad=0.03):
            slab(m, x0, min(s * y0, s * y1), z0, x1, max(s * y0, s * y1), z1, c, rad, 0.008, 2)
        across(-0.30, 0.40, -0.03, 0.50, side, 0.005, darken(col, 0.15))                 # крыло: папка с листами
        across(-0.26, 0.42, 0.005, 0.54, side, 0.045, "#ffffff", 0.015)
        across(-0.30, 0.40, 0.045, 0.46, side, 0.08, col)
        across(-0.16, 0.58, 0.08, 0.26, 0.76, 0.088, "#ffffff", 0.02)
        y = s * side
        tube(m, (-0.72, y, z), (0.62, y, z), 0.15, "#ffc53d", n=6)                       # карандаш
        tube(m, (-1.10, y, z), (-0.72, y, z), 0.045, "#f3d3a2", 0.15, n=6)
        tube(m, (-1.24, y, z), (-1.10, y, z), 0.002, "#39425f", 0.045, n=6)
        spin(m, (0, y, z), [(0.158, 0.62), (0.158, 0.66), (0.145, 0.68), (0.158, 0.70), (0.158, 0.76)], steel, 20, "x")
        spin(m, (0, y, z), [(0.142, 0.76), (0.142, 0.92), (0.10, 0.96), (0, 0.96)], "#ff8fa8", 20, "x")
    fin = T.TASK["design"]                              # киль: ещё одна папка
    slab(m, 0.36, -0.045, 0.30, 0.86, -0.015, 0.80, darken(fin, 0.15), 0.04, 0.008, 2, "y")
    slab(m, 0.39, -0.015, 0.30, 0.89, 0.015, 0.77, "#ffffff", 0.015, 0.006, 1, "y")
    slab(m, 0.36, 0.015, 0.30, 0.86, 0.045, 0.80, fin, 0.04, 0.008, 2, "y")
    spin(m, (-0.12, 0, 0.44), [(0.15, 0), (0.15, 0.03), (0.11, 0.05), (0.02, 0.06), (0.016, 0.22)], DARK, 18)
    ball(m, -0.12, 0, 0.70, 0.065, T.GOOD, 14, glow=0.8)                                 # лампочка, как у ботов
    spin(m, (0, 0, 0), [(0, -0.38), (0.30, -0.38), (0.36, -0.28)], "#3a4466", 30)        # люк
    spin(m, (0, 0, 0), [(0, -0.386), (0.22, -0.386)], "#7deaff", 26, glow=0.9)


def ship_engine(m):
    """Пламя за карандашами. Цвет задаёт кадр."""
    side, z = SHIP_PENCIL
    for s in (-1, 1):
        spin(m, (0, s * side, z), [(0.04, 0.96), (0.115, 1.02), (0.10, 1.12), (0, 1.42)], "#ffffff", 16, "x", 1.0)


def ship_beam(m):
    """Луч от люка до пола высотой 1."""
    spin(m, (0, 0, 0), [(0.62, 0), (0.24, 1)], "#ffffff", 30, glow=1)


def star(m):
    """Искра: четыре длинных луча крестом и два коротких, видна с любой стороны."""
    tips = [((1, 0, 0), 0.6), ((-1, 0, 0), 0.6), ((0, 1, 0), 0.6), ((0, -1, 0), 0.6), ((0, 0, 1), 1.4),
            ((0, 0, -1), 1.4)]
    for tip, ln in tips:
        i = max(range(3), key=lambda k: abs(tip[k]))
        base = []
        for a, b in ((1, 1), (-1, 1), (-1, -1), (1, -1)):
            q = [0.0, 0.0, 0.0]
            q[(i + 1) % 3], q[(i + 2) % 3] = a * 0.2, b * 0.2
            base.append(tuple(q))
        end = tuple(c * ln for c in tip)
        for p, q in zip(base, base[1:] + base[:1]):
            face(m, [end, p, q], "#ffffff", tuple(end[k] * 0.3 + p[k] + q[k] for k in range(3)), 0.9)


def wing(m):
    """Крыло бабочки: видно с обеих сторон, ось вдоль x."""
    for pts, col in ((((0.75, 0), (1.05, 0.85), (0.45, 1.15), (0.05, 0.1)), "#ffffff"),
                     (((0.1, 0), (0.25, 0.85), (-0.45, 0.95), (-0.55, 0.1)), "#d8dcec")):
        for side in (1, -1):
            face(m, [(x, y, 0.01 * side) for x, y in pts], col, (0, 0, side), 0.35)


def chip(m):
    """Кусочек конфетти."""
    slab(m, -1, -0.6, -0.12, 1, 0.6, 0.12, "#ffffff", 0.1, 0.05, 1, glow=0.25)


# ------------------------------------------------------------------ бот
HEAD_Z = 0.50                   # шея: вокруг неё голова кивает и поворачивается
SHOULDER = (0.235, 0.425)       # плечо: x и высота
LAMP_Z = 0.575                  # лампочка антенны над шеей
EYES_Z = 0.215
_HEAD = Blob((0, 0, 0.235), (0.335, 0.285, 0.245), 2.55)
_BODY = Blob((0, 0, 0.32), (0.225, 0.195, 0.20), 2.4)
SHELL, DARK = "#f7f9fd", "#2f3a52"
# какие из семи палочек цифры горят: верх, левый верх, правый верх, середина, левый низ, правый низ, низ
DIGITS = ("1110111", "0010010", "1011101", "1011011", "0111010", "1101011", "1101111", "1010010", "1111111", "1111011")


def bot_torso(m, color, num, feet, shell=SHELL):
    """Туловище с номером на груди; feet — вместе со ступнями (бот стоит)."""
    dark = DARK if shell == SHELL else darken(shell, 0.15)
    ball(m, 0, 0, 0.18, (0.165, 0.145, 0.09), dark, 14, 2.4)
    _BODY.fill(m, shell, 24)
    spin(m, (0, 0, 0.47), [(0.15, 0), (0.165, 0.02), (0.165, 0.045), (0.14, 0.06), (0, 0.06)], dark, 22)
    _BODY.patch(m, 0, 0.02, 0.62, 0.50, color, 3.2, (0.010, 0.0), n=24, rings=3)
    ink = darken(color, 0.62)
    digits = str(num)[-2:]
    for k, ch in enumerate(digits):
        ox = (k - (len(digits) - 1) / 2) * 0.46
        w, h = (0.19, 0.28) if len(digits) == 1 else (0.13, 0.25)
        L, R, z, b = ox - w, ox + w, 0.03, h
        seg = (((L, z + b), (R, z + b)), ((L, z + b), (L, z)), ((R, z + b), (R, z)), ((L, z), (R, z)),
               ((L, z), (L, z - b)),
               ((R, z), (R, z - b)), ((L, z - b), (R, z - b)))
        for on, (p, q) in zip(DIGITS[int(ch)], seg):
            if ch == "1":                               # единица стоит посередине
                p, q = (ox, p[1]), (ox, q[1])
            if on == "1":
                d = 0.065 / math.hypot(q[0] - p[0], q[1] - p[1])
                ex, ey = (q[0] - p[0]) * d, (q[1] - p[1]) * d
                mid = ((p[0] + q[0]) / 2, (p[1] + q[1]) / 2)
                _BODY.stroke(m, ((p[0] - ex, p[1] - ey), mid, (q[0] + ex, q[1] + ey)), 0.13, ink, 0.0135)
    slab(m, -0.135, -0.30, 0.19, 0.135, -0.15, 0.47, darken(color, 0.10), 0.06, 0.035, 3)       # ранец
    slab(m, -0.09, -0.312, 0.25, 0.09, -0.295, 0.41, dark, 0.03, 0.006, axis="y")
    for i in range(3):
        slab(m, -0.06, -0.320, 0.275 + i * 0.042, 0.06, -0.308, 0.297 + i * 0.042,
             T.GOOD if shell == SHELL else shell, 0.008,
             0.003, 1, "y", glow=0.7 if shell == SHELL else 0.0)
    if feet:
        for s in (-1, 1):
            stamp(m, proto(bot_foot, color, shell), s * 0.115, 0)


def bot_foot(m, color, shell=SHELL):
    dark = DARK if shell == SHELL else darken(shell, 0.15)
    tube(m, (0, 0, 0.07), (0, 0, 0.20), 0.05, dark, n=10)
    ball(m, 0, 0.035, 0.065, (0.095, 0.135, 0.070), darken(color, 0.06), 14, 2.6, floor=0.02)
    slab(m, -0.095, -0.10, 0, 0.095, 0.17, 0.035, dark, 0.09, 0.012, 4)


def bot_head(m, color, shell=SHELL):
    dark = DARK if shell == SHELL else darken(shell, 0.15)
    glass = "#141b2e" if shell == SHELL else darken(shell, 0.30)
    _HEAD.fill(m, color, 32)
    _HEAD.patch(m, 0, -0.06, 1.03, 0.66, lighten(color, 0.38), 3.4, (0.026, -0.002), 0.80, 36, 3)    # рамка визора
    _HEAD.patch(m, 0, -0.06, 0.92, 0.545, glass, 3.4, (0.012, 0.010), 0.0, 36, 4)
    if shell == SHELL:
        _HEAD.stroke(m, [(0.80 - i * 0.05, 0.30 + i * 0.012) for i in range(6)], 0.055, "#5c6d96", 0.014, 0.3)   # блик
        for s in (-1, 1):
            _HEAD.patch(m, s * 0.60, -0.30, 0.10, 0.065, "#ff7d9c", 2, (0.015, 0.014), 0, 12, 2,
                        0.45)           # румянец
    _HEAD.band(m, 0.20, 0.86, math.pi + 0.35, lighten(color, 0.62) if shell == SHELL else lighten(shell, 0.3))
    for s in (-1, 1):                                   # уши
        spin(m, (0, 0, 0.235), [(0, s * 0.31), (0.105, s * 0.31), (0.112, s * 0.335), (0.10, s * 0.365),
                                (0.07, s * 0.375), (0, s * 0.375)],
             darken(color, 0.12), 22, "x")
        spin(m, (0, 0, 0.235), [(0, s * 0.382), (0.052, s * 0.380), (0.058, s * 0.37)],
             shell if shell == SHELL else lighten(shell, 0.2), 16, "x")
    spin(m, (0, 0, 0.470), [(0.090, 0), (0.090, 0.022), (0.078, 0.034), (0.03, 0.040), (0.014, 0.046),
                             (0.012, 0.10)], dark, 16)


def bot_arm(m, side, color, shell=SHELL):
    """Рука от плеча вниз; поворот вокруг плеча поднимает её вперёд."""
    dark = DARK if shell == SHELL else darken(shell, 0.15)
    ball(m, 0, 0, 0, 0.062, color, 12)
    tube(m, (side * 0.012, 0, -0.03), (side * 0.045, 0, -0.15), 0.036, dark, n=10)
    ball(m, side * 0.05, 0, -0.17, (0.052, 0.056, 0.03), shell, 12, 2.4)
    ball(m, side * 0.05, 0.004, -0.215, (0.056, 0.064, 0.056), color, 12, 2.3)
    ball(m, side * 0.012, 0.035, -0.20, (0.022, 0.028, 0.03), color, 8)


def bot_arms(m, color):
    for s in (-1, 1):
        stamp(m, proto(bot_arm, s, color), s * SHOULDER[0], 0)


def bot_eyes(m, mood):
    """Лицо на визоре; высоты отсчитаны от EYES_Z, чтобы моргать сжатием. Цвет задаёт кадр."""
    white, w = "#ffffff", 0.085
    head = Blob((0, 0, 0.235 - EYES_Z), _HEAD.r, _HEAD.e)

    def line(pts, width=w):
        head.stroke(m, pts, width, white, 0.017, 1.0)

    def arc(x, y, rx, ry, a0, a1, width=w, n=8):
        line([(x + rx * math.cos(a0 + (a1 - a0) * i / n),
               y + ry * math.sin(a0 + (a1 - a0) * i / n)) for i in range(n + 1)], width)
    for s in (-1, 1):
        x = s * 0.36
        if mood == "happy":
            arc(x, -0.10, 0.145, 0.19, 0.25, math.pi - 0.25)
        elif mood == "tired":                           # полузакрытые глаза
            line(((x - 0.14, -0.06 + (0.03 if s > 0 else -0.03)), (x, -0.06),
                  (x + 0.14, -0.06 - (0.03 if s > 0 else -0.03))), 0.095)
        elif mood == "error":
            line(((x - 0.11, -0.14), (x, -0.02), (x + 0.11, 0.10)))
            line(((x - 0.11, 0.10), (x, -0.02), (x + 0.11, -0.14)))
        else:
            head.patch(m, x, -0.02, 0.150, 0.235, white, 2.5, (0.017, 0.015), 0.0, 20, 3, 1.0)
    if mood == "tired":
        arc(0, -0.40, 0.09, 0.07, 0.3, math.pi - 0.3, 0.05)
    elif mood == "error":
        line(((-0.15, -0.37), (-0.05, -0.31), (0.05, -0.37), (0.15, -0.31)), 0.05)
    else:
        arc(0, -0.27, 0.12, 0.09, math.pi + 0.25, math.tau - 0.25, 0.05)
