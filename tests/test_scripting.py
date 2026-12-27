import sys
import threading
import time
import unittest
from unittest import mock

from office_game import config as C
from office_game import scripting as S
from office_game.docs import DEFAULT_CODE
from office_game.engine import Task
from office_game.scripting import ScriptRunner

from tests.helpers import make_world, run_ticks, wait_for


class RunnerCase(unittest.TestCase):
    def setUp(self):
        self.logs = []
        self.lock = threading.Lock()
        self.world = make_world(money=10**6)
        self.world.log = self._log
        self.runner = ScriptRunner(self.world, self._log)

    def tearDown(self):
        self.runner.stop(quiet=True)

    def _log(self, text, kind="info", line=None, script=None):
        with self.lock:
            self.logs.append((text, kind, line) if script is None else (text, kind, line, script))

    def errors(self):
        with self.lock:
            return [l for l in self.logs if l[1] == "error"]

    def prints(self):
        with self.lock:
            return [l[0] for l in self.logs if l[1] == "print"]


class DefaultProgramTest(RunnerCase):
    def test_default_code_earns_money(self):
        self.world.buy("hire")
        self.world.money = 0
        self.assertTrue(self.runner.start(DEFAULT_CODE))
        done = run_ticks(self.world, 4000, until=lambda: self.world.delivered >= 3)
        self.assertTrue(done, f"сдано только {self.world.delivered}")
        self.assertGreater(self.world.money, 0)
        self.assertEqual(self.errors(), [])
        self.assertTrue(any("Заработал" in p for p in self.prints()))


class ErrorsTest(RunnerCase):
    def test_syntax_error(self):
        ok = self.runner.start("while True\n    pass\n")
        self.assertFalse(ok)
        self.assertFalse(self.runner.running)
        err = self.errors()
        self.assertEqual(len(err), 1)
        self.assertEqual(err[0][2], 1)

    def test_runtime_error_reports_line(self):
        self.runner.start("x = 1\ny = 2\nz = x / 0\n")
        self.assertTrue(wait_for(lambda: self.errors()))
        text, _, line = self.errors()[0]
        self.assertEqual(line, 3)
        self.assertIn("ZeroDivisionError", text)
        self.assertTrue(self.world.bots[0].error)

    def test_bad_direction(self):
        self.runner.start('bot.move("diagonal")\n')
        self.assertTrue(wait_for(lambda: self.errors()))
        self.assertIn("ValueError", self.errors()[0][0])

    def test_locked_features(self):
        self.runner.start("bot.go_to(3, 3)\n")
        self.assertTrue(wait_for(lambda: self.errors()))
        self.assertIn("Навигатор", self.errors()[0][0])
        self.logs.clear()
        self.runner.start("bot.find_desk('doc')\n")
        self.assertTrue(wait_for(lambda: self.errors()))
        self.assertIn("Сканер", self.errors()[0][0])


class StopTest(RunnerCase):
    def test_stop_infinite_loop_without_commands(self):
        self.runner.start("x = 0\nwhile True:\n    x += 1\n")
        threads = list(self.runner.threads)
        self.assertTrue(all(t.is_alive() for t in threads))
        self.runner.stop()
        self.assertTrue(wait_for(lambda: not any(t.is_alive() for t in threads)))

    def test_stop_is_not_swallowed_by_except(self):
        code = ("while True:\n"
                "    try:\n"
                "        bot.wait(0.1)\n"
                "    except Exception:\n"
                "        pass\n")
        self.runner.start(code)
        threads = list(self.runner.threads)
        run_ticks(self.world, 20)
        self.runner.stop()
        self.assertTrue(wait_for(lambda: not any(t.is_alive() for t in threads)))

    def test_stop_while_waiting_and_restart(self):
        self.runner.start("while True:\n    bot.wait(100)\n")
        run_ticks(self.world, 5)
        self.runner.stop()
        self.assertIsNone(self.world.bots[0].cmd)
        self.runner.start('print("снова работаю")\n')
        self.assertTrue(wait_for(lambda: "снова работаю" in " ".join(self.prints())))


