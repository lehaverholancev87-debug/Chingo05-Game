"""Главное окно Qt-версии: верхняя панель, офис на всё окно и плавающие окна поверх него.

Логика та же, что в ui.py (Tk): тот же мир, тот же запуск кода, тот же отладчик и тот же
формат сохранения save.json, поэтому сохранения переносятся между версиями."""

import json
import keyword
import os
import queue
import sys
import time

from PySide6.QtCore import QAbstractEventDispatcher, QCoreApplication, QEvent, QPoint, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QIcon, QKeySequence, QPainter, QPalette, QPen, QPixmap, QShortcut
from PySide6.QtWidgets import (QAbstractButton, QApplication, QDialog, QHBoxLayout, QLabel, QLineEdit, QMenu, QVBoxLayout, QWidget)

from .. import config as C
from .. import docs as D
from .. import i18n
from .. import news
from .. import savefile
from .. import techtree
from .. import trials
from .. import updates
from ..debugger import Debugger
from ..docs import start_code
from ..engine import World
from ..i18n import tr
from ..paths import DATA_DIR, FROZEN
from ..saves import Saves
from ..scripting import ScriptRunner
from ..sound import Music, Sounds
from . import glview, icons
from . import style as S
from . import theme as T
from .bots import BotsPage
from .codebar import CodeBar
from .editor import CodeEditor
from .menu import MenuScreen, saved_when
from .office import bot_color
from .officeview import OfficeView
from .pages import CareerPage, Console, DebugBar, HelpPage, HintPage, MEDAL_COLORS, QuestsPage, TrialsPage
from .launcher import Item, Launcher
from .panel import GAP, PANEL_ICONS, Panel
from .settings import Settings, default_path as default_settings_path
from .shop import ICON as UPGRADE_ICONS, build_shop
from .toast import Toast
from .widgets import Button, Divider, IconLabel, MenuButton, StatusPill, TabButton, label, remember, retranslate

SAVE_PATH = os.environ.get("BOTOFFICE_SAVE") or os.path.join(DATA_DIR, "save.json")

# окно: (подпись, клавиша, виртуальный код клавиши Windows, символы в EN/RU раскладке)
PANELS = i18n.data({
    "code":   ("Код",     "C", 67, "cс"),
    "output": ("Вывод",   "O", 79, "oщ"),
    "shop":   ("Магазин", "M", 77, "mь"),
    "quests": ("Задания", "Q", 81, "qй"),
    "career": ("Карьера", "K", 75, "kл"),
    "trials": ("Испытания", "T", 84, "tе"),
    "bots":   ("Роботы", "B", 66, "bи"),
    "help":   ("Справка", "H", 72, "hр"),
})
FIT_KEY = (70, "fа")
ARRANGE_KEY = (82, "rк")

MAIN_SCRIPT = "main"
NEW_SCRIPT_CODE = '''# Окно «{name}». Кнопка «Запустить» в заголовке запускает этот код на всех ботах.
# А ещё его можно подключить из другого окна:
#     import {name}
#     {name}.привет()

def привет():
    bot.say("Привет из окна {name}!")
'''

TOPBAR_H = 56
CODE_W = 580
SHOP_W = 720            # в эту ширину дерево улучшений помещается без прокрутки
OUTPUT_H = 210
DEFAULT_SIZE = (1360, 860)
REST_MS, REST_SHARE = 1, 0.25   # после кадра интерфейс отдыхает не меньше этого (и этой доли кадра): очередь ботов
HIDDEN_MS = 16                  # офис не виден, кадров нет: так часто идёт игровой цикл
LOST_MS = 50                    # кадр заказан, но так и не показан: дольше не ждём
WATCHED = frozenset((QEvent.UpdateRequest, QEvent.KeyPress, QEvent.MouseButtonPress, QEvent.MouseMove))
SWITCH_S = 0.001        # как быстро боты уступают интерпретатор: обычные 5 мс — треть кадра
BACKUP_NAME = "save.backup.json"      # сюда старые версии копировали игру перед «Новой игрой»


# ------------------------------------------------------------------ окна кода
class CodeWindow(Panel):
    """Окно с кодом в виде терминала: «Запустить» и «Стоп», редактор, внизу — чей это код.
    С экрана не пропадает: сворачивается в свою шапку на том же месте, а Esc его не трогает.
    Разворачивается на весь стол."""

    BAR_COLOR, FILL = T.TERM_BAR, T.EDITOR["bg"]
    MIN_W = 420                          # уже кнопки в шапке не помещаются
    ROLL_H = Panel.BAR_H + 2             # высота свёрнутого окна: одна шапка

    def __init__(self, app, script, code, bot_id=None):
        main = script == MAIN_SCRIPT
        super().__init__(app, "code" if main else f"code:{script}", script, 600, 620,
                         key="C" if main else None)
        self.script = script
        self.bot_id = bot_id             # чей это код; None — всех ботов без своего окна
        self.maxed = False
        self.rolled = False
        self._full_h = 620               # высота до сворачивания
        self._normal = None              # место и размер до разворачивания
        self.lbl_title.setFont(S.mono(10.5))
        self.btn_run = self.add_bar_left(Button(tr("Запустить"), "play", "primary", height=28,
                                                tip=tr("Запустить ботов с кодом этого окна (Ctrl+Enter)")))
        self.btn_run.clicked.connect(lambda: app.run_code(self))
        self.btn_stop = self.add_bar_left(Button("", "stop", "stopghost", height=28, tip=tr("Остановить программу")))
        self.btn_stop.clicked.connect(app.stop_code)
        self.run_dot = self.add_bar_left(IconLabel("dot", T.GOOD, 14))
        self.lbl_state = self.add_bar_left(label(tr("работает"), tone="good", size=9, weight=QFont.DemiBold))
        self.set_running(False)
        if main:
            b = Button("", "example", "ghost", height=28, tip=tr("Вернуть стартовый пример кода"))
            b.clicked.connect(app.restore_example)
        else:
            b = Button("", "trash", "stopghost", height=28, tip=tr("Удалить окно вместе с кодом"))
            b.clicked.connect(lambda: app.delete_script(self))
            self.title_dblclick = self.start_rename
            self.lbl_title.setToolTip(tr("Двойной щелчок — переименовать"))
            remember(self.lbl_title, tip=tr("Двойной щелчок — переименовать"))
        self.add_bar_right(b)
        hb = self.add_bar_right(Button("", "help", "ghost", height=28, tip=tr("Справка (H)")))
        hb.clicked.connect(lambda: app.panels["help"].show())
        self.btn_close.set_kind("ghost")
        self._roll_changed()
        self.btn_max = Button("", "maximize", "ghost", height=28, tip=tr("Развернуть на весь экран"))
        self.btn_max.clicked.connect(self.toggle_max)
        self.bar_layout.addWidget(self.btn_max)

        if main:
            app.debug_bar = DebugBar(app.debugger, on_change=app.refresh_debug)
            self.body_layout.addWidget(app.debug_bar)
        self.editor = CodeEditor()
        self.editor.set(code)
        self.editor.run_requested.connect(lambda: app.run_code(self))
        self.editor.focused.connect(lambda: app.set_active_code(self))
        self.body_layout.addWidget(self.editor, 1)
        foot = QWidget()
        fl = QHBoxLayout(foot)
        fl.setContentsMargins(T.SP2 if not main else T.SP4, 5, T.SP4, 7)
        fl.setSpacing(T.SP2)
        self.btn_bot = None
        if not main:
            self.btn_bot = MenuButton("", "bot", height=26, tip=tr("Какой бот выполняет код этого окна"))
            self.btn_bot.clicked.connect(lambda: app.choose_bot(self))
            fl.addWidget(self.btn_bot)
        self.hint = label("", tone="faint", size=9)
        self.hint.setMinimumWidth(1)         # длинная подсказка не мешает сузить окно
        fl.addWidget(self.hint, 1)
        self.body_layout.addWidget(foot)
        self._edit = None
        self.update_hint()

    def retranslate(self):
        self._roll_changed()
        self._max_changed()
        self.update_hint()

    def update_hint(self):
        if self.script == MAIN_SCRIPT:
            own = sorted(self.app.own_scripts())
            who = tr("все боты, кроме {bots}", bots=", ".join(map(str, own))) if own else tr("все боты")
            text = tr("Выполняют: {who}   ·   Ctrl+Enter — запустить", who=who)
            if self.app.home.has("windows"):
                text += tr("   ·   Ctrl+N — новое окно")
        else:
            self.btn_bot.setText(tr("Все боты") if self.bot_id is None else tr("Бот {n}", n=self.bot_id))
            text = tr("import {name} — подключить в другом окне", name=self.script)
        self.hint.setText(text)

    # -------------------------------------------------------- сворачивание в шапку
    @property
    def opened(self):
        """Код виден: окно на экране и не свёрнуто."""
        return self.visible and not self.rolled

    def show(self, focus=True):
        self._set_rolled(False)
        super().show(focus)
        self._apply()                    # окно уже на экране, но место могло поменяться (новая игра)

    def hide(self):
        """Окно кода не исчезает: остаётся шапка."""
        self._set_rolled(True)

    def toggle(self):
        if self.opened:
            self.hide()
        else:
            self.show()

    def _set_rolled(self, on):
        if on == self.rolled:
            return
        if on:
            if self.maxed:
                self.toggle_max()
            fw = QApplication.focusWidget()
            if fw is not None and self.isAncestorOf(fw):
                self.app.setFocus()
        self.rolled = on
        if not on:
            self.h = self._full_h
        self.body.setVisible(not on)
        self._roll_changed()
        self._apply()
        self.update()
        self.app.panels_changed()

    def _roll_changed(self):
        self.btn_close.set_icon_name("chevron" if self.rolled else "minus")
        self.btn_close.setToolTip(tr("Открыть код") if self.rolled else tr("Свернуть: на экране останется шапка"))
        try:
            self.btn_close.clicked.disconnect()
        except RuntimeError:
            pass
        self.btn_close.clicked.connect(self.toggle)

    def _zone(self, pos):
        zone = super()._zone(pos)
        if self.rolled and zone not in (None, "bar", "card"):       # у шапки меняется только ширина
            zone = zone.replace("t", "").replace("b", "") or "bar"
        return zone

    # -------------------------------------------------------- во весь стол
    def toggle_max(self):
        self._set_rolled(False)
        if self.maxed:
            self.maxed = False
            self.x, self.y, self.w, self.h = self._normal
        else:
            self._normal = (self.x, self.y, self.w, self.h)
            self.maxed = True
        self._max_changed()
        self._apply()
        self.raise_()
        self.app.panels_changed()

    def _max_changed(self):
        self.btn_max.set_icon_name("windows" if self.maxed else "maximize")
        self.btn_max.setToolTip(tr("Вернуть прежний размер") if self.maxed else tr("Развернуть на весь экран"))

    def clamp(self):
        if self.maxed:
            ww, wh = self.app.workspace_size()
            self.x, self.y, self.w, self.h = GAP, GAP, ww - 2 * GAP, wh - 2 * GAP
            return
        if self.rolled and self.h != self.ROLL_H:
            self._full_h, self.h = self.h, self.ROLL_H
        h = self.h
        super().clamp()
        if self.rolled:
            self.h = h
        ww, wh = self.app.workspace_size()           # за край стола целиком или частью не уходит
        self.x, self.y = max(0, min(self.x, ww - self.w)), max(0, min(self.y, wh - self.h))

    def layout_data(self):
        """Последнее поле у окна кода значит «не свёрнуто»."""
        if not self.placed:
            return None
        if self.maxed:
            return [*self._normal, True]
        return [self.x, self.y, self.w, self._full_h if self.rolled else self.h, not self.rolled]

    def restore(self, data):
        opened = super().restore(data)
        if self.placed and not opened:
            self._full_h = self.h
            self._set_rolled(True)
        return self.placed

    def mouseDoubleClickEvent(self, e):
        super().mouseDoubleClickEvent(e)
        if self._edit is None and self._zone(e.position().toPoint()) == "bar":
            self._drag = None
            self.toggle_max()

    def mouseMoveEvent(self, e):
        """Развёрнутое окно потянули: за шапку — вернуть прежний размер под курсор, за край — менять от текущего."""
        if self._drag and self.maxed:
            gp = e.globalPosition().toPoint()
            if (gp - self._drag[1]).manhattanLength() < 6:
                return
            self.maxed = False
            if self._drag[0] == "move":
                pos = e.position().toPoint()
                k = (pos.x() - self.ML) / max(1, self.w)
                px, y = self.x + pos.x() - self.ML, self.y
                _, _, self.w, self.h = self._normal
                self.x, self.y = int(px - self.w * k), y
                self._drag = ("move", gp, self.x, self.y, self.w, self.h)
            self._max_changed()
        super().mouseMoveEvent(e)

    def focus(self):
        self.editor.setFocus()

    def set_running(self, running):
        self.run_dot.setVisible(running)
        self.lbl_state.setVisible(running and self.w >= 520)     # в узком окне хватит точки

    # -------------------------------------------------------- переименование
    def start_rename(self):
        if self._edit is not None:
            return
        e = QLineEdit(self.script)
        e.setFixedWidth(max(140, self.lbl_title.width() + 40))
        e.setFixedHeight(28)
        e.selectAll()
        idx = self.bar_layout.indexOf(self.lbl_title)
        self.lbl_title.hide()
        self.bar_layout.insertWidget(idx, e)
        self._edit = e
        e.setFocus()
        e.returnPressed.connect(lambda: self.finish_rename(True))
        e.editingFinished.connect(lambda: self.finish_rename(False))
        e.installEventFilter(self)

    def eventFilter(self, obj, ev):
        if obj is self._edit and ev.type() == ev.Type.KeyPress and ev.key() == Qt.Key_Escape:
            self.finish_rename(False)
            return True
        return False

    def finish_rename(self, save):
        e, self._edit = self._edit, None
        if e is None:
            return
        if save:
            err = self.app.rename_script(self, e.text().strip())
            if err:
                self.app.log(err, "warn")
        e.removeEventFilter(self)
        e.hide()
        e.deleteLater()
        self.lbl_title.show()
        self.editor.setFocus()


