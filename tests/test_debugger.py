import threading
import time
import unittest

from office_game.debugger import Debugger, where_text
from office_game.scripting import ScriptRunner

from tests.helpers import make_world, run_ticks, wait_for

STRAIGHT = "a = 1\nb = 2\nc = 3\nd = 4\ne = 5\nwhile True:\n    bot.wait(10)\n"


class DebugCase(unittest.TestCase):
    def setUp(self):
        self.logs = []
        self.lock = threading.Lock()
        self.world = make_world(money=10**6)
        self.runner = ScriptRunner(self.world, self._log)
        self.dbg = Debugger(self.runner, self.world)

    def tearDown(self):
        self.runner.stop(quiet=True)

    def _log(self, text, kind="info", line=None, script=None):
        with self.lock:
            self.logs.append((text, kind, line))

    def prints(self):
        with self.lock:
            return [l[0] for l in self.logs if l[1] == "print"]

    def bot(self):
        return self.world.bots[0].id

    def wait_paused_at(self, line, script="main"):
        b = self.bot()
        ok = wait_for(lambda: self.runner.is_waiting(b)
                      and self.runner.current_line(b) == (script, line), timeout=3)
        self.assertTrue(ok, f"ждали {script}:{line}, а бот в {self.runner.current_line(b)}")


class CurrentLineTest(DebugCase):
    def test_reports_line_inside_loop(self):
        self.runner.start("x = 0\nwhile True:\n    bot.wait(100)\n", name="main")
        b = self.bot()
        self.assertTrue(wait_for(lambda: self.runner.current_line(b) == ("main", 3)))
        run_ticks(self.world, 5)
        self.assertEqual(self.runner.current_line(b), ("main", 3))

    def test_line_in_imported_window_and_back(self):
        mods = {"пом": "def ждать():\n    bot.wait(100)\n"}
        self.runner.start("import пом\npass\nпом.ждать()\n", mods, name="main")
        b = self.bot()
        self.assertTrue(wait_for(lambda: self.runner.current_line(b) == ("пом", 2)))

    def test_none_after_program_ends_and_after_stop(self):
        self.runner.start("x = 1\n", name="main")
        b = self.bot()
        self.assertTrue(wait_for(lambda: not any(t.is_alive() for t in self.runner.threads)))
        self.assertIsNone(self.runner.current_line(b))
        self.runner.start("while True:\n    bot.wait(100)\n", name="main")
        self.assertTrue(wait_for(lambda: self.runner.current_line(b) is not None))
        self.runner.stop(quiet=True)
        self.assertIsNone(self.runner.current_line(b))

    def test_each_bot_has_own_line(self):
        self.world.buy("hire")
        code = ("if bot.id == 1:\n"
                "    while True:\n"
                "        bot.wait(100)\n"
                "else:\n"
                "    while True:\n"
                "        bot.wait(100)\n")
        self.runner.start(code, name="main")
        b1, b2 = (b.id for b in self.world.bots)
        self.assertTrue(wait_for(lambda: self.runner.current_line(b1) == ("main", 3)
                                 and self.runner.current_line(b2) == ("main", 6)))


class PauseStepTest(DebugCase):
    def test_pause_before_start_stops_on_first_line(self):
        self.dbg.pause()
        self.runner.start('print("hi")\n', name="main")
        self.wait_paused_at(1)
        time.sleep(0.2)
        self.assertEqual(self.prints(), [])
        self.assertFalse(self.dbg.world_should_tick())
        self.dbg.resume()
        self.assertTrue(wait_for(lambda: self.prints() == ["[Бот 1] hi"]))
        self.assertTrue(self.dbg.world_should_tick())

    def test_pause_blocks_progress(self):
        self.runner.start("n = 0\nwhile True:\n    n += 1\n    print(n)\n", name="main")
        self.assertTrue(wait_for(lambda: len(self.prints()) > 3))
        self.dbg.pause()
        b = self.bot()
        self.assertTrue(wait_for(lambda: self.runner.is_waiting(b)))
        count = len(self.prints())
        time.sleep(0.3)
        self.assertEqual(len(self.prints()), count)
        self.dbg.resume()
        self.assertTrue(wait_for(lambda: len(self.prints()) > count))

    def test_step_advances_exactly_one_line(self):
        self.dbg.pause()
        self.runner.start(STRAIGHT, name="main")
        self.wait_paused_at(1)
        for expected in (2, 3, 4, 5, 6):
            self.assertTrue(self.dbg.step())
            self.wait_paused_at(expected)
            time.sleep(0.05)       # убедиться, что не проскочил дальше
            self.assertEqual(self.runner.current_line(self.bot()), ("main", expected))
            self.assertFalse(self.runner.stepping)

    def test_step_over_bot_command_ticks_world(self):
        self.dbg.pause()
        self.runner.start("bot.wait(0.2)\nprint('после')\n", name="main")
        self.wait_paused_at(1)
        self.assertFalse(self.dbg.world_should_tick())
        self.dbg.step()
        self.assertTrue(self.dbg.world_should_tick())     # шаг ждёт команду: мир тикает
        for _ in range(500):
            if self.dbg.world_should_tick():
                self.world.step()
            time.sleep(0.001)
            if self.runner.is_waiting(self.bot()) and not self.runner.stepping:
                break
        self.wait_paused_at(2)
        self.assertFalse(self.dbg.world_should_tick())
        self.assertEqual(self.prints(), [])

    def test_step_only_moves_selected_bot(self):
        self.world.buy("hire")
        self.dbg.pause()
        self.runner.start(STRAIGHT, name="main")
        b1, b2 = (b.id for b in self.world.bots)
        self.assertTrue(wait_for(lambda: self.runner.is_waiting(b1) and self.runner.is_waiting(b2)))
        self.dbg.select(b2)
        self.dbg.step()
        self.assertTrue(wait_for(lambda: self.runner.current_line(b2) == ("main", 2)
                                 and self.runner.is_waiting(b2)))
        self.assertEqual(self.runner.current_line(b1), ("main", 1))
        st = self.dbg.poll()
        self.assertEqual((st.bot_id, st.script, st.line, st.waiting), (b2, "main", 2, True))
        self.assertEqual(where_text(st), f"Бот {b2} · main:2")

    def test_step_when_not_paused_pauses(self):
        self.runner.start("while True:\n    pass\n", name="main")
        self.assertFalse(self.dbg.step())
        self.assertTrue(self.dbg.paused)
        self.assertTrue(wait_for(lambda: self.runner.is_waiting(self.bot())))


