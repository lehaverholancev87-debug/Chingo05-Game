import subprocess
import sys
import tkinter as tk
import unittest

from office_game import config as C
from office_game import techtree as TT
from office_game.engine import World
from office_game.quests import QUESTS

from tests.helpers import make_world


def topo_order():
    done, out = set(), []
    while len(out) < len(C.UPGRADES):
        ready = [u["key"] for u in C.UPGRADES if u["key"] not in done
                 and all(r in done for r in u["requires"])]
        if not ready:
            raise AssertionError("в дереве улучшений цикл")
        for k in ready:
            done.add(k)
            out.append(k)
    return out


class TreeDataTest(unittest.TestCase):
    def test_requires_are_valid_and_acyclic(self):
        for u in C.UPGRADES:
            self.assertIn("requires", u)
            for r in u["requires"]:
                self.assertIn(r, C.UPGRADE_BY_KEY)
                self.assertNotEqual(r, u["key"])
        self.assertEqual(len(topo_order()), len(C.UPGRADES))
        self.assertEqual({k for k in C.UPGRADE_BY_KEY if TT.depth(k) == 0}, {"loops", "desk_doc"})

    def test_children(self):
        self.assertIn("gps", TT.children("motors"))
        self.assertEqual(TT.children("scanner"), [])

    def test_whole_tree_can_be_bought_in_order(self):
        w = make_world(money=10**12, code=False)
        for k in topo_order():
            ok, msg, _ = w.buy(k)
            self.assertTrue(ok, f"{k}: {msg}")

    def test_quests_never_ask_for_something_locked_behind_later_quests(self):
        # Улучшения, которые нужны заданиям, вместе со всеми предшественниками должны
        # покупаться без заданий-ограничений: достаточно, чтобы дерево было связным.
        needed = {"code": "desk_code", "design": "desk_design", "ai": "desk_ai"}
        w = make_world(money=10**12)
        for q in QUESTS:
            key = q.get("key") if q["kind"] == "owned" else needed.get(q.get("task"))
            if key is None:
                continue
            todo = [key]
            while todo:            # купить предшественников, потом само улучшение
                k = todo[-1]
                miss = w.missing_requirements(k)
                if miss:
                    todo.extend(miss)
                    continue
                todo.pop()
                if w.levels[k] == 0:
                    self.assertTrue(w.buy(k)[0], k)
            self.assertGreaterEqual(w.levels[key], 1, q["id"])


class EngineRequirementsTest(unittest.TestCase):
    def test_locked_upgrade_cannot_be_bought(self):
        w = make_world(money=10**6)
        ok, msg, _ = w.buy("gps")
        self.assertFalse(ok)
        self.assertIn("Быстрые моторы", msg)
        self.assertEqual(w.levels["gps"], 0)
        self.assertEqual(w.money, 10**6)

    def test_money_does_not_skip_tree(self):
        w = make_world(money=10**7)
        self.assertFalse(w.buy("desk_ai")[0])
        self.assertFalse(w.buy("motors")[0])
        self.assertTrue(w.buy("hire")[0])
        self.assertTrue(w.buy("motors")[0])

    def test_requirement_needs_level_one(self):
        w = make_world(money=10**6)
        self.assertEqual(w.missing_requirements("desk_code"), ["desk_doc"])
        w.buy("desk_doc")
        self.assertTrue(w.requirements_met("desk_code"))

    def test_old_save_keeps_owned_upgrades(self):
        w = World({"money": 10**6, "levels": {"scanner": 1, "desk_ai": 1}})
        self.assertEqual(w.levels["scanner"], 1)
        self.assertTrue(w.requirements_met("desk_ai"))
        # докупить уровень уже открытого улучшения можно, даже без предшественников
        self.assertTrue(w.buy("desk_ai")[0])
        self.assertEqual(w.levels["desk_ai"], 2)


