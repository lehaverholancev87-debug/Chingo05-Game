"""Иконки интерфейса, нарисованные QPainter в одном стиле: линия 1.6 px со скруглёнными
концами в квадрате 16x16. Эмодзи и символы шрифта не используются: на Windows они
подменяются цветными эмодзи и выглядят по-разному."""

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap

STROKE = 1.6
# офис рисует иконки каждый кадр, а поиск значения в перечислении Qt дольше самого вызова: берём их один раз
SMOOTH, NO_BRUSH, ROUND_CAP, ROUND_JOIN = QPainter.Antialiasing, Qt.NoBrush, Qt.RoundCap, Qt.RoundJoin


def _pen(color, w=STROKE):
    pen = QPen(QColor(color), w)
    pen.setCapStyle(ROUND_CAP)
    pen.setJoinStyle(ROUND_JOIN)
    return pen


def draw(p, name, rect, color, stroke=STROKE):
    """Нарисовать иконку name в прямоугольник rect (QRectF), сохраняя пропорции 16x16."""
    p.save()
    p.setRenderHint(SMOOTH)
    s = min(rect.width(), rect.height()) / 16.0
    p.translate(rect.x() + (rect.width() - 16 * s) / 2, rect.y() + (rect.height() - 16 * s) / 2)
    p.scale(s, s)
    col = QColor(color)
    p.setPen(_pen(col, stroke))
    p.setBrush(NO_BRUSH)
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


def _maximize(p, col):
    p.drawRoundedRect(QRectF(3, 3, 10, 10), 1.6, 1.6)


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


def _disk(p, col):
    p.drawRoundedRect(QRectF(2.8, 2.8, 10.4, 10.4), 1.6, 1.6)
    p.drawRect(QRectF(5.4, 2.8, 5.2, 3.2))
    p.drawRect(QRectF(5, 8.8, 6, 4.4))


def _download(p, col):
    p.drawLine(QPointF(8, 2.4), QPointF(8, 9.8))
    path = QPainterPath()
    path.moveTo(4.8, 6.8)
    path.lineTo(8, 10)
    path.lineTo(11.2, 6.8)
    p.drawPath(path)
    p.drawLine(QPointF(3, 13.4), QPointF(13, 13.4))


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


# --- иконки улучшений (дерево в магазине) ---------------------------------------
def _bolt(p, col):
    path = QPainterPath()
    path.moveTo(9.4, 1.8)
    path.lineTo(3.8, 9)
    path.lineTo(7.6, 9)
    path.lineTo(6.6, 14.2)
    path.lineTo(12.2, 7)
    path.lineTo(8.4, 7)
    path.closeSubpath()
    p.drawPath(path)


def _battery(p, col):
    p.drawRoundedRect(QRectF(2, 4.5, 10.5, 7), 1.6, 1.6)
    p.drawLine(QPointF(14.2, 6.8), QPointF(14.2, 9.2))
    p.setPen(Qt.NoPen)
    p.setBrush(col)
    p.drawRoundedRect(QRectF(4, 6.5, 5, 3), 0.6, 0.6)


def _pin(p, col):
    path = QPainterPath()
    path.moveTo(8, 14.2)
    path.cubicTo(4.5, 10.4, 3, 8.2, 3, 6.4)
    path.cubicTo(3, 3.6, 5.2, 1.6, 8, 1.6)
    path.cubicTo(10.8, 1.6, 13, 3.6, 13, 6.4)
    path.cubicTo(13, 8.2, 11.5, 10.4, 8, 14.2)
    path.closeSubpath()
    p.drawPath(path)
    p.drawEllipse(QPointF(8, 6.4), 1.9, 1.9)


def _scan(p, col):
    for (x, y, dx, dy) in ((2.5, 2.5, 1, 1), (13.5, 2.5, -1, 1), (2.5, 13.5, 1, -1), (13.5, 13.5, -1, -1)):
        path = QPainterPath()
        path.moveTo(x, y + 3.2 * dy)
        path.lineTo(x, y)
        path.lineTo(x + 3.2 * dx, y)
        p.drawPath(path)
    p.drawLine(QPointF(4.5, 8), QPointF(11.5, 8))


