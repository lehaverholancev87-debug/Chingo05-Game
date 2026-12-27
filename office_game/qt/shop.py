"""Магазин: дерево улучшений на QPainter. Сверху корень «Ваш офис», от него растут ветки:
каждое улучшение открывает следующие. Состояния карточек берутся из techtree.py
(те же правила, что в Tk-версии), раскладка и рисование здесь."""

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QFontMetrics, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QFrame, QScrollArea, QVBoxLayout, QWidget

from .. import config as C
from .. import techtree as TT
from ..i18n import tr
from . import icons
from . import style as S
from . import theme as T

CARD_H = 96
CARD_MIN_W, CARD_MAX_W = 150, 196
GAP_X = 14          # между карточками в ряду
GAP_Y = 48          # между рядами: здесь идут ветки
PAD = 18
ROOT_W, ROOT_H = 168, 44
BADGE = 34          # круглый значок с иконкой на карточке

# иконка каждого улучшения
ICON = {
    "hire": "bot", "motors": "bolt", "battery": "battery", "gps": "pin", "scanner": "scan",
    "desk_doc": "doc", "desk_code": "code", "desk_design": "pen", "desk_ai": "spark",
    "loops": "loop", "coffee": "cup", "logic": "branch", "sensors": "eye", "functions": "func",
    "office": "office", "windows": "windows", "cpu": "chip", "contracts": "coins", "marketing": "trend",
}

STYLE = {
    #               фон              рамка                          заголовок
    "locked":       (T.SURFACE,      T.BORDER_SOFT,                 T.FAINT),
    "noroom":       (T.SURFACE_2,    T.BORDER,                      T.TEXT),
    "unaffordable": (T.SURFACE_2,    T.BORDER,                      T.TEXT),
    "affordable":   (T.SURFACE_2,    T.ACCENT,                      T.TEXT),
    "maxed":        (S.mix(T.SURFACE_2, T.GOOD, 0.14), S.mix(T.BORDER, T.GOOD, 0.55), T.TEXT),
}
EDGE_OFF = T.BORDER
EDGE_OPEN = S.mix(T.ACCENT, T.SURFACE, 0.15)
EDGE_DONE = S.mix(T.GOOD, T.SURFACE, 0.15)
# значок: (фон, иконка)
BADGE_STYLE = {
    "locked":       (T.SURFACE_2, T.FAINT),
    "noroom":       (T.SURFACE_3, T.MUTED),
    "unaffordable": (T.SURFACE_3, T.TEXT),
    "affordable":   (T.ACCENT_SOFT, T.ACCENT_HOVER),
    "maxed":        (S.mix(T.SURFACE_2, T.GOOD, 0.3), T.GOOD),
}


def _layout(width):
    """Раскладка: ряд корня, затем ряды по глубине улучшения. Возвращает
    (pos {ключ: (x, y, w, h)}, rows {глубина: [ключи]}, корень (x, y, w, h), (ширина, высота))."""
    rows = {}
    for u in C.UPGRADES:
        rows.setdefault(TT.depth(u["key"]), []).append(u["key"])
    most = max(len(r) for r in rows.values())
    cw = int((width - 2 * PAD - (most - 1) * GAP_X) / most)
    cw = max(CARD_MIN_W, min(CARD_MAX_W, cw))
    total_w = max(width, most * cw + (most - 1) * GAP_X + 2 * PAD)
    order = {u["key"]: i for i, u in enumerate(C.UPGRADES)}
    root = ((total_w - ROOT_W) / 2, PAD, ROOT_W, ROOT_H)
    y0 = PAD + ROOT_H + GAP_Y
    pos = {}
    for d in sorted(rows):
        keys = rows[d]
        if d > 0:       # под предками: меньше пересечений веток
            def bary(k):
                ps = [pos[r][0] for r in C.UPGRADE_BY_KEY[k]["requires"]]
                return (sum(ps) / len(ps), order[k])
            keys.sort(key=bary)
        n = len(keys)
        x0 = (total_w - (n * cw + (n - 1) * GAP_X)) / 2
        for i, k in enumerate(keys):
            pos[k] = (int(x0 + i * (cw + GAP_X)), y0 + d * (CARD_H + GAP_Y), cw, CARD_H)
    height = y0 + len(rows) * CARD_H + (len(rows) - 1) * GAP_Y + PAD
    return pos, rows, root, (int(total_w), int(height))