class HelpersTest(unittest.TestCase):
    def test_no_tkinter_for_qt(self):
        """Этими модулями пользуется Qt-версия: она должна запускаться и там, где Tkinter нет."""
        code = "import sys; sys.modules['tkinter'] = sys.modules['PIL'] = None; " \
               "import office_game.techtree, office_game.debugger"
        done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr)

    def test_missing_titles(self):
        w = make_world()
        self.assertEqual(TT.missing(w, "scanner"), ["Навигатор GPS", "Стол «Код»"])
        self.assertTrue(TT.requirements_met(w, "hire"))
        self.assertFalse(TT.requirements_met(w, "scanner"))

    def test_node_states(self):
        w = make_world(money=100, hire=1, gps=1)
        self.assertEqual(TT.node_state(w, "hire")["state"], "unaffordable")
        self.assertEqual(TT.node_state(w, "desk_doc")["state"], "affordable")
        self.assertEqual(TT.node_state(w, "scanner")["state"], "locked")
        self.assertEqual(TT.node_state(w, "gps")["state"], "maxed")

    def test_trays_open_one_after_another(self):
        w = make_world(money=10**6)
        self.assertEqual(TT.node_state(w, "tray")["state"], "locked")
        for key, opens in (("marketing", "tray"), ("tray", "inbox")):
            w.levels[key] = 1
            self.assertEqual(TT.node_state(w, opens)["state"], "affordable")

    def test_no_room_for_desks(self):
        w = make_world(money=10**6)
        while len(w.desks) < len(C.DESK_SLOTS):
            w._place_desk("doc")
        self.assertEqual(TT.node_state(w, "desk_doc")["state"], "noroom")


class WidgetTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            cls.root = tk.Tk()
        except tk.TclError as e:
            raise unittest.SkipTest(f"нет дисплея: {e}")
        cls.root.withdraw()

    @classmethod
    def tearDownClass(cls):
        cls.root.destroy()

    def make(self, world, w=560, h=700):
        bought = []
        top = tk.Toplevel(self.root)
        top.geometry(f"{w}x{h}")
        tree = TT.TechTree(top, world, on_buy=bought.append)
        tree.pack(fill="both", expand=True)
        top.update()
        tree.refresh()
        self.addCleanup(top.destroy)
        return tree, bought

    def click(self, tree, key):
        x, y, w, h = tree.pos[key]
        cx = x + w / 2 - tree.canvas.canvasx(0)
        cy = y + h / 2 - tree.canvas.canvasy(0)
        ev = type("E", (), {"x": int(cx), "y": int(cy)})
        tree._on_press(ev)
        tree._on_release(ev)

    def test_layout_and_click(self):
        world = make_world(money=1000)
        tree, bought = self.make(world)
        self.assertEqual(set(tree.pos), set(C.UPGRADE_BY_KEY))
        # ряды по глубине: предок всегда выше потомка
        for u in C.UPGRADES:
            for r in u["requires"]:
                self.assertLess(tree.pos[r][1], tree.pos[u["key"]][1])
        self.click(tree, "gps")                   # закрыто
        self.assertEqual(bought, [])
        self.click(tree, "hire")
        self.assertEqual(bought, ["hire"])

    def test_hover_shows_info_and_refresh_is_cheap(self):
        world = make_world(money=0)
        tree, _ = self.make(world)
        tree._set_hover("scanner")
        texts = [tree.info.itemcget(i, "text") for i in tree.info.find_all()]
        self.assertTrue(any("Нужно купить" in t for t in texts))
        items = tree.canvas.find_all()
        tree.refresh()
        self.assertEqual(tree.canvas.find_all(), items)   # ничего не поменялось — не перерисовываем
        world.money = 10**6
        tree.refresh()
        self.assertNotEqual(tree.canvas.find_all(), items)

    def test_narrow_widget_scrolls(self):
        tree, _ = self.make(make_world(), 300, 300)
        ox, oy = tree._overflow()
        self.assertTrue(ox and oy)
        tree._scroll(3)
        self.assertGreater(tree.canvas.canvasy(0), 0)


if __name__ == "__main__":
    unittest.main()
