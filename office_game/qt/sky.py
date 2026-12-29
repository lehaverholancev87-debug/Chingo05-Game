"""Фон вокруг офиса: небо, которое игрок выбирает в магазине (config.LOOKS, группа sky).

Рисуется один раз в картинку размером с окно (officeview.OfficeView.background), поэтому кадры от фона
не зависят. Обычную ночь рисует сам OfficeView, здесь остальные."""

import math
import random

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient

# цвета сверху вниз
GRADIENT = {
    "sky_day": ("#2f7fc4", "#58a5dc", "#9bd0ee"),
    "sky_sunset": ("#2b2458", "#8a3f78", "#e58a5b"),
    "sky_ocean": ("#0d5f86", "#0b7a98", "#0a4f78"),
    "sky_aurora": ("#071226", "#0d2438", "#12324a"),
    "sky_space": ("#05040f", "#100b2a", "#080616"),
}


def _c(color, alpha=255):
    c = QColor(color)
    c.setAlpha(max(0, min(255, int(alpha))))
    return c


def _glow(p, x, y, rx, ry, color, alpha):
    """Мягкое пятно света."""
    p.save()
    p.translate(x, y)
    p.scale(1, ry / rx)
    g = QRadialGradient(QPointF(0, 0), rx)
    for at, k in ((0, 1), (0.35, 0.62), (0.7, 0.18), (1, 0)):
        g.setColorAt(at, _c(color, alpha * k))
    p.setBrush(g)
    p.drawEllipse(QPointF(0, 0), rx, rx)
    p.restore()


def _cloud(p, rnd, x, y, s, color, alpha):
    for _ in range(9):
        dx = rnd.uniform(-1, 1)
        r = s * rnd.uniform(0.32, 0.6) * (1.15 - abs(dx) * 0.6)
        _glow(p, x + dx * s, y - r * 0.25 + rnd.uniform(-0.05, 0.1) * s, r, r * 0.62, color, alpha)


def _stars(p, rnd, w, h, n, k):
    for _ in range(n):
        x, y, big = rnd.random() * w, rnd.random() * h, rnd.random() ** 6
        p.setBrush(_c(rnd.choice(("#ffffff", "#cfe0ff", "#ffe9c8")), 70 + 150 * rnd.random()))
        r = (0.5 + 1.1 * big) * k
        p.drawEllipse(QPointF(x, y), r, r)
        if big > 0.6:
            _glow(p, x, y, 7 * k, 7 * k, "#cfe0ff", 80)


def _day(p, rnd, w, h, k):
    _glow(p, w * 0.86, h * 0.08, h * 0.55, h * 0.55, "#fff3c4", 150)
    for x, y, s in ((0.10, 0.20, 130), (0.36, 0.09, 90), (0.66, 0.16, 120), (0.93, 0.44, 140), (0.05, 0.66, 150),
                    (0.30, 0.93, 170), (0.62, 0.95, 130), (0.90, 0.86, 190)):
        _cloud(p, rnd, x * w, y * h, s * k, "#ffffff", 95)


def _sunset(p, rnd, w, h, k):
    _stars(p, rnd, w, h * 0.35, 60, k)
    _glow(p, w * 0.72, h * 0.98, h * 0.75, h * 0.6, "#ffd08a", 170)
    for x, y, s in ((0.08, 0.38, 150), (0.40, 0.14, 110), (0.80, 0.30, 150), (0.16, 0.82, 190), (0.55, 0.93, 150),
                    (0.96, 0.66, 170)):
        _cloud(p, rnd, x * w, y * h, s * k, "#ff9d8a" if y < 0.5 else "#ffc6a0", 60)


