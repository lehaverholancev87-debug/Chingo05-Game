"""Детали для макетов Figma: каждая функция возвращает фрагмент SVG (строку).

Цвета и радиусы берутся из office_game/qt/theme.py, иконки — из игры (icons.json).
id групп становятся именами слоёв в Figma. Запуск макета: python design/figma/src/<макет>.py"""
import base64
import json
import os
import re
import sys
import xml.etree.ElementTree as ET
from html import escape

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.dirname(HERE)
ROOT = os.path.dirname(os.path.dirname(OUT))
sys.path.insert(0, ROOT)
from office_game.qt import theme as T  # noqa: E402

FONT, MONO = "Inter", "JetBrains Mono"          # есть в Figma без установки; в игре Segoe UI и Cascadia Mono
ICONS = json.load(open(os.path.join(HERE, "icons.json"), encoding="utf-8"))


def mix(a, b, t):
    ca, cb = [[int(c[i:i + 2], 16) for i in (1, 3, 5)] for c in (a, b)]
    return "#%02x%02x%02x" % tuple(round(x + (y - x) * t) for x, y in zip(ca, cb))


def g(name, *parts, x=0, y=0, opacity=None):
    """Группа = именованный слой; x, y — сдвиг содержимого."""
    tr = f' transform="translate({x} {y})"' if x or y else ""
    op = f' opacity="{opacity}"' if opacity is not None else ""
    return f'<g id="{escape(name, quote=True)}"{tr}{op}>' + "".join(parts) + "</g>"


def rect(x, y, w, h, fill="none", r=0, stroke=None, sw=1, opacity=None, dash=None, name=None, filt=None):
    a = f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{fill}"'
    if name:
        a += f' id="{escape(name, quote=True)}"'
    if r:
        a += f' rx="{r}"'
    if stroke:
        a += f' stroke="{stroke}" stroke-width="{sw}"'
    if dash:
        a += f' stroke-dasharray="{dash}"'
    if opacity is not None:
        a += f' opacity="{opacity}"'
    if filt:
        a += f' filter="url(#{filt})"'
    return a + "/>"


def circle(cx, cy, r, fill="none", stroke=None, sw=1, opacity=None):
    s = f' stroke="{stroke}" stroke-width="{sw}"' if stroke else ""
    o = f' opacity="{opacity}"' if opacity is not None else ""
    return f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="{fill}"{s}{o}/>'


def path(d, stroke=None, sw=2, fill="none", dash=None, opacity=None):
    s = f' stroke="{stroke}" stroke-width="{sw}" stroke-linecap="round" stroke-linejoin="round"' if stroke else ""
    s += f' stroke-dasharray="{dash}"' if dash else ""
    s += f' opacity="{opacity}"' if opacity is not None else ""
    return f'<path d="{d}" fill="{fill}"{s}/>'


def text(x, y, s, size=13, color=T.TEXT, weight=400, anchor="start", mono=False):
    """y — базовая линия. Для центра по высоте cy: y = cy + size * 0.36."""
    return (f'<text x="{x}" y="{round(y, 2)}" font-family="{MONO if mono else FONT}" font-size="{size}" '
            f'font-weight="{weight}" fill="{color}" text-anchor="{anchor}" xml:space="preserve">{escape(s)}</text>')


def para(x, y, lines, size=13, color=T.TEXT, weight=400, lh=None):
    """Абзац: строки уже разбиты вручную (в SVG нет переноса)."""
    lh = lh or round(size * 1.5)
    return "".join(text(x, y + i * lh, s, size, color, weight) for i, s in enumerate(lines))


def text_w(s, size=13, weight=400, mono=False):
    """Оценка ширины текста Inter/JetBrains Mono, с небольшим запасом."""
    if mono:
        return len(s) * size * 0.6
    k = 0.0
    for c in s:
        k += .28 if c in " .,:;!|'il·()" else .86 if c in "МШЩЮЖФмшщюжфWMwm" else .68 if c.isupper() else .59
    return k * size * (1.03 if weight >= 600 else 1)


def icon(name, x, y, size=16, color=T.TEXT):
    """Иконка игры; x, y — левый верхний угол."""
    k = size / 16
    return f'<g id="icon/{name}" transform="translate({x} {y}) scale({k})">{ICONS[name].replace("{c}", color)}</g>'


