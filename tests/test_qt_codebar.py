"""Окна кода: вкладки внизу, сворачивание, разворачивание и окна отдельных ботов."""
import json
import unittest

from tests import test_qt_ui as U

if U.HAS_QT:
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest


@unittest.skipUnless(U.HAS_QT, "нет PySide6")
class CodeBarTest(unittest.TestCase):
    setUpClass = classmethod(U.QtUiTest.setUpClass.__func__)
    make, setUp, tearDown = U.QtUiTest.make, U.QtUiTest.setUp, U.QtUiTest.tearDown
    reopen, wait = U.QtUiTest.reopen, U.QtUiTest.wait

    def hire(self, n):
        self.app.world.money = 10**6
        for _ in range(n):
            self.app.buy("hire")

    def test_tab_minimizes_and_opens(self):
        a = self.app
        main = a.scripts["main"]
        main.show()
        QTest.mouseClick(a.codebar.tabs["main"], Qt.LeftButton)
        self.assertFalse(main.opened)
        QTest.mouseClick(a.codebar.tabs["main"], Qt.LeftButton)
        self.assertTrue(main.opened)
        a.panels["shop"].show()                     # другое окно активно: вкладка поднимает, а не сворачивает
        QTest.mouseClick(a.codebar.tabs["main"], Qt.LeftButton)
        self.assertTrue(main.opened)

    def test_minimized_window_stays_on_screen(self):
        a = self.app
        main = a.scripts["main"]
        main.show()
        before = (main.x, main.y, main.w, main.h)
        main.btn_close.click()
        self.assertTrue(main.isVisible() and main.bar.isVisible())
        self.assertFalse(main.editor.isVisible())
        self.assertEqual((main.x, main.y, main.w, main.h), (*before[:3], main.ROLL_H))
        self.assertEqual(tuple(main.layout_data()), (*before, False))
        main.btn_close.click()
        self.assertTrue(main.editor.isVisible())
        self.assertEqual((main.x, main.y, main.w, main.h), before)
        main.toggle_max()
        main.hide()                                  # из развёрнутого — в шапку, потом прежний размер
        main.show()
        self.assertEqual((main.x, main.y, main.w, main.h), before)

    def test_escape_and_dragging_keep_code_on_screen(self):
        a = self.app
        main = a.scripts["main"]
        main.show()
        a.panels["shop"].show()
        main.editor.setFocus()
        a.handle_key(Qt.Key_Escape)
        self.assertTrue(main.opened)
        self.assertIs(U.QApplication.focusWidget(), a)
        a.handle_key(Qt.Key_Escape)
        self.assertFalse(a.panels["shop"].visible)
        self.assertTrue(main.opened)
        for opened in (True, False):
            main.show() if opened else main.hide()
            main.x, main.y = 99999, 99999
            main._apply()
            ww, wh = a.workspace_size()
            self.assertEqual((main.x + main.w, main.y + main.h), (ww, wh))

    def test_state_survives_restart(self):
        a = self.app
        cw = a.new_script()
        cw.hide()
        h = cw._full_h
        a.save()
        b = self.reopen()
        self.assertTrue(b.scripts["main"].opened)
        cw = b.scripts["код2"]
        self.assertTrue(cw.isVisible() and cw.rolled)
        cw.show()
        self.assertEqual(cw.h, h)

    def test_new_game_puts_main_back(self):
        a = self.app
        main = a.scripts["main"]
        start = (main.x, main.y, main.w, main.h)
        a.new_script(1)
        main.x, main.y, main.w = 400, 200, 700
        main.hide()
        a.new_game()
        self.assertEqual(list(a.scripts), ["main"])
        self.assertTrue(main.opened)
        self.assertEqual((main.x, main.y, main.w, main.h), start)
        self.assertEqual(main.geometry().x(), main.x - main.ML)
        self.assertNotIn("кроме", main.hint.text())

    def test_tabs_follow_windows(self):
        a = self.app
        cw = a.new_script()
        self.assertEqual(list(a.codebar.tabs), ["main", "код2"])
        a.rename_script(cw, "помощь")
        a.refresh_codebar()
        self.assertEqual(list(a.codebar.tabs), ["main", "помощь"])
        a.delete_script(cw)
        self.assertEqual(list(a.codebar.tabs), ["main"])

    def test_maximize_restore_and_save(self):
        a = self.app
        cw = a.scripts["main"]
        cw.show()
        before = (cw.x, cw.y, cw.w, cw.h)
        cw.btn_max.click()
        ww, wh = a.workspace_size()
        self.assertEqual((cw.w, cw.h), (ww - 32, wh - 32))
        self.assertEqual(tuple(cw.layout_data()[:4]), before)
        cw.btn_max.click()
        self.assertEqual((cw.x, cw.y, cw.w, cw.h), before)

    def test_double_click_and_drag_maximized(self):
        a = self.app
        cw = a.scripts["main"]
        cw.show()
        w = cw.w
        at = QPoint(cw.ML + cw.w // 2 + 60, cw.MT + 6)
        QTest.mouseDClick(cw, Qt.LeftButton, Qt.NoModifier, at)
        self.assertTrue(cw.maxed)
        at = QPoint(cw.ML + cw.w // 2, cw.MT + 6)
        QTest.mousePress(cw, Qt.LeftButton, Qt.NoModifier, at)
        QTest.mouseMove(cw, at + QPoint(30, 40))
        QTest.mouseRelease(cw, Qt.LeftButton, Qt.NoModifier, at)
        self.assertFalse(cw.maxed)
        self.assertEqual(cw.w, w)

    def test_bot_runs_its_own_window(self):
        a = self.app
        self.hire(2)
        a.editor.set("print('общий', bot.id)\nbot.wait(100)\n")
        cw = a.new_script(2)
        self.assertEqual((cw.script, cw.bot_id), ("бот2", 2))
        self.assertIn("print('общий', bot.id)", cw.editor.get())
        cw.editor.set("print('свой', bot.id)\nbot.wait(100)\n")
        a.run_code(cw)                               # запуск из окна бота запускает и остальных
        self.assertEqual(a.running_script, "main")
        text = lambda: a.console.toPlainText()
        self.assertTrue(self.wait(lambda: all(s in text() for s in ("общий 1", "свой 2", "общий 3"))), text())
        self.assertNotIn("общий 2", text())
        self.assertTrue(a.is_running("бот2") and a.is_running("main"))
        a.delete_script(cw)
        self.assertFalse(a.runner.running)

    def test_one_window_per_bot_and_save(self):
        a = self.app
        self.hire(1)
        first, second = a.new_script(2), a.new_script()
        a.assign_bot(second, 2)
        self.assertIsNone(first.bot_id)
        self.assertEqual(a.own_scripts(), {2: "код2"})
        a.assign_bot(a.scripts["main"], 1)           # main всегда общий
        self.assertIsNone(a.scripts["main"].bot_id)
        self.assertIn("кроме 2", a.scripts["main"].hint.text())
        a.save()
        self.assertEqual(self.reopen().own_scripts(), {2: "код2"})

    def test_broken_bots_in_save(self):
        self.app.save()
        with open(self.path, encoding="utf-8") as f:
            data = json.load(f)
        data["scripts"] += [["a", ""], ["b", ""], ["c", ""]]
        data["script_bots"] = {"a": 2, "b": 2, "c": "x", "main": 1}
        self.tearDown()
        self.make(data)
        self.assertEqual(self.app.own_scripts(), {2: "a"})


if __name__ == "__main__":
    unittest.main()
