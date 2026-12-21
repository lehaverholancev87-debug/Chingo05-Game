"""Магазин: дерево улучшений на QPainter. Раскладка, стрелки и состояния карточек берутся
из techtree.py (те же правила, что в Tk-версии), здесь только рисование и мышь."""

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QFontMetrics, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QFrame, QScrollArea, QVBoxLayout, QWidget

from .. import config as C
from .. import techtree as TT
from . import icons
from . import style as S
from . import theme as T

CARD_H = TT.CARD_H

STYLE = {
    #               фон              рамка                          заголовок
    "locked":       (T.SURFACE,      T.BORDER_SOFT,                 T.FAINT),
    "noroom":       (T.SURFACE_2,    T.BORDER,                      T.TEXT),
    "unaffordable": (T.SURFACE_2,    T.BORDER,                      T.TEXT),
    "affordable":   (T.SURFACE_2,    T.ACCENT,                      T.TEXT),
    "maxed":        (S.mix(T.SURFACE_2, T.GOOD, 0.14), S.mix(T.BORDER, T.GOOD, 0.55), T.TEXT),
}
EDGE_OFF = T.BORDER
EDGE_OPEN = S.mix(T.ACCENT, T.SURFACE, 0.25)
EDGE_DONE = S.mix(T.GOOD, T.SURFACE, 0.3)


