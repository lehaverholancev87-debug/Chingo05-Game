"""Прототип: офис в изометрии, «диорама», парящая в пустоте.

Включается так: python main.py --iso (или переменная окружения OFFICE_VIEW=iso).
Интерфейс тот же, что у OfficeRenderer из office.py; оттуда же берутся темы, цвета,
кеш спрайтов, «пилюли», папки и монеты.

Координаты офиса: gx вправо-вниз, gy влево-вниз (в клетках), z вверх (в пикселях).
Свет сверху-слева: верх предмета самый светлый, грань +y (левая) средняя, грань +x (правая) тёмная.
"""

import math
import random

from PySide6.QtCore import QLineF, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen, QPixmap, QTransform

from .. import config as C
from ..i18n import language, tr
from . import icons
from . import moments as N
from . import office as O
from . import props
from . import theme as T
from .office import (INK, INK_2, LABEL_INK, PAPER, PAPER_SHADE, STEEL, THEMES, bot_color, darken, ellipse,
                     font, lgrad, lighten, mix, pen, poly, qc, rgrad, rrect, shade, soft_shadow, vgrad)

HW, HH = 32, 16                 # половина ромба клетки
GW, GH = C.GRID_W, C.GRID_H
WALL_H = 78                     # высота стен
WALL_T = 0.2                    # толщина стен, в клетках
SLAB = 22                       # толщина острова
MARGIN = 26
X0 = MARGIN + (GH + WALL_T) * HW            # экранная точка угла (0, 0, 0)
Y0 = MARGIN + WALL_H + 2 * WALL_T * HH
WORLD_W = X0 + (GW + WALL_T) * HW + MARGIN
WORLD_H = Y0 + (GW + GH) * HH + SLAB + 44
UNIT = 36                       # единиц на клетку в плоскости стены (длина ребра клетки на экране)
SPRING_S = 0.55                 # сколько секунд «выпрыгивает» новый стол


def iso(gx, gy, z=0.0):
    return X0 + (gx - gy) * HW, Y0 + (gx + gy) * HH - z


def unproject(px, py):
    a, b = (px - X0) / HW, (py - Y0) / HH
    return (a + b) / 2, (b - a) / 2


def floor_tr(ox=X0, oy=Y0):
    """Плоскость пола: единица = клетка."""
    return QTransform(HW, HH, -HW, HH, ox, oy)


def wall_x_tr(px, py):
    """Плоскость y=const (смотрит влево-вниз): u вдоль gx, v вниз."""
    return QTransform(HW / UNIT, HH / UNIT, 0, 1, px, py)


def wall_y_tr(px, py):
    """Плоскость x=const (смотрит вправо-вниз): u против gy, чтобы текст не был зеркальным."""
    return QTransform(HW / UNIT, -HH / UNIT, 0, 1, px, py)


def _loc(gx, gy, z=0.0):
    """Локальные координаты спрайта: (0, 0) — задний угол клетки."""
    return (gx - gy) * HW, (gx + gy) * HH - z


def quad(q, pts, brush, pn=None):
    q.setPen(pn if pn is not None else Qt.NoPen)
    q.setBrush(brush)
    q.drawPolygon(poly(*[v for pt in pts for v in pt]))


def box(q, x0, y0, z0, x1, y1, z1, col, pr=_loc, edge=0.35):
    """Коробка: верх и две видимые грани. Швы закрыты контуром того же цвета."""
    left, right = darken(col, 0.13), darken(mix(col, "#2a2f55", 0.14), 0.24)
    a, b, c, d = pr(x0, y1, z1), pr(x1, y1, z1), pr(x1, y0, z1), pr(x0, y0, z1)
    a0, b0, c0 = pr(x0, y1, z0), pr(x1, y1, z0), pr(x1, y0, z0)
    quad(q, (a, b, b0, a0), vgrad(a[1], b0[1], left, darken(left, 0.10)), pen(left, 0.4))
    quad(q, (b, c, c0, b0), vgrad(c[1], b0[1], right, darken(right, 0.12)), pen(right, 0.4))
    quad(q, (a, b, c, d), lgrad(a[0], a[1], c[0], c[1], lighten(col, 0.10), col), pen(col, 0.4))
    if edge:                                    # светлая кромка: предмет читается объёмным
        q.setPen(pen("#ffffff", 0.7, edge))
        q.drawLine(QPointF(*a), QPointF(*b))
        q.drawLine(QPointF(*b), QPointF(*c))


def floor_shadow(q, x0, y0, x1, y1, blur=0.22, alpha=0.4, ox=0.0, oy=0.0):
    q.save()
    q.setTransform(floor_tr(ox, oy), True)
    soft_shadow(q, QRectF(x0, y0, x1 - x0, y1 - y0), 0.06, blur, alpha)
    q.restore()


def ease_out_back(k):
    s = 1.9
    k -= 1
    return 1 + (s + 1) * k ** 3 + s * k * k


