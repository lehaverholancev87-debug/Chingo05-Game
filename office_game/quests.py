"""Задания: цепочка целей с наградами. Одновременно открыто несколько заданий,
выполненное сменяется следующим из цепочки.

Виды целей:
    deliver  сдать N задач (task: только задачи этого типа)
    fast     сдать N задач с отметкой «БЫСТРО!»
    streak   сдать N задач подряд без опоздания (опоздание обнуляет счёт)
    burst    сдать N задач за последние 60 секунд
    drink    выпить кофе N раз (любыми ботами)
    say      сказать что-нибудь через bot.say() N раз
    bots     иметь N ботов
    owned    купить улучшение key (уровень не ниже N)
    income   доход N $/мин

Счётчики считают только с момента, когда задание открылось. bots, owned и income
смотрят на текущее состояние офиса, поэтому засчитываются сразу, если уже выполнены.
"""

from collections import deque

from . import config as C
from . import i18n
from .i18n import tr

ACTIVE_COUNT = 3          # сколько заданий открыто одновременно
BURST_WINDOW = 60         # секунд для цели burst

QUESTS = i18n.data([
    {"id": "first", "kind": "deliver", "target": 1, "reward": 20,
     "title": "Первая задача",
     "hint": "Допишите программу: стол на клетке (3, 2), «Отправка» на (13, 4). "
             "Помогут bot.move(\"right\", 3), bot.work() и bot.deliver()."},
    {"id": "hello", "kind": "say", "target": 1, "reward": 15,
     "title": "Голос бота",
     "hint": 'Добавьте в программу bot.say("Привет!"): бот скажет это над головой.'},
    {"id": "loops", "kind": "owned", "key": "loops", "target": 1, "reward": 20,
     "title": "Пусть сам",
     "hint": "Купите «Циклы» в магазине (M): с while True бот повторяет работу без вас."},
    {"id": "deliver10", "kind": "deliver", "target": 10, "reward": 40,
     "title": "Конвейер",
     "hint": "Сдайте 10 задач. Программа в цикле while True работает сама."},
    {"id": "coffee1", "kind": "drink", "target": 1, "reward": 40,
     "title": "Кофе-брейк",
     "hint": "Купите «Кофемашину», приведите бота на клетку (7, 0) и вызовите bot.drink()."},
    {"id": "logic", "kind": "owned", "key": "logic", "target": 1, "reward": 30,
     "title": "Если и когда",
     "hint": "Купите «Условия»: if и not помогут не ходить с пустыми руками."},
    {"id": "sensors", "kind": "owned", "key": "sensors", "target": 1, "reward": 30,
     "title": "Где я?",
     "hint": "Купите «Датчики бота»: while bot.x < 13 доведёт до нужной клетки откуда угодно."},
    {"id": "functions", "kind": "owned", "key": "functions", "target": 1, "reward": 40,
     "title": "Свои команды",
     "hint": "Купите «Переменные и функции» и напишите def walk(x, y): дальше ходить станет просто."},
    {"id": "team2", "kind": "bots", "target": 2, "reward": 50,
     "title": "Команда",
     "hint": "Наймите второго бота в магазине. Он сразу выполняет вашу программу."},
    {"id": "office", "kind": "owned", "key": "office", "target": 1, "reward": 50,
     "title": "Карта офиса",
     "hint": "Купите «Карту офиса»: office.desks(bot.task) подскажет, где нужный стол."},
    {"id": "fast5", "kind": "fast", "target": 5, "reward": 80,
     "title": "Молния",
     "hint": "Сдайте 5 задач в первую половину срока. Берите задачу и сразу несите её на стол."},
    {"id": "streak15", "kind": "streak", "target": 15, "reward": 150,
     "title": "Без опозданий",
     "hint": "15 задач подряд без опоздания. Одно опоздание, и счёт начнётся заново."},
    {"id": "code5", "kind": "deliver", "task": "code", "target": 5, "reward": 200,
     "title": "Программисты",
     "hint": 'Купите второй стол «Документы», затем стол «Код» и сдайте 5 задач «Код». bot.take("code") берёт именно их.'},
    {"id": "gps", "kind": "owned", "key": "gps", "target": 1, "reward": 100,
     "title": "Навигатор",
     "hint": "Купите «Навигатор GPS»: bot.go_to(x, y) заменит вашу функцию walk."},
    {"id": "income300", "kind": "income", "target": 300, "reward": 300,
     "title": "Ровный поток",
     "hint": "Выйдите на доход $300 в минуту. Раздайте ботам разные столы, чтобы не ждали друг друга."},
    {"id": "burst12", "kind": "burst", "target": 12, "reward": 500,
     "title": "Аврал",
     "hint": "Сдайте 12 задач за одну минуту."},
    {"id": "team4", "kind": "bots", "target": 4, "reward": 400,
     "title": "Отдел",
     "hint": "Соберите команду из 4 ботов."},
    {"id": "scanner", "kind": "owned", "key": "scanner", "target": 1, "reward": 300,
     "title": "Сканер",
     "hint": "Купите «Сканер столов»: bot.find_desk() найдёт свободный стол и забронирует его."},
    {"id": "design10", "kind": "deliver", "task": "design", "target": 10, "reward": 1500,
     "title": "Студия дизайна",
     "hint": "Откройте стол «Дизайн» и сдайте 10 задач «Дизайн»."},
    {"id": "coffee20", "kind": "drink", "target": 20, "reward": 800,
     "title": "Кофеманы",
     "hint": "Боты должны выпить кофе 20 раз. Бодрый бот работает в 2,5 раза быстрее сонного."},
    {"id": "income3000", "kind": "income", "target": 3000, "reward": 5000,
     "title": "Серьёзный бизнес",
     "hint": "Доход $3 000 в минуту."},
    {"id": "ai10", "kind": "deliver", "task": "ai", "target": 10, "reward": 8000,
     "title": "Искусственный интеллект",
     "hint": "Откройте стол «Нейросети» и сдайте 10 задач «Нейросети». Они самые дорогие."},
    {"id": "streak100", "kind": "streak", "target": 100, "reward": 15000,
     "title": "Швейцарские часы",
     "hint": "100 задач подряд без единого опоздания."},
    {"id": "income20000", "kind": "income", "target": 20000, "reward": 40000,
     "title": "Машина денег",
     "hint": "Доход $20 000 в минуту."},
])
QUEST_BY_ID = {q["id"]: q for q in QUESTS}
LESSON_QUESTS = [q["id"] for q in QUESTS if q["kind"] == "owned" and C.UPGRADE_BY_KEY[q["key"]].get("code")]

