"""Векторная отрисовка офиса через QPainter.

Офис — уютная иллюстрация «сверху и чуть спереди»: стена с окнами вверху, пол по клеткам,
столы, лотки, кофемашина и роботы. Свет падает из окон сверху-слева, тени мягкие и холодные.

Скорость: всё неподвижное (комната, пол, стена, декор, пустые места под столы) рисуется один раз
в QPixmap в разрешении текущего масштаба; спрайты (столы, лотки, корпус робота, подписи) тоже
кешируются в этом разрешении. Каждый кадр рисуется только то, что меняется: экраны, глаза,
лампочки, пар, прогресс, монеты. Когда масштаб меняется больше чем на 15 % (или застыл на новом
значении), кеши перерисовываются, поэтому картинка остаётся чёткой при любом приближении.
"""

import functools
import math
import random

from PySide6.QtCore import QLineF, QPointF, QRectF, Qt
from PySide6.QtGui import (QBrush, QColor, QFont, QFontMetricsF, QImage, QLinearGradient, QPainter,
                           QPainterPath, QPen, QPixmap, QPolygonF, QRadialGradient)

from .. import config as C
from ..i18n import language, tr
from . import icons
from . import moments as N
from . import props
from . import theme as T

# ------------------------------------------------------------------ геометрия
CELL = C.CELL
LEFT = 30                   # поле под номера строк
TOP = 10                    # отступ комнаты сверху
RIM = 6                     # толщина «срезанных» стен комнаты
WALL = 66                   # стена с окнами (вместе с верхней кромкой)
STRIP = 20                  # плинтус с номерами столбцов
OX = LEFT
OY = TOP + WALL + STRIP
FLOOR_W = C.GRID_W * CELL
FLOOR_H = C.GRID_H * CELL
WORLD_W = OX + FLOOR_W + RIM + 10
WORLD_H = OY + FLOOR_H + RIM + 12
ROOM_R = 16
WORK_DY = 7                 # бот за столом сидит ниже, чтобы монитор был виден

# что нарисовано на экране свободного компьютера
SCREEN_ICONS = {"doc": "doc", "code": "code", "design": "pen", "ai": "spark"}

# ------------------------------------------------------------------ цвета офиса
# Цвета, которых нет в theme.py: только для иллюстрации офиса.
INK = "#252c39"             # визоры, мониторы, тёмные детали
INK_2 = "#3a4353"
STEEL = "#8b95a5"           # металл: стойки, ножки
STEEL_LIGHT = "#b9c1cc"
PAPER = "#eef1f4"           # «белые» вещи: не чисто белые, чтобы не резать глаз
PAPER_SHADE = "#cdd4de"
OUTLINE = "#a9b2bf"         # контур светлых предметов
SHADE = (16, 22, 34)        # цвет теней: холодный сине-чёрный
LABEL_INK = "#364052"       # текст на светлых подписях внутри офиса
PILL_BG = "#eef1f5"
PILL_BORDER = "#c2cad5"
EYE = "#8ef0ff"
EYE_TIRED = "#8b98ab"
EYE_ERR = "#ff6b6b"
LIGHT_IDLE = "#5aa9ff"      # лампочка на антенне
LIGHT_WORK = "#3ddc84"
LIGHT_DRINK = "#f5a623"
COFFEE = "#7a4e34"
CARDBOARD = "#c9a170"
LEAF, LEAF_DARK = "#62b365", "#3d8a4d"
WHEEL = "#3c4454"
SUNLIGHT = "#fff3d6"        # пятна света из окон на полу
STICKY = ["#ffe27a", "#ffb8d2", "#a9e2ff", "#c4f0a8"]
# Цвета надписей движка рассчитаны на тёмный фон; на светлых «пилюлях» берём темнее.
FLOATER_COLORS = {"#ffd84d": "#a66f00", "#7dff9b": "#23865a", "#ff9a7a": "#c4473d"}


# ------------------------------------------------------------------ темы
# Каждая следующая богаче: пол, стена, окна, город за окном, ковёр, декор.
SKY = ("#7fbfe8", "#d9eef9")
THEMES = [
    {"name": "garage", "floor": "concrete", "fa": "#b9b4aa", "fb": "#aea99e",
     "wall": ("#b5806b", "#a4705c"), "wall_kind": "brick", "strip": "#cbbfb0", "rim": "#6b5850",
     "accent": "#d08b4e", "desk": "#d4b88f", "windows": 2, "win_w": 92, "sky": SKY, "city": 0,
     "rug": None, "decor": ["boxes", "clock"]},
    {"name": "startup", "floor": "tiles", "fa": "#cdd4dc", "fb": "#c2cad4",
     "wall": ("#d5dce5", "#c7cfda"), "wall_kind": "paint", "strip": "#e0e5ec", "rim": "#5b687b",
     "accent": T.ACCENT, "desk": "#e2e6eb", "windows": 2, "win_w": 118, "sky": SKY, "city": 0,
     "rug": None, "decor": ["board", "clock"]},
    {"name": "small", "floor": "wood", "fa": "#d3b48d", "fb": "#c6a47c",
     "wall": ("#e4dacb", "#d6c9b5"), "wall_kind": "paint", "strip": "#ece4d6", "rim": "#76624e",
     "accent": "#b9875a", "desk": "#e6dccb", "windows": 3, "win_w": 108, "sky": SKY, "city": 1,
     "rug": "#9cb597", "decor": ["plant", "clock", "board"]},
    {"name": "company", "floor": "parquet", "fa": "#c9a37b", "fb": "#bb936a",
     "wall": ("#d3dbe5", "#c3cdda"), "wall_kind": "wainscot", "strip": "#e0e6ee", "rim": "#536176",
     "accent": "#5b84c4", "desk": "#e8e4dc", "windows": 3, "win_w": 116, "sky": SKY, "city": 2,
     "rug": "#7f9bc6", "decor": ["plant", "logo", "clock"]},
    {"name": "corp", "floor": "carpet", "fa": "#a9b2c0", "fb": "#a0a9b8",
     "wall": ("#d2dae4", "#bfc9d6"), "wall_kind": "glass", "strip": "#dde3eb", "rim": "#48556a",
     "accent": "#4f6fa3", "desk": "#ebedf0", "windows": 4, "win_w": 110, "sky": SKY, "city": 3,
     "rug": "#998cc0", "decor": ["plant", "logo", "clock", "tv"]},
    {"name": "tech", "floor": "tech", "fa": "#d0dadd", "fb": "#c7d2d6",
     "wall": ("#d6e3e6", "#c3d5d9"), "wall_kind": "glass", "strip": "#e2ecee", "rim": "#3c5860",
     "accent": "#2fb5a8", "desk": "#edf1f2", "windows": 4, "win_w": 112,
     "sky": ("#6fc9e4", "#dcf5f2"), "city": 4, "rug": None,
     "decor": ["plant", "logo", "clock", "tv"]},
    {"name": "top", "floor": "marble", "fa": "#e2ddd4", "fb": "#d7d1c6",
     "wall": ("#e9e1d3", "#d9cdb9"), "wall_kind": "luxe", "strip": "#efe8db", "rim": "#5e4f38",
     "accent": "#d4a937", "desk": "#efe9de", "windows": 4, "win_w": 112,
     "sky": ("#8fc2ea", "#fbd9a8"), "city": 4, "rug": "#c9ad6a",
     "decor": ["trophy", "logo", "clock", "tv"]},
]


LOOKS_AT = {"work": (0, -1), "take": (-1, 0), "deliver": (1, 0)}        # куда бот смотрит за делом


# ------------------------------------------------------------------ утилиты
# Обращение вроде Qt.NoPen занимает в PySide несколько микросекунд, а в кадре их десятки: берём один раз.
NO_PEN, NO_BRUSH, CENTER, BOLD = Qt.NoPen, Qt.NoBrush, Qt.AlignCenter, QFont.Bold
HINTS = QPainter.Antialiasing | QPainter.SmoothPixmapTransform | QPainter.TextAntialiasing


def cx(x):
    return OX + x * CELL


def cy(y):
    return OY + y * CELL


