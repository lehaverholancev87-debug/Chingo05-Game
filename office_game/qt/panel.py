"""Плавающее окно поверх офиса: скруглённая карточка с мягкой тенью и шапкой.

Окно — обычный дочерний виджет рабочего стола (не отдельное окно системы). Вокруг карточки
есть поле под тень: щелчки и колёсико в этом поле уходят офису, а у самого края карточки
работают как «ручки» изменения размера. Окно таскают за шапку; края прилипают к краям
стола и к соседним окнам. При открытии окно вырастает из своей середины и проявляется,
при закрытии сжимается обратно; анимацию можно прервать на полпути."""

from PySide6.QtCore import QEasingCurve, QPoint, QRect, QRectF, Qt, QVariantAnimation
from PySide6.QtGui import QFont, QLinearGradient, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QApplication, QGraphicsEffect, QHBoxLayout, QVBoxLayout, QWidget

from ..i18n import tr
from . import style as S
from . import theme as T
from .widgets import Button, IconTile, KeyCap, label

GAP = T.SP4          # отступ окон от краёв стола и друг от друга
OPEN_MS, CLOSE_MS = 220, 150
SCALE_FROM = 0.8     # размер окна в начале открытия

# иконка в шапке; у окон кода (code, code:имя) — "code"
PANEL_ICONS = {"output": "terminal", "shop": "bag", "quests": "target", "career": "trophy", "trials": "bolt", "bots": "bot",
               "help": "help", "hint": "bulb"}


class GrowEffect(QGraphicsEffect):
    """Окно во время открытия и закрытия: t=0 — уменьшено и прозрачно, t=1 — обычный вид.
    Окно рисуется один раз, дальше масштабируется готовый снимок."""

    def __init__(self, parent, t):
        super().__init__(parent)
        self.t = t
        self._pm = None
        self._off = QPoint()

    def sourceChanged(self, flags):
        if flags & QGraphicsEffect.SourceBoundingRectChanged:    # размер окна изменился: снимок устарел
            self._pm = None

    def set_t(self, t):
        self.t = max(0.0, min(1.0, t))
        self.update()

    def draw(self, p):
        if self._pm is None:
            self._off = QPoint()
            self._pm = self.sourcePixmap(Qt.LogicalCoordinates, self._off, QGraphicsEffect.NoPad)
        if self._pm.isNull():
            self._pm = None
            return
        c = self.sourceBoundingRect(Qt.LogicalCoordinates).center()
        k = SCALE_FROM + (1 - SCALE_FROM) * self.t
        p.save()
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.setOpacity(min(1.0, self.t * 1.5))        # проявляется раньше, чем дорастает
        p.translate(c)
        p.scale(k, k)
        p.translate(-c)
        p.drawPixmap(self._off, self._pm)
        p.restore()


