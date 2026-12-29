"""Моменты офиса: что только что случилось с ботами и столами. Без Qt.

Мир хранит лишь то, что есть сейчас. Moments сравнивает его с прошлым кадром и помнит, когда бот
взял задачу, закончил, сдал, выпил кофе или упал с космического корабля. По этим меткам рисовальщики
показывают жесты, искры и прилёт; сам мир об этом не знает и работает как прежде."""

import math
import random
import weakref

from .. import config as C
from . import theme as T


def bot_color(c):
    """Как office.bot_color, но без Qt."""
    return T.BOT_COLORS[C.BOT_COLORS.index(c) % len(T.BOT_COLORS)] if c in C.BOT_COLORS else c


GOLD = "#f5b93a"
# сколько секунд живёт эффект
LIFE = {"aim": 0.40, "take": 0.65, "done": 0.85, "deliver": 0.95, "coffee": 1.0, "error": 0.8, "desk": 0.7,
        "land": 0.75, "rank": 1.7, "fast": 1.2, "upgrade": 1.3, "paint": 0.8, "firework": 1.9,
        "cheer": 0.9, "find": 1.2}
ON_BOT = ("error", "rank", "coffee", "land", "paint", "cheer")      # эти эффекты идут вслед за ботом
GAP_S = 3.0                     # кадров не было дольше: игрок вернулся из меню, задним числом ничего не играем
MOST = 40                       # больше эффектов сразу не показываем
# новый бот прилетает на космическом корабле: до какой секунды что происходит
HOVER, RELEASE, LAND, STAND = 0.65, 0.85, 1.32, 1.75    # корабль завис, бот выпал, ударился о пол, выпрямился
GONE = 2.20                     # корабль улетел
HEIGHT = 3.1                    # на какой высоте он висит, в клетках


class Moment:
    __slots__ = ("kind", "x", "y", "t", "who", "color", "seed", "start")

    def __init__(self, kind, x, y, t, who=None, color=GOLD, seed=0):
        self.kind, self.x, self.y, self.t, self.who, self.color, self.seed = kind, x, y, t, who, color, seed
        self.start = None               # откуда летит папка: заполняет рисовальщик


def _part(age, a, b):
    """Какая доля времени от a до b прошла, от 0 до 1."""
    return max(0.0, min(1.0, (age - a) / (b - a)))


def ship(age):
    """Где корабль: сдвиг от клетки бота (x, y), высота, крен в градусах и размер. None: уже улетел."""
    if not 0 <= age < GONE:
        return None
    far, away = (1 - _part(age, 0, HOVER)) ** 3, _part(age, LAND - 0.1, GONE) ** 2
    bob = 0.06 * math.sin(age * 9)
    return (8 * far - 7 * away, -3 * far - 3 * away, HEIGHT + 2 * far + 3 * away + bob, 16 * far - 22 * away,
            max(0.02, min(1.0, age * 7, (GONE - age) * 6)))


def beam(age):
    """Яркость луча под кораблём, от 0 до 1."""
    return min(_part(age, HOVER - 0.1, RELEASE), 1 - _part(age, LAND - 0.15, LAND + 0.1))


def fallen(age):
    """Доля падения: 0 — ещё у люка, 1 — на полу."""
    return _part(age, RELEASE, LAND) ** 2


def height(age):
    """Высота ступней падающего бота, в клетках: от люка до пола и один отскок."""
    if age < LAND:
        return (HEIGHT - 0.75) * (1 - fallen(age))
    k = _part(age, LAND, LAND + 0.22)
    return 0.22 * 4 * k * (1 - k)


def squash(age):
    """Во сколько раз бот выше обычного: вытянут на лету, сплющен от удара, потом пружинит."""
    if age < LAND:
        return 1 + 0.12 * fallen(age)
    k = _part(age, LAND, STAND)
    return 1 - 0.36 * math.cos(k * 9) * (1 - k) ** 2