COUNTERS = ("deliver", "fast", "streak", "drink", "say")   # растут от событий


def describe(q):
    """Короткое условие задания для окна «Задания»."""
    k, n = q["kind"], q["target"]
    if k == "deliver":
        if "task" in q:
            return tr("Сдать {n} задач «{kind}»", n=n, kind=C.TASK_TYPES[q["task"]]["name"])
        return tr("Сдать {n} задач", n=n) if n > 1 else tr("Сдать задачу")
    if k == "fast":
        return tr("Сдать {n} задач БЫСТРО", n=n)
    if k == "streak":
        return tr("{n} задач подряд без опоздания", n=n)
    if k == "burst":
        return tr("{n} задач за {sec} секунд", n=n, sec=BURST_WINDOW)
    if k == "drink":
        return tr("Выпить кофе {n} раз", n=n) if n > 1 else tr("Выпить кофе")
    if k == "say":
        return tr("Сказать что-нибудь через bot.say()")
    if k == "bots":
        return tr("Ботов в офисе: {n}", n=n)
    if k == "owned":
        return tr("Купить «{title}»", title=C.UPGRADE_BY_KEY[q["key"]]["title"])
    if k == "income":
        return tr("Доход {money} в минуту", money=i18n.money(n))
    return q["title"]


class Quests:
    """Прогресс заданий. Все методы вызываются под world.lock."""

    def __init__(self, world, save=None):
        self.world = world
        self.done = []              # id выполненных, по порядку
        self.progress = {}          # id -> счётчик (для COUNTERS)
        self.recent = deque()       # тики недавних сдач, для burst
        if save:
            self.done = [i for i in save.get("done", []) if i in QUEST_BY_ID]
            for i, v in save.get("progress", {}).items():
                if i in QUEST_BY_ID and isinstance(v, int) and v >= 0:
                    self.progress[i] = v

    def to_save(self):
        return {"done": list(self.done),
                "progress": {i: v for i, v in self.progress.items() if i in self.active_ids()}}

    # ----------------------------------------------------------- состояние
    def active_ids(self):
        out = []
        for q in QUESTS:
            if q["id"] not in self.done:
                out.append(q["id"])
                if len(out) == ACTIVE_COUNT:
                    break
        return out

    def active(self):
        return [QUEST_BY_ID[i] for i in self.active_ids()]

    @property
    def all_done(self):
        return len(set(self.done)) == len(QUESTS)

    def value(self, q):
        """Текущее значение цели (сравнивается с target)."""
        w = self.world
        k = q["kind"]
        if k in COUNTERS:
            return self.progress.get(q["id"], 0)
        if k == "burst":
            return len(self.recent)
        if k == "bots":
            return len(w.bots)
        if k == "owned":
            return w.levels.get(q["key"], 0)
        if k == "income":
            return int(w.income_per_minute())
        return 0

    # ------------------------------------------------------------- события
    def _bump(self, kinds, fn):
        for q in self.active():
            if q["kind"] in kinds:
                self.progress[q["id"]] = fn(q, self.progress.get(q["id"], 0))

    def on_deliver(self, kind, fast, late):
        w = self.world
        self.recent.append(w.tick)
        self._trim()

        def upd(q, v):
            if q["kind"] == "deliver":
                return v + 1 if q.get("task") in (None, kind) else v
            if q["kind"] == "fast":
                return v + 1 if fast else v
            return 0 if late else v + 1          # streak
        self._bump(("deliver", "fast", "streak"), upd)
        self.check()

    def on_drink(self):
        self._bump(("drink",), lambda q, v: v + 1)
        self.check()

    def on_say(self):
        self._bump(("say",), lambda q, v: v + 1)
        self.check()

    def _trim(self):
        limit = self.world.tick - BURST_WINDOW * C.TICKS_PER_SEC
        while self.recent and self.recent[0] < limit:
            self.recent.popleft()

    # ----------------------------------------------------------- проверка
    def check(self):
        """Засчитать выполненные задания. Возвращает список выполненных сейчас."""
        self._trim()
        finished = []
        while True:
            ready = [q for q in self.active() if self.value(q) >= q["target"]]
            if not ready:
                break
            for q in ready:
                self._complete(q)
                finished.append(q)
        return finished

    def _complete(self, q):
        w = self.world
        self.done.append(q["id"])
        self.progress.pop(q["id"], None)
        w.money += q["reward"]
        w.events.append("quest")
        w.floaters.append({"x": C.OUTBOX_POS[0] - 2, "y": C.OUTBOX_POS[1] - 1,
                           "text": tr("Задание! +${reward}", reward=q['reward']), "color": "#7dd3fc", "born": w.tick})
        w.log(tr("Задание «{title}» выполнено! Награда ${reward}", title=q['title'], reward=q['reward']), "quest")
        if self.all_done:
            w.log(tr("Все задания выполнены. Вы настоящий программист ботов!"), "quest")
        if w.banner is None or w.banner[1] < w.tick:   # баннер ранга важнее
            w.banner = (tr("Задание выполнено: {title}", title=q['title']), w.tick + 60)
