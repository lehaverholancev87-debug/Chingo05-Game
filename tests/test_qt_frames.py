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

    from office_game.qt.app import REST_MS as A_REST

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
desk.sky_time = lambda: None            # облака плывут по всему экрану, но только там, где кадр видеокарта рисует целиком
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

# кадр прямо на экран (glview.py) обязан выглядеть так же, как собранный в памяти
SAME = """
import os, sys, tempfile
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage
from office_game.qt import app as A, gl3d, glview, sky
qapp = A.setup_qapp([])
try:
    dev = gl3d.device()
except gl3d.GLError as e:
    print("SKIP", e)
    sys.exit(0)
from office_game.qt.panel import Panel
from tests.test_qt_office import busy_world
layers, sky.layers = sky.layers, lambda key: []     # без слоёв фон в обоих режимах одна и та же картинка
assert glview.usable(dev)
Panel.animate = False
dev.adaptive = False
shots = []
for mode in ("", "copy"):
    os.environ["OFFICE_GL"] = mode
    tmp = tempfile.mkdtemp()
    a = A.App(save_path=os.path.join(tmp, "s.json"), settings_path=os.path.join(tmp, "t.json"))
    a.setAttribute(Qt.WA_DontShowOnScreen)
    a.resize(1100, 700)
    a.show()
    qapp.processEvents()
    a.timer.stop()
    a.world = busy_world()
    a.world.bots[0].speech, a.world.bots[0].speech_until = "Привет", 10 ** 9
    assert (a.desk.scene is None) == (mode == "copy")
    import time
    clock, time.perf_counter = time.perf_counter, lambda: a.desk.t0 + 3.0
    a.grab()
    shots.append(a.grab().toImage().convertToFormat(QImage.Format_RGB32))
    time.perf_counter = clock
    if a.desk.scene is not None:
        assert dev.home is dev.own and dev.gl.glGetError() == 0
        sky.layers, a.desk.scene.bg_key = layers, None      # а со слоями небо едет за камерой
        for x in (0, 260):
            a.desk.cam_cx -= x
            a.desk.touch()
            a.grab()
        assert len(a.desk.scene.bg) > 2 and dev.gl.glGetError() == 0, len(a.desk.scene.bg)
        a.desk.cam_cx += 260
        sky.layers = lambda key: []
        a.resize(1000, 650)
        qapp.processEvents()
        assert a.desk.scene.size() == a.desk.size()
        a.desk.check_gpu()
        assert a.desk.scene is not None     # видеокарта жива: всё как было
        dev.alive = lambda: False
        a.desk.check_gpu()                  # видеокарта пропала: офис плоский, слоя нет
        del dev.alive
        assert a.desk.scene is None and not a.desk.can_orbit()
        a.grab()
        os.environ["OFFICE_VIEW"] = "3d"
    a.close()
    a.deleteLater()
    qapp.processEvents()
# слой на экране собрался не до конца: офис становится плоским
os.environ["OFFICE_GL"], os.environ["OFFICE_VIEW"] = "", "3d"
good, gl3d.SHRINK_FRAG = gl3d.SHRINK_FRAG, "это не шейдер"
tmp = tempfile.mkdtemp()
a = A.App(save_path=os.path.join(tmp, "s.json"), settings_path=os.path.join(tmp, "t.json"))
a.setAttribute(Qt.WA_DontShowOnScreen)
a.resize(900, 600)
a.show()
a.grab()
qapp.processEvents()
assert a.desk.scene is None and not a.desk.can_orbit()
gl3d.SHRINK_FRAG = good
a.close()
x, y = (bytes(s.constBits()) for s in shots)
far = sum(abs(p - q) > 40 for p, q in zip(x[::7], y[::7]))
assert len(x) == len(y) and far < len(x) / 7 * 0.002, (far, len(x) // 7)
print("OK")
"""