class Moments:
    def __init__(self):
        self.on = True                  # настройка «Анимации»: без неё ни искр, ни корабля
        self.live = []
        self.arrivals = {}              # id бота -> (когда за ним вылетел корабль, клетка)
        self.welcome = False            # новая игра: и первых ботов пусть сбросит корабль
        self._last = {}                 # (id бота, что) -> когда было
        self._world = None
        self._t = None
        self._bots, self._desks, self._rank = {}, [], 0
        self._paint, self._levels, self._fast = {}, {}, 0
        self._n = 0

    def since(self, who, what, t):
        """Сколько секунд назад это было с ботом (бесконечность: не было)."""
        return t - self._last.get((who, what), -math.inf)

    def arrival_age(self, who, t):
        """Сколько секунд назад за новым ботом вылетел корабль или None, если всё уже кончилось."""
        hit = self.arrivals.get(who)
        return None if hit is None else t - hit[0]

    def add(self, kind, x, y, t, who=None, color=GOLD):
        if who is not None:
            self._last[who, kind] = t
        if self.on:
            self._n += 1
            self.live.append(Moment(kind, x, y, t, who, color, self._n))
            del self.live[:-MOST]

    @staticmethod
    def _look(b):
        return b.cmd, b.task, b.task is not None and b.task.done, bool(b.error)

    def _note(self, world):
        self._paint = {b.id: b.color for b in world.bots}
        self._levels, self._fast = dict(world.levels), world.fast_delivered

    def _adopt(self, world):
        """Другой мир или долгий перерыв: всё, что есть, было тут всегда."""
        self._world = weakref.ref(world)
        self.live.clear()
        self.arrivals.clear()
        self._last.clear()
        self._bots = {b.id: self._look(b) for b in world.bots}
        self._desks = list(world.desks)
        self._rank = world.rank_index
        self._note(world)

    def update(self, world, t):
        """Раз в кадр. True, если мир принят заново."""
        fresh = self.welcome or self._world is None or self._world() is not world or not 0 <= t - self._t <= GAP_S
        self._t = t
        if fresh:
            self._adopt(world)
            if self.welcome and self.on:
                self.arrivals = {b.id: (t, (b.x, b.y)) for b in world.bots}
            self.welcome = False
            return True
        self.live = [m for m in self.live if t - m.t < LIFE[m.kind]]
        spots = {b.id: (b.x, b.y) for b in world.bots}
        for who, (born, cell) in list(self.arrivals.items()):
            if t - born >= LAND and (who, "land") not in self._last:
                self.add("land", *spots.get(who, cell), t, who)
            if t - born >= GONE or not self.on or who not in spots:
                del self.arrivals[who]
        for b in world.bots:
            old, now = self._bots.get(b.id), self._look(b)
            if old is None:
                if self.on:
                    self.arrivals[b.id] = (t, (b.x, b.y))
            elif old != now:
                self._changed(world, b, old, now, t)
            self._bots[b.id] = now
        for d in world.desks:                           # переставленный стол не новый
            if not any(d is old for old in self._desks):
                self.add("desk", d.x, d.y, t)
        self._desks = list(world.desks)
        if world.rank_index > self._rank:
            for b in world.bots:
                self.add("rank", b.x, b.y, t, b.id)
            for i in range(6):                          # салют за дальним краем офиса, залп за залпом
                self.add("firework", 1.0 + i * 5 % 13, -1.4, t + i * 0.28, None, CONFETTI[i % len(CONFETTI)])
        if world.fast_delivered > self._fast:
            self.add("fast", *world.outbox_pos, t)
        if any(n > self._levels.get(k, 0) for k, n in world.levels.items() if k != "hire" and k[:5] != "desk_"):
            self.add("upgrade", (C.GRID_W - 1) / 2, (C.GRID_H - 1) / 2, t, None, T.ACCENT)
        for b in world.bots:
            if self._paint.get(b.id, b.color) != b.color:
                self.add("paint", b.x, b.y, t, b.id, bot_color(b.color))
        self._note(world)
        self._rank = world.rank_index
        return False

    def _changed(self, world, b, old, now, t):
        (cmd0, task0, done0, err0), (cmd, task, done, err) = old, now
        if task0 is not None and task is not task0:
            self.add("deliver", *world.outbox_pos, t, b.id, T.TASK[task0.kind])
        if task is not None and task is not task0:
            at = b.x, b.y                               # лотков может быть несколько
            self.add("take", *(at if at in world.inboxes else world.inbox_pos), t, b.id, T.TASK[task.kind])
        if done and task is task0 and not done0:
            self.add("done", b.x, b.y, t, b.id, T.TASK[task.kind])
        if cmd0 is not None and cmd0 is not cmd and cmd0.name == "drink" and cmd0.result:
            self.add("coffee", *world.coffee_pos, t, b.id, T.WARN)
        if err and not err0:
            self.add("error", b.x, b.y, t, b.id, T.BAD)
        if cmd is not None and cmd is not cmd0 and cmd.result is None and cmd.name in ("take", "work", "deliver",
                                                                                      "drink"):
            if cmd.name == "take":
                self._last[b.id, "taking"] = t          # папка уже летит из лотка
            self.add("aim", b.x, b.y, t, b.id, {"take": T.ACCENT, "deliver": T.GOOD, "drink": T.WARN}.get(
                cmd.name) or T.TASK[b.task.kind])


