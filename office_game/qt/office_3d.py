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
    fn = {"tray": M.tray, "desk": M.desk, "folder": M.folder, "leds": _leds, "code": _code_window}.get(what)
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
        self._add_trays(solid, clear, world, tick, t)
        x, y = C.COFFEE_POS
        for i in range(3):                              # пар
            ph = (t * 0.5 + i / 3) % 1
            clear.append(Draw(shape("glow"), place(x + 0.5 + math.sin(ph * 6 + i) * 0.04, y + 0.40, 0.66 + ph * 0.75,
                                                   scale=0.03 + ph * 0.07),
                              tint("#ffffff", 0.40 * math.sin(ph * math.pi))))
        heads = {}
        cells = {(d.x, d.y) for d in world.desks}
        for b in world.bots:
            heads[b.id] = self._add_bot(solid, clear, lights, b, frac, t, cells)
        for i in self._facing.keys() - heads.keys():
            del self._facing[i]
        solid += still                                  # остров последним: закрытое предметами не раскрашивается зря
        if hover:
            clear.append(Draw(shape("tile"), place(*hover), _tint(T.ACCENT, 0.35), gloss=0))
            clear.append(Draw(shape("border"), place(*hover), _tint(lighten(T.ACCENT, 0.2), 0.95), gloss=0))
        self._prepare(ti)
        return solid, clear, lights, heads

    def _still(self, ti):
        """То, что стоит на месте весь ранг: остров, приём, отправка и кофемашина."""
        return [Draw(self._mesh("island", ti), gloss=0.12),
                Draw(self._shape("coffee"), place(*C.COFFEE_POS), gloss=0.6),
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
            solid.append(Draw(self._shape("card"), base * place(x + 0.04, y + 0.006, z + 0.035,
                                                                scale=(max(0.02, (w - 0.08) * pr), 1.0, 0.045)),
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
            solid.append(self._keep(("paper", i, task.kind), lambda: Draw(self._folder(task.kind), place(
                x + 0.37, y + 0.24 + (i % 3) * 0.26, 0.39 + (i // 3) * 0.055, turn=((i * 37) % 7 - 3) * 0.05))))
        if len(world.inbox) >= C.INBOX_CAPACITY:
            clear.append(Draw(self._shape("border"), place(x, y, 0.004), tint(T.BAD, 0.55 + 0.4 * math.sin(t * 6)),
                              gloss=0))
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
                    clear.append(Draw(self._shape("ring"), place(x + 0.5, y + 0.5, M.RIM_Z + 0.06, scale=(r, r, 1.0)),
                                      tint(M.GOLD, 0.9 * (1 - a))))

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
        walking, carrying = prog is not None, b.task is not None and not working
        done = b.task is not None and b.task.done
        turn = self._turn_to(b, dirv)
        lift, sz, roll, lean = 0.0, 1.0, 0.0, 0.0       # всё тело
        look, nod = 0.0, 0.0                            # голова: поворот и кивок
        left = right = 0.0                              # руки: градусы вперёд от «по швам»
        if walking:                                     # вразвалочку, с подскоком
            ph = prog * math.tau
            sw = math.sin(ph)
            lift, sz = abs(sw) * 0.055, 0.98 + abs(sw) * 0.04
            roll, lean, nod = 4 * sw, -5 * math.sin(prog * math.pi), 3 * abs(sw)
            left, right = 42 * sw, -42 * sw
        elif working:                                   # стучит по клавишам и кивает
            beat = t * 13 + b.id
            sz, lean, nod = 1 + math.sin(beat) * 0.008, -5.0, -5 + 2.5 * math.sin(beat * 0.5)
            left, right = 84 + 13 * math.sin(beat), 84 - 13 * math.sin(beat)
        elif drinking:                                  # подносит чашку и запрокидывает голову
            sip = max(0.0, math.sin(t * 2.6 + b.id))
            right, nod, left = 78 + 48 * sip, 12 * sip, 6.0
        elif tired:
            sz, lean, nod = 0.965 + math.sin(t * 1.3 + b.id) * 0.012, -7.0, -15 + 3 * math.sin(t * 1.3 + b.id)
            left = right = 9.0 + 3 * math.sin(t * 1.3 + b.id)
        else:                                           # дышит и осматривается
            br = math.sin(t * 2.4 + b.id * 1.7)
            sz, left, right = 1 + br * 0.012, 4 * br, 4 * br
            look = max(-1.0, min(1.0, math.sin(t * 0.45 + b.id * 2.1) * 1.6)) * 0.38
            nod = 2 * br
        if b.error and not walking:                     # мотает головой: что-то не так
            look = 0.26 * math.sin(t * 9) * max(0.0, math.sin(t * 1.7 + b.id))
        if carrying:
            left = 66 + left * 0.08
            right = max(right, left) if drinking else left
        color = bot_color(b.color)
        sxy = 1.5 - sz / 2
        m = place(x, y, lift, turn, (sxy, sxy, sz), roll, lean)
        hue = _tint("#ffb3ad") if b.error else G.WHITE  # у бота с ошибкой краска краснеет
        solid.append(Draw(self._mesh("torso", color, b.id, not walking), m, hue, gloss=0.7))
        if walking:                                     # ступни переступают отдельно от тела
            ground = place(x, y, 0, turn)
            for s in (-1, 1):
                step = s * math.sin(ph)
                solid.append(Draw(self._mesh("foot", color),
                                  ground * place(s * 0.115, -0.12 * step, max(0.0, s * math.cos(ph)) * 0.09,
                                                                                 pitch=-14 * step), hue, gloss=0.7))
        px, pz = M.SHOULDER
        if left == right:
            solid.append(Draw(self._mesh("arms", color), m * place(0, 0, pz, pitch=left), hue, gloss=0.7))
        else:
            for s, a in ((-1, left), (1, right)):
                solid.append(Draw(self._mesh("arm", s, color), m * place(s * px, 0, pz, pitch=a), hue, gloss=0.7))
        head = m * place(0, 0, M.HEAD_Z, look, pitch=nod)
        solid.append(Draw(self._mesh("head", color), head, hue, gloss=0.9))
        # лицо
        mood = "error" if b.error else "tired" if tired else "happy" if done else "open"
        blink = mood == "open" and (t + b.id * 0.83) % 4.3 < 0.13
        solid.append(Draw(self._mesh("eyes", mood),
                          head * place(0, 0, M.EYES_Z, scale=(1.0, 1.0, 0.18) if blink else None),
                          _tint(O.EYE_ERR if b.error else O.EYE_TIRED if tired else O.EYE), shadow=False, gloss=0))
        # лампочка на антенне
        light = (T.BAD if b.error else O.LIGHT_WORK if working else O.LIGHT_DRINK if drinking
                 else O.EYE_TIRED if tired else O.LIGHT_IDLE)
        pulse = 0.1 if tired else 0.5 + 0.5 * math.sin(t * (5 if working else 2.4) + b.id)
        glow = self._shape("glow")
        solid.append(Draw(glow, head * place(0, 0, M.LAMP_Z, scale=0.047), _tint(lighten(light, 0.25))))
        clear.append(Draw(glow, head * place(0, 0, M.LAMP_Z, scale=0.07 + 0.03 * pulse),
                          tint(light, 0.15 + 0.2 * pulse)))
        if b.error:
            lights.insert(0, ((x, y, 1.5), 1.2 + 0.8 * math.sin(t * 6), T.BAD))
        if carrying:                                    # папка в руках (за работой она на экране)
            solid.append(Draw(self._folder(b.task.kind), m * place(0, 0.33, 0.345, pitch=32)))
        if drinking:
            a = math.radians(right)
            solid.append(Draw(self._shape("cup"), m * place(px - 0.02, 0.235 * math.sin(a) + 0.05 + 0.09 * sip,
                                                            pz + 0.03 - 0.235 * math.cos(a) + 0.03 * sip,
                                                            pitch=40 * sip)))
        return x, y, 1.26 + lift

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