def on_gpu(test, script):
    """Выполнить script в отдельном процессе с настоящей видеокартой; без неё тест пропускается."""
    env = dict(os.environ)
    env.pop("OFFICE_VIEW", None)
    if sys.platform == "win32":
        env.pop("QT_QPA_PLATFORM", None)
    env["PYTHONIOENCODING"] = "utf-8"
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    r = subprocess.run([sys.executable, "-c", script], cwd=root, env=env, capture_output=True, encoding="utf-8",
                       timeout=180)
    if r.stdout.startswith("SKIP"):
        test.skipTest(r.stdout.strip())
    test.assertEqual(r.returncode, 0, r.stderr[-2000:])
    test.assertIn("OK", r.stdout)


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

    def simulate(self, fps, cost_ms, seconds=2.0):
        """Сколько кадров выйдет за секунду, если кадр занимает cost_ms."""
        app, now, n = self.app, 100.0, 0
        app.change_setting("fps", fps)
        app._due = 0.0
        while now < 100.0 + seconds:
            app._loop_t = now
            now += cost_ms / 1000
            wait = app._wait_ms(now)
            self.assertGreaterEqual(wait, A_REST)
            self.assertGreaterEqual(wait + 1, cost_ms * 0.25)       # ботам и мыши тоже нужно время
            now += wait / 1000
            n += 1
        return n / seconds

    def test_frame_rate_limits(self):
        self.app.timer.stop()
        for fps in (30, 60, 120):
            self.assertAlmostEqual(self.simulate(fps, 2.0), fps, delta=fps * 0.03)
        self.assertGreater(self.simulate(0, 3.5), 200)      # без ограничения
        self.assertLess(self.simulate(0, 30.0), 28)         # слабая видеокарта: не весь процессор кадрам

    def test_next_frame_waits_for_the_previous(self):
        """Пока кадр не показан, новый не начинается; на паузе показанный кадр цикл не будит."""
        app = self.app
        app.timer.stop()
        with mock.patch.object(app.desk, "request_frame", lambda: True):
            app.loop()
        self.assertGreater(app.timer.interval(), 20)
        app.desk.presented.emit()
        self.assertLess(app.timer.interval(), 20)
        app.timer.stop()
        app._drawing = True
        app.desk.presented.emit()
        self.assertFalse(app.timer.isActive())

    def test_small_scale_refreshes_from_the_corner(self):
        """Масштаб 90%: обновлениям без сцены нужна точка в углу окна, иначе при прокрутке остаются следы.
        Кадрам со сценой она мешает: перерисовались бы все окна."""
        from PySide6.QtCore import QEvent
        app, ask = self.app, QEvent(QEvent.UpdateRequest)
        app.timer.stop()
        for ratio, scene, drawing, want in ((0.9, True, False, 1), (0.9, True, True, 0), (1.0, True, False, 0),
                                            (1.25, True, False, 0), (0.9, False, False, 0)):
            app._drawing = drawing
            with mock.patch.object(app.desk, "scene", object() if scene else None), \
                    mock.patch.object(app, "devicePixelRatioF", lambda r=ratio: r), \
                    mock.patch.object(app, "update") as update:
                self.assertFalse(app.eventFilter(app, ask))
            self.assertEqual(update.call_count, want, (ratio, scene, drawing))
        app._drawing = False

    def test_chores_follow_the_clock_not_the_frames(self):
        app = self.app
        app.timer.stop()
        for fps in (60, 250):
            done = [0] * len(app._chores)
            for i, c in enumerate(app._chores):
                c[0] = 0.0
                c[2] = lambda i=i: done.__setitem__(i, done[i] + 1)
            for k in range(fps * 2):
                before = sum(done)
                app._do_chores(1000 + k / fps)
                self.assertLessEqual(sum(done) - before, 1)     # по одному за кадр: без рывков
            for n, (_, period, _fn) in zip(done, app._chores):
                self.assertLessEqual(n, 2 / period + 1)
                self.assertGreater(n, 2 / period * 0.5)


@unittest.skipUnless(HAS_QT, "нет PySide6")
class LiveRectTest(unittest.TestCase):
    def test_everything_that_moves_is_inside(self):
        on_gpu(self, LIVE)

    def test_screen_frame_matches_the_copied_one(self):
        on_gpu(self, SAME)


if __name__ == "__main__":
    unittest.main()