def hop(age):
    """Высота прыжка бота, которого подбодрили, в клетках."""
    return 0.18 * abs(math.sin(age * 9)) * (1 - age / 0.7) if 0 <= age < 0.7 else 0.0


def find_size(f, tick):
    """Размер монеты на полу от 0 до 1: выпрыгивает, а перед тем как пропасть, мигает."""
    left = (f["until"] - tick) / C.TICKS_PER_SEC
    k = max(0.0, min(1.0, (tick - f["born"]) / 6, left * 3))
    return k * (0.8 + 0.2 * math.sin(left * 12)) if left < 5 else k


# ------------------------------------------------------------------ частицы
# вид: (сколько, разлёт в стороны, скорость вверх, тяжесть, размер, высота начала, из чего)
BURSTS = {
    "take": (6, 0.45, 1.3, 1.2, 0.045, 0.50, "star"),
    "done": (10, 0.75, 1.7, 2.6, 0.055, 0.95, "star"),
    "deliver": (12, 0.80, 2.5, 4.4, 0.045, 0.55, "chip"),
    "coffee": (9, 0.75, 0.9, -0.2, 0.05, 0.45, "star"),
    "error": (8, 0.75, 1.5, 3.6, 0.045, 1.10, "star"),
    "desk": (10, 1.05, 0.35, 0.3, 0.085, 0.07, "puff"),
    "land": (14, 1.25, 0.35, 0.3, 0.095, 0.06, "puff"),
    "rank": (12, 0.80, 2.9, 3.0, 0.045, 1.15, "chip"),
    "fast": (9, 0.60, 3.2, 5.2, 0.42, 0.60, "coin"),
    "cheer": (9, 0.65, 1.6, 1.0, 0.06, 1.00, "star"),
    "find": (10, 0.70, 3.0, 5.2, 0.40, 0.40, "coin"),
    "paint": (16, 0.95, 1.7, 4.6, 0.05, 0.60, "drop"),
}
WING = ("#ff9a5c", "#6fa8ff", "#ffd34e", "#ff8ab8")
CONFETTI = ("#ff6b9d", "#ffd34e", "#4ecdc4", "#6fa8ff", "#c08bff")


