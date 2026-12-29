"""Модели для 3D-офиса, которые выбирает или трогает игрок: киоск магазина, вывеска, шапки ботов,
предметы на полу. Всё, что в них движется, — отдельные модели: их поворачивает office_3d.py.
Предмет стоит на z = 0 и смотрит в сторону +y, как в models_3d.py."""

import math

from . import theme as T
from .gl3d import lin
from .models_3d import (GOLD, LEAVES, STEEL, WOOD, Blob, _HEAD, _pot, ball,
                        face, gold_bot, grid, proto, slab, spin, stamp, tube)
from .office import INK, INK_2, darken, lighten, mix

SHOP_AT, SHOP_W, SHOP_D, SHOP_H = (14.49, 5.25), 0.74, 0.62, 1.26       # киоск на правом бортике: середина и размеры
SHOP_SCALE = 0.90
SIGN_AT, SIGN_W, SIGN_H = (4.95, 9.47), 1.70, 0.49                      # вывеска компании на переднем
SIGN_TEXT = (-0.805, 0.158, 1.61, 0.29)          # где на ней надпись: x, z, ширина, высота
SHOP_ICON = (-0.13, 0.985, 0.26, 0.22)          # картинка над навесом
LIGHTS = 5                                      # лампочек на навесе


# ------------------------------------------------------------------ киоск и вывеска
def kiosk(m):
    """Прилавок магазина: стойка, полки с товаром, столбики. Навес и лампочки отдельно."""
    w, d = SHOP_W / 2, SHOP_D / 2
    slab(m, -w, -d, 0, w, d, 0.09, "#e9eef6", 0.06, 0.02)
    slab(m, -w + 0.03, -d + 0.02, 0.09, w - 0.03, -d + 0.06, 0.86, "#d99a58", 0.02, 0.01, axis="y")
    for z in (0.52, 0.68):                              # полки
        slab(m, -w + 0.05, -d + 0.05, z, w - 0.05, -d + 0.17, z + 0.02, "#b5774a", 0.01, 0.005, 1)
    for i, c in enumerate(("#ff6b6b", "#ffd34e", "#6fa8ff", "#7fe0a4")):
        x = -0.24 + i * 0.16
        slab(m, x - 0.045, -d + 0.07, 0.54, x + 0.045, -d + 0.15, 0.62 + (i % 2) * 0.02, c, 0.012, 0.008, 1)
        ball(m, x, -d + 0.11, 0.745, 0.042, lighten(c, 0.15) if i % 2 else "#ffffff", 8)
    slab(m, -w + 0.02, 0.02, 0.09, w - 0.02, d - 0.05, 0.38, T.ACCENT, 0.05, 0.02)
    for i in range(3):
        x = -0.22 + i * 0.22
        slab(m, x - 0.08, d - 0.055, 0.14, x + 0.08, d - 0.043, 0.33, lighten(T.ACCENT, 0.35), 0.02, 0.004, axis="y")
    slab(m, -w - 0.01, -0.01, 0.38, w + 0.01, d - 0.01, 0.425, "#fffaf0", 0.05, 0.015)
    slab(m, 0.10, 0.05, 0.425, 0.28, 0.19, 0.50, INK_2, 0.02, 0.012)                    # касса
    slab(m, 0.12, 0.185, 0.445, 0.26, 0.197, 0.485, "#8ef0ff", 0.008, 0.003, 1, "y", glow=0.8)
    spin(m, (-0.20, 0.12, 0.425), [(0, 0), (0.055, 0), (0.07, 0.07), (0.055, 0.07), (0, 0.05)], "#8fd6f7", 14)
    for i in range(3):                                  # яблоки в миске
        ball(m, -0.225 + i * 0.025, 0.11 + (i % 2) * 0.03, 0.495, 0.027, "#ff6b6b", 7)
    for x in (-w + 0.045, w - 0.045):
        for y in (-d + 0.04, d - 0.07):
            tube(m, (x, y, 0.09), (x, y, 0.88), 0.018, "#ffffff", n=8)


