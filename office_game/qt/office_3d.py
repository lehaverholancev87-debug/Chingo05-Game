"""Офис в 3D: парящий остров из плиток, объёмные столы и боты, солнце и тени.

Сцену рисует видеокарта (gl3d.py), подписи поверх неё — QPainter.
Камера офиса (масштаб и сдвиг) двигает готовую перспективную картинку, а turn и pitch
поворачивают саму сцену, поэтому «Вписать», зум к курсору и выбор клетки работают как в 2D.
"""

import math
import random

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QFont, QImage, QMatrix4x4, QPainter, QVector3D

from .. import config as C
from . import gl3d as G
from . import office as O
from . import theme as T
from .gl3d import Draw, Mesh, place, tint
from .office import (INK, INK_2, PAPER, STEEL, THEMES, bot_color, darken, font, lighten, mix, pen, poly, qc, shade)
from .office_iso import SPRING_S, UNIT, IsoOfficeRenderer, ease_out_back

GW, GH = C.GRID_W, C.GRID_H
RING = 0.85                     # бортик вокруг клеток: на нём стоят растения и прочий декор
RING_Z = 0.10
BASE_Z = -0.75                  # низ острова
CENTER = (GW / 2, GH / 2, 0.0)
DIST = 34.0                     # от камеры до середины острова: дальше — слабее перспектива
CELL_PX = 44.0                  # размер клетки в середине острова при масштабе 100%
FOCAL = CELL_PX * DIST
TURN, PITCH = 0.40, 0.82        # обычный вид: поворот и наклон камеры, радианы
PITCH_MIN, PITCH_MAX = 0.35, 1.45
WORLD_W, WORLD_H = 1240.0, 1120.0
SUN = (0.42, 0.30, 0.86)        # откуда светит солнце
TOP_Z = 0.44                    # высота столешницы
FLAT = {"concrete": 0.02, "tiles": 0.05, "carpet": 0.0, "tech": 0.05, "marble": 0.05}    # разнобой цвета плиток


def _norm(v):
    ln = math.hypot(*v)
    return tuple(c / ln for c in v)


SUN = _norm(SUN)


# ------------------------------------------------------------------ модели
def _island(ti):
    """Остров: плитка на каждую клетку, бортик, основание и декор. Не меняется, пока не сменится ранг."""
    th = THEMES[ti]
    rnd = random.Random(sum(map(ord, th["name"])))
    m = Mesh()
    rim, acc = th["rim"], th["accent"]
    wood = th["floor"] in ("wood", "parquet")
    for y in range(GH):
        for x in range(GW):
            col = th["fa"] if (x + y) % 2 else th["fb"]
            if th["rug"] and 1 <= x < GW - 1 and 3 <= y <= 5:
                col = mix(col, th["rug"], 0.75)
            if wood:                                    # три доски на клетку, через одну поперёк
                for i in range(3):
                    a, b = 0.035 + i * 0.31, 0.035 + (i + 1) * 0.31 - 0.006
                    c = darken(col, rnd.uniform(0, 0.10))
                    z = rnd.uniform(-0.012, 0)
                    if th["floor"] == "parquet" and (x + y) % 2:
                        m.box(x + a, y + 0.035, -0.2, x + b, y + 0.965, z, c, 0.02)
                    else:
                        m.box(x + 0.035, y + a, -0.2, x + 0.965, y + b, z, c, 0.02)
            else:
                c = darken(col, rnd.uniform(0, FLAT[th["floor"]]))
                m.box(x + 0.02, y + 0.02, -0.2, x + 0.98, y + 0.98, 0, c, 0.045)
    r = RING
    m.box(-0.02, -0.02, -0.3, GW + 0.02, GH + 0.02, -0.12, darken(rim, 0.25), 0)      # тёмные швы между плитками
    side = mix(rim, acc, 0.12)
    for x0, y0, x1, y1 in ((-r, -r, GW + r, -0.03), (-r, GH + 0.03, GW + r, GH + r),
                           (-r, -0.03, -0.03, GH + 0.03), (GW + 0.03, -0.03, GW + r, GH + 0.03)):
        m.box(x0, y0, -0.34, x1, y1, RING_Z, side, 0.05)
    m.box(-r - 0.01, -r - 0.01, -0.42, GW + r + 0.01, GH + r + 0.01, -0.36, lighten(acc, 0.15), 0.01, glow=0.75)
    m.box(-r, -r, BASE_Z, GW + r, GH + r, -0.42, darken(rim, 0.18), 0.07)
    _decor(m, th, rnd)
    return m


