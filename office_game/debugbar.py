"""Панель отладки для версии на Tkinter: пауза, шаг и фишки ботов. Как подключить — см. debugger.py."""

import tkinter as tk

from . import theme as T
from .debugger import where_text
from .editor import mono_family
from .i18n import tr
from .render import bot_color


def _draw_icon(c, icon, color):
    """Иконки рисуем сами: символы ▶ ⏸ в Tk на Windows подменяются цветными эмодзи."""
    c.delete("all")
    if icon == "pause":
        c.create_rectangle(2, 2, 5, 12, fill=color, outline="")
        c.create_rectangle(9, 2, 12, 12, fill=color, outline="")
    elif icon == "play":
        c.create_polygon(3, 1, 3, 13, 12, 7, fill=color, outline="")
    elif icon == "step":                       # «выполнить одну строку»: ▸|
        c.create_polygon(1, 2, 1, 12, 8, 7, fill=color, outline="")
        c.create_rectangle(10, 2, 13, 12, fill=color, outline="")


class _FlatButton(tk.Frame):
    """Плоская кнопка «иконка + подпись»: Tk-кнопки на Windows игнорируют цвета фона."""

    KINDS = {
        # kind: (фон, текст, фон при наведении)
        "primary": (T.ACCENT, T.ON_ACCENT, T.ACCENT_HOVER),
        "secondary": (T.SURFACE_ALT, T.TEXT, T.SURFACE_SUNK),
    }

    def __init__(self, master, text, command, icon=None, kind="secondary"):
        super().__init__(master, cursor="hand2")
        self.command = command
        self.enabled = True
        self._hover = False
        self.kind = kind
        self.icon = icon
        self._painted = None
        self.ico = tk.Canvas(self, width=14, height=14, highlightthickness=0)
        self.ico.pack(side="left", padx=(T.SP3, 0), pady=T.SP2)
        self.lbl = tk.Label(self, text=text, font=T.FONT_SEMI, padx=0, pady=0)
        self.lbl.pack(side="left", padx=(T.SP2, T.SP3), pady=T.SP1)
        self._paint()
        for w in (self, self.ico, self.lbl):
            w.bind("<Enter>", lambda e: self._set_hover(True))
            w.bind("<Leave>", lambda e: self._set_hover(False))
            w.bind("<ButtonRelease-1>", self._click)

    def _set_hover(self, on):
        self._hover = on
        self._paint()

    def _click(self, _e):
        if self.enabled and self.command:
            self.command()

    def set(self, text=None, kind=None, enabled=None, icon=None):
        if text is not None and text != self.lbl.cget("text"):
            self.lbl.configure(text=text)
        if kind is not None:
            self.kind = kind
        if enabled is not None:
            self.enabled = enabled
        if icon is not None:
            self.icon = icon
        self._paint()

    def text(self):
        return self.lbl.cget("text")

    def _paint(self):
        bg, fg, hover = self.KINDS[self.kind]
        if not self.enabled:
            bg, fg = T.SURFACE_ALT, T.FAINT
        elif self._hover:
            bg = hover
        key = (bg, fg, self.icon)
        if key == self._painted:
            return
        self._painted = key
        cursor = "hand2" if self.enabled else "arrow"
        for w in (self, self.ico):
            w.configure(bg=bg, cursor=cursor)
        self.lbl.configure(bg=bg, fg=fg, cursor=cursor)
        _draw_icon(self.ico, self.icon, fg)


class _BotChip(tk.Frame):
    """Фишка «● Бот N» цвета бота; выбранная — на мягком акцентном фоне."""

    def __init__(self, master, bot_id, color, command, compact=False):
        super().__init__(master, bg=T.SURFACE, cursor="hand2")
        self.bot_id = bot_id
        pad = T.SP1 if compact else T.SP2
        self.dot = tk.Canvas(self, width=10, height=10, highlightthickness=0, bg=T.SURFACE)
        self.dot.create_oval(1, 1, 9, 9, fill=color, outline="")
        self.dot.pack(side="left", padx=(pad, 2 if compact else T.SP1), pady=T.SP1)
        text = str(bot_id) if compact else tr("Бот {n}", n=bot_id)
        self.lbl = tk.Label(self, text=text, font=T.FONT_SMALL, bg=T.SURFACE, fg=T.MUTED)
        self.lbl.pack(side="left", padx=(0, pad), pady=T.SP1)
        self.selected = None
        for w in (self, self.dot, self.lbl):
            w.bind("<ButtonRelease-1>", lambda e: command(bot_id))
        self.set_selected(False)

    def set_selected(self, on):
        if on == self.selected:
            return
        self.selected = on
        bg = T.ACCENT_SOFT if on else T.SURFACE
        self.configure(bg=bg)
        self.dot.configure(bg=bg)
        self.lbl.configure(bg=bg, fg=T.ACCENT if on else T.MUTED,
                           font=(T.FAMILY_SEMI, 9) if on else T.FONT_SMALL)


