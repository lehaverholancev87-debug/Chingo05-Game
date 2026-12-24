"""Где лежат сохранения: из исходников рядом с игрой, в готовой сборке — в профиле игрока."""
import os
import pathlib
import tempfile
import unittest
from unittest import mock

from office_game import paths, startup

ROOT = pathlib.Path(__file__).resolve().parent.parent


class PathsTest(unittest.TestCase):
    def test_sources_keep_files_next_to_the_game(self):
        self.assertEqual(pathlib.Path(paths.data_dir()), ROOT)

    def test_build_keeps_files_in_the_profile(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(paths, "FROZEN", True), \
                mock.patch.dict(os.environ, {"LOCALAPPDATA": d}):
            self.assertEqual(paths.data_dir(), os.path.join(d, "BotOffice"))
            self.assertTrue(os.path.isdir(os.path.join(d, "BotOffice")))

    def test_build_does_not_advise_pip(self):
        with mock.patch.object(startup, "FROZEN", True):
            for e in (ImportError("DLL load failed", name="PySide6.QtCore"), RuntimeError("boom")):
                text = " ".join(startup.explain(e)[1])
                self.assertIn("BotOffice.exe", text)
                self.assertNotIn("pip", text)


if __name__ == "__main__":
    unittest.main()
