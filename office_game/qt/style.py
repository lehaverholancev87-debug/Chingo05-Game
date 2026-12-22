"""Общая отделка Qt-интерфейса: цвета, шрифты, таблица стилей (QSS) и мягкие тени.

Всё берётся из theme.py, здесь только то, что из токенов собирается."""

import sys
from functools import lru_cache

from PySide6.QtCore import QRect, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QImage, QPainter, QPainterPath, QPixmap

from . import theme as T


# ------------------------------------------------------------------ цвета
def qc(hex_color, alpha=255):
    """QColor из «#rrggbb» с прозрачностью 0..255."""
    c = QColor(hex_color)
    c.setAlpha(int(alpha))
    return c


def mix(a, b, t):
    """Смесь двух цветов «#rrggbb»: t=0 — a, t=1 — b."""
    ca, cb = QColor(a), QColor(b)
    r = round(ca.red() + (cb.red() - ca.red()) * t)
    g = round(ca.green() + (cb.green() - ca.green()) * t)
    bl = round(ca.blue() + (cb.blue() - ca.blue()) * t)
    return "#%02x%02x%02x" % (r, g, bl)


def money_str(v):
    return f"${v:,.0f}".replace(",", " ")


# ------------------------------------------------------------------ шрифты
HINTING = QFont.PreferFullHinting if sys.platform == "win32" else QFont.PreferDefaultHinting


def font(size=10.0, weight=QFont.Normal, family=None):
    f = QFont(family or T.FAMILY)
    f.setPointSizeF(size)
    f.setWeight(weight)
    f.setHintingPreference(HINTING)
    f.setStyleStrategy(QFont.PreferAntialias)
    return f


def semi(size=10.0):
    return font(size, QFont.DemiBold)


@lru_cache(maxsize=1)
def mono_family():
    """Первый установленный моноширинный шрифт из theme.MONO."""
    fams = set(QFontDatabase.families())
    for name in T.MONO:
        if name in fams:
            return name
    return QFontDatabase.systemFont(QFontDatabase.FixedFont).family()


def mono(size=10.0):
    f = font(size, family=mono_family())
    f.setStyleHint(QFont.Monospace)
    f.setFixedPitch(True)
    return f


# ------------------------------------------------------------- рисование
def rounded(rect, r):
    path = QPainterPath()
    path.addRoundedRect(QRectF(rect), r, r)
    return path


def rounded_top(rect, r):
    """Прямоугольник со скруглёнными только верхними углами."""
    rect = QRectF(rect)
    path = QPainterPath()
    path.moveTo(rect.left(), rect.bottom())
    path.lineTo(rect.left(), rect.top() + r)
    path.arcTo(QRectF(rect.left(), rect.top(), 2 * r, 2 * r), 180, -90)
    path.lineTo(rect.right() - r, rect.top())
    path.arcTo(QRectF(rect.right() - 2 * r, rect.top(), 2 * r, 2 * r), 90, -90)
    path.lineTo(rect.right(), rect.bottom())
    path.closeSubpath()
    return path