def _chip(p, col):
    p.drawRoundedRect(QRectF(4, 4, 8, 8), 1.4, 1.4)
    p.drawRoundedRect(QRectF(6.4, 6.4, 3.2, 3.2), 0.6, 0.6)
    for v in (6, 10):
        p.drawLine(QPointF(v, 1.8), QPointF(v, 4))
        p.drawLine(QPointF(v, 12), QPointF(v, 14.2))
        p.drawLine(QPointF(1.8, v), QPointF(4, v))
        p.drawLine(QPointF(12, v), QPointF(14.2, v))


def _doc(p, col):
    path = QPainterPath()
    path.moveTo(9.5, 2)
    path.lineTo(4.4, 2)
    path.quadTo(3, 2, 3, 3.4)
    path.lineTo(3, 12.6)
    path.quadTo(3, 14, 4.4, 14)
    path.lineTo(11.6, 14)
    path.quadTo(13, 14, 13, 12.6)
    path.lineTo(13, 5.5)
    path.closeSubpath()
    p.drawPath(path)
    p.drawLine(QPointF(5.6, 8.4), QPointF(10.4, 8.4))
    p.drawLine(QPointF(5.6, 11), QPointF(9, 11))


def _pen_tool(p, col):
    path = QPainterPath()
    path.moveTo(2.6, 13.4)
    path.lineTo(3.4, 10.2)
    path.lineTo(10.8, 2.8)
    path.lineTo(13.2, 5.2)
    path.lineTo(5.8, 12.6)
    path.closeSubpath()
    p.drawPath(path)
    p.drawLine(QPointF(9.2, 4.4), QPointF(11.6, 6.8))


def _spark(p, col):
    path = QPainterPath()
    path.moveTo(7, 1.8)
    path.quadTo(7.6, 6.4, 12.2, 7)
    path.quadTo(7.6, 7.6, 7, 12.2)
    path.quadTo(6.4, 7.6, 1.8, 7)
    path.quadTo(6.4, 6.4, 7, 1.8)
    p.drawPath(path)
    p.drawLine(QPointF(12.6, 10.6), QPointF(12.6, 14))
    p.drawLine(QPointF(10.9, 12.3), QPointF(14.3, 12.3))


def _coins(p, col):
    p.drawEllipse(QRectF(2.5, 2.5, 8, 3.8))
    p.drawLine(QPointF(2.5, 4.4), QPointF(2.5, 7.6))
    p.drawArc(QRectF(2.5, 5.7, 8, 3.8), 180 * 16, 180 * 16)
    p.drawEllipse(QRectF(5.5, 8.6, 8, 3.8))
    p.drawLine(QPointF(5.5, 10.5), QPointF(5.5, 12.6))
    p.drawLine(QPointF(13.5, 10.5), QPointF(13.5, 12.6))
    p.drawArc(QRectF(5.5, 10.7, 8, 3.8), 180 * 16, 180 * 16)


def _trend(p, col):
    path = QPainterPath()
    path.moveTo(2, 12.5)
    path.lineTo(6, 8.5)
    path.lineTo(8.8, 10.8)
    path.lineTo(13.6, 5)
    p.drawPath(path)
    arrow = QPainterPath()
    arrow.moveTo(10.4, 4.6)
    arrow.lineTo(13.8, 4.6)
    arrow.lineTo(13.8, 8)
    p.drawPath(arrow)


def _office(p, col):
    p.drawRoundedRect(QRectF(3, 2.5, 10, 11.5), 1.4, 1.4)
    p.setPen(Qt.NoPen)
    p.setBrush(col)
    for y in (5, 8):
        for x in (5.4, 9):
            p.drawRoundedRect(QRectF(x, y, 1.8, 1.6), 0.4, 0.4)
    p.drawRoundedRect(QRectF(6.9, 11, 2.2, 3), 0.4, 0.4)


