"""Испытания: готовый офис, ограниченное время и медаль за результат. Решает только программа.

Испытание идёт в отдельном мире, игра игрока в это время стоит и не меняется. Все команды в нём
открыты, улучшения одинаковы для всех, а задачи приходят в одном и том же порядке. Часы идут
по тикам мира, поэтому скорость компьютера и пауза отладчика времени не отнимают.

Лучшие результаты лежат в обычном мире (World.trials) и сохраняются вместе с игрой."""

import random

from . import config as C
from . import i18n
from . import lessons
from .engine import World
from .quests import QUESTS

SEED = 2024

# score: что считаем: earned (заработанные деньги) или delivered (сданные задачи)
# strict: первая же опоздавшая задача заканчивает попытку
# medals: сколько нужно для бронзы, серебра и золота
TRIALS = i18n.data([
    {"id": "solo", "title": "Один в поле", "seconds": 180, "score": "delivered", "strict": False,
     "bots": 1, "desks": ["doc", "doc"], "levels": {"motors": 5, "cpu": 2},
     "medals": [8, 14, 19],
     "goal": "Один бот и два стола «Документы». Сдайте как можно больше задач.",
     "hint": "Уставший бот работает в 2,5 раза медленнее. Кофемашина стоит на клетке (7, 0)."},
    {"id": "strict", "title": "Ни одного опоздания", "seconds": 180, "score": "delivered", "strict": True,
     "bots": 3, "desks": ["doc", "doc", "code"], "levels": {"motors": 2, "cpu": 1, "marketing": 1},
     "medals": [8, 16, 26],
     "goal": "Три бота. Сдавайте задачи вовремя: первое опоздание заканчивает попытку.",
     "hint": "bot.take() берёт самую старую задачу. Не держите её в руках, пока пьёте кофе."},
    {"id": "crowd", "title": "Тесный офис", "seconds": 180, "score": "earned", "strict": False,
     "bots": 8, "desks": ["doc", "code"], "levels": {"motors": 2, "marketing": 4},
     "medals": [500, 1200, 1900],
     "goal": "Восемь ботов и всего два стола. Заработайте как можно больше.",
     "hint": "За столом помещается один бот. Проверяйте office.desk_busy(x, y) и берите ту задачу, чей стол свободен."},
])
TRIAL_BY_ID = {t["id"]: t for t in TRIALS}
MEDALS = i18n.data(["Бронза", "Серебро", "Золото"])


def medal(trial, score):
    """0: без медали, 1: бронза, 2: серебро, 3: золото."""
    return sum(score >= need for need in trial["medals"])


def show(trial, score):
    """Результат для игрока: деньги или число задач."""
    return i18n.money(score) if trial["score"] == "earned" else i18n.number(score)


def record(world, trial, score):
    """Запомнить результат в мире игрока. True, если это новый рекорд."""
    with world.lock:
        if score <= world.trials.get(trial["id"], 0):
            return False
        world.trials[trial["id"]] = score
        return True


class TrialWorld(World):
    """Мир одной попытки. Часы стоят, пока не вызвали begin()."""

    HELP = False                        # медаль зарабатывает программа, а не мышь

    def __init__(self, trial, log=None):
        self.trial = trial
        self.running = False
        self.finished = False
        self.late = False               # попытку закончило опоздание
        levels = {**{k: 1 for k in lessons.KEYS}, "gps": 1, "scanner": 1,
                  "hire": trial["bots"] - 1, **trial["levels"]}
        super().__init__({"levels": levels, "desk_order": trial["desks"], "money": 0,
                          "quests": {"done": [q["id"] for q in QUESTS]}},
                         log=log, rng=random.Random(SEED))

    @property
    def limit(self):
        return self.trial["seconds"] * C.TICKS_PER_SEC

    @property
    def seconds_left(self):
        return max(0, -(-(self.limit - self.tick) // C.TICKS_PER_SEC))

    @property
    def score(self):
        return self.total_earned if self.trial["score"] == "earned" else self.delivered

    def begin(self):
        with self.lock:
            self.running = True

    def abort(self):
        """Программу остановили: попытка не засчитана."""
        with self.lock:
            self.running = False

    def step(self):
        with self.lock:
            if not self.running or self.finished:
                return
            super().step()
            if self.tick >= self.limit:
                self.finished = True

    def _pay(self, bot):
        if self.finished:
            return 0
        if self.trial["strict"] and self.tick - bot.task.created > C.deadline(bot.task.kind):
            bot.task = None
            self.late = self.finished = True
            return 0
        return super()._pay(bot)

    def _check_rank(self):
        """Рангов в испытании нет: доход у всех одинаковый."""
