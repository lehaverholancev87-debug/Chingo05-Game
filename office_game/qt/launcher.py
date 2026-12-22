"""Меню окон по клавише Tab: карточка посреди экрана с плитками окон и списком окон кода.

Это часть окна игры, а не всплывающее окно системы: в полноэкранном режиме Windows такие окна не показывает."""

from PySide6.QtCore import QPointF, QRect, QRectF, Qt
from PySide6.QtGui import QFontMetrics, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QWidget

from ..i18n import tr
from . import icons
from . import style as S
from . import theme as T

W, PAD, GAP = 640, 24, 10
TILE_H, ROW_H, COLS = 104, 42, 3
SHADOW = 40             # поле вокруг карточки под тень


class Item:
    """Одна плитка или строка: что нарисовать и что сделать."""

    def __init__(self, name, title, icon, key, run, on=False, dot=None, note=""):
        self.name, self.title, self.icon, self.key, self.run = name, title, icon, key, run
        self.on, self.dot, self.note = on, dot, note
        self.rect = QRect()

    def look(self):
        return self.name, self.title, self.icon, self.key, self.on, self.dot, self.note


class Launcher(QWidget):
    def __init__(self, app, items):
        """items() -> (плитки, строки)."""
        super().__init__(app)
        self.app, self.items = app, items
        self.tiles, self.rows, self.current = [], [], None
        self.card, self._pm, self._back = QRect(), None, None
        self.f_title, self.f_tile, self.f_small, self.f_key = S.semi(13), S.semi(10), S.font(9), S.semi(8.5)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setMouseTracking(True)
        self.hide()

    @property
    def all(self):
        return self.tiles + self.rows

    # ------------------------------------------------------------ открыть и закрыть
    def toggle(self, keyboard=False):
        if self.isVisible():
            self.close_menu()
        else:
            self.open(keyboard)

    def open(self, keyboard=False):
        """keyboard: открыли клавишей, поэтому сразу выделена первая плитка."""
        self._back = self.app.focusWidget()
        self.tiles, self.rows = self.items()
        self.current = 0 if keyboard else None
        self.place()
        self.show()
        self.raise_()
        self.setFocus()

    def close_menu(self):
        """Закрыть и вернуть клавиатуру туда, где она была."""
        if self.isVisible():
            back, self._back = self._back, None
            self.hide()
            (back if back is not None and back.isVisible() else self.app).setFocus()

    def refresh(self):
        """Пока меню открыто, что-то изменилось: запустили код, хватило денег на покупку."""
        if not self.isVisible():
            return
        tiles, rows = self.items()
        if [i.look() for i in tiles + rows] != [i.look() for i in self.all]:
            self.tiles, self.rows = tiles, rows
            self.place()

    def place(self):
        self.setGeometry(self.app.rect())
        lines = (len(self.rows) + COLS - 1) // COLS
        h = PAD + 34 + TILE_H + 40 + lines * ROW_H + (lines - 1) * GAP + 18 + 18 + PAD - 6
        x, y = (self.width() - W) // 2, max(8, (self.height() - h) // 2)
        self.card = QRect(x, y, W, h)
        inner, n = W - 2 * PAD, len(self.tiles)
        top = y + PAD + 34
        for i, t in enumerate(self.tiles):
            a, b = (round((inner + GAP) * k / n) for k in (i, i + 1))
            t.rect = QRect(x + PAD + a, top, b - a - GAP, TILE_H)
        top += TILE_H + 40
        for i, r in enumerate(self.rows):
            a, b = (round((inner + GAP) * k / COLS) for k in (i % COLS, i % COLS + 1))
            r.rect = QRect(x + PAD + a, top + i // COLS * (ROW_H + GAP), b - a - GAP, ROW_H)
        self._redraw()

    # ------------------------------------------------------------ мышь и клавиатура
    def at(self, pos):
        return next((i for i, it in enumerate(self.all) if it.rect.contains(pos)), None)

    def select(self, i):
        if i != self.current:
            self.current = i
            self._redraw()

    def activate(self, i):
        item = self.all[i]
        self.close_menu()
        item.run()

    def mouseMoveEvent(self, e):
        i = self.at(e.position().toPoint())
        self.setCursor(Qt.ArrowCursor if i is None else Qt.PointingHandCursor)
        self.select(i)

    def mousePressEvent(self, e):
        pos = e.position().toPoint()
        i = self.at(pos)
        if i is not None and e.button() == Qt.LeftButton:
            self.activate(i)
        elif not self.card.contains(pos):
            self.close_menu()

    def wheelEvent(self, e):
        e.accept()                      # не приближать офис под меню

    def focusOutEvent(self, e):
        if e.reason() != Qt.ActiveWindowFocusReason:
            self.hide()                 # клавиатуру забрало другое окно, например Ctrl+N открыл новое
        super().focusOutEvent(e)

    def keyPressEvent(self, e):
        k = e.key()
        if k == Qt.Key_Escape:
            self.close_menu()
        elif k in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            if self.current is not None:
                self.activate(self.current)
        elif k in (Qt.Key_Left, Qt.Key_Right, Qt.Key_Up, Qt.Key_Down):
            self.step(k)
        elif not e.modifiers():
            name = self.app.panel_by_key(e.text(), e.nativeVirtualKey())
            if name is not None:
                self.close_menu()
                self.app.toggle_panel(name)

    def step(self, k):
        """Стрелки: ближайший пункт в эту сторону."""
        if self.current is None:
            self.select(0)
            return
        if k in (Qt.Key_Left, Qt.Key_Right):
            self.select((self.current + (1 if k == Qt.Key_Right else -1)) % len(self.all))
            return
        here = self.all[self.current].rect.center()
        way = 1 if k == Qt.Key_Down else -1
        near = [((it.rect.center().y() - here.y()) * way, abs(it.rect.center().x() - here.x()), i)
                for i, it in enumerate(self.all) if (it.rect.center().y() - here.y()) * way > 0]
        if near:
            self.select(min(near)[2])

    # ------------------------------------------------------------ рисование
    def _redraw(self):
        self._pm = None
        self.update()

    def paintEvent(self, _e):
        """Карточка нарисована заранее: офис под ней меняется каждый кадр, а она нет."""
        area = self.card.adjusted(-SHADOW, -SHADOW, SHADOW, SHADOW)
        k = self.devicePixelRatioF()
        if self._pm is None or self._pm.devicePixelRatio() != k:
            self._pm = QPixmap(round(area.width() * k), round(area.height() * k))
            self._pm.setDevicePixelRatio(k)
            self._pm.fill(Qt.transparent)
            p = QPainter(self._pm)
            p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
            p.translate(-area.topLeft())
            self._paint_card(p)
            p.end()
        QPainter(self).drawPixmap(area.topLeft(), self._pm)

    def _paint_card(self, p):
        c = self.card
        S.shadows()[1].paint(p, c)
        self._box(p, c, T.SURFACE, T.BORDER, T.RADIUS_L)
        left, width = c.x() + PAD, c.width() - 2 * PAD
        self._text(p, QRect(left, c.y() + PAD - 6, width, 26), tr("Что открыть?"), self.f_title, T.TEXT)
        self._key(p, c.right() - PAD, c.y() + PAD + 7, "Tab")
        for i, t in enumerate(self.tiles):
            self._tile(p, t, i == self.current)
        y = self.tiles[0].rect.bottom() + 12
        self._text(p, QRect(left, y, width, 22), tr("Окна кода"), self.f_small, T.MUTED)
        for i, r in enumerate(self.rows, len(self.tiles)):
            self._row(p, r, i == self.current)
        self._text(p, QRect(left, c.bottom() - PAD - 8, width, 18),
                   tr("Стрелки и Enter: выбрать   ·   Tab или Esc: закрыть"), self.f_small, T.FAINT, Qt.AlignCenter)

    def _tile(self, p, t, hot):
        r = t.rect
        self._box(p, r, *self._colors(t, hot), T.RADIUS_M)
        icons.draw(p, t.icon, QRectF(r.center().x() - 12, r.y() + 16, 24, 24), T.ACCENT if t.on or hot else T.TEXT)
        self._text(p, QRect(r.x() + 4, r.y() + 47, r.width() - 8, 20), t.title, self.f_tile, T.TEXT, Qt.AlignCenter)
        self._key(p, r.center().x() + 11, r.bottom() - 18, t.key)
        self._dot(p, t)

    def _row(self, p, t, hot):
        r = t.rect
        self._box(p, r, *self._colors(t, hot), T.RADIUS_S)
        icons.draw(p, t.icon, QRectF(r.x() + 12, r.center().y() - 7, 15, 15), T.ACCENT if t.on or hot else T.MUTED)
        right = r.right() - 10
        if t.key:
            right = self._key(p, right, r.center().y() + 1, t.key) - 8
        if t.note:
            w = QFontMetrics(self.f_small).horizontalAdvance(t.note)
            self._text(p, QRect(right - w, r.y(), w + 1, r.height()), t.note, self.f_small, T.MUTED)
            right -= w + 8
        self._text(p, QRect(r.x() + 36, r.y(), right - r.x() - 36, r.height()), t.title, self.f_tile, T.TEXT)
        self._dot(p, t)

    @staticmethod
    def _colors(t, hot):
        if hot:
            return T.ACCENT_SOFT, T.ACCENT
        return T.SURFACE_2, S.mix(T.BORDER, T.ACCENT, 0.6) if t.on else T.BORDER_SOFT

    @staticmethod
    def _box(p, r, fill, edge, radius):
        p.setPen(QPen(S.qc(edge), 1))
        p.setBrush(S.qc(fill))
        p.drawRoundedRect(QRectF(r).adjusted(0.5, 0.5, -0.5, -0.5), radius, radius)

    @staticmethod
    def _dot(p, t):
        if t.dot:
            p.setPen(QPen(S.qc(T.SURFACE), 2))
            p.setBrush(S.qc(t.dot))
            p.drawEllipse(QPointF(t.rect.right() - 3, t.rect.y() + 4), 5, 5)

    @staticmethod
    def _text(p, r, text, font, color, flags=Qt.AlignVCenter | Qt.AlignLeft):
        p.setFont(font)
        p.setPen(S.qc(color))
        p.drawText(r, flags, QFontMetrics(font).elidedText(text, Qt.ElideRight, r.width()))

    def _key(self, p, right, middle, key):
        """Клавиша, прижатая к right. Возвращает её левый край."""
        w = max(22, QFontMetrics(self.f_key).horizontalAdvance(key) + 12)
        r = QRect(right - w, middle - 10, w, 20)
        self._box(p, r, T.SURFACE, T.BORDER, 5)
        self._text(p, r, key, self.f_key, T.MUTED, Qt.AlignCenter)
        return r.x()
