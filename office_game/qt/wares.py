"""Вкладки магазина «Кастомизация» и «Декор»: карточки с картинкой, ценой и кнопкой.

Как и дерево улучшений (shop.py), карточки рисует один виджет, а таймер идёт, только пока что-то движется."""

import math
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import QFrame, QScrollArea, QWidget

from .. import config as C
from ..i18n import data, tr
from . import icons, sky
from . import style as S
from . import theme as T
from .office import bot_color

PAD, GAP = 18, 14
CARD_MIN, CARD_MAX = 148, 200
PIC_H, HEAD_H = 92, 38
FRAME_MS, EASE, LIFT = 16, 16.0, 3
BOUGHT_S, SHAKE_S, NOTICE_MS = 0.55, 0.4, 1800
GROUPS = data({"desk": "Столы", "pc": "Компьютеры", "bot": "Роботы", "sky": "Фон вокруг офиса"})


# ------------------------------------------------------------------ картинки
def _poly(p, *pts):
    p.drawPolygon(QPolygonF([QPointF(x, y) for x, y in pts]))


def _round(p, x, y, w, h, r, color):
    p.setBrush(QColor(color))
    p.drawRoundedRect(QRectF(x, y, w, h), r, r)


def _dot(p, x, y, r, color, ry=None):
    p.setBrush(QColor(color))
    p.drawEllipse(QPointF(x, y), r, ry or r)


DESK = {"desk_plain": ("#e2b276", "#b98a5e"), "desk_walnut": ("#7a4a30", "#54301f"), "desk_white": ("#ffffff", "#ccd5e4"),
        "desk_black": ("#4b5371", "#30374e"), "desk_neon": ("#4a3a86", "#32265f")}
PC = {"pc_plain": ("#aeb8ca", "#8792a8"), "pc_white": ("#ffffff", "#cdd6e6"), "pc_pink": ("#ff9cc4", "#e06a9d"),
      "pc_retro": ("#e3d6b4", "#b8a981"), "pc_gold": ("#ffd45e", "#cf962a")}


def _desk(p, key):
    """Картинки рисуются в квадрате 100 × 80, пол на высоте 74."""
    top, side = DESK[key]
    _round(p, 34, 14, 32, 22, 3, "#2c3448")
    _round(p, 36.5, 16.5, 27, 17, 1.5, T.TASK["doc"])
    _round(p, 47, 36, 6, 7, 0, "#8d97ab")
    _round(p, 16, 50, 7, 24, 1.5, side)
    _round(p, 62, 50, 22, 24, 2, side)
    for y in (54, 64):
        _round(p, 65, y, 16, 7, 1.5, top)
    _round(p, 10, 42, 80, 9, 3, top)
    if key == "desk_neon":
        _round(p, 10, 49, 80, 2.6, 1.3, "#ff4fd8")
        _round(p, 16, 72, 68, 2, 1, "#38e8ff")


def _pc(p, key):
    face, side = PC[key]
    if key == "pc_retro":                               # всё в одном корпусе, экран выпуклый
        _round(p, 26, 12, 48, 42, 6, face)
        _round(p, 32, 18, 36, 28, 7, "#26352c")
        for i, w in enumerate((20, 12, 16)):
            _round(p, 37, 24 + i * 6, w, 2.6, 1.3, "#7dff9b")
        _round(p, 22, 56, 56, 16, 3, side)
        _round(p, 54, 61, 18, 3, 1, "#5d553f")
        return
    _round(p, 34, 8, 34, 66, 4, side)
    _round(p, 34, 8, 27, 66, 4, face)
    for y in (24, 42):
        _dot(p, 47.5, y, 8, side)
        _dot(p, 47.5, y, 5.4, "#1d2438")
        _dot(p, 47.5, y, 2, "#6fe3ff" if key != "pc_pink" else "#fff0f7")
    _dot(p, 47.5, 62, 3, "#7dff9b")


