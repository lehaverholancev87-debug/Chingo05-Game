"""Английский язык: всё переведено, подстановки на месте, переключение работает сразу."""
import ast
import json
import os
import pathlib
import re
import string
import subprocess
import sys
import tempfile
import unittest

from office_game import config as C
from office_game import docs as D
from office_game import docs_en, i18n, lessons, quests, scripting
from office_game.engine import World
from office_game.english import TEXTS
from tests.helpers import make_world
from tests.test_lessons import with_parents

try:
    from PySide6.QtCore import QCoreApplication, QEvent
    from PySide6.QtWidgets import QApplication, QWidget
except ImportError:
    QApplication = None

ROOT = pathlib.Path(__file__).resolve().parent.parent
CYRILLIC = re.compile("[А-Яа-яЁё«»]")
# Русское и в английской игре: слова направлений, буквы раскладки, названия языков,
# шаблон, который игрок заменяет своим кодом, и склейка фразы в русской справке.
ALLOWED = {"вверх", "вниз", "влево", "вправо", "cс", "oщ", "mь", "qй", "kл", "tе", "hр", "bи", "fа", "rк",
           "Русский", "Язык / Language", "<ваш код>",
           # main.py без папки игры: переводчика ещё нет, поэтому сразу на двух языках
           "Нужны папка office_game рядом с main.py и Python 3.10 или новее.\n"
           "The office_game folder must be next to main.py, and Python must be 3.10 or newer.", "Откроется", "Открывается"}
DOCS_DATA = {"SECTIONS", "HINTS", "STARTER_CODE", "DEFAULT_CODE"}       # перевод в docs_en.py


