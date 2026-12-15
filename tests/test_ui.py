"""Тесты окон. Пропускаются, если нет графического дисплея (например, в CI на Linux)."""

import os
import tempfile
import unittest

try:
    import tkinter as tk
    _root = tk.Tk()
    _root.destroy()
    HAS_DISPLAY = True
except Exception:   # нет дисплея или tkinter
    HAS_DISPLAY = False


class Ev:
    def __init__(self, char, keycode=0, state=0):
        self.char, self.keycode, self.state = char, keycode, state


@unittest.skipUnless(HAS_DISPLAY, "нет графического дисплея")
class UiTest(unittest.TestCase):
    def setUp(self):
        from office_game import ui
        self.ui = ui
        self.tmp = tempfile.TemporaryDirectory()
        self._old_path = ui.SAVE_PATH
        ui.SAVE_PATH = os.path.join(self.tmp.name, "save.json")
        self.root = tk.Tk()
        self.root.withdraw()
        try:
            self.app = ui.App(self.root)
        except Exception:
            self.root.destroy()
            ui.SAVE_PATH = self._old_path
            self.tmp.cleanup()
            raise
        self.root.update()
        self.app._close_all()   # при первом запуске окно кода открывается само

    def tearDown(self):
        try:
            self.app.on_close()
        except tk.TclError:
            pass
        self.ui.SAVE_PATH = self._old_path
        self.tmp.cleanup()

    def test_hotkeys_en_and_ru(self):
        a = self.app
        for name, (_, letter, vk, chars) in self.ui.PANELS.items():
            a._on_key(Ev(letter.lower(), vk))
            self.assertTrue(a.panels[name].visible, name)
            a._on_key(Ev(chars[1]))          # та же клавиша в русской раскладке
            self.assertFalse(a.panels[name].visible, name)

    def test_ctrl_does_not_toggle(self):
        self.app._on_key(Ev("m", 77, state=0x4))
        self.assertFalse(self.app.panels["shop"].visible)

    def test_escape_closes_all(self):
        for p in self.app.panels.values():
            p.show()
        self.app._close_all()
        self.assertFalse(any(p.visible for p in self.app.panels.values()))

    def test_run_stop_and_error_highlight(self):
        a = self.app
        a.editor.set("x = 1\nprint(x)\n1 / 0\n")
        a.run_code()
        self.assertTrue(a.runner.running)
        for _ in range(100):
            self.root.update()
            a._drain_log()
            if a.editor.text.tag_ranges("errline"):
                break
            self.root.after(20)
        self.assertTrue(a.editor.text.tag_ranges("errline"))
        self.assertEqual(a.editor.text.index("errline.first"), "3.0")
        a.stop_code()
        self.assertFalse(a.runner.running)

    def test_buy_from_shop_and_save(self):
        a = self.app
        a.world.money = 1000
        a.buy("hire")
        self.assertEqual(len(a.world.bots), 2)
        a.editor.set("print('мой код')\n")
        a.save()
        import json
        with open(self.ui.SAVE_PATH, encoding="utf-8") as f:
            data = json.load(f)
        self.assertEqual(data["levels"]["hire"], 1)
        self.assertEqual(data["code"], "print('мой код')\n")

    def test_quests_window(self):
        a = self.app
        a._on_key(Ev("й"))
        self.assertTrue(a.panels["quests"].visible)
        a._refresh_quests()
        self.assertEqual(a.quest_cards[0]["title"].cget("text"), "Первая задача")
        self.assertEqual(a.quest_cards[2]["amount"].cget("text"), "0 / 10")
        with a.world.lock:
            a.world.bot_say(a.world.bots[0], "Привет!")
        a._refresh_quests()
        self.assertEqual(a.quest_cards[1]["title"].cget("text"), "Конвейер")
        self.assertIn("выполнено 1 из", a.lbl_quests_count.cget("text"))
        a._on_key(Ev("q"))
        self.assertFalse(a.panels["quests"].visible)
        a.refresh_menu()
        self.assertNotIn("•", a.menu_buttons["quests"].cget("text"))
        with a.world.lock:     # задание выполнено, пока окно закрыто: на кнопке точка
            a.world.quests.on_drink()
            a.world.quests.done.append("first")
        a.refresh_menu()
        self.assertIn("•", a.menu_buttons["quests"].cget("text"))
        a.panels["quests"].show()
        a.refresh_menu()
        self.assertNotIn("•", a.menu_buttons["quests"].cget("text"))

    def test_logs_reach_output_window(self):
        a = self.app
        a.log("проверка лога", "info")
        a._drain_log()
        self.assertEqual(len(a.consoles), 1)
        self.assertIn("проверка лога", a.consoles[0].get("1.0", "end"))

    def test_error_opens_output_window(self):
        a = self.app
        self.assertFalse(a.panels["output"].visible)
        a.log("ошибка", "error", 1)
        a._drain_log()
        self.assertTrue(a.panels["output"].visible)

    def test_typing_in_editor_does_not_toggle(self):
        a = self.app
        ev = Ev("m", 77)
        ev.widget = a.editor.text
        self.assertIsNone(a._on_key(ev))
        self.assertFalse(a.panels["shop"].visible)

    def test_drag_and_clamp(self):
        a = self.app
        p = a.panels["shop"]
        p.show()
        x, y = p.x, p.y
        p._drag_start(type("E", (), {"x_root": 0, "y_root": 0})())
        p._drag_move(type("E", (), {"x_root": -40, "y_root": 30})())
        self.assertEqual((p.x, p.y), (x - 40, y + 30))
        p._drag_move(type("E", (), {"x_root": -99999, "y_root": -99999})())
        self.assertEqual((p.x, p.y), (0, 0))

    def test_layout_saved_and_restored(self):
        a = self.app
        p = a.panels["career"]
        p.show()
        p.x, p.y = 50, 60
        p._apply()
        a.save()
        a.on_close()
        self.root = tk.Tk()
        self.root.withdraw()
        self.app = self.ui.App(self.root)
        q = self.app.panels["career"]
        self.assertTrue(q.visible)
        self.assertEqual((q.x, q.y), (50, 60))

    def _wait_log(self, cond, tries=150):
        for _ in range(tries):
            self.root.update()
            self.app._drain_log()
            if cond():
                return True
            self.root.after(20)
        return False

    def test_new_window_runs_own_code_and_imports(self):
        a = self.app
        cw = a.new_script()
        self.assertEqual(cw.script, "код2")
        self.assertIs(a.panels["code:код2"], cw)
        self.assertTrue(cw.visible)
        cw.editor.set("def двойка(x):\n    return x * 2\n")
        a.editor.set("import код2\nprint('ответ', код2.двойка(21))\n")
        a.run_code(a.scripts["main"])
        self.assertEqual(a.running_script, "main")
        out = lambda: a.consoles[0].get("1.0", "end")
        self.assertTrue(self._wait_log(lambda: "ответ 42" in out()), out())
        a.stop_code()

    def test_error_marks_line_in_imported_window(self):
        a = self.app
        cw = a.new_script()
        cw.editor.set("def упасть():\n    return 1 / 0\n")
        cw.hide()
        a.editor.set("import код2\nкод2.упасть()\n")
        a.run_code(a.scripts["main"])
        self.assertTrue(self._wait_log(lambda: cw.editor.text.tag_ranges("errline")))
        self.assertEqual(cw.editor.text.index("errline.first"), "2.0")
        self.assertTrue(cw.visible)          # окно с ошибкой открылось само
        a.stop_code()

    def test_rename_and_delete_window(self):
        a = self.app
        cw = a.new_script()
        self.assertIsNone(a.rename_script(cw, "помощник"))
        self.assertIn("помощник", a.scripts)
        self.assertIs(a.panels["code:помощник"], cw)
        self.assertIsNotNone(a.rename_script(cw, "не имя"))
        self.assertIsNotNone(a.rename_script(cw, "main"))
        old = self.ui.messagebox.askyesno
        self.ui.messagebox.askyesno = lambda *x, **k: True
        try:
            a.delete_script(cw)
        finally:
            self.ui.messagebox.askyesno = old
        self.assertNotIn("помощник", a.scripts)
        self.assertNotIn("code:помощник", a.panels)

    def test_windows_saved_and_restored(self):
        a = self.app
        cw = a.new_script()
        cw.editor.set("x = 5\n")
        a.save()
        a.on_close()
        self.root = tk.Tk()
        self.root.withdraw()
        self.app = self.ui.App(self.root)
        self.assertEqual(list(self.app.scripts), ["main", "код2"])
        self.assertEqual(self.app.scripts["код2"].editor.get(), "x = 5\n")

    def test_old_save_with_single_code(self):
        import json
        self.app.on_close()
        with open(self.ui.SAVE_PATH, "w", encoding="utf-8") as f:
            json.dump({"money": 5, "code": "print(1)\n"}, f)
        self.root = tk.Tk()
        self.root.withdraw()
        self.app = self.ui.App(self.root)
        self.assertEqual(list(self.app.scripts), ["main"])
        self.assertEqual(self.app.editor.get(), "print(1)\n")

    def test_infinite_money_toggle(self):
        a = self.app
        a.world.money = 0
        a.toggle_infinite_money(True)
        a.buy("desk_ai")
        self.assertEqual(a.world.levels["desk_ai"], 1)
        self.assertEqual(a.desk.itemcget(a.hud_money, "text"), "∞")
        a.toggle_infinite_money(False)
        self.assertEqual(a.desk.itemcget(a.hud_money, "text"), "$0")

    def test_editor_auto_indent(self):
        ed = self.app.editor
        ed.set("while True:")
        ed.text.mark_set("insert", "end-1c")
        ed._on_return(None)
        self.assertEqual(ed.get(), "while True:\n    ")


if __name__ == "__main__":
    unittest.main()
