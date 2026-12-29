"""Палитры интерфейса: обычные цвета не меняются, а текст читается в каждой."""

import json
import os
import subprocess
import sys
import tempfile
import unittest

from office_game.qt import palettes
from office_game.qt import theme as T
from office_game.qt.settings import SPEC

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def light(color):
    out = 0.0
    for i, k in ((1, 0.2126), (3, 0.7152), (5, 0.0722)):
        v = int(color[i:i + 2], 16) / 255
        out += k * (v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4)
    return out


def contrast(a, b):
    a, b = sorted((light(a), light(b)), reverse=True)
    return (a + 0.05) / (b + 0.05)


class PaletteTest(unittest.TestCase):
    def test_text_is_readable(self):
        for name in palettes.PALETTES:
            c = T.colors(name)
            pairs = [(t, s) for t in ("TEXT", "MUTED") for s in ("CANVAS", "SURFACE", "SURFACE_2", "HEADER", "TERM_BAR")]
            pairs += [("TEXT", "SURFACE_3"), ("TEXT", "ACCENT_SOFT"), ("ACCENT", "SURFACE")]
            pairs += [("ON_ACCENT", a) for a in ("ACCENT", "ACCENT_HOVER", "ACCENT_PRESS")]
            pairs += [(t, "SURFACE") for t in ("GOOD", "WARN", "BAD", "MONEY")]
            for text, back in pairs:
                with self.subTest(name, text=text, back=back):
                    self.assertGreaterEqual(contrast(c[text], c[back]), 4.5)
            for text in ("fg", "comment", "keyword", "string"):
                self.assertGreaterEqual(contrast(c["EDITOR"][text], c["EDITOR"]["bg"]), 4.5, (name, text))

    def test_same_keys_everywhere(self):
        self.assertEqual(palettes.PALETTES[palettes.DEFAULT], {})
        self.assertEqual(set(palettes.NAMES), set(palettes.PALETTES))
        self.assertEqual(SPEC["palette"], (palettes.DEFAULT, tuple(palettes.PALETTES)))
        self.assertEqual(len({tuple(c) for c in palettes.PALETTES.values()}), 2)
        for name, new in palettes.PALETTES.items():
            self.assertLessEqual(set(new), set(T.colors(palettes.DEFAULT)))
            self.assertLessEqual(set(new.get("EDITOR", ())), set(T.EDITOR))
            self.assertFalse({"TASK", "BOT_COLORS", "GOOD", "BAD"} & set(new), name)

    def test_night_is_the_original(self):
        self.assertEqual((T.PALETTE, T.CANVAS, T.SURFACE, T.ACCENT, T.TEXT, T.EDITOR["bg"]),
                         ("night", "#121528", "#262c47", "#3cc7b4", "#f1f3fb", "#0c0f1c"))

    def test_chosen_at_start(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "settings.json")
            env = {**os.environ, "BOTOFFICE_SETTINGS": path}
            env.pop("BOTOFFICE_PALETTE", None)
            for text, want in ((None, "night"), ("{oops", "night"), (json.dumps({"palette": "none"}), "night"),
                               (json.dumps({"palette": "rose"}), "rose")):
                if text is not None:
                    with open(path, "w", encoding="utf-8") as f:
                        f.write(text)
                out = subprocess.run([sys.executable, "-c", "from office_game.qt import theme as T; print(T.PALETTE, T.ACCENT)"],
                                     cwd=ROOT, env=env, capture_output=True, text=True, check=True).stdout.split()
                self.assertEqual(out, [want, T.colors(want)["ACCENT"]])


if __name__ == "__main__":
    unittest.main()
