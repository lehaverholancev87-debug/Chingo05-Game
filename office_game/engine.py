"""Игровой мир: офис, боты, задачи, деньги. Работает по тикам."""

import math
import random
import threading
from collections import deque

from . import config as C
from . import lessons
from .i18n import data, tr
from .quests import Quests


class StopScript(BaseException):
    """Бросается в потоке бота, когда программу остановили."""


class Task:
    __slots__ = ("kind", "created", "done")

    def __init__(self, kind, created):
        self.kind = kind
        self.created = created
        self.done = False


class Desk:
    __slots__ = ("x", "y", "kind", "user", "claimed_by")

    def __init__(self, x, y, kind):
        self.x, self.y, self.kind = x, y, kind
        self.user = None        # бот, который сейчас работает за столом
        self.claimed_by = None  # бот, который «забронировал» стол через find_desk()


class Command:
    __slots__ = ("name", "args", "total", "left", "event", "result", "data", "where", "cheered")

    def __init__(self, name, args, where=None):
        self.name = name
        self.where = where      # (окно, строка) в программе игрока или None
        self.args = args
        self.total = 1
        self.left = 1
        self.event = threading.Event()
        self.result = None
        self.data = None
        self.cheered = False    # игрок уже подбодрил бота за этим делом


class Bot:
    def __init__(self, bot_id, x, y, color, energy):
        self.id = bot_id
        self.x, self.y = x, y
        self.color = color
        self.energy = energy
        self.task = None
        self.cmd = None
        self.speech = ""
        self.speech_until = 0
        self.error = False
        self.last_fail = {}     # причина -> тик (чтобы не спамить в консоль)
        self.treat_at = 0       # с какого тика его снова можно угостить кофе


# что бот отвечает на щелчок
THANKS = data(["Привет!", "Спасибо!", "Стараюсь!", "Бип-буп!", "Мы справимся!"])


