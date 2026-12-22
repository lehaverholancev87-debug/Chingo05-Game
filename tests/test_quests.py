import unittest

from office_game import config as C
from office_game import quests as Q
from office_game.engine import Task, World

from tests.helpers import do, make_world, walk


def deliver(world, bot, kind="doc", late=False):
    """Положить боту готовую задачу и сдать её."""
    created = world.tick - (C.deadline(kind) * 2 if late else 0)
    t = Task(kind, created)
    t.done = True
    bot.task = t
    walk(world, bot, *C.OUTBOX_POS)
    return do(world, bot, "deliver")


def finish(world, *ids):
    """Отметить задания выполненными без награды."""
    world.quests.done.extend(ids)


def before(quest_id):
    """Все задания цепочки до этого."""
    return Q.QUESTS[:Q.QUESTS.index(Q.QUEST_BY_ID[quest_id])]


class QuestChainTest(unittest.TestCase):
    def test_definitions_are_valid(self):
        ids = [q["id"] for q in Q.QUESTS]
        self.assertEqual(len(ids), len(set(ids)))
        for q in Q.QUESTS:
            self.assertGreater(q["target"], 0)
            self.assertGreater(q["reward"], 0)
            self.assertTrue(Q.describe(q))
            if "task" in q:
                self.assertIn(q["task"], C.TASK_TYPES)
            if q["kind"] == "owned":
                self.assertIn(q["key"], C.UPGRADE_BY_KEY)

    def test_three_active_from_start(self):
        w = make_world(quests=True)
        self.assertEqual(w.quests.active_ids(), ["first", "hello", "deliver10"])

    def test_first_delivery_pays_reward_and_opens_next(self):
        w = make_world(quests=True)
        b = w.bots[0]
        paid = deliver(w, b)
        self.assertEqual(w.money, paid + 20)
        self.assertIn("first", w.quests.done)
        self.assertEqual(w.quests.active_ids(), ["hello", "deliver10", "coffee1"])
        # «Конвейер» был открыт с самого начала, поэтому первая сдача ему засчитана
        self.assertEqual(w.quests.progress.get("deliver10", 0), 1)

    def test_reward_not_counted_as_earned(self):
        w = make_world(quests=True)
        paid = deliver(w, w.bots[0])
        self.assertEqual(w.total_earned, paid)

    def test_say_counts_only_player_speech(self):
        w = make_world(quests=True)
        b = w.bots[0]
        w.say(b, "служебная реплика")
        self.assertNotIn("hello", w.quests.done)
        w.bot_say(b, "Привет!")
        self.assertIn("hello", w.quests.done)

    def test_drink_counts(self):
        w = make_world(quests=True)
        finish(w, "first", "hello", "deliver10")
        b = w.bots[0]
        walk(w, b, *C.COFFEE_POS)
        do(w, b, "drink")
        self.assertIn("coffee1", w.quests.done)

    def test_state_goal_checked_every_second(self):
        w = make_world(money=1000, quests=True)
        finish(w, "first", "hello", "deliver10", "coffee1")
        w.buy("hire")
        self.assertIn("team2", w.quests.done)

    def test_state_goal_already_met_completes_on_tick(self):
        w = make_world(quests=True, hire=1)
        w._add_bot()
        finish(w, "first", "hello", "deliver10", "coffee1")
        for _ in range(C.TICKS_PER_SEC):
            w.step()
        self.assertIn("team2", w.quests.done)

    def test_streak_resets_on_late(self):
        w = make_world(quests=True)
        finish(w, *[q["id"] for q in before("streak15")])
        self.assertIn("streak15", w.quests.active_ids())
        b = w.bots[0]
        for _ in range(5):
            deliver(w, b)
        self.assertEqual(w.quests.progress["streak15"], 5)
        deliver(w, b, late=True)
        self.assertEqual(w.quests.progress["streak15"], 0)

    def test_task_kind_filter(self):
        w = make_world(quests=True)
        finish(w, *[q["id"] for q in before("code5")])
        self.assertIn("code5", w.quests.active_ids())
        b = w.bots[0]
        deliver(w, b, "doc")
        self.assertEqual(w.quests.progress.get("code5", 0), 0)
        deliver(w, b, "code")
        self.assertEqual(w.quests.progress["code5"], 1)

    def test_burst_window(self):
        w = make_world(quests=True)
        q = w.quests
        finish(w, *[x["id"] for x in before("burst12")])
        self.assertEqual(q.active_ids()[0], "burst12")
        q.recent.extend([w.tick] * 11)
        w.tick += Q.BURST_WINDOW * C.TICKS_PER_SEC + 1   # старые сдачи выпали из окна
        deliver(w, w.bots[0])
        self.assertNotIn("burst12", q.done)
        q.recent.extend([w.tick] * 11)
        deliver(w, w.bots[0])
        self.assertIn("burst12", q.done)

    def test_all_done(self):
        w = make_world(quests=True)
        finish(w, *[q["id"] for q in Q.QUESTS])
        self.assertTrue(w.quests.all_done)
        self.assertEqual(w.quests.active(), [])
        deliver(w, w.bots[0])      # без заданий ничего не ломается


class QuestSaveTest(unittest.TestCase):
    def test_roundtrip(self):
        w = make_world(quests=True)
        b = w.bots[0]
        deliver(w, b)
        deliver(w, b)
        data = w.to_save()
        w2 = World(data)
        self.assertEqual(w2.quests.done, Q.LESSON_QUESTS + ["first"])
        self.assertEqual(w2.quests.progress["deliver10"], 2)

    def test_old_save_without_quests(self):
        w = World({"money": 50})
        self.assertEqual(w.quests.done, Q.LESSON_QUESTS)      # весь код был открыт: покупать уроки не просим

    def test_broken_quest_save(self):
        w = World({"quests": {"done": ["нет такого", "first"], "progress": {"deliver10": -3, "x": 1}}})
        self.assertEqual(w.quests.done, ["first"] + Q.LESSON_QUESTS)
        self.assertEqual(w.quests.progress, {})


if __name__ == "__main__":
    unittest.main()
