"""Испорченные и чужие сохранения: игра запускается, а прежний файл не пропадает."""
import builtins
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

from office_game import config as C
from office_game import savefile
from office_game.engine import World
from tests.test_qt_office import QApplication

BAD = {
    "not_json": '{"money": 999, "scripts": [["main", "код"]], ',
    "empty": "",
    "list": "[1, 2]",
    "deep": "[" * 100_000,
    "binary": "\x00\x01",
    "money_text": '{"money": "много"}',
    "money_null": '{"money": null, "total_earned": true}',
    "money_nan": '{"money": NaN, "total_earned": Infinity, "delivered": -5}',
    "money_huge": '{"money": 1' + "0" * 400 + "}",
    "bots": '{"levels": {"hire": 3000000, "cpu": -4, "gps": "abc", "motors": NaN}}',
    "levels_list": '{"levels": [1]}',
    "quests_text": '{"quests": "x"}',
    "quests_inside": '{"quests": {"done": [[1], 5], "progress": [1]}}',
    "scripts": '{"scripts": [1, ["a"], ["main", 5]], "code": 7, "script_bots": [1]}',
    "desks": '{"desk_order": [[1], {}, "doc"], "help_seen": 5}',
    "windows": '{"layout": {"code": [1e300, 0, 1, 1, true], "shop": "x"}, "camera": {"zoom": 1' + "0" * 400 + "}}",
}


class SaveFileTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = os.path.join(self.tmp.name, "save.json")

    def write(self, text):
        with open(self.path, "w", encoding="utf-8") as f:
            f.write(text)

    def copies(self):
        return sorted(n for n in os.listdir(self.tmp.name) if "broken" in n)

    def test_bad_files_start_a_world_and_stay_in_a_copy(self):
        for name, text in BAD.items():
            with self.subTest(name):
                self.write(text)
                for n in self.copies():
                    os.remove(os.path.join(self.tmp.name, n))
                data, problem = savefile.read(self.path)
                w = World(data)
                for _ in range(3):
                    w.step()
                self.assertLessEqual(len(w.bots), 1 + C.UPGRADE_BY_KEY["hire"]["max"])
                self.assertTrue(0 <= w.money <= savefile.MONEY_MAX and 0 <= w.total_earned <= savefile.MONEY_MAX)
                self.assertTrue(problem)
                if text:                            # пустой файл хранить незачем
                    self.assertEqual(self.copies(), ["save.broken.json"])
                    with open(os.path.join(self.tmp.name, "save.broken.json"), encoding="utf-8") as f:
                        self.assertEqual(f.read(), text)

    def test_good_values_survive_next_to_bad_ones(self):
        self.write(json.dumps({"money": 500, "levels": {"hire": 99, "cpu": 2}, "total_earned": "?",
                               "scripts": [["main", "a = 1"], 5], "future": {"x": 1}}))
        data, _ = savefile.read(self.path)
        self.assertEqual(data, {"money": 500, "levels": {"hire": 7, "cpu": 2}, "scripts": [["main", "a = 1"]],
                                "future": {"x": 1}})

    def test_normal_and_missing_saves_are_left_alone(self):
        self.assertEqual(savefile.read(self.path), (None, None))
        w = World(None)
        w.money = 10 ** 9
        for _ in range(3):
            w.buy("hire")
        save = {**w.to_save(), "scripts": [["main", "x"]], "layout": {"code": [1, 2, 3, 4, True], "shop": None},
                "camera": {"zoom": 1.5, "cx": -3.0, "fit": False, "view": "3d"}, "help_seen": ["a"]}
        self.write(json.dumps(save))
        self.assertEqual(savefile.read(self.path), (save, None))
        self.assertEqual(self.copies(), [])

    def test_very_rich_player_keeps_rank(self):
        save = {"money": 173539158292, "total_earned": 176152213123152390}
        self.write(json.dumps(save))
        data, problem = savefile.read(self.path)
        self.assertEqual((data, problem), (save, None))
        self.assertEqual(World(data).rank_index, len(C.RANKS) - 1)

    def test_wrong_help_marks_are_dropped_silently(self):
        for marks, left in ((["go_to", 5], {"help_seen": ["go_to"]}), (5, {})):
            self.write(json.dumps({"money": 5, "help_seen": marks}))
            self.assertEqual(savefile.read(self.path), ({"money": 5, **left}, None))
        self.assertEqual(self.copies(), [])

    def test_different_broken_files_do_not_overwrite_each_other(self):
        for text in ("{1", "{2", "{2", "{1"):
            self.write(text)
            savefile.read(self.path)
        self.assertEqual(self.copies(), ["save.broken.json", "save.broken2.json"])

    @unittest.skipIf(QApplication is None, "PySide6 не установлен")
    def test_window_opens_and_saving_keeps_the_copy(self):
        from office_game.qt import app as A
        A.setup_qapp([])
        for name, text in BAD.items():
            with self.subTest(name):
                self.write(text)
                a = A.App(save_path=self.path)
                try:
                    a.show()
                    QApplication.processEvents()
                    a.refresh_all()
                    a.save()
                    self.assertFalse(a.runner.running)      # код из файла сам не запускается
                finally:
                    a.close()
                    a.deleteLater()
                self.assertIsNone(savefile.read(self.path)[1])      # записан уже исправный файл
        kept = []
        for n in self.copies():
            with open(os.path.join(self.tmp.name, n), encoding="utf-8") as f:
                kept.append(f.read())
        self.assertIn(BAD["not_json"], kept)