class IsoOfficeRenderer(O.OfficeRenderer):
    SOLID = None
    WORLD_W = WORLD_W
    WORLD_H = WORLD_H
    # то, что «Вписать» помещает в свободное место: остров вместе со стенами
    ROOM = (MARGIN - 6.0, MARGIN - 6.0, WORLD_W - MARGIN + 6.0, WORLD_H - 34.0)

    WALLS = ((-WALL_T, -WALL_T, GW, 0), (-WALL_T, 0, 0, GH))       # задняя и левая: x0, y0, x1, y1

    def __init__(self):
        super().__init__()
        self._desk_born = None          # (x, y) стола -> когда появился (None: стоял с начала)
        self._desk_ids = set()          # какие столы были в прошлом кадре

    # --- публичное -------------------------------------------------------
    @staticmethod
    def cell_at(x, y):
        gx, gy = unproject(x, y)
        cell = math.floor(gx), math.floor(gy)
        return cell if 0 <= cell[0] < GW and 0 <= cell[1] < GH else None

    @staticmethod
    def at(gx, gy, z=0.0):
        """Где на картинке точка офиса; z — высота в единицах стены. 3D подставляет свою перспективу."""
        return iso(gx, gy, z)

    @staticmethod
    def cell_center(x, y):
        return iso(x + 0.5, y + 0.5)

    def paint(self, p, world, frac, t, hover=None):
        p.save()
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform | QPainter.TextAntialiasing)
        self._update_scale(p, t)
        ti = max(0, min(world.rank_index, len(THEMES) - 1))
        th = THEMES[ti]
        tick = world.tick + frac
        self._track_desks(world, t)

        self._look = {**C.PLAIN, **world.looks}

        self._draw_static(p, ti, tuple(world.free_slots()))
        self._iso_clock(p, tick)
        self._on_wall(p, th, world, t)
        if self.preview_grid:
            self._grid(p)
        if hover:
            self._hover(p, th, hover)

        # дальние предметы раньше ближних: глубина = gx + gy середины предмета
        def thing(what, i, x, y):
            self._thing(p, world, what, i, x, y, ti, tick, t)
        items = [(x + y + self.DEPTH[what], lambda v=(what, i, x, y): self._shown(p, *v, t, thing))
                 for what, i, x, y in world.things()]
        cells = {(x, y): what for what, _, x, y in world.things()}
        if world.find:
            items.append((world.find["x"] + world.find["y"] + 1, lambda: self._find(p, world.find, tick, t)))
        heads, stands = {}, {}
        self.spots = {}
        for bot in world.bots:
            bx, by, dirv, prog = self._bot_pos(bot, frac)
            if bot.cmd is not None and bot.cmd.name == "drink" and bot.cmd.result is None:
                dirv = (0, -1)
            gx, gy = self._stand(bot, bx, by, prog, cells)
            age = self.moments.arrival_age(bot.id, t)
            if age is not None and age < N.RELEASE:     # ещё на корабле
                continue
            heads[bot.id] = iso(gx, gy, 50)
            self.spots[bot.id] = *iso(gx, gy), *heads[bot.id]
            stands[bot.id] = gx - 0.5, gy - 0.5
            items.append((gx + gy, lambda b=bot, gx=gx, gy=gy, dv=dirv, pr=prog:
                          self._falling(p, b, *iso(gx, gy), t, lambda: self._iso_bot(p, world, b, gx, gy, dv, pr, t))))
        items.sort(key=lambda it: it[0])
        for _, fn in items:
            fn()
        self._draw_ghost(p, world, thing)
        self._ships(p, t)

        self._sparks(p, t, stands)
        self._iso_labels(p, world)
        for bot in world.bots:
            if bot.id in heads and bot.speech and bot.speech_until > world.tick:
                self._iso_bubble(p, bot, *heads[bot.id])
        self._iso_floaters(p, world, tick)
        p.save()
        p.translate((WORLD_W - O.WORLD_W) / 2, 0)
        self._banner(p, world, tick)
        p.restore()
        p.restore()

    SQUASH = 0.5
    # на сколько середина предмета ближе к нам, чем задний угол его клетки
    DEPTH = {"inbox": 0.75, "outbox": 1.25, "coffee": 0.75, "desk": 0.83, "decor": 0.8}

    @staticmethod
    def _base(x, y):
        return iso(x + 0.45, y + 0.35)

    def _thing(self, p, world, what, i, x, y, ti, tick, t):
        if what in ("inbox", "outbox"):
            self._iso_tray(p, world, what, i, (x, y), tick, t)
        elif what == "coffee":
            self._iso_coffee(p, x, y, t)
        elif what == "decor":
            self._prop(p, world.decor[i]["key"], i, *self._base(x, y), t)
        else:
            d = world.desks[i]
            (x0, y0), (x1, y1) = iso(d.x, d.y), iso(x, y)
            p.save()
            p.translate(x1 - x0, y1 - y0)
            self._iso_desk(p, ti, d, t)
            (self._iso_pc if world.has("rtx5090") else self._iso_office_pc)(p, d, t)
            p.restore()

    @staticmethod
    def _cell_mark(p, x, y, col):
        p.save()
        p.setTransform(floor_tr(), True)
        rrect(p, x + 0.04, y + 0.04, 0.92, 0.92, 0.12, qc(col, 0.4), QPen(qc(col), 0.07))
        p.restore()

    @staticmethod
    def _grid(p):
        p.save()
        p.setTransform(floor_tr(), True)
        p.setPen(QPen(qc("#ffffff", 0.55), 0.035))
        p.drawLines([QLineF(i, 0, i, GH) for i in range(1, GW)] + [QLineF(0, j, GW, j) for j in range(1, GH)])
        p.restore()

    # магазин и вывеска висят на левой стене; их прямоугольники в плоскости этой стены
    @staticmethod
    def _shop_rect():
        return QRectF(6, WALL_H - 2 - props.KIOSK_H, props.KIOSK_W, props.KIOSK_H)

    @staticmethod
    def _sign_rect():
        return QRectF(154, 4, 160, 22)

    @staticmethod
    def _left_wall():
        return wall_y_tr(*iso(0, GH, WALL_H))

    def landmark_at(self, x, y):
        back, _ = self._left_wall().inverted()
        pt = back.map(QPointF(x, y))
        return super().landmark_at(pt.x(), pt.y())

    def _on_wall(self, p, th, world, t):
        for what, r, draw in (("shop", self._shop_rect(), props.kiosk),
                              ("sign", self._sign_rect(), lambda q: props.sign(q, world.company_name, th["accent"],
                                                                               r.width(), r.height()))):
            age = self._poked(what, 0, t)
            p.save()
            p.setTransform(self._left_wall(), True)
            if age is not None:
                self._swing(p, r.center().x(), r.bottom(), age)
            p.translate(r.topLeft())
            draw(p)
            p.restore()

    @staticmethod
    def _floor_at(x, y):
        return iso(x + 0.5, y + 0.5)

    def _track_desks(self, world, t):
        cells = {(d.x, d.y) for d in world.desks}
        if self.moments.update(world, t):               # другой мир (испытание): его столы стояли с начала
            self._desk_born = None
        if self._desk_born is None:
            self._desk_born = dict.fromkeys(cells)
            self._desk_ids = {id(d) for d in world.desks}
            return
        for d in world.desks:
            if (d.x, d.y) not in self._desk_born:       # переставленный стол не новый: он не выпрыгивает
                self._desk_born[d.x, d.y] = None if id(d) in self._desk_ids else t
        for c in self._desk_born.keys() - cells:
            del self._desk_born[c]
        self._desk_ids = {id(d) for d in world.desks}

    @staticmethod
    def _stand(bot, bx, by, prog, cells):
        """Где именно в клетке стоит бот: рядом с предметом, а не внутри него. cells: клетка -> что в ней."""
        beside = {"desk": (0.36, 0.98), "inbox": (0.88, 0.5), "outbox": (0.15, 0.5), "coffee": (0.5, 0.92),
                  "decor": (0.6, 0.92)}

        def spot(x, y):
            dx, dy = beside.get(cells.get((x, y)), (0.5, 0.5))
            return x + dx, y + dy
        if prog is None:
            return spot(int(bx), int(by))
        fx, fy, tx, ty = bot.cmd.data
        a, b = spot(fx, fy), spot(tx, ty)
        return a[0] + (b[0] - a[0]) * prog, a[1] + (b[1] - a[1]) * prog

    # ================================================================ СТАТИКА
    def _draw_static(self, p, ti, empty):
        key = (ti, empty, language())
        if self._static is None or self._static_key != key:
            img = self._image(WORLD_W, WORLD_H)
            q = self._begin(img, self._rs)
            self._paint_static(q, THEMES[ti], empty)
            q.end()
            pm = QPixmap.fromImage(img)
            pm.setDevicePixelRatio(self._rs)
            self._static, self._static_key = pm, key
        p.drawPixmap(self._snap(p, 0, 0), self._static)

    def _paint_static(self, q, th, empty):
        rnd = random.Random(sum(map(ord, th["name"])))
        rim, acc = th["rim"], th["accent"]
        # свечение под островом
        mx, my = iso(GW / 2, GH / 2, -SLAB)
        q.save()
        q.translate(mx, my + 14)
        q.scale(1, 0.5)
        q.setPen(Qt.NoPen)
        q.setBrush(rgrad(0, 0, WORLD_W * 0.5, qc(acc, 0.30), qc(acc, 0)))
        q.drawEllipse(QPointF(0, 0), WORLD_W * 0.5, WORLD_W * 0.5)
        q.restore()
        # остров: тёмное основание (в том числе под стенами) и тонкая плита пола
        for b in self.WALLS:
            box(q, b[0], b[1], -SLAB, b[2], b[3], 0, darken(rim, 0.12), iso, edge=0)
        box(q, 0, 0, -SLAB, GW, GH, -5, darken(rim, 0.12), iso, edge=0)
        box(q, 0, 0, -5, GW, GH, 0, mix(th["fa"], rim, 0.25), iso)
        # светящаяся линия по торцу острова
        q.setBrush(Qt.NoBrush)
        a, b, c = iso(0, GH, -10), iso(GW, GH, -10), iso(GW, 0, -10)
        for w, al in ((5, 0.22), (1.5, 0.95)):
            q.setPen(pen(lighten(acc, 0.25), w, al))
            q.drawPolyline(poly(*a, *b, *c))
        self._iso_floor(q, th, rnd)
        self._iso_walls(q, th, rnd)
        self._iso_slots(q, empty)
        self._iso_plants(q, th)

    def _iso_floor(self, q, th, rnd):
        q.save()
        q.setTransform(floor_tr(), True)
        fa, fb, kind = th["fa"], th["fb"], th["floor"]
        q.setPen(Qt.NoPen)
        if kind in ("wood", "parquet"):
            for row in range(GH * 3):               # доски вдоль gx
                x = -rnd.uniform(0, 2)
                while x < GW:
                    w = rnd.uniform(1.6, 3.2)
                    x0, x1 = max(0, x), min(GW, x + w)
                    q.setBrush(qc(darken(mix(fa, fb, rnd.random()), rnd.uniform(0, 0.05))))
                    q.drawRect(QRectF(x0, row / 3, x1 - x0, 1 / 3))
                    q.fillRect(QRectF(x1 - 0.02, row / 3, 0.02, 1 / 3), shade(0.22))
                    x += w
                q.fillRect(QRectF(0, row / 3, GW, 0.018), shade(0.20))
        else:
            for y in range(GH):
                for x in range(GW):
                    q.setBrush(qc(darken(fa if (x + y) % 2 else fb, rnd.uniform(0, 0.025))))
                    q.drawRect(QRectF(x, y, 1, 1))
        # швы клеток: по ним видно, куда шагнёт бот
        for i in range(GW + 1):
            q.fillRect(QRectF(i - 0.012, 0, 0.024, GH), shade(0.16))
            q.fillRect(QRectF(i + 0.012, 0, 0.018, GH), qc("#ffffff", 0.16))
        for i in range(GH + 1):
            q.fillRect(QRectF(0, i - 0.012, GW, 0.024), shade(0.16))
            q.fillRect(QRectF(0, i + 0.012, GW, 0.018), qc("#ffffff", 0.16))
        if th["rug"]:
            rug = th["rug"]
            rrect(q, 1.3, 3.15, GW - 2.6, 1.7 + 0.9, 0.25, qc(rug, 0.88))
            q.setBrush(Qt.NoBrush)
            q.setPen(QPen(qc(lighten(rug, 0.45), 0.8), 0.05))
            q.drawRoundedRect(QRectF(1.45, 3.3, GW - 2.9, 2.3), 0.2, 0.2)
        # солнце из окон задней стены
        q.setPen(Qt.NoPen)
        for u, w in self._windows(th):
            x0, x1 = u / UNIT, (u + w) / UNIT
            q.setBrush(lgrad(0, 0.3, 0.4, 3.4, qc(O.SUNLIGHT, 0.50), qc(O.SUNLIGHT, 0)))
            for a, b in ((x0, (x0 + x1) / 2 - 0.05), ((x0 + x1) / 2 + 0.05, x1)):
                q.drawPolygon(poly(a + 0.15, 0.3, b + 0.15, 0.3, b + 1.3, 3.4, a + 1.3, 3.4))
        # затемнение у стен и лёгкая виньетка к ближнему углу
        q.fillRect(QRectF(0, 0, GW, 0.9), vgrad(0, 0.9, shade(0.34), shade(0)))
        q.fillRect(QRectF(0, 0, 0.9, GH), lgrad(0, 0, 0.9, 0, shade(0.38), shade(0)))
        q.fillRect(QRectF(0, 0, GW, GH), lgrad(GW * 0.45, GH * 0.45, GW, GH, shade(0), shade(0.16)))
        q.restore()

    @staticmethod
    def _windows(th):
        """Окна задней стены: [(u, ширина)] в единицах стены."""
        n, w = th["windows"], 84
        gap = (GW * UNIT - n * w) / (n + 1)
        return [(gap + i * (w + gap), w) for i in range(n)]

    def _iso_walls(self, q, th, rnd):
        top, bottom = th["wall"]
        acc, cap = th["accent"], lighten(th["rim"], 0.18)
        for b in self.WALLS:
            box(q, b[0], b[1], 0, b[2], b[3], WALL_H, cap, iso, edge=0.45)

        for back in (True, False):
            n = GW if back else GH
            ln = n * UNIT
            q.save()
            if back:
                q.setTransform(wall_x_tr(*iso(0, 0, WALL_H)), True)
            else:
                q.setTransform(wall_y_tr(*iso(0, GH, WALL_H)), True)
            dk = 0.0 if back else 0.16              # левая стена в тени
            q.fillRect(QRectF(0, 0, ln, WALL_H), vgrad(0, WALL_H, darken(top, dk), darken(bottom, dk)))
            if th["wall_kind"] == "brick":
                for r in range(int(WALL_H / 6)):
                    for i in range(-1, int(ln / 14) + 1):
                        x = i * 14 + (7 if r % 2 else 0)
                        x0, x1 = max(0, x + 0.6), min(ln, x + 13.4)
                        if x1 > x0:
                            col = darken(mix(top, bottom, rnd.random()), dk + rnd.uniform(0, 0.07))
                            q.fillRect(QRectF(x0, r * 6 + 0.6, x1 - x0, 4.8), qc(col))
            else:
                base = QRectF(0, WALL_H - 26, ln, 26)       # панель понизу
                q.fillRect(base, qc(darken(mix(bottom, acc, 0.22), dk)))
                q.fillRect(QRectF(0, base.top(), ln, 1.6), qc("#ffffff", 0.40 if back else 0.22))
                for i in range(1, n):
                    q.fillRect(QRectF(i * UNIT, base.top() + 2, 0.8, 24), shade(0.13))
            q.fillRect(QRectF(0, WALL_H - 5, ln, 5), qc(darken(th["strip"], dk)))
            q.fillRect(QRectF(0, WALL_H - 5, ln, 0.8), qc("#ffffff", 0.5))
            # затемнение в углу комнаты
            if back:
                q.fillRect(QRectF(0, 0, 40, WALL_H), lgrad(0, 0, 40, 0, shade(0.28), shade(0)))
                for u, w in self._windows(th):
                    self._iso_window(q, th, u, 12, w, 40, rnd)
                self._wall_decor(q, th)
            else:
                q.fillRect(QRectF(ln - 40, 0, 40, WALL_H), lgrad(ln - 40, 0, ln, 0, shade(0), shade(0.28)))
                self._stickers(q, ln * 0.18, 14)
            q.restore()

    @staticmethod
    def _iso_window(q, th, x, y, w, h, rnd):
        rrect(q, x - 3, y - 3, w + 6, h + 6, 2, qc(lighten(th["strip"], 0.35)), pen(shade(0.25), 0.8))
        glass = QRectF(x, y, w, h)
        q.fillRect(glass, vgrad(y, y + h, *th["sky"]))
        q.save()
        q.setClipRect(glass, Qt.IntersectClip)
        for depth in range(th["city"]):
            bx = x - 4
            while bx < x + w:
                bw = rnd.uniform(7, 13)
                bh = h * rnd.uniform(0.2, 0.62) * (1 - depth * 0.16)
                q.fillRect(QRectF(bx, y + h - bh, bw, bh), qc(mix("#8fa9c4", "#5d7898", depth / 4)))
                for k in range(int(bh / 5)):
                    if rnd.random() < 0.6:
                        q.fillRect(QRectF(bx + 2, y + h - bh + 2 + k * 5, bw - 4, 1.2), qc("#fff2c4", 0.55))
                bx += bw + rnd.uniform(0, 3)
        if not th["city"]:
            q.setPen(Qt.NoPen)
            q.setBrush(qc("#ffffff", 0.75))
            for _ in range(3):
                ax, ay = x + rnd.uniform(8, w - 12), y + rnd.uniform(8, h * 0.6)
                for dx, r in ((-6, 3.5), (0, 5), (6, 3.5)):
                    q.drawEllipse(QPointF(ax + dx, ay), r + 1, r * 0.75)
        q.setPen(Qt.NoPen)
        q.setBrush(qc("#ffffff", 0.20))
        q.drawPolygon(poly(x + w * 0.12, y, x + w * 0.34, y, x + w * 0.14, y + h, x - w * 0.08, y + h))
        q.restore()
        frame = qc(lighten(th["strip"], 0.35))
        q.fillRect(QRectF(x + w / 2 - 1.2, y, 2.4, h), frame)
        q.fillRect(QRectF(x - 5, y + h + 2, w + 10, 3.5), frame)
        q.fillRect(QRectF(x - 5, y + h + 5.5, w + 10, 2), shade(0.22))

    def _wall_decor(self, q, th):
        """Простенки между окнами: часы (стрелки рисуются каждый кадр) и логотип."""
        cu = self._clock_u(th)
        ellipse(q, cu - 11, 17, 24, 24, shade(0.25))
        ellipse(q, cu - 12, 15, 24, 24, qc("#f7f9fb"), pen(darken(th["accent"], 0.1), 2))
        for i in range(12):
            a = i * math.pi / 6
            q.setPen(pen(LABEL_INK, 0.9, 0.7))
            q.drawLine(QPointF(cu + math.cos(a) * 8.2, 27 + math.sin(a) * 8.2),
                       QPointF(cu + math.cos(a) * 9.6, 27 + math.sin(a) * 9.6))

    def _clock_u(self, th):
        u, w = self._windows(th)[0]
        return u + w + (self._windows(th)[1][0] - u - w) * 0.5

    def _iso_clock(self, p, tick):
        th = THEMES[self._static_key[0]]
        p.save()
        p.setTransform(wall_x_tr(*iso(0, 0, WALL_H)), True)
        c = QPointF(self._clock_u(th), 27)
        secs = tick / C.TICKS_PER_SEC
        for period, ln, w in ((720, 5, 1.7), (60, 8, 1.0)):
            a = secs / period * 2 * math.pi - math.pi / 2
            p.setPen(pen(LABEL_INK, w))
            p.drawLine(c, QPointF(c.x() + math.cos(a) * ln, c.y() + math.sin(a) * ln))
        p.restore()

    @staticmethod
    def _stickers(q, x, y):
        q.fillRect(QRectF(x + 2, y + 2, 58, 34), shade(0.22))
        rrect(q, x, y, 58, 34, 1.5, qc("#eef2f6"), pen(STEEL, 1.4))
        for i in range(8):
            col, row = i % 4, i // 4
            q.fillRect(QRectF(x + 6 + col * 12.4, y + 5 + row * 13.5 + (i % 3), 9, 9), qc(O.STICKY[i % 4]))

    @staticmethod
    def _iso_slots(q, empty):
        q.save()
        q.setTransform(floor_tr(), True)
        for x, y in empty:
            pn = QPen(shade(0.42), 0.035)
            pn.setDashPattern([3, 3])
            q.setPen(pn)
            q.setBrush(qc("#ffffff", 0.16))
            q.drawRoundedRect(QRectF(x + 0.14, y + 0.14, 0.72, 0.72), 0.1, 0.1)
            q.setPen(pen(shade(0.42), 0.055))
            q.drawLine(QPointF(x + 0.38, y + 0.5), QPointF(x + 0.62, y + 0.5))
            q.drawLine(QPointF(x + 0.5, y + 0.38), QPointF(x + 0.5, y + 0.62))
        q.restore()

    def _iso_plants(self, q, th):
        """Растения (в гараже — коробки) в дальних углах; в ближнем висит магазин."""
        for x, y in ((0.08, 0.08), (GW - 0.75, 0.08)):
            ox, oy = iso(x, y)
            q.save()
            q.translate(ox, oy)
            floor_shadow(q, 0.05, 0.05, 0.8, 0.7)
            if th["name"] == "garage":
                box(q, 0.05, 0.05, 0, 0.62, 0.62, 17, O.CARDBOARD)
                box(q, 0.12, 0.14, 17, 0.5, 0.52, 28, lighten(O.CARDBOARD, 0.08))
            else:
                box(q, 0.14, 0.14, 0, 0.54, 0.54, 13, th["accent"])
                px, py = _loc(0.34, 0.34, 13)
                ellipse(q, px - 9, py - 4, 18, 8, qc("#4a3a30"))
                rnd = random.Random(7)
                leaves = sorted(((i * math.tau / 11, rnd.uniform(15, 25)) for i in range(11)),
                                key=lambda lf: math.sin(lf[0]))
                for a, ln in leaves:                # дальние листья темнее и рисуются первыми
                    tx, ty = px + math.cos(a) * ln * 0.72, py - 21 + math.sin(a) * ln * 0.38
                    path = QPainterPath(QPointF(px, py))
                    path.quadTo(QPointF(px + math.cos(a) * 3 - 5, py - 19), QPointF(tx, ty))
                    path.quadTo(QPointF(px + math.cos(a) * 3 + 6, py - 11), QPointF(px, py))
                    k = (math.sin(a) + 1) / 2
                    q.setPen(pen(darken(O.LEAF_DARK, 0.15), 0.5))
                    q.setBrush(lgrad(tx, ty, px, py, mix(O.LEAF_DARK, lighten(O.LEAF, 0.15), k), O.LEAF_DARK))
                    q.drawPath(path)
            q.restore()

    # ================================================================ ДИНАМИКА
    def _hover(self, p, th, hover):
        p.save()
        p.setTransform(floor_tr(), True)
        r = QRectF(hover[0] + 0.05, hover[1] + 0.05, 0.9, 0.9)
        p.setBrush(qc(T.ACCENT, 0.24))
        p.setPen(QPen(qc(T.ACCENT), 0.06))
        p.drawRoundedRect(r, 0.12, 0.12)
        p.restore()

    # --- столы ---
    def _iso_desk_sprite(self, ti, kind):
        wood, col, bezel = self._wood(THEMES[ti]), T.TASK[kind], self._case(INK_2)
        neon = self._look["desk"] == "desk_neon"

        def draw(q):
            floor_shadow(q, 0.08, 0.10, 1.02, 0.74)
            box(q, 0.10, 0.10, 0, 0.17, 0.58, 15, darken(wood, 0.14), edge=0)
            box(q, 0.62, 0.10, 0, 0.90, 0.56, 15, lighten(wood, 0.12), edge=0)
            # ящики тумбы цвета задачи
            q.save()
            q.setTransform(wall_x_tr(*_loc(0.62, 0.56, 15)), True)
            for i in range(2):
                rrect(q, 1.2, 2.2 + i * 6, 7.7, 5, 0.8, qc(darken(col, 0.08 + i * 0.08)))
                q.fillRect(QRectF(3.6, 4 + i * 6, 2.8, 0.9), qc("#ffffff", 0.75))
            q.restore()
            box(q, 0.05, 0.06, 15, 0.95, 0.64, 18, wood)
            if neon:
                rim = poly(*_loc(0.05, 0.64, 16), *_loc(0.95, 0.64, 16), *_loc(0.95, 0.06, 16))
                q.setBrush(Qt.NoBrush)
                for w, a in ((5, 0.3), (1.6, 1)):
                    q.setPen(pen(props.NEON, w, a))
                    q.drawPolyline(rim)
            # монитор
            box(q, 0.44, 0.20, 18, 0.62, 0.34, 19, STEEL, edge=0)
            box(q, 0.51, 0.23, 19, 0.56, 0.27, 24, STEEL, edge=0)
            box(q, 0.18, 0.20, 22, 0.90, 0.27, 43, bezel, edge=0.3)
            # клавиатура и мышь
            box(q, 0.34, 0.44, 18, 0.68, 0.56, 19, PAPER, edge=0.6)
            box(q, 0.75, 0.47, 18, 0.80, 0.54, 19.2, col, edge=0.4)
            if kind == "doc":
                for i in range(3):
                    box(q, 0.09 + i * 0.01, 0.36, 18 + i * 1.6, 0.27, 0.56, 19.4 + i * 1.6,
                        PAPER if i % 2 else lighten(col, 0.6), edge=0.5)
            elif kind == "code":
                box(q, 0.13, 0.42, 18, 0.23, 0.52, 24, col)
                ellipse(q, _loc(0.18, 0.47, 24)[0] - 2, _loc(0.18, 0.47, 24)[1] - 1, 4, 2, qc(O.COFFEE))
            elif kind == "design":
                box(q, 0.08, 0.36, 18, 0.30, 0.58, 19, INK_2)
                for i, c in enumerate(("#ff6b6b", "#ffd166", "#4ecdc4")):
                    cx_, cy_ = _loc(0.13 + i * 0.06, 0.47, 19)
                    ellipse(q, cx_ - 1.5, cy_ - 0.8, 3, 1.6, qc(c))
            else:
                box(q, 0.07, 0.32, 18, 0.26, 0.58, 35, INK_2)
        return draw

    def _iso_desk(self, p, ti, desk, t):
        X, Y = iso(desk.x, desk.y)
        born = self._desk_born.get((desk.x, desk.y))
        k = 1.0
        if born is not None:
            age = (t - born) / SPRING_S
            if 0 <= age < 1:
                k = max(0.02, ease_out_back(age))
            else:
                self._desk_born[(desk.x, desk.y)] = None
        p.save()
        p.translate(X, Y)
        if k != 1.0:                                # растёт из середины клетки
            p.translate(0, HH)
            p.scale(k, k)
            p.translate(0, -HH)
        self._sprite(p, ("isodesk", *self._desk_key(ti, desk.kind)), (-HW - 4, -46, 2 * HW + 12, 2 * HH + 56),
                     self._iso_desk_sprite(ti, desk.kind), 0, 0)
        self._iso_screen(p, desk, t)
        p.restore()

    @staticmethod
    def _iso_wires(q):
        """Провода: от мыши в корпус и от корпуса по полу."""
        q.setBrush(Qt.NoBrush)
        for col, w, pts in ((INK, 1.1, ((0.80, 0.34, 18), (0.93, 0.30, 19), (0.98, 0.28, 31), (1.06, 0.24, 25))),
                            (INK, 1.3, ((1.13, 0.0, 3), (1.24, 0.10, 0), (1.18, 0.40, 0), (1.05, 0.52, 0)))):
            a, b, c, d = (QPointF(*_loc(*v)) for v in pts)
            path = QPainterPath(a)
            path.cubicTo(b, c, d)
            q.setPen(pen(col, w))
            q.drawPath(path)

    def _iso_office_pc(self, p, desk, _t):
        """Обычный ПК справа от стола."""
        col, case = T.TASK[desk.kind], self._case("#dfe4ec")

        def draw(q):
            box(q, 0.99, -0.10, 0, 1.15, 0.34, 25, case)
            q.save()
            q.setTransform(wall_x_tr(*_loc(0.99, 0.34, 25)), True)
            w = 0.16 * UNIT
            rrect(q, 0.6, 1, w - 1.2, 23, 0.8, qc(INK_2))
            rrect(q, 1.2, 3, w - 2.4, 1.6, 0.4, qc("#c3cbd9"))
            rrect(q, 1.2, 6, w - 2.4, 1.2, 0.4, qc(col))
            ellipse(q, w / 2 - 1, 9.5, 2, 2, qc("#7dffb0"))
            q.restore()
            self._iso_wires(q)
        X, Y = iso(desk.x, desk.y)
        self._sprite(p, ("isoofficepc", desk.kind, case), (HW * 0.3, -24, HW * 1.3, 2 * HH + 28), draw, X, Y)

    def _iso_pc(self, p, desk, t):
        """ПК с RTX 5090 справа от стола: стеклянный бок и три цветных вентилятора."""
        case = self._case(INK_2)

        def draw(q):
            box(q, 0.99, -0.10, 0, 1.15, 0.34, 25, case)
            self._iso_wires(q)
            q.setTransform(wall_y_tr(*_loc(1.15, 0.34, 25)), True)
            rrect(q, 1.2, 1.5, 0.44 * UNIT - 2.4, 22, 1, qc("#141927"))
            rrect(q, 2, 13.5, 0.44 * UNIT - 4, 5, 0.8, qc(STEEL))
            rrect(q, 2, 12.5, 0.44 * UNIT - 4, 0.9, 0.4, qc("#76e04a"))
        X, Y = iso(desk.x, desk.y)
        self._sprite(p, ("isopc", case), (HW * 0.3, -24, HW * 1.3, 2 * HH + 28), draw, X, Y)
        p.setPen(Qt.NoPen)
        for i in range(3):
            gx, gy = _loc(1.07, 0.34, 20 - i * 7)
            p.setBrush(QColor.fromHsvF((t * 0.25 + i * 0.13 + desk.x * 0.1) % 1, 0.75, 1.0))
            p.drawEllipse(QPointF(X + gx, Y + gy), 1.8, 2.2)

    @staticmethod
    def _iso_screen(p, desk, t):
        col = T.TASK[desk.kind]
        user = desk.user
        working = (user is not None and user.cmd is not None and user.cmd.name == "work"
                   and user.cmd.result is None)
        if working:                                 # экран освещает стол и пол перед ним
            gx, gy = _loc(0.5, 0.6, 22)
            p.setPen(Qt.NoPen)
            p.setBrush(rgrad(gx, gy, 36, qc(col, 0.42), qc(col, 0)))
            p.drawEllipse(QPointF(gx, gy), 36, 26)
        p.save()
        p.setTransform(wall_x_tr(*_loc(0.18, 0.27, 43)), True)
        w, h = 0.72 * UNIT, 21
        scr = QRectF(1.3, 1.3, w - 2.6, h - 2.6)
        p.setPen(Qt.NoPen)
        if working:
            p.setBrush(vgrad(scr.top(), scr.bottom(), lighten(col, 0.30), col))
            p.drawRoundedRect(scr, 1, 1)
            p.setBrush(qc("#ffffff", 0.88))
            step = 2.7
            off, seed = (t * 6) % step, int(t * 6 / step) + desk.x * 7
            for i in range(5):                      # строчки «кода» бегут вверх
                y = scr.top() + 1 + i * step - off
                if y < scr.top() + 0.4:
                    continue
                rnd = random.Random((seed + i) * 131 + desk.y)
                ind = rnd.choice((0, 0, 2, 4))
                p.drawRoundedRect(QRectF(scr.left() + 2 + ind, y, rnd.uniform(5, scr.width() - 9), 1.2), 0.5, 0.5)
            c = user.cmd
            pr = max(0.0, min(1.0, 1 - c.left / c.total)) if c.total else 0
            p.setBrush(qc(darken(col, 0.45), 0.8))
            p.drawRoundedRect(QRectF(scr.left() + 1.5, scr.bottom() - 3.2, scr.width() - 3, 2), 1, 1)
            p.setBrush(qc("#ffffff"))
            p.drawRoundedRect(QRectF(scr.left() + 1.5, scr.bottom() - 3.2, max(2, (scr.width() - 3) * pr), 2), 1, 1)
        else:
            p.setBrush(vgrad(scr.top(), scr.bottom(), mix(col, INK, 0.50), mix(col, INK, 0.72)))
            p.drawRoundedRect(scr, 1, 1)
            icons.draw(p, O.SCREEN_ICONS[desk.kind], scr.adjusted(0, 1.5, 0, -1.5), lighten(col, 0.45))
            if desk.claimed_by is not None:
                p.setPen(Qt.NoPen)
                p.setBrush(qc(T.WARN))
                p.drawEllipse(QPointF(scr.right() - 2.5, scr.top() + 2.5), 1.5, 1.5)
        p.setPen(Qt.NoPen)
        p.setBrush(qc("#ffffff", 0.13))
        p.drawPolygon(poly(scr.left(), scr.top(), scr.left() + 9, scr.top(), scr.left() + 4, scr.bottom(),
                           scr.left(), scr.bottom()))
        p.restore()
        if desk.kind == "ai":                       # огоньки сервера
            p.setPen(Qt.NoPen)
            for i in range(4):
                on = (int(t * 8) + i * 3) % 5 < 3 if working else i == 0
                x, y = _loc(0.16, 0.58, 32 - i * 3.4)
                p.setBrush(qc(lighten(col, 0.35) if on else "#59647a"))
                p.drawEllipse(QPointF(x, y), 1.1, 1.1)

    # --- лотки ---
    @staticmethod
    def _iso_tray_sprite(kind):
        acc = T.ACCENT if kind == "in" else T.GOOD
        x0, x1 = (0.06, 0.60) if kind == "in" else (0.40, 0.94)

        def draw(q):
            floor_shadow(q, x0, 0.08, x1 + 0.08, 1.0)
            box(q, x0, 0.08, 0, x1, 0.92, 13, darken(acc, 0.18))
            box(q, x0 - 0.02, 0.06, 13, x1 + 0.02, 0.94, 17, PAPER, edge=0.7)
            top = [_loc(x0 + 0.06, 0.86, 17), _loc(x1 - 0.06, 0.86, 17), _loc(x1 - 0.06, 0.14, 17),
                   _loc(x0 + 0.06, 0.14, 17)]
            quad(q, top, qc(mix(acc, INK, 0.45)))
        return draw

    def _iso_tray(self, p, world, what, i, pos, tick, t):
        kind = "in" if what == "inbox" else "out"
        X, Y = iso(*pos)
        if kind == "out":
            recent = [f for f in world.floaters if tick - f["born"] < 16]
            if recent:                              # волна по полу при сдаче задачи
                age = max(0.0, (tick - recent[-1]["born"]) / 16)
                p.setBrush(Qt.NoBrush)
                x, y = iso(pos[0] + 0.67, pos[1] + 0.5)
                for delay in (0.0, 0.25):
                    a = (age - delay) / (1 - delay)
                    if 0 < a < 1:
                        p.setPen(pen(T.GOLD, 3.5 - 2 * a, 0.9 * (1 - a)))
                        p.drawEllipse(QPointF(x, y), 24 + a * 36, 12 + a * 18)
        self._sprite(p, ("isotray", kind), (-HW - 4, -22, 2 * HW + 12, 2 * HH + 34), self._iso_tray_sprite(kind), X, Y)
        if kind == "in":
            _, tasks, room = O.split_tasks(world)[i]
            step = min(3.2, 24 / math.ceil(room / 3))       # большая стопка плотнее
            for k, task in enumerate(tasks):
                x, y = iso(pos[0] + 0.33, pos[1] + 0.26 + (k % 3) * 0.24, 17 + (k // 3) * step)
                self._iso_folder(p, task.kind, x, y)
            if len(world.inbox) >= world.inbox_capacity:
                p.save()
                p.setTransform(floor_tr(), True)
                p.setBrush(Qt.NoBrush)
                p.setPen(QPen(qc(T.BAD, 0.5 + 0.45 * math.sin(t * 6)), 0.07))
                p.drawRoundedRect(QRectF(pos[0] + 0.01, pos[1] + 0.01, 0.72, 0.98), 0.08, 0.08)
                p.restore()
        else:
            x, y = iso(pos[0] + 0.67, pos[1] + 0.5, 32 + math.sin(t * 2) * 2)      # монета парит над лотком
            p.setPen(Qt.NoPen)
            p.setBrush(rgrad(x, y, 20, qc(T.GOLD, 0.38), qc(T.GOLD, 0)))
            p.drawEllipse(QPointF(x, y), 20, 20)
            w = 9 * max(0.12, abs(math.cos(t * 1.3)))
            p.setPen(pen(darken(T.GOLD, 0.3), 1))
            p.setBrush(lgrad(x - 8, y - 8, x + 8, y + 8, "#fff1b0", T.GOLD))
            p.drawEllipse(QPointF(x, y), w, 9)
            if w > 5:
                p.setBrush(Qt.NoBrush)
                p.setPen(pen("#fff6d0", 0.9, 0.9))
                p.drawEllipse(QPointF(x, y), w * 0.74, 6.7)

    def _iso_folder(self, p, kind, x, y):
        def draw(q):
            box(q, -0.17, -0.10, 0, 0.17, 0.10, 2.2, T.TASK[kind], edge=0.55)
        self._sprite(p, ("isofolder", kind), (-11, -9, 22, 18), draw, x, y)

    # --- кофемашина ---
    def _iso_coffee(self, p, cx, cy, t):
        X, Y = iso(cx, cy)

        def draw(q):
            floor_shadow(q, 0.12, 0.06, 0.96, 0.64)
            box(q, 0.10, 0.06, 0, 0.90, 0.54, 17, "#8a6a52")
            box(q, 0.06, 0.03, 17, 0.94, 0.58, 19.5, PAPER)
            box(q, 0.24, 0.10, 19.5, 0.76, 0.26, 44, "#c9505a", edge=0.2)       # спинка
            box(q, 0.24, 0.26, 19.5, 0.76, 0.48, 22, INK_2)                     # поддон
            box(q, 0.24, 0.10, 35, 0.76, 0.48, 46, "#d95f68", edge=0.6)         # верх
            q.save()
            q.setTransform(wall_x_tr(*_loc(0.24, 0.48, 46)), True)
            rrect(q, 2.5, 3, 8.5, 4.5, 1, qc(INK))
            for i, c in enumerate((T.GOOD, T.WARN)):
                ellipse(q, 12.6 + i * 3, 4.2, 2.1, 2.1, qc(c))
            q.restore()
            box(q, 0.45, 0.34, 32, 0.54, 0.42, 35, STEEL, edge=0)
            box(q, 0.44, 0.33, 22, 0.55, 0.43, 27, PAPER)
        self._sprite(p, ("isocoffee",), (-HW, -50, 2 * HW + 6, 90), draw, X, Y)
        x, y = iso(cx + 0.5, cy + 0.38, 28)
        p.setPen(Qt.NoPen)
        for i in range(3):
            ph = (t * 0.5 + i / 3) % 1
            p.setBrush(qc("#ffffff", 0.45 * math.sin(ph * math.pi)))
            p.drawEllipse(QPointF(x + math.sin(ph * 6 + i) * 2, y - ph * 24), 1.6 + ph * 3, 1.6 + ph * 3)

    # --- боты ---
    @staticmethod
    def _iso_bot_sprite(color, error, face, back, num):
        """Корпус-капсула. face: -1 влево, 0 на игрока, 1 вправо; back — видна спина. (0, 0) — точка на полу."""
        def draw(q):
            col = mix(color, T.BAD, 0.35) if error else color
            for sx in (-6.5, 6.5):                  # ножки
                rrect(q, sx - 4, -7.5, 8, 9, 3.6, lgrad(sx - 4, 0, sx + 4, 0, O.INK_2, "#1d2330"))
            body = QRectF(-14, -39, 28, 34)
            path = QPainterPath()
            path.addRoundedRect(body, 12.5, 12.5)
            far = -face * 13.2 if face else None    # ухо на дальней стороне прячется за корпусом
            for sx in (-14.2, 14.2):
                if far is None or sx * face < 0:
                    rrect(q, sx - 3, -28, 6, 12, 3, lgrad(sx - 3, 0, sx + 3, 0, lighten(col, 0.15), darken(col, 0.25)))
            q.setPen(Qt.NoPen)
            q.setBrush(lgrad(-14, 0, 14, 0, "#ffffff", "#e6ebf3", "#a3aec6"))
            q.drawPath(path)
            q.save()
            q.setClipPath(path, Qt.IntersectClip)
            # цветная «шапка», нижний край выгнут, как у цилиндра
            cap = QPainterPath(QPointF(-16, -42))
            cap.lineTo(16, -42)
            cap.lineTo(16, -26)
            cap.quadTo(QPointF(0, -18.5), QPointF(-16, -26))
            cap.closeSubpath()
            q.setBrush(lgrad(-14, 0, 14, 0, lighten(col, 0.30), col, darken(mix(col, "#2a2f55", 0.15), 0.26)))
            q.drawPath(cap)
            q.fillRect(QRectF(-15, -14, 30, 10), vgrad(-14, -4, shade(0), shade(0.28)))
            fx = face * 4.6
            if back:
                rrect(q, fx - 6, -20.5, 12, 10, 2.5, lgrad(fx - 6, 0, fx + 6, 0, "#c6cfde", "#9aa6be"))
                for i in range(3):
                    q.fillRect(QRectF(fx - 3.8, -18.4 + i * 2.7, 7.6, 1.1), shade(0.45))
            else:
                vw = 21 if not face else 19         # визор
                rrect(q, fx - vw / 2, -34, vw, 13, 5.8, lgrad(0, -34, 0, -21, "#2f3950", "#121826"),
                      pen(darken(col, 0.45), 1))
                q.setPen(pen("#ffffff", 1.1, 0.35))
                q.drawLine(QPointF(fx - vw / 2 + 4.5, -32.2), QPointF(fx - 1, -32.2))
                rrect(q, fx - 4.5, -16.5, 9, 8, 2.4, qc(col))
                q.setFont(font(7, QFont.Bold))
                q.setPen(qc(darken(col, 0.62)))
                q.drawText(QRectF(fx - 5, -17, 10, 9), Qt.AlignCenter, str(num))
            q.setPen(Qt.NoPen)                      # блик сверху-слева
            q.setBrush(qc("#ffffff", 0.55))
            q.drawEllipse(QRectF(-8.5, -37.4, 9, 2.6))
            q.restore()
            q.setBrush(Qt.NoBrush)
            q.setPen(pen(darken(col, 0.45), 0.8, 0.75))
            q.drawPath(path)
            if face:                                # ближнее ухо поверх корпуса
                ex = -face * 9.5
                ellipse(q, ex - 3.2, -28, 6.4, 9, lgrad(ex - 3, 0, ex + 3, 0, lighten(col, 0.2), darken(col, 0.18)),
                        pen(darken(col, 0.4), 0.7))
            q.setPen(pen(STEEL, 1.6))
            q.drawLine(QPointF(0, -39), QPointF(0, -44.5))
        return draw

    @staticmethod
    def _iso_bot_shadow(q):
        soft_shadow(q, QRectF(-14, -6, 31, 14), 0, 7, 0.46, ellipse_=True)

    def _iso_bot(self, p, world, b, gx, gy, dirv, prog, t):
        c = b.cmd
        active = c is not None and c.result is None
        working = active and c.name == "work"
        drinking = active and c.name == "drink"
        tired = b.energy <= 0
        dx, dy = dirv
        face = (dx > dy) - (dx < dy)
        back = dx + dy < 0
        X, Y = iso(gx, gy)
        self._sprite(p, ("isobshadow",), (-22, -14, 48, 30), self._iso_bot_shadow, X, Y)
        if b.error:
            p.setPen(Qt.NoPen)
            p.setBrush(rgrad(X, Y - 22, 34, qc(T.BAD, 0.32 + 0.2 * math.sin(t * 6)), qc(T.BAD, 0)))
            p.drawEllipse(QPointF(X, Y - 22), 34, 34)

        # подпрыгивание с растяжением: в прыжке выше и тоньше, на полу чуть приплюснут
        if prog is not None:
            hop = abs(math.sin(prog * math.pi * 2))
            lift, sy, tilt = hop * 4, 0.96 + hop * 0.07, face * 5 * math.sin(prog * math.pi)
        elif working:
            lift, sy, tilt = 0.0, 1 + math.sin(t * 14 + b.id) * 0.012, 0
        else:
            lift, sy, tilt = 0.0, 1 + (0 if tired else math.sin(t * 2.4 + b.id * 1.7) * 0.018), 0
        color = bot_color(b.color)
        p.save()
        p.translate(X, Y - lift)
        p.rotate(tilt)
        p.scale(2 - sy, sy)
        self._sprite(p, ("isobot", color, bool(b.error), face, back, b.id), (-20, -47, 40, 51),
                     self._iso_bot_sprite(color, b.error, face, back, b.id), 0, 0)
        self._hat(p, -38.5, face, back, t)
        light = (T.BAD if b.error else O.LIGHT_WORK if working else O.LIGHT_DRINK if drinking
                 else O.EYE_TIRED if tired else O.LIGHT_IDLE)
        pulse = 0.1 if tired else 0.5 + 0.5 * math.sin(t * (5 if working else 2.4) + b.id)
        p.setPen(Qt.NoPen)
        p.setBrush(rgrad(0, -46.5, 10, qc(light, 0.35 + 0.35 * pulse), qc(light, 0)))
        p.drawEllipse(QPointF(0, -46.5), 10, 10)
        p.setBrush(rgrad(-0.8, -47.3, 3.4, qc(lighten(light, 0.65)), qc(light)))
        p.drawEllipse(QPointF(0, -46.5), 2.9, 2.9)
        if not back:
            p.save()
            p.translate(face * 4.6, 2.6)      # глаза старого бота нарисованы для визора на y=-30
            p.scale(0.9 if not face else 0.82, 1)
            self._eyes(p, b, (0, 0) if not face else (face * 0.4, 0), t, tired)
            p.restore()
        p.restore()

        Yb = Y - lift
        side = face or 1
        if b.task is not None and not working:      # папка в руках (за работой она на экране)
            fx, fy = X + (7 if side > 0 else -20), Yb - 20
            self._folder(p, b.task.kind, fx, fy, big=True)
            if b.task.done:
                p.setPen(pen("#ffffff", 1.2))
                p.setBrush(qc(T.GOOD))
                p.drawEllipse(QPointF(fx + 12, fy), 4.4, 4.4)
                p.setPen(pen("#ffffff", 1.4))
                p.setBrush(Qt.NoBrush)
                p.drawPolyline(poly(fx + 10, fy + 0.2, fx + 11.6, fy + 1.8, fx + 14.2, fy - 1.4))
        if drinking:
            rrect(p, X + 9, Yb - 19, 7, 7.5, 1.6, vgrad(Yb - 19, Yb - 11, "#ffffff", PAPER_SHADE))
            ellipse(p, X + 9.7, Yb - 19.6, 5.6, 2.2, qc(O.COFFEE))
        self._iso_status(p, world, b, X, Y, tired, working, t)

    @staticmethod
    def _iso_status(p, world, b, X, Y, tired, working, t):
        e = max(0.0, min(1.0, b.energy / world.max_energy)) if world.max_energy else 0
        col = T.GOOD if e > 0.5 else (O.LIGHT_DRINK if e > 0.2 else T.BAD)
        bar = QRectF(X - 11, Y + 5, 22, 3)
        p.setPen(Qt.NoPen)
        p.setBrush(shade(0.5))
        p.drawRoundedRect(bar.adjusted(-0.8, -0.8, 0.8, 0.8), 2.3, 2.3)
        if e > 0:
            p.setBrush(qc(col))
            p.drawRoundedRect(QRectF(bar.left(), bar.top(), max(3, bar.width() * e), bar.height()), 1.5, 1.5)
        if tired:
            for i, s in enumerate(("z", "Z")):
                ph = (t * 0.5 + i * 0.5) % 1
                p.setFont(font(9 + i * 3, QFont.Bold))
                p.setPen(qc("#dfe8ff", math.sin(ph * math.pi)))
                p.drawText(QRectF(X - 22 - ph * 5, Y - 50 - ph * 14, 14, 14), Qt.AlignCenter, s)
        if b.error:
            p.setPen(pen("#ffffff", 1.2))
            p.setBrush(qc(T.BAD))
            p.drawEllipse(QPointF(X + 14, Y - 42), 6, 6)
            p.setFont(font(9, QFont.Black))
            p.drawText(QRectF(X + 8, Y - 48.5, 12, 12), Qt.AlignCenter, "!")

    # --- подписи, облачка, монеты ---
    def _iso_labels(self, p, world):
        ix, iy = world.inbox_pos
        x, y = self.at(ix + 0.3, iy + 0.5, 58)
        n = len(world.inbox)
        full = n >= world.inbox_capacity
        text = tr("Входящие {n}/{max}", n=n, max=world.inbox_capacity)
        if full:
            self._pill(p, x, y, text, "#ffffff", bg=T.BAD, border=darken(T.BAD, 0.2))
        else:
            self._pill(p, x, y, text, darken(T.ACCENT, 0.42), dot=T.ACCENT)
        ox, oy = world.outbox_pos
        x, y = self.at(ox + 0.67, oy + 0.5, 56)
        self._pill(p, x, y, tr("Отправка"), darken(T.GOOD, 0.45), dot=T.GOOD)

    def _iso_bubble(self, p, bot, x, y):
        """Облачко старого рендера, перенесённое хвостиком в точку (x, y)."""
        half = O.text_w(font(11), bot.speech) / 2 + 12
        x = max(half, min(WORLD_W - half, x)) if half * 2 < WORLD_W else WORLD_W / 2
        mid = (GW - 1) / 2
        p.save()
        p.translate(x - (O.cx(mid) + O.CELL / 2), y - (O.cy(5) + O.CELL - 5 - 58))
        self._bubble(p, bot, mid, 5)
        p.restore()

    def _iso_floaters(self, p, world, tick):
        for f in world.floaters:
            age = tick - f["born"]
            if not 0 <= age < 40:
                continue
            x, y = self.at(f["x"] + 0.5, f["y"] + 0.5, 24)
            if age < 24:
                rnd = random.Random(f["born"])
                p.setOpacity(1 - max(0, age - 15) / 9)
                for _ in range(10):
                    a, sp = rnd.uniform(-math.pi * 0.95, -math.pi * 0.05), rnd.uniform(1.0, 2.3)
                    self._coin(p, x + math.cos(a) * sp * age * 1.4,
                               y + math.sin(a) * sp * age * 1.7 + 0.11 * age * age, age + rnd.random() * 6)
            rise = 1 - (1 - min(1.0, age / 20)) ** 2
            p.setOpacity((1 - max(0.0, age / 40 - 0.6) / 0.4) * min(1.0, age / 3 + 0.2))
            col = O.FLOATER_COLORS.get(f["color"].lower(), LABEL_INK)
            self._pill(p, min(x, WORLD_W - 60), y - 58 - rise * 26, f["text"], col, px=12)
            p.setOpacity(1)
