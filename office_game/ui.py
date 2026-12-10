"""Окна игры: главное окно с офисом и отдельные окна Код / Магазин / Справка / Карьера."""

import json
import os
import queue
import time
import tkinter as tk
from tkinter import messagebox, ttk

from PIL import Image, ImageTk

from . import config as C
from . import render as R
from .docs import DEFAULT_CODE, HELP_TEXT
from .editor import CodeEditor
from .engine import World
from .render import Renderer
from .scripting import ScriptRunner

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAVE_PATH = os.path.join(ROOT_DIR, "save.json")

BG = "#1e2129"
PANEL = "#262a35"
PANEL2 = "#2e3340"
TEXT = "#e6e6e6"
MUTED = "#9aa3b5"
ACCENT = "#ffcc4d"
GOOD = "#4cc27a"
BAD = "#ff6b6b"

FONT = ("Segoe UI", 10)
FONT_B = ("Segoe UI", 10, "bold")
FONT_SMALL = ("Segoe UI", 8)

LOG_COLORS = {"info": MUTED, "warn": "#e0b050", "error": BAD, "print": TEXT,
              "rank": ACCENT, "buy": "#7dd3fc"}

# окно: (подпись, клавиша, виртуальный код клавиши Windows, символы в EN/RU раскладке)
PANELS = {
    "code":   ("Код",     "C", 67, "cс"),
    "shop":   ("Магазин", "M", 77, "mь"),
    "help":   ("Справка", "H", 72, "hр"),
    "career": ("Карьера", "K", 75, "kл"),
}


def money_str(v):
    return f"${v:,.0f}".replace(",", " ")


class Panel:
    """Отдельное окно, которое открывается и закрывается по горячей клавише."""

    def __init__(self, app, name, title, width, height):
        self.app = app
        self.name = name
        self.width, self.height = width, height
        self.win = tk.Toplevel(app.root)
        self.win.title(f"Бот-Офис: {title}")
        self.win.configure(bg=PANEL2)
        self.win.minsize(360, 300)
        self.win.withdraw()
        self.win.protocol("WM_DELETE_WINDOW", self.hide)
        self.placed = False

    @property
    def visible(self):
        return self.win.state() == "normal"

    def show(self):
        if not self.placed:
            self._place()
        self.win.deiconify()
        self.win.lift()
        self.win.focus_force()
        self.app.refresh_menu()

    def hide(self):
        self.win.withdraw()
        self.app.root.focus_force()
        self.app.refresh_menu()

    def toggle(self):
        if self.visible:
            self.hide()
        else:
            self.show()

    def _place(self):
        root = self.app.root
        root.update_idletasks()
        sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
        x = root.winfo_x() + root.winfo_width() + 8
        if x + self.width > sw:
            x = max(0, sw - self.width - 10)
        y = max(0, root.winfo_y())
        h = min(self.height, sh - y - 60)
        self.win.geometry(f"{self.width}x{h}+{x}+{y}")
        self.placed = True


