"""Иконки интерфейса, нарисованные QPainter в одном стиле: линия 1.6 px со скруглёнными
концами в квадрате 16x16. Эмодзи и символы шрифта не используются: на Windows они
подменяются цветными эмодзи и выглядят по-разному."""

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap

STROKE = 1.6


def _pen(color, w=STROKE):
    pen = QPen(QColor(color), w)
    pen.setCapStyle(Qt.RoundCap)
    pen.setJoinStyle(Qt.RoundJoin)
    return pen


def draw(p, name, rect, color, stroke=STROKE):
    """Нарисовать иконку name в прямоугольник rect (QRectF), сохраняя пропорции 16x16."""
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    s = min(rect.width(), rect.height()) / 16.0
    p.translate(rect.x() + (rect.width() - 16 * s) / 2, rect.y() + (rect.height() - 16 * s) / 2)
    p.scale(s, s)
    col = QColor(color)
    p.setPen(_pen(col, stroke))
    p.setBrush(Qt.NoBrush)
    fn = _ICONS.get(name)
    if fn:
        fn(p, col)
    p.restore()


def _fill(p, col, path):
    p.setPen(_pen(col, 1.2))
    p.setBrush(col)
    p.drawPath(path)


def _play(p, col):
    path = QPainterPath()
    path.moveTo(4.5, 3.2)
    path.lineTo(12.6, 8)
    path.lineTo(4.5, 12.8)
    path.closeSubpath()
    _fill(p, col, path)


def _pause(p, col):
    path = QPainterPath()
    path.addRoundedRect(QRectF(4, 3.5, 2.6, 9), 1, 1)
    path.addRoundedRect(QRectF(9.4, 3.5, 2.6, 9), 1, 1)
    _fill(p, col, path)


def _step(p, col):
    path = QPainterPath()
    path.moveTo(3.2, 3.6)
    path.lineTo(9.6, 8)
    path.lineTo(3.2, 12.4)
    path.closeSubpath()
    path.addRoundedRect(QRectF(10.6, 3.6, 2.4, 8.8), 1, 1)
    _fill(p, col, path)


def _stop(p, col):
    path = QPainterPath()
    path.addRoundedRect(QRectF(4, 4, 8, 8), 1.8, 1.8)
    _fill(p, col, path)


def _close(p, col):
    p.drawLine(QPointF(4.5, 4.5), QPointF(11.5, 11.5))
    p.drawLine(QPointF(11.5, 4.5), QPointF(4.5, 11.5))


def _plus(p, col):
    p.drawLine(QPointF(8, 3.5), QPointF(8, 12.5))
    p.drawLine(QPointF(3.5, 8), QPointF(12.5, 8))


def _minus(p, col):
    p.drawLine(QPointF(3.5, 8), QPointF(12.5, 8))


def _chevron(p, col):
    path = QPainterPath()
    path.moveTo(4.5, 6.3)
    path.lineTo(8, 9.8)
    path.lineTo(11.5, 6.3)
    p.drawPath(path)


def _chevron_right(p, col):
    path = QPainterPath()
    path.moveTo(6.3, 4.5)
    path.lineTo(9.8, 8)
    path.lineTo(6.3, 11.5)
    p.drawPath(path)


def _check(p, col):
    path = QPainterPath()
    path.moveTo(3.5, 8.4)
    path.lineTo(6.6, 11.4)
    path.lineTo(12.5, 4.8)
    p.drawPath(path)


def _lock(p, col):
    p.drawArc(QRectF(5, 2.5, 6, 7), 0, 180 * 16)
    p.drawLine(QPointF(5, 6), QPointF(5, 7.5))
    p.drawLine(QPointF(11, 6), QPointF(11, 7.5))
    path = QPainterPath()
    path.addRoundedRect(QRectF(3.5, 7, 9, 6.8), 1.6, 1.6)
    _fill(p, col, path)


def _help(p, col):
    p.drawEllipse(QRectF(2.5, 2.5, 11, 11))
    path = QPainterPath()
    path.moveTo(6.2, 6.6)
    path.cubicTo(6.2, 4.6, 9.8, 4.6, 9.8, 6.6)
    path.cubicTo(9.8, 7.9, 8, 7.9, 8, 9.3)
    p.drawPath(path)
    p.setBrush(col)
    p.setPen(Qt.NoPen)
    p.drawEllipse(QPointF(8, 11.2), 0.95, 0.95)


def _fit(p, col):
    for (x, y, dx, dy) in ((3, 3, 1, 1), (13, 3, -1, 1), (3, 13, 1, -1), (13, 13, -1, -1)):
        path = QPainterPath()
        path.moveTo(x, y + 3.2 * dy)
        path.lineTo(x, y)
        path.lineTo(x + 3.2 * dx, y)
        p.drawPath(path)


def _windows(p, col):
    p.drawRoundedRect(QRectF(2.5, 4.5, 8, 8), 1.6, 1.6)
    path = QPainterPath()
    path.moveTo(5.5, 2.5)
    path.lineTo(12, 2.5)
    path.quadTo(13.5, 2.5, 13.5, 4)
    path.lineTo(13.5, 10.5)
    p.drawPath(path)


def _code(p, col):
    path = QPainterPath()
    path.moveTo(5.5, 4.5)
    path.lineTo(2.5, 8)
    path.lineTo(5.5, 11.5)
    path.moveTo(10.5, 4.5)
    path.lineTo(13.5, 8)
    path.lineTo(10.5, 11.5)
    p.drawPath(path)


