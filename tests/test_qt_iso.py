"""Прототип изометрического офиса (office_iso.py)."""
import os
import unittest
from unittest import mock

from office_game import config as C
from tests.helpers import make_world
from tests.test_qt_office import QApplication, busy_world

if QApplication is not None:
    from PySide6.QtGui import QImage, QPainter

    from office_game.qt import moments as N
    from office_game.qt import office as O
    from office_game.qt import office_iso as I
    from office_game.qt.officeview import make_renderer


@unittest.skipIf(QApplication is None, "PySide6 не установлен")
class IsoOfficeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def paint(self, r, w, t=1.0, hover=None):
        img = QImage(int(r.WORLD_W), int(r.WORLD_H), QImage.Format_ARGB32_Premultiplied)
        img.fill(0)
        p = QPainter(img)
        with w.lock:
            r.paint(p, w, 0.5, t, hover)
        p.end()
        return img

    def test_every_theme_renders(self):
        w = busy_world()
        r = I.IsoOfficeRenderer()
        x, y = r.cell_center(1, 7)
        floors = set()
        for rank in range(len(C.RANKS)):
            w.rank_index = rank
            floors.add(self.paint(r, w, t=rank * 0.7, hover=(3, 3)).pixel(int(x) + 8, int(y)))
        self.assertGreaterEqual(len(floors), 6)

    def test_rtx_pc_appears_at_the_desk(self):
        from office_game.qt.office import OfficeRenderer
        for make in (I.IsoOfficeRenderer, OfficeRenderer):
            w, r = make_world(), make()
            w.bots.clear()
            before = self.paint(r, w)
            w.levels["rtx5090"] = 1
            self.assertNotEqual(self.paint(r, w), before)

    def test_empty_world_and_rank_above_themes(self):
        w = make_world()
        w.rank_index = 99
        self.paint(I.IsoOfficeRenderer(), w)

    def test_cell_at_round_trip(self):
        r = I.IsoOfficeRenderer()
        for y in range(C.GRID_H):
            for x in range(C.GRID_W):
                self.assertEqual(r.cell_at(*r.cell_center(x, y)), (x, y))
                self.assertEqual(r.cell_at(*I.iso(x + 0.03, y + 0.97)), (x, y))
        self.assertIsNone(r.cell_at(*I.iso(-0.1, 2)))
        self.assertIsNone(r.cell_at(*I.iso(C.GRID_W + 0.1, 2)))

    def test_whole_room_fits_into_world(self):
        r = I.IsoOfficeRenderer()
        for gx in (-I.WALL_T, C.GRID_W):
            for gy in (-I.WALL_T, C.GRID_H):
                for z in (-I.SLAB, I.WALL_H if min(gx, gy) < 0 else 0):
                    x, y = I.iso(gx, gy, z)
                    self.assertTrue(0 <= x <= r.WORLD_W and 0 <= y <= r.WORLD_H, (gx, gy, z))

    def test_only_new_desks_spring(self):
        w = make_world(money=10**6)
        r = I.IsoOfficeRenderer()
        self.paint(r, w, t=1.0)
        self.assertEqual(set(r._desk_born.values()), {None})
        w.buy("desk_doc")
        d = w.desks[-1]
        self.paint(r, w, t=2.0)
        self.assertEqual(r._desk_born[(d.x, d.y)], 2.0)
        self.paint(r, w, t=2.0 + I.SPRING_S * 1.1)
        self.assertIsNone(r._desk_born[(d.x, d.y)])

    def test_bots_stand_beside_moved_furniture(self):
        w = make_world()
        w.move_thing("coffee", 0, 8, 4)
        cells = {(x, y): what for what, _, x, y in w.things()}
        self.assertEqual(I.IsoOfficeRenderer._stand(w.bots[0], 8, 4, None, cells), (8.5, 4.92))
        self.assertEqual(I.IsoOfficeRenderer._stand(w.bots[0], *C.COFFEE_POS, None, cells),
                         (C.COFFEE_POS[0] + 0.5, C.COFFEE_POS[1] + 0.5))

    def test_new_bot_falls_from_a_ship(self):
        """И в изометрии, и в плоском офисе: прилетел корабль, потом падает сам бот, потом снова всё как обычно."""
        for r in (I.IsoOfficeRenderer(), O.OfficeRenderer()):
            w = make_world(money=10**6)
            self.paint(r, w, t=1.0)
            self.assertEqual(r.moments.arrivals, {})
            w.buy("hire")
            body = "_iso_bot" if isinstance(r, I.IsoOfficeRenderer) else "_bot"
            for t, bots, flies in ((2.0, 1, True), (2.0 + N.RELEASE + 0.1, 2, True), (2.0 + N.GONE + 0.1, 2, False)):
                with mock.patch.object(r, body, wraps=getattr(r, body)) as drawn, \
                        mock.patch.object(r, "_ship", wraps=r._ship) as ship:
                    self.paint(r, w, t=t)
                self.assertEqual((drawn.call_count, ship.called), (bots, flies), (body, t))

    def test_effects_are_painted(self):
        for r in (I.IsoOfficeRenderer(), O.OfficeRenderer()):
            w = make_world()
            self.paint(r, w, t=1.0)
            for kind in N.LIFE:
                r.moments.add(kind, 5, 5, 1.05, w.bots[0].id)
            busy = self.paint(r, w, t=1.3)
            r.moments.live.clear()
            self.assertNotEqual(busy, self.paint(r, w, t=1.3))

    def test_switch_by_environment(self):
        with mock.patch.dict(os.environ, {"OFFICE_VIEW": "iso"}):
            self.assertIsInstance(make_renderer()[0], I.IsoOfficeRenderer)
        with mock.patch.dict(os.environ):
            os.environ.pop("OFFICE_VIEW", None)
            self.assertNotIsInstance(make_renderer()[0], I.IsoOfficeRenderer)


if __name__ == "__main__":
    unittest.main()
