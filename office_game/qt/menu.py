"""Главное меню и настройки: экран поверх всего окна игры.

Фон — офис игрока, нарисованный OfficeRenderer из того же мира, что и игра: в низком
разрешении, размытый и притушенный. Кадр фона пересчитывается несколько раз в секунду,
а медленное «панорамирование» — это просто сдвиг готовой картинки, поэтому меню почти
не нагружает процессор. Мир, пока открыто меню, не тикает (см. App.open_menu)."""

import math
import time

from PySide6.QtCore import (QEasingCurve, QPoint, QPointF, QRectF, Qt, QTimer, QUrl,
                            QVariantAnimation, Signal)
from PySide6.QtGui import (QColor, QDesktopServices, QFont, QImage, QLinearGradient, QPainter, QPen,
                           QPixmap, QRadialGradient)
from PySide6.QtWidgets import (QAbstractButton, QApplication, QGraphicsOpacityEffect, QHBoxLayout, QLayout, QVBoxLayout, QWidget)

from .. import config as C
from .. import i18n
from .. import updates
from ..engine import World
from ..i18n import tr
from . import icons
from . import palettes
from . import style as S
from . import theme as T
from .widgets import Button, Divider, ScrollPage, Segmented, Slider, Stepper, Switch, label, remember, set_tone

FADE_MS = 200
PAGE_MS = 170
SAVED_MS = 2500             # сколько видно «Игра сохранена»
BG_REFRESH_MS = 500         # как часто перерисовывать размытый офис
PAN_MS = 50                 # проверка сдвига фона (перерисовка — только если сдвиг поменялся)
BG_SCALE = 0.5              # фон рисуется в половинном разрешении, потом размывается и растягивается
BG_MARGIN = 56              # запас картинки фона по краям под панорамирование
BLUR = 2.6                  # радиус размытия в пикселях уменьшенной картинки

MONTHS = ["января", "февраля", "марта", "апреля", "мая", "июня", "июля", "августа",
          "сентября", "октября", "ноября", "декабря"]


def saved_when(ts, now=None):
    """«сегодня в 14:32», «вчера в 09:05», «3 декабря в 18:10»."""
    lt = time.localtime(ts)
    now_t = time.localtime(now if now is not None else time.time())
    hm = time.strftime("%H:%M", lt)
    day = (lt.tm_year, lt.tm_yday)
    if day == (now_t.tm_year, now_t.tm_yday):
        return tr("сегодня в {hm}", hm=hm)
    y = time.localtime((now if now is not None else time.time()) - 86400)
    if day == (y.tm_year, y.tm_yday):
        return tr("вчера в {hm}", hm=hm)
    text = "{day} {month} в {time}" if lt.tm_year == now_t.tm_year else "{day} {month} {year} в {time}"
    return tr(text, day=lt.tm_mday, month=tr(MONTHS[lt.tm_mon - 1]), year=lt.tm_year, time=hm)


def _blur_image(img, radius):
    """Гауссово размытие QImage через Pillow; без Pillow — как есть."""
    try:
        from PIL import Image, ImageFilter
    except ImportError:
        return img
    img = img.convertToFormat(QImage.Format_RGBA8888)
    w, h = img.width(), img.height()
    data = bytes(img.constBits())[: img.bytesPerLine() * h]
    pil = Image.frombuffer("RGBA", (w, h), data, "raw", "RGBA", img.bytesPerLine(), 1)
    pil = pil.filter(ImageFilter.GaussianBlur(radius))
    out = pil.tobytes("raw", "RGBA")
    return QImage(out, w, h, 4 * w, QImage.Format_RGBA8888).copy()


# ------------------------------------------------------------------ кнопка меню
class MenuButton(QAbstractButton):
    """Большая кнопка меню: иконка, подпись, стрелка при наведении. Подсветка плавная;
    «выбранная» кнопка (мышью или стрелками) выглядит как кнопка под мышью."""

    W, H = 340, 54

    def __init__(self, text, icon, primary=False, parent=None):
        super().__init__(parent)
        self.setText(text)
        remember(self, text)
        self.icon_name = icon
        self.primary = primary
        self.selected = False
        self._hl = 0.0
        self._anim = None
        self._font = S.semi(12)
        self.setFixedSize(self.W, self.H)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.NoFocus)
        self.on_hover = None

    def set_selected(self, on, animate=True):
        if on == self.selected:
            return
        self.selected = on
        if self._anim is not None:
            self._anim.stop()
        if not animate:
            self._hl = 1.0 if on else 0.0
            self.update()
            return
        if self._anim is None:
            self._anim = QVariantAnimation(self)
            self._anim.setEasingCurve(QEasingCurve.OutCubic)
            self._anim.valueChanged.connect(self._set_hl)
        self._anim.setStartValue(float(self._hl))
        self._anim.setEndValue(1.0 if on else 0.0)
        self._anim.setDuration(130 if on else 180)
        self._anim.start()

    def _set_hl(self, v):
        self._hl = float(v)
        self.update()

    def enterEvent(self, e):
        if self.on_hover:
            self.on_hover(self)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        h = self._hl
        r = QRectF(self.rect()).adjusted(1.5, 1.5, -1.5, -1.5)
        if self.isDown():
            c = r.center()
            p.translate(c)
            p.scale(0.97, 0.97)
            p.translate(-c)
        rad = T.RADIUS_M + 2
        if self.primary:
            fill = S.qc(T.ACCENT_PRESS if self.isDown() else S.mix(T.ACCENT, T.ACCENT_HOVER, h))
            p.setPen(Qt.NoPen)
            p.setBrush(fill)
            p.drawRoundedRect(r, rad, rad)
            fg = T.ON_ACCENT
            icon_col = T.ON_ACCENT
        else:
            fill = S.qc(S.mix(T.SURFACE, T.SURFACE_3, h), int(200 + 40 * h))
            if self.isDown():
                fill = S.qc(T.SURFACE_2, 240)
            p.setPen(QPen(S.qc(S.mix(T.BORDER_SOFT, T.BORDER, h)), 1))
            p.setBrush(fill)
            p.drawRoundedRect(r, rad, rad)
            fg = T.TEXT
            icon_col = S.mix(T.MUTED, T.TEXT, h)
        icons.draw(p, self.icon_name, QRectF(r.x() + 18, r.center().y() - 9, 18, 18), icon_col, stroke=1.7)
        p.setFont(self._font)
        p.setPen(S.qc(fg))
        p.drawText(QRectF(r.x() + 50, r.y(), r.width() - 90, r.height()), Qt.AlignVCenter | Qt.AlignLeft,
                   self.text())
        if h > 0.01:
            dx = (1 - h) * -6
            col = QColor(fg)
            col.setAlphaF(h * (0.9 if self.primary else 0.75))
            icons.draw(p, "chevron_right", QRectF(r.right() - 36 + dx, r.center().y() - 8, 16, 16), col,
                       stroke=1.8)


