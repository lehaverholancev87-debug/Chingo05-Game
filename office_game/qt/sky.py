"""Фон вокруг офиса, который игрок выбирает в магазине (config.LOOKS, группа sky).

Спокойный градиент и мягкий свет за офисом: без предметов и движения, чтобы не отвлекать от игры."""

import os

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter, QRadialGradient

DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "looks")

# ключ -> (верх, низ, свет за офисом)
COLORS = {
    "sky_night": ("#171c30", "#222a45", "#3d4a75"),
    "sky_day": ("#86aecb", "#b3cddd", "#d3e3ea"),
    "sky_sunset": ("#5f5070", "#a87b80", "#d0a092"),
    "sky_ocean": ("#163645", "#22505e", "#3b7683"),
    "sky_aurora": ("#1c3833", "#2b5047", "#4b7a6a"),
    "sky_space": ("#2a2440", "#3b335a", "#5f5388"),
}


def paint(p, key, w, h):
    """Нарисовать фон key в прямоугольник w × h от начала координат."""
    top, bottom, light = COLORS[key]
    full = QRectF(0, 0, w, h)
    g = QLinearGradient(0, 0, 0, h)
    g.setColorAt(0, QColor(top))
    g.setColorAt(1, QColor(bottom))
    p.fillRect(full, g)
    g = QRadialGradient(QPointF(w * 0.5, h * 0.52), max(w, h) * 0.62)
    for i in range(9):                                  # плавный спад: у обычного из двух цветов виден центр и край
        u = i / 8
        color = QColor(light)
        color.setAlphaF(0.8 * (1 - u * u * (3 - 2 * u)))
        g.setColorAt(u, color)
    p.fillRect(full, g)


def card(p, key, w, h):
    """Картинка для магазина: офис на этом фоне, как в игре."""
    paint(p, key, w, h)
    office = QImage(os.path.join(DIR, "office.png"))
    if not office.isNull():
        k = min(w * 0.80 / office.width(), h * 0.84 / office.height())
        size = office.width() * k, office.height() * k
        p.save()
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        dpr = p.device().devicePixelRatioF()
        small = office.scaled(max(1, round(size[0] * dpr)), max(1, round(size[1] * dpr)), Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
        small.setDevicePixelRatio(dpr)
        p.drawImage(QPointF((w - size[0]) / 2, h * 0.53 - size[1] / 2), small)
        p.restore()
