"""Мелкие виджеты Qt-интерфейса: кнопки с нарисованными иконками, вкладки, подсказки
клавиш, переключатель, полоса прогресса, карточки и страницы с прокруткой."""

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFontMetrics, QIcon, QPainter, QPen
from PySide6.QtWidgets import (QAbstractButton, QFrame, QLabel, QPushButton, QScrollArea, QSizePolicy,
                               QVBoxLayout, QWidget)

from . import icons
from . import style as S
from . import theme as T

# цвет иконки по виду кнопки: (обычная, под мышью)
ICON_COLORS = {
    "primary": (T.ON_ACCENT, T.ON_ACCENT),
    "secondary": (T.TEXT, T.TEXT),
    "ghost": (T.MUTED, T.TEXT),
    "danger": (T.BAD, T.BAD),
    "stopghost": (T.BAD, T.BAD),
    "stop": (T.BAD, T.TEXT),
}


def repolish(w):
    st = w.style()
    st.unpolish(w)
    st.polish(w)
    w.update()


def label(text="", tone=None, size=10.0, weight=None, wrap=False, parent=None, selectable=False):
    lbl = QLabel(text, parent)
    lbl.setFont(S.font(size, weight) if weight is not None else S.font(size))
    if tone:
        lbl.setProperty("tone", tone)
    if wrap:
        lbl.setWordWrap(True)
    if selectable:
        lbl.setTextInteractionFlags(Qt.TextSelectableByMouse)
    return lbl


def set_tone(lbl, tone):
    if lbl.property("tone") != tone:
        lbl.setProperty("tone", tone)
        repolish(lbl)


class Button(QPushButton):
    """Кнопка из QSS (вид задаётся свойством kind) с иконкой, нарисованной в цвет текста."""

    def __init__(self, text="", icon=None, kind="secondary", parent=None, tip=None, height=30,
                 icon_size=14):
        super().__init__(text, parent)
        self._icon_name = icon
        self._hover = False
        self._icon_size = icon_size
        self.setProperty("kind", kind)
        self.setCursor(Qt.PointingHandCursor)
        self.setFont(S.semi(9.5 if height <= 28 else 10))
        self.setFixedHeight(height)
        self.setFocusPolicy(Qt.TabFocus)
        if not text:
            self.setFixedWidth(height)
            self.setStyleSheet("padding: 0px;")
        if tip:
            self.setToolTip(tip)
        self.setIconSize(QSize(icon_size, icon_size))
        self._update_icon()

    @property
    def kind(self):
        return self.property("kind")

    def set_kind(self, kind):
        if self.property("kind") != kind:
            self.setProperty("kind", kind)
            repolish(self)
            self._update_icon()

    def set_icon_name(self, name):
        if name != self._icon_name:
            self._icon_name = name
            self._update_icon()

    def _update_icon(self):
        if not self._icon_name:
            self.setIcon(QIcon())
            return
        normal, hover = ICON_COLORS.get(self.kind, (T.TEXT, T.TEXT))
        color = T.FAINT if not self.isEnabled() else (hover if self._hover else normal)
        self.setIcon(icons.icon(self._icon_name, color, self._icon_size))

    def enterEvent(self, e):
        self._hover = True
        self._update_icon()
        super().enterEvent(e)

    def leaveEvent(self, e):
        self._hover = False
        self._update_icon()
        super().leaveEvent(e)

    def changeEvent(self, e):
        if e.type() == e.Type.EnabledChange:
            self._update_icon()
        super().changeEvent(e)