# --- иконки окон ------------------------------------------------------------------
def _terminal(p, col):
    p.drawRoundedRect(QRectF(1.8, 2.8, 12.4, 10.4), 2, 2)
    path = QPainterPath()
    path.moveTo(4.6, 6)
    path.lineTo(6.8, 8)
    path.lineTo(4.6, 10)
    p.drawPath(path)
    p.drawLine(QPointF(8.4, 10.2), QPointF(11.2, 10.2))


def _bag(p, col):
    p.drawRoundedRect(QRectF(2.6, 5.4, 10.8, 8.6), 1.8, 1.8)
    path = QPainterPath()
    path.moveTo(5.4, 7.8)
    path.lineTo(5.4, 4.6)
    path.cubicTo(5.4, 1.2, 10.6, 1.2, 10.6, 4.6)
    path.lineTo(10.6, 7.8)
    p.drawPath(path)


def _target(p, col):
    p.drawEllipse(QPointF(8, 8), 6, 6)
    p.drawEllipse(QPointF(8, 8), 2.6, 2.6)


def _trophy(p, col):
    path = QPainterPath()
    path.moveTo(4.6, 2.2)
    path.lineTo(11.4, 2.2)
    path.lineTo(11.4, 6)
    path.cubicTo(11.4, 10.4, 4.6, 10.4, 4.6, 6)
    path.closeSubpath()
    p.drawPath(path)
    p.drawArc(QRectF(1.8, 3.4, 5, 4), 90 * 16, 180 * 16)
    p.drawArc(QRectF(9.2, 3.4, 5, 4), -90 * 16, 180 * 16)
    p.drawLine(QPointF(8, 9.4), QPointF(8, 13.6))
    p.drawLine(QPointF(5.2, 13.8), QPointF(10.8, 13.8))


def _bulb(p, col):
    path = QPainterPath()
    path.moveTo(6, 11)
    path.cubicTo(6, 9.4, 3.6, 8.6, 3.6, 5.9)
    path.cubicTo(3.6, 0.4, 12.4, 0.4, 12.4, 5.9)
    path.cubicTo(12.4, 8.6, 10, 9.4, 10, 11)
    path.closeSubpath()
    p.drawPath(path)
    p.drawLine(QPointF(6.6, 13.8), QPointF(9.4, 13.8))


def _cup(p, col):
    p.drawRoundedRect(QRectF(3, 6, 7.5, 7), 1.8, 1.8)
    p.drawArc(QRectF(8.8, 7.2, 4.4, 4), -90 * 16, 180 * 16)
    for x in (5.4, 8.1):
        p.drawLine(QPointF(x, 2.6), QPointF(x, 4.2))


def _loop(p, col):
    p.drawArc(QRectF(2.8, 2.8, 10.4, 10.4), 60 * 16, 285 * 16)
    p.drawPolyline([QPointF(9.4, 6.4), QPointF(13, 6.6), QPointF(13.4, 2.9)])


def _branch(p, col):
    p.drawLine(QPointF(8, 13.4), QPointF(8, 9.4))
    for x in (3.4, 12.6):
        p.drawPolyline([QPointF(8, 9.4), QPointF(x, 6), QPointF(x, 2.8)])
        p.drawPolyline([QPointF(x - 1.7, 4.4), QPointF(x, 2.6), QPointF(x + 1.7, 4.4)])


def _eye(p, col):
    path = QPainterPath(QPointF(1.6, 8))
    path.quadTo(QPointF(8, 0.8), QPointF(14.4, 8))
    path.quadTo(QPointF(8, 15.2), QPointF(1.6, 8))
    p.drawPath(path)
    p.drawEllipse(QPointF(8, 8), 1.9, 1.9)


def _func(p, col):
    p.drawArc(QRectF(2.4, 2.4, 6, 11.2), 100 * 16, 160 * 16)
    p.drawArc(QRectF(7.6, 2.4, 6, 11.2), -80 * 16, 160 * 16)
    p.drawLine(QPointF(6.4, 6.4), QPointF(9.6, 9.8))
    p.drawLine(QPointF(9.6, 6.4), QPointF(6.4, 9.8))