class World:
    HELP = True                     # игрок может помогать ботам мышью (в испытаниях нельзя)

    def __init__(self, save=None, log=None, rng=random):
        self.rng = rng              # откуда берётся порядок задач
        self.lock = threading.RLock()
        self.log = log or (lambda *a, **k: None)
        self.tick = 0
        self.money = C.START_MONEY
        self.total_earned = 0
        self.delivered = 0
        self.fast_delivered = 0
        self.levels = {u["key"]: 0 for u in C.UPGRADES}
        self.desk_order = ["doc"]
        self.inbox = []
        self.desks = []
        self.bots = []
        self.floaters = []
        self.events = deque(maxlen=64)      # что случилось: имена звуков, их забирает интерфейс
        self.earn_history = deque()
        self.spawn_acc = 0.0
        self.banner = None          # (текст, до какого тика)
        self.rank_index = 0
        self.trials = {}            # id испытания -> лучший результат (см. trials.py)
        self.bot_colors = {}        # id бота -> цвет, который выбрал игрок
        self.luck = random.Random()     # случайности для игрока: порядок задач (rng) от них не зависит
        self.call_at = 0            # с какого тика можно снова позвать клиента
        self.find = None            # монета на полу: {"x", "y", "born", "until", "amount"}
        self._find_in = self._find_delay()

        if save:
            self.money = save.get("money", self.money)
            self.total_earned = save.get("total_earned", 0)
            self.delivered = save.get("delivered", 0)
            self.fast_delivered = save.get("fast_delivered", 0)
            for k, v in save.get("levels", {}).items():
                if k in self.levels:
                    self.levels[k] = int(v)
            self.trials = dict(save.get("trials", {}))
            self.bot_colors = self._saved_colors(save.get("bot_colors"))
            order = [k for k in save.get("desk_order", []) if k in C.TASK_TYPES]
            if order:
                self.desk_order = order[: len(C.DESK_SLOTS)]

        self.quests = Quests(self, (save or {}).get("quests"))
        # сохранение старше уроков?
        self.older_save = bool(save) and not any(k in save.get("levels", {}) for k in lessons.KEYS)
        if self.older_save:
            lessons.unlock_all(self)        # в нём всё было открыто, так и оставляем
        for kind in self.desk_order:
            self._place_desk(kind)
        for _ in range(1 + self.levels["hire"]):
            self._add_bot()
        self.rank_index = self._rank_for(self.total_earned)
        # пара задач для старта
        for _ in range(2):
            self._spawn_task()

    # ------------------------------------------------------------------ save
    def to_save(self):
        with self.lock:
            return {
                "money": self.money,
                "total_earned": self.total_earned,
                "delivered": self.delivered,
                "fast_delivered": self.fast_delivered,
                "levels": dict(self.levels),
                "desk_order": list(self.desk_order),
                "quests": self.quests.to_save(),
                "trials": dict(self.trials),
                "bot_colors": {str(i): c for i, c in self.bot_colors.items()},
            }

    # ----------------------------------------------------------- множители
    def has(self, key):
        return self.levels.get(key, 0) > 0

    @property
    def move_mult(self):
        return 1 + 0.2 * self.levels["motors"]

    @property
    def work_mult(self):
        return (1 + 0.25 * self.levels["cpu"]) * (C.RTX_FACTOR if self.has("rtx5090") else 1)

    @property
    def income_mult(self):
        return (1 + 0.2 * self.levels["contracts"]) * (1 + C.RANK_BONUS * self.rank_index)

    @property
    def spawn_interval(self):
        return C.BASE_SPAWN_INTERVAL / (1 + 0.25 * self.levels["marketing"])

    @property
    def max_energy(self):
        return int(C.ENERGY_MAX * (1 + 0.5 * self.levels["battery"]))

    def income_per_minute(self):
        return sum(a for _, a in self.earn_history)

    # --------------------------------------------------------------- объекты
    def _place_desk(self, kind):
        if len(self.desks) >= len(C.DESK_SLOTS):
            return None
        x, y = C.DESK_SLOTS[len(self.desks)]
        d = Desk(x, y, kind)
        self.desks.append(d)
        return d

    def _add_bot(self):
        i = len(self.bots)
        x, y = C.BOT_START[i % len(C.BOT_START)]
        b = Bot(i + 1, x, y, self.bot_color(i + 1), self.max_energy)
        self.bots.append(b)
        return b

    # ---------------------------------------------------------- цвета ботов
    @staticmethod
    def _saved_colors(data):
        """Цвета из сохранения; всё непонятное пропускаем."""
        if not isinstance(data, dict):
            return {}
        return {int(i): c for i, c in data.items() if str(i).isdecimal() and c in C.BOT_PALETTE}

    def bot_color(self, bot_id):
        return self.bot_colors.get(bot_id) or C.BOT_COLORS[(bot_id - 1) % len(C.BOT_COLORS)]

    def paint_bots(self, colors):
        """Перекрасить ботов: {id: цвет}. Кого в словаре нет, тот обычного цвета."""
        with self.lock:
            self.bot_colors = dict(colors)
            for b in self.bots:
                b.color = self.bot_color(b.id)

    def bots_home(self):
        """Поставить ботов на их места у «Входящих»."""
        with self.lock:
            for i, b in enumerate(self.bots):
                b.x, b.y = C.BOT_START[i % len(C.BOT_START)]

    def desk_at(self, x, y):
        for d in self.desks:
            if d.x == x and d.y == y:
                return d
        return None

    def unlocked_kinds(self):
        return [k for k in C.TASK_ORDER if any(d.kind == k for d in self.desks)]

    def _spawn_task(self):
        kinds = self.unlocked_kinds()
        if not kinds:
            return
        weights = [sum(1 for d in self.desks if d.kind == k) for k in kinds]
        kind = self.rng.choices(kinds, weights)[0]
        if len(self.inbox) < C.INBOX_CAPACITY:      # после выбора: порядок задач не зависит от того, было ли место
            self.inbox.append(Task(kind, self.tick))

    # ------------------------------------------------------------------ тик
    def step(self):
        with self.lock:
            self.tick += 1
            self.spawn_acc += 1
            interval = self.spawn_interval
            while self.spawn_acc >= interval:
                self.spawn_acc -= interval
                self._spawn_task()
            if self.tick % C.TICKS_PER_SEC == 0:
                self.quests.check()        # цели «доход», «ботов», «купить» и «аврал»
                self._update_find()

            for b in self.bots:
                c = b.cmd
                if c is None:
                    continue
                c.left -= 1
                if c.left <= 0:
                    self._complete(b, c)

            if self.floaters:
                self.floaters = [f for f in self.floaters if self.tick - f["born"] < 40]
            limit = self.tick - 60 * C.TICKS_PER_SEC
            while self.earn_history and self.earn_history[0][0] < limit:
                self.earn_history.popleft()

    # ------------------------------------------------------------- команды
    def submit(self, bot, name, args, alive=None, where=None):
        """Вызывается из потока бота. Возвращает Command, который надо дождаться."""
        with self.lock:
            if alive is not None and not alive():
                raise StopScript()
            if bot.cmd is not None:          # «осиротевшая» команда от прошлого запуска
                self._cancel(bot)
            c = Command(name, args, where)
            ticks = self._begin(bot, c)
            if bot.energy <= 0 and name in ("move", "work"):
                ticks *= C.TIRED_FACTOR
            ticks = max(1, int(round(ticks)))
            c.total = c.left = ticks
            bot.cmd = c
            return c

    def _fail(self, bot, c, reason, quiet=False, detail=""):
        """reason бот говорит вслух, detail добавляется только в «Выводе»."""
        c.result = False
        if reason:
            self.say(bot, reason, 1.5)
            last = bot.last_fail.get(reason, -10_000)
            if not quiet and self.tick - last > 10 * C.TICKS_PER_SEC:
                bot.last_fail[reason] = self.tick
                text = f"{reason}. {detail}" if detail else reason
                script, line = c.where or (None, None)
                if line is None:
                    self.log(tr("Бот {id}: {reason}", id=bot.id, reason=text), "warn")
                else:
                    where = tr("строка {line}", line=line)
                    if script is not None:
                        where = tr("«{name}», {where}", name=script, where=where)
                    self.log(tr("Бот {id} ({where}): {reason}", id=bot.id, where=where, reason=text), "warn")
        return C.FAIL_TICKS

    def _where_desk(self, bot):
        """Где бот и где ближайший стол для его задачи: по двум клеткам игрок сам найдёт ошибку."""
        here = tr("Я на {pos}", pos=(bot.x, bot.y))
        desks = [d for d in self.desks if d.kind == bot.task.kind]
        if not desks:
            return here
        d = min(desks, key=lambda d: abs(d.x - bot.x) + abs(d.y - bot.y))
        return here + ", " + tr("стол «{kind}» на {pos}", kind=C.TASK_TYPES[d.kind]["name"], pos=(d.x, d.y))

    def _begin(self, bot, c):
        name = c.name
        pos = (bot.x, bot.y)

        if name == "move":
            dx, dy = c.args[0]
            nx, ny = bot.x + dx, bot.y + dy
            if not (0 <= nx < C.GRID_W and 0 <= ny < C.GRID_H):
                return self._fail(bot, c, tr("Там стена!"))
            c.data = (bot.x, bot.y, nx, ny)
            return C.MOVE_TICKS / self.move_mult

        if name == "take":
            if pos != C.INBOX_POS:
                return self._fail(bot, c, tr("Я не у «Входящих» {pos}", pos=C.INBOX_POS), detail=tr("Я на {pos}", pos=pos))
            if bot.task is not None:
                return self._fail(bot, c, tr("У меня уже есть задача"))
            kind = c.args[0]
            for i, t in enumerate(self.inbox):
                if kind is None or t.kind == kind:
                    c.data = self.inbox.pop(i)
                    return C.TAKE_TICKS
            return self._fail(bot, c, tr("Задач нет"), quiet=True)

        if name == "work":
            if bot.task is None:
                return self._fail(bot, c, tr("Нет задачи в руках"))
            if bot.task.done:
                return self._fail(bot, c, tr("Задача уже готова — несите на выход"))
            desk = self.desk_at(*pos)
            if desk is None:
                return self._fail(bot, c, tr("Здесь нет стола"), detail=self._where_desk(bot))
            if desk.kind != bot.task.kind:
                need = C.TASK_TYPES[bot.task.kind]["name"]
                return self._fail(bot, c, tr("Нужен стол «{need}»", need=need), detail=self._where_desk(bot))
            if desk.user is not None and desk.user is not bot:
                return self._fail(bot, c, tr("Стол занят"), quiet=True)
            desk.user = bot
            c.data = desk
            return C.TASK_TYPES[bot.task.kind]["work"] / self.work_mult

        if name == "deliver":
            if pos != C.OUTBOX_POS:
                return self._fail(bot, c, tr("Я не у «Отправки» {pos}", pos=C.OUTBOX_POS), detail=tr("Я на {pos}", pos=pos))
            if bot.task is None:
                return self._fail(bot, c, tr("Нечего сдавать"))
            if not bot.task.done:
                return self._fail(bot, c, tr("Задача ещё не сделана!"))
            return C.DELIVER_TICKS

        if name == "drink":
            if pos != C.COFFEE_POS:
                return self._fail(bot, c, tr("Кофемашина в {pos}", pos=C.COFFEE_POS), detail=tr("Я на {pos}", pos=pos))
            return C.DRINK_TICKS

        if name == "wait":
            return max(1, c.args[0] * C.TICKS_PER_SEC)

        return self._fail(bot, c, tr("Неизвестная команда {name}", name=name))

    def _complete(self, bot, c):
        bot.cmd = None
        if c.result is False:           # команда провалилась ещё на старте
            c.event.set()
            return
        name = c.name
        if name == "move":
            bot.x, bot.y = c.data[2], c.data[3]
            bot.energy = max(0, bot.energy - C.ENERGY_MOVE)
            c.result = True
        elif name == "take":
            bot.task = c.data
            self.events.append("take")
            c.result = True
        elif name == "work":
            desk = c.data
            desk.user = None
            if desk.claimed_by is bot:
                desk.claimed_by = None
            bot.task.done = True
            self.events.append("done")
            bot.energy = max(0, bot.energy - C.ENERGY_WORK)
            c.result = True
        elif name == "deliver":
            c.result = self._pay(bot)
        elif name == "drink":
            bot.energy = min(self.max_energy, bot.energy + math.ceil(self.max_energy * C.DRINK_SHARE))
            self.events.append("coffee")
            self.say(bot, tr("Ммм, кофе!"), 1.2)
            self.quests.on_drink()
            c.result = True
        elif name == "wait":
            c.result = True
        c.event.set()

    def _pay(self, bot):
        task = bot.task
        bot.task = None
        info = C.TASK_TYPES[task.kind]
        age = self.tick - task.created
        dl = C.deadline(task.kind)
        text = "+${amount}"
        fast = late = False
        if age <= dl * 0.5:
            fast = True
            mult, text, color = C.FAST_BONUS, "+${amount} БЫСТРО!", "#ffd84d"
            self.fast_delivered += 1
        elif age <= dl:
            mult, color = 1.0, "#7dff9b"
        else:
            mult = max(C.SLOW_MIN, 1 - 0.6 * (age - dl) / dl)
            color, text = "#ff9a7a", "+${amount} опоздание"
            late = True
        amount = max(1, int(round(info["reward"] * mult * self.income_mult)))
        self.money += amount
        self.total_earned += amount
        self.delivered += 1
        self.events.append("fast" if fast else "deliver")
        self.earn_history.append((self.tick, amount))
        self.floaters.append({"x": C.OUTBOX_POS[0], "y": C.OUTBOX_POS[1],
                              "text": tr(text, amount=amount), "color": color, "born": self.tick})
        self._check_rank()
        self.quests.on_deliver(task.kind, fast, late)
        return amount

    def _check_rank(self):
        new = self._rank_for(self.total_earned)
        while self.rank_index < new:
            self.rank_index += 1
            name = C.RANKS[self.rank_index][1]
            if self.rank_index == len(C.RANKS) - 1:
                self.banner = (tr("ПОБЕДА! Ваш офис — САМЫЙ КРУТОЙ!"), self.tick + 200)
                self.log(tr("ПОБЕДА! Вы стали самой крутой компанией в мире!"), "rank")
            else:
                self.banner = (tr("Новый ранг: {name}!", name=name), self.tick + 80)
                self.log(tr("Новый ранг: «{name}». Доход +{bonus}% навсегда!", name=name,
                            bonus=int(C.RANK_BONUS * 100)), "rank")

    @staticmethod
    def _rank_for(total):
        idx = 0
        for i, (need, _) in enumerate(C.RANKS):
            if total >= need:
                idx = i
        return idx

    def say(self, bot, text, seconds=2.0):
        with self.lock:
            bot.speech = str(text)[:40]
            bot.speech_until = self.tick + int(seconds * C.TICKS_PER_SEC)

    def bot_say(self, bot, text):
        """bot.say() из программы игрока: в отличие от служебных реплик считается для заданий."""
        with self.lock:
            self.say(bot, text)
            self.quests.on_say()

    # ------------------------------------------------------- помощь игрока
    def _bot(self, bot_id):
        return next((b for b in self.bots if b.id == bot_id), None)

    def cheer(self, bot_id):
        """Подбодрить бота. True, если он от этого закончит работу быстрее."""
        with self.lock:
            b = self._bot(bot_id)
            if b is None:
                return False
            c, helped = b.cmd, False
            if self.HELP and c is not None and c.name == "work" and c.result is None and not c.cheered:
                c.cheered = helped = True
                c.left = max(1, round(c.left * (1 - C.CHEER_CUT)))
            self.say(b, tr("Ой, гляньте мой код!") if b.error else tr("Кофе бы…") if b.energy <= 0 else
                     tr("Ускоряюсь!") if helped else self.luck.choice(THANKS), 1.5)
            return helped

    def treat_wait(self, bot_id):
        """Через сколько секунд бота можно угостить кофе; 0: уже можно, None: не нужно или нельзя."""
        with self.lock:
            b = self._bot(bot_id)
            if b is None or not self.HELP or b.energy >= self.max_energy:
                return None
            return max(0, math.ceil((b.treat_at - self.tick) / C.TICKS_PER_SEC))

    def treat(self, bot_id):
        """Принести боту чашку кофе прямо в руки. True, если он её выпил."""
        with self.lock:
            if self.treat_wait(bot_id) != 0:
                return False
            b = self._bot(bot_id)
            b.treat_at = self.tick + C.TREAT_S * C.TICKS_PER_SEC
            b.energy = min(self.max_energy, b.energy + math.ceil(self.max_energy * C.DRINK_SHARE))
            self.say(b, tr("Ммм, кофе!"), 1.5)
            return True

    def thirsty(self):
        """Номер самого уставшего бота, которого сейчас можно угостить, или None."""
        with self.lock:
            ready = [b for b in self.bots if self.treat_wait(b.id) == 0]
            return min(ready, key=lambda b: b.energy).id if ready else None

    def call_wait(self):
        """Через сколько секунд можно позвать клиента; 0: уже можно, None: нельзя или лоток полон."""
        with self.lock:
            if not self.HELP or len(self.inbox) >= C.INBOX_CAPACITY:
                return None
            return max(0, math.ceil((self.call_at - self.tick) / C.TICKS_PER_SEC))

    def call_client(self):
        """Позвать клиента: во «Входящих» сразу появится задача. True, если он откликнулся."""
        with self.lock:
            if self.call_wait() != 0:
                return False
            self.call_at = self.tick + C.CALL_S * C.TICKS_PER_SEC
            self._spawn_task()
            return True

    def _find_delay(self):
        return self.luck.randint(*C.FIND_EVERY_S)

    def _update_find(self):
        """Раз в секунду: пока боты работают, на свободной клетке иногда появляется монета."""
        if self.find is not None:
            if self.tick >= self.find["until"]:
                self.find = None
            return
        if not self.HELP or all(b.cmd is None for b in self.bots):
            return
        self._find_in -= 1
        if self._find_in > 0:
            return
        self._find_in = self._find_delay()
        busy = {C.INBOX_POS, C.OUTBOX_POS, C.COFFEE_POS, *C.DESK_SLOTS, *((b.x, b.y) for b in self.bots)}
        x, y = self.luck.choice([(x, y) for x in range(C.GRID_W) for y in range(C.GRID_H) if (x, y) not in busy])
        best = max((C.TASK_TYPES[d.kind]["reward"] for d in self.desks), default=0)
        self.find = {"x": x, "y": y, "born": self.tick, "until": self.tick + C.FIND_LIFE_S * C.TICKS_PER_SEC,
                     "amount": max(1, round(best * self.income_mult))}

    def pick_find(self):
        """Подобрать монету с пола. Возвращает, сколько в ней было (0: её уже нет).
        Это не заработок: на ранг и доход в минуту находка не влияет."""
        with self.lock:
            f, self.find = self.find, None
            if f is None:
                return 0
            self.money += f["amount"]
            self.floaters.append({"x": f["x"], "y": f["y"], "text": f"+${f['amount']}", "color": "#ffd84d",
                                  "born": self.tick})
            return f["amount"]

    # ----------------------------------------------------------- остановка
    def _cancel(self, bot):
        c = bot.cmd
        if c is None:
            return
        bot.cmd = None
        if c.result is not False:
            if c.name == "work" and c.data is not None:
                c.data.user = None
            elif c.name == "take" and c.data is not None:
                self.inbox.insert(0, c.data)
        c.result = False
        c.event.set()

    def cancel_all(self):
        with self.lock:
            for b in self.bots:
                self._cancel(b)
            for d in self.desks:
                d.claimed_by = None

    def reset_errors(self):
        with self.lock:
            for b in self.bots:
                b.error = False
                b.last_fail.clear()

    def set_error(self, bot):
        with self.lock:
            bot.error = True
            self.say(bot, tr("Ошибка!"), 3)

    # ---------------------------------------------------------------- сканер
    def find_desk(self, bot, kind):
        with self.lock:
            for d in self.desks:
                if d.claimed_by is bot:
                    d.claimed_by = None
            best, best_dist = None, math.inf
            for d in self.desks:
                if d.kind != kind or (d.user is not None and d.user is not bot):
                    continue
                if d.claimed_by is not None:
                    continue
                dist = abs(d.x - bot.x) + abs(d.y - bot.y)
                if dist < best_dist:
                    best, best_dist = d, dist
            if best is None:
                return None
            best.claimed_by = bot
            return (best.x, best.y)

    # --------------------------------------------------------------- магазин
    def missing_requirements(self, key):
        """Ключи улучшений из requires, которые ещё не куплены (пустой список: открыто).

        Уже купленное улучшение считается открытым всегда: старые сохранения, где
        оно куплено без предшественников, продолжают работать."""
        if self.levels.get(key, 0) > 0:
            return []
        return [r for r in C.UPGRADE_BY_KEY[key].get("requires", ()) if self.levels.get(r, 0) < 1]

    def requirements_met(self, key):
        return not self.missing_requirements(key)

    def buy(self, key):
        """Возвращает (успех, сообщение, новый_бот_или_None)."""
        with self.lock:
            u = C.UPGRADE_BY_KEY[key]
            lvl = self.levels[key]
            if lvl >= u["max"]:
                return False, tr("Уже максимальный уровень"), None
            missing = self.missing_requirements(key)
            if missing:                      # действует и в режиме бесконечных денег
                names = ", ".join(tr("«{name}»", name=C.UPGRADE_BY_KEY[m]["title"]) for m in missing)
                return False, tr("«{title}» пока закрыто: сначала купите {names}", title=u["title"], names=names), None
            if key.startswith("desk_") and len(self.desks) >= len(C.DESK_SLOTS):
                return False, tr("В офисе нет места для столов"), None
            cost = C.upgrade_cost(key, lvl)
            if self.money < cost:
                return False, tr("Не хватает денег: нужно ${cost}", cost=cost), None
            self.money -= cost
            self.levels[key] += 1
            new_bot = None
            if key == "hire":
                new_bot = self._add_bot()
                self.events.append("ship")
            elif key.startswith("desk_"):
                kind = key[5:]
                self.desk_order.append(kind)
                self._place_desk(kind)
            elif key == "battery":
                for b in self.bots:
                    b.energy = self.max_energy
            self.quests.check()
            return True, tr("Куплено: {title} (ур. {level})", title=u["title"], level=self.levels[key]), new_bot
