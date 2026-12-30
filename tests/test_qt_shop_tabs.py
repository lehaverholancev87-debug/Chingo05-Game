"""Вкладки магазина, расстановка мебели, фон и название компании в Qt-интерфейсе."""

import json
import os
import sys
import tempfile
import time
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32" and os.environ.get("QT_QPA_PLATFORM") == "offscreen":
    os.environ.setdefault("QT_QPA_FONTDIR", "C:/Windows/Fonts")

try:
    from PySide6.QtCore import QEvent, QPointF, Qt
    from PySide6.QtGui import QImage, QMouseEvent, QPainter
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication
    HAS_QT = True
except ImportError:
    HAS_QT = False

from office_game import config as C
from office_game import lessons


def pump(ms=0):
    end = time.perf_counter() + ms / 1000
    while True:
        QApplication.processEvents()
        if time.perf_counter() >= end:
            break
        time.sleep(0.005)


@unittest.skipUnless(HAS_QT, "нет PySide6")
class ShopTabsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from office_game.qt import app as A
        from office_game.qt.panel import Panel
        cls.A = A
        cls.qapp = A.setup_qapp([])
        Panel.animate = False

    def setUp(self):
        on = mock.patch.object(C, "DECOR_ON", True)     # вкладка «Декор» пока выключена, но должна работать
        on.start()
        self.addCleanup(on.stop)
        self.tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.tmp.name, "save.json")
        self.open()
        lessons.unlock_all(self.app.world)
        self.app.world.money = 1e7

    def open(self):
        self.app = self.A.App(save_path=self.path)
        self.app.ask = lambda *a, **k: True
        self.app.resize(1400, 900)
        self.app.show()
        pump(50)
        self.app.close_all()
        self.app.desk.fit_view()
        self.said = []
        self.app.sounds.play = self.said.append

    def close(self):
        self.app.shutdown()
        self.app.close()
        self.app.deleteLater()
        pump()

    def tearDown(self):
        self.close()
        self.tmp.cleanup()

    # --- помощники ---
    def tabs(self):
        return self.app.panels["shop"].tabs

    def point(self, x, y):
        d = self.app.desk
        rx, ry = d.renderer.cell_center(x, y)
        for sx in range(0, d.width(), 4):               # обратное преобразование есть только у самого окна
            wx, _ = d.screen_to_world(sx, 0)
            if wx >= rx:
                break
        for sy in range(0, d.height(), 4):
            _, wy = d.screen_to_world(sx, sy)
            if wy >= ry:
                break
        return QPointF(sx, sy)

    def mouse(self, kind, pt, button=Qt.LeftButton):
        down = Qt.NoButton if kind == QEvent.MouseButtonRelease else Qt.LeftButton
        if kind == QEvent.MouseMove:
            button = Qt.NoButton
        d = self.app.desk
        e = QMouseEvent(kind, pt, d.mapToGlobal(pt), button, down, Qt.NoModifier)
        {QEvent.MouseButtonPress: d.mousePressEvent, QEvent.MouseMove: d.mouseMoveEvent,
         QEvent.MouseButtonRelease: d.mouseReleaseEvent}[kind](e)

    def click(self, x, y):
        pt = self.point(x, y)
        self.mouse(QEvent.MouseButtonPress, pt)
        self.mouse(QEvent.MouseButtonRelease, pt)

    def drag(self, a, b):
        a, b = self.point(*a), self.point(*b)
        self.mouse(QEvent.MouseButtonPress, a)
        self.mouse(QEvent.MouseMove, (a + b) / 2)
        self.mouse(QEvent.MouseMove, b)
        self.mouse(QEvent.MouseButtonRelease, b)

    def free_cell(self):
        w = self.app.world
        busy = set(w.free_slots())
        return next((x, y) for y in range(3, C.GRID_H - 1) for x in range(2, C.GRID_W - 1)
                    if (x, y) not in busy and w.thing_at(x, y) is None and w.can_place("coffee", 0, x, y) is None)

    # --- вкладки ---
    def test_every_card_is_drawn(self):
        self.app.panels["shop"].show()
        for name, goods in (("looks", C.LOOKS), ("decor", C.DECOR)):
            self.tabs().show(name)
            pump(30)
            page = self.tabs().pages[name]
            self.assertEqual({v["key"] for v in goods}, set(page.pos))
            self.assertFalse(page.grab().isNull())
            for x, y, w, h in page.pos.values():
                self.assertLessEqual(x + w, page.width())
                self.assertLessEqual(y + h, page.height())

    def test_no_decor_tab_while_it_is_off(self):
        self.close()
        with mock.patch.object(C, "DECOR_ON", False):
            self.open()
        self.assertEqual(["upgrades", "looks"], list(self.tabs().pages))
        self.app.panels["shop"].show()
        self.tabs().show("looks")
        self.assertEqual(2, self.tabs().stack.count())
        self.assertIs(self.tabs().stack.currentWidget().canvas, self.tabs().pages["looks"])

    def test_pictures_differ(self):
        from office_game.qt import wares
        from PySide6.QtCore import QRectF
        seen = set()
        for v in list(C.LOOKS) + list(C.DECOR):
            img = QImage(100, 80, QImage.Format_ARGB32_Premultiplied)
            img.fill(0)
            p = QPainter(img)
            wares.picture(p, v["key"], QRectF(0, 0, 100, 80))
            p.end()
            seen.add(bytes(img.constBits()))
        self.assertEqual(len(C.LOOKS) + len(C.DECOR), len(seen))

    def test_every_hat_has_a_picture_in_every_colour(self):
        """Снимки делает design/looks/make.py: новой шапке или новому цвету нужны свои."""
        from office_game.qt import wares
        from office_game.qt.office import bot_color
        files = {wares.bot_file(v["key"], bot_color(c)) for v in C.LOOKS if v["group"] == "bot" for c in C.BOT_PALETTE}
        self.assertEqual(sum(v["group"] == "bot" for v in C.LOOKS) * len(C.BOT_PALETTE), len(files))
        for f in files:
            self.assertFalse(QImage(f).isNull(), f)

    def test_every_sky_has_a_picture(self):
        """Фоны и офис для карточек делает design/looks/make_sky.py."""
        from office_game.qt import sky
        for name in [v["key"] + ".jpg" for v in C.LOOKS if v["group"] == "sky"] + ["office.png"]:
            self.assertFalse(QImage(os.path.join(sky.DIR, name)).isNull(), name)

    def test_sky_layers_always_cover_the_window(self):
        """Как ни двигай камеру, край слоя не показывается."""
        from itertools import product
        from office_game.qt import sky
        for v in C.LOOKS:
            if v["group"] == "sky":
                found = sky.layers(v["key"])
                self.assertGreater(len(found), 2, v["key"])
                self.assertEqual(0, found[0][0])
        for w, h in ((1600, 900), (1000, 1000), (2560, 1080), (800, 1400)):
            for *view, near in product((-1, 1), (-1, 1), (-1, 1), (-1, 1), (0, 1)):
                for depth, t in product((0, 0.2, 0.6, 1), (None, 0, 3, 11, 47)):
                    x, y, lw, lh = sky.shift(depth, w, h, (*view, near), t)
                    self.assertLessEqual(max(x, y), 0)
                    self.assertGreaterEqual(x + lw, w)
                    self.assertGreaterEqual(y + lh, h)

    def test_office_view_moves_the_sky(self):
        d = self.app.desk
        d.fit_view()
        before = d.sky_view()
        d.cam_cx -= 300 / d.cam_z
        d.clamp_camera()
        self.assertGreater(d.sky_view()[0], before[0])
        self.assertTrue(all(-1 <= v <= 1 for v in d.sky_view()))

    def test_buy_a_look_then_switch_for_free(self):
        w, page = self.app.world, self.tabs().pages["looks"]
        self.app.panels["shop"].show()
        self.tabs().show("looks")
        self.assertTrue(page.act("bot_cap"))
        self.assertEqual("bot_cap", w.looks["bot"])
        self.assertEqual("on", page.acts["bot_cap"][0].look)
        self.assertFalse(page.act("bot_cap"))
        left = w.money
        self.assertTrue(page.act("bot_plain"))
        self.assertTrue(page.act("bot_cap"))
        self.assertEqual(left, w.money)

    def test_refused_without_money(self):
        self.app.world.money = 0
        self.app.panels["shop"].show()
        for name, key in (("looks", "bot_crown"), ("decor", "statue")):
            self.tabs().show(name)
            self.said.clear()
            self.assertFalse(self.tabs().pages[name].act(key))
            self.assertEqual(["deny"], self.said)
        self.assertFalse(self.app.world.has_look("bot_crown"))
        self.assertEqual([], self.app.world.decor)

    def test_keyboard_buys_a_look(self):
        self.app.panels["shop"].show()
        self.tabs().show("looks")
        page = self.tabs().pages["looks"]
        for key in (Qt.Key_Right, Qt.Key_Right, Qt.Key_Return):
            QTest.keyClick(page, key)
        self.assertEqual(C.LOOKS[1]["key"], self.app.world.looks["bot"])

    def test_dot_is_only_about_upgrades(self):
        w = self.app.world
        self.assertTrue(self.app.can_buy_something())
        for u in C.UPGRADES:
            w.levels[u["key"]] = u["max"]
        self.assertFalse(self.app.can_buy_something())      # денег полно, но остались только вид и декор

    def test_bought_decor_goes_to_the_hand(self):
        a = self.app
        a.panels["shop"].show()
        self.tabs().show("decor")
        self.tabs().pages["decor"].act("flower")
        self.assertTrue(a.desk.arranging)
        self.assertEqual(("decor", 0), a.desk.held)
        self.assertFalse(a.panels["shop"].visible)
        cell = self.free_cell()
        self.click(*cell)
        self.assertEqual(cell, (a.world.decor[0]["x"], a.world.decor[0]["y"]))
        self.assertIsNone(a.desk.held)

    def test_decor_to_storage_and_back(self):
        a = self.app
        a.buy_decor("gnome")
        a.desk.store_held()
        self.assertIsNone(a.world.decor[0]["x"])
        self.tabs().show("decor")
        page = self.tabs().pages["decor"]
        page.refresh()
        self.assertEqual(["place", "buy"], [x.name for x in page.acts["gnome"]])
        page.act("gnome", 0)
        self.assertEqual(("decor", 0), a.desk.held)
        self.assertEqual(1, len(a.world.decor))

    # --- расстановка ---
    def test_drag_moves_a_desk(self):
        a, w = self.app, self.app.world
        a.desk.start_arranging()
        start, goal = (w.desks[0].x, w.desks[0].y), self.free_cell()
        self.drag(start, goal)
        self.assertEqual(goal, (w.desks[0].x, w.desks[0].y))
        self.assertTrue(a.desk.arranging)
        a.desk.reset_places()
        self.assertEqual(start, (w.desks[0].x, w.desks[0].y))

    def test_click_and_click_moves_the_inbox(self):
        a, w = self.app, self.app.world
        a.desk.start_arranging()
        goal = self.free_cell()
        self.click(*w.inboxes[0])
        self.assertEqual(("inbox", 0), a.desk.held)
        self.click(*goal)
        self.assertEqual(goal, w.inbox_pos)

    def test_forbidden_cell_keeps_the_thing(self):
        a, w = self.app, self.app.world
        a.desk.start_arranging()
        start = w.coffee_pos
        self.click(*start)
        self.click(*w.outbox_pos)
        self.assertEqual(start, w.coffee_pos)
        self.assertEqual("deny", self.said[-1])
        self.assertFalse(a.desk.renderer.ghost[4])
        self.drag(start, w.outbox_pos)
        self.assertEqual(start, w.coffee_pos)

    def test_escape_lets_go_then_leaves(self):
        a = self.app
        a.setFocus()
        QTest.keyClick(a, Qt.Key_R)
        self.assertTrue(a.desk.arranging)
        self.assertTrue(a.desk.renderer.preview_grid)
        self.click(*a.world.coffee_pos)
        self.assertIsNotNone(a.desk.held)
        QTest.keyClick(a, Qt.Key_Escape)
        self.assertIsNone(a.desk.held)
        self.assertTrue(a.desk.arranging)
        QTest.keyClick(a, Qt.Key_Escape)
        self.assertFalse(a.desk.arranging)
        self.assertFalse(a.desk.renderer.preview_grid)

    def test_not_in_a_trial(self):
        a = self.app
        a.start_trial(self.A.trials.TRIALS[0]["id"])
        self.assertFalse(a.desk.start_arranging())
        a.buy_look("sky_space")                         # покупка идёт в свой офис
        self.assertEqual("sky_space", a.home.looks["sky"])
        a.buy_decor("cactus")
        self.assertEqual(1, len(a.home.decor))
        self.assertFalse(a.desk.arranging)
        self.assertEqual([], a.world.decor)
        a.leave_trial()
        self.assertTrue(a.desk.start_arranging())

    # --- щелчки ---
    def test_clicks_poke_things(self):
        a, w = self.app, self.app.world
        with mock.patch.object(a.desk, "poke") as poke:
            self.click(w.desks[0].x, w.desks[0].y)
            self.click(*w.inboxes[0])
            self.click(*w.coffee_pos)
            self.click(*w.outbox_pos)
        self.assertEqual(["desk", "inbox", "coffee", "outbox"], [c.args[0] for c in poke.call_args_list])
        self.assertTrue(a.panels["career"].visible)

    def test_landmarks(self):
        a = self.app
        with mock.patch.object(a.desk, "target", lambda *p: ("shop", None)):
            a.desk.click(5, 5)
        self.assertTrue(a.panels["shop"].visible)
        a.ask_name = lambda *args: "Рога и копыта"
        with mock.patch.object(a.desk, "target", lambda *p: ("sign", None)):
            a.desk.click(5, 5)
        self.assertEqual("Рога и копыта", a.world.company_name)

    # --- название и фон ---
    def test_company_name(self):
        a = self.app
        a.ask_name = lambda *args: "<b>Рога</b>"
        a.ask_company()
        self.assertEqual("<b>Рога</b>", a.topbar.lbl_company.text())
        self.assertEqual("<b>Рога</b>", a.career.lbl_company.text())
        a.ask_name = lambda *args: None
        a.ask_company()
        self.assertEqual("<b>Рога</b>", a.world.company)
        a.save()
        self.close()
        self.open()
        a = self.app
        a.refresh_top()
        self.assertEqual("<b>Рога</b>", a.topbar.lbl_company.text())
        a.ask_name = lambda *args: "  "
        a.ask_company()
        self.assertEqual(a.world.company_name, a.topbar.lbl_company.text())
        self.assertEqual("", a.world.company)

    def test_every_sky_changes_the_background(self):
        a, seen = self.app, set()
        for v in C.LOOKS:
            if v["group"] == "sky":
                a.buy_look(v["key"])
                seen.add(bytes(a.desk.background().toImage().constBits()))
        self.assertEqual(6, len(seen))
        pix = a.desk.background()
        self.assertEqual(pix.cacheKey(), a.desk.background().cacheKey())     # готовый фон не рисуется заново

    def test_drop_goes_where_the_mouse_is_released(self):
        """Важно, где отпустили кнопку, а не где мышь заметили перед этим: здесь она мелькнула вне офиса."""
        w, goal = self.app.world, self.free_cell()
        self.app.desk.start_arranging()
        self.mouse(QEvent.MouseButtonPress, self.point(*w.coffee_pos))
        self.mouse(QEvent.MouseMove, self.point(*goal))
        self.mouse(QEvent.MouseMove, QPointF(2, 2))
        self.mouse(QEvent.MouseButtonRelease, self.point(*goal))
        self.assertEqual(goal, w.coffee_pos)

    def test_places_survive_reopening(self):
        w = self.app.world
        goal = self.free_cell()
        self.app.desk.start_arranging()
        self.click(*w.coffee_pos)
        self.click(*goal)
        self.app.save()
        with open(self.path, encoding="utf-8") as f:
            self.assertIn("places", json.load(f))
        self.close()
        self.open()
        self.assertEqual(goal, self.app.world.coffee_pos)


if __name__ == "__main__":
    unittest.main()
