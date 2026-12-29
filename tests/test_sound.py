"""Звуки: файлы на месте, события мира доходят до плеера, без звуковой карты игра молчит, а не падает."""

import json
import math
import os
import re
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

from office_game import config as C
from office_game import sound
from office_game.qt.settings import DEFAULTS, valid
from tests.helpers import do, make_world, walk

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
try:
    from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
    from PySide6.QtGui import QMouseEvent
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication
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
        self.assertEqual({f[:-4] for f in os.listdir(sound.DIR)}, set(sound.NAMES) |
                         {"music_" + n for n in sound.MUSIC})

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


class MusicFilesTest(unittest.TestCase):
    def test_loop_has_no_seam_and_stays_in_the_background(self):
        for name in sound.MUSIC:
            rate, pcm = sound.load("music_" + name)
            self.assertTrue(60 <= len(pcm) / rate <= 120, name)
            self.assertLess(max(map(abs, pcm)), 0.65 * 32767, name)
            rms = math.sqrt(sum(v * v for v in pcm) / len(pcm)) / 32767
            self.assertTrue(0.05 < rms < 0.12, (name, rms))
            usual = max(abs(a - b) for a, b in zip(pcm[:rate], pcm[1:rate]))
            self.assertLessEqual(abs(pcm[0] - pcm[-1]), usual, name)        # стык не резче самой музыки


class MixerTest(unittest.TestCase):
    def setUp(self):
        self.pcm = {"music_menu": sound.array.array("h", [1000] * 250), "music_game": sound.array.array("h", range(250))}
        p = mock.patch.object(sound, "load", lambda name: (1000, self.pcm[name]))
        p.start()
        self.addCleanup(p.stop)
        self.m = sound.Mixer()

    def until_silent(self, name, volume):
        for n in range(50):
            if self.m.next(name, volume) is None:
                return n
        self.fail("не затихает")

    def test_fades_in_and_out_without_jumps(self):
        got = [v for _ in range(10) for v in self.m.next("menu", 0.5)[1]]
        self.assertEqual((got[0], got[-1]), (0, 500))
        got += [v for _ in range(3) for v in self.m.next("menu", 0.2)[1]]       # громкость меняется на ходу
        self.assertEqual(got[-1], 200)
        while (part := self.m.next(None, 0.2)) is not None:
            got += part[1]
        self.assertLessEqual(max(abs(a - b) for a, b in zip(got, got[1:])), 3)
        self.assertLess(got[-1], 5)

    def test_loops_and_remembers_the_place(self):
        self.m.gain, self.m.name = 1.0, "game"
        got = [v for _ in range(4) for v in self.m.next("game", 1.0)[1]]
        self.assertEqual(got, [i % 250 for i in range(600)])
        self.until_silent(None, 1.0)
        at = self.m.at["game"]
        self.m.next("menu", 1.0)
        self.assertEqual((self.m.name, self.m.at["game"]), ("menu", at))

    def test_silence_when_volume_is_zero(self):
        self.assertIsNone(self.m.next("menu", 0))


class FakeMusic:
    def __init__(self, wait=None):
        self.wait, self.asked, self.closed, self.got = wait, [], False, threading.Event()

    def update(self, name, volume):
        self.asked.append((name, volume))
        self.got.set()
        return self.wait

    def close(self):
        self.closed = True


