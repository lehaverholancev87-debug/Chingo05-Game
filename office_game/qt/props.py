"""Вещи, которые игрок покупает и ставит в офис сам, для плоского и изометрического рендера.

Предметы нарисованы спереди: (0, 0) — точка на полу под серединой предмета, y вверх отрицательный.
У каждого есть неподвижная часть (рендер кеширует её спрайтом) и живая: то, что шевелится само
или в ответ на щелчок. Шапки: (0, 0) — макушка бота. Киоск и вывеска висят на стене.
"""

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QFont, QPainterPath

from ..i18n import tr
from . import office as O
from . import theme as T

BOX = (-27, -62, 54, 72)            # границы любого предмета
HAT_BOX = (-26, -34, 52, 56)
REACT = 2.4                         # сколько секунд предмет отзывается на щелчок
KIOSK_W, KIOSK_H = 44, 60
SIGN_W, SIGN_H = 158, 18

GOLD, GOLD_DARK = "#e9b93c", "#a8741a"
POT = "#c8693f"


# ------------------------------------------------------------------ предметы: неподвижная часть
def _pot(q, w=16, h=13, col=POT):
    q.setPen(O.pen(O.darken(col, 0.3), 0.7))
    q.setBrush(O.lgrad(-w / 2, 0, w / 2, 0, O.lighten(col, 0.2), col, O.darken(col, 0.2)))
    q.drawPolygon(O.poly(-w / 2, -h, w / 2, -h, w * 0.34, 0, -w * 0.34, 0))
    O.rrect(q, -w / 2 - 1.5, -h - 2, w + 3, 4, 1.4, O.qc(O.lighten(col, 0.12)), O.pen(O.darken(col, 0.3), 0.7))


def _flower(q):
    _pot(q)


def _cactus(q):
    _pot(q, col="#5b84c4")


def _ball(q):
    pass                            # мяч весь живой: он прыгает


def _lamp(q):
    O.ellipse(q, -9, -4, 18, 6, O.qc(O.INK_2), O.pen(O.INK, 0.7))
    O.rrect(q, -1.2, -44, 2.4, 42, 1, O.lgrad(-1.2, 0, 1.2, 0, O.STEEL_LIGHT, O.STEEL))


def _gnome(q):
    edge = O.pen("#39425f", 0.7)
    O.rrect(q, -8, -5, 7, 5, 2, O.qc(O.INK_2), edge)
    O.rrect(q, 1, -5, 7, 5, 2, O.qc(O.INK_2), edge)
    O.rrect(q, -9, -21, 18, 18, 6, O.vgrad(-21, -3, "#5b8fe0", "#3a63ad"), edge)
    q.fillRect(QRectF(-9, -10, 18, 2.6), O.qc(O.INK))
    O.rrect(q, -2, -10.6, 4, 3.8, 0.8, O.qc(GOLD))
    O.ellipse(q, -7, -31, 14, 13, O.qc("#f3c6a0"), edge)
    q.setPen(edge)
    q.setBrush(O.qc("#f4f6fa"))                                 # борода
    q.drawPolygon(O.poly(-7.5, -25, 7.5, -25, 5, -16, 0, -11, -5, -16))
    q.setBrush(O.vgrad(-49, -28, "#ff7a6b", "#c93a3a"))         # колпак
    q.drawPolygon(O.poly(-9, -28, 9, -28, 1.5, -49))


def _gramophone(q):
    O.rrect(q, -14, -14, 28, 14, 2, O.vgrad(-14, 0, "#9a6440", "#6b4028"), O.pen("#452818", 0.8))
    q.fillRect(QRectF(-11, -8, 22, 1.4), O.qc(GOLD))
    O.ellipse(q, -11, -18.5, 22, 7, O.qc("#1e222c"), O.pen("#000000", 0.5))
    q.setPen(O.pen(GOLD_DARK, 2.6))
    q.drawLine(QPointF(9, -15), QPointF(9, -26))
    q.setPen(O.pen(GOLD_DARK, 0.8))
    q.setBrush(O.lgrad(-10, -48, 12, -22, "#fff0b8", GOLD, GOLD_DARK))
    path = QPainterPath(QPointF(11, -24))                       # раструб
    path.cubicTo(QPointF(4, -26), QPointF(-4, -28), QPointF(-13, -29))
    path.lineTo(QPointF(-2, -52))
    path.cubicTo(QPointF(2, -40), QPointF(8, -32), QPointF(11, -24))
    q.drawPath(path)
    q.save()
    q.translate(-7.5, -40.5)
    q.rotate(-65)
    O.ellipse(q, -13, -4, 26, 8, O.qc(O.darken(GOLD_DARK, 0.25)), O.pen(GOLD, 1.2))
    q.restore()