class TreeCanvas(QWidget):
    hovered = Signal(object)

    def __init__(self, world, on_buy, area):
        super().__init__()
        self.world = world
        self.on_buy = on_buy
        self.area = area
        self.pos = {}
        self.rows = {}
        self.content = (0, 0)
        self.states = {}
        self.money = 0
        self.hover = None
        self._sig = None
        self._width = 0
        self._drag = None
        self.setMouseTracking(True)
        self.f_title = S.semi(9.5)
        self.f_small = S.font(8.5)
        self.f_pill = S.semi(9)

    # ----------------------------------------------------------------- данные
    def set_world(self, world):
        self.world = world
        self._sig = None
        self.refresh()

    def refresh(self):
        w = self.world
        with w.lock:
            self.states = {u["key"]: TT.node_state(w, u["key"]) for u in C.UPGRADES}
            self.money = w.money
        sig = (self._width, w.infinite_money,
               tuple((s["state"], s["level"], s["cost"]) for s in self.states.values()))
        if sig != self._sig:
            self._sig = sig
            self.update()
            self.hovered.emit(self.hover)
        return self.states

    def set_width(self, width):
        if width != self._width and width > 50:
            self._width = width
            TT.TechTree._layout(self, width)          # та же раскладка, что в Tk-версии
            cw, ch = self.content
            self.setFixedSize(cw, ch)
            self._sig = None
            self.refresh()

    def buy_key(self, key):
        """Купить, если карточка доступна. Возвращает True, если покупку отправили."""
        s = self.refresh().get(key)
        if s and s["state"] == "affordable" and self.on_buy:
            self.on_buy(key)
            self.refresh()
            return True
        return False

    # ---------------------------------------------------------------- рисование
    def paintEvent(self, _e):
        if not self.pos:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        self._paint_edges(p)
        for key in self.pos:
            self._paint_node(p, key)

    def _paint_edges(self, p):
        lv = self.world.levels
        edges = [(r, u["key"]) for u in C.UPGRADES for r in u.get("requires", ())]
        outs = {}
        for src, dst in edges:
            outs.setdefault(src, []).append(dst)
        for src in outs:
            outs[src].sort(key=lambda k: self.pos[k][0])
        edges.sort(key=lambda e: 1 if lv.get(e[0], 0) > 0 else 0)
        for src, dst in edges:
            sib = outs[src]
            n = len(sib)
            port = (sib.index(dst) - (n - 1) / 2) * min(14, self.pos[src][2] / (n + 2))
            if lv.get(src, 0) < 1:
                color = EDGE_OFF
            elif lv.get(dst, 0) > 0:
                color = EDGE_DONE
            else:
                color = EDGE_OPEN
            pts = TT.TechTree._edge_path(self, src, dst, port)
            path = QPainterPath(QPointF(*pts[0]))
            for x, y in pts[1:]:
                path.lineTo(x, y)
            pen = QPen(S.qc(color), 1.6)
            pen.setCapStyle(Qt.RoundCap)
            pen.setJoinStyle(Qt.RoundJoin)
            p.setPen(pen)
            p.setBrush(Qt.NoBrush)
            p.drawPath(path)
            p.setPen(Qt.NoPen)
            p.setBrush(S.qc(color))
            for x, y in (pts[0], pts[-1]):
                p.drawEllipse(QPointF(x, y), 2.6, 2.6)

    def _paint_node(self, p, key):
        s = self.states.get(key) or TT.node_state(self.world, key)
        state = s["state"]
        fill, border, title_col = STYLE[state]
        x, y, w, h = self.pos[key]
        hover = key == self.hover
        r = QRectF(x + 0.5, y + 0.5, w - 1, h - 1)
        if state != "locked":
            S.shadows()[2]                                  # тени готовы
            p.setPen(Qt.NoPen)
            p.setBrush(S.qc(T.SHADOW, 70 if hover else 45))
            p.drawRoundedRect(r.translated(0, 2), T.RADIUS_M, T.RADIUS_M)
        if hover and state != "locked":
            fill = S.mix(fill, T.SURFACE_3, 0.6)
            if state != "affordable":
                border = S.mix(border, T.TEXT, 0.25)
        p.setPen(QPen(S.qc(border), 1.5 if state == "affordable" else 1))
        p.setBrush(S.qc(fill))
        p.drawRoundedRect(r, T.RADIUS_M, T.RADIUS_M)

        u = C.UPGRADE_BY_KEY[key]
        p.setFont(self.f_title)
        p.setPen(S.qc(title_col))
        p.drawText(QRectF(x + 10, y + 7, w - 20, 36), Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap,
                   u["title"])
        # уровни
        if s["max"] > 1:
            n = s["max"]
            dot, step = (5, 7) if n > 8 else (6, 9)
            for i in range(n):
                cx = x + 10 + i * step + dot / 2
                cy = y + 52
                if i < s["level"]:
                    p.setPen(Qt.NoPen)
                    p.setBrush(S.qc(T.GOOD))
                else:
                    p.setPen(QPen(S.qc(T.BORDER_SOFT if state == "locked" else T.FAINT), 1.1))
                    p.setBrush(Qt.NoBrush)
                p.drawEllipse(QPointF(cx, cy), dot / 2 - 0.4, dot / 2 - 0.4)
            p.setFont(self.f_small)
            p.setPen(S.qc(T.FAINT if state == "locked" else T.MUTED))
            p.drawText(QRectF(x + 10 + n * step + 4, y + 45, 40, 14), Qt.AlignLeft | Qt.AlignVCenter,
                       f"{s['level']}/{n}")
        elif state != "maxed":
            p.setFont(self.f_small)
            p.setPen(S.qc(T.FAINT))
            p.drawText(QRectF(x + 10, y + 45, w - 20, 14), Qt.AlignLeft | Qt.AlignVCenter, "разовая покупка")
        # низ карточки
        btn = QRectF(x + 9, y + h - 30, w - 18, 22)
        if state == "affordable":
            p.setPen(Qt.NoPen)
            p.setBrush(S.qc(T.ACCENT_HOVER if hover else T.ACCENT))
            p.drawRoundedRect(btn, T.RADIUS_S, T.RADIUS_S)
            txt = "Бесплатно" if self.world.infinite_money else S.money_str(s["cost"])
            p.setFont(self.f_pill)
            p.setPen(S.qc(T.ON_ACCENT))
            p.drawText(btn, Qt.AlignCenter, txt)
        elif state in ("unaffordable", "noroom"):
            p.setPen(QPen(S.qc(T.BORDER_SOFT), 1))
            p.setBrush(S.qc(T.SURFACE))
            p.drawRoundedRect(btn, T.RADIUS_S, T.RADIUS_S)
            p.setFont(self.f_pill)
            p.setPen(S.qc(T.MUTED if state == "unaffordable" else T.FAINT))
            p.drawText(btn, Qt.AlignCenter, S.money_str(s["cost"]) if state == "unaffordable" else "Нет места")
        elif state == "locked":
            icons.draw(p, "lock", QRectF(x + 9, btn.y() + 3, 15, 15), T.FAINT)
            p.setFont(self.f_small)
            p.setPen(S.qc(T.FAINT))
            p.drawText(QRectF(x + 28, btn.y(), w - 36, btn.height()), Qt.AlignLeft | Qt.AlignVCenter, "закрыто")
        elif state == "maxed":
            icons.draw(p, "check", QRectF(x + 8, btn.y() + 3, 16, 16), T.GOOD)
            p.setFont(self.f_pill)
            p.setPen(S.qc(T.GOOD))
            p.drawText(QRectF(x + 28, btn.y(), w - 36, btn.height()), Qt.AlignLeft | Qt.AlignVCenter,
                       "куплено" if s["max"] == 1 else "максимум")

    # ---------------------------------------------------------------- мышь
    def key_at(self, pt):
        for k, (nx, ny, w, h) in self.pos.items():
            if nx <= pt.x() <= nx + w and ny <= pt.y() <= ny + h:
                return k
        return None

    def _set_hover(self, key):
        if key != self.hover:
            self.hover = key
            s = self.states.get(key) if key else None
            self.setCursor(Qt.PointingHandCursor if s and s["state"] == "affordable" else Qt.ArrowCursor)
            self.update()
            self.hovered.emit(key)

    def mouseMoveEvent(self, e):
        pt = e.position()
        if self._drag is not None:
            x0, y0, h0, v0, moved = self._drag
            gp = e.globalPosition()
            if not moved and abs(gp.x() - x0) + abs(gp.y() - y0) < 5:
                return
            self._drag = (x0, y0, h0, v0, True)
            self.area.horizontalScrollBar().setValue(int(h0 - (gp.x() - x0)))
            self.area.verticalScrollBar().setValue(int(v0 - (gp.y() - y0)))
            return
        self._set_hover(self.key_at(pt))

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            gp = e.globalPosition()
            self._drag = (gp.x(), gp.y(), self.area.horizontalScrollBar().value(),
                          self.area.verticalScrollBar().value(), False)

    def mouseReleaseEvent(self, e):
        drag, self._drag = self._drag, None
        if drag is None or drag[4]:
            return
        key = self.key_at(e.position())
        if key:
            self.buy_key(key)

    def leaveEvent(self, e):
        if self._drag is None:
            self._set_hover(None)


