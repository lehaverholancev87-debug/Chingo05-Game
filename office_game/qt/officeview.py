"""Рабочий стол: офис на всё окно с камерой (сдвиг и масштаб), а поверх него сводка,
подсказка о клетке под мышью и кнопки масштаба.

Офис рисует OfficeRenderer из office.py (векторно, через QPainter; баннер нового ранга
и всплывающие суммы тоже рисует он)."""

import functools
import math
import os
import random
import sys
import time

from PySide6.QtCore import QPointF, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (QBrush, QFontMetrics, QImage, QPainter, QPen, QPixmap,
                           QRegion)
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from .. import config as C
from ..i18n import language, tr
from . import style as S
from . import glview, sky, theme as T
from .office import ROOM_R, bot_color
from .moments import HAZE
from .widgets import Button, IconLabel, label

ZOOM_MIN, ZOOM_MAX = 0.6, 4.0
ZOOM_STEP = 1.15
DRAG_SLOP = 4
BUBBLE_H = 46               # реплика над головой бота: карточка встаёт выше неё
BOT_R, FIND_R = 17, 20      # как близко к боту и к монете надо попасть мышью, в единицах картинки
ORBIT_SPEED = 0.006         # радиан на пиксель, когда правой кнопкой крутят 3D-сцену
GAP = T.SP4


@functools.lru_cache(maxsize=1)
def grain(size=128):
    """Едва заметное зерно: без него на тёмном градиенте видны полосы."""
    n = size * size                     # все числа разом: те же, что по одному из Random(1).randrange(4)
    top = random.Random(1).getrandbits(96 * n).to_bytes(12 * n, "little")[3::4]
    data = bytearray(b"\xff") * (4 * n)
    data[3::4] = top.translate(bytes(b >> 5 for b in range(256)), bytes(range(128, 256)))[:n]
    return QImage(bytes(data), size, size, 4 * size, QImage.Format_ARGB32).copy()


def make_renderer():
    """Рисовальщик офиса и границы комнаты на его картинке. OFFICE_VIEW: 3d (обычно), iso или 2d."""
    view = os.environ.get("OFFICE_VIEW", "3d")
    if view == "3d":
        try:
            from .office_3d import Office3DRenderer
            r = Office3DRenderer()
            return r, r.room
        except (ImportError, RuntimeError) as e:     # нет видеокарты или OpenGL: играть всё равно можно
            print(tr("3D недоступно ({e}), офис будет плоским.", e=e), file=sys.stderr)
            os.environ["OFFICE_VIEW"] = "2d"
    if view == "iso":                                # прототип: офис в изометрии
        from .office_iso import IsoOfficeRenderer
        return IsoOfficeRenderer(), IsoOfficeRenderer.ROOM
    from . import office as O
    r = O.OfficeRenderer()
    # комната с номерами строк слева: её «Вписать» ставит в свободное место
    room = (4.0, float(O.TOP), float(O.OX + O.FLOOR_W + O.RIM), float(O.OY + O.FLOOR_H + O.RIM))
    return r, room


# ------------------------------------------------------------- плашки над офисом
class Floating(QWidget):
    """Скруглённая плашка с мягкой тенью. Поле тени прозрачно для мыши."""

    PAD = 18            # поле под тень

    def __init__(self, desk, w, h, radius=T.RADIUS_L):
        super().__init__(desk)
        self.desk = desk
        self.cw, self.ch = w, h
        self.radius = radius
        self.resize(w + 2 * self.PAD, h + 2 * self.PAD)
        self.setAttribute(Qt.WA_NoSystemBackground)
        self.setMouseTracking(True)

    def card(self):
        return QRect(self.PAD, self.PAD, self.cw, self.ch)

    def place(self, x, y):
        """x, y — левый верхний угол карточки на столе."""
        self.move(int(x) - self.PAD, int(y) - self.PAD)

    def card_pos(self):
        return self.x() + self.PAD, self.y() + self.PAD

    def paint_card(self, p, fill=T.SURFACE, border=T.BORDER):
        self.paint_shadow(p)
        r = QRectF(self.card()).adjusted(0.5, 0.5, -0.5, -0.5)
        p.setPen(QPen(S.qc(border), 1))
        p.setBrush(S.qc(fill))
        p.drawRoundedRect(r, self.radius, self.radius)
        return r

    def paint_shadow(self, p):
        S.shadows()[2].paint(p, self.card())

    def only_shadow(self, e):
        """Офис обновил только место под тенью: саму карточку рисовать не надо."""
        if e.rect().intersects(self.card()):
            return False
        self.paint_shadow(QPainter(self))
        return True

    def _outside(self, e):
        return not self.card().contains(e.position().toPoint())

    def mousePressEvent(self, e):
        e.setAccepted(not self._outside(e))

    def mouseMoveEvent(self, e):
        if self._outside(e):
            e.ignore()
        else:
            self.desk.clear_hover()
            e.accept()

    def mouseReleaseEvent(self, e):
        e.setAccepted(not self._outside(e))

    def wheelEvent(self, e):
        e.setAccepted(not self._outside(e))