class ApiTest(RunnerCase):
    def test_properties_and_print(self):
        self.world.inbox.append(Task("doc", 0))
        code = ("print(bot.id, bot.pos, bot.task, office.inbox, office.tasks(), "
                "office.desks('doc'), office.bot_count)\n")
        self.runner.start(code)
        self.assertTrue(wait_for(lambda: self.prints()))
        self.assertEqual(self.prints()[0],
                         f"[Бот 1] 1 {C.BOT_START[0]} None {C.INBOX_POS} ['doc'] "
                         f"[{C.DESK_SLOTS[0]}] 1")

    def test_go_to_with_gps(self):
        for k in ("hire", "motors", "gps"):
            self.assertTrue(self.world.buy(k)[0])
        self.runner.start("bot.go_to(4, 6)\nbot.go_to(office.inbox)\nprint(bot.pos)\n")
        run_ticks(self.world, 600, until=lambda: bool(self.prints()))
        self.assertEqual(self.prints(), [f"[Бот 1] {C.INBOX_POS}"])

    def test_find_desk_with_scanner(self):
        self.world.levels.update(hire=1, motors=1)     # предшественники GPS в дереве
        for k in ("gps", "desk_doc", "desk_code", "scanner"):
            self.assertTrue(self.world.buy(k)[0])
        self.world.bots[0].task = Task("doc", 0)
        self.runner.start("print(bot.find_desk())\n")
        self.assertTrue(wait_for(lambda: self.prints()))
        self.assertEqual(self.prints()[0], f"[Бот 1] {C.DESK_SLOTS[0]}")

    def test_each_bot_runs_own_copy(self):
        self.world.buy("hire")
        self.world.buy("hire")
        self.runner.start("print(bot.id)\n")
        self.assertTrue(wait_for(lambda: len(self.prints()) == 3))
        self.assertEqual(sorted(self.prints()), ["[Бот 1] 1", "[Бот 2] 2", "[Бот 3] 3"])

    def test_hired_bot_starts_program(self):
        self.runner.start("print('привет', bot.id)\nwhile True:\n    bot.wait(1)\n")
        self.assertTrue(wait_for(lambda: len(self.prints()) == 1))
        _, _, bot = self.world.buy("hire")
        self.runner.bot_added(bot)
        self.assertTrue(wait_for(lambda: len(self.prints()) == 2))


class WindowsImportTest(RunnerCase):
    def test_import_other_window(self):
        mods = {"помощник": "def двойка(x):\n    return x * 2\n"}
        self.runner.start("import помощник\nprint(помощник.двойка(21))\n", mods, name="main")
        self.assertTrue(wait_for(lambda: self.prints()))
        self.assertIn("42", self.prints()[0])
        self.assertEqual(self.errors(), [])

    def test_error_inside_imported_window_points_to_it(self):
        mods = {"помощник": "def упасть():\n    x = 1\n    return x / 0\n"}
        self.runner.start("import помощник\nпомощник.упасть()\n", mods, name="main")
        self.assertTrue(wait_for(lambda: self.errors()))
        text, _, line, script = self.errors()[0]
        self.assertEqual((line, script), (3, "помощник"))
        self.assertIn("«помощник»", text)

    def test_syntax_error_in_imported_window(self):
        self.runner.start("import кривой\n", {"кривой": "if True\n    pass\n"}, name="main")
        self.assertTrue(wait_for(lambda: self.errors()))
        _, _, line, script = self.errors()[0]
        self.assertEqual((line, script), (1, "кривой"))

    def test_stop_inside_imported_loop(self):
        self.runner.start("import цикл\n", {"цикл": "while True:\n    pass\n"}, name="main")
        self.assertTrue(wait_for(lambda: self.runner.threads))
        self.runner.stop()
        self.assertTrue(wait_for(lambda: not any(t.is_alive() for t in self.runner.threads)))


class OwnProgramTest(RunnerCase):
    MODS = {"main": "def имя():\n    return 'main'\nprint('общий', bot.id)\n", "бот2": "print('свой', bot.id)\n"}

    def test_bot_with_own_window(self):
        self.world.money = 10**6
        self.world.buy("hire")
        self.runner.start(self.MODS["main"], self.MODS, name="main", own={2: "бот2", 3: "бот2"})
        self.assertTrue(wait_for(lambda: len(self.prints()) == 2))
        self.assertEqual(sorted(self.prints()), ["[Бот 1] общий 1", "[Бот 2] свой 2"])
        _, _, bot = self.world.buy("hire")              # нанят на ходу: сразу берёт своё окно
        self.runner.bot_added(bot)
        self.assertTrue(wait_for(lambda: "[Бот 3] свой 3" in self.prints()))

    def test_own_window_can_import_main(self):
        mods = {"main": self.MODS["main"], "бот1": "import main\nprint(main.имя())\n"}
        self.runner.start(mods["main"], mods, name="main", own={1: "бот1"})
        self.assertTrue(wait_for(lambda: "[Бот 1] main" in self.prints()), self.logs)

    def test_errors_point_to_own_window(self):
        mods = {"main": "", "бот1": "x = 1\n1 / 0\n"}
        self.runner.start("", mods, name="main", own={1: "бот1"})
        self.assertTrue(wait_for(lambda: self.errors()))
        self.assertEqual(self.errors()[0][2:], (2, "бот1"))
        self.logs.clear()
        self.assertFalse(self.runner.start("", {"main": "", "бот1": "if\n"}, name="main", own={1: "бот1"}))
        self.assertEqual(self.errors()[0][2:], (1, "бот1"))
        self.assertFalse(self.runner.running)