BTN = {     # вид: (фон, рамка, текст, иконка)
    "primary": (T.ACCENT, None, T.ON_ACCENT, T.ON_ACCENT),
    "primary-hover": (T.ACCENT_HOVER, None, T.ON_ACCENT, T.ON_ACCENT),
    "secondary": (T.SURFACE_2, T.BORDER, T.TEXT, T.TEXT),
    "ghost": ("none", None, T.MUTED, T.MUTED),
    "ghost-hover": (T.SURFACE_3, None, T.TEXT, T.TEXT),
    "danger": (T.SURFACE_2, T.BORDER, T.BAD, T.BAD),
    "stop": (mix(T.SURFACE_2, T.BAD, .22), T.BAD, T.TEXT, T.BAD),
    "disabled": (T.SURFACE_2, None, T.FAINT, T.FAINT),
}


def button(x, y, label="", ic=None, kind="secondary", h=30, w=None, size=13):
    """Кнопка. Без подписи — квадратная с иконкой. Ширину можно задать через w."""
    bg, bd, fg, icol = BTN[kind]
    tw = text_w(label, size, 600) if label else 0
    inner = tw + (14 if ic else 0) + (6 if ic and label else 0)
    w = w or (h if not label else round(inner + 24))
    x0 = (w - inner) / 2
    out = [rect(.5 if bd else 0, .5 if bd else 0, w - (1 if bd else 0), h - (1 if bd else 0), bg, T.RADIUS_S, bd)]
    if ic:
        out.append(icon(ic, round(x0, 1), (h - 14) / 2, 14, icol))
        x0 += 20
    if label:
        out.append(text(round(x0, 1), h / 2 + size * .36, label, size, fg, 600))
    return g(f"button/{kind}" + (f"/{label or ic}"), *out, x=x, y=y)


def keycap(x, y, key, active=False):
    w = max(18, round(text_w(key, 10, 600) + 10))
    c = T.ACCENT if active else T.BORDER
    return g(f"keycap/{key}", rect(.5, .5, w - 1, 17, T.ACCENT_SOFT if active else T.SURFACE_2, 4, c),
             text(w / 2, 12.7, key, 10, T.ACCENT if active else T.MUTED, 600, "middle"), x=x, y=y)


PANEL_ICON = {"output": "terminal", "shop": "bag", "quests": "target", "career": "trophy",
              "help": "help", "hint": "bulb", "code": "code"}


def panel(name, title, x, y, w, h, body, key=None, active=False, left="", right=""):
    """Окно игры: тень, корпус, шапка 48 px. body рисуется от (0,0) = левый верх окна, тело с y=49.
    left/right — уже готовые кнопки шапки в координатах окна (y=10 при высоте 28)."""
    out = []
    if active:
        out.append(rect(-1, -1, w + 2, h + 2, "none", T.RADIUS_L + 1.5, T.ACCENT, 3, .18, name="active ring"))
    out.append(rect(.5, .5, w - 1, h - 1, T.SURFACE, T.RADIUS_L, name="surface", filt="shadow"))
    out.append(f'<path id="header" d="M.5 48V16.5a16 16 0 0 1 16-16H{w - 16.5}a16 16 0 0 1 16 16V48Z" fill="url(#head)"/>')
    out.append(rect(1, 48, w - 2, 1, T.BORDER_SOFT, name="divider"))
    out.append(body)
    tx = 10
    out.append(g("title icon", rect(0, 0, 28, 28, T.ACCENT_SOFT if active else T.SURFACE_3, T.RADIUS_S),
                 icon(PANEL_ICON.get(name, "code"), 6, 6, 16, T.ACCENT_HOVER if active else T.MUTED), x=10, y=10))
    tx = 48
    out.append(text(tx, 24 + 5, title, 14, T.TEXT, 600))
    if key:
        out.append(keycap(round(tx + text_w(title, 14, 600) + 8), 15, key, active))
    out += [left, right, button(w - 38, 10, ic="close", kind="ghost", h=28)]
    bd = mix(T.BORDER, T.ACCENT, .6) if active else T.BORDER
    out.append(rect(.5, .5, w - 1, h - 1, "none", T.RADIUS_L, bd, name="border"))
    return g(f"window/{name}", *out, x=x, y=y)


def progress(x, y, w, frac, h=6, color=T.ACCENT, track=T.SURFACE_3):
    out = [rect(0, 0, w, h, track, h / 2)]
    if frac > 0:
        out.append(rect(0, 0, round(max(h, w * frac), 1), h, color, h / 2))
    return g("progress", *out, x=x, y=y)


def office(x, y, w):
    """Сцена офиса (растр 2x из рендера игры) шириной w; возвращает (svg, высота)."""
    p = os.path.join(HERE, "office.png")
    b = open(p, "rb").read()
    pw, ph = int.from_bytes(b[16:20], "big"), int.from_bytes(b[20:24], "big")
    h = round(w * ph / pw, 1)
    return (f'<image id="office scene" x="{x}" y="{y}" width="{w}" height="{h}" '
            f'href="data:image/png;base64,{base64.b64encode(b).decode()}"/>', h)