def _aquarium(q):
    O.rrect(q, -19, -10, 38, 10, 2, O.vgrad(-10, 0, "#7a5a44", "#563d2d"), O.pen("#3a281d", 0.8))
    O.rrect(q, -18, -36, 36, 27, 2.5, O.vgrad(-36, -9, "#a8e6f7", "#3f9fcf", "#2a78ad"), O.pen("#dff6ff", 1.3))
    O.rrect(q, -17, -13, 34, 3.4, 1, O.qc("#e8cf95"))
    q.setPen(O.pen("#3fae6a", 1.8))
    for x, h in ((-12, 10), (-9, 14), (12, 12)):
        path = QPainterPath(QPointF(x, -12))
        path.quadTo(QPointF(x + 3, -12 - h / 2), QPointF(x, -12 - h))
        q.setBrush(Qt.NoBrush)
        q.drawPath(path)
    O.rrect(q, -19, -39, 38, 4, 1.4, O.qc(O.INK_2))


def _arcade(q):
    edge = O.pen("#1b1433", 0.8)
    O.rrect(q, -14, -50, 28, 50, 3, O.lgrad(-14, 0, 14, 0, "#7a4fe0", "#5630b4", "#3b1f86"), edge)
    O.rrect(q, -11, -40, 22, 16, 2, O.qc("#101426"), edge)
    q.setPen(edge)
    q.setBrush(O.vgrad(-22, -14, "#39425f", "#242b42"))
    q.drawPolygon(O.poly(-13, -22, 13, -22, 15, -14, -15, -14))
    q.setPen(O.pen("#c3cad8", 1.4))
    q.drawLine(QPointF(-7, -17.5), QPointF(-7, -22))
    O.ellipse(q, -9, -25, 4, 4, O.qc("#ff6b6b"))
    O.rrect(q, -5, -10, 10, 7, 1, O.qc("#1b1433"))
    O.rrect(q, -2.6, -8, 1.4, 3.6, 0.4, O.qc(GOLD))
    O.rrect(q, 1.4, -8, 1.4, 3.6, 0.4, O.qc(GOLD))


def _statue(q):
    O.rrect(q, -14, -7, 28, 7, 1.5, O.vgrad(-7, 0, "#f0f2f6", "#a9b2c2"), O.pen("#7f899c", 0.7))
    O.rrect(q, -11, -12, 22, 5.5, 1.5, O.vgrad(-12, -7, "#ffffff", "#bcc4d2"), O.pen("#7f899c", 0.7))
    edge = O.pen(GOLD_DARK, 0.8)
    gold = O.lgrad(-12, -46, 12, -12, "#fff3c0", GOLD, "#c48a22")
    for x in (-8, 2):
        O.rrect(q, x, -17, 6, 6, 2, gold, edge)
    O.rrect(q, 11, -40, 4.6, 13, 2.2, gold, edge)               # рука поднята
    O.rrect(q, -15.5, -31, 4.6, 12, 2.2, gold, edge)
    O.rrect(q, -11.5, -44, 23, 29, 10, gold, edge)
    O.rrect(q, -8, -39, 16, 9.5, 4, O.qc("#8a5d12"))
    for x in (-3.6, 3.6):
        O.ellipse(q, x - 1.5, -36.5, 3, 4.4, O.qc("#fff3c0"))
    q.setPen(O.pen(GOLD_DARK, 1.4))
    q.drawLine(QPointF(0, -44), QPointF(0, -49))
    O.ellipse(q, -2.2, -52, 4.4, 4.4, O.qc("#ffe48a"), edge)