class StatsCard(Floating):
    """Сводка: баланс, доход в минуту, входящие и ранг с полосой до следующего."""

    W, H = 660, 58
    INSET_X, INSET_Y = 12, 6            # поля картинки с надписями: рамка и скруглённые углы остаются снаружи
    COLS = (("money", 20, 140), ("income", 180, 100), ("inbox", 300, 86), ("rank", 410, 232))

    def __init__(self, desk):
        super().__init__(desk, self.W, self.H)
        self.v = {"money": "", "income": "", "inbox": "", "inbox_warn": False, "rank": "",
                  "bonus": "", "next": "", "frac": 0.0, "trial": False}
        self.f_cap = S.font(8.5)
        self.f_money = S.semi(14)
        self.f_val = S.semi(11.5)
        self.f_rank = S.semi(10.5)
        self.f_small = S.font(8.5)
        self._text = None               # готовая картинка с надписями
        self._text_key = None           # (язык, масштаб экрана), для которых она нарисована

    def set_values(self, **kw):
        changed = any(self.v.get(k) != v for k, v in kw.items())
        if changed:
            self.v.update(kw)
            self._text = None
            self.update()

    def paintEvent(self, e):
        if self.only_shadow(e):
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = self.paint_card(p)
        dpr = self.devicePixelRatioF()
        if dpr != int(dpr):             # при дробном масштабе картинка не ляжет точка в точку и размоется
            self._paint_text(p, r)
            return
        # плоский офис заходит под сводку и перерисовывает её каждый кадр, а надписи меняются редко
        at = self.card().adjusted(self.INSET_X, self.INSET_Y, -self.INSET_X, -self.INSET_Y)
        if self._text is None or self._text_key != (language(), dpr):
            pm = QPixmap(at.size() * dpr)
            pm.setDevicePixelRatio(dpr)
            pm.fill(S.qc(T.SURFACE))
            q = QPainter(pm)
            q.setRenderHint(QPainter.Antialiasing)
            q.translate(-at.topLeft())
            self._paint_text(q, r)
            q.end()
            self._text, self._text_key = pm, (language(), dpr)
        p.drawPixmap(at.topLeft(), self._text)

    def _paint_text(self, p, r):
        ox, oy = r.x(), r.y()
        cols = {k: (x, w) for k, x, w in self.COLS}

        def cap(key, text):
            p.setFont(self.f_cap)
            p.setPen(S.qc(T.MUTED))
            x, w = cols[key]
            p.drawText(QRectF(ox + x, oy + 9, w, 16), Qt.AlignLeft | Qt.AlignVCenter, text)

        def val(key, text, font, color):
            p.setFont(font)
            p.setPen(S.qc(color))
            x, w = cols[key]
            p.drawText(QRectF(ox + x, oy + 25, w, 24), Qt.AlignLeft | Qt.AlignVCenter, text)

        p.setPen(Qt.NoPen)
        for key in ("income", "rank"):
            x = ox + cols[key][0] - 18
            p.fillRect(QRectF(x, oy + 14, 1, self.ch - 28), S.qc(T.BORDER_SOFT))
        trial = self.v["trial"]
        cap("money", tr("Результат") if trial else tr("Баланс"))
        val("money", self.v["money"], self.f_money, T.MONEY)
        cap("income", tr("Осталось") if trial else tr("В минуту"))
        val("income", self.v["income"], self.f_val, T.TEXT)
        cap("inbox", tr("Входящие"))
        val("inbox", self.v["inbox"], self.f_val, T.WARN if self.v["inbox_warn"] else T.TEXT)
        if self.v["inbox_warn"]:
            fm = QFontMetrics(self.f_val)
            x = ox + cols["inbox"][0] + fm.horizontalAdvance(self.v["inbox"]) + 7
            p.setPen(Qt.NoPen)
            p.setBrush(S.qc(T.WARN))
            p.drawEllipse(QPointF(x, oy + 37), 3, 3)

        rx, rw = cols["rank"]
        cap("rank", tr("Испытание") if trial else tr("Ранг"))
        p.setFont(self.f_small)
        p.setPen(S.qc(T.MUTED))
        p.drawText(QRectF(ox + rx, oy + 9, rw, 16), Qt.AlignRight | Qt.AlignVCenter, self.v["next"])
        p.setFont(self.f_rank)
        p.setPen(S.qc(T.TEXT))
        p.drawText(QRectF(ox + rx, oy + 23, rw, 20), Qt.AlignLeft | Qt.AlignVCenter, self.v["rank"])
        p.setFont(self.f_small)
        p.setPen(S.qc(T.GOOD))
        p.drawText(QRectF(ox + rx, oy + 23, rw, 20), Qt.AlignRight | Qt.AlignVCenter, self.v["bonus"])
        bar = QRectF(ox + rx, oy + 45, rw, 4)
        p.setPen(Qt.NoPen)
        p.setBrush(S.qc(T.SURFACE_3))
        p.drawRoundedRect(bar, 2, 2)
        if self.v["frac"] > 0.01:
            p.setBrush(S.qc(T.ACCENT))
            p.drawRoundedRect(QRectF(bar.x(), bar.y(), max(4, rw * self.v["frac"]), 4), 2, 2)