def _decor(m, th, rnd):
    """Предметы на бортике; клетки офиса они не занимают."""
    mid = RING / 2
    spots = [(-mid, -mid), (GW + mid, -mid), (-mid, GH + mid), (GW + mid, GH + mid)]
    edge = [(x, -mid) for x in (2, 4.5, 9.5, 12)] + [(-mid, y) for y in (1.6, 7.2)] + \
           [(GW + mid, y) for y in (1.6, 7.2)] + [(x, GH + mid) for x in (3.2, 10.8)]
    z = RING_Z
    if th["name"] == "garage":
        for i, (x, y) in enumerate(spots + edge):
            if i % 3 == 2:
                _barrel(m, x, y, z)
            else:
                _crate(m, x, y, z, rnd)
        return
    for x, y in spots:
        if th["name"] == "top":
            _trophy(m, x, y, z)
        else:
            _tree(m, x, y, z, th["accent"], rnd)
    for i, (x, y) in enumerate(edge):
        if th["name"] in ("corp", "tech") and i % 3 == 1:
            _server(m, x, y, z, th["accent"])
        elif i % 3 == 2:
            _lamp(m, x, y, z)
        else:
            _bush(m, x, y, z, rnd)


def _crate(m, x, y, z, rnd):
    s = rnd.uniform(0.22, 0.29)
    c = darken(O.CARDBOARD, rnd.uniform(0, 0.12))
    m.box(x - s, y - s, z, x + s, y + s, z + 2 * s, c, 0.025)
    m.box(x - s * 0.18, y - s - 0.004, z + 0.02, x + s * 0.18, y + s + 0.004, z + 2 * s + 0.006, lighten(c, 0.3), 0.004)
    if rnd.random() < 0.5:
        k = s * 0.62
        m.box(x - k, y - k, z + 2 * s, x + k, y + k, z + 2 * s + 2 * k, lighten(c, 0.1), 0.02)


def _barrel(m, x, y, z):
    m.lathe((x, y, z), [(0, 0), (0.22, 0), (0.26, 0.17), (0.26, 0.40), (0.22, 0.57), (0, 0.57)], "#4f86c6", 20)
    for h in (0.12, 0.42):
        m.lathe((x, y, z + h), [(0.24, 0), (0.275, 0), (0.275, 0.04), (0.24, 0.04)], darken("#4f86c6", 0.35), 20)


def _tree(m, x, y, z, pot, rnd):
    m.lathe((x, y, z), [(0, 0), (0.20, 0), (0.27, 0.26), (0.23, 0.26), (0.22, 0.22), (0, 0.22)], pot, 20)
    m.lathe((x, y, z + 0.2), [(0.05, 0), (0.035, 0.4)], "#7a5a3e", 8)
    for dx, dy, dz, r in ((0, 0, 0.82, 0.34), (0.13, 0.08, 0.62, 0.26), (-0.14, -0.05, 0.64, 0.25), (0.0, 0.0, 1.1, 0.22)):
        m.ellipsoid((x + dx, y + dy, z + dz), (r, r, r * 0.88), mix(O.LEAF, "#8ed65f", rnd.uniform(0.1, 0.6)), 14)


def _bush(m, x, y, z, rnd):
    for _ in range(3):
        r = rnd.uniform(0.15, 0.24)
        m.ellipsoid((x + rnd.uniform(-0.18, 0.18), y + rnd.uniform(-0.10, 0.10), z + r * 0.7), (r, r, r * 0.9),
                    mix(O.LEAF, "#8ed65f", rnd.uniform(0, 0.6)), 12)


def _lamp(m, x, y, z):
    m.lathe((x, y, z), [(0, 0), (0.13, 0), (0.13, 0.05), (0.03, 0.08), (0.03, 0.95)], INK_2, 14)
    m.ellipsoid((x, y, z + 1.06), (0.15, 0.15, 0.15), "#ffe9b0", 16, glow=0.9)


def _server(m, x, y, z, acc):
    m.box(x - 0.24, y - 0.24, z, x + 0.24, y + 0.24, z + 0.95, INK_2, 0.03)
    for i in range(4):
        h = z + 0.16 + i * 0.2
        m.box(x - 0.255, y - 0.17, h, x + 0.255, y + 0.17, h + 0.035, lighten(acc, 0.2), 0.004, glow=1)
        m.box(x - 0.17, y - 0.255, h, x + 0.17, y + 0.255, h + 0.035, lighten(acc, 0.2), 0.004, glow=1)


def _trophy(m, x, y, z):
    m.box(x - 0.19, y - 0.19, z, x + 0.19, y + 0.19, z + 0.24, "#5e4f38", 0.03)
    m.lathe((x, y, z + 0.24), [(0, 0), (0.13, 0), (0.13, 0.04), (0.035, 0.09), (0.035, 0.24), (0.12, 0.30), (0.20, 0.46),
                               (0.22, 0.64), (0.19, 0.64), (0.16, 0.46), (0, 0.36)], T.GOLD, 24)