class KeyCap(QWidget):
    """Подсказка клавиши: буква в рамке-клавише."""

    def __init__(self, key, parent=None, accent=False):
        super().__init__(parent)
        self.key = key
        self.accent = accent
        self._font = S.semi(8)
        fm = QFontMetrics(self._font)
        self.setFixedSize(max(18, fm.horizontalAdvance(key) + 10), 18)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)

    def set_accent(self, on):
        if on != self.accent:
            self.accent = on
            self.update()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -1.5)
        col = T.ACCENT if self.accent else T.BORDER
        # «клавиша»: нижняя кромка чуть толще
        p.setPen(Qt.NoPen)
        p.setBrush(S.qc(col, 200))
        p.drawRoundedRect(r.translated(0, 1), 4, 4)
        p.setBrush(S.qc(T.SURFACE_2 if not self.accent else T.ACCENT_SOFT))
        p.setPen(QPen(S.qc(col), 1))
        p.drawRoundedRect(r, 4, 4)
        p.setFont(self._font)
        p.setPen(S.qc(T.ACCENT if self.accent else T.MUTED))
        p.drawText(r, Qt.AlignCenter, self.key)


class NavTab(QAbstractButton):
    """Вкладка верхней панели: название, клавиша и точка-уведомление."""

    H = 34

    def __init__(self, title, key, parent=None):
        super().__init__(parent)
        self.title, self.key = title, key
        self.is_open = False
        self.dot_color = None
        self._hover = False
        self._font = S.semi(10)
        self._kfont = S.semi(8)
        fm, km = QFontMetrics(self._font), QFontMetrics(self._kfont)
        self._tw = fm.horizontalAdvance(title)
        self._kw = max(18, km.horizontalAdvance(key) + 10)
        self.setFixedSize(12 + self._tw + 8 + self._kw + 14, self.H)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.NoFocus)
        self.setToolTip(f"{title}: открыть или закрыть окно (клавиша {key})")

    def set_state(self, is_open, dot_color=None):
        if (is_open, dot_color) != (self.is_open, self.dot_color):
            self.is_open, self.dot_color = is_open, dot_color
            self.update()

    def enterEvent(self, e):
        self._hover = True
        self.update()

    def leaveEvent(self, e):
        self._hover = False
        self.update()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        if self.isDown():
            bg = S.qc(T.SURFACE_2)
        elif self.is_open:
            bg = S.qc(T.ACCENT_SOFT)
        elif self._hover:
            bg = S.qc(T.SURFACE_2)
        else:
            bg = None
        if bg is not None:
            p.setPen(Qt.NoPen)
            p.setBrush(bg)
            p.drawRoundedRect(r, T.RADIUS_S, T.RADIUS_S)
        fg = T.TEXT if (self.is_open or self._hover) else T.MUTED
        p.setFont(self._font)
        p.setPen(S.qc(fg))
        p.drawText(QRectF(12, 0, self._tw + 2, self.H), Qt.AlignVCenter | Qt.AlignLeft, self.title)
        # клавиша
        kr = QRectF(12 + self._tw + 8, (self.H - 18) / 2, self._kw, 17)
        kcol = T.ACCENT if self.is_open else T.BORDER
        p.setPen(QPen(S.qc(kcol), 1))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(kr, 4, 4)
        p.setFont(self._kfont)
        p.setPen(S.qc(T.ACCENT if self.is_open else T.FAINT))
        p.drawText(kr, Qt.AlignCenter, self.key)
        # активная вкладка: полоска снизу
        if self.is_open:
            p.setPen(Qt.NoPen)
            p.setBrush(S.qc(T.ACCENT))
            p.drawRoundedRect(QRectF(12, self.H - 3, self._tw, 2.5), 1.25, 1.25)
        if self.dot_color:
            p.setPen(QPen(S.qc(T.HEADER), 2))
            p.setBrush(S.qc(self.dot_color))
            p.drawEllipse(QPointF(self.width() - 7, 8), 4, 4)


