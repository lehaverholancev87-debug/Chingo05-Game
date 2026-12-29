"""Отрисовка офиса через Pillow: светлый «чистый офис», мягкие тени, анимация,
офис становится богаче вместе с рангом. Цвета берутся из дизайн-системы theme.py."""

import math
import os
import random
from functools import lru_cache

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from . import config as C
from . import theme as T
from .i18n import data, language, tr

SS = 3                      # суперсэмплинг спрайтов
BS = 2                      # суперсэмплинг фона
CELL = C.CELL
LEFT = 24                   # поле под номера строк
WALL = 54                   # высота стены с окнами
STRIP = 18                  # плинтус с номерами столбцов
TOP = 3                     # отступ комнаты от верхнего края картинки
OX = LEFT
OY = WALL + STRIP
FLOOR_W = C.GRID_W * CELL
FLOOR_H = C.GRID_H * CELL
WIDTH = OX + FLOOR_W + 8
HEIGHT = OY + FLOOR_H + 8
ROOM_R = 12                 # радиус скругления комнаты

SHORT = data({"doc": "ДОК", "code": "КОД", "design": "ДИЗ", "ai": "ИИ"})

# Цвета, которых нет в theme.py (используются только в отрисовке офиса):
INK = "#2a3140"             # корпус монитора, визор робота, тёмные детали
STEEL = "#9aa3b1"           # ножки, стойки, металл
STEEL_LIGHT = "#c3cad4"     # светлый металл, поддоны
OUTLINE = "#d3d9e2"         # контур белых предметов на светлом полу
SHADE = (36, 48, 70)        # цвет мягких теней (холодный серо-синий, не чёрный)
EYE = "#8ef0ff"             # глаза робота
EYE_TIRED = "#93a1b5"
LIGHT_IDLE = "#5aa9ff"      # лампочка на антенне
LIGHT_WORK = "#3ddc84"
LIGHT_DRINK = "#f5a623"
COFFEE_BROWN = "#8a5a3c"
CARDBOARD = "#d9b07a"
LEAF, LEAF_DARK = "#5cb85c", "#3f9a4a"
SKY_CITY_FAR, SKY_CITY_NEAR = "#c6d4e5", "#a9bcd3"
# Цвета всплывающих надписей движка рассчитаны на тёмный фон; на светлом заменяем их.
FLOATER_COLORS = {"#ffd84d": "#b8860b", "#7dff9b": T.MONEY, "#ff9a7a": T.BAD}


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


def shade(a):
    return SHADE + (int(a),)


