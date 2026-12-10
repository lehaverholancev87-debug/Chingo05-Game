import unittest

from office_game import config as C


class ConfigTest(unittest.TestCase):
    def test_positions_inside_office(self):
        points = [C.INBOX_POS, C.OUTBOX_POS, C.COFFEE_POS, *C.DESK_SLOTS, *C.BOT_START]
        for x, y in points:
            self.assertTrue(0 <= x < C.GRID_W and 0 <= y < C.GRID_H, (x, y))

    def test_objects_do_not_overlap(self):
        specials = {C.INBOX_POS, C.OUTBOX_POS, C.COFFEE_POS}
        self.assertEqual(len(specials), 3)
        self.assertEqual(len(set(C.DESK_SLOTS)), len(C.DESK_SLOTS))
        self.assertFalse(specials & set(C.DESK_SLOTS))

    def test_all_desks_fit_into_slots(self):
        total = 1 + sum(u["max"] for u in C.UPGRADES if u["key"].startswith("desk_"))
        self.assertLessEqual(total, len(C.DESK_SLOTS))

    def test_every_task_type_has_desk_upgrade(self):
        for kind in C.TASK_TYPES:
            self.assertIn(f"desk_{kind}", C.UPGRADE_BY_KEY)
        self.assertEqual(set(C.TASK_ORDER), set(C.TASK_TYPES))

    def test_bot_starts_cover_max_bots(self):
        self.assertGreaterEqual(len(C.BOT_START), 1 + C.UPGRADE_BY_KEY["hire"]["max"])
        self.assertEqual(len(set(C.BOT_START)), len(C.BOT_START))

    def test_costs_grow(self):
        for u in C.UPGRADES:
            costs = [C.upgrade_cost(u["key"], lvl) for lvl in range(u["max"])]
            self.assertTrue(all(c > 0 for c in costs))
            self.assertEqual(costs, sorted(costs), u["key"])

    def test_ranks_ascending(self):
        needs = [n for n, _ in C.RANKS]
        self.assertEqual(needs[0], 0)
        self.assertEqual(needs, sorted(set(needs)))

    def test_more_expensive_tasks_pay_more(self):
        rewards = [C.TASK_TYPES[k]["reward"] for k in C.TASK_ORDER]
        self.assertEqual(rewards, sorted(rewards))


if __name__ == "__main__":
    unittest.main()