def cell_at(px_, py_):
    if px_ < OX or py_ < OY:
        return None
    x = int((px_ - OX) // CELL)
    y = int((py_ - OY) // CELL)
    if 0 <= x < C.GRID_W and 0 <= y < C.GRID_H:
        return x, y
    return None


def _rgb(h):
    h = h.lstrip("#")
    if len(h) == 3:
        h = "".join(ch * 2 for ch in h)
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


@functools.lru_cache(maxsize=2048)
def mix(a, b, t):
    ca, cb = _rgb(a), _rgb(b)
    return "#%02x%02x%02x" % tuple(int(round(ca[i] + (cb[i] - ca[i]) * t)) for i in range(3))


def lighten(c, t):
    return mix(c, "#ffffff", t)


def darken(c, t):
    return mix(c, "#000000", t)


# Цвета, перья и заливки повторяются из кадра в кадр, поэтому готовые запоминаем. Менять их нельзя: они общие.
@functools.lru_cache(maxsize=4096)
def qc(c, a=1.0):
    """QColor из '#rrggbb' или (r, g, b); a — непрозрачность 0..1."""
    q = QColor(*c) if isinstance(c, tuple) else QColor(c)
    q.setAlphaF(max(0.0, min(1.0, a)))
    return q


def shade(a):
    return qc(SHADE, a)


def bot_color(c):
    """Цвета ботов в сохранении — из config; рисуем парные цвета из дизайн-системы."""
    if c in C.BOT_COLORS:
        return T.BOT_COLORS[C.BOT_COLORS.index(c) % len(T.BOT_COLORS)]
    return c


_FONTS = {}


def font(px, weight=QFont.DemiBold):
    key = (px, weight)
    f = _FONTS.get(key)
    if f is None:
        f = QFont(T.FAMILY)
        f.setPixelSize(px)
        f.setWeight(weight)
        f.setHintingPreference(QFont.PreferNoHinting)
        f.setStyleStrategy(QFont.PreferAntialias)
        _FONTS[key] = f
    return f


_WIDTHS = {}


def text_w(f, text):
    """Ширина подписи. Одни и те же подписи измеряются каждый кадр, поэтому ответ запоминаем."""
    key = (id(f), text)                 # шрифты из font() живут всегда
    w = _WIDTHS.get(key)
    if w is None:
        if len(_WIDTHS) > 2000:
            _WIDTHS.clear()
        w = _WIDTHS[key] = QFontMetricsF(f).horizontalAdvance(text)
    return w


def rrect(p, x, y, w, h, r, brush, pen=None):
    p.setPen(pen if pen is not None else NO_PEN)
    p.setBrush(brush)
    p.drawRoundedRect(QRectF(x, y, w, h), r, r)


def ellipse(p, x, y, w, h, brush, pen=None):
    p.setPen(pen if pen is not None else NO_PEN)
    p.setBrush(brush)
    p.drawEllipse(QRectF(x, y, w, h))


def vgrad(y0, y1, *stops):
    if any(isinstance(s, QColor) for s in stops):       # QColor не годится в ключ
        return _vgrad.__wrapped__(y0, y1, *stops)
    return _vgrad(y0, y1, *stops)


@functools.lru_cache(maxsize=1024)
def _vgrad(y0, y1, *stops):
    g = QLinearGradient(0, y0, 0, y1)
    n = len(stops)
    for i, s in enumerate(stops):
        g.setColorAt(i / max(1, n - 1), s if isinstance(s, QColor) else qc(s))
    return QBrush(g)


def lgrad(x0, y0, x1, y1, *stops):
    g = QLinearGradient(x0, y0, x1, y1)
    n = len(stops)
    for i, s in enumerate(stops):
        g.setColorAt(i / max(1, n - 1), s if isinstance(s, QColor) else qc(s))
    return QBrush(g)


def rgrad(x, y, r, inner, outer):
    g = QRadialGradient(x, y, r)
    g.setColorAt(0, inner)
    g.setColorAt(1, outer)
    return QBrush(g)


@functools.lru_cache(maxsize=1024)
def halo(x, y, r, c, a):
    """Круглое свечение цвета c: в середине непрозрачность a, к краю сходит на нет."""
    return rgrad(x, y, r, qc(c, a), qc(c, 0))


@functools.lru_cache(maxsize=64)
def _bulb(light):
    """Лампочка на антенне: заливка и контур."""
    return rgrad(-0.8, -52, 3.6, qc(lighten(light, 0.6)), qc(light)), pen(darken(light, 0.25), 0.6)


def pen(c, w=1.0, a=1.0, cap=Qt.RoundCap):
    return _pen.__wrapped__(c, w, a, cap) if isinstance(c, QColor) else _pen(c, w, a, cap)


@functools.lru_cache(maxsize=1024)
def _pen(c, w, a, cap):
    pn = QPen(c if isinstance(c, QColor) else qc(c, a), w)
    pn.setCapStyle(cap)
    pn.setJoinStyle(Qt.RoundJoin)
    return pn


def soft_shadow(p, rect, radius, blur, alpha, ellipse_=False):
    """Мягкая тень из нескольких полупрозрачных слоёв (рисуется только в кеши)."""
    n = 7
    a_layer = 1 - (1 - alpha) ** (1 / n)
    p.setPen(Qt.NoPen)
    for i in range(n):
        g = blur * (1 - i / (n - 1)) - blur / 2
        r = QRectF(rect).adjusted(-g, -g, g, g)
        p.setBrush(shade(a_layer))
        if ellipse_:
            p.drawEllipse(r)
        else:
            rr = max(0.0, radius + g)
            p.drawRoundedRect(r, rr, rr)


def poly(*pts):
    return QPolygonF([QPointF(pts[i], pts[i + 1]) for i in range(0, len(pts), 2)])


def wall_layout(th):
    """Окна и простенки стены: [(x, w)], [(item, center_x, gap)]. Последний простенок занят магазином."""
    n, ww = th["windows"], th["win_w"]
    gap = (FLOOR_W - n * ww) / (n + 1)
    windows = [(OX + gap + i * (ww + gap), ww) for i in range(n)]
    gaps = [OX + gap / 2 + i * (ww + gap) for i in range(n + 1)]
    return windows, [(item, gx, gap) for item, gx in zip(th["decor"], gaps)]


WALL_Y0 = TOP + RIM                 # верх внутренней стены
WALL_Y1 = TOP + WALL                # низ стены, начало плинтуса
CLOCK_R = 13
FROZEN_MAX = 2 ** 23                # больше точек в запас не рисуем, см. _frozen
POKE_S = 0.9                        # сколько секунд качается предмет, по которому щёлкнули


def split_tasks(world):
    """Какие задачи в каком лотке: сначала полон главный, потом остальные. [(номер, задачи, сколько влезает)]."""
    n = len(world.inboxes)
    room = math.ceil(world.inbox_capacity / n)
    return [(i, world.inbox[i * room:(i + 1) * room], room) for i in range(n)]


# ================================================================== РЕНДЕР
class OfficeRenderer:
    WORLD_W = WORLD_W
    WORLD_H = WORLD_H
    SOLID = QRectF(OX - RIM, TOP, FLOOR_W + 2 * RIM, OY + FLOOR_H + RIM - TOP)      # комната: фон под ней не виден

    def __init__(self):
        self._rs = None             # масштаб (пикселей устройства на единицу), в котором живут кеши
        self._pending = None        # (масштаб, t) — новый масштаб, который ждёт, пока застынет
        self._static = None
        self._static_key = None
        self._sprites = {}
        self._still = {}            # что -> (преобразование, от чего зависит рисунок, картинка), см. _frozen
        self._banner_seen = None    # (баннер, тик появления)
        self.spots = {}             # id бота -> (x, y) ног и (x, y) макушки на картинке: по ним его ловит мышь
        self.moments = N.Moments()  # что только что случилось: жесты, искры и прилёт нового бота
        self.ghost = None           # что сейчас переносят: (что, номер, x, y, можно ли сюда поставить)
        self.preview_grid = False   # показать сетку клеток: игрок расставляет мебель
        self._pokes = {}            # (что, номер) -> (когда щёлкнули в последний раз, сколько раз щёлкали)
        self._look = dict(C.PLAIN)  # как выглядят столы, компьютеры и боты

    # --- публичное -------------------------------------------------------
    @staticmethod
    def cell_at(x, y):
        return cell_at(x, y)

    @staticmethod
    def cell_center(x, y):
        return cx(x) + CELL / 2, cy(y) + CELL / 2

    def poke(self, what, i, t):
        """Щёлкнули по предмету: он качнётся, а декор ещё и отзовётся по-своему."""
        self._pokes[what, i] = t, self._pokes.get((what, i), (0, 0))[1] + 1

    def _poked(self, what, i, t, life=POKE_S):
        """Сколько секунд назад щёлкнули или None, если уже успокоилось."""
        born = self._pokes.get((what, i))
        return t - born[0] if born and 0 <= t - born[0] < life else None

    def landmark_at(self, x, y):
        """Что на стене под точкой картинки: "shop", "sign" или None."""
        pt = QPointF(x, y)
        return "shop" if self._shop_rect().contains(pt) else "sign" if self._sign_rect().contains(pt) else None

    def paint(self, p, world, frac, t, hover=None):
        p.save()
        p.setRenderHints(HINTS)
        self._update_scale(p, t)
        ti = max(0, min(world.rank_index, len(THEMES) - 1))
        th = THEMES[ti]
        tick = world.tick + frac

        self._look = {**C.PLAIN, **world.looks}

        self._backdrop(p, ti, world, t)
        self._clock(p, th, world, frac)
        if self.preview_grid:
            self._grid(p)
        if hover:
            self._hover(p, th, hover)

        def thing(what, i, x, y):
            self._thing(p, world, what, i, x, y, ti, tick, t)
        items = [(y + 0.5, 0, lambda v=(what, i, x, y): self._shown(p, *v, t, thing))
                 for what, i, x, y in world.things()]
        if world.find:
            items.append((world.find["y"] + 0.5, 0, lambda: self._find(p, world.find, tick, t)))
        positions = {}
        self.spots = {}
        self.moments.update(world, t)
        for bot in world.bots:
            bx, by, dirv, prog = self._bot_pos(bot, frac)
            age = self.moments.arrival_age(bot.id, t)
            if age is not None and age < N.RELEASE:     # ещё на корабле
                continue
            positions[bot.id] = (bx, by)
            fx, fy = self._floor_at(bx, by)
            self.spots[bot.id] = fx, fy, fx, fy - 48
            items.append((by + 0.6, 1, lambda b=bot, bx=bx, by=by, dv=dirv, pr=prog:
                          self._falling(p, b, *self._floor_at(bx, by), t, lambda: self._bot(p, world, b, bx, by, dv, pr, t))))
        items.sort(key=lambda it: (it[0], it[1]))
        for _, _, fn in items:
            fn()
        self._draw_ghost(p, world, thing)
        self._ships(p, t)

        self._sparks(p, t, positions)
        self._labels(p, world)
        for bot in world.bots:
            if bot.id in positions and bot.speech and bot.speech_until > world.tick:
                bx, by = positions[bot.id]
                self._bubble(p, bot, bx, by)
        self._floaters(p, world, tick)
        self._banner(p, world, tick)
        p.restore()

    # --- предметы: где стоят, как качаются и как их переносят ---
    @staticmethod
    def _base(x, y):
        """Точка на полу, вокруг которой качается предмет в клетке (x, y)."""
        return cx(x) + CELL / 2, cy(y) + CELL - 8

    def _thing(self, p, world, what, i, x, y, ti, tick, t):
        """Нарисовать предмет офиса в клетке (x, y)."""
        if what == "inbox":
            self._inbox(p, world, i, x, y, t)
        elif what == "outbox":
            self._outbox(p, world, x, y, tick, t)
        elif what == "coffee":
            self._coffee(p, world, x, y, t)
        elif what == "decor":
            self._prop(p, world.decor[i]["key"], i, *self._base(x, y), t)
        else:
            d = world.desks[i]
            (x0, y0), (x1, y1) = self._base(d.x, d.y), self._base(x, y)
            p.save()
            p.translate(x1 - x0, y1 - y0)
            self._desk(p, ti, d, t)
            (self._pc if world.has("rtx5090") else self._office_pc)(p, d, t)
            p.restore()

    def _prop(self, p, key, i, x, y, t):
        def body(q):
            soft_shadow(q, QRectF(-13, -4, 28, 9), 0, 5, 0.42, ellipse_=True)
            props.BODY[key](q)
        self._sprite(p, ("prop", key), props.BOX, body, x, y)
        p.save()
        p.translate(x, y)
        props.LIVE[key](p, t, self._poked("decor", i, t, props.REACT), self._pokes.get(("decor", i), (0, 0))[1] % 2)
        p.restore()

    @staticmethod
    def _swing(p, x, y, age):
        """Сжать и растянуть рисунок вокруг точки (x, y): так предмет отвечает на щелчок."""
        k = 1 - 0.16 * math.sin(age * 16) * math.exp(-age * 4.5)
        p.translate(x, y)
        p.scale(2 - k, k)
        p.translate(-x, -y)

    def _shown(self, p, what, i, x, y, t, thing):
        """Предмет на своём месте: после щелчка качается, а пока его переносят, стоит бледный."""
        age = self._poked(what, i, t)
        moving = self.ghost is not None and self.ghost[:2] == (what, i)
        p.save()
        if moving:
            p.setOpacity(0.3)
        if age is not None:
            self._swing(p, *self._base(x, y), age)
        thing(what, i, x, y)
        p.restore()

    def _draw_ghost(self, p, world, thing):
        """Предмет, который игрок несёт мышью, над клеткой, куда он встанет."""
        if self.ghost is None:
            return
        what, i, x, y, ok = self.ghost
        many = {"inbox": world.inboxes, "desk": world.desks, "decor": world.decor}.get(what, (0,))
        if x is None or y is None or not 0 <= i < len(many):
            return
        self._cell_mark(p, x, y, T.GOOD if ok else T.BAD)
        p.save()
        p.setOpacity(0.8 if ok else 0.5)
        thing(what, i, x, y)
        p.restore()

    @staticmethod
    def _cell_mark(p, x, y, col):
        rrect(p, cx(x) + 2, cy(y) + 2, CELL - 4, CELL - 4, 9, qc(col, 0.4), pen(col, 2.4))

    @staticmethod
    def _grid(p):
        p.setPen(pen("#ffffff", 1, 0.5, Qt.FlatCap))
        p.drawLines([QLineF(cx(i), OY, cx(i), OY + FLOOR_H) for i in range(1, C.GRID_W)]
                    + [QLineF(OX, cy(j), OX + FLOOR_W, cy(j)) for j in range(1, C.GRID_H)])

    # --- магазин и вывеска ---
    @staticmethod
    def _shop_rect():
        return QRectF(OX + FLOOR_W - props.KIOSK_W - 5, WALL_Y1 + 12 - props.KIOSK_H, props.KIOSK_W, props.KIOSK_H)

    @staticmethod
    def _sign_rect():
        return QRectF(OX + 1.1 * CELL, WALL_Y1 + 1, props.SIGN_W, props.SIGN_H)

    def _on_wall(self, p, th, world, t):
        name = world.company_name
        for what, r, key, draw in (
                ("shop", self._shop_rect(), ("kiosk", language()), props.kiosk),
                ("sign", self._sign_rect(), ("sign", name, th["accent"]), lambda q: props.sign(q, name, th["accent"]))):
            age = self._poked(what, 0, t)
            p.save()
            if age is not None:
                self._swing(p, r.center().x(), r.bottom(), age)
            self._sprite(p, key, (-4, -2, r.width() + 10, r.height() + 6), draw, r.x(), r.y())
            p.restore()

    # --- корабль с новым ботом и искры ---
    SQUASH = 0.9                    # во сколько раз круг на полу ниже своей ширины

    @staticmethod
    def _floor_at(x, y):
        """Точка на картинке, где стоит бот в клетке (x, y)."""
        return cx(x) + CELL / 2, cy(y) + CELL - 5

    def _ships(self, p, t):
        for born, cell in self.moments.arrivals.values():
            self._ship(p, *self._floor_at(*cell), t - born)

    def _ship(self, p, x, y, age):
        """Космический корабль: прилетел, завис над точкой (x, y), сбросил бота и улетел."""
        at = N.ship(age)
        if at is None:
            return
        dx, dy, z, tilt, size = at

        def draw(q):
            edge = pen("#3f4657", 0.9)                  # летит влево; собран из вещей офиса, как и в 3D

            def pencil(y):
                q.setPen(edge)
                q.setBrush(qc("#f3d3a2"))
                q.drawPolygon(poly(-38, y, -52, y + 3.5, -38, y + 7))
                q.setBrush(qc("#39425f"))
                q.drawPolygon(poly(-47, y + 2.3, -52, y + 3.5, -47, y + 4.7))
                rrect(q, 26, y, 8, 7, 2, qc("#ff8fa8"), edge)
                q.setPen(edge)
                q.setBrush(vgrad(y, y + 7, "#ffe08a", "#ffc53d", "#e09a1c"))
                q.drawRect(QRectF(-38, y, 60, 7))
                q.setBrush(qc("#c3cad8"))
                q.drawRect(QRectF(22, y, 5, 7))

            def leaf(col, *pts):                        # папка: листы выглядывают из-под обложки
                q.setPen(edge)
                q.setBrush(qc("#ffffff"))
                q.drawPolygon(poly(*(v + 2.5 * (i % 2 == 0) for i, v in enumerate(pts))))
                q.setBrush(vgrad(-24, 14, lighten(col, 0.15), col))
                q.drawPolygon(poly(*pts))
            pencil(-13)
            leaf(T.TASK["design"], 11, -10, 14, -24, 27, -24, 27, -4)                   # киль
            ellipse(q, -14, 4, 28, 13, vgrad(4, 17, "#59658c", "#39425f"), edge)        # люк
            q.setPen(pen("#39425f", 1.6))
            q.drawLine(QPointF(-4, -15), QPointF(-4, -22))
            ellipse(q, -6.5, -25, 5, 5, qc(T.GOOD), edge)
            rrect(q, -34, -17, 64, 28, 14, vgrad(-17, 11, "#ffffff", "#f1f4fa", "#b9c2d3"), edge)
            rrect(q, -33, -13, 29, 20, 9, qc("#ff7f6b"))                                # визор с лицом
            rrect(q, -31, -11, 25, 16, 7, qc("#141b2e"))
            for x0 in (-26, -15):
                ellipse(q, x0, -8, 4, 6.5, qc(EYE))
            q.setPen(pen(EYE, 1.3))
            q.setBrush(Qt.NoBrush)
            q.drawArc(QRectF(-21.5, -3, 5, 5), 200 * 16, 140 * 16)
            for x0 in (1, 11):
                ellipse(q, x0, -10, 7, 7, vgrad(-10, -3, "#d3f5ff", "#6fc3e0"), pen("#8b96ab", 1.4))
            leaf(T.TASK["code"], -10, 1, 13, 1, 19, 12, -4, 12)                         # крыло
            pencil(10)
        glow = N.beam(age)
        if glow > 0:
            top = y - N.HEIGHT * 38 + 8
            p.setPen(NO_PEN)
            p.setBrush(vgrad(top, y, qc(EYE, 0.55 * glow), qc(EYE, 0.12 * glow)))
            p.drawPolygon(poly(x - 11, top, x + 11, top, x + 24, y, x - 24, y))
            p.setBrush(qc(EYE, 0.25 * glow))
            p.drawEllipse(QPointF(x, y), 24, 24 * self.SQUASH * 0.5)
        p.save()
        p.translate(x + dx * 40, y + dy * 40 * self.SQUASH - z * 38)
        p.rotate(tilt)
        p.scale(size, size)
        flame = 0.75 + 0.25 * math.sin(age * 40)        # пламя за карандашами
        p.setPen(NO_PEN)
        for y0 in (-9.5, 13.5):
            p.setBrush(rgrad(36, y0, 13, qc("#6fc3ff", 0.9 * flame), qc("#6fc3ff", 0)))
            p.drawEllipse(QPointF(36, y0), 13, 7)
            p.setBrush(qc("#c9efff", flame))
            p.drawPolygon(poly(33, y0 - 2.5, 39 + 6 * flame, y0, 33, y0 + 2.5))
        self._sprite(p, ("ship",), (-54, -27, 90, 46), draw, 0, 0)
        p.restore()

    def _falling(self, p, b, x, y, t, draw):
        """Нарисовать бота, который стоит в точке (x, y); того, кто падает с корабля, — в воздухе."""
        age = self.moments.arrival_age(b.id, t)
        if age is None or age >= N.STAND:
            up = N.hop(self.moments.since(b.id, "cheer", t)) * 38
            p.translate(0, -up)
            draw()
            p.translate(0, up)
            return
        k, tall = N.fallen(age), N.squash(age)
        x0, y0 = self._floor_at(*self.moments.arrivals[b.id][1])
        p.save()
        p.translate(x0 + (x - x0) * k, y0 + (y - y0) * k - N.height(age) * 38)
        if age < N.LAND:                                # барахтается
            p.rotate(9 * math.sin(age * 26))
        size = min(1.0, 0.4 + (age - N.RELEASE) * 6)
        p.scale(size * (1.5 - tall / 2), size * tall)
        p.translate(-x, -y)
        draw()
        p.restore()

    def find_at(self, f):
        """Середина монеты, лежащей на полу, на картинке."""
        x, y = self._floor_at(f["x"], f["y"])
        return x, y - 14

    def _find(self, p, f, tick, t):
        """Монета на полу: крутится и ждёт щелчка."""
        k = N.find_size(f, tick)
        if k <= 0:
            return
        x, y = self.find_at(f)
        p.setPen(NO_PEN)
        p.setBrush(rgrad(x, y, 22 * k, qc(T.GOLD, 0.5), qc(T.GOLD, 0)))
        p.drawEllipse(QPointF(x, y), 22 * k, 22 * k)
        p.save()
        p.translate(x, y + 2 * math.sin(t * 3))
        p.scale(2.4 * k, 2.4 * k)
        self._coin(p, 0, 0, t * 6)
        p.restore()

    def _sparks(self, p, t, positions):
        """Кольца перед делом, искры, конфетти и пыль после него."""
        for m in self.moments.live:
            x, y = self._floor_at(*positions.get(m.who, (m.x, m.y)) if m.kind in N.ON_BOT
                                  else (m.x, m.y))
            if m.kind == "aim":
                k = (t - m.t) / N.LIFE["aim"]
                r = 30 - 11 * k
                p.setBrush(NO_BRUSH)
                p.setPen(pen(m.color, 2.2, 0.8 * math.sin(math.pi * min(1.0, k + 0.15))))
                p.drawEllipse(QPointF(x, y - 6), r, r * self.SQUASH)
                continue
            p.setPen(NO_PEN)
            for what, dx, dy, z, size, _, col, k in N.particles(m, t):
                px_, py_, r = x + dx * 40, y + dy * 40 * self.SQUASH - z * 38, size * 42
                if what == "star":
                    p.setBrush(qc(col))
                    p.drawPolygon(poly(px_, py_ - r * 1.5, px_ + r * 0.4, py_, px_, py_ + r * 1.5, px_ - r * 0.4, py_))
                    p.drawPolygon(poly(px_ - r, py_, px_, py_ - r * 0.4, px_ + r, py_, px_, py_ + r * 0.4))
                elif what == "chip":
                    p.setBrush(qc(col))
                    p.drawRect(QRectF(px_ - r * 0.8, py_ - r * 0.5, r * 1.6, r))
                elif what in ("coin", "drop"):
                    r *= 0.22 if what == "coin" else 1.0
                    p.setBrush(qc(col))
                    p.drawEllipse(QPointF(px_, py_), r * (abs(math.cos(k * 14)) if what == "coin" else 1.0), r)
                else:
                    p.setBrush(qc(col, 0.5 * (1 - k)))
                    p.drawEllipse(QPointF(px_, py_), r, r)

    # --- масштаб и кеши ---------------------------------------------------
    def _update_scale(self, p, t):
        tr = p.deviceTransform()
        s = math.hypot(tr.m11(), tr.m12()) or 1.0
        s = max(0.25, min(s, 8.0))
        if self._rs is None or abs(s / self._rs - 1) > 0.15:
            self._set_scale(s)
            self._pending = None
        elif abs(s - self._rs) > 1e-3:
            # масштаб немного другой: рисуем старый кеш с пересчётом, а когда зум застынет — обновляем
            if self._pending is None or abs(self._pending[0] - s) > 1e-3:
                self._pending = (s, t)
            elif t - self._pending[1] > 0.25:
                self._set_scale(s)
                self._pending = None
        else:
            self._pending = None

    def _set_scale(self, s):
        self._rs = s
        self._static = None
        self._static_key = None
        self._sprites.clear()
        self._still.clear()

    def _image(self, w, h):
        img = QImage(max(1, math.ceil(w * self._rs)), max(1, math.ceil(h * self._rs)),
                     QImage.Format_ARGB32_Premultiplied)
        img.fill(0)
        return img

    @staticmethod
    def _begin(img, scale, ox=0.0, oy=0.0):
        q = QPainter(img)
        q.setRenderHints(HINTS)
        q.scale(scale, scale)
        q.translate(-ox, -oy)
        return q

    def _sprite(self, p, key, rect, fn, x, y):
        """Нарисовать закешированный спрайт: fn(q) рисует его в локальных координатах,
        rect — его границы в тех же координатах; (x, y) — где на офисе локальный (0, 0)."""
        hit = self._sprites.get(key)
        if hit is None:
            rect = QRectF(*rect)
            img = self._image(rect.width(), rect.height())
            q = self._begin(img, self._rs, rect.x(), rect.y())
            fn(q)
            q.end()
            pm = QPixmap.fromImage(img)
            pm.setDevicePixelRatio(self._rs)
            hit = (pm, rect.x(), rect.y())
            self._sprites[key] = hit
            if len(self._sprites) > 600:
                self._sprites.pop(next(iter(self._sprites)))
        pm, ox, oy = hit
        p.drawPixmap(self._snap(p, x + ox, y + oy), pm)

    def _frozen(self, p, what, key, rect, fn):
        """Нарисовать fn(p); если рисунок не меняется и стоит на месте, со второго кадра копируется картинка,
        совпадающая точка в точку. rect — границы рисунка, key — от чего он зависит.
        Всё полупрозрачное внутри fn должно ложиться на непрозрачное из этого же fn, иначе точки разойдутся."""
        tr = p.deviceTransform()
        if p.opacity() != 1 or tr.m11() != self._rs:    # бледное и растянутое (зум ещё не застыл) копией не повторить
            fn(p)
            return
        hit = self._still.get(what)
        if hit is None or hit[0] != tr or hit[1] != key:
            self._still[what] = tr, key, None
            fn(p)
            return
        if hit[2] is None:
            k, dx, dy = tr.m11(), tr.dx(), tr.dy()
            x, y, w, h = rect
            x0, y0 = max(0, math.floor(x * k + dx) - 1), max(0, math.floor(y * k + dy) - 1)
            x1, y1 = math.ceil((x + w) * k + dx) + 1, math.ceil((y + h) * k + dy) + 1
            if tr.m12() or tr.m21() or tr.m22() != k or x1 <= x0 or y1 <= y0 or x1 * y1 > FROZEN_MAX:
                fn(p)
                return
            # рисуем в тех же координатах, что и на экране, и вырезаем: от сдвига градиенты округлялись бы иначе
            img = QImage(x1, y1, QImage.Format_ARGB32_Premultiplied)
            img.fill(0)
            q = QPainter(img)
            q.setRenderHints(HINTS)
            q.setTransform(tr)
            fn(q)
            q.end()
            pm = QPixmap.fromImage(img.copy(x0, y0, x1 - x0, y1 - y0))
            pm.setDevicePixelRatio(k)
            hit = self._still[what] = tr, key, (QPointF((x0 - dx) / k, (y0 - dy) / k), pm)
        p.drawPixmap(*hit[2])

    @staticmethod
    def _snap(p, x, y):
        """Точка, выровненная по пикселю устройства: спрайты копируются без размытия."""
        tr = p.deviceTransform()
        if tr.m12() or tr.m21():
            return QPointF(x, y)
        kx, ky, dx, dy = tr.m11(), tr.m22(), tr.dx(), tr.dy()
        return QPointF((round(kx * x + dx) - dx) / kx, (round(ky * y + dy) - dy) / ky)

    # ================================================================ СТАТИКА
    def _backdrop(self, p, ti, world, t):
        """Комната вместе с магазином и вывеской на стене."""
        empty = tuple(world.free_slots())

        def draw(q):
            self._draw_static(q, ti, empty)
            self._on_wall(q, THEMES[ti], world, t)
        if self._poked("shop", 0, t) is None and self._poked("sign", 0, t) is None:
            self._frozen(p, "room", (ti, empty, language(), world.company_name), (0, 0, self.WORLD_W, self.WORLD_H), draw)
        else:
            draw(p)

    def _draw_static(self, p, ti, empty):
        key = (ti, empty, language())
        if self._static is None or self._static_key != key:
            img = self._image(self.WORLD_W, self.WORLD_H)
            q = self._begin(img, self._rs)
            self._paint_static(q, THEMES[ti], empty)
            q.end()
            pm = QPixmap.fromImage(img)
            pm.setDevicePixelRatio(self._rs)
            self._static, self._static_key = pm, key
        p.drawPixmap(self._snap(p, 0, 0), self._static)

    def _paint_static(self, p, th, empty):
        outer = self.SOLID
        inner = QRectF(OX, WALL_Y0, FLOOR_W, OY + FLOOR_H - WALL_Y0)
        # тень комнаты на холсте
        soft_shadow(p, outer.translated(0, 7), ROOM_R + 2, 18, 0.55)
        soft_shadow(p, outer.translated(0, 2), ROOM_R, 4, 0.35)
        # кромка стен (комната в разрезе)
        rim = th["rim"]
        rrect(p, outer.x(), outer.y(), outer.width(), outer.height(), ROOM_R,
              vgrad(outer.top(), outer.bottom(), lighten(rim, 0.12), rim, darken(rim, 0.12)))
        p.setBrush(Qt.NoBrush)
        p.setPen(pen(lighten(rim, 0.35), 1, 0.9))
        p.drawRoundedRect(outer.adjusted(0.5, 0.5, -0.5, -0.5), ROOM_R, ROOM_R)

        clip = QPainterPath()
        clip.addRoundedRect(inner, ROOM_R - RIM + 2, ROOM_R - RIM + 2)
        p.save()
        p.setClipPath(clip)
        rnd = random.Random(sum(map(ord, th["name"])))
        self._floor(p, th, rnd)
        if th["rug"]:
            self._rug(p, th)
        self._sun_pools(p, th)
        self._floor_ao(p)
        self._wall(p, th, rnd)
        self._strip(p, th)
        self._slots(p, empty)
        p.restore()
        # тонкая тёмная линия по краю пола: комната читается чётко
        p.setBrush(Qt.NoBrush)
        p.setPen(pen(darken(rim, 0.3), 1, 0.6))
        p.drawRoundedRect(inner, ROOM_R - RIM + 2, ROOM_R - RIM + 2)

    # --- пол ---
    def _floor(self, p, th, rnd):
        kind, fa, fb = th["floor"], th["fa"], th["fb"]
        x0, y0 = OX, OY
        p.fillRect(QRectF(x0, y0, FLOOR_W, FLOOR_H), qc(fa))

        def cells():
            for yy in range(C.GRID_H):
                for xx in range(C.GRID_W):
                    yield xx, yy, cx(xx), cy(yy)

        def speckle(n, light_a, dark_a, r=0.55):
            p.setPen(Qt.NoPen)
            for _ in range(n):
                sx, sy = rnd.uniform(x0, x0 + FLOOR_W), rnd.uniform(y0, y0 + FLOOR_H)
                p.setBrush(qc("#ffffff", light_a) if rnd.random() < 0.5 else shade(dark_a))
                rr_ = r * rnd.uniform(0.6, 1.4)
                p.drawEllipse(QPointF(sx, sy), rr_, rr_)

        if kind == "concrete":
            for xx, yy, px_, py_ in cells():
                p.fillRect(QRectF(px_, py_, CELL, CELL), qc(mix(fa, fb, rnd.random() * 0.8)))
            for _ in range(18):          # пятна и потёртости
                sx, sy = rnd.uniform(x0, x0 + FLOOR_W), rnd.uniform(y0, y0 + FLOOR_H)
                r = rnd.uniform(14, 38)
                p.setPen(Qt.NoPen)
                p.setBrush(rgrad(sx, sy, r, qc("#6b6252", rnd.uniform(0.06, 0.12)), qc("#6b6252", 0)))
                p.drawEllipse(QPointF(sx, sy), r, r * 0.65)
            speckle(1800, 0.25, 0.10)
            self._seams(p, shade(0.16), qc("#ffffff", 0.28))
        elif kind == "tiles":
            for xx, yy, px_, py_ in cells():
                c = fa if (xx + yy) % 2 else fb
                p.fillRect(QRectF(px_, py_, CELL, CELL), vgrad(py_, py_ + CELL, lighten(c, 0.06), c))
            self._seams(p, shade(0.16), qc("#ffffff", 0.55), wide=True)
        elif kind == "wood":
            ph = CELL / 3
            seam = darken(fb, 0.16)
            for row in range(C.GRID_H * 3):
                py_ = y0 + row * ph
                xx = x0 - rnd.uniform(0, 120)
                while xx < x0 + FLOOR_W:
                    L = rnd.uniform(90, 170)
                    col = mix(fa, fb, rnd.random())
                    a, b = max(xx, x0), min(xx + L, x0 + FLOOR_W)
                    if b - a > 1:
                        p.fillRect(QRectF(a, py_, b - a, ph), vgrad(py_, py_ + ph, lighten(col, 0.05), col))
                        p.setPen(pen(darken(col, 0.07), 0.6, 0.8))
                        for _ in range(2):
                            gy = py_ + rnd.uniform(3, ph - 3)
                            path = QPainterPath(QPointF(a + 3, gy))
                            path.cubicTo(a + (b - a) * 0.3, gy + rnd.uniform(-1.2, 1.2),
                                         a + (b - a) * 0.7, gy + rnd.uniform(-1.2, 1.2), b - 3, gy)
                            p.setBrush(Qt.NoBrush)
                            p.drawPath(path)
                        p.setPen(pen(seam, 0.8, 0.9, Qt.FlatCap))
                        p.drawLine(QPointF(b, py_), QPointF(b, py_ + ph))
                    xx += L
                p.setPen(pen(seam, 0.8, 0.8, Qt.FlatCap))
                p.drawLine(QPointF(x0, py_), QPointF(x0 + FLOOR_W, py_))
            self._seams(p, shade(0.10), None)
        elif kind == "parquet":
            q = CELL / 2
            line = darken(fb, 0.14)
            p.setPen(pen(line, 0.6, 0.9, Qt.FlatCap))
            for row in range(C.GRID_H * 2):
                for col in range(C.GRID_W * 2):
                    px_, py_ = x0 + col * q, y0 + row * q
                    vertical = (row + col) % 2 == 0
                    for i in range(3):
                        c = mix(fa, fb, rnd.random())
                        if vertical:
                            r = QRectF(px_ + i * q / 3, py_, q / 3, q)
                            p.setBrush(lgrad(r.left(), 0, r.right(), 0, lighten(c, 0.05), c))
                        else:
                            r = QRectF(px_, py_ + i * q / 3, q, q / 3)
                            p.setBrush(vgrad(r.top(), r.bottom(), lighten(c, 0.05), c))
                        p.drawRect(r)
            p.fillRect(QRectF(x0, y0, FLOOR_W, FLOOR_H), qc("#fff6e8", 0.10))
            self._seams(p, shade(0.16), None)
        elif kind == "carpet":
            # ковровая плитка: соседние плитки повёрнуты на 90°, как в настоящих офисах
            for xx, yy, px_, py_ in cells():
                p.fillRect(QRectF(px_, py_, CELL, CELL), qc(fa if (xx + yy) % 2 else fb))
                p.setPen(pen("#ffffff", 0.7, 0.10, Qt.FlatCap))
                for k in range(3, CELL, 3):
                    if (xx + yy) % 2:
                        p.drawLine(QPointF(px_ + k, py_ + 1), QPointF(px_ + k, py_ + CELL - 1))
                    else:
                        p.drawLine(QPointF(px_ + 1, py_ + k), QPointF(px_ + CELL - 1, py_ + k))
            speckle(2600, 0.16, 0.10, 0.45)
            self._seams(p, shade(0.14), None)
        elif kind == "tech":
            acc = th["accent"]
            for xx, yy, px_, py_ in cells():
                c = fa if (xx + yy) % 2 else fb
                p.fillRect(QRectF(px_, py_, CELL, CELL), vgrad(py_, py_ + CELL, lighten(c, 0.08), c))
            self._seams(p, qc(darken(acc, 0.1), 0.30), qc("#ffffff", 0.7))
            p.setPen(Qt.NoPen)
            for i in range(1, C.GRID_W):
                for j in range(1, C.GRID_H):
                    px_, py_ = cx(i), cy(j)
                    p.setBrush(rgrad(px_, py_, 7, qc(acc, 0.45), qc(acc, 0)))
                    p.drawEllipse(QPointF(px_, py_), 7, 7)
                    p.setBrush(qc(lighten(acc, 0.35)))
                    p.drawEllipse(QPointF(px_, py_), 1.5, 1.5)
        elif kind == "marble":
            for xx, yy, px_, py_ in cells():
                c = mix(fa, fb, rnd.random() * 0.8)
                p.fillRect(QRectF(px_, py_, CELL, CELL),
                           lgrad(px_, py_, px_ + CELL, py_ + CELL, lighten(c, 0.08), c))
            p.setBrush(Qt.NoBrush)
            for _ in range(34):
                path = QPainterPath(QPointF(rnd.uniform(x0, x0 + FLOOR_W), rnd.uniform(y0, y0 + FLOOR_H)))
                ang = rnd.uniform(0, math.pi)
                for _ in range(6):
                    ang += rnd.uniform(-0.6, 0.6)
                    cur = path.currentPosition()
                    L = rnd.uniform(12, 22)
                    path.quadTo(cur.x() + math.cos(ang + 0.4) * L * 0.6, cur.y() + math.sin(ang + 0.4) * L * 0.6,
                                cur.x() + math.cos(ang) * L, cur.y() + math.sin(ang) * L)
                p.setPen(pen("#8a8378", rnd.uniform(0.5, 1.1), rnd.uniform(0.10, 0.22)))
                p.drawPath(path)
            self._seams(p, qc(th["accent"], 0.50), qc("#ffffff", 0.5))

    def _seams(self, p, dark, light, wide=False):
        """Швы между клетками: по ним игроку легко считать координаты."""
        if light is not None:
            p.setPen(QPen(light, 1.6 if wide else 0.9))
            for i in range(1, C.GRID_W):
                p.drawLine(QPointF(cx(i) + 0.7, OY), QPointF(cx(i) + 0.7, OY + FLOOR_H))
            for j in range(1, C.GRID_H):
                p.drawLine(QPointF(OX, cy(j) + 0.7), QPointF(OX + FLOOR_W, cy(j) + 0.7))
        p.setPen(QPen(dark, 0.8))
        for i in range(1, C.GRID_W):
            p.drawLine(QPointF(cx(i), OY), QPointF(cx(i), OY + FLOOR_H))
        for j in range(1, C.GRID_H):
            p.drawLine(QPointF(OX, cy(j)), QPointF(OX + FLOOR_W, cy(j)))

    def _rug(self, p, th):
        r = th["rug"]
        box = QRectF(cx(2) + 10, cy(3) + 12, cx(12) - cx(2) - 20, cy(6) - cy(3) - 24)
        soft_shadow(p, box.translated(0, 2), 10, 4, 0.30)
        rrect(p, box.x(), box.y(), box.width(), box.height(), 10, vgrad(box.top(), box.bottom(), lighten(r, 0.12), r))
        # ворс
        rnd = random.Random(7)
        p.setPen(Qt.NoPen)
        for _ in range(900):
            p.setBrush(qc("#ffffff", 0.08) if rnd.random() < 0.5 else shade(0.06))
            p.drawEllipse(QPointF(rnd.uniform(box.left() + 3, box.right() - 3),
                                  rnd.uniform(box.top() + 3, box.bottom() - 3)), 0.5, 0.5)
        edge = th["accent"] if th["name"] == "top" else darken(r, 0.18)
        p.setBrush(Qt.NoBrush)
        p.setPen(pen(edge, 2.2))
        p.drawRoundedRect(box.adjusted(7, 7, -7, -7), 6, 6)
        p.setPen(pen(lighten(r, 0.4), 1))
        p.drawRoundedRect(box.adjusted(12, 12, -12, -12), 4, 4)
        mx, my = box.center().x(), box.center().y()
        p.setPen(pen(edge, 1.4))
        p.drawPolygon(poly(mx - 44, my, mx, my - 19, mx + 44, my, mx, my + 19))
        p.setBrush(qc(lighten(r, 0.3)))
        p.setPen(Qt.NoPen)
        p.drawPolygon(poly(mx - 14, my, mx, my - 6, mx + 14, my, mx, my + 6))
        # бахрома по коротким краям
        p.setPen(pen(lighten(r, 0.45), 0.8, 0.9))
        for k in range(int(box.top()) + 4, int(box.bottom()) - 3, 3):
            p.drawLine(QPointF(box.left() - 3, k), QPointF(box.left(), k))
            p.drawLine(QPointF(box.right(), k), QPointF(box.right() + 3, k))

    def _sun_pools(self, p, th):
        """Тёплые пятна света от окон на полу: свет падает сверху-слева."""
        windows, _ = wall_layout(th)
        p.setPen(Qt.NoPen)
        depth = 190
        for wx, ww in windows:
            p.setBrush(vgrad(OY, OY + depth, qc(SUNLIGHT, 0.20), qc(SUNLIGHT, 0.07), qc(SUNLIGHT, 0)))
            p.drawPolygon(poly(wx + 6, OY, wx + ww - 6, OY, wx + ww + 52, OY + depth, wx + 46, OY + depth))

    def _floor_ao(self, p):
        """Затенение пола у стен."""
        p.fillRect(QRectF(OX, OY, FLOOR_W, 16), vgrad(OY, OY + 16, shade(0.26), shade(0)))
        p.fillRect(QRectF(OX, OY, 12, FLOOR_H), lgrad(OX, 0, OX + 12, 0, shade(0.16), shade(0)))
        p.fillRect(QRectF(OX + FLOOR_W - 12, OY, 12, FLOOR_H),
                   lgrad(OX + FLOOR_W - 12, 0, OX + FLOOR_W, 0, shade(0), shade(0.16)))
        p.fillRect(QRectF(OX, OY + FLOOR_H - 12, FLOOR_W, 12),
                   vgrad(OY + FLOOR_H - 12, OY + FLOOR_H, shade(0), shade(0.16)))

    # --- стена ---
    def _wall(self, p, th, rnd):
        x0, x1 = OX, OX + FLOOR_W
        y0, y1 = WALL_Y0, WALL_Y1
        h = y1 - y0
        p.fillRect(QRectF(x0, y0, FLOOR_W, h), vgrad(y0, y1, th["wall"][0], th["wall"][1]))
        kind = th["wall_kind"]
        if kind == "brick":
            bh, bw = 8, 24
            for row in range(int(h / bh) + 1):
                yy = y0 + row * bh
                xx = x0 - (row % 2) * bw / 2
                while xx < x1:
                    c = mix(th["wall"][0], th["wall"][1], rnd.random())
                    if rnd.random() < 0.2:
                        c = lighten(c, 0.08)
                    rrect(p, xx + 0.6, yy + 0.6, bw - 1.2, bh - 1.2, 1.2,
                          vgrad(yy, yy + bh, lighten(c, 0.06), darken(c, 0.04)))
                    xx += bw
            p.fillRect(QRectF(x0, y0, FLOOR_W, h), qc("#e8d6c6", 0.08))
        elif kind == "wainscot":
            wy = y1 - 18
            p.fillRect(QRectF(x0, wy, FLOOR_W, 18), vgrad(wy, y1, darken(th["wall"][1], 0.06),
                                                           darken(th["wall"][1], 0.12)))
            p.setPen(pen(lighten(th["wall"][0], 0.5), 1.2, 0.9, Qt.FlatCap))
            p.drawLine(QPointF(x0, wy), QPointF(x1, wy))
            p.setPen(pen(darken(th["wall"][1], 0.2), 0.8, 0.7, Qt.FlatCap))
            for k in range(int(x0) + 26, int(x1), 52):
                p.drawLine(QPointF(k, wy + 3), QPointF(k, y1 - 3))
        elif kind == "glass":
            acc = th["accent"]
            # стеклянные панели и профили
            for i, k in enumerate(range(int(x0), int(x1), 52)):
                p.fillRect(QRectF(k, y0, 52, h), lgrad(k, y0, k + 52, y1, qc("#ffffff", 0.10), qc("#ffffff", 0.0),
                                                       qc("#ffffff", 0.06)))
                p.setPen(pen(darken(acc, 0.1), 1, 0.30, Qt.FlatCap))
                p.drawLine(QPointF(k, y0), QPointF(k, y1))
            if th["name"] == "tech":
                p.fillRect(QRectF(x0, y1 - 4, FLOOR_W, 2), qc(acc, 0.65))
                p.fillRect(QRectF(x0, y1 - 10, FLOOR_W, 8), vgrad(y1 - 10, y1 - 2, qc(acc, 0), qc(acc, 0.22)))
        elif kind == "luxe":
            p.setPen(pen(darken(th["wall"][1], 0.06), 0.8, 0.6, Qt.FlatCap))
            for k in range(int(x0) + 6, int(x1), 12):
                p.drawLine(QPointF(k, y0), QPointF(k, y1))
            p.fillRect(QRectF(x0, y0, FLOOR_W, 3), qc(th["accent"], 0.9))
            p.fillRect(QRectF(x0, y1 - 6, FLOOR_W, 1.4), qc(th["accent"], 0.8))
        # свет от потолка
        p.fillRect(QRectF(x0, y0, FLOOR_W, 10), vgrad(y0, y0 + 10, shade(0.18), shade(0)))

        windows, decor = wall_layout(th)
        for wx, ww in windows:
            self._window(p, th, wx, y0 + 8, ww, h - 19)
        for item, gx, gap in decor:
            self._decor(p, th, item, gx, gap)

    def _window(self, p, th, x, y, w, h):
        rnd = random.Random(int(x) * 7 + len(th["name"]))
        frame = mix(PAPER, th["wall"][0], 0.25)
        soft_shadow(p, QRectF(x - 3, y - 1, w + 6, h + 6), 4, 4, 0.30)
        rrect(p, x - 4, y - 4, w + 8, h + 8, 4, vgrad(y - 4, y + h + 4, lighten(frame, 0.3), frame),
              pen(darken(frame, 0.18), 0.8))
        sky = th["sky"]
        p.fillRect(QRectF(x, y, w, h), vgrad(y, y + h, sky[0], sky[1]))
        if th["name"] == "top":          # закатное солнце
            sx, sy = x + w * 0.7, y + h * 0.78
            p.setPen(Qt.NoPen)
            p.setBrush(rgrad(sx, sy, 22, qc("#fff2c2", 0.95), qc("#ffd27a", 0)))
            p.drawEllipse(QPointF(sx, sy), 22, 22)
        p.setPen(Qt.NoPen)
        for _ in range(2):              # облака
            ccx, ccy = rnd.uniform(x + 10, x + w - 22), rnd.uniform(y + 5, y + h * 0.42)
            p.setBrush(qc("#ffffff", 0.85))
            for k in range(4):
                r = rnd.uniform(3, 5.5)
                p.drawEllipse(QPointF(ccx + k * 4, ccy + (1 if k in (0, 3) else 0)), r, r * 0.72)
        city = th["city"]
        if city:
            layers = [(0.55, "#b9cbe0", 0.0), (0.85, "#9cb1cb", 0.25)] if city >= 2 else [(0.8, "#b4c6dc", 0.0)]
            for depth, base, lit in layers:
                xx = x
                while xx < x + w:
                    bw = rnd.uniform(7, 15)
                    bh = rnd.uniform(0.25, 0.38 + 0.1 * city) * h * depth
                    r = QRectF(xx, y + h - bh, min(bw, x + w - xx), bh)
                    p.fillRect(r, vgrad(r.top(), r.bottom(), lighten(base, 0.1), base))
                    if city >= 3 and lit:
                        p.setBrush(qc("#fff4cf", 0.85))
                        for wy in range(int(r.top() + 3), int(r.bottom() - 2), 4):
                            for wx2 in range(int(r.left() + 2), int(r.right() - 1), 3):
                                if rnd.random() < 0.35:
                                    p.drawRect(QRectF(wx2, wy, 1.2, 1.6))
                    if city >= 4 and bh > h * 0.5 and rnd.random() < 0.5:
                        p.fillRect(QRectF(r.center().x() - 0.4, r.top() - 4, 0.8, 4), qc(base))
                    xx += bw + rnd.uniform(0, 2.5)
        # блик и переплёт
        p.setBrush(qc("#ffffff", 0.22))
        p.drawPolygon(poly(x + w * 0.14, y, x + w * 0.30, y, x + w * 0.12, y + h, x - 0.1, y + h))
        p.setBrush(qc("#ffffff", 0.12))
        p.drawPolygon(poly(x + w * 0.36, y, x + w * 0.41, y, x + w * 0.23, y + h, x + w * 0.18, y + h))
        p.fillRect(QRectF(x + w / 2 - 1.2, y, 2.4, h), qc(frame))
        p.setPen(pen(darken(frame, 0.2), 0.6))
        p.setBrush(Qt.NoBrush)
        p.drawRect(QRectF(x, y, w, h))
        rrect(p, x - 7, y + h + 2, w + 14, 4, 1.5, vgrad(y + h + 2, y + h + 6, lighten(frame, 0.35), frame),
              pen(darken(frame, 0.2), 0.6))

    def _decor(self, p, th, item, x, gap):
        y0, y1 = WALL_Y0, WALL_Y1
        acc = th["accent"]
        if item == "clock":
            c = QPointF(x, y0 + 24)
            soft_shadow(p, QRectF(c.x() - CLOCK_R, c.y() - CLOCK_R + 2, 2 * CLOCK_R, 2 * CLOCK_R), 0, 3, 0.35,
                        ellipse_=True)
            p.setPen(Qt.NoPen)
            p.setBrush(vgrad(c.y() - CLOCK_R, c.y() + CLOCK_R, lighten(acc, 0.2), darken(acc, 0.15)))
            p.drawEllipse(c, CLOCK_R, CLOCK_R)
            p.setBrush(rgrad(c.x() - 3, c.y() - 4, CLOCK_R * 1.3, qc("#f7f8fa"), qc("#dde2e9")))
            p.drawEllipse(c, CLOCK_R - 2, CLOCK_R - 2)
            for i in range(12):
                a = i * math.pi / 6
                r1 = 7.6 if i % 3 == 0 else 8.8
                p.setPen(pen(LABEL_INK if i % 3 == 0 else "#8792a3", 1.1 if i % 3 == 0 else 0.7))
                p.drawLine(QPointF(c.x() + r1 * math.cos(a), c.y() + r1 * math.sin(a)),
                           QPointF(c.x() + 9.8 * math.cos(a), c.y() + 9.8 * math.sin(a)))
        elif item == "plant":
            self._plant(p, th, x, y1 + 2, 1.0)
        elif item == "lamp":
            p.setPen(pen(INK_2, 1))
            p.drawLine(QPointF(x, y0), QPointF(x, y0 + 16))
            p.setPen(Qt.NoPen)
            p.setBrush(rgrad(x, y0 + 26, 30, qc("#ffe9b0", 0.55), qc("#ffe9b0", 0)))
            p.drawEllipse(QPointF(x, y0 + 30), 30, 22)
            p.setBrush(vgrad(y0 + 15, y0 + 25, lighten(acc, 0.15), darken(acc, 0.1)))
            p.drawPolygon(poly(x - 10, y0 + 25, x + 10, y0 + 25, x + 5, y0 + 15, x - 5, y0 + 15))
            p.setBrush(qc("#fff7dc"))
            p.drawEllipse(QPointF(x, y0 + 26), 3.6, 2.2)
        elif item == "boxes":
            base = y1 + 2
            for bx, bw, bh, by in [(-18, 19, 16, 0), (1, 17, 13, 0), (-10, 16, 12, 16)]:
                r = QRectF(x + bx, base - by - bh, bw, bh)
                if by == 0:
                    soft_shadow(p, r.translated(1, 2), 1, 3, 0.25)
                rrect(p, r.x(), r.y(), r.width(), r.height(), 1.2,
                      vgrad(r.top(), r.bottom(), lighten(CARDBOARD, 0.12), darken(CARDBOARD, 0.06)),
                      pen(darken(CARDBOARD, 0.22), 0.7))
                p.fillRect(QRectF(r.center().x() - 1.6, r.top(), 3.2, r.height()), qc("#ead2a8", 0.9))
        elif item == "board":
            w = min(gap - 12, 62)
            r = QRectF(x - w / 2, y0 + 7, w, 32)
            soft_shadow(p, r.translated(0, 2), 3, 3, 0.30)
            rrect(p, r.x() - 2, r.y() - 2, r.width() + 4, r.height() + 4, 3, qc(STEEL_LIGHT))
            rrect(p, r.x(), r.y(), r.width(), r.height(), 2, vgrad(r.top(), r.bottom(), "#f4f6f8", "#e3e8ee"))
            rnd = random.Random(int(x))
            for i, col in enumerate([T.TASK["doc"], T.BAD, T.TASK["code"]]):
                yy = r.top() + 7 + i * 6
                p.setPen(pen(col, 1.2))
                p.drawLine(QPointF(r.left() + 5, yy), QPointF(r.left() + 5 + rnd.uniform(12, w * 0.55), yy))
            for i, col in enumerate(STICKY[:3]):
                sx = r.right() - 11 - i * 9
                p.save()
                p.translate(sx + 3.5, r.bottom() - 8)
                p.rotate((-1) ** i * 6)
                rrect(p, -3.5, -3.5, 7, 7, 0.6, qc(col), pen(darken(col, 0.15), 0.4))
                p.restore()
            p.fillRect(QRectF(r.left() + 4, r.bottom() + 1.5, w - 8, 2), qc(STEEL))
        elif item == "logo":
            w = 30                      # значок-робот; название компании на вывеске под ним
            r = QRectF(x - w / 2, y0 + 10, w, 28)
            soft_shadow(p, r.translated(0, 2), 7, 3, 0.30)
            if th["name"] == "tech":
                p.setPen(Qt.NoPen)
                p.setBrush(rgrad(x, r.center().y(), w * 0.8, qc(acc, 0.35), qc(acc, 0)))
                p.drawEllipse(r.center(), w * 0.8, 24)
            rrect(p, r.x(), r.y(), r.width(), r.height(), 7, vgrad(r.top(), r.bottom(), "#f4f6f9", "#dfe4eb"),
                  pen(lighten(acc, 0.3), 1))
            ix = x - 6.5
            rrect(p, ix, r.top() + 6, 13, 15, 4, vgrad(r.top() + 6, r.top() + 21, lighten(acc, 0.2), acc))
            p.setBrush(qc("#ffffff"))
            p.drawEllipse(QPointF(ix + 4.3, r.top() + 13), 1.6, 1.9)
            p.drawEllipse(QPointF(ix + 8.7, r.top() + 13), 1.6, 1.9)
            p.setPen(pen(acc, 1))
            p.drawLine(QPointF(ix + 6.5, r.top() + 6), QPointF(ix + 6.5, r.top() + 3))
        elif item == "tv":
            w = min(gap - 8, 48)
            r = QRectF(x - w / 2, y0 + 9, w, 30)
            soft_shadow(p, r.translated(0, 2), 3, 3, 0.35)
            rrect(p, r.x(), r.y(), r.width(), r.height(), 3, qc(INK))
            s = r.adjusted(2, 2, -2, -2)
            p.fillRect(s, vgrad(s.top(), s.bottom(), "#203445", "#152230"))
            # график дохода на экране
            path = QPainterPath(QPointF(s.left() + 2, s.bottom() - 4))
            vals = [0.2, 0.35, 0.3, 0.5, 0.45, 0.7, 0.85]
            for i, v in enumerate(vals):
                path.lineTo(s.left() + 2 + i * (s.width() - 4) / (len(vals) - 1), s.bottom() - 4 - v * (s.height() - 9))
            fill = QPainterPath(path)
            fill.lineTo(s.right() - 2, s.bottom() - 2)
            fill.lineTo(s.left() + 2, s.bottom() - 2)
            p.setPen(Qt.NoPen)
            p.setBrush(vgrad(s.top(), s.bottom(), qc(T.MONEY, 0.45), qc(T.MONEY, 0.02)))
            p.drawPath(fill)
            p.setBrush(Qt.NoBrush)
            p.setPen(pen(T.MONEY, 1.1))
            p.drawPath(path)
            p.setPen(pen(acc, 1.0, 0.9))
            p.drawLine(QPointF(s.left() + 3, s.top() + 3), QPointF(s.left() + 12, s.top() + 3))
        elif item == "trophy":
            gold = acc
            # полка
            rrect(p, x - 14, y0 + 38, 28, 3, 1, vgrad(y0 + 38, y0 + 41, lighten(gold, 0.3), darken(gold, 0.2)))
            soft_shadow(p, QRectF(x - 9, y0 + 35, 18, 5), 2, 2, 0.3, ellipse_=True)
            p.setPen(pen(darken(gold, 0.05), 2.0))
            p.setBrush(Qt.NoBrush)
            p.drawArc(QRectF(x - 14, y0 + 12, 10, 10), 90 * 16, 180 * 16)
            p.drawArc(QRectF(x + 4, y0 + 12, 10, 10), -90 * 16, 180 * 16)
            path = QPainterPath(QPointF(x - 9, y0 + 9))
            path.lineTo(x + 9, y0 + 9)
            path.cubicTo(x + 9, y0 + 22, x + 4, y0 + 26, x, y0 + 26)
            path.cubicTo(x - 4, y0 + 26, x - 9, y0 + 22, x - 9, y0 + 9)
            p.setPen(Qt.NoPen)
            p.setBrush(lgrad(x - 9, 0, x + 9, 0, "#fff0b8", gold, darken(gold, 0.15)))
            p.drawPath(path)
            p.fillRect(QRectF(x - 1.6, y0 + 25, 3.2, 6), qc(darken(gold, 0.1)))
            rrect(p, x - 8, y0 + 31, 16, 6, 1.5, vgrad(y0 + 31, y0 + 37, "#4a3f30", "#2f281f"))
            p.setFont(font(8, QFont.Bold))
            p.setPen(qc("#7a5400"))
            p.drawText(QRectF(x - 6, y0 + 10, 12, 12), Qt.AlignCenter, "1")

    def _plant(self, p, th, x, base, k):
        rnd = random.Random(int(x) * 3 + 1)
        soft_shadow(p, QRectF(x - 10 * k, base - 4 * k, 20 * k, 6 * k), 0, 3, 0.35, ellipse_=True)
        for i in range(11):
            a = -math.pi / 2 + rnd.uniform(-1.15, 1.15)
            L = rnd.uniform(11, 19) * k
            sx, sy = x, base - 12 * k
            ex, ey = sx + math.cos(a) * L, sy + math.sin(a) * L
            p.setPen(pen(LEAF_DARK, 1.0 * k))
            p.drawLine(QPointF(sx, sy), QPointF(ex, ey))
            col = LEAF if i % 2 else LEAF_DARK
            p.save()
            p.translate(ex, ey)
            p.rotate(math.degrees(a))
            p.setPen(Qt.NoPen)
            p.setBrush(lgrad(0, -3, 0, 3, lighten(col, 0.25), col))
            leaf = QPainterPath(QPointF(-5 * k, 0))
            leaf.quadTo(0, -4 * k, 6 * k, 0)
            leaf.quadTo(0, 4 * k, -5 * k, 0)
            p.drawPath(leaf)
            p.restore()
        pot = {"startup": "#e9edf1", "tech": "#e9edf1", "corp": "#dfe3e8", "top": th["accent"]}.get(th["name"],
                                                                                                    "#d9a77e")
        path = QPainterPath(QPointF(x - 7.5 * k, base - 14 * k))
        path.lineTo(x + 7.5 * k, base - 14 * k)
        path.lineTo(x + 5.5 * k, base)
        path.lineTo(x - 5.5 * k, base)
        path.closeSubpath()
        p.setPen(pen(darken(pot, 0.2), 0.6))
        p.setBrush(lgrad(x - 7 * k, 0, x + 7 * k, 0, lighten(pot, 0.15), darken(pot, 0.1)))
        p.drawPath(path)
        rrect(p, x - 8.5 * k, base - 15 * k, 17 * k, 3 * k, 1.2, qc(lighten(pot, 0.1)), pen(darken(pot, 0.2), 0.6))

    def _strip(self, p, th):
        y0 = WALL_Y1
        s = th["strip"]
        p.fillRect(QRectF(OX, y0, FLOOR_W, STRIP), vgrad(y0, y0 + STRIP, lighten(s, 0.12), s, darken(s, 0.06)))
        p.fillRect(QRectF(OX, y0, FLOOR_W, 2), qc(th["accent"]))
        p.fillRect(QRectF(OX, y0 + 2, FLOOR_W, 1), qc("#ffffff", 0.35))
        p.fillRect(QRectF(OX, y0 + STRIP - 1, FLOOR_W, 1), shade(0.25))
        # номеров столбцов здесь больше нет: клетку под мышью показывает подсказка в интерфейсе

    def _slots(self, p, empty):
        for (x, y) in empty:
            r = QRectF(cx(x) + 8, cy(y) + 8, CELL - 16, CELL - 16)
            pn = QPen(shade(0.38), 1.2)
            pn.setDashPattern([3, 3])
            pn.setCapStyle(Qt.RoundCap)
            p.setPen(pn)
            p.setBrush(qc("#ffffff", 0.18))
            p.drawRoundedRect(r, 7, 7)
            c = r.center()
            p.setPen(pen(shade(0.40), 1.8))
            p.drawLine(QPointF(c.x() - 5, c.y()), QPointF(c.x() + 5, c.y()))
            p.drawLine(QPointF(c.x(), c.y() - 5), QPointF(c.x(), c.y() + 5))

    # ================================================================ ДИНАМИКА
    def _clock(self, p, th, world, frac):
        _, decor = wall_layout(th)
        for item, gx, _ in decor:
            if item != "clock":
                continue
            c = QPointF(gx, WALL_Y0 + 24)
            secs = (world.tick + frac) / C.TICKS_PER_SEC
            m_ang = secs / 60 * 2 * math.pi - math.pi / 2
            h_ang = secs / 720 * 2 * math.pi - math.pi / 2
            p.setPen(pen(LABEL_INK, 1.8))
            p.drawLine(c, QPointF(c.x() + math.cos(h_ang) * 5.5, c.y() + math.sin(h_ang) * 5.5))
            p.setPen(pen(LABEL_INK, 1.1))
            p.drawLine(c, QPointF(c.x() + math.cos(m_ang) * 8.5, c.y() + math.sin(m_ang) * 8.5))
            p.setPen(NO_PEN)
            p.setBrush(qc(T.BAD))
            p.drawEllipse(c, 1.5, 1.5)

    def _hover(self, p, th, hover):
        hx, hy = hover
        r = QRectF(cx(hx) + 2, cy(hy) + 2, CELL - 4, CELL - 4)
        p.setPen(NO_PEN)
        p.setBrush(qc(T.ACCENT, 0.16))
        p.drawRoundedRect(r, 9, 9)
        p.setBrush(NO_BRUSH)
        p.setPen(pen(T.ACCENT, 2))
        p.drawRoundedRect(r, 9, 9)
        # уголки-скобки для чёткости
        p.setPen(pen("#ffffff", 1.2, 0.8))
        p.drawRoundedRect(r.adjusted(2.5, 2.5, -2.5, -2.5), 7, 7)

    # --- подписи («пилюли») ---
    def _pill(self, p, x, y, text, fg, bg=PILL_BG, border=PILL_BORDER, dot=None, px=10, align="c"):
        f = font(px)
        tw = text_w(f, text)
        h = px + 8
        w = tw + 16 + (9 if dot else 0)

        def draw(q):
            body = QRectF(0, 0, w, h)
            soft_shadow(q, body.translated(0, 1.5), h / 2, 3, 0.30)
            rrect(q, 0, 0, w, h, h / 2, vgrad(0, h, lighten(bg, 0.25), bg), pen(border, 1))
            tx = 8
            if dot:
                q.setPen(Qt.NoPen)
                q.setBrush(qc(dot))
                q.drawEllipse(QPointF(tx + 3, h / 2), 3, 3)
                tx += 9
            q.setFont(f)
            q.setPen(qc(fg))
            q.drawText(QRectF(tx, 0, w, h), Qt.AlignVCenter | Qt.AlignLeft, text)

        ax = {"c": w / 2, "l": 0, "r": w}[align]
        self._sprite(p, ("pill", text, fg, bg, border, dot, px), (-3, -2, w + 6, h + 6), draw, x - ax, y - h / 2)
        return w

    def _labels(self, p, world):
        def label(x, y, text, col, dark):       # подпись растёт к середине комнаты, чтобы не вылезти за стену
            left = x < C.GRID_W / 2
            self._pill(p, max(OX + 4, cx(x) + 4) if left else min(OX + FLOOR_W, cx(x) + CELL) - 4, cy(y) - 7, text,
                       darken(col, dark), dot=col, align="l" if left else "r")
        ix, iy = world.inbox_pos
        label(ix, iy, tr("Входящие"), T.ACCENT, 0.42)
        label(*world.outbox_pos, tr("Отправка"), T.GOOD, 0.45)
        n, most = len(world.inbox), world.inbox_capacity
        self._pill(p, cx(ix) + CELL / 2, cy(iy) + CELL + 4, f"{n}/{most}", *(
            ("#ffffff", T.BAD, darken(T.BAD, 0.2)) if n >= most else (LABEL_INK,)), px=9)

    # --- лотки ---
    def _tray_sprite(self, kind):
        acc = T.ACCENT if kind == "in" else T.GOOD

        def draw(q):
            soft_shadow(q, QRectF(4, 8, 44, 42), 10, 6, 0.40)
            rrect(q, 3, 5, 46, 44, 11, vgrad(5, 49, acc, darken(acc, 0.25)))
            rrect(q, 3, 2, 46, 43, 11, vgrad(2, 45, "#f3f5f8", PAPER_SHADE), pen(mix(acc, PAPER, 0.35), 1))
            q.setPen(pen("#ffffff", 1, 0.7))
            q.setBrush(Qt.NoBrush)
            q.drawRoundedRect(QRectF(4, 3, 44, 41), 10, 10)
            well = QRectF(8, 7, 36, 33)
            rrect(q, well.x(), well.y(), well.width(), well.height(), 7,
                  vgrad(well.top(), well.bottom(), mix(acc, INK, 0.25), mix(acc, PAPER, 0.45)))
            q.fillRect(QRectF(well.x() + 2, well.y(), well.width() - 4, 5),
                       vgrad(well.top(), well.top() + 5, shade(0.25), shade(0)))
            if kind == "out":
                c = QPointF(26, 23)
                soft_shadow(q, QRectF(c.x() - 10, c.y() - 8, 20, 20), 0, 3, 0.35, ellipse_=True)
                q.setPen(pen(darken(T.GOLD, 0.25), 1))
                q.setBrush(rgrad(c.x() - 3, c.y() - 4, 14, qc("#fff1b0"), qc(T.GOLD)))
                q.drawEllipse(c, 10, 10)
                q.setPen(pen("#fff6d0", 1, 0.9))
                q.setBrush(Qt.NoBrush)
                q.drawEllipse(c, 7.6, 7.6)
                q.setFont(font(12, QFont.Bold))
                q.setPen(qc("#86580a"))
                q.drawText(QRectF(c.x() - 10, c.y() - 10, 20, 20), Qt.AlignCenter, "$")
            else:
                q.setPen(pen(mix(acc, PAPER, 0.3), 1.6, 0.8))
                q.drawLine(QPointF(26, 15), QPointF(26, 31))
                q.drawLine(QPointF(20, 21), QPointF(26, 15))
                q.drawLine(QPointF(32, 21), QPointF(26, 15))
        return draw

    def _folder(self, p, kind, x, y, big=False):
        w, h = (13, 10) if big else (8, 6.5)

        def draw(q):
            col = T.TASK[kind]
            q.setPen(Qt.NoPen)
            q.setBrush(shade(0.25))
            q.drawRoundedRect(QRectF(0.4, 1.0, w, h), 1.4, 1.4)
            rrect(q, 0, 0, w * 0.45, 2.6, 1, qc(darken(col, 0.15)))
            rrect(q, 1.2, 0.8, w - 2.4, h - 2, 0.6, qc(PAPER))
            rrect(q, 0, 1.8, w, h - 1.8, 1.4, vgrad(1.8, h, lighten(col, 0.22), col), pen(darken(col, 0.3), 0.5))
        self._sprite(p, ("folder", kind, big), (-1, -1, w + 3, h + 3), draw, x, y)

    def _inbox(self, p, world, i, x, y, t):
        X, Y = cx(x), cy(y)
        _, tasks, room = split_tasks(world)[i]
        kinds = tuple(task.kind for task in tasks)
        step = min(6.5, 26 / math.ceil(room / 4))       # большая стопка плотнее

        def draw(q):
            self._sprite(q, ("tray", "in"), (-4, -2, CELL + 8, CELL + 10), self._tray_sprite("in"), X, Y)
            for k, kind in enumerate(kinds):
                self._folder(q, kind, X + 9.5 + k % 4 * 8.5, Y + 32 - k // 4 * step)
        self._frozen(p, ("inbox", i), (x, y, room, kinds), (X - 4, Y - 2, CELL + 8, CELL + 10), draw)
        if len(world.inbox) >= world.inbox_capacity:
            a = 0.45 + 0.45 * math.sin(t * 6)
            p.setBrush(NO_BRUSH)
            p.setPen(pen(T.BAD, 2.2, a))
            p.drawRoundedRect(QRectF(X + 1.5, Y + 0.5, CELL - 3, CELL - 4), 12, 12)

    def _outbox(self, p, world, x, y, tick, t):
        X, Y = cx(x), cy(y)
        c = QPointF(X + 26, Y + 23)
        recent = [f for f in world.floaters if tick - f["born"] < 16]
        if recent:
            age = max(0.0, (tick - recent[-1]["born"]) / 16)
            for k, delay in ((0, 0.0), (1, 0.25)):
                a_ = max(0.0, age - delay) / (1 - delay)
                if 0 < a_ < 1:
                    r = 16 + a_ * 26
                    p.setBrush(NO_BRUSH)
                    p.setPen(pen(T.GOLD, 3 - 2 * a_, 0.85 * (1 - a_)))
                    p.drawEllipse(c, r, r * 0.92)
        self._sprite(p, ("tray", "out"), (-4, -2, CELL + 8, CELL + 10), self._tray_sprite("out"), X, Y)
        # блик-звёздочка на монете
        ph = (t * 0.6) % 1.0
        if ph < 0.35:
            k = math.sin(ph / 0.35 * math.pi)
            self._sparkle(p, c.x() + 5, c.y() - 6, 4.5 * k, 0.95 * k, t)

    @staticmethod
    def _sparkle(p, x, y, r, a, t):
        if r <= 0.2:
            return
        p.save()
        p.translate(x, y)
        p.rotate(t * 90)
        p.setPen(NO_PEN)
        p.setBrush(qc("#ffffff", a))
        s = r * 0.22
        p.drawPolygon(poly(0, -r, s, -s, r, 0, s, s, 0, r, -s, s, -r, 0, -s, -s))
        p.restore()

    # --- кофе ---
    def _coffee_sprite(self, q):
        soft_shadow(q, QRectF(9, 28, 36, 20), 8, 6, 0.45)
        # рисуем в масштабе 0.8, чтобы машина не закрывала номер столбца на плинтусе
        q.translate(26 * 0.2, -2 + 14 * 0.8)
        q.scale(0.8, 0.8)
        # корпус из нержавейки
        rrect(q, 9, -14, 34, 60, 8, lgrad(9, 0, 43, 0, "#c9d0d9", "#eef1f5", "#b3bcc8"),
              pen("#8f99a8", 0.8))
        rrect(q, 12, -11, 28, 11, 4, vgrad(-11, 0, lighten(COFFEE, 0.12), darken(COFFEE, 0.1)))
        q.setFont(font(7, QFont.Bold))
        q.setPen(qc("#fbeee0"))
        q.drawText(QRectF(12, -11, 28, 11), Qt.AlignCenter, tr("Кофе"))
        # кнопки
        for i, col in enumerate((T.GOOD, LIGHT_DRINK)):
            q.setPen(Qt.NoPen)
            q.setBrush(rgrad(16 + i * 6, 4, 3, qc(lighten(col, 0.4)), qc(col)))
            q.drawEllipse(QPointF(17 + i * 6, 5), 2.2, 2.2)
        rrect(q, 29, 3, 8, 4, 1.2, qc(INK))
        q.fillRect(QRectF(30, 4, 4, 2), qc(T.ACCENT, 0.8))
        # ниша с чашкой
        rrect(q, 14, 11, 24, 28, 5, vgrad(11, 39, "#1e242f", INK_2))
        rrect(q, 22, 11, 8, 5, 1.5, qc(STEEL))
        rrect(q, 20.5, 27, 11, 10, 2.5, vgrad(27, 37, "#f4f6f8", PAPER_SHADE))
        ellipse(q, 21, 26, 10, 3.4, qc(COFFEE))
        q.setBrush(Qt.NoBrush)
        q.setPen(pen(PAPER_SHADE, 1.3))
        q.drawArc(QRectF(29, 29, 5, 5), -90 * 16, 180 * 16)
        rrect(q, 13, 38, 26, 4, 1.5, vgrad(38, 42, STEEL_LIGHT, STEEL))
        # блик
        q.fillRect(QRectF(11.5, -10, 2.2, 52), qc("#ffffff", 0.45))

    def _coffee(self, p, world, x, y, t):
        X, Y = cx(x), cy(y)
        self._sprite(p, ("coffee", language()), (2, -18, 48, 72), self._coffee_sprite, X, Y)
        drinking = any(b.cmd is not None and b.cmd.name == "drink" and b.cmd.result is None for b in world.bots)
        n, alpha = (6, 0.75) if drinking else (3, 0.42)
        p.setPen(NO_PEN)
        for i in range(n):
            ph = (t * 0.55 + i / n) % 1.0
            sx = X + 26 + math.sin(ph * 5 + i * 1.3) * 3.2
            sy = Y + 27 - ph * 28
            r = 2.2 + ph * 4.5
            p.setBrush(qc("#e4ebf3", alpha * (1 - ph) * min(1, ph * 5)))
            p.drawEllipse(QPointF(sx, sy), r, r)

    # --- столы ---
    def _desk_key(self, ti, kind):
        """От чего зависит рисунок стола: им подписан спрайт."""
        return ti, kind, self._look["desk"], self._look["pc"]

    def _wood(self, th):
        return props.DESK_WOOD.get(self._look["desk"], th["desk"])

    def _case(self, plain):
        """Цвет корпуса компьютера и рамки монитора."""
        return props.PC_CASE.get(self._look["pc"], plain)

    def _desk_sprite(self, ti, kind):
        th = THEMES[ti]
        col = T.TASK[kind]
        desk, neon, bezel = self._wood(th), self._look["desk"] == "desk_neon", self._case(INK_2)

        def draw(q):
            soft_shadow(q, QRectF(3, 7, 46, 27), 6, 7, 0.42)
            # кресло (видно спереди, бот садится на него)
            seat = mix(col, INK_2, 0.5)
            ellipse(q, 17, 42, 18, 6, shade(0.25))
            rrect(q, 15, 31, 22, 13, 6, vgrad(31, 44, lighten(seat, 0.15), seat))
            rrect(q, 14, 40, 24, 6, 3, vgrad(40, 46, seat, darken(seat, 0.2)))
            # столешница с торцом
            rrect(q, 3, 5, 46, 27, 5, vgrad(5, 32, darken(desk, 0.22), darken(desk, 0.32)))
            rrect(q, 3, 1, 46, 26, 5, vgrad(1, 27, lighten(desk, 0.14), desk))
            q.fillRect(QRectF(7, 28.6, 38, 1.8), qc(col))
            if neon:
                q.setBrush(Qt.NoBrush)
                for w, a in ((4, 0.3), (1.4, 1)):
                    q.setPen(pen(props.NEON, w, a))
                    q.drawRoundedRect(QRectF(3, 1, 46, 31), 5, 5)
            q.setPen(pen("#ffffff", 0.8, 0.55))
            q.drawLine(QPointF(7, 1.8), QPointF(45, 1.8))
            if th["name"] == "tech":
                q.fillRect(QRectF(5, 30.6, 42, 1), qc(th["accent"], 0.8))
            # тень монитора и подставка
            ellipse(q, 14, 3, 24, 6, shade(0.22))
            rrect(q, 24, -1, 4, 6, 1, vgrad(-1, 5, STEEL_LIGHT, STEEL))
            rrect(q, 19, 3.5, 14, 3.6, 1.6, vgrad(3.5, 7, STEEL_LIGHT, STEEL))
            # монитор (экран рисуется каждый кадр поверх)
            rrect(q, 10.5, -10, 31, 17, 3, vgrad(-10, 7, bezel, INK if bezel == INK_2 else darken(bezel, 0.12)),
                  None if bezel == INK_2 else pen(darken(bezel, 0.35), 0.6))
            # клавиатура и мышь
            rrect(q, 15, 12, 20, 7, 1.6, vgrad(12, 19, "#f6f7f9", PAPER_SHADE), pen(OUTLINE, 0.5))
            q.setPen(Qt.NoPen)
            q.setBrush(qc(STEEL_LIGHT))
            for i in range(6):
                for j in range(2):
                    q.drawRoundedRect(QRectF(16.5 + i * 3, 13.6 + j * 2.4, 2.2, 1.6), 0.4, 0.4)
            if kind != "design":
                ellipse(q, 38, 13, 4.6, 6.4, vgrad(13, 19.4, "#f6f7f9", PAPER_SHADE), pen(OUTLINE, 0.5))
            # предметы по типу задач
            if kind == "doc":
                for i, (dx, rot) in enumerate(((0, -6), (1.2, 4))):
                    q.save()
                    q.translate(8.5 + dx, 13)
                    q.rotate(rot)
                    rrect(q, -4, -5.5, 8, 11, 0.6, qc("#f6f7f9"), pen(OUTLINE, 0.5))
                    q.restore()
                q.setPen(pen(lighten(col, 0.1), 0.7))
                for i in range(3):
                    q.drawLine(QPointF(7, 10 + i * 2.2), QPointF(11.5, 10 + i * 2.2))
                q.setPen(pen(T.BAD, 1))
                q.drawLine(QPointF(4.5, 21.5), QPointF(10, 19.5))
            elif kind == "code":
                ellipse(q, 5, 10, 7.5, 7.5, vgrad(10, 17.5, "#f6f7f9", PAPER_SHADE), pen(OUTLINE, 0.5))
                ellipse(q, 6.4, 11.4, 4.7, 4.7, qc(COFFEE))
                q.setBrush(Qt.NoBrush)
                q.setPen(pen(OUTLINE, 1))
                q.drawArc(QRectF(10.5, 11.5, 4, 4), -90 * 16, 180 * 16)
                q.save()
                q.translate(39.5, -7)
                q.rotate(8)
                rrect(q, -3, -3, 6, 6, 0.6, qc(STICKY[0]))
                q.restore()
            elif kind == "design":
                rrect(q, 36, 9, 10, 13, 1.6, vgrad(9, 22, INK_2, INK))
                q.setPen(pen(lighten(col, 0.2), 0.9))
                path = QPainterPath(QPointF(38, 18))
                path.cubicTo(40, 12, 42, 20, 44, 13)
                q.setBrush(Qt.NoBrush)
                q.drawPath(path)
                for i, sw in enumerate((T.BAD, T.WARN, T.TASK["doc"])):
                    ellipse(q, 5 + i * 0.6, 8 + i * 4.4, 5, 5, qc(sw), pen("#ffffff", 0.6, 0.7))
            elif kind == "ai":
                rrect(q, 4, 5, 9, 18, 2, vgrad(5, 23, INK_2, INK))
                for i in range(4):
                    q.fillRect(QRectF(5.5, 7.5 + i * 3.6, 6, 1.4), qc("#4a5568"))
                ellipse(q, 33.5, 22, 4, 4, qc(lighten(col, 0.3)))
        return draw

    @staticmethod
    @functools.lru_cache(maxsize=512)
    def _code_line(seed, most=15):
        """Отступ и длина строчки «кода» на экране."""
        rnd = random.Random(seed)
        return rnd.choice((0, 0, 2, 4)), rnd.uniform(5, most)

    @staticmethod
    def _at_work(desk):
        user = desk.user
        return user is not None and user.cmd is not None and user.cmd.name == "work" and user.cmd.result is None

    def _desk(self, p, ti, desk, t):
        if self._at_work(desk):
            self._desk_now(p, ti, desk, t, True)
        else:
            self._frozen(p, ("desk", desk.x, desk.y), (self._desk_key(ti, desk.kind), desk.claimed_by is not None),
                         (cx(desk.x) - 6, cy(desk.y) - 13, CELL + 12, CELL + 20),
                         lambda q: self._desk_now(q, ti, desk, t, False))

    def _desk_now(self, p, ti, desk, t, working):
        X, Y = cx(desk.x), cy(desk.y)
        self._sprite(p, ("desk", *self._desk_key(ti, desk.kind)), (-6, -13, CELL + 12, CELL + 20), self._desk_sprite(ti, desk.kind),
                     X, Y)
        col = T.TASK[desk.kind]
        scr = QRectF(X + 12.5, Y - 8, 27, 13)
        p.setPen(NO_PEN)
        if working:
            # свечение экрана на столе и вокруг
            p.setBrush(halo(scr.center().x(), scr.center().y() + 4, 26, col, 0.38))
            p.drawEllipse(QPointF(scr.center().x(), scr.center().y() + 4), 26, 18)
            p.setBrush(vgrad(scr.top(), scr.bottom(), lighten(col, 0.25), darken(col, 0.05)))
            p.drawRoundedRect(scr, 1.6, 1.6)
            # строчки «кода» бегут вверх
            p.save()
            p.setClipRect(scr.adjusted(1, 1, -1, -4))
            off = (t * 6 + desk.x * 3) % 2.6
            seed = int(t * 6 / 2.6 + desk.x * 7)
            p.setBrush(qc("#ffffff", 0.85))
            for i in range(5):
                ly = scr.top() + 2 + i * 2.6 - off
                ind, lw = self._code_line((seed + i) * 131 + desk.y)
                p.drawRoundedRect(QRectF(scr.left() + 2.5 + ind, ly, min(lw, scr.width() - 6 - ind), 1.1), 0.5, 0.5)
            p.restore()
            c = desk.user.cmd
            pr = max(0.0, min(1.0, 1 - c.left / c.total)) if c.total else 0
            bar = QRectF(scr.left() + 2, scr.bottom() - 3, scr.width() - 4, 1.8)
            p.setBrush(qc(darken(col, 0.4), 0.7))
            p.drawRoundedRect(bar, 0.9, 0.9)
            p.setBrush(qc("#ffffff"))
            p.drawRoundedRect(QRectF(bar.left(), bar.top(), max(1.8, bar.width() * pr), bar.height()), 0.9, 0.9)
        else:
            p.setBrush(vgrad(scr.top(), scr.bottom(), mix(col, INK, 0.62), mix(col, INK, 0.78)))
            p.drawRoundedRect(scr, 1.6, 1.6)
            icons.draw(p, SCREEN_ICONS[desk.kind], scr.adjusted(0, 0.8, 0, -0.8), lighten(col, 0.35))
            if desk.claimed_by is not None:
                p.setPen(NO_PEN)
                p.setBrush(qc(T.WARN))
                p.drawEllipse(QPointF(scr.right() - 2.5, scr.top() + 2.5), 1.4, 1.4)
        # отражение на стекле
        p.setPen(NO_PEN)
        p.setBrush(qc("#ffffff", 0.10))
        p.drawPolygon(poly(scr.left(), scr.top(), scr.left() + 9, scr.top(), scr.left() + 4, scr.bottom(),
                           scr.left(), scr.bottom()))
        if desk.kind == "ai":
            # мигающие огоньки сервера
            for i in range(4):
                on = working and (int(t * 8) + i * 3) % 5 < 3 or (not working and i == 0)
                p.setBrush(qc(lighten(col, 0.3) if on else "#59647a", 1 if on else 0.8))
                p.drawEllipse(QPointF(X + 11, Y + 8.2 + i * 3.6), 0.8, 0.8)

    @staticmethod
    @functools.lru_cache(maxsize=64)
    def _wire_path(X, Y):
        path = QPainterPath(QPointF(X - 9, Y + 21))
        path.cubicTo(QPointF(X - 3, Y + 30), QPointF(X + 5, Y + 32), QPointF(X + 4.5, Y + 23))
        return path

    @staticmethod
    def _wire(p, X, Y):
        """Провод от стола к ПК."""
        p.setBrush(NO_BRUSH)
        p.setPen(pen(INK, 1.3))
        p.drawPath(OfficeRenderer._wire_path(X, Y))

    def _office_pc(self, p, desk, _t):
        """Обычный ПК справа от стола."""
        X, Y = cx(desk.x) + CELL - 4, cy(desk.y) - 5
        OfficeRenderer._wire(p, X, Y)
        rrect(p, X, Y, 9, 24, 1.8, qc(self._case("#dfe4ec")), pen(INK, 0.6))
        rrect(p, X + 1.8, Y + 3, 5.4, 1.8, 0.6, qc(INK_2))
        rrect(p, X + 1.8, Y + 6.5, 5.4, 1.4, 0.6, qc(T.TASK[desk.kind]))
        ellipse(p, X + 3.4, Y + 11, 2.2, 2.2, qc("#39c77f"))

    def _pc(self, p, desk, t):
        """ПК с RTX 5090 справа от стола: три цветных вентилятора."""
        X, Y = cx(desk.x) + CELL - 4, cy(desk.y) - 5
        OfficeRenderer._wire(p, X, Y)
        rrect(p, X, Y, 9, 24, 1.8, qc(self._case(INK_2)), pen(INK, 0.6))
        rrect(p, X + 1.2, Y + 1.2, 6.6, 21.6, 1.2, qc("#141927"))
        for i in range(3):
            c = QColor.fromHsvF((t * 0.25 + i * 0.13 + desk.x * 0.1) % 1, 0.75, 1.0)
            ellipse(p, X + 2.2, Y + 2.4 + i * 6.8, 4.6, 4.6, Qt.NoBrush, pen(c.name(), 1.1))

    # --- боты ---
    @staticmethod
    def _bot_pos(b, frac):
        c = b.cmd
        if c is not None and c.result is None:
            if c.name == "move" and c.data:
                fx, fy, tx, ty = c.data
                p = min(1.0, max(0.0, (c.total - c.left + frac) / c.total))
                return fx + (tx - fx) * p, fy + (ty - fy) * p, (tx - fx, ty - fy), p
            if c.name in LOOKS_AT:
                return float(b.x), float(b.y), LOOKS_AT[c.name], None
        return float(b.x), float(b.y), (0, 0), None

    def _bot_body(self, color, error, back, num):
        def draw(q):
            edge = T.BAD if error else darken(color, 0.38)
            # колёса
            for x0 in (-12.5, 4.5):
                rrect(q, x0, -10, 8, 10, 3.6, vgrad(-10, 0, lighten(WHEEL, 0.15), darken(WHEEL, 0.2)))
                rrect(q, x0 + 1.6, -8.5, 1.6, 6, 0.8, qc("#ffffff", 0.18))
            # руки
            arm = darken(color, 0.06)
            for x0 in (-20.5, 14.5):
                rrect(q, x0, -29, 6, 13, 3, lgrad(x0, 0, x0 + 6, 0, lighten(arm, 0.2), darken(arm, 0.12)),
                      pen(darken(color, 0.35), 0.7))
            # антенна (лампочка рисуется каждый кадр)
            q.setPen(pen(STEEL, 1.6))
            q.drawLine(QPointF(0, -42), QPointF(0, -49))
            ellipse(q, -3.2, -44, 6.4, 3.2, qc(darken(color, 0.15)))
            # корпус
            body = QRectF(-15.5, -43, 31, 36)
            rrect(q, body.x() - 1.1, body.y() - 1.1, body.width() + 2.2, body.height() + 2.2, 14.1, qc(edge))
            rrect(q, body.x(), body.y(), body.width(), body.height(), 13,
                  lgrad(body.left(), body.top(), body.right() * 0.6, body.bottom(), "#f6f8fa", "#e3e8ee", "#bfc8d4"))
            clip = QPainterPath()
            clip.addRoundedRect(body, 13, 13)
            q.save()
            q.setClipPath(clip)
            helm = -24 if back else -31
            q.fillRect(QRectF(body.left(), body.top(), body.width(), helm - body.top()),
                       lgrad(body.left(), body.top(), body.right(), helm, lighten(color, 0.3), color,
                             darken(color, 0.1)))
            q.fillRect(QRectF(body.left(), helm - 0.6, body.width(), 1.2), qc(darken(color, 0.2)))
            # затенение снизу и справа (свет сверху-слева)
            q.fillRect(QRectF(body.left(), body.bottom() - 7, body.width(), 7),
                       vgrad(body.bottom() - 7, body.bottom(), shade(0), shade(0.14)))
            q.restore()
            # блик
            q.setPen(Qt.NoPen)
            q.setBrush(qc("#ffffff", 0.55))
            q.drawRoundedRect(QRectF(-10, -41.4, 10, 2.4), 1.2, 1.2)
            if back:
                # спина: панель с решёткой
                rrect(q, -9, -21, 18, 10, 3.5, vgrad(-21, -11, "#d5dbe3", "#c1c9d4"), pen("#aab3c0", 0.6))
                q.setPen(pen("#9aa4b3", 1))
                for i in range(3):
                    q.drawLine(QPointF(-5, -18.5 + i * 2.6), QPointF(5, -18.5 + i * 2.6))
            else:
                # визор (глаза рисуются каждый кадр)
                rrect(q, -11.5, -37, 23, 14, 5.5, vgrad(-37, -23, "#323b4b", "#1a202a"))
                q.setPen(pen("#ffffff", 0.8, 0.18))
                q.setBrush(Qt.NoBrush)
                q.drawArc(QRectF(-10, -36, 14, 10), 100 * 16, 70 * 16)
                # нагрудная плашка с номером
                rrect(q, -6.5, -20.5, 13, 9, 3, vgrad(-20.5, -11.5, lighten(color, 0.1), darken(color, 0.08)))
                q.setFont(font(7, QFont.Bold))
                q.setPen(qc(darken(color, 0.62)))
                q.drawText(QRectF(-6.5, -20.5, 13, 9), Qt.AlignCenter, str(num))
        return draw

    def _hat(self, p, top, face, back, t):
        """Шапка на боте; top — высота макушки."""
        look = self._look["bot"]
        if look == C.PLAIN["bot"]:
            return
        self._sprite(p, ("hat", look, face, back), props.HAT_BOX, props.hat(look, face, back), 0, top)
        if look == "bot_propeller":
            p.save()
            p.translate(0, top)
            props.propeller(p, t)
            p.restore()

    def _bot_shadow(self, q):
        soft_shadow(q, QRectF(-14, -5, 28, 8), 0, 4, 0.45, ellipse_=True)

    def _bot(self, p, world, b, bx, by, dirv, prog, t):
        c = b.cmd
        active = c is not None and c.result is None
        working = active and c.name == "work"
        drinking = active and c.name == "drink"
        tired = b.energy <= 0
        X = cx(bx) + CELL / 2
        Y = cy(by) + CELL - 5 + (WORK_DY if working else 0)
        if prog is not None:
            bob = -abs(math.sin(prog * math.pi * 2)) * 2.6
        elif working:
            bob = math.sin(t * 14 + b.id) * 0.45
        elif tired:
            bob = 0.0
        else:
            bob = math.sin(t * 2.2 + b.id * 1.7) * 0.7
        back = tuple(dirv) == (0, -1)
        color = bot_color(b.color)

        self._sprite(p, ("bshadow",), (-22, -12, 44, 22), self._bot_shadow, X, Y)
        # ошибка: красное пульсирующее свечение
        if b.error:
            a = 0.25 + 0.2 * math.sin(t * 6)
            p.setPen(NO_PEN)
            p.setBrush(rgrad(X, Y - 24, 32, qc(T.BAD, a), qc(T.BAD, 0)))
            p.drawEllipse(QPointF(X, Y - 24), 32, 32)

        tilt = dirv[0] * 5 if prog is not None else 0
        p.save()
        p.translate(X, Y + bob)
        if tilt:
            p.rotate(tilt * math.sin(prog * math.pi))
        self._sprite(p, ("bot", color, bool(b.error), back, b.id), (-24, -48, 48, 52),
                     self._bot_body(color, b.error, back, b.id), 0, 0)
        self._hat(p, -43, 0, back, t)
        # лампочка на антенне
        if b.error:
            light = T.BAD
        elif working:
            light = LIGHT_WORK
        elif drinking:
            light = LIGHT_DRINK
        else:
            light = LIGHT_IDLE
        pulse = 0.5 + 0.5 * math.sin(t * (5 if working else 2.4) + b.id)
        if tired:
            pulse = 0.1
            light = EYE_TIRED
        p.setPen(NO_PEN)
        p.setBrush(rgrad(0, -51, 8, qc(light, 0.25 + 0.35 * pulse), qc(light, 0)))
        p.drawEllipse(QPointF(0, -51), 8, 8)
        bulb, edge = _bulb(light)
        p.setBrush(bulb)
        p.setPen(edge)
        p.drawEllipse(QPointF(0, -51), 3, 3)
        if not back:
            self._eyes(p, b, dirv, t, tired)
        p.restore()

        Yb = Y + bob
        # задача в руках
        if b.task is not None:
            fx, fy = X + 9, Yb - 25
            self._folder(p, b.task.kind, fx, fy, big=True)
            if b.task.done:
                p.setPen(pen("#ffffff", 1.2))
                p.setBrush(qc(T.GOOD))
                p.drawEllipse(QPointF(fx + 12, fy), 4.4, 4.4)
                p.setPen(pen("#ffffff", 1.4))
                p.setBrush(NO_BRUSH)
                path = QPainterPath(QPointF(fx + 10, fy + 0.2))
                path.lineTo(fx + 11.6, fy + 1.8)
                path.lineTo(fx + 14.2, fy - 1.4)
                p.drawPath(path)
        if drinking:
            mx, my = X + 15, Yb - 22
            rrect(p, mx - 3.5, my - 3, 7, 7.5, 1.6, vgrad(my - 3, my + 4.5, "#f6f7f9", PAPER_SHADE),
                  pen(OUTLINE, 0.5))
            ellipse(p, mx - 2.8, my - 3.4, 5.6, 2, qc(COFFEE))
            for i in range(2):
                ph = (t * 0.9 + i * 0.5) % 1
                p.setPen(NO_PEN)
                p.setBrush(qc("#e4ebf3", 0.7 * (1 - ph)))
                p.drawEllipse(QPointF(mx + math.sin(ph * 6 + i) * 1.5, my - 5 - ph * 10), 1.4 + ph * 2, 1.4 + ph * 2)
        # энергия
        mxe = world.max_energy
        e = max(0.0, min(1.0, b.energy / mxe)) if mxe else 0
        col = T.GOOD if e > 0.5 else (LIGHT_DRINK if e > 0.2 else T.BAD)
        bar = QRectF(X - 12, Y + 3, 24, 3.6)
        p.setPen(NO_PEN)
        p.setBrush(shade(0.35))
        p.drawRoundedRect(bar.adjusted(-0.8, -0.8, 0.8, 0.8), 2.6, 2.6)
        if e > 0:
            p.setBrush(vgrad(bar.top(), bar.bottom(), lighten(col, 0.25), col))
            p.drawRoundedRect(QRectF(bar.left(), bar.top(), max(3.6, bar.width() * e), bar.height()), 1.8, 1.8)
        if tired:
            p.setFont(font(10, BOLD))
            for i, s in enumerate(("z", "Z")):
                ph = (t * 0.5 + i * 0.5) % 1
                a = math.sin(ph * math.pi)
                p.setPen(qc("#dfe8ff", a))
                p.save()
                p.translate(X - 14 - ph * 5, Y - 44 - ph * 14)
                p.scale(0.8 + i * 0.25, 0.8 + i * 0.25)
                p.drawText(QRectF(-6, -6, 12, 12), CENTER, s)
                p.restore()
        if working and int(t * 1.5) % 3 != 2:
            # облачко «печатает…»
            bx_, by_ = X + 17, Yb - 46
            rrect(p, bx_ - 9, by_ - 5, 18, 10, 5, qc(PILL_BG), pen(PILL_BORDER, 0.7))
            for k in range(3):
                a = 0.4 + 0.6 * max(0.0, math.sin(t * 8 - k * 0.9))
                p.setPen(NO_PEN)
                p.setBrush(qc(LABEL_INK, a))
                p.drawEllipse(QPointF(bx_ - 4.5 + k * 4.5, by_), 1.3, 1.3)
        if b.error:
            bx_, by_ = X + 14, Yb - 44
            p.setPen(pen("#ffffff", 1.2))
            p.setBrush(qc(T.BAD))
            p.drawEllipse(QPointF(bx_, by_), 6, 6)
            p.setFont(font(9, QFont.Black))
            p.setPen(qc("#ffffff"))
            p.drawText(QRectF(bx_ - 6, by_ - 6.5, 12, 12), CENTER, "!")

    def _eyes(self, p, b, dirv, t, tired):
        if b.error:
            eye = EYE_ERR
        elif tired:
            eye = EYE_TIRED
        else:
            eye = EYE
        if dirv != (0, 0):
            lx, ly = dirv[0] * 2.4, dirv[1] * 1.6
        else:
            lx = math.sin(t * 0.45 + b.id * 2.1) * 1.4
            lx = max(-1.2, min(1.2, lx * 1.6))
            ly = 0.0
        blink = (t + b.id * 0.83) % 4.3 < 0.13
        p.setPen(NO_PEN)
        for ex in (-5.2, 5.2):
            x, y = ex + lx, -30 + ly
            if blink or tired:
                p.setBrush(qc(eye))
                h = 1.2 if blink else 2.2
                p.drawRoundedRect(QRectF(x - 2.2, y + (0.5 if blink else 0.8), 4.4, h), 0.6, 0.6)
                continue
            if b.error:
                p.setPen(pen(eye, 1.3))
                p.drawLine(QPointF(x - 1.8, y - 1.8), QPointF(x + 1.8, y + 1.8))
                p.drawLine(QPointF(x - 1.8, y + 1.8), QPointF(x + 1.8, y - 1.8))
                p.setPen(NO_PEN)
                continue
            p.setBrush(halo(x, y, 5, eye, 0.45))
            p.drawEllipse(QPointF(x, y), 5, 5)
            p.setBrush(qc(eye))
            p.drawRoundedRect(QRectF(x - 2, y - 3.2, 4, 6.4), 2, 2)
            p.setBrush(qc("#ffffff", 0.95))
            p.drawEllipse(QPointF(x - 0.7, y - 1.7), 0.8, 0.8)

    # --- облачка, монеты, баннер ---
    def _bubble(self, p, bot, bx, by):
        text = bot.speech
        f = font(11)
        tw = text_w(f, text)
        w, h = tw + 20, 22

        def draw(q):
            path = QPainterPath()
            path.addRoundedRect(QRectF(0, 0, w, h), 10, 10)
            tail = QPainterPath(QPointF(w / 2 - 6, h - 1))
            tail.lineTo(w / 2, h + 6)
            tail.lineTo(w / 2 + 6, h - 1)
            tail.closeSubpath()
            path = path.united(tail)
            soft_shadow(q, QRectF(0, 2, w, h), 10, 4, 0.30)
            q.setPen(pen(PILL_BORDER, 1))
            q.setBrush(vgrad(0, h, "#f7f9fb", "#e6ebf1"))
            q.drawPath(path)
            q.setFont(f)
            q.setPen(qc(LABEL_INK))
            q.drawText(QRectF(0, 0, w, h), Qt.AlignCenter, text)

        x = cx(bx) + CELL / 2 - w / 2
        x = max(2, min(WORLD_W - w - 2, x))
        y = cy(by) + CELL - 5 - 58 - h - 6
        self._sprite(p, ("bubble", text), (-4, -3, w + 8, h + 14), draw, x, y)

    def _floaters(self, p, world, tick):
        for f in world.floaters:
            age = tick - f["born"]
            k = age / 40
            if k >= 1 or age < 0:
                continue
            X = cx(f["x"]) + CELL / 2
            Y = cy(f["y"])
            if age < 22:
                rnd = random.Random(f["born"])
                for _ in range(7):
                    ang = rnd.uniform(-math.pi * 0.92, -math.pi * 0.08)
                    sp = rnd.uniform(1.0, 2.0)
                    px_ = X + math.cos(ang) * sp * age * 1.3
                    py_ = Y + 22 + math.sin(ang) * sp * age * 1.7 + 0.11 * age * age
                    a = 1 - max(0, age - 14) / 8
                    p.setOpacity(a)
                    self._coin(p, px_, py_, age + rnd.random() * 6)
                p.setOpacity(1)
            alpha = 1 - max(0.0, k - 0.6) / 0.4
            col = FLOATER_COLORS.get(f["color"].lower(), LABEL_INK)
            rise = 1 - (1 - min(1.0, age / 20)) ** 2
            p.setOpacity(alpha * min(1.0, age / 3 + 0.2))
            self._pill(p, min(X + 6, OX + FLOOR_W - 2), Y - 14 - rise * 22, f["text"], col, px=12, align="r")
            p.setOpacity(1)

    def _coin(self, p, x, y, spin):
        w = abs(math.cos(spin * 0.35))
        p.setPen(pen(darken(T.GOLD, 0.3), 0.6))
        p.setBrush(lgrad(x - 4, y - 4, x + 4, y + 4, "#fff1b0", T.GOLD, darken(T.GOLD, 0.15)))
        p.drawEllipse(QPointF(x, y), max(0.8, 4 * w), 4)

    def _banner(self, p, world, tick):
        bn = world.banner
        if not bn or bn[1] <= world.tick:
            self._banner_seen = None
            return
        if self._banner_seen is None or self._banner_seen[0] != bn:
            self._banner_seen = (bn, tick)
        age = tick - self._banner_seen[1]
        left = bn[1] - tick
        a_in = min(1.0, age / 8)
        a_out = min(1.0, left / 12)
        ease = 1 - (1 - a_in) ** 3
        text = bn[0]
        f = font(18)
        tw = text_w(f, text)
        w, h = tw + 84, 54

        def draw(q):
            soft_shadow(q, QRectF(0, 6, w, h), 16, 16, 0.55)
            rrect(q, 0, 0, w, h, 16, vgrad(0, h, T.SURFACE_2, T.SURFACE), pen(T.BORDER, 1))
            q.setPen(pen("#ffffff", 1, 0.12))
            q.setBrush(Qt.NoBrush)
            q.drawRoundedRect(QRectF(1, 1, w - 2, h - 2), 15, 15)
            c = QPointF(30, h / 2)
            q.setPen(Qt.NoPen)
            q.setBrush(rgrad(c.x(), c.y(), 24, qc(T.GOLD, 0.35), qc(T.GOLD, 0)))
            q.drawEllipse(c, 24, 24)
            q.setBrush(rgrad(c.x() - 4, c.y() - 5, 20, qc("#fff1b0"), qc(T.GOLD)))
            q.setPen(pen(darken(T.GOLD, 0.25), 1))
            q.drawEllipse(c, 15, 15)
            pts = []
            for i in range(10):
                ang = -math.pi / 2 + i * math.pi / 5
                r = 8.5 if i % 2 == 0 else 3.8
                pts += [c.x() + r * math.cos(ang), c.y() + 0.6 + r * math.sin(ang)]
            q.setPen(Qt.NoPen)
            q.setBrush(qc("#ffffff"))
            q.drawPolygon(poly(*pts))
            q.setFont(f)
            q.setPen(qc(T.TEXT))
            q.drawText(QRectF(56, 0, w - 64, h), Qt.AlignVCenter | Qt.AlignLeft, text)

        x = (WORLD_W - w) / 2
        y = OY + 26 - (1 - ease) * 26
        p.setOpacity(min(ease, a_out))
        self._sprite(p, ("banner", text), (-20, -12, w + 40, h + 40), draw, x, y)
        p.setOpacity(1)