# ------------------------------------------------------------------ новая версия
class UpdateNotice(QWidget):
    """Карточка справа вверху: вышла новая версия, кнопка открывает загрузку в браузере."""

    PAD = 18

    def __init__(self, screen):
        super().__init__(screen)
        self.version = None
        lay = QVBoxLayout(self)
        p = self.PAD
        lay.setContentsMargins(p, p - 4, p, p)
        lay.setSizeConstraint(QLayout.SetFixedSize)     # карточка всегда по размеру текста и кнопки
        lay.setSpacing(6)
        self.title = label("", size=13, weight=QFont.DemiBold)
        self.note = label("", tone="muted", size=9.5, wrap=True)
        self.note.setFixedWidth(MenuButton.W)
        self.b_get = MenuButton(tr("Скачать"), "download", primary=True)
        self.b_get.clicked.connect(self.download)
        lay.addWidget(self.title)
        lay.addWidget(self.note)
        lay.addSpacing(6)
        lay.addWidget(self.b_get)
        self.b_get.hide()               # по ней меню понимает, что выбирать пока нечего
        self.hide()

    def sync(self):
        self.title.setText(tr("Вышла версия {v}", v=self.version))
        self.note.setText(tr("У вас {v}. Скачайте архив, закройте игру и замените её папку. "
                             "Сохранения не пропадут.", v=updates.VERSION) if updates.FROZEN else
                          tr("У вас {v}. На странице выпуска написано, что нового.", v=updates.VERSION))

    def download(self):
        QDesktopServices.openUrl(QUrl(updates.DOWNLOAD))

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(S.qc(T.ACCENT, 150), 1))
        p.setBrush(S.qc(T.SURFACE, 235))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), T.RADIUS_L, T.RADIUS_L)


# ------------------------------------------------------------------ главная страница
class MainPage(QWidget):
    COL_W = MenuButton.W + 40

    def __init__(self, screen):
        super().__init__(screen)
        self.screen_ = screen
        app = screen.app
        self.setAttribute(Qt.WA_TranslucentBackground)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        word = label(tr("Бот-Офис"), size=40, weight=QFont.DemiBold)
        word.setObjectName("wordmark")
        lay.addWidget(word)
        lay.addSpacing(6)
        tag = label(tr("Программируй ботов на Python и построй самую крутую компанию"), tone="muted", size=12.5,
                    wrap=True)
        tag.setFixedWidth(self.COL_W)
        lay.addWidget(tag)
        lay.addSpacing(40)

        self.b_continue = MenuButton(tr("Продолжить"), "play", primary=True)
        self.b_save = MenuButton(tr("Сохранить игру"), "disk")
        self.b_saves = MenuButton(tr("Сохранения"), "doc")
        self.caption = label("", tone="muted", size=9.5)
        self.caption.setContentsMargins(4, 0, 0, 0)
        self.b_new = MenuButton(tr("Новая игра"), "plus")
        self.b_settings = MenuButton(tr("Настройки"), "gear")
        self.b_exit = MenuButton(tr("Выход"), "exit")
        self.b_continue.clicked.connect(app.resume_game)
        self.b_save.clicked.connect(self.save_game)
        self.b_saves.clicked.connect(screen.show_saves)
        self.b_new.clicked.connect(screen.show_new_game)
        self.b_settings.clicked.connect(screen.show_settings)
        self.b_exit.clicked.connect(app.quit_game)

        self.cont_box = QWidget()
        cl = QVBoxLayout(self.cont_box)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(8)
        cl.addWidget(self.b_continue)
        cl.addWidget(self.caption)
        lay.addWidget(self.cont_box)
        self.cont_gap = QWidget()
        self.cont_gap.setFixedHeight(T.SP4)
        lay.addWidget(self.cont_gap)
        self.buttons = [self.b_continue, self.b_save, self.b_new, self.b_saves, self.b_settings, self.b_exit]
        col = QVBoxLayout()             # у скрытой кнопки пропадает и отступ
        col.setSpacing(10)
        for b in self.buttons[1:]:
            col.addWidget(b)
        lay.addLayout(col)
        lay.addSpacing(10)
        self._saved = QTimer(self)      # сколько кнопка отвечает «Игра сохранена»
        self._saved.setSingleShot(True)
        self._saved.timeout.connect(self._show_saved)
        for b in self.buttons:
            b.on_hover = self.select
        self.current = None
        self.setFixedWidth(self.COL_W)

    def add_button(self, btn):
        """Кнопка вне колонки, которую тоже выбирают мышью и стрелками."""
        self.buttons.append(btn)
        btn.on_hover = self.select

    def visible_buttons(self):
        return [b for b in self.buttons if not b.isHidden() and not (b is self.b_continue and
                                                                    self.cont_box.isHidden())]

    def refresh(self):
        app = self.screen_.app
        info = app.save_info()
        has = info is not None
        self.b_save.setVisible(self.screen_.from_game)
        self.b_saves.setVisible(has or bool(app.saves.list()))
        self._saved.stop()
        self._show_saved()
        set_tone(self.caption, "muted")
        self.cont_box.setVisible(has)
        self.cont_gap.setVisible(has)
        if has:
            self.caption.setText(info)
        # «Новая игра» — главное действие, когда продолжать нечего
        self.b_new.primary = not has
        self.b_new.icon_name = "play" if not has else "plus"
        self.b_new.update()
        self.adjustSize()
        vis = self.visible_buttons()
        if self.current not in vis:
            self.select(vis[0], animate=False)

    def save_game(self):
        """«Сохранить игру»: записать и ответить прямо на кнопке. Не вышло — причина под «Продолжить»."""
        app = self.screen_.app
        try:
            app.save()
        except OSError as e:
            self.refresh()
            set_tone(self.caption, "bad")
            self.caption.setText(tr("Не получилось: {e}", e=e))
            return
        self.refresh()
        self._saved.start(SAVED_MS)
        self._show_saved()

    def _show_saved(self):
        on = self._saved.isActive()
        self.b_save.setText(tr("Игра сохранена") if on else tr("Сохранить игру"))
        self.b_save.icon_name = "check" if on else "disk"
        self.b_save.update()

    def select(self, btn, animate=True):
        if btn is self.current:
            return
        self.current = btn
        for b in self.buttons:
            b.set_selected(b is btn, animate=animate)

    def move_sel(self, d):
        vis = self.visible_buttons()
        i = vis.index(self.current) if self.current in vis else 0
        self.select(vis[(i + d) % len(vis)])

    def activate(self):
        if self.current is not None:
            self.current.click()


