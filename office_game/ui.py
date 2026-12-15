"""Интерфейс игры: одно главное окно с офисом, поверх него полупрозрачные плавающие окна
(сколько угодно окон кода, Вывод, Магазин, Задания, Карьера, Справка). Окна двигаются за заголовок,
растягиваются за правый нижний угол и закрываются крестиком."""

import json
import keyword
import os
import queue
import sys
import time
import tkinter as tk
from tkinter import messagebox, ttk

from PIL import Image, ImageDraw, ImageTk

from . import config as C
from . import quests as Q
from . import render as R
from .docs import DEFAULT_CODE, HELP_TEXT
from .editor import CodeEditor
from .engine import World
from .render import Renderer
from .scripting import ScriptRunner

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAVE_PATH = os.path.join(ROOT_DIR, "save.json")

DESK = "#14161c"         # рабочий стол под офисом
DOT = "#22262f"          # точки сетки на рабочем столе
BG = "#1b1e26"
PANEL = "#262a35"
PANEL2 = "#2e3340"
TITLE = "#323848"
TITLE_ACTIVE = "#3d4559"
BORDER = "#4a5266"
TEXT = "#e6e6e6"
MUTED = "#9aa3b5"
ACCENT = "#ffcc4d"
GOOD = "#4cc27a"
BAD = "#ff6b6b"

FONT = ("Segoe UI", 10)
FONT_B = ("Segoe UI", 10, "bold")
FONT_SMALL = ("Segoe UI", 8)

LOG_COLORS = {"info": MUTED, "warn": "#e0b050", "error": BAD, "print": TEXT,
              "rank": ACCENT, "buy": "#7dd3fc", "quest": "#7dd3fc"}

# окно: (подпись, клавиша, виртуальный код клавиши Windows, символы в EN/RU раскладке)
PANELS = {
    "code":   ("Код",     "C", 67, "cс"),
    "output": ("Вывод",   "O", 79, "oщ"),
    "shop":   ("Магазин", "M", 77, "mь"),
    "quests": ("Задания", "Q", 81, "qй"),
    "career": ("Карьера", "K", 75, "kл"),
    "help":   ("Справка", "H", 72, "hр"),
}

MAIN_SCRIPT = "main"     # главное окно кода; остальные подключаются из него через import
NEW_SCRIPT_CODE = '''# Окно «{name}». Кнопка ▶ в заголовке запускает этот код на всех ботах.
# А ещё его можно подключить из другого окна:
#     import {name}
#     {name}.привет()

def привет():
    bot.say("Привет из окна {name}!")
'''

GAP = 12                 # отступ окон от краёв и друг от друга
HUD_H = 104              # высота блока с деньгами и рангом в левом верхнем углу
DEFAULT_SIZE = (1360, 860)
FRAME_MS = 33            # кадр раз в 33 мс: около 30 кадров в секунду
WINDOW_ALPHA = 0.86      # непрозрачность окон; активное окно чуть плотнее

# На Windows окна это отдельные полупрозрачные окна без рамки поверх главного.
# В других системах прозрачность без композитора не работает, там окна встроены в главное.
FLOATING = sys.platform == "win32"


def money_str(v):
    return f"${v:,.0f}".replace(",", " ")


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