BODY = {"flower": _flower, "cactus": _cactus, "ball": _ball, "lamp": _lamp, "gnome": _gnome,
        "gramophone": _gramophone, "aquarium": _aquarium, "arcade": _arcade, "statue": _statue}


# ------------------------------------------------------------------ предметы: живая часть
# a — сколько секунд назад щёлкнули (None: давно), odd — щёлкнули нечётное число раз
def _wave(a, freq, fade):
    return 0.0 if a is None else math.sin(a * freq) * math.exp(-a * fade)


def _live_flower(p, t, a, odd):
    k = 0.45 if a is None else 0.45 + 0.75 * min(1.0, a * 4) * min(1.0, (REACT - a) * 2)
    p.save()
    p.translate(0, -14)
    p.rotate(3 * math.sin(t * 1.3) + 12 * _wave(a, 9, 2))
    p.setPen(O.pen(O.LEAF_DARK, 2))
    p.drawLine(QPointF(0, 0), QPointF(0, -18))
    for s in (-1, 1):
        p.setPen(O.pen(O.LEAF_DARK, 0.5))
        p.setBrush(O.qc(O.LEAF))
        p.drawPolygon(O.poly(0, -3, s * 6, -10, s * 11, -9, s * 6, -4))
    p.translate(0, -20)
    p.scale(k, k)
    p.setPen(O.pen("#c43d86", 0.7))
    p.setBrush(O.qc("#ff86bd"))
    for i in range(6):
        ang = i * math.pi / 3
        p.drawEllipse(QPointF(math.cos(ang) * 6.5, math.sin(ang) * 6.5), 5, 5)
    p.setBrush(O.qc("#ffd84d"))
    p.drawEllipse(QPointF(0, 0), 4.4, 4.4)
    p.restore()


def _live_cactus(p, t, a, odd):
    p.save()
    p.translate(0, -13)
    p.rotate(14 * _wave(a, 11, 1.8))
    edge, green = O.pen("#2c6b3c", 0.8), O.lgrad(-8, 0, 8, 0, "#7fd08a", "#4fa862", "#357a48")
    for x, y0, y1 in ((-13, -19, -9), (8, -24, -12)):           # руки
        O.rrect(p, x, y0, 5, y1 - y0 + 4, 2.5, green, edge)
        O.rrect(p, min(x + 2, 3), y1, 7, 4.6, 2.2, green, edge)
    O.rrect(p, -6, -30, 12, 31, 6, green, edge)
    p.setPen(O.pen("#eafbe4", 0.8, 0.9))
    for i in range(5):
        for x in (-3, 0.5, 4):
            p.drawLine(QPointF(x, -25 + i * 5), QPointF(x - 1.4, -26.4 + i * 5))
    O.ellipse(p, -3.5, -34, 7, 6, O.qc("#ff86bd"), O.pen("#c43d86", 0.6))
    p.restore()


def _live_ball(p, t, a, odd):
    h = 0.0 if a is None else abs(math.sin(a * 5)) * 34 * math.exp(-a * 1.5)
    p.save()
    p.translate(0, -10 - h)
    p.rotate(0 if a is None else a * 260 * math.exp(-a * 0.7))
    O.ellipse(p, -10, -10, 20, 20, O.rgrad(-3, -4, 15, O.qc("#ff9d8a"), O.qc("#d9433f")), O.pen("#8f2626", 0.8))
    p.setPen(O.pen("#ffffff", 2))
    p.setBrush(Qt.NoBrush)
    p.drawArc(QRectF(-16, -10, 20, 20), -58 * 16, 116 * 16)
    p.drawArc(QRectF(-4, -10, 20, 20), 122 * 16, 116 * 16)
    p.restore()