def _bot(p, key, color="#f2c14e"):
    _round(p, 36, 60, 28, 18, 8, "#f7f9fd")
    _round(p, 42, 65, 16, 9, 3, color)
    _dot(p, 24, 46, 5, S.mix(color, "#000000", 0.2))
    _dot(p, 76, 46, 5, S.mix(color, "#000000", 0.2))
    _round(p, 25, 26, 50, 38, 16, color)
    _round(p, 31, 34, 38, 23, 10, "#141b2e")
    for x in (42, 58):
        _dot(p, x, 44, 3, "#7deaff", 4.4)
    if key == "bot_plain":
        _round(p, 48.8, 14, 2.4, 13, 1, "#2f3a52")
        _dot(p, 50, 13, 4, T.GOOD)
    elif key == "bot_cap":
        path = QPainterPath(QPointF(29, 31))
        path.cubicTo(29, 6, 71, 6, 71, 31)
        path.closeSubpath()
        p.setBrush(QColor("#e5525c"))
        p.drawPath(path)
        _round(p, 60, 27, 28, 5.5, 2.7, "#b8353f")
        _dot(p, 50, 12.5, 2.4, "#ffffff")
    elif key == "bot_phones":
        p.setPen(QPen(QColor("#39425f"), 5))
        p.setBrush(Qt.NoBrush)
        p.drawArc(QRectF(22, 17, 56, 56), 15 * 16, 150 * 16)
        p.setPen(Qt.NoPen)
        for x in (17, 73):
            _round(p, x, 35, 10, 21, 5, "#ff6b9d")
    elif key == "bot_propeller":
        path = QPainterPath(QPointF(32, 30))
        path.cubicTo(32, 12, 68, 12, 68, 30)
        path.closeSubpath()
        p.setBrush(QColor("#4f8fe0"))
        p.drawPath(path)
        _poly(p, (45, 17), (55, 17), (58, 30), (42, 30))
        _round(p, 48.8, 7, 2.4, 11, 1, "#39425f")
        _dot(p, 38, 7, 11, "#ffd34e", 2.8)
        _dot(p, 62, 7, 11, "#ff6b6b", 2.8)
    elif key == "bot_wizard":
        p.setBrush(QColor("#5b3f92"))
        _poly(p, (33, 28), (67, 28), (56, 2))
        _dot(p, 50, 28.5, 27, "#7a4fc4", 4)
        for x, y in ((48, 20), (57, 13), (56, 23)):
            _dot(p, x, y, 1.8, "#ffd34e")
    elif key == "bot_crown":
        p.setBrush(QColor("#f5b93a"))
        _poly(p, (31, 30), (28, 9), (40, 19), (50, 5), (60, 19), (72, 9), (69, 30))
        for x, c in ((38, "#ff6b6b"), (50, "#6fc3ff"), (62, "#7dff9b")):
            _dot(p, x, 25, 2.4, c)


def _flower(p):
    p.setPen(QPen(QColor("#46a35a"), 3))
    p.drawLine(QPointF(50, 54), QPointF(50, 28))
    p.setPen(Qt.NoPen)
    _dot(p, 42, 44, 8, "#58b65a", 4)
    _dot(p, 58, 40, 8, "#74cc5c", 4)
    for i in range(6):
        a = i * math.tau / 6
        _dot(p, 50 + math.cos(a) * 9, 20 + math.sin(a) * 9, 6, "#ff7aa2")
    _dot(p, 50, 20, 5.5, "#ffd34e")
    _pot(p)


def _pot(p):
    p.setBrush(QColor("#d9744f"))
    _poly(p, (36, 56), (64, 56), (60, 75), (40, 75))
    _round(p, 33, 51, 34, 7, 2, "#ee8f68")


def _cactus(p):
    _round(p, 42, 14, 16, 42, 8, "#46a35a")
    for x, y in ((29, 24), (62, 18)):
        _round(p, x, y, 9, 20, 4.5, "#58b65a")
    _round(p, 32, 37, 14, 7, 3.5, "#58b65a")
    _round(p, 54, 31, 14, 7, 3.5, "#58b65a")
    for x, y in ((47, 22), (53, 30), (47, 38), (53, 46)):
        _dot(p, x, y, 1.1, "#eaffdc")
    _dot(p, 50, 13, 4.5, "#ff8ab8")
    _pot(p)