class Panel(QWidget):
    ML, MT, MR, MB = 30, 22, 30, 40      # поля под тень вокруг карточки
    MIN_W, MIN_H = 300, 160
    BAR_H = 48
    GRIP_OUT, GRIP_IN = 7, 2             # ручки размера: снаружи и внутри края карточки
    SNAP = 8
    BAR_COLOR, FILL = T.HEADER, T.SURFACE      # верх шапки и тело окна

    animate = True                       # тесты выключают анимацию

    def __init__(self, app, name, title, width, height, key=None):
        super().__init__(app.desk)
        self.app = app
        self.name = name
        self.key = key
        self.on_show = None
        self.x = self.y = 0
        self.w, self.h = width, height
        self.placed = False
        self._shown = False
        self.active = False
        self._drag = None                # ("move" | края, точка мыши, x, y, w, h)
        self._t = 0.0                    # 0 — скрыто, 1 — показано (анимация)
        self._anim = None
        self._effect = None
        self._frame = (None, None)       # (какой край окна рисовали последним, его готовая картинка)
        self.title_dblclick = None
        self.setMouseTracking(True)
        self.setAttribute(Qt.WA_NoSystemBackground)
        QWidget.hide(self)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(self.ML + 1, self.MT + 1, self.MR + 1, self.MB + 1)
        lay.setSpacing(0)

        self.bar = QWidget(self)
        self.bar.setFixedHeight(self.BAR_H - 1)
        self.bar.setMouseTracking(True)
        bl = QHBoxLayout(self.bar)
        bl.setContentsMargins(10, 0, 10, 0)
        bl.setSpacing(6)
        self.icon = IconTile(PANEL_ICONS.get(name, "code"))
        bl.addWidget(self.icon)
        bl.addSpacing(4)
        self.lbl_title = label(title, size=10.5, weight=QFont.DemiBold)
        bl.addWidget(self.lbl_title)
        self.keycap = None
        if key:
            self.keycap = KeyCap(key)
            bl.addWidget(self.keycap)
        self._left_end = bl.count()          # сюда вставляются кнопки слева
        bl.addStretch(1)
        self.btn_close = Button("", "close", "close", tip=tr("Закрыть (Esc)"), height=28)
        self.btn_close.clicked.connect(self.hide)
        bl.addWidget(self.btn_close)
        self.bar_layout = bl
        lay.addWidget(self.bar)

        self.body = QWidget(self)
        self.body_layout = QVBoxLayout(self.body)
        self.body_layout.setContentsMargins(0, 0, 0, 0)
        self.body_layout.setSpacing(0)
        lay.addWidget(self.body, 1)
        self.title = title

    # ------------------------------------------------------------ шапка
    def set_title(self, title):
        self.title = title
        self.lbl_title.setText(title)

    def add_bar_left(self, w):
        self.bar_layout.insertWidget(self._left_end, w)
        self._left_end += 1
        return w

    def add_bar_right(self, w):
        """Кнопка справа в шапке, перед крестиком."""
        self.bar_layout.insertWidget(self.bar_layout.count() - 1, w)
        return w

    # ------------------------------------------------------------ геометрия
    def card_rect(self):
        """Карточка в координатах виджета."""
        return QRect(self.ML, self.MT, self.w, self.h)

    def _apply(self):
        if not self._shown and self._t <= 0:
            return
        self.clamp()
        self.setGeometry(self.x - self.ML, self.y - self.MT,
                         self.w + self.ML + self.MR, self.h + self.MT + self.MB)

    def clamp(self):
        ww, wh = self.app.workspace_size()
        self.w = int(max(self.MIN_W, min(self.w, ww)))
        self.h = int(max(self.MIN_H, min(self.h, wh)))
        self.x = int(max(0, min(self.x, ww - 80)))
        self.y = int(max(0, min(self.y, wh - 30)))

    # ------------------------------------------------------------ показ
    @property
    def visible(self):
        return self._shown

    def show(self, focus=True):
        if not self.placed:
            self.x, self.y, self.w, self.h = self.app.default_rect(self, self.w, self.h)
            self.placed = True
        was = self._shown
        self._shown = True
        if not was:
            if self._t <= 0:
                self._t = 0.0 if self.anim_on else 1.0
            QWidget.show(self)
            self._apply()
            self._animate_to(1.0)
        self.raise_()
        if focus:
            self.focus()
        if self.on_show:
            self.on_show()
        self.app.panels_changed()

    def hide(self):
        if not self._shown:
            return
        self._shown = False
        fw = QApplication.focusWidget()
        if fw is not None and self.isAncestorOf(fw):
            self.app.setFocus()
        self._animate_to(0.0)
        self.app.panels_changed()

    def toggle(self):
        if self._shown:
            self.hide()
        else:
            self.show()

    def focus(self):
        self.setFocus()

    @property
    def anim_on(self):
        """Анимация включена: не выключена тестами и игроком в настройках."""
        return self.animate and getattr(self.app, "animations", True)

    def _animate_to(self, target):
        if self._anim is not None:
            self._anim.stop()
            self._drop_anim()
        if not self.anim_on:
            self._set_t(target)
            self._anim_done()
            return
        if self._effect is None:
            self._effect = GrowEffect(self, self._t)
            self.setGraphicsEffect(self._effect)
        a = QVariantAnimation(self)
        a.setStartValue(float(self._t))
        a.setEndValue(float(target))
        ms = OPEN_MS if target > self._t else CLOSE_MS
        a.setDuration(max(40, int(ms * abs(target - self._t))))
        a.setEasingCurve(QEasingCurve.OutCubic if target > self._t else QEasingCurve.InCubic)
        a.valueChanged.connect(self._set_t)
        a.finished.connect(self._anim_done)
        self._anim = a
        a.start()

    def _set_t(self, v):
        self._t = float(v)
        if self._effect is not None:
            self._effect.set_t(self._t)

    def _drop_anim(self):
        """Забыть отыгравшую анимацию: сам Qt хранил бы их все, пока живо окно."""
        if self._anim is not None:
            self._anim.deleteLater()
            self._anim = None

    def _anim_done(self):
        self._drop_anim()
        if self._effect is not None:
            self.setGraphicsEffect(None)     # эффект удаляется вместе с вызовом
            self._effect = None
        if not self._shown:
            self._t = 0.0
            QWidget.hide(self)
            self.app.desk.update()
        else:
            self._t = 1.0
            self._apply()

    @property
    def opaque(self):
        """Карточка непрозрачна и стоит на месте: офис под ней можно не перерисовывать."""
        return self._shown and self._t >= 1.0 and self._anim is None

    def raise_(self):
        QWidget.raise_(self)
        self.app.set_active(self)

    def set_active(self, active):
        if active != self.active:
            self.active = active
            self.icon.set_accent(active)
            if self.keycap:
                self.keycap.set_accent(active)
            self.update()

    def destroy_panel(self):
        self._shown = False
        if self._anim is not None:
            self._anim.stop()
        self.setParent(None)
        self.deleteLater()

    # ------------------------------------------------------------ рисование
    def paintEvent(self, e):
        p = QPainter(self)
        card, rad = self.card_rect(), T.RADIUS_L
        if card.adjusted(rad, self.BAR_H + 2, -rad, -rad).contains(e.rect()):
            p.fillRect(self.rect(), S.qc(self.FILL))       # обновилось что-то внутри: рамка и тень не видны
            return
        area, k = e.rect(), self.devicePixelRatioF()
        if area == self.rect() or k != int(k):      # при дробном масштабе готовая картинка вышла бы размытой
            self._paint_frame(p, card)
            return
        # рядом живёт плоский офис: он просит один и тот же край окна каждый кадр, со второго раза край уже готов
        key = area, self.active, self.size(), k
        seen, pm = self._frame
        if key != seen:
            self._frame = key, None
            self._paint_frame(p, card)
            return
        if pm is None:
            pm = QPixmap(area.size() * k)
            pm.setDevicePixelRatio(k)
            pm.fill(Qt.transparent)
            q = QPainter(pm)
            q.translate(-area.topLeft())
            self._paint_frame(q, card)
            q.end()
            self._frame = key, pm
        p.drawPixmap(area.topLeft(), pm)

    def _paint_frame(self, p, card):
        """Тень, карточка и рамка."""
        p.setRenderHint(QPainter.Antialiasing)
        normal, active, _ = S.shadows()
        (active if self.active else normal).paint(p, card)
        r = QRectF(card).adjusted(0.5, 0.5, -0.5, -0.5)
        path = S.rounded(r, T.RADIUS_L)
        g = QLinearGradient(0, r.y(), 0, r.y() + self.BAR_H)     # шапка плавно переходит в тело окна
        g.setColorAt(0.0, S.qc(self.BAR_COLOR))
        g.setColorAt(1.0, S.qc(self.FILL))
        p.fillPath(path, g)
        p.fillRect(QRectF(r.x(), r.y() + self.BAR_H, r.width(), 1), S.qc(T.BORDER_SOFT))
        if self.active:                                          # мягкий ореол вокруг активного окна
            p.setPen(QPen(S.qc(T.ACCENT, 45), 3))
            p.setBrush(Qt.NoBrush)
            p.drawPath(S.rounded(r.adjusted(-1.5, -1.5, 1.5, 1.5), T.RADIUS_L + 1.5))
        border = S.mix(T.BORDER, T.ACCENT, 0.6) if self.active else T.BORDER
        p.setPen(QPen(S.qc(border), 1))
        p.setBrush(Qt.NoBrush)
        p.drawPath(path)

    # ------------------------------------------------------------ мышь
    def _zone(self, pos):
        """Что под точкой: None (поле тени), "card", "bar" или края для изменения размера."""
        c = self.card_rect()
        x, y = pos.x(), pos.y()
        go, gi = self.GRIP_OUT, self.GRIP_IN
        if not (c.left() - go <= x <= c.right() + go and c.top() - go <= y <= c.bottom() + go):
            return None
        edges = ""
        if y >= c.bottom() - gi:
            edges += "b"
        elif y <= c.top() + gi - 1 and y < c.top() + 1:
            edges += "t"
        if x <= c.left() + gi:
            edges += "l"
        elif x >= c.right() - gi:
            edges += "r"
        if edges:
            return edges
        if not c.contains(QPoint(x, y)):
            return None
        if y < c.top() + self.BAR_H:
            return "bar"
        return "card"

    _CURSORS = {"l": Qt.SizeHorCursor, "r": Qt.SizeHorCursor, "t": Qt.SizeVerCursor,
                "b": Qt.SizeVerCursor, "tl": Qt.SizeFDiagCursor, "br": Qt.SizeFDiagCursor,
                "bl": Qt.SizeBDiagCursor, "tr": Qt.SizeBDiagCursor}

    def mousePressEvent(self, e):
        zone = self._zone(e.position().toPoint())
        if zone is None:
            e.ignore()
            return
        self.raise_()
        if e.button() != Qt.LeftButton or zone == "card":
            e.accept()
            return
        gp = e.globalPosition().toPoint()
        self._drag = ("move" if zone == "bar" else zone, gp, self.x, self.y, self.w, self.h)
        if zone == "bar":
            self.setCursor(Qt.ClosedHandCursor)
        e.accept()

    def mouseDoubleClickEvent(self, e):
        pos = e.position().toPoint()
        if self.title_dblclick and self.lbl_title.geometry().translated(self.bar.pos()).adjusted(
                -4, -6, 4, 6).contains(pos):
            self.title_dblclick()
            e.accept()
            return
        if self._zone(pos) is None:
            e.ignore()

    def mouseMoveEvent(self, e):
        pos = e.position().toPoint()
        if self._drag:
            mode, gp0, x0, y0, w0, h0 = self._drag
            d = e.globalPosition().toPoint() - gp0
            if mode == "move":
                self.x, self.y = self._snap_move(x0 + d.x(), y0 + d.y())
            else:
                x, y, w, h = x0, y0, w0, h0
                if "r" in mode:
                    w = w0 + d.x()
                if "b" in mode:
                    h = h0 + d.y()
                if "l" in mode:
                    w = max(self.MIN_W, w0 - d.x())
                    x = x0 + w0 - w
                if "t" in mode:
                    h = max(self.MIN_H, h0 - d.y())
                    y = y0 + h0 - h
                self.x, self.y, self.w, self.h = self._snap_resize(mode, x, y, w, h)
            self._apply()
            self.app.panels_changed(moved=True)
            e.accept()
            return
        zone = self._zone(pos)
        if zone is None:
            self.unsetCursor()
            e.ignore()
            return
        cur = self._CURSORS.get(zone)
        if cur is not None:
            self.setCursor(cur)
        elif zone == "bar":
            self.setCursor(Qt.OpenHandCursor)
        else:
            self.unsetCursor()
        e.accept()

    def mouseReleaseEvent(self, e):
        if self._drag:
            self._drag = None
            zone = self._zone(e.position().toPoint())
            self.setCursor(Qt.OpenHandCursor if zone == "bar" else self._CURSORS.get(zone, Qt.ArrowCursor))
            self.app.panels_changed(moved=True)
            e.accept()
            return
        if self._zone(e.position().toPoint()) is None:
            e.ignore()

    def wheelEvent(self, e):
        if self._zone(e.position().toPoint()) is None:
            e.ignore()
        else:
            e.accept()

    def leaveEvent(self, e):
        if not self._drag:
            self.unsetCursor()

    # ------------------------------------------------------------ прилипание
    def _targets(self):
        ww, wh = self.app.workspace_size()
        xs = [GAP, ww - GAP]           # линии, к которым прилипают края окна
        ys = [GAP, wh - GAP]
        xs_gap, ys_gap = [], []        # стороны соседей с зазором GAP
        for p in self.app.panels.values():
            if p is self or not p.visible:
                continue
            xs += [p.x, p.x + p.w]
            ys += [p.y, p.y + p.h]
            xs_gap += [(p.x - GAP, "end"), (p.x + p.w + GAP, "start")]
            ys_gap += [(p.y - GAP, "end"), (p.y + p.h + GAP, "start")]
        return xs, ys, xs_gap, ys_gap

    def _best(self, cands, value):
        best = None
        for c in cands:
            d = abs(c - value)
            if d <= self.SNAP and (best is None or d < best[0]):
                best = (d, c)
        return best

    def _snap_move(self, x, y):
        xs, ys, xs_gap, ys_gap = self._targets()
        out = []
        for pos, size, lines, gaps in ((x, self.w, xs, xs_gap), (y, self.h, ys, ys_gap)):
            starts = lines + [g for g, k in gaps if k == "start"]
            ends = lines + [g for g, k in gaps if k == "end"]
            a = self._best(starts, pos)
            b = self._best(ends, pos + size)
            if a and (not b or a[0] <= b[0]):
                pos = a[1]
            elif b:
                pos = b[1] - size
            out.append(pos)
        return out[0], out[1]

    def _snap_resize(self, mode, x, y, w, h):
        xs, ys, xs_gap, ys_gap = self._targets()
        if "r" in mode:
            b = self._best(xs + [g for g, k in xs_gap if k == "end"], x + w)
            if b:
                w = b[1] - x
        if "b" in mode:
            b = self._best(ys + [g for g, k in ys_gap if k == "end"], y + h)
            if b:
                h = b[1] - y
        if "l" in mode:
            b = self._best(xs + [g for g, k in xs_gap if k == "start"], x)
            if b:
                w, x = w + (x - b[1]), b[1]
        if "t" in mode:
            b = self._best(ys + [g for g, k in ys_gap if k == "start"], y)
            if b:
                h, y = h + (y - b[1]), b[1]
        return x, y, max(self.MIN_W, w), max(self.MIN_H, h)

    # ------------------------------------------------------------ сохранение
    def layout_data(self):
        return [self.x, self.y, self.w, self.h, self._shown] if self.placed else None

    def restore(self, data):
        try:
            x, y, w, h, shown = data
            self.x, self.y, self.w, self.h = int(x), int(y), int(w), int(h)
        except (TypeError, ValueError):
            return False
        self.placed = True
        return bool(shown)
