"""Испытания: отдельный мир, одинаковые условия, медали и рекорды."""

import random
import unittest

from office_game import config as C
from office_game import lessons, savefile
from office_game import trials as R
from office_game.engine import Task, World
from tests.helpers import do


def world(tid="solo"):
    w = R.TrialWorld(R.TRIAL_BY_ID[tid])
    w.begin()
    return w


def hand_in(w, bot, kind="doc", age=0):
    bot.x, bot.y = C.OUTBOX_POS
    bot.task = Task(kind, w.tick - age)
    bot.task.done = True
    return do(w, bot, "deliver")


class TrialWorldTest(unittest.TestCase):
    def test_offices_match_the_description(self):
        for t in R.TRIALS:
            w = R.TrialWorld(t)
            self.assertEqual(len(w.bots), t["bots"], t["id"])
            self.assertEqual([d.kind for d in w.desks], t["desks"], t["id"])
            self.assertEqual({k: w.levels[k] for k in t["levels"]}, t["levels"])
            self.assertTrue(all(w.has(k) for k in (*lessons.KEYS, "gps", "scanner")))
            self.assertFalse(w.has("rtx5090"))          # медали рассчитаны без него
            self.assertEqual(w.income_mult, 1)
            self.assertEqual(sorted(t["medals"]), t["medals"])

    def test_same_tasks_every_time(self):
        """Порядок задач не зависит ни от общей случайности, ни от того, как быстро их разбирают."""
        def kinds(seed, clear):
            random.seed(seed)
            w, seen = world("crowd"), []
            for _ in range(w.limit):
                before = len(w.inbox)
                w.step()
                seen += [(w.tick, t.kind) for t in w.inbox[before:]]
                if clear:
                    w.inbox.clear()
            return seen
        full = kinds(1, True)
        self.assertEqual(full, kinds(2, True))
        slow = kinds(3, False)                      # лоток переполнился: лишние задачи пропали
        self.assertLess(len(slow), len(full))
        self.assertEqual(slow, full[:len(slow)])

    def test_clock_waits_for_the_program_and_stops_at_the_end(self):
        w = R.TrialWorld(R.TRIAL_BY_ID["solo"])
        w.step()
        self.assertEqual((w.tick, w.seconds_left), (0, 180))
        w.begin()
        w.step()
        self.assertEqual((w.tick, w.seconds_left), (1, 180))
        for _ in range(w.limit + 50):
            w.step()
        self.assertTrue(w.finished)
        self.assertEqual((w.tick, w.seconds_left), (w.limit, 0))

    def test_late_task_ends_only_the_strict_trial(self):
        late = C.deadline("doc") + 1
        w = world("strict")
        hand_in(w, w.bots[0])
        self.assertEqual((w.score, w.finished), (1, False))
        hand_in(w, w.bots[0], age=late)
        self.assertEqual((w.score, w.finished, w.late), (1, True, True))
        w = world("solo")
        hand_in(w, w.bots[0], age=late)
        self.assertEqual((w.score, w.finished), (1, False))

    def test_no_ranks_or_quest_money(self):
        w = world("crowd")
        w.total_earned = C.RANKS[2][0]
        hand_in(w, w.bots[0])
        self.assertEqual((w.rank_index, w.banner, w.income_mult), (0, None, 1))
        self.assertEqual(w.money, w.total_earned - C.RANKS[2][0])

    def test_medals(self):
        t = R.TRIAL_BY_ID["solo"]
        b, s, g = t["medals"]
        self.assertEqual([R.medal(t, v) for v in (0, b - 1, b, s, g, g + 5)], [0, 0, 1, 2, 3, 3])


class RecordTest(unittest.TestCase):
    def test_only_better_results_are_kept(self):
        w, t = World(None), R.TRIAL_BY_ID["solo"]
        self.assertEqual([R.record(w, t, v) for v in (0, 5, 5, 3, 9)], [False, True, False, False, True])
        self.assertEqual(w.trials, {"solo": 9})

    def test_saved_with_the_game(self):
        w = World(None)
        w.trials["solo"] = 9
        self.assertEqual(World(savefile.clean(w.to_save())).trials, {"solo": 9})
        self.assertEqual(World({"money": 5}).trials, {})

    def test_broken_records_are_dropped(self):
        self.assertEqual(savefile.clean({"trials": {"solo": "x", "crowd": -1, "strict": 7}}), {"trials": {"strict": 7}})
        self.assertEqual(savefile.clean({"trials": [1]}), {})


if __name__ == "__main__":
    unittest.main()