# ------------------------------------------------------------------ тени
class Shadow:
    """Мягкая тень под скруглённой карточкой: размытие считается один раз и режется
    на 9 кусков, поэтому рисовать её каждый кадр почти ничего не стоит."""

    def __init__(self, radius, blur, alpha, color=T.SHADOW, dy=0):
        self.r, self.blur, self.alpha, self.color, self.dy = radius, blur, alpha, color, dy
        self.c = blur + radius + blur          # сторона угла среза
        self._nine = None
        self._small = {}

    @staticmethod
    def _blurred(w, h, r, blur, color, alpha):
        from PIL import Image, ImageDraw, ImageFilter
        W, H = w + 2 * blur, h + 2 * blur
        img = Image.new("L", (W, H), 0)
        ImageDraw.Draw(img).rounded_rectangle([blur, blur, blur + w - 1, blur + h - 1], radius=r,
                                              fill=int(alpha))
        img = img.filter(ImageFilter.GaussianBlur(blur / 2))
        c = QColor(color)
        rgba = Image.new("RGBA", (W, H), (c.red(), c.green(), c.blue(), 0))
        rgba.putalpha(img)
        data = rgba.tobytes("raw", "RGBA")
        q = QImage(data, W, H, 4 * W, QImage.Format_RGBA8888).copy()
        return QPixmap.fromImage(q)

    def _nine_pix(self):
        if self._nine is None:
            side = 2 * self.c + 4 - 2 * self.blur         # прямоугольник внутри картинки
            self._nine = self._blurred(side, side, self.r, self.blur, self.color, self.alpha)
        return self._nine

    def paint(self, p, rect):
        """Тень под карточкой rect (QRect, координаты рисующего)."""
        x, y, w, h = rect.x(), rect.y() + self.dy, rect.width(), rect.height()
        b = self.blur
        if w < 2 * self.c or h < 2 * self.c:
            key = (w, h)
            pm = self._small.get(key)
            if pm is None:
                if len(self._small) > 64:
                    self._small.clear()
                pm = self._small[key] = self._blurred(w, h, self.r, b, self.color, self.alpha)
            p.drawPixmap(x - b, y - b, pm)
            return
        pm = self._nine_pix()
        S = pm.width()
        c = self.c
        X0, Y0, X1, Y1 = x - b, y - b, x + w + b, y + h + b     # тень целиком
        mid = S - 2 * c
        # углы
        p.drawPixmap(X0, Y0, pm, 0, 0, c, c)
        p.drawPixmap(X1 - c, Y0, pm, S - c, 0, c, c)
        p.drawPixmap(X0, Y1 - c, pm, 0, S - c, c, c)
        p.drawPixmap(X1 - c, Y1 - c, pm, S - c, S - c, c, c)
        # края: растягиваем середину
        iw, ih = (X1 - X0) - 2 * c, (Y1 - Y0) - 2 * c
        if iw > 0:
            p.drawPixmap(QRect(X0 + c, Y0, iw, c), pm, QRect(c, 0, mid, c))
            p.drawPixmap(QRect(X0 + c, Y1 - c, iw, c), pm, QRect(c, S - c, mid, c))
        if ih > 0:
            p.drawPixmap(QRect(X0, Y0 + c, c, ih), pm, QRect(0, c, c, mid))
            p.drawPixmap(QRect(X1 - c, Y0 + c, c, ih), pm, QRect(S - c, c, c, mid))
        # середина под карточкой не видна, её не рисуем


PANEL_SHADOW = None
PANEL_SHADOW_ACTIVE = None
SMALL_SHADOW = None


def shadows():
    """Тени создаются после QApplication (нужен QPixmap)."""
    global PANEL_SHADOW, PANEL_SHADOW_ACTIVE, SMALL_SHADOW
    if PANEL_SHADOW is None:
        PANEL_SHADOW = Shadow(T.RADIUS_L, 28, 120, dy=8)
        PANEL_SHADOW_ACTIVE = Shadow(T.RADIUS_L, 28, 165, dy=9)
        SMALL_SHADOW = Shadow(T.RADIUS_M, 16, 110, dy=4)
    return PANEL_SHADOW, PANEL_SHADOW_ACTIVE, SMALL_SHADOW