# ------------------------------------------------------------------ сохранения
class SavesPage(ScrollPage):
    """Открытая игра и список остальных. В окне «Сохранения» сверху кнопка «Добавить сейв»,
    в окне «Новая игра» (new=True) — «Начать», а открытая игра стоит первой в списке."""

    def __init__(self, app, new=False):
        super().__init__(margins=(T.SP5, T.SP4, T.SP5, T.SP3))
        self.app = app
        self.new = new
        self.b_resume = None
        self.rows = {}                  # имя сохранения -> (открыть, удалить)
        head = QHBoxLayout()
        head.setSpacing(T.SP4)
        if new:
            self.b_main = Button(tr("Начать"), "play", "primary", height=34)
            self.b_main.clicked.connect(lambda: self._try(app.new_game))
            col, self.cur_title, self.cur_note = self._texts(tr("Начать с нуля"), tr("Гараж, один бот и чистый код"))
        else:
            self.b_main = Button(tr("Добавить сейв"), "plus", "primary", height=34)
            self.b_main.clicked.connect(self._add)
            col, self.cur_title, self.cur_note = self._texts()
        head.addLayout(col, 1)
        head.addWidget(self.b_main, 0, Qt.AlignVCenter)
        self.layout_.addLayout(head)
        self.layout_.addSpacing(T.SP3)
        self.layout_.addWidget(Divider())
        self.note = label("", tone="muted", size=9.5, wrap=True)
        self.note.setContentsMargins(0, T.SP3, 0, T.SP2)
        self.layout_.addWidget(self.note)
        self.box = None
        self.layout_.addStretch(1)

    @staticmethod
    def _texts(title="", note=""):
        col = QVBoxLayout()
        col.setSpacing(2)
        a, b = label(title, size=10.5, weight=QFont.DemiBold), label(note, tone="muted", size=9)
        col.addWidget(a)
        col.addWidget(b)
        return col, a, b

    @staticmethod
    def _describe(money, rank, bots, when):
        note = [tr("Ботов: {n}", n=bots)]
        if when is not None:
            note.append(tr("сохранено {when}", when=saved_when(when)))
        return f"{C.RANKS[rank][1]}  ·  {S.money_str(money)}", "  ·  ".join(note)

    def refresh(self, error=None, done=None):
        """error — что не вышло, done — что получилось: показать над списком."""
        app = self.app
        if app.has_game():
            w = app.home
            with w.lock:
                title, note = self._describe(w.money, w.rank_index, len(w.bots), None)
            note = tr("Открыта сейчас") + "  ·  " + note
        else:
            title, note = tr("Игра ещё не начата"), ""
        if not self.new:
            self.b_main.setEnabled(app.has_game())
            self.cur_title.setText(title)
            self.cur_note.setText(note)

        if self.box is not None:
            self.box.hide()
            self.box.deleteLater()
        self.box = QWidget()
        lay = QVBoxLayout(self.box)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.rows = {}
        self.b_resume = None
        if self.new and app.has_game():
            self.b_resume = Button(tr("Продолжить"), None, "secondary", height=32)
            self.b_resume.clicked.connect(app.resume_game)
            lay.addWidget(self._line(title, note, self.b_resume))
        for sid, when, data in app.saves.list():
            if lay.count():
                lay.addWidget(Divider())
            lay.addWidget(self._row(sid, when, data))
        self.layout_.insertWidget(self.layout_.count() - 1, self.box)
        set_tone(self.note, "warn" if error else "good" if done else "muted")
        self.note.setText(error or done or self.new and tr("Или вернитесь к прежней игре. Текущая останется в списке.") or
                          (tr("Откроете другую игру — текущая останется в этом списке.") if self.rows
                                    else tr("Других сохранений пока нет.")))

    def _row(self, sid, when, data):
        if data is None:
            title, note = tr("Сохранение повреждено"), saved_when(when)
        else:
            title, note = self._describe(data.get("money", C.START_MONEY),
                                         World._rank_for(data.get("total_earned", 0)),
                                         1 + int(data.get("levels", {}).get("hire", 0)), when)
        b_open = Button(tr("Открыть"), None, "secondary", height=32)
        b_open.setEnabled(data is not None)
        b_open.clicked.connect(lambda: self._open(sid))
        b_del = Button("", "trash", "ghost", height=32, tip=tr("Удалить сейв"))
        b_del.clicked.connect(lambda: self._delete(sid, title))
        self.rows[sid] = (b_open, b_del)
        return self._line(title, note, b_open, b_del)

    def _line(self, title, note, *buttons):
        w = QWidget()
        hl = QHBoxLayout(w)
        hl.setContentsMargins(0, 10, 0, 10)
        hl.setSpacing(T.SP2)
        hl.addLayout(self._texts(title, note)[0], 1)
        for b in buttons:
            hl.addWidget(b)
        return w

    def _try(self, fn, *args, done=None):
        error = None
        try:
            fn(*args)
        except OSError as e:
            error = tr("Не получилось: {e}", e=e)
        self.refresh(error, None if error else done)
        if self.app.in_menu:                # не ушли в игру, а прежней кнопки больше нет
            (self.b_main if self.b_main.isEnabled() else self).setFocus()

    def _add(self):
        self._try(self.app.add_save, done=tr("Сейв добавлен. Игру можно продолжать: копия не изменится."))

    def _open(self, sid):
        self._try(self.app.open_save, sid)

    def _delete(self, sid, title):
        if self.app.ask(tr("Удалить сейв?"), tr("«{title}» удалится навсегда.", title=title), tr("Удалить"),
                        danger=True):
            self._try(self.app.saves.delete, sid, done=tr("Сейв удалён."))