def refuse(path, times=10 ** 9):
    """Подмена open: файл path не открывается первые times раз."""
    real, left = builtins.open, [times]

    def fake(file, *a, **k):
        if os.path.abspath(str(file)) == os.path.abspath(path) and left[0] > 0:
            left[0] -= 1
            raise PermissionError(13, "Permission denied", str(file))
        return real(file, *a, **k)
    return mock.patch.object(builtins, "open", fake)


class BusyFileTest(unittest.TestCase):
    """Файл исправен, но не открывается или не пишется: прогресс не должен пропасть."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = os.path.join(self.tmp.name, "save.json")
        with open(self.path, "w", encoding="utf-8") as f:
            f.write('{"money": 777}')
        p = mock.patch.object(savefile, "PAUSE_S", 0.001)
        p.start()
        self.addCleanup(p.stop)

    def money(self):
        with open(self.path, encoding="utf-8") as f:
            return json.load(f)["money"]

    def test_busy_file_is_not_a_broken_one(self):
        with refuse(self.path), self.assertRaises(savefile.Unreadable) as e:
            savefile.read(self.path)
        self.assertIn("save.json", str(e.exception))
        self.assertEqual(os.listdir(self.tmp.name), ["save.json"])

    def test_short_lock_is_waited_out(self):
        with refuse(self.path, savefile.TRIES - 1):
            self.assertEqual(savefile.read(self.path), ({"money": 777}, None))

    @unittest.skipUnless(sys.platform == "win32", "так файлы блокирует только Windows")
    def test_real_windows_lock(self):
        import ctypes
        k = ctypes.WinDLL("kernel32")
        k.CreateFileW.restype = ctypes.c_void_p
        k.CreateFileW.argtypes = [ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p,
                                  ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p]
        k.CloseHandle.argtypes = [ctypes.c_void_p]
        h = k.CreateFileW(self.path, 0x80000000, 0, None, 3, 0, None)      # никому больше не давать
        try:
            self.assertRaises(savefile.Unreadable, savefile.read, self.path)
        finally:
            k.CloseHandle(h)
        self.assertEqual(savefile.read(self.path), ({"money": 777}, None))

    def app(self, menu=False):
        from office_game.qt import app as A
        A.setup_qapp([])
        a = A.App(save_path=self.path, menu=menu)

        def done():
            a.ask = lambda *x, **k: True
            a.close()
            a.deleteLater()
        self.addCleanup(done)
        return a

    @unittest.skipIf(QApplication is None, "PySide6 не установлен")
    def test_window_asks_instead_of_starting_a_new_game(self):
        from office_game.qt import app as A
        A.setup_qapp([])
        for answer in (A.QDialog.Rejected, A.QDialog.Accepted):
            with self.subTest(answer), mock.patch.object(A, "SAVE_PATH", self.path), \
                    refuse(self.path, savefile.TRIES), \
                    mock.patch.object(A.ConfirmDialog, "exec", return_value=answer) as asked:
                win = A.open_app()
                self.assertEqual(asked.call_count, 1)
                if answer == A.QDialog.Rejected:
                    self.assertIsNone(win)
                else:                               # со второго раза файл открылся
                    self.assertEqual(win.world.money, 777)
                    win.close()
                    win.deleteLater()
            self.assertEqual(self.money(), 777)

    @unittest.skipIf(QApplication is None, "PySide6 не установлен")
    def test_failed_autosave_is_reported_once(self):
        a = self.app()
        a.log = mock.Mock()
        real = os.replace
        with mock.patch.object(os, "replace", side_effect=OSError(28, "No space left on device")):
            a.autosave()
            a.autosave()
            self.assertEqual([c.args[1] for c in a.log.call_args_list], ["error"])
        self.assertIs(os.replace, real)
        a.autosave()                                # место появилось, потом снова кончилось
        with mock.patch.object(os, "replace", side_effect=OSError(28, "No space left on device")):
            a.autosave()
        self.assertEqual(a.log.call_count, 2)

    @unittest.skipIf(QApplication is None, "PySide6 не установлен")
    def test_exit_asks_when_the_game_is_not_saved(self):
        a = self.app()
        a.show()
        QApplication.processEvents()
        a.ask = mock.Mock(return_value=False)
        with mock.patch.object(os, "replace", side_effect=OSError(28, "No space left on device")):
            self.assertFalse(a.close())
            self.assertFalse(a._closing)            # игра продолжается
            self.assertTrue(a.timer.isActive())
            a.ask.return_value = True
            self.assertTrue(a.close())
        self.assertEqual(a.ask.call_count, 2)
        self.assertEqual(self.money(), 777)

    @unittest.skipIf(QApplication is None, "PySide6 не установлен")
    def test_other_save_opens_even_if_the_file_gets_busy(self):
        os.makedirs(os.path.join(self.tmp.name, "saves"))
        with open(os.path.join(self.tmp.name, "saves", "other.json"), "w", encoding="utf-8") as f:
            f.write('{"money": 55}')
        a = self.app(menu=True)
        with mock.patch.object(a, "_load_save", side_effect=savefile.Unreadable(13, "busy")):
            a.open_save("other")
        self.assertEqual(a.world.money, 55)
        self.assertEqual([d["money"] for _, _, d in a.saves.list()], [777])


if __name__ == "__main__":
    unittest.main()