def awning(m):
    """Полосатый навес со свисающим краем и щит под картинку. Начало координат — верх столбиков."""
    w, y0, y1, z0, z1, n = SHOP_W / 2 + 0.03, -SHOP_D / 2 - 0.01, SHOP_D / 2 + 0.05, 0.14, 0.0, 6
    for i in range(n):
        a, b = -w + 2 * w * i / n, -w + 2 * w * (i + 1) / n
        c = "#ffffff" if i % 2 else T.BAD
        face(m, ((a, y0, z0), (b, y0, z0), (b, y1, z1), (a, y1, z1)), c, (0, 0.3, 1))
        face(m, ((a, y0, z0 - 0.02), (b, y0, z0 - 0.02), (b, y1, z1 - 0.02), (a, y1, z1 - 0.02)), darken(c, 0.2), (0, 0, -1))
        mid, r = (a + b) / 2, (b - a) / 2                  # фестоны
        low = [(mid + r * math.cos(k * math.pi / 6), y1, z1 - r * math.sin(k * math.pi / 6)) for k in range(7)]
        face(m, low, c, (0, 1, 0))
    for x in (-w, w):
        face(m, ((x, y0, z0), (x, y1, z1), (x, y0, z1)), T.BAD, (x, 0, 0))
    x, z, pw, ph = SHOP_ICON
    z -= 0.88
    slab(m, x - 0.03, 0.02, z - 0.03, x + pw + 0.03, 0.06, z + ph + 0.03, INK_2, 0.05, 0.012, 3, "y")


def sign_board(m):
    """Вывеска компании: доска на двух столбиках. Название — картинка поверх неё."""
    h = SIGN_W / 2
    for x in (-h + 0.16, h - 0.16):
        slab(m, x - 0.035, -0.045, 0, x + 0.035, 0.0, 0.42, "#8d5f3f", 0.012, 0.01, 1)
        ball(m, x, -0.01, 0.01, (0.09, 0.07, 0.05), "#a9adb8", 8, 2.4)
    slab(m, -h, -0.035, 0.12, h, 0.025, SIGN_H - 0.005, WOOD, 0.05, 0.018, 3, "y")
    slab(m, -h + 0.035, 0.02, 0.15, h - 0.035, 0.032, SIGN_H - 0.035, "#24304d", 0.03, 0.004, 3, "y")
    for x in (-h + 0.02, h - 0.02):
        for z in (0.15, SIGN_H - 0.04):
            ball(m, x, 0.026, z, 0.012, GOLD, 6)


# ------------------------------------------------------------------ шапки ботов: координаты головы
def _dome(m, col, z, grow=0.016):
    """Тулья по форме головы от высоты z и выше."""
    r = _HEAD.r
    Blob((0, 0, 0.237), tuple(v + grow for v in r), _HEAD.e).fill(m, col, 26, floor=z)


def hat_cap(m):
    _dome(m, "#e5484d", 0.375, 0.030)
    ball(m, 0, 0.27, 0.395, (0.225, 0.155, 0.020), "#b9343c", 20)
    _HEAD.patch(m, 0, 0.92, 0.30, 0.13, "#ffffff", 2.6, (0.045, 0.030), n=20, rings=3)
    spin(m, (0, 0, 0.485), [(0.03, 0), (0.03, 0.014), (0, 0.018)], "#ffffff", 10)


def hat_phones(m):
    pts = [(0.385 * math.cos(a), 0, 0.235 + 0.325 * math.sin(a)) for a in (k * math.pi / 14 for k in range(15))]
    for p, q in zip(pts, pts[1:]):
        tube(m, p, q, 0.024, "#2c3448", n=8)
    for s in (-1, 1):
        prof = [(0, 0.32), (0.13, 0.32), (0.14, 0.35), (0.13, 0.40), (0.10, 0.42), (0, 0.42)]
        spin(m, (0, 0, 0.235), [(r, s * h) for r, h in prof], "#2c3448", 22, "x")
        spin(m, (0, 0, 0.235), [(0.085, s * 0.421), (0.075, s * 0.43), (0, s * 0.43)], "#ff5fa2", 18, "x", 0.7)
    tube(m, (-0.36, 0.05, 0.15), (-0.20, 0.33, 0.045), 0.012, "#2c3448", n=6)            # микрофон
    ball(m, -0.19, 0.335, 0.045, 0.027, "#ff5fa2", 8, glow=0.4)


def hat_propeller(m):
    _dome(m, "#ffd34e", 0.375, 0.030)
    for i, c in enumerate(("#ff6b6b", "#5bc0eb", "#7ed957", "#ff9a3c")):       # дольки
        _HEAD.patch(m, i * math.pi / 2 + math.pi / 4, 0.80, 0.42, 0.20, c, 2.4, (0.044, 0.032), n=22, rings=4)
    ball(m, 0, 0.27, 0.385, (0.21, 0.18, 0.018), "#5bc0eb", 18)
    tube(m, (0, 0, 0.47), (0, 0, 0.69), 0.014, STEEL, n=8)