def _gpu(p, col):
    """Видеокарта: планка крепления, корпус с двумя вентиляторами и разъём снизу."""
    p.drawPolyline([QPointF(1.2, 3), QPointF(2.6, 3), QPointF(2.6, 13.4)])
    p.drawRoundedRect(QRectF(2.6, 4.2, 12, 7), 1.2, 1.2)
    for x in (6, 11.2):
        p.drawEllipse(QPointF(x, 7.7), 1.8, 1.8)
    p.drawLine(QPointF(5.4, 13.4), QPointF(10.4, 13.4))


def _move(p, col):
    """Стрелки на четыре стороны: переставить предмет."""
    p.drawLine(QPointF(8, 2.4), QPointF(8, 13.6))
    p.drawLine(QPointF(2.4, 8), QPointF(13.6, 8))
    for x, y, dx, dy in ((8, 2.4, 1, 0), (8, 13.6, 1, 0), (2.4, 8, 0, 1), (13.6, 8, 0, 1)):
        k = 2 if x + y < 12 else -2
        for s in (-1, 1):
            p.drawLine(QPointF(x, y), QPointF(x + (s * 2 if dx else k), y + (s * 2 if dy else k)))


def _tray(p, col):
    """Лоток с листом, который в него падает."""
    p.drawPolyline([QPointF(2.4, 9), QPointF(2.4, 13), QPointF(13.6, 13), QPointF(13.6, 9)])
    p.drawPolyline([QPointF(2.4, 9), QPointF(5.6, 9), QPointF(6.6, 10.8), QPointF(9.4, 10.8), QPointF(10.4, 9),
                    QPointF(13.6, 9)])
    p.drawLine(QPointF(8, 2.4), QPointF(8, 7.4))
    p.drawPolyline([QPointF(6, 5.6), QPointF(8, 7.6), QPointF(10, 5.6)])


def _inbox(p, col):
    """Лоток и плюс: ещё одни «Входящие»."""
    p.drawPolyline([QPointF(2.4, 8.6), QPointF(2.4, 13), QPointF(13.6, 13), QPointF(13.6, 8.6)])
    p.drawPolyline([QPointF(2.4, 8.6), QPointF(5.6, 8.6), QPointF(6.6, 10.4), QPointF(9.4, 10.4), QPointF(10.4, 8.6),
                    QPointF(13.6, 8.6)])
    p.drawLine(QPointF(8, 2), QPointF(8, 6.8))
    p.drawLine(QPointF(5.6, 4.4), QPointF(10.4, 4.4))


def _box(p, col):
    """Коробка: на склад."""
    p.drawRoundedRect(QRectF(2.6, 6, 10.8, 7.4), 1, 1)
    p.drawRoundedRect(QRectF(1.8, 2.8, 12.4, 3.2), 0.8, 0.8)
    p.drawLine(QPointF(6.4, 8.6), QPointF(9.6, 8.6))


_ICONS = {
    "move": _move, "tray": _tray, "inbox": _inbox, "box": _box,
    "cup": _cup, "loop": _loop, "branch": _branch, "eye": _eye, "func": _func,
    "terminal": _terminal, "bag": _bag, "target": _target, "trophy": _trophy, "bulb": _bulb,
    "play": _play, "pause": _pause, "step": _step, "stop": _stop, "close": _close,
    "plus": _plus, "minus": _minus, "chevron": _chevron, "chevron_right": _chevron_right,
    "check": _check, "lock": _lock, "help": _help, "fit": _fit, "windows": _windows, "maximize": _maximize,
    "code": _code, "trash": _trash, "disk": _disk, "download": _download, "reset": _reset, "clear": _clear, "dot": _dot,
    "circle": _circle, "ring": _ring, "example": _example, "bot": _bot,
    "chevron_left": _chevron_left, "menu": _menu, "gear": _gear, "exit": _exit,
    "bolt": _bolt, "battery": _battery, "pin": _pin, "scan": _scan, "chip": _chip, "gpu": _gpu,
    "doc": _doc,
    "pen": _pen_tool, "spark": _spark, "coins": _coins, "trend": _trend, "office": _office,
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