def _ball(p):
    _dot(p, 50, 50, 24, "#ff6b6b")
    p.save()
    clip = QPainterPath()
    clip.addEllipse(QPointF(50, 50), 24, 24)
    p.setClipPath(clip)
    _dot(p, 24, 46, 24, "#ffffff")
    _dot(p, 80, 58, 22, "#4f8fe0")
    p.restore()
    _dot(p, 43, 38, 4, "#ffffff")


def _lamp(p):
    g = QLinearGradient(0, 30, 0, 74)
    g.setColorAt(0, S.qc("#ffe9a8", 120))
    g.setColorAt(1, S.qc("#ffe9a8", 0))
    p.setBrush(g)
    _poly(p, (36, 30), (64, 30), (82, 74), (18, 74))
    _round(p, 48.5, 28, 3, 44, 1, "#8d97ab")
    _dot(p, 50, 73, 13, "#5d6780", 3)
    p.setBrush(QColor("#ffd166"))
    _poly(p, (40, 6), (60, 6), (68, 30), (32, 30))


def _gnome(p):
    _round(p, 34, 44, 32, 30, 11, "#4f8fe0")
    _round(p, 34, 58, 32, 5, 0, "#39425f")
    _dot(p, 50, 38, 11, "#f3c6a5")
    p.setBrush(QColor("#ffffff"))
    _poly(p, (38, 40), (62, 40), (50, 62))
    p.setBrush(QColor("#e5525c"))
    _poly(p, (36, 33), (64, 33), (52, 4))
    for x in (46, 54):
        _dot(p, x, 37, 1.6, "#2f3a52")
    _dot(p, 50, 41, 2.8, "#e79a80")


def _gramophone(p):
    _round(p, 26, 56, 46, 18, 3, "#8a5a38")
    _dot(p, 49, 55, 20, "#20263a", 5)
    _dot(p, 49, 55, 6, "#ff6b6b", 1.8)
    p.setPen(QPen(QColor("#cf962a"), 4))
    p.drawLine(QPointF(66, 54), QPointF(64, 36))
    p.setPen(Qt.NoPen)
    p.setBrush(QColor("#f5b93a"))
    _poly(p, (67, 40), (60, 32), (24, 6), (62, 4))
    p.setBrush(QColor("#cf962a"))
    _poly(p, (24, 6), (62, 4), (46, 14))


def _aquarium(p):
    _round(p, 20, 60, 60, 14, 2, "#8a5a38")
    _round(p, 18, 14, 64, 47, 5, "#bfeaff")
    _round(p, 20, 21, 60, 38, 4, "#3fa7d6")
    _round(p, 20, 53, 60, 6, 2, "#f3d9a0")
    for x, y, c, s in ((40, 34, "#ff9a3c", 1), (61, 42, "#ffd34e", -1)):
        _dot(p, x, y, 7, c, 4.4)
        p.setBrush(QColor(c))
        _poly(p, (x - 5 * s, y), (x - 13 * s, y - 5), (x - 13 * s, y + 5))
        _dot(p, x + 3.4 * s, y - 1, 1.1, "#20263a")
    _round(p, 70, 36, 3, 18, 1.5, "#46a35a")
    for x, y, r in ((50, 28, 1.7), (52, 24, 1.2)):
        _dot(p, x, y, r, "#ffffff")


def _arcade(p):
    p.setBrush(QColor("#7a4fc4"))
    _poly(p, (32, 6), (66, 6), (66, 74), (30, 74), (30, 52), (36, 44))
    _round(p, 35, 9, 28, 8, 2, "#ffd34e")
    _round(p, 38, 20, 24, 19, 2, "#141b2e")
    for x, y, c in ((43, 26, "#7dff9b"), (50, 32, "#ff6b9d"), (56, 26, "#6fe3ff")):
        _round(p, x, y, 4, 4, 1, c)
    p.setBrush(QColor("#39425f"))
    _poly(p, (36, 44), (66, 44), (66, 52), (28, 52))
    _dot(p, 41, 45, 2.6, "#ff6b6b")
    _dot(p, 54, 48, 2, "#7dff9b")
    _dot(p, 60, 48, 2, "#ffd34e")