class TreeCanvas(QWidget):
    hovered = Signal(object)

    def __init__(self, world, on_buy, area):
        super().__init__()
        self.world = world
        self.on_buy = on_buy
        self.area = area
        self.pos = {}
        self.rows = {}
        self.root = None
        self.content = (0, 0)
        self.states = {}
        self.money = 0
        self.hover = None
        self._sig = None
        self._edges_sig, self._edges_now = None, []
        self._width = 0
        self._drag = None
        self.setMouseTracking(True)
        self.f_title = S.semi(9.5)
        self.f_small = S.font(8.5)
        self.f_pill = S.semi(9)
        self.f_root = S.semi(10.5)

    # ----------------------------------------------------------------- данные
    def set_world(self, world):
        self.world = world
        self._sig = None
        self.refresh()

    def refresh(self):
        w = self.world
        money = self.money
        with w.lock:
            self.states = {u["key"]: TT.node_state(w, u["key"]) for u in C.UPGRADES}
            self.money = w.money
        sig = (self._width,
               tuple((s["state"], s["level"], s["cost"]) for s in self.states.values()))
        if sig != self._sig:
            self._sig = sig
            self.update()
            self.hovered.emit(self.hover)
        elif self.hover and money != self.money:    # в описании обновить «не хватает»
            self.hovered.emit(self.hover)
        return self.states

    def set_width(self, width):
        if width != self._width and width > 50:
            self._width = width
            self.pos, self.rows, self.root, self.content = _layout(width)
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
    def paintEvent(self, e):
        """Рисуем только то, что попало в обновлённое место: дерево большое, а меняется обычно полоска."""
        if not self.pos:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        area = e.region()
        self._paint_edges(p, area)
        if area.intersects(self._box(self.root)):
            self._paint_root(p)
        for key, rect in self.pos.items():
            if area.intersects(self._box(rect)):
                self._paint_node(p, key)

    @staticmethod
    def _box(rect):
        """Место карточки вместе с тенью и точкой ветки над ней."""
        x, y, w, h = rect
        return QRectF(x, y, w, h).toAlignedRect().adjusted(-8, -8, 8, 8)

    def _branch(self, x0, y0, x1, y1, through=()):
        """Плавная ветка сверху вниз; through — точки (x, y_верх, y_низ) прохода сквозь ряды."""
        path = QPainterPath(QPointF(x0, y0))
        ax, ay = x0, y0
        for gx, top, bottom in through:
            my = (ay + top) / 2
            path.cubicTo(QPointF(ax, my), QPointF(gx, my), QPointF(gx, top))
            path.lineTo(gx, bottom)
            ax, ay = gx, bottom
        my = (ay + y1) / 2
        path.cubicTo(QPointF(ax, my), QPointF(x1, my), QPointF(x1, y1))
        return path

    def _route(self, src, dst, port):
        """Ветка от низа src к верху dst; длинная обходит карточки промежуточных рядов по щелям."""
        sx, sy, sw, sh = self.pos[src]
        tx, ty, tw, _ = self.pos[dst]
        x0, y0, x1 = sx + sw / 2 + port, sy + sh, tx + tw / 2
        d0, d1 = TT.depth(src), TT.depth(dst)
        through = []
        for d in range(d0 + 1, d1):
            boxes = sorted(self.pos[k] for k in self.rows[d])
            cands = [boxes[0][0] - GAP_X / 2]
            cands += [(a[0] + a[2] + b[0]) / 2 for a, b in zip(boxes, boxes[1:])]
            cands.append(boxes[-1][0] + boxes[-1][2] + GAP_X / 2)
            want = x0 + (x1 - x0) * (d - d0) / (d1 - d0)
            gx = min(cands, key=lambda v: abs(v - want))
            through.append((gx, boxes[0][1], boxes[0][1] + CARD_H))
        return self._branch(x0, y0, x1, ty, through)

    def _stroke(self, p, path, color, lit):
        if lit:                                     # свечение под купленной веткой
            glow = QPen(S.qc(color, 50), 8)
            glow.setCapStyle(Qt.RoundCap)
            p.setPen(glow)
            p.setBrush(Qt.NoBrush)
            p.drawPath(path)
        pen = QPen(S.qc(color, 255 if lit else 170), 2.6 if lit else 2)
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        if not lit and color == EDGE_OFF:
            pen.setDashPattern([2, 3])
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        p.drawPath(path)

    def _edges(self):
        """Ветки [(путь, цвет, горит, место)] снизу вверх. Считаются заново, только если что-то купили
        или сменилась ширина."""
        lv = self.world.levels
        sig = (self._width, tuple(lv.get(k, 0) > 0 for k in self.pos))
        if sig == self._edges_sig:
            return self._edges_now
        rx, ry, rw, rh = self.root
        edges = []                                  # (вес для порядка, путь, цвет, горит)
        roots = [u["key"] for u in C.UPGRADES if not u.get("requires")]
        roots.sort(key=lambda k: self.pos[k][0])
        for i, k in enumerate(roots):
            x, y, w, _ = self.pos[k]
            port = (i - (len(roots) - 1) / 2) * 28
            done = lv.get(k, 0) > 0
            path = self._branch(rx + rw / 2 + port, ry + rh, x + w / 2, y)
            edges.append((2 if done else 1, path, EDGE_DONE if done else EDGE_OPEN, done))
        links = [(r, u["key"]) for u in C.UPGRADES for r in u.get("requires", ())]
        outs = {}
        for src, dst in links:
            outs.setdefault(src, []).append(dst)
        for src in outs:
            outs[src].sort(key=lambda k: self.pos[k][0])
        for src, dst in links:
            sib = outs[src]
            port = (sib.index(dst) - (len(sib) - 1) / 2) * min(16, self.pos[src][2] / (len(sib) + 2))
            if lv.get(src, 0) < 1:
                color, rank = EDGE_OFF, 0
            elif lv.get(dst, 0) > 0:
                color, rank = EDGE_DONE, 2
            else:
                color, rank = EDGE_OPEN, 1
            edges.append((rank, self._route(src, dst, port), color, rank == 2))
        edges.sort(key=lambda e: e[0])
        self._edges_sig = sig
        self._edges_now = [(path, color, lit, path.boundingRect().toAlignedRect().adjusted(-6, -6, 6, 6))
                           for _, path, color, lit in edges]
        return self._edges_now

    def _paint_edges(self, p, area):
        lv = self.world.levels
        for path, color, lit, rect in self._edges():
            if area.intersects(rect):
                self._stroke(p, path, color, lit)
        # узлы на концах веток
        p.setPen(Qt.NoPen)
        for k in self.pos:
            x, y, w, h = self.pos[k]
            got = lv.get(k, 0) > 0
            p.setBrush(S.qc(EDGE_DONE if got else T.BORDER))
            p.drawEllipse(QPointF(x + w / 2, y), 3.2, 3.2)

    def _paint_root(self, p):
        x, y, w, h = self.root
        r = QRectF(x, y, w, h)
        p.setPen(Qt.NoPen)
        p.setBrush(S.qc(T.SHADOW, 60))
        p.drawRoundedRect(r.translated(0, 2), h / 2, h / 2)
        p.setPen(QPen(S.qc(T.ACCENT), 1.5))
        p.setBrush(S.qc(S.mix(T.SURFACE_2, T.ACCENT, 0.18)))
        p.drawRoundedRect(r.adjusted(0.75, 0.75, -0.75, -0.75), h / 2, h / 2)
        b = QRectF(x + 6, y + 6, h - 12, h - 12)
        p.setPen(Qt.NoPen)
        p.setBrush(S.qc(T.ACCENT))
        p.drawEllipse(b)
        icons.draw(p, "office", b.adjusted(7, 7, -7, -7), T.ON_ACCENT, stroke=1.8)
        p.setFont(self.f_root)
        p.setPen(S.qc(T.TEXT))
        p.drawText(QRectF(b.right() + 10, y, w - h - 10, h), Qt.AlignLeft | Qt.AlignVCenter, tr("Ваш офис"))

    def _paint_node(self, p, key):
        s = self.states.get(key) or TT.node_state(self.world, key)
        state = s["state"]
        fill, border, title_col = STYLE[state]
        x, y, w, h = self.pos[key]
        hover = key == self.hover
        r = QRectF(x + 0.5, y + 0.5, w - 1, h - 1)
        if state != "locked":
            p.setPen(Qt.NoPen)
            p.setBrush(S.qc(T.SHADOW, 80 if hover else 50))
            p.drawRoundedRect(r.translated(0, 3), T.RADIUS_L, T.RADIUS_L)
        if hover and state != "locked":
            fill = S.mix(fill, T.SURFACE_3, 0.6)
            if state != "affordable":
                border = S.mix(border, T.TEXT, 0.25)
        p.setPen(QPen(S.qc(border), 1.6 if state == "affordable" else 1))
        p.setBrush(S.qc(fill))
        p.drawRoundedRect(r, T.RADIUS_L, T.RADIUS_L)

        # значок
        bg, fg = BADGE_STYLE[state]
        badge = QRectF(x + 10, y + 10, BADGE, BADGE)
        p.setPen(Qt.NoPen)
        p.setBrush(S.qc(bg))
        p.drawEllipse(badge)
        icons.draw(p, ICON.get(key, "gear"), badge.adjusted(8, 8, -8, -8), fg, stroke=1.7)

        u = C.UPGRADE_BY_KEY[key]
        tx = badge.right() + 9
        p.setFont(self.f_title)
        p.setPen(S.qc(title_col))
        p.drawText(QRectF(tx, y + 8, x + w - 10 - tx, BADGE + 4), Qt.AlignLeft | Qt.AlignVCenter | Qt.TextWordWrap,
                   u["title"])
        # уровни: полоска из делений
        ly = y + 54
        if s["max"] > 1:
            n = s["max"]
            p.setFont(self.f_small)
            cnt = f"{s['level']}/{n}"
            cw = QFontMetrics(self.f_small).horizontalAdvance(cnt)
            bar_w = w - 20 - cw - 8
            gap = 2 if n > 6 else 3
            seg = (bar_w - (n - 1) * gap) / n
            p.setPen(Qt.NoPen)
            for i in range(n):
                if i < s["level"]:
                    col = S.qc(T.GOOD)
                else:
                    col = S.qc(T.BORDER_SOFT if state == "locked" else T.BORDER)
                p.setBrush(col)
                p.drawRoundedRect(QRectF(x + 10 + i * (seg + gap), ly - 2.5, seg, 5), 2, 2)
            p.setPen(S.qc(T.FAINT if state == "locked" else T.MUTED))
            p.drawText(QRectF(x + w - 10 - cw, ly - 8, cw, 16), Qt.AlignRight | Qt.AlignVCenter, cnt)
        elif state != "maxed":
            p.setFont(self.f_small)
            p.setPen(S.qc(T.FAINT))
            p.drawText(QRectF(x + 10, ly - 8, w - 20, 16), Qt.AlignLeft | Qt.AlignVCenter, tr("разовая покупка"))
        # низ карточки
        btn = QRectF(x + 9, y + h - 31, w - 18, 23)
        if state == "affordable":
            p.setPen(Qt.NoPen)
            p.setBrush(S.qc(T.ACCENT_HOVER if hover else T.ACCENT))
            p.drawRoundedRect(btn, btn.height() / 2, btn.height() / 2)
            p.setFont(self.f_pill)
            p.setPen(S.qc(T.ON_ACCENT))
            p.drawText(btn, Qt.AlignCenter, tr("Купить · {cost}", cost=S.money_str(s["cost"])))
        elif state in ("unaffordable", "noroom"):
            p.setPen(QPen(S.qc(T.BORDER_SOFT), 1))
            p.setBrush(S.qc(T.SURFACE))
            p.drawRoundedRect(btn, btn.height() / 2, btn.height() / 2)
            p.setFont(self.f_pill)
            p.setPen(S.qc(T.MUTED if state == "unaffordable" else T.FAINT))
            p.drawText(btn, Qt.AlignCenter, S.money_str(s["cost"]) if state == "unaffordable" else tr("Нет места"))
        elif state == "locked":
            icons.draw(p, "lock", QRectF(x + 10, btn.y() + 4, 14, 14), T.FAINT)
            p.setFont(self.f_small)
            p.setPen(S.qc(T.FAINT))
            p.drawText(QRectF(x + 29, btn.y(), w - 38, btn.height()), Qt.AlignLeft | Qt.AlignVCenter, tr("закрыто"))
        elif state == "maxed":
            icons.draw(p, "check", QRectF(x + 9, btn.y() + 3, 16, 16), T.GOOD)
            p.setFont(self.f_pill)
            p.setPen(S.qc(T.GOOD))
            p.drawText(QRectF(x + 29, btn.y(), w - 38, btn.height()), Qt.AlignLeft | Qt.AlignVCenter,
                       tr("куплено") if s["max"] == 1 else tr("максимум"))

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
            p.drawText(QRectF(x, r.y() + 10, wrap, 20), Qt.AlignLeft | Qt.AlignVCenter, tr("Дерево улучшений"))
            p.setFont(self.f)
            p.setPen(S.qc(T.MUTED))
            p.drawText(QRectF(x, r.y() + 32, wrap, 40), Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap,
                       tr("Ветки растут от вашего офиса: покупка открывает следующие улучшения. "
                          "Наведите курсор на карточку, чтобы прочитать описание; нажмите, чтобы купить."))
            summary = tr("Куплено {owned} из {total}", owned=owned, total=len(C.UPGRADES))
            if ready:
                summary += tr("   ·   можно купить сейчас: {ready}", ready=ready)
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
                       tr("ур. {level} из {max}", level=s['level'], max=s['max']))
        p.setFont(self.f)
        p.setPen(S.qc(T.TEXT))
        p.drawText(QRectF(x, r.y() + 34, wrap, 36), Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap, u["desc"])
        state = s["state"]
        if state == "locked":
            line, color = tr("Нужно купить: {names}", names=", ".join(s["missing"])), T.WARN
        elif state == "noroom":
            line, color = tr("В офисе нет места для новых столов"), T.MUTED
        elif state == "maxed":
            line, color = tr("Куплено полностью"), T.GOOD
        elif state == "affordable":
            line = tr("Нажмите на карточку, чтобы купить за {cost}", cost=S.money_str(s['cost']))
            color = T.ACCENT
        else:
            short = s["cost"] - self.tree.money
            line = tr("Цена {cost}   ·   не хватает {short}", cost=S.money_str(s["cost"]), short=S.money_str(short))
            color = T.MUTED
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
        # setWidget включает непрозрачный фон, и во время анимации окна под ним не рисуется офис
        self.canvas.setAutoFillBackground(False)
        self.setAlignment(Qt.AlignHCenter | Qt.AlignTop)

    def paintEvent(self, e):
        QPainter(self.viewport()).fillRect(e.rect(), S.qc(T.CANVAS))      # тёмная подложка дерева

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
    row.addWidget(label(tr("Улучшения"), size=13, weight=S.QFont.DemiBold))
    row.addStretch(1)
    money = label("", tone="money", size=13, weight=S.QFont.DemiBold)
    row.addWidget(money)
    hl.addLayout(row)
    hl.addWidget(label(tr("Покупка открывает следующие улучшения на ветке."), tone="muted", size=9.5,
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
