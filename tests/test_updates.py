"""Проверка новой версии (updates.py). В интернет тесты не ходят."""
import io
import json
import unittest
from unittest import mock

from office_game import updates as U


class UpdatesTest(unittest.TestCase):
    def answer(self, body):
        return mock.patch.object(U.urllib.request, "urlopen", return_value=io.BytesIO(body))

    def test_version_is_a_number(self):
        self.assertIsNotNone(U.parse(U.VERSION))
        self.assertFalse(U.VERSION.startswith("v"))

    def test_newer(self):
        self.assertEqual(U.newer("v1.6", "1.5"), "1.6")
        self.assertEqual(U.newer("v1.10", "1.9"), "1.10")       # числа, а не строки
        self.assertEqual(U.newer("v1.5.1", "1.5"), "1.5.1")
        for tag in ("v1.5", "v1.5.0", "v1.4", "v0.9.9", "", "v", "latest", "v2-beta", "v2\n", None, 2):
            self.assertIsNone(U.newer(tag, "1.5"), tag)

    def test_check(self):
        with self.answer(json.dumps({"tag_name": "v99.0"}).encode()):
            self.assertEqual(U.check(), "99.0")
        with self.answer(json.dumps({"tag_name": "v" + U.VERSION}).encode()):
            self.assertIsNone(U.check())

    def test_bad_answers_are_silent(self):
        for body in (b"", b"<html>", b"[]", b"{}", b'{"tag_name": 5}', b"\xff\xfe"):
            with self.answer(body):
                self.assertIsNone(U.check(), body)
        for e in (OSError("нет сети"), TimeoutError(), ValueError()):
            with mock.patch.object(U.urllib.request, "urlopen", side_effect=e):
                self.assertIsNone(U.check())

    def test_check_later_calls_back_only_with_news(self):
        for version, calls in (("9.9", ["9.9"]), (None, [])):
            got = []
            with mock.patch.object(U, "check", return_value=version):
                U.check_later(got.append).join(5)
            self.assertEqual(got, calls)
        with mock.patch.object(U, "check", return_value="9.9"):
            U.check_later(mock.Mock(side_effect=RuntimeError)).join(5)      # окно уже закрыли


if __name__ == "__main__":
    unittest.main()