def _statue(p):
    _round(p, 28, 64, 44, 12, 2, "#fffaf0")
    p.save()
    p.translate(14, 0)
    p.scale(0.72, 0.8)
    _round(p, 36, 60, 28, 20, 8, "#ffdf85")
    _round(p, 25, 22, 50, 38, 16, "#f5b93a")
    _round(p, 31, 30, 38, 23, 10, "#a8741c")
    for x in (42, 58):
        _dot(p, x, 40, 3, "#fff3c4", 4.4)
    _round(p, 48.8, 9, 2.4, 14, 1, "#cf962a")
    _dot(p, 50, 8, 4, "#fff3c4")
    p.restore()


_DECOR = {"flower": _flower, "cactus": _cactus, "ball": _ball, "lamp": _lamp, "gnome": _gnome, "gramophone": _gramophone,
          "aquarium": _aquarium, "arcade": _arcade, "statue": _statue}


def picture(p, key, rect, color="#f2c14e"):
    """Картинка товара в прямоугольнике rect."""
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    if key.startswith("sky_"):
        p.setClipPath(S.rounded(rect, T.RADIUS_M), Qt.IntersectClip)
        p.translate(rect.topLeft())
        if key == C.PLAIN["sky"]:
            g = QLinearGradient(0, 0, 0, rect.height())
            for at, c in ((0, T.VOID_TOP), (0.5, T.CANVAS), (1, T.VOID_BOTTOM)):
                g.setColorAt(at, QColor(c))
            p.fillRect(QRectF(0, 0, rect.width(), rect.height()), g)
        else:
            sky.paint(p, key, rect.width(), rect.height(), 0.22)
        p.restore()
        return
    k = min(rect.width() / 100, rect.height() / 80)
    p.translate(rect.center().x() - 50 * k, rect.center().y() - 40 * k)
    p.scale(k, k)
    p.setBrush(S.qc(T.SHADOW, 70))
    p.drawEllipse(QPointF(50, 75), 32, 4)
    if key in DESK:
        _desk(p, key)
    elif key in PC:
        _pc(p, key)
    elif key in _DECOR:
        _DECOR[key](p)
    else:
        _bot(p, key, color)
    p.restore()


# ------------------------------------------------------------------ карточки
class Act:
    """Кнопка на карточке: что сделать, надпись и вид: main, soft (уже куплено), poor (мало денег) или on (выбрано)."""

    def __init__(self, name, text, look, frac=0.0):
        self.name, self.text, self.look, self.frac = name, text, look, frac

    def sig(self):
        return self.name, self.text, self.look, round(self.frac, 2)