# ------------------------------------------------------------------ диалог
class ConfirmDialog(QDialog):
    """Вопрос «да/нет» в стиле игры: карточка с тенью поверх окна."""

    PAD = 30

    def __init__(self, parent, title, text, ok_text, danger, cancel_text=None):
        super().__init__(parent, Qt.Dialog | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setModal(True)
        lay = QVBoxLayout(self)
        p = self.PAD
        lay.setContentsMargins(p + T.SP5, p + T.SP5, p + T.SP5, p + T.SP4)
        lay.setSpacing(T.SP2)
        lay.addWidget(label(title, size=12.5, weight=QFont.DemiBold))
        t = label(text, tone="muted", size=10, wrap=True)
        t.setMinimumWidth(340)
        lay.addWidget(t)
        lay.addSpacing(T.SP3)
        row = QHBoxLayout()
        row.addStretch(1)
        cancel = Button(cancel_text or tr("Отмена"), None, "secondary", height=32)
        ok = Button(ok_text, None, "danger" if danger else "primary", height=32)
        cancel.clicked.connect(self.reject)
        ok.clicked.connect(self.accept)
        row.addWidget(cancel)
        row.addWidget(ok)
        lay.addLayout(row)
        ok.setDefault(True)
        ok.setFocus()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        card = self.rect().adjusted(self.PAD, self.PAD, -self.PAD, -self.PAD)
        S.shadows()[1].paint(p, card)
        r = QRectF(card).adjusted(0.5, 0.5, -0.5, -0.5)
        p.setPen(QPen(S.qc(T.BORDER), 1))
        p.setBrush(S.qc(T.SURFACE))
        p.drawRoundedRect(r, T.RADIUS_L, T.RADIUS_L)

    def showEvent(self, e):
        super().showEvent(e)
        par = self.parentWidget()
        if par is not None:
            c = par.mapToGlobal(par.rect().center())
            self.move(c - QPoint(self.width() // 2, self.height() // 2))


class NameDialog(ConfirmDialog):
    """Вопрос с полем для ответа: как назвать компанию."""

    def __init__(self, parent, title, text, value, limit):
        super().__init__(parent, title, text, tr("Сохранить"), False)
        self.edit = QLineEdit(value)
        self.edit.setMaxLength(limit)
        self.edit.setFont(S.font(11))
        self.edit.setFixedHeight(36)
        self.edit.selectAll()
        self.edit.returnPressed.connect(self.accept)
        self.layout().insertWidget(2, self.edit)
        self.edit.setFocus()


class CompanyLabel(QLabel):
    """Название компании на верхней панели. Щелчок: переименовать."""

    def __init__(self, on_click):
        super().__init__()
        self.on_click = on_click
        self.setFont(S.semi(12.5))
        self.setTextFormat(Qt.PlainText)            # имя придумал игрок: это не разметка
        self.setCursor(Qt.PointingHandCursor)
        tip = tr("Назвать компанию")
        remember(self, None, tip)
        self.setToolTip(tip)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton and self.rect().contains(e.position().toPoint()):
            self.on_click()


# ------------------------------------------------------------------ верхняя панель
class TopBar(QWidget):
    def __init__(self, app):
        super().__init__(app)
        self.setFixedHeight(TOPBAR_H)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(T.SP3, 0, T.SP5, 1)
        lay.setSpacing(T.SP1)
        self.btn_menu = Button(tr("Меню"), "menu", "ghost", height=34,
                               tip=tr("Главное меню: сохранить, настройки (Esc)"))
        self.btn_menu.clicked.connect(app.open_menu)
        lay.addWidget(self.btn_menu)
        lay.addSpacing(T.SP2)
        lay.addWidget(Divider(vertical=True, length=24))
        lay.addSpacing(T.SP3)
        mark = QWidget()
        mark.setFixedSize(30, 30)
        mark.paintEvent = lambda e, m=mark: self._paint_mark(m)
        lay.addWidget(mark)
        lay.addSpacing(T.SP2)
        self.lbl_company = CompanyLabel(app.ask_company)
        lay.addWidget(self.lbl_company)
        lay.addSpacing(T.SP4)
        lay.addWidget(Divider(vertical=True, length=24))
        lay.addSpacing(T.SP3)
        self.dots = {}                  # окно -> цвет точки-уведомления (или None)
        self.btn_windows = TabButton(tr("Магазин, задания, карьера, испытания, справка и окна кода"))
        self.btn_windows.clicked.connect(app.show_windows_menu)
        lay.addWidget(self.btn_windows)
        lay.addStretch(1)
        self.state = StatusPill(width=220)
        lay.addWidget(self.state)
        lay.addSpacing(T.SP2)
        self.btn_leave = Button(tr("Выйти из испытания"), "exit", "secondary", height=34)
        self.btn_leave.clicked.connect(app.leave_trial)
        self.btn_leave.hide()
        lay.addWidget(self.btn_leave)
        lay.addSpacing(T.SP2)
        self.btn_run = Button(tr("Запустить"), "play", "primary", height=34)
        self.btn_run.setFixedWidth(150)
        self.btn_run.clicked.connect(app.toggle_run)
        lay.addWidget(self.btn_run)

    @staticmethod
    def _paint_mark(m):
        p = QPainter(m)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(S.qc(T.ACCENT))
        p.drawRoundedRect(QRectF(0, 0, 30, 30), 9, 9)
        icons.draw(p, "bot", QRectF(5, 5, 20, 20), T.ON_ACCENT, stroke=1.7)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.fillRect(self.rect(), S.qc(T.SURFACE))
        p.fillRect(0, self.height() - 1, self.width(), 1, S.qc(T.BORDER_SOFT))


# ------------------------------------------------------------------ приложение
class App(QWidget):
    def __init__(self, save_path=None, settings_path=None, menu=False, intro=False):
        """menu=True: сначала главное меню (так запускает run()); иначе сразу игра.
        intro=True: новому игроку поверх меню — знакомство с игрой."""
        super().__init__()
        self.save_path = save_path or SAVE_PATH
        self.settings = Settings(settings_path or default_settings_path(self.save_path))
        i18n.apply(self.settings["language"])
        self.ui_scale_applied = self.settings["ui_scale"]   # масштаб, с которым запущен Qt
        self.animations = self.settings["animations"]
        self.sounds = Sounds()           # молчит, пока run() его не включит
        self.music = Music()
        self._brewing = ()               # команды «пить кофе», которые уже прозвучали
        self.in_menu = menu
        self._want_intro = menu and intro
        self._played = not menu          # игрок заходил в игру: только тогда сохраняем при выходе
        self._menu_paused_runner = False
        self.logq = queue.Queue()
        self.consoles = []
        self.saves = Saves(self.save_path)
        self.saves.adopt(BACKUP_NAME)
        save = self._load_save() or {}
        self.world = World(save or None, log=self.log)
        self._first_visit = not save    # новая игра: первого бота ещё не сбросил корабль
        self._home = None                # мир игрока, пока на экране испытание
        self.runner = ScriptRunner(self.world, self.log)
        self.debugger = Debugger(self.runner, self.world)
        self.help_seen = {s for s in save.get("help_seen", []) if isinstance(s, str)}
        if self.world.older_save:
            self.help_seen |= D.LESSON_SECTIONS     # это игрок уже знает: разделы не «новые»
        self.help_selected = None
        self.active_panel = None
        self.active_code = None
        self.running_script = None       # код ботов без своего окна
        self.running_own = {}            # id бота -> его окно в запущенной программе
        self._quests_seen = None
        self.panels = {}
        self.scripts = {}
        self.last_time = time.perf_counter()
        self.acc = 0.0
        self.frame_no = 0
        self._closing = False
        self._save_failed = False        # о неудачном автосохранении уже сказали
        self._ready = False
        self._period = 0.0               # секунд на кадр по настройке «Частота кадров»; 0 — без предела
        self._due = 0.0                  # когда по расписанию следующий кадр
        self._next_at = 0.0              # когда начнётся следующий: к этому времени боты замолчат
        self._loop_t = 0.0               # когда начался нынешний
        self._drawing = False            # кадр заказан, но ещё не показан
        self._fps_count = 0
        self._fps_t = time.perf_counter()
        self.fps = 0.0

        self.setWindowTitle(tr("Бот-Офис"))
        self.setWindowIcon(app_icon())
        self.resize(*DEFAULT_SIZE)
        self.setMinimumSize(960, 640)
        self.setFocusPolicy(Qt.StrongFocus)
        pal = self.palette()
        pal.setColor(QPalette.Window, QColor(T.CANVAS))
        self.setPalette(pal)
        self.setAutoFillBackground(True)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.topbar = TopBar(self)
        self.launcher = Launcher(self, self._launcher_items)
        lay.addWidget(self.topbar)
        self.desk = OfficeView(self)
        lay.addWidget(self.desk, 1)
        self.codebar = CodeBar(self.tab_clicked, self.show_new_menu)
        lay.addWidget(self.codebar)
        self.desk.load_camera(save.get("camera"))

        self._add_saved_scripts(save)
        self.panels["output"] = Panel(self, "output", tr("Вывод"), CODE_W, OUTPUT_H, key="O")
        self.panels["shop"] = Panel(self, "shop", tr("Магазин"), SHOP_W, 760, key="M")
        self.panels["quests"] = Panel(self, "quests", tr("Задания"), 460, 700, key="Q")
        self.panels["career"] = Panel(self, "career", tr("Карьера"), 460, 820, key="K")
        self.panels["help"] = Panel(self, "help", tr("Справка"), 860, 720, key="H")
        self.panels["hint"] = Panel(self, "hint", tr("Подсказка"), 440, 250)
        self.hint_page = HintPage()
        self.panels["hint"].body_layout.addWidget(self.hint_page)
        self.hint_page.show_hint(D.HINTS[0])
        self._build_output()
        self.tree, self.lbl_shop_money = build_shop(self.panels["shop"], self.world, self.buy, self.buy_look,
                                                    self.buy_decor, self.place_decor)
        self._told_moved = False         # про координаты в программе после перестановки уже сказали
        self.quests_page = QuestsPage()
        self.panels["quests"].body_layout.addWidget(self.quests_page)
        self.panels["quests"].body_layout.setContentsMargins(0, 0, 0, 10)
        self.career = CareerPage(self.reset_progress, self.ask_company)
        self.panels["career"].body_layout.addWidget(self.career)
        self.panels["career"].body_layout.setContentsMargins(0, 0, 0, 10)
        self.panels["trials"] = Panel(self, "trials", tr("Испытания"), 500, 700, key="T")
        self.trials_page = TrialsPage(self.trial_clicked)
        self.panels["trials"].body_layout.addWidget(self.trials_page)
        self.panels["trials"].body_layout.setContentsMargins(0, 0, 0, 10)
        self.panels["bots"] = Panel(self, "bots", tr("Роботы"), 420, 470, key="B")
        self.bots_page = BotsPage(self.paint_bot, self.reset_bot_colors)
        self.panels["bots"].body_layout.addWidget(self.bots_page)
        self.panels["bots"].body_layout.setContentsMargins(0, 0, 0, 10)
        self.panels["bots"].on_show = lambda: self.bots_page.refresh(self.home)
        self.help = HelpPage(self.select_help)
        hp = self.panels["help"]
        hp.body_layout.addWidget(self.help)
        hp.body_layout.setContentsMargins(0, 0, 0, 12)
        hp.on_show = self._help_on_show

        self._shortcuts = []
        for seq, fn in (("Ctrl+S", self.save_cmd), ("Ctrl+N", self.new_script),
                        ("F6", lambda: (self.debugger.toggle(), self.refresh_debug())),
                        ("F10", lambda: (self.debugger.step(), self.refresh_debug()))):
            sc = QShortcut(QKeySequence(seq), self)
            sc.setContext(Qt.WindowShortcut)
            sc.activated.connect(fn)
            self._shortcuts.append(sc)

        self.log(tr("Добро пожаловать в Бот-Офис!"), "rank")
        self.print_hints()
        if self._save_problem:
            self.log(self._save_problem, "error")

        self._to_open = self._restore_layout(save)

        QApplication.instance().installEventFilter(self)
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.timeout.connect(self.loop)
        self.desk.presented.connect(self._presented)
        # что обновляется не каждый кадр: [когда снова, раз в сколько секунд, что]
        self._chores = [[0.0, s, fn] for s, fn in (
            (0.03, self.refresh_debug), (0.06, self.refresh_top), (0.2, self._refresh_open),
            (0.2, self.refresh_menu), (0.2, self.desk.refresh_hover), (0.5, self._count_fps),
            (1.0, self.desk.check_gpu))]
        self.autosave_timer = QTimer(self)
        self.autosave_timer.timeout.connect(self.autosave)
        self.apply_settings()
        self.toast = Toast(self, TOPBAR_H + 12)
        self._rank_told = self.world.rank_index     # о каком ранге уже рассказали
        self.menu = MenuScreen(self)
        # пока у интерфейса есть работа, боты ему не мешают (см. ScriptRunner.ui_begin)
        sys.setswitchinterval(SWITCH_S)
        self._dispatcher = QAbstractEventDispatcher.instance()
        self._dispatcher.awake.connect(self._ui_awake)
        self._dispatcher.aboutToBlock.connect(self._ui_idle)

    def _ui_awake(self):
        self.runner.ui_begin()

    def _ui_idle(self):
        self.runner.ui_end(self._next_at)

    # ------------------------------------------------------------ запуск
    def showEvent(self, e):
        super().showEvent(e)
        if not self._ready:
            self._ready = True
            QTimer.singleShot(0, self._open_initial)

    def changeEvent(self, e):
        super().changeEvent(e)
        if e.type() == QEvent.WindowStateChange and hasattr(self, "music"):
            self.music.pause(self.isMinimized())        # свёрнутая игра не играет музыку

    def _add_saved_scripts(self, save):
        bots = save.get("script_bots")
        bots = bots if isinstance(bots, dict) else {}
        for name, code in self._saved_scripts(save):
            if name in self.scripts:            # main уже на экране: открыли другую игру
                self.scripts[name].editor.set(code)
                continue
            bot_id = bots.get(name)
            if type(bot_id) is not int or name == MAIN_SCRIPT or bot_id in self.own_scripts():
                bot_id = None
            self._add_script(name, code, bot_id)

    def _restore_layout(self, save):
        """Расставить окна как в сохранении. Возвращает имена тех, что надо показать."""
        layout = save.get("layout", {}) if isinstance(save.get("layout"), dict) else {}
        to_open = [n for n, p in self.panels.items()
                         if n in layout and p.restore(layout[n]) and n != "hint"]
        if not save.get("wide_shop"):       # старые сохранения: окно магазина было уже дерева
            shop = self.panels["shop"]
            shop.w = max(shop.w, SHOP_W)
        if not layout:
            to_open = ["output"]
        # окна кода на экране всегда; main последним, чтобы лежал сверху
        to_open = [n for n in to_open if not isinstance(self.panels[n], CodeWindow)]
        to_open += [cw.name for cw in reversed(list(self.scripts.values()))]
        return to_open

    def _open_panels(self):
        for name in self._to_open:
            p = self.panels[name]
            Panel.show(p, focus=False)      # свёрнутое окно кода так и остаётся свёрнутым
            p._apply()                      # окно могло уже быть на экране, но в другом месте

    def _open_initial(self):
        anim = Panel.animate
        Panel.animate = False           # окна из сохранения появляются сразу, без анимации
        self._open_panels()
        Panel.animate = anim
        self.desk.relayout()
        self.refresh_all()
        if self.in_menu:
            self._set_shortcuts(False)
            self.menu.open(from_game=False)
            self.music.play("menu")
            if self._want_intro and not self.settings["intro_seen"]:
                if self.is_new_player():
                    self.menu.show_intro()
                else:                   # играл ещё до того, как знакомство появилось
                    self.settings.set("intro_seen", True)
            return
        self.setFocus()
        self._start_loop()

    def _start_loop(self):
        self.last_time = self._fps_t = time.perf_counter()
        self._fps_count = 0
        self.timer.start(REST_MS)
        self.autosave_timer.start()
        self.music.play("game")

    def _set_shortcuts(self, on):
        for sc in self._shortcuts:
            sc.setEnabled(on)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        menu = getattr(self, "menu", None)
        if menu is not None and menu.isVisible():
            menu.setGeometry(self.rect())
        if getattr(self, "toast", None) is not None:
            self.toast.place()
        if getattr(self, "launcher", None) is not None and self.launcher.isVisible():
            self.launcher.place()

    # ------------------------------------------------------------ меню
    def open_menu(self):
        """Из игры в меню. Игра сохраняется и замирает: игровой цикл (а с ним и тики мира)
        останавливается, а запущенная программа ставится на паузу отладчика — потоки ботов
        ждут на границе строки, ботов посреди команды держит нетикающий мир. «Продолжить»
        снимает только ту паузу, которую поставило меню."""
        if self.in_menu or self._closing:
            return
        self.in_menu = True
        try:
            self.save()
        except OSError as e:
            self.log(tr("Не удалось сохранить: {e}", e=e), "error")
        r = self.runner
        self._menu_paused_runner = r.running and not r.paused
        if self._menu_paused_runner:
            r.pause()
        self.timer.stop()
        self.autosave_timer.stop()
        self._set_shortcuts(False)
        self.desk.clear_hover()
        self.toast.clear()
        self.menu.open(from_game=True)
        self.music.play("menu")

    def resume_game(self):
        """«Продолжить»: вернуться в игру ровно туда, где она была."""
        if not self.in_menu or self._closing:
            return
        self.in_menu = False
        self._played = True
        if self._menu_paused_runner:
            self._menu_paused_runner = False
            self.runner.resume()
        self._set_shortcuts(True)
        self.menu.close_menu()
        self.setFocus()
        try:
            self.refresh_all()
        finally:                        # без цикла игра замрёт насовсем, что бы ни случилось с окнами
            if self._first_visit and self.animations:
                self.desk.renderer.moments.welcome = True
                self.sounds.play("ship")
            self._first_visit = False
            self._start_loop()

    def save_info(self):
        """Подпись под «Продолжить»: ранг · баланс · когда сохранено. None — продолжать нечего."""
        exists = os.path.exists(self.save_path)
        if not self.has_game():
            return None
        w = self.home
        with w.lock:
            rank = C.RANKS[w.rank_index][1]
            money = S.money_str(w.money)
        parts = [rank, money]
        if exists:
            try:
                parts.append(tr("сохранено {when}", when=saved_when(os.path.getmtime(self.save_path))))
            except OSError:
                pass
        return "  ·  ".join(parts)

    def has_game(self):
        """Есть ли что сохранять: игра уже начата сейчас или раньше."""
        return self._played or os.path.exists(self.save_path)

    def is_new_player(self):
        """Ни открытой игры, ни сохранений."""
        return not self.has_game() and not self.saves.list()

    def _save_played(self):
        if self._played:                # иначе в файле и так то же самое, что на экране
            self.save()

    def add_save(self):
        """Копия открытой игры в список сохранений. OSError, если не вышло."""
        self._save_played()
        return self.saves.add()

    def open_save(self, sid):
        """Открыть игру из списка. Текущая занимает в списке её место. OSError, если не вышло."""
        self._save_played()
        data = self.saves.peek(sid)
        self.saves.open(sid)
        try:
            data = self._load_save()
        except savefile.Unreadable:     # файл уже на месте: берём то, что прочитали до перестановки
            self._save_problem = None
        self._start_game(data or {})
        self.log(tr("Сохранение открыто"), "rank")
        if self._save_problem:
            self.log(self._save_problem, "error")
        self.resume_game()

    def new_game(self):
        """Новая игра: прежняя уходит в список сохранений, мир, код и окна — с нуля. OSError, если
        прежнюю не удалось сохранить: тогда всё остаётся как было."""
        self.add_save()
        self._start_game(None)
        self.log(tr("Новая игра. Начинаем с гаража!"), "rank")
        try:
            self.save()
        except OSError as e:
            self.log(tr("Не удалось сохранить: {e}", e=e), "error")
        self.resume_game()

    def _start_game(self, save):
        """Заменить всё на экране игрой из сохранения (None — новой игрой)."""
        self._menu_paused_runner = False
        self._reset_world(save)
        for name, cw in list(self.scripts.items()):
            if name == MAIN_SCRIPT:
                continue
            del self.scripts[name]
            del self.panels[cw.name]
            cw.destroy_panel()
        self.active_code = None
        self.active_panel = None
        self.running_script = None
        self.running_own = {}
        self.help_seen = set((save or {}).get("help_seen", []))
        if self.world.older_save:
            self.help_seen |= D.LESSON_SECTIONS
        self.help_selected = None
        self.clear_consoles()
        anim = Panel.animate
        Panel.animate = False
        for p in self.panels.values():
            if p.visible:
                p.hide()
            p.placed = False
        self.scripts[MAIN_SCRIPT]._set_rolled(False)
        if save is None:
            self.editor.set(start_code(self.home))
            self._to_open = ["output", "code"]
        else:
            self._add_saved_scripts(save)
            self._to_open = self._restore_layout(save)
        self.editor.clear_error()
        for cw in self.scripts.values():
            cw.update_hint()
        self._open_panels()
        Panel.animate = anim
        self.desk.fit_view()
        if save is not None:
            self.desk.load_camera(save.get("camera"))
        self.refresh_all()

    def quit_game(self):
        self.close()

    def restart_app(self):
        """Сохранить игру и запустить игру заново (масштаб интерфейса меняется только так)."""
        from PySide6.QtCore import QProcess
        if not self._can_leave():
            return
        self.shutdown()
        args = sys.argv[1:]
        if not FROZEN and sys.argv and sys.argv[0]:         # в сборке sys.executable — уже сама игра
            args = [os.path.abspath(sys.argv[0])] + args
        QProcess.startDetached(sys.executable, args)
        QApplication.instance().quit()

    # ------------------------------------------------------------ настройки
    def change_setting(self, key, value, write=True):
        """write=False: ползунок ещё ведут, файл запишет settings.flush()."""
        if self.settings.set(key, value, write):
            self.apply_settings(key)

    def reset_settings(self):
        for key in self.settings.reset():
            self.apply_settings(key)

    def apply_settings(self, key=None):
        """Применить настройку key (или все). Экран переключается только по ключу (при запуске
        режим окна выбирает run()), масштаб интерфейса и палитра — после перезапуска."""
        st = self.settings
        keys = [key] if key else ["fps", "show_fps", "autosave", "editor_font", "animations", "sound",
                                 "music"]
        for k in keys:
            if k == "fps":
                self._period = 1 / st["fps"] if st["fps"] else 0.0
            elif k == "show_fps":
                self.codebar.show_fps(self.fps if st["show_fps"] else None)
            elif k == "autosave":
                self.autosave_timer.setInterval(st["autosave"] * 1000)
            elif k == "editor_font":
                for cw in self.scripts.values():
                    cw.editor.set_font_size(st["editor_font"])
            elif k == "animations":
                self.animations = st["animations"]
            elif k == "sound":
                self.sounds.volume = st["sound"] / 100
            elif k == "music":
                self.music.volume = st["music"] / 100
            elif k == "language" and i18n.apply(st["language"]):
                self.retranslate()
            elif k == "fullscreen" and self.isVisible():
                if st["fullscreen"]:
                    self.showFullScreen()
                else:
                    self.showNormal()
                    self.showMaximized()

    def retranslate(self):
        """Язык сменили: обновить все надписи на экране. Код игрока, имена окон и уже
        написанное в «Выводе» остаются как были."""
        self.setWindowTitle(tr("Бот-Офис"))
        retranslate(self)
        for p in self.panels.values():
            p.title = p.lbl_title.text()
        for cw in self.scripts.values():
            cw.retranslate()
        self.toast.clear()
        self.hint_page.show_hint(D.HINT_BY_ID[self.hint_page.hint_id])
        self.quests_page.retranslate()
        self.trials_page.retranslate()
        self.panels["shop"].tabs.retranslate()
        self.bots_page.retranslate()
        self.help.retranslate()
        self.debug_bar.retranslate()
        self.codebar.refresh([])                # вкладки соберутся заново в refresh_all
        self.refresh_all()
        if self.help_selected:
            self.select_help(self.help_selected)
        self.menu.retranslate()

    @property
    def editor(self):
        return self.scripts[MAIN_SCRIPT].editor

    # ------------------------------------------------------------ сохранение
    def _load_save(self):
        data, self._save_problem = savefile.read(self.save_path)
        return data

    @staticmethod
    def _saved_scripts(save):
        out, seen = [], set()
        for item in save.get("scripts", []) or []:
            try:
                name, code = item
            except (TypeError, ValueError):
                continue
            if isinstance(name, str) and name.isidentifier() and name not in seen and isinstance(code, str):
                out.append((name, code))
                seen.add(name)
        if MAIN_SCRIPT not in seen:
            out.insert(0, (MAIN_SCRIPT, save.get("code", D.STARTER_CODE)))
        return out

    def save(self):
        data = self.home.to_save()
        data["code"] = self.editor.get()
        data["scripts"] = [[n, cw.editor.get()] for n, cw in self.scripts.items()]
        data["script_bots"] = {n: cw.bot_id for n, cw in self.scripts.items() if cw.bot_id is not None}
        data["layout"] = {n: p.layout_data() for n, p in self.panels.items() if p.placed}
        data["wide_shop"] = True            # ширину магазина дальше выбирает игрок
        data["camera"] = self.desk.camera_data()
        data["help_seen"] = sorted(self.help_seen)
        tmp = self.save_path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(json.dumps(data, ensure_ascii=False, indent=1))     # втрое быстрее, чем json.dump в файл
        os.replace(tmp, self.save_path)
        self._save_failed = False

    def save_cmd(self):
        try:
            self.save()
            self.log(tr("Игра сохранена"), "info")
            self.sounds.play("save")
        except OSError as e:
            self.log(tr("Не удалось сохранить: {e}", e=e), "error")

    def autosave(self):
        try:
            self.save()
        except OSError as e:
            if not self._save_failed:       # один раз, а не при каждом автосохранении
                self._save_failed = True
                self.log(tr("Автосохранение не работает: {e}", e=e), "error")

    def _can_leave(self):
        """Сохранить игру перед выходом. Не вышло — спросить игрока, уходить ли без сохранения."""
        if self._closing or not self._played:
            return True
        try:
            self.save()
            return True
        except OSError as e:
            return self.ask(tr("Игра не сохранена"),
                            tr("Не удалось сохранить: {e}", e=e) + "\n\n" +
                            tr("Если выйти сейчас, всё после последнего сохранения пропадёт."),
                            tr("Выйти без сохранения"), danger=True)

    def closeEvent(self, e):
        if not self._can_leave():
            e.ignore()
            return
        self.shutdown()
        super().closeEvent(e)

    def shutdown(self):
        if self._closing:
            return
        self._closing = True
        self.settings.flush()
        self.timer.stop()
        self.autosave_timer.stop()
        QApplication.instance().removeEventFilter(self)
        self._dispatcher.awake.disconnect(self._ui_awake)
        self._dispatcher.aboutToBlock.disconnect(self._ui_idle)
        self.runner.ui_end()
        self.runner.stop(quiet=True)
        self.sounds.close()
        self.music.close()
        if not self._played:
            return                       # из меню в игру не заходили: сохранение не трогаем
        try:
            self.save()
        except OSError:
            pass                         # игрок об этом уже знает: см. _can_leave

    def ask(self, title, text, ok_text=None, danger=False):
        return ConfirmDialog(self, title, text, ok_text or tr("Да"), danger).exec() == QDialog.Accepted

    def reset_progress(self):
        text = tr("Начать игру заново? Ваш код останется, но команды для него придётся открыть заново. "
                  "Прежняя игра останется в сохранениях.")
        if not self.ask(tr("Сброс прогресса"), text, tr("Сбросить"), danger=True):
            return
        try:
            self.add_save()
        except OSError as e:
            self.log(tr("Не удалось сохранить: {e}", e=e), "error")
            return
        self._reset_world()
        self.save()
        self.log(tr("Прогресс сброшен. Начинаем с гаража!"), "rank")
        self.refresh_all()

    def _reset_world(self, save=None):
        self._home = None
        self._use_world(World(save, log=self.log))
        self._first_visit = not save
        self.panels["shop"].tabs.set_world(self.world)
        self.scripts[MAIN_SCRIPT].update_hint()
        self.toast.clear()
        self._rank_told = self.world.rank_index
        self._quests_seen = None

    def _use_world(self, world):
        """Показать другой мир. Программа в прежнем останавливается."""
        self.runner.stop(quiet=True)
        self.world = world
        self.desk.card.hide()
        self.desk.stop_arranging()
        self.runner = ScriptRunner(world, self.log)
        self.debugger.runner, self.debugger.world = self.runner, world
        self.debugger.selected_bot = None
        self.topbar.btn_leave.setVisible(self._home is not None)

    # ------------------------------------------------------------ испытания
    @property
    def home(self):
        """Мир игрока: его деньги, покупки и задания. Во время испытания он стоит."""
        return self._home or self.world

    @property
    def trial(self):
        """Испытание на экране или None."""
        return self.world.trial if self._home is not None else None

    def trial_clicked(self, tid):
        if self.trial is not None and self.trial["id"] == tid:
            self.leave_trial()
        else:
            self.start_trial(tid)

    def start_trial(self, tid):
        """Показать офис испытания. Часы пойдут, когда игрок запустит программу."""
        if self.runner.running and self._home is None:
            self.log(tr("Программа остановлена на время испытания"), "info")
        self._home = self.home
        self._use_world(trials.TrialWorld(trials.TRIAL_BY_ID[tid], log=self.log))
        self.world.paint_bots(self.home.bot_colors)
        self._dress_trial()
        self.log(tr("Испытание «{title}»: {goal}", title=self.trial["title"], goal=self.trial["goal"]), "rank")
        self.log(tr("Проверьте код и нажмите «Запустить»: пойдут часы"), "info")
        self.panels["trials"].hide()
        self.sounds.play("trial")
        self.refresh_all()

    def leave_trial(self):
        """Вернуться в свой офис: он ровно такой, каким его оставили."""
        if self._home is None:
            return
        home, self._home = self._home, None
        self._use_world(home)
        self.log(tr("Вы снова в своём офисе. Запустите программу, чтобы боты продолжили работу"), "info")
        self.refresh_all()

    def _check_trial(self):
        """Время вышло или боты опоздали: подвести итог, один раз за попытку."""
        w = self.world
        if self._home is None or not w.finished or not w.running:
            return
        w.abort()
        self.runner.stop(quiet=True)
        fresh = trials.record(self._home, w.trial, w.score)
        title, lines = news.tried(w, self._home.trials.get(w.trial["id"], 0), fresh)
        got = trials.medal(w.trial, w.score)
        self.sounds.play("victory" if got == len(trials.MEDALS) else "medal" if got else "stop")
        self.log(". ".join([title, *lines]), "rank" if got else "info")
        self.toast.push("trial", "trophy" if got else "bolt", MEDAL_COLORS[got - 1] if got else T.MUTED, title, lines)
        self.refresh_all()

    # ------------------------------------------------------------------ лог
    def log(self, text, kind="info", line=None, script=None):
        self.logq.put((text, kind, line, script))

    def print_hints(self):
        """Список подсказок в «Выводе»: каждая строка открывает свою подсказку в отдельном окне."""
        self.log(tr("Подсказки (нажмите, чтобы открыть):"), "info")
        for hid, title, _ in D.HINTS:
            self.logq.put(("  › " + title, "hint", None, hid))

    def open_hint(self, hid):
        hint = D.HINT_BY_ID.get(hid)
        if hint is None:
            return
        self.hint_page.show_hint(hint)
        self.panels["hint"].show()

    def _build_output(self):
        p = self.panels["output"]
        b = p.add_bar_right(Button(tr("Очистить"), "clear", "ghost", height=28, tip=tr("Очистить вывод")))
        b.clicked.connect(self.clear_consoles)
        hb = p.add_bar_right(Button(tr("Подсказки"), "help", "ghost", height=28, tip=tr("Показать список подсказок")))
        hb.clicked.connect(self.print_hints)
        con = Console()
        con.link_clicked.connect(self.open_hint)
        self.consoles.append(con)
        p.body_layout.addWidget(con)
        p.body_layout.setContentsMargins(0, 0, 0, 10)
        self.console = con

    def drain_log(self):
        if self.logq.empty():
            return
        with self.logq.mutex:           # всё разом: пока берём по одной, боты успевают дописать ещё
            items = list(self.logq.queue)
            self.logq.queue.clear()
        for con in self.consoles:
            con.add([(t, k, s if k == "hint" else None) for t, k, _, s in items])
        for _, kind, line, script in items:
            if kind != "error":
                continue
            self.sounds.play("error")
            cw = self.scripts.get(script) or self.scripts.get(self.running_script)
            if line and cw:
                cw.editor.mark_error(line)
                if not cw.opened:
                    cw.show(focus=False)
            if not self.panels["output"].visible:
                self.panels["output"].show(focus=False)

    def clear_consoles(self):
        for con in self.consoles:
            con.clear()

    # ------------------------------------------------------------ окна
    def workspace_size(self):
        return max(200, self.desk.width()), max(200, self.desk.height())

    def on_desk_resized(self):
        for p in self.panels.values():
            p._apply()

    def panels_changed(self, moved=False):
        if not self.panels or "help" not in self.panels:
            return
        if not moved:                   # меню окон от их места не зависит
            self.refresh_menu()
        self.refresh_codebar()
        self.desk.relayout()

    def desk_clicked(self):
        self.setFocus()
        if self.active_panel is not None:
            self.active_panel.set_active(False)
            self.active_panel = None

    def default_rect(self, panel, w, h):
        ww, wh = self.workspace_size()
        code_w = min(CODE_W, max(Panel.MIN_W, ww // 2 - 2 * GAP))
        if panel.name == "code":
            return GAP, GAP, code_w, max(Panel.MIN_H, wh - OUTPUT_H - 3 * GAP)
        if panel.name == "output":
            return GAP, max(GAP, wh - OUTPUT_H - GAP), code_w, OUTPUT_H
        if isinstance(panel, CodeWindow):
            w, h = min(540, ww - 2 * GAP), min(560, wh - 2 * GAP)
            x, y = self._free_spot(w, h, panel)
            return x, y, w, h
        w, h = min(w, ww - 2 * GAP), min(h, wh - 2 * GAP)
        x, y = ww - w - GAP, GAP
        # справа уже открыто окно в том же углу: лесенкой, чтобы заголовки не закрывали друг друга
        taken = {(p.x + p.w, p.y) for p in self.panels.values() if p.visible and p is not panel}
        while (x + w, y) in taken and y < wh // 3:
            x, y = x - 36, y + 36
        return x, y, w, min(h, wh - y - GAP)

    def _free_spot(self, w, h, exclude=None):
        ww, wh = self.workspace_size()
        sx, sy = self.desk.stats.card_pos()
        busy = [(p.x, p.y, p.w, p.h, 1) for p in self.panels.values() if p.visible and p is not exclude]
        busy.append((sx, sy, self.desk.stats.cw, self.desk.stats.ch, 2))

        def overlap(x, y):
            s = 0
            for bx, by, bw, bh, k in busy:
                ox = min(x + w, bx + bw) - max(x, bx)
                oy = min(y + h, by + bh) - max(y, by)
                if ox > 0 and oy > 0:
                    s += ox * oy * k
            return s

        best = None
        for y in range(GAP, max(GAP, wh - h - GAP) + 1, 24):
            for x in range(GAP, max(GAP, ww - w - GAP) + 1, 24):
                s = overlap(x, y)
                if best is None or s < best[0]:
                    best = (s, x, y)
                    if s == 0:
                        return x, y
        return best[1], best[2]

    def set_active(self, panel):
        if self.active_panel is not panel:
            if self.active_panel is not None and self.active_panel in self.panels.values():
                self.active_panel.set_active(False)
            self.active_panel = panel
            panel.set_active(True)
        if isinstance(panel, CodeWindow):
            self.active_code = panel

    def set_active_code(self, cw):
        self.active_code = cw
        if cw.bot_id in self.debugger.bot_ids():
            self.debugger.select(cw.bot_id)     # отладчик следит за ботом, чей код читают
        if cw.visible:
            cw.raise_()

    def toggle_panel(self, name):
        p = self.panels[name]
        p.toggle()
        shown = p.visible and not getattr(p, "rolled", False)       # окно кода не прячется, а сворачивается
        self.sounds.play("open" if shown else "close")

    def panel_of(self, widget):
        while widget is not None:
            if isinstance(widget, Panel):
                return widget
            widget = widget.parentWidget()
        return None

    def close_all(self):
        """Закрыть всё, кроме окон кода: они всегда на экране."""
        for p in self.panels.values():
            if p.visible and not isinstance(p, CodeWindow):
                p.hide()
        self.setFocus()
        self.refresh_menu()

    def eventFilter(self, obj, ev):
        t = ev.type()
        if t not in WATCHED:            # сюда приходит каждое событие программы: лишние отпускаем сразу
            return False
        if t == ev.Type.UpdateRequest and obj is self and not self._drawing and self.desk.scene is not None \
                and self.devicePixelRatioF() < 1:
            # Масштаб 90%: Qt отправляет в видеокарту прямоугольник изменений, забыв его уменьшить, и левый
            # верхний край не обновляется. Точка в углу окна растягивает прямоугольник от самого начала.
            # Кадрам со сценой это не нужно: у них прямоугольник и так во весь стол.
            self.update(0, 0, 1, 1)
            QCoreApplication.removePostedEvents(self, ev.Type.UpdateRequest)    # эта точка уже войдёт в нынешний кадр
        if t == ev.Type.KeyPress and ev.key() == Qt.Key_Tab and self._tab_opens_menu(obj, ev):
            if not ev.isAutoRepeat():
                QTimer.singleShot(0, lambda: self.show_windows_menu(keyboard=True))
            return True
        if t == ev.Type.MouseButtonPress and isinstance(obj, QAbstractButton) and obj.isEnabled() \
                and ev.button() == Qt.LeftButton:
            self.sounds.play("click")
        if t == ev.Type.MouseButtonPress and isinstance(obj, QWidget) and obj.window() is self:
            p = self.panel_of(obj)
            if p is not None and p.visible and obj is not p:
                p.raise_()
        elif t == ev.Type.MouseMove and isinstance(obj, QWidget) and obj is not self.desk \
                and self.desk.hover_cell is not None and not ev.buttons():
            p = self.panel_of(obj)
            if p is not None and obj is not p:
                self.desk.clear_hover()
        return False

    # ------------------------------------------------------------ клавиши
    def _tab_opens_menu(self, obj, ev):
        """Tab открывает меню окон везде, кроме полей ввода: в редакторе это отступ, там Ctrl+Tab.
        Ловим в eventFilter: до keyPressEvent Tab не доходит, Qt тратит его на смену фокуса."""
        if self.in_menu or ev.modifiers() & ~Qt.ControlModifier or not isinstance(obj, QWidget) or obj.window() is not self:
            return False
        return bool(ev.modifiers()) or not (isinstance(obj, QLineEdit) or (isinstance(obj, CodeEditor) and not obj.isReadOnly()))

    def keyPressEvent(self, e):
        if not self.handle_key(e.key(), e.text(), e.nativeVirtualKey(), e.modifiers()):
            super().keyPressEvent(e)

    @staticmethod
    def panel_by_key(text, vk):
        """Окно по его клавише в любой раскладке или None."""
        ch = (text or "").lower()
        return next((name for name, (_, _, code, chars) in PANELS.items()
                     if (vk and vk == code) or (ch and ch in chars)), None)

    def handle_key(self, key, text="", vk=0, mods=Qt.NoModifier):
        """Горячие клавиши окна. Сюда доходят только клавиши, которые не забрал редактор."""
        if self.in_menu:
            return False
        if key == Qt.Key_Escape:
            p = self.panel_of(QApplication.focusWidget())
            if self.desk.arranging:
                self.desk.arrange_escape()
            elif isinstance(p, CodeWindow):
                self.setFocus()             # из редактора — к офису и горячим клавишам, код остаётся
            elif p is not None and p.visible:
                p.hide()
            elif self.desk.card.isVisible():
                self.desk.card.hide()
            elif any(p.visible and not isinstance(p, CodeWindow) for p in self.panels.values()):
                self.close_all()
            else:
                self.open_menu()            # ничего не открыто: Esc — в главное меню
            return True
        if mods & (Qt.ControlModifier | Qt.AltModifier):
            return False
        fw = QApplication.focusWidget()
        if isinstance(fw, QLineEdit) or (isinstance(fw, CodeEditor) and not fw.isReadOnly()):
            return False
        name = self.panel_by_key(text, vk)
        if name is not None:
            self.toggle_panel(name)
            return True
        ch = (text or "").lower()
        if (vk and vk == FIT_KEY[0]) or (ch and ch in FIT_KEY[1]) or key == Qt.Key_Home:
            self.desk.fit_view()
            return True
        if (vk and vk == ARRANGE_KEY[0]) or (ch and ch in ARRANGE_KEY[1]):
            self.desk.zoombar.b_arrange.click()
            return True
        if key == Qt.Key_Delete and self.desk.arranging:
            self.desk.store_held()
            return True
        if key in (Qt.Key_Plus, Qt.Key_Equal):
            self.desk.zoom_by(1.15)
            return True
        if key == Qt.Key_Minus:
            self.desk.zoom_by(1 / 1.15)
            return True
        return False

    # ------------------------------------------------------------ окна кода
    def _add_script(self, name, code, bot_id=None):
        cw = CodeWindow(self, name, code, bot_id)
        if hasattr(self, "settings"):
            cw.editor.set_font_size(self.settings["editor_font"])
        self.scripts[name] = cw
        self.panels[cw.name] = cw
        return cw

    def show_windows_menu(self, _checked=False, keyboard=False):
        """Меню окон, см. launcher.py. Второй раз — закрыть. keyboard=True: открыли клавишей Tab."""
        self.refresh_menu()
        self.launcher.toggle(keyboard)

    def _launcher_items(self):
        tiles = [Item(name, title, PANEL_ICONS[name], key, lambda n=name: self.toggle_panel(n),
                      self.panels[name].visible, self.topbar.dots.get(name))
                 for name, (title, key, _, _) in PANELS.items() if name != "code"]
        rows = [Item(cw.name, name, "code", cw.key, cw.toggle, cw.opened, T.GOOD if self.is_running(name) else None,
                     "" if cw.bot_id is None else tr("Бот {n}", n=cw.bot_id)) for name, cw in self.scripts.items()]
        if self.home.has("windows"):
            rows.append(Item("new", tr("Новое окно"), "plus", "Ctrl+N", self.new_script))
        else:
            rows.append(Item("new", tr("Новое окно"), "lock", "", self.panels["shop"].show, note=tr("в магазине")))
        return tiles, rows

    def _menu(self):
        m = QMenu(self)
        m.setWindowFlags(m.windowFlags() | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
        m.setAttribute(Qt.WA_TranslucentBackground)      # иначе за скруглёнными углами видны квадратные
        return m

    @staticmethod
    def _popup(m, btn, gap):
        """Показать меню над кнопкой и дождаться выбора."""
        m.exec(btn.mapToGlobal(QPoint(0, -m.sizeHint().height() - gap)))
        m.deleteLater()                 # иначе каждое открытое меню живёт до конца игры

    def new_script(self, bot_id=None):
        """Новое окно кода. bot_id: окно отдельного бота, в нём копия main, чтобы бот не остался без дела."""
        if not self.home.has("windows"):
            self.log(tr("Новые окна открывает улучшение «Окна кода» в магазине (M)"), "warn")
            return None
        n = 2
        if bot_id is None:
            while tr("код{n}", n=n) in self.scripts:
                n += 1
            name = tr("код{n}", n=n)
            code = tr(NEW_SCRIPT_CODE, name=name)
        else:
            name = own = tr("бот{n}", n=bot_id)
            while name in self.scripts:
                name = f"{own}_{n}"
                n += 1
            code = self.editor.get()
            for line in D.EVERY_BOT_LINES:
                code = code.replace(line + "\n", "", 1)
            code = tr("# Этот код выполняет только бот {n}.", n=bot_id) + "\n" + code
        cw = self._add_script(name, code)
        if bot_id is not None:
            self.assign_bot(cw, bot_id)
        cw.show()
        self.log(tr("Новое окно кода «{name}»", name=name) if bot_id is None else
                 tr("Новое окно кода «{name}» для бота {n}", name=name, n=bot_id), "info")
        return cw

    # ------------------------------------------------------------ окна отдельных ботов
    def own_scripts(self):
        """{id бота: имя его окна}."""
        return {cw.bot_id: n for n, cw in self.scripts.items() if cw.bot_id is not None}

    def assign_bot(self, cw, bot_id):
        """Отдать окно боту (None — всем). У бота одно окно: прежнее становится общим."""
        if cw.script == MAIN_SCRIPT or cw.bot_id == bot_id:
            return
        old = self.scripts.get(self.own_scripts().get(bot_id))
        if old is not None:
            old.bot_id = None
        cw.bot_id = bot_id
        for w in self.scripts.values():
            w.update_hint()
        if self.runner.running:
            self.log(tr("Чтобы боты взяли новый код, запустите программу ещё раз"), "info")
        self.refresh_codebar()

    def choose_bot(self, cw):
        m, own = self._menu(), self.own_scripts()
        act = m.addAction(icons.icon("check" if cw.bot_id is None else "code", T.MUTED), tr("Все боты"))
        act.triggered.connect(lambda: self.assign_bot(cw, None))
        for i in sorted({*self.debugger.bot_ids(), *([cw.bot_id] if cw.bot_id is not None else [])}):
            text = tr("Бот {n}  (сейчас «{name}»)", n=i, name=own[i]) if i in own and i != cw.bot_id else \
                tr("Бот {n}", n=i)
            act = m.addAction(icons.icon("check" if i == cw.bot_id else "bot", self.bot_color(i)), text)
            act.triggered.connect(lambda _=False, i=i: self.assign_bot(cw, i))
        self._popup(m, cw.btn_bot, 4)

    def show_new_menu(self):
        """«+» на нижней полосе: новое окно для всех или для одного бота."""
        m, own = self._menu(), self.own_scripts()
        if not self.home.has("windows"):
            act = m.addAction(icons.icon("lock", T.MUTED), tr("Новые окна: купите «Окна кода» в магазине"))
            act.triggered.connect(lambda: self.panels["shop"].show())
            self._popup(m, self.codebar.btn_new, 6)
            return
        act = m.addAction(icons.icon("code", T.ACCENT), tr("Новое окно кода"))
        act.setShortcut(QKeySequence("Ctrl+N"))
        act.triggered.connect(lambda: self.new_script())
        m.addSeparator()
        for i in self.debugger.bot_ids():
            if i in own:
                act = m.addAction(icons.icon("bot", self.bot_color(i)),
                                  tr("Бот {n}: открыть «{name}»", n=i, name=own[i]))
                act.triggered.connect(lambda _=False, i=i: self.scripts[own[i]].show())
            else:
                act = m.addAction(icons.icon("bot", self.bot_color(i)), tr("Отдельное окно для бота {n}", n=i))
                act.triggered.connect(lambda _=False, i=i: self.new_script(i))
        self._popup(m, self.codebar.btn_new, 6)

    # ------------------------------------------------------------ цвета роботов
    def bot_color(self, bot_id):
        return bot_color(self.home.bot_color(bot_id))

    def show_bot_colors(self, bot_id):
        """«Цвет» в карточке бота: окно «Роботы» сразу на нём."""
        self.bots_page.select(bot_id)
        self.panels["bots"].show()
        self.bots_page.refresh(self.home)

    # ------------------------------------------------------ помощь мышью
    def _cell_of(self, bot_id):
        with self.world.lock:
            return next(((b.x, b.y) for b in self.world.bots if b.id == bot_id), (0, 0))

    def cheer_bot(self, bot_id):
        """Щёлкнули по боту: он подпрыгивает, а если работает, то заканчивает быстрее."""
        helped = self.world.cheer(bot_id)
        self.sounds.play("done" if helped else "click")
        self.desk.burst("cheer", *self._cell_of(bot_id), bot_id, T.GOLD if helped else "#ff8ab8")

    def treat_bot(self, bot_id):
        ok = self.world.treat(bot_id)
        self.sounds.play("coffee" if ok else "deny")
        if ok:
            self.desk.burst("coffee", *self._cell_of(bot_id), bot_id, T.WARN)
        self.desk.card.refresh()

    def treat_thirsty(self):
        """Щёлкнули по кофемашине: чашка достаётся самому уставшему."""
        bot_id = self.world.thirsty()
        if bot_id is None:
            self.sounds.play("deny")
        else:
            self.treat_bot(bot_id)

    def call_client(self, inbox=0):
        """Щёлкнули по лотку номер inbox: задача общая, а искры летят из него."""
        ok = self.world.call_client()
        self.sounds.play("take" if ok else "deny")
        if ok:
            self.desk.burst("take", *self.world.inboxes[inbox or 0], None, T.ACCENT)

    def pick_find(self):
        find = self.world.find
        amount = self.world.pick_find()
        if amount:
            self.sounds.play("fast")
            self.desk.burst("find", find["x"], find["y"])
            self.log(tr("Вы подобрали монету: +{money}", money=S.money_str(amount)), "buy")

    def show_shop(self):
        self.sounds.play("open")
        self.panels["shop"].show()

    def show_career(self):
        self.sounds.play("open")
        self.panels["career"].show()

    def things_moved(self, what):
        """Игрок переставил предмет. Шаги, записанные в программе числами, теперь ведут не туда: предупредим."""
        self.desk.update_hover()
        self.desk.touch()
        if what != "decor" and not self._told_moved:
            self._told_moved = True
            self.log(tr("Мебель переставлена. Если шаги в программе записаны числами, поправьте их. office.inbox, "
                        "office.outbox, office.coffee и office.desks() всегда знают новые места"), "info")

    # ------------------------------------------------------------ название компании
    def ask_name(self, title, text, value, limit):
        """Спросить строку. None: игрок передумал."""
        d = NameDialog(self, title, text, value, limit)
        return d.edit.text() if d.exec() == QDialog.Accepted else None

    def ask_company(self):
        w = self.home
        name = self.ask_name(tr("Название компании"), tr("Его увидят на вывеске у офиса. Пустое имя вернёт обычное."),
                             w.company, C.COMPANY_MAX)
        if name is None:
            return
        self.log(tr("Компания называется «{name}»", name=w.rename_company(name)), "rank")
        self.sounds.play("save")
        self._dress_trial()
        self.refresh_top()
        self.career.refresh(w)
        self.desk.touch()

    def _dress_trial(self):
        """Испытание идёт в том же офисе: вид и вывеска как дома, на результат они не влияют."""
        if self._home is not None:
            self.world.looks, self.world.company = dict(self.home.looks), self.home.company

    def show_bot_code(self, bot_id):
        """Окно с программой, которую выполняет этот бот."""
        self.scripts[self.own_scripts().get(bot_id, MAIN_SCRIPT)].show()

    def paint_bot(self, bot_id, color):
        self._paint_bots({**self.home.bot_colors, bot_id: color})

    def reset_bot_colors(self):
        self._paint_bots({})

    def _paint_bots(self, colors):
        self.home.paint_bots(colors)
        if self._home is not None:          # в испытании боты того же цвета, что и дома
            self.world.paint_bots(colors)
        self.sounds.play("click")
        self.bots_page.refresh(self.home)
        self.refresh_codebar()
        self.refresh_debug()
        self.desk.touch()

    def tab_clicked(self, name):
        """Вкладка: свёрнутое окно открыть, закрытое другими поднять, активное свернуть."""
        cw = self.scripts[name]
        if cw.opened and self.active_panel is cw:
            cw.hide()
        else:
            cw.show()

    def is_running(self, name):
        return self.runner.running and (name == self.running_script or name in self.running_own.values())

    def refresh_codebar(self):
        self.codebar.refresh([
            (n, None if cw.bot_id is None else (cw.bot_id, self.bot_color(cw.bot_id)), cw.opened,
             cw.opened and self.active_panel is cw, self.is_running(n)) for n, cw in self.scripts.items()])

    def rename_script(self, cw, new):
        if new == cw.script:
            return None
        if not new.isidentifier() or keyword.iskeyword(new):
            return tr("«{new}» не подходит: имя окна должно быть именем Python (буквы, цифры, _).", new=new)
        if new in self.scripts or new in ("bot", "office", MAIN_SCRIPT):
            return tr("Имя «{new}» уже занято.", new=new)
        old_key = cw.name
        self.scripts = {(new if k == cw.script else k): v for k, v in self.scripts.items()}
        if self.running_script == cw.script:
            self.running_script = new
        self.running_own = {i: (new if n == cw.script else n) for i, n in self.running_own.items()}
        cw.script = new
        cw.name = f"code:{new}"
        self.panels = {(cw.name if k == old_key else k): v for k, v in self.panels.items()}
        cw.set_title(new)
        cw.update_hint()
        return None

    def delete_script(self, cw):
        if cw.script == MAIN_SCRIPT:
            return
        text = tr("Удалить окно кода «{name}» вместе с кодом?", name=cw.script)
        if not self.ask(tr("Удалить окно"), text, tr("Удалить"), danger=True):
            return
        if self.is_running(cw.script):
            self.stop_code()
        del self.scripts[cw.script]
        del self.panels[cw.name]
        if self.active_code is cw:
            self.active_code = None
        if self.active_panel is cw:
            self.active_panel = None
        cw.destroy_panel()
        self.scripts[MAIN_SCRIPT].update_hint()
        self.setFocus()
        self.panels_changed()

    def restore_example(self):
        if self.ask(tr("Пример кода"), tr("Заменить код окна «main» стартовым примером?"), tr("Заменить")):
            self.editor.set(start_code(self.home))

    # ------------------------------------------------------------ магазин
    def buy(self, key):
        ok, msg, new_bot = self.home.buy(key)
        self.log(msg, "buy" if ok else "warn")
        self.sounds.play("buy" if ok else "deny")
        if ok and key.startswith("desk_"):
            self.sounds.play("desk")
        if new_bot is not None and self._home is None:      # в испытании свои боты
            self.runner.bot_added(new_bot)
        self.refresh_shop()
        self.refresh_menu()
        if ok and C.UPGRADE_BY_KEY[key].get("code"):    # новое в коде: сразу показать, как этим пользоваться
            self.scripts[MAIN_SCRIPT].update_hint()
            self.panels["help"].show()
            self.select_help(D.lesson(key))
        if ok:
            self.toast.push(key, UPGRADE_ICONS.get(key, "gear"), T.ACCENT_HOVER, *news.bought(self.home, key))

    def buy_look(self, key):
        """Карточка «Кастомизации»: купить вид, а купленный просто поставить."""
        new = not self.home.has_look(key)
        ok, msg = self.home.buy_look(key)
        self.log(msg, "warn" if not ok else "buy" if new else "info")
        self.sounds.play("deny" if not ok else "buy" if new else "click")
        self._dress_trial()
        self.refresh_shop()
        self.desk.update()                  # фон вокруг острова меняется целиком

    def buy_decor(self, key):
        """Купить предмет и сразу взять его в руку: игрок выберет место."""
        ok, msg, i = self.home.buy_decor(key)
        self.log(msg, "buy" if ok else "warn")
        self.sounds.play("buy" if ok else "deny")
        self.refresh_shop()
        if ok and self.trial is None:       # из испытания предмет не виден: он ждёт дома
            self._arrange_from_shop(i)

    def place_decor(self, key):
        """Взять такой предмет со склада."""
        i = next((i for i, d in enumerate(self.home.decor) if d["key"] == key and d["x"] is None), None)
        if i is not None:
            self._arrange_from_shop(i)

    def _arrange_from_shop(self, i):
        if self.desk.start_arranging(("decor", i)):
            self.panels["shop"].hide()      # окно закрывает пол
            self.setFocus()

    def tell_rank(self):
        """Ранг вырос: уведомление вместо надписи в офисе. О победе офис сообщает сам."""
        w = self.home
        if w.rank_index == self._rank_told:
            return
        self._rank_told = w.rank_index
        self.sounds.play("rank" if w.rank_index < len(C.RANKS) - 1 else "victory")
        if w.rank_index < len(C.RANKS) - 1:
            with w.lock:
                w.banner = None
        self.toast.push("rank", "trophy", T.GOLD, *news.ranked(w))

    def refresh_shop(self):
        w = self.home
        self.lbl_shop_money.setText(S.money_str(w.money))
        self.panels["shop"].tabs.refresh()

    # ------------------------------------------------------------ справка
    def _help_on_show(self):
        fresh = D.newly_unlocked(self.home, self.help_seen)
        sid = fresh[0] if fresh else (self.help_selected or D.SECTIONS[0]["id"])
        self.select_help(sid)

    def select_help(self, sid):
        sec = next((s for s in D.help_sections(self.home, self.help_seen) if s["id"] == sid), None)
        if sec is None:
            return
        self.help_selected = sid
        if not sec["locked"]:
            self.help_seen.add(sid)
        self.help.render(sec)
        self.refresh_help()
        self.refresh_menu()

    def refresh_help(self):
        self.help.refresh(D.help_sections(self.home, self.help_seen), self.help_selected)

    # ------------------------------------------------------------ обновления
    def can_buy_something(self):
        w = self.home
        with w.lock:
            return any(techtree.node_state(w, u["key"])["state"] == "affordable" for u in C.UPGRADES)

    def refresh_menu(self):
        if "help" not in self.panels:
            return
        dots = {}
        for name in PANELS:
            is_open = self.panels[name].visible
            dot = None
            if name == "shop" and self.can_buy_something():
                dot = T.GOOD
            if name == "quests":
                done = len(self.home.quests.done)
                if is_open or self._quests_seen is None:
                    self._quests_seen = done
                elif done > self._quests_seen:
                    dot = T.ACCENT
            if name == "help" and D.newly_unlocked(self.home, self.help_seen):
                dot = T.ACCENT
            dots[name] = dot
        self.topbar.dots = dots
        first = next((c for c in dots.values() if c), None)
        self.topbar.btn_windows.set_dot(first)
        self.launcher.refresh()

    def _show_trial(self):
        """Плашка над офисом во время испытания: результат, часы и следующая медаль."""
        w, t = self.world, self.world.trial
        with w.lock:
            score, left, n_in, frac = w.score, w.seconds_left, len(w.inbox), w.tick / w.limit
        got = trials.medal(t, score)
        self.desk.stats.set_values(
            trial=True, money=S.money_str(score) if t["score"] == "earned" else str(score),
            income=f"{left // 60}:{left % 60:02d}", inbox=f"{n_in} / {w.inbox_capacity}",
            inbox_warn=n_in >= w.inbox_capacity, rank=t["title"], bonus=trials.MEDALS[got - 1] if got else "",
            next=tr("{medal}: от {score}", medal=trials.MEDALS[got], score=trials.show(t, t["medals"][got]))
            if got < len(trials.MEDALS) else "", frac=frac)

    def _show_office(self):
        w = self.world
        with w.lock:
            n_in = len(w.inbox)
            ri = w.rank_index
            bonus = int(round((w.income_mult - 1) * 100))
            total = w.total_earned
            money = w.money
            income = w.income_per_minute()
        if ri + 1 < len(C.RANKS):
            lo, (hi, nxt) = C.RANKS[ri][0], C.RANKS[ri + 1]
            frac = max(0.0, min(1.0, (total - lo) / (hi - lo)))
            nxt_text = tr("до «{name}»: {money}", name=nxt, money=S.money_str(hi))
        else:
            frac, nxt_text = 1.0, tr("Вершина карьеры")
        self.desk.stats.set_values(
            trial=False, money=S.money_str(money), income=S.money_str(income),
            inbox=f"{n_in} / {w.inbox_capacity}", inbox_warn=n_in >= w.inbox_capacity,
            rank=C.RANKS[ri][1], bonus=tr("+{bonus}% к доходу", bonus=bonus) if bonus else "", next=nxt_text, frac=frac)

    def refresh_top(self):
        if self._home is None:
            self._show_office()
        else:
            self._show_trial()
        running = self.runner.running
        tb = self.topbar
        if tb.lbl_company.text() != self.home.company_name:
            tb.lbl_company.setText(self.home.company_name)
        self.desk.zoombar.b_arrange.setEnabled(self._home is None)
        if self.debugger.paused:
            tb.state.set(tr("Пауза  ·  F6 продолжить") if running else tr("Пауза при запуске"), "paused")
        elif running:
            name = self.running_script or ""
            if len(name) > 14:
                name = name[:13] + "…"
            if self.running_own:
                name += f" +{len(self.running_own)}"
            tb.state.set(tr("Работает: {name}", name=name), "on")
        else:
            tb.state.set(tr("Программа остановлена"), "idle")
        if running:
            tb.btn_run.setText(tr("Остановить"))
            tb.btn_run.set_icon_name("stop")
            tb.btn_run.set_kind("stop")
        else:
            tb.btn_run.setText(tr("Запустить"))
            tb.btn_run.set_icon_name("play")
            tb.btn_run.set_kind("primary")
        for name, cw in self.scripts.items():
            cw.set_running(self.is_running(name))
        self.refresh_codebar()

    def refresh_all(self):
        self.refresh_top()
        self.refresh_shop()
        self.career.refresh(self.home)
        self._refresh_quests()
        self._refresh_trials()
        self.refresh_help()
        self.refresh_menu()

    def _refresh_quests(self):
        done = self.quests_page.refresh(self.home)
        if self.panels["quests"].visible:
            self._quests_seen = done

    def _refresh_trials(self):
        self.trials_page.refresh(self.home, self.trial["id"] if self.trial else None)

    # ------------------------------------------------------------ управление
    def toggle_run(self):
        if self.runner.running:
            self.stop_code()
        else:
            self.run_code()

    def run_code(self, cw=None):
        if cw is None or cw.script not in self.scripts:
            cw = self.active_code if self.active_code and self.active_code.script in self.scripts \
                else self.scripts[MAIN_SCRIPT]
        for other in self.scripts.values():
            other.editor.clear_error()
        modules = {n: c.editor.get() for n, c in self.scripts.items()}
        if cw.bot_id is not None:           # окно одного бота: остальные выполняют общий код
            cw = self.scripts.get(self.running_script)
            if cw is None or cw.bot_id is not None:
                cw = self.scripts[MAIN_SCRIPT]
        self.running_script = cw.script
        if self._home is not None:          # каждый запуск испытания: новая попытка с чистого офиса
            paused = self.runner.paused     # «Пауза при запуске» остаётся в силе
            self._use_world(trials.TrialWorld(self.trial, log=self.log))
            self._dress_trial()
            if paused:
                self.runner.pause()
        bots = self.debugger.bot_ids()
        own = self.own_scripts()
        self.running_own = {i: n for i, n in own.items() if i in bots}
        if self.runner.start(cw.editor.get(), modules, name=cw.script, own=own):
            if self._home is not None:
                self.world.begin()
            self.sounds.play("start")
        self.refresh_top()

    def stop_code(self):
        if self.runner.running:
            self.sounds.play("stop")
        self.runner.stop()
        if self._home is not None and self.world.running:
            self.world.abort()
            self.log(tr("Попытка отменена. «Запустить» начнёт испытание заново"), "info")
        self.refresh_top()

    def refresh_debug(self):
        st = self.debugger.poll()
        self.debugger.apply(st, {name: cw.editor for name, cw in self.scripts.items()})
        self.debug_bar.refresh(st)
        if getattr(self, "_paused_shown", None) != st.paused:
            self._paused_shown = st.paused
            self.refresh_top()

    # ------------------------------------------------------------ игровой цикл
    def tick_world(self):
        """Прокрутить мир на накопленное время. Возвращает долю пути до следующего тика."""
        now = time.perf_counter()
        self.acc += min(250.0, (now - self.last_time) * 1000)
        self.last_time = now
        frozen = False
        while self.acc >= C.TICK_MS:
            if self.debugger.world_should_tick():
                self.world.step()
            else:
                frozen = True
            self.acc -= C.TICK_MS
        if frozen or not self.debugger.world_should_tick():
            return 1.0
        return min(1.0, self.acc / C.TICK_MS)

    def loop(self):
        if self._closing:
            return
        self._loop_t = now = time.perf_counter()
        self.desk.frac = self.tick_world()
        self._check_trial()
        self.tell_rank()
        self._play_events()
        self._drawing = False
        self.drain_log()
        self._do_chores(now)
        self._show_changes()
        self._drawing = self.desk.request_frame()
        # следующий круг начнётся, когда этот кадр окажется на экране, см. _presented
        self.timer.start(LOST_MS if self._drawing else max(HIDDEN_MS, round(self._period * 1000)))

    def _show_changes(self):
        """Показать то, что поменялось в окнах, до кадра офиса. Если отдать Qt и то и другое сразу, он
        перерисует целиком все окна над 3D-сценой, даже когда в сводке сменилась одна цифра."""
        if self.desk.scene is None:
            return
        frames = self._fps_count
        QCoreApplication.sendPostedEvents(None, QEvent.LayoutRequest)       # перестановки тоже войдут сюда
        QCoreApplication.sendPostedEvents(self, QEvent.UpdateRequest)
        self._fps_count = frames        # это был не кадр офиса

    def _play_events(self):
        events = self.world.events
        while events:
            self.sounds.play(events.popleft())
        brewing = [c for c in (b.cmd for b in self.world.bots) if c is not None and c.name == "drink" and
                   c.result is None]
        if any(c not in self._brewing for c in brewing):
            self.sounds.play("brew")
        self._brewing = brewing

    def _do_chores(self, now):
        """Редкие обновления по часам, а не по кадрам, и по одному за кадр: чтобы не было рывков."""
        late = max(self._chores, key=lambda c: (now - c[0]) / c[1])
        if now >= late[0]:
            late[0] = now + late[1]
            late[2]()

    def _refresh_open(self):
        if self.panels["shop"].visible:
            self.refresh_shop()
        if self.panels["career"].visible:
            self.career.refresh(self.home)
        if self.panels["quests"].visible:
            self._refresh_quests()
        if self.panels["trials"].visible:
            self._refresh_trials()
        if self.panels["bots"].visible:
            self.bots_page.refresh(self.home)
        if self.panels["help"].visible:
            self.refresh_help()

    def _presented(self):
        """Кадр показан: назначаем следующий."""
        self._fps_count += 1
        if self._drawing and self.timer.isActive():     # в меню и при выходе цикл стоит
            self._drawing = False
            now = time.perf_counter()
            ms = self._wait_ms(now)
            self.timer.start(ms)
            self._next_at = now + ms / 1000

    def _wait_ms(self, now):
        """Через сколько начинать новый кадр. Чем дольше рисуется кадр, тем длиннее передышка: и на слабой
        видеокарте программы ботов идут, а окно отвечает мыши."""
        rest = max(REST_MS, (now - self._loop_t) * 1000 * REST_SHARE)
        self._due = max(self._due + self._period, now)      # опоздали — догонять не будем
        return round(max(rest, (self._due - now) * 1000))

    def _count_fps(self):
        now = time.perf_counter()
        self.fps = self._fps_count / max(1e-6, now - self._fps_t)
        self._fps_count, self._fps_t = 0, now
        if self.settings["show_fps"]:
            self.codebar.show_fps(self.fps)


# ------------------------------------------------------------------ запуск
def app_icon():
    pm = QPixmap(64, 64)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(S.qc(T.ACCENT))
    p.drawRoundedRect(QRectF(2, 2, 60, 60), 16, 16)
    icons.draw(p, "bot", QRectF(10, 10, 44, 44), T.ON_ACCENT, stroke=1.6)
    p.end()
    return QIcon(pm)


def show_popups_in_fullscreen(win):
    """Windows не показывает меню и вопросы поверх полноэкранного окна, которое рисует видеокарта.
    Незаметная рамка в один пиксель это отключает; Qt читает этот признак, когда создаёт окно."""
    if sys.platform != "win32":
        return
    win.winId()
    h = win.windowHandle()
    h.destroy()
    h.setProperty("_q_has_border_in_fullscreen", True)
    h.create()


def setup_qapp(argv=None):
    if QApplication.instance() is None:
        from PySide6.QtGui import QGuiApplication
        QGuiApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
        glview.prepare()
    qapp = QApplication.instance() or QApplication(argv if argv is not None else sys.argv)
    qapp.setStyle("Fusion")
    qapp.setFont(S.font(10))
    pal = QPalette()
    for role, col in ((QPalette.Window, T.CANVAS), (QPalette.WindowText, T.TEXT), (QPalette.Base, T.SURFACE_2),
                      (QPalette.AlternateBase, T.SURFACE), (QPalette.Text, T.TEXT), (QPalette.Button, T.SURFACE_2),
                      (QPalette.ButtonText, T.TEXT), (QPalette.Highlight, T.ACCENT_SOFT),
                      (QPalette.HighlightedText, T.TEXT), (QPalette.ToolTipBase, T.HEADER),
                      (QPalette.ToolTipText, T.TEXT), (QPalette.PlaceholderText, T.FAINT),
                      (QPalette.Link, T.ACCENT)):
        pal.setColor(role, QColor(col))
    qapp.setPalette(pal)
    qapp.setStyleSheet(S.stylesheet())
    S.shadows()
    return qapp


def open_app():
    """Главное окно. Сохранение занято — предлагаем повторить: новая игра затёрла бы его. None — выход."""
    while True:
        try:
            return App(menu=True, intro=True)
        except savefile.Unreadable as e:
            text = tr("Файл сохранения сейчас не открывается: {e}", e=e) + "\n\n" + \
                tr("Возможно, его держит другая программа. Ваша игра цела: закройте эту программу и повторите.")
            if ConfirmDialog(None, tr("Сохранение занято"), text, tr("Повторить"), False,
                             tr("Выход")).exec() != QDialog.Accepted:
                return None


def run(argv=None):
    i18n.default = i18n.pick(i18n.system_locale())      # язык, пока игрок не выбрал его сам
    settings = Settings(default_settings_path(SAVE_PATH))
    scale = settings["ui_scale"]
    if scale != 100 and QApplication.instance() is None:
        os.environ["QT_SCALE_FACTOR"] = f"{scale / 100:g}"     # масштаб интерфейса — до создания Qt
    qapp = setup_qapp(argv)
    win = open_app()
    if win is None:
        return 1
    win.sounds.open()
    win.music.open()
    updates.check_later(win.menu.update_found.emit)
    show_popups_in_fullscreen(win)
    if win.settings["fullscreen"]:
        win.showFullScreen()
    else:
        win.showMaximized()
    return qapp.exec()
