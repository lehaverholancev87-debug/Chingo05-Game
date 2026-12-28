"""Знакомство с игрой: несколько коротких страниц с живыми картинками, а в конце быстрые настройки.

Само показывается один раз, новому игроку (см. App._open_initial), потом открывается из настроек.
Картинки рисует QPainter: scene(p, t), где t — секунды от начала страницы. Каждая сцена идёт по кругу.
Если анимации выключены, показывается один кадр."""

import math
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QFont, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import QHBoxLayout, QSizePolicy, QStackedWidget, QVBoxLayout, QWidget

from .. import config as C
from .. import i18n
from ..i18n import tr
from . import icons
from . import style as S
from . import theme as T
from .menu import Card, setting_row
from .shop import ICON as UPGRADE_ICONS
from .widgets import Button, Divider, ScrollPage, Segmented, Switch, label, set_tone

W, H = 620.0, 250.0         # размер сцены; на экран она вписывается целиком
FRAME_MS = 33
FLOOR = 196.0               # на этой высоте стоят боты и мебель
VISOR, SHELL, EYE = "#141b2e", "#f7f9fd", "#7deaff"


# ------------------------------------------------------------------ рисунки
def _ease(v):
    v = max(0.0, min(1.0, v))
    return v * v * (3 - 2 * v)


def _box(p, x, y, w, h, r, fill, border=None):
    p.setPen(QPen(S.qc(border), 1.2) if border else Qt.NoPen)
    p.setBrush(S.qc(fill))
    p.drawRoundedRect(QRectF(x, y, w, h), r, r)


def _oval(p, x, y, rx, ry, fill, alpha=255):
    p.setPen(Qt.NoPen)
    p.setBrush(S.qc(fill, alpha))
    p.drawEllipse(QPointF(x, y), rx, ry)


def _text(p, x, y, w, h, text, font, color, flags=Qt.AlignCenter):
    p.setFont(font)
    p.setPen(S.qc(color))
    p.drawText(QRectF(x, y, w, h), flags, text)


def floor(p, x0, x1):
    """Полоса плиток: дальний ряд уже ближнего."""
    n = max(1, round((x1 - x0) / 52))
    mid = (x0 + x1) / 2
    p.setPen(Qt.NoPen)
    for row, (y0, y1) in enumerate(((FLOOR - 22, FLOOR), (FLOOR, FLOOR + 28))):
        k0, k1 = 0.94 + row * 0.03, 0.97 + row * 0.03
        for i in range(n):
            a, b = x0 + (x1 - x0) * i / n, x0 + (x1 - x0) * (i + 1) / n
            p.setBrush(S.qc(S.mix(T.SURFACE_2, T.ACCENT, 0.10 if (i + row) % 2 else 0.20)))
            p.drawPolygon([QPointF(mid + (v - mid) * k, y) for v, k, y in
                           ((a + 1, k0, y0 + 1), (b - 1, k0, y0 + 1), (b - 1, k1, y1 - 1), (a + 1, k1, y1 - 1))])


