"""Отрисовка офиса через Pillow: сглаживание, тени, анимация, офис растёт вместе с рангом."""

import math
import os
import random
from functools import lru_cache

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from . import config as C

SS = 3                      # суперсэмплинг спрайтов
BS = 2                      # суперсэмплинг фона
CELL = C.CELL
LEFT = 24                   # поле под номера строк
WALL = 54                   # высота стены с окнами
STRIP = 18                  # плинтус с номерами столбцов
OX = LEFT
OY = WALL + STRIP
FLOOR_W = C.GRID_W * CELL
FLOOR_H = C.GRID_H * CELL
WIDTH = OX + FLOOR_W + 8
HEIGHT = OY + FLOOR_H + 8

SHORT = {"doc": "ДОК", "code": "КОД", "design": "ДИЗ", "ai": "ИИ"}


def cx(x):
    return OX + x * CELL


def cy(y):
    return OY + y * CELL


def cell_at(px_, py_):
    x = int((px_ - OX) // CELL)
    y = int((py_ - OY) // CELL)
    if 0 <= x < C.GRID_W and 0 <= y < C.GRID_H and px_ >= OX and py_ >= OY:
        return x, y
    return None


# ------------------------------------------------------------------ утилиты
def rgb(h, a=255):
    h = h.lstrip("#")
    if len(h) == 3:
        h = "".join(ch * 2 for ch in h)
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), a


def mix(a, b, t):
    ca, cb = rgb(a), rgb(b)
    return "#%02x%02x%02x" % tuple(int(ca[i] + (cb[i] - ca[i]) * t) for i in range(3))


def lighten(c, t):
    return mix(c, "#ffffff", t)


def darken(c, t):
    return mix(c, "#000000", t)


def rgba(c, a):
    return rgb(c, int(a))


_FONT_FILES = {
    True: ["segoeuib.ttf", "arialbd.ttf", "DejaVuSans-Bold.ttf"],
    False: ["segoeui.ttf", "arial.ttf", "DejaVuSans.ttf"],
}


@lru_cache(maxsize=None)
def font(size, bold=True):
    fonts_dir = os.path.join(os.environ.get("WINDIR", "C:\\Windows"), "Fonts")
    for name in _FONT_FILES[bold]:
        for path in (os.path.join(fonts_dir, name), name):
            try:
                return ImageFont.truetype(path, size)
            except OSError:
                pass
    return ImageFont.load_default(size)


def scaler(s):
    return lambda *v: tuple(int(round(x * s)) for x in v)


def grad(img, box, top, bottom, radius=0, horizontal=False):
    """Градиентная фигура (скруглённый прямоугольник) поверх img."""
    x0, y0, x1, y1 = [int(round(v)) for v in box]
    w, h = max(1, x1 - x0), max(1, y1 - y0)
    t, b = rgb(top), rgb(bottom)
    n = w if horizontal else h
    strip = Image.new("RGBA", (n, 1) if horizontal else (1, n))
    px = strip.load()
    for i in range(n):
        k = i / max(1, n - 1)
        col = tuple(int(t[j] + (b[j] - t[j]) * k) for j in range(3)) + (255,)
        if horizontal:
            px[i, 0] = col
        else:
            px[0, i] = col
    g = strip.resize((w, h), Image.BILINEAR)
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, w - 1, h - 1), radius=radius, fill=255)
    g.putalpha(mask)
    img.alpha_composite(g, (x0, y0))


def overlay(img, paint, blur=0):
    """Полупрозрачный слой: paint(draw) рисует на нём, затем слой смешивается с img."""
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    paint(ImageDraw.Draw(layer))
    if blur:
        layer = layer.filter(ImageFilter.GaussianBlur(blur))
    img.alpha_composite(layer)


def down(img, w, h):
    return img.resize((w, h), Image.LANCZOS)


# ------------------------------------------------------------------ темы
THEMES = [
    {"floor": "concrete", "fa": "#7a7d82", "fb": "#6f7277", "wall": ("#94604a", "#6f4430"), "brick": True,
     "trim": "#3b2a22", "label": "#e8d6c8", "windows": 2, "win_w": 96, "sky": ("#8fc3ee", "#dbeefc"),
     "city": 0, "rug": None, "decor": ["boxes", "clock", "lamp"]},
    {"floor": "carpet", "fa": "#4d586d", "fb": "#485367", "wall": ("#d8dde4", "#b5bdc9"), "brick": False,
     "trim": "#5b6473", "label": "#e6eaf0", "windows": 2, "win_w": 120, "sky": ("#78b6ee", "#d2e9fc"),
     "city": 0, "rug": None, "decor": ["plant", "board", "clock"]},
    {"floor": "wood", "fa": "#bb8d5f", "fb": "#a97b4f", "wall": ("#f0e7d8", "#d8cab2"), "brick": False,
     "trim": "#6b4a30", "label": "#f3e7d6", "windows": 3, "win_w": 112, "sky": ("#6aaee8", "#cfe7fb"),
     "city": 1, "rug": "#8a3c3c", "decor": ["plant", "clock", "board", "plant"]},
    {"floor": "parquet", "fa": "#a3703f", "fb": "#8a5a30", "wall": ("#42536e", "#2f3c53"), "brick": False,
     "trim": "#1f2838", "label": "#cfd8e6", "windows": 3, "win_w": 120, "sky": ("#5d9fe0", "#c6e2fb"),
     "city": 2, "rug": "#2c4f78", "decor": ["plant", "logo", "clock", "plant"]},
    {"floor": "dark_carpet", "fa": "#383f4f", "fb": "#333a49", "wall": ("#27313f", "#1b2230"), "brick": False,
     "trim": "#c9a227", "label": "#e9d9a0", "windows": 4, "win_w": 124, "sky": ("#7b5cc7", "#f29b5c"),
     "city": 3, "rug": "#5c2a4c", "decor": ["plant", "logo", "clock", "plant", "plant"]},
    {"floor": "neon", "fa": "#151a26", "fb": "#191f2e", "wall": ("#121726", "#0a0e18"), "brick": False,
     "trim": "#2de2e6", "label": "#9ff6f8", "windows": 4, "win_w": 132, "sky": ("#070b22", "#2a1d5c"),
     "city": 4, "night": True, "rug": None, "decor": ["plant", "logo", "clock", "plant", "plant"]},
    {"floor": "marble", "fa": "#ece8e2", "fb": "#e0dad1", "wall": ("#2c221c", "#18120e"), "brick": False,
     "trim": "#d4af37", "label": "#f5df9a", "windows": 4, "win_w": 132, "sky": ("#ff8f63", "#ffd99c"),
     "city": 4, "rug": "#6b1f2a", "decor": ["trophy", "logo", "clock", "trophy", "plant"]},
]


# ================================================================== СПРАЙТЫ
DESK_OFF = 8      # спрайт стола выступает над клеткой на 8 px (монитор)
COFFEE_OFF = 16
TRAY_OFF = 4
BOT_W, BOT_H = 44, 56