class InfoCard(QWidget):
    """Описание улучшения под курсором (или общая подсказка)."""

    H = 100

    def __init__(self, tree):
        super().__init__()
        self.tree = tree
        self.key = None
        self.setFixedHeight(self.H)
        tree.hovered.connect(self.show_key)
        self.f_title = S.semi(10.5)
        self.f = S.font(9.5)
        self.f_small = S.font(9)

    def show_key(self, key):
        self.key = key
        self.update()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        p.setPen(QPen(S.qc(T.BORDER_SOFT), 1))
        p.setBrush(S.qc(T.SURFACE_2))
        p.drawRoundedRect(r, T.RADIUS_M, T.RADIUS_M)
        x, wrap = r.x() + T.SP4, r.width() - 2 * T.SP4
        states = self.tree.states
        key = self.key
        s = states.get(key) if key else None
        if s is None:
            owned = sum(1 for v in states.values() if v["level"] > 0)
            ready = sum(1 for v in states.values() if v["state"] == "affordable")
            p.setFont(self.f_title)
            p.setPen(S.qc(T.TEXT))
            p.drawText(QRectF(x, r.y() + 10, wrap, 20), Qt.AlignLeft | Qt.AlignVCenter, "Дерево улучшений")
            p.setFont(self.f)
            p.setPen(S.qc(T.MUTED))
            p.drawText(QRectF(x, r.y() + 32, wrap, 40), Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap,
                       "Каждое улучшение открывает следующие по стрелкам. Наведите курсор на карточку, "
                       "чтобы прочитать описание; нажмите, чтобы купить.")
            summary = f"Куплено {owned} из {len(C.UPGRADES)}"
            if ready:
                summary += f"   ·   можно купить сейчас: {ready}"
            p.setFont(self.f_small)
            p.setPen(S.qc(T.FAINT if not ready else T.ACCENT))
            p.drawText(QRectF(x, r.bottom() - 26, wrap, 18), Qt.AlignLeft | Qt.AlignVCenter, summary)
            return
        u = C.UPGRADE_BY_KEY[key]
        p.setFont(self.f_title)
        p.setPen(S.qc(T.TEXT))
        p.drawText(QRectF(x, r.y() + 10, wrap, 20), Qt.AlignLeft | Qt.AlignVCenter, u["title"])
        if s["max"] > 1:
            tw = QFontMetrics(self.f_title).horizontalAdvance(u["title"])
            p.setFont(self.f_small)
            p.setPen(S.qc(T.MUTED))
            p.drawText(QRectF(x + tw + T.SP2, r.y() + 11, 120, 20), Qt.AlignLeft | Qt.AlignVCenter,
                       f"ур. {s['level']} из {s['max']}")
        p.setFont(self.f)
        p.setPen(S.qc(T.TEXT))
        p.drawText(QRectF(x, r.y() + 34, wrap, 36), Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap, u["desc"])
        state = s["state"]
        if state == "locked":
            line, color = "Нужно купить: " + ", ".join(s["missing"]), T.WARN
        elif state == "noroom":
            line, color = "В офисе нет места для новых столов", T.MUTED
        elif state == "maxed":
            line, color = "Куплено полностью", T.GOOD
        elif state == "affordable":
            line = ("Нажмите на карточку, чтобы получить бесплатно" if self.tree.world.infinite_money
                    else f"Нажмите на карточку, чтобы купить за {S.money_str(s['cost'])}")
            color = T.ACCENT
        else:
            short = s["cost"] - self.tree.money
            line, color = f"Цена {S.money_str(s['cost'])}   ·   не хватает {S.money_str(short)}", T.MUTED
        p.setFont(self.f_small)
        p.setPen(S.qc(color))
        p.drawText(QRectF(x, r.bottom() - 26, wrap, 18), Qt.AlignLeft | Qt.AlignVCenter, line)


