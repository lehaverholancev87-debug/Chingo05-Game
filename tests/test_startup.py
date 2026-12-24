"""Игра не запустилась: понятная причина и что сделать, а не простыня ошибки."""
import ast
import contextlib
import io
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from office_game import i18n, startup

ROOT = pathlib.Path(__file__).resolve().parent.parent


class ExplainTest(unittest.TestCase):
    def tearDown(self):
        i18n.apply("ru")

    def said(self, e):
        title, steps = startup.explain(e)
        self.assertTrue(title and steps)
        return title + " " + " ".join(steps)

    def test_known_problems(self):
        for e, words in (
                (ImportError("No module named 'PIL'", name="PIL"), "Pillow"),
                (ImportError("No module named 'PySide6'", name="PySide6"), "requirements.txt"),
                (ImportError("DLL load failed while importing QtCore", name="PySide6.QtCore"), startup.VC_REDIST),
                (ImportError("No module named 'tkinter'", name="tkinter"), "Tkinter"),
                (ImportError("No module named 'office_game.qt'", name="office_game.qt"), "архив целиком"),
                (PermissionError(13, "Permission denied", "save.json"), "save.json"),
                (RuntimeError("что-то"), "--2d")):
            self.assertIn(words, self.said(e))
        with mock.patch.object(sys, "platform", "linux"):
            self.assertIn("libegl1", self.said(ImportError("libEGL.so.1: cannot open shared object file")))

    def test_old_python(self):
        self.assertIsNone(startup.old_python((3, 10)))
        self.assertIn("3.9", startup.old_python((3, 9, 1))[0])

    def test_old_python_can_read_the_hint(self):
        """Подсказку о версии должен прочитать и сам старый Python."""
        for f in ("main.py", "office_game/__init__.py", "office_game/startup.py", "office_game/paths.py", "office_game/i18n.py",
                  "office_game/english.py"):
            ast.parse((ROOT / f).read_text(encoding="utf-8"), feature_version=(3, 8))

    def test_failed_writes_the_log_and_speaks_the_system_language(self):
        with tempfile.TemporaryDirectory() as d:
            log, err = os.path.join(d, "error.log"), io.StringIO()
            with mock.patch.object(startup, "LOG", log), contextlib.redirect_stderr(err), \
                    mock.patch.object(startup, "own_console", lambda: False), \
                    mock.patch.object(i18n, "system_locale", lambda: "en_US"):
                try:
                    raise RuntimeError("boom")
                except RuntimeError as e:
                    self.assertEqual(startup.failed(e), 1)
            self.assertIn("What to do:", err.getvalue())
            self.assertNotIn("Traceback", err.getvalue())
            self.assertIn("RuntimeError: boom", pathlib.Path(log).read_text(encoding="utf-8"))

    def test_console_without_russian_letters(self):
        raw = io.BytesIO()
        console = io.TextIOWrapper(raw, encoding="ascii", write_through=True)
        with mock.patch.object(sys, "stderr", console), \
                mock.patch.object(startup, "own_console", lambda: False):
            startup.show("Привет, main.py")
        self.assertIn(b"main.py", raw.getvalue())


class MainTest(unittest.TestCase):
    def test_main_without_the_game_folder(self):
        with tempfile.TemporaryDirectory() as d:
            shutil.copy(ROOT / "main.py", d)
            r = subprocess.run([sys.executable, "main.py"], cwd=d, capture_output=True, encoding="utf-8",
                               env={**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONPATH": ""}, timeout=60)
        self.assertEqual(r.returncode, 1)
        self.assertIn("office_game", r.stderr)
        self.assertNotIn("Traceback", r.stderr)


if __name__ == "__main__":
    unittest.main()
