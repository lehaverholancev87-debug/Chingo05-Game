import json
import unittest

from office_game import config as C
from office_game.engine import Task, World

from tests.helpers import do, make_world, walk


class WorldBasicsTest(unittest.TestCase):
    def test_new_world(self):
        w = World(None)
        self.assertEqual(len(w.bots), 1)
        self.assertEqual([d.kind for d in w.desks], ["doc"])
        self.assertEqual(w.money, C.START_MONEY)
        self.assertEqual(len(w.inbox), 2)
        self.assertEqual(w.rank_index, 0)

    def test_tasks_spawn_and_cap(self):
        w = make_world()
        for _ in range(int(C.BASE_SPAWN_INTERVAL * 3) + 1):
            w.step()
        self.assertEqual(len(w.inbox), 3)
        for _ in range(C.BASE_SPAWN_INTERVAL * (C.INBOX_CAPACITY + 5)):
            w.step()
        self.assertEqual(len(w.inbox), C.INBOX_CAPACITY)

    def test_only_unlocked_kinds_spawn(self):
        w = make_world()
        for _ in range(C.BASE_SPAWN_INTERVAL * 10):
            w.step()
        self.assertEqual({t.kind for t in w.inbox}, {"doc"})

    def test_marketing_speeds_up_spawn(self):
        a, b = make_world(), make_world(marketing=4)
        self.assertLess(b.spawn_interval, a.spawn_interval)


class BotActionsTest(unittest.TestCase):
    def setUp(self):
        self.w = make_world()
        self.bot = self.w.bots[0]

    def test_full_cycle_pays_fast_bonus(self):
        w, bot = self.w, self.bot
        w.inbox.append(Task("doc", w.tick))
        walk(w, bot, *C.INBOX_POS)
        self.assertTrue(do(w, bot, "take", None))
        self.assertEqual(bot.task.kind, "doc")
        walk(w, bot, w.desks[0].x, w.desks[0].y)
        self.assertTrue(do(w, bot, "work"))
        self.assertTrue(bot.task.done)
        walk(w, bot, *C.OUTBOX_POS)
        amount = do(w, bot, "deliver")
        expected = round(C.TASK_TYPES["doc"]["reward"] * C.FAST_BONUS)
        self.assertEqual(amount, expected)
        self.assertEqual(w.money, expected)
        self.assertEqual(w.delivered, 1)
        self.assertEqual(w.fast_delivered, 1)
        self.assertIsNone(bot.task)
        self.assertEqual(len(w.floaters), 1)

    def test_late_delivery_pays_less(self):
        w, bot = self.w, self.bot
        task = Task("doc", 0)
        task.done = True
        bot.task = task
        w.tick = C.deadline("doc") * 3
        bot.x, bot.y = C.OUTBOX_POS
        amount = do(w, bot, "deliver")
        self.assertEqual(amount, round(C.TASK_TYPES["doc"]["reward"] * C.SLOW_MIN))

    def test_wall_blocks_movement(self):
        w, bot = self.w, self.bot
        bot.x, bot.y = 0, 0
        self.assertFalse(do(w, bot, "move", (-1, 0)))
        self.assertFalse(do(w, bot, "move", (0, -1)))
        self.assertEqual((bot.x, bot.y), (0, 0))
        self.assertTrue(do(w, bot, "move", (1, 0)))
        self.assertEqual((bot.x, bot.y), (1, 0))

    def test_actions_in_wrong_place_fail(self):
        w, bot = self.w, self.bot
        w.inbox.append(Task("doc", 0))
        bot.x, bot.y = 5, 5
        self.assertFalse(do(w, bot, "take", None))
        self.assertFalse(do(w, bot, "work"))
        self.assertFalse(do(w, bot, "deliver"))
        self.assertFalse(do(w, bot, "drink"))
        self.assertEqual(len(w.inbox), 1)

    def test_take_specific_kind(self):
        w, bot = self.w, self.bot
        w.inbox.extend([Task("doc", 0), Task("code", 0)])
        bot.x, bot.y = C.INBOX_POS
        self.assertFalse(do(w, bot, "take", "design"))
        self.assertTrue(do(w, bot, "take", "code"))
        self.assertEqual(bot.task.kind, "code")
        self.assertEqual([t.kind for t in w.inbox], ["doc"])
        self.assertFalse(do(w, bot, "take", None))   # руки заняты

    def test_wrong_desk_kind(self):
        w, bot = self.w, self.bot
        bot.task = Task("code", 0)
        bot.x, bot.y = w.desks[0].x, w.desks[0].y
        self.assertFalse(do(w, bot, "work"))
        self.assertFalse(bot.task.done)
        self.assertIn("Код", bot.speech)

    def test_undone_task_cannot_be_delivered(self):
        w, bot = self.w, self.bot
        bot.task = Task("doc", 0)
        bot.x, bot.y = C.OUTBOX_POS
        self.assertFalse(do(w, bot, "deliver"))
        self.assertIsNotNone(bot.task)
        self.assertEqual(w.money, 0)

    def test_busy_desk(self):
        w = self.w
        w.money = 10_000
        _, _, b2 = w.buy("hire")
        b1 = self.bot
        desk = w.desks[0]
        for b in (b1, b2):
            b.task = Task("doc", 0)
            b.x, b.y = desk.x, desk.y
        c1 = w.submit(b1, "work", ())
        self.assertFalse(do(w, b2, "work"))
        self.assertFalse(c1.event.is_set())
        while not c1.event.is_set():
            w.step()
        self.assertTrue(do(w, b2, "work"))

    def test_energy_and_coffee(self):
        w, bot = self.w, self.bot
        bot.x, bot.y = 5, 5
        start = bot.energy
        do(w, bot, "move", (1, 0))
        self.assertEqual(bot.energy, start - C.ENERGY_MOVE)
        bot.energy = 0
        cmd = w.submit(bot, "move", ((-1, 0),))
        self.assertGreater(cmd.total, C.MOVE_TICKS)
        while not cmd.event.is_set():
            w.step()
        bot.x, bot.y = C.COFFEE_POS
        self.assertTrue(do(w, bot, "drink"))
        self.assertEqual(bot.energy, w.max_energy / 4)      # одной чашки мало: нужны while или if
        for _ in range(4):
            do(w, bot, "drink")
        self.assertEqual(bot.energy, w.max_energy)          # больше запаса не выпить

    def test_bot_colors_are_saved(self):
        w = make_world(hire=1)
        w._add_bot()
        w.paint_bots({2: C.BOT_PALETTE[-1]})
        self.assertEqual([b.color for b in w.bots], [C.BOT_COLORS[0], C.BOT_PALETTE[-1]])
        save = json.loads(json.dumps(w.to_save()))
        self.assertEqual(World(save).bots[1].color, C.BOT_PALETTE[-1])
        for bad in (None, [1], {"x": "#ffffff", "1": "red", "2": ["#ffffff"]}):       # испорченное сохранение
            self.assertEqual(World({**save, "bot_colors": bad}).bots[1].color, C.BOT_COLORS[1])
        w.paint_bots({})
        self.assertEqual(w.bots[1].color, C.BOT_COLORS[1])

    def test_upgrades_change_speed(self):
        w = make_world(motors=5, cpu=4)
        bot = w.bots[0]
        bot.x, bot.y = 5, 5
        cmd = w.submit(bot, "move", ((1, 0),))
        self.assertLess(cmd.total, C.MOVE_TICKS)

    def test_wait(self):
        w, bot = self.w, self.bot
        cmd = w.submit(bot, "wait", (1.0,))
        self.assertEqual(cmd.total, C.TICKS_PER_SEC)


