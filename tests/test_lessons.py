"""Код открывается постепенно: что можно в начале, что открывает каждая покупка, старые сохранения."""
import threading
import unittest

from office_game import config as C
from office_game import docs as D
from office_game import lessons as L
from office_game import news
from office_game.engine import World
from office_game.quests import LESSON_QUESTS
from office_game.scripting import ScriptRunner

from tests.helpers import make_world, run_ticks, wait_for

ROUND = '''bot.take()
bot.move("right", 3)
bot.move("up", 2)
bot.work()
{coffee}
bot.deliver()
'''
STRAIGHT = 'bot.move("right", 10)\nbot.move("down", 2)'
VIA_COFFEE = 'bot.move("up", 2)\nbot.move("right", 4)\nfor i in range(2):\n    bot.drink()\nbot.move("right", 6)\nbot.move("down", 4)'
FIRST = 'bot.say("Привет")\nbot.move("left")\n' + ROUND.format(coffee=STRAIGHT)


def loop(coffee):
    body = 'bot.move("left", 13)\n' + ROUND.format(coffee=coffee)
    return "while True:\n" + "".join(f"    {ln}\n" for ln in body.splitlines())


def with_parents(key):
    """Мир, где куплено key и всё, что для него нужно."""
    w, todo = make_world(code=False), [key]
    while todo:
        k = todo.pop()
        w.levels[k] = 1
        todo += C.UPGRADE_BY_KEY[k]["requires"]
    return w


class CheckTest(unittest.TestCase):
    def test_start_has_only_simple_commands(self):
        w = World(None)
        for ok in (D.STARTER_CODE, FIRST, 'bot.move("вправо")', 'print("да")', 'bot.take("doc")'):
            self.assertIsNone(L.problem(w, ok), ok)
        for code, key in (("while True:\n    bot.take()", "loops"), ("for i in range(3):\n    bot.take()", "loops"),
                          ("if bot.take():\n    bot.work()", "logic"), ("bot.wait(1)", "logic"),
                          ("not bot.take()", "logic"), ("print(bot.x)", "sensors"), ("print(1 < 2)", "logic"),
                          ("x = 1", "functions"), ("def f():\n    pass", "functions"), ("bot.drink()", "coffee"),
                          ("print(office.inbox)", "office"), ("print([1])", "office"), ("import random", "windows")):
            line, text = L.problem(w, "\n" + code)
            self.assertEqual(line, 2, code)
            self.assertIn(C.UPGRADE_BY_KEY[key]["title"], text, code)
            self.assertIsNone(L.problem(with_parents(key), code), code)

    def test_first_line_is_reported(self):
        self.assertEqual(L.problem(World(None), "bot.take()\nwhile not bot.work():\n    bot.wait(1)\nx = 1")[0], 2)

    def test_every_lesson_checks_something_and_has_help(self):
        self.assertEqual(set(L.KEYS), set(L.SYNTAX) | set(L.COMMANDS))
        for k in L.KEYS:
            self.assertEqual(D.SECTION_BY_ID[D.lesson(k)]["unlock"], k)

    def test_help_examples_use_only_opened_code(self):
        for s in D.SECTIONS:
            if isinstance(s["unlock"], int):
                continue
            w = with_parents(s["unlock"]) if s["unlock"] else World(None)
            for kind, text in s["body"]:
                if kind == "code":
                    self.assertIsNone(L.problem(w, text), (s["id"], text))

    def test_example_program_depends_on_progress(self):
        self.assertEqual(D.start_code(World(None)), D.STARTER_CODE)
        self.assertEqual(D.start_code(make_world()), D.DEFAULT_CODE)


class SaveTest(unittest.TestCase):
    def test_older_save_keeps_everything_open(self):
        w = World({"money": 5, "levels": {"hire": 2}, "quests": {"done": ["first"]}})
        self.assertTrue(all(w.has(k) for k in L.KEYS))
        self.assertEqual(w.quests.done, ["first"] + LESSON_QUESTS)
        w.quests.check()
        self.assertEqual(w.money, 5)            # и наград за «купите урок» нет

    def test_new_game_stays_locked_after_reload(self):
        w = World(None)
        w.money = 1000
        w.buy("loops")
        w = World(w.to_save())
        self.assertEqual([k for k in L.KEYS if w.has(k)], ["loops"])