class NoDeadlockTest(DebugCase):
    def _assert_threads_end(self, threads):
        self.assertTrue(wait_for(lambda: not any(t.is_alive() for t in threads), timeout=2))

    def test_stop_while_paused(self):
        self.world.buy("hire")
        self.dbg.pause()
        self.runner.start(STRAIGHT, name="main")
        threads = list(self.runner.threads)
        self.assertTrue(wait_for(lambda: all(self.runner.is_waiting(b.id) for b in self.world.bots)))
        t0 = time.time()
        self.runner.stop()
        self.assertLess(time.time() - t0, 1.0)
        self._assert_threads_end(threads)
        self.assertTrue(self.dbg.world_should_tick())     # нет программы — мир не держим

    def test_restart_while_paused_and_mid_step(self):
        self.dbg.pause()
        self.runner.start("bot.wait(100)\nx = 1\n", name="main")
        self.wait_paused_at(1)
        self.dbg.step()                                   # бот ушёл в долгую команду
        threads = list(self.runner.threads)
        self.runner.start("x = 1\nprint('новый')\n", name="main")
        self._assert_threads_end(threads)
        self.assertFalse(self.runner.stepping)
        self.wait_paused_at(1)                            # пауза пережила перезапуск
        self.dbg.resume()
        self.assertTrue(wait_for(lambda: self.prints() == ["[Бот 1] новый"]))

    def test_error_during_step_releases_world(self):
        self.dbg.pause()
        self.runner.start("x = 1 / 0\n", name="main")
        self.wait_paused_at(1)
        self.dbg.step()
        self.assertTrue(wait_for(lambda: not any(t.is_alive() for t in self.runner.threads)))
        self.assertFalse(self.runner.stepping)
        self.assertTrue(any(k == "error" for _, k, _ in self.logs))

    def test_stop_inside_paused_imported_function(self):
        mods = {"пом": "def f():\n    while True:\n        pass\n"}
        self.runner.start("import пом\nпом.f()\n", mods, name="main")
        b = self.bot()
        self.assertTrue(wait_for(lambda: self.runner.current_line(b) is not None
                                 and self.runner.current_line(b)[0] == "пом"))
        self.dbg.pause()
        self.assertTrue(wait_for(lambda: self.runner.is_waiting(b)))
        threads = list(self.runner.threads)
        self.runner.stop()
        self._assert_threads_end(threads)


class EditorHighlightTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import tkinter as tk
        try:
            cls.root = tk.Tk()
        except tk.TclError as e:
            raise unittest.SkipTest(f"нет дисплея: {e}")
        cls.root.withdraw()

    @classmethod
    def tearDownClass(cls):
        cls.root.destroy()

    def test_set_exec_line(self):
        from office_game.editor import CodeEditor
        ed = CodeEditor(self.root)
        ed.set("a = 1\nb = 2\nc = 3\n")
        ed.set_exec_line(2)
        self.assertEqual(ed.exec_line, 2)
        rng = [str(i) for i in ed.text.tag_ranges("execline")]
        self.assertEqual(rng[0], "2.0")
        ed.set_exec_line(99)                  # за пределами текста — подсветки нет
        self.assertIsNone(ed.exec_line)
        self.assertEqual(ed.text.tag_ranges("execline"), ())
        ed.set_exec_line(3, see=True)
        ed.set_exec_line(None)
        self.assertEqual(ed.text.tag_ranges("execline"), ())
        ed.destroy()

    def test_debugbar_and_apply(self):
        from office_game.debugger import DebugBar
        from office_game.editor import CodeEditor
        world = make_world(money=10**6)
        world.buy("hire")
        runner = ScriptRunner(world, lambda *a, **k: None)
        dbg = Debugger(runner, world)
        bar = DebugBar(self.root, dbg)
        eds = {"main": CodeEditor(self.root), "пом": CodeEditor(self.root)}
        eds["main"].set(STRAIGHT)
        eds["пом"].set("x = 1\n")
        try:
            dbg.pause()
            runner.start(STRAIGHT, {"пом": "x = 1\n"}, name="main")
            self.assertTrue(wait_for(lambda: dbg.poll().waiting))
            st = dbg.poll()
            dbg.apply(st, eds)
            bar.refresh(st)
            self.assertEqual(eds["main"].exec_line, 1)
            self.assertIsNone(eds["пом"].exec_line)
            self.assertEqual(len(bar.chips), 2)
            self.assertIn("Продолжить", bar.btn_pause.text())
            bar._select(world.bots[1].id)
            self.assertEqual(dbg.selected_bot, world.bots[1].id)
            runner.stop(quiet=True)
            st = dbg.poll()
            dbg.apply(st, eds)
            self.assertIsNone(eds["main"].exec_line)
        finally:
            runner.stop(quiet=True)
            bar.destroy()
            for e in eds.values():
                e.destroy()


if __name__ == "__main__":
    unittest.main()
