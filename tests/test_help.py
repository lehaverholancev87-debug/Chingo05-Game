"""Помощь игрока мышью: подбодрить, угостить, позвать клиента, подобрать монету."""
import unittest

from office_game import config as C
from office_game import trials
from office_game.engine import Task
from tests.helpers import do, make_world


def working(w):
    """Бот за столом с начатой задачей."""
    b, d = w.bots[0], w.desks[0]
    b.x, b.y, b.task = d.x, d.y, Task(d.kind, w.tick)
    return b, w.submit(b, "work", ())


def until_find(w):
    for _ in range((C.FIND_EVERY_S[1] + 1) * C.TICKS_PER_SEC):
        if w.bots[0].cmd is None:
            w.submit(w.bots[0], "wait", (5,))
        w.step()
        if w.find:
            return True
    return False


class HelpTest(unittest.TestCase):
    def test_cheer_shortens_work_once(self):
        w = make_world()
        b, c = working(w)
        left = c.left
        self.assertTrue(w.cheer(b.id))
        self.assertEqual(c.left, round(left * (1 - C.CHEER_CUT)))
        self.assertFalse(w.cheer(b.id))
        self.assertEqual(c.left, round(left * (1 - C.CHEER_CUT)))
        for _ in range(c.left):
            w.step()
        self.assertTrue(b.task.done)

    def test_cheer_does_not_touch_other_commands(self):
        w = make_world()
        self.assertFalse(w.cheer(1))
        c = w.submit(w.bots[0], "wait", (5,))
        left = c.left
        self.assertFalse(w.cheer(1))
        self.assertEqual(c.left, left)
        self.assertFalse(w.cheer(99))

    def test_treat_has_a_pause(self):
        w = make_world()
        b = w.bots[0]
        self.assertFalse(w.treat(b.id))             # не устал
        self.assertIsNone(w.thirsty())
        b.energy = 0
        self.assertEqual(w.thirsty(), b.id)
        self.assertTrue(w.treat(b.id))
        self.assertEqual(b.energy, 25)
        self.assertFalse(w.treat(b.id))
        self.assertEqual(w.treat_wait(b.id), C.TREAT_S)
        w.tick += C.TREAT_S * C.TICKS_PER_SEC
        self.assertTrue(w.treat(b.id))

    def test_call_client(self):
        w = make_world()
        self.assertTrue(w.call_client())
        self.assertFalse(w.call_client())
        self.assertEqual(len(w.inbox), 1)
        w.tick += C.CALL_S * C.TICKS_PER_SEC
        w.inbox = [Task("doc", 0) for _ in range(C.INBOX_CAPACITY)]
        self.assertIsNone(w.call_wait())
        self.assertFalse(w.call_client())

    def test_coin_appears_only_while_bots_work(self):
        w = make_world()
        for _ in range(C.FIND_EVERY_S[1] * C.TICKS_PER_SEC * 2):
            w.step()
        self.assertIsNone(w.find)
        self.assertTrue(until_find(w))
        cell = w.find["x"], w.find["y"]
        self.assertNotIn(cell, [C.INBOX_POS, C.OUTBOX_POS, C.COFFEE_POS, *C.DESK_SLOTS])
        amount = w.find["amount"]
        self.assertEqual(w.pick_find(), amount)
        self.assertEqual((w.money, w.total_earned, w.pick_find()), (amount, 0, 0))

    def test_coin_disappears(self):
        w = make_world()
        self.assertTrue(until_find(w))
        for _ in range((C.FIND_LIFE_S + 1) * C.TICKS_PER_SEC):
            w.step()
        self.assertIsNone(w.find)

    def test_no_help_in_trials(self):
        w = trials.TrialWorld(trials.TRIALS[0])
        w.begin()
        b, c = working(w)
        left = c.left
        self.assertFalse(w.cheer(b.id))
        self.assertEqual(c.left, left)
        b.energy = 0
        self.assertFalse(w.treat(b.id))
        n = len(w.inbox)
        self.assertFalse(w.call_client())
        self.assertEqual(len(w.inbox), n)
        self.assertFalse(until_find(w))


if __name__ == "__main__":
    unittest.main()