class TreeArea(QScrollArea):
    """Прокрутка дерева: ширина раскладки следует за шириной окна."""

    def __init__(self, world, on_buy):
        super().__init__()
        self.setFrameShape(QFrame.NoFrame)
        self.setWidgetResizable(False)
        self.viewport().setAutoFillBackground(False)
        self.canvas = TreeCanvas(world, on_buy, self)
        self.setWidget(self.canvas)
        self.setAlignment(Qt.AlignHCenter | Qt.AlignTop)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.canvas.set_width(self.viewport().width())

    def sizeHint(self):
        return QSize(560, 500)


def build_shop(panel, world, on_buy):
    """Тело окна «Магазин». Возвращает (дерево, подпись денег)."""
    from .widgets import label
    lay = panel.body_layout
    head = QWidget()
    hl = QVBoxLayout(head)
    hl.setContentsMargins(T.SP5, T.SP3, T.SP5, T.SP2)
    hl.setSpacing(2)
    from PySide6.QtWidgets import QHBoxLayout
    row = QHBoxLayout()
    row.addWidget(label("Улучшения", size=13, weight=S.QFont.DemiBold))
    row.addStretch(1)
    money = label("", tone="money", size=13, weight=S.QFont.DemiBold)
    row.addWidget(money)
    hl.addLayout(row)
    hl.addWidget(label("Покупка открывает следующие улучшения по стрелкам.", tone="muted", size=9.5,
                       wrap=True))
    lay.addWidget(head)
    area = TreeArea(world, on_buy)
    lay.addWidget(area, 1)
    info = InfoCard(area.canvas)
    wrap = QWidget()
    wl = QVBoxLayout(wrap)
    wl.setContentsMargins(T.SP3, T.SP2, T.SP3, T.SP3)
    wl.addWidget(info)
    lay.addWidget(wrap)
    return area.canvas, money
