import re
import unittest
from unittest import mock

from office_game import config as C
from office_game import docs
from office_game import scripting
from office_game.docs import (SECTIONS, HELP_TEXT, DEFAULT_CODE, help_sections,
                              is_new, newly_unlocked, unlock_hint)
from tests.helpers import make_world


def by_id(sections):
    return {s["id"]: s for s in sections}


class TestStructure(unittest.TestCase):
    def test_unique_ids(self):
        ids = [s["id"] for s in SECTIONS]
        self.assertEqual(len(ids), len(set(ids)))

    def test_fields_and_blocks(self):
        for s in SECTIONS:
            for key in ("id", "title", "summary", "unlock", "body"):
                self.assertIn(key, s, s.get("id"))
            self.assertTrue(s["title"] and s["summary"] and s["body"], s["id"])
            self.assertNotIn("\n", s["summary"])
            for kind, content in s["body"]:
                self.assertIn(kind, ("p", "code", "list"), s["id"])
                if kind == "list":
                    self.assertIsInstance(content, list)
                else:
                    self.assertIsInstance(content, str)

    def test_unlock_keys_are_valid(self):
        for s in SECTIONS:
            u = s["unlock"]
            if u is None:
                continue
            if isinstance(u, int):
                self.assertTrue(0 <= u < len(C.RANKS))
            elif u.startswith(docs.QUEST_PREFIX):
                from office_game.quests import QUEST_BY_ID
                self.assertIn(u[len(docs.QUEST_PREFIX):], QUEST_BY_ID)
            else:
                self.assertIn(u, C.UPGRADE_BY_KEY)

    def test_code_examples_compile(self):
        n = 0
        for s in SECTIONS:
            for kind, content in s["body"]:
                if kind == "code":
                    compile(content, f"<help:{s['id']}>", "exec")
                    n += 1
        self.assertGreater(n, 5)
        compile(DEFAULT_CODE, "<default>", "exec")

    def test_required_topics_present(self):
        ids = {s["id"] for s in SECTIONS}
        for need in ("basics", "windows", "movement", "tasks", "office", "energy",
                     "talk", "waiting", "go_to", "find_desk", "tips", "debug"):
            self.assertIn(need, ids)

    def test_documented_api_exists(self):
        """Каждое bot.xxx / office.xxx из справки есть в API скриптов."""
        text = HELP_TEXT + DEFAULT_CODE
        for obj, cls in (("bot", scripting.BotAPI), ("office", scripting.OfficeAPI)):
            names = set(re.findall(rf"\b{obj}\.([a-z_]+)", text))
            self.assertTrue(names)
            for name in names:
                self.assertTrue(hasattr(cls, name), f"{obj}.{name} нет в {cls.__name__}")

    def test_help_text_fallback(self):
        self.assertIsInstance(HELP_TEXT, str)
        for s in SECTIONS:
            self.assertIn(s["title"].upper(), HELP_TEXT)


class TestGating(unittest.TestCase):
    def test_gated_by_upgrade(self):
        w = make_world()
        secs = by_id(help_sections(w))
        for sid, key in (("go_to", "gps"), ("find_desk", "scanner")):
            self.assertEqual(secs[sid]["unlock"], key)
            self.assertTrue(secs[sid]["locked"])
            self.assertEqual(secs[sid]["unlock_hint"],
                             f"Откроется после покупки «{C.UPGRADE_BY_KEY[key]['title']}»")
            self.assertFalse(secs[sid]["new"])
        self.assertFalse(secs["basics"]["locked"])
        self.assertEqual(secs["basics"]["unlock_hint"], "")

        w.levels["gps"] = 1
        secs = by_id(help_sections(w))
        self.assertFalse(secs["go_to"]["locked"])
        self.assertEqual(secs["go_to"]["unlock_hint"], "")
        self.assertTrue(secs["go_to"]["new"])
        self.assertTrue(secs["find_desk"]["locked"])

        w.levels["scanner"] = 1
        self.assertFalse(by_id(help_sections(w))["find_desk"]["locked"])

    def test_gated_by_rank(self):
        w = make_world()
        self.assertTrue(by_id(help_sections(w))["tips_pro"]["locked"])
        self.assertIn(C.RANKS[1][1], by_id(help_sections(w))["tips_pro"]["unlock_hint"])
        w.rank_index = 1
        self.assertFalse(by_id(help_sections(w))["tips_pro"]["locked"])

    def test_gated_by_quest(self):
        w = make_world(quests=True)
        extra = {"id": "x_quest", "title": "T", "summary": "S", "unlock": "quest:first",
                 "body": [("p", "x")]}
        with mock.patch.object(docs, "SECTIONS", SECTIONS + [extra]), \
                mock.patch.dict(docs.SECTION_BY_ID, {"x_quest": extra}):
            s = by_id(help_sections(w))["x_quest"]
            self.assertTrue(s["locked"])
            self.assertIn("Первая задача", s["unlock_hint"])
            w.quests.done.append("first")
            self.assertFalse(by_id(help_sections(w))["x_quest"]["locked"])
            self.assertIn("x_quest", newly_unlocked(w, []))

    def test_world_none_locks_gated(self):
        secs = by_id(help_sections(None))
        self.assertTrue(secs["go_to"]["locked"])
        self.assertFalse(secs["basics"]["locked"])

    def test_unlock_hint_none(self):
        self.assertEqual(unlock_hint(None), "")


class TestNew(unittest.TestCase):
    def test_is_new(self):
        self.assertTrue(is_new("go_to", []))
        self.assertFalse(is_new("go_to", ["go_to"]))
        self.assertFalse(is_new("basics", []))       # открыт с начала: не «новый»
        self.assertFalse(is_new("nope", []))

    def test_newly_unlocked(self):
        self.assertEqual(newly_unlocked(make_world(code=False), []), [])
        w = make_world(code=False)
        w.levels["gps"] = 1
        self.assertEqual(newly_unlocked(w, []), ["go_to"])
        self.assertEqual(newly_unlocked(w, {"go_to"}), [])
        w.levels["scanner"] = 1
        w.rank_index = 2
        self.assertEqual(newly_unlocked(w, ["go_to"]), ["find_desk", "tips_pro"])
        self.assertEqual(newly_unlocked(w, ["go_to", "find_desk", "tips_pro", "junk"]), [])

    def test_new_flag_respects_seen(self):
        w = make_world(gps=1)
        self.assertTrue(by_id(help_sections(w, []))["go_to"]["new"])
        self.assertFalse(by_id(help_sections(w, ["go_to"]))["go_to"]["new"])
        self.assertFalse(by_id(help_sections(w))["basics"]["new"])


if __name__ == "__main__":
    unittest.main()