class Wares(QWidget):
    """Карточки товаров. acted(действие, ключ): нажали кнопку, которую можно нажать; refused(ключ): нельзя."""

    acted = Signal(str, str)
    refused = Signal(str)

    CARD_H = 0

    def __init__(self, world, area):
        super().__init__()
        self.world, self.area = world, area
        self.anim_on = lambda: True
        self.pos, self.heads = {}, []           # ключ -> (x, y, w, h); [(y, заголовок, пояснение)]
        self.acts = {}                          # ключ -> [Act]
        self.hover = self.pressed = None        # (ключ, номер кнопки)
        self.keyboard = False
        self.notice = None
        self._lift, self._fx, self._pics = {}, [], {}
        self._sig, self._width, self._then = None, 0, 0.0
        self._timer = QTimer(self)
        self._timer.setTimerType(Qt.PreciseTimer)
        self._timer.setInterval(FRAME_MS)
        self._timer.timeout.connect(self._tick)
        self._notice_timer = QTimer(self)
        self._notice_timer.setSingleShot(True)
        self._notice_timer.timeout.connect(self._end_notice)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.f_head, self.f_title, self.f_small, self.f_pill = S.semi(11.5), S.semi(9.5), S.font(8.5), S.semi(9)

    # --- что показывать: задают вкладки ---
    def sections(self):
        """[(заголовок, пояснение, [товары])]"""
        raise NotImplementedError

    def actions(self, item):
        raise NotImplementedError

    def note(self, item):
        return ""

    def color(self):
        return bot_color(self.world.bots[0].color)

    # --- данные ---
    def set_world(self, world):
        self.world, self._sig = world, None
        self._fx.clear()
        self.refresh()

    def set_width(self, width):
        if width != self._width and width > 50:
            self._width, self._sig = width, None
            self.refresh()

    def refresh(self):
        w = self.world
        with w.lock:
            sections = self.sections()
            acts = {v["key"]: self.actions(v) for _, _, items in sections for v in items}
            sig = (self._width, self.color(), [(h, n, [(v["title"], self.note(v)) for v in items]) for h, n, items in sections],
                   {k: [a.sig() for a in v] for k, v in acts.items()})
        if sig == self._sig:
            return
        self._sig, self.acts, self._items = sig, acts, {v["key"]: v for _, _, items in sections for v in items}
        self._place(sections)
        self.update()

    def _place(self, sections):
        inner = self._width - 2 * PAD
        n = max(1, int((inner + GAP) // (CARD_MIN + GAP)))
        cw = min(CARD_MAX, int((inner - (n - 1) * GAP) / n))
        self.pos, self.heads, y = {}, [], PAD
        for head, text, items in sections:
            self.heads.append((y, head, text))
            y += HEAD_H
            for i, v in enumerate(items):
                self.pos[v["key"]] = (PAD + i % n * (cw + GAP), y + i // n * (self.CARD_H + GAP), cw, self.CARD_H)
            y += math.ceil(len(items) / n) * (self.CARD_H + GAP) + 10
        size = max(50, self._width), y
        if (self.width(), self.height()) != size:
            self.setFixedSize(*size)

    # --- нажатия ---
    def act(self, key, i=0):
        """Нажать i-ю кнопку карточки. True, если действие ушло."""
        self.refresh()
        a = self.acts[key][i]
        if a.look == "on":
            return False
        if a.look == "poor":
            self.notice = key, i
            self._notice_timer.start(NOTICE_MS)
            self._play("shake", key, SHAKE_S)
            self.update()
            self.refused.emit(key)
            return False
        self._end_notice()
        self._play("bought", key, BOUGHT_S)
        self.acted.emit(a.name, key)
        self.refresh()
        return True

    def _end_notice(self):
        self._notice_timer.stop()
        self.notice = None
        self.update()

    # --- анимация ---
    def _animated(self):
        return self.anim_on() and self.isVisible()

    def _play(self, kind, key, seconds):
        if self._animated():
            self._fx.append((kind, key, time.perf_counter(), seconds))
            self._wake()

    def _fx_of(self, kind, key):
        for k, what, start, seconds in reversed(self._fx):
            if (k, what) == (kind, key):
                t = (time.perf_counter() - start) / seconds
                return t if t < 1 else None
        return None

    def _wake(self):
        if not self._timer.isActive():
            self._then = time.perf_counter()
            self._timer.start()
            self._tick()

    def _tick(self):
        now, still = time.perf_counter(), not self._animated()
        k = 1.0 if still else 1 - math.exp(-min(0.1, now - self._then) * EASE)
        self._then, moving = now, False
        for key in self.pos:
            goal = 0.0 if not self.hover or self.hover[0] != key else -0.4 if self.pressed else 1.0
            v = self._lift.get(key, 0.0)
            if v != goal:
                v += (goal - v) * k
                self._lift[key] = goal if abs(goal - v) < 0.02 else v
                moving = True
                self.update(self._box(key))
        for _, key, _, _ in self._fx:
            self.update(self._box(key))
        self._fx = [] if still else [f for f in self._fx if now < f[2] + f[3]]
        if still or not (moving or self._fx):
            self._timer.stop()

    def hideEvent(self, e):
        super().hideEvent(e)
        self.hover = self.pressed = None
        self._tick()

    # --- рисование ---
    def _box(self, key):
        return QRectF(*self.pos[key]).toAlignedRect().adjusted(-14, -14, 14, 14) if key in self.pos else self.rect()

    def _pill(self, key, i):
        """Место i-й кнопки карточки."""
        x, y, w, h = self.pos[key]
        n = len(self.acts[key])
        pw = (w - 18 - 6 * (n - 1)) / n
        return QRectF(x + 9 + i * (pw + 6), y + h - 33, pw, 24)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        area = e.region()
        for y, head, text in self.heads:
            if area.intersects(QRectF(0, y, self.width(), HEAD_H).toAlignedRect()):
                p.setFont(self.f_head)
                p.setPen(S.qc(T.TEXT))
                p.drawText(QRectF(PAD, y, self.width() - 2 * PAD, 24), Qt.AlignLeft | Qt.AlignVCenter, head)
                p.setFont(self.f_small)
                p.setPen(S.qc(T.MUTED))
                p.drawText(QRectF(PAD, y, self.width() - 2 * PAD, 24), Qt.AlignRight | Qt.AlignVCenter, text)
        for key in self.pos:
            if area.intersects(self._box(key)):
                self._paint_card(p, key)

    def _picture(self, p, key, w):
        """Готовая картинка: небо рисовать каждый кадр долго."""
        dpr = p.device().devicePixelRatioF()
        sig = w, dpr, self.color()
        hit = self._pics.get(key)
        if hit is None or hit[0] != sig:
            pix = QPixmap(math.ceil(w * dpr), math.ceil(PIC_H * dpr))
            pix.setDevicePixelRatio(dpr)
            pix.fill(Qt.transparent)
            q = QPainter(pix)
            r = QRectF(0, 0, w, PIC_H)
            picture(q, key, r if key.startswith("sky_") else r.adjusted(4, 5, -4, -3), self.color())
            q.end()
            hit = self._pics[key] = sig, pix
        return hit[1]

    def _paint_card(self, p, key):
        x, y, w, h = self.pos[key]
        v, acts = self._items[key], self.acts[key]
        lift, shake, bought = self._lift.get(key, 0.0), self._fx_of("shake", key), self._fx_of("bought", key)
        up, on = max(0.0, lift), acts[0].look == "on"
        p.save()
        p.translate(6 * math.sin(shake * math.tau * 2.5) * (1 - shake) if shake is not None else 0.0, -LIFT * lift)
        r = QRectF(x + 0.5, y + 0.5, w - 1, h - 1)
        p.setPen(Qt.NoPen)
        p.setBrush(S.qc(T.SHADOW, 50 + 40 * up))
        p.drawRoundedRect(r.translated(0, 3 + 4 * lift), T.RADIUS_L, T.RADIUS_L)
        border = T.BAD if self.notice and self.notice[0] == key else T.ACCENT if on else S.mix(T.BORDER, T.TEXT, 0.3 * up)
        p.setPen(QPen(S.qc(border), 1.8 if on else 1))
        p.setBrush(S.qc(S.mix(T.SURFACE_2, T.SURFACE_3, 0.6 * up)))
        p.drawRoundedRect(r, T.RADIUS_L, T.RADIUS_L)
        pic = QRectF(x + 9, y + 9, w - 18, PIC_H)
        p.setPen(Qt.NoPen)
        p.setBrush(S.qc(T.CANVAS, 130))
        p.drawRoundedRect(pic, T.RADIUS_M, T.RADIUS_M)
        k = 1 + 0.05 * up + (0.16 * math.sin(math.pi * bought) if bought is not None else 0.0)
        p.save()
        if key.startswith("sky_"):
            k = 1.0
        p.translate(pic.center())
        p.scale(k, k)
        p.drawPixmap(QPointF(-pic.width() / 2, -pic.height() / 2), self._picture(p, key, pic.width()))
        p.restore()
        p.setFont(self.f_title)
        p.setPen(S.qc(T.TEXT))
        p.drawText(QRectF(x + 11, pic.bottom() + 6, w - 22, 20), Qt.AlignLeft | Qt.AlignVCenter, v["title"])
        note = self.note(v)
        if note:
            p.setFont(self.f_small)
            p.setPen(S.qc(T.MUTED))
            p.drawText(QRectF(x + 11, pic.bottom() + 27, w - 22, 32), Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap, note)
        for i, a in enumerate(acts):
            self._paint_pill(p, self._pill(key, i), a, (key, i))
        if bought is not None:
            d = 11 * (1 - (1 - bought) ** 3)
            p.setPen(QPen(S.qc(T.GOOD, 230 * (1 - bought)), 3 - 1.5 * bought))
            p.setBrush(S.qc(T.GOOD, 60 * (1 - bought) ** 2))
            p.drawRoundedRect(r.adjusted(-d, -d, d, d), T.RADIUS_L + d, T.RADIUS_L + d)
        if self.keyboard and self.hasFocus() and self.hover and self.hover[0] == key:
            p.setPen(QPen(S.qc(T.TEXT), 2))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(r.adjusted(-3, -3, 3, 3), T.RADIUS_L + 3, T.RADIUS_L + 3)
        p.restore()

    def _paint_pill(self, p, r, a, me):
        rad, hot, refused = r.height() / 2, me == self.hover, me == self.notice
        fill, border, ink = {"main": (T.ACCENT, None, T.ON_ACCENT), "soft": (T.SURFACE_3, T.BORDER, T.TEXT),
                             "poor": (T.SURFACE, T.BORDER_SOFT, T.TEXT), "on": (T.ACCENT_SOFT, None, T.TEXT)}[a.look]
        if a.look == "main" and hot:
            fill = T.ACCENT_PRESS if self.pressed else T.ACCENT_HOVER
        elif a.look == "soft" and hot:
            border = T.ACCENT
        p.setPen(QPen(S.qc(border), 1) if border else Qt.NoPen)
        p.setBrush(S.qc(fill))
        p.drawRoundedRect(r, rad, rad)
        if a.look == "poor" and a.frac > 0:             # сколько уже накоплено
            p.save()
            p.setClipRect(QRectF(r.x(), r.y(), r.width() * a.frac, r.height()), Qt.IntersectClip)
            p.setPen(Qt.NoPen)
            p.setBrush(S.qc(S.mix(T.SURFACE, T.ACCENT, 0.32)))
            p.drawRoundedRect(r, rad, rad)
            p.restore()
        p.setFont(self.f_pill)
        p.setPen(S.qc(T.BAD if refused else ink))
        text = tr("Мало денег") if refused and a.name != "full" else a.text
        if a.look == "on":
            icons.draw(p, "check", QRectF(r.x() + 8, r.y() + 5, 14, 14), T.GOOD)
        p.drawText(r, Qt.AlignCenter, text)

    # --- мышь и клавиши ---
    def at(self, pt):
        """(ключ, номер кнопки) под точкой. Щелчок мимо кнопок карточки — её первая кнопка."""
        for key, box in self.pos.items():
            if QRectF(*box).contains(pt):
                return key, next((i for i in range(len(self.acts[key])) if self._pill(key, i).contains(pt)), 0)
        return None

    def _set_hover(self, hit):
        if hit != self.hover:
            self.hover = hit
            can = hit and self.acts[hit[0]][hit[1]].look in ("main", "soft")
            self.setCursor(Qt.PointingHandCursor if can else Qt.ArrowCursor)
            self.update()
            self._wake()

    def mouseMoveEvent(self, e):
        self.keyboard = False
        self._set_hover(self.at(e.position()))

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.keyboard = False
            self._set_hover(self.at(e.position()))
            self.pressed = self.hover
            self._wake()
            self.update()

    def mouseReleaseEvent(self, e):
        hit, self.pressed = self.pressed, None
        self._wake()
        self.update()
        if hit and hit == self.at(e.position()):
            self.act(*hit)

    def leaveEvent(self, e):
        if not self.keyboard:
            self._set_hover(None)

    def keyPressEvent(self, e):
        step = {Qt.Key_Left: (-1, 0), Qt.Key_Right: (1, 0), Qt.Key_Up: (0, -1), Qt.Key_Down: (0, 1)}.get(e.key())
        if step and not e.modifiers() & ~Qt.KeypadModifier and self.pos:
            self.keyboard = True
            self._set_hover(self._neighbour(step))
            x, y, w, h = self.pos[self.hover[0]]
            self.area.ensureVisible(int(x + w / 2), int(y + h / 2), int(w / 2 + PAD), int(h / 2 + HEAD_H))
            self.update()
        elif e.key() in (Qt.Key_Return, Qt.Key_Enter) and self.hover:
            if not e.isAutoRepeat():
                self.act(*self.hover)
        else:
            super().keyPressEvent(e)

    def _neighbour(self, step):
        if self.hover is None:
            return next(iter(self.pos)), 0
        (key, i), (dx, dy) = self.hover, step
        if dx and 0 <= i + dx < len(self.acts[key]):
            return key, i + dx
        x, y, _, _ = self.pos[key]
        if dx:
            near = [k for k, b in self.pos.items() if b[1] == y and (b[0] - x) * dx > 0]
        else:
            near = [k for k, b in self.pos.items() if (b[1] - y) * dy > 0]
        best = min(near, key=lambda k: (abs(self.pos[k][1] - y), abs(self.pos[k][0] - x)), default=None)
        return self.hover if best is None else (best, 0)


def _price(world, price, name="buy"):
    """Кнопка с ценой."""
    money = S.money_str(price)
    if world.money >= price:
        return Act(name, tr("Купить · {cost}", cost=money), "main")
    return Act(name, money, "poor", max(0.0, world.money / price))


class LooksPage(Wares):
    """«Кастомизация»: вид столов, компьютеров, роботов и фона. Купленное можно менять сколько угодно."""

    CARD_H = 9 + PIC_H + 6 + 20 + 41

    def sections(self):
        return [(GROUPS[g], "", [v for v in C.LOOKS if v["group"] == g]) for g in C.LOOK_GROUPS]

    def actions(self, v):
        w = self.world
        if w.looks[v["group"]] == v["key"]:
            return [Act("look", tr("Выбрано"), "on")]
        if w.has_look(v["key"]):
            return [Act("look", tr("Выбрать"), "soft")]
        return [_price(w, v["price"], "look")]


class DecorPage(Wares):
    """«Декор»: предметы для пола. Одинаковых можно купить несколько."""

    CARD_H = LooksPage.CARD_H + 32

    def sections(self):
        w = self.world
        out = sum(d["x"] is not None for d in w.decor)
        return [(tr("Предметы для офиса"), tr("в офисе: {n}  ·  на складе: {k}", n=out, k=len(w.decor) - out), C.DECOR)]

    def note(self, v):
        return v["desc"]

    def actions(self, v):
        w = self.world
        stored = sum(d["key"] == v["key"] and d["x"] is None for d in w.decor)
        full = len(w.decor) >= C.DECOR_MAX
        buy = Act("full", tr("Нет места"), "poor") if full else _price(w, v["price"])
        if not stored:
            return [buy]
        if buy.look == "main":
            buy.text = S.money_str(v["price"])
        return [Act("place", tr("Со склада: {n}", n=stored), "main"), Act(buy.name, buy.text, "soft" if buy.look == "main" else
                                                                       "poor", buy.frac)]


class WaresArea(QScrollArea):
    """Прокрутка карточек на той же тёмной подложке, что и у дерева."""

    def __init__(self, page_cls, world):
        super().__init__()
        self.setFrameShape(QFrame.NoFrame)
        self.setWidgetResizable(False)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOn)       # иначе ширина прыгает вместе с полосой
        self.viewport().setAutoFillBackground(False)
        self.canvas = page_cls(world, self)
        self.setWidget(self.canvas)
        self.canvas.setAutoFillBackground(False)

    def paintEvent(self, e):
        QPainter(self.viewport()).fillRect(e.rect(), S.qc(T.CANVAS))

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.canvas.set_width(self.viewport().width())
