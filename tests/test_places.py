"""Расстановка, лотки «Входящих», внешний вид, декор и название компании."""

import unittest
from unittest import mock

from office_game import config as C
from office_game.engine import World


def rich(**save):
    return World({"money": 10 ** 7, "levels": {"loops": 1}, **save})


class PlacesTest(unittest.TestCase):
    def test_moved_things_survive_saving(self):
        w = rich()
        for what, cell in (("desk", (6, 6)), ("inbox", (2, 1)), ("outbox", (12, 8)), ("coffee", (0, 0))):
            self.assertEqual(w.move_thing(what, 0, *cell), (True, ""))
        w2 = World(w.to_save())
        self.assertEqual(sorted(w2.things()), sorted(w.things()))

    def test_cannot_place_on_taken_cell_or_outside(self):
        w = rich()
        for cell in (C.INBOX_POS, (-1, 0), (C.GRID_W, 0)):
            self.assertFalse(w.move_thing("desk", 0, *cell)[0])
        self.assertTrue(w.move_thing("desk", 0, w.desks[0].x, w.desks[0].y)[0])

    def test_busy_desk_stays(self):
        w = rich()
        w.desks[0].user = w.bots[0]
        self.assertFalse(w.move_thing("desk", 0, 6, 6)[0])
        self.assertFalse(w.default_places())

    def test_broken_places_are_ignored(self):
        good = rich().to_save()["places"]
        for bad in (5, {}, {**good, "outbox": good["coffee"]}, {**good, "desks": []}, {**good, "coffee": [99, 0]},
                    {**good, "coffee": ["a", None]}, {**good, "inboxes": 3}, {**good, "coffee": [1.5, 0]}):
            w = rich(places=bad)
            self.assertEqual((w.inbox_pos, w.outbox_pos, w.coffee_pos), (C.INBOX_POS, C.OUTBOX_POS, C.COFFEE_POS))

    def test_new_desk_avoids_what_player_put_there(self):
        w = rich()
        w.move_thing("coffee", 0, *C.DESK_SLOTS[1])
        w.levels["loops"] = 1
        self.assertTrue(w.buy("desk_doc")[0])
        cells = [t[2:] for t in w.things()]
        self.assertEqual(len(cells), len(set(cells)))

    def test_default_places(self):
        w = rich()
        w.buy_decor("ball")
        w.move_thing("coffee", 0, 5, 5)
        w.move_thing("decor", 0, *C.COFFEE_POS)
        self.assertTrue(w.default_places())
        self.assertEqual(w.coffee_pos, C.COFFEE_POS)
        self.assertIsNone(w.decor[0]["x"])

    def test_more_inboxes_share_tasks(self):
        w = rich(levels={k: 1 for k in ("loops", "contracts", "marketing", "tray")})
        self.assertEqual(w.inbox_capacity, C.INBOX_CAPACITY + C.TRAY_STEP)
        self.assertTrue(w.buy("inbox")[0])
        self.assertEqual(w.inbox_capacity, C.INBOX_CAPACITY + 2 * C.TRAY_STEP)
        b = w.bots[0]
        b.x, b.y = w.inboxes[1]
        c = w.submit(b, "take", (None,))
        while not c.event.is_set():
            w.step()
        self.assertTrue(c.result)
        self.assertEqual(World(w.to_save()).inboxes, w.inboxes)


class StyleTest(unittest.TestCase):
    def test_look_is_bought_once(self):
        w = rich()
        w.money = 1000
        self.assertTrue(w.buy_look("bot_cap")[0])
        self.assertEqual(w.money, 700)
        w.buy_look("bot_plain")
        w.buy_look("bot_cap")
        self.assertEqual((w.money, w.looks["bot"]), (700, "bot_cap"))
        self.assertFalse(w.buy_look("bot_crown")[0])
        w2 = World(w.to_save())
        self.assertEqual((w2.looks, w2.owned), (w.looks, w.owned))

    def test_unpaid_look_from_save_is_ignored(self):
        self.assertEqual(rich(looks={"bot": "bot_crown", "x": 1, "sky": []}, owned=[1, {}]).looks, C.PLAIN)

    def test_removed_looks_are_refunded_once(self):
        """Виды столов и компьютеров больше не продаются: деньги за них возвращаются, остальное куплено, как было."""
        save = {**rich().to_save(), "money": 100, "owned": ["desk_walnut", "pc_gold", "bot_cap"],
                "looks": {"desk": "desk_walnut", "pc": "pc_gold", "bot": "bot_cap", "sky": "sky_night"}}
        w = World(save)
        self.assertEqual((w.money, w.owned, w.looks), (100 + 400 + 25_000, {"bot_cap"}, {"bot": "bot_cap", "sky": "sky_night"}))
        self.assertEqual(World(w.to_save()).money, w.money)

    def test_decor(self):
        w = rich()
        ok, _, i = w.buy_decor("flower")
        self.assertTrue(ok)
        self.assertEqual(w.thing_at(w.decor[i]["x"], w.decor[i]["y"]), ("decor", i))
        w.store_decor(i)
        self.assertEqual(World(w.to_save()).decor, w.decor)
        self.assertTrue(w.move_thing("decor", i, 6, 4)[0])
        self.assertEqual(rich(decor=[{"key": "nope"}, 3, {"key": []}]).decor, [])
        for _ in range(C.DECOR_MAX):
            w.buy_decor("flower")
        self.assertEqual(len(w.decor), C.DECOR_MAX)

    def test_decor_from_a_save_waits_in_storage_while_it_is_off(self):
        saved = [{"key": "flower", "x": 6, "y": 4}]
        with mock.patch.object(C, "DECOR_ON", True):
            self.assertEqual(rich(decor=saved).decor, saved)
        with mock.patch.object(C, "DECOR_ON", False):
            w = rich(decor=saved)
        self.assertIsNone(w.thing_at(6, 4))
        self.assertEqual(w.to_save()["decor"], [{"key": "flower", "x": None, "y": None}])

    def test_company(self):
        w = rich()
        self.assertEqual(w.company_name, "Бот-Офис")
        self.assertEqual(w.rename_company("  Рога \n и  копыта  "), "Рога и копыта")
        self.assertEqual(World(w.to_save()).company, "Рога и копыта")
        self.assertEqual(len(w.rename_company("я" * 99)), C.COMPANY_MAX)
        self.assertEqual(w.rename_company("  "), "Бот-Офис")


if __name__ == "__main__":
    unittest.main()