def _desk(ti, kind):
    wood, col = THEMES[ti]["desk"], T.TASK[kind]
    m, z = Mesh(), TOP_Z
    m.box(0.10, 0.12, 0, 0.17, 0.58, z - 0.06, darken(wood, 0.25), 0.015)
    m.box(0.62, 0.12, 0, 0.90, 0.58, z - 0.06, lighten(wood, 0.15), 0.02)
    for i in range(2):                                  # ящики цвета задачи
        h = 0.05 + i * 0.165
        m.box(0.645, 0.57, h, 0.875, 0.60, h + 0.14, darken(col, 0.05), 0.015)
        m.box(0.72, 0.60, h + 0.06, 0.80, 0.615, h + 0.085, "#ffffff", 0.004)
    m.box(0.04, 0.06, z - 0.07, 0.96, 0.67, z, wood, 0.03)
    # монитор
    m.box(0.40, 0.19, z, 0.68, 0.35, z + 0.025, STEEL, 0.01)
    m.box(0.51, 0.22, z, 0.57, 0.27, z + 0.16, STEEL, 0.01)
    m.box(0.17, 0.19, z + 0.10, 0.91, 0.26, z + 0.60, INK_2, 0.03)
    # клавиатура и мышь
    m.box(0.32, 0.43, z, 0.67, 0.56, z + 0.025, PAPER, 0.012)
    m.ellipsoid((0.77, 0.50, z + 0.01), (0.035, 0.055, 0.03), col, 10)
    if kind == "doc":
        for i in range(4):
            m.box(0.08 + (i % 2) * 0.015, 0.36, z + i * 0.028, 0.25 + (i % 2) * 0.015, 0.57, z + (i + 1) * 0.028,
                  PAPER if i % 2 else lighten(col, 0.5), 0.006)
    elif kind == "code":
        m.lathe((0.17, 0.48, z), [(0, 0), (0.055, 0), (0.06, 0.13), (0.048, 0.13), (0.045, 0.11), (0, 0.11)], col, 16)
    elif kind == "design":
        m.box(0.07, 0.36, z, 0.28, 0.58, z + 0.02, INK_2, 0.008)
        for i, c in enumerate(("#ff6b6b", "#ffd166", "#4ecdc4")):
            m.lathe((0.12 + i * 0.055, 0.47, z + 0.02), [(0.02, 0), (0.02, 0.10), (0, 0.13)], c, 8)
    else:
        m.box(0.06, 0.34, z, 0.22, 0.58, z + 0.36, INK_2, 0.02)
    return m


def _bot(color):
    """Робот ростом чуть больше клетки, лицом к +y. Точка (0, 0, 0) — на полу под ним."""
    m = Mesh()
    white, dark = "#f4f6fb", "#2b3344"
    for s in (-1, 1):
        m.ellipsoid((s * 0.13, 0.03, 0.07), (0.10, 0.14, 0.075), dark, 14)                   # ступни
        m.lathe((s * 0.29, 0, 0.72), [(0, -0.05), (0.09, -0.05), (0.105, 0), (0.09, 0.05), (0, 0.05)],
                darken(color, 0.12), 16, axis="x")                                         # уши
        m.ellipsoid((s * 0.315, 0.04, 0.37), (0.06, 0.075, 0.13), color, 12)                # руки
    m.lathe((0, 0, 0), [(0, 0.10), (0.16, 0.11), (0.235, 0.17), (0.265, 0.27), (0.27, 0.40), (0.245, 0.50)], white, 28)
    m.lathe((0, 0, 0), [(0.20, 0.49), (0.255, 0.50), (0.255, 0.54), (0.20, 0.55)], dark, 28)    # шея
    m.lathe((0, 0, 0), [(0.20, 0.54), (0.28, 0.56), (0.31, 0.64), (0.31, 0.78), (0.28, 0.88), (0.20, 0.96), (0.10, 1.0),
                        (0, 1.01)], color, 40)
    m.ellipsoid((0, 0.13, 0.735), (0.275, 0.245, 0.165), "#161c2b", 40)                    # визор
    m.box(-0.15, -0.34, 0.20, 0.15, -0.20, 0.46, darken(color, 0.18), 0.04)                # рюкзак
    m.box(-0.10, 0.20, 0.24, 0.10, 0.285, 0.43, color, 0.03)                               # табличка номера
    m.lathe((0, 0, 1.0), [(0.022, 0), (0.016, 0.13)], STEEL, 8)
    return m