class Panel:
    """Плавающее окно: заголовок для перетаскивания, крестик, уголок для изменения размера."""

    MIN_W, MIN_H = 280, 140

    def __init__(self, app, name, title, width, height, key=None):
        self.app = app
        self.name = name
        self.key = key
        self.x = self.y = 0
        self.w, self.h = width, height
        self.placed = False
        self._shown = False
        self._owned = False
        self._drag = None
        self.active = False

        if FLOATING:
            self.top = tk.Toplevel(app.root, bg=BORDER, padx=1, pady=1)
            self.top.withdraw()
            self.top.overrideredirect(True)
            self.top.bind("<Key>", app._on_key)
            self.top.bind("<Escape>", app._on_escape)
        else:
            self.top = tk.Frame(app.desk, bg=BORDER, padx=1, pady=1)
        self.frame = self.top

        self.bar = tk.Frame(self.top, bg=TITLE, height=28)
        self.bar.pack(fill="x")
        self.bar.pack_propagate(False)
        self.lbl_title = tk.Label(self.bar, text="", font=FONT_B, fg=TEXT, bg=TITLE, padx=8)
        self.lbl_title.pack(side="left")
        self.set_title(title)
        self.bar_widgets = [self.bar, self.lbl_title]
        close = self.bar_button("✕", self.hide, MUTED, hover="#a34848")
        close.pack(side="right", fill="y")
        for wdg in (self.bar, self.lbl_title):
            wdg.bind("<ButtonPress-1>", self._drag_start)
            wdg.bind("<B1-Motion>", self._drag_move)
            wdg.bind("<ButtonRelease-1>", lambda e: setattr(self, "_drag", None))

        self.body = tk.Frame(self.top, bg=PANEL2)
        self.body.pack(fill="both", expand=True)
        self.win = self.body          # сюда строится содержимое окна

        grip = tk.Label(self.top, text="◢", font=("Segoe UI", 9), fg=MUTED, bg=PANEL2,
                        cursor="size_nw_se", padx=0, pady=0, borderwidth=0)
        grip.place(relx=1.0, rely=1.0, anchor="se")
        grip.bind("<ButtonPress-1>", self._resize_start)
        grip.bind("<B1-Motion>", self._resize_move)
        grip.bind("<ButtonRelease-1>", lambda e: setattr(self, "_drag", None))
        self.grip = grip

    def set_title(self, title):
        self.title = title
        self.lbl_title.configure(text=f"{title}  [{self.key}]" if self.key else title)

    def bar_button(self, text, cmd, fg, hover=BORDER, font=FONT_B):
        """Кнопка в заголовке окна."""
        b = tk.Label(self.bar, text=text, font=font, fg=fg, bg=TITLE, padx=8, cursor="hand2")
        b.bind("<Button-1>", lambda e: cmd())
        b.bind("<Enter>", lambda e: b.configure(bg=hover))
        b.bind("<Leave>", lambda e: b.configure(bg=self.bar["bg"]))
        self.bar_widgets.append(b)
        return b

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
        col = TITLE_ACTIVE if active else TITLE
        for wdg in self.bar_widgets:
            wdg.configure(bg=col)
        self.top.configure(bg=ACCENT if active else BORDER)
        self.apply_alpha()

    def apply_alpha(self):
        if FLOATING:
            a = self.app.alpha
            self.top.attributes("-alpha", min(1.0, a + 0.1) if self.active else a)

    def destroy(self):
        self._shown = False
        self.top.destroy()

    def _apply(self):
        self.clamp()
        if not self._shown:
            return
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

        self.btn_run = self.bar_button("▶", lambda: app.run_code(self), GOOD, hover="#2f7d4f")
        self.btn_run.pack(side="left", after=self.lbl_title)
        self.btn_stop = self.bar_button("■", app.stop_code, BAD, hover="#8a3a3a")
        self.btn_stop.pack(side="left", after=self.btn_run)
        self.lbl_state = tk.Label(self.bar, text="", font=FONT_SMALL, fg=GOOD, bg=TITLE)
        self.lbl_state.pack(side="left", padx=6)
        self.bar_widgets.append(self.lbl_state)
        self.bar_button("?", lambda: app.panels["help"].show(), MUTED).pack(side="right")
        if main:
            self.bar_button("пример", app._restore_example, MUTED, font=FONT_SMALL).pack(side="right")
        else:
            self.bar_button("удалить", lambda: app.delete_script(self), MUTED, hover="#8a3a3a",
                            font=FONT_SMALL).pack(side="right")
            self.lbl_title.bind("<Double-Button-1>", lambda e: self._start_rename())

        self.editor = CodeEditor(self.body)
        self.editor.pack(fill="both", expand=True)
        self.editor.set(code)
        self.editor.text.bind("<Control-Return>", lambda e: (app.run_code(self), "break")[1])
        self.editor.text.bind("<FocusIn>", lambda e: setattr(app, "active_code", self), add="+")
        self.hint = tk.Label(self.body, text="", font=FONT_SMALL, fg=MUTED, bg=PANEL2, pady=3, anchor="w", padx=8)
        self.hint.pack(fill="x")
        self._update_hint()

    def _update_hint(self):
        if self.script == MAIN_SCRIPT:
            text = "▶ запустить на всех ботах   Ctrl+Enter: то же   Ctrl+N: новое окно   Esc: скрыть"
        else:
            text = f"Подключить в другом окне: import {self.script}   •   двойной щелчок по названию: переименовать"
        self.hint.configure(text=text)

    def focus(self):
        if FLOATING:
            self.top.focus_force()
        self.editor.text.focus_set()

    def set_running(self, running):
        self.lbl_state.configure(text="● работает" if running else "")

    # ----------------------------------------------------- переименование
    def _start_rename(self):
        entry = tk.Entry(self.bar, font=FONT_B, bg=DESK, fg=TEXT, insertbackground=TEXT, relief="flat", width=14)
        entry.insert(0, self.script)
        entry.select_range(0, "end")
        entry.place(in_=self.lbl_title, x=0, y=0, relwidth=1, relheight=1, width=40)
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