def void(x, y, w, h):
    """Фон-«пустота» вокруг офиса."""
    return g("void background", rect(x, y, w, h, "url(#void)"), rect(x, y, w, h, "url(#nebA)"),
             rect(x, y, w, h, "url(#nebB)"))


DEFS = f"""<defs>
<linearGradient id="void" x1="0" y1="0" x2="0.3" y2="1"><stop offset="0" stop-color="{T.VOID_TOP}"/><stop offset="0.55" stop-color="{T.CANVAS}"/><stop offset="1" stop-color="{T.VOID_BOTTOM}"/></linearGradient>
<radialGradient id="nebA" cx="0.18" cy="0.12" r="0.6"><stop offset="0" stop-color="{T.NEBULA_A}" stop-opacity="0.27"/><stop offset="0.45" stop-color="{T.NEBULA_A}" stop-opacity="0.09"/><stop offset="1" stop-color="{T.NEBULA_A}" stop-opacity="0"/></radialGradient>
<radialGradient id="nebB" cx="0.88" cy="0.92" r="0.55"><stop offset="0" stop-color="{T.NEBULA_B}" stop-opacity="0.22"/><stop offset="0.45" stop-color="{T.NEBULA_B}" stop-opacity="0.07"/><stop offset="1" stop-color="{T.NEBULA_B}" stop-opacity="0"/></radialGradient>
<linearGradient id="head" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{T.HEADER}"/><stop offset="1" stop-color="{T.SURFACE}"/></linearGradient>
<filter id="shadow" x="-15%" y="-15%" width="130%" height="135%" color-interpolation-filters="sRGB"><feFlood flood-opacity="0" result="BackgroundImageFix"/><feColorMatrix in="SourceAlpha" type="matrix" values="0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 127 0" result="hardAlpha"/><feOffset dy="8"/><feGaussianBlur stdDeviation="14"/><feColorMatrix type="matrix" values="0 0 0 0 0.016 0 0 0 0 0.02 0 0 0 0 0.05 0 0 0 0.55 0"/><feBlend mode="normal" in2="BackgroundImageFix" result="effect1_dropShadow"/><feBlend mode="normal" in="SourceGraphic" in2="effect1_dropShadow" result="shape"/></filter>
</defs>"""


def save(filename, w, h, *parts, bg=None):
    """Пишет design/figma/<filename>.svg, проверяет его и рисует превью <filename>.png в папку PREVIEW."""
    s = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" fill="none">'
         + DEFS + (rect(0, 0, w, h, bg, name="background") if bg else "") + "\n".join(parts) + "</svg>")
    ET.fromstring(s)
    bad = [t for t in ("<style", "class=", "<foreignObject", "<use", "dominant-baseline", "<script") if t in s]
    if bad:
        raise SystemExit(f"{filename}: Figma не поймёт {bad}")
    out = os.path.join(OUT, filename + ".svg")
    open(out, "w", encoding="utf-8", newline="\n").write(s)
    print(filename, f"{w}x{h}", f"{len(s) // 1024} KB", "текстов:", s.count("<text"), "групп:", s.count("<g id"))
    prev = os.environ.get("PREVIEW")
    if prev:
        preview(s, w, h, os.path.join(prev, filename + ".png"))


def preview(s, w, h, dst):
    """Черновой просмотр через Qt: шрифты подменены на системные (Inter чуть шире Segoe UI)."""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    os.environ.setdefault("QT_QPA_FONTDIR", "C:/Windows/Fonts")
    from PySide6.QtCore import QByteArray
    from PySide6.QtGui import QGuiApplication, QImage, QPainter
    from PySide6.QtSvg import QSvgRenderer
    global _app
    _app = QGuiApplication.instance() or QGuiApplication([])
    s = s.replace(f'font-family="{FONT}"', 'font-family="Segoe UI"').replace(f'font-family="{MONO}"', 'font-family="Consolas"')
    s = re.sub(r'(font-family="Segoe UI" font-size=")([\d.]+)', lambda m: m.group(1) + f"{float(m.group(2)) * 1.05:.2f}", s)
    r = QSvgRenderer(QByteArray(s.encode()))
    im = QImage(w, h, QImage.Format_ARGB32_Premultiplied)
    im.fill(0)
    p = QPainter(im)
    p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing | QPainter.SmoothPixmapTransform)
    r.render(p)
    p.end()
    im.save(dst)
