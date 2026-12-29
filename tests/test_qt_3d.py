"""Офис в 3D (office_3d.py, gl3d.py). Сама видеокарта нужна только последнему тесту."""
import math
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

from office_game import config as C
from office_game.engine import Task
from tests.helpers import make_world, wait_for
from tests.test_qt_office import QApplication, busy_world

if QApplication is not None:
    from PySide6.QtCore import QEvent, QPointF, Qt
    from PySide6.QtGui import QImage, QMouseEvent, QPainter, QVector3D, QVector4D

    from office_game.qt import decor_3d as D
    from office_game.qt import gl3d as G
    from office_game.qt import models_3d as M
    from office_game.qt import moments as N
    from office_game.qt import office_3d as R
    from office_game.qt import officeview as V
    from office_game.qt.office import bot_color

RENDER = """
import sys
from PySide6.QtGui import QImage, QPainter
from PySide6.QtWidgets import QApplication
app = QApplication([])
from office_game.qt import gl3d, office_3d
try:
    r = office_3d.Office3DRenderer()
except gl3d.GLError as e:
    print("SKIP", e)
    sys.exit(0)
from tests.test_qt_office import busy_world
w = busy_world()
floors = set()
for rank in range(7):
    w.rank_index = rank
    img = QImage(620, 560, QImage.Format_ARGB32_Premultiplied)
    img.fill(0)
    p = QPainter(img)
    p.scale(0.5, 0.5)
    r.paint(p, w, 0.5, 1.0 + rank)
    p.end()
    x, y = r.cell_center(2, 7)
    c = img.pixelColor(int(x / 2), int(y / 2))
    assert c.alpha() == 255 and max(c.red(), c.green(), c.blue()) > 60, (rank, c.getRgb())
    assert img.pixelColor(3, 3).alpha() == 0          # вокруг острова прозрачно
    floors.add(c.rgb())
assert len(floors) >= 6, floors
assert not r.lost and r.dev.gl.glGetError() == 0
print("OK")
"""


class FakeDevice:
    """Вместо видеокарты: модели строятся по-настоящему, кадр пустой."""

    def __init__(self):
        self.meshes, self.frames, self.fail = {}, [], False
        self.ordered = []               # что заказано заранее

    def prepare(self, key, build):
        self.ordered.append(key)

    def mesh(self, key, build):
        if key not in self.meshes:
            self.meshes[key] = build()
        return self.meshes[key]

    def texture(self, key, paint):
        return paint()

    def render(self, w, h, *args):
        self.frames.append((w, h, args))
        if self.fail:
            return None
        img = QImage(w, h, QImage.Format_ARGB32_Premultiplied)
        img.fill(0)
        return img


@unittest.skipIf(QApplication is None, "PySide6 не установлен")
class WorkshopTest(unittest.TestCase):
    """Модели, которые строятся в фоне."""

    def setUp(self):
        self.shop = G.Workshop()
        self.addCleanup(self.shop.close)

    @staticmethod
    def box():
        return G.Mesh().box(0, 0, 0, 1, 1, 1, "#ffffff")

    def test_ready_model_is_the_same(self):
        self.shop.add("a", self.box)
        self.assertTrue(wait_for(lambda: "a" in self.shop.ready))
        self.assertEqual(self.shop.take("a"), self.box().data.tobytes())
        self.assertIsNone(self.shop.take("a"))
        self.assertTrue(wait_for(lambda: self.shop.done is None))       # работы нет — потока нет
        self.shop.add("b", self.box)
        self.assertTrue(wait_for(lambda: "b" in self.shop.ready))

    def test_waits_while_ui_is_busy_but_not_when_needed_now(self):
        steps, started = [], threading.Event()

        def step():
            steps.append(1)

        def slow():
            started.set()
            for _ in range(200):
                step()
                time.sleep(0.001)
            return self.box()
        self.shop.WAIT_S = 30
        self.shop.ui_begin()
        self.shop.add("a", slow)
        time.sleep(0.05)
        self.assertEqual(steps, [])                     # интерфейс занят: стоим
        self.shop.ui_end()
        self.assertTrue(started.wait(3))
        self.shop.ui_begin()
        t = time.perf_counter()
        self.assertTrue(self.shop.take("a"))            # модель нужна кадру: достраиваем сразу
        self.assertLess(time.perf_counter() - t, 5)
        self.assertEqual(len(steps), 200)

    def test_nothing_is_watched_after_the_work(self):
        """Забытая слежка замедлила бы всю игру до самого выхода."""
        for tracing in (False, True):               # True: как на Python старше 3.12
            calls = []
            with mock.patch.object(G, "_start_monitoring", lambda: not tracing and G._tool is not None), \
                    mock.patch.object(G.sys, "settrace", calls.append):
                self.shop.add(tracing, self.box)
                self.assertTrue(wait_for(lambda: tracing in self.shop.ready))
                self.assertTrue(wait_for(lambda: not G._builders))
            self.assertTrue(not calls or calls[-1] is None, calls)

    def test_broken_model_is_left_to_the_frame(self):
        self.shop.add("bad", lambda: 1 / 0)
        self.shop.add("good", self.box)
        self.assertTrue(wait_for(lambda: "good" in self.shop.ready))
        self.assertIsNone(self.shop.take("bad"))


