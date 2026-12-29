"""Интерфейс игры: офис на всё главное окно, поверх него плавающие окна (сколько угодно
окон кода, Вывод, Магазин, Задания, Карьера, Справка). Окна двигаются за заголовок,
растягиваются за правый нижний угол и закрываются крестиком. Офис можно двигать мышью
(правая или средняя кнопка, или левая по полу) и приближать колёсиком.

Оформление: светлый «чистый офис», все цвета и шрифты берутся из theme.py."""

import json
import keyword
import math
import os
import queue
import re
import sys
import time
import tkinter as tk
from tkinter import font as tkfont
from tkinter import messagebox, ttk

from PIL import Image, ImageChops, ImageDraw, ImageTk

from . import config as C
from . import docs as D
from . import quests as Q
from . import render as R
from . import savefile
from . import techtree
from . import theme as T
from . import i18n
from .i18n import money as money_str, tr
from .debugbar import DebugBar
from .debugger import Debugger
from .docs import start_code
from .editor import CodeEditor, mono_family
from .engine import World
from .qt.settings import Settings, default_path      # без Qt: только чтение файла
from .render import Renderer
from .scripting import ScriptRunner
from .techtree_tk import TechTree

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAVE_PATH = os.path.join(ROOT_DIR, "save.json")

# Локальные оттенки, которых нет в theme.py (нужны только интерфейсу):
ACCENT_PRESS = "#3a45b0"   # акцентная кнопка в нажатом состоянии, темнее ACCENT_HOVER
RANK_TEXT = "#946200"      # «золотой» текст ранга в логе: T.GOLD на белом не читается

LOG_COLORS = {"info": T.MUTED, "warn": T.WARN, "error": T.BAD, "print": T.TEXT,
              "rank": RANK_TEXT, "buy": T.ACCENT, "quest": T.ACCENT}
CONSOLE_MAX, CONSOLE_KEEP = 600, 500        # в «Выводе» больше стольких строк — оставляем последние

# окно: (подпись, клавиша, виртуальный код клавиши Windows, символы в EN/RU раскладке)
PANELS = i18n.data({
    "code":   ("Код",     "C", 67, "cс"),
    "output": ("Вывод",   "O", 79, "oщ"),
    "shop":   ("Магазин", "M", 77, "mь"),
    "quests": ("Задания", "Q", 81, "qй"),
    "career": ("Карьера", "K", 75, "kл"),
    "help":   ("Справка", "H", 72, "hр"),
})
FIT_KEY = (70, "fа")       # F: вписать офис в окно (а ещё Home)

MAIN_SCRIPT = "main"     # главное окно кода; остальные подключаются из него через import
NEW_SCRIPT_CODE = '''# Окно «{name}». Кнопка ▶ в заголовке запускает этот код на всех ботах.
# А ещё его можно подключить из другого окна:
#     import {name}
#     {name}.привет()

def привет():
    bot.say("Привет из окна {name}!")
'''

GAP = T.SP4              # отступ окон от краёв и друг от друга
# Картинка офиса (render.py) сама рисует «комнату»-карточку с полями цвета T.CANVAS.
# Здесь её края внутри картинки: по ним камера «вписывает» офис в окно.
ROOM_L, ROOM_T, ROOM_RX, ROOM_B = 24, 3, 753, 541
TOPBAR_H = 56

# Камера над офисом: масштаб и точка картинки офиса, которая стоит в центре окна.
ZOOM_MIN, ZOOM_MAX = 0.6, 3.0
ZOOM_STEP = 1.15         # один щелчок колёсика
FIT_TOP = 92             # при «Вписать» сверху остаётся место под полоску со сводкой
DRAG_SLOP = 4            # на сколько пикселей сдвинуть мышь, чтобы щелчок стал перетаскиванием

# Полоска со сводкой сверху по центру: колонки с фиксированной шириной, чтобы цифры не прыгали.
STATS_H = 60
STATS_COLS = (("money", 20, 130), ("income", 182, 92), ("inbox", 286, 80), ("rank", 398, 232))
STATS_W = 650
HOVER_W, HOVER_H = 470, 30
ZOOMBAR_W, ZOOMBAR_H = 214, 36

# Окна по умолчанию: код слева, «Вывод» под ним, остальные справа.
CODE_W = 560
OUTPUT_H = 200

DEFAULT_SIZE = (1360, 860)
FRAME_MS = 33            # кадр раз в 33 мс: около 30 кадров в секунду
TILE = 240               # офис на экране собран из плиток TILE x TILE: перерисовываются только изменившиеся
WINDOW_ALPHA = 0.96      # непрозрачность окон; активное окно полностью плотное

# На Windows окна это отдельные полупрозрачные окна без рамки поверх главного.
# В других системах прозрачность без композитора не работает, там окна встроены в главное.
FLOATING = sys.platform == "win32"


def _own_window(child, owner):
    """Windows: закрепить окно без рамки за главным. Тогда оно всегда над главным окном,
    сворачивается вместе с ним и уходит под другие программы. Tk 9 сам этого не делает."""
    try:
        import ctypes
        from ctypes import wintypes
        u = ctypes.windll.user32
        u.GetParent.restype = wintypes.HWND
        u.GetParent.argtypes = [wintypes.HWND]
        u.SetWindowLongPtrW.restype = ctypes.c_ssize_t
        u.SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
        h_child, h_owner = u.GetParent(child.winfo_id()), u.GetParent(owner.winfo_id())
        if not h_child or not h_owner:
            return False
        u.SetWindowLongPtrW(h_child, -8, h_owner)     # GWLP_HWNDPARENT: владелец окна
        return True
    except (AttributeError, OSError):
        return False


# ------------------------------------------------------------------ рисование
def text_width(widget, font, text):
    return tkfont.Font(root=widget, font=font).measure(text)


def rounded_image(widget, w, h, r, fill=None, outline=None):
    """Скруглённый прямоугольник со сглаживанием (Tk сам рисует углы лесенкой).
    Картинки кешируются на корневом окне: у каждого Tk свои."""
    if fill is None and outline is None:
        return None
    root = widget._root()
    cache = root.__dict__.setdefault("_round_cache", {})
    key = (w, h, r, fill, outline)
    if key not in cache:
        s = 4 if w * h < 120_000 else 2
        img = Image.new("RGBA", (w * s, h * s), (0, 0, 0, 0))
        ImageDraw.Draw(img).rounded_rectangle(
            [0, 0, w * s - 1, h * s - 1], radius=r * s, fill=fill,
            outline=outline, width=s if outline else 0)
        cache[key] = ImageTk.PhotoImage(img.resize((w, h), Image.LANCZOS), master=root)
    return cache[key]


# вид кнопки: (обычная, под мышью, нажатая), каждая (заливка, рамка, текст)
PILL_KINDS = {
    "primary":   ((T.ACCENT, None, T.ON_ACCENT), (T.ACCENT_HOVER, None, T.ON_ACCENT),
                  (ACCENT_PRESS, None, T.ON_ACCENT)),
    "secondary": ((T.SURFACE, T.BORDER_STRONG, T.TEXT), (T.SURFACE_ALT, T.BORDER_STRONG, T.TEXT),
                  (T.SURFACE_SUNK, T.BORDER_STRONG, T.TEXT)),
    "ghost":     ((None, None, T.MUTED), (T.SURFACE_SUNK, None, T.TEXT), (T.BORDER, None, T.TEXT)),
    "close":     ((None, None, T.MUTED), (T.BAD_SOFT, None, T.BAD), (T.BAD_SOFT, T.BAD_SOFT, T.BAD)),
    "stop":      ((None, None, T.BAD), (T.BAD_SOFT, None, T.BAD), (T.BAD_SOFT, T.BAD_SOFT, T.BAD)),
    "danger":    ((T.SURFACE, T.BORDER_STRONG, T.BAD), (T.BAD_SOFT, T.BAD_SOFT, T.BAD),
                  (T.BAD_SOFT, T.BAD, T.BAD)),
    "off":       ((T.SURFACE_SUNK, None, T.MUTED), (T.SURFACE_SUNK, T.BORDER_STRONG, T.MUTED),
                  (T.BORDER, T.BORDER_STRONG, T.MUTED)),
    "flat":      ((None, None, T.MUTED),) * 3,
    "on":        ((T.GOOD_SOFT, None, T.GOOD),) * 3,
    "paused":    ((T.WARN_SOFT, None, T.WARN),) * 3,
    "idle":      ((T.SURFACE_SUNK, None, T.MUTED),) * 3,
}


