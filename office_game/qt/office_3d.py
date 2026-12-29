"""Офис в 3D: парящий остров из плиток, объёмные столы и боты, солнце и тени.

Сцену рисует видеокарта (gl3d.py), подписи поверх неё — QPainter.
Камера офиса (масштаб и сдвиг) двигает готовую перспективную картинку, а turn и pitch
поворачивают саму сцену, поэтому «Вписать», зум к курсору и выбор клетки работают как в 2D.
"""

import functools
import math
import random

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QFont, QImage, QMatrix4x4, QPainter, QVector3D

from .. import config as C
from ..i18n import language
from . import gl3d as G
from . import models_3d as M
from . import office as O
from . import moments as N
from . import theme as T
from .gl3d import Draw, Mesh, place, tint
from .glview import Canvas
from .office import INK, THEMES, bot_color, darken, font, lighten, mix, pen, poly, qc, shade
from .office_iso import SPRING_S, UNIT, IsoOfficeRenderer, ease_out_back

GW, GH = C.GRID_W, C.GRID_H
CENTER = (GW / 2, GH / 2, 0.0)
DIST = 34.0                     # от камеры до середины острова: дальше — слабее перспектива
CELL_PX = 44.0                  # размер клетки в середине острова при масштабе 100%
FOCAL = CELL_PX * DIST
TURN, PITCH = 0.32, 0.76        # обычный вид: поворот и наклон камеры, радианы
PITCH_MIN, PITCH_MAX = 0.35, 1.45
WORLD_W, WORLD_H = 1240.0, 1120.0
SUN = (-0.50, 0.36, 0.86)       # откуда светит солнце: слева-спереди, тени ложатся вправо и назад
CLEAR = 0.36                    # ближе бот к мебели не подходит: иначе ранец и руки уйдут в стенку
APART = 0.74                    # и друг к другу тоже
FLY_S = 0.26                    # сколько папка летит из лотка в руки и обратно
BREW = 0.42                     # какую долю перерыва кофе наливается
DECOR_Z = 1.55                  # самые высокие предметы сзади и слева


def _norm(v):
    ln = math.hypot(*v)
    return tuple(c / ln for c in v)


SUN = _norm(SUN)
# силуэт острова: края бортика, верх заднего декора и сужающееся каменное тело
_RIM = [(x, y) for x, y, _, _ in M.contour(*M.EDGE, M.CORNER, 3)]
OUTLINE = [(x, y, z) for x, y in _RIM for z in (M.RIM_Z, -0.6)] + \
          [(M.MID[0] + (x - M.MID[0]) * k, M.MID[1] + (y - M.MID[1]) * k, z) for x, y in _RIM for z,
           k in M.ROCK[1:4]] + \
          [(x, y, DECOR_Z) for x, y in ((-0.7, -0.9), (GW + 0.2, -0.9), (-0.7, GH - 0.7))] + [(x, y, 0.8) for x,
                                                                                              y in _RIM]
G.watch(M)
_tint = functools.lru_cache(maxsize=1024)(tint)         # цвета повторяются из кадра в кадр


# ------------------------------------------------------------------ мелкие модели
def _slot(m):
    """Место под новый стол: уголки и плюс."""
    for a, sa in ((0.12, 1), (0.88, -1)):
        for b, sb in ((0.12, 1), (0.88, -1)):
            for w, h in ((0.20, 0.045), (0.045, 0.20)):
                x0, x1 = sorted((a, a + sa * w))
                y0, y1 = sorted((b, b + sb * h))
                M.slab(m, x0, y0, 0, x1, y1, 0.014, "#ffffff", 0.02, 0.004)
    M.slab(m, 0.37, 0.472, 0, 0.63, 0.528, 0.014, "#ffffff", 0.025, 0.004)
    M.slab(m, 0.472, 0.37, 0, 0.528, 0.63, 0.014, "#ffffff", 0.025, 0.004)


def _border(m):
    for a, b in ((0.03, 0.09), (0.91, 0.97)):
        m.box(0.03, a, 0.012, 0.97, b, 0.05, "#ffffff", 0.01)
        m.box(a, 0.03, 0.012, b, 0.97, 0.05, "#ffffff", 0.01)


def _leds(m, phase):
    """Огоньки сервера: в разных фазах горят разные."""
    for i in range(5):
        on = i == 0 if phase < 0 else (phase + i * 3) % 5 < 3
        for k in range(2):
            col = (T.TASK["ai"], "#6dffb0")[k] if on else "#46526f"
            M.slab(m, 0.068 + k * 0.045, 0.606, M.TOP_Z + 0.055 + i * 0.058, 0.103 + k * 0.045, 0.612,
                   M.TOP_Z + 0.085 + i * 0.058,
                   lighten(col, 0.3) if on else col, 0.006, 0.002, 1, "y", glow=0.95 if on else 0.2)


def _cup(m):
    M.spin(m, (0, 0, -0.05), [(0, 0), (0.042, 0), (0.055, 0.11), (0.045, 0.11), (0.042, 0.09), (0, 0.09)], "#ffffff",
           14)
    M.spin(m, (0, 0, 0), [(0.056, -0.015), (0.056, 0.015)], T.WARN, 14)


def _code_window(m, i):
    """Экран с кодом: одна высокая картинка, а кадры прокрутки отличаются только её куском."""
    lo = i / CODE_STEPS * CODE_ROWS * ROW_PX / CODE_H
    hi = lo + CODE_WIN / CODE_H
    for x, z, u, v in ((0, 1, 0, lo), (1, 1, 1, lo), (1, 0, 1, hi), (0, 1, 0, lo), (1, 0, 1, hi), (0, 0, 0, hi)):
        m.data.extend((x, 0, z, 0, 1, 0, u, v, 0, 0.75))


CODE_W, CODE_WIN, ROW_PX, CODE_ROWS, CODE_STEPS = 256, 166, 27, 9, 54
CODE_H = CODE_WIN + ROW_PX * CODE_ROWS
SHAPES = {
    "glow": lambda m: m.ellipsoid((0, 0, 0), (1, 1, 1), "#ffffff", 16, glow=1),
    "card": lambda m: m.box(0, -0.004, 0, 1, 0, 1, "#ffffff", 0, glow=0.9),
    "photo": lambda m: m.picture(((0, 0, 1), (1, 0, 1), (1, 0, 0), (0, 0, 0)), (0, 1, 0), glow=0.7),
    "coin": lambda m: M.spin(m, (0, 0, 0), [(0, -0.026), (0.13, -0.026), (0.14, -0.042), (0.175, -0.042),
                                            (0.19, -0.026),
                                            (0.19, 0.026), (0.175, 0.042), (0.14, 0.042), (0.13, 0.026), (0, 0.026)],
                             M.GOLD, 30, "y", 0.2) and
                      [M.slab(m, a, y0, b, -a, y0 + 0.012, c, "#fff0b8", 0.015, 0.004, 1, "y", 0.3)
                       for y0 in (-0.036, 0.024) for a, b,
                       c in ((-0.022, -0.085, 0.085), (-0.055, 0.045, 0.075), (-0.055, -0.075, -0.045))],
    "ring": lambda m: M.spin(m, (0, 0, 0), [(0.90, 0), (0.93, 0.03), (0.97, 0.03), (1.0, 0)], "#ffffff", 40, glow=1),
    "tile": lambda m: m.box(0.05, 0.05, 0.012, 0.95, 0.95, 0.016, "#ffffff", 0),
    "slot": _slot, "border": _border, "coffee": M.coffee, "cup": _cup,
    "ship": M.ship, "ship_engine": M.ship_engine, "beam": M.ship_beam,
    "star": M.star, "chip": M.chip, "wing": M.wing,
}


