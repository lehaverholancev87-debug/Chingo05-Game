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
from PySide6.QtGui import (QBrush, QFontMetrics, QImage, QLinearGradient, QPainter, QPen, QPixmap,
                           QRegion)
from PySide6.QtWidgets import QHBoxLayout, QWidget

from .. import config as C
from ..i18n import language, tr
from . import style as S
from . import glview, theme as T
from .office import ROOM_R
from .widgets import Button

ZOOM_MIN, ZOOM_MAX = 0.6, 4.0
ZOOM_STEP = 1.15
DRAG_SLOP = 4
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

    W, H = 232, 40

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
        lay.addWidget(self.b_out)
        lay.addWidget(self.lbl)
        lay.addWidget(self.b_in)
        sep = QWidget()
        sep.setFixedSize(9, 20)
        sep.paintEvent = lambda e, s=sep: self._paint_sep(s)
        lay.addWidget(sep)
        lay.addWidget(self.b_fit)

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
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.ClickFocus)
        self.setAttribute(Qt.WA_OpaquePaintEvent)
        self._bg = None                 # картинка фона
        self._bg_key = None             # (размер, масштаб экрана), для которых она построена

        self.stats = StatsCard(self)
        self.hover_pill = HoverPill(self)
        self.zoombar = ZoomBar(self)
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
        hp = self.hover_pill
        free_l, free_r = bl, ww - br
        hx = free_l + (free_r - free_l - hp.cw) // 2
        zx = self.zoombar.card_pos()[0]
        if hx + hp.cw > zx - T.SP2:
            hx = zx - T.SP2 - hp.cw
        hp.place(max(GAP, hx), wh - GAP - ZoomBar.H + (ZoomBar.H - HoverPill.H) // 2)

    def background(self):
        if self._bg_key != (self.size(), self.devicePixelRatioF()):
            self._build_bg()
        return self._bg

    def _build_bg(self):
        """Фон «пустота»: спокойный переход одного синего оттенка, без цветных пятен."""
        w, h = max(1, self.width()), max(1, self.height())
        dpr = self.devicePixelRatioF()
        pm = QPixmap(int(w * dpr), int(h * dpr))
        pm.setDevicePixelRatio(dpr)
        p = QPainter(pm)
        full = QRectF(0, 0, w, h)
        g = QLinearGradient(0, 0, 0, h)
        g.setColorAt(0.0, S.qc(T.VOID_TOP))
        g.setColorAt(0.5, S.qc(T.CANVAS))
        g.setColorAt(1.0, S.qc(T.VOID_BOTTOM))
        p.fillRect(full, g)
        p.fillRect(full, QBrush(grain()))
        p.end()
        self._bg = pm
        self._bg_key = (self.size(), dpr)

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
        if cell != self.hover_cell:
            self.hover_cell = cell
            self.update_hover()
            self.touch()

    def clear_hover(self):
        self.mouse_xy = None
        if self.hover_cell is not None:
            self.hover_cell = None
            self.touch()
        self.hover_pill.hide()

    def update_hover(self):
        if not self.hover_cell:
            self.hover_pill.hide()
            return
        x, y = self.hover_cell
        w = self.app.world
        what = tr("пол")
        if (x, y) == C.INBOX_POS:
            what = tr("«Входящие»: bot.take()")
        elif (x, y) == C.OUTBOX_POS:
            what = tr("«Отправка»: bot.deliver()")
        elif (x, y) == C.COFFEE_POS:
            what = tr("кофемашина: bot.drink()")
        else:
            with w.lock:
                d = w.desk_at(x, y)
            if d:
                what = tr("стол «{kind}»: bot.work()", kind=C.TASK_TYPES[d.kind]["name"])
            elif (x, y) in C.DESK_SLOTS:
                what = tr("место под новый стол")
        with w.lock:
            bots = [str(b.id) for b in w.bots if (b.x, b.y) == (x, y)]
        extra = tr("   ·   боты: {bots}", bots=", ".join(bots)) if bots else ""
        self.hover_pill.set_text(tr("Клетка ({x}, {y}) — {what}{extra}", x=x, y=y, what=what, extra=extra))
        if not self.hover_pill.isVisible():
            self.hover_pill.show()
        self.layout_overlays()

    # ------------------------------------------------------------ мышь
    def mousePressEvent(self, e):
        b = e.button()
        pos = e.position()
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

    def mouseReleaseEvent(self, e):
        if self._pan or self._orbit:
            self._pan = self._orbit = None
            self.unsetCursor()

    def leaveEvent(self, e):
        if not self._pan and not self._orbit:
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
        for bot in bots:                        # реплики над головами
            if bot.speech and bot.speech_until >= w.tick:
                c, half = bot.cmd, 60 + 6 * len(bot.speech)
                cells = [(bot.x, bot.y)] + ([c.data[2:]] if c and c.name == "move" and c.data else [])
                for x, y in cells:
                    px, py = project(x + 0.5, y + 0.5, 1.45)
                    l, t, r = min(l, px - half), min(t, py - 80), max(r, px + half)
        if w.floaters:                          # монеты и «+$» над «Отправкой»
            px, py = project(C.OUTBOX_POS[0] + 0.5, C.OUTBOX_POS[1] + 0.5)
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
        with w.lock:
            self.renderer.paint(p, w, self.frac, time.perf_counter() - self.t0, self.hover_cell)
        if getattr(self.renderer, "lost", False):
            QTimer.singleShot(0, self._drop_3d)
        ms = (time.perf_counter() - t0) * 1000
        self.paint_times.append(ms)
        if len(self.paint_times) > 240:
            del self.paint_times[:120]
