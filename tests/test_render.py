import unittest

from office_game import config as C
from office_game import render as R
from office_game.engine import Task

from tests.helpers import make_world


class RenderTest(unittest.TestCase):
    def busy_world(self):
        w = make_world(money=10**7)
        for k in ["hire"] * 4 + ["desk_doc", "desk_code", "cpu", "desk_design", "desk_ai"]:
            w.buy(k)
        for kind in C.TASK_ORDER * 3:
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
        w.submit(b[2], "move", ((1, 0),))
        w.floaters.append({"x": 13, "y": 4, "text": "+$10 БЫСТРО!", "color": "#ffd84d", "born": 0})
        w.banner = ("Новый ранг!", 100)
        w.step()
        return w

    def test_every_theme_renders(self):
        self.assertEqual(len(R.THEMES), len(C.RANKS))
        w = self.busy_world()
        r = R.Renderer()
        for rank in range(len(C.RANKS)):
            w.rank_index = rank
            img = r.render(w, 0.5, hover=(3, 3))
            self.assertEqual(img.size, (R.WIDTH, R.HEIGHT))
            self.assertEqual(img.mode, "RGB")

    def test_background_is_cached(self):
        w = make_world()
        r = R.Renderer()
        r.render(w, 0)
        bg = r._bg
        r.render(w, 0.3)
        self.assertIs(r._bg, bg)
        w.money = 10**6
        w.buy("desk_doc")
        r.render(w, 0)
        self.assertIsNot(r._bg, bg)

    def test_things_stand_where_the_world_says(self):
        w = self.busy_world()
        w.levels["marketing"] = w.levels["tray"] = 1
        w.buy("inbox")
        w.bots.clear()
        for v in C.DECOR:
            self.assertTrue(w.buy_decor(v["key"])[0])
        r = R.Renderer()
        for n, (what, i) in enumerate((("inbox", 0), ("inbox", 1), ("outbox", 0), ("coffee", 0), ("decor", 8))):
            cell = (R.cx(8), R.cy(7), R.cx(9), R.cy(8))
            before = r.render(w, 0).crop(cell)
            self.assertEqual(w.move_thing(what, i, 8, 7), (True, ""))
            self.assertNotEqual(r.render(w, 0).crop(cell).tobytes(), before.tobytes(), (what, i))
            self.assertTrue(w.move_thing(what, i, 4 + n, 4)[0], what)

    def test_company_name_and_long_name(self):
        w = self.busy_world()
        r = R.Renderer()
        for rank in (3, 6):                 # широкий простенок и узкий, где только значок
            w.rank_index = rank
            w.rename_company("")
            r.render(w, 0)
            bg = r._bg
            w.rename_company("Ш" * C.COMPANY_MAX)
            r.render(w, 0)
            self.assertIsNot(r._bg, bg)

    def test_cell_at(self):
        self.assertEqual(R.cell_at(R.cx(0) + 1, R.cy(0) + 1), (0, 0))
        self.assertEqual(R.cell_at(R.cx(13) + 5, R.cy(8) + 5), (13, 8))
        self.assertIsNone(R.cell_at(2, 2))
        self.assertIsNone(R.cell_at(R.cx(14) + 1, R.cy(0) + 1))

    def test_color_helpers(self):
        self.assertEqual(R.rgb("#fff"), (255, 255, 255, 255))
        self.assertEqual(R.mix("#000000", "#ffffff", 0.5), "#7f7f7f")


if __name__ == "__main__":
    unittest.main()