class Pill(tk.Canvas):
    """Кнопка со скруглёнными углами, состояниями «под мышью» и «нажата».
    Ширина фиксируется параметром width, чтобы смена текста не двигала соседей."""

    def __init__(self, parent, text="", command=None, kind="secondary", width=None, height=30,
                 font=None, padx=14, radius=T.RADIUS_S, enabled=True):
        super().__init__(parent, height=height, bg=parent.cget("bg"), highlightthickness=0,
                         borderwidth=0)
        self.font = font or T.FONT_SEMI
        self.fixed_w, self.h, self.padx = width, height, padx
        self.radius = min(radius, height // 2)
        self.command = command
        self.text, self.kind, self.enabled = text, kind, enabled
        self._hover = self._press = False
        self._drawn = None
        self._img = self.create_image(0, 0, anchor="nw")
        self._txt = self.create_text(0, height // 2, text=text, font=self.font)
        self.bind("<Enter>", lambda e: self._state(hover=True))
        self.bind("<Leave>", lambda e: self._state(hover=False, press=False))
        self.bind("<ButtonPress-1>", lambda e: self._state(press=True))
        self.bind("<ButtonRelease-1>", self._release)
        self._redraw()

    def set(self, text=None, kind=None, enabled=None):
        if text is not None:
            self.text = text
        if kind is not None:
            self.kind = kind
        if enabled is not None:
            self.enabled = enabled
        self._redraw()

    def _state(self, hover=None, press=None):
        if hover is not None:
            self._hover = hover
        if press is not None:
            self._press = press
        self._redraw()

    def _release(self, e):
        fire = self._press and 0 <= e.x < self.winfo_width() and 0 <= e.y < self.winfo_height()
        self._state(press=False)
        if fire and self.enabled and self.command:
            self.command()

    def _redraw(self):
        live = self.enabled and self.command is not None
        idx = (2 if self._press else 1 if self._hover else 0) if live else 0
        fill, outline, fg = PILL_KINDS[self.kind][idx]
        w = self.fixed_w or text_width(self, self.font, self.text) + 2 * self.padx
        key = (w, fill, outline, fg, self.text, live)
        if key == self._drawn:
            return
        self._drawn = key
        self.configure(width=w, cursor="hand2" if live else "")
        self.itemconfigure(self._img, image=rounded_image(self, w, self.h, self.radius, fill, outline) or "")
        self.itemconfigure(self._txt, text=self.text, fill=fg)
        self.coords(self._txt, w / 2, self.h / 2)


class NavTab(tk.Canvas):
    """Вкладка верхней панели: название, подсказка-клавиша и точка-уведомление."""

    H = 34

    def __init__(self, parent, title, key, command):
        super().__init__(parent, height=self.H, bg=parent.cget("bg"), highlightthickness=0, borderwidth=0)
        self.title, self.command = title, command
        tw = text_width(self, T.FONT_SEMI, title)
        kw = text_width(self, T.FONT_SMALL, key)
        self.w = 12 + tw + 7 + kw + 18
        self.configure(width=self.w, cursor="hand2")
        mid = self.H // 2
        self._img = self.create_image(0, 0, anchor="nw")
        self._title = self.create_text(12, mid, anchor="w", text=title, font=T.FONT_SEMI)
        self._key = self.create_text(12 + tw + 7, mid + 1, anchor="w", text=key, font=T.FONT_SMALL)
        self._dot = self.create_oval(self.w - 10, mid - 3, self.w - 4, mid + 3, outline="", state="hidden")
        self._open = False
        self._dot_color = None
        self._hover = self._press = False
        self._text = title
        self._drawn = None
        self.bind("<Enter>", lambda e: self._st(hover=True))
        self.bind("<Leave>", lambda e: self._st(hover=False, press=False))
        self.bind("<ButtonPress-1>", lambda e: self._st(press=True))
        self.bind("<ButtonRelease-1>", self._release)
        self._redraw()

    def cget(self, key):
        """Текст вкладки как у Label: с « •», когда есть уведомление (на это смотрят тесты)."""
        return self._text if key == "text" else super().cget(key)

    def set_state(self, is_open, dot_color=None):
        self._open, self._dot_color = is_open, dot_color
        self._text = self.title + ("  •" if dot_color else "")
        self._redraw()

    def _st(self, hover=None, press=None):
        if hover is not None:
            self._hover = hover
        if press is not None:
            self._press = press
        self._redraw()

    def _release(self, e):
        fire = self._press and 0 <= e.x < self.w and 0 <= e.y < self.H
        self._st(press=False)
        if fire:
            self.command()

    def _redraw(self):
        if self._press:
            fill = T.SURFACE_SUNK
        elif self._open:
            fill = T.ACCENT_SOFT
        elif self._hover:
            fill = T.SURFACE_ALT
        else:
            fill = None
        key = (fill, self._open, self._dot_color)
        if key == self._drawn:
            return
        self._drawn = key
        self.itemconfigure(self._img, image=rounded_image(self, self.w, self.H, T.RADIUS_S, fill) or "")
        self.itemconfigure(self._title, fill=T.ACCENT if self._open else T.TEXT)
        self.itemconfigure(self._key, fill=T.ACCENT if self._open else T.MUTED)
        if self._dot_color:
            self.itemconfigure(self._dot, fill=self._dot_color, state="normal")
        else:
            self.itemconfigure(self._dot, state="hidden")


def autowrap(label, pad=0):
    """Перенос строк по ширине, которую подпись получила на самом деле."""
    label.bind("<Configure>", lambda e: label.configure(wraplength=max(80, e.width - pad)), add="+")
    return label


def keycap(parent, key):
    """Подсказка клавиши рядом с заголовком окна."""
    return tk.Label(parent, text=key, font=T.FONT_SMALL, fg=T.MUTED, bg=T.SURFACE_SUNK, padx=5, pady=0)


# ------------------------------------------------------------------ окна
class Panel:
    """Плавающее окно: заголовок для перетаскивания, крестик, уголок для изменения размера."""

    MIN_W, MIN_H = 300, 160
    BAR_H = 42

    def __init__(self, app, name, title, width, height, key=None):
        self.app = app
        self.name = name
        self.key = key
        self.on_show = None          # что сделать при каждом открытии окна (справка: отметить раздел)
        self.x = self.y = 0
        self.w, self.h = width, height
        self.placed = False
        self._shown = False
        self._owned = False
        self._drag = None
        self.active = False

        if FLOATING:
            self.top = tk.Toplevel(app.root, bg=T.BORDER_STRONG, padx=1, pady=1)
            self.top.withdraw()
            self.top.overrideredirect(True)
            self.top.bind("<Key>", app._on_key)
            self.top.bind("<Escape>", app._on_escape)
        else:
            self.top = tk.Frame(app.desk, bg=T.BORDER_STRONG, padx=1, pady=1)
        self.frame = self.top

        self.bar = tk.Frame(self.top, bg=T.SURFACE, height=self.BAR_H)
        self.bar.pack(fill="x")
        self.bar.pack_propagate(False)
        self.strip = tk.Frame(self.bar, bg=T.SURFACE, width=3)     # акцентная полоска активного окна
        self.strip.pack(side="left", fill="y")
        self.lbl_title = tk.Label(self.bar, text="", font=T.FONT_SEMI, fg=T.TEXT, bg=T.SURFACE, padx=0)
        self.lbl_title.pack(side="left", padx=(T.SP3 - 3, T.SP2))
        self.set_title(title)
        self.bar_widgets = [self.bar, self.lbl_title]
        if key:
            cap = keycap(self.bar, key)
            cap.pack(side="left", padx=(0, T.SP2))
            self.bar_widgets.append(cap)
        close = self.bar_button("×", self.hide, kind="close", width=30, font=(T.FAMILY, 14))
        close.pack(side="right", padx=(2, T.SP2))
        for wdg in self.bar_widgets:
            wdg.bind("<ButtonPress-1>", self._drag_start)
            wdg.bind("<B1-Motion>", self._drag_move)
            wdg.bind("<ButtonRelease-1>", lambda e: setattr(self, "_drag", None))
        tk.Frame(self.top, bg=T.BORDER, height=1).pack(fill="x")

        self.body = tk.Frame(self.top, bg=T.SURFACE)
        self.body.pack(fill="both", expand=True)
        self.win = self.body          # сюда строится содержимое окна

        grip = tk.Canvas(self.top, width=14, height=14, bg=T.SURFACE, highlightthickness=0,
                         borderwidth=0, cursor="size_nw_se")
        for d in (4, 8, 12):
            grip.create_line(13, 13 - d, 13 - d, 13, fill=T.BORDER_STRONG)
        grip.place(relx=1.0, rely=1.0, anchor="se")
        grip.bind("<ButtonPress-1>", self._resize_start)
        grip.bind("<B1-Motion>", self._resize_move)
        grip.bind("<ButtonRelease-1>", lambda e: setattr(self, "_drag", None))
        self.grip = grip

    def set_title(self, title):
        self.title = title
        self.lbl_title.configure(text=title)

    def bar_button(self, text, cmd, kind="ghost", width=None, font=None):
        """Кнопка в заголовке окна."""
        return Pill(self.bar, text, cmd, kind=kind, width=width, height=28,
                    font=font or T.FONT, padx=10)

    # ------------------------------------------------------------ показ
    @property
    def visible(self):
        return self._shown

    def show(self, focus=True):
        if not self.placed:
            self.x, self.y, self.w, self.h = self.app.default_rect(self, self.w, self.h)
            self.placed = True
        self._shown = True
        if FLOATING:
            self.top.deiconify()
            if not self._owned:
                self.top.update_idletasks()
                self._owned = _own_window(self.top, self.app.root)
        self._apply()
        self.raise_()
        if focus:
            self.focus()
        if self.on_show:
            self.on_show()
        self.app.refresh_menu()

    def focus(self):
        (self.top if FLOATING else self.app.root).focus_set()

    def hide(self):
        self._shown = False
        if FLOATING:
            self.top.withdraw()
        else:
            self.top.place_forget()
        self.app.root.focus_set()
        self.app.refresh_menu()

    def toggle(self):
        if self.visible:
            self.hide()
        else:
            self.show()

    def raise_(self):
        self.top.lift()
        if not FLOATING:
            self.grip.lift()
        self.app.set_active(self)

    def set_active(self, active):
        self.active = active
        self.strip.configure(bg=T.ACCENT if active else T.SURFACE)
        self.lbl_title.configure(fg=T.TEXT if active else T.MUTED)
        self.apply_alpha()

    def apply_alpha(self):
        if FLOATING:
            self.top.attributes("-alpha", 1.0 if self.active else self.app.alpha)

    def destroy(self):
        self._shown = False
        self.top.destroy()

    def _apply(self):
        if not self._shown:
            return       # скрытое окно не трогаем: при запуске размер стола ещё не настоящий
        self.clamp()
        if FLOATING:
            ox, oy = self.app.desk_origin()
            self.top.geometry(f"{self.w}x{self.h}+{ox + self.x}+{oy + self.y}")
        else:
            self.top.place(x=self.x, y=self.y, width=self.w, height=self.h)

    def clamp(self):
        ww, wh = self.app.workspace_size()
        self.w = max(self.MIN_W, min(self.w, ww))
        self.h = max(self.MIN_H, min(self.h, wh))
        self.x = max(0, min(self.x, ww - 80))
        self.y = max(0, min(self.y, wh - 30))

    # --------------------------------------------- перетаскивание и размер
    def _drag_start(self, e):
        self.raise_()
        self._drag = (e.x_root, e.y_root, self.x, self.y, self.w, self.h)

    def _drag_move(self, e):
        if not self._drag:
            return
        x0, y0, px, py, _, _ = self._drag
        self.x, self.y = px + e.x_root - x0, py + e.y_root - y0
        self._apply()

    def _resize_start(self, e):
        self._drag_start(e)

    def _resize_move(self, e):
        if not self._drag:
            return
        x0, y0, _, _, pw, ph = self._drag
        self.w, self.h = pw + e.x_root - x0, ph + e.y_root - y0
        self._apply()

    # ---------------------------------------------------------- сохранение
    def layout(self):
        return [self.x, self.y, self.w, self.h, self._shown] if self.placed else None

    def restore(self, data):
        try:
            x, y, w, h, shown = data
            self.x, self.y, self.w, self.h = int(x), int(y), int(w), int(h)
        except (TypeError, ValueError):
            return False
        self.placed = True
        return bool(shown)


class CodeWindow(Panel):
    """Окно с кодом. У каждого свой ▶ и ■: запускает код именно этого окна на всех ботах."""

    def __init__(self, app, script, code):
        main = script == MAIN_SCRIPT
        super().__init__(app, "code" if main else f"code:{script}", script, 600, 620, key="C" if main else None)
        self.script = script

        small = (T.FAMILY_SEMI, 9)
        self.btn_run = Pill(self.bar, tr("▶  Запустить"), lambda: app.run_code(self), kind="primary",
                            height=28, font=small, padx=12)
        self.btn_run.pack(side="left", padx=(T.SP1, 2))
        self.btn_stop = Pill(self.bar, tr("■  Стоп"), app.stop_code, kind="stop", height=28, font=small, padx=10)
        self.btn_stop.pack(side="left")
        self.lbl_state = tk.Label(self.bar, text="", font=T.FONT_SMALL, fg=T.GOOD, bg=T.SURFACE,
                                  width=10, anchor="w")
        self.lbl_state.pack(side="left", padx=(T.SP1, 0))
        self.bar_widgets.append(self.lbl_state)
        self.bar_button("?", lambda: app.panels["help"].show(), width=30).pack(side="right")
        if main:
            self.bar_button(tr("Пример"), app._restore_example).pack(side="right")
        else:
            self.bar_button(tr("Удалить"), lambda: app.delete_script(self), kind="stop").pack(side="right")
            self.lbl_title.bind("<Double-Button-1>", lambda e: self._start_rename())

        foot = tk.Frame(self.body, bg=T.SURFACE)
        foot.pack(side="bottom", fill="x")
        tk.Frame(foot, bg=T.BORDER, height=1).pack(fill="x")
        self.hint = tk.Label(foot, text="", font=T.FONT_SMALL, fg=T.MUTED, bg=T.SURFACE, pady=6,
                             anchor="w", padx=T.SP3)
        self.hint.pack(fill="x")

        if main:
            # одна панель отладки на игру: пауза, шаг, выбор бота. Подсветка строки
            # появляется в том окне, чей код сейчас выполняет выбранный бот.
            app.debug_bar = DebugBar(self.body, app.debugger)
            app.debug_bar.pack(side="top", fill="x")
            tk.Frame(self.body, bg=T.BORDER, height=1).pack(side="top", fill="x")

        self.editor = CodeEditor(self.body)
        self.editor.pack(fill="both", expand=True)
        self.editor.set(code)
        self.editor.text.bind("<Control-Return>", lambda e: (app.run_code(self), "break")[1])
        self.editor.text.bind("<FocusIn>", lambda e: setattr(app, "active_code", self), add="+")
        self._update_hint()

    def _update_hint(self):
        if self.script == MAIN_SCRIPT:
            text = tr("Ctrl+Enter — запустить   ·   Ctrl+N — новое окно   ·   Esc — скрыть окно")
        else:
            text = tr("Подключить в другом окне: import {name}   ·   двойной щелчок по названию — переименовать",
                      name=self.script)
        self.hint.configure(text=text)

    def focus(self):
        if FLOATING:
            self.top.focus_force()
        self.editor.text.focus_set()

    def set_running(self, running):
        self.lbl_state.configure(text=tr("● работает") if running else "")

    # ----------------------------------------------------- переименование
    def _start_rename(self):
        entry = tk.Entry(self.bar, font=T.FONT_SEMI, bg=T.SURFACE, fg=T.TEXT, insertbackground=T.ACCENT,
                         relief="flat", width=14, highlightthickness=1, highlightcolor=T.ACCENT,
                         highlightbackground=T.ACCENT, selectbackground=T.EDITOR["selection"],
                         selectforeground=T.TEXT)
        entry.insert(0, self.script)
        entry.select_range(0, "end")
        entry.place(in_=self.lbl_title, x=-4, y=-3, relwidth=1, relheight=1, width=48, height=6)
        entry.focus_set()

        def done(save):
            if save:
                err = self.app.rename_script(self, entry.get().strip())
                if err:
                    self.app.log(err, "warn")
            entry.destroy()
            self.editor.text.focus_set()
            return "break"

        entry.bind("<Return>", lambda e: done(True))
        entry.bind("<Escape>", lambda e: done(False))
        entry.bind("<FocusOut>", lambda e: done(False) and None)


# ------------------------------------------------------------------ приложение
class App:
    def __init__(self, root):
        self.root = root
        self.logq = queue.Queue()
        self.consoles = []
        self._save_failed = False           # о неудачном автосохранении уже сказали
        save = self._load_save() or {}
        self.world = World(save or None, log=self.log)
        self.runner = ScriptRunner(self.world, self.log)
        self.debugger = Debugger(self.runner, self.world)
        self.help_seen = {s for s in save.get("help_seen", []) if isinstance(s, str)}
        if self.world.older_save:
            self.help_seen |= D.LESSON_SECTIONS     # это игрок уже знает: разделы не «новые»
        self.help_selected = None    # id раздела справки, открытого справа
        self.last_time = time.perf_counter()
        self.acc = 0.0
        self.frame_no = 0
        self.hover_cell = None
        self.mouse_xy = None         # где мышь над офисом (координаты рабочего стола)
        self._pan = None             # перетаскивание офиса: (кнопка, x, y, cx, cy, началось ли)
        self.cam_z, self.cam_cx, self.cam_cy, self.cam_fit = 1.0, R.WIDTH / 2, R.HEIGHT / 2, True
        self._load_camera(save.get("camera"))
        self._tiles = {}             # (i, j) -> [элемент холста, PhotoImage, (x, y, w, h)]
        self._view = None            # камера в прошлом кадре: (x, y картинки, масштаб)
        self._prev_img = None        # прошлый кадр офиса: с ним сравниваем, что перерисовать
        self.active_panel = None
        self.active_code = None
        self.running_script = None
        self._ws = (DEFAULT_SIZE[0], DEFAULT_SIZE[1] - TOPBAR_H - 1)
        self._shown_values = {}      # что уже показано в надписях, чтобы не трогать Tk зря
        self._next_frame = time.perf_counter()
        self.alpha = WINDOW_ALPHA
        self._quests_seen = None     # сколько заданий было выполнено, когда окно «Задания» видели
        self.mono = mono_family(root)

        root.title(tr("Бот-Офис"))
        root.configure(bg=T.CANVAS)
        root.geometry(f"{DEFAULT_SIZE[0]}x{DEFAULT_SIZE[1]}+20+10")
        root.minsize(960, 640)
        self._style()
        self._build_main()

        # окна кода: из сохранения, а в старых сохранениях был один код
        self.panels = {}
        self.scripts = {}
        scripts = self._saved_scripts(save)
        for name, code in scripts:
            self._add_script(name, code)
        self.panels["output"] = Panel(self, "output", tr("Вывод"), CODE_W, OUTPUT_H, key="O")
        self.panels["shop"] = Panel(self, "shop", tr("Магазин"), 600, 760, key="M")
        self.panels["quests"] = Panel(self, "quests", tr("Задания"), 460, 700, key="Q")
        self.panels["career"] = Panel(self, "career", tr("Карьера"), 460, 880, key="K")
        self.panels["help"] = Panel(self, "help", tr("Справка"), 820, 720, key="H")
        self._build_output(self.panels["output"])
        self._build_shop(self.panels["shop"].body)
        self._build_help(self.panels["help"].body)
        self._build_career(self.panels["career"].body)
        self._build_quests(self.panels["quests"].body)

        # горячие клавиши
        root.bind_all("<Control-s>", lambda e: self._save_cmd())
        root.bind_all("<Control-S>", lambda e: self._save_cmd())
        root.bind_all("<Control-n>", lambda e: (self.new_script(), "break")[1])
        root.bind_all("<Control-N>", lambda e: (self.new_script(), "break")[1])
        root.bind_all("<F6>", lambda e: (self.debugger.toggle(), self._refresh_debug(), "break")[2])
        root.bind_all("<F10>", lambda e: (self.debugger.step(), self._refresh_debug(), "break")[2])
        root.bind_all("<ButtonPress-1>", self._raise_clicked, add="+")
        root.bind_all("<MouseWheel>", self._on_wheel, add="+")
        root.bind("<Key>", self._on_key)
        root.bind("<Escape>", self._on_escape)
        root.bind("<Configure>", self._on_root_move, add="+")
        root.protocol("WM_DELETE_WINDOW", self.on_close)

        self.log(tr("Добро пожаловать в Бот-Офис!"), "rank")
        self.log(tr("Кнопка ▶ в заголовке окна кода запускает его код, ■ останавливает. "
                    "«+ Новое окно» или Ctrl+N: ещё одно окно кода."), "info")
        self.log(tr("Окна можно таскать за заголовок и растягивать за правый нижний угол."), "info")
        self.log(tr("Офис двигается мышью, колёсико приближает, F — вписать в окно."), "info")
        self.log(tr("Загляните в «Задания» (клавиша Q): там цели с денежными наградами."), "quest")

        if self._save_problem:
            self.log(self._save_problem, "error")

        # окна: как были при выходе, а в первый раз Код и Вывод
        layout = save.get("layout", {})
        opened = [n for n, p in self.panels.items() if n in layout and p.restore(layout[n])]
        if not layout:
            opened = ["output", "code"]
        if FLOATING:
            # дождаться настоящего размера главного окна (оно разворачивается на весь экран),
            # чтобы окна встали на места относительно него
            root.update()
        for name in opened:
            self.panels[name].show(focus=False)
        if self.cam_fit:
            self._fit_camera()       # окна уже на местах: вписать офис в свободное место

        self._refresh_all()
        self._after = {}
        self._schedule("loop", 16, self.loop)
        self._schedule("autosave", 20_000, self.autosave)

    def _schedule(self, name, ms, fn):
        self._after[name] = self.root.after(ms, fn)

    @property
    def editor(self):
        """Редактор главного окна кода."""
        return self.scripts[MAIN_SCRIPT].editor

    # ------------------------------------------------------------ сохранение
    def _load_save(self):
        while True:
            try:
                data, self._save_problem = savefile.read(SAVE_PATH)
                return data
            except savefile.Unreadable as e:        # новая игра затёрла бы сохранение
                text = tr("Файл сохранения сейчас не открывается: {e}", e=e) + "\n\n" + \
                    tr("Возможно, его держит другая программа. Ваша игра цела: закройте эту программу и повторите.")
                if not messagebox.askretrycancel(tr("Сохранение занято"), text, parent=self.root):
                    raise SystemExit(1)

    @staticmethod
    def _saved_scripts(save):
        out, seen = [], set()
        for item in save.get("scripts", []):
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
        data = self.world.to_save()
        data["code"] = self.editor.get()
        data["scripts"] = [[n, cw.editor.get()] for n, cw in self.scripts.items()]
        data["layout"] = {n: p.layout() for n, p in self.panels.items() if p.placed}
        data["camera"] = {"zoom": round(self.cam_z, 4), "cx": round(self.cam_cx, 1),
                          "cy": round(self.cam_cy, 1), "fit": self.cam_fit}
        data["help_seen"] = sorted(self.help_seen)
        tmp = SAVE_PATH + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
        os.replace(tmp, SAVE_PATH)
        self._save_failed = False

    def _load_camera(self, cam):
        if not isinstance(cam, dict):
            return
        try:
            z, cx, cy = float(cam["zoom"]), float(cam["cx"]), float(cam["cy"])
        except (KeyError, TypeError, ValueError):
            return
        if not all(math.isfinite(v) for v in (z, cx, cy)):
            return
        self.cam_z = max(ZOOM_MIN, min(ZOOM_MAX, z))
        self.cam_cx = max(0.0, min(float(R.WIDTH), cx))
        self.cam_cy = max(0.0, min(float(R.HEIGHT), cy))
        self.cam_fit = bool(cam.get("fit", False))

    def _save_cmd(self):
        try:
            self.save()
            self.log(tr("Игра сохранена"), "info")
        except OSError as e:
            self.log(tr("Не удалось сохранить: {e}", e=e), "error")
        return "break"

    def autosave(self):
        try:
            self.save()
        except OSError as e:
            if not self._save_failed:       # один раз, а не при каждом автосохранении
                self._save_failed = True
                self.log(tr("Автосохранение не работает: {e}", e=e), "error")
        self._schedule("autosave", 20_000, self.autosave)

    def on_close(self):
        try:
            self.save()
        except OSError as e:
            text = tr("Не удалось сохранить: {e}", e=e) + "\n\n" + \
                tr("Если выйти сейчас, всё после последнего сохранения пропадёт.") + "\n" + \
                tr("Выйти без сохранения") + "?"
            if not messagebox.askyesno(tr("Игра не сохранена"), text, parent=self.root):
                return
        for aid in self._after.values():
            try:
                self.root.after_cancel(aid)
            except tk.TclError:
                pass
        self._after.clear()
        for cw in self.scripts.values():
            if cw.editor._pending:
                cw.editor.after_cancel(cw.editor._pending)
        self.runner.stop(quiet=True)
        try:
            self.save()
        except OSError:
            pass
        self.root.destroy()

    def reset_progress(self):
        if not messagebox.askyesno(tr("Сброс прогресса"),
                                   tr("Начать игру заново? Деньги, улучшения и ранг пропадут.\n"
                                      "Ваш код останется, но команды для него придётся открыть заново."),
                                   parent=self.root):
            return
        self.runner.stop(quiet=True)
        self.world = World(None, log=self.log)
        self.runner = ScriptRunner(self.world, self.log)
        # панель отладки привязана к этому объекту, поэтому меняем ему ссылки, а не создаём новый
        self.debugger.runner, self.debugger.world = self.runner, self.world
        self.debugger.selected_bot = None
        self.tree.set_world(self.world)
        self._quests_seen = None
        self.save()
        self.log(tr("Прогресс сброшен. Начинаем с гаража!"), "rank")

    # ------------------------------------------------------------------ лог
    def log(self, text, kind="info", line=None, script=None):
        self.logq.put((text, kind, line, script))

    def _make_console(self, parent, height):
        con = tk.Text(parent, height=height, bg=T.SURFACE, fg=T.TEXT, font=(self.mono, 10),
                      relief="flat", wrap="word", state="disabled", padx=T.SP3, pady=T.SP2,
                      highlightthickness=0, borderwidth=0, spacing1=1, spacing3=1,
                      selectbackground=T.EDITOR["selection"], selectforeground=T.TEXT,
                      inactiveselectbackground=T.EDITOR["selection"])
        for k, col in LOG_COLORS.items():
            con.tag_configure(k, foreground=col)
        self.consoles.append(con)
        return con

    def _drain_log(self):
        if self.logq.empty():
            return
        with self.logq.mutex:           # всё разом: пока берём по одной, боты успевают дописать ещё
            items = list(self.logq.queue)
            self.logq.queue.clear()
        # вставляем одним вызовом; больше CONSOLE_MAX строк не нужно: остальные тут же и стёрлись бы
        parts = [v for text, kind, _, _ in items[-CONSOLE_MAX:] for v in (text + "\n", kind)]
        for con in self.consoles:
            con.configure(state="normal")
            con.insert("end", *parts)
            lines = int(con.index("end-1c").split(".")[0])
            if lines > CONSOLE_MAX:
                con.delete("1.0", f"{lines - CONSOLE_KEEP}.0")
            con.see("end")
            con.configure(state="disabled")
        for text, kind, line, script in items:
            if kind != "error":
                continue
            cw = self.scripts.get(script) or self.scripts.get(self.running_script)
            if line and cw:
                cw.editor.mark_error(line)
                if not cw.visible:
                    cw.show(focus=False)
            if not self.panels["output"].visible:
                self.panels["output"].show(focus=False)

    def _clear_consoles(self):
        for con in self.consoles:
            con.configure(state="normal")
            con.delete("1.0", "end")
            con.configure(state="disabled")

    # ---------------------------------------------------------------- стиль
    def _style(self):
        s = ttk.Style(self.root)
        s.theme_use("clam")
        # тонкие полосы прокрутки без стрелок
        for orient in ("Vertical", "Horizontal"):
            s.layout(f"{orient}.TScrollbar", [
                (f"{orient}.Scrollbar.trough", {"sticky": "nswe", "children": [
                    (f"{orient}.Scrollbar.thumb", {"expand": "1", "sticky": "nswe"})]})])
            s.configure(f"{orient}.TScrollbar", background=T.BORDER_STRONG, troughcolor=T.SURFACE,
                        bordercolor=T.SURFACE, lightcolor=T.BORDER_STRONG, darkcolor=T.BORDER_STRONG,
                        gripcount=0, arrowsize=8, width=8, relief="flat", borderwidth=0)
            s.map(f"{orient}.TScrollbar",
                  background=[("pressed", T.MUTED), ("active", T.FAINT)],
                  lightcolor=[("pressed", T.MUTED), ("active", T.FAINT)],
                  darkcolor=[("pressed", T.MUTED), ("active", T.FAINT)])
        s.configure("TCheckbutton", background=T.SURFACE, foreground=T.TEXT, font=T.FONT,
                    indicatorbackground=T.SURFACE, indicatorforeground=T.ON_ACCENT,
                    upperbordercolor=T.BORDER_STRONG, lowerbordercolor=T.BORDER_STRONG,
                    focuscolor=T.SURFACE, indicatormargin=(0, 0, 8, 0), padding=(0, 4))
        s.map("TCheckbutton",
              background=[("active", T.SURFACE)],
              indicatorbackground=[("selected", T.ACCENT), ("active", T.ACCENT_SOFT)],
              upperbordercolor=[("selected", T.ACCENT), ("active", T.ACCENT)],
              lowerbordercolor=[("selected", T.ACCENT), ("active", T.ACCENT)])

    def _section(self, parent, title, sub=None, right=None):
        """Заголовок раздела в окне: крупное название, справа значение, ниже пояснение."""
        head = tk.Frame(parent, bg=T.SURFACE)
        head.pack(fill="x")
        tk.Label(head, text=title, font=T.FONT_H2, fg=T.TEXT, bg=T.SURFACE).pack(side="left")
        lbl_right = None
        if right is not None:
            lbl_right = tk.Label(head, text="", font=right[0], fg=right[1], bg=T.SURFACE)
            lbl_right.pack(side="right")
        if sub:
            autowrap(tk.Label(parent, text=sub, font=T.FONT_SMALL, fg=T.MUTED, bg=T.SURFACE, anchor="w",
                              justify="left", wraplength=420)).pack(fill="x", pady=(2, T.SP3))
        return lbl_right

    @staticmethod
    def _list_box(parent):
        """Рамка списка: строки внутри отделены друг от друга линией в 1 px."""
        box = tk.Frame(parent, bg=T.BORDER, padx=1, pady=1)
        box.pack(fill="x")
        return box

    # ------------------------------------------------------- главное окно
    def _build_main(self):
        root = self.root

        # верхняя полоса: название, вкладки окон, состояние программы
        top = tk.Frame(root, bg=T.SURFACE, height=TOPBAR_H)
        top.pack(side="top", fill="x")
        top.pack_propagate(False)
        tk.Frame(root, bg=T.BORDER, height=1).pack(side="top", fill="x")

        tk.Label(top, text=tr("Бот-Офис"), font=T.FONT_H2, fg=T.TEXT, bg=T.SURFACE).pack(
            side="left", padx=(T.SP5, T.SP4))
        tk.Frame(top, bg=T.BORDER, width=1, height=24).pack(side="left", padx=(0, T.SP3))

        self.menu_buttons = {}
        for name, (title, key, _, _) in PANELS.items():
            tab = NavTab(top, title, key, lambda n=name: self.panels[n].toggle())
            tab.pack(side="left", padx=(0, T.SP1))
            self.menu_buttons[name] = tab

        tk.Frame(top, bg=T.BORDER, width=1, height=24).pack(side="left", padx=T.SP3)
        Pill(top, tr("+  Новое окно"), self.new_script, kind="ghost", height=34, font=T.FONT_SEMI,
             padx=12).pack(side="left", padx=(0, 2))
        self.btn_windows = Pill(top, tr("Окна  ▾"), self._post_windows_menu, kind="ghost", height=34,
                                font=T.FONT_SEMI, padx=12)
        self.btn_windows.pack(side="left")
        self.windows_menu = tk.Menu(root, tearoff=False, bg=T.SURFACE, fg=T.TEXT,
                                    activebackground=T.ACCENT_SOFT, activeforeground=T.ACCENT,
                                    font=T.FONT, relief="flat", borderwidth=1, activeborderwidth=0)

        self.btn_run = Pill(top, "", self._toggle_run, kind="primary", width=140, height=34)
        self.btn_run.pack(side="right", padx=(T.SP2, T.SP5))
        self.state_pill = Pill(top, "", None, kind="idle", width=200, height=28,
                               font=(T.FAMILY_SEMI, 9), radius=14)
        self.state_pill.pack(side="right")
        # рабочий стол: офис на всё окно, плавающие окна поверх него
        self.desk = tk.Canvas(root, bg=T.CANVAS, highlightthickness=0)
        self.desk.pack(fill="both", expand=True)
        self.desk.bind("<Configure>", self._on_resize)
        d = self.desk

        # офис: картинку из render.py камера масштабирует и сдвигает в _draw()
        self.renderer = Renderer()
        d.bind("<Motion>", self._on_desk_motion)
        d.bind("<Leave>", lambda e: self._clear_hover())
        for b in (1, 2, 3):
            d.bind(f"<ButtonPress-{b}>", lambda e, b=b: self._pan_start(e, b))
            d.bind(f"<B{b}-Motion>", self._pan_move)
            d.bind(f"<ButtonRelease-{b}>", self._pan_end)

        self._build_stats()
        self._build_hover_pill()
        self._build_zoombar()
        self._layout_desk()

    def _build_stats(self):
        """Полоска со сводкой сверху по центру: деньги, доход, входящие, ранг."""
        d = self.desk
        self._stats_shadow = rounded_image(d, STATS_W, STATS_H, T.RADIUS_L, T.SHADOW)
        self._stats_img = rounded_image(d, STATS_W, STATS_H, T.RADIUS_L, T.SURFACE, T.BORDER_STRONG)
        d.create_image(0, 2, anchor="nw", image=self._stats_shadow, tags=("stats",))
        d.create_image(0, 0, anchor="nw", image=self._stats_img, tags=("stats",))
        cols = {k: (x, w) for k, x, w in STATS_COLS}

        def cap(key, text):
            d.create_text(cols[key][0], 11, anchor="nw", text=text, fill=T.MUTED, font=T.FONT_SMALL,
                          tags=("stats",))

        def value(key, font, fill=T.TEXT):
            return d.create_text(cols[key][0], 27, anchor="nw", text="", fill=fill, font=font,
                                 tags=("stats",))

        for key in ("income", "rank"):           # разделители между группами
            x = cols[key][0] - 16
            d.create_line(x, 14, x, STATS_H - 14, fill=T.BORDER, tags=("stats",))

        cap("money", tr("Баланс"))
        self.hud_money = value("money", (T.FAMILY_SEMI, 15), T.MONEY)
        cap("income", tr("В минуту"))
        self.hud_income = value("income", (T.FAMILY_SEMI, 12))
        cap("inbox", tr("Входящие"))
        self.hud_inbox = value("inbox", (T.FAMILY_SEMI, 12))

        rx, rw = cols["rank"]
        right = rx + rw
        cap("rank", tr("Ранг"))
        self.hud_next = d.create_text(right, 11, anchor="ne", text="", fill=T.MUTED, font=T.FONT_SMALL,
                                      tags=("stats",))
        self.hud_rank = d.create_text(rx, 26, anchor="nw", text="", fill=T.TEXT, font=(T.FAMILY_SEMI, 11),
                                      tags=("stats",))
        self.hud_bonus = d.create_text(right, 28, anchor="ne", text="", fill=T.GOOD, font=T.FONT_SMALL,
                                       tags=("stats",))
        self.hud_bar_x = (rx + 2, right - 2)
        self.hud_bar_y = 50
        d.create_line(rx + 2, 50, right - 2, 50, width=4, capstyle="round", fill=T.SURFACE_SUNK,
                      tags=("stats",))
        self.hud_bar = d.create_line(rx + 2, 50, rx + 2, 50, width=4, capstyle="round", fill=T.ACCENT,
                                     tags=("stats",))
        self._stats_xy = (0, 0)

    def _build_hover_pill(self):
        """Под сводкой: что за клетка под мышью. Видна, только пока мышь над полом офиса."""
        d = self.desk
        self._hover_img = rounded_image(d, HOVER_W, HOVER_H, HOVER_H // 2, T.SURFACE, T.BORDER_STRONG)
        d.create_image(0, 0, anchor="nw", image=self._hover_img, tags=("hoverpill",))
        self.hud_hover = d.create_text(HOVER_W // 2, HOVER_H // 2, text="", fill=T.TEXT, font=T.FONT_SMALL,
                                       tags=("hoverpill",))
        d.itemconfigure("hoverpill", state="hidden")
        self._hover_xy = (0, 0)

    def _build_zoombar(self):
        """Масштаб в правом нижнем углу: «−», проценты, «+», «Вписать»."""
        d = self.desk
        self._zoom_img = rounded_image(d, ZOOMBAR_W, ZOOMBAR_H, T.RADIUS_M, T.SURFACE, T.BORDER_STRONG)
        d.create_image(0, 2, anchor="nw", tags=("zoombar",),
                       image=rounded_image(d, ZOOMBAR_W, ZOOMBAR_H, T.RADIUS_M, T.SHADOW))
        d.create_image(0, 0, anchor="nw", image=self._zoom_img, tags=("zoombar",))
        mid = ZOOMBAR_H // 2
        self._zoom_hl = rounded_image(d, 30, 28, T.RADIUS_S, T.SURFACE_SUNK)
        self._zoom_hl_wide = rounded_image(d, 84, 28, T.RADIUS_S, T.SURFACE_SUNK)

        def button(tag, x, w, text, cmd, font):
            # подложка цвета окна: у прямоугольника без заливки Tk ловит мышь только на контуре
            d.create_rectangle(x, 4, x + w, 4 + 28, outline="", fill=T.SURFACE, tags=("zoombar", tag))
            hl = d.create_image(x, 4, anchor="nw", tags=("zoombar", tag), state="hidden",
                                image=self._zoom_hl if w == 30 else self._zoom_hl_wide)
            d.create_text(x + w / 2, mid, text=text, fill=T.TEXT, font=font, tags=("zoombar", tag))
            d.tag_bind(tag, "<Enter>", lambda e: (d.itemconfigure(hl, state="normal"),
                                                  d.configure(cursor="hand2")))
            d.tag_bind(tag, "<Leave>", lambda e: (d.itemconfigure(hl, state="hidden"),
                                                  d.configure(cursor="")))
            d.tag_bind(tag, "<ButtonRelease-1>", lambda e: cmd())

        button("z_out", 4, 30, "−", lambda: self.zoom_by(1 / ZOOM_STEP), (T.FAMILY, 13))
        self.zoom_label = d.create_text(4 + 30 + 26, mid, text="100%", fill=T.MUTED, font=T.FONT_SMALL,
                                        tags=("zoombar",))
        button("z_in", 4 + 30 + 52, 30, "+", lambda: self.zoom_by(ZOOM_STEP), (T.FAMILY, 13))
        d.create_line(122, 9, 122, ZOOMBAR_H - 9, fill=T.BORDER, tags=("zoombar",))
        button("z_fit", 126, 84, tr("Вписать"), self.fit_view, T.FONT_SEMI)
        self._zoom_xy = (0, 0)

    def _post_windows_menu(self):
        self._fill_windows_menu()
        b = self.btn_windows
        self.windows_menu.tk_popup(b.winfo_rootx(), b.winfo_rooty() + b.winfo_height() + 4)

    def _toggle_run(self):
        if self.runner.running:
            self.stop_code()
        else:
            self.run_code()

    def _set(self, widget, **kw):
        """configure(), но только если значение поменялось: любой configure заставляет Tk
        перерисовывать виджет, даже когда текст тот же."""
        key = id(widget)
        if self._shown_values.get(key) != kw:
            self._shown_values[key] = kw
            widget.configure(**kw)

    def _set_item(self, item, **kw):
        """То же для текста и фигур на холсте рабочего стола."""
        key = ("item", item)
        if self._shown_values.get(key) != kw:
            self._shown_values[key] = kw
            self.desk.itemconfigure(item, **kw)

    def workspace_size(self):
        return self._ws

    def desk_origin(self):
        return self.desk.winfo_rootx(), self.desk.winfo_rooty()

    def _on_root_move(self, e):
        # главное окно сдвинули: плавающие окна едут вместе с ним
        if FLOATING and e.widget is self.root and hasattr(self, "panels"):
            for p in self.panels.values():
                p._apply()

    def _on_resize(self, e):
        if e.width < 50 or e.height < 50:
            return
        self._ws = (e.width, e.height)
        self._layout_desk()
        for p in getattr(self, "panels", {}).values():
            p._apply()

    def _place_item(self, tag, attr, x, y):
        ox, oy = getattr(self, attr)
        if (x, y) != (ox, oy):
            self.desk.move(tag, x - ox, y - oy)
            setattr(self, attr, (x, y))
            return True
        return False

    def _place_stats(self):
        """Сводка — по центру просвета между окнами у левого и правого края, если она туда
        помещается, иначе по центру окна. Зовётся и при открытии/перетаскивании окон."""
        ww, _ = self._ws
        left, right = self._edge_insets(band=(GAP, GAP + STATS_H + T.SP2 + HOVER_H))
        free = ww - left - right
        if free >= STATS_W + 2 * T.SP2:
            sx = left + (free - STATS_W) // 2
        else:
            sx = (ww - STATS_W) // 2
        sx = max(GAP, min(sx, ww - STATS_W - GAP))
        if self._place_item("stats", "_stats_xy", sx, GAP):
            self._shown_values.pop("bar", None)
        self._place_item("hoverpill", "_hover_xy", sx + (STATS_W - HOVER_W) // 2, GAP + STATS_H + T.SP2)

    def _layout_desk(self):
        """Расставить по рабочему столу то, что висит над офисом: сводку, подсказку, масштаб."""
        ww, wh = self._ws
        d = self.desk
        self._place_stats()
        self._place_item("zoombar", "_zoom_xy", ww - ZOOMBAR_W - GAP, wh - ZOOMBAR_H - GAP)
        if self.cam_fit:
            self._fit_camera()
        else:
            self._clamp_camera()
        d.tag_raise("stats")
        d.tag_raise("hoverpill")
        d.tag_raise("zoombar")

    # ------------------------------------------------------------- камера
    def _cam_origin(self):
        """Где на рабочем столе левый верхний угол картинки офиса."""
        ww, wh = self._ws
        return ww / 2 - self.cam_cx * self.cam_z, wh / 2 - self.cam_cy * self.cam_z

    def screen_to_image(self, sx, sy):
        ox, oy = self._cam_origin()
        return (sx - ox) / self.cam_z, (sy - oy) / self.cam_z

    def _edge_insets(self, band=None):
        """Сколько места слева и справа занимают открытые окна, прижатые к краю.
        band=(y0, y1): учитывать только окна, задевающие эту полосу по высоте."""
        ww, _ = self._ws
        left = right = 0
        for p in getattr(self, "panels", {}).values():
            if not p.visible:
                continue
            if band and (p.y >= band[1] or p.y + p.h <= band[0]):
                continue
            if p.x <= 2 * GAP:
                left = max(left, p.x + p.w)
            elif p.x + p.w >= ww - 2 * GAP:
                right = max(right, ww - p.x)
        return left, right

    def _fit_insets(self):
        """Поля под окна у краёв (код и «Вывод» слева): «Вписать» ставит офис в оставшуюся
        полосу, если она не уже половины окна."""
        ww, _ = self._ws
        left, right = self._edge_insets()
        if ww - left - right < ww / 2:
            return 0, 0
        return left, right

    def _fit_camera(self):
        ww, wh = self._ws
        left, right = self._fit_insets()
        rw, rh = ROOM_RX - ROOM_L, ROOM_B - ROOM_T
        avail_w = ww - left - right - 2 * GAP
        avail_h = wh - FIT_TOP - GAP
        z = min(avail_w / rw, avail_h / rh)
        self.cam_z = max(ZOOM_MIN, min(ZOOM_MAX, z))
        # комната по центру свободной полосы: между окнами у краёв и под сводкой
        self.cam_cx = (ROOM_L + ROOM_RX) / 2 - (left - right) / 2 / self.cam_z
        self.cam_cy = (ROOM_T + ROOM_B) / 2 - (FIT_TOP - GAP) / 2 / self.cam_z
        self._camera_changed()

    def _clamp_camera(self):
        """Не дать увести комнату за край: хотя бы 120 px её всегда видно."""
        ww, wh = self._ws
        z = self.cam_z
        keep = 120
        # центр окна в координатах картинки может гулять в этих пределах
        lo_x, hi_x = ROOM_L + (keep - ww / 2) / z, ROOM_RX - (keep - ww / 2) / z
        lo_y, hi_y = ROOM_T + (keep - wh / 2) / z, ROOM_B - (keep - wh / 2) / z
        self.cam_cx = max(min(lo_x, hi_x), min(max(lo_x, hi_x), self.cam_cx))
        self.cam_cy = max(min(lo_y, hi_y), min(max(lo_y, hi_y), self.cam_cy))
        self._camera_changed()

    def _camera_changed(self):
        self.desk.itemconfigure(self.zoom_label, text=f"{round(self.cam_z * 100)}%")
        if self.mouse_xy:
            self._pick_cell(*self.mouse_xy)

    def fit_view(self):
        self.cam_fit = True
        self._fit_camera()
        self._draw_now()

    def zoom_by(self, factor, at=None):
        """Масштаб в `factor` раз; точка `at` рабочего стола (по умолчанию центр) остаётся на месте."""
        ww, wh = self._ws
        sx, sy = at if at else (ww / 2, wh / 2)
        u, v = self.screen_to_image(sx, sy)
        z = max(ZOOM_MIN, min(ZOOM_MAX, self.cam_z * factor))
        if abs(z - self.cam_z) < 1e-6:
            return
        self.cam_z = z
        # та же точка картинки (u, v) снова под (sx, sy)
        self.cam_cx = u - (sx - ww / 2) / z
        self.cam_cy = v - (sy - wh / 2) / z
        self.cam_fit = False
        self._clamp_camera()
        self._draw_now()

    def _pan_start(self, e, button):
        if button == 1:
            cur = self.desk.find_withtag("current")
            if cur and "world" not in self.desk.gettags(cur[0]):
                return                   # щёлкнули по сводке или по кнопкам масштаба
        self._pan = (button, e.x, e.y, self.cam_cx, self.cam_cy, button != 1)
        if button != 1:
            self.desk.configure(cursor="fleur")

    def _pan_move(self, e):
        if not self._pan:
            return
        button, x0, y0, cx, cy, started = self._pan
        if not started:
            if abs(e.x - x0) + abs(e.y - y0) < DRAG_SLOP:
                return
            self._pan = (button, x0, y0, cx, cy, True)
            self.desk.configure(cursor="fleur")
        self.cam_cx = cx - (e.x - x0) / self.cam_z
        self.cam_cy = cy - (e.y - y0) / self.cam_z
        self.cam_fit = False
        self.mouse_xy = (e.x, e.y)
        self._clamp_camera()
        self._draw_now()

    def _pan_end(self, e):
        if self._pan:
            self._pan = None
            self.desk.configure(cursor="")

    def _draw_now(self):
        """Камера сдвинулась: перерисовать офис сразу, не дожидаясь кадра."""
        if hasattr(self, "world"):
            self._draw(min(1.0, self.acc / C.TICK_MS))

    # ------------------------------------------------------- места окон
    def default_rect(self, panel, w, h):
        """Где окно появляется в первый раз: код слева, «Вывод» под ним, остальные справа."""
        ww, wh = self._ws
        code_w = min(CODE_W, max(Panel.MIN_W, ww // 2 - 2 * GAP))
        if panel.name == "code":
            return GAP, GAP, code_w, max(Panel.MIN_H, wh - OUTPUT_H - 3 * GAP)
        if panel.name == "output":
            return GAP, max(GAP, wh - OUTPUT_H - GAP), code_w, OUTPUT_H
        if isinstance(panel, CodeWindow):
            w, h = min(520, ww - 2 * GAP), min(560, wh - 2 * GAP)
            x, y = self._free_spot(w, h, panel)
            return x, y, w, h
        w, h = min(w, ww - 2 * GAP), min(h, wh - 2 * GAP)
        return ww - w - GAP, GAP, w, h

    def _free_spot(self, w, h, exclude=None):
        """Место для нового окна, где оно меньше всего закрывает открытые окна и сводку."""
        ww, wh = self._ws
        sx, sy = self._stats_xy
        busy = [(p.x, p.y, p.w, p.h, 1) for p in self.panels.values()
                if p.visible and p is not exclude]
        busy.append((sx, sy, STATS_W, STATS_H, 2))       # сводку закрывать хуже, чем окно

        def overlap(x, y):
            s = 0
            for bx, by, bw, bh, k in busy:
                ox = min(x + w, bx + bw) - max(x, bx)
                oy = min(y + h, by + bh) - max(y, by)
                if ox > 0 and oy > 0:
                    s += ox * oy * k
            return s

        best = None
        step = 24
        for y in range(GAP, max(GAP, wh - h - GAP) + 1, step):
            for x in range(GAP, max(GAP, ww - w - GAP) + 1, step):
                s = overlap(x, y)
                if best is None or s < best[0]:
                    best = (s, x, y)
                    if s == 0:
                        return x, y
        return best[1], best[2]

    def set_active(self, panel):
        if self.active_panel is not panel:
            if self.active_panel and self.active_panel.top.winfo_exists():
                self.active_panel.set_active(False)
            self.active_panel = panel
            panel.set_active(True)
        if isinstance(panel, CodeWindow):
            self.active_code = panel

    def _panel_of(self, widget):
        tops = {p.top: p for p in getattr(self, "panels", {}).values()}
        while widget is not None:
            if widget in tops:
                return tops[widget]
            widget = getattr(widget, "master", None)
        return None

    def _raise_clicked(self, e):
        if isinstance(e.widget, str):
            return
        p = self._panel_of(e.widget)
        if p and p.visible:
            p.raise_()
            if FLOATING and not isinstance(e.widget, (tk.Text, tk.Entry)):
                p.top.focus_force()      # чтобы горячие клавиши работали после клика по окну

    def _on_wheel(self, e):
        """Колёсико над офисом приближает к мыши, над окном прокручивает окно.
        Смотрим, что под мышью, а не у кого фокус: Windows шлёт колёсико окну с фокусом."""
        if isinstance(e.widget, str):
            return None
        try:
            target = self.root.winfo_containing(e.x_root, e.y_root)
        except (KeyError, tk.TclError):
            target = None
        if target is None:
            target = e.widget
        if target is self.desk:
            steps = max(-3.0, min(3.0, e.delta / 120))
            at = (e.x_root - self.desk.winfo_rootx(), e.y_root - self.desk.winfo_rooty())
            self.zoom_by(ZOOM_STEP ** steps, at=at)
            return "break"
        if isinstance(target, tk.Text):
            return None          # редактор, «Вывод», текст справки прокручиваются сами
        p = self._panel_of(target)
        cv = getattr(p, "scroll_canvas", None) if p else None
        if cv is not None:
            cv.yview_scroll(int(-e.delta / 120), "units")
        return None

    def _on_key(self, e):
        if e.state & 0x4:      # с Ctrl не реагируем
            return None
        w = getattr(e, "widget", None)
        if isinstance(w, (tk.Text, tk.Entry)) and str(w.cget("state")) == "normal":
            return None        # человек печатает код
        ch = (e.char or "").lower()
        for name, (_, _, vk, chars) in PANELS.items():
            if e.keycode == vk or (ch and ch in chars):
                self.panels[name].toggle()
                return "break"
        keysym = getattr(e, "keysym", "")
        if e.keycode == FIT_KEY[0] or (ch and ch in FIT_KEY[1]) or keysym == "Home":
            self.fit_view()
            return "break"
        if keysym in ("plus", "equal", "KP_Add"):
            self.zoom_by(ZOOM_STEP)
            return "break"
        if keysym in ("minus", "KP_Subtract"):
            self.zoom_by(1 / ZOOM_STEP)
            return "break"
        return None

    def _on_escape(self, e):
        p = self._panel_of(getattr(e, "widget", None))
        if p and p.visible:
            p.hide()
        else:
            self._close_all()
        return "break"

    def _close_all(self):
        for p in self.panels.values():
            if p.visible:
                p._shown = False
                if FLOATING:
                    p.top.withdraw()
                else:
                    p.top.place_forget()
        self.root.focus_set()
        self.refresh_menu()

    def refresh_menu(self):
        if not hasattr(self, "panels") or "output" not in self.panels:
            return
        for name, tab in self.menu_buttons.items():
            is_open = self.panels[name].visible
            dot = None
            if name == "shop" and self._can_buy_something():
                dot = T.GOOD
            if name == "quests":
                done = len(self.world.quests.done)
                if is_open or self._quests_seen is None:
                    self._quests_seen = done
                elif done > self._quests_seen:     # выполнено новое задание, а окно закрыто
                    dot = T.ACCENT
            if name == "help" and D.newly_unlocked(self.world, self.help_seen):
                dot = T.ACCENT       # открылся новый раздел справки, а его ещё не читали
            tab.set_state(is_open, dot)

    def _can_buy_something(self):
        w = self.world
        with w.lock:
            return any(techtree.node_state(w, u["key"])["state"] == "affordable" for u in C.UPGRADES)

    # ------------------------------------------------------------ окна кода
    def _add_script(self, name, code):
        cw = CodeWindow(self, name, code)
        self.scripts[name] = cw
        self.panels[cw.name] = cw
        return cw

    def _fill_windows_menu(self):
        m = self.windows_menu
        m.delete(0, "end")
        for name, cw in self.scripts.items():
            mark = "●  " if self.running_script == name and self.runner.running else "    "
            m.add_command(label=f"{mark}{name}" + (tr("   (открыто)") if cw.visible else ""),
                          command=lambda c=cw: c.show())
        m.add_separator()
        m.add_command(label=tr("+  Новое окно кода"), accelerator="Ctrl+N", command=self.new_script)

    def new_script(self):
        if not self.world.has("windows"):
            self.log(tr("Новые окна открывает улучшение «Окна кода» в магазине (M)"), "warn")
            return None
        n = 2
        while tr("код{n}", n=n) in self.scripts:
            n += 1
        name = tr("код{n}", n=n)
        cw = self._add_script(name, tr(NEW_SCRIPT_CODE, name=name))
        cw.show()
        self.log(tr("Новое окно кода «{name}»", name=name), "info")
        return cw

    def rename_script(self, cw, new):
        """Переименовать окно кода. Возвращает текст ошибки или None."""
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
        cw.script = new
        cw.name = f"code:{new}"
        self.panels = {(cw.name if k == old_key else k): v for k, v in self.panels.items()}
        cw.set_title(new)
        cw._update_hint()
        return None

    def delete_script(self, cw):
        if cw.script == MAIN_SCRIPT:
            return
        if not messagebox.askyesno(tr("Удалить окно"), tr("Удалить окно кода «{name}» вместе с кодом?", name=cw.script),
                                   parent=self.root):
            return
        if self.running_script == cw.script:
            self.stop_code()
        del self.scripts[cw.script]
        del self.panels[cw.name]
        if self.active_code is cw:
            self.active_code = None
        if self.active_panel is cw:
            self.active_panel = None
        cw.destroy()
        self.root.focus_set()

    def _restore_example(self):
        if messagebox.askyesno(tr("Пример кода"), tr("Заменить код окна «main» стартовым примером?"), parent=self.root):
            self.editor.set(start_code(self.world))

    # ------------------------------------------------------------- вывод
    def _build_output(self, panel):
        panel.bar_button(tr("Очистить"), self._clear_consoles).pack(side="right")
        con = self._make_console(panel.body, 6)
        sb = ttk.Scrollbar(panel.body, command=con.yview)
        con.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y", pady=(0, 14))
        con.pack(fill="both", expand=True)

    # ------------------------------------------------------- окно с прокруткой
    def _scroll_body(self, panel):
        """Содержимое окна, которое прокручивается колёсиком, если не помещается."""
        win = panel.body
        cv = tk.Canvas(win, bg=T.SURFACE, highlightthickness=0)
        sb = ttk.Scrollbar(win, command=cv.yview)
        inner = tk.Frame(cv, bg=T.SURFACE, padx=T.SP5, pady=T.SP4)
        inner.bind("<Configure>", lambda e: cv.configure(scrollregion=cv.bbox("all")))
        cwin = cv.create_window((0, 0), window=inner, anchor="nw")
        cv.bind("<Configure>", lambda e: cv.itemconfigure(cwin, width=e.width))
        cv.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y", pady=(0, 14))
        cv.pack(fill="both", expand=True)
        panel.scroll_canvas = cv
        return inner

    # --------------------------------------------------------------- магазин
    def _build_shop(self, win):
        """Магазин: шапка с балансом, под ней дерево улучшений (techtree_tk.py) на всё место.
        Дерево само прокручивается и гасит колёсико, поэтому scroll_canvas окну не нужен."""
        head = tk.Frame(win, bg=T.SURFACE, padx=T.SP5, pady=T.SP3)
        head.pack(side="top", fill="x")
        self.lbl_shop_money = self._section(
            head, tr("Улучшения"),
            tr("Покупка открывает следующие улучшения по стрелкам. Наведите мышь на карточку, "
               "чтобы прочитать, что она даёт; щелчок по доступной — купить."),
            right=(T.FONT_H2, T.MONEY))
        tk.Frame(win, bg=T.BORDER, height=1).pack(side="top", fill="x")
        self.tree = TechTree(win, self.world, on_buy=self.buy)
        self.tree.pack(fill="both", expand=True)

    def buy(self, key):
        ok, msg, new_bot = self.world.buy(key)
        self.log(msg, "buy" if ok else "warn")
        if new_bot is not None:
            self.runner.bot_added(new_bot)
        self._refresh_shop()
        self.refresh_menu()

    def _refresh_shop(self):
        w = self.world
        self._set(self.lbl_shop_money, text=money_str(w.money))
        self.tree.refresh()

    # --------------------------------------------------------------- справка
    def _build_help(self, win):
        """Справка в две колонки: слева разделы (закрытые приглушены и с замком, у новых
        бейдж «новое»), справа текст выбранного раздела. Разделы и замки берутся из docs.py."""
        panel = self.panels["help"]
        panel.on_show = self._help_on_show
        side_bg = T.SURFACE_ALT

        left = tk.Frame(win, bg=side_bg, width=260)
        left.pack(side="left", fill="y")
        left.pack_propagate(False)
        tk.Frame(win, bg=T.BORDER, width=1).pack(side="left", fill="y")
        cv = tk.Canvas(left, bg=side_bg, highlightthickness=0, borderwidth=0)
        cv.pack(fill="both", expand=True)
        lst = tk.Frame(cv, bg=side_bg, pady=T.SP2)
        lst.bind("<Configure>", lambda e: cv.configure(scrollregion=cv.bbox("all")))
        cwin = cv.create_window((0, 0), window=lst, anchor="nw")
        cv.bind("<Configure>", lambda e: cv.itemconfigure(cwin, width=e.width))
        panel.scroll_canvas = cv          # колёсико над списком прокручивает список

        self.help_rows = {}
        for s in D.SECTIONS:
            row = tk.Frame(lst, bg=side_bg, padx=T.SP3, pady=6, cursor="hand2")
            row.pack(fill="x", padx=T.SP2, pady=1)
            top = tk.Frame(row, bg=side_bg)
            top.pack(fill="x")
            lock = tk.Canvas(top, width=14, height=16, bg=side_bg, highlightthickness=0, borderwidth=0)
            lock.create_arc(3, 1, 11, 11, start=0, extent=180, style="arc", outline=T.FAINT, width=2)
            lock.create_line(3, 6, 3, 9, fill=T.FAINT, width=2)
            lock.create_line(11, 6, 11, 9, fill=T.FAINT, width=2)
            lock.create_rectangle(1, 8, 13, 15, fill=T.FAINT, outline="")
            title = tk.Label(top, text=s["title"], font=T.FONT_SEMI, fg=T.TEXT, bg=side_bg, anchor="w")
            title.pack(side="left")
            badge = tk.Label(top, text=tr("новое"), font=(T.FAMILY_SEMI, 8), fg=T.ON_ACCENT, bg=T.ACCENT,
                             padx=6, pady=0)
            hint = tk.Label(row, text="", font=T.FONT_SMALL, fg=T.MUTED, bg=side_bg, anchor="w",
                            justify="left", wraplength=210)
            for wdg in (row, top, lock, title, badge, hint):
                wdg.bind("<Button-1>", lambda e, sid=s["id"]: self.select_help(sid))
            self.help_rows[s["id"]] = {"row": row, "top": top, "lock": lock, "title": title,
                                       "badge": badge, "hint": hint}

        right = tk.Frame(win, bg=T.SURFACE)
        right.pack(side="left", fill="both", expand=True)
        txt = tk.Text(right, bg=T.SURFACE, fg=T.TEXT, font=T.FONT, wrap="word", relief="flat",
                      padx=T.SP5, pady=T.SP4, highlightthickness=0, borderwidth=0, cursor="arrow",
                      selectbackground=T.EDITOR["selection"], selectforeground=T.TEXT,
                      inactiveselectbackground=T.EDITOR["selection"], spacing1=2, spacing3=2)
        sb = ttk.Scrollbar(right, command=txt.yview)
        txt.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y", pady=(0, 14))
        txt.pack(fill="both", expand=True)
        code_bg = T.EDITOR["gutter_bg"]
        txt.tag_configure("title", font=(T.FAMILY_SEMI, 15), foreground=T.TEXT, spacing3=2)
        txt.tag_configure("summary", font=T.FONT, foreground=T.MUTED, spacing3=T.SP3)
        txt.tag_configure("locked", font=T.FONT_SEMI, foreground=T.WARN, spacing1=T.SP2)
        txt.tag_configure("p", spacing1=T.SP1, spacing3=T.SP1)
        txt.tag_configure("li", lmargin1=T.SP2, lmargin2=T.SP2 + 16, spacing1=1, spacing3=1)
        txt.tag_configure("code", font=(self.mono, 10), foreground=T.EDITOR["fg"], background=code_bg,
                          lmargin1=0, lmargin2=0, rmargin=0, spacing1=0, spacing3=0,
                          lmargincolor=code_bg)
        txt.tag_configure("codepad", font=(self.mono, 4), background=code_bg, lmargincolor=code_bg,
                          spacing1=0, spacing3=0)
        for tag in ("keyword", "api", "string", "number", "comment"):
            txt.tag_configure("c_" + tag, foreground=T.EDITOR[tag])
        txt.configure(state="disabled")
        self.help_text = txt
        self._help_sig = None

    def _help_on_show(self):
        """Окно справки открыли: показать новый раздел, если он есть, иначе прежний."""
        fresh = D.newly_unlocked(self.world, self.help_seen)
        sid = fresh[0] if fresh else (self.help_selected or D.SECTIONS[0]["id"])
        self.select_help(sid)

    def select_help(self, sid):
        """Открыть раздел справа. Открытый раздел становится просмотренным (бейдж пропадает)."""
        sec = next((s for s in D.help_sections(self.world, self.help_seen) if s["id"] == sid), None)
        if sec is None:
            return
        self.help_selected = sid
        if not sec["locked"]:
            self.help_seen.add(sid)
        self._render_help(sec)
        self._refresh_help()
        self.refresh_menu()

    def _render_help(self, sec):
        txt = self.help_text
        txt.configure(state="normal")
        txt.delete("1.0", "end")
        txt.insert("end", sec["title"] + "\n", "title")
        txt.insert("end", sec["summary"] + "\n", "summary")
        if sec["locked"]:
            txt.insert("end", sec["unlock_hint"] + "\n", "locked")
        else:
            for kind, content in sec["body"]:
                if kind == "p":
                    txt.insert("end", content + "\n", "p")
                elif kind == "list":
                    for item in content:
                        txt.insert("end", "•  " + item + "\n", "li")
                elif kind == "code":
                    txt.insert("end", "\n", "codepad")
                    start = txt.index("end-1c")
                    lines = content.rstrip("\n").split("\n")
                    txt.insert("end", "\n".join("   " + ln for ln in lines) + "\n", "code")
                    self._highlight_code(txt, start, "\n".join("   " + ln for ln in lines))
                    txt.insert("end", "\n", "codepad")
        txt.configure(state="disabled")
        txt.yview_moveto(0)

    _CODE_RE = re.compile(
        r"(?P<comment>#[^\n]*)|(?P<string>\"[^\"\n]*\"|'[^'\n]*')"
        r"|(?P<number>\b\d+(?:\.\d+)?\b)|(?P<word>\b[^\W\d]\w*\b)")

    def _highlight_code(self, txt, start, code):
        """Простая подсветка примеров кода теми же цветами, что и в редакторе."""
        for m in self._CODE_RE.finditer(code):
            kind = m.lastgroup
            if kind == "word":
                word = m.group()
                if keyword.iskeyword(word):
                    kind = "keyword"
                elif word in ("bot", "office"):
                    kind = "api"
                else:
                    continue
            txt.tag_add("c_" + kind, f"{start}+{m.start()}c", f"{start}+{m.end()}c")

    def _refresh_help(self):
        """Замки, бейджи «новое» и выделение в списке разделов: перерисовка только при изменениях."""
        secs = D.help_sections(self.world, self.help_seen)
        sig = (self.help_selected,) + tuple((s["locked"], s["new"]) for s in secs)
        if sig == self._help_sig:
            return
        prev, self._help_sig = self._help_sig, sig
        for i, s in enumerate(secs):
            ui = self.help_rows[s["id"]]
            selected = s["id"] == self.help_selected
            bg = T.ACCENT_SOFT if selected else T.SURFACE_ALT
            for key in ("row", "top", "lock", "title", "hint"):
                ui[key].configure(bg=bg)
            ui["title"].configure(fg=T.MUTED if s["locked"] else T.ACCENT if selected else T.TEXT,
                                  font=T.FONT if s["locked"] else T.FONT_SEMI)
            if s["locked"]:
                ui["lock"].pack(side="left", padx=(0, 6), before=ui["title"])
                ui["hint"].configure(text=s["unlock_hint"])
                ui["hint"].pack(fill="x", pady=(1, 0))
            else:
                ui["lock"].pack_forget()
                ui["hint"].pack_forget()
            if s["new"]:
                ui["badge"].pack(side="right", padx=(T.SP2, 0))
            else:
                ui["badge"].pack_forget()
            # раздел открылся, пока его читали: показать уже с текстом
            if selected and prev is not None and len(prev) == len(sig) and prev[i + 1][0] != s["locked"]:
                self._render_help(s)

    # --------------------------------------------------------------- задания
    def _build_quests(self, win):
        inner = self._scroll_body(self.panels["quests"])
        self.lbl_quests_count = self._section(
            inner, tr("Задания"),
            tr("Выполните цель, и награда сразу придёт на счёт. На место выполненного задания "
               "встанет следующее."), right=(T.FONT, T.MUTED))

        self.quest_box = self._list_box(inner)
        self.quest_cards = []
        for i in range(Q.ACTIVE_COUNT):
            card = tk.Frame(self.quest_box, bg=T.SURFACE_ALT)
            tk.Frame(card, bg=T.ACCENT, width=3).pack(side="left", fill="y")
            body = tk.Frame(card, bg=T.SURFACE_ALT, padx=T.SP3, pady=T.SP3 - 2)
            body.pack(side="left", fill="both", expand=True)
            top = tk.Frame(body, bg=T.SURFACE_ALT)
            top.pack(fill="x")
            title = tk.Label(top, text="", font=T.FONT_SEMI, fg=T.TEXT, bg=T.SURFACE_ALT, anchor="w")
            title.pack(side="left")
            reward = tk.Label(top, text="", font=T.FONT_SEMI, fg=T.MONEY, bg=T.SURFACE_ALT)
            reward.pack(side="right")
            goal = tk.Label(body, text="", font=T.FONT, fg=T.TEXT, bg=T.SURFACE_ALT, anchor="w")
            goal.pack(fill="x", pady=(2, 0))
            hint = autowrap(tk.Label(body, text="", font=T.FONT_SMALL, fg=T.MUTED, bg=T.SURFACE_ALT,
                                     anchor="w", justify="left", wraplength=370))
            hint.pack(fill="x", pady=(1, T.SP2))
            prog = tk.Frame(body, bg=T.SURFACE_ALT)
            prog.pack(fill="x")
            amount = tk.Label(prog, text="", font=T.FONT_SMALL, fg=T.MUTED, bg=T.SURFACE_ALT, anchor="e",
                              width=14)
            amount.pack(side="right", padx=(T.SP2, 0))
            bar = tk.Frame(prog, bg=T.SURFACE_SUNK, height=6)
            bar.pack(side="left", fill="x", expand=True)
            fill = tk.Frame(bar, bg=T.ACCENT, height=6)
            fill.place(x=0, y=0, relheight=1.0, relwidth=0.0)
            self.quest_cards.append({"card": card, "title": title, "reward": reward, "goal": goal,
                                     "hint": hint, "fill": fill, "amount": amount})
        self.lbl_quests_final = tk.Label(inner, text=tr("Все задания выполнены"), font=T.FONT_H2,
                                         fg=T.GOOD, bg=T.SURFACE)

        self.lbl_quests_recent = tk.Label(inner, text=tr("Недавно выполнено"), font=T.FONT_SEMI, fg=T.TEXT,
                                          bg=T.SURFACE, anchor="w")
        self.lbl_quests_recent.pack(fill="x", pady=(T.SP5, T.SP2))
        self.quest_done_rows = []
        for _ in range(3):
            row = tk.Frame(inner, bg=T.SURFACE)
            check = tk.Label(row, text="✓", font=T.FONT_B, fg=T.GOOD, bg=T.SURFACE, width=2, anchor="w")
            check.pack(side="left")
            name = tk.Label(row, text="", font=T.FONT, fg=T.MUTED, bg=T.SURFACE, anchor="w")
            name.pack(side="left")
            rew = tk.Label(row, text="", font=T.FONT_SMALL, fg=T.MUTED, bg=T.SURFACE)
            rew.pack(side="right")
            self.quest_done_rows.append((row, name, rew))
        self.lbl_quests_none = tk.Label(inner, text=tr("Пока ничего: первое задание уже ждёт."),
                                        font=T.FONT_SMALL, fg=T.MUTED, bg=T.SURFACE, anchor="w")

    def _refresh_quests(self):
        w = self.world
        with w.lock:
            qs = w.quests
            active = [(q, qs.value(q)) for q in qs.active()]
            done_ids = list(qs.done)
        done = len(done_ids)
        self._set(self.lbl_quests_count, text=tr("выполнено {done} из {total}", done=done, total=len(Q.QUESTS)))
        if self.panels["quests"].visible:
            self._quests_seen = done
        for i, ui in enumerate(self.quest_cards):
            if i >= len(active):
                if self._shown_values.get(("qcard", i)) is not None:
                    ui["card"].pack_forget()
                    self._shown_values[("qcard", i)] = None
                continue
            q, val = active[i]
            if self._shown_values.get(("qcard", i)) != q["id"]:
                self._shown_values[("qcard", i)] = q["id"]
                ui["card"].pack(fill="x", pady=(0 if i == 0 else 1, 0))
                ui["title"].configure(text=q["title"])
                ui["reward"].configure(text=f"+{money_str(q['reward'])}")
                ui["goal"].configure(text=Q.describe(q))
                ui["hint"].configure(text=q["hint"])
            frac = max(0.0, min(1.0, val / q["target"]))
            if self._shown_values.get(("qfill", i)) != round(frac, 3):
                self._shown_values[("qfill", i)] = round(frac, 3)
                ui["fill"].place_configure(relwidth=frac)
            shown = min(val, q["target"])
            if q["kind"] == "income":
                self._set(ui["amount"], text=f"{money_str(shown)} / {money_str(q['target'])}")
            else:
                self._set(ui["amount"], text=f"{shown} / {q['target']}")
        final = not active
        if self._shown_values.get("qfinal", False) != final:
            self._shown_values["qfinal"] = final
            if final:
                self.quest_box.pack_forget()
                self.lbl_quests_final.pack(fill="x", pady=T.SP4, before=self.lbl_quests_recent)
            else:
                self.lbl_quests_final.pack_forget()
                self.quest_box.pack(fill="x", before=self.lbl_quests_recent)

        recent = tuple(reversed(done_ids[-3:]))
        if self._shown_values.get("qdone") != recent:
            self._shown_values["qdone"] = recent
            for i, (row, name, rew) in enumerate(self.quest_done_rows):
                row.pack_forget()
                if i < len(recent):
                    q = Q.QUEST_BY_ID[recent[i]]
                    name.configure(text=q["title"])
                    rew.configure(text=f"+{money_str(q['reward'])}")
                    row.pack(fill="x", pady=1)
            if recent:
                self.lbl_quests_none.pack_forget()
            else:
                self.lbl_quests_none.pack(fill="x")

    # --------------------------------------------------------------- карьера
    def _build_career(self, win):
        inner = self._scroll_body(self.panels["career"])
        self._section(inner, tr("Путь к вершине"),
                      tr("Каждый новый ранг даёт +10% к доходу навсегда и новый вид офиса."))
        box = self._list_box(inner)
        self.rank_rows = []
        for i, (need, name) in enumerate(C.RANKS):
            row = tk.Frame(box, bg=T.SURFACE_ALT, padx=T.SP3, pady=T.SP2)
            row.pack(fill="x", pady=(0 if i == 0 else 1, 0))
            mark = tk.Label(row, text="", font=T.FONT_B, bg=T.SURFACE_ALT, width=2, anchor="w")
            mark.pack(side="left")
            lbl = tk.Label(row, text=name, font=T.FONT_SEMI, fg=T.TEXT, bg=T.SURFACE_ALT, anchor="w")
            lbl.pack(side="left")
            price = tk.Label(row, text=money_str(need), font=T.FONT, fg=T.MUTED, bg=T.SURFACE_ALT)
            price.pack(side="right")
            self.rank_rows.append((row, mark, lbl, price))

        tk.Label(inner, text=tr("Статистика"), font=T.FONT_H2, fg=T.TEXT, bg=T.SURFACE,
                 anchor="w").pack(fill="x", pady=(T.SP5, T.SP2))
        grid = tk.Frame(inner, bg=T.SURFACE)
        grid.pack(fill="x")
        grid.columnconfigure(1, weight=1)
        names = [tr("Всего заработано"), tr("Задач сдано"), tr("Ботов"), tr("Столов"), tr("Множитель дохода"),
                 tr("Скорость ходьбы"), tr("Скорость работы"), tr("Задача каждые")]
        self.stat_labels = []
        for i, n in enumerate(names):
            tk.Label(grid, text=n, font=T.FONT, fg=T.MUTED, bg=T.SURFACE, anchor="w").grid(
                row=i, column=0, sticky="w", pady=2)
            v = tk.Label(grid, text="", font=T.FONT_SEMI, fg=T.TEXT, bg=T.SURFACE, anchor="e")
            v.grid(row=i, column=1, sticky="e", pady=2)
            self.stat_labels.append(v)

        tk.Frame(inner, bg=T.BORDER, height=1).pack(fill="x", pady=(T.SP4, T.SP3))
        Pill(inner, tr("Сбросить прогресс"), self.reset_progress, kind="danger", height=32).pack(
            anchor="w", pady=(T.SP4, 0))

    def _refresh_career(self):
        w = self.world
        last = len(C.RANKS) - 1
        for i, (row, mark, lbl, price) in enumerate(self.rank_rows):
            current = i == w.rank_index
            bg = T.ACCENT_SOFT if current else T.SURFACE_ALT
            if i < w.rank_index or (current and i == last):
                m, mfg = "✓", T.GOOD
            elif current:
                m, mfg = "●", T.ACCENT
            else:
                m, mfg = "○", T.FAINT
            self._set(row, bg=bg)
            self._set(mark, text=m, fg=mfg, bg=bg)
            self._set(lbl, fg=T.ACCENT if current else T.TEXT, bg=bg)
            self._set(price, bg=bg)
        fast_pct = (w.fast_delivered / w.delivered * 100) if w.delivered else 0
        values = [money_str(w.total_earned),
                  tr("{n}  (быстро {pct:.0f}%)", n=w.delivered, pct=fast_pct),
                  f"{len(w.bots)}",
                  tr("{n} из {max}", n=len(w.desks), max=len(C.DESK_SLOTS)),
                  f"×{w.income_mult:.2f}",
                  f"×{w.move_mult:.2f}",
                  f"×{w.work_mult:.2f}",
                  tr("{n:.1f} с", n=w.spawn_interval / C.TICKS_PER_SEC)]
        for lbl, v in zip(self.stat_labels, values):
            self._set(lbl, text=v)

    # ------------------------------------------------------------ обновления
    def _refresh_top(self):
        w = self.world
        d = self.desk
        self._set_item(self.hud_money, text=money_str(w.money))
        self._set_item(self.hud_income, text=money_str(w.income_per_minute()))
        n_in = len(w.inbox)
        self._set_item(self.hud_inbox, text=f"{n_in} / {w.inbox_capacity}",
                       fill=T.WARN if n_in >= w.inbox_capacity else T.TEXT)
        ri = w.rank_index
        bonus = int(round((w.income_mult - 1) * 100))
        self._set_item(self.hud_rank, text=C.RANKS[ri][1])
        self._set_item(self.hud_bonus, text=tr("+{bonus}% к доходу", bonus=bonus) if bonus else "")
        if ri + 1 < len(C.RANKS):
            lo, (hi, nxt) = C.RANKS[ri][0], C.RANKS[ri + 1]
            frac = max(0.0, min(1.0, (w.total_earned - lo) / (hi - lo)))
            self._set_item(self.hud_next, text=tr("до «{name}»: {money}", name=nxt, money=money_str(hi)))
        else:
            frac = 1.0
            self._set_item(self.hud_next, text=tr("Вершина карьеры"))
        self._place_stats()          # окна могли открыть, закрыть или передвинуть
        hx, hy = self._stats_xy
        x0, x1 = self.hud_bar_x
        bar_end = round(x0 + (x1 - x0) * frac)
        if self._shown_values.get("bar") != bar_end:
            self._shown_values["bar"] = bar_end
            y = hy + self.hud_bar_y
            d.coords(self.hud_bar, hx + x0, y, hx + bar_end, y)
            d.itemconfigure(self.hud_bar, state="normal" if frac > 0.01 else "hidden")
        running = self.runner.running
        if self.debugger.paused:
            self.state_pill.set(text=tr("●  Пауза  ·  F6 продолжить") if running else tr("●  Пауза при запуске"),
                                kind="paused")
            self.btn_run.set(text=tr("■  Остановить") if running else tr("▶  Запустить"),
                             kind="danger" if running else "primary")
        elif running:
            name = self.running_script or ""
            if len(name) > 12:
                name = name[:11] + "…"
            self.state_pill.set(text=tr("●  Работает: {name}", name=name), kind="on")
            self.btn_run.set(text=tr("■  Остановить"), kind="danger")
        else:
            self.state_pill.set(text=tr("●  Остановлена"), kind="idle")
            self.btn_run.set(text=tr("▶  Запустить"), kind="primary")
        for name, cw in self.scripts.items():
            on = running and name == self.running_script
            if self._shown_values.get(("run", cw)) != on:
                self._shown_values[("run", cw)] = on
                cw.set_running(on)

    def _refresh_all(self):
        self._refresh_top()
        self._refresh_shop()
        self._refresh_career()
        self._refresh_quests()
        self.refresh_menu()

    # ------------------------------------------------------------- управление
    def run_code(self, cw=None):
        """Запустить код окна `cw` (по умолчанию окна, где печатали последним) на всех ботах."""
        if cw is None or cw.script not in self.scripts:
            cw = self.active_code if self.active_code and self.active_code.script in self.scripts \
                else self.scripts[MAIN_SCRIPT]
        for other in self.scripts.values():
            other.editor.clear_error()
        modules = {n: c.editor.get() for n, c in self.scripts.items()}
        self.running_script = cw.script
        self.runner.start(cw.editor.get(), modules, name=cw.script)
        self._refresh_top()
        return "break"

    def stop_code(self):
        self.runner.stop()
        self._refresh_top()
        return "break"

    def _refresh_debug(self):
        """Отладчик: строка выбранного бота в окне кода, кнопки и подпись панели отладки."""
        st = self.debugger.poll()
        self.debugger.apply(st, {name: cw.editor for name, cw in self.scripts.items()})
        self.debug_bar.refresh(st)
        paused = st.paused
        if self._shown_values.get("paused") != paused:
            self._shown_values["paused"] = paused
            self._refresh_top()

    # ---------------------------------------------------------- игровой цикл
    def loop(self):
        self.runner.ui_begin()          # Tk отпускает интерпретатор на каждом вызове: пусть боты подождут кадр
        started = now = time.perf_counter()
        self.acc += min(250.0, (now - self.last_time) * 1000)
        self.last_time = now
        frozen = False
        while self.acc >= C.TICK_MS:
            # на паузе отладчика мир стоит: боты ждут шага, таймеры команд не идут
            if self.debugger.world_should_tick():
                self.world.step()
            else:
                frozen = True
            self.acc -= C.TICK_MS

        # на паузе рисуем мир ровно на последнем тике, иначе боты дрожат между двумя кадрами
        self._draw(1.0 if frozen or not self.debugger.world_should_tick()
                   else min(1.0, self.acc / C.TICK_MS))
        self._drain_log()
        self.frame_no += 1
        if self.frame_no % 2 == 0:
            self._refresh_debug()
        if self.frame_no % 3 == 0:
            self._refresh_top()
        if self.frame_no % 10 == 0:
            if self.panels["shop"].visible:
                self._refresh_shop()
            if self.panels["career"].visible:
                self._refresh_career()
            if self.panels["quests"].visible:
                self._refresh_quests()
            if self.panels["help"].visible:
                self._refresh_help()
            self.refresh_menu()
            self._update_hover()
        # кадры идут по расписанию, а не «через 33 мс после конца прошлого»: так не копятся
        # время отрисовки окна и грубый (около 15 мс) таймер Windows
        self._next_frame = max(self._next_frame + FRAME_MS / 1000, started)
        delay = (self._next_frame - time.perf_counter()) * 1000
        self._schedule("loop", max(1, int(delay)), self.loop)
        self.runner.ui_end(self._next_frame)

    # --------------------------------------------------------------- наведение
    def _on_desk_motion(self, e):
        self.mouse_xy = (e.x, e.y)
        if not self._pan:
            self._pick_cell(e.x, e.y)

    def _pick_cell(self, sx, sy):
        """Клетка под точкой рабочего стола: экран -> картинка офиса -> клетка."""
        cell = R.cell_at(*self.screen_to_image(sx, sy))
        if cell != self.hover_cell:
            self.hover_cell = cell
            if cell is None:
                self._show_hover_pill(False)
            self._update_hover()

    def _clear_hover(self):
        self.mouse_xy = None
        self.hover_cell = None
        self._show_hover_pill(False)

    def _show_hover_pill(self, on):
        if self._shown_values.get("hoverpill") != on:
            self._shown_values["hoverpill"] = on
            self.desk.itemconfigure("hoverpill", state="normal" if on else "hidden")

    def _update_hover(self):
        if not self.hover_cell:
            return
        x, y = self.hover_cell
        w = self.world
        what = tr("пол")
        thing = w.thing_at(x, y)
        if thing is None:
            if (x, y) in w.free_slots():
                what = tr("место под новый стол")
        elif thing[0] == "inbox":
            what = tr("«Входящие»: bot.take()")
        elif thing[0] == "outbox":
            what = tr("«Отправка»: bot.deliver()")
        elif thing[0] == "coffee":
            what = tr("кофемашина: bot.drink()")
        elif thing[0] == "desk":
            what = tr("стол «{kind}»: bot.work()", kind=w.desks[thing[1]].kind)
        else:
            what = C.DECOR_BY_KEY[w.decor[thing[1]]["key"]]["title"]
        bots = [str(b.id) for b in w.bots if (b.x, b.y) == (x, y)]
        extra = tr("   ·   боты: {bots}", bots=', '.join(bots)) if bots else ""
        self._set_item(self.hud_hover, text=tr("Клетка ({x}, {y}) — {what}{extra}", x=x, y=y, what=what, extra=extra))
        self._show_hover_pill(True)

    # --------------------------------------------------------------- отрисовка
    def _draw(self, frac):
        """Офис через камеру: рисуем картинку как есть, вырезаем видимую часть и масштабируем
        её сразу до размера на экране. Всё за краями картинки это фон рабочего стола T.CANVAS."""
        w = self.world
        with w.lock:
            img = self.renderer.render(w, frac, self.hover_cell)
        ww, wh = self._ws
        z = self.cam_z
        ox, oy = self._cam_origin()
        x0, y0 = max(0, math.floor(ox)), max(0, math.floor(oy))
        x1, y1 = min(ww, math.ceil(ox + R.WIDTH * z)), min(wh, math.ceil(oy + R.HEIGHT * z))
        d = self.desk
        view = (ox, oy, z)
        # Камера стоит: обновляем только плитки, под которыми картинка поменялась.
        # Новая картинка в показанной PhotoImage стоит Tk ~7 нс на пиксель, на весь экран
        # это половина кадра, а меняются обычно боты и часы.
        diff = None
        if view == self._view and self._prev_img is not None:
            diff = ImageChops.difference(img, self._prev_img)
        self._prev_img, self._view = img, view

        need = {}
        if x1 - x0 >= 2 and y1 - y0 >= 2:
            for j in range(y0 // TILE, (y1 - 1) // TILE + 1):
                for i in range(x0 // TILE, (x1 - 1) // TILE + 1):
                    sx, sy = max(x0, i * TILE), max(y0, j * TILE)
                    need[(i, j)] = (sx, sy, min(x1, (i + 1) * TILE) - sx, min(y1, (j + 1) * TILE) - sy)
        for key in [k for k in self._tiles if k not in need]:
            d.delete(self._tiles.pop(key)[0])
        for key, rect in need.items():
            sx, sy, tw, th = rect
            box = (max(0.0, (sx - ox) / z), max(0.0, (sy - oy) / z),
                   min(float(R.WIDTH), (sx + tw - ox) / z), min(float(R.HEIGHT), (sy + th - oy) / z))
            tile = self._tiles.get(key)
            fresh = tile is None or tile[2] != rect
            if not fresh and diff is not None:
                # 2 px запаса: билинейный фильтр берёт и соседние пиксели
                probe = (max(0, int(box[0]) - 2), max(0, int(box[1]) - 2),
                         min(R.WIDTH, math.ceil(box[2]) + 2), min(R.HEIGHT, math.ceil(box[3]) + 2))
                if not diff.crop(probe).getbbox():
                    continue
            out = img.resize((tw, th), Image.BILINEAR, box=box)
            if fresh:
                photo = ImageTk.PhotoImage(out, master=self.root)
                if tile is None:
                    item = d.create_image(sx, sy, anchor="nw", image=photo, tags=("world",))
                    d.tag_lower(item)
                else:
                    item = tile[0]
                    d.coords(item, sx, sy)
                    d.itemconfigure(item, image=photo)
                self._tiles[key] = [item, photo, rect]
            else:
                tile[1].paste(out)


def run():
    i18n.default = i18n.pick(i18n.system_locale())
    i18n.apply(Settings(default_path(SAVE_PATH))["language"])       # выбирают его в настройках Qt-версии
    root = tk.Tk()
    try:
        root.state("zoomed")          # Windows: на весь экран
    except tk.TclError:
        pass
    App(root)
    root.mainloop()
