"""Снимок офиса для карточек фона в «Кастомизации».

    python design/looks/make_office.py

Пишет office_game/looks/office.png. Нужна видеокарта, поэтому, как и роботы (make.py), снимок готовится заранее."""

import math
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from PySide6.QtGui import QImage, QPainter                              # noqa: E402

from office_game.engine import World                                    # noqa: E402
from office_game.qt import app as A                                     # noqa: E402
from office_game.qt.office_3d import Office3DRenderer                   # noqa: E402

OUT = ROOT / "office_game" / "looks"


def office(r):
    """Офис без фона: на карточках он стоит перед каждым фоном, как в игре."""
    w, k = World(None), 1.0
    r.moments.on = False
    x0, y0, x1, y1 = r.room
    k = 520 / (x1 - x0)
    img = QImage(520, math.ceil((y1 - y0) * k), QImage.Format_ARGB32_Premultiplied)
    img.fill(0)
    p = QPainter(img)
    p.scale(k, k)
    p.translate(-x0, -y0)
    r.dt = 1.0
    r._track_desks(w, 5.0)
    r._track_desks(w, 9.0)
    solid, clear, lights, _ = r._scene(w, 1.0, 9.0, 9.0, None)
    r._draw_scene(p, solid, clear, lights)
    p.end()
    assert img.save(str(OUT / "office.png"))


if __name__ == "__main__":
    A.setup_qapp([])
    office(Office3DRenderer())