def _colors(m):
    return {"deliver": (GOLD, "#ffe9a8", m.color), "rank": CONFETTI,
            "desk": ("#ffffff",), "land": ("#ffffff",), "coffee": (T.WARN, "#fff0b8"),
            "fast": (GOLD,), "find": (GOLD,), "paint": (m.color,)}.get(m.kind, (m.color, "#ffffff"))


def particles(m, t):
    """Частицы эффекта сейчас: (из чего, x, y, z от середины клетки, размер, поворот, цвет, доля жизни)."""
    if m.kind == "firework":
        yield from _firework(m, t)
    elif m.kind == "upgrade":
        yield from _wave(m, t)
    if m.kind not in BURSTS:
        return
    n, out, up, fall, size, z0, what = BURSTS[m.kind]
    age, k = t - m.t, (t - m.t) / LIFE[m.kind]
    if not 0 <= k < 1:
        return
    rnd, cols = random.Random(m.seed), _colors(m)
    for i in range(n):
        a, sp, lift = (i + rnd.random() * 0.7) * math.tau / n, rnd.uniform(0.6, 1.0), rnd.uniform(0.65, 1.0)
        r = out * sp * age * (1.6 - 0.6 * k) + 0.05
        z = max(0.03, z0 + up * lift * age - fall * age * age / 2)
        s = size * (0.5 + k if what == "puff" else min(1.0, k * 8) * (1 - k ** 3))
        yield what, math.cos(a) * r, math.sin(a) * r, z, s, a + age * 7 * (sp - 0.3), cols[i % len(cols)], k


def _firework(m, t):
    """Ракета взлетает с хвостом искр и раскрывается шаром."""
    age, rise = t - m.t, 0.45
    if age < 0 or age >= LIFE["firework"]:
        return
    rnd = random.Random(m.seed)
    top = rnd.uniform(2.3, 3.2)
    if age < rise:
        for i in range(5):
            k = max(0.0, age / rise - i * 0.07)
            yield "star", 0.0, 0.0, 0.3 + (top - 0.3) * k * (2 - k), 0.13 - i * 0.02, i, "#ffe9a8", age / rise
        return
    a, k = age - rise, (age - rise) / (LIFE["firework"] - rise)
    r = 1.7 * (1 - (1 - k) ** 3)
    for i in range(40):
        up = 1 - 2 * (i + 0.5) / 40                     # точки ровно по шару
        side, turn = math.sqrt(1 - up * up), i * 2.39996
        yield ("star", math.cos(turn) * side * r, math.sin(turn) * side * r, top + up * r - 0.55 * a * a,
               0.15 * (1 - k ** 2) * (0.7 + 0.3 * math.sin(a * 30 + i)), turn, m.color if i % 3 else "#ffffff", k)


def _wave(m, t):
    """Улучшение куплено: от середины офиса разбегаются искры."""
    age, rnd = t - m.t, random.Random(m.seed)
    for i in range(34):
        x, y = rnd.uniform(-0.48, 0.48) * C.GRID_W, rnd.uniform(-0.48, 0.48) * C.GRID_H
        k = (age - math.hypot(x, y) * 0.09) / 0.6
        if 0 < k < 1:
            yield "star", x, y, 0.1 + 0.9 * k, 0.13 * math.sin(math.pi * k), i, m.color if i % 3 else "#ffffff", k