class StatusPill(QWidget):
    """Состояние программы: точка и текст на мягком цветном фоне."""

    KINDS = {
        "idle": (T.SURFACE_2, T.MUTED, T.FAINT),
        "on": (S.mix(T.SURFACE_2, T.GOOD, 0.22), T.TEXT, T.GOOD),
        "paused": (S.mix(T.SURFACE_2, T.WARN, 0.24), T.TEXT, T.WARN),
        "error": (S.mix(T.SURFACE_2, T.BAD, 0.24), T.TEXT, T.BAD),
    }

    def __init__(self, parent=None, width=210):
        super().__init__(parent)
        self.text, self.kind = "", "idle"
        self._font = S.semi(9)
        self.setFixedSize(width, 28)

    def set(self, text, kind):
        if (text, kind) != (self.text, self.kind):
            self.text, self.kind = text, kind
            self.update()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        bg, fg, dot = self.KINDS[self.kind]
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        p.setPen(Qt.NoPen)
        p.setBrush(S.qc(bg))
        p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
        p.setBrush(S.qc(dot))
        p.drawEllipse(QPointF(15, r.center().y()), 4, 4)
        if self.kind == "on":
            p.setBrush(S.qc(dot, 60))
            p.drawEllipse(QPointF(15, r.center().y()), 7, 7)
        p.setFont(self._font)
        p.setPen(S.qc(fg))
        fm = QFontMetrics(self._font)
        txt = fm.elidedText(self.text, Qt.ElideRight, int(r.width() - 38))
        p.drawText(r.adjusted(27, 0, -10, 0), Qt.AlignVCenter | Qt.AlignLeft, txt)


class Switch(QAbstractButton):
    """Переключатель с подписью справа."""

    def __init__(self, text, parent=None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setText(text)
        self._font = S.font(10)
        self._hover = False
        fm = QFontMetrics(self._font)
        self.setFixedHeight(28)
        self.setMinimumWidth(48 + fm.horizontalAdvance(text))
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)

    def sizeHint(self):
        fm = QFontMetrics(self._font)
        return QSize(48 + fm.horizontalAdvance(self.text()), 28)

    def enterEvent(self, e):
        self._hover = True
        self.update()

    def leaveEvent(self, e):
        self._hover = False
        self.update()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        on = self.isChecked()
        track = QRectF(1, 5, 34, 18)
        p.setPen(QPen(S.qc(T.ACCENT if (on or self.hasFocus()) else T.BORDER), 1))
        p.setBrush(S.qc(T.ACCENT if on else (T.SURFACE_3 if self._hover else T.SURFACE_2)))
        p.drawRoundedRect(track, 9, 9)
        knob_x = track.right() - 9 if on else track.left() + 9
        p.setPen(Qt.NoPen)
        p.setBrush(S.qc(T.ON_ACCENT if on else T.MUTED))
        p.drawEllipse(QPointF(knob_x, track.center().y()), 6.5, 6.5)
        p.setFont(self._font)
        p.setPen(S.qc(T.TEXT))
        p.drawText(QRectF(46, 0, self.width() - 46, self.height()), Qt.AlignVCenter | Qt.AlignLeft,
                   self.text())


class Progress(QWidget):
    """Тонкая полоса прогресса со скруглёнными концами."""

    def __init__(self, parent=None, height=6, color=T.ACCENT, track=None):
        super().__init__(parent)
        self.value = 0.0
        self.color = color
        self.track = track or T.SURFACE
        self.setFixedHeight(height)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def set(self, value, color=None):
        value = max(0.0, min(1.0, float(value)))
        if abs(value - self.value) > 1e-4 or (color and color != self.color):
            self.value = value
            if color:
                self.color = color
            self.update()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect())
        rad = r.height() / 2
        p.setPen(Qt.NoPen)
        p.setBrush(S.qc(self.track))
        p.drawRoundedRect(r, rad, rad)
        if self.value > 0.005:
            w = max(r.height(), r.width() * self.value)
            p.setBrush(S.qc(self.color))
            p.drawRoundedRect(QRectF(r.x(), r.y(), w, r.height()), rad, rad)