class SharingTest(RunnerCase):
    """Боты и интерфейс делят интерпретатор: пока интерфейс занят, боты стоят."""

    LOOP = "n = 0\nwhile True:\n    n += 1\n"

    def hire(self, n):
        for _ in range(n):
            self.world.buy("hire")

    def counted(self, bot_id=1):
        frame = self.runner._lines.get(bot_id)
        return frame.f_globals.get("n", 0) if frame else 0

    def rate(self, seconds=0.3):
        n, t = self.counted(), time.perf_counter()
        time.sleep(seconds)
        return (self.counted() - n) / (time.perf_counter() - t)

    def test_bots_yield_to_busy_ui(self):
        self.runner.start(self.LOOP)
        self.assertTrue(wait_for(lambda: self.counted() > 1000))
        free = self.rate()
        self.runner.ui_begin()
        time.sleep(0.01)
        busy = self.rate()
        self.runner.ui_end()
        self.assertLess(busy, free / 2)
        self.assertGreater(busy, 0)                 # но совсем программа не замирает
        self.assertTrue(wait_for(lambda: self.rate(0.1) > busy * 2))

    def test_bots_fall_silent_before_the_ui_wakes(self):
        """Интерфейс сказал, когда проснётся: к этому времени интерпретатор свободен. Не проснулся — считаем."""
        self.hire(3)
        self.runner.start(self.LOOP)
        self.assertTrue(wait_for(lambda: self.counted() > 1000))
        free = self.rate()
        with mock.patch.object(S, "SOON_S", 0.4):
            self.runner.ui_end(time.perf_counter())
            time.sleep(0.05)
            self.assertLess(self.rate(0.1), free / 5)
        self.assertTrue(wait_for(lambda: self.rate(0.1) > free / 3))

    def test_every_bot_gets_its_turn(self):
        self.hire(7)
        self.runner.start(self.LOOP)
        self.assertTrue(wait_for(lambda: all(self.counted(i) > 3000 for i in range(1, 9))))

    def test_stop_is_quick_while_ui_is_busy(self):
        """Остановку нажимают в интерфейсе, то есть как раз когда он занят."""
        self.hire(7)
        for code in (self.LOOP, "while True:\n    office.tasks()\n", "while True:\n    bot.wait(5)\n"):
            self.runner.start(code)
            time.sleep(0.05)
            self.runner.ui_begin()
            time.sleep(0.05)
            t = time.perf_counter()
            self.runner.stop(quiet=True)
            self.assertLess(time.perf_counter() - t, 1.0)
            self.assertEqual(self.runner.threads, [])
            self.runner.ui_end()

    def test_turn_is_returned(self):
        """Программа, которая кончилась или упала после долгого счёта, не держит очередь."""
        self.runner.start("for i in range(200000):\n    pass\n1 / 0\n")
        self.assertTrue(wait_for(lambda: self.errors(), timeout=10))
        self.assertTrue(wait_for(lambda: not self.runner._turn.locked()))

    @unittest.skipUnless(hasattr(sys, "monitoring"), "sys.settrace замолкает после первой остановки")
    def test_stop_gets_through_bare_except(self):
        self.runner.start("while True:\n    try:\n        x = 1\n    except:\n        pass\n")
        time.sleep(0.05)
        self.runner.stop(quiet=True)
        self.assertTrue(wait_for(lambda: not any(t.is_alive() for t in self.runner.threads)))

    def test_endless_str_does_not_hold_the_world(self):
        """bot.say(объект): __str__ игрока крутится бесконечно, а мир и интерфейс живут."""
        self.runner.start("class A:\n    def __str__(self):\n        print('тут')\n        while True:\n"
                          "            pass\nbot.say(A())\n")
        self.assertTrue(wait_for(self.prints))
        free = self.world.lock.acquire(timeout=1)
        if free:
            self.world.lock.release()
        self.assertTrue(free)


if __name__ == "__main__":
    unittest.main()