# ------------------------------------------------------------------ карточки
class Card(QWidget):
    """Карточка по центру экрана: шапка с кнопкой «Назад», под ней страница с прокруткой."""

    PAD = 30
    W = 660

    def __init__(self, screen, title):
        super().__init__(screen)
        self.app = screen.app
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.outer = outer = QVBoxLayout(self)
        p = self.PAD
        outer.setContentsMargins(p, p, p, p)
        outer.setSpacing(0)

        self.head = head = QHBoxLayout()
        head.setContentsMargins(T.SP5 - 6, T.SP4 + 2, T.SP5, T.SP3)
        head.setSpacing(T.SP2)
        self.b_back = Button("", "chevron_left", "ghost", height=34, tip=tr("Назад (Esc)"), icon_size=16)
        self.b_back.clicked.connect(screen.show_main)
        head.addWidget(self.b_back)
        head.addWidget(label(title, size=17, weight=QFont.DemiBold))
        head.addStretch(1)
        outer.addLayout(head)
        outer.addWidget(Divider())

    def current_page(self):
        return self.page

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        card = self.rect().adjusted(self.PAD, self.PAD, -self.PAD, -self.PAD)
        S.shadows()[1].paint(p, card)
        r = QRectF(card).adjusted(0.5, 0.5, -0.5, -0.5)
        p.setPen(QPen(S.qc(T.BORDER), 1))
        p.setBrush(S.qc(T.SURFACE))
        p.drawRoundedRect(r, T.RADIUS_L, T.RADIUS_L)

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Down, Qt.Key_Up):
            self.focusNextPrevChild(e.key() == Qt.Key_Down)
            return
        super().keyPressEvent(e)


class NewGameCard(Card):
    """«Новая игра»: начать с нуля или вернуться к одной из прежних игр."""

    def __init__(self, screen):
        super().__init__(screen, tr("Новая игра"))
        self.page = SavesPage(self.app, new=True)
        self.outer.addWidget(self.page, 1)
        self.outer.addSpacing(T.SP4)

    def sync(self):
        self.page.refresh()

    def first_focus(self):
        self.page.b_main.setFocus()


class SavesCard(Card):
    """«Сохранения»: копия открытой игры, список остальных, открыть и удалить."""

    def __init__(self, screen):
        super().__init__(screen, tr("Сохранения"))
        self.page = SavesPage(self.app)
        self.outer.addWidget(self.page, 1)
        self.outer.addSpacing(T.SP4)

    def sync(self):
        self.page.refresh()

    def first_focus(self):
        (self.page.b_main if self.page.b_main.isEnabled() else self.page).setFocus()


def setting_row(title, desc, ctrl):
    """Строка настройки: название, пояснение и справа сам переключатель. Возвращает (строка, пояснение)."""
    w = QWidget()
    hl = QHBoxLayout(w)
    hl.setContentsMargins(0, 10, 0, 10)
    hl.setSpacing(T.SP4)
    col = QVBoxLayout()
    col.setSpacing(2)
    col.addWidget(label(title, size=10.5, weight=QFont.DemiBold))
    d = label(desc, tone="muted", size=9)
    col.addWidget(d)
    hl.addLayout(col, 1)
    if ctrl is not None:
        hl.addWidget(ctrl, 0, Qt.AlignVCenter)
    return w, d


def show_values(ctrls, st):
    """Показать на переключателях {ключ настройки: виджет} значения из настроек st, ничего не применяя."""
    for key, c in ctrls.items():
        if isinstance(c, Switch):
            c.blockSignals(True)
            c.setChecked(st[key])
            c.blockSignals(False)
            c.update()
        else:
            c.set_value(i18n.language() if key == "language" else st[key])