def bot(p, x, color, t, walk=False, face=0, carry=None, busy=False, happy=False):
    """Бот стоит в точке x. face: -1 смотрит влево, 1 вправо; carry — цвет папки в руках."""
    step = math.sin(t * 11) if walk else 0.0
    y = FLOOR + 8 - abs(step) * 3
    dark = S.mix(color, "#101426", 0.25)
    _oval(p, x, FLOOR + 10, 25, 6, T.SHADOW, 90)
    for s in (-1, 1):
        _oval(p, x + s * 9 + face * step * s * 5, FLOOR + 6 - max(0.0, s * step) * 5, 9, 6, dark)
    _box(p, x - 17, y - 38, 34, 32, 13, SHELL)
    _box(p, x - 9 + face * 4, y - 30, 18, 15, 6, color)
    swing = step * 5 if walk else math.sin(t * 16) * 2.5 if busy else math.sin(t * 2.4) * 0.8
    up = 9 if carry or busy else 0
    for s in (-1, 1):
        _oval(p, x + s * (20 - up * 0.4) + face * up * 0.8, y - 19 - up * 0.5 + s * swing, 6, 6, color)
    if carry:
        p.save()
        p.translate(x + face * 14, y - 23)
        p.rotate(face * -8)
        _box(p, -13, -9, 26, 18, 3, "#ffffff")
        _box(p, -13, -6, 26, 16, 3, carry)
        p.restore()
    hy = y - 78 + math.sin(t * 2.4) * 0.8
    p.setPen(QPen(S.qc(dark), 2.4))
    p.drawLine(QPointF(x, hy), QPointF(x, hy - 7))
    lamp = T.GOOD if busy else "#69c8ff"
    _oval(p, x, hy - 9, 7, 7, lamp, int(60 + 40 * math.sin(t * 4)))
    _oval(p, x, hy - 9, 3.6, 3.6, lamp)
    for s in (-1, 1):
        _oval(p, x + s * 29, hy + 22, 5, 8, dark)
    _box(p, x - 29, hy, 58, 43, 19, color)
    _box(p, x - 21 + face * 5, hy + 10, 42, 26, 11, VISOR)
    blink = 0.15 if t % 3.7 < 0.13 else 1.0
    for s in (-1, 1):
        ex, ey = x + s * 9 + face * 7, hy + 22
        if happy:
            p.setPen(QPen(S.qc(EYE), 2.6, Qt.SolidLine, Qt.RoundCap))
            p.setBrush(Qt.NoBrush)
            p.drawArc(QRectF(ex - 4.5, ey - 3, 9, 9), 20 * 16, 140 * 16)
        else:
            _oval(p, ex, ey, 3.6, 5.6 * blink, EYE)