# ---------------------------------------------------------------- QSS
def stylesheet():
    E = T.EDITOR
    danger_soft = mix(T.SURFACE_2, T.BAD, 0.22)
    danger_press = mix(T.SURFACE_2, T.BAD, 0.32)
    return f"""
* {{ outline: none; }}
QWidget {{ color: {T.TEXT}; }}
QLabel {{ background: transparent; }}
QLabel[tone="muted"] {{ color: {T.MUTED}; }}
QLabel[tone="faint"] {{ color: {T.FAINT}; }}
QLabel[tone="accent"] {{ color: {T.ACCENT}; }}
QLabel[tone="good"] {{ color: {T.GOOD}; }}
QLabel[tone="warn"] {{ color: {T.WARN}; }}
QLabel[tone="bad"] {{ color: {T.BAD}; }}
QLabel[tone="money"] {{ color: {T.MONEY}; }}
QLabel[tone="gold"] {{ color: {T.GOLD}; }}
QToolTip {{ background: {T.HEADER}; color: {T.TEXT}; border: 1px solid {T.BORDER};
           border-radius: {T.RADIUS_S}px; padding: 6px 9px; }}

QMenu {{ background: {T.SURFACE}; border: 1px solid {T.BORDER}; border-radius: {T.RADIUS_M}px;
        padding: 6px; }}
QMenu::item {{ padding: 8px 28px 8px 10px; border-radius: {T.RADIUS_S}px; color: {T.TEXT};
              background: transparent; }}
QMenu::item:selected {{ background: {T.ACCENT_SOFT}; }}
QMenu::item:disabled {{ color: {T.FAINT}; }}
QMenu::icon {{ padding-left: 10px; }}
QMenu::separator {{ height: 1px; background: {T.BORDER_SOFT}; margin: 5px 8px; }}

QPushButton {{ background: {T.SURFACE_2}; color: {T.TEXT}; border: 1px solid {T.BORDER};
              border-radius: {T.RADIUS_S}px; padding: 5px 12px; font-weight: 600; }}
QPushButton:hover {{ background: {T.SURFACE_3}; }}
QPushButton:pressed {{ background: {T.SURFACE}; }}
QPushButton:focus {{ border: 1px solid {T.ACCENT}; }}
QPushButton:disabled {{ background: {T.SURFACE}; color: {T.FAINT}; border-color: {T.BORDER_SOFT}; }}
QPushButton[kind="primary"] {{ background: {T.ACCENT}; color: {T.ON_ACCENT}; border: 1px solid {T.ACCENT}; }}
QPushButton[kind="primary"]:hover {{ background: {T.ACCENT_HOVER}; border-color: {T.ACCENT_HOVER}; }}
QPushButton[kind="primary"]:pressed {{ background: {T.ACCENT_PRESS}; border-color: {T.ACCENT_PRESS}; }}
QPushButton[kind="primary"]:focus {{ border: 1px solid {T.TEXT}; }}
QPushButton[kind="primary"]:disabled {{ background: {T.SURFACE_2}; color: {T.FAINT}; border-color: {T.SURFACE_2}; }}
QPushButton[kind="ghost"] {{ background: transparent; border: 1px solid transparent; color: {T.MUTED}; }}
QPushButton[kind="ghost"]:hover {{ background: {T.SURFACE_3}; color: {T.TEXT}; }}
QPushButton[kind="ghost"]:pressed {{ background: {T.SURFACE_2}; }}
QPushButton[kind="ghost"]:focus {{ border: 1px solid {T.ACCENT}; }}
QPushButton[kind="close"] {{ background: transparent; border: 1px solid transparent; }}
QPushButton[kind="close"]:hover {{ background: {danger_soft}; }}
QPushButton[kind="close"]:pressed {{ background: {danger_press}; }}
QPushButton[kind="close"]:focus {{ border: 1px solid {T.ACCENT}; }}
QPushButton[kind="danger"] {{ color: {T.BAD}; }}
QPushButton[kind="danger"]:hover {{ background: {danger_soft}; border-color: {T.BAD}; }}
QPushButton[kind="danger"]:pressed {{ background: {danger_press}; }}
QPushButton[kind="stopghost"] {{ background: transparent; border: 1px solid transparent; color: {T.BAD}; }}
QPushButton[kind="stopghost"]:hover {{ background: {danger_soft}; }}
QPushButton[kind="stop"] {{ background: {danger_soft}; color: {T.TEXT}; border: 1px solid {T.BAD}; }}
QPushButton[kind="stop"]:hover {{ background: {danger_press}; }}
QPushButton[kind="tab"] {{ background: transparent; border: 1px solid transparent; }}

QLineEdit {{ background: {T.SURFACE_2}; color: {T.TEXT}; border: 1px solid {T.ACCENT};
            border-radius: {T.RADIUS_S}px; padding: 2px 6px; font-weight: 600;
            selection-background-color: {E["selection"]}; selection-color: {T.TEXT}; }}

QPlainTextEdit, QTextBrowser, QTextEdit {{ border: none; background: transparent;
    selection-background-color: {E["selection"]}; selection-color: {T.TEXT}; }}

QPlainTextEdit#codeEditor {{ background: {E["bg"]}; color: {E["fg"]}; }}
QPlainTextEdit#console {{ background: {T.SURFACE}; color: {T.TEXT}; }}
QScrollArea {{ background: transparent; border: none; }}
QScrollArea > QWidget > QWidget#scrollInner {{ background: transparent; }}

QScrollBar:vertical {{ background: transparent; width: 12px; margin: 3px 1px 3px 1px; }}
QScrollBar::handle:vertical {{ background: {T.BORDER}; border-radius: 3px; min-height: 30px;
                              margin: 0px 3px 0px 3px; }}
QScrollBar::handle:vertical:hover {{ background: {T.FAINT}; }}
QScrollBar::handle:vertical:pressed {{ background: {T.MUTED}; }}
QScrollBar:horizontal {{ background: transparent; height: 12px; margin: 1px 3px 1px 3px; }}
QScrollBar::handle:horizontal {{ background: {T.BORDER}; border-radius: 3px; min-width: 30px;
                                margin: 3px 0px 3px 0px; }}
QScrollBar::handle:horizontal:hover {{ background: {T.FAINT}; }}
QScrollBar::handle:horizontal:pressed {{ background: {T.MUTED}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0px; height: 0px; border: none; background: none; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: none; }}
QAbstractScrollArea::corner {{ background: transparent; }}

QDialog {{ background: transparent; }}
"""
