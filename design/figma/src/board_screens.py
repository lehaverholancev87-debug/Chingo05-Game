"""Макеты экранов для Figma: игра, игра с запущенной программой, главное меню (1440x900).

Запуск: python design/figma/src/board_screens.py (PREVIEW=<папка> — ещё и PNG-превью)."""
import kit as K
from kit import T, circle, g, icon, path, rect, text

from office_game import docs as D
from office_game.qt.editor import tokens

W, H = 1440, 900
E = T.EDITOR
CODE_PX, CODE_CW, CODE_LH = 13.333, 8, 18       # кегль, ширина знака и высота строки редактора
LOG_PX, LOG_CW, LOG_LH = 12, 7.2, 15            # то же для «Вывода»

# виды кнопок, которых нет в kit: (фон, рамка, текст, иконка)
K.BTN["stopghost"] = ("none", None, T.BAD, T.BAD)
K.BTN["secondary-disabled"] = (T.SURFACE, T.BORDER_SOFT, T.FAINT, T.FAINT)


def vline(x, y, h):
    return rect(x, y, 1, h, T.BORDER_SOFT, name="divider")


def play_mark(x, cy, color, w=9, h=10):
    """Символ ▶ внутри текста: рисуем фигурой, чтобы шрифт не подставил эмодзи."""
    return g("play mark", path(f"M{x} {cy - h / 2}L{x + w} {cy}L{x} {cy + h / 2}Z", fill=color))


def italic(svg):
    return svg.replace("<text ", '<text font-style="italic" ', 1)


# ------------------------------------------------------------------ верхняя панель
def top_bar(running=False):
    if running:
        bg, fg, dot, label = K.mix(T.SURFACE_2, T.GOOD, .22), T.TEXT, T.GOOD, "Работает: main"
        run = K.button(1266, 10, "Остановить", "stop", "stop", h=34, w=150)
    else:
        bg, fg, dot, label = T.SURFACE_2, T.MUTED, T.FAINT, "Программа остановлена"
        run = K.button(1266, 10, "Запустить", "play", "primary", h=34, w=150)
    pill = g("status pill", rect(.5, .5, 219, 27, bg, 13.5),
             circle(15, 14, 7, dot, opacity=.24) if running else "", circle(15, 14, 4, dot),
             text(27, 14 + 12 * .36, label, 12, fg, 600), x=1034, y=13)
    return g("top bar",
             rect(0, 0, W, 56, T.SURFACE, name="surface"), rect(0, 55, W, 1, T.BORDER_SOFT, name="divider"),
             K.button(14, 10, "Меню", "menu", "ghost", h=34),
             vline(106, 15, 24),
             g("logo", rect(0, 0, 30, 30, T.ACCENT, 9), icon("bot", 5, 5, 20, T.ON_ACCENT), x=123, y=12),
             text(165, 33, "Бот-Офис", 16, T.TEXT, 600),
             vline(262, 15, 24),
             g("button/ghost/Окна", rect(0, 0, 86, 34, "none", T.RADIUS_S), icon("windows", 14, 10, 14, T.MUTED),
               text(34, 17 + 13 * .36, "Окна", 13, T.MUTED, 600), icon("chevron", 70, 11, 12, T.MUTED), x=279, y=10),
             pill, run)


# ------------------------------------------------------------------ плавающие карточки
def stats_card():
    def cell(name, x, value, size, color, cy):
        return g(name, text(x, 17 + 4, name, 11, T.MUTED), text(x, cy + size * .36, value, size, color, 600))
    return g("stats card",
             rect(.5, .5, 659, 57, T.SURFACE, T.RADIUS_L, T.BORDER, name="surface", filt="shadow"),
             cell("Баланс", 20, "$20", 19, T.MONEY, 38), vline(162, 14, 30),
             cell("В минуту", 180, "$0", 15, T.TEXT, 38), cell("Входящие", 300, "2 / 15", 15, T.TEXT, 38),
             vline(392, 14, 30),
             cell("Ранг", 410, "Гараж", 14, T.TEXT, 33),
             text(642, 21, "до «Стартап»: $1 000", 11, T.MUTED, anchor="end"),
             K.progress(410, 46, 232, 0, h=4), x=688, y=72)


def zoom_bar():
    return g("zoom bar",
             rect(.5, .5, 231, 39, T.SURFACE, T.RADIUS_M, T.BORDER, name="surface", filt="shadow"),
             K.button(5, 5, ic="minus", kind="ghost", h=30),
             text(62, 20 + 12 * .36, "107%", 12, T.MUTED, 600, "middle"),
             K.button(91, 5, ic="plus", kind="ghost", h=30), vline(127, 10, 20),
             K.button(132, 5, "Вписать", "fit", "ghost", h=30, w=95), x=1192, y=844)