def _live_lamp(p, t, a, odd):
    if not odd:                                                 # горит, пока не выключат
        p.setPen(Qt.NoPen)
        p.setBrush(O.halo(0, -40, 34, "#ffe3a0", 0.55))
        p.drawEllipse(QPointF(0, -40), 34, 30)
    p.setPen(O.pen("#8c6a35", 0.7))
    p.setBrush(O.vgrad(-56, -40, "#fff4d0", "#ffd479") if not odd else O.vgrad(-56, -40, "#b7a88c", "#8d7f66"))
    p.drawPolygon(O.poly(-7, -56, 7, -56, 12, -40, -12, -40))


def _live_gnome(p, t, a, odd):
    wink = a is not None and a < 1.2
    p.setPen(O.pen(O.INK, 1.2))
    p.drawLine(QPointF(-4, -26), QPointF(-2, -26)) if wink else p.drawPoint(QPointF(-3, -26))
    p.drawPoint(QPointF(3, -26))
    O.ellipse(p, -2, -25.5, 4, 3.6, O.qc("#eea27f"))


def _live_gramophone(p, t, a, odd):
    spin = t * (1.2 if a is None else 7)
    p.setPen(O.pen("#ffffff", 0.9, 0.55))
    p.drawLine(QPointF(0, -15), QPointF(9 * math.cos(spin), -15 + 2.7 * math.sin(spin)))
    O.ellipse(p, -3, -16, 6, 2, O.qc("#ff6b6b"))
    if a is None:
        return
    p.setFont(O.font(13, QFont.Bold))
    for i in range(3):
        k = a / REACT * 1.4 - i * 0.2
        if 0 < k < 1:
            p.setPen(O.qc(("#ffd84d", "#8ef0ff", "#ff9ecb")[i], math.sin(k * math.pi)))
            p.drawText(QPointF(-16 + i * 5 + 4 * math.sin(k * 9), -40 - k * 18), "♪")


def _live_aquarium(p, t, a, odd):
    speed = 0.0 if a is None else 5 * a * math.exp(-a)
    p.setPen(Qt.NoPen)
    for i, col in enumerate(("#ff9f43", "#ff6b8b", "#ffe066")):
        ph = t * (0.5 + i * 0.13) + i * 2.1 + speed
        x, y, s = math.sin(ph) * 11, -30 + i * 6 + math.sin(t * 2 + i), 1 if math.cos(ph) > 0 else -1
        p.setBrush(O.qc(col))
        p.drawEllipse(QPointF(x, y), 3.4, 2.1)
        p.drawPolygon(O.poly(x - s * 2.6, y, x - s * 6, y - 2.4, x - s * 6, y + 2.4))
        p.setBrush(O.qc(O.INK))
        p.drawEllipse(QPointF(x + s * 1.9, y - 0.4), 0.6, 0.6)
    p.setBrush(O.qc("#ffffff", 0.7))
    for i in range(3 if a is None else 8):
        k = (t * 0.6 + i * 0.37) % 1
        p.drawEllipse(QPointF(-14 + i * 11 % 28, -14 - k * 19), 0.9, 0.9)
    p.setBrush(O.qc("#ffffff", 0.22))
    p.drawPolygon(O.poly(-15, -34, -8, -34, -13, -12, -16, -12))