class Card(QFrame):
    """Скруглённая подложка для группы строк внутри окна."""

    def __init__(self, parent=None, fill=T.SURFACE_2, border=T.BORDER_SOFT, radius=T.RADIUS_M,
                 accent=None):
        super().__init__(parent)
        self.fill, self.border, self.radius, self.accent = fill, border, radius, accent

    def set_colors(self, fill=None, border=None, accent=False):
        changed = False
        if fill and fill != self.fill:
            self.fill, changed = fill, True
        if border and border != self.border:
            self.border, changed = border, True
        if accent is not False and accent != self.accent:
            self.accent, changed = accent, True
        if changed:
            self.update()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        p.setPen(QPen(S.qc(self.border), 1) if self.border else Qt.NoPen)
        p.setBrush(S.qc(self.fill))
        p.drawRoundedRect(r, self.radius, self.radius)
        if self.accent:
            p.save()
            p.setClipPath(S.rounded(r, self.radius))
            p.setPen(Qt.NoPen)
            p.setBrush(S.qc(self.accent))
            p.drawRect(QRectF(r.x(), r.y(), 3, r.height()))
            p.restore()


class IconLabel(QWidget):
    """Иконка, нарисованная QPainter, как виджет фиксированного размера."""

    def __init__(self, name, color, size=16, parent=None):
        super().__init__(parent)
        self.name, self.color = name, color
        self.setFixedSize(size, size)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)

    def set(self, name=None, color=None):
        if (name or self.name, color or self.color) != (self.name, self.color):
            self.name, self.color = name or self.name, color or self.color
            self.update()

    def paintEvent(self, _e):
        if not self.name:
            return
        p = QPainter(self)
        icons.draw(p, self.name, QRectF(self.rect()), self.color)


class Divider(QWidget):
    def __init__(self, parent=None, vertical=False, color=T.BORDER_SOFT, length=None):
        super().__init__(parent)
        self.color = color
        self.vertical = vertical
        if vertical:
            self.setFixedWidth(1)
            if length:
                self.setFixedHeight(length)
        else:
            self.setFixedHeight(1)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.fillRect(self.rect(), S.qc(self.color))


class ScrollPage(QScrollArea):
    """Прокручиваемое содержимое окна на прозрачном фоне; layout — вертикальная колонка."""

    def __init__(self, parent=None, margins=(T.SP5, T.SP4, T.SP5, T.SP4), spacing=0):
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.viewport().setAutoFillBackground(False)
        self.inner = QWidget()
        self.inner.setObjectName("scrollInner")
        self.inner.setAutoFillBackground(False)
        self.layout_ = QVBoxLayout(self.inner)
        self.layout_.setContentsMargins(*margins)
        self.layout_.setSpacing(spacing)
        self.setWidget(self.inner)


class Clickable(QWidget):
    """Простая область, по которой можно щёлкнуть (строка списка и т. п.)."""

    clicked = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setCursor(Qt.PointingHandCursor)
        self._hover = False

    def enterEvent(self, e):
        self._hover = True
        self.update()

    def leaveEvent(self, e):
        self._hover = False
        self.update()

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton and self.rect().contains(e.position().toPoint()):
            self.clicked.emit()