class PalettePicker(QWidget):
    """Палитры в ряд: кусочек окна в их цветах и название. Выбирают мышью или стрелками ←/→."""

    changed = Signal(str)
    H, GAP = 78, 8

    def __init__(self, value):
        super().__init__()
        self.names = list(palettes.PALETTES)
        self.value = value
        self._hover = None
        self._font = S.semi(9)
        self.setFixedHeight(self.H)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setCursor(Qt.PointingHandCursor)

    def set_value(self, value, emit=False):
        if value != self.value:
            self.value = value
            self.update()
            if emit:
                self.changed.emit(value)

    def box(self, name):
        w = (self.width() + self.GAP) / len(self.names)
        return QRectF(self.names.index(name) * w, 0, w - self.GAP, self.H)

    def _at(self, pos):
        return next((n for n in self.names if self.box(n).contains(pos)), None)

    def _set_hover(self, name):
        if name != self._hover:
            self._hover = name
            self.update()

    def mouseMoveEvent(self, e):
        self._set_hover(self._at(e.position()))

    def leaveEvent(self, _e):
        self._set_hover(None)

    def mouseReleaseEvent(self, e):
        name = self._at(e.position())
        if e.button() == Qt.LeftButton and name:
            self.set_value(name, emit=True)

    def keyPressEvent(self, e):
        d = {Qt.Key_Left: -1, Qt.Key_Right: 1}.get(e.key())
        if d is None:
            super().keyPressEvent(e)
        else:
            i = max(0, min(len(self.names) - 1, self.names.index(self.value) + d))
            self.set_value(self.names[i], emit=True)

    def focusInEvent(self, e):
        self.update()
        super().focusInEvent(e)

    def focusOutEvent(self, e):
        self.update()
        super().focusOutEvent(e)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        for name in self.names:
            c, r, on = T.colors(name), self.box(name).adjusted(1.5, 1.5, -1.5, -1.5), name == self.value
            p.setPen(QPen(S.qc(T.TEXT if on and self.hasFocus() else T.ACCENT if on else T.MUTED if name == self._hover
                               else T.BORDER_SOFT), 2 if on else 1))
            p.setBrush(S.qc(c["CANVAS"]))
            p.drawRoundedRect(r, T.RADIUS_S, T.RADIUS_S)
            win = QRectF(r.x() + 9, r.y() + 9, r.width() - 18, 34)
            p.setPen(QPen(S.qc(c["BORDER"]), 1))
            p.setBrush(S.qc(c["SURFACE"]))
            p.drawRoundedRect(win, 5, 5)
            p.setPen(Qt.NoPen)
            for col, x, y, w, h in ((c["TEXT"], 7, 7, 26, 4), (c["MUTED"], 7, 14, 18, 3), (c["SURFACE_3"], 7, 22, 20, 7),
                                    (c["ACCENT"], 31, 22, 24, 7)):
                p.setBrush(S.qc(col))
                p.drawRoundedRect(QRectF(win.x() + x, win.y() + y, w, h), h / 2, h / 2)
            if on:
                icons.draw(p, "check", QRectF(win.right() - 17, win.y() + 4, 13, 13), c["ACCENT"], stroke=2)
            p.setFont(self._font)
            p.setPen(S.qc(c["TEXT"]))
            p.drawText(QRectF(r.x(), win.bottom() + 4, r.width(), r.bottom() - win.bottom() - 6), Qt.AlignCenter,
                       palettes.NAMES[name])


class SettingsCard(Card):
    """Настройки. Всё применяется сразу и пишется в settings.json."""

    def __init__(self, screen):
        super().__init__(screen, tr("Настройки"))
        app = self.app
        st = app.settings
        outer = self.outer

        page = ScrollPage(margins=(T.SP5, T.SP2, T.SP5, T.SP3))
        body = page.layout_
        self.ctrls = {}

        def section(title):
            if body.count():
                body.addSpacing(T.SP3)
            lbl = label(title, tone="accent", size=9.5, weight=QFont.DemiBold)
            lbl.setContentsMargins(0, T.SP3, 0, T.SP1)
            body.addWidget(lbl)

        def row(title, desc, ctrl, key, last=False):
            w, d = setting_row(title, desc, ctrl)
            body.addWidget(w)
            if not last:
                body.addWidget(Divider())
            self.ctrls[key] = ctrl
            return d

        section(tr("Экран"))
        lang = Segmented([("ru", "Русский"), ("en", "English")], i18n.language())
        lang.changed.connect(lambda v: app.change_setting("language", v))
        row("Язык / Language", tr("Меняется сразу, перезапуск не нужен"), lang, "language")
        mode = Segmented([(False, tr("Окно")), (True, tr("Полный экран"))], st["fullscreen"])
        mode.changed.connect(lambda v: app.change_setting("fullscreen", v))
        row(tr("Режим экрана"), tr("Окно во весь экран или полноэкранный режим"), mode, "fullscreen")
        scale = Segmented([(v, f"{v}%") for v in (90, 100, 110, 125)], st["ui_scale"], min_seg=60)
        scale.changed.connect(self._scale_changed)
        self.scale_desc = row(tr("Масштаб интерфейса"), "", scale, "ui_scale")
        picker = PalettePicker(st["palette"])
        w, self.palette_desc = setting_row(tr("Палитра"), "", None)
        body.addWidget(w)
        body.addWidget(picker)
        body.addSpacing(10)
        self.ctrls["palette"] = picker
        picker.changed.connect(self._palette_changed)

        section(tr("Редактор кода"))
        font = Stepper(10, 18, st["editor_font"], " pt")
        font.changed.connect(lambda v: app.change_setting("editor_font", v))
        row(tr("Размер шрифта"), tr("Текст кода и номера строк"), font, "editor_font", last=True)

        section(tr("Игра"))
        fps = Segmented([(30, "30"), (60, "60"), (120, "120"), (0, tr("Макс."))], st["fps"], min_seg=48)
        fps.changed.connect(lambda v: app.change_setting("fps", v))
        row(tr("Частота кадров"), tr("Чем меньше кадров, тем меньше занят процессор"), fps, "fps")
        show_fps = Switch("")
        show_fps.setFixedWidth(36)
        show_fps.setChecked(st["show_fps"])
        show_fps.toggled.connect(lambda v: app.change_setting("show_fps", bool(v)))
        row(tr("Счётчик кадров"), tr("Кадры в секунду в правом нижнем углу"), show_fps, "show_fps")
        auto = Segmented([(10, tr("10 с")), (20, tr("20 с")), (60, tr("60 с"))], st["autosave"])
        auto.changed.connect(lambda v: app.change_setting("autosave", v))
        row(tr("Автосохранение"), tr("Как часто игра сохраняется сама"), auto, "autosave")
        sound = Slider(st["sound"])
        sound.changed.connect(lambda v: app.change_setting("sound", v, write=False))
        sound.settled.connect(self._sound_settled)
        row(tr("Звук"), tr("Сигналы о деньгах, заданиях и ошибках"), sound, "sound")
        music = Slider(st["music"])
        music.changed.connect(lambda v: app.change_setting("music", v, write=False))
        music.settled.connect(lambda _v: app.settings.flush())
        row(tr("Музыка"), tr("Спокойная мелодия в меню и в игре"), music, "music")
        anim = Switch("")
        anim.setFixedWidth(36)
        anim.setChecked(st["animations"])
        anim.toggled.connect(lambda v: app.change_setting("animations", bool(v)))
        row(tr("Анимации"), tr("Плавные окна и меню, эффекты в офисе"), anim, "animations", last=True)
        body.addStretch(1)
        self.page = page
        outer.addWidget(page, 1)

        outer.addWidget(Divider())
        foot = QHBoxLayout()
        foot.setContentsMargins(T.SP5 - 4, T.SP3, T.SP5, T.SP4)
        foot.setSpacing(T.SP2)
        self.b_reset = Button(tr("Сбросить настройки"), "reset", "ghost", height=34)
        self.b_reset.clicked.connect(self._reset)
        foot.addWidget(self.b_reset)
        self.b_intro = Button(tr("Знакомство с игрой"), "help", "ghost", height=34)
        self.b_intro.clicked.connect(screen.show_intro)
        foot.addWidget(self.b_intro)
        foot.addStretch(1)
        self.b_restart = Button(tr("Перезапустить"), "reset", "secondary", height=34,
                                tip=tr("Сохранить игру и перезапустить, чтобы применить изменения"))
        self.b_restart.clicked.connect(app.restart_app)
        foot.addWidget(self.b_restart)
        self.b_done = Button(tr("Готово"), None, "primary", height=34)
        self.b_done.setMinimumWidth(110)
        self.b_done.clicked.connect(screen.show_main)
        foot.addWidget(self.b_done)
        outer.addLayout(foot)
        self._sync_restart()

    def _sound_settled(self, _v):
        self.app.settings.flush()
        self.app.sounds.play("deliver")         # сразу слышно, какая теперь громкость

    def _scale_changed(self, v):
        self.app.change_setting("ui_scale", v)
        self._sync_restart()

    def _palette_changed(self, v):
        self.app.change_setting("palette", v)
        self._sync_restart()

    def _sync_restart(self):
        """Масштаб и палитра ждут перезапуска: сказать об этом и показать кнопку."""
        st = self.app.settings
        scale, palette = st["ui_scale"] != self.app.ui_scale_applied, st["palette"] != T.PALETTE
        for desc, pending, text in ((self.scale_desc, scale, tr("Размер текста, кнопок и окон")),
                                    (self.palette_desc, palette, tr("Цвета окон, меню и кнопок"))):
            desc.setText(tr("Применится после перезапуска") if pending else text)
            set_tone(desc, "warn" if pending else "muted")
        self.b_restart.setVisible(scale or palette)

    def _reset(self):
        self.app.reset_settings()
        self.sync()

    def sync(self):
        """Показать текущие значения (после сброса)."""
        show_values(self.ctrls, self.app.settings)
        self._sync_restart()

    def first_focus(self):
        self.ctrls["fullscreen"].setFocus()


