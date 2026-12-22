"""Звуки: файлы на месте, события мира доходят до плеера, без звуковой карты игра молчит, а не падает."""

import json
import os
import re
import tempfile
import threading
import unittest

from office_game import config as C
from office_game import sound
from office_game.qt.settings import DEFAULTS, valid
from tests.helpers import do, make_world, walk

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
try:
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    HAS_QT = True
except ImportError:
    HAS_QT = False


class FakePlayer:
    def __init__(self, ok=True):
        self.ok, self.played, self.closed, self.got = ok, [], False, threading.Event()

    def play(self, name, volume):
        self.played.append((name, volume))
        self.got.set()
        return self.ok

    def close(self):
        self.closed = True


class SoundFilesTest(unittest.TestCase):
    def test_every_sound_has_a_file_and_every_file_a_sound(self):
        self.assertEqual({f[:-4] for f in os.listdir(sound.DIR)}, set(sound.NAMES))

    def test_files_are_audible_and_not_clipped(self):
        for name in sound.NAMES:
            rate, pcm = sound.load(name)
            self.assertEqual(rate, 22050)
            self.assertTrue(3000 < max(map(abs, pcm)) < 32767, name)
            self.assertLess(abs(pcm[0]) + abs(pcm[-1]), 700, name)      # начало и конец без щелчка

    def test_volume_scales_samples(self):
        loud, quiet = sound.load("buy")[1], sound.load("buy", 0.5)[1]
        self.assertAlmostEqual(max(quiet) / max(loud), 0.5, places=2)

    def test_code_asks_only_for_known_sounds(self):
        root = os.path.dirname(sound.DIR)
        for path in ("engine.py", "quests.py", "qt/app.py", "qt/menu.py"):
            with open(os.path.join(root, path), encoding="utf-8") as f:
                for args in re.findall(r"(?:sounds\.play|events\.append)\((.*)\)", f.read()):
                    for name in re.findall(r'"(\w+)"', args):
                        self.assertIn(name, sound.NAMES)


class SoundsTest(unittest.TestCase):
    def make(self, player):
        s = sound.Sounds(lambda: player)
        s.open()
        self.addCleanup(s.close)
        return s

    def test_plays_with_volume_and_closes(self):
        p = FakePlayer()
        s = self.make(p)
        s.volume = 0.3
        s.play("buy")
        self.assertTrue(p.got.wait(3))
        s.close()
        self.assertEqual(p.played, [("buy", 0.3)])
        self.assertTrue(p.closed)

    def test_same_sound_is_not_repeated_at_once(self):
        p = FakePlayer()
        s = self.make(p)
        for name in ("deliver", "deliver", "quest", "deliver"):
            s.play(name)
        s.close()
        self.assertEqual([n for n, _ in p.played], ["deliver", "quest"])

    def test_silent_when_off_or_not_opened(self):
        p = FakePlayer()
        sound.Sounds(lambda: p).play("buy")
        s = self.make(p)
        s.volume = 0
        s.play("buy")
        s.close()
        self.assertEqual(p.played, [])

    def test_no_device_means_silence(self):
        p = FakePlayer(ok=False)
        s = self.make(p)
        s.play("buy")
        s.play("quest")                 # устройства нет: до следующей попытки не дёргаем его
        s.close()
        self.assertEqual(p.played, [("buy", 1.0)])

        def broken():
            raise OSError
        s = sound.Sounds(broken)
        s.open()
        s.play("buy")
        s.close()


class WorldEventsTest(unittest.TestCase):
    def test_work_cycle_tells_what_happened(self):
        from office_game.engine import Task
        w = make_world()
        b = w.bots[0]
        w.inbox.append(Task("doc", w.tick))
        walk(w, b, *C.INBOX_POS)
        do(w, b, "take", None)
        walk(w, b, w.desks[0].x, w.desks[0].y)
        do(w, b, "work")
        walk(w, b, *C.OUTBOX_POS)
        do(w, b, "deliver")
        walk(w, b, *C.COFFEE_POS)
        do(w, b, "drink")
        events = ["deliver" if e == "fast" else e for e in w.events]
        self.assertEqual(events, ["take", "done", "deliver", "coffee"])

    def test_quest_sounds(self):
        w = make_world(quests=True)
        w.quests._complete(w.quests.active()[0])
        self.assertIn("quest", w.events)


@unittest.skipUnless(HAS_QT, "нет PySide6")
class AppSoundTest(unittest.TestCase):
    def setUp(self):
        from office_game.qt import app as A
        self.qapp = A.setup_qapp([])
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.settings = os.path.join(self.tmp.name, "settings.json")
        self.app = A.App(save_path=os.path.join(self.tmp.name, "save.json"), settings_path=self.settings)
        self.addCleanup(self.close_app)
        self.app.show()
        self.qapp.processEvents()
        self.heard = []
        self.app.sounds.play = self.heard.append

    def close_app(self):
        self.app.shutdown()
        self.app.close()
        self.app.deleteLater()
        self.qapp.processEvents()

    def test_run_stop_and_errors(self):
        a = self.app
        a.editor.set("bot.move(")
        a.run_code()
        a.drain_log()
        self.assertEqual(self.heard, ["error"])
        self.heard.clear()
        a.editor.set('bot.move("left")')
        a.run_code()
        self.assertTrue(a.runner.running)
        a.stop_code()
        a.stop_code()                   # уже стоит: второй раз не звучит
        self.assertEqual([h for h in self.heard if h in ("start", "stop")], ["start", "stop"])

    def test_shop_and_rank(self):
        a = self.app
        a.world.money = 0
        a.buy("loops")
        a.world.money = 1000
        a.buy("loops")
        self.assertEqual(self.heard[:2], ["deny", "buy"])
        self.heard.clear()
        a.world.rank_index = 1
        a.tell_rank()
        a.world.rank_index = len(C.RANKS) - 1
        a.tell_rank()
        self.assertEqual(self.heard, ["rank", "victory"])

    def test_buttons_click(self):
        QTest.mousePress(self.app.topbar.btn_windows, Qt.LeftButton)
        self.assertEqual(self.heard, ["click"])

    def test_volume_setting(self):
        a = self.app
        self.assertEqual(a.sounds.volume, DEFAULTS["sound"] / 100)
        a.menu.settings_card.ctrls["sound"].set_value(0, emit=True)
        self.assertEqual(a.sounds.volume, 0)
        with open(self.settings, encoding="utf-8") as f:
            self.assertEqual(json.load(f)["sound"], 0)
        a.reset_settings()
        self.assertEqual(a.sounds.volume, DEFAULTS["sound"] / 100)
        self.assertFalse(valid("sound", 55))


if __name__ == "__main__":
    unittest.main()
