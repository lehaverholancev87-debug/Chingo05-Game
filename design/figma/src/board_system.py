"""Макет «Дизайн-система»: цвета, шрифты, радиусы, отступы, иконки и компоненты игры.

Запуск: python design/figma/src/board_system.py -> design/figma/01-design-system.svg"""
import kit as K
from kit import T, circle, g, icon, mix, para, path, rect, text, text_w

W, M = 1440, 64
CW, GAP = 150, 16                       # сетка: 8 колонок по 150 через 16
SECTION, BLOCK = 72, 40                 # между разделами и между группами внутри раздела


def col(i):
    return M + i * (CW + GAP)


def span(n):
    return n * CW + (n - 1) * GAP


def heading(y, title, sub):
    return g(f"heading/{title}", text(M, y + 24, title, 24, T.TEXT, 600), text(M, y + 48, sub, 13, T.MUTED))


def subhead(x, y, s):
    """Подзаголовок группы; содержимое начинается с y + 28."""
    return text(x, y + 14, s, 14, T.TEXT, 600)


# ------------------------------------------------------------------ цвета
def swatch(x, y, name, value, note="", layer=None):
    # все плашки в рамке: тёмные цвета сливаются с фоном доски
    out = [rect(.5, .5, CW - 1, 55, value, T.RADIUS_M, T.BORDER_SOFT, name="fill"),
           text(0, 74, name, 13, T.TEXT, 600), text(0, 92, value, 12, T.MUTED)]
    if note:
        out.append(text(0, 109, note, 12, T.MUTED))
    return g(f"color/{layer or name}", *out, x=x, y=y)


