"""Фон вокруг офиса: небо, которое игрок выбирает в магазине (config.LOOKS, группа sky).

Это готовые картинки: 3D-сцены в стиле самой игры, их делает design/looks/make_sky.py. В окно они
растягиваются один раз (officeview.OfficeView.background). Когда офис показывает видеокарта (glview.py), та же
сцена лежит слоями: за камерой дальние сдвигаются меньше, ближние больше, и сами чуть плывут."""

import math
import os
import re
from concurrent.futures import ThreadPoolExecutor

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QImageReader, QLinearGradient, QPainter

from . import theme as T

MARGIN = 1.60                   # слои больше окна: запас, чтобы при сдвиге не показался край
DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "looks")


def _load(name, w, h):
    """Картинка, которая закрывает w × h пикселей целиком: лишнее по краям обрезано."""
    reader = QImageReader(os.path.join(DIR, name))
    size = reader.size()
    if size.isEmpty():
        return QImage()
    return reader.read().scaled(w, h, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)


def layers(key):
    """Слои неба от дальнего к ближнему: [(доля сдвига от 0 до 1, QImage)]. Пусто: файлов нет."""
    found = [(int(m[1]), m[0]) for m in (re.fullmatch(re.escape(key) + r"_(\d+)\.jpg", f) for f in os.listdir(DIR)) if m]

    def read(item):
        depth, name = item
        img = QImage(os.path.join(DIR, name))
        if depth and not img.isNull():                  # сверху цвет, под ним прозрачность
            w, h = img.width(), img.height() // 2
            alpha = img.copy(0, h, w, h).convertToFormat(QImage.Format_Grayscale8)
            alpha.reinterpretAsFormat(QImage.Format_Alpha8)
            img = img.copy(0, 0, w, h).convertToFormat(QImage.Format_ARGB32_Premultiplied)
            q = QPainter(img)
            q.setCompositionMode(QPainter.CompositionMode_DestinationIn)
            q.drawImage(0, 0, alpha)
            q.end()
        return depth / 100, img
    with ThreadPoolExecutor(6) as pool:                 # файлы независимы: вместе читаются в разы быстрее
        out = list(pool.map(read, sorted(found)))
    return [] if any(img.isNull() for _, img in out) else out


def shift(depth, w, h, view, t):
    """Где слой на экране w × h: (x, y, ширина, высота). view: (сдвиг x, y, поворот, наклон, приближение), всё
    от -1 до 1, приближение от 0 до 1. t: секунды для медленного дрейфа, None: стоять на месте."""
    x, y, turn, pitch, near = view
    d = 0.12 + 0.88 * depth
    dx, dy = d * (0.20 * x + 0.08 * turn), d * (0.18 * y + 0.09 * pitch)
    if t is not None and depth:
        dx += 0.008 * math.sin(t * 0.11 + depth * 9)
        dy += 0.004 * math.sin(t * 0.37 + depth * 23)
    k = MARGIN * (1 + 0.22 * d * near)
    lw = max(w, h * 16 / 9) * k
    lh = lw * 9 / 16
    return (w - lw) / 2 + dx * w, (h - lh) / 2 + dy * h, lw, lh


def paint(p, key, w, h):
    """Нарисовать небо key в прямоугольник w × h от начала координат."""
    dpr = p.device().devicePixelRatioF()
    img = _load(key + ".jpg", max(1, round(w * dpr)), max(1, round(h * dpr)))
    if img.isNull():                                    # файла нет: спокойный фон в цветах интерфейса
        g = QLinearGradient(0, 0, 0, h)
        for at, color in ((0, T.VOID_TOP), (0.5, T.CANVAS), (1, T.VOID_BOTTOM)):
            g.setColorAt(at, QColor(color))
        p.fillRect(QRectF(0, 0, w, h), g)
        return
    iw, ih = w * dpr, h * dpr
    p.drawImage(QRectF(0, 0, w, h), img, QRectF((img.width() - iw) / 2, (img.height() - ih) / 2, iw, ih))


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