class HoverPill(Floating):
    """Что за клетка под мышью."""

    H = 32

    def __init__(self, desk):
        super().__init__(desk, 300, self.H, radius=self.H // 2)
        self.text = ""
        self.f = S.font(9)
        self.hide()

    def set_text(self, text):
        if text != self.text:
            self.text = text
            fm = QFontMetrics(self.f)
            self.cw = fm.horizontalAdvance(text) + 40
            self.resize(self.cw + 2 * self.PAD, self.ch + 2 * self.PAD)
            self.update()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = self.paint_card(p, fill=T.HEADER)
        p.setPen(Qt.NoPen)
        p.setBrush(S.qc(T.ACCENT))
        p.drawEllipse(QPointF(r.x() + 16, r.center().y()), 3.5, 3.5)
        p.setFont(self.f)
        p.setPen(S.qc(T.TEXT))
        p.drawText(r.adjusted(28, 0, -10, 0), Qt.AlignVCenter | Qt.AlignLeft, self.text)

    def mouseMoveEvent(self, e):
        e.ignore()            # подсказка не мешает водить мышью по офису

    def mousePressEvent(self, e):
        e.ignore()


class ZoomBar(Floating):
    """Масштаб: «−», проценты, «+», «Вписать»."""

    W, H = 366, 40

    def __init__(self, desk):
        super().__init__(desk, self.W, self.H, radius=T.RADIUS_M)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(self.PAD + 5, self.PAD + 5, self.PAD + 5, self.PAD + 5)
        lay.setSpacing(2)
        self.b_out = Button("", "minus", "ghost", tip=tr("Отдалить (−)"), height=30)
        self.b_in = Button("", "plus", "ghost", tip=tr("Приблизить (+)"), height=30)
        self.lbl = QWidget()
        self.lbl.setFixedWidth(52)
        self.lbl.paintEvent = self._paint_pct
        self.pct = "100%"
        self.b_fit = Button(tr("Вписать"), "fit", "ghost", tip=tr("Вписать офис в окно (F или Home)"), height=30)
        self.b_arrange = Button(tr("Расставить"), "move", "ghost", tip=tr("Переставить столы, лотки и кофемашину (R)"),
                                height=30)
        lay.addWidget(self.b_arrange, 1)
        lay.addWidget(self._line())
        lay.addWidget(self.b_out)
        lay.addWidget(self.lbl)
        lay.addWidget(self.b_in)
        lay.addWidget(self._line())
        lay.addWidget(self.b_fit)

    def _line(self):
        sep = QWidget()
        sep.setFixedSize(9, 20)
        sep.paintEvent = lambda e, s=sep: self._paint_sep(s)
        return sep

    def _paint_sep(self, w):
        p = QPainter(w)
        p.fillRect(QRect(4, 0, 1, w.height()), S.qc(T.BORDER_SOFT))

    def _paint_pct(self, _e):
        p = QPainter(self.lbl)
        p.setFont(S.semi(9))
        p.setPen(S.qc(T.MUTED))
        p.drawText(self.lbl.rect(), Qt.AlignCenter, self.pct)

    def set_zoom(self, z):
        t = f"{round(z * 100)}%"
        if t != self.pct:
            self.pct = t
            self.lbl.update()

    def paintEvent(self, e):
        if self.only_shadow(e):
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        self.paint_card(p)


class ArrangeBar(Floating):
    """Режим расстановки: что делать, «На склад», «Как было» и «Готово»."""

    W, H = 660, 56

    def __init__(self, desk):
        super().__init__(desk, self.W, self.H, radius=T.RADIUS_M)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(self.PAD + 14, self.PAD + 7, self.PAD + 8, self.PAD + 7)
        lay.setSpacing(T.SP2)
        self.icon = IconLabel("move", T.ACCENT, 18)
        self.lbl = label("", size=9.5, wrap=True)
        self.b_store = Button(tr("На склад"), "box", "secondary", height=32, tip=tr("Убрать предмет из офиса (Delete)"))
        self.b_reset = Button(tr("Как было"), "reset", "ghost", height=32,
                              tip=tr("Вернуть столы, лотки и кофемашину на обычные места"))
        self.b_done = Button(tr("Готово"), "check", "primary", height=32)
        lay.addWidget(self.icon)
        lay.addWidget(self.lbl, 1)
        for b in (self.b_store, self.b_reset, self.b_done):
            lay.addWidget(b)
        self.hide()

    def set(self, text, warn, store):
        self.icon.set(color=T.WARN if warn else T.ACCENT)
        self.lbl.setText(text)
        self.b_store.setVisible(store)

    def paintEvent(self, e):
        if self.only_shadow(e):
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        self.paint_card(p, border=T.ACCENT)


def doing(b):
    """Чем бот занят, словами."""
    c = b.cmd
    what = c.name if c is not None and c.result is None else None
    kind = C.TASK_TYPES[b.task.kind]["name"] if b.task is not None else ""
    if b.error:
        return tr("Ошибка в программе")
    if what == "work":
        return tr("Работает: «{kind}»", kind=kind)
    if what == "drink":
        return tr("Пьёт кофе")
    if b.task is not None:
        return tr("Несёт «{kind}» на отправку", kind=kind) if b.task.done else tr("Несёт «{kind}» к столу", kind=kind)
    return tr("Без задачи") if c is not None else tr("Ждёт программу")


class BotCard(Floating):
    """Карточка бота, по которому щёлкнули: чем занят, энергия, кофе, цвет и код."""

    W, H = 292, 118
    BAR_Y = 62

    def __init__(self, desk):
        super().__init__(desk, self.W, self.H)
        self.bot_id = None
        self.frac = 1.0                 # доля энергии
        lay = QVBoxLayout(self)
        lay.setContentsMargins(self.PAD + 14, self.PAD + 8, self.PAD + 10, self.PAD + 12)
        lay.setSpacing(0)
        head = QHBoxLayout()
        head.setSpacing(T.SP2)
        self.picture = IconLabel("bot", T.ACCENT, 28)
        names = QVBoxLayout()
        names.setSpacing(0)
        self.lbl_name = label("", size=11)
        self.lbl_doing = label("", "muted", size=9)
        names.addWidget(self.lbl_name)
        names.addWidget(self.lbl_doing)
        self.b_close = Button("", "close", "ghost", tip=tr("Закрыть"), height=26)
        self.b_close.clicked.connect(self.hide)
        head.addWidget(self.picture)
        head.addLayout(names, 1)
        head.addWidget(self.b_close, 0, Qt.AlignTop)
        lay.addLayout(head)
        lay.addStretch(1)
        row = QHBoxLayout()
        row.setSpacing(T.SP1)
        self.b_treat = Button(tr("Угостить"), "cup", "secondary", tip=tr("Чашка кофе: четверть запаса энергии"))
        self.b_color = Button(tr("Цвет"), "pen", "ghost", tip=tr("Перекрасить робота"))
        self.b_code = Button(tr("Код"), "code", "ghost", tip=tr("Открыть программу этого бота"))
        self.b_treat.clicked.connect(lambda: desk.app.treat_bot(self.bot_id))
        self.b_color.clicked.connect(lambda: desk.app.show_bot_colors(self.bot_id))
        self.b_code.clicked.connect(lambda: desk.app.show_bot_code(self.bot_id))
        row.addWidget(self.b_treat, 1)
        row.addWidget(self.b_color)
        row.addWidget(self.b_code)
        lay.addLayout(row)
        self.hide()

    def open(self, bot_id, x, y):
        """Показать карточку над точкой (x, y) стола, а если сверху нет места, то под ней."""
        self.bot_id = bot_id
        if not self.refresh():
            return
        ww, wh = self.desk.size_wh()
        left, right = self.desk.edge_insets(band=(y - self.H, y))
        lo, hi = left + GAP, ww - right - self.W - GAP
        top = y - self.H - BUBBLE_H * self.desk.cam_z
        if top < self.desk.fit_top():
            top = y + 70 * self.desk.cam_z
        self.place(max(lo, min(hi, x - self.W / 2)) if hi > lo else max(0, min(ww - self.W, x - self.W / 2)),
                   max(GAP, min(wh - self.H - GAP, top)))
        self.show()
        self.raise_()

    def refresh(self):
        """Обновить надписи. False: такого бота в этом офисе нет."""
        w = self.desk.app.world
        with w.lock:
            b = next((b for b in w.bots if b.id == self.bot_id), None)
            if b is None:
                self.hide()
                return False
            what, color = doing(b), b.color
            frac = max(0.0, min(1.0, b.energy / w.max_energy))
            wait = w.treat_wait(b.id)
        self.picture.set(color=bot_color(color))
        self.lbl_name.setText(tr("Бот {n}", n=self.bot_id))
        self.lbl_doing.setText(what)
        self.b_treat.setText(tr("Кофе через {n} с", n=wait) if wait else tr("Угостить"))
        self.b_treat.setEnabled(wait == 0)
        if frac != self.frac:
            self.frac = frac
            self.update()
        return True

    def paintEvent(self, e):
        if self.only_shadow(e):
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = self.paint_card(p)
        bar = QRectF(r.x() + 14, r.y() + self.BAR_Y - 6, r.width() - 28, 5)
        p.setPen(Qt.NoPen)
        p.setBrush(S.qc(T.SURFACE_3))
        p.drawRoundedRect(bar, 2.5, 2.5)
        if self.frac > 0:
            p.setBrush(S.qc(T.GOOD if self.frac > 0.5 else T.WARN if self.frac > 0.2 else T.BAD))
            p.drawRoundedRect(QRectF(bar.x(), bar.y(), max(5, bar.width() * self.frac), 5), 2.5, 2.5)


# ------------------------------------------------------------- рабочий стол
class OfficeView(QWidget):
    presented = Signal()                # кадр офиса показан

    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.renderer, self.room = make_renderer()
        self.WW, self.WH = float(self.renderer.WORLD_W), float(self.renderer.WORLD_H)
        self.cam_z, self.cam_cx, self.cam_cy, self.cam_fit = 1.0, self.WW / 2, self.WH / 2, True
        self.hover_cell = None
        self.mouse_xy = None
        self._pan = None
        self._orbit = None              # (x, y мыши, поворот, наклон) в начале вращения сцены
        self.frac = 1.0
        self.t0 = time.perf_counter()
        self.paint_times = []
        self._live = QRect()            # где в прошлом кадре что-то двигалось
        self.hover_mark = None          # предмет за краем поля под мышью: "shop", "sign" или None
        self.arranging = False          # режим расстановки
        self.held = None                # (что, номер) предмета в руке
        self._grab = None               # (x, y мыши, тащат ли уже): предмет взяли этим нажатием
        self._why = ""                  # почему сюда не поставить
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.ClickFocus)
        self.setAttribute(Qt.WA_OpaquePaintEvent)
        self._bg = None                 # картинка фона
        self._bg_key = None             # (размер, масштаб экрана), для которых она построена

        self.stats = StatsCard(self)
        self.hover_pill = HoverPill(self)
        self.zoombar = ZoomBar(self)
        self.card = BotCard(self)
        self.arrange_bar = ArrangeBar(self)
        self.arrange_bar.b_done.clicked.connect(self.stop_arranging)
        self.arrange_bar.b_reset.clicked.connect(self.reset_places)
        self.arrange_bar.b_store.clicked.connect(self.store_held)
        self.zoombar.b_arrange.clicked.connect(lambda: self.stop_arranging() if self.arranging else self.start_arranging())
        self.zoombar.b_out.clicked.connect(lambda: self.zoom_by(1 / ZOOM_STEP))
        self.zoombar.b_in.clicked.connect(lambda: self.zoom_by(ZOOM_STEP))
        self.zoombar.b_fit.clicked.connect(self.fit_view)
        self.scene = None               # слой, где кадр показывает сама видеокарта
        if self.can_orbit() and glview.usable(self.renderer.dev):
            self.scene = glview.SceneView(self)
            self.scene.setGeometry(self.rect())
            self.scene.frameSwapped.connect(self.presented)

    def update(self, *area):
        if self.scene is not None:
            self.scene.update()         # кадр видеокарта рисует целиком, плашки над ним не трогает
        else:
            super().update(*area)

    def touch(self):
        """Вид изменился. Пока идёт игра, это покажет её следующий кадр: лишний не нужен."""
        timer = getattr(self.app, "timer", None)
        if self.scene is None or timer is None or not timer.isActive():
            self.update()

    # ------------------------------------------------------------ камера
    def size_wh(self):
        return max(1, self.width()), max(1, self.height())

    def origin(self):
        ww, wh = self.size_wh()
        return ww / 2 - self.cam_cx * self.cam_z, wh / 2 - self.cam_cy * self.cam_z

    def screen_to_world(self, sx, sy):
        ox, oy = self.origin()
        return (sx - ox) / self.cam_z, (sy - oy) / self.cam_z

    def world_rect(self):
        """Офис на экране (QRect), с запасом в пиксель на сглаживание."""
        ox, oy = self.origin()
        z = self.cam_z
        return QRect(math.floor(ox) - 2, math.floor(oy) - 2, math.ceil(self.WW * z) + 5,
                     math.ceil(self.WH * z) + 5)

    def load_camera(self, cam):
        if not isinstance(cam, dict) or cam.get("view", "2d") != self.view_name():
            return                      # камера от другого вида: её координаты здесь ничего не значат
        try:
            z, cx, cy = float(cam["zoom"]), float(cam["cx"]), float(cam["cy"])
        except (KeyError, TypeError, ValueError):
            return
        if not all(math.isfinite(v) for v in (z, cx, cy)):
            return
        self.cam_z = max(ZOOM_MIN, min(ZOOM_MAX, z))
        self.cam_cx = max(0.0, min(self.WW, cx))
        self.cam_cy = max(0.0, min(self.WH, cy))
        self.cam_fit = bool(cam.get("fit", False))
        turn, pitch = cam.get("turn"), cam.get("pitch")
        if self.can_orbit() and all(isinstance(v, (int, float)) and math.isfinite(v) for v in (turn, pitch)):
            self.orbit_to(turn, pitch)

    def camera_data(self):
        data = {"zoom": round(self.cam_z, 4), "cx": round(self.cam_cx, 1), "cy": round(self.cam_cy, 1),
                "fit": self.cam_fit}
        if self.can_orbit():
            data.update(view="3d", turn=round(self.renderer.turn, 4), pitch=round(self.renderer.pitch, 4))
        return data

    def can_orbit(self):
        return hasattr(self.renderer, "set_view")

    def view_name(self):
        return "3d" if self.can_orbit() else "2d"

    def orbit_to(self, turn, pitch):
        self.renderer.set_view(turn, pitch)
        self.room = self.renderer.room

    def check_gpu(self):
        """Кадры на экран идут без ответа видеокарты, поэтому изредка спрашиваем, жива ли она."""
        if self.scene is not None and not self.renderer.dev.alive():
            self._drop_3d()

    def _drop_3d(self):
        """Видеокарта перестала отвечать: дальше рисуем плоский офис."""
        os.environ["OFFICE_VIEW"] = "2d"
        self._orbit = None
        if self.scene is not None:
            self.scene.hide()
            self.scene.deleteLater()
            self.scene = None
        self.renderer, self.room = make_renderer()
        self.WW, self.WH = float(self.renderer.WORLD_W), float(self.renderer.WORLD_H)
        self._show_ghost()
        self.fit_view()

    def edge_insets(self, band=None):
        ww, _ = self.size_wh()
        left = right = 0
        for p in self.app.panels.values():
            if not p.visible or (not band and getattr(p, "rolled", False)):
                continue                    # шапка свёрнутого кода места почти не занимает
            if band and (p.y >= band[1] or p.y + p.h <= band[0]):
                continue
            if p.x <= 2 * GAP:
                left = max(left, p.x + p.w)
            elif p.x + p.w >= ww - 2 * GAP:
                right = max(right, ww - p.x)
        return left, right

    def fit_insets(self):
        ww, _ = self.size_wh()
        left, right = self.edge_insets()
        if ww - left - right < ww / 2:
            return 0, 0
        return left, right

    def fit_top(self):
        return GAP + StatsCard.H + T.SP3

    def fit_bottom(self):
        return GAP + ZoomBar.H + T.SP2

    def fit_camera(self):
        ww, wh = self.size_wh()
        left, right = self.fit_insets()
        rl, rt, rr, rb = self.room
        top, bottom = self.fit_top(), self.fit_bottom()
        avail_w = max(50, ww - left - right - 2 * GAP)
        avail_h = max(50, wh - top - bottom)
        z = min(avail_w / (rr - rl), avail_h / (rb - rt))
        self.cam_z = max(ZOOM_MIN, min(ZOOM_MAX, z))
        self.cam_cx = (rl + rr) / 2 - (left - right) / 2 / self.cam_z
        self.cam_cy = (rt + rb) / 2 - (top - bottom) / 2 / self.cam_z
        self._camera_changed()

    def clamp_camera(self):
        ww, wh = self.size_wh()
        z = self.cam_z
        keep = 120
        rl, rt, rr, rb = self.room
        lo_x, hi_x = rl + (keep - ww / 2) / z, rr - (keep - ww / 2) / z
        lo_y, hi_y = rt + (keep - wh / 2) / z, rb - (keep - wh / 2) / z
        self.cam_cx = max(min(lo_x, hi_x), min(max(lo_x, hi_x), self.cam_cx))
        self.cam_cy = max(min(lo_y, hi_y), min(max(lo_y, hi_y), self.cam_cy))
        self._camera_changed()

    def _camera_changed(self):
        self.zoombar.set_zoom(self.cam_z)
        self.card.hide()                # бот на экране уже в другом месте
        if self.mouse_xy:
            self.pick_cell(*self.mouse_xy)
        self.touch()

    def fit_view(self):
        if self.can_orbit():
            from .office_3d import PITCH, TURN
            self.orbit_to(TURN, PITCH)
        self.cam_fit = True
        self.fit_camera()

    def zoom_by(self, factor, at=None):
        ww, wh = self.size_wh()
        sx, sy = at if at else (ww / 2, wh / 2)
        u, v = self.screen_to_world(sx, sy)
        z = max(ZOOM_MIN, min(ZOOM_MAX, self.cam_z * factor))
        if abs(z - self.cam_z) < 1e-6:
            return
        self.cam_z = z
        self.cam_cx = u - (sx - ww / 2) / z
        self.cam_cy = v - (sy - wh / 2) / z
        self.cam_fit = False
        self.clamp_camera()

    def relayout(self):
        """Окна открыли, закрыли или сдвинули: переставить плашки и, если надо, вписать офис."""
        self.layout_overlays()
        if self.cam_fit:
            self.fit_camera()
        else:
            self.clamp_camera()

    # ------------------------------------------------------------ плашки
    def layout_overlays(self):
        ww, wh = self.size_wh()
        left, right = self.edge_insets(band=(GAP, GAP + StatsCard.H + T.SP2))
        free = ww - left - right
        sw = StatsCard.W
        if free >= sw + 2 * T.SP2:
            sx = left + (free - sw) // 2
        else:
            sx = (ww - sw) // 2
        sx = max(GAP, min(sx, ww - sw - GAP))
        self.stats.place(sx, GAP)
        # масштаб справа внизу, подсказка о клетке — по центру низа свободной полосы
        bl, br = self.edge_insets(band=(wh - GAP - ZoomBar.H, wh - GAP))
        self.zoombar.place(ww - br - ZoomBar.W - GAP if ww - br - ZoomBar.W - GAP > bl + GAP else
                           ww - ZoomBar.W - GAP, wh - ZoomBar.H - GAP)
        ab, aw = self.arrange_bar, ArrangeBar.W
        left, right = self.edge_insets(band=(wh - 2 * GAP - ZoomBar.H - ab.H, wh - GAP - ZoomBar.H))
        ax = left + (ww - left - right - aw) // 2 if ww - left - right > aw + 2 * GAP else (ww - aw) // 2
        ab.place(max(0, ax), wh - 2 * GAP - ZoomBar.H - ab.H)
        hp = self.hover_pill
        free_l, free_r = bl, ww - br
        hx = free_l + (free_r - free_l - hp.cw) // 2
        zx = self.zoombar.card_pos()[0]
        if hx + hp.cw > zx - T.SP2:
            hx = zx - T.SP2 - hp.cw
        hp.place(max(GAP, hx), wh - GAP - ZoomBar.H + (ZoomBar.H - HoverPill.H) // 2)

    def background(self):
        if self._bg_key != (self.size(), self.devicePixelRatioF(), self.sky()):
            self._build_bg()
        return self._bg

    def sky(self):
        """Какой фон выбран. Во время испытания он тот же, что и дома."""
        home = getattr(self.app, "home", None)
        return home.looks["sky"] if home is not None else C.PLAIN["sky"]

    def sky_view(self):
        """Куда смотрит камера, для слоёв неба (sky.shift)."""
        (ox, oy), (ww, wh), z = self.origin(), self.size_wh(), self.cam_z
        rl, rt, rr, rb = self.room
        x, y = (ox + (rl + rr) / 2 * z) / ww - 0.5, (oy + (rt + rb) / 2 * z) / wh - 0.5
        turn = pitch = 0.0
        if self.can_orbit():
            from .office_3d import PITCH, TURN
            turn, pitch = math.sin(self.renderer.turn - TURN), self.renderer.pitch - PITCH
        near = math.log(z / ZOOM_MIN) / math.log(ZOOM_MAX / ZOOM_MIN)
        return math.tanh(1.6 * x), math.tanh(1.6 * y), turn, max(-1.0, min(1.0, pitch)), near

    def sky_time(self):
        """Время для дрейфа облаков или None, если анимации выключены."""
        return time.perf_counter() - self.t0 if getattr(self.app, "animations", True) else None

    def _build_bg(self):
        """Выбранное небо (sky.py) в размер окна."""
        w, h = max(1, self.width()), max(1, self.height())
        dpr = self.devicePixelRatioF()
        pm = QPixmap(int(w * dpr), int(h * dpr))
        pm.setDevicePixelRatio(dpr)
        p = QPainter(pm)
        full = QRectF(0, 0, w, h)
        sky.paint(p, self.sky(), w, h)
        p.fillRect(full, QBrush(grain()))
        p.end()
        self._bg = pm
        self._bg_key = (self.size(), dpr, self.sky())

    def resizeEvent(self, e):
        if self.scene is not None:
            self.scene.setGeometry(self.rect())
        self.app.on_desk_resized()
        self.relayout()

    # ------------------------------------------------------------ наведение
    def pick_cell(self, sx, sy):
        x, y = self.screen_to_world(sx, sy)
        cell = self.renderer.cell_at(x, y)
        if cell is not None:
            cell = (int(cell[0]), int(cell[1]))
        mark = self.renderer.landmark_at(x, y) if cell is None else None
        if (cell, mark) != (self.hover_cell, self.hover_mark):
            self.hover_cell, self.hover_mark = cell, mark
            if self.held is None:
                self._why = ""
            self._show_ghost()
            self.update_hover()
            self.touch()

    def thing_under(self, sx, sy):
        """(что, номер) предмета под мышью. В 3D высокий предмет видно и над соседней клеткой."""
        w, at = self.app.world, self.screen_to_world(sx, sy)
        cell = self.renderer.cell_at(*at)
        with w.lock:
            hit = w.thing_at(*cell) if cell else None
            things = w.things()
        if hit is not None or not self.can_orbit():
            return hit
        near = []
        for what, i, x, y in things:
            x0, y0 = self.renderer.project(x + 0.5, y + 0.4, 0.2)
            x1, y1 = self.renderer.project(x + 0.5, y + 0.4, 0.8)
            k = max(0.0, min(1.0, ((at[0] - x0) * (x1 - x0) + (at[1] - y0) * (y1 - y0)) /
                             ((x1 - x0) ** 2 + (y1 - y0) ** 2 or 1)))
            near.append((self._to_picture(sx, sy, x0 + (x1 - x0) * k, y0 + (y1 - y0) * k), what, i))
        best = min(near, default=None)
        return best[1:] if best and best[0] <= BOT_R else None

    def _to_picture(self, sx, sy, x, y):
        """Расстояние от мыши до точки картинки, в единицах картинки."""
        mx, my = self.screen_to_world(sx, sy)
        return math.hypot(mx - x, my - y)

    def target(self, sx, sy):
        """На что можно нажать в этой точке: (что, номер бота или предмета либо None), иначе None."""
        w = self.app.world
        cell = self.renderer.cell_at(*self.screen_to_world(sx, sy))
        with w.lock:
            bots = {b.id: (b.x, b.y) for b in w.bots}
            find, desk = w.find, w.desk_at(*cell) if cell else None
            worker = desk.user.id if desk is not None and desk.user is not None else None
        if find and (cell == (find["x"], find["y"]) or
                     self._to_picture(sx, sy, *self.renderer.find_at(find)) <= FIND_R):
            return "find", None
        near = []
        for i, (x0, y0, x1, y1) in self.renderer.spots.items():
            if i in bots:                       # расстояние до бота: до отрезка от ног к макушке
                mx, my = self.screen_to_world(sx, sy)
                dx, dy = x1 - x0, y1 - y0
                k = max(0.0, min(1.0, ((mx - x0) * dx + (my - y0) * dy) / (dx * dx + dy * dy or 1)))
                near.append((self._to_picture(sx, sy, x0 + dx * k, y0 + dy * k), i))
        if near and min(near)[0] <= BOT_R:
            return "bot", min(near)[1]
        if worker is not None:
            return "bot", worker
        with w.lock:
            if cell in w.free_slots():
                return "slot", None
        mark = self.renderer.landmark_at(*self.screen_to_world(sx, sy)) if cell is None else None
        return (mark, None) if mark else self.thing_under(sx, sy)

    def hint(self, target):
        """Что будет, если нажать."""
        what, bot = target
        w = self.app.world
        if what == "find":
            return tr("подобрать монету")
        if what == "bot":
            return tr("подбодрить бота {n}", n=bot)
        if what in ("slot", "shop"):
            return tr("открыть магазин")
        if what == "outbox":
            return tr("открыть карьеру")
        if what == "sign":
            return tr("переименовать компанию")
        if what == "desk":
            return tr("постучать по компьютеру")
        if what == "decor":
            return tr("потрогать")
        if not w.HELP:
            return ""
        if what == "coffee":
            i = w.thirsty()
            return "" if i is None else tr("угостить бота {n}", n=i)
        wait = w.call_wait()
        if wait is None:
            return ""
        return tr("клиент ответит через {n} с", n=wait) if wait else tr("позвать клиента")

    def refresh_hover(self):
        """Боты ходят и без мыши: раз в несколько кадров сверяем подсказку, курсор и карточку."""
        if self.hover_cell or self.hover_mark:
            self.update_hover()
        if self.arranging:
            self._show_ghost()
        self._update_cursor()
        if self.card.isVisible():
            self.card.refresh()

    def _update_cursor(self):
        if self._pan or self._orbit:
            return
        if self.arranging:
            over = self.held or self.mouse_xy and self.thing_under(*self.mouse_xy)
            self.setCursor(Qt.ClosedHandCursor if self.held else Qt.OpenHandCursor if over else Qt.ArrowCursor)
            return
        if self.mouse_xy and self.target(*self.mouse_xy):
            self.setCursor(Qt.PointingHandCursor)
        else:
            self.unsetCursor()

    def burst(self, kind, x, y, bot_id=None, color=T.GOLD):
        """Показать искры в клетке: игрок что-то сделал мышью."""
        self.renderer.moments.add(kind, x, y, time.perf_counter() - self.t0, bot_id, color)
        self.touch()

    def clear_hover(self):
        self.mouse_xy = None
        self.unsetCursor()
        if self.hover_cell is not None or self.hover_mark is not None:
            self.hover_cell = self.hover_mark = None
            self._show_ghost()
            self.touch()
        self.hover_pill.hide()

    def update_hover(self):
        if self.hover_mark and not self.arranging:
            name = tr("Магазин") if self.hover_mark == "shop" else tr("Вывеска «{name}»", name=self.app.home.company_name)
            self._show_pill(name + tr("   ·   щелчок: {action}", action=self.hint((self.hover_mark, None))))
            return
        if not self.hover_cell:
            self.hover_pill.hide()
            return
        x, y = self.hover_cell
        w = self.app.world
        what = tr("пол")
        with w.lock:
            thing, slot = w.thing_at(x, y), (x, y) in w.free_slots()
        if thing:
            kind, i = thing
            if kind == "desk":
                what = tr("стол «{kind}»: bot.work()", kind=C.TASK_TYPES[w.desks[i].kind]["name"])
            elif kind == "decor":
                what = self.thing_name(*thing)
            else:
                what = {"inbox": tr("«Входящие»: bot.take()"), "outbox": tr("«Отправка»: bot.deliver()"),
                        "coffee": tr("кофемашина: bot.drink()")}[kind]
        elif slot:
            what = tr("место под новый стол")
        with w.lock:
            bots = [str(b.id) for b in w.bots if (b.x, b.y) == (x, y)]
        extra = tr("   ·   боты: {bots}", bots=", ".join(bots)) if bots else ""
        target = self.target(*self.mouse_xy) if self.mouse_xy else None
        action = self.hint(target) if target and not self.arranging else ""
        if action:
            extra += tr("   ·   щелчок: {action}", action=action)
        self._show_pill(tr("Клетка ({x}, {y}) — {what}{extra}", x=x, y=y, what=what, extra=extra))

    def _show_pill(self, text):
        self.hover_pill.set_text(text)
        if not self.hover_pill.isVisible():
            self.hover_pill.show()
        self.layout_overlays()

    # ------------------------------------------------------------ расстановка
    def thing_name(self, what, i):
        w = self.app.world
        if what == "desk":
            return tr("стол «{kind}»", kind=C.TASK_TYPES[w.desks[i].kind]["name"])
        if what == "decor":
            return C.DECOR_BY_KEY[w.decor[i]["key"]]["title"]
        return {"inbox": tr("«Входящие»"), "outbox": tr("«Отправка»"), "coffee": tr("кофемашина")}[what]

    def start_arranging(self, held=None):
        """Включить режим расстановки, held: предмет, который сразу в руке. False: идёт испытание."""
        if self.app.trial is not None:
            self.app.sounds.play("deny")
            self.app.log(tr("Во время испытания мебель не двигают"), "warn")
            return False
        self.arranging, self.held, self._grab, self._why = True, held, None, ""
        self.card.hide()
        self.arrange_bar.show()
        self.arrange_bar.raise_()
        self.layout_overlays()
        self._show_ghost()
        self.touch()
        return True

    def stop_arranging(self):
        if self.arranging:
            self.arranging, self.held, self._grab = False, None, None
            self.arrange_bar.hide()
            self._show_ghost()
            self._update_cursor()
            self.touch()

    def arrange_escape(self):
        """Esc: сначала выпустить предмет, потом выйти из режима."""
        if self.held:
            self._release()
        else:
            self.stop_arranging()

    def _release(self):
        self.held, self._grab = None, None
        self._show_ghost()
        self._update_cursor()
        self.touch()

    def _show_ghost(self):
        """Рисовальщику: где показать предмет в руке и можно ли его туда поставить. И подпись в плашке."""
        r, w = self.renderer, self.app.world
        r.preview_grid, r.ghost = self.arranging, None
        if not self.arranging:
            return
        why = self._why
        if self.held:
            what, i = self.held
            if self.hover_cell:
                with w.lock:
                    why = w.can_place(what, i, *self.hover_cell) or ""
                r.ghost = (what, i, *self.hover_cell, not why)
            name = self.thing_name(what, i)
            text = f"{name}: {why}" if why else tr("{name}: щёлкните по свободной клетке", name=name)
        else:
            text = why or tr("Возьмите предмет мышью и поставьте, куда хотите")
        self.arrange_bar.set(text[:1].upper() + text[1:], bool(why), bool(self.held and self.held[0] == "decor"))

    def _refuse(self, why):
        self._why = why
        self.app.sounds.play("deny")
        self._show_ghost()

    def _take_thing(self, sx, sy):
        """Взять предмет под мышью. False: там пусто."""
        w, hit = self.app.world, self.thing_under(sx, sy)
        if hit is None:
            return False
        what, i = hit
        with w.lock:
            x, y = next((x, y) for k, n, x, y in w.things() if (k, n) == hit)
            why = w.can_place(what, i, x, y)            # за столом могут работать
        if why:
            self._refuse(why)
            return True
        self.held, self._why, self._grab = hit, "", (sx, sy, False)
        self.app.sounds.play("take")
        self.poke(what, i)
        self._show_ghost()
        self._update_cursor()
        return True

    def drop(self):
        """Поставить предмет в клетку под мышью. True, если он встал."""
        if not self.held or not self.hover_cell:
            return False
        what, i = self.held
        ok, why = self.app.world.move_thing(what, i, *self.hover_cell)
        if not ok:
            self._refuse(why)
            return False
        self._why = ""
        self.app.sounds.play("desk")
        self.burst("desk", *self.hover_cell)
        self._release()
        self.poke(what, i)
        self.app.things_moved(what)
        return True

    def store_held(self):
        if self.held and self.held[0] == "decor":
            self.app.world.store_decor(self.held[1])
            self.app.sounds.play("close")
            self._release()
            self.app.things_moved("decor")

    def reset_places(self):
        if self.app.world.default_places():
            self._why = ""
            self._release()
            self.app.sounds.play("desk")
            self.app.things_moved("desk")
        else:
            self._refuse(tr("За столом сейчас работают"))

    def poke(self, what, i=0):
        """Предмет отзывается на щелчок."""
        self.renderer.poke(what, i or 0, time.perf_counter() - self.t0)
        self.touch()

    # ------------------------------------------------------------ мышь
    def mousePressEvent(self, e):
        b = e.button()
        pos = e.position()
        if self.arranging and b == Qt.LeftButton and not self.held:
            self.mouse_xy = pos.x(), pos.y()
            self.pick_cell(*self.mouse_xy)
            if self._take_thing(*self.mouse_xy):
                self.app.desk_clicked()
                return
        if b == Qt.RightButton and self.can_orbit():
            self._orbit = (pos.x(), pos.y(), self.renderer.turn, self.renderer.pitch)
            self.setCursor(Qt.SizeAllCursor)
        elif b in (Qt.LeftButton, Qt.RightButton, Qt.MiddleButton):
            self._pan = (b, pos.x(), pos.y(), self.cam_cx, self.cam_cy, b != Qt.LeftButton)
            if b != Qt.LeftButton:
                self.setCursor(Qt.ClosedHandCursor)
        self.app.desk_clicked()

    def mouseMoveEvent(self, e):
        pos = e.position()
        self.mouse_xy = (pos.x(), pos.y())
        if self._orbit:
            x0, y0, turn, pitch = self._orbit
            self.orbit_to(turn - (pos.x() - x0) * ORBIT_SPEED, pitch + (pos.y() - y0) * ORBIT_SPEED)
            self.cam_fit = False
            self.clamp_camera()
            return
        if self._grab:
            x0, y0, moved = self._grab
            if not moved and abs(pos.x() - x0) + abs(pos.y() - y0) >= DRAG_SLOP:
                self._grab = x0, y0, True
        if self._pan:
            b, x0, y0, cx, cy, started = self._pan
            if not started:
                if abs(pos.x() - x0) + abs(pos.y() - y0) < DRAG_SLOP:
                    return
                self._pan = (b, x0, y0, cx, cy, True)
                self.setCursor(Qt.ClosedHandCursor)
            self.cam_cx = cx - (pos.x() - x0) / self.cam_z
            self.cam_cy = cy - (pos.y() - y0) / self.cam_z
            self.cam_fit = False
            self.clamp_camera()
            return
        self.pick_cell(pos.x(), pos.y())
        self._update_cursor()

    def mouseReleaseEvent(self, e):
        if self._grab and e.button() == Qt.LeftButton:
            moved, self._grab = self._grab[2], None
            self.mouse_xy = e.position().x(), e.position().y()
            self.pick_cell(*self.mouse_xy)              # ставим туда, где отпустили, а не где мышь видели в последний раз
            if moved and not self.drop():               # отпустили там, где нельзя: предмет остаётся на месте
                why = self._why
                self._release()
                self._why = why
                self._show_ghost()
            return
        if self._pan or self._orbit:
            click = self._pan and self._pan[0] == Qt.LeftButton and not self._pan[-1]
            self._pan = self._orbit = None
            self.unsetCursor()
            if click:
                self.click(e.position().x(), e.position().y())

    def click(self, sx, sy):
        """Щёлкнули по офису: сделать то, что обещала подсказка."""
        self.mouse_xy = sx, sy
        self.pick_cell(sx, sy)
        if self.arranging:
            self.drop()
            return
        target = self.target(sx, sy)
        self.card.hide()
        if target is None:
            return
        what, bot = target
        app = self.app
        if what == "bot":
            app.cheer_bot(bot)
            with app.world.lock:                        # работает за столом: дрогнет и стол
                at = next((n for n, d in enumerate(app.world.desks) if d.user is not None and d.user.id == bot), None)
            if at is not None:
                self.poke("desk", at)
            x0, y0, x1, y1 = self.renderer.spots.get(bot, (*self.screen_to_world(sx, sy),) * 2)
            ox, oy = self.origin()
            self.card.open(bot, ox + x1 * self.cam_z, oy + min(y0, y1) * self.cam_z)
        else:
            if what not in ("find", "slot"):
                self.poke(what, bot)
            {"find": app.pick_find, "inbox": lambda: app.call_client(bot), "coffee": app.treat_thirsty,
             "slot": app.panels["shop"].show, "outbox": app.show_career, "shop": app.show_shop,
             "sign": app.ask_company, "desk": lambda: app.sounds.play("click"),
             "decor": lambda: app.sounds.play("click")}[what]()
        self.refresh_hover()

    def leaveEvent(self, e):
        if not self._pan and not self._orbit and not self._grab:
            self.clear_hover()

    def wheelEvent(self, e):
        d = e.angleDelta().y()
        if not d:
            return
        steps = max(-3.0, min(3.0, d / 120))
        pos = e.position()
        self.zoom_by(ZOOM_STEP ** steps, at=(pos.x(), pos.y()))

    # ------------------------------------------------------------ кадр
    def live_rect(self):
        """Где на экране сейчас что-то движется (QRect). Вокруг 3D-острова пусто: пока там нет
        реплик, монет и баннера, перерисовывать пустоту и плашки над ней незачем."""
        w = self.app.world
        if self.renderer.moments.arrivals:
            return self.rect()                  # корабль с новым ботом прилетает из-за края экрана
        if not self.can_orbit() or w.banner:
            return self.world_rect()
        project = self.renderer.project
        l, t, r, b = self.room
        bots = list(w.bots)
        up = 32 if any(bot.energy <= 0 for bot in bots) else 12         # «Zz» взлетает выше значков
        for x in (0, C.GRID_W):                 # бот на краю поля: антенна, полоска энергии, значки
            for y in (0, C.GRID_H):
                px, py = project(x, y, 1.45)
                l, t, r, b = min(l, px - 32), min(t, py - up), max(r, px + 32), max(b, py)
        moments = self.renderer.moments
        if moments.on:
            if any(m.kind == "firework" for m in moments.live):
                return self.rect()              # салют взлетает выше острова
            x0, y0, x1, y1, top = HAZE
            for x in (x0, x1):                  # бабочки, огоньки, дым и искры
                for y in (y0, y1):
                    px, py = project(x, y, top)
                    l, t, r, b = min(l, px), min(t, py), max(r, px), max(b, py)
        for bot in bots:                        # реплики над головами
            if bot.speech and bot.speech_until >= w.tick:
                c, half = bot.cmd, 60 + 6 * len(bot.speech)
                cells = [(bot.x, bot.y)] + ([c.data[2:]] if c and c.name == "move" and c.data else [])
                for x, y in cells:
                    px, py = project(x + 0.5, y + 0.5, 1.45)
                    l, t, r = min(l, px - half), min(t, py - 80), max(r, px + half)
        for f in list(w.floaters):              # монеты и «+$» над «Отправкой» и находкой
            px, py = project(f["x"] + 0.5, f["y"] + 0.5)
            l, t, r, b = min(l, px - 130), min(t, py - 180), max(r, px + 130), max(b, py + 80)
        ox, oy = self.origin()
        z = self.cam_z
        return QRectF(ox + l * z, oy + t * z, (r - l) * z, (b - t) * z).toAlignedRect().adjusted(-3, -3, 3, 3)

    def request_frame(self):
        """Перерисовать офис, кроме мест, закрытых непрозрачными окнами. Не видно совсем —
        кадра не будет. True, если кадр заказан."""
        if self.window().isMinimized():
            return False
        if self.scene is not None and not self._maybe_hidden():
            self.update()
            return True
        live = self.live_rect()
        region = QRegion(live.united(self._live).intersected(self.rect()))      # и стереть прошлый кадр
        self._live = live
        region -= self.covered()
        if region.isEmpty():
            return False
        self.update(region)
        return True

    def _maybe_hidden(self):
        """Есть непрозрачное окно больше половины стола: стоит проверить, виден ли из-под него офис."""
        half = self.width() * self.height() / 2
        return any(p.w * p.h > half and p.opaque for p in self.app.panels.values())

    def covered(self):
        """Что закрыто непрозрачными окнами: они целиком, кроме скруглённых углов и каймы."""
        region, rad = QRegion(), T.RADIUS_L
        for p in self.app.panels.values():
            if p.opaque:
                region += QRegion(p.x + rad, p.y + 1, max(0, p.w - 2 * rad), max(0, p.h - 2))
                region += QRegion(p.x + 1, p.y + rad, max(0, p.w - 2), max(0, p.h - 2 * rad))
        return region

    def solid(self):
        """Где офис непрозрачен (QRegion): плоская комната без скруглённых углов и сглаженных краёв."""
        if self.renderer.SOLID is None:
            return QRegion()
        (ox, oy), z, room = self.origin(), self.cam_z, self.renderer.SOLID
        r = QRectF(ox + room.x() * z, oy + room.y() * z, room.width() * z, room.height() * z).toAlignedRect()
        rad = math.ceil(ROOM_R * z)
        return QRegion(r.adjusted(rad, 3, -rad, -3)) + QRegion(r.adjusted(3, rad, -3, -rad))

    def paintEvent(self, e):
        if (e.region() - self.covered()).isEmpty():
            return                      # обновилось окно (строка кода, вывод), офис под ним не виден
        if self.scene is not None:
            return                      # офис рисует слой ниже плашек, здесь только место под него
        p = QPainter(self)
        bg = self.background()
        r = QRectF(e.rect())
        k = bg.devicePixelRatio()
        p.setClipRegion(e.region() - self.solid())      # под комнатой фон не виден, а копировать его долго
        p.drawPixmap(r, bg, QRectF(r.x() * k, r.y() * k, r.width() * k, r.height() * k))
        p.setClipping(False)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.TextAntialiasing)
        self.paint_scene(p)
        p.end()
        self.presented.emit()

    def paint_scene(self, p):
        """Нарисовать офис: p — QPainter или glview.Canvas; None — видеокарта не отвечает."""
        t0 = time.perf_counter()
        if p is None:
            QTimer.singleShot(0, self._drop_3d)
            return
        p.translate(*self.origin())
        p.scale(self.cam_z, self.cam_z)
        w = self.app.world
        self.renderer.moments.on = getattr(self.app, "animations", True)
        with w.lock:
            self.renderer.paint(p, w, self.frac, time.perf_counter() - self.t0, self.hover_cell)
        if getattr(self.renderer, "lost", False):
            QTimer.singleShot(0, self._drop_3d)
        ms = (time.perf_counter() - t0) * 1000
        self.paint_times.append(ms)
        if len(self.paint_times) > 240:
            del self.paint_times[:120]