class App:
    def __init__(self, root):
        self.root = root
        self.logq = queue.Queue()
        self.consoles = []
        save = self._load_save()
        self.world = World(save, log=self.log)
        self.runner = ScriptRunner(self.world, self.log)
        self.last_time = time.perf_counter()
        self.acc = 0.0
        self.frame_no = 0
        self.hover_cell = None

        root.title("Бот-Офис")
        root.configure(bg=BG)
        root.resizable(False, False)
        root.geometry("+30+10")
        self._style()
        self._build_main()

        self.panels = {
            "code": Panel(self, "code", "Код", 720, 820),
            "shop": Panel(self, "shop", "Магазин", 560, 760),
            "help": Panel(self, "help", "Справка", 700, 800),
            "career": Panel(self, "career", "Карьера", 460, 640),
        }
        self._build_code(self.panels["code"].win)
        self._build_shop(self.panels["shop"].win)
        self._build_help(self.panels["help"].win)
        self._build_career(self.panels["career"].win)

        self.editor.set(save.get("code", DEFAULT_CODE) if save else DEFAULT_CODE)

        # горячие клавиши
        root.bind_all("<F5>", lambda e: self.run_code())
        root.bind_all("<F6>", lambda e: self.stop_code())
        root.bind_all("<Control-s>", lambda e: self._save_cmd())
        root.bind_all("<Control-S>", lambda e: self._save_cmd())
        self.editor.text.bind("<Control-Return>", lambda e: (self.run_code(), "break")[1])
        root.bind("<Key>", self._on_key)
        root.bind("<Escape>", lambda e: self._close_all())
        for name in ("shop", "help", "career"):
            w = self.panels[name].win
            w.bind("<Key>", self._on_key)
            w.bind("<Escape>", lambda e, n=name: self.panels[n].hide())
        self.panels["code"].win.bind("<Escape>", lambda e: self.panels["code"].hide())
        root.protocol("WM_DELETE_WINDOW", self.on_close)

        self.log("Добро пожаловать в Бот-Офис!", "rank")
        self.log("C: код, M: магазин, H: справка, K: карьера.  F5: запустить, F6: стоп.", "info")

        self._refresh_all()
        self._after = {}
        if not save:
            self._schedule("intro", 300, self.panels["code"].show)
        self._schedule("loop", 16, self.loop)
        self._schedule("autosave", 20_000, self.autosave)

    def _schedule(self, name, ms, fn):
        self._after[name] = self.root.after(ms, fn)

    # ------------------------------------------------------------ сохранение
    def _load_save(self):
        try:
            with open(SAVE_PATH, encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            return None

    def save(self):
        data = self.world.to_save()
        data["code"] = self.editor.get()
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
        self.runner.stop(quiet=True)
        try:
            self.save()
        except OSError:
            pass
        self.root.destroy()

    def reset_progress(self):
        if not messagebox.askyesno("Сброс прогресса",
                                   "Начать игру заново? Деньги, улучшения и ранг пропадут.\n"
                                   "Ваш код останется.", parent=self.panels["career"].win):
            return
        self.runner.stop(quiet=True)
        self.world = World(None, log=self.log)
        self.runner = ScriptRunner(self.world, self.log)
        self.save()
        self.log("Прогресс сброшен. Начинаем с гаража!", "rank")

    # ------------------------------------------------------------------ лог
    def log(self, text, kind="info", line=None):
        self.logq.put((text, kind, line))

    def _make_console(self, parent, height):
        con = tk.Text(parent, height=height, bg="#14161c", fg=TEXT, font=("Consolas", 10),
                      relief="flat", wrap="word", state="disabled", padx=6, pady=4,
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
            for text, kind, _ in items:
                con.insert("end", text + "\n", kind)
            lines = int(con.index("end-1c").split(".")[0])
            if lines > 600:
                con.delete("1.0", f"{lines - 500}.0")
            con.see("end")
            con.configure(state="disabled")
        for text, kind, line in items:
            if kind == "error" and line:
                self.editor.mark_error(line)

    def _clear_consoles(self):
        for con in self.consoles:
            con.configure(state="normal")
            con.delete("1.0", "end")
            con.configure(state="disabled")

    # ---------------------------------------------------------------- стиль
    def _style(self):
        s = ttk.Style(self.root)
        s.theme_use("clam")
        s.configure("Rank.Horizontal.TProgressbar", troughcolor="#14161c", background=ACCENT,
                    bordercolor=PANEL, lightcolor=ACCENT, darkcolor=ACCENT)
        s.configure("Vertical.TScrollbar", background=PANEL, troughcolor=BG, bordercolor=BG, arrowcolor=MUTED)

    def _button(self, parent, text, cmd, bg="#3a4152", fg=TEXT, **kw):
        return tk.Button(parent, text=text, command=cmd, bg=bg, fg=fg, activebackground=kw.pop("abg", "#4a5266"),
                         activeforeground=TEXT, relief="flat", font=kw.pop("font", FONT_B),
                         padx=kw.pop("padx", 10), pady=kw.pop("pady", 5),
                         cursor="hand2", borderwidth=0, **kw)

    # ------------------------------------------------------- главное окно
    def _build_main(self):
        root = self.root

        top = tk.Frame(root, bg=PANEL, padx=14, pady=8)
        top.pack(side="top", fill="x")
        left = tk.Frame(top, bg=PANEL)
        left.pack(side="left")
        self.lbl_money = tk.Label(left, text="", font=("Segoe UI", 20, "bold"), fg=ACCENT, bg=PANEL)
        self.lbl_money.pack(anchor="w")
        self.lbl_income = tk.Label(left, text="", font=FONT, fg=GOOD, bg=PANEL)
        self.lbl_income.pack(anchor="w")
        right = tk.Frame(top, bg=PANEL)
        right.pack(side="right")
        self.lbl_rank = tk.Label(right, text="", font=("Segoe UI", 12, "bold"), fg=TEXT, bg=PANEL)
        self.lbl_rank.pack(anchor="e")
        self.rank_bar = ttk.Progressbar(right, length=260, maximum=1000, style="Rank.Horizontal.TProgressbar")
        self.rank_bar.pack(anchor="e", pady=(3, 0))
        self.lbl_next = tk.Label(right, text="", font=FONT_SMALL, fg=MUTED, bg=PANEL)
        self.lbl_next.pack(anchor="e")

        body = tk.Frame(root, bg=BG, padx=10, pady=8)
        body.pack(fill="both", expand=True)

        self.renderer = Renderer()
        self.canvas = tk.Canvas(body, width=R.WIDTH, height=R.HEIGHT, bg="#14161c", highlightthickness=0)
        self.canvas.pack()
        self.photo = ImageTk.PhotoImage(Image.new("RGB", (R.WIDTH, R.HEIGHT), "#14161c"), master=root)
        self.canvas.create_image(0, 0, anchor="nw", image=self.photo)
        self.canvas.bind("<Motion>", self._on_hover)
        self.canvas.bind("<Leave>", lambda e: setattr(self, "hover_cell", None))

        # меню
        menu = tk.Frame(body, bg=BG, pady=8)
        menu.pack(fill="x")
        self._button(menu, "▶  Запустить  F5", self.run_code, bg="#2f7d4f", abg="#3d9963").pack(side="left")
        self._button(menu, "■  Стоп  F6", self.stop_code, bg="#8a3a3a", abg="#a34848").pack(side="left", padx=(6, 0))
        self.menu_buttons = {}
        for name in ("career", "help", "shop", "code"):
            title, key, _, _ = PANELS[name]
            b = self._button(menu, f"{title}  [{key}]", lambda n=name: self.panels[n].toggle(), padx=12)
            b.pack(side="right", padx=(6, 0))
            self.menu_buttons[name] = b

        status = tk.Frame(body, bg=BG)
        status.pack(fill="x")
        self.lbl_state = tk.Label(status, text="", font=FONT_B, bg=BG)
        self.lbl_state.pack(side="left")
        self.lbl_hover = tk.Label(status, text="Наведите мышь на клетку, чтобы увидеть координаты",
                                  font=FONT_SMALL, fg=MUTED, bg=BG, anchor="e")
        self.lbl_hover.pack(side="right")

        head = tk.Frame(body, bg=BG)
        head.pack(fill="x", pady=(6, 0))
        tk.Label(head, text="Консоль", font=FONT_B, fg=MUTED, bg=BG).pack(side="left")
        tk.Button(head, text="очистить", command=self._clear_consoles, font=FONT_SMALL, fg=MUTED, bg=BG,
                  relief="flat", activebackground=BG, borderwidth=0, cursor="hand2").pack(side="right")
        self._make_console(body, 6).pack(fill="both", expand=True)

    def _on_key(self, e):
        if e.state & 0x4:      # с Ctrl не реагируем
            return None
        ch = (e.char or "").lower()
        for name, (_, _, vk, chars) in PANELS.items():
            if e.keycode == vk or (ch and ch in chars):
                self.panels[name].toggle()
                return "break"
        return None

    def _close_all(self):
        for p in self.panels.values():
            if p.visible:
                p.win.withdraw()
        self.refresh_menu()

    def refresh_menu(self):
        for name, b in self.menu_buttons.items():
            title, key, _, _ = PANELS[name]
            active = self.panels[name].visible
            text = f"{title}  [{key}]"
            fg = TEXT
            if name == "shop" and self._can_buy_something():
                text += "  •"
                fg = "#7dff9b"
            b.configure(text=text, bg="#55638a" if active else "#3a4152", fg=fg)

    def _can_buy_something(self):
        w = self.world
        for u in C.UPGRADES:
            lvl = w.levels[u["key"]]
            if lvl >= u["max"]:
                continue
            if u["key"].startswith("desk_") and len(w.desks) >= len(C.DESK_SLOTS):
                continue
            if w.money >= C.upgrade_cost(u["key"], lvl):
                return True
        return False

    # ------------------------------------------------------------ окно кода
    def _build_code(self, win):
        bar = tk.Frame(win, bg=PANEL, padx=8, pady=6)
        bar.pack(fill="x")
        self._button(bar, "▶  Запустить  F5", self.run_code, bg="#2f7d4f", abg="#3d9963").pack(side="left")
        self._button(bar, "■  Стоп  F6", self.stop_code, bg="#8a3a3a", abg="#a34848").pack(side="left", padx=6)
        self.lbl_state_code = tk.Label(bar, text="", font=FONT_B, bg=PANEL)
        self.lbl_state_code.pack(side="left", padx=6)
        self._button(bar, "Справка", lambda: self.panels["help"].show(), padx=8).pack(side="right")
        self._button(bar, "Вернуть пример", self._restore_example, padx=8).pack(side="right", padx=6)

        pw = tk.PanedWindow(win, orient="vertical", bg=PANEL2, sashwidth=6, borderwidth=0)
        pw.pack(fill="both", expand=True)
        self.editor = CodeEditor(pw)
        con_wrap = tk.Frame(pw, bg=BG)
        tk.Label(con_wrap, text="Консоль", font=FONT_SMALL, fg=MUTED, bg=BG, anchor="w").pack(fill="x", padx=4)
        self._make_console(con_wrap, 6).pack(fill="both", expand=True)
        pw.add(self.editor, stretch="always", minsize=200)
        pw.add(con_wrap, stretch="never", minsize=80, height=150)

        tk.Label(win, text="F5 / Ctrl+Enter: запустить    F6: стоп    Ctrl+S: сохранить    Esc: скрыть окно",
                 font=FONT_SMALL, fg=MUTED, bg=PANEL2, pady=3).pack(fill="x")

    def _restore_example(self):
        if messagebox.askyesno("Пример кода", "Заменить ваш код стартовым примером?",
                               parent=self.panels["code"].win):
            self.editor.set(DEFAULT_CODE)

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
        win.bind("<MouseWheel>", lambda e: cv.yview_scroll(int(-e.delta / 120), "units"))

        head = tk.Frame(inner, bg=PANEL2)
        head.pack(fill="x", padx=12, pady=(10, 2))
        tk.Label(head, text="Магазин", font=("Segoe UI", 14, "bold"), fg=TEXT, bg=PANEL2).pack(side="left")
        self.lbl_shop_money = tk.Label(head, text="", font=("Segoe UI", 14, "bold"), fg=ACCENT, bg=PANEL2)
        self.lbl_shop_money.pack(side="right")
        tk.Label(inner, text="Больше ботов и столов → больше задач одновременно. "
                             "Улучшения повышают скорость и процент дохода.",
                 font=FONT_SMALL, fg=MUTED, bg=PANEL2, anchor="w", wraplength=500, justify="left"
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
        tk.Label(inner, text="M или Esc: закрыть", font=FONT_SMALL, fg=MUTED, bg=PANEL2).pack(pady=8)

    def buy(self, key):
        ok, msg, new_bot = self.world.buy(key)
        self.log(msg, "buy" if ok else "warn")
        if new_bot is not None:
            self.runner.bot_added(new_bot)
        self._refresh_shop()
        self.refresh_menu()

    def _refresh_shop(self):
        w = self.world
        self.lbl_shop_money.configure(text=money_str(w.money))
        for u in C.UPGRADES:
            key = u["key"]
            title, btn = self.shop_rows[key]
            lvl = w.levels[key]
            if u["max"] > 1:
                title.configure(text=f"{u['title']}   ур. {lvl}/{u['max']}")
            elif lvl:
                title.configure(text=f"{u['title']}   ✓ куплено")
            else:
                title.configure(text=u["title"])
            no_room = key.startswith("desk_") and len(w.desks) >= len(C.DESK_SLOTS)
            if lvl >= u["max"]:
                btn.configure(text="МАКС", state="disabled", bg="#323846", disabledforeground=MUTED)
            elif no_room:
                btn.configure(text="Нет места", state="disabled", bg="#323846", disabledforeground=MUTED)
            else:
                cost = C.upgrade_cost(key, lvl)
                can = w.money >= cost
                btn.configure(text=money_str(cost), state="normal",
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

    # --------------------------------------------------------------- карьера
    def _build_career(self, win):
        wrap = tk.Frame(win, bg=PANEL2, padx=14, pady=10)
        wrap.pack(fill="both", expand=True)
        tk.Label(wrap, text="Путь к вершине", font=("Segoe UI", 14, "bold"), fg=TEXT, bg=PANEL2,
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
        self._button(wrap, "Сбросить прогресс", self.reset_progress, bg="#5a2a2a").pack(anchor="w", pady=(20, 0))

    def _refresh_career(self):
        w = self.world
        for i, mark in enumerate(self.rank_labels):
            if i < w.rank_index or (i == w.rank_index and i == len(C.RANKS) - 1):
                mark.configure(text="✓", fg=GOOD)
            elif i == w.rank_index:
                mark.configure(text="●", fg=ACCENT)
            else:
                mark.configure(text="○", fg=MUTED)
        fast_pct = (w.fast_delivered / w.delivered * 100) if w.delivered else 0
        self.lbl_stats.configure(text=(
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
        self.lbl_money.configure(text=money_str(w.money))
        self.lbl_income.configure(text=f"{money_str(w.income_per_minute())} / мин   •   "
                                       f"во «Входящих»: {len(w.inbox)}/{C.INBOX_CAPACITY}")
        ri = w.rank_index
        bonus = int(round((w.income_mult - 1) * 100))
        self.lbl_rank.configure(text=f"Ранг: {C.RANKS[ri][1]}   (доход +{bonus}%)")
        if ri + 1 < len(C.RANKS):
            lo, (hi, nxt) = C.RANKS[ri][0], C.RANKS[ri + 1]
            frac = (w.total_earned - lo) / (hi - lo)
            self.rank_bar["value"] = max(0, min(1000, frac * 1000))
            self.lbl_next.configure(text=f"до «{nxt}»: {money_str(w.total_earned)} / {money_str(hi)}")
        else:
            self.rank_bar["value"] = 1000
            self.lbl_next.configure(text="Вы на вершине мира!")
        if self.runner.running:
            state, col = "● Программа работает", GOOD
        else:
            state, col = "○ Программа остановлена", MUTED
        self.lbl_state.configure(text=state, fg=col)
        self.lbl_state_code.configure(text=state, fg=col)

    def _refresh_all(self):
        self._refresh_top()
        self._refresh_shop()
        self._refresh_career()
        self.refresh_menu()

    # ------------------------------------------------------------- управление
    def run_code(self):
        self.editor.clear_error()
        self.runner.start(self.editor.get())
        self._refresh_top()
        return "break"

    def stop_code(self):
        self.runner.stop()
        self._refresh_top()
        return "break"

    # ---------------------------------------------------------- игровой цикл
    def loop(self):
        now = time.perf_counter()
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
            self.refresh_menu()
            self._update_hover()
        self._schedule("loop", 30, self.loop)

    # --------------------------------------------------------------- наведение
    def _on_hover(self, e):
        self.hover_cell = R.cell_at(e.x, e.y)
        self._update_hover()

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
        self.lbl_hover.configure(text=f"Клетка ({x}, {y}): {what}{extra}")

    # --------------------------------------------------------------- отрисовка
    def _draw(self, frac):
        w = self.world
        with w.lock:
            img = self.renderer.render(w, frac, self.hover_cell)
        self.photo.paste(img)


def run():
    root = tk.Tk()
    App(root)
    root.mainloop()