_FONT_FILES = {
    True: ["segoeuib.ttf", "arialbd.ttf", "DejaVuSans-Bold.ttf"],
    "semi": ["seguisb.ttf", "segoeuib.ttf", "arialbd.ttf", "DejaVuSans-Bold.ttf"],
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


def grad(img, box, top, bottom, radius=0, horizontal=False, clip_h=None):
    """Градиентная фигура (скруглённый прямоугольник) поверх img.
    clip_h — нарисовать только верхние clip_h пикселей фигуры."""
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
    md = ImageDraw.Draw(mask)
    md.rounded_rectangle((0, 0, w - 1, h - 1), radius=radius, fill=255)
    if clip_h is not None:
        md.rectangle((0, int(clip_h), w, h), fill=0)
    g.putalpha(mask)
    img.alpha_composite(g, (x0, y0))


def overlay(img, paint, blur=0):
    """Полупрозрачный слой: paint(draw) рисует на нём, затем слой смешивается с img."""
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    paint(ImageDraw.Draw(layer))
    if blur:
        layer = layer.filter(ImageFilter.GaussianBlur(blur))
    img.alpha_composite(layer)


def soft_shadow(img, s, box, radius, alpha=45, blur=3, ellipse=False):
    def paint(d):
        if ellipse:
            d.ellipse(s(*box), fill=shade(alpha))
        else:
            d.rounded_rectangle(s(*box), radius=radius * SS, fill=shade(alpha))
    overlay(img, paint, blur=blur * SS)


def down(img, w, h):
    return img.resize((w, h), Image.LANCZOS)


def bot_color(c):
    """Цвета ботов в сохранении — из config; на светлом полу берём пару из theme."""
    if c in C.BOT_COLORS:
        return T.BOT_COLORS[C.BOT_COLORS.index(c) % len(T.BOT_COLORS)]
    return c


# ------------------------------------------------------------------ темы
# Все темы светлые; каждая следующая богаче: больше окон, плотнее город, ковёр, декор.
SKY = ("#8ecbf3", "#e4f3fd")
THEMES = [
    {"name": "garage", "floor": "concrete", "fa": "#dedad3", "fb": "#d3cec6",
     "wall": ("#f1e9e0", "#e6dbcf"), "brick": True, "strip": "#f8f4ef", "accent": "#c98b55",
     "windows": 2, "win_w": 96, "sky": SKY, "city": 0, "rug": None,
     "decor": ["boxes", "clock", "lamp"]},
    {"name": "startup", "floor": "tiles", "fa": "#f3f5f7", "fb": "#e9edf1",
     "wall": ("#f8fafc", "#edf1f5"), "brick": False, "strip": "#ffffff", "accent": T.ACCENT,
     "windows": 2, "win_w": 120, "sky": SKY, "city": 0, "rug": None,
     "decor": ["plant", "board", "clock"]},
    {"name": "small", "floor": "wood", "fa": "#e8d2ae", "fb": "#dcc197",
     "wall": ("#fcf7f0", "#f2e9dc"), "brick": False, "strip": "#fffdf9", "accent": "#b98a55",
     "windows": 3, "win_w": 112, "sky": SKY, "city": 1, "rug": "#cfdcc9",
     "decor": ["plant", "clock", "board", "plant"]},
    {"name": "company", "floor": "parquet", "fa": "#e8d2b0", "fb": "#dfc49d",
     "wall": ("#f4f7fb", "#e7edf4"), "brick": False, "strip": "#ffffff", "accent": "#4a6fa5",
     "windows": 3, "win_w": 120, "sky": SKY, "city": 2, "rug": "#cddbee",
     "decor": ["plant", "logo", "clock", "plant"]},
    {"name": "corp", "floor": "carpet", "fa": "#dde0e5", "fb": "#d5d9df",
     "wall": ("#f5f8fb", "#e9eef3"), "brick": False, "glass": True, "strip": "#ffffff", "accent": "#6b7a90",
     "windows": 4, "win_w": 124, "sky": SKY, "city": 3, "rug": "#e4ddf0",
     "decor": ["plant", "logo", "clock", "plant", "plant"]},
    {"name": "tech", "floor": "tech", "fa": "#f8fafb", "fb": "#f2f6f7",
     "wall": ("#ffffff", "#f0f7f6"), "brick": False, "glass": True, "strip": "#ffffff", "accent": "#2fb5a8",
     "windows": 4, "win_w": 132, "sky": ("#93d8ee", "#e8f9f7"), "city": 4, "rug": None,
     "decor": ["plant", "logo", "clock", "plant", "plant"]},
    {"name": "top", "floor": "marble", "fa": "#f9f7f3", "fb": "#f0ece5",
     "wall": ("#fdfbf7", "#f4eee3"), "brick": False, "strip": "#fffdf8", "accent": "#d4a937",
     "windows": 4, "win_w": 132, "sky": ("#9ed2f5", "#fdebc8"), "city": 4, "rug": "#f2e7c9",
     "decor": ["trophy", "logo", "clock", "trophy", "plant"]},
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
    color = T.TASK[kind]
    o = DESK_OFF
    soft_shadow(img, s, (4, o + 12, 50, o + 35), 6, alpha=50, blur=3)
    # кресло (за ботом)
    d = ImageDraw.Draw(img)
    d.ellipse(s(15, o + 33, 37, o + 47), fill=rgb("#dfe3ea"), outline=rgb(STEEL_LIGHT), width=SS)
    d.rounded_rectangle(s(16, o + 28, 36, o + 37), radius=4 * SS, fill=rgb(lighten(color, 0.45)),
                        outline=rgb(lighten(color, 0.1)), width=SS)
    # столешница: белая, с цветной кромкой спереди
    d.rounded_rectangle(s(3, o + 20, 49, o + 31), radius=4 * SS, fill=rgb(color))
    d.rounded_rectangle(s(3, o + 20, 49, o + 31), radius=4 * SS, outline=rgb(darken(color, 0.12)), width=SS)
    grad(img, s(3, o + 6, 49, o + 28), "#ffffff", "#f1f4f8", radius=4 * SS)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle(s(3, o + 6, 49, o + 28), radius=4 * SS, outline=rgb(OUTLINE), width=SS)
    # монитор
    d.rounded_rectangle(s(24, o + 3, 28, o + 12), radius=SS, fill=rgb(STEEL))
    d.rounded_rectangle(s(19, o + 10, 33, o + 13), radius=SS, fill=rgb(STEEL_LIGHT))
    d.rounded_rectangle(s(12, 0, 40, 18), radius=3 * SS, fill=rgb(INK))
    # клавиатура и мышь
    d.rounded_rectangle(s(16, o + 14, 35, o + 20), radius=SS, fill=rgb("#ffffff"), outline=rgb(OUTLINE), width=SS)
    for i in range(5):
        for j in (16.5, 18.5):
            d.line(s(18 + i * 3.5, o + j, 19.5 + i * 3.5, o + j), fill=rgb(STEEL_LIGHT), width=SS)
    d.ellipse(s(38, o + 14, 42, o + 20), fill=rgb("#ffffff"), outline=rgb(OUTLINE), width=SS)
    # кружка или бумаги
    if kind in ("doc", "design"):
        d.rounded_rectangle(s(5, o + 10, 12, o + 19), radius=SS // 2, fill=rgb("#ffffff"),
                            outline=rgb(OUTLINE), width=SS)
        d.rounded_rectangle(s(6, o + 8.5, 13, o + 17.5), radius=SS // 2, fill=rgb("#ffffff"),
                            outline=rgb(OUTLINE), width=SS)
        for i in range(3):
            d.line(s(7.5, o + 11 + i * 2, 11.5, o + 11 + i * 2), fill=rgb(lighten(color, 0.35)), width=SS)
    else:
        d.ellipse(s(6, o + 11, 12, o + 17), fill=rgb("#ffffff"), outline=rgb(OUTLINE), width=SS)
        d.ellipse(s(7.3, o + 12.3, 10.7, o + 15.7), fill=rgb(COFFEE_BROWN))
        d.arc(s(10, o + 12, 14, o + 16), -90, 90, fill=rgb(OUTLINE), width=SS)
    return down(img, w, h)


SCREEN_BOX = (14, 2, 38, 16)   # экран монитора внутри спрайта стола


@lru_cache(maxsize=None)
def tray_sprite(kind):
    """kind: 'in' или 'out'."""
    w, h = CELL, CELL + TRAY_OFF
    img = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    s = scaler(SS)
    o = TRAY_OFF
    acc, soft = (T.ACCENT, T.ACCENT_SOFT) if kind == "in" else (T.GOOD, T.GOOD_SOFT)
    soft_shadow(img, s, (4, o + 8, 48, o + 50), 9, alpha=55, blur=3)
    d = ImageDraw.Draw(img)
    # корпус: цветное «дно» снизу (объём) и белая крышка
    d.rounded_rectangle(s(3, o + 4, 49, o + 48), radius=10 * SS, fill=rgb(acc))
    grad(img, s(3, o + 2, 49, o + 45), "#ffffff", "#f3f5f9", radius=10 * SS)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle(s(3, o + 2, 49, o + 45), radius=10 * SS, outline=rgb(mix(acc, "#ffffff", 0.55)), width=SS)
    d.rounded_rectangle(s(8, o + 7, 44, o + 40), radius=7 * SS, fill=rgb(soft),
                        outline=rgb(mix(acc, "#ffffff", 0.75)), width=SS)
    if kind == "out":
        grad(img, s(16, o + 12, 36, o + 32), "#ffe58a", T.GOLD, radius=10 * SS)
        d = ImageDraw.Draw(img)
        d.ellipse(s(16, o + 12, 36, o + 32), outline=rgb(darken(T.GOLD, 0.12)), width=SS)
        d.ellipse(s(18.5, o + 14.5, 33.5, o + 29.5), outline=rgb("#fff3c4"), width=SS)
        d.text(s(26, o + 22.5), "$", font=font(13 * SS), fill=rgb("#8a5a00"), anchor="mm")
        d.rounded_rectangle(s(14, o + 35, 38, o + 37), radius=SS, fill=rgb(mix(T.GOOD, "#ffffff", 0.35)))
    return down(img, w, h)


@lru_cache(maxsize=None)
def coffee_sprite():
    w, h = CELL, CELL + COFFEE_OFF
    img = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    s = scaler(SS)
    soft_shadow(img, s, (9, 22, 45, 62), 7, alpha=55, blur=3)
    grad(img, s(10, 2, 42, 58), "#ffffff", "#e9edf2", radius=7 * SS)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle(s(10, 2, 42, 58), radius=7 * SS, outline=rgb("#c9d0da"), width=SS)
    d.rounded_rectangle(s(14, 6, 38, 15), radius=3 * SS, fill=rgb(COFFEE_BROWN))
    d.text(s(26, 10.5), tr("КОФЕ"), font=font(6 * SS), fill=rgb("#fff3e6"), anchor="mm")
    d.ellipse(s(15, 18, 19, 22), fill=rgb(T.GOOD))
    d.ellipse(s(21, 18, 25, 22), fill=rgb(LIGHT_DRINK))
    d.rounded_rectangle(s(29, 18, 37, 22), radius=SS, fill=rgb(INK))
    d.rounded_rectangle(s(15, 26, 37, 50), radius=4 * SS, fill=rgb(INK))
    d.rounded_rectangle(s(22.5, 26, 29.5, 31), radius=SS, fill=rgb(STEEL))
    d.rounded_rectangle(s(21, 38, 31, 48), radius=2 * SS, fill=rgb("#ffffff"))
    d.ellipse(s(21.5, 37, 30.5, 41), fill=rgb(COFFEE_BROWN))
    d.arc(s(29, 40, 34, 46), -90, 90, fill=rgb("#ffffff"), width=SS)
    d.rounded_rectangle(s(13, 50, 39, 54), radius=2 * SS, fill=rgb(STEEL_LIGHT))
    overlay(img, lambda dd: dd.rounded_rectangle(s(12.5, 4, 16, 56), radius=2 * SS, fill=(255, 255, 255, 160)))
    return down(img, w, h)


@lru_cache(maxsize=None)
def folder_sprite(kind, big=False):
    w, h = (13, 10) if big else (9, 7)
    img = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    s = scaler(SS)
    col = T.TASK[kind]
    d = ImageDraw.Draw(img)
    d.rounded_rectangle(s(0.3, 0, w * 0.5, 3), radius=SS, fill=rgb(darken(col, 0.12)))
    d.rectangle(s(1.5, 1, w - 1.5, h - 2), fill=rgb("#ffffff"))
    grad(img, s(0, 2.2, w, h), lighten(col, 0.18), col, radius=int(1.5 * SS))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle(s(0, 2.2, w, h), radius=int(1.5 * SS), outline=rgb(darken(col, 0.3)), width=max(1, SS // 2))
    return down(img, w, h)


@lru_cache(maxsize=None)
def check_sprite():
    w = 10
    img = Image.new("RGBA", (w * SS, w * SS), (0, 0, 0, 0))
    s = scaler(SS)
    d = ImageDraw.Draw(img)
    d.ellipse(s(0, 0, w - 0.5, w - 0.5), fill=rgb(T.GOOD), outline=rgb("#ffffff"), width=int(1.2 * SS))
    d.line(s(2.7, 5.1, 4.3, 6.7, 7.2, 3.2), fill=rgb("#ffffff"), width=int(1.4 * SS), joint="curve")
    return down(img, w, w)


@lru_cache(maxsize=None)
def coin_sprite():
    w = 9
    img = Image.new("RGBA", (w * SS, w * SS), (0, 0, 0, 0))
    s = scaler(SS)
    grad(img, s(0, 0, w, w), "#ffe58a", T.GOLD, radius=int(w * SS / 2))
    ImageDraw.Draw(img).ellipse(s(0.5, 0.5, w - 0.5, w - 0.5), outline=rgb(darken(T.GOLD, 0.25)), width=SS)
    return down(img, w, w)


@lru_cache(maxsize=None)
def bot_sprite(color, eyes, ex, ey, light, error):
    """Белый округлый робот с цветным «шлемом» и руками.
    eyes: open | closed | tired; (ex, ey) — куда смотрит; light — цвет лампочки."""
    w, h = BOT_W, BOT_H
    img = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    s = scaler(SS)
    soft_shadow(img, s, (8, 47, 36, 55), 0, alpha=70, blur=1.6, ellipse=True)
    d = ImageDraw.Draw(img)
    # колёса
    for x0 in (12.5, 24.5):
        d.rounded_rectangle(s(x0, 42, x0 + 7, 52), radius=3 * SS, fill=rgb("#4a5263"))
        d.rounded_rectangle(s(x0 + 1.5, 43, x0 + 3, 50), radius=SS, fill=rgb("#6b7486"))
    # руки
    arm = darken(color, 0.08)
    for x0 in (2.5, 35.5):
        d.rounded_rectangle(s(x0, 27, x0 + 6, 39), radius=3 * SS, fill=rgb(arm),
                            outline=rgb(darken(color, 0.3)), width=SS)
    # антенна
    d.line(s(22, 15, 22, 8), fill=rgb(STEEL), width=int(1.6 * SS))
    overlay(img, lambda dd: dd.ellipse(s(16, 1, 28, 13), fill=rgba(light, 110)), blur=1.6 * SS)
    d = ImageDraw.Draw(img)
    d.ellipse(s(19, 4, 25, 10), fill=rgb(light), outline=rgb(darken(light, 0.2)), width=max(1, SS // 2))
    d.ellipse(s(20.2, 5, 22.2, 7), fill=rgb(lighten(light, 0.7)))
    # корпус: белый низ, цветной верх
    edge = T.BAD if error else darken(color, 0.32)
    d.rounded_rectangle(s(6.5, 13.5, 37.5, 47.5), radius=12 * SS, fill=rgb(edge))
    grad(img, s(8, 15, 36, 46), "#ffffff", "#e8ecf2", radius=11 * SS)
    grad(img, s(8, 15, 36, 46), lighten(color, 0.22), color, radius=11 * SS, clip_h=19 * SS)
    d = ImageDraw.Draw(img)
    d.line(s(8.5, 34, 35.5, 34), fill=rgb(darken(color, 0.15)), width=SS)
    # визор
    d.rounded_rectangle(s(11, 18, 33, 31), radius=5 * SS, fill=rgb(INK))
    eye = "#ff6b6b" if error else (EYE_TIRED if eyes == "tired" else EYE)
    ox, oy = ex * 1.8, ey * 1.3
    for x0 in (15, 25):
        if eyes == "open":
            overlay(img, lambda dd, x0=x0: dd.ellipse(
                s(x0 - 1.5 + ox, 20.5 + oy, x0 + 5.5 + ox, 29.5 + oy), fill=rgba(eye, 90)), blur=SS * 1.2)
            d = ImageDraw.Draw(img)
            d.rounded_rectangle(s(x0 + ox, 21.5 + oy, x0 + 4 + ox, 28 + oy), radius=2 * SS, fill=rgb(eye))
            d.ellipse(s(x0 + 0.8 + ox, 22.3 + oy, x0 + 2.2 + ox, 23.7 + oy), fill=rgb("#ffffff"))
        elif eyes == "tired":
            d.rounded_rectangle(s(x0 + ox, 25.5 + oy, x0 + 4 + ox, 27.5 + oy), radius=SS, fill=rgb(eye))
        else:
            d.line(s(x0 + ox, 25.5 + oy, x0 + 4 + ox, 25.5 + oy), fill=rgb(eye), width=int(1.3 * SS))
    if error:
        d.line(s(18, 29.5, 26, 29.5), fill=rgb(eye), width=SS)
    # блик на шлеме
    overlay(img, lambda dd: dd.rounded_rectangle(s(12, 15.6, 22, 17.4), radius=SS, fill=(255, 255, 255, 150)))
    # нагрудная плашка под номер
    d = ImageDraw.Draw(img)
    d.rounded_rectangle(s(15, 36, 29, 43.5), radius=3 * SS, fill=rgb(color))
    return down(img, w, h)


@lru_cache(maxsize=256)
def bubble_sprite(text):
    f = font(11 * SS, "semi")
    d0 = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    x0, y0, x1, y1 = d0.textbbox((0, 0), text, font=f)
    tw, th = (x1 - x0) / SS, (y1 - y0) / SS
    w, h = int(tw + 22), int(th + 20)
    img = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    s = scaler(SS)
    body = (2, 2, w - 2, h - 9)
    soft_shadow(img, s, (body[0], body[1] + 2, body[2], body[3] + 2), 9, alpha=45, blur=1.6)
    d = ImageDraw.Draw(img)
    tail = (w / 2 - 5, h - 9.8, w / 2 + 5, h - 9.8, w / 2, h - 3)
    d.rounded_rectangle(s(*body), radius=9 * SS, fill=rgb("#ffffff"), outline=rgb(T.BORDER_STRONG), width=SS)
    d.polygon(s(w / 2 - 6, h - 9.5, w / 2 + 6, h - 9.5, w / 2, h - 2), fill=rgb(T.BORDER_STRONG))
    d.polygon(s(*tail), fill=rgb("#ffffff"))
    d.rectangle(s(w / 2 - 5.5, h - 11.5, w / 2 + 5.5, h - 9.6), fill=rgb("#ffffff"))
    d.text(s(w / 2, (body[1] + body[3]) / 2), text, font=f, fill=rgb(T.TEXT), anchor="mm")
    return down(img, w, h)


@lru_cache(maxsize=None)
def clock_face(trim):
    w = 30
    img = Image.new("RGBA", (w * SS, w * SS), (0, 0, 0, 0))
    s = scaler(SS)
    soft_shadow(img, s, (2, 3.5, w - 2, w), 0, alpha=60, blur=1.5, ellipse=True)
    d = ImageDraw.Draw(img)
    d.ellipse(s(1, 1, w - 2, w - 2), fill=rgb(trim))
    d.ellipse(s(2.8, 2.8, w - 3.8, w - 3.8), fill=rgb("#ffffff"))
    c = (w - 1) / 2
    for i in range(12):
        a = i * math.pi / 6
        r1, r2 = (9, 11) if i % 3 == 0 else (10.3, 11)
        d.line(s(c + r1 * math.cos(a), c + r1 * math.sin(a), c + r2 * math.cos(a), c + r2 * math.sin(a)),
               fill=rgb(T.MUTED if i % 3 == 0 else T.FAINT), width=SS)
    return down(img, w, w)


@lru_cache(maxsize=64)
def pill_sprite(text, fg, bg, border, dot=None, size=9):
    """Метка-«пилюля»: светлая подложка, цветной текст, мягкая тень."""
    f = font(size * SS, "semi")
    tw = f.getlength(text) / SS
    pad = 7
    dw = 8 if dot else 0
    w, h = int(tw + pad * 2 + dw + 4), size + 12
    img = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    s = scaler(SS)
    body = (2, 1, w - 2, h - 4)
    r = (body[3] - body[1]) / 2
    soft_shadow(img, s, (body[0], body[1] + 1.5, body[2], body[3] + 1.5), r, alpha=40, blur=1.3)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle(s(*body), radius=int(r * SS), fill=rgb(bg), outline=rgb(border), width=SS)
    tx = body[0] + pad
    if dot:
        my = (body[1] + body[3]) / 2
        d.ellipse(s(tx, my - 2.5, tx + 5, my + 2.5), fill=rgb(dot))
        tx += dw
    d.text(s(tx, (body[1] + body[3]) / 2), text, font=f, fill=rgb(fg), anchor="lm")
    return down(img, w, h)


@lru_cache(maxsize=32)
def banner_sprite(text):
    f = font(19 * SS, "semi")
    tw = f.getlength(text) / SS
    w, h = int(tw + 96), 64
    img = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    s = scaler(SS)
    body = (6, 4, w - 6, h - 8)
    soft_shadow(img, s, (body[0], body[1] + 4, body[2], body[3] + 4), 16, alpha=70, blur=4)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle(s(*body), radius=16 * SS, fill=rgb("#ffffff"), outline=rgb(T.BORDER), width=SS)
    my = (body[1] + body[3]) / 2
    # значок-звезда в золотом круге
    grad(img, s(18, my - 15, 48, my + 15), "#ffe58a", T.GOLD, radius=15 * SS)
    d = ImageDraw.Draw(img)
    pts = []
    for i in range(10):
        a = -math.pi / 2 + i * math.pi / 5
        r = 9 if i % 2 == 0 else 4
        pts += [33 + r * math.cos(a), my + 0.6 + r * math.sin(a)]
    d.polygon(s(*pts), fill=rgb("#ffffff"))
    d.text(s(60, my), text, font=f, fill=rgb(T.TEXT), anchor="lm")
    return down(img, w, h)


# ================================================================== ФОН
class Background:
    """Всё неподвижное. inbox и outbox — клетки, над которыми висят подписи, name — название компании."""

    def __init__(self, theme_index, empty_slots, inbox=C.INBOX_POS, outbox=C.OUTBOX_POS, name=""):
        self.name = name
        self.theme = THEMES[theme_index]
        self.seed = 1234 + theme_index
        self.decor_pos = {}
        b = scaler(BS)
        canvas = Image.new("RGBA", (WIDTH * BS, HEIGHT * BS), rgb(T.CANVAS))
        room_box = (OX, TOP, OX + FLOOR_W, OY + FLOOR_H)
        # тень комнаты на холсте
        overlay(canvas, lambda d: d.rounded_rectangle(b(room_box[0], room_box[1] + 3, room_box[2], room_box[3] + 3),
                                                      radius=ROOM_R * BS, fill=shade(40)), blur=3 * BS)
        room = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
        self._floor(room)
        self._wall(room)
        self._slots(room, empty_slots)
        mask = Image.new("L", canvas.size, 0)
        ImageDraw.Draw(mask).rounded_rectangle(b(*room_box), radius=ROOM_R * BS, fill=255)
        room.putalpha(Image.composite(room.getchannel("A"), mask, mask))
        canvas.alpha_composite(room)
        ImageDraw.Draw(canvas).rounded_rectangle(b(*room_box), radius=ROOM_R * BS, outline=rgb(T.BORDER_STRONG),
                                                 width=BS)
        self._labels(canvas)
        self.image = down(canvas, WIDTH, HEIGHT).convert("RGB")
        # подписи-«пилюли» рисуем без суперсэмплинга, они уже сглажены
        self._pills(self.image, inbox, outbox)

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

        def noise(n, light_a, dark_a):
            def paint(dd):
                for _ in range(n):
                    sx, sy = rnd.uniform(x0, x0 + FLOOR_W), rnd.uniform(y0, y0 + FLOOR_H)
                    c = (255, 255, 255, light_a) if rnd.random() < 0.5 else shade(dark_a)
                    dd.point(b(sx, sy), fill=c)
            overlay(img, paint)

        if kind == "concrete":
            for xx, yy, px_, py_ in cells():
                d.rectangle(b(px_, py_, px_ + CELL, py_ + CELL), fill=rgb(mix(fa, fb, rnd.random() * 0.7)))

            def paint(dd):
                for _ in range(22):
                    sx, sy = rnd.uniform(x0, x0 + FLOOR_W), rnd.uniform(y0, y0 + FLOOR_H)
                    r = rnd.uniform(10, 30)
                    dd.ellipse(b(sx - r, sy - r * 0.6, sx + r, sy + r * 0.6), fill=(120, 110, 95, rnd.randint(8, 16)))
            overlay(img, paint, blur=0.5 * BS)
            noise(2500, 40, 14)
            self._seams(img, shade(28), (255, 255, 255, 120))

        elif kind == "tiles":
            for xx, yy, px_, py_ in cells():
                d.rectangle(b(px_, py_, px_ + CELL, py_ + CELL), fill=rgb(fa if (xx + yy) % 2 else fb))
            self._seams(img, shade(22), (255, 255, 255, 230), wide=True)

        elif kind == "wood":
            ph = CELL / 3
            seam = darken(fb, 0.12)
            for row in range(C.GRID_H * 3):
                py_ = y0 + row * ph
                xx = x0 - rnd.uniform(0, 120)
                while xx < x0 + FLOOR_W:
                    L = rnd.uniform(100, 180)
                    col = mix(fa, fb, rnd.random())
                    a, bb = max(xx, x0), min(xx + L, x0 + FLOOR_W)
                    if bb - a < 2:
                        xx += L
                        continue
                    d.rectangle(b(a, py_, bb, py_ + ph), fill=rgb(col))
                    for _ in range(2):
                        gy = py_ + rnd.uniform(3, ph - 3)
                        d.line(b(a + 3, gy, bb - 3, gy + rnd.uniform(-0.8, 0.8)), fill=rgb(darken(col, 0.04)),
                               width=BS)
                    d.line(b(bb, py_, bb, py_ + ph), fill=rgb(seam), width=BS)
                    xx += L
                d.line(b(x0, py_, x0 + FLOOR_W, py_), fill=rgb(seam), width=BS)
            overlay(img, lambda dd: dd.rectangle(b(x0, y0, x0 + FLOOR_W, y0 + FLOOR_H), fill=(255, 255, 255, 30)))

        elif kind == "parquet":
            q = CELL / 2
            line = darken(fb, 0.06)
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
                        d.rectangle(b(*box), fill=rgb(c), outline=rgb(line), width=1)
            overlay(img, lambda dd: dd.rectangle(b(x0, y0, x0 + FLOOR_W, y0 + FLOOR_H), fill=(255, 250, 240, 40)))
            self._seams(img, shade(20), None)

        elif kind == "carpet":
            # ковровая плитка: соседние плитки повернуты на 90°, как в настоящих офисах
            for xx, yy, px_, py_ in cells():
                d.rectangle(b(px_, py_, px_ + CELL, py_ + CELL), fill=rgb(fa if (xx + yy) % 2 else fb))

            def paint(dd):
                for xx, yy, px_, py_ in cells():
                    for k in range(2, CELL, 3):
                        if (xx + yy) % 2:
                            dd.line(b(px_ + k, py_ + 1, px_ + k, py_ + CELL - 1), fill=(255, 255, 255, 22), width=BS)
                        else:
                            dd.line(b(px_ + 1, py_ + k, px_ + CELL - 1, py_ + k), fill=(255, 255, 255, 22), width=BS)
            overlay(img, paint)
            noise(5000, 30, 18)
            self._seams(img, shade(18), None)

        elif kind == "tech":
            for xx, yy, px_, py_ in cells():
                d.rectangle(b(px_, py_, px_ + CELL, py_ + CELL), fill=rgb(fa if (xx + yy) % 2 else fb))
            acc = t["accent"]
            self._seams(img, rgba(lighten(acc, 0.55), 255), (255, 255, 255, 255))

            def dots(dd):
                for i in range(1, C.GRID_W):
                    for j in range(1, C.GRID_H):
                        dd.ellipse(b(cx(i) - 1.6, cy(j) - 1.6, cx(i) + 1.6, cy(j) + 1.6), fill=rgba(acc, 170))
            overlay(img, dots)

        elif kind == "marble":
            for xx, yy, px_, py_ in cells():
                d.rectangle(b(px_, py_, px_ + CELL, py_ + CELL), fill=rgb(mix(fa, fb, rnd.random() * 0.8)))

            def veins(dd):
                for _ in range(30):
                    pts = [(rnd.uniform(x0, x0 + FLOOR_W), rnd.uniform(y0, y0 + FLOOR_H))]
                    ang = rnd.uniform(0, math.pi)
                    for _ in range(8):
                        ang += rnd.uniform(-0.5, 0.5)
                        pts.append((pts[-1][0] + math.cos(ang) * 12, pts[-1][1] + math.sin(ang) * 12))
                    dd.line([b(*p) for p in pts], fill=(150, 145, 138, rnd.randint(20, 45)), width=BS)
            overlay(img, veins, blur=0.7 * BS)
            self._seams(img, rgba(t["accent"], 120), (255, 255, 255, 160))

        # ковёр
        if t["rug"]:
            r = t["rug"]
            box = (cx(2) + 12, cy(3) + 12, cx(12) - 12, cy(6) - 12)
            overlay(img, lambda dd: dd.rounded_rectangle(b(box[0], box[1] + 2, box[2], box[3] + 3),
                                                         radius=10 * BS, fill=shade(30)), blur=2 * BS)
            grad(img, b(*box), lighten(r, 0.15), r, radius=10 * BS)
            d = ImageDraw.Draw(img)
            edge = darken(r, 0.12) if t["name"] != "top" else t["accent"]
            d.rounded_rectangle(b(box[0] + 7, box[1] + 7, box[2] - 7, box[3] - 7), radius=6 * BS,
                                outline=rgb(edge), width=2 * BS)
            d.rounded_rectangle(b(box[0] + 12, box[1] + 12, box[2] - 12, box[3] - 12), radius=4 * BS,
                                outline=rgb(lighten(r, 0.45)), width=BS)
            mx, my = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
            d.polygon(b(mx - 40, my, mx, my - 18, mx + 40, my, mx, my + 18), outline=rgb(edge), width=BS)

        # лёгкая тень от стены на полу
        def wall_shadow(dd):
            for i in range(10):
                dd.line(b(x0, y0 + i, x0 + FLOOR_W, y0 + i), fill=shade(38 * (1 - i / 10) ** 2), width=BS)
        overlay(img, wall_shadow)

    def _seams(self, img, dark, light, wide=False):
        b = scaler(BS)
        w = 2 * BS if wide else BS

        def paint(dd):
            for i in range(1, C.GRID_W):
                if light:
                    dd.line(b(cx(i) + 0.5, OY, cx(i) + 0.5, OY + FLOOR_H), fill=light, width=w)
                dd.line(b(cx(i), OY, cx(i), OY + FLOOR_H), fill=dark, width=BS)
            for j in range(1, C.GRID_H):
                if light:
                    dd.line(b(OX, cy(j) + 0.5, OX + FLOOR_W, cy(j) + 0.5), fill=light, width=w)
                dd.line(b(OX, cy(j), OX + FLOOR_W, cy(j)), fill=dark, width=BS)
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
                    yy = TOP + row * bh
                    dd.line(b(x0, yy, x1, yy), fill=(170, 140, 115, 70), width=BS)
                    xx = x0 - off
                    while xx < x1:
                        dd.line(b(xx, yy, xx, yy + bh), fill=(170, 140, 115, 70), width=BS)
                        if rnd.random() < 0.25:
                            dd.rectangle(b(max(x0, xx + 1), yy + 1, min(x1, xx + bw - 1), yy + bh - 1),
                                         fill=(255, 255, 255, 60))
                        xx += bw
            overlay(img, bricks)
        if t.get("glass"):
            # стеклянные панели: тонкие вертикальные профили по всей стене
            def panels(dd):
                for k in range(int(x0), int(x1), 52):
                    dd.line(b(k, TOP, k, WALL), fill=rgba(t["accent"], 40), width=BS)
            overlay(img, panels)

        # окна и декор
        n, ww = t["windows"], t["win_w"]
        decor = t["decor"]
        gap = (FLOOR_W - n * ww) / (n + 1)
        windows = [x0 + gap + i * (ww + gap) for i in range(n)]
        for wx in windows:
            self._window(img, wx, TOP + 7, ww, WALL - TOP - 14)
        gaps = [x0 + gap / 2 + i * (ww + gap) for i in range(n + 1)]
        for item, gx in zip(decor[: len(gaps)], gaps):
            self._decor(img, item, gx, gap)

        # плинтус-полоса под номера столбцов
        grad(img, b(x0, WALL, x1, WALL + STRIP), t["strip"], mix(t["strip"], t["wall"][1], 0.6))
        d = ImageDraw.Draw(img)
        d.line(b(x0, WALL, x1, WALL), fill=rgb(t["accent"]), width=2 * BS)
        d.line(b(x0, WALL + STRIP - 0.5, x1, WALL + STRIP - 0.5), fill=rgb(OUTLINE), width=BS)

    def _window(self, img, x, y, w, h):
        t = self.theme
        b = scaler(BS)
        rnd = random.Random(int(x))
        overlay(img, lambda dd: dd.rounded_rectangle(b(x - 3, y - 1, x + w + 3, y + h + 5), radius=3 * BS,
                                                     fill=shade(45)), blur=1.5 * BS)
        frame = "#ffffff"
        d = ImageDraw.Draw(img)
        d.rounded_rectangle(b(x - 3, y - 3, x + w + 3, y + h + 3), radius=3 * BS, fill=rgb(frame),
                            outline=rgb(OUTLINE), width=BS)
        grad(img, b(x, y, x + w, y + h), t["sky"][0], t["sky"][1])

        def sky(dd):
            for _ in range(2):
                cx_, cy_ = rnd.uniform(x + 10, x + w - 20), rnd.uniform(y + 5, y + h * 0.45)
                for k in range(4):
                    r = rnd.uniform(3, 6)
                    dd.ellipse(b(cx_ + k * 4 - r, cy_ - r * 0.7, cx_ + k * 4 + r, cy_ + r * 0.7),
                               fill=(255, 255, 255, 230))
        overlay(img, sky, blur=0.5 * BS)
        if t["city"]:
            def city(dd):
                layers = [(0.6, SKY_CITY_FAR), (0.85, SKY_CITY_NEAR)] if t["city"] >= 2 else [(0.8, SKY_CITY_FAR)]
                for depth, base in layers:
                    xx = x
                    while xx < x + w:
                        bw = rnd.uniform(6, 14)
                        bh = rnd.uniform(0.25, 0.4 + 0.12 * t["city"]) * h * depth
                        dd.rectangle(b(xx, y + h - bh, min(x + w, xx + bw), y + h), fill=rgb(base))
                        if t["city"] >= 3:
                            for wy in range(int(y + h - bh + 3), int(y + h - 2), 4):
                                for wx in range(int(xx + 2), int(min(x + w, xx + bw) - 1), 3):
                                    if rnd.random() < 0.4:
                                        dd.point(b(wx, wy), fill=(255, 255, 255, 200))
                        xx += bw + rnd.uniform(0, 3)
            overlay(img, city)
        # блик на стекле и рама
        overlay(img, lambda dd: dd.polygon(b(x + w * 0.15, y, x + w * 0.32, y, x + w * 0.12, y + h, x, y + h),
                                           fill=(255, 255, 255, 60)))
        d = ImageDraw.Draw(img)
        d.line(b(x + w / 2, y, x + w / 2, y + h), fill=rgb(frame), width=2 * BS)
        d.rounded_rectangle(b(x - 5, y + h + 2, x + w + 5, y + h + 5), radius=BS, fill=rgb("#ffffff"),
                            outline=rgb(OUTLINE), width=BS)

    def _decor(self, img, item, center, gap):
        t = self.theme
        b = scaler(BS)
        x = center
        if item == "clock":
            self.decor_pos["clock"] = (int(x - 15), TOP + 9)
        elif item == "plant":
            # горшок стоит у стены на полке над плинтусом
            yb = WALL - 2
            overlay(img, lambda dd: dd.ellipse(b(x - 10, yb - 3, x + 10, yb + 2), fill=shade(55)), blur=1.5 * BS)

            def leaves(dd):
                rnd = random.Random(int(x))
                for k in range(9):
                    a = -math.pi / 2 + rnd.uniform(-1.1, 1.1)
                    L = rnd.uniform(10, 17)
                    ex, ey = x + math.cos(a) * L, yb - 12 + math.sin(a) * L
                    dd.line(b(x, yb - 11, ex, ey), fill=rgb(LEAF_DARK), width=2 * BS)
                    dd.ellipse(b(ex - 4.5, ey - 3, ex + 4.5, ey + 3), fill=rgb(LEAF if k % 2 else LEAF_DARK))
            overlay(img, leaves)
            pot = "#ffffff" if t["name"] in ("startup", "tech", "corp") else "#e9c9a8"
            if t["name"] == "top":
                pot = t["accent"]
            grad(img, b(x - 7, yb - 13, x + 7, yb), pot, darken(pot, 0.08), radius=3 * BS)
            ImageDraw.Draw(img).rounded_rectangle(b(x - 7, yb - 13, x + 7, yb), radius=3 * BS,
                                                  outline=rgb(darken(pot, 0.18)), width=BS)
        elif item == "lamp":
            d = ImageDraw.Draw(img)
            d.line(b(x, 0, x, 14), fill=rgb(STEEL), width=BS)
            overlay(img, lambda dd: dd.ellipse(b(x - 16, 16, x + 16, 38), fill=(255, 235, 170, 110)), blur=4 * BS)
            d = ImageDraw.Draw(img)
            d.polygon(b(x - 9, 21, x + 9, 21, x + 4, 13, x - 4, 13), fill=rgb(t["accent"]))
            d.ellipse(b(x - 3, 19.5, x + 3, 23), fill=rgb("#fff6d8"))
        elif item == "boxes":
            for bx, by, bw, bh in [(-16, 26, 18, 16), (0, 30, 16, 12), (-9, 14, 15, 12)]:
                box = (x + bx, WALL - 42 + by, x + bx + bw, WALL - 42 + by + bh)
                grad(img, b(*box), lighten(CARDBOARD, 0.1), darken(CARDBOARD, 0.06), radius=BS)
                d = ImageDraw.Draw(img)
                d.rectangle(b(*box), outline=rgb(darken(CARDBOARD, 0.18)), width=BS)
                d.line(b(x + bx + bw / 2, box[1], x + bx + bw / 2, box[3]), fill=rgb("#f3e2c4"), width=2 * BS)
        elif item == "board":
            w = min(gap - 10, 60)
            d = ImageDraw.Draw(img)
            overlay(img, lambda dd: dd.rounded_rectangle(b(x - w / 2 - 2, TOP + 10, x + w / 2 + 2, TOP + 38),
                                                         radius=2 * BS, fill=shade(45)), blur=1.5 * BS)
            d = ImageDraw.Draw(img)
            d.rounded_rectangle(b(x - w / 2 - 2, TOP + 8, x + w / 2 + 2, TOP + 36), radius=2 * BS,
                                fill=rgb("#ffffff"), outline=rgb(STEEL_LIGHT), width=BS)
            rnd = random.Random(int(x))
            for i in range(3):
                yy = TOP + 13 + i * 6
                d.line(b(x - w / 2 + 4, yy, x - w / 2 + 4 + rnd.uniform(15, w - 14), yy),
                       fill=rgb([T.TASK["doc"], T.BAD, T.TASK["code"]][i]), width=BS)
            for i, col in enumerate(["#ffe27a", "#ffc2dc", "#bfe9ff"]):
                d.rectangle(b(x + w / 2 - 10 - i * 9, TOP + 27, x + w / 2 - 3 - i * 9, TOP + 33), fill=rgb(col))
        elif item == "logo":
            w = min(gap - 8, 70)
            acc = t["accent"]
            compact = w < 56              # узкий простенок: только значок-робот
            if compact:
                w = 26
            overlay(img, lambda dd: dd.rounded_rectangle(b(x - w / 2, TOP + 11, x + w / 2, TOP + 37),
                                                         radius=6 * BS, fill=shade(40)), blur=1.5 * BS)
            d = ImageDraw.Draw(img)
            d.rounded_rectangle(b(x - w / 2, TOP + 9, x + w / 2, TOP + 35), radius=6 * BS, fill=rgb("#ffffff"),
                                outline=rgb(lighten(acc, 0.4)), width=BS)
            ix = x - 6 if compact else x - w / 2 + 6
            d.rounded_rectangle(b(ix, TOP + 15, ix + 12, TOP + 29), radius=3 * BS, fill=rgb(acc))
            d.ellipse(b(ix + 3, TOP + 19.5, ix + 5.5, TOP + 22), fill=rgb("#ffffff"))
            d.ellipse(b(ix + 6.5, TOP + 19.5, ix + 9, TOP + 22), fill=rgb("#ffffff"))
            d.line(b(ix + 6, TOP + 15, ix + 6, TOP + 12), fill=rgb(acc), width=BS)
            if compact:
                return
            tx = (ix + 12 + x + w / 2) / 2
            text, size = self.name, 9 * BS
            while size > 6 * BS and font(size).getlength(text) > (w - 24) * BS:
                size -= 1
            while len(text) > 1 and font(size).getlength(text) > (w - 24) * BS:    # совсем длинное обрываем
                text = text.rstrip("…")[:-1] + "…"
            d.text(b(tx, TOP + 22), text, font=font(size), fill=rgb(T.TEXT), anchor="mm")
        elif item == "trophy":
            gold = t["accent"]
            overlay(img, lambda dd: dd.ellipse(b(x - 10, TOP + 37, x + 10, TOP + 42), fill=shade(45)), blur=BS)
            d = ImageDraw.Draw(img)
            d.arc(b(x - 14, TOP + 13, x - 4, TOP + 23), 90, 270, fill=rgb(gold), width=2 * BS)
            d.arc(b(x + 4, TOP + 13, x + 14, TOP + 23), -90, 90, fill=rgb(gold), width=2 * BS)
            grad(img, b(x - 9, TOP + 10, x + 9, TOP + 27), "#ffe9a3", gold, radius=7 * BS)
            d = ImageDraw.Draw(img)
            d.rectangle(b(x - 2, TOP + 26, x + 2, TOP + 33), fill=rgb(darken(gold, 0.1)))
            d.rounded_rectangle(b(x - 8, TOP + 33, x + 8, TOP + 39), radius=BS, fill=rgb("#ffffff"),
                                outline=rgb(OUTLINE), width=BS)
            d.text(b(x, TOP + 18), "1", font=font(9 * BS), fill=rgb("#8a5a00"), anchor="mm")

    def _slots(self, img, empty_slots):
        b = scaler(BS)

        def paint(dd):
            col = shade(60)
            for (x, y) in empty_slots:
                x0, y0 = cx(x) + 8, cy(y) + 8
                x1, y1 = cx(x + 1) - 8, cy(y + 1) - 8
                dd.rounded_rectangle(b(x0, y0, x1, y1), radius=6 * BS, fill=(255, 255, 255, 70))
                for k in range(6, int(x1 - x0) - 5, 6):
                    dd.line(b(x0 + k, y0, min(x1 - 6, x0 + k + 3), y0), fill=col, width=BS)
                    dd.line(b(x0 + k, y1, min(x1 - 6, x0 + k + 3), y1), fill=col, width=BS)
                for k in range(6, int(y1 - y0) - 5, 6):
                    dd.line(b(x0, y0 + k, x0, min(y1 - 6, y0 + k + 3)), fill=col, width=BS)
                    dd.line(b(x1, y0 + k, x1, min(y1 - 6, y0 + k + 3)), fill=col, width=BS)
                for (ax, ay, sa, ea) in ((x0, y0, 180, 270), (x1 - 12, y0, 270, 360),
                                         (x0, y1 - 12, 90, 180), (x1 - 12, y1 - 12, 0, 90)):
                    dd.arc(b(ax, ay, ax + 12, ay + 12), sa, ea, fill=col, width=BS)
                mx, my = (x0 + x1) / 2, (y0 + y1) / 2
                dd.line(b(mx - 5, my, mx + 5, my), fill=shade(80), width=2 * BS)
                dd.line(b(mx, my - 5, mx, my + 5), fill=shade(80), width=2 * BS)
        overlay(img, paint)

    def _labels(self, img):
        b = scaler(BS)
        d = ImageDraw.Draw(img)
        f = font(9 * BS, "semi")
        col = rgb(T.FAINT)
        for i in range(C.GRID_W):
            d.text(b(cx(i) + CELL / 2, WALL + STRIP / 2 + 1), str(i), font=f, fill=col, anchor="mm")
        for j in range(C.GRID_H):
            d.text(b(LEFT / 2, cy(j) + CELL / 2), str(j), font=f, fill=col, anchor="mm")

    def _pills(self, img, inbox, outbox):
        for (x, y), text, col, dx in ((inbox, tr("Входящие"), T.ACCENT, 6), (outbox, tr("Отправка"), T.GOOD, -6)):
            p = pill_sprite(text, darken(col, 0.1), "#ffffff", T.BORDER, dot=col)
            px_ = int(max(2, min(WIDTH - 2 - p.width, cx(x) + CELL / 2 + dx - p.width / 2)))
            img.paste(p, (px_, cy(y) - 7 - p.height // 2 - 1), p)


# ------------------------------------------------------------------ предметы на полу
def _prop_ops(key):
    """Предмет простыми фигурами: [(фигура, координаты, цвет)]; (0, 0) — пол под серединой предмета."""
    pot = [("poly", (-8, -13, 8, -13, 5, 0, -5, 0), "#c8693f"), ("rect", (-9, -15, 9, -11), "#d98a5f")]
    leaf, gold, dark = "#4fa862", "#e9b93c", "#2a3140"
    if key == "flower":
        petals = [("oval", (dx - 4, dy - 36, dx + 4, dy - 28), "#ff86bd")
                  for dx, dy in ((-5, 0), (5, 0), (0, -5), (0, 5))]
        return pot + [("rect", (-1, -30, 1, -14), leaf), ("oval", (-9, -24, 0, -18), leaf),
                      ("oval", (0, -22, 9, -16), leaf), *petals, ("oval", (-3.5, -35.5, 3.5, -28.5), "#ffd84d")]
    if key == "cactus":
        return pot + [("rect", (-13, -30, -8, -19), leaf), ("rect", (-12, -23, 0, -19), leaf),
                      ("rect", (8, -34, 13, -23), leaf), ("rect", (0, -27, 12, -23), leaf),
                      ("rect", (-6, -43, 6, -14), leaf), ("oval", (-3, -47, 3, -41), "#ff86bd")]
    if key == "ball":
        return [("oval", (-10, -20, 10, 0), "#e8504a"), ("oval", (-4, -20, 4, 0), "#ffffff")]
    if key == "lamp":
        return [("oval", (-9, -4, 9, 2), dark), ("rect", (-1, -42, 1, -1), STEEL),
                ("poly", (-7, -56, 7, -56, 12, -40, -12, -40), "#ffd479")]
    if key == "gnome":
        return [("rect", (-8, -5, -1, 0), dark), ("rect", (1, -5, 8, 0), dark), ("rect", (-9, -21, 9, -3), "#4a7ad0"),
                ("oval", (-7, -32, 7, -18), "#f3c6a0"), ("poly", (-7, -25, 7, -25, 0, -11), "#ffffff"),
                ("poly", (-9, -28, 9, -28, 1, -49), "#e8504a")]
    if key == "gramophone":
        return [("rect", (-14, -13, 14, 0), "#8a5a3c"), ("oval", (-11, -18, 11, -11), dark),
                ("rect", (8, -26, 10, -14), "#a8741a"), ("poly", (11, -23, -13, -29, -2, -51), gold)]
    if key == "aquarium":
        return [("rect", (-19, -9, 19, 0), "#7a5a44"), ("rect", (-18, -36, 18, -9), "#6cc4e4"),
                ("rect", (-17, -13, 17, -9), "#e8cf95"), ("oval", (-9, -30, 0, -25), "#ff9f43"),
                ("oval", (3, -22, 11, -17), "#ff6b8b"), ("rect", (-19, -39, 19, -35), dark)]
    if key == "arcade":
        return [("rect", (-14, -50, 14, 0), "#6a42cc"), ("rect", (-12, -48, 12, -42), "#ffd84d"),
                ("rect", (-11, -40, 11, -24), dark), ("poly", (-13, -22, 13, -22, 15, -14, -15, -14), "#39425f"),
                ("oval", (-9, -22, -4, -17), "#ff6b6b"), ("oval", (3, -20, 7, -16), "#7dff9b"),
                ("rect", (-7, -37, -3, -34), "#7dff9b"), ("rect", (2, -37, 6, -34), "#7dff9b")]
    return [("rect", (-14, -7, 14, 0), "#c3cad4"), ("rect", (-11, -12, 11, -6), "#e6eaf0"),        # statue
            ("rect", (-8, -17, -2, -12), gold), ("rect", (2, -17, 8, -12), gold), ("rect", (-15, -31, -11, -20), gold),
            ("rect", (11, -40, 15, -27), gold), ("rect", (-11, -44, 11, -15), "#f2cb58"),
            ("rect", (-8, -39, 8, -30), "#8a5d12"), ("oval", (-5, -37, -2, -32), "#fff3c0"),
            ("oval", (2, -37, 5, -32), "#fff3c0"), ("rect", (-1, -49, 1, -44), gold)]


PROP_OFF = 14           # спрайт предмета выступает над клеткой


@lru_cache(maxsize=None)
def prop_sprite(key):
    img = Image.new("RGBA", (CELL * SS, (CELL + PROP_OFF) * SS), (0, 0, 0, 0))
    s = scaler(SS)
    fx, fy = CELL / 2, CELL + PROP_OFF - 7
    soft_shadow(img, s, (fx - 14, fy - 4, fx + 15, fy + 5), 4, alpha=70, blur=2, ellipse=True)
    d = ImageDraw.Draw(img)
    for shape, pts, col in _prop_ops(key):
        xy = s(*(v + (fy if i % 2 else fx) for i, v in enumerate(pts)))
        style = {"fill": rgb(col), "outline": rgb(darken(col, 0.3))}
        if shape == "poly":
            d.polygon(xy, **style)
        elif shape == "oval":
            d.ellipse(xy, **style)
        else:
            d.rounded_rectangle(xy, radius=SS, **style)
    return down(img, CELL, CELL + PROP_OFF)


# ================================================================== РЕНДЕР
class Renderer:
    def __init__(self):
        self._bg_key = None
        self._bg = None

    def _background(self, world):
        key = (min(world.rank_index, len(THEMES) - 1), tuple(world.free_slots()), world.inbox_pos, world.outbox_pos,
               world.company_name)
        if (key, language()) != self._bg_key:
            self._bg = Background(*key)
            self._bg_key = key, language()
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
            d.rounded_rectangle((cx(hx) + 2, cy(hy) + 2, cx(hx + 1) - 2, cy(hy + 1) - 2), radius=8,
                                fill=rgba(T.ACCENT, 28), outline=rgba(T.ACCENT, 170), width=2)

        # объекты и боты сортируем по глубине
        items = []
        for what, i, x, y in world.things():
            items.append((y + 0.5, 0, lambda v=(what, i, x, y): self._thing(frame, d, world, *v, t)))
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
                x = max(0, min(WIDTH - spr.width, x))
                y = int(cy(by) + CELL - 4 - BOT_H - spr.height + 8)
                frame.paste(spr, (x, y), spr)

        self._floaters(frame, d, world, t)
        if world.banner and world.banner[1] > tick:
            self._banner(frame, world.banner[0], world.banner[1] - t)
        return frame

    # --- части ---
    def _thing(self, frame, d, world, what, i, x, y, t):
        if what == "inbox":
            self._inbox(frame, d, world, i, x, y, t)
        elif what == "outbox":
            self._outbox(frame, d, world, x, y, t)
        elif what == "coffee":
            self._coffee(frame, d, world, x, y, t)
        elif what == "desk":
            self._desk(frame, d, world.desks[i], t)
        else:
            spr = prop_sprite(world.decor[i]["key"])
            frame.paste(spr, (cx(x), cy(y) - PROP_OFF), spr)

    def _clock(self, frame, d, bg, theme, world):
        pos = bg.decor_pos.get("clock")
        if not pos:
            return
        face = clock_face(theme["accent"])
        frame.paste(face, pos, face)
        c = (pos[0] + 14.5, pos[1] + 14.5)
        secs = world.tick / C.TICKS_PER_SEC
        m_ang = secs / 60 * 2 * math.pi - math.pi / 2
        h_ang = secs / 720 * 2 * math.pi - math.pi / 2
        ink = rgb(T.TEXT)
        d.line((c[0], c[1], c[0] + math.cos(h_ang) * 6, c[1] + math.sin(h_ang) * 6), fill=ink, width=2)
        d.line((c[0], c[1], c[0] + math.cos(m_ang) * 9, c[1] + math.sin(m_ang) * 9), fill=ink, width=1)
        d.ellipse((c[0] - 1.5, c[1] - 1.5, c[0] + 1.5, c[1] + 1.5), fill=rgb(T.BAD))

    @staticmethod
    def _chip(d, x, y, text, fg, bg, border):
        f = font(10, "semi")
        w = f.getlength(text) + 12
        d.rounded_rectangle((x - w / 2, y - 7, x + w / 2, y + 7), radius=7, fill=bg, outline=border, width=1)
        d.text((x, y), text, font=f, fill=fg, anchor="mm")

    def _inbox(self, frame, d, world, n, x, y, t):
        spr = tray_sprite("in")
        X, Y = cx(x), cy(y) - TRAY_OFF
        frame.paste(spr, (X, Y), spr)
        room = math.ceil(world.inbox_capacity / len(world.inboxes))     # сначала полон главный лоток, потом остальные
        step = min(7, 28 / math.ceil(room / 4))                         # большая стопка плотнее
        for i, task in enumerate(world.inbox[n * room:(n + 1) * room]):
            f = folder_sprite(task.kind)
            frame.paste(f, (X + 9 + i % 4 * 9, Y + TRAY_OFF + 31 - int(i // 4 * step)), f)
        full = len(world.inbox) >= world.inbox_capacity
        txt = f"{len(world.inbox)}/{world.inbox_capacity}"
        if n:
            pass                                                        # счёт общий, он под главным лотком
        elif full:
            self._chip(d, X + CELL / 2, cy(y) + CELL + 6, txt, rgb(T.BAD), rgb(T.BAD_SOFT), rgb(lighten(T.BAD, 0.5)))
        else:
            self._chip(d, X + CELL / 2, cy(y) + CELL + 6, txt, rgb(T.MUTED), rgb("#ffffff"), rgb(T.BORDER))
        if full and int(t) // 10 % 2 == 0:
            d.rounded_rectangle((X + 1, Y + TRAY_OFF + 0, X + CELL - 1, Y + TRAY_OFF + 47), radius=11,
                                outline=rgba(T.BAD, 220), width=2)

    def _outbox(self, frame, d, world, x, y, t):
        spr = tray_sprite("out")
        X, Y = cx(x), cy(y) - TRAY_OFF
        recent = [f for f in world.floaters if world.tick - f["born"] < 14]
        if recent:
            age = (t - recent[-1]["born"]) / 14
            r = 18 + age * 22
            a = int(200 * (1 - age))
            c = (X + CELL / 2, Y + TRAY_OFF + 25)
            d.ellipse((c[0] - r, c[1] - r, c[0] + r, c[1] + r), outline=rgba(T.GOLD, max(0, a)), width=3)
        frame.paste(spr, (X, Y), spr)

    def _coffee(self, frame, d, world, x, y, t):
        spr = coffee_sprite()
        X, Y = cx(x), cy(y) - COFFEE_OFF
        frame.paste(spr, (X, Y), spr)
        drinking = any(b.cmd is not None and b.cmd.name == "drink" and b.cmd.result is None for b in world.bots)
        n, alpha = (5, 170) if drinking else (3, 90)
        for i in range(n):
            p = ((t * 0.04) + i / n) % 1.0
            sx = X + 26 + math.sin(p * 6 + i) * 3
            sy = Y + 38 - p * 26
            r = 2 + p * 4
            d.ellipse((sx - r, sy - r, sx + r, sy + r), fill=(186, 196, 210, int(alpha * (1 - p))))

    def _desk(self, frame, d, desk, t):
        X, Y = cx(desk.x), cy(desk.y) - DESK_OFF
        spr = desk_sprite(desk.kind)
        frame.paste(spr, (X, Y), spr)
        color = T.TASK[desk.kind]
        sx0, sy0, sx1, sy1 = SCREEN_BOX
        box = (X + sx0, Y + sy0, X + sx1, Y + sy1)
        user = desk.user
        working = user is not None and user.cmd is not None and user.cmd.name == "work"
        if working:
            d.ellipse((box[0] - 8, box[1] - 2, box[2] + 8, box[3] + 14), fill=rgba(color, 28))
            d.rounded_rectangle(box, radius=2, fill=rgb(color))
            rnd = random.Random(int(t) // 3 + desk.x * 31 + desk.y)
            for i in range(3):
                ly = box[1] + 2.5 + i * 2.6
                lw = rnd.uniform(5, 15)
                ind = rnd.choice((0, 2, 4))
                d.line((box[0] + 3 + ind, ly, min(box[2] - 3, box[0] + 3 + ind + lw), ly),
                       fill=(255, 255, 255, 230), width=1)
            # прогресс работы — полоска внизу экрана
            c = user.cmd
            p = 1 - c.left / c.total
            px0, py0, px1 = box[0] + 2, box[3] - 4, box[2] - 2
            d.rounded_rectangle((px0, py0, px1, py0 + 2.5), radius=1, fill=rgba(darken(color, 0.35), 200))
            d.rounded_rectangle((px0, py0, px0 + max(2, (px1 - px0) * p), py0 + 2.5), radius=1,
                                fill=(255, 255, 255, 255))
        else:
            d.rounded_rectangle(box, radius=2, fill=rgb(T.TASK_SOFT[desk.kind]))
            d.text(((box[0] + box[2]) / 2, (box[1] + box[3]) / 2 + 0.5), SHORT[desk.kind], font=font(8),
                   fill=rgb(color), anchor="mm")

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
            light = T.BAD
        elif working:
            light = LIGHT_WORK
        elif c is not None and c.name == "drink":
            light = LIGHT_DRINK
        else:
            light = LIGHT_IDLE
        color = bot_color(b.color)
        spr = bot_sprite(color, eyes, dirv[0], dirv[1], light, b.error)
        if prog is not None:
            bounce = -abs(math.sin(prog * math.pi)) * 3
        elif working:
            bounce = math.sin(t * 0.7 + b.id) * 1.2
        else:
            bounce = math.sin(t * 0.12 + b.id * 1.7) * 0.8
        X = int(round(cx(bx) + CELL / 2 - BOT_W / 2))
        Y = int(round(cy(by) + CELL - 3 - BOT_H + bounce))
        frame.paste(spr, (X, Y), spr)
        # номер на груди
        d.text((X + BOT_W / 2, Y + 39.6), str(b.id), font=font(8), fill=(255, 255, 255, 255), anchor="mm")
        # задача в руках
        if b.task is not None:
            f = folder_sprite(b.task.kind, big=True)
            fx, fy = X + BOT_W - 13, Y + 27
            frame.paste(f, (fx, fy), f)
            if b.task.done:
                ck = check_sprite()
                frame.paste(ck, (fx + 6, fy - 6), ck)
        # энергия
        mx = world.max_energy
        e = max(0.0, min(1.0, b.energy / mx)) if mx else 0
        col = rgb(T.GOOD) if e > 0.5 else (rgb(LIGHT_DRINK) if e > 0.2 else rgb(T.BAD))
        ex0, ey0 = X + 10, Y + BOT_H - 1
        d.rounded_rectangle((ex0, ey0, ex0 + 24, ey0 + 4), radius=2, fill=rgb("#ffffff"),
                            outline=rgb(T.BORDER_STRONG), width=1)
        if e > 0:
            d.rounded_rectangle((ex0, ey0, ex0 + max(4, 24 * e), ey0 + 4), radius=2, fill=col)
        if tired:
            for i, s in enumerate(("z", "Z")):
                p = ((t * 0.03) + i * 0.5) % 1
                d.text((X + 6 - p * 4, Y + 12 - p * 10), s, font=font(9 + i * 2),
                       fill=rgba("#6f82a8", int(255 * (1 - p))), anchor="mm",
                       stroke_width=2, stroke_fill=(255, 255, 255, int(200 * (1 - p))))
        if working and int(t) % 8 < 4:
            bx_, by_ = X + BOT_W - 3, Y + 10
            d.rounded_rectangle((bx_ - 9, by_ - 4.5, bx_ + 9, by_ + 4.5), radius=4.5,
                                fill=(255, 255, 255, 240), outline=rgb(T.BORDER_STRONG), width=1)
            for k in range(3):
                d.ellipse((bx_ - 6 + k * 5, by_ - 1, bx_ - 4 + k * 5, by_ + 1), fill=rgb(T.MUTED))

    def _floaters(self, frame, d, world, t):
        coin = coin_sprite()
        f_txt = font(12, "semi")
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
            col = FLOATER_COLORS.get(f["color"].lower(), f["color"])
            text = f["text"]
            w = f_txt.getlength(text) + 14
            x1 = X - 6
            yc = Y - 26 - age * 0.9
            d.rounded_rectangle((x1 - w + 1, yc - 8 + 2, x1 + 1, yc + 8 + 2), radius=8, fill=shade(alpha * 0.18))
            d.rounded_rectangle((x1 - w, yc - 8, x1, yc + 8), radius=8, fill=(255, 255, 255, alpha),
                                outline=rgba(lighten(col, 0.55), alpha), width=1)
            d.text((x1 - 7, yc), text, font=f_txt, fill=rgba(col, alpha), anchor="rm")

    def _banner(self, frame, text, left):
        a = min(1.0, left / 12)
        spr = banner_sprite(text)
        if a < 1:
            spr = spr.copy()
            spr.putalpha(spr.getchannel("A").point(lambda v: int(v * a)))
        x = (WIDTH - spr.width) // 2
        y = (HEIGHT - spr.height) // 2 + int((1 - a) * 10)
        frame.paste(spr, (x, y), spr)
