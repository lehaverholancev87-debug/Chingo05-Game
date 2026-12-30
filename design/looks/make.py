"""Картинки роботов в шапках для вкладки «Кастомизация»: снимки 3D-моделей самой игры.

    python design/looks/make.py

Пишет в office_game/looks. Нужна видеокарта, поэтому снимки готовятся заранее, а не во время игры:
так карточки одинаковы и в 3D, и в плоском виде. Поменяли модель — запустите скрипт ещё раз."""

import math
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QRect, Qt                                    # noqa: E402
from PySide6.QtGui import QImage, QMatrix4x4, QPainter, QVector3D       # noqa: E402

from office_game import config as C                                     # noqa: E402
from office_game.qt import app as A                                     # noqa: E402
from office_game.qt import decor_3d as D, gl3d as G, models_3d as M, office as O     # noqa: E402
from office_game.qt.office_3d import Office3DRenderer, _tint            # noqa: E402
from office_game.qt.style import mix                                    # noqa: E402

OUT = ROOT / "office_game" / "looks"
W, H, SS = 240, 240, 4                  # размер снимка и во сколько раз крупнее он рисуется
SUN = (0.35, 0.75, 0.60)                # солнце справа спереди

# шапка: (высота середины кадра, сколько клеток в нём по высоте, поворот); остальным хватает FRAME
FRAMES = {"bot_wizard": (1.08, 1.16, 26), "bot_propeller": (0.98, 0.98, 26), "bot_crown": (0.90, 0.92, 26), "bot_cap": (0.86, 0.88, 38)}
FRAME = 0.86, 0.88, 26


def camera(at, turn, pitch, tall, dist=9.0):
    """Матрица кадра и глаз: смотрим в точку at, в кадр по высоте входит tall клеток."""
    a, b = math.radians(turn), math.radians(pitch)
    eye = [at[0] + dist * math.sin(a) * math.cos(b), at[1] + dist * math.cos(a) * math.cos(b), at[2] + dist * math.sin(b)]
    m = QMatrix4x4()
    m.scale(-1, 1, 1)                       # у игры ось y смотрит на зрителя: без этого кадр зеркальный
    m.perspective(math.degrees(2 * math.atan(tall / 2 / dist)), W / H, dist - 4, dist + 4)
    m.lookAt(QVector3D(*eye), QVector3D(*at), QVector3D(0, 0, 1))
    return m, eye


def sun_proj(at, r=1.5):
    n = math.sqrt(sum(v * v for v in SUN))
    m = QMatrix4x4()
    m.ortho(-r, r, -r, r, 1, 11)
    m.lookAt(QVector3D(*(at[i] + SUN[i] / n * 6 for i in range(3))), QVector3D(*at), QVector3D(0, 0, 1))
    return m


def shoot(r, name, at, turn, pitch, tall, solid):
    n = math.sqrt(sum(v * v for v in SUN))
    view, eye = camera(at, turn, pitch, tall)
    img = r.dev.render(W * SS, H * SS, view, eye, sun_proj(at), tuple(v / n for v in SUN), solid,
                       bounce="#a9a6c0")
    assert img is not None, "видеокарта не отвечает"
    img = img.scaled(W, H, Qt.IgnoreAspectRatio, Qt.SmoothTransformation).convertToFormat(QImage.Format_ARGB32)
    assert img.save(str(OUT / f"{name}.png")), name
    return img


def bot(r, key, color, name):
    m = G.place()
    head = G.place(0, 0, M.HEAD_Z, 0.0, on=m)
    px, pz = M.SHOULDER
    solid = [G.Draw(r._mesh("torso", color, 1, True), m, gloss=0.7),
             G.Draw(r._mesh("arm", -1, color), G.place(-px, 0, pz, on=m), gloss=0.7),
             G.Draw(r._mesh("arm", 1, color), G.place(px, 0, pz, on=m), gloss=0.7),
             G.Draw(r._mesh("head", color), head, gloss=0.9),
             G.Draw(r._mesh("eyes", "open"), G.place(0, 0, M.EYES_Z, on=head), _tint(O.EYE), shadow=False, gloss=0)]
    top = M.LAMP_Z
    if key in D.HATS:
        solid.append(G.Draw(r._mesh("hat", key), head, gloss=0.9 if key == "bot_crown" else 0.45))
        top = D.LAMP_Z.get(key, top)
        if key == "bot_propeller":
            solid.append(r._prop("propeller", G.place(0, 0, D.PROPELLER_Z, 0.35, on=head), gloss=0.6))
    solid.append(G.Draw(r._shape("glow"), G.place(0, 0, top, scale=0.047, on=head), _tint(mix(O.LIGHT_IDLE, "#ffffff", 0.25))))
    z, tall, turn = FRAMES.get(key, FRAME)
    return shoot(r, name, (0, 0, z), turn, 6, tall, solid)


def main():
    A.setup_qapp([])
    OUT.mkdir(exist_ok=True)
    r = Office3DRenderer()
    shots = []
    for i, color in enumerate(C.BOT_PALETTE):
        shots += [bot(r, v["key"], O.bot_color(color), f"{v['key']}_{i}") for v in C.LOOKS if v["group"] == "bot"]
    if len(sys.argv) > 1:                               # все снимки одним листом, чтобы посмотреть
        sheet = QImage(W * 6, H * math.ceil(len(shots) / 6), QImage.Format_ARGB32)
        sheet.fill(0xff22273f)
        p = QPainter(sheet)
        for i, s in enumerate(shots):
            p.drawImage(QRect(i % 6 * W, i // 6 * H, W, H), s)
        p.end()
        sheet.save(sys.argv[1])
    print(len(shots), "картинок в", OUT)


if __name__ == "__main__":
    main()