class MusicTest(unittest.TestCase):
    def ask(self, m, p, change):
        p.got.clear()
        change()
        self.assertTrue(p.got.wait(3))
        return p.asked[-1]

    def test_follows_name_volume_and_pause(self):
        p = FakeMusic()
        m = sound.Music(lambda: p)
        m.play("menu")
        m.volume = 0.3
        self.assertEqual(p.asked, [])                   # до open() тихо
        self.assertEqual(self.ask(m, p, m.open), ("menu", 0.3))
        self.assertEqual(self.ask(m, p, lambda: m.play("game")), ("game", 0.3))
        self.assertEqual(self.ask(m, p, lambda: m.pause(True)), (None, 0.3))
        self.assertEqual(self.ask(m, p, lambda: m.pause(False)), ("game", 0.3))
        self.assertEqual(self.ask(m, p, lambda: setattr(m, "volume", 0)), (None, 0))
        m.play("нет такой")
        self.assertIsNone(m.playing)
        m.close()
        self.assertTrue(p.closed)

    def test_is_called_again_while_playing(self):
        p = FakeMusic(wait=0.01)
        m = sound.Music(lambda: p)
        m.volume = 1
        m.play("game")
        m.open()
        end = time.time() + 3
        while len(p.asked) < 5 and time.time() < end:
            time.sleep(0.01)
        m.close()
        self.assertGreaterEqual(len(p.asked), 5)

    def test_no_device_means_silence(self):
        def broken():
            raise OSError
        m = sound.Music(broken)
        m.volume = 1
        m.play("menu")
        m.open()
        m.close()

    def test_command_player_loops_and_resumes(self):
        class Process:
            def __init__(self, command, **_):
                self.code = None
                started.append(command)
                with sound.wave.open(command[-1]) as f:
                    lengths.append(f.getnframes())

            def poll(self):
                return self.code

            def terminate(self):
                self.code = -15

            def wait(self):
                pass
        started, lengths = [], []
        pcm = sound.array.array("h", [100] * 5000)
        with mock.patch.object(sound.subprocess, "Popen", Process), \
                mock.patch.object(sound.shutil, "which", lambda c: c == "aplay"), \
                mock.patch.object(sound, "load", lambda name, volume=1.0: (100, pcm)):
            m = sound.CommandMusic()
            m.update("menu", 0.3)
            m.update("menu", 0.3)
            self.assertEqual(len(started), 1)
            m.process.code = 0                          # доиграла: сначала
            m.update("menu", 0.3)
            self.assertEqual(lengths, [5000, 5000])
            m.began -= 10                               # прошло 10 секунд, громкость поменяли
            for v in (0.4, 0.5, 0.6):                   # ползунок ещё ведут: музыка не прерывается
                self.assertGreater(m.update("menu", v), 0)
            self.assertEqual(len(started), 2)
            m.wish = 0.6, m.wish[1] - m.SETTLE_S
            m.update("menu", 0.6)
            self.assertEqual(len(started), 3)
            self.assertAlmostEqual(lengths[-1], 4000, delta=50)
            m.process.code = 1                          # плеер не смог: не дёргаем его каждый миг
            self.assertEqual(m.update("menu", 0.6), sound.RETRY_S)
            self.assertIsNone(m.update(None, 0.6))
            m.close()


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

    def test_unknown_name_is_ignored(self):
        p = FakePlayer()
        s = self.make(p)
        s.play("такого звука нет")
        s.play("unbox")
        s.close()
        self.assertEqual(p.played, [("unbox", 1.0)])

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