class ShopTest(unittest.TestCase):
    def test_not_enough_money(self):
        w = make_world(money=0)
        ok, msg, bot = w.buy("hire")
        self.assertFalse(ok)
        self.assertIsNone(bot)
        self.assertEqual(len(w.bots), 1)

    def test_hire(self):
        w = make_world(money=1000)
        ok, _, bot = w.buy("hire")
        self.assertTrue(ok)
        self.assertIs(w.bots[-1], bot)
        self.assertEqual(bot.id, 2)
        self.assertEqual(w.money, 1000 - C.upgrade_cost("hire", 0))

    def test_desk_unlocks_kind(self):
        w = make_world(money=10_000)
        self.assertEqual(w.unlocked_kinds(), ["doc"])
        w.buy("desk_doc")                  # стол «Код» открывается после второго стола «Документы»
        w.buy("desk_code")
        self.assertEqual(w.unlocked_kinds(), ["doc", "code"])
        self.assertEqual((w.desks[-1].x, w.desks[-1].y), C.DESK_SLOTS[2])

    def test_max_level(self):
        w = make_world(money=10**9, hire=1, motors=1)
        for _ in range(C.UPGRADE_BY_KEY["gps"]["max"]):
            self.assertTrue(w.buy("gps")[0])
        ok, msg, _ = w.buy("gps")
        self.assertFalse(ok)

    def test_desk_slots_limit(self):
        w = make_world(money=10**12)
        w.buy("cpu")
        for key in ("desk_doc", "desk_code", "desk_design", "desk_ai"):
            while w.buy(key)[0]:
                pass
        self.assertLessEqual(len(w.desks), len(C.DESK_SLOTS))
        self.assertEqual(len({(d.x, d.y) for d in w.desks}), len(w.desks))

    def test_rtx_pc_speeds_up_desks_once(self):
        w = make_world(money=C.upgrade_cost("rtx5090", 0), desk_ai=1, cpu=2, battery=1)
        before = w.work_mult
        self.assertTrue(w.buy("rtx5090")[0])
        self.assertEqual(w.money, 0)
        self.assertAlmostEqual(w.work_mult, before * 1.5)
        w.money = 10**9
        self.assertFalse(w.buy("rtx5090")[0])
        self.assertEqual(World(w.to_save()).work_mult, w.work_mult)
        old = w.to_save()
        del old["levels"]["rtx5090"]                    # сохранение, сделанное до появления ПК
        self.assertAlmostEqual(World(old).work_mult, before)

    def test_battery_refills(self):
        w = make_world(money=1000, hire=1)
        w.bots[0].energy = 3
        w.buy("battery")
        self.assertEqual(w.bots[0].energy, w.max_energy)
        self.assertGreater(w.max_energy, C.ENERGY_MAX)


