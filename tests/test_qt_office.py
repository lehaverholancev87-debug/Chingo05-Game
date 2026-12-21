import os
import time
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", os.path.join(os.environ.get("WINDIR", "C:\\Windows"), "Fonts"))

try:
    from PySide6.QtGui import QColor, QImage, QPainter
    from PySide6.QtWidgets import QApplication
except ImportError:          # Qt не установлен: Tkinter-версия всё равно работает
    QApplication = None

from office_game import config as C
from office_game.engine import Task

from tests.helpers import make_world

if QApplication is not None:
    from office_game.qt import office as O
    from office_game.qt import theme as T


def busy_world():
    w = make_world(money=10**9)
    for k in ["hire"] * 7 + ["desk_doc", "desk_code", "cpu", "desk_design", "desk_ai"]:
        w.buy(k)
    for kind in C.TASK_ORDER * 4:
        w.inbox.append(Task(kind, 0))
    b = w.bots
    b[0].task = Task("code", 0)
    b[1].task = Task("ai", 0)
    b[1].task.done = True
    b[2].energy = 0
    b[3].error = True
    b[0].speech, b[0].speech_until = "Привет!", 10**6
    d = w.desks[1]
    b[4].x, b[4].y = d.x, d.y
    b[4].task = Task(d.kind, 0)
    w.submit(b[4], "work", ())
    w.submit(b[5], "move", ((1, 0),))
    w.floaters.append({"x": 13, "y": 4, "text": "+$10 БЫСТРО!", "color": "#ffd84d", "born": 0})
    w.banner = ("Новый ранг!", 100)
    w.step()
    return w


@unittest.skipIf(QApplication is None, "PySide6 не установлен")
class QtOfficeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def paint(self, r, w, zoom=1.0, hover=None, t=1.0, frac=0.5, size=None):
        W, H = size or (int(r.WORLD_W * zoom) + 2, int(r.WORLD_H * zoom) + 2)
        img = QImage(W, H, QImage.Format_ARGB32_Premultiplied)
        img.fill(QColor(T.CANVAS))
        p = QPainter(img)
        p.scale(zoom, zoom)
        with w.lock:
            r.paint(p, w, frac, t, hover)
        p.end()
        return img

    def test_every_theme_renders(self):
        self.assertEqual(len(O.THEMES), len(C.RANKS))
        w = busy_world()
        r = O.OfficeRenderer()
        corners = set()
        for rank in range(len(C.RANKS)):
            w.rank_index = rank
            img = self.paint(r, w, hover=(3, 3), t=rank * 0.7)
            self.assertFalse(img.isNull())
            # пол каждой темы свой
            corners.add(img.pixel(O.cx(1) + 20, O.cy(7) + 20))
        self.assertGreaterEqual(len(corners), 6)

    def test_rank_above_themes_and_empty_world(self):
        w = make_world()
        w.rank_index = 99
        self.paint(O.OfficeRenderer(), w)

    def test_cell_at_round_trip(self):
        r = O.OfficeRenderer()
        for y in range(C.GRID_H):
            for x in range(C.GRID_W):
                px, py = r.cell_center(x, y)
                self.assertEqual(r.cell_at(px, py), (x, y))
                self.assertEqual(r.cell_at(O.cx(x) + 0.5, O.cy(y) + 0.5), (x, y))
        self.assertIsNone(r.cell_at(2, 2))
        self.assertIsNone(r.cell_at(O.cx(C.GRID_W) + 1, O.cy(0) + 1))
        self.assertIsNone(r.cell_at(O.cx(0) + 1, O.cy(C.GRID_H) + 1))
        self.assertLessEqual(O.cx(C.GRID_W), r.WORLD_W)
        self.assertLessEqual(O.cy(C.GRID_H), r.WORLD_H)

    def test_hover_draws(self):
        w = make_world()
        r = O.OfficeRenderer()
        a = self.paint(r, w)
        b = self.paint(r, w, hover=(6, 6))
        x, y = O.cx(6) + 3, O.cy(6) + O.CELL // 2
        self.assertNotEqual(a.pixel(x, y), b.pixel(x, y))

    def test_static_layer_cached_and_rebuilt(self):
        w = make_world(money=10**6)
        r = O.OfficeRenderer()
        self.paint(r, w)
        layer = r._static
        self.paint(r, w, t=2.0)
        self.assertIs(r._static, layer)
        w.buy("desk_doc")              # пустых мест стало меньше
        self.paint(r, w)
        self.assertIsNot(r._static, layer)
        layer = r._static
        self.paint(r, w, zoom=2.0)     # сильный зум: перерисовка в новом разрешении
        self.assertIsNot(r._static, layer)
        self.assertAlmostEqual(r._rs, 2.0, places=3)

    def test_bot_position_interpolates(self):
        w = make_world()
        b = w.bots[0]
        w.submit(b, "move", ((1, 0),))
        w.step()
        x0, _, d, _ = O.OfficeRenderer._bot_pos(b, 0.0)
        x1, _, _, _ = O.OfficeRenderer._bot_pos(b, 0.9)
        self.assertEqual(d, (1, 0))
        self.assertGreater(x1, x0)

    def test_frame_time(self):
        w = busy_world()
        r = O.OfficeRenderer()
        self.paint(r, w, zoom=1.66, size=(1920, 1080))     # прогрев кешей
        times = []
        for i in range(10):
            t0 = time.perf_counter()
            self.paint(r, w, zoom=1.66, size=(1920, 1080), t=1 + i / 30, frac=i / 10, hover=(i, 4))
            times.append(time.perf_counter() - t0)
        times.sort()
        # с запасом для медленных машин и CI; на обычной машине кадр ~5 мс
        self.assertLess(times[len(times) // 2], 0.05)


if __name__ == "__main__":
    unittest.main()
