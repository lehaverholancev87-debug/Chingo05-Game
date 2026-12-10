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

    def test_logs_reach_both_consoles(self):
        a = self.app
        a.log("проверка лога", "info")
        a._drain_log()
        self.assertEqual(len(a.consoles), 2)
        for con in a.consoles:
            self.assertIn("проверка лога", con.get("1.0", "end"))

    def test_editor_auto_indent(self):
        ed = self.app.editor
        ed.set("while True:")
        ed.text.mark_set("insert", "end-1c")
        ed._on_return(None)
        self.assertEqual(ed.get(), "while True:\n    ")


if __name__ == "__main__":
    unittest.main()