class Segmented(QWidget):
    """Сегментированный выбор: несколько вариантов в одной скруглённой дорожке.
    Клавиши ←/→ переключают вариант, когда виджет в фокусе."""

    changed = Signal(object)

    H = 32

    def __init__(self, options, value=None, parent=None, min_seg=56):
        """options: [(значение, подпись), ...]."""
        super().__init__(parent)
        self.options = list(options)
        self.value = value if value is not None else self.options[0][0]
        self._hover = -1
        self._font = S.semi(9.5)
        fm = QFontMetrics(self._font)
        self._seg_w = max(min_seg, max(fm.horizontalAdvance(t) for _, t in self.options) + 28)
        self.setFixedSize(self._seg_w * len(self.options) + 6, self.H)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setMouseTracking(True)

    def index(self):
        for i, (v, _) in enumerate(self.options):
            if v == self.value:
                return i
        return 0

    def set_value(self, value, emit=False):
        if value != self.value:
            self.value = value
            self.update()
            if emit:
                self.changed.emit(value)

    def _seg_at(self, x):
        i = int((x - 3) // self._seg_w)
        return i if 0 <= i < len(self.options) else -1

    def mouseMoveEvent(self, e):
        i = self._seg_at(e.position().x())
        if i != self._hover:
            self._hover = i
            self.update()

    def leaveEvent(self, e):
        self._hover = -1
        self.update()

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton:
            i = self._seg_at(e.position().x())
            if i >= 0:
                self.set_value(self.options[i][0], emit=True)

    def keyPressEvent(self, e):
        k = e.key()
        if k in (Qt.Key_Left, Qt.Key_Right):
            i = max(0, min(len(self.options) - 1, self.index() + (1 if k == Qt.Key_Right else -1)))
            self.set_value(self.options[i][0], emit=True)
        else:
            super().keyPressEvent(e)

    def focusInEvent(self, e):
        self.update()
        super().focusInEvent(e)

    def focusOutEvent(self, e):
        self.update()
        super().focusOutEvent(e)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        p.setPen(QPen(S.qc(T.ACCENT if self.hasFocus() else T.BORDER_SOFT), 1))
        p.setBrush(S.qc(T.SURFACE_2))
        p.drawRoundedRect(r, T.RADIUS_S + 2, T.RADIUS_S + 2)
        sel = self.index()
        p.setFont(self._font)
        for i, (_, text) in enumerate(self.options):
            seg = QRectF(3 + i * self._seg_w, 3, self._seg_w, self.H - 6)
            if i == sel:
                p.setPen(Qt.NoPen)
                p.setBrush(S.qc(T.ACCENT))
                p.drawRoundedRect(seg, T.RADIUS_S, T.RADIUS_S)
                p.setPen(S.qc(T.ON_ACCENT))
            else:
                if i == self._hover:
                    p.setPen(Qt.NoPen)
                    p.setBrush(S.qc(T.SURFACE_3))
                    p.drawRoundedRect(seg, T.RADIUS_S, T.RADIUS_S)
                p.setPen(S.qc(T.TEXT if i == self._hover else T.MUTED))
            p.drawText(seg, Qt.AlignCenter, text)


class Stepper(QWidget):
    """Целое число с кнопками «−» и «+» (и клавишами ←/→)."""

    changed = Signal(int)

    def __init__(self, lo, hi, value, suffix="", parent=None):
        super().__init__(parent)
        from PySide6.QtWidgets import QHBoxLayout
        self.lo, self.hi, self.value, self.suffix = lo, hi, value, suffix
        self.setFocusPolicy(Qt.StrongFocus)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(4)
        self.b_minus = Button("", "minus", "secondary", height=32, tip="Меньше")
        self.b_plus = Button("", "plus", "secondary", height=32, tip="Больше")
        self.lbl = QLabel()
        self.lbl.setFont(S.semi(10.5))
        self.lbl.setAlignment(Qt.AlignCenter)
        self.lbl.setFixedWidth(56)
        lay.addWidget(self.b_minus)
        lay.addWidget(self.lbl)
        lay.addWidget(self.b_plus)
        self.b_minus.clicked.connect(lambda: self.set_value(self.value - 1, emit=True))
        self.b_plus.clicked.connect(lambda: self.set_value(self.value + 1, emit=True))
        self._sync()

    def _sync(self):
        self.lbl.setText(f"{self.value}{self.suffix}")
        self.b_minus.setEnabled(self.value > self.lo)
        self.b_plus.setEnabled(self.value < self.hi)

    def set_value(self, value, emit=False):
        value = max(self.lo, min(self.hi, int(value)))
        if value != self.value:
            self.value = value
            self._sync()
            if emit:
                self.changed.emit(value)

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Left, Qt.Key_Minus):
            self.set_value(self.value - 1, emit=True)
        elif e.key() in (Qt.Key_Right, Qt.Key_Plus, Qt.Key_Equal):
            self.set_value(self.value + 1, emit=True)
        else:
            super().keyPressEvent(e)