class App:
    def __init__(self, root):
        self.root = root
        self.logq = queue.Queue()
        self.consoles = []
        save = self._load_save() or {}
        self.world = World(save or None, log=self.log)
        self.runner = ScriptRunner(self.world, self.log)
        self.last_time = time.perf_counter()
        self.acc = 0.0
        self.frame_no = 0
        self.hover_cell = None
        self.world_xy = (0, 0)
        self.active_panel = None
        self.active_code = None
        self.running_script = None
        self._ws = (DEFAULT_SIZE[0], DEFAULT_SIZE[1] - 44)
        self._shown_values = {}      # что уже показано в надписях, чтобы не трогать Tk зря
        self._pattern_job = None
        self._next_frame = time.perf_counter()
        self.alpha = WINDOW_ALPHA
        self._quests_seen = None     # сколько заданий было выполнено, когда окно «Задания» видели

        root.title("Бот-Офис")
        root.configure(bg=DESK)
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
        self.panels["output"] = Panel(self, "output", "Вывод", R.WIDTH, 190, key="O")
        self.panels["shop"] = Panel(self, "shop", "Магазин", 520, 640, key="M")
        self.panels["quests"] = Panel(self, "quests", "Задания", 440, 540, key="Q")
        self.panels["career"] = Panel(self, "career", "Карьера", 440, 600, key="K")
        self.panels["help"] = Panel(self, "help", "Справка", 640, 680, key="H")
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
        root.bind_all("<ButtonPress-1>", self._raise_clicked, add="+")
        root.bind_all("<MouseWheel>", self._on_wheel, add="+")
        root.bind("<Key>", self._on_key)
        root.bind("<Escape>", self._on_escape)
        root.bind("<Configure>", self._on_root_move, add="+")
        root.protocol("WM_DELETE_WINDOW", self.on_close)

        self.log("Добро пожаловать в Бот-Офис!", "rank")
        self.log("Кнопка ▶ в заголовке окна кода запускает его код, ■ останавливает. "
                 "«＋ Окно кода» или Ctrl+N: ещё одно окно.", "info")
        self.log("Окна можно таскать за заголовок и растягивать за правый нижний угол.", "info")
        self.log("Загляните в «Задания» (клавиша Q): там цели с денежными наградами.", "quest")

        # окна: как были при выходе, а в первый раз Код и Вывод
        layout = save.get("layout", {})
        opened = [n for n, p in self.panels.items() if n in layout and p.restore(layout[n])]
        if not layout:
            opened = ["output", "code"]
        if FLOATING:
            root.update_idletasks()      # чтобы окна встали на места относительно главного
        for name in opened:
            self.panels[name].show(focus=False)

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
        try:
            with open(SAVE_PATH, encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            return None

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
            out.insert(0, (MAIN_SCRIPT, save.get("code", DEFAULT_CODE)))
        return out

    def save(self):
        data = self.world.to_save()
        data["code"] = self.editor.get()
        data["scripts"] = [[n, cw.editor.get()] for n, cw in self.scripts.items()]
        data["layout"] = {n: p.layout() for n, p in self.panels.items() if p.placed}
        tmp = SAVE_PATH + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
        os.replace(tmp, SAVE_PATH)

    def _save_cmd(self):
        try:
            self.save()
            self.log("Игра сохранена", "info")
        except OSError as e:
            self.log(f"Не удалось сохранить: {e}", "error")
        return "break"

    def autosave(self):
        try:
            self.save()
        except OSError:
            pass
        self._schedule("autosave", 20_000, self.autosave)

    def on_close(self):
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
        if not messagebox.askyesno("Сброс прогресса",
                                   "Начать игру заново? Деньги, улучшения и ранг пропадут.\n"
                                   "Ваш код останется.", parent=self.root):
            return
        self.runner.stop(quiet=True)
        self.world = World(None, log=self.log)
        self.runner = ScriptRunner(self.world, self.log)
        self.var_infinite.set(False)
        self._quests_seen = None
        self.save()
        self.log("Прогресс сброшен. Начинаем с гаража!", "rank")

    # ------------------------------------------------------------------ лог
    def log(self, text, kind="info", line=None, script=None):
        self.logq.put((text, kind, line, script))

    def _make_console(self, parent, height):
        con = tk.Text(parent, height=height, bg=DESK, fg=TEXT, font=("Consolas", 10),
                      relief="flat", wrap="word", state="disabled", padx=8, pady=6,
                      highlightthickness=0, borderwidth=0)
        for k, col in LOG_COLORS.items():
            con.tag_configure(k, foreground=col)
        self.consoles.append(con)
        return con

    def _drain_log(self):
        items = []
        while True:
            try:
                items.append(self.logq.get_nowait())
            except queue.Empty:
                break
        if not items:
            return
        for con in self.consoles:
            con.configure(state="normal")
            for text, kind, _, _ in items:
                con.insert("end", text + "\n", kind)
            lines = int(con.index("end-1c").split(".")[0])
            if lines > 600:
                con.delete("1.0", f"{lines - 500}.0")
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
        s.configure("Vertical.TScrollbar", background=PANEL, troughcolor=BG, bordercolor=BG, arrowcolor=MUTED)

    def _button(self, parent, text, cmd, bg="#3a4152", fg=TEXT, **kw):
        return tk.Button(parent, text=text, command=cmd, bg=bg, fg=fg, activebackground=kw.pop("abg", "#4a5266"),
                         activeforeground=TEXT, relief="flat", font=kw.pop("font", FONT_B),
                         padx=kw.pop("padx", 10), pady=kw.pop("pady", 5),
                         cursor="hand2", borderwidth=0, **kw)

    # ------------------------------------------------------- главное окно
    def _build_main(self):
        root = self.root

        # верхняя полоса: кнопки окон
        top = tk.Frame(root, bg=PANEL, padx=8, pady=6)
        top.pack(side="top", fill="x")
        self.menu_buttons = {}
        for name, (title, key, _, _) in PANELS.items():
            b = self._button(top, f"{title}  {key}", lambda n=name: self.panels[n].toggle(), padx=12)
            b.pack(side="left", padx=(0, 4))
            self.menu_buttons[name] = b
            if name == "code":
                self._button(top, "＋ Окно кода", self.new_script, padx=10).pack(side="left", padx=(0, 4))
                mb = tk.Menubutton(top, text="Окна ▾", font=FONT_B, bg="#3a4152", fg=TEXT, relief="flat",
                                   activebackground="#4a5266", activeforeground=TEXT, padx=10, pady=5,
                                   cursor="hand2", borderwidth=0)
                mb.menu = tk.Menu(mb, tearoff=False, bg=PANEL, fg=TEXT, activebackground="#55638a",
                                  activeforeground=TEXT, font=FONT, postcommand=self._fill_windows_menu)
                mb.configure(menu=mb.menu)
                mb.pack(side="left", padx=(0, 16))
                self.windows_menu = mb.menu

        self.lbl_state = tk.Label(top, text="", font=FONT_B, bg=PANEL)
        self.lbl_state.pack(side="right", padx=6)

        # рабочий стол: офис и плавающие окна поверх
        self.desk = tk.Canvas(root, bg=DESK, highlightthickness=0)
        self.desk.pack(fill="both", expand=True)
        self.desk.bind("<Configure>", self._on_resize)

        self.renderer = Renderer()
        self.photo = ImageTk.PhotoImage(Image.new("RGB", (R.WIDTH, R.HEIGHT), DESK), master=root)
        self.world_item = self.desk.create_image(0, 0, anchor="nw", image=self.photo, tags="world")
        self.desk.create_rectangle(0, 0, 0, 0, outline=BORDER, tags="frame")
        self.desk.tag_bind("world", "<Motion>", self._on_hover)
        self.desk.tag_bind("world", "<Leave>", lambda e: self._clear_hover())

        # сводка в левом верхнем углу
        d = self.desk
        x, y = GAP, GAP
        d.create_rectangle(x, y, x + 300, y + HUD_H - GAP, fill=BG, outline=BORDER, tags="hud")
        self.hud_money = d.create_text(x + 14, y + 8, anchor="nw", text="", fill=ACCENT,
                                       font=("Segoe UI", 20, "bold"), tags="hud")
        self.hud_income = d.create_text(x + 14, y + 42, anchor="nw", text="", fill=GOOD, font=FONT, tags="hud")
        self.hud_rank = d.create_text(x + 14, y + 62, anchor="nw", text="", fill=TEXT, font=FONT_B, tags="hud")
        d.create_rectangle(x + 14, y + 82, x + 286, y + 86, fill=DESK, outline="", tags="hud")
        self.hud_bar = d.create_rectangle(x + 14, y + 82, x + 14, y + 86, fill=ACCENT, outline="", tags="hud")
        self.hud_bar_x = (x + 14, x + 286)
        self.hud_next = d.create_text(x + 286, y + 62, anchor="ne", text="", fill=MUTED, font=FONT_SMALL,
                                      tags="hud")
        self.hud_hover = d.create_text(0, 0, anchor="sw", text="Наведите мышь на клетку офиса",
                                       fill=MUTED, font=FONT_SMALL)
        self._layout_desk()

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
        self._layout_desk(pattern=False)
        # сетку перерисовываем, когда окно перестанут тянуть
        if self._pattern_job:
            self.root.after_cancel(self._pattern_job)
        self._pattern_job = self.root.after(120, self._draw_pattern)
        for p in getattr(self, "panels", {}).values():
            p._apply()

    def _draw_pattern(self):
        """Сетка точек на рабочем столе. Это одна картинка, а не тысячи фигур на холсте:
        с фигурами Tk перебирал их все на каждом кадре, и офис перерисовывался в 10 раз дольше."""
        self._pattern_job = None
        ww, wh = self._ws
        img = Image.new("RGB", (ww, wh), DESK)
        ImageDraw.Draw(img).point([(x, y) for x in range(GAP, ww, 24) for y in range(GAP, wh, 24)], fill=DOT)
        self.pattern_photo = ImageTk.PhotoImage(img, master=self.root)
        d = self.desk
        d.delete("dots")
        d.create_image(0, 0, anchor="nw", image=self.pattern_photo, tags="dots")
        d.tag_lower("dots")

    def _layout_desk(self, pattern=True):
        ww, wh = self._ws
        d = self.desk
        if pattern:
            self._draw_pattern()
        # офис правее окна кода, если хватает места, иначе по центру
        code_right = GAP + self.code_width() + GAP
        x = (ww - R.WIDTH) // 2
        if ww - code_right - GAP >= R.WIDTH:
            x = code_right + (ww - code_right - R.WIDTH) // 2
        y = max(GAP, min(HUD_H, (wh - R.HEIGHT) // 2 - 80))
        self.world_xy = (x, y)
        d.coords(self.world_item, x, y)
        d.coords("frame", x - 1, y - 1, x + R.WIDTH, y + R.HEIGHT)
        d.coords(self.hud_hover, x, y + R.HEIGHT + 18)
        d.tag_raise("hud")

    def code_width(self):
        """Окно кода занимает место слева от офиса, но не уже 420 px."""
        return max(420, min(620, self._ws[0] - R.WIDTH - 3 * GAP))

    def default_rect(self, panel, w, h):
        """Где окно появляется в первый раз."""
        ww, wh = self._ws
        wx, wy = self.world_xy
        if panel.name == "code":
            return GAP, HUD_H + GAP, self.code_width(), wh - HUD_H - 2 * GAP
        if isinstance(panel, CodeWindow):
            # новые окна кода лесенкой справа от главного
            n = list(self.scripts).index(panel.script)
            step = 32 * ((n - 1) % 8)
            x = min(ww - w - GAP, GAP + self.code_width() + GAP + step)
            return x, HUD_H + GAP + step, w, min(h, wh - HUD_H - 2 * GAP - step)
        if panel.name == "output":
            top = wy + R.HEIGHT + 28
            if wh - top - GAP >= 120:
                return wx, top, R.WIDTH, wh - top - GAP
            return ww - w - GAP, wh - h - GAP, w, h
        return ww - w - GAP, GAP, w, min(h, wh - 2 * GAP)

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
        if not isinstance(e.widget, str) and self._panel_of(e.widget) is self.panels["shop"]:
            self.shop_canvas.yview_scroll(int(-e.delta / 120), "units")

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
        for name, b in self.menu_buttons.items():
            title, key, _, _ = PANELS[name]
            active = self.panels[name].visible
            text = f"{title}  {key}"
            fg = TEXT
            if name == "shop" and self._can_buy_something():
                text += "  •"
                fg = "#7dff9b"
            if name == "quests":
                done = len(self.world.quests.done)
                if active or self._quests_seen is None:
                    self._quests_seen = done
                elif done > self._quests_seen:     # выполнено новое задание, а окно закрыто
                    text += "  •"
                    fg = "#7dd3fc"
            self._set(b, text=text, bg="#55638a" if active else "#3a4152", fg=fg)

    def _can_buy_something(self):
        w = self.world
        if w.infinite_money:
            return False             # точка «есть что купить» в этом режиме только мешает
        for u in C.UPGRADES:
            lvl = w.levels[u["key"]]
            if lvl >= u["max"]:
                continue
            if u["key"].startswith("desk_") and len(w.desks) >= len(C.DESK_SLOTS):
                continue
            if w.money >= C.upgrade_cost(u["key"], lvl):
                return True
        return False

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
            m.add_command(label=f"{mark}{name}" + ("   (открыто)" if cw.visible else ""),
                          command=lambda c=cw: c.show())
        m.add_separator()
        m.add_command(label="＋ Новое окно кода      Ctrl+N", command=self.new_script)

    def new_script(self):
        n = 2
        while f"код{n}" in self.scripts:
            n += 1
        name = f"код{n}"
        cw = self._add_script(name, NEW_SCRIPT_CODE.format(name=name))
        cw.show()
        self.log(f"Новое окно кода «{name}»", "info")
        return cw

    def rename_script(self, cw, new):
        """Переименовать окно кода. Возвращает текст ошибки или None."""
        if new == cw.script:
            return None
        if not new.isidentifier() or keyword.iskeyword(new):
            return f"«{new}» не подходит: имя окна должно быть именем Python (буквы, цифры, _)."
        if new in self.scripts or new in ("bot", "office", MAIN_SCRIPT):
            return f"Имя «{new}» уже занято."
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
        if not messagebox.askyesno("Удалить окно", f"Удалить окно кода «{cw.script}» вместе с кодом?",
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
        if messagebox.askyesno("Пример кода", "Заменить код окна «main» стартовым примером?", parent=self.root):
            self.editor.set(DEFAULT_CODE)

    # ------------------------------------------------------------- вывод
    def _build_output(self, panel):
        panel.bar_button("очистить", self._clear_consoles, MUTED, font=FONT_SMALL).pack(side="right")
        self._make_console(panel.body, 6).pack(fill="both", expand=True)

    # --------------------------------------------------------------- магазин
    def _build_shop(self, win):
        cv = tk.Canvas(win, bg=PANEL2, highlightthickness=0)
        sb = ttk.Scrollbar(win, command=cv.yview)
        inner = tk.Frame(cv, bg=PANEL2)
        inner.bind("<Configure>", lambda e: cv.configure(scrollregion=cv.bbox("all")))
        cwin = cv.create_window((0, 0), window=inner, anchor="nw")
        cv.bind("<Configure>", lambda e: cv.itemconfigure(cwin, width=e.width))
        cv.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        cv.pack(fill="both", expand=True)
        self.shop_canvas = cv

        head = tk.Frame(inner, bg=PANEL2)
        head.pack(fill="x", padx=12, pady=(10, 2))
        tk.Label(head, text="Улучшения", font=("Segoe UI", 13, "bold"), fg=TEXT, bg=PANEL2).pack(side="left")
        self.lbl_shop_money = tk.Label(head, text="", font=("Segoe UI", 13, "bold"), fg=ACCENT, bg=PANEL2)
        self.lbl_shop_money.pack(side="right")
        tk.Label(inner, text="Больше ботов и столов → больше задач одновременно. "
                             "Улучшения повышают скорость и процент дохода.",
                 font=FONT_SMALL, fg=MUTED, bg=PANEL2, anchor="w", wraplength=460, justify="left"
                 ).pack(fill="x", padx=12, pady=(0, 6))

        self.shop_rows = {}
        for u in C.UPGRADES:
            row = tk.Frame(inner, bg=PANEL, padx=10, pady=7)
            row.pack(fill="x", padx=10, pady=3)
            txt = tk.Frame(row, bg=PANEL)
            txt.pack(side="left", fill="x", expand=True)
            title = tk.Label(txt, text=u["title"], font=FONT_B, fg=TEXT, bg=PANEL, anchor="w")
            title.pack(fill="x")
            tk.Label(txt, text=u["desc"], font=FONT_SMALL, fg=MUTED, bg=PANEL, anchor="w").pack(fill="x")
            btn = tk.Button(row, text="", width=12, command=lambda k=u["key"]: self.buy(k),
                            font=FONT_B, relief="flat", borderwidth=0, cursor="hand2", pady=4)
            btn.pack(side="right")
            self.shop_rows[u["key"]] = (title, btn)

    def buy(self, key):
        ok, msg, new_bot = self.world.buy(key)
        self.log(msg, "buy" if ok else "warn")
        if new_bot is not None:
            self.runner.bot_added(new_bot)
        self._refresh_shop()
        self.refresh_menu()

    def _refresh_shop(self):
        w = self.world
        self._set(self.lbl_shop_money, text="∞" if w.infinite_money else money_str(w.money))
        for u in C.UPGRADES:
            key = u["key"]
            title, btn = self.shop_rows[key]
            lvl = w.levels[key]
            if u["max"] > 1:
                self._set(title, text=f"{u['title']}   ур. {lvl}/{u['max']}")
            elif lvl:
                self._set(title, text=f"{u['title']}   ✓ куплено")
            else:
                self._set(title, text=u["title"])
            no_room = key.startswith("desk_") and len(w.desks) >= len(C.DESK_SLOTS)
            if lvl >= u["max"]:
                self._set(btn, text="МАКС", state="disabled", bg="#323846", disabledforeground=MUTED)
            elif no_room:
                self._set(btn, text="Нет места", state="disabled", bg="#323846", disabledforeground=MUTED)
            else:
                cost = C.upgrade_cost(key, lvl)
                can = w.infinite_money or w.money >= cost
                self._set(btn, text="бесплатно" if w.infinite_money else money_str(cost), state="normal",
                          bg="#2f7d4f" if can else "#3a3f4c",
                          fg=TEXT if can else MUTED,
                          activebackground="#3d9963" if can else "#3a3f4c")

    # --------------------------------------------------------------- справка
    def _build_help(self, win):
        help_text = tk.Text(win, bg=PANEL2, fg=TEXT, font=("Consolas", 10), wrap="word",
                            relief="flat", padx=14, pady=10, highlightthickness=0, borderwidth=0)
        sb = ttk.Scrollbar(win, command=help_text.yview)
        help_text.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        help_text.pack(fill="both", expand=True)
        help_text.insert("1.0", HELP_TEXT)
        help_text.tag_configure("h", foreground=ACCENT, font=("Consolas", 11, "bold"))
        for i, line in enumerate(HELP_TEXT.split("\n"), start=1):
            if line and line == line.upper() and any(ch.isalpha() for ch in line):
                help_text.tag_add("h", f"{i}.0", f"{i}.end")
        help_text.configure(state="disabled")

    # --------------------------------------------------------------- задания
    def _build_quests(self, win):
        wrap = tk.Frame(win, bg=PANEL2, padx=12, pady=10)
        wrap.pack(fill="both", expand=True)
        head = tk.Frame(wrap, bg=PANEL2)
        head.pack(fill="x")
        tk.Label(head, text="Задания", font=("Segoe UI", 13, "bold"), fg=TEXT, bg=PANEL2).pack(side="left")
        self.lbl_quests_count = tk.Label(head, text="", font=FONT, fg=MUTED, bg=PANEL2)
        self.lbl_quests_count.pack(side="right")
        tk.Label(wrap, text="Выполните цель, и награда сразу придёт на счёт. На место выполненного "
                            "задания встанет следующее.",
                 font=FONT_SMALL, fg=MUTED, bg=PANEL2, anchor="w", wraplength=400, justify="left"
                 ).pack(fill="x", pady=(0, 6))
        self.quest_cards = []
        for _ in range(Q.ACTIVE_COUNT):
            card = tk.Frame(wrap, bg=PANEL, padx=10, pady=8)
            top = tk.Frame(card, bg=PANEL)
            top.pack(fill="x")
            title = tk.Label(top, text="", font=FONT_B, fg=TEXT, bg=PANEL, anchor="w")
            title.pack(side="left")
            reward = tk.Label(top, text="", font=FONT_B, fg=ACCENT, bg=PANEL)
            reward.pack(side="right")
            goal = tk.Label(card, text="", font=FONT, fg=TEXT, bg=PANEL, anchor="w")
            goal.pack(fill="x")
            hint = tk.Label(card, text="", font=FONT_SMALL, fg=MUTED, bg=PANEL, anchor="w",
                            justify="left", wraplength=380)
            hint.pack(fill="x", pady=(2, 6))
            bar = tk.Frame(card, bg=DESK, height=6)
            bar.pack(fill="x")
            fill = tk.Frame(bar, bg=GOOD, height=6)
            fill.place(x=0, y=0, relheight=1.0, relwidth=0.0)
            amount = tk.Label(card, text="", font=FONT_SMALL, fg=MUTED, bg=PANEL, anchor="e")
            amount.pack(fill="x")
            self.quest_cards.append({"card": card, "title": title, "reward": reward, "goal": goal,
                                     "hint": hint, "fill": fill, "amount": amount})
        self.lbl_quests_final = tk.Label(wrap, text="Все задания выполнены! 🏆", font=("Segoe UI", 12, "bold"),
                                         fg=ACCENT, bg=PANEL2)

    def _refresh_quests(self):
        w = self.world
        with w.lock:
            qs = w.quests
            active = [(q, qs.value(q)) for q in qs.active()]
            done = len(qs.done)
        self._set(self.lbl_quests_count, text=f"выполнено {done} из {len(Q.QUESTS)}")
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
                ui["card"].pack(fill="x", pady=3)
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
                self.lbl_quests_final.pack(pady=20)
            else:
                self.lbl_quests_final.pack_forget()

    # --------------------------------------------------------------- карьера
    def _build_career(self, win):
        wrap = tk.Frame(win, bg=PANEL2, padx=14, pady=10)
        wrap.pack(fill="both", expand=True)
        tk.Label(wrap, text="Путь к вершине", font=("Segoe UI", 13, "bold"), fg=TEXT, bg=PANEL2,
                 anchor="w").pack(fill="x")
        tk.Label(wrap, text="Каждый новый ранг даёт +10% к доходу навсегда и новый вид офиса.",
                 font=FONT_SMALL, fg=MUTED, bg=PANEL2, anchor="w").pack(fill="x", pady=(0, 8))
        self.rank_labels = []
        for need, name in C.RANKS:
            row = tk.Frame(wrap, bg=PANEL, padx=10, pady=6)
            row.pack(fill="x", pady=2)
            mark = tk.Label(row, text="", font=FONT_B, bg=PANEL, width=3)
            mark.pack(side="left")
            tk.Label(row, text=name, font=FONT_B, fg=TEXT, bg=PANEL, anchor="w").pack(side="left")
            tk.Label(row, text=money_str(need), font=FONT, fg=MUTED, bg=PANEL).pack(side="right")
            self.rank_labels.append(mark)
        tk.Label(wrap, text="Статистика", font=("Segoe UI", 12, "bold"), fg=TEXT, bg=PANEL2,
                 anchor="w").pack(fill="x", pady=(16, 4))
        self.lbl_stats = tk.Label(wrap, text="", font=("Consolas", 10), fg=TEXT, bg=PANEL2,
                                  justify="left", anchor="w")
        self.lbl_stats.pack(fill="x")
        self.var_infinite = tk.BooleanVar(value=self.world.infinite_money)
        tk.Checkbutton(wrap, text="Бесконечные деньги: всё в магазине бесплатно", variable=self.var_infinite,
                       command=self.toggle_infinite_money, font=FONT_B, fg=ACCENT, bg=PANEL2,
                       selectcolor=DESK, activebackground=PANEL2, activeforeground=ACCENT,
                       highlightthickness=0, borderwidth=0, cursor="hand2").pack(anchor="w", pady=(18, 0))
        tk.Label(wrap, text="Ранги по-прежнему даются за заработанные ботами деньги.",
                 font=FONT_SMALL, fg=MUTED, bg=PANEL2, anchor="w").pack(fill="x")
        self._button(wrap, "Сбросить прогресс", self.reset_progress, bg="#5a2a2a").pack(anchor="w", pady=(14, 0))

    def toggle_infinite_money(self, on=None):
        w = self.world
        w.infinite_money = self.var_infinite.get() if on is None else bool(on)
        self.var_infinite.set(w.infinite_money)
        self.log("Бесконечные деньги включены: всё в магазине бесплатно" if w.infinite_money
                 else "Бесконечные деньги выключены", "buy")
        self._refresh_all()

    def _refresh_career(self):
        w = self.world
        for i, mark in enumerate(self.rank_labels):
            if i < w.rank_index or (i == w.rank_index and i == len(C.RANKS) - 1):
                self._set(mark, text="✓", fg=GOOD)
            elif i == w.rank_index:
                self._set(mark, text="●", fg=ACCENT)
            else:
                self._set(mark, text="○", fg=MUTED)
        fast_pct = (w.fast_delivered / w.delivered * 100) if w.delivered else 0
        self._set(self.lbl_stats, text=(
            f"Всего заработано:   {money_str(w.total_earned)}\n"
            f"Задач сдано:        {w.delivered}  (быстро: {fast_pct:.0f}%)\n"
            f"Ботов:              {len(w.bots)}\n"
            f"Столов:             {len(w.desks)} / {len(C.DESK_SLOTS)}\n"
            f"Множитель дохода:   x{w.income_mult:.2f}\n"
            f"Скорость ходьбы:    x{w.move_mult:.2f}\n"
            f"Скорость работы:    x{w.work_mult:.2f}\n"
            f"Задача каждые:      {w.spawn_interval / C.TICKS_PER_SEC:.1f} с"
        ))

    # ------------------------------------------------------------ обновления
    def _refresh_top(self):
        w = self.world
        d = self.desk
        self._set_item(self.hud_money, text="∞" if w.infinite_money else money_str(w.money))
        self._set_item(self.hud_income, text=f"{money_str(w.income_per_minute())} / мин   •   "
                                             f"входящие {len(w.inbox)}/{C.INBOX_CAPACITY}")
        ri = w.rank_index
        bonus = int(round((w.income_mult - 1) * 100))
        self._set_item(self.hud_rank, text=f"{C.RANKS[ri][1]}  +{bonus}%")
        x0, x1 = self.hud_bar_x
        if ri + 1 < len(C.RANKS):
            lo, (hi, nxt) = C.RANKS[ri][0], C.RANKS[ri + 1]
            frac = max(0.0, min(1.0, (w.total_earned - lo) / (hi - lo)))
            self._set_item(self.hud_next, text=f"до «{nxt}»: {money_str(hi)}")
        else:
            frac = 1.0
            self._set_item(self.hud_next, text="вершина!")
        bar_end = round(x0 + (x1 - x0) * frac)
        if self._shown_values.get("bar") != bar_end:
            self._shown_values["bar"] = bar_end
            bx0, by0, _, by1 = d.coords(self.hud_bar)
            d.coords(self.hud_bar, bx0, by0, bar_end, by1)
        running = self.runner.running
        if running:
            state, col = f"● Работает «{self.running_script}»", GOOD
        else:
            state, col = "○ Программа остановлена", MUTED
        self._set(self.lbl_state, text=state, fg=col)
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

    # ---------------------------------------------------------- игровой цикл
    def loop(self):
        started = now = time.perf_counter()
        self.acc += min(250.0, (now - self.last_time) * 1000)
        self.last_time = now
        while self.acc >= C.TICK_MS:
            self.world.step()
            self.acc -= C.TICK_MS

        self._draw(min(1.0, self.acc / C.TICK_MS))
        self._drain_log()
        self.frame_no += 1
        if self.frame_no % 3 == 0:
            self._refresh_top()
        if self.frame_no % 10 == 0:
            if self.panels["shop"].visible:
                self._refresh_shop()
            if self.panels["career"].visible:
                self._refresh_career()
            if self.panels["quests"].visible:
                self._refresh_quests()
            self.refresh_menu()
            self._update_hover()
        # кадры идут по расписанию, а не «через 33 мс после конца прошлого»: так не копятся
        # время отрисовки окна и грубый (около 15 мс) таймер Windows
        self._next_frame = max(self._next_frame + FRAME_MS / 1000, started)
        delay = (self._next_frame - time.perf_counter()) * 1000
        self._schedule("loop", max(1, int(delay)), self.loop)

    # --------------------------------------------------------------- наведение
    def _on_hover(self, e):
        wx, wy = self.world_xy
        self.hover_cell = R.cell_at(e.x - wx, e.y - wy)
        self._update_hover()

    def _clear_hover(self):
        self.hover_cell = None
        self._set_item(self.hud_hover, text="Наведите мышь на клетку офиса")

    def _update_hover(self):
        if not self.hover_cell:
            return
        x, y = self.hover_cell
        w = self.world
        what = "пол"
        if (x, y) == C.INBOX_POS:
            what = "«Входящие»: bot.take()"
        elif (x, y) == C.OUTBOX_POS:
            what = "«Отправка»: bot.deliver()"
        elif (x, y) == C.COFFEE_POS:
            what = "кофемашина: bot.drink()"
        else:
            d = w.desk_at(x, y)
            if d:
                what = f"стол \"{d.kind}\": bot.work()"
            elif (x, y) in C.DESK_SLOTS:
                what = "место под новый стол"
        bots = [str(b.id) for b in w.bots if (b.x, b.y) == (x, y)]
        extra = f"  •  боты: {', '.join(bots)}" if bots else ""
        self._set_item(self.hud_hover, text=f"Клетка ({x}, {y}): {what}{extra}")

    # --------------------------------------------------------------- отрисовка
    def _draw(self, frac):
        w = self.world
        with w.lock:
            img = self.renderer.render(w, frac, self.hover_cell)
        self.photo.paste(img)


def run():
    root = tk.Tk()
    try:
        root.state("zoomed")          # Windows: на весь экран
    except tk.TclError:
        pass
    App(root)
    root.mainloop()
