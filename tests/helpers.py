import time

from office_game import lessons
from office_game.engine import World
from office_game.quests import QUESTS


def make_world(money=0, quests=False, code=True, **levels):
    """Пустой мир. Весь код открыт (code=False: только стартовые команды). Задания выключены (все отмечены выполненными), чтобы награды
    не путали проверки денег; quests=True оставляет их как в новой игре."""
    w = World(None)
    w.money = money
    if code:
        lessons.unlock_all(w)
    if not quests:
        w.quests.done = [q["id"] for q in QUESTS]
    w.inbox.clear()
    for k, v in levels.items():
        w.levels[k] = v
    return w


def do(world, bot, name, *args, limit=5000):
    """Выполнить одну команду бота синхронно (без потоков)."""
    cmd = world.submit(bot, name, args)
    for _ in range(limit):
        if cmd.event.is_set():
            return cmd.result
        world.step()
    raise AssertionError(f"команда {name} не завершилась")


def walk(world, bot, x, y):
    while bot.x != x:
        do(world, bot, "move", (1 if bot.x < x else -1, 0))
    while bot.y != y:
        do(world, bot, "move", (0, 1 if bot.y < y else -1))


def run_ticks(world, ticks, until=None):
    """Крутить мир, давая потокам ботов время отправить следующую команду."""
    for _ in range(ticks):
        world.step()
        time.sleep(0.0005)
        if until and until():
            return True
    return False


def wait_for(cond, timeout=3.0):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return True
        time.sleep(0.01)
    return cond()