def tray(p, x, color, down, papers=0):
    """Лоток: стрелка вверх — здесь берут, вниз — здесь сдают."""
    _oval(p, x, FLOOR + 10, 36, 6, T.SHADOW, 90)
    for i in range(papers):
        _box(p, x - 22 + i % 2 * 3, FLOOR - 40 - i * 5, 42, 8, 2, "#ffffff")
        _box(p, x - 22 + i % 2 * 3, FLOOR - 38 - i * 5, 42, 6, 2, T.TASK["doc"])
    _box(p, x - 32, FLOOR - 32, 64, 40, 8, color)
    _box(p, x - 35, FLOOR - 35, 70, 9, 4, "#ffffff")
    s = 1 if down else -1
    cy = FLOOR - 9
    p.setPen(QPen(S.qc("#ffffff"), 3.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.setBrush(Qt.NoBrush)
    p.drawLine(QPointF(x, cy - 7 * s), QPointF(x, cy + 7 * s))
    p.drawPolyline([QPointF(x - 6, cy + s), QPointF(x, cy + 7 * s), QPointF(x + 6, cy + s)])


def desk(p, x, t, progress=None):
    """Стол с монитором; progress — доля сделанной работы, None — стол свободен."""
    col = T.TASK["doc"]
    _oval(p, x, FLOOR + 10, 44, 6, T.SHADOW, 90)
    for s in (-1, 1):
        _box(p, x + s * 34 - 4, FLOOR - 24, 8, 32, 2, "#8a93a6")
    _box(p, x - 5, FLOOR - 44, 10, 18, 2, "#dfe4ec")
    _box(p, x - 32, FLOOR - 88, 64, 46, 6, "#2c3448")
    _box(p, x - 28, FLOOR - 84, 56, 38, 3, S.mix(col, "#101426", 0.55))
    if progress is None:
        icons.draw(p, "doc", QRectF(x - 10, FLOOR - 75, 20, 20), S.mix(col, "#ffffff", 0.6))
    else:
        for i in range(3):
            w = 18 + (int(t * 5) + i * 7) % 4 * 8
            _box(p, x - 22, FLOOR - 78 + i * 8, w, 4, 2, ("#ffffff", "#ffe08a", S.mix(col, "#ffffff", 0.5))[i])
        _box(p, x - 23, FLOOR - 54, 46, 5, 2.5, "#101426")
        _box(p, x - 23, FLOOR - 54, max(5, 46 * progress), 5, 2.5, "#ffffff")
    _box(p, x - 44, FLOOR - 32, 88, 10, 4, "#e9d3b4")


def reward(p, x, age, text="+$12"):
    """Монета и сумма, взлетающие над «Отправкой»."""
    if not 0 <= age < 1:
        return
    p.setOpacity(min(1.0, (1 - age) * 2.5))
    y = FLOOR - 58 - age * 46
    _oval(p, x - 24, y, 9, 9, T.GOLD)
    _oval(p, x - 24, y, 5.5, 5.5, S.mix(T.GOLD, "#ffffff", 0.45))
    _text(p, x - 12, y - 14, 60, 28, text, S.semi(13), T.MONEY, Qt.AlignVCenter | Qt.AlignLeft)
    p.setOpacity(1)


def tag(p, x, y, text, on):
    """Команда над местом, где она работает; on — выполняется сейчас."""
    w = len(text) * 8.2 + 22
    _box(p, x - w / 2, y, w, 26, 9, T.ACCENT if on else T.SURFACE_2, None if on else T.BORDER)
    _text(p, x - w / 2, y, w, 26, text, S.mono(10), T.ON_ACCENT if on else T.MUTED)


# ------------------------------------------------------------------ сцены
def scene_team(p, t):
    floor(p, 40, 580)
    tray(p, 84, T.ACCENT, False, 3)
    tray(p, 536, T.GOOD, True)
    trip, lo, hi = 6.0, 140.0, 482.0
    order = []
    for i, color in enumerate(("#ffcc4d", "#5bc0eb", "#ff6b9d")):
        ph = (t / trip + i / 3 + 0.08) % 1
        there = ph < 0.5
        k = _ease(ph * 2 if there else 2 - ph * 2)
        order.append((there, lo + (hi - lo) * k, color, 1 if there else -1))
        reward(p, 536, (ph - 0.5) * trip / 1.1)
    for there, x, color, face in sorted(order):       # с задачей — ближе к зрителю
        bot(p, x, color, t + x * 0.001, True, face, T.TASK["doc"] if there else None)


def scene_cycle(p, t):
    """Один бот: взял, дошёл, сделал, дошёл, сдал."""
    t %= 8.0
    xs = 92.0, 300.0, 528.0
    stage = 0 if t < 1.2 else 1 if 2.6 <= t < 4.6 else 2 if 6.0 <= t < 7.6 else None
    floor(p, 40, 580)
    tray(p, xs[0], T.ACCENT, False, 2 if t > 0.8 else 3)
    desk(p, xs[1] + 14, t, (t - 2.6) / 2 if stage == 1 else None)
    tray(p, xs[2], T.GOOD, True)
    for i, text in enumerate(("bot.take()", "bot.work()", "bot.deliver()")):
        tag(p, (92, 310, 520)[i], 24, text, i == stage)
    a, b, c = xs[0] + 62, xs[1] - 58, xs[2] - 66
    walk = 1.2 <= t < 2.6 or 4.6 <= t < 6.0
    x = a + (b - a) * _ease((t - 1.2) / 1.4) if t < 4.6 else b + (c - b) * _ease((t - 4.6) / 1.4)
    face = -1 if t < 0.9 else 1
    carry = T.TASK["doc"] if 0.8 < t < 6.4 and stage != 1 else None
    bot(p, x, "#ffcc4d", t, walk, face, carry, stage == 1, t >= 6.4)
    reward(p, xs[2] + 4, (t - 6.4) / 1.4)


CODE = ('bot.move("left")', "bot.take()", 'bot.move("right", 3)', "bot.work()")
STEPS = (1.2, 2.0, 2.8, 4.6, 6.8)       # когда начинается каждая строка и когда всё закончилось


def scene_code(p, t):
    """Слева программа, справа бот выполняет её строка за строкой."""
    t %= 7.8
    line = next((i for i in range(4) if STEPS[i] <= t < STEPS[i + 1]), None)
    _box(p, 22, 22, 266, 206, 12, T.EDITOR["bg"], T.ACCENT)
    _box(p, 23, 23, 264, 40, 11, T.TERM_BAR)
    press = 0.7 < t < 1.0
    r = QRectF(34, 29, 122, 28)
    if press:
        r.adjust(2, 1, -2, -1)
    _box(p, r.x(), r.y(), r.width(), r.height(), 8, T.ACCENT_PRESS if press else T.ACCENT)
    icons.draw(p, "play", QRectF(r.x() + 10, r.y() + 8, 12, 12), T.ON_ACCENT)
    _text(p, r.x() + 26, r.y(), r.width() - 32, r.height(), tr("Запустить"), S.semi(9.5), T.ON_ACCENT)
    left = Qt.AlignVCenter | Qt.AlignLeft
    mono = S.mono(10.5)
    for i, code in enumerate(CODE):
        y = 78 + i * 34
        if i == line:
            _box(p, 28, y, 254, 28, 5, T.EDITOR["exec_line"])
        _text(p, 32, y, 20, 28, str(i + 1), mono, T.ACCENT if i == line else T.EDITOR["gutter_fg"])
        _text(p, 64, y, 224, 28, code, mono, T.EDITOR["fg"], left)
    if t < 1.0:                                 # указатель мыши нажимает «Запустить»
        k = _ease(t / 0.7)
        x, y = 210 - 80 * k, 120 - 72 * k
        p.setPen(QPen(S.qc("#101426"), 1.2))
        p.setBrush(S.qc("#ffffff"))
        p.drawPolygon([QPointF(x + a, y + b) for a, b in ((0, 0), (0, 17), (4, 13), (7, 20), (10, 19), (7, 12), (12, 12))])
    floor(p, 306, 606)
    tray(p, 344, T.ACCENT, False, 3 if t < 2.6 else 2)
    desk(p, 552, t, (t - 4.6) / 2.2 if line == 3 else None)
    home, near, far = 440.0, 402.0, 490.0
    x = home + (near - home) * _ease((t - 1.2) / 0.8) if t < 2.8 else near + (far - near) * _ease((t - 2.8) / 1.8)
    bot(p, x, "#ffcc4d", t, line in (0, 2), -1 if 1.2 <= t < 2.8 else 1,
        T.TASK["doc"] if t > 2.6 and line != 3 else None, line == 3, t > 6.8)


SHOP = (("loops", "while, for"), ("logic", "if, else"), ("sensors", "bot.x, bot.y"))


def scene_shop(p, t):
    """Карточки магазина открываются одна за другой."""
    t %= 7.0
    y, w, h, step = 82, 166, 124, 200
    for i in range(2):
        on = t > 2.3 + i * 1.6
        x = 27 + i * step + w
        p.setPen(QPen(S.qc(T.ACCENT if on else T.BORDER), 3 if on else 2, Qt.SolidLine if on else Qt.DotLine))
        p.drawLine(QPointF(x, y + h / 2), QPointF(x + step - w, y + h / 2))
    _box(p, W / 2 - 62, 22, 124, 34, 17, T.SURFACE_2, T.BORDER)
    left = 130 - sum((40, 40, 50)[i] for i in range(3) if t > 1.2 + i * 1.6)
    _text(p, W / 2 - 62, 22, 124, 34, i18n.money(left), S.semi(13), T.MONEY)
    for i, (key, code) in enumerate(SHOP):
        at = 1.2 + i * 1.6
        x, got = 27 + i * step, t > at
        pop = math.sin(min(1.0, (t - at) / 0.35) * math.pi) * 0.05 if got else 0.0
        p.save()
        p.translate(x + w / 2, y + h / 2)
        p.scale(1 + pop, 1 + pop)
        p.translate(-w / 2, -h / 2)
        ready = got or i == 0 or t > at - 1.6
        _box(p, 0, 0, w, h, 14, T.ACCENT_SOFT if got else T.SURFACE_2, T.ACCENT if got else T.BORDER)
        p.setOpacity(1.0 if ready else 0.5)
        _oval(p, w / 2, 32, 19, 19, T.ACCENT if got else T.SURFACE_3)
        icons.draw(p, UPGRADE_ICONS.get(key, "gear") if ready else "lock", QRectF(w / 2 - 10, 22, 20, 20),
                   T.ON_ACCENT if got else T.MUTED)
        _text(p, 4, 56, w - 8, 26, C.UPGRADE_BY_KEY[key]["title"], S.semi(11), T.TEXT)
        _text(p, 4, 84, w - 8, 24, code, S.mono(9.5), T.EDITOR["api"] if got else T.MUTED)
        p.restore()
        if at - 0.5 < t < at:                   # монета летит от денег к карточке
            k = _ease((t - at + 0.5) / 0.5)
            cx, cy = W / 2 + (x + w / 2 - W / 2) * k, 56 + (y + 20 - 56) * k
            _oval(p, cx, cy, 8, 8, T.GOLD)
            _oval(p, cx, cy, 4.8, 4.8, S.mix(T.GOLD, "#ffffff", 0.45))


# сцена и её кадр без анимации
SCENES = ((scene_team, 1.3), (scene_cycle, 3.8), (scene_code, 5.6), (scene_shop, 3.4))
PAGES = i18n.data([
    ["Роботы работают за вас",
     "Боты носят задачи по офису и зарабатывают деньги. Сами они ничего не решают: "
     "что делать, говорит ваша программа на Python."],
    ["Взять, сделать, сдать",
     "Задачу берут во «Входящих», выполняют за столом и несут в «Отправку». "
     "Чем быстрее бот справится, тем больше заплатят."],
    ["Программу пишете вы",
     "Команды идут сверху вниз, по одной в строке. Нажмите «Запустить» или Ctrl+Enter, и бот их выполнит. "
     "Опыт не нужен: первая программа уже начата, а справка всегда под рукой."],
    ["Магазин открывает новое",
     "За заработанные деньги вы получаете циклы, условия и другие команды, а ещё столы и новых ботов. "
     "Справка сразу покажет, как пользоваться покупкой."],
    ["Настроим под себя?",
     "Можно ничего не менять: всё это и многое другое есть в настройках."],
])
LAST = len(PAGES) - 1


# ------------------------------------------------------------------ виджеты
class Scene(QWidget):
    """Картинка страницы. Пока она на экране, перерисовывается по таймеру."""

    def __init__(self, animated):
        super().__init__()
        self.animated = animated            # функция: включены ли анимации
        self.index = 0
        self._t0 = time.perf_counter()
        self.setMinimumHeight(170)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.update)

    def play(self, index):
        self.index = index
        self._t0 = time.perf_counter()
        self._tune()
        self.update()

    def _tune(self):
        if self.isVisible() and self.animated():
            self.timer.start(FRAME_MS)
        else:
            self.timer.stop()

    def showEvent(self, e):
        super().showEvent(e)
        self._tune()

    def hideEvent(self, e):
        super().hideEvent(e)
        self.timer.stop()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        g = QLinearGradient(0, 0, 0, r.height())
        g.setColorAt(0, S.qc(T.VOID_TOP))
        g.setColorAt(1, S.qc(T.VOID_BOTTOM))
        p.setPen(QPen(S.qc(T.BORDER_SOFT), 1))
        p.setBrush(g)
        p.drawRoundedRect(r, T.RADIUS_M, T.RADIUS_M)
        k = min(r.width() / W, r.height() / H)
        p.translate(r.center().x() - W * k / 2, r.center().y() - H * k / 2)
        p.scale(k, k)
        draw, still = SCENES[self.index]
        draw(p, time.perf_counter() - self._t0 if self.timer.isActive() else still)


class Dots(QWidget):
    """Точки страниц: сколько всего и где мы сейчас."""

    def __init__(self, count):
        super().__init__()
        self.count, self.index = count, 0
        self.setFixedSize(count * 16 + 12, 12)

    def set(self, index):
        self.index = index
        self.update()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        x = 2
        for i in range(self.count):
            w = 20 if i == self.index else 8
            _box(p, x, 2, w, 8, 4, T.ACCENT if i == self.index else T.BORDER)
            x += w + 8


class IntroCard(Card):
    """Страницы знакомства и быстрые настройки. Язык можно сменить на любой странице."""

    W = 720

    def __init__(self, screen):
        super().__init__(screen, tr("Знакомство с игрой"))
        app = self.app
        self.screen_ = screen
        self.index = 0
        self.setFocusPolicy(Qt.StrongFocus)
        self.b_back.hide()                          # вместо «Назад» здесь «Пропустить»
        self.head.setContentsMargins(T.SP5, T.SP4 + 2, T.SP5, T.SP3)
        self.lang_top = self._language()
        self.head.addWidget(self.lang_top)
        self.b_skip = Button(tr("Пропустить"), None, "ghost", height=34)
        self.b_skip.clicked.connect(screen.show_main)
        self.head.addWidget(self.b_skip)

        self.stack = QStackedWidget()
        show = QWidget()
        lay = QVBoxLayout(show)
        lay.setContentsMargins(T.SP5, T.SP4, T.SP5, T.SP3)
        lay.setSpacing(0)
        self.scene = Scene(lambda: screen.anim_on)
        lay.addWidget(self.scene, 1)
        lay.addSpacing(T.SP4)
        self.title = label("", size=17, weight=QFont.DemiBold)
        lay.addWidget(self.title)
        lay.addSpacing(6)
        self.text = label("", tone="muted", size=11, wrap=True)
        self.text.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        self.text.setMinimumHeight(66)              # три строки: картинка не прыгает от страницы к странице
        lay.addWidget(self.text)
        self.stack.addWidget(show)
        self.stack.addWidget(self._build_settings())
        self.outer.addWidget(self.stack, 1)

        self.outer.addWidget(Divider())
        foot = QHBoxLayout()
        foot.setContentsMargins(T.SP5 - 4, T.SP3, T.SP5, T.SP4)
        foot.setSpacing(T.SP2)
        self.b_prev = Button(tr("Назад"), "chevron_left", "ghost", height=36)
        keep = self.b_prev.sizePolicy()
        keep.setRetainSizeWhenHidden(True)          # точки стоят на месте и на первой странице
        self.b_prev.setSizePolicy(keep)
        self.b_prev.clicked.connect(lambda: self.go(-1))
        foot.addWidget(self.b_prev)
        foot.addStretch(1)
        self.dots = Dots(len(PAGES))
        foot.addWidget(self.dots)
        foot.addStretch(1)
        self.b_restart = Button(tr("Перезапустить"), "reset", "secondary", height=36,
                                tip=tr("Сохранить игру и перезапустить, чтобы применить масштаб"))
        self.b_restart.clicked.connect(app.restart_app)
        foot.addWidget(self.b_restart)
        self.b_next = Button("", None, "primary", height=36)
        self.b_next.setMinimumWidth(130)
        self.b_next.clicked.connect(lambda: self.go(1))
        foot.addWidget(self.b_next)
        self.outer.addLayout(foot)

    def _language(self):
        c = Segmented([("ru", "Русский"), ("en", "English")], i18n.language())
        c.changed.connect(lambda v: self.app.change_setting("language", v))
        return c

    def _build_settings(self):
        app, st = self.app, self.app.settings
        self.page = page = ScrollPage(margins=(T.SP5, T.SP4, T.SP5, T.SP3))
        body = page.layout_
        self.set_title = label("", size=17, weight=QFont.DemiBold)
        body.addWidget(self.set_title)
        body.addSpacing(6)
        self.set_text = label("", tone="muted", size=11, wrap=True)
        body.addWidget(self.set_text)
        body.addSpacing(T.SP2)
        lang = self._language()
        scale = Segmented([(v, f"{v}%") for v in (90, 100, 110, 125)], st["ui_scale"], min_seg=60)
        scale.changed.connect(lambda v: (app.change_setting("ui_scale", v), self.sync()))
        sound = Segmented([(0, tr("Выкл.")), (30, tr("Тихо")), (60, tr("Средне")), (100, tr("Громко"))], st["sound"],
                          min_seg=60)
        sound.changed.connect(lambda v: (app.change_setting("sound", v), app.sounds.play("deliver")))
        mode = Segmented([(False, tr("Окно")), (True, tr("Полный экран"))], st["fullscreen"])
        mode.changed.connect(lambda v: app.change_setting("fullscreen", v))
        anim = Switch("")
        anim.setFixedWidth(36)
        anim.toggled.connect(lambda v: app.change_setting("animations", bool(v)))
        self.ctrls = {"language": lang, "ui_scale": scale, "sound": sound, "fullscreen": mode, "animations": anim}
        rows = (("Язык / Language", tr("Меняется сразу, перезапуск не нужен"), lang),
                (tr("Масштаб интерфейса"), tr("Размер текста, кнопок и окон"), scale),
                (tr("Звук"), tr("Сигналы о деньгах, заданиях и ошибках"), sound),
                (tr("Режим экрана"), tr("Окно во весь экран или полноэкранный режим"), mode),
                (tr("Анимации"), tr("Плавные окна и меню, эффекты в офисе"), anim))
        for i, (title, desc, ctrl) in enumerate(rows):
            if i:
                body.addWidget(Divider())
            w, d = setting_row(title, desc, ctrl)
            if ctrl is scale:
                self.scale_desc = d
            body.addWidget(w)
        body.addStretch(1)
        return page

    # ------------------------------------------------------------ страницы
    def start(self):
        self.show_page(0)

    def show_page(self, index):
        self.index = max(0, min(LAST, index))
        if self.index < LAST:
            self.scene.play(self.index)
        self.stack.setCurrentIndex(self.index == LAST)
        self.sync()
        self.setFocus()                 # стрелки листают, пока игрок сам не выбрал кнопку

    def go(self, d):
        if d > 0 and self.index == LAST:
            self.finish()
        else:
            self.show_page(self.index + d)

    def finish(self):
        if self.app.is_new_player():
            self.screen_.show_new_game()        # выбирать не из чего: сразу в игру
        else:
            self.screen_.show_main()

    def sync(self):
        """Тексты страницы и значения настроек: после перехода и после смены языка."""
        title, text = PAGES[min(self.index, LAST - 1)]
        self.title.setText(title)
        self.text.setText(text)
        self.set_title.setText(PAGES[LAST][0])
        self.set_text.setText(PAGES[LAST][1])
        last = self.index == LAST
        self.b_prev.setVisible(self.index > 0)
        self.b_next.setText(tr("Дальше") if not last else
                            tr("Начать игру") if self.app.is_new_player() else tr("Готово"))
        self.dots.set(self.index)
        self.lang_top.setVisible(not last)      # на последней странице язык есть среди настроек
        self.lang_top.set_value(i18n.language())
        st = self.app.settings
        for key, c in self.ctrls.items():
            if isinstance(c, Switch):
                c.blockSignals(True)
                c.setChecked(st[key])
                c.blockSignals(False)
                c.update()
            else:
                c.set_value(i18n.language() if key == "language" else st[key])
        pending = st["ui_scale"] != self.app.ui_scale_applied
        self.scale_desc.setText(tr("Применится после перезапуска") if pending else tr("Размер текста, кнопок и окон"))
        set_tone(self.scale_desc, "warn" if pending else "muted")
        self.b_restart.setVisible(last and pending)
        self.scene.update()

    def first_focus(self):
        self.setFocus()

    # ------------------------------------------------------------ клавиши
    def keyPressEvent(self, e):
        k = e.key()
        if k in (Qt.Key_Return, Qt.Key_Enter):
            w = self.focusWidget()
            if isinstance(w, Button) and w.hasFocus():
                w.click()                       # выбрали кнопку сами — нажимаем её
            elif not e.isAutoRepeat():
                self.go(1)
        elif k == Qt.Key_Space and self.hasFocus():
            self.go(1)
        elif k in (Qt.Key_Right, Qt.Key_PageDown):
            if self.index < LAST:
                self.go(1)
        elif k in (Qt.Key_Left, Qt.Key_PageUp):
            self.go(-1)
        else:
            super().keyPressEvent(e)            # вверх и вниз — по кнопкам, Esc закрывает меню карточки