@lru_cache(maxsize=None)
def desk_sprite(kind):
    w, h = CELL, CELL + DESK_OFF
    img = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    s = scaler(SS)
    color = C.TASK_TYPES[kind]["color"]
    o = DESK_OFF
    # тень
    overlay(img, lambda d: d.rounded_rectangle(s(4, o + 10, 50, o + 34), radius=4 * SS, fill=(0, 0, 0, 120)),
            blur=3 * SS)
    # кресло (за ботом)
    grad(img, s(16, o + 30, 36, o + 37), "#4a5163", "#363c4b", radius=3 * SS)
    d = ImageDraw.Draw(img)
    d.ellipse(s(15, o + 34, 37, o + 46), fill=rgb("#2b303c"))
    # столешница
    grad(img, s(3, o + 6, 49, o + 26), "#a7774e", "#8a5f3b", radius=3 * SS)
    grad(img, s(3, o + 24, 49, o + 31), "#6a4529", "#4e321e", radius=2 * SS)
    d = ImageDraw.Draw(img)
    d.rectangle(s(3, o + 24, 49, o + 25.5), fill=rgb(color))          # цветная кромка
    d.line(s(5, o + 7, 47, o + 7), fill=rgb("#c4936a"), width=SS)      # блик
    # монитор
    d.rectangle(s(24, o + 4, 28, o + 12), fill=rgb("#4b505c"))
    d.rounded_rectangle(s(19, o + 11, 33, o + 14), radius=SS, fill=rgb("#5c6270"))
    d.rounded_rectangle(s(12, 0, 40, 18 - 0), radius=2 * SS, fill=rgb("#15181f"))
    # клавиатура и мышь
    d.rounded_rectangle(s(16, o + 15, 35, o + 21), radius=SS, fill=rgb("#d5d9df"))
    for i in range(5):
        d.line(s(18 + i * 3.5, o + 17, 19.5 + i * 3.5, o + 17), fill=rgb("#9aa1ab"), width=SS)
        d.line(s(18 + i * 3.5, o + 19, 19.5 + i * 3.5, o + 19), fill=rgb("#9aa1ab"), width=SS)
    d.ellipse(s(38, o + 15, 42, o + 21), fill=rgb("#d5d9df"))
    # кружка или бумаги
    if kind in ("doc", "design"):
        d.rectangle(s(5, o + 10, 12, o + 19), fill=rgb("#f4f4f0"))
        d.rectangle(s(6, o + 9, 13, o + 18), fill=rgb("#ffffff"))
        for i in range(3):
            d.line(s(7.5, o + 11.5 + i * 2, 11.5, o + 11.5 + i * 2), fill=rgb("#b9c0cc"), width=SS)
    else:
        d.ellipse(s(6, o + 11, 12, o + 17), fill=rgb("#f0f0f0"))
        d.ellipse(s(7, o + 12, 11, o + 16), fill=rgb("#5b3a24"))
        d.arc(s(10, o + 12, 14, o + 16), -90, 90, fill=rgb("#f0f0f0"), width=SS)
    return down(img, w, h)


SCREEN_BOX = (14, 2, 38, 16)   # экран монитора внутри спрайта стола


@lru_cache(maxsize=None)
def tray_sprite(kind):
    """kind: 'in' или 'out'."""
    w, h = CELL, CELL + TRAY_OFF
    img = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    s = scaler(SS)
    o = TRAY_OFF
    if kind == "in":
        top, bot, inner, rim = "#4a8fe4", "#24539a", "#142f5a", "#8cc4ff"
    else:
        top, bot, inner, rim = "#46c97a", "#1f7a45", "#0f3d24", "#9cf0bd"
    overlay(img, lambda d: d.rounded_rectangle(s(5, o + 10, 49, o + 50), radius=6 * SS, fill=(0, 0, 0, 130)),
            blur=3 * SS)
    grad(img, s(3, o + 2, 49, o + 46), top, bot, radius=7 * SS)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle(s(3, o + 2, 49, o + 46), radius=7 * SS, outline=rgb(rim), width=SS)
    d.rounded_rectangle(s(7, o + 6, 45, o + 42), radius=5 * SS, fill=rgb(inner))
    if kind == "out":
        grad(img, s(16, o + 13, 36, o + 33), "#ffe27a", "#d99a1f", radius=10 * SS)
        d = ImageDraw.Draw(img)
        d.ellipse(s(16, o + 13, 36, o + 33), outline=rgb("#fff1b0"), width=SS)
        d.text(s(26, o + 23.5), "$", font=font(15 * SS), fill=rgb("#8a5a00"), anchor="mm")
        d.rounded_rectangle(s(12, o + 37, 40, o + 39), radius=SS, fill=rgb("#2f8f57"))
    overlay(img, lambda d: d.rounded_rectangle(s(6, o + 3, 46, o + 9), radius=3 * SS, fill=(255, 255, 255, 45)))
    return down(img, w, h)


@lru_cache(maxsize=None)
def coffee_sprite():
    w, h = CELL, CELL + COFFEE_OFF
    img = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    s = scaler(SS)
    overlay(img, lambda d: d.rounded_rectangle(s(10, 20, 44, 62), radius=5 * SS, fill=(0, 0, 0, 130)), blur=3 * SS)
    grad(img, s(10, 2, 42, 58), "#6b7280", "#30353f", radius=6 * SS)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle(s(10, 2, 42, 58), radius=6 * SS, outline=rgb("#8b93a1"), width=SS)
    grad(img, s(14, 6, 38, 15), "#b5532f", "#7a3216", radius=2 * SS)
    d = ImageDraw.Draw(img)
    d.text(s(26, 10.5), "КОФЕ", font=font(6 * SS), fill=rgb("#ffe3cf"), anchor="mm")
    d.ellipse(s(15, 18, 19, 22), fill=rgb("#57e389"))
    d.ellipse(s(21, 18, 25, 22), fill=rgb("#ffb347"))
    d.rounded_rectangle(s(29, 18, 37, 22), radius=SS, fill=rgb("#1b1f27"))
    d.rounded_rectangle(s(15, 26, 37, 50), radius=3 * SS, fill=rgb("#15181e"))
    d.rectangle(s(23, 26, 29, 30), fill=rgb("#444b57"))
    d.rounded_rectangle(s(21, 38, 31, 48), radius=2 * SS, fill=rgb("#f4efe8"))
    d.ellipse(s(21, 37, 31, 41), fill=rgb("#6b4024"))
    d.arc(s(29, 40, 34, 46), -90, 90, fill=rgb("#f4efe8"), width=SS)
    d.rounded_rectangle(s(13, 50, 39, 54), radius=SS, fill=rgb("#4b525e"))
    overlay(img, lambda d: d.rounded_rectangle(s(12, 3, 18, 56), radius=3 * SS, fill=(255, 255, 255, 30)))
    return down(img, w, h)