# ------------------------------------------------------------------ экран меню
class MenuScreen(QWidget):
    """Экран меню на всё окно: фон-офис, главная страница и карточки поверх."""

    animate = True                # тесты выключают анимацию
    update_found = Signal(str)    # приходит из потока, который спрашивал GitHub

    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.page = "main"
        self.is_open = False
        self.from_game = False
        self._bg = None
        self._bg_for = None           # для какого размера нарисован фон
        self._shade = None
        self._pan = (0, 0)
        self._t0 = time.perf_counter()
        self._anim = None
        self._effect = None
        self._page_anim = None
        self.renderer = None
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAttribute(Qt.WA_NoSystemBackground)

        self.main = MainPage(self)
        self.cards = {}               # карточки строятся, когда их впервые открыли: меню появляется раньше
        self.notice = UpdateNotice(self)
        self.main.add_button(self.notice.b_get)
        self.update_found.connect(self.show_update)
        self.footer = label(f"v{updates.VERSION} · Python 3 · PySide6", tone="faint", size=9, parent=self)
        self.keys_hint = label("", tone="faint", size=9, parent=self)
        self.shield = QWidget(self)     # меню тает: второй щелчок не должен попасть в его кнопки
        self.shield.setAttribute(Qt.WA_NoMousePropagation)
        self.shield.hide()

        self.bg_timer = QTimer(self)
        self.bg_timer.timeout.connect(self.refresh_bg)
        self.pan_timer = QTimer(self)
        self.pan_timer.timeout.connect(self._pan_tick)
        QWidget.hide(self)

    # ------------------------------------------------------------ состояние
    def _card(self, page, make):
        if page not in self.cards:
            c = self.cards[page] = make(self)
            c.hide()
            c.stackUnder(self.footer)
        return self.cards[page]

    @property
    def settings_card(self):
        return self._card("settings", SettingsCard)

    @property
    def new_card(self):
        return self._card("new", NewGameCard)

    @property
    def saves_card(self):
        return self._card("saves", SavesCard)

    @property
    def intro_card(self):
        from .intro import IntroCard            # после первого раза знакомство обычно не нужно
        return self._card("intro", IntroCard)

    @property
    def anim_on(self):
        return self.animate and getattr(self.app, "animations", True)

    def open(self, from_game=False):
        self.from_game = from_game
        self.is_open = True
        self.shield.hide()
        self.page = "main"
        for c in self.cards.values():
            c.hide()
        self.main.show()
        self.main.current = None
        self.main.refresh()
        self.setGeometry(self.app.rect())
        self._relayout()
        self.refresh_bg()
        QWidget.show(self)
        self.raise_()
        self.setFocus()
        self.bg_timer.start(BG_REFRESH_MS)
        self.pan_timer.start(PAN_MS)
        self._update_hint()
        self._fade(1.0)

    def show_update(self, version):
        """Вышла новая версия: показать карточку. Она видна на главной странице до конца сеанса."""
        self.notice.version = version
        self.notice.b_get.show()
        self.notice.sync()
        self._place_notice()

    def _place_notice(self):
        n = self.notice
        n.setVisible(n.version is not None and self.page == "main")
        n.move(self.width() - n.width() - T.SP6, T.SP6)

    def close_menu(self):
        if not self.is_open:
            return
        self.is_open = False
        self.shield.setGeometry(self.rect())
        self.shield.show()
        self.shield.raise_()
        self._fade(0.0)

    def _fade(self, target):
        if self._anim is not None:
            self._anim.stop()
            self._anim.deleteLater()
            self._anim = None
        if not self.anim_on:
            self._fade_done(target)
            return
        self.setAttribute(Qt.WA_OpaquePaintEvent, False)
        if self._effect is None:
            self._effect = QGraphicsOpacityEffect(self)
            self._effect.setOpacity(0.0 if target > 0 else 1.0)
            self.setGraphicsEffect(self._effect)
        start = self._effect.opacity()
        a = QVariantAnimation(self)
        a.setStartValue(float(start))
        a.setEndValue(float(target))
        a.setDuration(max(40, int(FADE_MS * abs(target - start))))
        a.setEasingCurve(QEasingCurve.OutCubic if target > 0 else QEasingCurve.InCubic)
        a.valueChanged.connect(self._set_opacity)
        a.finished.connect(lambda: self._fade_done(target))
        self._anim = a
        a.start()

    def _set_opacity(self, v):
        if self._effect is not None:
            self._effect.setOpacity(float(v))
        # главная колонка чуть выезжает слева при появлении
        self._slide = (1.0 - float(v)) * 18
        self._place_main()

    def _fade_done(self, target):
        if self._anim is not None:
            self._anim.deleteLater()
            self._anim = None
        if self._effect is not None:
            self.setGraphicsEffect(None)
            self._effect = None
        self._slide = 0.0
        if target <= 0:
            if self.isAncestorOf(QApplication.focusWidget() or self.app):
                self.app.setFocus()     # иначе Qt отдаст фокус скрытой кнопке, и клавиши замолчат
            QWidget.hide(self)
            self.bg_timer.stop()
            self.pan_timer.stop()
            self._bg = None              # не держим картинку на весь экран, пока идёт игра
        else:
            self.setAttribute(Qt.WA_OpaquePaintEvent, True)
            self._place_main()

    # ------------------------------------------------------------ страницы
    def show_settings(self):
        self.settings_card.sync()
        self._show_card("settings")

    def show_saves(self):
        self.saves_card.sync()
        self._show_card("saves")

    def show_intro(self):
        """Знакомство с игрой: само один раз при первом запуске, потом из настроек."""
        self.app.settings.set("intro_seen", True)
        self.intro_card.start()
        self._show_card("intro")

    def show_new_game(self):
        if self.app.is_new_player():
            self.app.new_game()                 # выбирать не из чего
            return
        self.new_card.sync()
        self._show_card("new")

    def _show_card(self, page):
        self._switch(self.cards[page], self.cards.get(self.page, self.main))
        self.page = page
        self.cards[page].first_focus()
        self._update_hint()
        self.update()

    def show_main(self):
        self._switch(self.main, self.cards.get(self.page))
        self.page = "main"
        self.main.refresh()
        self.setFocus()
        self._update_hint()
        self.update()

    def _switch(self, new, old):
        if self._page_anim is not None:
            self._page_anim.stop()
            self._page_anim.deleteLater()
            self._page_anim = None
        if old is not None:
            old.setGraphicsEffect(None)
            old.hide()
        new.show()
        self._relayout()
        if not self.anim_on or self._anim is not None:
            new.setGraphicsEffect(None)
            return
        eff = QGraphicsOpacityEffect(new)
        eff.setOpacity(0.0)
        new.setGraphicsEffect(eff)
        base = new.pos()
        a = QVariantAnimation(self)
        a.setStartValue(0.0)
        a.setEndValue(1.0)
        a.setDuration(PAGE_MS)
        a.setEasingCurve(QEasingCurve.OutCubic)

        def step(v, new=new, eff=eff, base=base):
            eff.setOpacity(float(v))
            new.move(base + QPoint(0, round((1 - float(v)) * 10)))

        def done(new=new, base=base):
            new.setGraphicsEffect(None)
            new.move(base)
            a.deleteLater()
            self._page_anim = None

        a.valueChanged.connect(step)
        a.finished.connect(done)
        self._page_anim = a
        a.start()

    def _update_hint(self):
        if self.page == "intro":
            text = "← → — листать   ·   Enter — дальше   ·   Esc — пропустить"
        elif self.page in self.cards:
            text = "Tab, стрелки — выбор   ·   Esc — назад"
        elif self.from_game:
            text = "Стрелки — выбор   ·   Enter — открыть   ·   Esc — вернуться в игру"
        else:
            text = "Стрелки — выбор   ·   Enter — открыть"
        self.keys_hint.setText(tr(text))
        self.keys_hint.adjustSize()
        self._place_footer()
        self._place_notice()

    def retranslate(self):
        """Язык сменили: обновить то, что меню пишет само."""
        self.main.refresh()
        if self.notice.version is not None:
            self.notice.sync()
        if "settings" in self.cards:
            self.settings_card.sync()
        if self.page in ("new", "saves", "intro"):
            self.cards[self.page].sync()
        self._update_hint()
        self._relayout()

    # ------------------------------------------------------------ раскладка
    _slide = 0.0

    def _place_main(self):
        m = self.main
        m.adjustSize()
        W, H = self.width(), self.height()
        x = max(T.SP6 + 8, int(W * 0.085))
        y = max(T.SP5, (H - m.height()) // 2 - 10)
        m.move(int(x - self._slide), y)

    def _place_footer(self):
        W, H = self.width(), self.height()
        x = max(T.SP6 + 8, int(W * 0.085))
        self.footer.adjustSize()
        self.footer.move(x, H - self.footer.height() - T.SP5)
        self.keys_hint.move(W - self.keys_hint.width() - T.SP6, H - self.keys_hint.height() - T.SP5)

    def _relayout(self):
        self._place_main()
        W, H = self.width(), self.height()
        for c in self.cards.values():
            cw = min(c.W + 2 * c.PAD, W - T.SP4)
            want = c.layout().sizeHint().height() + 80
            ch = min(max(want, 560), H - 2 * T.SP4 + 2 * c.PAD - 40)
            c.setFixedSize(cw, ch)
            c.move((W - cw) // 2, (H - ch) // 2 - 6)
        self._place_footer()
        self._place_notice()

    def resizeEvent(self, e):
        self._relayout()
        self._shade = None
        if self.is_open:
            QTimer.singleShot(0, self._fit_bg)

    # ------------------------------------------------------------ фон
    def _bg_size(self):
        return self.width(), self.height(), self.devicePixelRatioF()

    def _fit_bg(self):
        """Размер поменялся. При открытии меню фон уже такого размера: второй раз не рисуем."""
        if self._bg is None or self._bg_for != self._bg_size():     # None: открыли в свёрнутом окне
            self.refresh_bg()

    def refresh_bg(self):
        """Нарисовать офис в низком разрешении, размыть, притушить и растянуть."""
        if self.width() < 10 or self.height() < 10 or self.window().isMinimized():
            return
        if self.renderer is None:
            from .officeview import make_renderer
            self.renderer, self.room = make_renderer()
        dpr = self.devicePixelRatioF()
        W, H = self.width(), self.height()
        M = BG_MARGIN
        fw, fh = W + 2 * M, H + 2 * M                      # логический размер картинки
        k = BG_SCALE
        img = QImage(max(1, int(fw * k)), max(1, int(fh * k)), QImage.Format_ARGB32_Premultiplied)
        img.fill(S.qc(T.CANVAS))
        rl, rt, rr, rb = self.room
        # офис целиком, крупно, правее центра: слева колонка меню
        z = min(W * 0.62 / (rr - rl), H * 0.9 / (rb - rt))
        cx, cy = (rl + rr) / 2, (rt + rb) / 2
        p = QPainter(img)
        p.setRenderHint(QPainter.Antialiasing)
        p.scale(k, k)
        p.translate(M + W * 0.64 - cx * z, fh * 0.5 - cy * z)
        p.scale(z, z)
        w = self.app.world
        with w.lock:
            self.renderer.paint(p, w, 1.0, time.perf_counter() - self._t0, None)
        p.end()
        # размываем вдвое меньшую копию: на глаз то же самое, а меню не замирает на каждый пересчёт
        img = _blur_image(img.scaled(img.width() // 2, img.height() // 2, Qt.IgnoreAspectRatio,
                                     Qt.SmoothTransformation), BLUR / 2)
        # притушить к цвету фона
        p = QPainter(img)
        p.fillRect(img.rect(), S.qc(T.CANVAS, 120))
        p.end()
        big = img.scaled(int(fw * dpr), int(fh * dpr), Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
        pm = QPixmap.fromImage(big)
        pm.setDevicePixelRatio(dpr)
        self._bg, self._bg_for = pm, (W, H, dpr)
        self.update()

    def _shade_pixmap(self):
        """Затемнение слева под колонкой меню и мягкая виньетка (кешируется по размеру)."""
        W, H = self.width(), self.height()
        dpr = self.devicePixelRatioF()
        if self._shade is not None and self._shade[0] == (W, H, dpr):
            return self._shade[1]
        pm = QPixmap(int(W * dpr), int(H * dpr))
        pm.setDevicePixelRatio(dpr)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        g = QLinearGradient(0, 0, W, 0)
        g.setColorAt(0.0, S.qc(T.CANVAS, 235))
        g.setColorAt(0.30, S.qc(T.CANVAS, 200))
        g.setColorAt(0.58, S.qc(T.CANVAS, 70))
        g.setColorAt(1.0, S.qc(T.CANVAS, 40))
        p.fillRect(QRectF(0, 0, W, H), g)
        rg = QRadialGradient(QPointF(W * 0.55, H * 0.5), max(W, H) * 0.75)
        rg.setColorAt(0.55, S.qc(T.SHADOW, 0))
        rg.setColorAt(1.0, S.qc(T.SHADOW, 150))
        p.fillRect(QRectF(0, 0, W, H), rg)
        p.end()
        self._shade = ((W, H, dpr), pm)
        return pm

    def _pan_tick(self):
        t = time.perf_counter() - self._t0
        a = BG_MARGIN * 0.85
        ox = round(a * math.sin(2 * math.pi * t / 80))
        oy = round(a * 0.35 * math.sin(2 * math.pi * t / 57))
        if (ox, oy) != self._pan:
            self._pan = (ox, oy)
            self.update()

    def paintEvent(self, _e):
        p = QPainter(self)
        if self._bg is None:
            p.fillRect(self.rect(), S.qc(T.CANVAS))
        else:
            ox, oy = self._pan
            p.fillRect(self.rect(), S.qc(T.CANVAS))
            p.drawPixmap(QPoint(-BG_MARGIN + ox, -BG_MARGIN + oy), self._bg)
        p.drawPixmap(0, 0, self._shade_pixmap())
        if self.page in self.cards:
            p.fillRect(self.rect(), S.qc(T.SHADOW, 90))

    # ------------------------------------------------------------ клавиши
    def keyPressEvent(self, e):
        k = e.key()
        if self.page in self.cards:
            if k == Qt.Key_Escape:
                self.show_main()
                return
            super().keyPressEvent(e)
            return
        if k in (Qt.Key_Down, Qt.Key_Tab):
            self.main.move_sel(1)
        elif k in (Qt.Key_Up, Qt.Key_Backtab):
            self.main.move_sel(-1)
        elif k in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            self.main.activate()
        elif k == Qt.Key_Escape:
            if self.from_game:
                self.app.resume_game()
        else:
            super().keyPressEvent(e)

    def focusNextPrevChild(self, nxt):
        if self.page == "main":
            return False            # Tab на главной странице двигает выбор (см. keyPressEvent)
        # фокус ходит только по открытой карточке, не уходя в окна игры под меню
        card = self.cards[self.page]
        items = [w for w in card.findChildren(QWidget)
                 if w.focusPolicy() & Qt.TabFocus and w.isVisibleTo(card) and w.isEnabled()]
        if not items:
            return False
        cur = QApplication.focusWidget()
        i = items.index(cur) if cur in items else (-1 if nxt else 0)
        w = items[(i + (1 if nxt else -1)) % len(items)]
        w.setFocus(Qt.TabFocusReason if nxt else Qt.BacktabFocusReason)
        card.current_page().ensureWidgetVisible(w, 0, 24)
        return True
