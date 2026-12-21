"""Редактор кода с номерами строк, подсветкой, текущей строкой и автоотступами.

Также показывает строку, которую выполняет бот (set_exec_line): мягкий акцентный фон
и маркер ▶ в колонке номеров — см. office_game/debugger.py."""

import keyword
import re
import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk

from . import theme as T

E = T.EDITOR

PATTERNS = [
    ("comment", r"#[^\n]*"),
    ("string", r'"""[\s\S]*?"""|\'\'\'[\s\S]*?\'\'\'|"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\''),
    ("keyword", r"\b(?:" + "|".join(keyword.kwlist) + r")\b"),
    ("api", r"\b(?:bot|office)\b"),
    ("builtin", r"\b(?:print|range|len|int|str|float|list|dict|min|max|abs|sum|sorted|enumerate|zip|any|all|round)\b"),
    ("number", r"\b\d+(?:\.\d+)?\b"),
    ("defname", r"(?<=\bdef )\w+"),
]
COLORS = {name: E[name] for name, _ in PATTERNS}
TOKEN_RE = re.compile("|".join(f"(?P<{n}>{p})" for n, p in PATTERNS))

GUTTER_W = 48


def mono_family(widget):
    """Моноширинный шрифт из темы, а если его нет в системе, то запасной."""
    try:
        fams = set(tkfont.families(widget))
    except tk.TclError:
        return T.MONO_FALLBACK
    return T.MONO if T.MONO in fams else T.MONO_FALLBACK