@unittest.skipIf(QApplication is None, "PySide6 не установлен")
class Office3DTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.dev = FakeDevice()
        self.r = R.Office3DRenderer(self.dev)

    def paint(self, w, t=1.0, hover=None, frac=0.5):
        img = QImage(620, 560, QImage.Format_ARGB32_Premultiplied)
        img.fill(0)
        p = QPainter(img)
        p.scale(0.5, 0.5)
        with w.lock:
            self.r.paint(p, w, frac, t, hover)
        p.end()
        return img

    def test_cell_under_mouse_from_every_side(self):
        r = self.r
        for turn in (0.0, 0.55, 2.0, 3.5, 5.2):
            for pitch in (0.35, 0.8, 1.45):
                r.set_view(turn, pitch)
                for y in range(C.GRID_H):
                    for x in range(C.GRID_W):
                        self.assertEqual(r.cell_at(*r.cell_center(x, y)), (x, y))
                        self.assertEqual(r.cell_at(*r.project(x + 0.03, y + 0.97)), (x, y))
                self.assertIsNone(r.cell_at(*r.project(-0.1, 2)))
                self.assertIsNone(r.cell_at(*r.project(C.GRID_W + 0.1, 2)))

    def test_default_view_reads_like_the_map(self):
        """x растёт вправо, y — вниз: как в коде игрока."""
        a, bx, by = self.r.cell_center(5, 4), self.r.cell_center(6, 4), self.r.cell_center(5, 5)
        self.assertGreater(bx[0], a[0])
        self.assertGreater(by[1], a[1])

    def test_island_fits_into_world_at_any_turn(self):
        for i in range(24):
            for pitch in (R.PITCH_MIN, 0.8, R.PITCH_MAX):
                self.r.set_view(i * math.tau / 24, pitch)
                x0, y0, x1, y1 = self.r.room
                self.assertTrue(0 <= x0 < x1 <= R.WORLD_W and 0 <= y0 < y1 <= R.WORLD_H, (i, pitch, self.r.room))

    def test_gpu_matrix_matches_projection(self):
        """Видеокарта и подписи ставят одну и ту же точку в одно место экрана."""
        k, tx, ty, vw, vh = 0.7, 33.0, -20.0, 900.0, 640.0
        for view in ((0.55, 0.8), (3.9, 0.5)):
            self.r.set_view(*view)
            m = self.r._view_proj(k, tx, ty, vw, vh)
            for pt in ((0, 0, 0), (14, 9, 0), (3, 7, 1.2)):
                v = m.map(QVector4D(*pt, 1.0))
                x, y = self.r.project(*pt)
                self.assertAlmostEqual((v.x() / v.w() + 1) / 2 * vw, x * k + tx, places=1)
                self.assertAlmostEqual((1 - v.y() / v.w()) / 2 * vh, y * k + ty, places=1)
                self.assertLess(abs(v.z() / v.w()), 1)

    def test_scene_builds_for_every_rank(self):
        w = busy_world()
        for rank in (*range(len(C.RANKS)), 99):
            w.rank_index = rank
            self.paint(w, t=1 + rank * 0.4, hover=(0, 0))
        self.paint(make_world())
        for key, m in self.dev.meshes.items():
            self.assertTrue(m.data and len(m.data) % 30 == 0, key)
            self.assertTrue(all(map(math.isfinite, m.data)), key)
            for i in range(0, len(m.data), 10):
                self.assertAlmostEqual(math.hypot(*m.data[i + 3:i + 6]), 1.0, places=3, msg=str(key))

    def scene(self, w, t=1.0):
        self.r.dt = 1.0
        self.r._track_desks(w, t)
        return self.r._scene(w, 0.5, t, w.tick + 0.5, None)

    def test_decor_keeps_off_the_cells(self):
        """На клетках пусто при любом ранге, а спереди и справа нет ничего высокого."""
        for ti in range(len(C.RANKS)):
            d = M.island(ti).data
            for x, y, z in zip(d[0::10], d[1::10], d[2::10]):
                if 0 < x < C.GRID_W and 0 < y < C.GRID_H:
                    self.assertLess(z, 0.02, (ti, x, y))
                elif x > 0 and y > C.GRID_H or x > C.GRID_W and y > 0:
                    self.assertLess(z, 0.5, (ti, x, y))

    def test_patterns_only_on_still_models(self):
        """Узор материала привязан к месту на карте: на движущейся модели он бы «плыл»."""
        kinds = {round(v) for ti in range(len(C.RANKS)) for v in M.island(ti).data[9::10] if v < 0}
        self.assertEqual(kinds, set(range(-10, 0)))
        color = bot_color(C.BOT_COLORS[0])
        for key in (("torso", color, 1, True), ("head", color), ("arms", color), ("foot", color), ("eyes", "open"),
                    ("folder", "doc"), ("shape", "coin"), ("shape", "cup")):
            self.assertGreaterEqual(min(R._model(key).data[9::10]), 0.0, key)

    def test_shadow_map_holds_the_whole_scene(self):
        """Карта теней облегает остров, но ничего не обрезает."""
        sun = R.Office3DRenderer._sun_proj()
        for ti in range(len(C.RANKS)):
            d = M.island(ti).data
            for x, y, z in list(zip(d[0::10], d[1::10], d[2::10]))[::11]:
                if z > -0.5:
                    p = sun.map(QVector3D(x, y, z))
                    self.assertLess(max(abs(p.x()), abs(p.y()), abs(p.z())), 1.0, (ti, x, y, z))

    def test_room_covers_the_whole_island(self):
        for ti in (0, len(C.RANKS) - 1):
            d = M.island(ti).data
            pts = list(zip(d[0::10], d[1::10], d[2::10]))[::7]
            for view in ((R.TURN, R.PITCH), (2.0, R.PITCH_MIN), (4.4, 1.1), (0.0, R.PITCH_MAX)):
                self.r.set_view(*view)
                x0, y0, x1, y1 = self.r.room
                for p in pts:
                    x, y = self.r.project(*p)
                    self.assertTrue(x0 - 12 < x < x1 + 12 and y0 - 12 < y < y1 + 12, (ti, view, p))

    def test_still_things_are_built_once(self):
        """Неподвижное не пересобирается каждый кадр, а новых моделей в долгой игре не прибавляется."""
        w = busy_world()
        first = self.scene(w)[0]
        for i in range(400):
            again = self.scene(w, 2 + i * 0.05)[0]
        self.assertIs(first[0], again[0])
        bodies = [d for d in first if d.mesh is self.dev.meshes[("desk", w.rank_index, "code")]]
        self.assertTrue(bodies and all(any(d is a for a in again) for d in bodies))
        n = len(self.dev.meshes)
        for i in range(400):
            self.scene(w, 22 + i * 0.05)
        self.assertEqual(len(self.dev.meshes), n)
        self.assertLess(len(again), 125)

    def test_kept_parts_notice_changes(self):
        """Готовые части кадра обновляются: папки в лотке, места под столы, название компании."""
        w = busy_world()
        w.bots.clear()
        w.tick = 500                                    # все папки уже упали в лоток

        def count(*key):
            return sum(d.mesh is self.dev.meshes.get(key) for part in self.scene(w)[:2] for d in part)
        w.inbox[:] = [Task("doc", 0), Task("doc", 0)]
        self.assertEqual((count("folder", "doc"), count("folder", "ai")), (2, 0))
        w.inbox[0] = Task("ai", 0)                      # папок столько же, но одна другая
        self.assertEqual((count("folder", "doc"), count("folder", "ai")), (1, 1))
        w.inbox.clear()
        self.assertEqual((count("folder", "doc"), count("folder", "ai")), (0, 0))
        free = len(w.free_slots())
        self.assertEqual(count("shape", "slot"), free)
        w._place_desk("doc")
        self.assertEqual(count("shape", "slot"), free - 1)

        def sign():
            solid = self.scene(w)[0]
            i = [d.mesh for d in solid].index(self.dev.meshes["prop", "sign"])
            return solid[i + 1].tex                     # надпись идёт сразу за доской
        before = sign()
        self.assertIs(sign(), before)
        w.company = "Рога и копыта"
        self.assertIsNot(sign(), before)

    def test_desk_shows_who_works_and_who_booked(self):
        w = make_world()
        desk, glow = w.desks[0], ("shape", "glow")

        def shown(key):
            return [d for d in self.scene(w)[0] if d.mesh is self.dev.meshes.get(key)]
        lamps = len(shown(glow))
        desk.claimed_by = w.bots[0]
        self.assertEqual(len(shown(glow)), lamps + 1)
        self.assertEqual(shown(("shape", "card")), [])
        b = w.bots[0]
        b.x, b.y, b.task = desk.x, desk.y, Task(desk.kind, 0)
        w.submit(b, "work", ())
        w.step()
        bars = []
        for left in (b.cmd.total, b.cmd.total / 4):
            b.cmd.left = left
            track, fill = shown(("shape", "card"))
            bars.append(fill.model.column(0).length())
            self.assertLess(bars[-1], track.model.column(0).length())
        self.assertGreater(bars[1], bars[0])

    def test_rtx_pc_stands_at_every_desk(self):
        r = self.r
        w = make_world()
        w._place_desk("ai")

        def parts(t):
            self.paint(w, t)
            return [d.mesh for d in r._scene(w, 0.5, t, 0.5, None)[0]]
        pc = r._mesh("pc")
        usual = [r._mesh("office_pc", d.kind) for d in w.desks]
        now = parts(1.0)
        self.assertNotIn(pc, now)
        self.assertEqual([now.count(m) for m in usual], [1, 1])         # обычный ПК есть с самого начала
        w.levels["rtx5090"] = 1
        now = parts(1.0)
        self.assertEqual([now.count(pc), now.count(r._mesh("wires"))], [2, 2])
        self.assertFalse(any(m in now for m in usual))
        fans = [r._mesh("pc_fans", i) for i in range(M.PC_FANS)]
        self.assertGreater(len({id(m) for t in (1.0, 1.3, 1.6) for m in parts(t) if m in fans}), 2)     # крутятся

    def test_rtx_pc_keeps_clear_of_bots_and_desk(self):
        x0, y0, x1, y1, h = M.PC
        self.assertGreater(x0, 0.98)                    # край столешницы
        self.assertLess(h, 0.62)                        # ниже ушей
        self.assertLess(x1, 1.5 - 0.335)                # бот идёт по середине соседней клетки
        m = G.Mesh()
        M.pc(m)
        self.assertGreaterEqual(min(m.data[0::10]), x0 - 1e-6)
        self.assertLessEqual(max(m.data[0::10]), x1 + 1e-6)
        m = G.Mesh()
        M.office_pc(m, "doc")                           # вместе с проводами
        self.assertLessEqual(max(m.data[0::10]), x1 + 1e-3)
        self.assertGreaterEqual(min(m.data[1::10]), -0.5 + 0.285)       # бот проходит за столом
        self.assertGreaterEqual(min(m.data[2::10]), 0)

    def test_tyre_is_hollow(self):
        m = G.Mesh()
        M.tyre(m)
        rows = [m.data[i:i + 6] for i in range(0, len(m.data), 10)]
        rim = min(math.hypot(v[0], v[1]) for v in rows)
        inside = [v for v in rows if 0.04 < v[2] < 0.12 and v[0] * v[3] + v[1] * v[4] < -1e-3]     # смотрят внутрь
        self.assertTrue(inside)
        self.assertGreater(min(math.hypot(v[0], v[1]) for v in inside), rim + 0.08)

    def test_new_desk_springs_out_of_the_floor(self):
        w = make_world(money=10**6)
        self.scene(w, 1.0)
        w.buy("desk_doc")
        size = []
        for t in (2.0, 2.02, 2.0 + R.SPRING_S + 0.1, 5.0):
            solid = self.scene(w, t)[0]
            body = [d for d in solid if d.mesh is self.dev.meshes[("desk", w.rank_index, "doc")]][-1]
            size.append(body.model.column(0).length())
        self.assertLess(size[0], size[1])
        self.assertLess(size[1], 0.9)
        self.assertAlmostEqual(size[2], 1.0, places=3)
        self.assertAlmostEqual(size[3], 1.0, places=3)

    # --- движения ---
    THINGS = (((0.04, 0.05, 0.70, 0.95, 0.44), C.INBOX_POS), ((0.30, 0.05, 0.96, 0.95, 0.44), C.OUTBOX_POS),
              ((0.03, 0.05, 0.97, 0.60, 0.48), C.COFFEE_POS), ((0.25, 0.085, 0.75, 0.51, 1.2), C.COFFEE_POS))
    DESK = ((0.02, 0.07, 0.98, 0.675, 0.44), (0.155, 0.19, 0.905, 0.27, 1.05), (0.71, 0.73, 0.95, 0.95, 0.25),
            (0.945, 0.735, 0.985, 0.945, 0.52))

    def deepest(self, w, solid):
        """Насколько глубоко боты и их ноша зашли в мебель и насколько ноша зашла в голову."""
        names = {id(m): k for k, m in self.dev.meshes.items()}
        boxes = [(x + a, y + b, x + c, y + d, h) for (a, b, c, d, h), (x, y) in
                 (*self.THINGS, *((r, (d.x, d.y)) for d in w.desks
                                  for r in (*self.DESK, M.PC)))]
        worst, heads = (0.0, None), []
        for d in solid:
            key = names.get(id(d.mesh), ("?",))
            if key[0] == "head":
                heads.append(d.model.inverted()[0])
        for d in solid:
            key = names.get(id(d.mesh), ("?",))
            if key[0] not in ("torso", "head", "arms", "arm", "foot", "folder") and key != ("shape", "cup"):
                continue
            data = d.mesh.data
            for i in range(0, len(data), 330):
                p = d.model.map(QVector3D(*data[i:i + 3]))
                x, y, z = p.x(), p.y(), p.z()
                for a, b, c, e, h in boxes:
                    if a < x < c and b < y < e and z < h and key[0] != "folder":
                        worst = max(worst, (min(x - a, c - x, y - b, e - y, h - z), str(key)))
                if key[0] in ("folder", "arm", "arms") or key == ("shape", "cup"):
                    for m in heads:
                        q = m.map(p)
                        v = sum((abs(c) / r) ** 2.55 for c, r in zip((q.x(), q.y(), q.z() - 0.235), M._HEAD.r))
                        if v < 1:
                            worst = max(worst, ((1 - v ** (1 / 2.55)) * 0.25, "лицо " + str(key)))
        return worst

    def play(self, w, b, orders, t, look, each=4):
        """Выполнить команды бота, рисуя 60 кадров в секунду; look(кадр) зовётся для каждого each-го."""
        n = 0
        for name, *args in orders:
            c = w.submit(b, name, args)
            self.assertIsNot(c.result, False, (name, args))
            while not c.event.is_set():
                for i in range(3):
                    self.r.dt, t, n = 1 / 60, t + 1 / 60, n + 1
                    self.r._track_desks(w, t)
                    solid = self.r._scene(w, i / 3, t, w.tick + i / 3, None)[0]
                    if n % each == 0:
                        look(solid, name)
                w.step()
        return t

    def test_bots_do_not_pass_through_furniture_or_themselves(self):
        self.walk_around(make_world())

    def test_bots_do_not_pass_through_the_pc(self):
        self.walk_around(make_world(rtx5090=1))

    def walk_around(self, w):
        w.spawn_acc = -10**9
        b = w.bots[0]
        for i in range(15):
            w.inbox.append(Task("doc", -100))
        right, left, up, down = (("move", d) for d in ((1, 0), (-1, 0), (0, -1), (0, 1)))
        b.x, b.y = 0, 3
        found = []

        def look(solid, name):
            deep, what = self.deepest(w, solid)
            if deep > 0.025:                            # волосок: пальцы касаются стола
                found.append((round(deep, 3), what, name, b.x, b.y))
        self.play(w, b, [down, ("take", None), up, up, up, right, right, right, down, ("work",), right, left, up,
                         right, down, up, right, right, right, up, ("wait", 1), right, left, down], 1.0, look)
        b.x, b.y = 13, 3
        self.play(w, b, [down, ("deliver",), ("wait", 1), left, right, up], 40.0, look)
        b.x, b.y = 6, 0
        self.play(w, b, [right, ("drink",), left], 80.0, look)
        self.assertEqual(found, [])

    def test_bot_faces_what_it_uses(self):
        w = make_world()
        b = w.bots[0]
        for name, args, pos, want in (("take", (None,), C.INBOX_POS, (-1, 0)), ("work", (), (3, 2), (0, -1)),
                                      ("deliver", (), C.OUTBOX_POS, (1, 0)), ("drink", (), C.COFFEE_POS, (0, -1))):
            w.inbox[:] = [Task("doc", 0)]
            b.x, b.y = pos
            b.task = None if name in ("take", "drink") else Task("doc", 0)
            if name == "deliver":
                b.task.done = True
            self.assertIsNot(w.submit(b, name, args).result, False)
            self.scene(w)
            a = self.r._facing[b.id]
            self.assertGreater(-math.sin(a) * want[0] + math.cos(a) * want[1], 0.99, name)
            w.cancel_all()

    def test_bots_make_room_for_each_other(self):
        w = make_world()
        for _ in range(7):
            w._add_bot()
        for pos in (C.INBOX_POS, C.OUTBOX_POS, (3, 2), (6, 5)):
            for b in w.bots:
                b.x, b.y = pos
            self.r.dt = 1.0
            for t in (1.0, 2.0):
                self.r.moments.update(w, t)
                at = self.r._places(w, 0.5, t)
            spots = [v[:2] for v in at.values()]
            near = min(math.dist(p, q) for i, p in enumerate(spots) for q in spots[i + 1:])
            self.assertGreater(near, 0.55, pos)
            self.assertTrue(all(0 < x < C.GRID_W and 0 < y < C.GRID_H + 0.2 for x, y in spots))

    def keys(self, solid):
        names = {id(m): k for k, m in self.dev.meshes.items()}
        return [names.get(id(d.mesh)) for d in solid]

    def test_new_bot_falls_from_a_ship(self):
        w = make_world(money=10**6)
        ship = ("shape", "ship")
        self.assertNotIn(ship, self.keys(self.scene(w, 1.0)[0]))        # кто был с начала, просто стоит
        w.buy("hire")
        self.assertIn("ship", w.events)
        new = w.bots[-1]
        solid, _, _, heads = self.scene(w, 2.0)
        self.assertIn(ship, self.keys(solid))
        self.assertNotIn(new.id, heads)
        self.paint(w, 2.1)                              # подписей у спрятанного бота нет
        tops = [self.scene(w, 2.0 + N.RELEASE + i * 0.1)[3][new.id][2] for i in range(1, 5)]
        self.assertEqual(tops, sorted(tops, reverse=True))              # летит вниз
        self.assertGreater(tops[0], 2.5)
        self.scene(w, 2.0 + N.LAND + 0.02)
        self.assertEqual([m.kind for m in self.r.moments.live if m.who == new.id], ["land"])
        solid, _, _, heads = self.scene(w, 2.0 + N.GONE + 0.1)
        self.assertNotIn(ship, self.keys(solid))
        self.assertLess(heads[new.id][2], 1.3)

    def test_new_game_starts_with_a_ship(self):
        w = make_world()
        self.r.moments.welcome = True
        self.assertNotIn(w.bots[0].id, self.scene(w, 1.0)[3])
        self.assertIn(w.bots[0].id, self.scene(w, 1.0 + N.STAND)[3])
        self.scene(w, 1.1 + N.GONE)
        self.assertEqual(self.r.moments.arrivals, {})
        self.r.moments.on, self.r.moments.welcome = False, True
        self.assertIn(w.bots[0].id, self.scene(w, 9.0)[3])              # без анимаций бот сразу на месте

    def test_no_ship_in_another_world_after_a_break_or_without_animations(self):
        def ships():
            return self.r.moments.arrivals
        w = make_world()
        self.scene(w, 1.0)
        other = make_world()
        other._add_bot()
        self.scene(other, 1.1)
        self.assertEqual(ships(), {})
        self.scene(w, 1.2)
        self.assertEqual(ships(), {})
        w._add_bot()
        self.scene(w, 1.2 + N.GAP_S + 1)                # всё это время был открыт не офис
        self.assertEqual(ships(), {})
        self.r.moments.on = False
        w._add_bot()
        w.set_error(w.bots[0])
        self.scene(w, 5.0)
        self.assertEqual((ships(), self.r.moments.live), ({}, []))

    def test_new_effects_follow_the_world(self):
        w = make_world(money=10**6)
        self.scene(w, 1.0)
        kinds = lambda t: (self.scene(w, t), {m.kind for m in self.r.moments.live})[1]
        w.buy("contracts") if w.levels["desk_code"] else w.levels.update(motors=1)
        self.assertEqual(kinds(1.1), {"upgrade"})
        w.paint_bots({1: C.BOT_PALETTE[-1]})
        self.assertIn("paint", kinds(1.2))
        w.fast_delivered += 1
        self.assertIn("fast", kinds(1.3))
        w.rank_index = 1
        self.assertIn("firework", kinds(1.4))
        for i in range(1, 25):
            left = kinds(1.4 + i * 0.2)
        self.assertEqual(left, set())                       # всё погасло
        self.r.moments.on = False
        w.rank_index = 2
        self.assertEqual(kinds(6.3), set())
        self.assertNotIn(("shape", "wing"), self.keys(self.scene(w, 6.4)[0]))

    def test_work_tiredness_and_ranks_have_their_own_haze(self):
        w = make_world()
        b = w.bots[0]
        places = {b.id: (3.5, 3.0)}
        what = lambda: {q[0] for t in (1.0, 1.3) for q in N.around(w, places, t)}
        self.assertEqual(what(), set())                     # просто стоит
        b.energy = 0
        self.assertEqual(what(), {"drop"})
        b.error = True
        self.assertEqual(what(), {"puff"})
        b.error, b.energy, b.task = False, 50, Task("doc", 0)
        b.x, b.y = 3, 2
        w.submit(b, "work", ())
        self.assertEqual(what(), {"star", "chip"})
        self.assertEqual([{q[0] for q in N.ambient(r, 2.0)} for r in (0, 4, 6)], [{"wing"}, {"drop"}, {"star"}])

    def test_effects_appear_and_go_away(self):
        w = make_world()
        b = w.bots[0]
        b.x, b.y = C.INBOX_POS
        w.inbox.append(Task("doc", 0))
        self.scene(w, 1.0)
        w.submit(b, "take", (None,))
        self.scene(w, 1.1)
        self.assertEqual([m.kind for m in self.r.moments.live], ["aim"])
        for _ in range(C.TAKE_TICKS):
            w.step()
        self.assertIn(("shape", "star"), self.keys(self.scene(w, 1.2)[0] + self.scene(w, 1.35)[0]))
        self.assertIn("take", [m.kind for m in self.r.moments.live])
        w.set_error(b)
        self.scene(w, 1.4)
        self.assertIn("error", [m.kind for m in self.r.moments.live])
        self.scene(w, 3.5)
        self.assertEqual(self.r.moments.live, [])

    def test_face_shows_mood(self):
        w = make_world()
        b = w.bots[0]

        def mood():
            return [k[1] for d in self.scene(w)[0] for k,
                    m in self.dev.meshes.items() if m is d.mesh and k[0] == "eyes"]
        self.assertEqual(mood(), ["open"])
        b.task = Task("doc", 0)
        b.task.done = True
        self.assertEqual(mood(), ["happy"])
        b.energy = 0
        self.assertEqual(mood(), ["tired"])
        b.error = True
        self.assertEqual(mood(), ["error"])

    def test_new_bots_and_next_rank_are_ordered_in_advance(self):
        self.paint(make_world())
        ordered = set(self.dev.ordered)
        before = set(self.dev.meshes)
        w = busy_world()
        for rank in (0, 1):
            w.rank_index = rank
            for t in range(6):
                self.paint(w, t=2 + t * 0.7, hover=(1, 1))
        self.assertEqual(set(self.dev.meshes) - before - ordered, set())
        self.dev.ordered.clear()
        self.paint(w, t=9)
        self.assertEqual(self.dev.ordered, [])          # один раз на ранг

    def test_bot_turns_smoothly_the_short_way(self):
        w = make_world()
        b = w.bots[0]
        self.r.dt = 1 / 60
        self.r._facing[b.id] = math.radians(170)
        self.r._turn_to(b, (0, -1))
        self.assertGreater(self.r._facing[b.id], math.radians(170))
        self.assertLess(self.r._facing[b.id], math.radians(180))
        self.r.dt = 1.0
        self.r._turn_to(b, (1, 0))
        self.assertAlmostEqual(math.sin(self.r._facing[b.id]), -1, places=3)

    # --- расстановка, виды и щелчки ---
    @staticmethod
    def rearranged():
        """Всё переставлено: по углам, по краям и посреди офиса."""
        w = make_world(money=10**9)
        w._add_bot()
        w._place_desk("ai")
        w._place_desk("code")
        w.inboxes[:] = [(0, 0), (13, 8), (6, 4)]
        w.outbox_pos, w.coffee_pos = (0, 8), (5, 6)
        for d, p in zip(w.desks, ((13, 0), (8, 4), (8, 5))):
            d.x, d.y = p
        w.decor[:] = [{"key": v["key"], "x": 1 + i, "y": 2} for i, v in enumerate(C.DECOR)]
        return w

    def test_bots_stand_beside_things_in_any_cell(self):
        """Предмет в любой клетке, даже в углу: бот рядом с ним, на острове и смотрит на него."""
        w = make_world()
        b, r = w.bots[0], self.r
        for what in ("inbox", "outbox", "coffee"):
            for x in (0, 1, 6, 12, 13):
                for y in (0, 1, 4, 7, 8):
                    if w.thing_at(x, y) not in (None, (what, 0)):
                        continue
                    self.assertTrue(w.move_thing(what, 0, x, y)[0])
                    b.x, b.y = x, y
                    r.dt = 1.0
                    r.moments.update(w, 1.0)
                    px, py = r._places(w, 0.5, 1.0)[b.id][:2]
                    self.assertTrue(0 < px < C.GRID_W and 0 < py < C.GRID_H + 0.2, (what, x, y))
                    self.assertGreater(min(r._gap(px, py, q)[0] for q in r._rects), 0.3, (what, x, y))
                    fx, fy = r._stand(x, y)[2]
                    ahead = r._gap(px + fx * 0.4, py + fy * 0.4, r._solid_rects(what, x, y)[0])[0]
                    self.assertLess(ahead, 0.05, (what, x, y))

    def test_bots_walk_around_moved_things(self):
        """По переставленному офису бот проходит, нигде не залезая в мебель."""
        w = self.rearranged()
        r, b = self.r, w.bots[0]
        w.bots[:] = [b]
        r._arrange(w)
        for x in range(C.GRID_W):
            for y in range(C.GRID_H):
                for to in ((x + 1, y), (x, y + 1)):
                    if to[0] >= C.GRID_W or to[1] >= C.GRID_H:
                        continue
                    pts, tight = r._path((x, y), to)
                    for i in range(21):
                        p = r._along(pts, i / 20)
                        gap = min(r._gap(*p, q)[0] for q in r._rects)
                        self.assertGreater(gap, 0.04 if tight else 0.3, ((x, y), to, pts))

    def test_moved_desk_is_not_a_new_one(self):
        w = make_world()
        self.scene(w, 1.0)
        self.assertTrue(w.move_thing("desk", 0, 9, 7)[0])
        body = self.scene(w, 1.02)[0]
        mesh = self.dev.meshes["desk", 0, w.desks[0].kind]
        at = [d.model for d in body if d.mesh is mesh]
        self.assertEqual([round(m.column(0).length(), 3) for m in at], [1.0])
        self.assertAlmostEqual(at[0].column(3).x(), 9, places=3)
        self.assertEqual(self.r.moments.live, [])

    def test_trays_share_the_papers(self):
        w = self.rearranged()
        w.levels["tray"] = 5
        w.inbox[:] = [Task("doc", -99) for _ in range(w.inbox_capacity)]
        at = [d.model.column(3) for d in self.scene(w)[0] if d.mesh is self.dev.meshes.get(("folder", "doc"))]
        self.assertEqual(len(at), w.inbox_capacity)
        self.assertEqual({(int(v.x()), int(v.y())) for v in at}, set(w.inboxes))
        w.inboxes[:] = w.inboxes[:1]                    # и в одном лотке стопка не до потолка
        at = [d.model.column(3) for d in self.scene(w)[0] if d.mesh is self.dev.meshes.get(("folder", "doc"))]
        self.assertEqual(len(at), w.inbox_capacity)
        self.assertLess(max(v.z() for v in at), 0.85)

    def test_looks_change_models(self):
        w = make_world()
        for group, find in (("desk", "desk"), ("pc", "office_pc"), ("bot", "hat")):
            seen = set()
            for v in C.LOOKS:
                if v["group"] == group:
                    w.looks[group] = v["key"]
                    seen.add(tuple(k for k in self.keys(self.scene(w)[0]) if k and k[0] == find))
            w.looks.clear()
            self.assertEqual(len(seen), sum(v["group"] == group for v in C.LOOKS), group)
        for v in C.LOOKS:                               # и модели разные на самом деле
            if v["group"] == "bot" and v["price"]:
                self.assertGreater(len(R._model(("hat", v["key"])).data), 3000)

    def test_every_thing_answers_a_click(self):
        w = self.rearranged()
        w.inbox[:] = [Task("doc", -99)]

        def picture(t):
            solid, clear, lights, _ = self.scene(w, t)
            return [d.raw() + str(id(d.mesh)).encode() for d in (*solid, *clear)], len(lights)
        w.bots.clear()
        self.r.moments.on = False                       # больше ничего не движется, кроме монеты и пара
        for what, i in (("desk", 0), ("inbox", 0), ("outbox", 0), ("coffee", 0), ("shop", 0), ("sign", 0),
                        *(("decor", i) for i in range(len(C.DECOR)))):
            before = picture(50.2)
            self.r.poke(what, i, 50.0)
            self.assertNotEqual(picture(50.2), before, (what, i))
            self.r._pokes.clear()
            self.assertEqual(picture(50.2), before, (what, i))

    def test_shop_and_sign_are_found_under_the_mouse(self):
        r = self.r
        for turn, pitch in ((R.TURN, R.PITCH), (2.5, 0.5), (4.0, 1.2)):
            r.set_view(turn, pitch)
            for name, (x, y), h in (("shop", D.SHOP_AT, 0.5), ("sign", D.SIGN_AT, 0.3)):
                self.assertEqual(r.landmark_at(*r.project(x, y, h)), name)
            self.assertIsNone(r.landmark_at(*r.project(7, 4)))
            self.assertIsNone(r.landmark_at(5, 5))

    def test_ghost_shows_where_the_thing_goes(self):
        w = self.rearranged()
        mesh = lambda: self.dev.meshes["prop", "arcade"]
        i = [d["key"] for d in w.decor].index("arcade")
        self.scene(w, 1.0)
        for ok in (True, False):
            self.r.ghost = ("decor", i, 10, 7, ok)
            solid, clear, _, _ = self.scene(w, 1.1)
            up, = [d for d in solid if d.mesh is mesh()]
            old, = [d for d in clear if d.mesh is mesh()]
            self.assertEqual(int(up.model.column(3).x()), 10)
            self.assertGreater(up.model.column(3).z(), 0.1)
            self.assertLess(old.tint.w(), 0.5)
            self.assertEqual(up.tint.y() > up.tint.x(), ok)
        for what in ("desk", "inbox", "outbox", "coffee"):
            self.r.ghost = (what, 0, 10, 7, True)
            self.scene(w, 1.2)
        self.r.ghost = ("decor", 99, 10, 7, True)       # предмета уже нет
        self.scene(w, 1.3)
        self.r.ghost = None
        n = len(self.scene(w, 1.4)[1])
        self.r.preview_grid = True
        self.assertEqual(len(self.scene(w, 1.4)[1]), n + C.GRID_W * C.GRID_H)

    def test_butterflies_do_not_fly_through_things(self):
        """Воздух вдоль их дороги разбит на кубики: там, где есть предмет, бабочки не бывает."""
        size = 0.1
        for ti in range(4):
            full = set()

            def fill(data, model=None):
                for i in range(0, len(data), 30):
                    pts = [QVector3D(*data[i + q:i + q + 3]) for q in (0, 10, 20)]
                    if model is not None:
                        pts = [model.map(p) for p in pts]
                    if max(p.z() for p in pts) < 0.3 or all(0.1 < p.y() < C.GRID_H - 0.1 for p in pts):
                        continue
                    a, b, c = pts
                    n = int(max((b - a).length(), (c - a).length(), (c - b).length()) / 0.07) + 1
                    for u in range(n + 1):
                        for v in range(n + 1 - u):
                            p = a + (b - a) * (u / n) + (c - a) * (v / n)
                            full.add((math.floor(p.x() / size), math.floor(p.y() / size), math.floor(p.z() / size)))
            fill(M.island(ti).data)
            w = make_world()
            w.rank_index = ti
            w.bots.clear()
            for t in range(6):                          # флаги и вода в разных фазах, киоск и вывеска
                for d, key in zip(*(lambda s: (s, self.keys(s)))(self.scene(w, 1 + t * 0.21)[0])):
                    if key and (key[0] in ("flag", "fountain", "brook") or key in (("prop", "kiosk"), ("prop", "sign"))):
                        fill(d.mesh.data, d.model)
            lift, r = self.r._under_wings(ti, {}), 0.15
            for i in range(2500):
                for what, x, y, z, *_ in N.ambient(ti, i * 0.2, lift):
                    self.assertLess(z + 0.17, N.HAZE[4])
                    for dx in (-r, 0, r):
                        for dy in (-r, 0, r):
                            for dz in (-r, 0, r):
                                cube = tuple(math.floor(v / size) for v in (x + dx, y + dy, z + dz))
                                self.assertFalse(cube in full, (ti, i, x, y, z))

    def test_flags_and_water_move_only_with_animations(self):
        w = make_world()
        w.rank_index = 3
        self.scene(w, 1.0)

        def frames():
            return {k for i in range(12) for k in self.keys(self.scene(w, 1 + i * 0.09)[0])
                    if k and k[0] in ("flag", "fountain", "brook")}
        kinds = {what: sum(k[0] == what for k in frames()) for what in ("flag", "fountain", "brook")}
        self.assertGreater(min(kinds.values()), 5, kinds)
        self.r.moments.on = False
        self.assertEqual(len(frames()), 4)              # два флага, фонтан и ручей замерли

    def test_sign_shows_the_company_name(self):
        w = make_world()
        self.assertTrue(w.rename_company("Рога и копыта"))
        asked = []
        with mock.patch.object(self.dev, "texture", lambda key, paint: asked.append(key) or paint()):
            self.scene(w)
        self.assertIn(("sign", "Рога и копыта"), asked)
        img = self.r._sign_picture("Щ" * C.COMPANY_MAX, D.SIGN_TEXT[2] / D.SIGN_TEXT[3], "#24304d")
        edge = {img.pixel(x, y) for x in (3, img.width() - 4) for y in range(img.height())}
        self.assertEqual(len(edge), 1)                  # длинное имя не обрезано

    # --- в окне игры ---
    def make_app(self, path):
        from office_game.qt import app as A
        A.setup_qapp([])
        a = A.App(save_path=path)
        a.resize(1200, 800)
        a.show()
        QApplication.processEvents()
        self.addCleanup(a.deleteLater)
        self.addCleanup(a.close)
        return a

    def in_game(self):
        for ctx in (mock.patch.dict(os.environ, {"OFFICE_VIEW": "3d"}),
                    mock.patch.object(G, "device", lambda: self.dev)):
            ctx.__enter__()
            self.addCleanup(ctx.__exit__, None, None, None)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        return os.path.join(tmp.name, "save.json")

    @staticmethod
    def mouse(desk, kind, x, y, button, buttons):
        QApplication.sendEvent(desk, QMouseEvent(kind, QPointF(x, y), desk.mapToGlobal(QPointF(x, y)), button, buttons,
                                                 Qt.NoModifier))

    def test_right_button_rotates_and_view_is_saved(self):
        path = self.in_game()
        a = self.make_app(path)
        d = a.desk
        self.assertIsInstance(d.renderer, R.Office3DRenderer)
        self.mouse(d, QEvent.MouseButtonPress, 700, 400, Qt.RightButton, Qt.RightButton)
        self.mouse(d, QEvent.MouseMove, 800, 430, Qt.NoButton, Qt.RightButton)
        self.mouse(d, QEvent.MouseButtonRelease, 800, 430, Qt.RightButton, Qt.NoButton)
        self.assertAlmostEqual(d.renderer.turn, R.TURN - 100 * V.ORBIT_SPEED)
        self.assertAlmostEqual(d.renderer.pitch, R.PITCH + 30 * V.ORBIT_SPEED)
        self.assertEqual(d.room, d.renderer.room)
        a.save()
        b = self.make_app(path)
        self.assertAlmostEqual(b.desk.renderer.turn, d.renderer.turn, places=3)
        self.assertAlmostEqual(b.desk.renderer.pitch, d.renderer.pitch, places=3)
        b.desk.fit_view()
        self.assertAlmostEqual(b.desk.renderer.turn, R.TURN)

    def test_flat_camera_from_old_save_is_ignored(self):
        d = self.make_app(self.in_game()).desk
        before = d.camera_data()
        d.load_camera({"zoom": 3.0, "cx": 10.0, "cy": 10.0, "fit": False})
        self.assertEqual(d.camera_data(), before)
        d.load_camera(dict(before, turn="?", pitch=None))
        self.assertEqual(d.camera_data(), before)

    def test_lost_gpu_switches_to_flat_office(self):
        a = self.make_app(self.in_game())
        self.dev.fail = True
        a.desk.repaint()
        QApplication.processEvents()
        self.assertNotIsInstance(a.desk.renderer, R.Office3DRenderer)
        a.desk.repaint()

    def test_no_gpu_means_flat_office(self):
        def broken():
            raise G.GLError("нет")
        with mock.patch.dict(os.environ, {"OFFICE_VIEW": "3d"}), mock.patch.object(G, "device", broken), \
                mock.patch("sys.stderr"):
            self.assertNotIsInstance(V.make_renderer()[0], R.Office3DRenderer)

    @unittest.skipUnless(sys.platform == "win32", "видеокарта без окна проверяется только на Windows")
    def test_real_gpu_draws_every_rank(self):
        env = {**os.environ, "QT_QPA_PLATFORM": "windows", "PYTHONIOENCODING": "utf-8"}
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        r = subprocess.run([sys.executable, "-c", RENDER], cwd=root, env=env, capture_output=True, text=True,
                           encoding="utf-8", timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        if r.stdout.startswith("SKIP"):
            self.skipTest(r.stdout.strip())
        self.assertIn("OK", r.stdout)


if __name__ == "__main__":
    unittest.main()