def _trash(p, col):
    p.drawLine(QPointF(3, 4.5), QPointF(13, 4.5))
    p.drawLine(QPointF(6.5, 4.5), QPointF(6.8, 2.8))
    p.drawLine(QPointF(6.8, 2.8), QPointF(9.2, 2.8))
    p.drawLine(QPointF(9.2, 2.8), QPointF(9.5, 4.5))
    path = QPainterPath()
    path.moveTo(4.4, 4.5)
    path.lineTo(5.2, 13)
    path.lineTo(10.8, 13)
    path.lineTo(11.6, 4.5)
    p.drawPath(path)


def _reset(p, col):
    p.drawArc(QRectF(3, 3, 10, 10), 100 * 16, 290 * 16)
    path = QPainterPath()
    path.moveTo(3.4, 2.6)
    path.lineTo(3.4, 5.6)
    path.lineTo(6.4, 5.6)
    p.drawPath(path)


def _clear(p, col):
    p.drawLine(QPointF(3, 5), QPointF(13, 5))
    p.drawLine(QPointF(3, 8), QPointF(10, 8))
    p.drawLine(QPointF(3, 11), QPointF(8, 11))
    p.drawLine(QPointF(10.5, 9.5), QPointF(13.5, 12.5))
    p.drawLine(QPointF(13.5, 9.5), QPointF(10.5, 12.5))


def _dot(p, col):
    p.setPen(Qt.NoPen)
    p.setBrush(col)
    p.drawEllipse(QPointF(8, 8), 3.4, 3.4)


def _circle(p, col):
    p.drawEllipse(QPointF(8, 8), 4.2, 4.2)


def _ring(p, col):
    p.drawEllipse(QPointF(8, 8), 4.6, 4.6)
    p.setPen(Qt.NoPen)
    p.setBrush(col)
    p.drawEllipse(QPointF(8, 8), 2.2, 2.2)


def _example(p, col):
    p.drawRoundedRect(QRectF(3, 2.5, 10, 11), 1.8, 1.8)
    p.drawLine(QPointF(5.5, 6), QPointF(10.5, 6))
    p.drawLine(QPointF(5.5, 8.5), QPointF(10.5, 8.5))
    p.drawLine(QPointF(5.5, 11), QPointF(8.5, 11))


def _bot(p, col):
    """Знак игры: голова бота."""
    p.drawRoundedRect(QRectF(2.5, 5, 11, 8.5), 2.6, 2.6)
    p.drawLine(QPointF(8, 5), QPointF(8, 2.8))
    p.setBrush(col)
    p.setPen(Qt.NoPen)
    p.drawEllipse(QPointF(8, 2.3), 1.1, 1.1)
    p.drawEllipse(QPointF(5.9, 9), 1.15, 1.15)
    p.drawEllipse(QPointF(10.1, 9), 1.15, 1.15)


def _chevron_left(p, col):
    path = QPainterPath()
    path.moveTo(9.7, 4.5)
    path.lineTo(6.2, 8)
    path.lineTo(9.7, 11.5)
    p.drawPath(path)


def _menu(p, col):
    p.drawLine(QPointF(3, 4.5), QPointF(13, 4.5))
    p.drawLine(QPointF(3, 8), QPointF(13, 8))
    p.drawLine(QPointF(3, 11.5), QPointF(13, 11.5))


def _gear(p, col):
    import math
    path = QPainterPath()
    teeth = 8
    for i in range(teeth * 2):
        a0 = math.pi * 2 * i / (teeth * 2) - math.pi / 2
        r = 6.2 if i % 2 == 0 else 4.9
        da = math.pi / (teeth * 2) * 0.55
        for a in (a0 - da, a0 + da):
            pt = QPointF(8 + r * math.cos(a), 8 + r * math.sin(a))
            if path.elementCount() == 0:
                path.moveTo(pt)
            else:
                path.lineTo(pt)
    path.closeSubpath()
    p.drawPath(path)
    p.drawEllipse(QPointF(8, 8), 2.1, 2.1)


def _exit(p, col):
    path = QPainterPath()
    path.moveTo(9.5, 3)
    path.lineTo(4.2, 3)
    path.quadTo(3, 3, 3, 4.2)
    path.lineTo(3, 11.8)
    path.quadTo(3, 13, 4.2, 13)
    path.lineTo(9.5, 13)
    p.drawPath(path)
    p.drawLine(QPointF(7, 8), QPointF(13.5, 8))
    arrow = QPainterPath()
    arrow.moveTo(11, 5.5)
    arrow.lineTo(13.5, 8)
    arrow.lineTo(11, 10.5)
    p.drawPath(arrow)


_ICONS = {
    "play": _play, "pause": _pause, "step": _step, "stop": _stop, "close": _close,
    "plus": _plus, "minus": _minus, "chevron": _chevron, "chevron_right": _chevron_right,
    "check": _check, "lock": _lock, "help": _help, "fit": _fit, "windows": _windows,
    "code": _code, "trash": _trash, "reset": _reset, "clear": _clear, "dot": _dot,
    "circle": _circle, "ring": _ring, "example": _example, "bot": _bot,
    "chevron_left": _chevron_left, "menu": _menu, "gear": _gear, "exit": _exit,
}

_cache = {}


def pixmap(name, color, size=16, dpr=2.0):
    key = (name, QColor(color).name(QColor.HexArgb), size, dpr)
    pm = _cache.get(key)
    if pm is None:
        pm = QPixmap(int(size * dpr), int(size * dpr))
        pm.setDevicePixelRatio(dpr)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        draw(p, name, QRectF(0, 0, size, size), color)
        p.end()
        _cache[key] = pm
    return pm


def icon(name, color, size=16):
    return QIcon(pixmap(name, color, size))