def russian_strings(path):
    """[(строка, номер, переведена ли)] — русские тексты файла, кроме комментариев и docstring."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    skip, wrapped, names = set(), set(), set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant):
            skip.add(node.value)
        elif isinstance(node, ast.Call) and node.args:
            fn = node.func.id if isinstance(node.func, ast.Name) else getattr(node.func, "attr", "")
            if fn == "tr":
                wrapped.update(ast.walk(node.args[0]))
                names.update(n.id for n in ast.walk(node.args[0]) if isinstance(n, ast.Name))
            elif fn == "data":
                wrapped.update(ast.walk(node.args[0]))
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            targets = {n.id for t in node.targets for n in ast.walk(t) if isinstance(n, ast.Name)}
            if targets & names:                         # text = "..." ... tr(text)
                wrapped.update(ast.walk(node.value))
            if path.name == "docs.py" and targets & DOCS_DATA:
                skip.update(ast.walk(node.value))
    out = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and node not in skip:
            text = re.sub("//.*", "", node.value) if "\n" in node.value else node.value   # комментарии GLSL
            if CYRILLIC.search(text) and node.value not in ALLOWED:
                out.append((node.value, node.lineno, node in wrapped))
    return out


def sources():
    files = [ROOT / "main.py", *sorted((ROOT / "office_game").rglob("*.py"))]
    return [f for f in files if f.name not in ("english.py", "docs_en.py")]


def fields(text):
    return sorted((name, conv or "", spec) for _, name, spec, conv in string.Formatter().parse(text)
                  if name is not None)


class LanguageTest(unittest.TestCase):
    """После каждого теста язык снова русский."""

    def setUp(self):
        self.addCleanup(i18n.set_language, "ru")
        self.addCleanup(setattr, i18n, "default", i18n.default)


class CatalogueTest(LanguageTest):
    def test_every_visible_string_is_translated(self):
        bad, used = [], set()
        for path in sources():
            for text, line, wrapped in russian_strings(path):
                used.add(text)
                if not wrapped or text not in TEXTS:
                    bad.append(f"{path.relative_to(ROOT)}:{line}: "
                               f"{'нет в english.py' if wrapped else 'не в tr() или data()'}: {text!r}")
        self.assertEqual(bad, [])
        self.assertEqual(sorted(set(TEXTS) - used), [], "лишнее в english.py")

    def test_placeholders_match(self):
        for ru, en in TEXTS.items():
            self.assertEqual(fields(ru), fields(en), ru)

    def test_english_has_no_russian_left(self):
        for en in TEXTS.values():
            self.assertNotRegex(en, CYRILLIC)
        texts = [docs_en.STARTER_CODE, docs_en.DEFAULT_CODE, repr(docs_en.SECTIONS), repr(docs_en.HINTS)]
        for text in texts:
            for word in ("вверх", "вниз", "влево", "вправо"):      # справка называет и русские направления
                text = text.replace(word, "")
            self.assertNotRegex(text, CYRILLIC)

    def test_data_changes_in_place(self):
        up, quest = C.UPGRADE_BY_KEY["loops"], quests.QUEST_BY_ID["first"]
        before = json.dumps([C.UPGRADES, quests.QUESTS, C.RANKS, C.TASK_TYPES], default=str)
        i18n.set_language("en")
        self.assertEqual((up["title"], quest["title"], C.RANKS[0][1]), ("Loops", "First task", "Garage"))
        self.assertIs(C.UPGRADE_BY_KEY["loops"], up)
        self.assertEqual(up["key"], "loops")
        i18n.set_language("ru")
        self.assertEqual(json.dumps([C.UPGRADES, quests.QUESTS, C.RANKS, C.TASK_TYPES], default=str), before)

    def test_numbers(self):
        self.assertEqual(i18n.money(1000000), "$1 000 000")
        i18n.set_language("en")
        self.assertEqual(i18n.money(1000000), "$1,000,000")

    def test_language_from_system(self):
        for name in ("ru_RU", "ru", "uk-UA", "be_BY", "kk_KZ"):
            self.assertEqual(i18n.pick(name), "ru", name)
        for name in ("en_US", "de-DE", "C", "", None):
            self.assertEqual(i18n.pick(name), "en", name)

    def test_auto_uses_default(self):
        i18n.apply("auto")
        self.assertEqual(i18n.language(), "ru")
        i18n.default = "en"
        i18n.apply("auto")
        self.assertEqual(i18n.language(), "en")
        i18n.apply("ru")
        self.assertEqual(i18n.language(), "ru")


class HelpTest(LanguageTest):
    def test_same_sections_and_blocks(self):
        self.assertEqual(list(docs_en.SECTIONS), [s["id"] for s in D.SECTIONS])
        for s in D.SECTIONS:
            title, summary, body = docs_en.SECTIONS[s["id"]]
            self.assertTrue(title and summary)
            self.assertEqual([k for k, _ in body], [k for k, _ in s["body"]], s["id"])
            for (kind, ru), (_, en) in zip(s["body"], body):
                if kind == "list":
                    self.assertEqual(len(ru), len(en), s["id"])
        self.assertEqual([(h[0], len(h[2])) for h in D.HINTS], [(h[0], len(h[2])) for h in docs_en.HINTS])

    def test_switch_and_back(self):
        section, ru = D.SECTIONS[0], (D.SECTIONS[0]["title"], D.STARTER_CODE, D.HELP_TEXT)
        i18n.set_language("en")
        self.assertEqual(section["title"], "How it works")
        self.assertEqual(D.STARTER_CODE, docs_en.STARTER_CODE)
        self.assertIn("HOW IT WORKS", D.HELP_TEXT)
        self.assertEqual(D.HINT_BY_ID["run"][1], "How to run your code")
        i18n.set_language("ru")
        self.assertEqual((section["title"], D.STARTER_CODE, D.HELP_TEXT), ru)

    def test_english_code_matches_russian(self):
        """Примеры на двух языках — одна и та же программа, поэтому и уроки им нужны одни и те же."""
        def shape(code):
            tree = ast.parse(code)
            for node in ast.walk(tree):
                if isinstance(node, ast.Constant) and isinstance(node.value, str) and CYRILLIC.search(node.value):
                    node.value = ""
            return [type(n).__name__ for n in ast.walk(tree)]
        pairs = [(D.STARTER_CODE, docs_en.STARTER_CODE), (D.DEFAULT_CODE, docs_en.DEFAULT_CODE)]
        for s in D.SECTIONS:
            pairs += [(ru, en) for (k, ru), (_, en) in zip(s["body"], docs_en.SECTIONS[s["id"]][2]) if k == "code"]
        for ru, en in pairs:
            compile(en, "<en>", "exec")
            self.assertEqual(shape(ru), shape(en), en)

    def test_english_examples_need_only_opened_lessons(self):
        i18n.set_language("en")
        self.assertIsNone(lessons.problem(World(None), D.STARTER_CODE))
        for s in D.SECTIONS:
            if isinstance(s["unlock"], int):
                continue
            world = with_parents(s["unlock"]) if s["unlock"] else World(None)
            for kind, code in s["body"]:
                if kind == "code":
                    self.assertIsNone(lessons.problem(world, code), (s["id"], code))


class GameTest(LanguageTest):
    def test_messages(self):
        i18n.set_language("en")
        world = make_world(code=False)
        self.assertIn('"Loops" upgrade', lessons.problem(world, "while True:\n    bot.take()")[1])
        ok, msg, *_ = world.buy("logic")
        self.assertFalse(ok)
        self.assertEqual(msg, '"Conditions" is still locked: first buy "Loops"')

    def test_save_opens_in_the_other_language(self):
        for first, second in (("ru", "en"), ("en", "ru")):
            i18n.set_language(first)
            world = make_world()
            world.money = world.total_earned = 5000
            world.buy("loops")
            saved = json.loads(json.dumps(world.to_save(), ensure_ascii=False))
            i18n.set_language(second)
            other = World(json.loads(json.dumps(saved)))
            again = json.loads(json.dumps(other.to_save(), ensure_ascii=False))
            self.assertEqual(again, saved)
            self.assertTrue(other.has("loops"))

    def test_directions_in_both_languages(self):
        for lang in i18n.LANGUAGES:
            i18n.set_language(lang)
            for ru, en in (("вверх", "up"), ("вниз", "down"), ("влево", "left"), ("вправо", "right")):
                self.assertEqual(scripting.DIRECTIONS[ru], scripting.DIRECTIONS[en])


@unittest.skipIf(QApplication is None, "нужен PySide6")
class SwitchTest(LanguageTest):
    def setUp(self):
        super().setUp()
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        view = os.environ.get("OFFICE_VIEW")
        os.environ["OFFICE_VIEW"] = "2d"
        self.addCleanup(lambda: os.environ.pop("OFFICE_VIEW") if view is None
                        else os.environ.__setitem__("OFFICE_VIEW", view))
        from office_game.qt import app
        self.qt = app
        self.qapp = app.setup_qapp([])
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name

    def app(self, name, language=None):
        settings = os.path.join(self.dir, name + "_settings.json")
        if language:
            with open(settings, "w", encoding="utf-8") as f:
                json.dump({"language": language}, f)
        a = self.qt.App(save_path=os.path.join(self.dir, name + ".json"), settings_path=settings, menu=True)
        a.animations = False
        self.addCleanup(lambda: (a.shutdown(), a.close()))
        a.resize(1200, 800)
        a.show()
        return a

    def texts(self, a):
        """Все надписи и подсказки окна, кроме кода и вывода."""
        QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)       # убрать старые вкладки
        out = []
        for w in a.findChildren(QWidget):
            text = w.text() if hasattr(w, "text") and callable(w.text) else ""
            text = re.sub(r"\d\d:\d\d", "00:00", str(text))       # время сохранения: минута может смениться
            options = [t for _, t in getattr(w, "options", ())]
            out.append((type(w).__name__, str(text), w.toolTip(), [str(t) for t in options]))
        return out

    def open_everything(self, a):
        a.resume_game()
        a.open_menu()               # надписи меню появляются, когда его открывают
        a.resume_game()
        for name in ("shop", "quests", "career", "trials", "bots", "help"):
            a.panels[name].show()
        a.select_help("tasks")
        a.refresh_all()
        a.refresh_debug()
        self.qapp.processEvents()

    def test_live_switch_looks_like_a_new_game(self):
        live = self.app("live")
        self.assertEqual(i18n.language(), "ru")              # в тестах — без оглядки на язык системы
        self.open_everything(live)
        russian = self.texts(live)
        code = live.editor.get()
        live.change_setting("language", "en")
        self.open_everything(live)
        self.assertEqual(live.windowTitle(), "Bot Office")
        self.assertEqual(live.editor.get(), code)            # код игрока не меняется
        left = [t for t in self.texts(live) if CYRILLIC.search(repr(t[1:]))
                and "Русский" not in t[3] and t[1] != "Язык / Language"]
        self.assertEqual(left, [])
        self.assertIn("Tasks: take, do, deliver", live.help.text.toPlainText())
        fresh = self.app("fresh", "en")
        self.open_everything(fresh)
        # подсказка вкладки зависит от того, какое из двух окон сейчас в фокусе
        same = [sorted(repr(t) for t in self.texts(x) if t[0] != "CodeTab") for x in (live, fresh)]
        self.assertEqual(*same)
        live.change_setting("language", "ru")
        self.open_everything(live)
        back = self.texts(live)
        self.assertEqual(*[sorted(repr(t) for t in x if t[0] != "CodeTab") for x in (back, russian)])

    def test_switch_while_running(self):
        a = self.app("run")
        a.resume_game()
        lessons.unlock_all(a.world)
        a.editor.set("bot.wait(30)")
        a.run_code()
        a.refresh_all()
        a.change_setting("language", "en")
        self.assertEqual(a.topbar.btn_run.text(), "Stop")
        self.assertTrue(a.runner.running)

    def test_new_windows_get_english_names(self):
        a = self.app("names", "en")
        lessons.unlock_all(a.world)
        a.new_script()
        self.assertIn("code2", a.scripts)
        self.assertIn("def hello():", a.scripts["code2"].editor.get())

    def test_tk_fallback_keeps_russian_help_russian(self):
        """Без PySide6 и с английской Windows русская справка не должна получить английские названия."""
        code = """
import sys, types
sys.modules["PySide6"] = None
ui = types.ModuleType("office_game.ui")
ui.run = lambda: __import__("office_game.docs") and 0
sys.modules["office_game.ui"] = ui
from office_game import i18n
i18n.system_locale = lambda: "en_US"
sys.argv = ["main.py"]
import main
main.main()
from office_game import docs
assert i18n.language() == "ru"
text = str(docs.SECTIONS)
assert '"doc" — Документы' in text and "— Documents" not in text
"""
        env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
        r = subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=env, capture_output=True, encoding="utf-8",
                           timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_setting(self):
        from office_game.qt.settings import Settings
        path = os.path.join(self.dir, "s.json")
        for value, want in (("en", "en"), ("ru", "ru"), ("de", "auto"), (1, "auto"), (["en"], "auto"), (None, "auto")):
            with open(path, "w", encoding="utf-8") as f:
                json.dump({"language": value}, f)
            self.assertEqual(Settings(path)["language"], want)


if __name__ == "__main__":
    unittest.main()