# ------------------------------------------------------------------ окно кода
def code_line(n, s, x, base, cols):
    """Строка кода: каждый цветной кусок — отдельный текст на моноширинной сетке."""
    parts, pos = [], 0

    def put(a, b, kind):
        chunk = s[a:min(b, cols)]               # что не влезло в окно, отрезаем после разбора
        lead = len(chunk) - len(chunk.lstrip())
        if chunk.strip():
            t = text(x + (a + lead) * CODE_CW, base, chunk.strip(), CODE_PX, E[kind], mono=True)
            parts.append(italic(t) if kind == "comment" else t)
    for a, b, kind in list(tokens(s)) + [(len(s), len(s), "fg")]:
        put(pos, a, "fg")
        mark = s.find("▶", a, b)
        if mark >= 0:
            put(a, mark, kind)
            parts.append(play_mark(x + mark * CODE_CW, base - 4.5, E[kind]))
            put(mark + 1, b, kind)
        else:
            put(a, b, kind)
        pos = b
    return g(f"line {n}", *parts) if parts else ""


def editor(exec_line=None):
    """Редактор в координатах окна: x 1..579, y 92..553."""
    top, bottom, first = 92, 553, 98            # first — верх первой строки
    lines = D.DEFAULT_CODE.split("\n")[:25]
    out = [rect(1, top, 578, bottom - top, E["bg"], name="editor background"),
           rect(1, top, 55, bottom - top, E["gutter_bg"], name="gutter"),
           rect(63, first, 504, CODE_LH, E["current_line"], name="current line")]
    if exec_line:
        y = first + (exec_line - 1) * CODE_LH
        out.append(g("executing line", rect(1, y, 55, CODE_LH, E["exec_line"]),
                     rect(63, y, 504, CODE_LH, E["exec_line"]), play_mark(8, y + 9, T.ACCENT, 7)))
    nums, code = [], []
    for i, s in enumerate(lines):
        base = first + i * CODE_LH + 13.8
        col = T.ACCENT if i + 1 == exec_line else T.MUTED if i == 0 else E["gutter_fg"]
        nums.append(text(45, base, str(i + 1), CODE_PX, col, anchor="end", mono=True))
        code.append(code_line(i + 1, s, 63, base, 63))
    out += [g("line numbers", *nums), g("code", *code), vline(56, top, bottom - top),
            g("horizontal scrollbar", rect(57, 541, 522, 12, E["bg"]), rect(4, 545, 502, 4, T.BORDER, 2)),
            g("vertical scrollbar", rect(571, 95, 4, 312, T.BORDER, 2))]
    return g("editor", *out)


def debug_bar(where, running):
    return g("debug bar",
             K.button(13, 6, "Пауза", "pause", "secondary", h=28),
             K.button(106, 6, ic="step", kind="secondary" if running else "secondary-disabled", h=28),
             vline(141, 10, 20),
             g("bot chip/Бот 1", rect(.5, .5, 59, 23, T.ACCENT_SOFT, 12, T.ACCENT), circle(12, 12, 4, T.BOT_COLORS[0]),
               text(20, 12 + 12 * .36, "Бот 1", 12, T.TEXT, 600), x=149, y=8),
             text(567, 20 + 12 * .36, where, 12, T.TEXT, anchor="end", mono=True),
             rect(1, 42, 578, 1, T.BORDER_SOFT, name="divider"), y=49)


def code_window(running=False, exec_line=None):
    left = [K.button(116, 10, "Запустить", "play", "primary", h=28, w=112),
            K.button(232, 10, ic="stop", kind="stopghost", h=28)]
    if running:
        left.append(g("run mark", circle(275, 24, 3, T.GOOD), text(286, 24 + 12 * .36, "работает", 12, T.GOOD, 600)))
    right = K.button(474, 10, ic="example", kind="ghost", h=28) + K.button(508, 10, ic="help", kind="ghost", h=28)
    where = f"Бот 1 · main:{exec_line}" if running else "Бот 1 · не запущен"
    hint = "Ctrl+Enter — запустить   ·   Ctrl+N — новое окно   ·   F6 — пауза   ·   Esc — скрыть"
    body = debug_bar(where, running) + editor(exec_line) + text(17, 573, hint, 12, T.FAINT)
    return K.panel("code", "main", 16, 72, 580, 586, body, key="C", active=True, left="".join(left), right=right)


# ------------------------------------------------------------------ окно «Вывод»
def output_window(running=False):
    """После запуска журнал длиннее окна: он прокручен к последней строке, виден ползунок."""
    first = 56 if running else 68               # центр первой строки
    rows = [] if running else [("Добро пожаловать в Бот-Офис!", T.GOLD, 600)]
    rows.append(("Подсказки (нажмите, чтобы открыть):", T.MUTED, 400))
    out = []

    def base(i):
        return first + i * LOG_LH + LOG_PX * .36
    for i, (s, col, wt) in enumerate(rows):
        out.append(text(13, base(i), s, LOG_PX, col, wt, mono=True))
    for i, (_, title, _) in enumerate(D.HINTS, len(rows)):
        x = round(13 + 4 * LOG_CW, 1)
        out.append(g(f"hint link/{title}", text(round(13 + 2 * LOG_CW, 1), base(i), "›", LOG_PX, T.ACCENT, mono=True),
                     text(x, base(i), title, LOG_PX, T.ACCENT, mono=True),
                     rect(x, round(base(i)) + 2, round(len(title) * LOG_CW, 1), 1, T.ACCENT, opacity=.5)))
    if running:
        i = len(rows) + len(D.HINTS)
        out.append(g("program started", play_mark(13, first + i * LOG_LH, T.MUTED),
                     text(30, base(i), "Программа запущена", LOG_PX, T.MUTED, mono=True)))
        out.append(g("vertical scrollbar", rect(571, 68, 4, 128, T.BORDER, 2)))
    help_w, clear_w = 113, 109
    right = (K.button(536 - help_w - 4 - clear_w, 10, "Очистить", "clear", "ghost", h=28, w=clear_w)
             + K.button(536 - help_w, 10, "Подсказки", "help", "ghost", h=28, w=help_w))
    return K.panel("output", "Вывод", 16, 674, 580, 210, g("console", *out), key="O", right=right)


