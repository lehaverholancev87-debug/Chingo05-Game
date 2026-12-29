"""Магазин: дерево улучшений на QPainter. Сверху корень «Ваш офис», от него растут ветки:
каждое улучшение открывает следующие. Состояния карточек берутся из techtree.py
(те же правила, что в Tk-версии), раскладка и рисование здесь.

Анимации идут по таймеру, который работает, только пока что-то меняется: окно лежит поверх 3D-сцены,
и лишняя перерисовка отняла бы у неё кадры."""

import copy
import math
import time

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QCursor, QFontMetrics, QPainter, QPainterPath, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import QFrame, QHBoxLayout, QScrollArea, QStackedWidget, QVBoxLayout, QWidget

from .. import config as C, i18n
from .. import techtree as TT
from ..i18n import number, tr
from . import icons
from . import style as S
from . import theme as T

CARD_H = 96
CARD_MIN_W, CARD_MAX_W = 150, 196
GAP_X = 14          # между карточками в ряду
GAP_Y = 52          # между рядами: здесь идут стрелки
PAD = 18
ROOT_W, ROOT_H = 168, 44
BADGE = 34          # круглый значок с иконкой на карточке
HEAD_L, HEAD_W = 9, 5.5         # наконечник стрелки: длина и половина ширины
ROW_MAX = 4         # столько карточек в ряду помещается в окно обычной ширины

FRAME_MS = 16
EASE = 16.0         # скорость плавных переходов, 1/с
LIFT = 3            # на столько пикселей поднимается карточка под курсором
BOUGHT_S, RUN_S, SHAKE_S, PULSE_S = 0.55, 0.6, 0.4, 0.6
NOTICE_MS = 1800    # сколько видно, почему купить нельзя