def _live_arcade(p, t, a, odd):
    step = int(t * (2 if a is None else 12))
    cols = ("#ff6b6b", "#ffd84d", "#4ecdc4", "#ff86bd")
    O.rrect(p, -12, -48, 24, 6.5, 2, O.qc(cols[step % 4] if a is not None else "#ffd84d"))
    p.setPen(Qt.NoPen)
    for i in range(3):
        p.setBrush(O.qc(cols[(step + i) % 4]))
        p.drawEllipse(QPointF(1 + i * 4.4, -18), 1.5, 1.2)
    for i in range(6):                                          # захватчики на экране
        p.drawRect(QRectF(-8 + i % 3 * 6 + step % 3, -37 + i // 3 * 4, 3, 2))
    p.setBrush(O.qc("#7dff9b"))
    p.drawRect(QRectF(-2 + 6 * math.sin(t * (1.5 if a is None else 6)), -27, 4, 1.6))


def _live_statue(p, t, a, odd):
    for i, (x, y) in enumerate(((-7, -40), (9, -30), (3, -20))):
        k = (t * (0.35 if a is None else 1.6) + i * 0.33) % 1
        if k < 0.4:
            k = math.sin(k / 0.4 * math.pi)
            O.OfficeRenderer._sparkle(p, x, y, (4.5 if a is None else 8) * k, 0.95 * k, t)


LIVE = {k: globals()["_live_" + k] for k in BODY}


# ------------------------------------------------------------------ вид столов и компьютеров
DESK_WOOD = {"desk_walnut": "#7a5138", "desk_white": "#fbfcfe", "desk_black": "#343a47", "desk_neon": "#2b2650"}
NEON = "#ff4fd8"
PC_CASE = {"pc_white": "#f7f9fc", "pc_pink": "#f59cc4", "pc_retro": "#d9cba3", "pc_gold": "#e2b23c"}


# ------------------------------------------------------------------ шапки ботов
def hat(look, face, back):
    """Функция, рисующая шапку; face: -1 бот смотрит влево, 0 на нас (или от нас), 1 вправо."""
    def draw(q):
        if look == "bot_cap":
            edge = O.pen("#8f2626", 0.8)
            path = QPainterPath(QPointF(-14, 5))
            path.cubicTo(QPointF(-14, -9), QPointF(14, -9), QPointF(14, 5))
            path.closeSubpath()
            q.setPen(edge)
            q.setBrush(O.vgrad(-7, 5, "#ff8a7a", "#d9433f"))
            q.drawPath(path)
            if not back:
                O.rrect(q, -12 + face * 11, 3, 24, 4.4, 2.2, O.qc("#b93430"), edge)
        elif look == "bot_phones":
            q.setBrush(Qt.NoBrush)
            q.setPen(O.pen(O.INK, 3.6))
            q.drawArc(QRectF(-16, -4, 32, 34), 0, 180 * 16)
            for s in (-1, 1):
                if s != -face:                                  # дальний наушник прячется за головой
                    O.rrect(q, s * 16 - 3.8, 8, 7.6, 13, 3.4, O.vgrad(8, 21, "#8ef0ff", "#2f9fd0"), O.pen(O.INK, 1))
        elif look == "bot_propeller":
            edge = O.pen("#39425f", 0.8)
            path = QPainterPath(QPointF(-13, 5))
            path.cubicTo(QPointF(-12, -9), QPointF(12, -9), QPointF(13, 5))
            path.closeSubpath()
            q.setPen(edge)
            q.setBrush(O.lgrad(-13, 0, 13, 0, "#ffd84d", "#ffd84d", "#ff6b6b", "#5bc0eb", "#5bc0eb"))
            q.drawPath(path)
        elif look == "bot_wizard":
            edge = O.pen("#2a2060", 0.8)
            q.setPen(edge)
            q.setBrush(O.lgrad(-10, 0, 10, 0, "#8a6bf0", "#5a3fc4", "#3a2790"))
            q.drawPolygon(O.poly(-11, 3, 11, 3, 4, -16, 7, -29, -3, -18))
            O.ellipse(q, -18, 0, 36, 7.5, O.vgrad(0, 7, "#7657e0", "#442fa0"), edge)
            q.setPen(Qt.NoPen)
            q.setBrush(O.qc("#ffd84d"))
            for x, y, r in ((-4, -4, 2.8), (4, -11, 2.2), (5, 0, 1.6)):
                q.drawPolygon(O.poly(x, y - r, x + r * 0.35, y, x, y + r, x - r * 0.35, y))
                q.drawPolygon(O.poly(x - r, y, x, y - r * 0.35, x + r, y, x, y + r * 0.35))
        elif look == "bot_crown":
            q.setPen(O.pen(GOLD_DARK, 0.9))
            q.setBrush(O.lgrad(-12, -10, 12, 5, "#fff3c0", GOLD, "#c48a22"))
            q.drawPolygon(O.poly(-12, 5, -13.5, -8, -6.5, -2, 0, -12, 6.5, -2, 13.5, -8, 12, 5))
            q.setPen(Qt.NoPen)
            for x, col in ((-7, "#ff6b8b"), (0, "#5bc0eb"), (7, "#7dff9b")):
                O.ellipse(q, x - 1.7, 0.4, 3.4, 3.4, O.qc(col))
    return draw


def propeller(p, t):
    """Лопасти крутятся над антенной."""
    w = 13 * math.cos(t * 9)
    p.setPen(O.pen("#8f2626", 0.6))
    p.setBrush(O.qc("#ff6b6b"))
    p.drawEllipse(QPointF(w / 2, -5), abs(w / 2) + 0.6, 1.9)
    p.setBrush(O.qc("#5bc0eb"))
    p.drawEllipse(QPointF(-w / 2, -5), abs(w / 2) + 0.6, 1.9)


# ------------------------------------------------------------------ на стене
def kiosk(q):
    """Окошко магазина с полосатым навесом, KIOSK_W на KIOSK_H, от левого верхнего угла."""
    w, h = KIOSK_W, KIOSK_H
    q.fillRect(QRectF(3, 3, w - 3, h - 2), O.shade(0.28))
    O.rrect(q, 1, 8, w - 2, h - 8, 2, O.vgrad(8, h, "#8f6242", "#6b4630"), O.pen("#452c1c", 0.9))
    O.rrect(q, 5, 17, w - 10, 23, 1.5, O.vgrad(17, 40, "#fff3cf", "#ffd98a"), O.pen("#452c1c", 0.8))
    q.fillRect(QRectF(5, 29, w - 10, 1.4), O.qc("#a8744c"))     # полка с товарами
    O.rrect(q, 8, 23, 5, 6, 1, O.qc(T.TASK["doc"]))
    O.ellipse(q, 16, 23.4, 5.6, 5.6, O.qc("#ff6b6b"))
    O.rrect(q, 25, 21.6, 4, 7.4, 1, O.qc(T.TASK["code"]))
    O.rrect(q, 32, 24.4, 5.4, 4.6, 1, O.qc(T.TASK["ai"]))
    for x, col in ((9, GOLD), (19, "#5bc0eb"), (29, "#ff9ecb")):
        O.rrect(q, x, 33, 6.5, 6, 1, O.qc(col))
    O.rrect(q, -1, 40, w + 2, 4.4, 1.2, O.vgrad(40, 44, "#d9a877", "#a8744c"), O.pen("#452c1c", 0.7))
    f = O.font(8, QFont.Bold)
    q.setFont(f)
    q.setPen(O.qc("#ffe9c2"))
    q.drawText(QRectF(0, 45.5, w, 12), Qt.AlignCenter, tr("Магазин"))
    n = 6                                                       # навес
    sw = (w + 4) / n
    for i in range(n):
        path = QPainterPath(QPointF(2 + i * (w - 4) / n, 1))
        path.lineTo(2 + (i + 1) * (w - 4) / n, 1)
        path.lineTo(-2 + (i + 1) * sw, 13)
        path.quadTo(QPointF(-2 + (i + 0.5) * sw, 19), QPointF(-2 + i * sw, 13))
        path.closeSubpath()
        q.setPen(O.pen("#8f2626", 0.6))
        q.setBrush(O.qc("#ffffff" if i % 2 else "#e8504a"))
        q.drawPath(path)


def sign(q, name, accent, w=SIGN_W, h=SIGN_H):
    """Вывеска с названием компании, w на h, от левого верхнего угла. Длинное название мельче."""
    q.fillRect(QRectF(1.5, 2, w, h), O.shade(0.28))
    O.rrect(q, 0, 0, w, h, 4, O.vgrad(0, h, O.mix(accent, O.INK, 0.55), O.mix(accent, O.INK, 0.8)), O.pen(GOLD, 1.3))
    px = int(h * 0.66)
    while px > 7 and O.text_w(O.font(px, QFont.Bold), name) > w - 22:
        px -= 1
    q.setFont(O.font(px, QFont.Bold))
    q.setPen(O.qc("#fff3d0"))
    q.drawText(QRectF(8, 0, w - 16, h), Qt.AlignCenter, name)
    for x in (5, w - 5):
        O.ellipse(q, x - 1.4, h / 2 - 1.4, 2.8, 2.8, O.qc(GOLD))
