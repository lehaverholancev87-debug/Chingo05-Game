"""Испытания в окне игры: свой мир стоит, попытка идёт, рекорд сохраняется."""

import json
import unittest

from office_game import trials as R
from tests import test_qt_ui as U


@unittest.skipUnless(U.HAS_QT, "нет PySide6")
class QtTrialsTest(unittest.TestCase):
    setUpClass = classmethod(U.QtUiTest.setUpClass.__func__)
    make, tearDown = U.QtUiTest.make, U.QtUiTest.tearDown

    def setUp(self):
        self.make()
        self.home = self.app.world
        self.home.money = 777

    def enter(self, tid="solo", code="bot.wait(500)"):
        self.app.editor.set(code)
        self.app.start_trial(tid)

    def saved(self):
        self.app.save()
        with open(self.path, encoding="utf-8") as f:
            return json.load(f)

    def finish(self, score):
        w = self.app.world
        with w.lock:
            w.delivered, w.tick = score, w.limit - 1
            w.step()
        self.app._check_trial()

    def test_enter_and_leave(self):
        a, tick = self.app, self.home.tick
        a.timer.stop()
        tick = self.home.tick
        self.enter()
        self.assertIsNot(a.world, self.home)
        self.assertIs(a.runner.world, a.world)
        self.assertIs(a.debugger.world, a.world)
        self.assertTrue(a.topbar.btn_leave.isVisible())
        self.assertTrue(a.desk.stats.v["trial"])
        self.assertEqual(self.saved()["money"], 777)            # сохраняется игра, а не испытание
        a.trial_clicked("solo")                                 # та же кнопка на карточке: выйти
        self.assertIs(a.world, self.home)
        self.assertIs(a.runner.world, self.home)
        self.assertEqual(self.home.tick, tick)
        self.assertFalse(a.topbar.btn_leave.isVisible() or a.desk.stats.v["trial"])

    def test_every_run_is_a_new_attempt(self):
        a = self.app
        self.enter()
        ready = a.world
        a.run_code()
        first = a.world
        self.assertIsNot(first, ready)
        self.assertTrue(first.running and a.runner.running)
        self.assertTrue(U.pump_until(lambda: first.tick > 2))
        a.run_code()
        self.assertIsNot(a.world, first)
        a.stop_code()
        self.assertFalse(a.world.running or a.runner.running)
        self.assertEqual(self.home.trials, {})

    def test_code_with_an_error_does_not_start_the_clock(self):
        self.enter(code="while True print(1)")
        self.app.run_code()
        self.assertFalse(self.app.world.running or self.app.runner.running)

    def test_pause_before_start_is_kept(self):
        a = self.app
        self.enter()
        a.runner.pause()
        a.run_code()
        self.assertTrue(a.runner.paused)

    def test_result_and_record(self):
        a, gold = self.app, R.TRIAL_BY_ID["solo"]["medals"][2]
        self.enter()
        a.run_code()
        self.finish(gold)
        self.assertFalse(a.runner.running)
        self.assertEqual(self.home.trials, {"solo": gold})
        self.assertIn("Золото", a.toast.item[3])
        self.assertIn("Это новый рекорд!", a.toast.item[4])
        a.toast.clear()
        a._check_trial()                                        # итог подводится один раз
        self.assertIsNone(a.toast.item)
        a.run_code()
        self.finish(1)                                          # хуже рекорда: он остаётся
        self.assertEqual(self.saved()["trials"], {"solo": gold})
        self.assertIn("Пока без медали", a.toast.item[3])

    def test_shop_sells_to_the_own_office(self):
        a = self.app
        self.home.levels["sensors"] = 1
        self.enter()
        a.run_code()
        a.buy("hire")
        self.assertEqual((len(self.home.bots), len(a.world.bots)), (2, 1))
        self.assertEqual(self.home.money, 717)
        self.assertEqual(len(a.runner.threads), 1)              # новый бот в испытание не попал

    def test_new_windows_still_have_to_be_bought(self):
        self.enter()
        self.assertIsNone(self.app.new_script())

    def test_new_game_leaves_the_trial(self):
        a = self.app
        self.enter()
        a.run_code()
        a.open_menu()
        a.new_game()
        self.assertIsNone(a.trial)
        self.assertEqual(a.world.trials, {})
        self.assertFalse(a.topbar.btn_leave.isVisible())
        self.assertEqual(self.saved()["money"], a.world.money)

    def test_page(self):
        a = self.app
        self.home.trials["crowd"] = 10 ** 6
        a.panels["trials"].show()
        a.refresh_all()
        cards = {c.trial["id"]: c for c in a.trials_page.cards}
        self.assertIn("1 из 3", a.trials_page.lbl_count.text())
        self.assertEqual(cards["solo"].btn.text(), "Начать")
        U.pump(50)
        for c in cards.values():                                # подпись помещается в кнопку
            self.assertGreater(c.btn.width(), c.btn.fontMetrics().horizontalAdvance(c.btn.text()) + 16)
        cards["solo"].btn.click()
        self.assertEqual((a.trial["id"], cards["solo"].btn.text()), ("solo", "Выйти"))


if __name__ == "__main__":
    unittest.main()