class CodeEditor(tk.Frame):
    def __init__(self, master, font=None):
        super().__init__(master, bg=E["bg"])
        self.font = font or (mono_family(self), 11)
        self.gutter = tk.Canvas(self, width=GUTTER_W, bg=E["gutter_bg"], highlightthickness=0)
        self.text = tk.Text(
            self, wrap="none", undo=True, maxundo=-1, font=self.font, bg=E["bg"], fg=E["fg"],
            insertbackground=E["caret"], insertwidth=2, selectbackground=E["selection"],
            selectforeground=E["fg"], inactiveselectbackground=E["selection"], borderwidth=0,
            highlightthickness=0, padx=10, pady=8, tabs=("1c",), spacing1=1, spacing3=1,
        )
        self.vsb = ttk.Scrollbar(self, orient="vertical", command=self.text.yview)
        self.hsb = ttk.Scrollbar(self, orient="horizontal", command=self.text.xview)
        self.text.configure(yscrollcommand=self._on_yscroll, xscrollcommand=self.hsb.set)

        self.gutter.grid(row=0, column=0, sticky="ns")
        tk.Frame(self, width=1, bg=T.BORDER).grid(row=0, column=1, sticky="ns")
        self.text.grid(row=0, column=2, sticky="nsew")
        self.vsb.grid(row=0, column=3, sticky="ns")
        self.hsb.grid(row=1, column=2, sticky="ew")
        self.rowconfigure(0, weight=1)
        self.columnconfigure(2, weight=1)

        self.text.tag_configure("curline", background=E["current_line"])
        for name, color in COLORS.items():
            self.text.tag_configure(name, foreground=color)
        self.text.tag_configure("errline", background=E["error_line"])
        self.text.tag_configure("execline", background=T.ACCENT_SOFT)
        self.text.tag_lower("curline")
        self.text.tag_raise("execline", "curline")
        self.text.tag_raise("errline", "execline")
        self.text.tag_raise("sel")

        self.text.bind("<Tab>", self._on_tab)
        self.text.bind("<Shift-Tab>", self._on_shift_tab)
        try:   # клавиша есть не во всех версиях Tk (в Tk 8.6.12 на Windows её нет)
            self.text.bind("<ISO_Left_Tab>", self._on_shift_tab)
        except tk.TclError:
            pass
        self.text.bind("<Return>", self._on_return)
        self.text.bind("<BackSpace>", self._on_backspace)
        self.text.bind("<<Modified>>", self._on_modified)
        self.text.bind("<Configure>", lambda e: self._redraw_gutter())
        for ev in ("<KeyRelease>", "<ButtonRelease-1>", "<B1-Motion>"):
            self.text.bind(ev, lambda e: self._mark_current(), add="+")
        self._pending = None
        self._cur = None
        self._exec = None          # строка, которую выполняет бот (подсветка отладчика)
        self.scroll_to_exec = True # прокручивать к ней, когда set_exec_line(..., see=True)

    # ---------------------------------------------------------------- API
    def get(self):
        return self.text.get("1.0", "end-1c")

    def set(self, code):
        self.text.delete("1.0", "end")
        self.text.insert("1.0", code)
        self.text.edit_reset()
        self._exec = None
        self._refresh()

    def mark_error(self, line):
        self.text.tag_remove("errline", "1.0", "end")
        if line:
            self.text.tag_add("errline", f"{line}.0", f"{line}.0 lineend+1c")
            self.text.see(f"{line}.0")

    def clear_error(self):
        self.text.tag_remove("errline", "1.0", "end")

    def set_exec_line(self, line, see=False):
        """Подсветить строку `line`, которую выполняет бот (None — убрать подсветку).
        see=True (обычно на паузе) прокручивает к ней, если включено scroll_to_exec.
        Повторный вызов с той же строкой почти ничего не стоит: можно звать каждый кадр."""
        if line is not None:
            line = int(line)
            last = int(self.text.index("end-1c").split(".")[0])
            if not 1 <= line <= last:
                line = None
        if line != self._exec:
            self._exec = line
            self.text.tag_remove("execline", "1.0", "end")
            if line is not None:
                self.text.tag_add("execline", f"{line}.0", f"{line}.0 lineend+1c")
            self._redraw_gutter()
        if see and line is not None and self.scroll_to_exec:
            self.text.see(f"{line}.0")

    @property
    def exec_line(self):
        return self._exec

    # ----------------------------------------------------------- события
    def _on_yscroll(self, first, last):
        self.vsb.set(first, last)
        self._redraw_gutter()

    def _on_modified(self, _event=None):
        if self.text.edit_modified():
            self.text.edit_modified(False)
            if self._pending:
                self.after_cancel(self._pending)
            self._pending = self.after(120, self._refresh)

    def _refresh(self):
        self._pending = None
        self._highlight()
        self._mark_current(force=True)

    def _mark_current(self, force=False):
        """Подсветить строку с курсором и её номер."""
        line = self.text.index("insert").split(".")[0]
        if line == self._cur and not force:
            return
        self._cur = line
        self.text.tag_remove("curline", "1.0", "end")
        self.text.tag_add("curline", f"{line}.0", f"{line}.0 lineend+1c")
        self._redraw_gutter()

    def _highlight(self):
        src = self.get()
        for name in COLORS:
            self.text.tag_remove(name, "1.0", "end")
        for m in TOKEN_RE.finditer(src):
            kind = m.lastgroup
            self.text.tag_add(kind, f"1.0+{m.start()}c", f"1.0+{m.end()}c")

    def _redraw_gutter(self):
        g = self.gutter
        g.delete("all")
        cur = self.text.index("insert").split(".")[0]
        idx = self.text.index("@0,0")
        while True:
            info = self.text.dlineinfo(idx)
            if info is None:
                break
            y = info[1]
            line = idx.split(".")[0]
            is_exec = self._exec is not None and line == str(self._exec)
            if is_exec:
                h = info[3]
                g.create_rectangle(0, y, GUTTER_W, y + h, fill=T.ACCENT_SOFT, width=0)
                cy = y + h / 2
                g.create_polygon(5, cy - 5, 5, cy + 5, 12, cy, fill=T.ACCENT, outline="")
            g.create_text(GUTTER_W - 10, y + 1, anchor="ne", text=line, font=self.font,
                          fill=T.ACCENT if is_exec else T.MUTED if line == cur else E["gutter_fg"])
            nxt = self.text.index(f"{idx}+1line")
            if nxt == idx:
                break
            idx = nxt

    def _sel_lines(self):
        try:
            a = int(self.text.index("sel.first").split(".")[0])
            b = self.text.index("sel.last")
            bl, bc = map(int, b.split("."))
            if bc == 0 and bl > a:
                bl -= 1
            return a, bl
        except tk.TclError:
            return None

    def _on_tab(self, _e):
        rng = self._sel_lines()
        if rng:
            for ln in range(rng[0], rng[1] + 1):
                self.text.insert(f"{ln}.0", "    ")
        else:
            self.text.insert("insert", "    ")
        return "break"

    def _on_shift_tab(self, _e):
        rng = self._sel_lines()
        if not rng:
            ln = int(self.text.index("insert").split(".")[0])
            rng = (ln, ln)
        for ln in range(rng[0], rng[1] + 1):
            line = self.text.get(f"{ln}.0", f"{ln}.end")
            n = len(line) - len(line.lstrip(" "))
            n = min(4, n)
            if n:
                self.text.delete(f"{ln}.0", f"{ln}.{n}")
        return "break"

    def _on_return(self, _e):
        line = self.text.get("insert linestart", "insert")
        indent = line[: len(line) - len(line.lstrip(" "))]
        if line.rstrip().endswith(":"):
            indent += "    "
        elif line.strip() in ("pass", "break", "continue", "return") or line.strip().startswith("return "):
            indent = indent[:-4]
        try:
            self.text.delete("sel.first", "sel.last")
        except tk.TclError:
            pass
        self.text.insert("insert", "\n" + indent)
        self.text.see("insert")
        self._mark_current()
        return "break"

    def _on_backspace(self, _e):
        if self.text.tag_ranges("sel"):
            return None
        before = self.text.get("insert linestart", "insert")
        if before and before.strip(" ") == "" and len(before) % 4 == 0:
            self.text.delete("insert-4c", "insert")
            return "break"
        return None
