"""Уведомление сверху по центру: что открылось после покупки или нового ранга.
Показывается по одному, само исчезает, щелчок закрывает раньше."""

from PySide6.QtCore import QEasingCurve, QRectF, Qt, QTimer, QVariantAnimation
from PySide6.QtGui import QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import QWidget

from . import icons
from . import style as S
from . import theme as T

W, PAD, BADGE = 460, 16, 40
SHADOW = 14             # поле вокруг карточки под тень
SHOW_MS = 5000
NEXT_MS = 2500          # если ждёт следующее, это показываем короче
SLIDE = 18


class Toast(QWidget):
    def __init__(self, app, top):
        super().__init__(app)
        self.app, self.top = app, top
        self.item = None                # (ключ, иконка, цвет, заголовок, строки)
        self.queue = []
        self._t = 0.0
        self.f_title, self.f_text = S.semi(11.5), S.font(9.5)
        self.setCursor(Qt.PointingHandCursor)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.dismiss)
        self.anim = QVariantAnimation(self)
        self.anim.setDuration(180)
        self.anim.setEasingCurve(QEasingCurve.OutCubic)
        self.anim.valueChanged.connect(self._set_t)
        self.anim.finished.connect(self._done)
        self.hide()

    def push(self, key, icon, color, title, lines):
        """key: новое уведомление о том же самом заменяет прежнее, а не встаёт в очередь."""
        item = (key, icon, color, title, list(lines))
        if self.item is not None and self.item[0] == key:
            self._show(item)
            return
        self.queue = [i for i in self.queue if i[0] != key] + [item]
        if self.item is None:
            self._show(self.queue.pop(0))
        else:
            self.timer.start(min(NEXT_MS, max(0, self.timer.remainingTime())))

    def clear(self):
        """Убрать всё сразу: открыли меню или начали заново."""
        self.queue.clear()
        self.timer.stop()
        self.anim.stop()
        self.item = None
        self.hide()

    def dismiss(self):
        self.timer.stop()
        if self.item is not None:
            self._slide(0.0)

    def place(self):
        self.move((self.app.width() - self.width()) // 2, int(self.top - SHADOW - SLIDE * (1 - self._t)))

    # ----------------------------------------------------------------- показ
    def _show(self, item):
        self.item = item
        fm = QFontMetrics(self.f_text)
        w = W - 2 * PAD - BADGE - 14
        self.heights = [fm.boundingRect(0, 0, w, 1000, Qt.TextWordWrap, s).height() for s in item[4]]
        h = max(BADGE, 24 + sum(x + 4 for x in self.heights)) + 2 * PAD
        self.resize(W + 2 * SHADOW, h + 2 * SHADOW)
        self.place()
        self.show()
        self.raise_()
        self.update()
        self.timer.start(NEXT_MS if self.queue else SHOW_MS)
        self._slide(1.0)

    def _slide(self, to):
        self.anim.stop()
        if not self.app.animations:
            self._set_t(to)
            self._done()
            return
        self.anim.setStartValue(self._t)
        self.anim.setEndValue(to)
        self.anim.start()

    def _set_t(self, t):
        self._t = float(t)
        self.place()
        self.update()

    def _done(self):
        if self._t > 0 or self.item is None:
            return
        self.item = None
        self.hide()
        if self.queue:
            self._show(self.queue.pop(0))

    # --------------------------------------------------------------- события
    def mousePressEvent(self, e):
        self.dismiss()
        e.accept()

    def paintEvent(self, _e):
        if self.item is None:
            return
        _, icon, color, title, lines = self.item
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setOpacity(self._t)
        r = QRectF(self.rect()).adjusted(SHADOW, SHADOW, -SHADOW, -SHADOW)
        p.setPen(Qt.NoPen)
        for i in range(SHADOW, 0, -2):
            p.setBrush(S.qc(T.SHADOW, 14))
            p.drawRoundedRect(r.adjusted(-i, -i + 3, i, i - 1), T.RADIUS_L + i, T.RADIUS_L + i)
        p.setBrush(S.qc(T.SURFACE_2))
        p.setPen(QPen(S.qc(color), 1.4))
        p.drawRoundedRect(r, T.RADIUS_L, T.RADIUS_L)
        b = QRectF(r.x() + PAD, r.y() + PAD, BADGE, BADGE)
        p.setPen(Qt.NoPen)
        p.setBrush(S.qc(S.mix(T.SURFACE_2, color, 0.28)))
        p.drawEllipse(b)
        icons.draw(p, icon, b.adjusted(10, 10, -10, -10), color, stroke=1.7)
        x, y, w = b.right() + 14, r.y() + PAD, W - 2 * PAD - BADGE - 14
        p.setFont(self.f_title)
        p.setPen(S.qc(T.TEXT))
        p.drawText(QRectF(x, y - 1, w, 22), Qt.AlignLeft | Qt.AlignVCenter, title)
        y += 26
        p.setFont(self.f_text)
        p.setPen(S.qc(T.MUTED))
        for s, h in zip(lines, self.heights):
            p.drawText(QRectF(x, y, w, h + 2), Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap, s)
            y += h + 4