# иконка каждого улучшения
ICON = {
    "hire": "bot", "motors": "bolt", "battery": "battery", "gps": "pin", "scanner": "scan",
    "desk_doc": "doc", "desk_code": "code", "desk_design": "pen", "desk_ai": "spark",
    "loops": "loop", "coffee": "cup", "logic": "branch", "sensors": "eye", "functions": "func",
    "office": "office", "windows": "windows", "cpu": "chip", "rtx5090": "gpu",
    "contracts": "coins", "marketing": "trend", "tray": "tray", "inbox": "inbox",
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
    fit = max(ROW_MAX, int((width - 2 * PAD + GAP_X) // (CARD_MIN_W + GAP_X)))
    for d in range(len(C.UPGRADES)):        # ряд не помещается: концы веток спускаем на ряд ниже
        ends = [k for k in rows.get(d, ()) if not TT.children(k)]
        while len(rows.get(d, ())) > fit and ends:
            k = ends.pop()
            rows[d].remove(k)
            rows.setdefault(d + 1, []).append(k)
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


def _ease(x):
    """Плавное торможение: 0..1 -> 0..1."""
    return 1 - (1 - max(0.0, min(1.0, x))) ** 3


class Edge:
    """Стрелка от src (None: сам офис) к dst: путь до наконечника, его остриё и место на экране."""

    def __init__(self, src, dst, path, tip):
        self.src, self.dst, self.path, self.tip = src, dst, path, tip
        self.length = path.length()
        self.rect = path.boundingRect().toAlignedRect().adjusted(-8, -8, 8, HEAD_L + 6)


def effects(world, key):
    """Что изменит покупка: [(подпись, сейчас, после)]. У купленного полностью «после» — None.

    Считает сам мир: подставляем его копии другой уровень и сравниваем, что получилось."""
    level = world.levels[key]
    full = level >= C.UPGRADE_BY_KEY[key]["max"]
    now, then = copy.copy(world), copy.copy(world)
    now.levels = {**world.levels, key: level - 1} if full else world.levels
    then.levels = {**world.levels, key: level if full else level + 1}
    out = []
    for name, value in ((tr("Скорость ходьбы"), lambda w: f"{w.move_mult * 100:.0f}%"),
                        (tr("Скорость работы"), lambda w: f"{w.work_mult * 100:.0f}%"),
                        (tr("Доход с задачи"), lambda w: f"{w.income_mult * 100:.0f}%"),
                        (tr("Задач в минуту"), lambda w: f"{60 * C.TICKS_PER_SEC / w.spawn_interval:.0f}"),
                        (tr("Мест во «Входящих»"), lambda w: str(w.inbox_capacity)),
                        (tr("Запас энергии"), lambda w: str(w.max_energy))):
        a, b = value(now), value(then)
        if a != b:
            out.append((name, b, None) if full else (name, a, b))
    n, name = None, ""
    if key == "hire":
        n, name = len(world.bots), tr("Боты")
    elif key.startswith("desk_"):
        kind = key[5:]
        n, name = sum(d.kind == kind for d in world.desks), tr("Столы «{kind}»", kind=C.TASK_TYPES[kind]["name"])
    elif key == "inbox":
        n, name = len(world.inboxes), tr("Лотки «Входящих»")
    if n is not None:
        out.append((name, str(n), None if full else str(n + 1)))
    code = C.UPGRADE_BY_KEY[key].get("code")
    if code:
        out.append((tr("В программе"), code, None))
    return out


class TreeCanvas(QWidget):
    hovered = Signal(object)
    refused = Signal(str)           # нажали на карточку, которую купить нельзя

    def __init__(self, world, on_buy, area):
        super().__init__()
        self.world = world
        self.on_buy = on_buy
        self.area = area
        self.anim_on = lambda: True     # окно магазина подставляет сюда настройку «Анимации»
        self.pos = {}
        self.rows = {}
        self.edges = []
        self.root = None
        self.content = (0, 0)
        self.states = {}
        self.money = 0
        self.hover = None
        self.pressed = None
        self.keyboard = None            # где стоял курсор мыши, когда карточку выбрали клавишами
        self.notice = None              # карточка, которую только что отказались продать
        self._sig = None
        self._width = 0
        self._drag = None
        self._lift = {}                 # ключ -> насколько поднята карточка: 1 — под курсором, ниже 0 — нажата
        self._hot = {}                  # карточка или стрелка -> 1: в подсвеченной цепочке, -1: в тени, 0: как обычно
        self._chain, self._opens = frozenset(), []
        self._cards = {}                # ключ -> (от чего зависит вид, картинка спокойной карточки)
        self._fx = []                   # [(вид, карточка или стрелка, начало, длительность)]
        self._then = 0.0
        self._timer = QTimer(self)
        self._timer.setTimerType(Qt.PreciseTimer)
        self._timer.setInterval(FRAME_MS)
        self._timer.timeout.connect(self._tick)
        self._notice_timer = QTimer(self)
        self._notice_timer.setSingleShot(True)
        self._notice_timer.timeout.connect(self._end_notice)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.ClickFocus)
        self.f_title = S.semi(9.5)
        self.f_small = S.font(8.5)
        self.f_pill = S.semi(9)
        self.f_root = S.semi(10.5)

    # ----------------------------------------------------------------- данные
    def set_world(self, world):
        self.world = world
        self._sig = None
        self.states = {}                    # другой офис: его покупки уже не новость
        self._fx.clear()
        self._end_notice()
        self.refresh()

    def refresh(self):
        w, before, money = self.world, self.states, self.money
        with w.lock:
            self.states = {u["key"]: TT.node_state(w, u["key"]) for u in C.UPGRADES}
            self.money = w.money
        self._news(before)
        sig = (self._width,
               tuple((s["state"], s["level"], s["cost"]) for s in self.states.values()))
        if sig != self._sig:
            self._sig = sig
            self.update()
            self.hovered.emit(self.hover)
        elif money != self.money:
            for k, (_, _, cw, _) in self.pos.items():       # полоска накопленного выросла хотя бы на пиксель
                s = self.states[k]
                if s["state"] == "unaffordable" and int(cw * money / s["cost"]) != int(cw * self.money / s["cost"]):
                    self.update(self._box(self.pos[k]))
            if self.hover:                                  # в описании обновить «не хватает»
                self.hovered.emit(self.hover)
        return self.states

    def set_width(self, width):
        if width != self._width and width > 50:
            self._width = width
            self.pos, self.rows, self.root, self.content = _layout(width)
            self._fx.clear()                # эффекты помнят прежние стрелки
            self._hot.clear()
            self.edges = self._make_edges()
            self._chain = self._chain_of(self.hover)
            cw, ch = self.content
            self.setFixedSize(cw, ch)
            self._sig = None
            self.refresh()
            self._wake()

    def buy_key(self, key):
        """Купить, если карточка доступна. Возвращает True, если покупку отправили."""
        s = self.refresh().get(key)
        if s and s["state"] == "affordable" and self.on_buy:
            self._end_notice()
            self.on_buy(key)
            self.refresh()
            return True
        if s and s["state"] not in ("affordable", "maxed"):
            self._refuse(key)
        return False

    def _refuse(self, key):
        """Купить нельзя: карточка качает головой и пишет почему, а чего не хватает — подсвечено."""
        self._end_notice()
        self.notice = key
        self._notice_timer.start(NOTICE_MS)
        self._play("shake", key, SHAKE_S)
        for k in TT.missing_keys(self.world, key):
            self._play("need", k, PULSE_S, 0.1)
        self.update(self._box(self.pos[key]) if key in self.pos else self.rect())
        self.hovered.emit(self.hover)
        self.refused.emit(key)

    def _end_notice(self):
        self._notice_timer.stop()
        key, self.notice = self.notice, None
        if key in self.pos:
            self.update(self._box(self.pos[key]))
            self.hovered.emit(self.hover)

    # ---------------------------------------------------------------- анимация
    def _animated(self):
        return self.anim_on() and self.isVisible()

    def _play(self, kind, what, seconds, delay=0.0):
        if self._animated():
            self._fx.append((kind, what, time.perf_counter() + delay, seconds))
            self._wake()

    def _fx_of(self, kind, what):
        """Ход эффекта от 0 до 1 (меньше нуля: ещё не начался) или None."""
        for k, w, start, seconds in reversed(self._fx):
            if k == kind and w == what:
                return (time.perf_counter() - start) / seconds
        return None

    def _news(self, before):
        """Что изменилось с прошлого раза: покупка, открывшиеся за ней карточки, накопленные деньги."""
        if not before or not self._animated():
            return
        bought = {k for k, s in self.states.items() if s["level"] > before[k]["level"]}
        for k in bought:
            self._play("bought", k, BOUGHT_S)
        for k, s in self.states.items():
            old = before[k]["state"]
            if old == "locked" and s["state"] != "locked":
                for e in self.edges:
                    if e.dst == k and e.src in bought:      # огонёк добегает по стрелке и открывает карточку
                        self._play("run", e, RUN_S, 0.15)
                        self._play("opened", k, PULSE_S, 0.1 + RUN_S)
            elif old == "unaffordable" and s["state"] == "affordable" and not bought:
                self._play("ready", k, PULSE_S)

    def _wake(self):
        if not self._timer.isActive():
            self._then = time.perf_counter()
            self._timer.start()
            self._tick()

    def _targets(self):
        for k in self.pos:
            yield self._lift, k, (-0.4 if k == self.pressed else 1.0) if k == self.hover else 0.0
        for k in (*self.pos, *self.edges):
            yield self._hot, k, 0.0 if self.hover is None else 1.0 if k in self._chain else -1.0

    def _tick(self):
        """Один кадр анимации. Всё на местах — таймер останавливается до следующего события."""
        now = time.perf_counter()
        still = not self._animated()
        k = 1.0 if still else 1 - math.exp(-min(0.1, now - self._then) * EASE)
        self._then = now
        moving = False
        for values, what, target in self._targets():
            v = values.get(what, 0.0)
            if v != target:
                v += (target - v) * k
                values[what] = target if abs(target - v) < 0.02 else v
                moving = True
        if moving:                          # подсветка цепочки касается всего дерева
            self.update()
        for _, what, _, _ in self._fx:      # и последний кадр, где эффект уже закончился
            self.update(what.rect if isinstance(what, Edge) else self._box(self.pos[what]))
        self._fx = [] if still else [f for f in self._fx if now < f[2] + f[3]]
        if still or not (moving or self._fx):
            self._timer.stop()

    def hideEvent(self, e):
        super().hideEvent(e)
        self.pressed = None
        self._set_hover(None)
        self._tick()

    # ---------------------------------------------------------------- рисование
    def paintEvent(self, e):
        if not self.pos:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        area = e.region()
        for edge in sorted(self.edges, key=self._edge_rank):
            if area.intersects(edge.rect):
                self._paint_edge(p, edge)
        if area.intersects(self._box(self.root)):
            self._paint_root(p)
        for key, rect in self.pos.items():
            if area.intersects(self._box(rect)):
                self._paint_node(p, key)

    @staticmethod
    def _box(rect):
        """Место карточки вместе с тенью и волной вокруг неё."""
        x, y, w, h = rect
        return QRectF(x, y, w, h).toAlignedRect().adjusted(-14, -14, 14, 14)

    # --- стрелки ---
    @staticmethod
    def _path(x0, y0, x1, y1, through=()):
        """Плавная линия сверху вниз; through — точки (x, y_верх, y_низ) прохода сквозь ряды.
        Начинается под карточкой: та приподнимается, и щели быть не должно."""
        path = QPainterPath(QPointF(x0, y0 - LIFT - 2))
        path.lineTo(x0, y0)
        ax, ay = x0, y0
        end = y1 - HEAD_L
        for gx, top, bottom in (*through, (x1, end - 3, end + 1)):
            my = (ay + top) / 2
            path.cubicTo(QPointF(ax, my), QPointF(gx, my), QPointF(gx, top))
            path.lineTo(gx, bottom)
            ax, ay = gx, bottom
        return path

    def _make_edges(self):
        """Все стрелки. Длинные обходят карточки по щелям между ними; у каждой своё место и в щели, и на
        краю карточки, поэтому линии не сливаются, а наконечники не закрывают друг друга."""
        row = {k: d for d, keys in self.rows.items() for k in keys}
        links = [(None, u["key"]) for u in C.UPGRADES if not u.get("requires")]
        links += [(r, u["key"]) for u in C.UPGRADES for r in u.get("requires", ())]

        def box(k):
            return self.root if k is None else self.pos[k]

        def middle(k):
            return box(k)[0] + box(k)[2] / 2
        gaps, ways = {}, {}                             # (ряд, x щели) -> стрелки; стрелка -> её щели
        for link in sorted(links, key=lambda n: (row[n[1]] - row.get(n[0], -1), middle(n[1]))):
            src, dst = link
            x, d0, d1 = middle(src), row.get(src, -1), row[dst]
            ways[link] = []
            for d in range(d0 + 1, d1):
                boxes = sorted(self.pos[k] for k in self.rows[d])
                gx = [boxes[0][0] - GAP_X / 2, *(b[0] - GAP_X / 2 for b in boxes[1:]),
                      boxes[-1][0] + boxes[-1][2] + GAP_X / 2]
                want = x + (middle(dst) - x) / (d1 - d + 1)
                x = min(gx, key=lambda v: abs(v - want) + 60 * len(gaps.get((d, v), ())))
                gaps.setdefault((d, x), []).append(link)
                ways[link].append((d, x))

        def spread(group, side, step, room):
            """Развести стрелки одной группы: {стрелка: сдвиг}, левее та, что приходит слева."""
            group = sorted(group, key=side)
            step = min(step, room / max(1, len(group) - 1))
            return {n: (i - (len(group) - 1) / 2) * step for i, n in enumerate(group)}
        lanes = {g: spread(ns, lambda n: middle(n[1]), 6, GAP_X - 4) for g, ns in gaps.items()}
        outs, ins = {}, {}
        for link in links:
            outs.setdefault(link[0], []).append(link)
            ins.setdefault(link[1], []).append(link)
        starts, ends = {}, {}
        for k, ns in outs.items():
            starts.update(spread(ns, lambda n: ways[n][0][1] if ways[n] else middle(n[1]), 22, box(k)[2] - 60))
        for k, ns in ins.items():
            ends.update(spread(ns, lambda n: ways[n][-1][1] if ways[n] else middle(n[0]), 26, box(k)[2] - 60))
        out = []
        for link in links:
            src, dst = link
            _, sy, _, sh = box(src)
            through = []
            for d, x in ways[link]:
                top = self.pos[self.rows[d][0]][1]
                through.append((x + lanes[d, x][link], top, top + CARD_H))
            tip = QPointF(middle(dst) + ends[link], box(dst)[1])
            out.append(Edge(src, dst, self._path(middle(src) + starts[link], sy + sh, tip.x(), tip.y(), through), tip))
        return out

    def _edge_state(self, e):
        """(цвет, горит): закрыто, открыто или куплено."""
        lv = self.world.levels
        if e.src is not None and lv.get(e.src, 0) < 1:
            return EDGE_OFF, False
        return (EDGE_DONE, True) if lv.get(e.dst, 0) > 0 else (EDGE_OPEN, False)

    def _edge_rank(self, e):
        """Порядок рисования: закрытые внизу, цепочка под курсором сверху."""
        return e in self._chain, (EDGE_OFF, EDGE_OPEN, EDGE_DONE).index(self._edge_state(e)[0])

    def _paint_edge(self, p, e):
        color, lit = self._edge_state(e)
        hot = self._hot.get(e, 0.0)
        run = self._fx_of("run", e)
        up = max(0.0, hot)
        p.setOpacity(1 + 0.7 * min(0.0, hot))
        if run is not None and run < 1:         # до огонька стрелка ещё закрыта
            self._stroke(p, e, EDGE_OFF, False, 0.0)
            if run > 0:
                self._stroke(p, e, color, True, 1.0, _ease(run))
        else:
            self._stroke(p, e, S.mix(color, T.TEXT, 0.45 * up) if color == EDGE_OFF else color, lit, up)
        p.setOpacity(1)

    def _stroke(self, p, e, color, lit, up, part=1.0):
        """Стрелка целиком или её начало (part < 1) с огоньком на конце."""
        def line(width, alpha, dashed=False):
            pen = QPen(S.qc(color, alpha), width)
            pen.setCapStyle(Qt.FlatCap if dashed or part < 1 else Qt.RoundCap)
            pen.setJoinStyle(Qt.RoundJoin)
            if part < 1:
                pen.setDashPattern([max(0.01, e.length * part / width), e.length / width + 1])
            elif dashed:
                pen.setDashPattern([2.5, 2])
            p.setPen(pen)
            p.setBrush(Qt.NoBrush)
            p.drawPath(e.path)
        if lit or up > 0:                           # свечение под купленной или выбранной стрелкой
            line(8 + 2 * up, 50 if lit else 50 * up)
        line((2.6 if lit else 2) + 0.8 * up, 255, color == EDGE_OFF)
        p.setPen(Qt.NoPen)
        if part < 1:
            at = e.path.pointAtPercent(e.path.percentAtLength(e.length * part))
            p.setBrush(S.qc(T.ACCENT_HOVER, 90))
            p.drawEllipse(at, 7, 7)
            p.setBrush(S.qc("#ffffff"))
            p.drawEllipse(at, 3, 3)
            return
        x, y = e.tip.x(), e.tip.y() - LIFT * self._lift.get(e.dst, 0.0)       # остриё едет вместе с карточкой
        k = 1 + 0.15 * up
        p.setBrush(S.qc(color))
        p.drawPolygon(QPolygonF([QPointF(x, y + 0.5), QPointF(x - HEAD_W * k, y - HEAD_L * k),
                                 QPointF(x + HEAD_W * k, y - HEAD_L * k)]))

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
        x, y, w, h = self.pos[key]
        hot, lift = self._hot.get(key, 0.0), self._lift.get(key, 0.0)
        shake, opened = self._fx_of("shake", key), self._fx_of("opened", key)
        p.save()
        dx = 6 * math.sin(shake * math.tau * 2.5) * (1 - shake) if shake is not None and shake < 1 else 0.0
        p.translate(dx, -LIFT * lift)
        bright = 1.0 if key == self.notice else 1 + 0.45 * min(0.0, hot)
        p.setOpacity(bright)
        if opened is not None and opened < 0.5:         # огонёк ещё бежит: карточка пока закрыта
            self._paint_card(p, key, {**s, "state": "locked"}, lift)
            p.setOpacity(bright * max(0.0, opened * 2))
        if opened is None and not lift and key != self.notice and self._fx_of("bought", key) is None:
            p.drawPixmap(QPointF(x - 2, y - 2), self._resting(p, key, s))
        elif opened is None or opened > 0:
            self._paint_card(p, key, s, lift)
        p.setOpacity(1)
        r = QRectF(x, y, w, h)
        p.setBrush(Qt.NoBrush)
        if hot > 0 and key != self.hover:               # цепочка: что нужно до неё и что она откроет
            color = T.GOOD if s["level"] > 0 else T.ACCENT if key in self._opens else T.WARN
            p.setPen(QPen(S.qc(color, 200 * hot), 2))
            p.drawRoundedRect(r, T.RADIUS_L, T.RADIUS_L)
        if key == self.hover and self.keyboard is not None:         # выбрана клавишами
            p.setPen(QPen(S.qc(T.TEXT), 2))
            p.drawRoundedRect(r.adjusted(-3, -3, 3, 3), T.RADIUS_L + 3, T.RADIUS_L + 3)
        for kind, color in (("bought", T.GOOD), ("opened", T.ACCENT), ("ready", T.ACCENT), ("need", T.WARN)):
            t = self._fx_of(kind, key)
            if t is None or not 0 <= t < 1:
                continue
            d = 11 * _ease(t)                           # волна от краёв карточки
            p.setPen(QPen(S.qc(color, 230 * (1 - t)), 3 - 1.5 * t))
            p.setBrush(S.qc(color, 70 * (1 - t) ** 2) if kind == "bought" else Qt.NoBrush)
            p.drawRoundedRect(r.adjusted(-d, -d, d, d), T.RADIUS_L + d, T.RADIUS_L + d)
        p.restore()

    def _resting(self, p, key, s):
        """Картинка спокойной карточки: пока подсвечивается цепочка, остальные не рисуются заново."""
        x, y, w, h = self.pos[key]
        dpr = p.device().devicePixelRatioF()
        have = int(w * self.money / s["cost"]) if s["state"] == "unaffordable" else 0
        sig = (w, dpr, s["state"], s["level"], s["cost"], have, C.UPGRADE_BY_KEY[key]["title"])
        hit = self._cards.get(key)
        if hit is None or hit[0] != sig:
            pix = QPixmap(math.ceil((w + 4) * dpr), math.ceil((h + 10) * dpr))
            pix.setDevicePixelRatio(dpr)
            pix.fill(Qt.transparent)
            q = QPainter(pix)
            q.setRenderHint(QPainter.Antialiasing)
            q.translate(2 - x, 2 - y)
            self._paint_card(q, key, s, 0.0)
            q.end()
            hit = self._cards[key] = sig, pix
        return hit[1]

    def _paint_card(self, p, key, s, lift):
        state = s["state"]
        fill, border, title_col = STYLE[state]
        x, y, w, h = self.pos[key]
        up = max(0.0, lift)
        refused = key == self.notice
        r = QRectF(x + 0.5, y + 0.5, w - 1, h - 1)
        if state != "locked":
            p.setPen(Qt.NoPen)
            p.setBrush(S.qc(T.SHADOW, 50 + 40 * up))
            p.drawRoundedRect(r.translated(0, 3 + 4 * lift), T.RADIUS_L, T.RADIUS_L)
        if up:
            fill = S.mix(fill, T.SURFACE_3, 0.6 * up)
            if state != "affordable":
                border = S.mix(border, T.TEXT, 0.3 * up)
        if refused:
            border = T.WARN if state == "locked" else T.BAD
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
        p.drawText(QRectF(tx, y + 8, x + w - 4 - tx, BADGE + 4), Qt.AlignLeft | Qt.AlignVCenter | Qt.TextWordWrap,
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
            fresh = self._fx_of("bought", key)
            for i in range(n):
                part = QRectF(x + 10 + i * (seg + gap), ly - 2.5, seg, 5)
                p.setBrush(S.qc(T.BORDER_SOFT if state == "locked" else T.BORDER))
                if i >= s["level"] or fresh is not None:
                    p.drawRoundedRect(part, 2, 2)
                if i < s["level"]:
                    if i == s["level"] - 1 and fresh is not None:       # новое деление наливается
                        part.setWidth(max(1.0, seg * _ease(fresh * 1.4)))
                    p.setBrush(S.qc(T.GOOD))
                    p.drawRoundedRect(part, 2, 2)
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
            p.setBrush(S.qc(T.ACCENT_PRESS if key == self.pressed else S.mix(T.ACCENT, T.ACCENT_HOVER, up)))
            p.drawRoundedRect(btn, btn.height() / 2, btn.height() / 2)
            p.setFont(self.f_pill)
            p.setPen(S.qc(T.ON_ACCENT))
            p.drawText(btn, Qt.AlignCenter, tr("Купить · {cost}", cost=S.money_str(s["cost"])))
        elif state in ("unaffordable", "noroom"):
            p.setPen(QPen(S.qc(T.BORDER_SOFT), 1))
            p.setBrush(S.qc(T.SURFACE))
            rad = btn.height() / 2
            p.drawRoundedRect(btn, rad, rad)
            text = tr("Нет места")
            if state == "unaffordable":                 # сколько уже накоплено
                text = S.money_str(s["cost"])
                have = max(0.0, min(1.0, self.money / s["cost"]))
                if have > 0:
                    p.save()
                    p.setClipRect(QRectF(btn.x(), btn.y(), btn.width() * have, btn.height()), Qt.IntersectClip)
                    p.setPen(Qt.NoPen)
                    p.setBrush(S.qc(S.mix(T.SURFACE, T.ACCENT, 0.32)))
                    p.drawRoundedRect(btn, rad, rad)
                    p.restore()
                if refused:
                    text = tr("Не хватает {short}", short=S.money_str(s["cost"] - self.money))
            p.setFont(self.f_pill)
            p.setPen(S.qc(T.BAD if refused else T.TEXT if state == "unaffordable" else T.FAINT))
            p.drawText(btn, Qt.AlignCenter, text)
        elif state == "locked":
            col, text = (T.WARN, tr("Сначала: {names}", names=", ".join(s["missing"]))) if refused else (T.FAINT, tr("закрыто"))
            icons.draw(p, "lock", QRectF(x + 10, btn.y() + 4, 14, 14), col)
            p.setFont(self.f_small)
            p.setPen(S.qc(col))
            text = QFontMetrics(self.f_small).elidedText(text, Qt.ElideRight, int(w - 38))
            p.drawText(QRectF(x + 29, btn.y(), w - 38, btn.height()), Qt.AlignLeft | Qt.AlignVCenter, text)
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

    def _chain_of(self, key):
        """Карточка, всё, что нужно купить до неё, то, что она открывает, и стрелки между ними."""
        if key is None:
            return frozenset()
        need, queue = {key}, [key]
        while queue:
            for r in C.UPGRADE_BY_KEY[queue.pop()].get("requires", ()):
                if r not in need:
                    need.add(r)
                    queue.append(r)
        out = need | set(TT.children(key))
        out.update(e for e in self.edges if e.src == key or (e.dst in need and (e.src is None or e.src in need)))
        return frozenset(out)

    def _set_hover(self, key):
        if key != self.hover:
            self.hover = key
            if key is not None:             # уходя, цепочка гаснет на своём месте
                self._chain, self._opens = self._chain_of(key), TT.children(key)
            s = self.states.get(key) if key else None
            self.setCursor(Qt.PointingHandCursor if s and s["state"] == "affordable" else Qt.ArrowCursor)
            self._wake()
            self.update()
            self.hovered.emit(key)

    def _press(self, key):
        if key != self.pressed:
            self.pressed = key
            self._wake()
            self.update()

    def mouseMoveEvent(self, e):
        gp = e.globalPosition()
        if self._drag is not None:
            x0, y0, h0, v0, moved = self._drag
            if not moved and abs(gp.x() - x0) + abs(gp.y() - y0) < 5:
                return
            self._drag = (x0, y0, h0, v0, True)
            self._press(None)
            self.area.horizontalScrollBar().setValue(int(h0 - (gp.x() - x0)))
            self.area.verticalScrollBar().setValue(int(v0 - (gp.y() - y0)))
            return
        if self.keyboard is not None and gp.toPoint() == self.keyboard:
            return                          # мышь стоит, это дерево прокрутилось под ней
        self.keyboard = None
        self._set_hover(self.key_at(e.position()))

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            gp = e.globalPosition()
            self._drag = (gp.x(), gp.y(), self.area.horizontalScrollBar().value(),
                          self.area.verticalScrollBar().value(), False)
            self.keyboard = None
            self._set_hover(self.key_at(e.position()))
            self._press(self.hover)

    def mouseReleaseEvent(self, e):
        drag, self._drag = self._drag, None
        self._press(None)
        if drag is None or drag[4]:
            return
        key = self.key_at(e.position())
        if key:
            self.buy_key(key)

    def leaveEvent(self, e):
        if self._drag is None and self.keyboard is None:
            self._set_hover(None)

    # ---------------------------------------------------------------- клавиши
    def neighbour(self, key, step):
        """Карточка рядом: step — (вбок, вниз). Без выбранной начинаем с той, что можно купить."""
        if key is None:
            ready = [k for k in self.pos if self.states[k]["state"] == "affordable"]
            return min(ready or self.pos, key=lambda k: (self.pos[k][1], self.pos[k][0]))
        x, y, _, _ = self.pos[key]
        dx, dy = step
        if dx:
            near = [k for k, b in self.pos.items() if b[1] == y and (b[0] - x) * dx > 0]
            return min(near, key=lambda k: abs(self.pos[k][0] - x), default=key)
        near = [k for k, b in self.pos.items() if (b[1] - y) * dy > 0]
        return min(near, key=lambda k: (abs(self.pos[k][1] - y), abs(self.pos[k][0] - x)), default=key)

    STEPS = {Qt.Key_Left: (-1, 0), Qt.Key_Right: (1, 0), Qt.Key_Up: (0, -1), Qt.Key_Down: (0, 1)}

    def keyPressEvent(self, e):
        mods = e.modifiers() & ~Qt.KeypadModifier
        if mods or not self.pos:
            super().keyPressEvent(e)
        elif e.key() in self.STEPS:
            self.keyboard = QCursor.pos()
            key = self.neighbour(self.hover, self.STEPS[e.key()])
            self._set_hover(key)
            x, y, w, h = self.pos[key]
            self.area.ensureVisible(int(x + w / 2), int(y + h / 2), int(w / 2 + PAD), int(h / 2 + PAD))
            self.update()
        elif e.key() in (Qt.Key_Return, Qt.Key_Enter) and self.hover:
            if not e.isAutoRepeat():
                self.buy_key(self.hover)
        else:
            super().keyPressEvent(e)        # остальное — горячие клавиши игры


class InfoCard(QWidget):
    """Описание улучшения под курсором (или общая подсказка)."""

    H = 126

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
            p.drawText(QRectF(x, r.y() + 32, wrap, 60), Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap,
                       tr("Стрелки ведут от вашего офиса к тому, что откроет покупка. "
                          "Наведите курсор на карточку, чтобы прочитать описание; нажмите, чтобы купить. "
                          "С клавиатуры: стрелки и Enter."))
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
        self._paint_effects(p, x, r.y() + 72, r.right() - T.SP4, key)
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
            rate = self.tree.world.income_per_minute()
            if rate > 0:
                line += tr("   ·   накопится за {n} мин", n=number(math.ceil(short / rate)))
        if key == self.tree.notice:                     # только что отказали: причина заметнее
            color = T.WARN if state == "locked" else T.BAD
            p.setPen(Qt.NoPen)
            p.setBrush(S.qc(color, 36))
            p.drawRoundedRect(QRectF(r.x() + T.SP2, r.bottom() - 28, r.width() - 2 * T.SP2, 22), 7, 7)
        p.setFont(self.f_small)
        p.setPen(S.qc(color))
        p.drawText(QRectF(x, r.bottom() - 26, wrap, 18), Qt.AlignLeft | Qt.AlignVCenter, line)


    def _paint_effects(self, p, x, y, right, key):
        """Строка «что изменится»: сейчас → после покупки."""
        fm = QFontMetrics(self.f_small)
        p.setFont(self.f_small)
        for name, now, then in effects(self.tree.world, key):
            parts = [(name + ": ", T.MUTED), (now, T.TEXT if then else T.GOOD)]
            if then:
                parts += [("  →  ", T.MUTED), (then, T.GOOD)]
            for text, color in parts:
                w = min(fm.horizontalAdvance(text), right - x)
                p.setPen(S.qc(color))
                p.drawText(QRectF(x, y, w + 1, 18), Qt.AlignLeft | Qt.AlignVCenter, text)
                x += w
            x += T.SP4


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


class ShopTabs:
    """Вкладки магазина. pages: имя -> виджет, который берёт клавиатуру."""

    HINTS = i18n.data({"upgrades": "Покупка открывает улучшения, к которым ведут её стрелки.",
                        "looks": "Меняет только вид. Купленное остаётся у вас: переключать можно бесплатно.",
                        "decor": "Предметы ни на что не влияют, зато отзываются на щелчок. Ставьте их куда угодно."})

    def __init__(self, panel, switch, stack, hint, pages):
        self.panel, self.switch, self.stack, self.hint, self.pages = panel, switch, stack, hint, pages
        self.current = "upgrades"
        switch.changed.connect(self.show)

    def show(self, name):
        self.current = name
        self.switch.set_value(name)
        self.stack.setCurrentIndex(list(self.pages).index(name))
        self.panel.setFocusProxy(self.pages[name])      # открыли магазин — стрелки и Enter уже работают
        self.retranslate()
        if self.panel.visible:
            self.panel.focus()

    def retranslate(self):
        self.hint.setText(tr(self.HINTS[self.current]))

    def set_world(self, world):
        for page in self.pages.values():
            page.set_world(world)

    def refresh(self):
        self.pages[self.current].refresh()


def build_shop(panel, world, on_buy, on_look=None, on_decor=None, on_place=None):
    """Тело окна «Магазин». Возвращает (дерево, подпись денег); вкладки лежат в panel.tabs.

    on_look(ключ): купить или выбрать вид, on_decor(ключ): купить предмет, on_place(ключ): взять его со склада."""
    from .wares import DecorPage, LooksPage, WaresArea
    from .widgets import Segmented, label
    lay = panel.body_layout
    head = QWidget()
    hl = QVBoxLayout(head)
    hl.setContentsMargins(T.SP5, T.SP3, T.SP5, T.SP2)
    hl.setSpacing(T.SP2)
    row = QHBoxLayout()
    names = [("upgrades", tr("Улучшения")), ("looks", tr("Кастомизация"))]
    if C.DECOR_ON:
        names.append(("decor", tr("Декор")))
    switch = Segmented(names, "upgrades")
    row.addWidget(switch)
    row.addStretch(1)
    money = label("", tone="money", size=13, weight=S.QFont.DemiBold)
    row.addWidget(money)
    hl.addLayout(row)
    hint = label("", tone="muted", size=9.5, wrap=True)
    hl.addWidget(hint)
    lay.addWidget(head)

    def refused(_key):
        panel.app.sounds.play("deny")
    area = TreeArea(world, on_buy)
    area.canvas.refused.connect(refused)
    tree = QWidget()
    tl = QVBoxLayout(tree)
    tl.setContentsMargins(0, 0, 0, 0)
    tl.setSpacing(0)
    tl.addWidget(area, 1)
    wrap = QWidget()
    wl = QVBoxLayout(wrap)
    wl.setContentsMargins(T.SP3, T.SP2, T.SP3, T.SP3)
    wl.addWidget(InfoCard(area.canvas))
    tl.addWidget(wrap)
    looks = WaresArea(LooksPage, world)
    looks.canvas.acted.connect(lambda _do, key: on_look and on_look(key))
    wares = {"looks": looks}
    if C.DECOR_ON:
        decor = wares["decor"] = WaresArea(DecorPage, world)
        decor.canvas.acted.connect(lambda do, key: (on_place if do == "place" else on_decor)(key))
    stack = QStackedWidget()
    for w in (tree, *wares.values()):
        stack.addWidget(w)
    pages = {"upgrades": area.canvas, **{name: w.canvas for name, w in wares.items()}}
    for page in pages.values():
        page.anim_on = lambda: panel.anim_on
        if page is not area.canvas:
            page.refused.connect(refused)
    lay.addWidget(stack, 1)
    panel.tabs = ShopTabs(panel, switch, stack, hint, pages)
    panel.tabs.show("upgrades")
    return area.canvas, money
