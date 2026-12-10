"""Редактор кода с номерами строк, подсветкой и автоотступами."""

import keyword
import re
import tkinter as tk

BG = "#1b1e26"
FG = "#e6e6e6"
GUTTER_BG = "#16181f"
GUTTER_FG = "#5c6479"

PATTERNS = [
    ("comment", r"#[^\n]*"),
    ("string", r'"""[\s\S]*?"""|\'\'\'[\s\S]*?\'\'\'|"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\''),
    ("keyword", r"\b(?:" + "|".join(keyword.kwlist) + r")\b"),
    ("api", r"\b(?:bot|office)\b"),
    ("builtin", r"\b(?:print|range|len|int|str|float|list|dict|min|max|abs|sum|sorted|enumerate|zip|any|all|round)\b"),
    ("number", r"\b\d+(?:\.\d+)?\b"),
    ("defname", r"(?<=\bdef )\w+"),
]
COLORS = {
    "keyword": "#c792ea",
    "api": "#ffcb6b",
    "builtin": "#82aaff",
    "string": "#c3e88d",
    "number": "#f78c6c",
    "comment": "#6b7489",
    "defname": "#89ddff",
}
TOKEN_RE = re.compile("|".join(f"(?P<{n}>{p})" for n, p in PATTERNS))


class CodeEditor(tk.Frame):
    def __init__(self, master, font=("Consolas", 12)):
        super().__init__(master, bg=BG)
        self.font = font
        self.gutter = tk.Canvas(self, width=44, bg=GUTTER_BG, highlightthickness=0)
        self.text = tk.Text(
            self, wrap="none", undo=True, maxundo=-1, font=font, bg=BG, fg=FG,
            insertbackground="#ffffff", selectbackground="#3a4a6b", borderwidth=0,
            highlightthickness=0, padx=8, pady=6, tabs=("1c",),
        )
        self.vsb = tk.Scrollbar(self, orient="vertical", command=self.text.yview)
        self.hsb = tk.Scrollbar(self, orient="horizontal", command=self.text.xview)
        self.text.configure(yscrollcommand=self._on_yscroll, xscrollcommand=self.hsb.set)

        self.gutter.grid(row=0, column=0, sticky="ns")
        self.text.grid(row=0, column=1, sticky="nsew")
        self.vsb.grid(row=0, column=2, sticky="ns")
        self.hsb.grid(row=1, column=1, sticky="ew")
        self.rowconfigure(0, weight=1)
        self.columnconfigure(1, weight=1)

        for name, color in COLORS.items():
            self.text.tag_configure(name, foreground=color)
        self.text.tag_configure("errline", background="#5a1f24")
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
        self._pending = None

    # ---------------------------------------------------------------- API
    def get(self):
        return self.text.get("1.0", "end-1c")

    def set(self, code):
        self.text.delete("1.0", "end")
        self.text.insert("1.0", code)
        self.text.edit_reset()
        self._refresh()

    def mark_error(self, line):
        self.text.tag_remove("errline", "1.0", "end")
        if line:
            self.text.tag_add("errline", f"{line}.0", f"{line}.0 lineend+1c")
            self.text.see(f"{line}.0")

    def clear_error(self):
        self.text.tag_remove("errline", "1.0", "end")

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
        idx = self.text.index("@0,0")
        while True:
            info = self.text.dlineinfo(idx)
            if info is None:
                break
            y = info[1]
            line = idx.split(".")[0]
            g.create_text(38, y, anchor="ne", text=line, fill=GUTTER_FG, font=self.font)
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
        return "break"

    def _on_backspace(self, _e):
        if self.text.tag_ranges("sel"):
            return None
        before = self.text.get("insert linestart", "insert")
        if before and before.strip(" ") == "" and len(before) % 4 == 0:
            self.text.delete("insert-4c", "insert")
            return "break"
        return None