class VolumeCacheTest(unittest.TestCase):
    """Ползунок даёт сто громкостей: копий звуков от этого больше не становится."""

    def test_files_of_command_player(self):
        class Process:
            def poll(self):
                return 0

            def wait(self):
                pass
        with mock.patch.object(sound.subprocess, "Popen", lambda *_a, **_k: Process()), \
                mock.patch.object(sound.shutil, "which", lambda c: c == "aplay"):
            p = sound.CommandPlayer()
            for v in range(1, 40):
                p.play("click", v / 100)
                p.play("take", v / 100)
            self.assertEqual(sorted(os.listdir(p.tmp.name)), ["click-39.wav", "take-39.wav"])
            p.close()

    @unittest.skipUnless(sys.platform == "win32", "winmm")
    def test_buffers_of_win_player(self):
        p = sound.WinPlayer()
        p._open = lambda _rate: None                    # устройство не трогаем
        for v in range(1, 40):
            p.play("click", v / 100)
            p.play("take", v / 100)
        self.assertEqual(set(p.cache), {("click", 0.39), ("take", 0.39)})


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

    def test_office_and_windows(self):
        a = self.app
        a.world.money = 1000
        a.buy("desk_doc")
        self.assertEqual(self.heard[:2], ["buy", "desk"])
        self.heard.clear()
        a.toggle_panel("shop")
        a.toggle_panel("shop")
        a.save_cmd()
        a.start_trial("solo")
        self.assertEqual(self.heard, ["open", "close", "save", "trial"])

    def test_coffee_machine_starts_once_per_cup(self):
        a = self.app
        a.timer.stop()
        b = a.world.bots[0]
        b.x, b.y = C.COFFEE_POS
        for _ in range(2):
            c = a.world.submit(b, "drink", ())
            a._play_events()
            a._play_events()
            while not c.event.is_set():
                a.world.step()
            a._play_events()
        self.assertEqual([h for h in self.heard if h in ("brew", "coffee")], ["brew", "coffee"] * 2)

    def test_music_setting_and_place(self):
        a = self.app
        self.assertEqual(a.music.volume, DEFAULTS["music"] / 100)
        self.assertIsNone(a.music._thread)              # в тестах музыка не включается
        self.assertEqual(a.music.playing, "game")
        a.open_menu()
        self.assertEqual(a.music.playing, "menu")
        a.menu.settings_card.ctrls["music"].set_value(0, emit=True)
        self.assertIsNone(a.music.playing)
        self.assertEqual(a.sounds.volume, DEFAULTS["sound"] / 100)      # сигналы остались
        a.reset_settings()
        a.resume_game()
        self.assertEqual(a.music.playing, "game")
        a.showMinimized()
        self.qapp.processEvents()
        self.assertIsNone(a.music.playing)
        a.showNormal()
        self.qapp.processEvents()
        self.assertEqual(a.music.playing, "game")
        self.assertTrue(all(valid("music", v) for v in (0, 30, 55, 60, 100)))
        self.assertFalse(valid("music", 101))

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
        self.assertTrue(all(valid("sound", v) for v in (0, 30, 55, 60, 100)))
        self.assertFalse(valid("sound", -1))

    def stored(self, key):
        try:
            with open(self.settings, encoding="utf-8") as f:
                return json.load(f)[key]
        except FileNotFoundError:
            return DEFAULTS[key]

    def test_slider_is_live_but_writes_on_release(self):
        a = self.app
        a.open_menu()
        a.menu.show_settings()
        self.qapp.processEvents()
        self.heard.clear()
        for key, out in (("music", a.music), ("sound", a.sounds)):
            c = a.menu.settings_card.ctrls[key]
            r = c.track()
            at = [QPoint(round(r.x() + r.width() * k), c.height() // 2) for k in (0.5, 0.7, 0.9)]
            QTest.mousePress(c, Qt.LeftButton, pos=at[0])
            for p in at[1:]:
                QApplication.sendEvent(c, QMouseEvent(QEvent.MouseMove, QPointF(p), QPointF(p), Qt.NoButton,
                                                      Qt.LeftButton, Qt.NoModifier))
            self.assertAlmostEqual(out.volume, 0.9, delta=0.02)
            self.assertEqual(self.stored(key), DEFAULTS[key])
            self.assertEqual(self.heard, [])
            QTest.mouseRelease(c, Qt.LeftButton, pos=at[-1])
            self.assertEqual(self.stored(key), c.value)
            self.assertEqual(self.heard, ["deliver"] if key == "sound" else [])

    def test_slider_keys_and_wheel_settle_later(self):
        a = self.app
        a.open_menu()
        a.menu.show_settings()
        c = a.menu.settings_card.ctrls["sound"]
        QTest.keyClick(c, Qt.Key_End)
        QTest.keyClick(c, Qt.Key_Left)
        self.assertEqual((c.value, a.settings["sound"], self.stored("sound")), (95, 95, DEFAULTS["sound"]))
        a.shutdown()                    # закрыли игру сразу: значение не пропало
        self.assertEqual(self.stored("sound"), 95)


if __name__ == "__main__":
    unittest.main()
