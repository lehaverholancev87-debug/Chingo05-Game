"""«Разбор полёта»: понятные объяснения ошибок. Каждая ошибка здесь настоящая, от самого Python."""
import ast
import unittest

from office_game import explain, i18n
from office_game.engine import Task
from office_game.scripting import BotAPI, OfficeAPI, ScriptRunner
from tests.helpers import do, make_world, run_ticks

SYNTAX = [
    ("bot.take(", "скобка ( открыта"),
    ("bot.take())", "лишняя скобка )"),
    ("bot.take(]", "закрыта другой скобкой"),
    ('bot.say("Привет)', "не хватает кавычки"),
    ('bot.say("""Привет)', "тройных кавычках"),
    ("while True\n    bot.take()", "двоеточия"),
    ("while True:\nbot.take()", "4 пробела"),
    ("bot.take()\n  bot.work()", "лишний отступ"),
    ("if True:\n        bot.take()\n    bot.work()", "не совпадает"),
    ("if True:\n\tbot.take()\n        bot.work()", "табуляцией"),
    ("bot.move(«right»)", "кавычка «"),
    ("bot.move(“right”)", "кавычка “"),
    ("bot.take()№", "символ №"),
    ("if bot.x = 3:\n    pass", "=="),
    ('bot.move("right" 3)', "запятая"),
    ("break", "внутри цикла"),
    ("return 5", "внутри функции"),
]
RUNTIME = [
    ("bot.move(right)", 'в кавычках: "right"'),
    ("bot.move(Left)", 'в кавычках: "left"'),
    ("bit.take()", "в виду bot?"),
    ("while true:\n    pass", "в виду True?"),
    ("def walk():\n    pass\nwolk()", "в виду walk?"),
    ("bot.say(zzzqqq)", "возьмите его в кавычки"),
    ("bot.tke()", "bot.tke нет. Возможно, вы имели в виду bot.take()?"),
    ("bot.Take()", "bot.take()?"),
    ("bot.enrgy", "bot.energy?"),
    ("office.inbx", "office.inbox?"),
    ("bot.zzz()", "в справке"),
    ("bot.move()", "у move() не хватает"),
    ("bot.work(1, 2)", "слишком много"),
    ("bot.x()", "Уберите их"),
    ('bot.say("x" + 5)', "str(число)"),
    ("1 / 0", "на ноль"),
    ("office.desks('ai')[0]", "список пуст"),
]


class ExplainTest(unittest.TestCase):
    def setUp(self):
        self.addCleanup(i18n.set_language, "ru")

    def run_code(self, code, until="error", **kw):
        w = make_world()
        w.inbox.append(Task("doc", 0))
        logs = []
        w.log = lambda text, kind="info", line=None, script=None: logs.append((text, kind, line, script))
        r = ScriptRunner(w, w.log)
        try:
            r.start(code, **kw)
            run_ticks(w, 600, lambda: any(k == until for _, k, *_ in logs) or not r._alive)
        finally:
            r.stop(quiet=True)
        return w, logs

    def test_syntax(self):
        for code, part in SYNTAX:
            with self.subTest(code):
                _, logs = self.run_code(code)
                self.assertEqual(len(logs), 1, logs)
                self.assertIn(part, logs[0][0])
                self.assertIn("[Python: ", logs[0][0])
                self.assertEqual(logs[0][1], "error")

    def test_runtime(self):
        for code, part in RUNTIME:
            with self.subTest(code):
                _, logs = self.run_code(code)
                errors = [x for x in logs if x[1] == "error"]
                self.assertEqual(len(errors), 1, logs)
                self.assertIn(part, errors[0][0])
                self.assertIn("[Python: ", errors[0][0])
                self.assertIsNotNone(errors[0][2])

    def test_unknown_errors_stay_as_they_are(self):
        for code, text in (("{}['a']", "KeyError: 'a'"), ("'abc'.foo", "AttributeError: 'str' object"),
                           ("bot.move('север')", "ValueError: Неизвестное направление")):
            with self.subTest(code):
                _, logs = self.run_code(code)
                error = [x[0] for x in logs if x[1] == "error"][0]
                self.assertIn(text, error)
                self.assertNotIn("[Python", error)

    def test_command_without_parentheses(self):
        api = {"bot": BotAPI, "office": OfficeAPI}
        code = "bot.take\nbot.x\nbot.take()\nf = bot.work\nif True:\n    bot.work\noffice.tasks\nbot.zzz"
        self.assertEqual(explain.missing_calls(ast.parse(code), api),
                         [(1, "bot.take"), (6, "bot.work"), (7, "office.tasks")])
        _, logs = self.run_code("bot.take", until="warn")
        self.assertIn(("Строка 1: bot.take без скобок ничего не делает. Нужны скобки: bot.take()", "warn"),
                      [x[:2] for x in logs])

    def test_miss_names_the_line_and_both_cells(self):
        w, logs = self.run_code("bot.move('left')\nbot.take()\nbot.move('up')\nbot.work()", until="warn")
        warn = [x[0] for x in logs if x[1] == "warn"]
        self.assertEqual(warn, ["Бот 1 (строка 4): Здесь нет стола. Я на (0, 3), стол «Документы» на (3, 2)"])
        self.assertEqual(w.bots[0].speech, "Здесь нет стола")          # над головой коротко

    def test_miss_in_a_named_window(self):
        _, logs = self.run_code("\nbot.deliver()", until="warn", name="main")
        self.assertIn("Бот 1 («main», строка 2): Я не у «Отправки» (13, 4). Я на (1, 4)", [x[0] for x in logs])

    def test_miss_without_a_program(self):
        w = make_world()
        logs = []
        w.log = lambda text, kind="info", *a: logs.append(text)
        self.assertFalse(do(w, w.bots[0], "take", None))
        self.assertEqual(logs, ["Бот 1: Я не у «Входящих» (0, 4). Я на (1, 4)"])

    def test_english(self):
        i18n.set_language("en")
        _, logs = self.run_code("bot.tke()")
        self.assertIn("there is no bot.tke. Did you mean bot.take()?", [x for x in logs if x[1] == "error"][0][0])


if __name__ == "__main__":
    unittest.main()
