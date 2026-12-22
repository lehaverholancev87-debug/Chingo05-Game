"""Лишние кадры офиса (officeview.py, app.py): что перерисовывается, а что нет."""
import os
import subprocess
import sys
import unittest
from unittest import mock

from tests import test_qt_ui as U
from tests.test_qt_ui import HAS_QT, pump

if HAS_QT:
    from PySide6.QtCore import QRect

# всё, что движется в 3D-офисе, обязано попадать в live_rect: сравниваем кадры попиксельно
LIVE = """
import random, sys
from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QImage
from office_game.qt import app as A, gl3d
qapp = A.setup_qapp([])
try:
    gl3d.device()
except gl3d.GLError as e:
    print("SKIP", e)
    sys.exit(0)
from PySide6.QtWidgets import QWidget
from office_game import config as C
from office_game.engine import Command
from office_game.qt.officeview import OfficeView
from tests.helpers import make_world

class Host(QWidget):
    panels = {}
    on_desk_resized = lambda self: None

host = Host()
w = host.world = make_world()
desk = OfficeView(host)
desk.stats.hide(); desk.zoombar.hide()
desk.resize(1300, 900)
for _ in range(7):
    w._add_bot()
corners = [(x, y) for x in (0, C.GRID_W - 1) for y in (0, C.GRID_H - 1)]

def frame():
    desk.t0 -= 0.37                     # следующий кадр снят «позже»
    desk.frac = random.random()
    return desk.live_rect(), desk.grab().toImage().convertToFormat(QImage.Format_RGB32)

def changed(a, b):
    # границы отличий: строки сравниваем целиком, столбцы — на повёрнутой картинке
    def rows(p, q):
        n = p.bytesPerLine()
        x, y = bytes(p.constBits()), bytes(q.constBits())
        d = [i for i in range(p.height()) if x[i * n:i * n + n] != y[i * n:i * n + n]]
        return (d[0], d[-1]) if d else None
    from PySide6.QtGui import QTransform
    turn = QTransform().rotate(90)
    v = rows(a, b)
    if v is None:
        return QRect()
    h = rows(a.transformed(turn), b.transformed(turn))
    return QRect(h[0], v[0], h[1] - h[0] + 1, v[1] - v[0] + 1)

random.seed(4)
moved = 0
for turn, pitch in ((0.4, 0.82), (1.2, 0.5), (-2.2, 1.2), (3.0, 0.36)):
    desk.orbit_to(turn, pitch)
    desk.fit_camera()
    for case in ("тихо", "реплики", "устали", "деньги"):
        w.floaters, w.tick = [], w.tick + 5
        prev = None
        for i in range(5):
            w.tick += 3
            for b in w.bots:
                b.energy = 0 if case == "устали" else 60
                b.x, b.y = random.choice(corners)
                b.error = i % 2 == 1
                b.speech, b.speech_until = ("Ш" * 40, w.tick + 9) if case == "реплики" else ("", 0)
                b.cmd = c = Command("move", ())
                x = b.x + (1 if b.x == 0 else -1)
                c.total, c.left, c.data = 8, random.randint(1, 8), (b.x, b.y, x, b.y)
            if case == "деньги" and i % 2 == 0:
                w.floaters = [{"x": C.OUTBOX_POS[0], "y": C.OUTBOX_POS[1], "text": "+$123456 БЫСТРО!",
                               "color": "#ffd84d", "born": w.tick - 3 * i}]
            live, img = frame()
            if prev is not None:
                diff, allowed = changed(prev[1], img), prev[0].united(live)
                assert allowed.contains(diff), (turn, case, i, diff, allowed)
                moved += not diff.isEmpty()
            prev = live, img
assert moved > 60, moved
print("OK")
"""