def propeller(m):
    """Лопасти над шапкой: крутятся вокруг начала координат."""
    for s, c in ((1, "#ff6b6b"), (-1, "#5bc0eb")):
        slab(m, min(0, s * 0.24), -0.045 + s * 0.012, -0.006, max(0, s * 0.24), 0.045 + s * 0.012, 0.008, c, 0.04, 0.005, 3)
    ball(m, 0, 0, 0.008, 0.028, "#ffffff", 10)


def hat_wizard(m):
    col = "#6b46c9"
    spin(m, (0, 0, 0.385), [(0.20, 0), (0.43, -0.012), (0.44, 0.0), (0.43, 0.012), (0.275, 0.02)], col, 28)
    spin(m, (0, 0, 0.40), [(0.29, 0.0), (0.292, 0.06), (0.262, 0.065)], GOLD, 26)
    spin(m, (0, 0, 0.40), [(0.28, 0), (0.18, 0.21), (0.10, 0.37), (0.035, 0.50), (0, 0.51)], col, 24)
    for i, (a, h) in enumerate(((0.3, 0.14), (-0.7, 0.20), (1.6, 0.17), (-1.9, 0.12), (2.9, 0.2), (0.0, 0.30))):
        r = 0.28 - h * 0.475 + 0.008
        ball(m, math.sin(a) * r, math.cos(a) * r, 0.40 + h, 0.026 if i % 2 else 0.034, "#ffe08a", 6, glow=0.6)


def hat_crown(m):
    z = 0.425
    spin(m, (0, 0, z), [(0.225, 0), (0.24, 0.0), (0.245, 0.09), (0.225, 0.09), (0.215, 0.0)], GOLD, 28, glow=0.12)
    for i in range(8):
        a, w = i * math.tau / 8, 0.36
        p, q = [((0.236 * math.cos(b), 0.236 * math.sin(b), z + 0.085)) for b in (a - w, a + w)]
        tip = (0.262 * math.cos(a), 0.262 * math.sin(a), z + 0.20)
        for s in (1, -1):
            face(m, (p, q, tip), GOLD if s > 0 else darken(GOLD, 0.2), (s * math.cos(a), s * math.sin(a), 0.1), 0.12)
        ball(m, *tip, 0.021, "#fff0b8", 8, glow=0.3)
        ball(m, math.cos(a) * 0.243, math.sin(a) * 0.243, z + 0.045, 0.02, ("#ff5d7a", "#5bc0eb")[i % 2], 8, glow=0.35)


HATS = {"bot_cap": hat_cap, "bot_phones": hat_phones, "bot_propeller": hat_propeller, "bot_wizard": hat_wizard,
        "bot_crown": hat_crown}
HAT_TOP = {"bot_wizard": 0.36, "bot_propeller": 0.14, "bot_crown": 0.06}     # на сколько бот стал выше
PROPELLER_Z = 0.69
LAMP_Z = {"bot_wizard": 0.93, "bot_propeller": 0.75}                       # лампочка антенны — на кончике колпака


# ------------------------------------------------------------------ предметы на полу
FOOT = {"aquarium": (0.31, 0.20), "arcade": (0.23, 0.22), "ball": (0.17, 0.17), "gramophone": (0.22, 0.20)}
DECOR_Y = 0.38                  # где в клетке середина предмета: перед ним остаётся место для бота


def foot(key):
    """Полширины и полглубины предмета."""
    return FOOT.get(key, (0.18, 0.18))


