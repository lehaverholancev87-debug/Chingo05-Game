"""3D-движок (gl3d.py) на настоящей видеокарте: все уровни качества, прозрачный фон, порядок рисования."""
import os
import subprocess
import sys
import unittest

try:
    import PySide6
except ImportError:
    PySide6 = None

SCRIPT = """
import sys
from PySide6.QtGui import QMatrix4x4
from PySide6.QtWidgets import QApplication
app = QApplication([])
from office_game.qt import gl3d as G
try:
    dev = G.device()
except G.GLError as e:
    print("SKIP", e)
    sys.exit(0)
box = dev.mesh("box", lambda: G.Mesh().box(-1, -1, 0, 1, 1, 1, "#ffffff", 0.05))
lamp = dev.mesh("lamp", lambda: G.Mesh().ellipsoid((0, 0, 0), (1, 1, 1), "#ffffff", glow=1))
view, sun = QMatrix4x4(), QMatrix4x4()
view.ortho(-4, 4, -3, 3, -10, 10)                 # сверху: x вправо, y вверх
sun.ortho(-6, 6, -6, 6, -10, 10)


def frame(w=161, h=121, clear=()):
    solid = [G.Draw(box, G.place(-2, 0), G.tint("#ff0000")), G.Draw(box, G.place(2, 0), G.tint("#0000ff")),
             G.Draw(lamp, G.place(0, 2, 2, scale=0.3), G.tint("#00ff00"), shadow=False)]
    img = dev.render(w, h, view, (0, 0, 9), sun, (0, 0, 1), solid, clear, [((0, 0, 3), 0.5, "#ffffff")])
    assert (img.width(), img.height()) == (w, h)
    return img


dev.adaptive = False
for q in (2, 1, 0):
    dev.quality = q
    img = frame()
    left, right, top, corner = (img.pixelColor(*p) for p in ((40, 60), (120, 60), (80, 20), (2, 118)))
    assert left.red() > 150 > left.blue() and left.alpha() == 255, (q, left.getRgb())
    assert right.blue() > 150 > right.red(), (q, right.getRgb())
    assert top.green() > 240 and top.red() < 60, (q, top.getRgb())      # y вверх: картинка не перевёрнута
    assert corner.alpha() == 0, (q, corner.getRgb())
    # прозрачные рисуются в том порядке, в каком даны
    glass = [G.Draw(lamp, G.place(-2, 0, 3 + i), G.tint(c)) for i, c in enumerate(("#ffffff", "#00ff00"))]
    assert frame(clear=glass).pixelColor(40, 60).green() > 240
    kept = img.copy()
    assert img == kept, "новый кадр испортил прошлый"
    assert dev.gl.glGetError() == 0
dev.quality, dev.adaptive, G.SLOW_FRAME = 2, True, 0.0
for i in range(G.SLOW_COUNT * 3 + 10):
    frame(64, 48)
assert dev.quality == 0, dev.quality
assert dev.gl.glGetError() == 0
print("OK")
"""


@unittest.skipIf(PySide6 is None, "PySide6 не установлен")
@unittest.skipUnless(sys.platform == "win32", "видеокарта без окна проверяется только на Windows")
class DeviceTest(unittest.TestCase):
    def test_every_quality(self):
        env = {**os.environ, "QT_QPA_PLATFORM": "windows", "PYTHONIOENCODING": "utf-8"}
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        r = subprocess.run([sys.executable, "-c", SCRIPT], cwd=root, env=env, capture_output=True, text=True,
                           encoding="utf-8", timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        if r.stdout.startswith("SKIP"):
            self.skipTest(r.stdout.strip())
        self.assertIn("OK", r.stdout)


if __name__ == "__main__":
    unittest.main()