def _ocean(p, rnd, w, h, k):
    _glow(p, w * 0.5, h * 0.55, w * 0.55, h * 0.5, "#27c2c4", 70)
    _glow(p, w * 0.15, h * 0.05, h * 0.6, h * 0.4, "#c8fbff", 60)
    p.setBrush(Qt.NoBrush)
    for _ in range(int(w * h / (5200 * k * k))):        # блики волн: ближе к низу крупнее
        y = rnd.random() * h
        near = 0.6 + y / h
        x, ln = rnd.random() * w, rnd.uniform(14, 42) * k * near
        path = QPainterPath(QPointF(x, y))
        path.quadTo(QPointF(x + ln / 4, y - 3 * k * near), QPointF(x + ln / 2, y))
        path.quadTo(QPointF(x + ln * 0.75, y + 3 * k * near), QPointF(x + ln, y))
        pen = QPen(_c("#bff4ff", rnd.uniform(18, 75)), 1.5 * k * near)
        pen.setCapStyle(Qt.RoundCap)
        p.setPen(pen)
        p.drawPath(path)
    p.setPen(Qt.NoPen)


def _aurora(p, rnd, w, h, k):
    _stars(p, rnd, w, h, 170, k)
    for base, amp, color, seed in ((0.30, 0.09, "#3ff0a8", 0.0), (0.20, 0.07, "#46c8ff", 1.9), (0.42, 0.08, "#a06bff", 4.1)):
        step = max(2.0, 4 * k)
        x = 0.0
        while x < w:                                    # лента из тонких лучей
            u = x / w
            y = h * (base + amp * math.sin(u * 7 + seed) + amp * 0.5 * math.sin(u * 17 + seed * 2))
            tall = h * (0.26 + 0.10 * math.sin(u * 23 + seed))
            a = 95 * (0.55 + 0.45 * math.sin(u * 11 + seed * 3)) * (0.8 + 0.2 * math.sin(u * 90 + seed))
            g = QLinearGradient(0, y - tall, 0, y + 14 * k)
            g.setColorAt(0, _c(color, 0))
            g.setColorAt(0.8, _c(color, a))
            g.setColorAt(1, _c(color, 0))
            p.fillRect(QRectF(x, y - tall, step, tall + 14 * k), g)
            x += step


def _space(p, rnd, w, h, k):
    for x, y, r, color, a in ((0.20, 0.25, 0.55, "#6a2fb0", 105), (0.82, 0.70, 0.6, "#1f4fb8", 105),
                              (0.62, 0.15, 0.4, "#b0307e", 75), (0.10, 0.88, 0.45, "#0f8a8a", 65)):
        _glow(p, x * w, y * h, r * h, r * h * 0.7, color, a)
    _stars(p, rnd, w, h, 420, k)
    x, y, r = w * 0.90, h * 0.24, 62 * k                # планета с кольцом
    p.save()
    p.translate(x, y)
    p.rotate(-18)
    ring = QPen(_c("#e9c79a", 150), 6 * k)
    p.setBrush(Qt.NoBrush)
    p.setPen(ring)
    p.drawArc(QRectF(-r * 1.75, -r * 0.42, r * 3.5, r * 0.84), 0, 180 * 16)
    p.setPen(Qt.NoPen)
    g = QRadialGradient(QPointF(-r * 0.4, -r * 0.4), r * 1.6)
    g.setColorAt(0, _c("#ffcf9a"))
    g.setColorAt(0.55, _c("#c9745a"))
    g.setColorAt(1, _c("#3a1d42"))
    p.setBrush(g)
    p.drawEllipse(QPointF(0, 0), r, r)
    p.setBrush(Qt.NoBrush)
    p.setPen(ring)
    p.drawArc(QRectF(-r * 1.75, -r * 0.42, r * 3.5, r * 0.84), 180 * 16, 180 * 16)
    p.restore()
    p.setPen(Qt.NoPen)


_PAINT = {"sky_day": _day, "sky_sunset": _sunset, "sky_ocean": _ocean, "sky_aurora": _aurora, "sky_space": _space}


def paint(p, key, w, h, k=1.0):
    """Нарисовать небо key в прямоугольник w × h от начала координат. k: размер деталей."""
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    g = QLinearGradient(0, 0, 0, h)
    for at, color in zip((0.0, 0.5, 1.0), GRADIENT[key]):
        g.setColorAt(at, QColor(color))
    p.fillRect(QRectF(0, 0, w, h), g)
    p.setPen(Qt.NoPen)
    _PAINT[key](p, random.Random(7), w, h, k)
    p.restore()