def swatches(c0, y, title, items, prefix=""):
    """items: (имя, цвет, пояснение). Возвращает группу с подзаголовком."""
    x = col(c0)
    parts = [subhead(x, y, title)]
    for i, (n, v, note) in enumerate(items):
        parts.append(swatch(col(c0 + i % 8), y + 28 + (i // 8) * 133, n, v, note, prefix + n))
    return g(f"colors/{title}", *parts)


def tok(name, note):
    return name, getattr(T, name), note


def colours(y):
    out = [heading(y, "Цвета", "Имена и значения из office_game/qt/theme.py")]
    y += 80
    out.append(swatches(0, y, "Поверхности", [
        tok("CANVAS", "фон вокруг офиса"), tok("HEADER", "верх шапки окон"), tok("SURFACE", "тело окон"),
        tok("SURFACE_2", "поля, строки"), tok("SURFACE_3", "наведение"), tok("BORDER", "рамки окон"),
        tok("BORDER_SOFT", "разделители"), tok("SHADOW", "тень окон")]))
    y += 28 + 109 + BLOCK
    out.append(swatches(0, y, "Текст", [
        tok("TEXT", "основной"), tok("MUTED", "подписи"), tok("FAINT", "второстепенное")]))
    out.append(swatches(3, y, "Фон-«пустота»", [
        tok("VOID_TOP", "верх градиента"), tok("VOID_BOTTOM", "низ градиента"),
        tok("NEBULA_A", "туманность слева"), tok("NEBULA_B", "туманность справа")]))
    # скругление фона-образца: сам градиент, без clipPath
    vx, vy = col(7), y + 28
    out.append(g("color/void sample", *[rect(0, 0, CW, 56, f"url(#{i})", T.RADIUS_M) for i in ("void", "nebA", "nebB")],
                 rect(.5, .5, CW - 1, 55, "none", T.RADIUS_M, T.BORDER_SOFT),
                 text(0, 74, "Фон целиком", 13, T.TEXT, 600), para(0, 92, ["градиент и две", "туманности"], 12, T.MUTED, lh=17),
                 x=vx, y=vy))
    y += 28 + 109 + BLOCK
    out.append(swatches(0, y, "Акцент", [
        tok("ACCENT", "главное действие"), tok("ACCENT_HOVER", "наведение"), tok("ACCENT_PRESS", "нажатие"),
        tok("ACCENT_SOFT", "выбранный пункт"), tok("ON_ACCENT", "текст на акценте")]))
    out.append(swatches(5, y, "Состояния", [
        tok("GOOD", "работает, готово"), tok("WARN", "пауза, внимание"), tok("BAD", "ошибка, удаление")]))
    y += 28 + 109 + BLOCK
    names = {"doc": "документы", "code": "код", "design": "дизайн", "ai": "нейросети"}
    out.append(swatches(0, y, "Задачи, TASK", [(k, v, names[k]) for k, v in T.TASK.items()], "TASK."))
    out.append(swatches(4, y, "Деньги и награды", [tok("MONEY", "баланс, доход"), tok("GOLD", "ранг, монеты")]))
    y += 28 + 109 + BLOCK
    out.append(swatches(0, y, "Боты, BOT_COLORS",
                        [(f"Бот {i + 1}", v, "") for i, v in enumerate(T.BOT_COLORS)], "BOT_COLORS."))
    y += 28 + 92 + BLOCK
    notes = {"bg": "фон", "fg": "текст", "gutter_bg": "фон номеров", "gutter_fg": "номера строк",
             "current_line": "текущая строка", "selection": "выделение", "exec_line": "строка бота",
             "error_line": "строка с ошибкой", "keyword": "ключевые слова", "api": "команды игры",
             "builtin": "встроенные", "string": "строки", "number": "числа", "comment": "комментарии",
             "defname": "имена функций"}
    out.append(swatches(0, y, "Редактор кода, EDITOR", [(k, v, notes[k]) for k, v in T.EDITOR.items()], "EDITOR."))
    y += 28 + 133 + 109
    return g("section/Цвета", *out), y


# ------------------------------------------------------------------ шрифты
TYPE = [        # образец, px, pt, вес, где используется
    ("Бот-Офис", 53, "40", 600, "Название в главном меню"),
    ("Настройки", 23, "17", 600, "Заголовок экрана настроек"),
    ("$3 000", 19, "14", 600, "Баланс"),
    ("Улучшения", 17, "13", 600, "Заголовок страницы в окне"),
    ("2 / 15", 15, "11.5", 600, "Показатели офиса"),
    ("Магазин", 14, "10.5", 600, "Заголовок окна"),
    ("Запустить", 13, "10", 600, "Кнопки"),
    ("Идём ко «Входящим» и берём задачу", 13, "10", 400, "Основной текст"),
    ("Программа остановлена", 12, "9", 600, "Статус программы"),
    ("Наведите курсор на карточку", 12, "9", 400, "Пояснения и подсказки"),
    ("разовая покупка", 11, "8.5", 400, "Мелкие подписи"),
]
MONO = [("bot.move(\"right\")", 14, "10.5", "Редактор кода"),
        ("bot.go_to(x, y)", 13, "9.5", "Вывод программы"),
        ("walk(*office.inbox)", 12, "9", "Место остановки, отладка")]


def type_row(y, h, sample, px, pt, weight, use, mono=False):
    b = h / 2 + 4.5
    return g(f"type/{use}", text(0, h / 2 + px * .36, sample, px, T.TEXT, weight, mono=mono),
             text(col(3) - M, b, f"{px} px, {pt} pt".replace(".", ","), 13, T.MUTED),
             text(col(4) - M, b, "Полужирный 600" if weight == 600 else "Обычный 400", 13, T.MUTED),
             text(col(5) - M, b, use, 13, T.MUTED), x=M, y=y)


def typography(y):
    out = [heading(y, "Шрифты", "Размер в макете равен размеру Qt в пунктах, умноженному на 1,333. "
                   "В игре вместо Inter стоит Segoe UI, вместо JetBrains Mono — Cascadia Mono.")]
    y += 80
    out.append(subhead(M, y, "Inter"))
    y += 28
    for s, px, pt, w, use in TYPE:
        h = max(36, round(px * 1.35 / 4) * 4)
        out.append(type_row(y, h, s, px, pt, w, use))
        y += h
    y += BLOCK - 8
    out.append(subhead(M, y, "JetBrains Mono, только для кода"))
    y += 28
    for s, px, pt, use in MONO:
        out.append(type_row(y, 36, s, px, pt, 400, use, True))
        y += 36
    return g("section/Шрифты", *out), y


# --------------------------------------------------------- радиусы и отступы
def scale(y):
    out = [heading(y, "Радиусы и отступы", "Все размеры в пикселях")]
    y += 80
    out += [subhead(col(0), y, "Радиусы"), subhead(col(4), y, "Отступы")]
    y += 28
    use = {"S": ["кнопки, поля,", "пункты меню"], "M": ["карточки, меню"], "L": ["окна, карточки", "улучшений"]}
    for i, k in enumerate("SML"):
        r = getattr(T, f"RADIUS_{k}")
        out.append(g(f"radius/RADIUS_{k}", rect(.5, .5, CW - 1, 95, T.SURFACE_2, r, T.BORDER),
                     text(0, 116, f"RADIUS_{k}", 13, T.TEXT, 600), text(CW, 116, str(r), 13, T.MUTED, anchor="end"),
                     para(0, 134, use[k], 12, T.MUTED, lh=17), x=col(i), y=y))
    for i in range(1, 7):
        v = getattr(T, f"SP{i}")
        out.append(g(f"spacing/SP{i}", text(0, 15, f"SP{i}", 13, T.TEXT, 600), text(48, 15, str(v), 13, T.MUTED),
                     rect(80, 4, v, 14, T.ACCENT), x=col(4), y=y + (i - 1) * 26))
    return g("section/Радиусы и отступы", *out), y + 152


# ------------------------------------------------------------------ иконки
def icons(y):
    out = [heading(y, "Иконки", "Сетка 16 × 16, линия 1,6 со скруглёнными концами. Здесь увеличены до 20 px.")]
    y += 80
    names = list(K.ICONS)
    for i, n in enumerate(names):
        out.append(g(f"icon cell/{n}", icon(n, 0, 0, 20), text(32, 14.5, n, 13, T.MUTED),
                     x=col(i % 8), y=y + i // 8 * 40))
    return g("section/Иконки", *out), y + (len(names) - 1) // 8 * 40 + 20


# -------------------------------------------------------------- компоненты
def cap(x, y, s):
    return text(x, y, s, 12, T.MUTED)


def custom_icon_button(name, ic, bg, color, border=None, h=30):
    o = .5 if border else 0
    return g(f"button/{name}", rect(o, o, h - 2 * o, h - 2 * o, bg, T.RADIUS_S, border), icon(ic, (h - 14) / 2, (h - 14) / 2, 14, color))


def pill(x, y, s, kind, w=220):
    """StatusPill из widgets.py."""
    bg, fg, dot = {"idle": (T.SURFACE_2, T.MUTED, T.FAINT), "on": (mix(T.SURFACE_2, T.GOOD, .22), T.TEXT, T.GOOD),
                   "paused": (mix(T.SURFACE_2, T.WARN, .24), T.TEXT, T.WARN),
                   "error": (mix(T.SURFACE_2, T.BAD, .24), T.TEXT, T.BAD)}[kind]
    halo = circle(15, 14, 7, dot, opacity=.24) if kind == "on" else ""
    return g(f"status/{kind}", rect(0, 0, w, 28, bg, 14), halo, circle(15, 14, 4, dot),
             text(27, 18.3, s, 12, fg, 600), x=x, y=y)


def switch(x, y, on):
    return g(f"switch/{'on' if on else 'off'}",
             rect(1, 5, 34, 18, T.ACCENT if on else T.SURFACE_2, 9, T.ACCENT if on else T.BORDER),
             circle(26 if on else 10, 14, 6.5, T.ON_ACCENT if on else T.MUTED), x=x, y=y)


def segmented(x, y, options, sel, seg):
    out = [rect(.5, .5, seg * len(options) + 5, 31, T.SURFACE_2, T.RADIUS_S + 2.5, T.BORDER_SOFT)]
    for i, s in enumerate(options):
        if i == sel:
            out.append(rect(3 + i * seg, 3, seg, 26, T.ACCENT, T.RADIUS_S, name="selected"))
        out.append(text(3 + (i + .5) * seg, 20.7, s, 13, T.ON_ACCENT if i == sel else T.MUTED, 600, "middle"))
    return g("segmented", *out, x=x, y=y)


def stepper(x, y, value):
    return g("stepper", K.button(0, 0, ic="minus", h=32), text(64, 21, value, 14, T.TEXT, 600, "middle"),
             K.button(96, 0, ic="plus", h=32), x=x, y=y)


def menu(x, y, w):
    """Меню «Окна»: игровые окна, черта, окна кода. Бирюзовая иконка — окно открыто."""
    A, N = T.ACCENT, T.MUTED
    rows = [("terminal", A, "Вывод", "O"), ("dot", T.GOOD, "Магазин", "M"), ("target", N, "Задания", "Q"),
            ("trophy", N, "Карьера", "K"), ("help", N, "Справка", "H"), None,
            ("code", A, "main", "C"), ("plus", A, "Новое окно кода", "Ctrl+N")]
    yy, out = 6, []
    for i, r in enumerate(rows):
        if r is None:
            out.append(rect(14, yy + 5, w - 28, 1, T.BORDER_SOFT, name="separator"))
            yy += 11
            continue
        ic, c, s, key = r
        out.append(g(f"menu item/{s}", rect(6, 0, w - 12, 34, T.ACCENT_SOFT, T.RADIUS_S - 2, name="selected") if i == 0 else "",
                     icon(ic, 16, 9, 16, c), text(42, 21.7, s, 13), text(w - 18, 21.7, key, 13, T.TEXT, anchor="end"), y=yy))
        yy += 34
    h = yy + 6
    return g("menu/Окна", rect(.5, .5, w - 1, h - 1, T.SURFACE, T.RADIUS_M, T.BORDER, name="surface"), *out, x=x, y=y), h


def output_window(x, y, w, h, active):
    links = ["Как запустить код", "Несколько окон кода", "Окна на экране", "Офис и камера", "Задания и улучшения",
             "Пауза и пошаговая отладка"]
    body = [text(13, 76, "Добро пожаловать в Бот-Офис!", 13, T.GOLD, 600, mono=True),
            text(13, 98, "Подсказки (нажмите, чтобы открыть):", 13, T.TEXT, mono=True)]
    for i, s in enumerate(links):
        by = 120 + i * 22
        body += [path(f"M29 {by - 7}l3 3-3 3", T.ACCENT, 1.2), text(41, by, s, 13, T.ACCENT, mono=True),
                 rect(41, by + 3, round(text_w(s, 13, mono=True)), 1, T.ACCENT, opacity=.6)]
    tips = K.button(w - 38 - 4 - 126, 10, "Подсказки", "help", "ghost", h=28, w=126)
    clear = K.button(w - 38 - 4 - 126 - 4 - 116, 10, "Очистить", "clear", "ghost", h=28, w=116)
    return g("window active" if active else "window inactive",
             K.panel("output", "Вывод", x, y, w, h, g("console", *body), "O", active, left=clear, right=tips))


CARD = {     # фон, рамка, заголовок, фон значка, иконка: STYLE и BADGE_STYLE из shop.py
    "locked": (T.SURFACE, T.BORDER_SOFT, T.FAINT, T.SURFACE_2, T.FAINT),
    "noroom": (T.SURFACE_2, T.BORDER, T.TEXT, T.SURFACE_3, T.MUTED),
    "unaffordable": (T.SURFACE_2, T.BORDER, T.TEXT, T.SURFACE_3, T.TEXT),
    "affordable": (T.SURFACE_2, T.ACCENT, T.TEXT, T.ACCENT_SOFT, T.ACCENT_HOVER),
    "maxed": (mix(T.SURFACE_2, T.GOOD, .14), mix(T.BORDER, T.GOOD, .55), T.TEXT, mix(T.SURFACE_2, T.GOOD, .3), T.GOOD),
}


def upgrade(x, y, state, ic, title, level, top, price=""):
    """Карточка улучшения 196 × 96, как TreeCanvas._paint_node."""
    w, h = 196, 96
    fill, border, tcol, bbg, bfg = CARD[state]
    out = []
    if state != "locked":
        out.append(rect(.5, 3.5, w - 1, h - 1, T.SHADOW, T.RADIUS_L, opacity=.2, name="shadow"))
    out.append(rect(.5, .5, w - 1, h - 1, fill, T.RADIUS_L, border, 1.6 if state == "affordable" else 1, name="card"))
    out.append(g("badge", circle(27, 27, 17, bbg), icon(ic, 18, 18, 18, bfg)))
    n = len(title)
    out += [text(53, 27 + 4.6 + (i - (n - 1) / 2) * 17, s, 13, tcol, 600) for i, s in enumerate(title)]
    cnt = f"{level}/{top}"
    cw = 24
    gap = 2 if top > 6 else 3
    seg = (w - 20 - cw - 8 - (top - 1) * gap) / top
    off = T.BORDER_SOFT if state == "locked" else T.BORDER
    out.append(g("level", *[rect(round(10 + i * (seg + gap), 2), 51.5, round(seg, 2), 5, T.GOOD if i < level else off, 2)
                            for i in range(top)],
                 text(w - 10, 58, cnt, 11, T.FAINT if state == "locked" else T.MUTED, anchor="end")))
    by = h - 31
    if state == "affordable":
        out.append(g("buy", rect(9, by, w - 18, 23, T.ACCENT, 11.5),
                     text(w / 2, by + 15.8, "Купить · " + price, 12, T.ON_ACCENT, 600, "middle")))
    elif state in ("unaffordable", "noroom"):
        ok = state == "unaffordable"
        out.append(g("price", rect(9.5, by + .5, w - 19, 22, T.SURFACE, 11, T.BORDER_SOFT),
                     text(w / 2, by + 15.8, price if ok else "Нет места", 12, T.MUTED if ok else T.FAINT, 600, "middle")))
    elif state == "locked":
        out += [icon("lock", 10, by + 4, 14, T.FAINT), text(29, by + 15.5, "закрыто", 11, T.FAINT)]
    else:
        out += [icon("check", 9, by + 3, 16, T.GOOD), text(29, by + 15.8, "максимум", 12, T.GOOD, 600)]
    return g(f"upgrade/{state}", *out, x=x, y=y)


def components(y):
    out = [heading(y, "Компоненты", "Виды и состояния из widgets.py, style.py, shop.py и app.py")]
    y += 80

    out.append(subhead(M, y, "Кнопки"))
    y += 28
    for i, (kind, s, ic, note) in enumerate([
            ("primary", "Запустить", "play", "Основная"), ("primary-hover", "Запустить", "play", "При наведении"),
            ("secondary", "Пауза", "pause", "Вторичная"), ("ghost", "Очистить", "clear", "Прозрачная"),
            ("ghost-hover", "Очистить", "clear", "При наведении"), ("danger", "Удалить", "trash", "Опасная"),
            ("stop", "Остановить", "stop", "Остановка"), ("disabled", "Запустить", "play", "Недоступна")]):
        out += [K.button(col(i), y, s, ic, kind, h=32, w=136), cap(col(i), y + 52, note)]
    y += 56 + BLOCK

    out.append(subhead(M, y, "Кнопки-иконки"))
    y += 28
    soft = mix(T.SURFACE_2, T.BAD, .22)
    for i, (b, note) in enumerate([
            (K.button(0, 0, ic="plus"), "Вторичная"),
            (custom_icon_button("secondary-disabled/step", "step", T.SURFACE, T.FAINT, T.BORDER_SOFT), "Недоступна"),
            (K.button(0, 0, ic="help", kind="ghost"), "Прозрачная"),
            (K.button(0, 0, ic="help", kind="ghost-hover"), "При наведении"),
            (K.button(0, 0, ic="close", kind="ghost"), "Закрыть"),
            (custom_icon_button("close-hover/close", "close", soft, T.BAD), "При наведении"),
            (custom_icon_button("stopghost/stop", "stop", "none", T.BAD), "Остановить"),
            (custom_icon_button("stopghost-hover/stop", "stop", soft, T.BAD), "При наведении")]):
        out += [g(f"icon button/{i + 1} {note}", b, x=col(i), y=y), cap(col(i), y + 50, note)]
    y += 54 + BLOCK

    out.append(subhead(M, y, "Статус программы"))
    y += 28
    for i, (k, s, note) in enumerate([("idle", "Программа остановлена", "Остановлена"), ("on", "Работает: main", "Работает"),
                                      ("paused", "Пауза  ·  F6 продолжить", "Пауза"), ("error", "Ошибка в программе", "Ошибка: вид есть, игра его пока не включает")]):
        out += [pill(col(i * 2), y, s, k), cap(col(i * 2), y + 48, note)]
    y += 52 + BLOCK

    for i, s in enumerate(["Клавиша", "Переключатель", "Выбор из вариантов", "Счётчик"]):
        out.append(subhead(col(i * 2), y, s))
    y += 28
    out += [K.keycap(col(0), y + 7, "M"), K.keycap(col(1), y + 7, "M", True),
            cap(col(0), y + 52, "Обычное окно"), cap(col(1), y + 52, "Активное окно"),
            switch(col(2), y + 2, False), switch(col(3), y + 2, True),
            cap(col(2), y + 52, "Выключен"), cap(col(3), y + 52, "Включён"),
            segmented(col(4), y, ["90%", "100%", "110%", "125%"], 1, 66), cap(col(4), y + 52, "Масштаб интерфейса"),
            stepper(col(6), y, "14 pt"), cap(col(6), y + 52, "Размер шрифта в редакторе")]
    y += 56 + BLOCK

    out.append(subhead(M, y, "Полоса прогресса"))
    y += 28
    for i, (f, s) in enumerate([(0, "Пусто"), (.35, "35%"), (.7, "70%"), (1, "Заполнена")]):
        out += [K.progress(col(i * 2), y, 220, f), cap(col(i * 2), y + 26, s)]
    y += 30 + BLOCK

    out += [subhead(col(0), y, "Окно активное"), subhead(col(3), y, "Окно неактивное"), subhead(col(6), y, "Меню «Окна»")]
    y += 28
    m, mh = menu(col(6), y + 40, span(2))
    h = 40 + mh
    bw = 116
    btn = g("menu button/Окна", rect(0, 0, bw, 34, T.SURFACE_3, T.RADIUS_S), icon("windows", 12, 10, 14, T.TEXT),
            text(32, 21.7, "Окна", 13, T.TEXT, 600), icon("chevron", bw - 24, 11, 12, T.TEXT), x=col(6), y=y)
    out += [output_window(col(0), y, span(3), h, True), output_window(col(3), y, span(3), h, False), btn, m]
    y += h + BLOCK

    out.append(subhead(M, y, "Карточка улучшения"))
    y += 28
    for i, (st, ic, title, lv, top, price, note) in enumerate([
            ("locked", "code", ["Стол «Код»"], 0, 4, "", "Закрыта: нужно предыдущее"),
            ("noroom", "doc", ["Стол", "«Документы»"], 1, 3, "", "В офисе нет места"),
            ("unaffordable", "chip", ["Мощные", "процессоры"], 2, 6, "$361", "Не хватает денег"),
            ("affordable", "bot", ["Нанять бота"], 1, 7, "$132", "Можно купить"),
            ("maxed", "battery", ["Аккумуляторы"], 4, 4, "", "Куплена полностью")]):
        out += [upgrade(M + i * 279, y, st, ic, title, lv, top, price), cap(M + i * 279, y + 120, note)]
    return g("section/Компоненты", *out), y + 124


if __name__ == "__main__":
    y = M
    parts = [g("title", text(M, y + 36, "Дизайн-система «Бот-Офис»", 40, T.TEXT, 600),
               text(M, y + 68, "Цвета, шрифты, размеры, иконки и компоненты игры, в которой офисными роботами управляет код на Python.",
                    14, T.MUTED))]
    y += 72 + SECTION - 16
    for f in (colours, typography, scale, icons, components):
        s, y = f(y)
        parts.append(s)
        y += SECTION
    K.save("01-design-system", W, round(y - SECTION + M), *parts, bg=T.CANVAS)