def _build(fn, *args):
    m = Mesh()
    fn(m, *args)
    return m


def _model(key):
    """Модель по её ключу: (что, параметры...)."""
    what, *args = key
    if what == "island":
        return M.island(*args)
    if what == "shape":
        return _build(SHAPES[args[0]])
    fn = {"tray": M.tray, "desk": M.desk, "folder": M.folder, "leds": _leds, "code": _code_window,
          "pc": M.pc, "office_pc": M.office_pc, "wires": M.wires, "pc_fans": M.pc_fans}.get(what)
    return _build(fn or getattr(M, "bot_" + what), *args)


# ------------------------------------------------------------------ рисовальщик
class Office3DRenderer(IsoOfficeRenderer):
    WORLD_W = WORLD_W
    WORLD_H = WORLD_H

    def __init__(self, dev=None):
        super().__init__()
        self.dev = dev or G.device()
        self.lost = False               # видеокарта перестала отвечать: офис пора рисовать по-старому
        self._facing = {}               # id бота -> куда смотрит сейчас (угол)
        self._aside = {}                # id бота -> насколько он отступил от своей точки
        self._cells, self._nearby = None, {}            # клетки столов и мебель возле каждой клетки
        self._hold = {}                 # id бота -> где папка в его руках: (x, y, z, поворот)
        self._last_t = None
        self._prepared = None           # для какого ранга модели уже заказаны
        self._kept = {}                 # модели, которые не меняются от кадра к кадру: готовые Draw
        self._sun = self._sun_proj()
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
        pts = [self.project(*p) for p in OUTLINE]
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        self._room = min(xs), min(ys), max(xs), max(ys)

    def project(self, x, y, z=0.0):
        ex, ey, ez = self.eye
        x, y, z = x - ex, y - ey, z - ez
        (rx, ry, _), (ux, uy, uz), (fx, fy, fz) = self.right, self.up, self.fwd     # right всегда вдоль пола
        k = FOCAL / (fx * x + fy * y + fz * z)
        return WORLD_W / 2 + k * (rx * x + ry * y), WORLD_H / 2 - k * (ux * x + uy * y + uz * z)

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
        return self._room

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
        """Матрица солнца: карта теней плотно накрывает остров вместе с декором."""
        x0, y0, x1, y1 = M.EDGE
        pts = [QVector3D(x, y, z) for x, y, _, _ in M.contour(x0, y0, x1, y1, M.CORNER, 4) for z in (-0.6, 0.2)]
        pts += [QVector3D(x, y, 1.75) for x, y in ((x0, y0), (x1, y0), (x1, y1 - 0.6), (x0, y1))]
        best = None
        for i in range(90):                             # поворот карты, при котором остров займёт её плотнее всего
            a, v, m = i * math.pi / 90, QMatrix4x4(), QMatrix4x4()
            v.lookAt(QVector3D(*(CENTER[i] + SUN[i] * 20 for i in range(3))), QVector3D(*CENTER),
                     QVector3D(math.sin(a), math.cos(a), 0))
            on = [v.map(p) for p in pts]
            xs, ys, zs = [p.x() for p in on], [p.y() for p in on], [-p.z() for p in on]
            area = (max(xs) - min(xs)) * (max(ys) - min(ys))
            if best is None or area < best[0]:
                m.ortho(min(xs), max(xs), min(ys), max(ys), min(zs) - 1, max(zs) + 1)
                best = area, m * v
        return best[1]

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
        self.spots = {i: (*self.project(x, y), *self.project(x, y, z)) for i, (x, y, z) in heads.items()}

        self._iso_labels(p, world)
        for b in world.bots:                            # бота на корабле ещё не видно
            if b.id in heads:
                self._status(p, world, b, heads[b.id], t)
        for b in world.bots:
            if b.id in heads and b.speech and b.speech_until > world.tick:
                x, y = self.project(*heads[b.id])
                self._iso_bubble(p, b, x, y - 14)
        self._iso_floaters(p, world, tick)
        p.save()
        p.translate((WORLD_W - O.WORLD_W) / 2, max(0.0, self.room[1] - 20))
        self._banner(p, world, tick)
        p.restore()
        p.restore()

    def _sprite(self, p, key, rect, fn, x, y):
        hit = self._sprites.get(key)
        if hit is None or not isinstance(p, Canvas):
            super()._sprite(p, key, rect, fn, x, y)
        else:
            p.put(hit[0], x + hit[1], y + hit[2])

    def _draw_scene(self, p, solid, clear, lights):
        if isinstance(p, Canvas):                       # на экран: кадр остаётся в видеокарте
            if not p.scene(self.dev, self._view_proj(p.k / p.dpr, p.dx / p.dpr, p.dy / p.dpr, *p.size), self.eye,
                           self._sun, SUN, solid, clear, lights):
                self.lost = True
            return
        dev, tr = p.device(), p.worldTransform()
        vw, vh, dpr = dev.width(), dev.height(), dev.devicePixelRatioF()
        if isinstance(dev, QImage):                     # у картинки размер в пикселях, у окна — в точках
            vw, vh = vw / dpr, vh / dpr
        img = self.dev.render(max(1, round(vw * dpr)), max(1, round(vh * dpr)),
                              self._view_proj(tr.m11(), tr.dx(), tr.dy(), vw, vh), self.eye,
                              self._sun, SUN, solid, clear, lights)
        if img is None:
            self.lost = True
            return
        p.save()
        p.resetTransform()
        p.drawImage(QRectF(0, 0, vw, vh), img)
        p.restore()

    def _mesh(self, *key):
        return self.dev.mesh(key, lambda: _model(key))

    def _shape(self, name):
        return self._mesh("shape", name)

    def _prepare(self, ti):
        """Заказать в фоне всё, что может появиться: столы, любых ботов и офис следующего ранга."""
        if self._prepared == ti:
            return
        self._prepared = ti
        keys = [("desk", ti, kind) for kind in C.TASK_ORDER]
        for i, c in enumerate(C.BOT_COLORS):
            c = bot_color(c)
            keys += [("torso", c, i + 1, True), ("head", c), ("arms", c), ("torso", c, i + 1, False), ("foot", c),
                     ("arm", -1, c), ("arm", 1, c)]
        keys += [("folder", kind) for kind in C.TASK_ORDER] + [("leds", i) for i in range(-1, 5)]
        keys += [("eyes", mood) for mood in ("open", "happy", "tired", "error")]
        keys += [("office_pc", kind) for kind in C.TASK_ORDER] + [("wires",), ("pc",)] + [("pc_fans", i) for i in range(M.PC_FANS)]
        keys += [("code", i) for i in range(CODE_STEPS)] + [("shape", name) for name in SHAPES]
        if ti + 1 < len(THEMES):
            keys += [("island", ti + 1)] + [("desk", ti + 1, kind) for kind in C.TASK_ORDER]
        for key in keys:
            self.dev.prepare(key, lambda key=key: _model(key))

    def _keep(self, key, make):
        """Неизменная часть кадра: make() вызывается один раз."""
        hit = self._kept.get(key)
        if hit is None:
            hit = self._kept[key] = make()
        return hit

    def _scene(self, world, frac, t, tick, hover):
        ti = max(0, min(world.rank_index, len(THEMES) - 1))
        shape, still = self._shape, self._keep(("still", ti), lambda: self._still(ti))
        solid, clear, lights = [], [], []
        for x, y in C.DESK_SLOTS[len(world.desks):]:
            clear.append(self._keep(("slot", ti, x, y), lambda: Draw(
                shape("slot"), place(x, y, 0.003), tint(darken(M.look(ti)["seam"], 0.15), 0.62), gloss=0)))
        for desk in world.desks:
            self._add_desk(solid, lights, ti, desk, t)
        self._add_pcs(solid, clear, world, t)
        self._add_trays(solid, clear, world, tick, t)
        self._add_coffee(solid, clear, world, frac, t)
        if world.find:
            self._add_find(solid, clear, world.find, tick, t)
        heads = {}
        cells = {(d.x, d.y) for d in world.desks}
        places = self._places(world, frac, t, cells)
        for b in world.bots:
            age = self.moments.arrival_age(b.id, t)
            if age is not None:
                self._add_ship(solid, clear, lights, self.moments.arrivals[b.id][1], age)
                if age < N.RELEASE:
                    continue
            heads[b.id] = self._add_bot(solid, clear, lights, b, frac, t, places[b.id])
        for i in self._facing.keys() - places.keys():
            del self._facing[i]
        self._add_effects(solid, clear, places, t)
        if self.moments.on:
            for q in (*N.around(world, {i: places[i] for i in heads if i not in self.moments.arrivals}, t), *N.ambient(world.rank_index, t)):
                self._add_particle(solid, clear, q)
        solid += still                                  # остров последним: закрытое предметами не раскрашивается зря
        if hover:
            clear.append(Draw(shape("tile"), place(*hover), _tint(T.ACCENT, 0.35), gloss=0))
            clear.append(Draw(shape("border"), place(*hover), _tint(lighten(T.ACCENT, 0.2), 0.95), gloss=0))
        self._prepare(ti)
        return solid, clear, lights, heads

    def _still(self, ti):
        """То, что стоит на месте весь ранг: остров, приём и отправка."""
        return [Draw(self._mesh("island", ti), gloss=0.12),
                *(Draw(self._mesh("tray", kind), place(*pos), gloss=0.35)
                  for kind, pos in (("in", C.INBOX_POS), ("out", C.OUTBOX_POS)))]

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
        kind = desk.kind
        if k == 1.0:
            kept = self._keep(("desk", ti, desk.x, desk.y, kind, language()), lambda: self._desk_parts(ti, desk, 1.0))
        else:
            kept = self._desk_parts(ti, desk, k)
        base, body, idle, claimed, leds, track = kept
        solid.append(body)
        if self._working(desk.user):
            col, c = T.TASK[kind], desk.user.cmd
            i = int(t * 0.42 / CODE_ROWS * CODE_STEPS * 5 + desk.x * 7) % CODE_STEPS          # код бежит вверх
            solid.append(Draw(self._mesh("code", i), idle.model,
                              tex=self.dev.texture(("code", kind), lambda: self._code_picture(kind)), shadow=False,
                              gloss=0))
            pr = max(0.0, min(1.0, 1 - c.left / c.total)) if c.total else 0
            x, z, w, _, y = M.SCREEN
            solid.append(track)
            solid.append(Draw(self._shape("card"), place(x + 0.04, y + 0.006, z + 0.035,
                                                         scale=(max(0.02, (w - 0.08) * pr), 1.0, 0.045), on=base),
                              _tint("#ffffff"), shadow=False, gloss=0))
            lights.append(((desk.x + 0.54, desk.y + 0.55, 0.85), 1.3, col))
            if leds:
                solid.append(leds[1 + int(t * 8) % 5])
        else:
            solid.append(idle)
            if desk.claimed_by is not None:
                solid.append(claimed)
            if leds:
                solid.append(leds[0])

    def _desk_parts(self, ti, desk, k):
        """Стол по частям: матрица, корпус, спящий экран, точка «занято», огоньки и дорожка прогресса."""
        dev, kind, col = self.dev, desk.kind, T.TASK[desk.kind]
        base = place(desk.x + 0.5, desk.y + 0.5, scale=k) * place(-0.5, -0.5)
        x, z, w, h, y = M.SCREEN
        body = Draw(self._mesh("desk", ti, kind), base, gloss=0.35)
        idle = Draw(self._shape("photo"), base * place(x, y, z, scale=(w, 1.0, h)), shadow=False, gloss=0,
                    tex=dev.texture(("screen", kind, language()), lambda: self._idle_picture(kind)))
        claimed = Draw(self._shape("glow"), base * place(x + w - 0.045, y + 0.004, z + h - 0.045,
                                                         scale=(0.026, 0.012, 0.026)),
                       _tint(T.WARN), shadow=False)
        leds = [Draw(self._mesh("leds", i), base, shadow=False, gloss=0)
                for i in range(-1, 5)] if kind == "ai" else None
        track = Draw(self._shape("card"), base * place(x + 0.03, y + 0.003, z + 0.025, scale=(w - 0.06, 1.0, 0.065)),
                     _tint(darken(col, 0.6)), shadow=False, gloss=0)
        return base, body, idle, claimed, leds, track

    def _add_pcs(self, solid, clear, world, t):
        """ПК с проводами справа от каждого стола: обычный, а после покупки с RTX 5090.
        У стола, который ещё выпрыгивает из пола, ПК появится после."""
        rtx = world.has("rtx5090")
        x0, y0, x1, y1, h = M.PC
        for desk in world.desks:
            if self._desk_born.get((desk.x, desk.y)) is not None:
                continue
            at = place(desk.x, desk.y)
            if not rtx:
                solid.append(self._keep(("office_pc", desk.x, desk.y, desk.kind), lambda: Draw(
                    self._mesh("office_pc", desk.kind), at, gloss=0.35)))
                continue
            solid.append(self._keep(("wires", desk.x, desk.y), lambda: Draw(self._mesh("wires"), at, gloss=0.35)))
            solid.append(self._keep(("pc", desk.x, desk.y), lambda: Draw(self._mesh("pc"), at, gloss=0.6)))
            i = int(t * 14 + desk.x * 5 + desk.y * 3) % M.PC_FANS
            solid.append(Draw(self._mesh("pc_fans", i), at, shadow=False, gloss=0))
            clear.append(self._keep(("pcglass", desk.x, desk.y), lambda: Draw(
                self._shape("card"), at * place(x1, y0 + 0.02, 0.05, math.pi / 2, scale=(y1 - y0 - 0.04, 1.0, h - 0.075)),
                _tint("#bfe9ff", 0.10), shadow=False, gloss=1.0)))

    @staticmethod
    def _picture(w, h, bg):
        img = QImage(w, h, QImage.Format_ARGB32_Premultiplied)
        img.fill(qc(bg))
        q = QPainter(img)
        q.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        q.setPen(Qt.NoPen)
        return img, q

    def _idle_picture(self, kind):
        """Заставка свободного стола: окошко с названием задач."""
        col = T.TASK[kind]
        img, q = self._picture(272, 176, mix(col, INK, 0.62))
        q.setBrush(qc(mix(col, INK, 0.42)))
        q.drawEllipse(QPointF(236, 160), 110, 110)
        q.setBrush(qc(mix(col, INK, 0.30)))
        q.drawRect(0, 0, 272, 30)
        for i, c in enumerate(("#ff7b72", "#ffd05a", "#6fdc8c")):
            q.setBrush(qc(c))
            q.drawEllipse(QPointF(18 + i * 20, 15), 6, 6)
        q.setFont(font(88, QFont.Black))
        q.setPen(qc(lighten(col, 0.72)))
        q.drawText(QRectF(0, 26, 272, 148), Qt.AlignCenter, O.SHORT[kind])
        q.end()
        return img

    def _code_picture(self, kind):
        """Строчки работы: сверху и снизу одинаковые, поэтому прокрутка идёт по кругу без рывка."""
        col, rnd = T.TASK[kind], random.Random(len(kind))
        img, q = self._picture(CODE_W, CODE_H, mix(col, INK, 0.38))
        rows = [(rnd.choice((0, 0, 22, 44)), [rnd.randint(28, 78) for _ in range(rnd.choice((1, 2, 2, 3)))])
                for _ in range(CODE_ROWS)]
        inks = ("#ffffff", lighten(col, 0.55), "#ffe08a")
        for i in range(CODE_H // ROW_PX + 1):
            ind, words = rows[i % CODE_ROWS]
            x = 18 + ind
            for k, w in enumerate(words):
                if x + w < CODE_W - 14:
                    q.setBrush(qc(inks[(i % CODE_ROWS + k) % 3]))
                    q.drawRoundedRect(QRectF(x, i * ROW_PX + 8, w, 12), 6, 6)
                x += w + 10
        q.end()
        return img

    def _folder(self, kind):
        return self._mesh("folder", kind)

    def _add_trays(self, solid, clear, world, tick, t):
        x, y = C.INBOX_POS
        for i, task in enumerate(world.inbox[:C.INBOX_CAPACITY]):
            px, py, pz, turn = self._paper(i)
            k = (tick - task.created) / 7
            if 0 <= k < 1:                              # новая задача падает в лоток
                solid.append(Draw(self._folder(task.kind), place(px, py, pz + 0.9 * (1 - k * k), turn + (1 - k) * 1.2,
                                                                 min(1.0, 0.4 + k * 1.5))))
            else:
                solid.append(self._keep(("paper", i, task.kind), lambda: Draw(self._folder(task.kind),
                                                                              place(px, py, pz, turn))))
        if len(world.inbox) >= C.INBOX_CAPACITY:
            clear.append(Draw(self._shape("border"), place(x, y, 0.004), tint(T.BAD, 0.55 + 0.4 * math.sin(t * 6)),
                              gloss=0))
        x, y = C.OUTBOX_POS
        recent = [f for f in world.floaters if tick - f["born"] < 16 and (f["x"], f["y"]) == C.OUTBOX_POS]
        hop = max(0.0, 1 - (tick - recent[-1]["born"]) / 16) if recent else 0.0      # монета радуется оплате
        solid.append(Draw(self._shape("coin"), place(
            x + 0.63, y + 0.5, 0.80 + math.sin(t * 2) * 0.05 + 0.35 * math.sin(math.pi * hop ** 2),
            turn=t * 1.3 + math.tau * hop ** 2), gloss=1.0))
        if recent:                                      # волна по полу при сдаче задачи
            age = max(0.0, (tick - recent[-1]["born"]) / 16)
            for delay in (0.0, 0.25):
                a = (age - delay) / (1 - delay)
                if 0 < a < 1:
                    r = 0.6 + a
                    clear.append(Draw(self._shape("ring"), place(x + 0.5, y + 0.5, M.RIM_Z + 0.06, scale=(r, r, 1.0)),
                                      tint(M.GOLD, 0.9 * (1 - a))))

    def find_at(self, f):
        return self.project(f["x"] + 0.5, f["y"] + 0.5, 0.36)

    def _add_find(self, solid, clear, f, tick, t):
        """Монета на полу: крутится в круге света и ждёт щелчка."""
        k = N.find_size(f, tick)
        if k <= 0:
            return
        x, y, wave = f["x"] + 0.5, f["y"] + 0.5, (t * 0.8) % 1
        solid.append(Draw(self._shape("coin"), place(x, y, 0.36 + 0.05 * math.sin(t * 3), turn=t * 2.4,
                                                     scale=1.25 * k), gloss=1.0))
        clear.append(Draw(self._shape("glow"), place(x, y, 0.03, scale=(0.34 * k, 0.34 * k, 0.012)), tint(M.GOLD, 0.30),
                          shadow=False))
        r = (0.25 + 0.25 * wave) * k
        clear.append(Draw(self._shape("ring"), place(x, y, 0.05, scale=(r, r, 1.0)), tint(M.GOLD, 0.8 * (1 - wave)),
                          shadow=False))

    @staticmethod
    def _paper(i):
        """Где в лотке лежит i-я папка: x, y, z и поворот."""
        return (C.INBOX_POS[0] + 0.37, C.INBOX_POS[1] + 0.24 + (i % 3) * 0.26, 0.39 + (i // 3) * 0.055,
                ((i * 37) % 7 - 3) * 0.05)

    def _add_coffee(self, solid, clear, world, frac, t):
        """Кофемашина: спит под лёгким паром, а для бота гудит, мигает и наливает чашку."""
        x, y = C.COFFEE_POS
        glow, q = self._shape("glow"), None
        for b in world.bots:
            if self._doing(b) == "drink":
                q = self._progress(b.cmd, frac)
        brew = q is not None and q < BREW
        if brew:
            solid.append(Draw(self._shape("coffee"), place(x + math.sin(t * 71) * 0.004, y, 0, scale=(
                1, 1, 1 + math.sin(t * 53) * 0.004)), gloss=0.6))
            solid.append(Draw(glow, place(x + 0.5, y + 0.38, 0.66, scale=(0.009, 0.009, 0.075)), _tint("#6b3f26"),
                              shadow=False))
            for i, c in enumerate((T.GOOD, "#ffb02e")):
                if (int(t * 7) + i) % 2:
                    clear.append(Draw(glow, place(x + 0.585 + i * 0.085, y + 0.52, 0.955, scale=0.06), _tint(c, 0.55)))
        else:
            solid.append(self._keep(("coffee",), lambda: Draw(self._shape("coffee"), place(x, y), gloss=0.6)))
        n = 6 if brew else 3
        for i in range(n):                              # пар
            ph = (t * (0.9 if brew else 0.5) + i / n) % 1
            clear.append(Draw(glow, place(x + 0.5 + math.sin(ph * 6 + i) * 0.04, y + 0.40, 0.66 + ph * 0.75,
                                          scale=0.03 + ph * 0.07), tint("#ffffff", 0.40 * math.sin(ph * math.pi))))

    # --- корабль с новым ботом и искры ---
    def _add_ship(self, solid, clear, lights, cell, age):
        """Космический корабль: прилетел, завис над клеткой, сбросил бота и улетел."""
        at = N.ship(age)
        if at is None:
            return
        dx, dy, z, tilt, size = at
        x, y = cell[0] + 0.5, cell[1] + 0.5
        turn = -1.1 * min(1.0, (N.GONE - age) / (N.GONE - N.LAND))      # висит лицом к игроку, улетая, отворачивается
        m = place(x + dx, y + dy, z, turn, size, roll=tilt)
        solid.append(Draw(self._shape("ship"), m, gloss=0.8))
        solid.append(Draw(self._shape("ship_engine"), m, _tint(lighten("#6fc3ff", 0.25 + 0.2 * math.sin(age * 40))),
                          shadow=False, gloss=0))
        glow = N.beam(age)
        if glow > 0:
            clear.append(Draw(self._shape("beam"), place(x, y, 0.02, scale=(1.0, 1.0, z - 0.2)),
                              tint(O.EYE, 0.22 * glow), shadow=False))
            clear.append(Draw(self._shape("ring"), place(x, y, 0.07, scale=(0.62, 0.62, 1.0)),
                              tint(O.EYE, 0.8 * glow), shadow=False))
            lights.insert(0, ((x, y, 0.9), 1.6 * glow, O.EYE))

    def _add_effects(self, solid, clear, places, t):
        """Кольца перед делом, искры и пыль после него, папка на пути в «Отправку»."""
        for m in self.moments.live:
            x, y, age = m.x + 0.5, m.y + 0.5, t - m.t
            if m.kind == "aim":
                k = age / N.LIFE["aim"]
                r = 0.95 - 0.35 * k
                clear.append(Draw(self._shape("ring"), place(x, y, 0.07, scale=(r, r, 1.0)),
                                  tint(m.color, 0.75 * math.sin(math.pi * min(1.0, k + 0.15)))))
                continue
            if m.kind == "deliver" and age < FLY_S and m.who in self._hold:
                if m.start is None:
                    m.start = self._hold[m.who]
                kind = next(k for k, c in T.TASK.items() if c == m.color)
                k = age / FLY_S
                self._fly(solid, kind, m.start, (x + 0.13, y, 0.42, math.pi / 2), k, 1.15 * min(1.0, (1 - k) * 4 + 0.05))
            if m.kind == "upgrade" and age < 0.7:       # волна по полу
                r = 0.3 + (GH / 2 - 0.4) * math.sin(age / 0.7 * math.pi / 2)
                clear.append(Draw(self._shape("ring"), place(x, y, 0.07, scale=(r, r, 1.0)),
                                  tint(m.color, 0.8 * (1 - age / 0.7))))
            elif m.kind in ("fast", "find"):            # золотой столб света над «Отправкой» или находкой
                k = age / N.LIFE[m.kind]
                clear.append(Draw(self._shape("glow"), place(x + (0.13 if m.kind == "fast" else 0.0), y, 0.9, scale=(0.34 * (1 - k), 0.34 * (1 - k), 1.5)),
                                  tint(M.GOLD, 0.35 * (1 - k))))
            if m.who in places and m.kind in N.ON_BOT:
                x, y = places[m.who][:2]
            elif m.kind in ("take", "deliver", "fast"):
                x += -0.13 if m.kind == "take" else 0.13
            elif m.kind == "done":
                y -= 0.2
            for what, dx, dy, *rest in N.particles(m, t):
                self._add_particle(solid, clear, (what, x + dx, y + dy, *rest))

    def _add_particle(self, solid, clear, q):
        what, x, y, z, size, turn, col, k = q
        if what == "puff":
            clear.append(Draw(self._shape("glow"), place(x, y, z, scale=size), tint(col, 0.45 * (1 - k))))
        elif what == "wing":                            # k: фаза взмаха
            flap = 20 + 50 * math.sin(k * math.tau)
            for s in (1, -1):
                solid.append(Draw(self._shape("wing"), place(x, y, z, turn, (size, size * s, size), pitch=flap * s),
                                  _tint(col), shadow=False, gloss=0))
        elif size > 0.002:
            solid.append(Draw(self._shape("glow" if what == "drop" else what),
                              place(x, y, z, turn, size, roll=turn * 90 if what == "chip" else 0.0),
                              G.WHITE if what == "coin" else _tint(col), shadow=False, gloss=0.2))

    def _fly(self, solid, kind, a, b, k, size=1.15):
        """Папка на пути из точки a в точку b (x, y, z, поворот) по дуге."""
        e = k * k * (3 - 2 * k)
        x, y, z = (a[i] + (b[i] - a[i]) * e for i in range(3))
        solid.append(Draw(self._folder(kind), place(x, y, z + 0.14 * math.sin(math.pi * k),
                                                    a[3] + math.remainder(b[3] - a[3], math.tau) * e, size)))

    # --- где стоят боты ---
    @staticmethod
    def _doing(b):
        c = b.cmd
        return c.name if c is not None and c.result is None else None

    @staticmethod
    def _progress(c, frac):
        return max(0.0, min(1.0, (c.total - c.left + frac) / c.total)) if c.total else 1.0

    @staticmethod
    def _spot(x, y, cells):
        """Точка у предмета в клетке: рядом, чтобы повернуться и ничего не задеть."""
        if (x, y) in cells:
            return x + 0.33, y + 1.035                  # справа кресло
        if (x, y) == C.INBOX_POS:
            return x + 0.70 + CLEAR, y + 0.5
        if (x, y) == C.OUTBOX_POS:
            return x + 0.30 - CLEAR, y + 0.5
        if (x, y) == C.COFFEE_POS:
            return x + 0.5, y + 0.60 + CLEAR
        return x + 0.5, y + 0.5

    @staticmethod
    def _things(cells):
        """Мебель, сквозь которую не ходят: (x0, y0, x1, y1). За лотками и машиной края офиса — туда тоже нельзя."""
        (ix, iy), (ox, oy), (cx, cy) = C.INBOX_POS, C.OUTBOX_POS, C.COFFEE_POS
        out = [(ix - 2, iy + 0.05, ix + 0.70, iy + 0.95), (ox + 0.30, oy + 0.05, ox + 3, oy + 0.95),
               (cx + 0.03, cy - 2, cx + 0.97, cy + 0.60)]
        for x, y in cells:                              # стол и кресло
            out += [(x + 0.02, y + 0.07, x + 0.98, y + 0.68), (x + 0.70, y + 0.60, x + 0.99, y + 0.97)]
        return out

    @staticmethod
    def _gap(x, y, r):
        """Расстояние до предмета и направление от него. Внутри предмета расстояние отрицательное."""
        dx, dy = x - max(r[0], min(r[2], x)), y - max(r[1], min(r[3], y))
        d = math.hypot(dx, dy)
        if d > 1e-9:
            return d, dx / d, dy / d
        return max((r[0] - x, -1, 0), (x - r[2], 1, 0), (r[1] - y, 0, -1), (y - r[3], 0, 1))

    def _route(self, b, frac, t, cells):
        """Своя точка бота без оглядки на соседей: x, y, куда смотреть и доля шага (None: стоит)."""
        c, what = b.cmd, self._doing(b)
        if what == "move" and c.data:
            fx, fy, tx, ty = c.data
            pts = [self._spot(fx, fy, cells), self._spot(tx, ty, cells)]
            if fx == tx and max((fx, fy), (tx, ty)) in cells:       # за стол и из-за него — вокруг, а не насквозь
                y = max(fy, ty)
                way = [(fx + 0.02 - CLEAR, y + 0.05), (fx + 0.02 - CLEAR, y + 0.80)]
                pts[1:1] = way if ty > fy else way[::-1]
            q = self._progress(c, frac)
            (x, y), (x1, y1) = self._along(pts, min(q, 0.95)), self._along(pts, min(q, 0.95) + 0.05)
            face = (-1, 0) if self.moments.since(b.id, "taking", t) < FLY_S else (x1 - x, y1 - y)  # папка ещё в воздухе
            return *self._along(pts, q), face, q
        x, y = self._spot(b.x, b.y, cells)
        since, pos = self.moments.since, (b.x, b.y)
        if what == "take" or pos == C.INBOX_POS and since(b.id, "take", t) < 0.4:
            return x, y, (-1, 0), None
        if what == "deliver" or pos == C.OUTBOX_POS and since(b.id, "deliver", t) < 0.4:
            return x, y, (1, 0), None
        if what == "work":
            return x, y - 0.06, (0, -1), None          # шаг к клавиатуре
        if what == "drink":                             # ждёт у машины, потом пьёт вполоборота
            return x, y, (0, -1) if self._progress(c, frac) < BREW else (-0.9, 0.45), None
        return x, y, (0, 0), None

    @staticmethod
    def _along(pts, q):
        """Точка на ломаной: q — доля её длины."""
        legs = [math.dist(a, b) for a, b in zip(pts, pts[1:])]
        left = q * sum(legs)
        for (ax, ay), (bx, by), ln in zip(pts, pts[1:], legs):
            if left <= ln:
                k = left / ln if ln else 0.0
                return ax + (bx - ax) * k, ay + (by - ay) * k
            left -= ln
        return pts[-1]

    def _places(self, world, frac, t, cells):
        """Где боты на самом деле: обходят мебель и расступаются, если их точки совпали."""
        own = {b.id: self._route(b, frac, t, cells) for b in world.bots}
        if self._cells != cells:
            self._cells, self._nearby = cells, {}
        self._stack = len(world.inbox)
        at = {i: [r[0], r[1]] for i, r in own.items()}
        busy = {b.id: self._doing(b) in ("work", "drink") for b in world.bots}
        ids = list(at)

        def push(i, rects):
            for r in rects:
                x, y = at[i]
                if not (r[0] - CLEAR < x < r[2] + CLEAR and r[1] - CLEAR < y < r[3] + CLEAR):
                    continue
                d, nx, ny = self._gap(x, y, r)
                if d < CLEAR:
                    at[i][0] += nx * (CLEAR - d)
                    at[i][1] += ny * (CLEAR - d)
        same = {}
        for i in ids:                                   # на одной точке встают подсолнухом: дальше расталкивать легко
            key = round(at[i][0], 1), round(at[i][1], 1)
            n = same[key] = same.get(key, -1) + 1
            if n and not busy[i]:
                at[i][0] += 0.5 * math.sqrt(n) * math.cos(n * 2.4)
                at[i][1] += 0.5 * math.sqrt(n) * math.sin(n * 2.4)
        for _ in range(12):
            moved = False
            for n, i in enumerate(ids):
                for j in ids[n + 1:]:
                    dx, dy = at[j][0] - at[i][0], at[j][1] - at[i][1]
                    if abs(dx) >= APART or abs(dy) >= APART or busy[i] and busy[j]:
                        continue
                    d = math.hypot(dx, dy)
                    if d >= APART:
                        continue
                    if d < 1e-3:
                        dx = d = 1e-3
                    gap = APART - d
                    ki = 0.0 if busy[i] else 1.0 if busy[j] else 0.5
                    at[i][0] -= dx / d * gap * ki
                    at[i][1] -= dy / d * gap * ki
                    at[j][0] += dx / d * gap * (1 - ki)
                    at[j][1] += dy / d * gap * (1 - ki)
                    moved = True
            for i in ids:
                if not busy[i]:
                    push(i, self._near(*at[i]))
            if not moved:
                break
        out, ease = {}, 1 - math.exp(-self.dt * 12)
        for i, (x, y, dirv, prog) in own.items():
            want = at[i][0] - x, at[i][1] - y
            old = self._aside.get(i, want)
            dx, dy = (o + (w - o) * ease for o, w in zip(old, want))
            self._aside[i] = dx, dy
            at[i] = [max(0.2, min(GW - 0.2, x + dx)), max(0.3, min(GH + 0.12, y + dy))]
            if not busy[i]:
                push(i, self._near(*at[i]))             # отставание не должно завести в мебель
            out[i] = *at[i], dirv, prog
        for i in self._aside.keys() - own.keys():
            del self._aside[i]
        return out

    def _near(self, x, y):
        """Мебель рядом с точкой: список на каждую клетку собирается один раз."""
        cell = int(x), int(y)
        hit = self._nearby.get(cell)
        if hit is None:
            hit = self._nearby[cell] = [r for r in self._things(self._cells) if r[0] - 1.6 < cell[0] < r[2] + 0.6
                                        and r[1] - 1.6 < cell[1] < r[3] + 0.6]
        return hit

    def _over(self, x, y, near=0.12):
        """Насколько поднять ношу, чтобы не задеть мебель: 1 вплотную к ней, 0 дальше near."""
        d = min((self._gap(x, y, r)[0] for r in self._near(x, y)), default=1.0)
        return max(0.0, min(1.0, (near - d) / 0.12))

    # --- боты ---
    def _turn_to(self, b, dirv):
        """Плавный поворот туда, куда бот идёт; стоя он смотрит, куда смотрел."""
        now = self._facing.get(b.id, 0.0)
        if dirv != (0, 0):
            want = math.atan2(-dirv[0], dirv[1])
            now += math.remainder(want - now, math.tau) * (1 - math.exp(-self.dt * 14))
        self._facing[b.id] = now
        return now

    def _add_bot(self, solid, clear, lights, b, frac, t, spot):
        """Добавляет бота в кадр и возвращает точку над его головой."""
        x, y, dirv, prog = spot
        what, since = self._doing(b), self.moments.since
        working, drinking, tired = what == "work", what == "drink", b.energy <= 0
        walking, carrying = prog is not None, b.task is not None and not working
        done = b.task is not None and b.task.done
        paid, cheer = since(b.id, "deliver", t), min(since(b.id, "rank", t), since(b.id, "cheer", t))
        glad = min(paid, cheer) < 1.2
        turn = self._turn_to(b, dirv)
        lift, sz, roll, lean = 0.0, 1.0, 0.0, 0.0       # всё тело
        look, nod = 0.0, 0.0                            # голова: поворот и кивок
        left = right = 0.0                              # руки: градусы вперёд от «по швам»
        wide = [0.0, 0.0]                               # и в стороны
        sip = 0.0
        if walking:                                     # вразвалочку, с подскоком
            ph = prog * math.tau
            sw = math.sin(ph)
            lift, sz = abs(sw) * (0.13 if glad else 0.055), 0.98 + abs(sw) * 0.04
            roll, lean, nod = 4 * sw, -5 * math.sin(prog * math.pi), 3 * abs(sw)
            left, right = 42 * sw, -42 * sw
        elif working:                                   # стучит по клавишам и кивает
            beat = t * 13 + b.id
            sz, lean, nod = 1 + math.sin(beat) * 0.008, -8.0, 1 + 2.5 * math.sin(beat * 0.5)
            left, right = 117 + 5 * math.sin(beat), 117 - 5 * math.sin(beat)
        elif drinking:                                  # тянется к машине, потом подносит чашку и запрокидывает голову
            q = self._progress(b.cmd, frac)
            if q < BREW:
                k = math.sin(math.pi * min(1.0, q / BREW))
                right, left, lean, nod = 112 * min(1.0, k * 1.6), 6.0, -5 * k, -6 * k
            else:
                sip = max(0.0, math.sin((q - BREW) / (1 - BREW) * math.tau * 1.5)) ** 0.7
                right, nod, left = 78 + 48 * sip, 12 * sip, 6.0
        elif tired:
            sz, lean, nod = 0.965 + math.sin(t * 1.3 + b.id) * 0.012, -5.0, -12 + 3 * math.sin(t * 1.3 + b.id)
            left = right = 9.0 + 3 * math.sin(t * 1.3 + b.id)
        elif glad and not b.error and not carrying:     # ура: прыгает и машет обеими руками
            age = min(paid, cheer)
            k = max(0.0, 1 - age / 1.2)
            lift, sz = abs(math.sin(age * 9)) * 0.16 * k, 1 + math.sin(age * 18) * 0.02 * k
            left = right = 142 * max(0.0, min(1.0, age * 7, (1.2 - age) * 4))
            up = 38 * left / 142 + 7 * math.sin(age * 20) * k
            wide = [-up, up]
        else:                                           # дышит и осматривается
            br = math.sin(t * 2.4 + b.id * 1.7)
            sz, left, right = 1 + br * 0.012, 4 * br, 4 * br
            look = max(-1.0, min(1.0, math.sin(t * 0.45 + b.id * 2.1) * 1.6)) * 0.38
            nod = 2 * br
            k = ((t + b.id * 4.3) % 13) / 1.6           # изредка машет рукой
            if k < 1 and what is None and not carrying and not b.error:
                k = min(1.0, math.sin(k * math.pi) * 2.5)
                right, wide[1] = 165 * k, (52 + 14 * math.sin(t * 13)) * k
        if b.error and not walking:                     # мотает головой: что-то не так
            look = 0.26 * math.sin(t * 9) * max(0.0, math.sin(t * 1.7 + b.id))
        taking = since(b.id, "taking", t) / FLY_S      # папка ещё летит из лотка в руки
        got = b.cmd.data if what == "take" else b.task
        over = 0.0
        if carrying or got is not None and taking < 1:
            sn, cs = math.sin(turn), math.cos(turn)
            over = max(self._over(x - sn * 0.42, y + cs * 0.42), self._over(x, y, 0.55))
            if taking < 1.9:                            # подхватил и приподнял
                over = max(over, 0.6 * math.sin(math.pi * min(1.0, taking / 1.9)))
            hold = 66 + 54 * over
            left = hold + left * 0.08 * (1 - over)
            right = max(right, left) if drinking else left
            wide = [0.0, 0.0]
            if what == "take" or what == "deliver" or taking < 1:
                lean -= 5 if what == "deliver" else 7 * math.sin(math.pi * min(1.0, taking * 1.6))     # тянется
        fall = self.moments.arrival_age(b.id, t)
        size = 1.0
        if fall is not None and fall < N.STAND:         # падает с корабля туда, где он уже нужен
            k = N.fallen(fall)
            bx, by = self.moments.arrivals[b.id][1]
            x, y = bx + 0.5 + (x - bx - 0.5) * k, by + 0.5 + (y - by - 0.5) * k
            lift, sz, size = N.height(fall), N.squash(fall), min(1.0, 0.4 + (fall - N.RELEASE) * 6)
            air = 1.0 if fall < N.LAND else 1 - (fall - N.LAND) / (N.STAND - N.LAND)    # в полёте барахтается
            roll, lean, walking = 14 * math.sin(fall * 21) * (1 - k), 10 * math.sin(fall * 17) * (1 - k), False
            left, right = (air * (125 + s * 40 * math.sin(fall * 30)) for s in (-1, 1))
            wide = [-55 * air, 55 * air]
        color = bot_color(b.color)
        sxy = 1.5 - sz / 2
        m = place(x, y, lift, turn, (sxy * size, sxy * size, sz * size), roll, lean)
        hue = _tint("#ffb3ad") if b.error else G.WHITE  # у бота с ошибкой краска краснеет
        solid.append(Draw(self._mesh("torso", color, b.id, not walking), m, hue, gloss=0.7))
        if walking:                                     # ступни переступают отдельно от тела
            ground = place(x, y, 0, turn)
            for s in (-1, 1):
                step = s * math.sin(ph)
                solid.append(Draw(self._mesh("foot", color),
                                  place(s * 0.115, -0.12 * step, max(0.0, s * math.cos(ph)) * 0.09, pitch=-14 * step,
                                        on=ground), hue, gloss=0.7))
        px, pz = M.SHOULDER
        if left == right and wide[0] == wide[1]:
            solid.append(Draw(self._mesh("arms", color), place(0, 0, pz, pitch=left, on=m), hue, gloss=0.7))
        else:
            for s, a, w in ((-1, left, wide[0]), (1, right, wide[1])):
                solid.append(Draw(self._mesh("arm", s, color), place(s * px, 0, pz, roll=w, pitch=a, on=m), hue,
                                  gloss=0.7))
        head = place(0, 0, M.HEAD_Z, look, pitch=nod, on=m)
        solid.append(Draw(self._mesh("head", color), head, hue, gloss=0.9))
        # лицо
        mood = "error" if b.error else "tired" if tired else "happy" if done or glad or fall is not None and fall >= N.LAND else "open"
        blink = mood == "open" and (t + b.id * 0.83) % 4.3 < 0.13
        solid.append(Draw(self._mesh("eyes", mood),
                          place(0, 0, M.EYES_Z, scale=(1.0, 1.0, 0.18) if blink else None, on=head),
                          _tint(O.EYE_ERR if b.error else O.EYE_TIRED if tired else O.EYE), shadow=False, gloss=0))
        # лампочка на антенне
        light = (T.BAD if b.error else O.LIGHT_WORK if working else O.LIGHT_DRINK if drinking
                 else O.EYE_TIRED if tired else O.LIGHT_IDLE)
        pulse = 0.1 if tired else 0.5 + 0.5 * math.sin(t * (5 if working else 2.4) + b.id)
        glow = self._shape("glow")
        solid.append(Draw(glow, place(0, 0, M.LAMP_Z, scale=0.047, on=head), _tint(lighten(light, 0.25))))
        clear.append(Draw(glow, place(0, 0, M.LAMP_Z, scale=0.07 + 0.03 * pulse, on=head),
                          tint(light, 0.15 + 0.2 * pulse)))
        if b.error:
            lights.insert(0, ((x, y, 1.5), 1.2 + 0.8 * math.sin(t * 6), T.BAD))
        if carrying or got is not None and taking < 1:  # папка в руках (за работой она на экране)
            fwd, up = 0.345 + 0.055 * over, 0.345 + 0.22 * over
            if what == "deliver":
                fwd += 0.05
            sn, cs = math.sin(turn), math.cos(turn)
            hand = self._hold[b.id] = x - sn * fwd, y + cs * fwd, up + lift, turn
            if taking < 1:
                self._fly(solid, got.kind, self._paper(self._stack), hand, taking)
            else:
                solid.append(Draw(self._folder(b.task.kind), place(0, fwd, up, pitch=32 - 16 * over, scale=1.15,
                                                                   on=m)))
        if drinking and b.cmd is not None and self._progress(b.cmd, frac) >= BREW:
            a = math.radians(right)
            solid.append(Draw(self._shape("cup"), place(px - 0.02, 0.235 * math.sin(a) + 0.05 + 0.09 * sip,
                                                        pz + 0.03 - 0.235 * math.cos(a) + 0.03 * sip,
                                                        pitch=40 * sip, on=m)))
        return x, y, 1.26 * size + lift

    def _status(self, p, world, b, head, t):
        """Полоска энергии над головой и значки: устал, ошибка, задача готова."""
        x, y = self.project(*head)
        tired = b.energy <= 0
        e = max(0.0, min(1.0, b.energy / world.max_energy)) if world.max_energy else 0
        col = T.GOOD if e > 0.5 else (O.LIGHT_DRINK if e > 0.2 else T.BAD)
        n = math.ceil(24 * self._rs)            # длина полоски меняется по пикселю: картинок немного
        self._sprite(p, ("energy", round(e * n) if e > 0 else -1, col), (-14, -8, 28, 8),
                     lambda q: self._energy(q, e, col), x, y)
        if tired:
            for i, s in enumerate(("z", "Z")):
                ph = (t * 0.5 + i * 0.5) % 1
                p.setOpacity(math.sin(ph * math.pi))
                self._sprite(p, ("zz", s), (0, 0, 14, 14), lambda q: self._zz(q, s, 9 + i * 3),
                             x - 24 - ph * 5, y - 12 - ph * 14)
            p.setOpacity(1)
        if b.error:
            self._sprite(p, ("oops",), (12, -12, 16, 16), self._oops, x, y)
        elif b.task is not None and b.task.done:
            self._sprite(p, ("done",), (12, -11, 14, 14), self._done, x, y)

    @staticmethod
    def _energy(q, e, col):
        bar = QRectF(-12, -6, 24, 3.4)
        q.setPen(Qt.NoPen)
        q.setBrush(shade(0.6))
        q.drawRoundedRect(bar.adjusted(-1, -1, 1, 1), 2.7, 2.7)
        if e > 0:
            q.setBrush(qc(col))
            q.drawRoundedRect(QRectF(bar.left(), bar.top(), max(3.4, bar.width() * e), bar.height()), 1.7, 1.7)

    @staticmethod
    def _zz(q, s, px):
        q.setFont(font(px, QFont.Bold))
        q.setPen(qc("#dfe8ff"))
        q.drawText(QRectF(0, 0, 14, 14), Qt.AlignCenter, s)

    @staticmethod
    def _oops(q):
        q.setPen(pen("#ffffff", 1.2))
        q.setBrush(qc(T.BAD))
        q.drawEllipse(QPointF(20, -4), 6, 6)
        q.setFont(font(9, QFont.Black))
        q.drawText(QRectF(14, -10.5, 12, 12), Qt.AlignCenter, "!")

    @staticmethod
    def _done(q):
        q.setPen(pen("#ffffff", 1.2))
        q.setBrush(qc(T.GOOD))
        q.drawEllipse(QPointF(19, -4), 4.6, 4.6)
        q.setBrush(Qt.NoBrush)
        q.drawPolyline(poly(17, -3.8, 18.6, -2.2, 21.2, -5.4))

    def _coin(self, p, x, y, spin):
        """Летящая монета: восемь готовых поворотов."""
        i = round(abs(math.cos(spin * 0.35)) * 8)
        self._sprite(p, ("coin", i), (-6, -6, 12, 12),
                     lambda q: IsoOfficeRenderer._coin(self, q, 0, 0, math.acos(i / 8) / 0.35), x, y)