class DebugBar(tk.Frame):
    """Панель отладки: [Пауза | Продолжить] [Шаг]  ● Бот 1 ● Бот 2 …   Бот 2 · main:14

    refresh(state) зовите каждый кадр с результатом debugger.poll() (или без
    аргумента — тогда опрос сделает сама панель). Перерисовывается только изменённое."""

    MAX_CHIPS = 8
    COMPACT_FROM = 5     # с пятого бота фишки сжимаются до «● 5», чтобы панель влезала в окно кода

    def __init__(self, master, debugger, on_select_bot=None, **opts):
        opts.setdefault("bg", T.SURFACE)
        super().__init__(master, **opts)
        self.debugger = debugger
        self.on_select_bot = on_select_bot
        bg = self.cget("bg")

        self.btn_pause = _FlatButton(self, tr("Пауза"), debugger.toggle, icon="pause")
        self.btn_pause.pack(side="left", padx=(T.SP2, T.SP1), pady=T.SP2)
        self.btn_step = _FlatButton(self, tr("Шаг"), debugger.step, icon="step")
        self.btn_step.pack(side="left", padx=(0, T.SP2), pady=T.SP2)
        tk.Frame(self, width=1, bg=T.BORDER).pack(side="left", fill="y", pady=T.SP2)

        self.lbl_where = tk.Label(self, text="", font=(mono_family(self), 9), bg=bg, fg=T.TEXT)
        self.lbl_where.pack(side="right", padx=(T.SP2, T.SP3))
        self.lbl_state = tk.Label(self, text="", font=T.FONT_SMALL, bg=bg, fg=T.MUTED)
        self.lbl_state.pack(side="right")

        self.chips_box = tk.Frame(self, bg=bg)
        self.chips_box.pack(side="left", padx=T.SP2)
        self.chips = []
        self._last = None
        self.refresh()

    def _select(self, bot_id):
        self.debugger.select(bot_id)
        if self.on_select_bot:
            self.on_select_bot(bot_id)
        self.refresh()

    def _rebuild_chips(self, ids):
        for c in self.chips:
            c.destroy()
        self.chips = []
        compact = len(ids) >= self.COMPACT_FROM
        for i, bid in enumerate(ids[: self.MAX_CHIPS]):
            color = bot_color(self.debugger.world.bot_color(bid if isinstance(bid, int) else i + 1))
            chip = _BotChip(self.chips_box, bid, color, self._select, compact=compact)
            chip.pack(side="left", padx=(0, 1 if compact else 2))
            self.chips.append(chip)

    def refresh(self, state=None):
        st = state if state is not None else self.debugger.poll()
        if st == self._last:
            return
        prev, self._last = self._last, st
        if prev is None or prev.bot_ids != st.bot_ids:
            self._rebuild_chips(st.bot_ids)
        for c in self.chips:
            c.set_selected(c.bot_id == st.bot_id)

        if st.paused:
            self.btn_pause.set(text=tr("Продолжить"), kind="primary", icon="play")
        else:
            self.btn_pause.set(text=tr("Пауза"), kind="secondary", icon="pause")
        self.btn_step.set(enabled=st.running and st.bot_id is not None)

        if st.paused and st.running:
            state_text = tr("шаг…") if st.stepping else (tr("пауза") if st.waiting else tr("доделывает команду"))
            fg = T.ACCENT if st.waiting else T.MUTED
        elif st.paused:
            state_text, fg = tr("пауза при запуске"), T.MUTED
        else:
            state_text, fg = "", T.MUTED
        self.lbl_state.configure(text=state_text, fg=fg)
        self.lbl_where.configure(text=where_text(st))