@unittest.skipUnless(HAS_QT, "нет PySide6")
class FramesTest(unittest.TestCase):
    setUpClass = classmethod(U.QtUiTest.setUpClass.__func__)
    make, setUp, tearDown = U.QtUiTest.make, U.QtUiTest.setUp, U.QtUiTest.tearDown

    def frames(self, ms=250):
        n = 0

        def count(*_a):
            nonlocal n
            n += 1
        with mock.patch.object(self.app.desk, "update", side_effect=count):
            pump(ms)
        return n

    def test_no_frames_while_minimized(self):
        self.assertGreater(self.frames(), 0)
        with mock.patch.object(type(self.app), "isMinimized", lambda _s: True):
            self.assertEqual(self.frames(), 0)
        self.assertGreater(self.frames(), 0)

    def test_no_frames_under_fullscreen_code_or_menu(self):
        cw = self.app.scripts["main"]
        desk = self.app.desk
        with mock.patch.object(desk, "live_rect", lambda: QRect(300, 90, 600, 500)):
            cw.toggle_max()
            pump(60)
            self.assertEqual(self.frames(), 0)
            cw.toggle_max()
            pump(60)
            self.assertGreater(self.frames(), 0)
        self.app.open_menu()
        self.assertEqual(self.frames(), 0)
        self.app.resume_game()
        self.assertGreater(self.frames(), 0)

    def test_window_update_does_not_redraw_office(self):
        """Окно кода обновило строку: офис под ним не виден, и рисовать его незачем."""
        self.app.timer.stop()
        desk, ed = self.app.desk, self.app.editor
        pump(60)
        with mock.patch.object(desk.renderer, "paint", wraps=desk.renderer.paint) as paint:
            ed.viewport().update()
            pump(60)
            self.assertEqual(paint.call_count, 0)
            desk.update()
            pump(60)
            self.assertGreater(paint.call_count, 0)

    def test_previous_place_is_erased(self):
        """Реплика кончилась: её место перерисовывается ещё один раз."""
        desk, got = self.app.desk, []
        self.app.timer.stop()
        for p in self.app.panels.values():
            p._shown = False
        big, small = QRect(100, 90, 700, 500), QRect(300, 200, 200, 200)
        with mock.patch.object(desk, "update", lambda r: got.append(r.boundingRect())):
            for r in (big, small, small):
                with mock.patch.object(desk, "live_rect", lambda r=r: r):
                    desk.request_frame()
        self.assertEqual(got[-2:], [big, small])

    def test_frame_rate_does_not_flap(self):
        app = self.app
        app.timer.stop()

        def rate(*times):
            app.desk.paint_times = list(times)
            app._adapt_fps()
            return app.timer.interval()
        self.assertEqual(rate(*[9.0] * 30), 16)
        self.assertEqual(rate(*[9.0] * 29, 400.0), 16)      # один долгий кадр не повод
        self.assertEqual(rate(*[14.0] * 30), 33)
        for ms in (10.5, 9.5, 10.5, 9.5):                   # около порога частота не прыгает
            self.assertEqual(rate(*[ms] * 30), 33)
        self.assertEqual(rate(*[6.0] * 30), 16)
        app.change_setting("fps", 30)
        self.assertEqual(rate(*[1.0] * 30), 33)


@unittest.skipUnless(HAS_QT, "нет PySide6")
class LiveRectTest(unittest.TestCase):
    def test_everything_that_moves_is_inside(self):
        env = dict(os.environ)
        env.pop("OFFICE_VIEW", None)
        if sys.platform == "win32":
            env.pop("QT_QPA_PLATFORM", None)
        env["PYTHONIOENCODING"] = "utf-8"
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        r = subprocess.run([sys.executable, "-c", LIVE], cwd=root, env=env, capture_output=True, encoding="utf-8",
                           timeout=180)
        if r.stdout.startswith("SKIP"):
            self.skipTest(r.stdout.strip())
        self.assertEqual(r.returncode, 0, r.stderr[-2000:])
        self.assertIn("OK", r.stdout)


if __name__ == "__main__":
    unittest.main()