def flower_pot(m):
    _pot(m, "#e8734a", 0.18, 0.24)
    spin(m, (0, 0, 0.12), [(0.166, 0), (0.172, 0.03)], "#fff0dc", 18)
    tube(m, (0, 0, 0.2), (0.01, 0, 0.62), 0.016, LEAVES[2], n=7)
    for s, z in ((1, 0.32), (-1, 0.40)):
        for k in (1, -1):
            face(m, ((0, 0, z), (s * 0.10, k * 0.05, z + 0.09), (s * 0.21, 0, z + 0.07)), LEAVES[(s + 1) // 2], (0, 0, 1))
            face(m, ((0, 0, z), (s * 0.10, k * 0.05, z + 0.09), (s * 0.21, 0, z + 0.07)), LEAVES[2], (0, 0, -1))


def bloom(m):
    """Цветок, лицом вверх-вперёд; распускается увеличением."""
    for ring, n, col, lift in ((0.17, 8, "#ff7aa2", 0.03), (0.115, 7, "#ff9dbb", 0.055)):
        for i in range(n):
            a = i * math.tau / n + ring
            ball(m, math.cos(a) * ring * 0.62, lift * 0.4, math.sin(a) * ring * 0.62, (ring * 0.36, 0.022, ring * 0.36), col, 10)
    ball(m, 0, 0.035, 0, (0.055, 0.035, 0.055), "#ffd34e", 12, glow=0.15)


def cactus_pot(m):
    _pot(m, "#5fa8e8", 0.17, 0.20)


def cactus(m):
    """Сам кактус: качается от земли в горшке."""
    green = "#3f9f63"
    parts = (((0, 0, 0.25), (0.115, 0.115, 0.27)), ((0.19, 0, 0.32), (0.055, 0.055, 0.11)), ((-0.18, 0, 0.24), (0.05, 0.05, 0.09)))
    for c, r in parts:
        ball(m, *c, r, green, 16, 2.4)
    tube(m, (0.08, 0, 0.24), (0.19, 0, 0.25), 0.045, green, n=8)
    tube(m, (-0.08, 0, 0.18), (-0.18, 0, 0.19), 0.04, green, n=8)
    for c, r in parts:
        for i in range(6):
            for k in range(3):
                a, z = i * math.tau / 6 + k * 0.5, (k - 1) * 0.5
                q = math.sqrt(1 - z * z)
                p = (c[0] + math.cos(a) * r[0] * q, c[1] + math.sin(a) * r[1] * q, c[2] + z * r[2])
                tube(m, p, (p[0] + math.cos(a) * 0.022, p[1] + math.sin(a) * 0.022, p[2] + 0.004), 0.004, "#f4f7e4", 0.001, 4)
    ball(m, 0.02, 0.01, 0.53, (0.05, 0.05, 0.035), "#ff7aa2", 10)
    for s in (-1, 1):                                   # мордочка
        ball(m, s * 0.04, 0.108, 0.31, (0.013, 0.008, 0.018), INK, 6)
    for i in range(5):
        a = math.pi * (1.15 + 0.7 * i / 4)
        ball(m, math.cos(a) * 0.03, 0.114, 0.28 + math.sin(a) * 0.018, 0.0055, INK, 5)


def beach_ball(m, n=24, r=0.165):
    """Мяч из цветных долек; начало координат в его середине."""
    cols = [lin(c) for c in ("#ff5d5d", "#ffffff", "#4f9ff0", "#ffffff", "#ffd34e", "#ffffff")]
    for j in range(n):
        a, b = j * math.tau / n, (j + 1) * math.tau / n
        tail = (*cols[j * 6 // n], 0.0)
        rows = []
        for i in range(13):
            s, c = math.sin(math.pi * i / 12), math.cos(math.pi * i / 12)
            rows.append([(s * math.cos(q) * r, s * math.sin(q) * r, c * r, s * math.cos(q), s * math.sin(q), c) + tail for q in (a, b)])
        grid(m, rows)
    for s in (-1, 1):
        ball(m, 0, 0, s * r * 0.97, (0.035, 0.035, 0.01), "#ffffff", 10)


def lamp_stand(m):
    spin(m, (0, 0, 0), [(0, 0), (0.15, 0), (0.15, 0.025), (0.03, 0.05), (0.016, 0.08), (0.016, 0.92), (0, 0.92)], GOLD, 20)
    tube(m, (0.09, 0, 0.82), (0.09, 0, 0.62), 0.004, STEEL, n=4)
    ball(m, 0.09, 0, 0.61, 0.014, GOLD, 6)


def lamp_shade(m, on):
    col, glow = ("#ffdf9a", 0.75) if on else ("#c9b48c", 0.0)
    spin(m, (0, 0, 0.78), [(0.20, 0), (0.125, 0.25)], col, 26, glow=glow)
    spin(m, (0, 0, 0.78), [(0.195, 0.004), (0, 0.03)], "#fff6d8" if on else "#8f8264", 22, glow=glow)
    for r, z in ((0.203, 0), (0.128, 0.245)):
        spin(m, (0, 0, 0.78 + z), [(r, -0.008), (r + 0.006, 0), (r, 0.012)], "#e8734a", 24)


def gnome(m, wink):
    for s in (-1, 1):
        ball(m, s * 0.07, 0.04, 0.03, (0.06, 0.09, 0.045), "#5b3d2a", 10, floor=0)
    ball(m, 0, 0, 0.19, (0.155, 0.135, 0.165), "#3f74e0", 18, 2.3)
    spin(m, (0, 0, 0.17), [(0.15, -0.018), (0.163, 0), (0.15, 0.018)], "#5b3d2a", 20)
    slab(m, -0.03, 0.135, 0.15, 0.03, 0.165, 0.19, GOLD, 0.008, 0.005, 1)
    for s in (-1, 1):
        tube(m, (s * 0.13, 0.0, 0.27), (s * 0.13, 0.10, 0.18), 0.036, "#3560c0", 0.03, 8)
        ball(m, s * 0.13, 0.115, 0.17, 0.035, "#ffd9b8", 8)
    ball(m, 0, 0.0, 0.38, (0.115, 0.105, 0.10), "#ffd9b8", 16)
    ball(m, 0, 0.065, 0.295, (0.115, 0.075, 0.115), "#ffffff", 14, 2.3)                  # борода
    ball(m, 0, 0.12, 0.375, 0.03, "#ff9d86", 9)
    for s in (-1, 1):
        if s > 0 and wink:
            tube(m, (0.028, 0.105, 0.408), (0.066, 0.092, 0.408), 0.007, INK, n=5)
        else:
            ball(m, s * 0.047, 0.094, 0.41, (0.013, 0.01, 0.018), INK, 7)
        ball(m, s * 0.035, 0.108, 0.348, (0.04, 0.02, 0.016), "#ffffff", 8)
    spin(m, (0, 0, 0.42), [(0.125, -0.01), (0.135, 0.01), (0.10, 0.10), (0.05, 0.23), (0, 0.34)], "#e5484d", 20)


def gramophone(m):
    slab(m, -0.20, -0.17, 0, 0.20, 0.17, 0.26, "#8d5f3f", 0.03, 0.015)
    slab(m, -0.215, -0.185, 0.25, 0.215, 0.185, 0.29, "#b5774a", 0.035, 0.014)
    slab(m, -0.14, 0.165, 0.06, 0.14, 0.178, 0.20, "#c98a54", 0.02, 0.005, axis="y")
    tube(m, (0.20, 0.03, 0.15), (0.26, 0.03, 0.15), 0.01, GOLD, n=6)
    tube(m, (0.26, 0.03, 0.15), (0.26, 0.03, 0.09), 0.01, GOLD, n=6)
    # рупор: изогнутая труба, раструб смотрит вперёд и вверх
    pts = [(0, -0.15, 0.28), (0, -0.17, 0.44), (0, -0.14, 0.55), (0, -0.06, 0.61)]
    for i, (p, q) in enumerate(zip(pts, pts[1:])):
        tube(m, p, q, 0.022 + i * 0.006, GOLD, 0.028 + i * 0.006, 10)
    d, c = (0.0, 0.83, 0.56), pts[-1]
    u, w = (1.0, 0.0, 0.0), (0.0, -0.56, 0.83)
    prof = ((0.0, 0.038), (0.08, 0.06), (0.15, 0.10), (0.20, 0.155), (0.225, 0.215))
    for sg in (1, -1):
        rows = []
        for n, ((h, r), (h1, r1)) in enumerate(zip(prof, (*prof[1:], (0.23, 0.26)))):
            col = GOLD if sg > 0 else mix("#7a4a12", "#ffd873", n / 4)          # внутри темнее к горлу
            tail = (*lin(col), 0.06 if sg > 0 else 0.55)
            slope = math.atan2(r1 - r, h1 - h)
            row = []
            for j in range(49):
                a = j * math.tau / 48
                r = (prof[n][1] - (0.0 if sg > 0 else 0.010)) * (1 + 0.07 * (n / 4) ** 2 * math.cos(a * 8))       # край лепестками
                rd = [u[k] * math.cos(a) + w[k] * math.sin(a) for k in range(3)]
                nv = [sg * (rd[k] * math.cos(slope) - d[k] * math.sin(slope)) for k in range(3)]
                row.append(tuple(c[k] + d[k] * (h if sg > 0 else h + 0.012) + rd[k] * r for k in range(3)) + tuple(nv) + tail)
            rows.append(row)
        grid(m, rows)
    tube(m, (0.15, -0.10, 0.31), (0.06, 0.03, 0.315), 0.008, STEEL, n=6)


def record(m):
    """Пластинка с меткой: по ней видно, что крутится."""
    spin(m, (0, 0, 0), [(0, 0), (0.135, 0), (0.135, 0.01), (0.05, 0.012)], "#1f2430", 28)
    spin(m, (0, 0, 0), [(0.05, 0.013), (0, 0.014)], "#ff6b6b", 18)
    for a in (0.0, math.pi):
        slab(m, math.cos(a) * 0.09 - 0.03, -0.006, 0.0105, math.cos(a) * 0.09 + 0.03, 0.006, 0.0135, "#8792ad", 0.004, 0.001, 1)


def note(m):
    """Нота, размер около 1."""
    ball(m, -0.25, 0, -0.5, (0.32, 0.12, 0.24), "#ffffff", 10, glow=0.6)
    slab(m, 0.0, -0.05, -0.5, 0.10, 0.05, 0.7, "#ffffff", 0.02, 0.02, 1, glow=0.6)
    face(m, ((0.1, 0.03, 0.7), (0.5, 0.03, 0.35), (0.4, 0.03, 0.15), (0.1, 0.03, 0.4)), "#ffffff", (0, 1, 0), 0.6)


TANK = (0.28, 0.165, 0.30, 0.66)                        # полширины, полглубины, дно и верх воды


def aquarium(m):
    w, d, z0, z1 = TANK
    slab(m, -w - 0.02, -d - 0.02, 0, w + 0.02, d + 0.02, z0 - 0.03, WOOD, 0.03, 0.015, glow=0.0)
    for s in (-1, 1):
        slab(m, s * 0.14 - 0.11, d + 0.015, 0.04, s * 0.14 + 0.11, d + 0.03, z0 - 0.07, lighten(WOOD, 0.15), 0.015, 0.006, axis="y")
    slab(m, -w - 0.01, -d - 0.01, z0 - 0.03, w + 0.01, d + 0.01, z0, "#2c3448", 0.02, 0.008)
    slab(m, -w + 0.01, -d + 0.01, z0, w - 0.01, d - 0.01, z0 + 0.04, "#f0d59a", 0.02, 0.01)
    slab(m, -w, -d, z0, w, -d + 0.008, z1, "#2f86c9", 0.01, 0.003, 1, "y", glow=0.25)       # задняя стенка
    slab(m, -w - 0.012, -d - 0.012, z1 + 0.02, w + 0.012, d + 0.012, z1 + 0.06, "#2c3448", 0.02, 0.008)
    for x in (-w, w):
        for y in (-d, d):
            tube(m, (x, y, z0), (x, y, z1 + 0.03), 0.008, "#2c3448", n=5)
    for i, x in enumerate((-0.20, -0.15, 0.19)):
        for k in range(4):
            ball(m, x + 0.012 * (-1) ** k, -0.07 + i * 0.03, z0 + 0.06 + k * 0.05, (0.02, 0.014, 0.034), LEAVES[i % 3], 7)
    stamp(m, proto(_castle), 0.06, -0.06, z0 + 0.03)


def _castle(m):
    slab(m, -0.05, -0.03, 0, 0.05, 0.03, 0.09, "#c9ccd8", 0.008, 0.005, 1)
    for x in (-0.055, 0.055):
        spin(m, (x, 0, 0), [(0.026, 0), (0.026, 0.12), (0, 0.12)], "#dfe2ec", 10)
        spin(m, (x, 0, 0.12), [(0.032, 0), (0, 0.05)], "#ff8a5c", 10)


def fish(m):
    """Рыбка носом к +x. Цвет задаёт кадр."""
    ball(m, 0, 0, 0, (0.045, 0.018, 0.028), "#ffffff", 12, glow=0.25)
    for s in (1, -1):
        face(m, ((-0.035, s * 0.001, 0), (-0.075, s * 0.001, 0.03), (-0.065, s * 0.001, 0), (-0.075, s * 0.001, -0.03)), "#ffffff",
             (0, s, 0), 0.25)
        ball(m, 0.027, s * 0.014, 0.006, 0.006, "#101522", 5)


def arcade(m):
    dark = "#2d2f5e"
    slab(m, -0.20, -0.18, 0, 0.20, 0.13, 0.40, dark, 0.03, 0.012)
    slab(m, -0.20, -0.18, 0.38, 0.20, 0.02, 0.98, dark, 0.03, 0.012)
    for s in (-1, 1):                                   # боковины
        x0, x1 = sorted((s * 0.19, s * 0.22))
        slab(m, x0, -0.19, 0, x1, 0.16, 0.44, "#ff5fa2", 0.03, 0.006, axis="x")
        slab(m, x0, -0.19, 0.40, x1, 0.06, 1.02, "#ff5fa2", 0.03, 0.006, axis="x")
    face(m, ((-0.19, 0.03, 0.47), (0.19, 0.03, 0.47), (0.19, 0.19, 0.40), (-0.19, 0.19, 0.40)), "#454a8a", (0, 0.4, 1))
    slab(m, -0.19, 0.12, 0.35, 0.19, 0.19, 0.40, "#454a8a", 0.01, 0.005, 1)
    tube(m, (-0.10, 0.10, 0.43), (-0.10, 0.10, 0.51), 0.009, STEEL, n=6)
    ball(m, -0.10, 0.10, 0.52, 0.024, "#ff5d5d", 9)
    for i, c in enumerate(("#ffd34e", "#6dffb0", "#5bc0eb")):
        ball(m, 0.02 + i * 0.055, 0.10 + (i % 2) * 0.02, 0.44, (0.02, 0.02, 0.012), c, 8, glow=0.5)
    slab(m, -0.09, 0.13, 0.12, 0.09, 0.142, 0.28, "#191b38", 0.015, 0.004, axis="y")
    for x in (-0.04, 0.04):
        slab(m, x - 0.012, 0.14, 0.20, x + 0.012, 0.147, 0.24, "#ffd34e", 0.004, 0.002, 1, "y", glow=0.6)


ALIEN = ("0010100", "0111110", "1101011", "1111111", "0100010")


def arcade_lights(m, i):
    """Экран и вывеска автомата в кадре i из четырёх."""
    slab(m, -0.18, 0.02, 0.86, 0.18, 0.055, 0.97, ("#ffd34e", "#6dffb0", "#5bc0eb", "#ff9a3c")[i], 0.02, 0.006, axis="y", glow=0.9)
    slab(m, -0.165, 0.018, 0.50, 0.165, 0.03, 0.83, "#0e1230", 0.015, 0.004, axis="y", glow=0.4)
    y, s = 0.033, 0.019
    for k in range(2):
        x0, z0 = -0.13 + k * 0.14 + (i % 2) * 0.012, 0.77 - (i // 2) * 0.02
        for r, row in enumerate(ALIEN):
            for c, on in enumerate(row):
                if on == "1":
                    x, z = x0 + c * s * 0.9, z0 - r * s
                    face(m, ((x, y, z), (x + s * 0.8, y, z), (x + s * 0.8, y, z + s * 0.85), (x, y, z + s * 0.85)),
                         ("#6dffb0", "#ff8ab8")[k], (0, 1, 0), 1.0)
    x = -0.06 + i * 0.03
    face(m, ((x - 0.03, y, 0.53), (x + 0.03, y, 0.53), (x + 0.03, y, 0.545), (x - 0.03, y, 0.545)), "#ffffff", (0, 1, 0), 1.0)
    z = 0.57 + i * 0.03
    face(m, ((x - 0.004, y, z), (x + 0.004, y, z), (x + 0.004, y, z + 0.025), (x - 0.004, y, z + 0.025)), "#ffd34e", (0, 1, 0), 1.0)


def statue(m):
    stamp(m, proto(gold_bot), 0, 0, 0, 0, 0.52)


SHAPES = {
    "kiosk": kiosk, "awning": awning, "sign": sign_board, "propeller": propeller, "note": note, "fish": fish,
    "flower": flower_pot, "bloom": bloom, "cactus_pot": cactus_pot, "cactus": cactus, "ball": beach_ball,
    "lamp": lamp_stand, "shade_on": lambda m: lamp_shade(m, True), "shade_off": lambda m: lamp_shade(m, False),
    "gnome": lambda m: gnome(m, False), "gnome_wink": lambda m: gnome(m, True), "gramophone": gramophone, "record": record,
    "aquarium": aquarium, "arcade": arcade, "statue": statue,
    "cube": lambda m: m.box(0, 0, 0, 1, 1, 1, "#ffffff", 0),
}