@lru_cache(maxsize=None)
def folder_sprite(kind, big=False):
    w, h = (13, 10) if big else (9, 7)
    img = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    s = scaler(SS)
    col = C.TASK_TYPES[kind]["color"]
    d = ImageDraw.Draw(img)
    d.rounded_rectangle(s(0, 0, w * 0.45, 3), radius=SS, fill=rgb(darken(col, 0.25)))
    d.rectangle(s(1.2, 1.2, w - 1.2, h - 2), fill=rgb("#ffffff"))
    grad(img, s(0, 2, w, h), lighten(col, 0.15), darken(col, 0.2), radius=SS)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle(s(0, 2, w, h), radius=SS, outline=rgb(darken(col, 0.45)), width=max(1, SS // 2))
    return down(img, w, h)


@lru_cache(maxsize=None)
def check_sprite():
    w = 9
    img = Image.new("RGBA", (w * SS, w * SS), (0, 0, 0, 0))
    s = scaler(SS)
    d = ImageDraw.Draw(img)
    d.ellipse(s(0, 0, w - 0.5, w - 0.5), fill=rgb("#2fbf62"), outline=rgb("#ffffff"), width=SS)
    d.line(s(2.3, 4.6, 3.9, 6.2, 6.7, 2.8), fill=rgb("#ffffff"), width=int(1.4 * SS), joint="curve")
    return down(img, w, w)


@lru_cache(maxsize=None)
def coin_sprite():
    w = 9
    img = Image.new("RGBA", (w * SS, w * SS), (0, 0, 0, 0))
    s = scaler(SS)
    grad(img, s(0, 0, w, w), "#fff0a0", "#d99a1f", radius=int(w * SS / 2))
    ImageDraw.Draw(img).ellipse(s(0.5, 0.5, w - 0.5, w - 0.5), outline=rgb("#a86d00"), width=SS)
    return down(img, w, w)


@lru_cache(maxsize=None)
def bot_sprite(color, eyes, ex, ey, light, error):
    """eyes: open | closed | tired; (ex, ey) — куда смотрит; light — цвет лампочки."""
    w, h = BOT_W, BOT_H
    img = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    s = scaler(SS)
    # тень
    overlay(img, lambda d: d.ellipse(s(9, 47, 35, 55), fill=(0, 0, 0, 120)), blur=2 * SS)
    d = ImageDraw.Draw(img)
    # ножки-колёса
    d.rounded_rectangle(s(12, 43, 19, 52), radius=2 * SS, fill=rgb("#23262e"))
    d.rounded_rectangle(s(25, 43, 32, 52), radius=2 * SS, fill=rgb("#23262e"))
    # ручки
    arm = darken(color, 0.25)
    d.rounded_rectangle(s(3, 28, 9, 39), radius=3 * SS, fill=rgb(arm))
    d.rounded_rectangle(s(35, 28, 41, 39), radius=3 * SS, fill=rgb(arm))
    # корпус
    outline = "#ff4d4d" if error else darken(color, 0.45)
    d.rounded_rectangle(s(6.5, 15.5, 37.5, 47.5), radius=11 * SS, fill=rgb(outline))
    grad(img, s(8, 17, 36, 46), lighten(color, 0.3), darken(color, 0.18), radius=10 * SS)
    # антенна
    d = ImageDraw.Draw(img)
    d.line(s(22, 17, 22, 9), fill=rgb(darken(color, 0.5)), width=int(1.6 * SS))
    overlay(img, lambda dd: dd.ellipse(s(16, 2, 28, 14), fill=rgba(light, 120)), blur=2 * SS)
    d = ImageDraw.Draw(img)
    d.ellipse(s(19, 5, 25, 11), fill=rgb(light), outline=rgb(lighten(light, 0.5)), width=max(1, SS // 2))
    # лицо-экран
    d.rounded_rectangle(s(11, 21, 33, 35), radius=5 * SS, fill=rgb("#121620"))
    eye = "#ff6b6b" if error else ("#8a9bb0" if eyes == "tired" else "#7ff3ff")
    ox, oy = ex * 1.8, ey * 1.4
    for x0 in (15, 25):
        if eyes == "open":
            overlay(img, lambda dd, x0=x0: dd.rounded_rectangle(
                s(x0 - 1 + ox, 23 + oy, x0 + 5 + ox, 32 + oy), radius=2 * SS, fill=rgba(eye, 110)), blur=SS * 1.5)
            d = ImageDraw.Draw(img)
            d.rounded_rectangle(s(x0 + ox, 24.5 + oy, x0 + 4 + ox, 30.5 + oy), radius=2 * SS, fill=rgb(eye))
        elif eyes == "tired":
            d.rounded_rectangle(s(x0 + ox, 28 + oy, x0 + 4 + ox, 30 + oy), radius=SS, fill=rgb(eye))
        else:
            d.line(s(x0 + ox, 28 + oy, x0 + 4 + ox, 28 + oy), fill=rgb(eye), width=int(1.3 * SS))
    # блик
    overlay(img, lambda dd: dd.ellipse(s(10, 17.5, 22, 22.5), fill=(255, 255, 255, 80)))
    # панель на животе
    d = ImageDraw.Draw(img)
    d.rounded_rectangle(s(15, 38, 29, 43), radius=2 * SS, fill=rgb(darken(color, 0.3)))
    return down(img, w, h)


@lru_cache(maxsize=256)
def bubble_sprite(text):
    f = font(11 * SS)
    d0 = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    x0, y0, x1, y1 = d0.textbbox((0, 0), text, font=f)
    tw, th = (x1 - x0) / SS, (y1 - y0) / SS
    w, h = int(tw + 18), int(th + 18)
    img = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    s = scaler(SS)
    body = (2, 2, w - 2, h - 8)
    overlay(img, lambda d: d.rounded_rectangle(s(body[0], body[1] + 1.5, body[2], body[3] + 1.5),
                                               radius=7 * SS, fill=(0, 0, 0, 90)), blur=1.5 * SS)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle(s(*body), radius=7 * SS, fill=rgb("#ffffff"))
    d.polygon(s(w / 2 - 5, h - 9, w / 2 + 5, h - 9, w / 2, h - 2), fill=rgb("#ffffff"))
    d.text(s(w / 2, (body[1] + body[3]) / 2), text, font=f, fill=rgb("#1d2230"), anchor="mm")
    return down(img, w, h)


@lru_cache(maxsize=None)
def clock_face(trim):
    w = 30
    img = Image.new("RGBA", (w * SS, w * SS), (0, 0, 0, 0))
    s = scaler(SS)
    overlay(img, lambda d: d.ellipse(s(2, 4, w - 1, w + 1), fill=(0, 0, 0, 110)), blur=2 * SS)
    d = ImageDraw.Draw(img)
    d.ellipse(s(1, 1, w - 2, w - 2), fill=rgb(trim))
    d.ellipse(s(3, 3, w - 4, w - 4), fill=rgb("#fbfbf7"))
    c = (w - 1) / 2
    for i in range(12):
        a = i * math.pi / 6
        r1, r2 = (9.5, 11.5) if i % 3 == 0 else (10.5, 11.5)
        d.line(s(c + r1 * math.cos(a), c + r1 * math.sin(a), c + r2 * math.cos(a), c + r2 * math.sin(a)),
               fill=rgb("#333"), width=SS)
    return down(img, w, w)


# ================================================================== ФОН
class Background:
    def __init__(self, theme_index, empty_slots):
        self.theme = THEMES[theme_index]
        self.seed = 1234 + theme_index
        self.decor_pos = {}
        big = Image.new("RGBA", (WIDTH * BS, HEIGHT * BS), rgb("#14161c"))
        self._floor(big)
        self._wall(big)
        self._slots(big, empty_slots)
        self._labels(big)
        self.image = down(big, WIDTH, HEIGHT).convert("RGB")

    # --- пол ---
    def _floor(self, img):
        t = self.theme
        b = scaler(BS)
        rnd = random.Random(self.seed)
        x0, y0 = OX, OY
        d = ImageDraw.Draw(img)
        d.rectangle(b(x0, y0, x0 + FLOOR_W, y0 + FLOOR_H), fill=rgb(t["fa"]))
        kind = t["floor"]
        fa, fb = t["fa"], t["fb"]

        def cells():
            for yy in range(C.GRID_H):
                for xx in range(C.GRID_W):
                    yield xx, yy, cx(xx), cy(yy)

        if kind == "concrete":
            for xx, yy, px_, py_ in cells():
                d.rectangle(b(px_, py_, px_ + CELL, py_ + CELL), fill=rgb(mix(fa, fb, rnd.random())))

            def paint(dd):
                for _ in range(26):
                    sx, sy = rnd.uniform(x0, x0 + FLOOR_W), rnd.uniform(y0, y0 + FLOOR_H)
                    r = rnd.uniform(8, 26)
                    dd.ellipse(b(sx - r, sy - r * 0.6, sx + r, sy + r * 0.6), fill=(30, 30, 30, rnd.randint(14, 30)))
                for _ in range(9):
                    pts = [(rnd.uniform(x0, x0 + FLOOR_W), rnd.uniform(y0, y0 + FLOOR_H))]
                    for _ in range(5):
                        pts.append((pts[-1][0] + rnd.uniform(-14, 14), pts[-1][1] + rnd.uniform(-10, 10)))
                    dd.line([b(*p) for p in pts], fill=(35, 35, 38, 90), width=BS)
            overlay(img, paint, blur=0)
            self._seams(img, (0, 0, 0, 55), (255, 255, 255, 18))

        elif kind == "carpet":
            for xx, yy, px_, py_ in cells():
                d.rectangle(b(px_, py_, px_ + CELL, py_ + CELL), fill=rgb(fa if (xx + yy) % 2 else fb))

            def paint(dd):
                for _ in range(5000):
                    sx, sy = rnd.uniform(x0, x0 + FLOOR_W), rnd.uniform(y0, y0 + FLOOR_H)
                    c = (255, 255, 255, 14) if rnd.random() < 0.5 else (0, 0, 0, 22)
                    dd.point(b(sx, sy), fill=c)
            overlay(img, paint)
            self._seams(img, (0, 0, 0, 45), None)

        elif kind == "wood":
            ph = CELL / 2
            for row in range(C.GRID_H * 2):
                py_ = y0 + row * ph
                xx = x0 - rnd.uniform(0, 120)
                while xx < x0 + FLOOR_W:
                    L = rnd.uniform(90, 170)
                    col = mix(fa, fb, rnd.random())
                    a, bb = max(xx, x0), min(xx + L, x0 + FLOOR_W)
                    if bb - a < 2:
                        xx += L
                        continue
                    d.rectangle(b(a, py_, bb, py_ + ph), fill=rgb(col))
                    for _ in range(3):
                        gy = py_ + rnd.uniform(3, ph - 3)
                        d.line(b(a + 2, gy, bb - 2, gy + rnd.uniform(-1, 1)), fill=rgb(darken(col, 0.08)), width=BS)
                    d.line(b(bb, py_, bb, py_ + ph), fill=rgb(darken(fa, 0.35)), width=BS)
                    xx += L
                d.line(b(x0, py_, x0 + FLOOR_W, py_), fill=rgb(darken(fa, 0.3)), width=BS)
            self._seams(img, (0, 0, 0, 30), None)

        elif kind == "parquet":
            q = CELL / 2
            for row in range(C.GRID_H * 2):
                for col in range(C.GRID_W * 2):
                    px_, py_ = x0 + col * q, y0 + row * q
                    vertical = (row + col) % 2 == 0
                    for i in range(3):
                        c = mix(fa, fb, rnd.random())
                        if vertical:
                            box = (px_ + i * q / 3, py_, px_ + (i + 1) * q / 3, py_ + q)
                        else:
                            box = (px_, py_ + i * q / 3, px_ + q, py_ + (i + 1) * q / 3)
                        d.rectangle(b(*box), fill=rgb(c), outline=rgb(darken(fa, 0.3)), width=1)
            overlay(img, lambda dd: dd.rectangle(b(x0, y0, x0 + FLOOR_W, y0 + FLOOR_H), fill=(255, 220, 170, 14)))
            self._seams(img, (0, 0, 0, 45), None)

        elif kind == "dark_carpet":
            def paint(dd):
                step = CELL / 2
                for i in range(-C.GRID_H * 2, C.GRID_W * 2 + C.GRID_H * 2):
                    xa = x0 + i * step
                    dd.line(b(xa, y0, xa + FLOOR_H, y0 + FLOOR_H), fill=(255, 255, 255, 10), width=BS)
                    dd.line(b(xa, y0 + FLOOR_H, xa + FLOOR_H, y0), fill=(255, 255, 255, 10), width=BS)
                for _ in range(4000):
                    sx, sy = rnd.uniform(x0, x0 + FLOOR_W), rnd.uniform(y0, y0 + FLOOR_H)
                    dd.point(b(sx, sy), fill=(0, 0, 0, 30))
            overlay(img, paint)
            self._seams(img, (0, 0, 0, 50), (201, 162, 39, 14))

        elif kind == "neon":
            for xx, yy, px_, py_ in cells():
                d.rectangle(b(px_, py_, px_ + CELL, py_ + CELL), fill=rgb(fa if (xx + yy) % 2 else fb))

            def glow(dd):
                for i in range(C.GRID_W + 1):
                    dd.line(b(cx(i), y0, cx(i), y0 + FLOOR_H), fill=(45, 226, 230, 150), width=2 * BS)
                for j in range(C.GRID_H + 1):
                    dd.line(b(x0, cy(j), x0 + FLOOR_W, cy(j)), fill=(200, 80, 255, 120), width=2 * BS)
            overlay(img, glow, blur=4 * BS)
            self._seams(img, (45, 226, 230, 90), None)

        elif kind == "marble":
            for xx, yy, px_, py_ in cells():
                d.rectangle(b(px_, py_, px_ + CELL, py_ + CELL), fill=rgb(mix(fa, fb, rnd.random())))

            def veins(dd):
                for _ in range(40):
                    pts = [(rnd.uniform(x0, x0 + FLOOR_W), rnd.uniform(y0, y0 + FLOOR_H))]
                    ang = rnd.uniform(0, math.pi)
                    for _ in range(8):
                        ang += rnd.uniform(-0.5, 0.5)
                        pts.append((pts[-1][0] + math.cos(ang) * 12, pts[-1][1] + math.sin(ang) * 12))
                    dd.line([b(*p) for p in pts], fill=(110, 105, 100, rnd.randint(30, 70)), width=BS)
            overlay(img, veins, blur=0.6 * BS)
            self._seams(img, (212, 175, 55, 120), None)

        # ковёр
        if t["rug"]:
            r = t["rug"]
            box = (cx(2) + 12, cy(3) + 12, cx(12) - 12, cy(6) - 12)
            overlay(img, lambda dd: dd.rounded_rectangle(b(box[0], box[1] + 3, box[2], box[3] + 4),
                                                         radius=8 * BS, fill=(0, 0, 0, 90)), blur=4 * BS)
            grad(img, b(*box), lighten(r, 0.08), darken(r, 0.12), radius=8 * BS)
            d = ImageDraw.Draw(img)
            d.rounded_rectangle(b(box[0] + 7, box[1] + 7, box[2] - 7, box[3] - 7), radius=5 * BS,
                                outline=rgb(lighten(r, 0.45)), width=2 * BS)
            d.rounded_rectangle(b(box[0] + 12, box[1] + 12, box[2] - 12, box[3] - 12), radius=4 * BS,
                                outline=rgb(lighten(r, 0.25)), width=BS)
            mx, my = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
            d.polygon(b(mx - 40, my, mx, my - 18, mx + 40, my, mx, my + 18), outline=rgb(lighten(r, 0.4)),
                      width=2 * BS)

        # тень от стены на полу
        def wall_shadow(dd):
            for i in range(14):
                dd.line(b(x0, y0 + i, x0 + FLOOR_W, y0 + i), fill=(0, 0, 0, int(90 * (1 - i / 14) ** 2)), width=BS)
        overlay(img, wall_shadow)
        d = ImageDraw.Draw(img)
        d.rectangle(b(x0 - 1, y0 - 1, x0 + FLOOR_W + 1, y0 + FLOOR_H + 1), outline=rgb(darken(t["trim"], 0.2)),
                    width=2 * BS)

    def _seams(self, img, dark, light):
        b = scaler(BS)

        def paint(dd):
            for i in range(1, C.GRID_W):
                dd.line(b(cx(i), OY, cx(i), OY + FLOOR_H), fill=dark, width=BS)
                if light:
                    dd.line(b(cx(i) + 1, OY, cx(i) + 1, OY + FLOOR_H), fill=light, width=BS)
            for j in range(1, C.GRID_H):
                dd.line(b(OX, cy(j), OX + FLOOR_W, cy(j)), fill=dark, width=BS)
                if light:
                    dd.line(b(OX, cy(j) + 1, OX + FLOOR_W, cy(j) + 1), fill=light, width=BS)
        overlay(img, paint)

    # --- стена ---
    def _wall(self, img):
        t = self.theme
        b = scaler(BS)
        rnd = random.Random(self.seed + 7)
        x0, x1 = OX, OX + FLOOR_W
        grad(img, b(x0, 0, x1, WALL), t["wall"][0], t["wall"][1])
        if t.get("brick"):
            def bricks(dd):
                bh, bw = 9, 26
                for row in range(int(WALL / bh) + 1):
                    off = (row % 2) * bw / 2
                    yy = row * bh
                    dd.line(b(x0, yy, x1, yy), fill=(40, 20, 12, 120), width=BS)
                    xx = x0 - off
                    while xx < x1:
                        dd.line(b(xx, yy, xx, yy + bh), fill=(40, 20, 12, 120), width=BS)
                        if rnd.random() < 0.25:
                            dd.rectangle(b(max(x0, xx + 1), yy + 1, min(x1, xx + bw - 1), yy + bh - 1),
                                         fill=(255, 200, 170, 18))
                        xx += bw
            overlay(img, bricks)

        # окна и декор
        n, ww = t["windows"], t["win_w"]
        decor = t["decor"]
        gap = (FLOOR_W - n * ww) / (n + 1)
        windows = [x0 + gap + i * (ww + gap) for i in range(n)]
        for wx in windows:
            self._window(img, wx, 7, ww, WALL - 13)
        gaps = [x0 + gap / 2 + i * (ww + gap) for i in range(n + 1)]
        for i, item in enumerate(decor[: len(gaps)]):
            self._decor(img, item, gaps[i], gap)

        # плинтус
        d = ImageDraw.Draw(img)
        grad(img, b(x0, WALL, x1, WALL + STRIP), t["trim"], darken(t["trim"], 0.4))
        d = ImageDraw.Draw(img)
        d.line(b(x0, WALL, x1, WALL), fill=rgb(lighten(t["trim"], 0.35)), width=BS)

    def _window(self, img, x, y, w, h):
        t = self.theme
        b = scaler(BS)
        rnd = random.Random(int(x))
        overlay(img, lambda dd: dd.rectangle(b(x - 3, y - 2, x + w + 3, y + h + 5), fill=(0, 0, 0, 90)), blur=2 * BS)
        frame = "#e9edf2" if not t.get("night") else "#30364a"
        d = ImageDraw.Draw(img)
        d.rectangle(b(x - 3, y - 3, x + w + 3, y + h + 3), fill=rgb(frame))
        grad(img, b(x, y, x + w, y + h), t["sky"][0], t["sky"][1])
        night = t.get("night")
        # облака или звёзды
        def sky(dd):
            if night:
                for _ in range(int(w / 5)):
                    sx, sy = rnd.uniform(x, x + w), rnd.uniform(y, y + h * 0.6)
                    dd.point(b(sx, sy), fill=(255, 255, 255, rnd.randint(120, 255)))
            else:
                for _ in range(2):
                    cx_, cy_ = rnd.uniform(x + 10, x + w - 10), rnd.uniform(y + 5, y + h * 0.45)
                    for k in range(4):
                        r = rnd.uniform(3, 6)
                        dd.ellipse(b(cx_ + k * 4 - r, cy_ - r * 0.7, cx_ + k * 4 + r, cy_ + r * 0.7),
                                   fill=(255, 255, 255, 200))
        overlay(img, sky, blur=0.5 * BS)
        # город
        if t["city"]:
            def city(dd):
                xx = x
                layers = [(0.55, 90), (0.8, 170)] if t["city"] >= 2 else [(0.8, 130)]
                for depth, alpha in layers:
                    xx = x
                    base = "#1b2233" if night else ("#3b4a66" if depth < 0.7 else "#2a3550")
                    while xx < x + w:
                        bw = rnd.uniform(6, 14)
                        bh = rnd.uniform(0.25, 0.4 + 0.12 * t["city"]) * h * depth
                        dd.rectangle(b(xx, y + h - bh, min(x + w, xx + bw), y + h), fill=rgba(base, alpha + 60))
                        if night or t["city"] >= 3:
                            for wy in range(int(y + h - bh + 3), int(y + h - 2), 4):
                                for wx in range(int(xx + 2), int(min(x + w, xx + bw) - 1), 3):
                                    if rnd.random() < 0.35:
                                        dd.point(b(wx, wy), fill=(255, 225, 140, 220))
                        xx += bw + rnd.uniform(0, 3)
            overlay(img, city)
        # блик на стекле и рама
        overlay(img, lambda dd: dd.polygon(b(x + w * 0.15, y, x + w * 0.35, y, x + w * 0.1, y + h, x - 0, y + h),
                                           fill=(255, 255, 255, 35)))
        d = ImageDraw.Draw(img)
        d.line(b(x + w / 2, y, x + w / 2, y + h), fill=rgb(frame), width=2 * BS)
        d.line(b(x, y + h * 0.45, x + w, y + h * 0.45), fill=rgb(frame), width=2 * BS)
        d.rectangle(b(x - 5, y + h + 2, x + w + 5, y + h + 5), fill=rgb(lighten(frame, 0.2)))

    def _decor(self, img, item, center, gap):
        t = self.theme
        b = scaler(BS)
        x = center
        if item == "clock":
            self.decor_pos["clock"] = (int(x - 15), 10)
        elif item == "plant":
            overlay(img, lambda dd: dd.ellipse(b(x - 11, WALL + 9, x + 11, WALL + 16), fill=(0, 0, 0, 90)),
                    blur=2 * BS)
            grad(img, b(x - 8, WALL - 4, x + 8, WALL + 13), "#c46a3c", "#8a4322", radius=3 * BS)

            def leaves(dd):
                rnd = random.Random(int(x))
                for k in range(9):
                    a = -math.pi / 2 + rnd.uniform(-1.1, 1.1)
                    L = rnd.uniform(12, 22)
                    ex, ey = x + math.cos(a) * L, WALL - 3 + math.sin(a) * L
                    dd.line(b(x, WALL - 2, ex, ey), fill=rgb("#2f7d3a"), width=4 * BS)
                    dd.ellipse(b(ex - 4, ey - 3, ex + 4, ey + 3), fill=rgb("#46a656" if k % 2 else "#3a9148"))
            overlay(img, leaves)
        elif item == "lamp":
            d = ImageDraw.Draw(img)
            d.line(b(x, 0, x, 14), fill=rgb("#222"), width=BS)
            d.polygon(b(x - 8, 20, x + 8, 20, x + 4, 13, x - 4, 13), fill=rgb("#3d3d3d"))
            overlay(img, lambda dd: dd.ellipse(b(x - 14, 16, x + 14, 34), fill=(255, 230, 150, 90)), blur=4 * BS)
        elif item == "boxes":
            for i, (bx, by, bw, bh) in enumerate([(-16, 26, 18, 16), (0, 30, 16, 12), (-9, 14, 15, 12)]):
                grad(img, b(x + bx, WALL - 42 + by, x + bx + bw, WALL - 42 + by + bh), "#c99a62", "#9c7243",
                     radius=BS)
                d = ImageDraw.Draw(img)
                d.line(b(x + bx + bw / 2, WALL - 42 + by, x + bx + bw / 2, WALL - 42 + by + bh),
                       fill=rgb("#e2c48f"), width=2 * BS)
        elif item == "board":
            w = min(gap - 10, 60)
            d = ImageDraw.Draw(img)
            d.rectangle(b(x - w / 2 - 2, 9, x + w / 2 + 2, 39), fill=rgb("#8a8f99"))
            d.rectangle(b(x - w / 2, 11, x + w / 2, 37), fill=rgb("#fbfbf8"))
            rnd = random.Random(int(x))
            for i in range(3):
                yy = 15 + i * 7
                d.line(b(x - w / 2 + 4, yy, x - w / 2 + 4 + rnd.uniform(15, w - 10), yy),
                       fill=rgb(["#3d7fd6", "#d9534f", "#2fbf62"][i]), width=BS)
            for i, col in enumerate(["#ffe066", "#ff9ecb", "#9be7ff"]):
                d.rectangle(b(x + w / 2 - 10 - i * 9, 29, x + w / 2 - 3 - i * 9, 36), fill=rgb(col))
        elif item == "logo":
            w = min(gap - 8, 70)
            grad(img, b(x - w / 2, 12, x + w / 2, 36), darken(t["trim"], 0.1), darken(t["trim"], 0.45),
                 radius=4 * BS)
            d = ImageDraw.Draw(img)
            d.text(b(x, 20), "БОТ", font=font(9 * BS), fill=rgb("#ffffff"), anchor="mm")
            d.text(b(x, 30), "ОФИС", font=font(7 * BS), fill=rgb(lighten(t["trim"], 0.6)), anchor="mm")
        elif item == "trophy":
            grad(img, b(x - 9, 14, x + 9, 30), "#fff0a0", "#c99419", radius=6 * BS)
            d = ImageDraw.Draw(img)
            d.rectangle(b(x - 2, 29, x + 2, 36), fill=rgb("#c99419"))
            d.rectangle(b(x - 7, 36, x + 7, 40), fill=rgb("#5a3d1e"))
            d.arc(b(x - 14, 16, x - 4, 26), 90, 270, fill=rgb("#e6b93a"), width=2 * BS)
            d.arc(b(x + 4, 16, x + 14, 26), -90, 90, fill=rgb("#e6b93a"), width=2 * BS)
            d.text(b(x, 21), "1", font=font(9 * BS), fill=rgb("#8a5a00"), anchor="mm")

    def _slots(self, img, empty_slots):
        b = scaler(BS)

        def paint(dd):
            for (x, y) in empty_slots:
                x0, y0 = cx(x) + 7, cy(y) + 7
                x1, y1 = cx(x + 1) - 7, cy(y + 1) - 7
                for k in range(0, int(x1 - x0), 6):
                    dd.line(b(x0 + k, y0, min(x1, x0 + k + 3), y0), fill=(255, 255, 255, 50), width=BS)
                    dd.line(b(x0 + k, y1, min(x1, x0 + k + 3), y1), fill=(255, 255, 255, 50), width=BS)
                for k in range(0, int(y1 - y0), 6):
                    dd.line(b(x0, y0 + k, x0, min(y1, y0 + k + 3)), fill=(255, 255, 255, 50), width=BS)
                    dd.line(b(x1, y0 + k, x1, min(y1, y0 + k + 3)), fill=(255, 255, 255, 50), width=BS)
                dd.text(b((x0 + x1) / 2, (y0 + y1) / 2), "+", font=font(14 * BS), fill=(255, 255, 255, 45),
                        anchor="mm")
        overlay(img, paint)

    def _labels(self, img):
        t = self.theme
        b = scaler(BS)
        d = ImageDraw.Draw(img)
        f = font(9 * BS)
        for i in range(C.GRID_W):
            d.text(b(cx(i) + CELL / 2, WALL + STRIP / 2 + 0.5), str(i), font=f, fill=rgb(t["label"]), anchor="mm")
        for j in range(C.GRID_H):
            d.text(b(LEFT / 2, cy(j) + CELL / 2), str(j), font=f, fill=rgb("#6b7489"), anchor="mm")

        def pill(text, x, y, col):
            ff = font(8 * BS)
            tb = d.textbbox((0, 0), text, font=ff)
            w = (tb[2] - tb[0]) / BS + 12
            overlay(img, lambda dd: dd.rounded_rectangle(b(x - w / 2, y - 7, x + w / 2, y + 7), radius=7 * BS,
                                                         fill=rgba(col, 235)))
            ImageDraw.Draw(img).text(b(x, y), text, font=ff, fill=rgb("#ffffff"), anchor="mm")

        ix, iy = C.INBOX_POS
        pill("ВХОДЯЩИЕ", cx(ix) + CELL / 2 + 6, cy(iy) - 7, "#2a62b0")
        ox_, oy_ = C.OUTBOX_POS
        pill("ОТПРАВКА", cx(ox_) + CELL / 2 - 6, cy(oy_) - 7, "#22834a")


# ================================================================== РЕНДЕР
class Renderer:
    def __init__(self):
        self._bg_key = None
        self._bg = None
        self._vignette = self._make_vignette()

    @staticmethod
    def _make_vignette():
        w, h = WIDTH // 4, HEIGHT // 4
        m = Image.new("L", (w, h), 0)
        px = m.load()
        for y in range(h):
            for x in range(w):
                dx, dy = (x - w / 2) / (w / 2), (y - h / 2) / (h / 2)
                v = max(0.0, (dx * dx + dy * dy) ** 0.5 - 0.65)
                px[x, y] = int(min(1.0, v * 1.6) ** 1.6 * 120)
        m = m.resize((WIDTH, HEIGHT), Image.BILINEAR)
        black = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 255))
        black.putalpha(m)
        return black

    def _background(self, world):
        empty = tuple(C.DESK_SLOTS[len(world.desks):])
        key = (world.rank_index, empty)
        if key != self._bg_key:
            self._bg = Background(min(world.rank_index, len(THEMES) - 1), empty)
            self._bg_key = key
        return self._bg

    def render(self, world, frac, hover=None):
        """Вызывать под world.lock. Возвращает RGB-картинку офиса."""
        bg = self._background(world)
        frame = bg.image.copy()
        d = ImageDraw.Draw(frame, "RGBA")
        tick = world.tick
        t = tick + frac
        theme = bg.theme

        self._clock(frame, d, bg, theme, world)

        if hover:
            hx, hy = hover
            d.rounded_rectangle((cx(hx) + 2, cy(hy) + 2, cx(hx + 1) - 2, cy(hy + 1) - 2), radius=6,
                                fill=(255, 255, 255, 26), outline=(255, 255, 255, 120), width=2)

        # объекты и боты сортируем по глубине
        items = []
        items.append((C.INBOX_POS[1] + 0.5, 0, lambda: self._inbox(frame, d, world, t)))
        items.append((C.OUTBOX_POS[1] + 0.5, 0, lambda: self._outbox(frame, d, world, t)))
        items.append((C.COFFEE_POS[1] + 0.5, 0, lambda: self._coffee(frame, d, world, t)))
        for desk in world.desks:
            items.append((desk.y + 0.5, 0, lambda desk=desk: self._desk(frame, d, desk, t)))
        for bot in world.bots:
            bx, by, dirv, prog = self._bot_pos(bot, frac)
            items.append((by + 0.6, 1, lambda b=bot, bx=bx, by=by, dv=dirv, pr=prog:
                          self._bot(frame, d, world, b, bx, by, dv, pr, t)))
        items.sort(key=lambda it: (it[0], it[1]))
        for _, _, fn in items:
            fn()

        # облачка
        for bot in world.bots:
            if bot.speech and bot.speech_until > tick:
                bx, by, _, _ = self._bot_pos(bot, frac)
                spr = bubble_sprite(bot.speech)
                x = int(cx(bx) + CELL / 2 - spr.width / 2)
                y = int(cy(by) + CELL - 4 - BOT_H - spr.height + 8)
                frame.paste(spr, (x, y), spr)

        self._floaters(frame, d, world, t)
        frame.paste(self._vignette, (0, 0), self._vignette)
        if world.banner and world.banner[1] > tick:
            self._banner(frame, world.banner[0], world.banner[1] - t)
        return frame

    # --- части ---
    def _clock(self, frame, d, bg, theme, world):
        pos = bg.decor_pos.get("clock")
        if not pos:
            return
        face = clock_face(theme["trim"])
        frame.paste(face, pos, face)
        c = (pos[0] + 14.5, pos[1] + 14.5)
        secs = world.tick / C.TICKS_PER_SEC
        m_ang = secs / 60 * 2 * math.pi - math.pi / 2
        h_ang = secs / 720 * 2 * math.pi - math.pi / 2
        d.line((c[0], c[1], c[0] + math.cos(h_ang) * 6, c[1] + math.sin(h_ang) * 6), fill=(30, 30, 30, 255), width=2)
        d.line((c[0], c[1], c[0] + math.cos(m_ang) * 9, c[1] + math.sin(m_ang) * 9), fill=(30, 30, 30, 255), width=1)
        d.ellipse((c[0] - 1.5, c[1] - 1.5, c[0] + 1.5, c[1] + 1.5), fill=(200, 40, 40, 255))

    def _inbox(self, frame, d, world, t):
        x, y = C.INBOX_POS
        spr = tray_sprite("in")
        X, Y = cx(x), cy(y) - TRAY_OFF
        frame.paste(spr, (X, Y), spr)
        for i, task in enumerate(world.inbox[:16]):
            col, row = i % 4, i // 4
            f = folder_sprite(task.kind)
            frame.paste(f, (X + 9 + col * 9, Y + TRAY_OFF + 33 - row * 7), f)
        full = len(world.inbox) >= C.INBOX_CAPACITY
        txt = f"{len(world.inbox)}/{C.INBOX_CAPACITY}"
        col = (255, 110, 110, 255) if full else (220, 228, 240, 230)
        d.text((X + CELL / 2, cy(y) + CELL + 7), txt, font=font(10), fill=col, anchor="mm",
               stroke_width=2, stroke_fill=(0, 0, 0, 160))
        if full and int(t) // 10 % 2 == 0:
            d.rounded_rectangle((X + 2, Y + TRAY_OFF + 1, X + CELL - 2, Y + TRAY_OFF + 47), radius=8,
                                outline=(255, 90, 90, 200), width=2)

    def _outbox(self, frame, d, world, t):
        x, y = C.OUTBOX_POS
        spr = tray_sprite("out")
        X, Y = cx(x), cy(y) - TRAY_OFF
        recent = [f for f in world.floaters if world.tick - f["born"] < 14]
        if recent:
            age = (t - recent[-1]["born"]) / 14
            r = 18 + age * 22
            a = int(170 * (1 - age))
            c = (X + CELL / 2, Y + TRAY_OFF + 25)
            d.ellipse((c[0] - r, c[1] - r, c[0] + r, c[1] + r), outline=(255, 215, 80, max(0, a)), width=3)
        frame.paste(spr, (X, Y), spr)

    def _coffee(self, frame, d, world, t):
        x, y = C.COFFEE_POS
        spr = coffee_sprite()
        X, Y = cx(x), cy(y) - COFFEE_OFF
        frame.paste(spr, (X, Y), spr)
        drinking = any(b.cmd is not None and b.cmd.name == "drink" and b.cmd.result is None for b in world.bots)
        n, alpha = (5, 150) if drinking else (3, 70)
        for i in range(n):
            p = ((t * 0.04) + i / n) % 1.0
            sx = X + 26 + math.sin(p * 6 + i) * 3
            sy = Y + 38 - p * 26
            r = 2 + p * 4
            d.ellipse((sx - r, sy - r, sx + r, sy + r), fill=(255, 255, 255, int(alpha * (1 - p))))

    def _desk(self, frame, d, desk, t):
        X, Y = cx(desk.x), cy(desk.y) - DESK_OFF
        spr = desk_sprite(desk.kind)
        frame.paste(spr, (X, Y), spr)
        color = C.TASK_TYPES[desk.kind]["color"]
        sx0, sy0, sx1, sy1 = SCREEN_BOX
        box = (X + sx0, Y + sy0, X + sx1, Y + sy1)
        user = desk.user
        working = user is not None and user.cmd is not None and user.cmd.name == "work"
        if working:
            d.rectangle(box, fill=rgb(lighten(color, 0.15)))
            rnd = random.Random(int(t) // 3 + desk.x * 31 + desk.y)
            for i in range(4):
                ly = box[1] + 2 + i * 3
                lw = rnd.uniform(5, 18)
                ind = rnd.choice((0, 2, 4))
                d.line((box[0] + 2 + ind, ly, min(box[2] - 2, box[0] + 2 + ind + lw), ly),
                       fill=(255, 255, 255, 220), width=1)
            # свечение экрана
            d.ellipse((box[0] - 8, box[1] - 2, box[2] + 8, box[3] + 14), fill=rgba(color, 40))
            c = user.cmd
            p = 1 - c.left / c.total
            bx0, by0 = X + 6, cy(desk.y) + CELL - 6
            d.rounded_rectangle((bx0, by0, X + CELL - 6, by0 + 5), radius=2, fill=(10, 12, 16, 220))
            d.rounded_rectangle((bx0, by0, bx0 + max(4, (CELL - 12) * p), by0 + 5), radius=2, fill=rgba(color, 255))
        else:
            d.rectangle(box, fill=rgb(darken(color, 0.62)))
            d.text(((box[0] + box[2]) / 2, (box[1] + box[3]) / 2 + 0.5), SHORT[desk.kind], font=font(8),
                   fill=rgba(lighten(color, 0.3), 255), anchor="mm")

    def _bot_pos(self, b, frac):
        c = b.cmd
        if c is not None and c.result is None:
            if c.name == "move" and c.data:
                fx, fy, tx, ty = c.data
                p = min(1.0, max(0.0, (c.total - c.left + frac) / c.total))
                return fx + (tx - fx) * p, fy + (ty - fy) * p, (tx - fx, ty - fy), p
            if c.name == "work":
                return float(b.x), float(b.y), (0, -1), None
        return float(b.x), float(b.y), (0, 0), None

    def _bot(self, frame, d, world, b, bx, by, dirv, prog, t):
        c = b.cmd
        working = c is not None and c.name == "work" and c.result is None
        tired = b.energy <= 0
        blink = (int(t) + b.id * 37) % 90 < 3
        eyes = "closed" if blink else ("tired" if tired else "open")
        if b.error:
            light = "#ff5a5a"
        elif working:
            light = "#5dff8f"
        elif c is not None and c.name == "drink":
            light = "#ffb347"
        else:
            light = "#7cc4ff"
        spr = bot_sprite(b.color, eyes, dirv[0], dirv[1], light, b.error)
        bounce = 0.0
        if prog is not None:
            bounce = -abs(math.sin(prog * math.pi)) * 3
        elif working:
            bounce = math.sin(t * 0.7 + b.id) * 1.2
        else:
            bounce = math.sin(t * 0.12 + b.id * 1.7) * 0.8
        X = int(round(cx(bx) + CELL / 2 - BOT_W / 2))
        Y = int(round(cy(by) + CELL - 3 - BOT_H + bounce))
        frame.paste(spr, (X, Y), spr)
        # номер
        d.text((X + BOT_W / 2, Y + 40.5), str(b.id), font=font(8), fill=(255, 255, 255, 235), anchor="mm")
        # задача в руках
        if b.task is not None:
            f = folder_sprite(b.task.kind, big=True)
            fx, fy = X + BOT_W - 13, Y + 26
            frame.paste(f, (fx, fy), f)
            if b.task.done:
                ck = check_sprite()
                frame.paste(ck, (fx + 7, fy - 5), ck)
        # энергия
        mx = world.max_energy
        e = max(0.0, min(1.0, b.energy / mx)) if mx else 0
        col = (76, 194, 122, 255) if e > 0.5 else ((224, 176, 80, 255) if e > 0.2 else (255, 90, 90, 255))
        ex0, ey0 = X + 10, Y + BOT_H - 1
        d.rounded_rectangle((ex0, ey0, ex0 + 24, ey0 + 4), radius=2, fill=(10, 12, 16, 200))
        if e > 0:
            d.rounded_rectangle((ex0, ey0, ex0 + max(3, 24 * e), ey0 + 4), radius=2, fill=col)
        if tired:
            for i, s in enumerate(("z", "Z")):
                p = ((t * 0.03) + i * 0.5) % 1
                d.text((X + 6 - p * 4, Y + 12 - p * 10), s, font=font(9 + i * 2),
                       fill=(200, 220, 255, int(230 * (1 - p))), anchor="mm")
        if working and int(t) % 8 < 4:
            d.text((X + BOT_W / 2, Y + 2), "•••", font=font(8), fill=(255, 255, 255, 160), anchor="mm")

    def _floaters(self, frame, d, world, t):
        coin = coin_sprite()
        for f in world.floaters:
            age = t - f["born"]
            k = age / 40
            if k >= 1:
                continue
            X = cx(f["x"]) + CELL / 2
            Y = cy(f["y"])
            rnd = random.Random(f["born"])
            if age < 22:
                for _ in range(6):
                    ang = rnd.uniform(-math.pi * 0.95, -math.pi * 0.05)
                    sp = rnd.uniform(1.0, 2.0)
                    px_ = X + math.cos(ang) * sp * age * 1.4
                    py_ = Y + 20 + math.sin(ang) * sp * age * 1.8 + 0.12 * age * age
                    frame.paste(coin, (int(px_ - 4), int(py_ - 4)), coin)
            alpha = int(255 * (1 - max(0.0, k - 0.6) / 0.4))
            r, g, bb, _ = rgb(f["color"])
            d.text((X - 8, Y - 8 - age * 0.9), f["text"], font=font(14), fill=(r, g, bb, alpha), anchor="rm",
                   stroke_width=3, stroke_fill=(15, 18, 24, alpha))

    def _banner(self, frame, text, left):
        a = min(1.0, left / 12)
        band = Image.new("RGBA", (WIDTH, 70), (0, 0, 0, 0))
        bd = ImageDraw.Draw(band)
        for i in range(70):
            k = 1 - abs(i - 35) / 35
            bd.line((0, i, WIDTH, i), fill=(10, 12, 20, int(210 * min(1, k * 2.2) * a)))
        bd.text((WIDTH / 2, 35), text, font=font(26), fill=(255, 214, 77, int(255 * a)), anchor="mm",
                stroke_width=3, stroke_fill=(60, 35, 0, int(255 * a)))
        y = (HEIGHT - 70) // 2
        frame.paste(band, (0, y), band)