def _tray(kind):
    acc = T.ACCENT if kind == "in" else T.GOOD
    x0, x1 = (0.08, 0.66) if kind == "in" else (0.34, 0.92)
    m = Mesh()
    m.box(x0, 0.08, 0, x1, 0.92, 0.36, darken(acc, 0.12), 0.04)
    m.box(x0 - 0.03, 0.05, 0.36, x1 + 0.03, 0.95, 0.42, PAPER, 0.02)
    m.box(x0 + 0.05, 0.13, 0.40, x1 - 0.05, 0.87, 0.425, mix(acc, INK, 0.45), 0.004)
    return m


def _coffee():
    m = Mesh()
    m.box(0.08, 0.06, 0, 0.92, 0.56, 0.44, "#8a6a52", 0.03)
    m.box(0.05, 0.03, 0.44, 0.95, 0.60, 0.50, PAPER, 0.02)
    m.box(0.24, 0.10, 0.50, 0.76, 0.26, 1.08, "#c9505a", 0.03)
    m.box(0.24, 0.10, 0.50, 0.76, 0.50, 0.56, INK_2, 0.02)
    m.box(0.22, 0.08, 0.86, 0.78, 0.50, 1.12, "#d95f68", 0.05)
    m.box(0.29, 0.49, 0.94, 0.53, 0.515, 1.05, INK, 0.008)
    for i, c in enumerate((T.GOOD, T.WARN)):
        m.ellipsoid((0.61 + i * 0.09, 0.505, 1.0), (0.028, 0.02, 0.028), c, 10, glow=0.8)
    m.lathe((0.5, 0.38, 0.76), [(0.03, 0), (0.04, 0.10)], STEEL, 12)
    m.lathe((0.5, 0.38, 0.56), [(0, 0), (0.05, 0), (0.065, 0.12), (0.05, 0.12), (0.045, 0.10), (0, 0.10)], "#ffffff", 16)
    return m


def _slot():
    """Место под новый стол: рамка и плюс."""
    m, c = Mesh(), "#ffffff"
    for a in (0.12, 0.70):
        for b in (0.12, 0.84):
            m.box(a, b, 0, a + 0.18, b + 0.04, 0.012, c, 0.004)
            m.box(b, a, 0, b + 0.04, a + 0.18, 0.012, c, 0.004)
    m.box(0.36, 0.475, 0, 0.64, 0.525, 0.012, c, 0.004)
    m.box(0.475, 0.36, 0, 0.525, 0.64, 0.012, c, 0.004)
    return m


def _frame():
    m = Mesh()
    m.box(0.07, 0.07, 0.012, 0.93, 0.93, 0.016, "#ffffff", 0)
    return m


def _border():
    m = Mesh()
    for a, b in ((0.03, 0.09), (0.91, 0.97)):
        m.box(0.03, a, 0.012, 0.97, b, 0.05, "#ffffff", 0.01)
        m.box(a, 0.03, 0.012, b, 0.97, 0.05, "#ffffff", 0.01)
    return m


SHAPES = {
    "ball": lambda: Mesh().ellipsoid((0, 0, 0), (1, 1, 1), "#ffffff", 16),
    "glow": lambda: Mesh().ellipsoid((0, 0, 0), (1, 1, 1), "#ffffff", 16, glow=1),
    "card": lambda: Mesh().box(0, -0.004, 0, 1, 0, 1, "#ffffff", 0, glow=1),
    "photo": lambda: Mesh().picture(((0, 0, 1), (1, 0, 1), (1, 0, 0), (0, 0, 0)), (0, 1, 0), glow=0.55),
    "coin": lambda: Mesh().lathe((0, 0, 0), [(0, -0.03), (0.13, -0.03), (0.13, -0.045), (0.17, -0.045), (0.18, -0.03),
                                            (0.18, 0.03), (0.17, 0.045), (0.13, 0.045), (0.13, 0.03), (0, 0.03)],
                                 T.GOLD, 28, axis="y", glow=0.25),
    "ring": lambda: Mesh().lathe((0, 0, 0), [(0.90, 0), (0.93, 0.03), (0.97, 0.03), (1.0, 0)], "#ffffff", 40, glow=1),
    "folder": lambda: Mesh().box(-0.17, -0.12, 0, 0.17, 0.12, 0.05, "#ffffff", 0.012)
                            .box(-0.12, -0.05, 0.05, 0.12, 0.05, 0.054, "#ffffff", 0, glow=0.6),
    "cup": lambda: Mesh().lathe((0, 0, 0), [(0, 0), (0.045, 0), (0.06, 0.12), (0.045, 0.12), (0, 0.10)], "#ffffff", 14),
    "slot": _slot, "tile": _frame, "border": _border, "coffee": _coffee,
}