class RankTest(unittest.TestCase):
    def test_rank_up_increases_income(self):
        w = make_world()
        base = w.income_mult
        w.total_earned = C.RANKS[1][0] - 1
        bot = w.bots[0]
        t = Task("doc", w.tick)
        t.done = True
        bot.task = t
        bot.x, bot.y = C.OUTBOX_POS
        do(w, bot, "deliver")
        self.assertEqual(w.rank_index, 1)
        self.assertIsNotNone(w.banner)
        self.assertAlmostEqual(w.income_mult, base * (1 + C.RANK_BONUS))

    def test_final_rank(self):
        self.assertEqual(World._rank_for(C.RANKS[-1][0]), len(C.RANKS) - 1)
        self.assertEqual(World._rank_for(10**12), len(C.RANKS) - 1)


class SaveLoadTest(unittest.TestCase):
    def test_roundtrip(self):
        w = make_world(money=100_000)
        for k in ("hire", "hire", "desk_doc", "desk_code", "motors", "gps", "contracts"):
            w.buy(k)
        w.total_earned = 6000
        data = w.to_save()
        w2 = World(data)
        self.assertEqual(w2.levels, w.levels)
        self.assertEqual([d.kind for d in w2.desks], [d.kind for d in w.desks])
        self.assertEqual(len(w2.bots), 3)
        self.assertEqual(w2.money, w.money)
        self.assertEqual(w2.rank_index, 2)

    def test_broken_save_is_ignored_gracefully(self):
        w = World({"levels": {"unknown": 5}, "desk_order": ["nonsense"]})
        self.assertEqual([d.kind for d in w.desks], ["doc"])


class CancelTest(unittest.TestCase):
    def test_cancel_returns_task_and_frees_desk(self):
        w = make_world(money=1000)
        w.buy("hire")
        b1, b2 = w.bots
        w.inbox.append(Task("doc", 0))
        b1.x, b1.y = C.INBOX_POS
        take = w.submit(b1, "take", (None,))
        b2.task = Task("doc", 0)
        b2.x, b2.y = w.desks[0].x, w.desks[0].y
        work = w.submit(b2, "work", ())
        self.assertEqual(len(w.inbox), 0)
        self.assertIs(w.desks[0].user, b2)
        w.cancel_all()
        self.assertTrue(take.event.is_set() and work.event.is_set())
        self.assertEqual(len(w.inbox), 1)
        self.assertIsNone(w.desks[0].user)
        self.assertIsNone(b1.cmd)
        self.assertIsNone(b1.task)


class FindDeskTest(unittest.TestCase):
    def test_claims_are_exclusive(self):
        w = make_world(money=10**6)
        w.buy("hire")
        w.buy("desk_doc")
        b1, b2 = w.bots
        p1 = w.find_desk(b1, "doc")
        p2 = w.find_desk(b2, "doc")
        self.assertIsNotNone(p1)
        self.assertIsNotNone(p2)
        self.assertNotEqual(p1, p2)
        w.buy("hire")
        self.assertIsNone(w.find_desk(w.bots[2], "doc"))
        self.assertIsNone(w.find_desk(b1, "code"))


class NoInfiniteMoneyTest(unittest.TestCase):
    def test_old_save_flag_is_ignored(self):
        """Режим бесконечных денег убран: флаг из старого сохранения не делает покупки бесплатными."""
        save = make_world(money=0).to_save()
        save["infinite_money"] = True
        w = World(save)
        self.assertFalse(hasattr(w, "infinite_money"))
        self.assertFalse(w.buy("hire")[0])
        self.assertNotIn("infinite_money", w.to_save())


if __name__ == "__main__":
    unittest.main()