# ------------------------------------------------------------------ то, что идёт всё время
def around(world, places, t):
    """Дымка вокруг ботов: искры работы, пыль из-под ног, капли усталости, дым ошибки. places: {бот: (x, y)}.
    Вид тот же, что у particles(), но x и y — настоящие."""
    fast = world.levels.get("motors", 0) >= 3
    for b in world.bots:
        if b.id not in places:
            continue
        (x, y), c = places[b.id][:2], b.cmd
        what = c.name if c is not None and c.result is None else None
        if what == "work" and b.task is not None:       # над клавиатурой всплывают кусочки работы
            for i in range(4):
                k = (t * 0.8 + i / 4 + b.id * 0.3) % 1
                yield ("chip" if i % 2 else "star", x + 0.22 + 0.30 * math.sin(i * 2.6 + b.id), y - 0.40, 0.75 + 0.95 * k,
                       0.055 * math.sin(math.pi * k), t * 2 + i, T.TASK[b.task.kind] if i % 3 else "#ffffff", k)
        elif what == "move" and c.data:
            dx, dy = c.data[2] - c.data[0], c.data[3] - c.data[1]
            for i in range(3 if fast else 2):
                k = (t * 2.4 + i / 3 + b.id * 0.2) % 1
                far = 0.12 + (0.62 if fast else 0.28) * k
                yield ("puff", x - dx * far + dy * 0.08 * (i - 1), y - dy * far + dx * 0.08 * (i - 1), 0.05 + 0.08 * k,
                       0.03 + 0.045 * k, 0.0, "#9fe8ff" if fast else "#ffffff", 0.35 + 0.65 * k)
        if b.error:
            for i in range(3):
                k = (t * 0.55 + i / 3) % 1
                yield ("puff", x + 0.08 * math.sin(k * 7 + i * 2), y, 1.10 + 0.75 * k, 0.05 + 0.10 * k, 0.0, "#4a4f63",
                       0.3 * k + 0.1 if k < 0.6 else k)
        elif b.energy <= 0:
            for i in (-1, 1):
                k = (t * 0.8 + (i + 1) * 0.25 + b.id * 0.4) % 1
                yield ("drop", x + i * (0.30 + 0.16 * k), y + 0.12, 0.95 + 0.25 * k - 0.75 * k * k,
                       0.045 * min(1.0, 5 * (1 - k)), 0.0, "#8fd8ff", k)


# где это всё летает: x0, y0, x1, y1 и высота (по ним считается, что перерисовывать)
HAZE = (-1.2, -1.3, C.GRID_W + 0.9, C.GRID_H + 1.0, 2.6)


def ambient(rank, t, lift=None):
    """Жизнь вокруг офиса: бабочки над газоном, в больших офисах огоньки, у самых крутых золотые блёстки.
    lift(дальний ли край, x) -> высота предметов там: бабочки летят над ними."""
    if rank < 4:
        for i in range(4):
            a = t * (0.30 + i * 0.05) + i * 1.9         # петляют над дальним и ближним краем
            back = i % 2 == 0
            x = C.GRID_W * (0.5 + 0.46 * math.sin(a)) + 0.3 * math.sin(a * 5)
            y0, wide = (-0.75, 0.22) if back else (C.GRID_H + 0.55, 0.12)
            y = y0 + wide * math.sin(a * 3.7 + i)
            way = math.atan2(3.7 * wide * math.cos(a * 3.7 + i), C.GRID_W * 0.46 * math.cos(a) + 1.5 * math.cos(a * 5))
            z = max(0.55, lift(back, x)) if lift else 1.75 if back else 1.0
            yield "wing", x, y, z + 0.40 + 0.11 * math.sin(a * 6), 0.17, way, WING[i], (t * 3.2 + i * 0.3) % 1
        return
    cols = (GOLD, "#fff0b8") if rank >= 6 else (T.ACCENT, "#9fb4ff")
    for i in range(16):
        k = (t * 0.13 + i * 0.618) % 1
        side, along = i % 4, (i * 0.381) % 1
        x, y = ((along * C.GRID_W, -0.6), (-0.55, along * C.GRID_H), (C.GRID_W + 0.4, along * C.GRID_H),
                (along * C.GRID_W, C.GRID_H + 0.4))[side]
        yield ("star" if rank >= 6 else "drop", x + 0.15 * math.sin(t + i), y + 0.12 * math.cos(t * 0.8 + i), 0.15 + 1.5 * k,
               (0.16 if rank >= 6 else 0.045) * math.sin(math.pi * k), t + i, cols[i % 2], k)