# ------------------------------------------------------------------ рисовальщик
class Office3DRenderer(IsoOfficeRenderer):
    WORLD_W = WORLD_W
    WORLD_H = WORLD_H

    def __init__(self, dev=None):
        super().__init__()
        self.dev = dev or G.device()
        self.lost = False               # видеокарта перестала отвечать: офис пора рисовать по-старому
        self._facing = {}               # id бота -> куда смотрит сейчас (угол)
        self._last_t = None
        self.set_view(TURN, PITCH)

    # --- камера ---
    def set_view(self, turn, pitch):
        self.turn = math.remainder(turn, math.tau)
        self.pitch = max(PITCH_MIN, min(PITCH_MAX, pitch))
        st, ct, sp, cp = math.sin(self.turn), math.cos(self.turn), math.sin(self.pitch), math.cos(self.pitch)
        self.right = (ct, -st, 0.0)
        self.up = (-sp * st, -sp * ct, cp)
        self.fwd = (-cp * st, -cp * ct, -sp)
        self.eye = tuple(CENTER[i] - self.fwd[i] * DIST for i in range(3))

    def project(self, x, y, z=0.0):
        d = (x - self.eye[0], y - self.eye[1], z - self.eye[2])
        a, b, c = (sum(v[i] * d[i] for i in range(3)) for v in (self.right, self.up, self.fwd))
        return WORLD_W / 2 + FOCAL * a / c, WORLD_H / 2 - FOCAL * b / c

    def at(self, gx, gy, z=0.0):
        return self.project(gx, gy, z / UNIT)

    def cell_center(self, x, y):
        return self.project(x + 0.5, y + 0.5)

    def cell_at(self, x, y):
        """Клетка под точкой картинки: луч из камеры до пола."""
        a, b = (x - WORLD_W / 2) / FOCAL, (WORLD_H / 2 - y) / FOCAL
        d = tuple(self.fwd[i] + self.right[i] * a + self.up[i] * b for i in range(3))
        if d[2] >= -1e-6:
            return None
        k = -self.eye[2] / d[2]
        cell = math.floor(self.eye[0] + d[0] * k), math.floor(self.eye[1] + d[1] * k)
        return cell if 0 <= cell[0] < GW and 0 <= cell[1] < GH else None

    @property
    def room(self):
        """Границы острова на картинке при нынешнем повороте."""
        pts = [self.project(x, y, z) for x in (-RING, GW + RING) for y in (-RING, GH + RING) for z in (BASE_Z, 0.9)]
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        return min(xs), min(ys), max(xs), max(ys)

    def _view_proj(self, k, tx, ty, vw, vh):
        """Матрица кадра: перспектива сцены, сдвинутая и увеличенная, как просит камера офиса."""
        sx, sy = 2 * k * FOCAL / vw, 2 * k * FOCAL / vh
        ox, oy = 2 * (tx + k * WORLD_W / 2) / vw - 1, 1 - 2 * (ty + k * WORLD_H / 2) / vh
        near, far = DIST - 13, DIST + 13
        za, zb = (far + near) / (far - near), -2 * far * near / (far - near)
        rows = [[self.right[i] * sx + self.fwd[i] * ox for i in range(3)],
                [self.up[i] * sy + self.fwd[i] * oy for i in range(3)],
                [self.fwd[i] * za for i in range(3)], list(self.fwd)]
        for r, extra in zip(rows, (0, 0, zb, 0)):
            r.append(extra - sum(r[i] * self.eye[i] for i in range(3)))
        return QMatrix4x4(*[v for r in rows for v in r])

    @staticmethod
    def _sun_proj():
        m, v = QMatrix4x4(), QMatrix4x4()
        m.ortho(-9.6, 9.6, -9.6, 9.6, 1, 40)
        v.lookAt(QVector3D(*(CENTER[i] + SUN[i] * 20 for i in range(3))), QVector3D(*CENTER), QVector3D(0, 1, 0))
        return m * v

    # --- кадр ---
    def paint(self, p, world, frac, t, hover=None):
        p.save()
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform | QPainter.TextAntialiasing)
        self._update_scale(p, t)
        self.dt = min(0.1, max(0.0, t - self._last_t)) if self._last_t is not None else 1.0
        self._last_t = t
        tick = world.tick + frac
        self._track_desks(world, t)
        solid, clear, lights, heads = self._scene(world, frac, t, tick, hover)
        self._draw_scene(p, solid, clear, lights)

        self._iso_labels(p, world)
        for b in world.bots:
            self._status(p, world, b, heads[b.id], t)
        for b in world.bots:
            if b.speech and b.speech_until > world.tick:
                x, y = self.project(*heads[b.id])
                self._iso_bubble(p, b, x, y - 14)
        self._iso_floaters(p, world, tick)
        p.save()
        p.translate((WORLD_W - O.WORLD_W) / 2, max(0.0, self.room[1] - 20))
        self._banner(p, world, tick)
        p.restore()
        p.restore()

    def _draw_scene(self, p, solid, clear, lights):
        dev, tr = p.device(), p.worldTransform()
        vw, vh, dpr = dev.width(), dev.height(), dev.devicePixelRatioF()
        if isinstance(dev, QImage):                     # у картинки размер в пикселях, у окна — в точках
            vw, vh = vw / dpr, vh / dpr
        s = dpr * min(1.0, math.sqrt(G.MAX_PIXELS / max(1.0, vw * vh * dpr * dpr)))
        img = self.dev.render(max(1, round(vw * s)), max(1, round(vh * s)),
                              self._view_proj(tr.m11(), tr.dx(), tr.dy(), vw, vh), self.eye,
                              self._sun_proj(), SUN, solid, clear, lights)
        if img is None:
            self.lost = True
            return
        p.save()
        p.resetTransform()
        p.drawImage(QRectF(0, 0, vw, vh), img)
        p.restore()

    def _shape(self, name):
        return self.dev.mesh(("shape", name), SHAPES[name])

    def _scene(self, world, frac, t, tick, hover):
        ti = max(0, min(world.rank_index, len(THEMES) - 1))
        dev, shape = self.dev, self._shape
        solid = [Draw(dev.mesh(("island", ti), lambda: _island(ti)), gloss=0.12)]
        clear, lights = [], []
        for x, y in C.DESK_SLOTS[len(world.desks):]:
            clear.append(Draw(shape("slot"), place(x, y, 0.004), tint(mix(THEMES[ti]["rim"], INK, 0.3), 0.6), gloss=0))
        for desk in world.desks:
            self._add_desk(solid, lights, ti, desk, t)
        self._add_trays(solid, clear, world, tick, t)
        x, y = C.COFFEE_POS
        solid.append(Draw(shape("coffee"), place(x, y), gloss=0.6))
        for i in range(3):                              # пар
            ph = (t * 0.5 + i / 3) % 1
            clear.append(Draw(shape("glow"), place(x + 0.5 + math.sin(ph * 6 + i) * 0.04, y + 0.38, 0.72 + ph * 0.75,
                                                   scale=0.03 + ph * 0.07),
                              tint("#ffffff", 0.40 * math.sin(ph * math.pi))))
        heads = {}
        cells = {(d.x, d.y) for d in world.desks}
        for b in world.bots:
            heads[b.id] = self._add_bot(solid, clear, lights, b, frac, t, cells)
        for i in self._facing.keys() - heads.keys():
            del self._facing[i]
        if hover:
            clear.append(Draw(shape("tile"), place(*hover), tint(T.ACCENT, 0.35), gloss=0))
            clear.append(Draw(shape("border"), place(*hover), tint(lighten(T.ACCENT, 0.2), 0.95), gloss=0))
        return solid, clear, lights, heads

    @staticmethod
    def _working(user):
        return user is not None and user.cmd is not None and user.cmd.name == "work" and user.cmd.result is None

    def _add_desk(self, solid, lights, ti, desk, t):
        born, k = self._desk_born.get((desk.x, desk.y)), 1.0
        if born is not None:                            # новый стол выпрыгивает из пола
            age = (t - born) / SPRING_S
            if 0 <= age < 1:
                k = max(0.02, ease_out_back(age))
            else:
                self._desk_born[(desk.x, desk.y)] = None
        base = place(desk.x + 0.5, desk.y + 0.5, scale=k) * place(-0.5, -0.5)
        kind, col = desk.kind, T.TASK[desk.kind]
        solid.append(Draw(self.dev.mesh(("desk", ti, kind), lambda: _desk(ti, kind)), base, gloss=0.35))

        x0, z0, w, h, y = 0.20, TOP_Z + 0.13, 0.68, 0.44, 0.263
        working = self._working(desk.user)
        card = self._shape("card")

        def bar(x, z, bw, bh, color, a=1.0, dy=0.0):
            solid.append(Draw(card, base * place(x, y + dy, z, scale=(bw, 1.0, bh)), tint(color, a), shadow=False, gloss=0))
        if working:
            bar(x0, z0, w, h, mix(col, INK, 0.15))
            step = 0.075
            off, seed = (t * 0.17) % step, int(t * 0.17 / step) + desk.x * 7
            for i in range(5):                          # строчки «кода» бегут вверх
                z = z0 + h - 0.05 - i * step + off
                if z > z0 + h - 0.03:
                    continue
                rnd = random.Random((seed + i) * 131 + desk.y)
                ind = rnd.choice((0, 0, 0.05, 0.1))
                bar(x0 + 0.05 + ind, z, rnd.uniform(0.15, 0.46), 0.028, "#ffffff", dy=0.003)
            c = desk.user.cmd
            pr = max(0.0, min(1.0, 1 - c.left / c.total)) if c.total else 0
            bar(x0 + 0.04, z0 + 0.03, w - 0.08, 0.045, darken(col, 0.6), dy=0.003)
            bar(x0 + 0.04, z0 + 0.03, max(0.02, (w - 0.08) * pr), 0.045, "#ffffff", dy=0.006)
            lights.append(((desk.x + 0.54, desk.y + 0.55, 0.85), 1.3, col))
        else:
            tex = self.dev.texture(("screen", kind), lambda: self._label(
                O.SHORT[kind], 136, 88, lighten(col, 0.45), mix(col, INK, 0.60), 46))
            solid.append(Draw(self._shape("photo"), base * place(x0, y, z0, scale=(w, 1.0, h)), tex=tex, shadow=False,
                              gloss=0))
            if desk.claimed_by is not None:
                solid.append(Draw(self._shape("glow"), base * place(0.84, 0.265, z0 + h - 0.05, scale=0.022), tint(T.WARN)))
        if kind == "ai":                                # огоньки сервера
            for i in range(4):
                on = (int(t * 8) + i * 3) % 5 < 3 if working else i == 0
                bar(0.09, TOP_Z + 0.06 + i * 0.075, 0.10, 0.025, lighten(col, 0.35) if on else "#59647a", dy=0.322)

    @staticmethod
    def _label(text, w, h, fg, bg, px):
        img = QImage(w, h, QImage.Format_ARGB32_Premultiplied)
        img.fill(qc(bg) if bg else 0)
        q = QPainter(img)
        q.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        q.setFont(font(px, QFont.Bold))
        q.setPen(qc(fg))
        q.drawText(QRectF(0, 0, w, h), Qt.AlignCenter, text)
        q.end()
        return img

    def _folder_at(self, solid, kind, model):
        solid.append(Draw(self._shape("folder"), model, tint(T.TASK[kind])))

    def _add_trays(self, solid, clear, world, tick, t):
        for kind, (x, y) in (("in", C.INBOX_POS), ("out", C.OUTBOX_POS)):
            solid.append(Draw(self.dev.mesh(("tray", kind), lambda k=kind: _tray(k)), place(x, y), gloss=0.35))
        x, y = C.INBOX_POS
        for i, task in enumerate(world.inbox[:C.INBOX_CAPACITY]):
            self._folder_at(solid, task.kind, place(x + 0.37, y + 0.24 + (i % 3) * 0.26, 0.43 + (i // 3) * 0.056,
                                                    turn=((i * 37) % 7 - 3) * 0.05))
        if len(world.inbox) >= C.INBOX_CAPACITY:
            clear.append(Draw(self._shape("border"), place(x, y, 0.004), tint(T.BAD, 0.55 + 0.4 * math.sin(t * 6)), gloss=0))
        x, y = C.OUTBOX_POS
        solid.append(Draw(self._shape("coin"), place(x + 0.63, y + 0.5, 0.80 + math.sin(t * 2) * 0.05, turn=t * 1.3),
                          gloss=1.0))
        recent = [f for f in world.floaters if tick - f["born"] < 16]
        if recent:                                      # волна по полу при сдаче задачи
            age = max(0.0, (tick - recent[-1]["born"]) / 16)
            for delay in (0.0, 0.25):
                a = (age - delay) / (1 - delay)
                if 0 < a < 1:
                    r = 0.6 + a
                    clear.append(Draw(self._shape("ring"), place(x + 0.5, y + 0.5, RING_Z + 0.02, scale=(r, r, 1.0)),
                                      tint(T.GOLD, 0.9 * (1 - a))))

    # --- боты ---
    def _turn_to(self, b, dirv):
        """Плавный поворот туда, куда бот идёт; стоя он смотрит, куда смотрел."""
        now = self._facing.get(b.id, 0.0)
        if dirv != (0, 0):
            want = math.atan2(-dirv[0], dirv[1])
            now += math.remainder(want - now, math.tau) * (1 - math.exp(-self.dt * 14))
        self._facing[b.id] = now
        return now

    def _add_bot(self, solid, clear, lights, b, frac, t, cells):
        """Добавляет бота в кадр и возвращает точку над его головой."""
        bx, by, dirv, prog = self._bot_pos(b, frac)
        x, y = self._stand(b, bx, by, prog, cells)
        c = b.cmd
        active = c is not None and c.result is None
        working, drinking, tired = active and c.name == "work", active and c.name == "drink", b.energy <= 0
        turn = self._turn_to(b, dirv)
        lift, sz, roll, lean = 0.0, 1.0, 0.0, 0.0
        if prog is not None:                            # вразвалочку, с подскоком
            hop = abs(math.sin(prog * math.pi * 2))
            lift, sz = hop * 0.10, 0.97 + hop * 0.06
            roll, lean = 5 * math.sin(prog * math.pi * 2), -6 * math.sin(prog * math.pi)
        elif working:
            sz = 1 + math.sin(t * 14 + b.id) * 0.012
        elif tired:
            lean = -9.0
        else:
            sz = 1 + math.sin(t * 2.4 + b.id * 1.7) * 0.015
        color = bot_color(b.color)
        if b.error:
            color = mix(color, T.BAD, 0.35)
        sxy = 1.5 - sz / 2
        m = place(x, y, lift, turn, (sxy, sxy, sz), roll, lean)
        solid.append(Draw(self.dev.mesh(("bot", color), lambda: _bot(color)), m, gloss=0.8))
        num = self.dev.texture(("num", b.id, color), lambda: self._label(str(b.id), 64, 64, darken(color, 0.65), None, 50))
        solid.append(Draw(self._shape("photo"), m * place(-0.085, 0.289, 0.25, scale=(0.17, 1.0, 0.17)), tex=num,
                          shadow=False, gloss=0))
        # глаза
        eye = O.EYE_ERR if b.error else O.EYE_TIRED if tired else O.EYE
        look = 0.0 if active else max(-1.0, min(1.0, math.sin(t * 0.45 + b.id * 2.1) * 1.6)) * 0.025
        blink = (t + b.id * 0.83) % 4.3 < 0.13
        for s in (-1, 1):
            solid.append(Draw(self._shape("glow"), m * place(s * 0.09 + look, 0.347, 0.775,
                                                             scale=(0.038, 0.018, 0.008 if blink else 0.02 if tired else 0.058)),
                              tint(eye), shadow=False))
        # лампочка на антенне
        light = (T.BAD if b.error else O.LIGHT_WORK if working else O.LIGHT_DRINK if drinking
                 else O.EYE_TIRED if tired else O.LIGHT_IDLE)
        pulse = 0.1 if tired else 0.5 + 0.5 * math.sin(t * (5 if working else 2.4) + b.id)
        lamp = m * place(0, 0, 1.16)
        solid.append(Draw(self._shape("glow"), lamp * place(scale=0.05), tint(lighten(light, 0.25))))
        clear.append(Draw(self._shape("glow"), lamp * place(scale=0.075 + 0.03 * pulse), tint(light, 0.15 + 0.2 * pulse)))
        if b.error:
            lights.insert(0, ((x, y, 1.5), 1.2 + 0.8 * math.sin(t * 6), T.BAD))
        if b.task is not None and not working:          # папка в руках (за работой она на экране)
            self._folder_at(solid, b.task.kind, m * place(0, 0.40, 0.36, pitch=35))
        if drinking:
            solid.append(Draw(self._shape("cup"), m * place(0.24, 0.32, 0.44), tint("#ffffff")))
        return x, y, 1.28 + lift

    def _status(self, p, world, b, head, t):
        """Полоска энергии над головой и значки: устал, ошибка, задача готова."""
        x, y = self.project(*head)
        tired = b.energy <= 0
        e = max(0.0, min(1.0, b.energy / world.max_energy)) if world.max_energy else 0
        col = T.GOOD if e > 0.5 else (O.LIGHT_DRINK if e > 0.2 else T.BAD)
        bar = QRectF(x - 12, y - 6, 24, 3.4)
        p.setPen(Qt.NoPen)
        p.setBrush(shade(0.6))
        p.drawRoundedRect(bar.adjusted(-1, -1, 1, 1), 2.7, 2.7)
        if e > 0:
            p.setBrush(qc(col))
            p.drawRoundedRect(QRectF(bar.left(), bar.top(), max(3.4, bar.width() * e), bar.height()), 1.7, 1.7)
        if tired:
            for i, s in enumerate(("z", "Z")):
                ph = (t * 0.5 + i * 0.5) % 1
                p.setFont(font(9 + i * 3, QFont.Bold))
                p.setPen(qc("#dfe8ff", math.sin(ph * math.pi)))
                p.drawText(QRectF(x - 24 - ph * 5, y - 12 - ph * 14, 14, 14), Qt.AlignCenter, s)
        if b.error:
            p.setPen(pen("#ffffff", 1.2))
            p.setBrush(qc(T.BAD))
            p.drawEllipse(QPointF(x + 20, y - 4), 6, 6)
            p.setFont(font(9, QFont.Black))
            p.drawText(QRectF(x + 14, y - 10.5, 12, 12), Qt.AlignCenter, "!")
        elif b.task is not None and b.task.done:
            p.setPen(pen("#ffffff", 1.2))
            p.setBrush(qc(T.GOOD))
            p.drawEllipse(QPointF(x + 19, y - 4), 4.6, 4.6)
            p.setBrush(Qt.NoBrush)
            p.drawPolyline(poly(x + 17, y - 3.8, x + 18.6, y - 2.2, x + 21.2, y - 5.4))