# ------------------------------------------------------------------ меню «Окна»
def windows_menu():
    rows = [("terminal", "Вывод", "O", T.ACCENT), ("bag", "Магазин", "M", T.MUTED), ("target", "Задания", "Q", T.MUTED),
            ("trophy", "Карьера", "K", T.MUTED), ("help", "Справка", "H", T.MUTED), None,
            ("dot", "main", "C", T.GOOD), ("plus", "Новое окно кода", "Ctrl+N", T.ACCENT)]
    out, y = [rect(.5, .5, 231, 255, T.SURFACE, T.RADIUS_M, T.BORDER, name="surface", filt="shadow")], 7.5
    for r in rows:
        if r is None:
            out.append(rect(15, y + 4, 202, 1, T.BORDER_SOFT, name="divider"))
            y += 11
            continue
        ic, title, key, col = r
        out.append(g(f"menu item/{title}", rect(7, 0, 218, 33, "none", T.RADIUS_S), icon(ic, 13, 9.5, 14, col),
                     text(37, 16.5 + 13 * .36, title, 13), text(157, 16.5 + 13 * .36, key, 13), y=y))
        y += 33
    return g("menu/Окна", *out, x=279, y=50)


# ------------------------------------------------------------------ экраны
def game(running=False):
    office, _ = K.office(608, 179, 827)
    return [K.void(0, 56, W, H - 56), office, stats_card(), zoom_bar(),
            code_window(running, 20 if running else None), output_window(running), top_bar(running),
            windows_menu() if running else ""]


def menu_button(y, title, ic, primary=False):
    fg, col = (T.ON_ACCENT, T.ON_ACCENT) if primary else (T.TEXT, T.MUTED)
    out = [rect(0, 0, 337, 51, T.ACCENT_HOVER, 14) if primary else
           rect(0, 0, 337, 51, K.mix(T.CANVAS, T.SURFACE, .78), 14, T.BORDER_SOFT),
           icon(ic, 18, 16.5, 18, col), text(50, 25.5 + 16 * .36, title, 16, fg, 600)]
    if primary:
        out.append(icon("chevron_right", 301, 17.5, 16, fg))
    return g(f"menu button/{title}", *out, x=123.5, y=y)


def main_menu():
    office, _ = K.office(475, 111, 908)
    stops = "".join(f'<stop offset="{o}" stop-color="{T.CANVAS}" stop-opacity="{a}"/>'
                    for o, a in ((0, .92), (.3, .78), (.58, .27), (1, .16)))
    defs = (f'<defs><linearGradient id="menuShade" x1="0" y1="0" x2="1" y2="0">{stops}</linearGradient>'
            f'<radialGradient id="menuVignette" gradientUnits="userSpaceOnUse" cx="{W * .55}" cy="{H / 2}" r="{W * .75}">'
            f'<stop offset="0.55" stop-color="{T.SHADOW}" stop-opacity="0"/>'
            f'<stop offset="1" stop-color="{T.SHADOW}" stop-opacity="0.59"/></radialGradient></defs>')
    return [defs, g("office behind the menu", office, opacity=.54),
            g("dark overlay", rect(0, 0, W, H, "url(#menuShade)"), rect(0, 0, W, H, "url(#menuVignette)")),
            g("title", text(121, 320, "Бот-Офис", 53, T.TEXT, 600),
              K.para(122, 357, ["Программируй ботов на Python и построй", "самую крутую компанию"], 16, T.MUTED, lh=23)),
            g("menu buttons", menu_button(425.5, "Новая игра", "play", True), menu_button(489.5, "Настройки", "gear"),
              menu_button(553.5, "Выход", "exit")),
            g("footer", text(122, 873, "Python 3 · PySide6", 12, T.FAINT),
              text(1408, 873, "Стрелки — выбор   ·   Enter — открыть", 12, T.FAINT, anchor="end"))]


if __name__ == "__main__":
    K.save("02-screen-game", W, H, *game(), bg=T.CANVAS)
    K.save("03-screen-running", W, H, *game(running=True), bg=T.CANVAS)
    K.save("04-screen-menu", W, H, *main_menu(), bg=T.CANVAS)