class NewsTest(unittest.TestCase):
    def test_purchase_tells_what_opened(self):
        w = make_world(money=10**6, code=False)
        w.buy("loops")
        title, lines = news.bought(w, "loops")
        self.assertEqual(title, "Открыто: Циклы")
        self.assertIn("while, for", lines[0])
        self.assertIn("«Кофемашина», «Условия»", lines[1])
        w.buy("coffee")
        self.assertEqual(len(news.bought(w, "coffee")[1]), 1)       # дальше ничего не открывает
        w.buy("desk_doc")
        w.buy("desk_code")
        self.assertNotIn("Дизайн", " ".join(news.bought(w, "desk_code")[1]))    # нужны ещё процессоры
        w.buy("cpu")
        self.assertIn("Дизайн", " ".join(news.bought(w, "cpu")[1]))

    def test_next_level_and_rank(self):
        w = make_world(money=10**6, cpu=1, desk_doc=1)
        w.buy("cpu")
        self.assertEqual(news.bought(w, "cpu")[0], "Мощные процессоры: уровень 2 из 6")
        w.levels["cpu"] = 6
        self.assertIn("последний", news.bought(w, "cpu")[1][1])
        for w.rank_index in range(1, len(C.RANKS)):
            title, lines = news.ranked(w)
            self.assertIn(C.RANKS[w.rank_index][1], title)
        self.assertEqual(len(lines), 1)                             # после последнего ранга дальше некуда


class PlayTest(unittest.TestCase):
    """Начало игры настоящими программами: каждая следующая открывается на заработанное."""

    def setUp(self):
        self.logs, self.lock = [], threading.Lock()
        self.world = World(None, log=self.log)
        self.runner = ScriptRunner(self.world, self.log)
        self.addCleanup(self.runner.stop, quiet=True)

    def log(self, text, kind="info", line=None, script=None):
        with self.lock:
            self.logs.append((text, kind, line))

    def errors(self):
        with self.lock:
            return [e for e in self.logs if e[1] == "error"]

    def test_locked_code_does_not_start(self):
        self.assertFalse(self.runner.start("bot.take()\nwhile True:\n    bot.work()\n"))
        self.assertFalse(self.runner.running)
        self.assertEqual([(k, n) for _, k, n in self.errors()], [("error", 2)])
        self.assertIn("Циклы", self.errors()[0][0])

    def test_imported_window_is_checked_too(self):
        for k in ("loops", "logic", "sensors", "functions", "windows"):
            self.world.levels[k] = 1
        self.runner.start("import код2\n", {"main": "", "код2": "x = [1]\n"}, name="main")
        self.assertTrue(wait_for(self.errors))
        self.assertIn("Карта офиса", self.errors()[0][0])

    def test_from_first_task_to_loops_and_coffee(self):
        w = self.world
        self.runner.start(D.STARTER_CODE)
        self.assertTrue(run_ticks(w, 400, until=lambda: w.bots[0].task))
        for n in (1, 2):                        # каждый запуск начинается с одного места
            self.runner.start(FIRST)
            self.assertTrue(run_ticks(w, 1500, until=lambda: w.delivered == n), n)
        self.assertTrue(w.buy("loops")[0], w.money)
        self.runner.start(loop(STRAIGHT))
        self.assertTrue(run_ticks(w, 6000, until=lambda: w.money >= 30))
        self.assertTrue(w.buy("coffee")[0])
        done = w.delivered
        self.runner.start(loop(VIA_COFFEE))
        self.assertTrue(run_ticks(w, 6000, until=lambda: w.delivered >= done + 5))
        self.assertGreater(w.bots[0].energy, 40)
        self.assertEqual(self.errors(), [])

    def test_move_with_steps_stops_at_wall(self):
        self.world.levels.update({k: 1 for k in L.KEYS})
        self.runner.start('print(bot.move("right", 5), bot.x)\nprint(bot.move("left", 13), bot.x)\n'
                          'print(bot.move("left", 13), bot.x)\nprint(bot.move("right", 0), bot.x)\n')
        run_ticks(self.world, 1000, until=lambda: sum(k == "print" for _, k, _ in self.logs) == 4)
        self.assertEqual([t.split("] ")[1] for t, k, _ in self.logs if k == "print"],
                         ["True 6", "False 0", "False 0", "True 0"])
        self.assertFalse(any("стена" in t for t, _, _ in self.logs))


if __name__ == "__main__":
    unittest.main()
