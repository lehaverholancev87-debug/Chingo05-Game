"""Макет «Окна»: магазин, задания, карьера, справка, подсказка и вопрос о сбросе.

Тексты и числа берутся из config.py, quests.py и docs.py; раскладка дерева повторяет
office_game/qt/shop.py. Запуск: python design/figma/src/board_windows.py"""
import re

import kit as K
from kit import T, circle, g, icon, mix, para, path, rect, text, text_w
from office_game import config as C
from office_game import docs as D
from office_game import quests as Q

MONEY = 3000
LEVELS = {"hire": 1, "motors": 1}
RANK = 0


def money(v):
    return f"${v:,.0f}".replace(",", " ")


def mid(cy, size):
    """Базовая линия текста, центр которого на высоте cy."""
    return cy + size * .36


def wrap(s, width, size, weight=400):
    """Разбивка на строки; остаётся около 8% запаса, потому что text_w чуть завышает ширину Inter."""
    lines, cur = [], ""
    for word in s.split(" "):
        nxt = f"{cur} {word}" if cur else word
        if cur and text_w(nxt, size, weight) > width * .95:
            lines.append(cur)
            cur = word
        else:
            cur = nxt
    return lines + [cur]


def btn(x, y, label, kind, w, ic=None, focus=False):
    """Кнопка высотой 32 с подписью по центру; focus — рамка кнопки по умолчанию, как в игре."""
    bg, bd, fg, icol = K.BTN[kind]
    shift = 10 if ic else 0
    tw = text_w(label, 13, 600) * .96
    return g(f"button/{kind}/{label}" + ("/focus" if focus else ""),
             rect(.5, .5, w - 1, 31, bg, T.RADIUS_S, T.ACCENT if focus else bd),
             icon(ic, round(w / 2 - tw / 2 - 10, 1), 9, 14, icol) if ic else "",
             text(w / 2 + shift, mid(16, 13), label, 13, fg, 600, "middle"), x=x, y=y)


GLYPH = {"▶": "play", "■": "stop"}


def rich(x, y, s, size, color):
    """Строка, в которой ▶ и ■ заменены иконками игры."""
    out = []
    for part in re.split("([▶■])", s):
        if part in GLYPH:
            out.append(icon(GLYPH[part], round(x - 1, 1), round(y - size * .36 - 7, 1), 14, color))
            x += 12
        elif part:
            lead = len(part) - len(part.lstrip(" "))
            x += lead * size * .28
            out.append(text(round(x, 1), y, part.strip(" "), size, color))
            x += text_w(part.strip(" "), size) * .955 + size * .28
    return "".join(out)


# ------------------------------------------------------------------ магазин
CARD_H, GAP_X, GAP_Y, PAD = 96, 14, 48, 18
ROOT_W, ROOT_H, BADGE = 168, 44, 34
ICON = {"hire": "bot", "motors": "bolt", "battery": "battery", "gps": "pin", "scanner": "scan",
        "desk_doc": "doc", "desk_code": "code", "desk_design": "pen", "desk_ai": "spark",
        "cpu": "chip", "contracts": "coins", "marketing": "trend"}
EDGE_OPEN, EDGE_DONE = mix(T.ACCENT, T.SURFACE, .15), mix(T.GOOD, T.SURFACE, .15)


def depth(key):
    req = C.UPGRADE_BY_KEY[key]["requires"]
    return 1 + max(map(depth, req)) if req else 0


def state(key):
    if any(LEVELS.get(r, 0) < 1 for r in C.UPGRADE_BY_KEY[key]["requires"]):
        return "locked"
    return "affordable" if MONEY >= C.upgrade_cost(key, LEVELS.get(key, 0)) else "unaffordable"


def layout(width):
    """Как shop._layout."""
    rows = {}
    for u in C.UPGRADES:
        rows.setdefault(depth(u["key"]), []).append(u["key"])
    most = max(map(len, rows.values()))
    cw = max(150, min(196, int((width - 2 * PAD - (most - 1) * GAP_X) / most)))
    order = {u["key"]: i for i, u in enumerate(C.UPGRADES)}
    y0, pos = PAD + ROOT_H + GAP_Y, {}
    for d in sorted(rows):
        keys = rows[d]
        if d:
            def under(k):
                ps = [pos[r][0] for r in C.UPGRADE_BY_KEY[k]["requires"]]
                return sum(ps) / len(ps), order[k]
            keys.sort(key=under)
        x0 = (width - (len(keys) * cw + (len(keys) - 1) * GAP_X)) / 2
        for i, k in enumerate(keys):
            pos[k] = (int(x0 + i * (cw + GAP_X)), y0 + d * (CARD_H + GAP_Y), cw, CARD_H)
    return pos, rows, y0 + len(rows) * CARD_H + (len(rows) - 1) * GAP_Y + PAD


def curve(x0, y0, x1, y1, through=()):
    """Как shop._branch: плавная ветка сверху вниз."""
    d, ax, ay = f"M{x0:g} {y0:g}", x0, y0
    for gx, top, bottom in through:
        my = (ay + top) / 2
        d += f"C{ax:g} {my:g} {gx:g} {my:g} {gx:g} {top:g}V{bottom:g}"
        ax, ay = gx, bottom
    my = (ay + y1) / 2
    return d + f"C{ax:g} {my:g} {x1:g} {my:g} {x1:g} {y1:g}"


def route(pos, rows, src, dst, port):
    """Как shop._route: длинная ветка идёт по щелям между карточками."""
    sx, sy, sw, sh = pos[src]
    tx, ty, tw, _ = pos[dst]
    x0, y0, x1 = sx + sw / 2 + port, sy + sh, tx + tw / 2
    d0, d1, through = depth(src), depth(dst), []
    for d in range(d0 + 1, d1):
        b = sorted(pos[k] for k in rows[d])
        cands = [b[0][0] - GAP_X / 2] + [(p[0] + p[2] + q[0]) / 2 for p, q in zip(b, b[1:])]
        cands.append(b[-1][0] + b[-1][2] + GAP_X / 2)
        want = x0 + (x1 - x0) * (d - d0) / (d1 - d0)
        gx = min(cands, key=lambda v: abs(v - want))
        through.append((gx, b[0][1], b[0][1] + CARD_H))
    return curve(x0, y0, x1, ty, through)


def branches(pos, rows, width):
    edges = []
    roots = sorted((u["key"] for u in C.UPGRADES if not u["requires"]), key=lambda k: pos[k][0])
    for i, k in enumerate(roots):
        x, y, w, _ = pos[k]
        port = (i - (len(roots) - 1) / 2) * 28
        kind = "bought" if LEVELS.get(k) else "open"
        edges.append((kind, f"office-{k}", curve(width / 2 + port, PAD + ROOT_H, x + w / 2, y)))
    links = [(r, u["key"]) for u in C.UPGRADES for r in u["requires"]]
    for src, dst in links:
        sib = sorted((b for a, b in links if a == src), key=lambda k: pos[k][0])
        port = (sib.index(dst) - (len(sib) - 1) / 2) * min(16, pos[src][2] / (len(sib) + 2))
        kind = "closed" if not LEVELS.get(src) else "bought" if LEVELS.get(dst) else "open"
        edges.append((kind, f"{src}-{dst}", route(pos, rows, src, dst, port)))
    edges.sort(key=lambda e: ("closed", "open", "bought").index(e[0]))
    out = []
    for kind, name, d in edges:
        if kind == "bought":
            body = path(d, EDGE_DONE, 8, opacity=.2) + path(d, EDGE_DONE, 2.6)
        elif kind == "open":
            body = path(d, EDGE_OPEN, 2, opacity=.67)
        else:
            body = path(d, T.BORDER, 2, dash="4 6", opacity=.67)
        out.append(g(f"branch/{name}/{kind}", body))
    dots = [circle(x + w / 2, y, 3.2, EDGE_DONE if LEVELS.get(k) else T.BORDER) for k, (x, y, w, _) in pos.items()]
    return g("branches", *out, g("branch ends", *dots))


TITLE_LINES = {"desk_doc": ["Стол", "«Документы»"], "desk_ai": ["Стол", "«Нейросети»"],
               "motors": ["Быстрые", "моторы"], "cpu": ["Мощные", "процессоры"],
               "contracts": ["Выгодные", "контракты"], "scanner": ["Сканер", "столов"]}


def node(key, x, y, w, h):
    u, st, lvl = C.UPGRADE_BY_KEY[key], state(key), LEVELS.get(key, 0)
    locked, can = st == "locked", st == "affordable"
    out = []
    if not locked:
        out.append(rect(.5, 3.5, w - 1, h - 1, T.SHADOW, T.RADIUS_L, opacity=.2, name="shadow"))
    out.append(rect(.5, .5, w - 1, h - 1, T.SURFACE if locked else T.SURFACE_2, T.RADIUS_L,
                    T.BORDER_SOFT if locked else T.ACCENT if can else T.BORDER, 1.6 if can else 1, name="card"))
    bg, fg = {"locked": (T.SURFACE_2, T.FAINT), "affordable": (T.ACCENT_SOFT, T.ACCENT_HOVER),
              "unaffordable": (T.SURFACE_3, T.TEXT)}[st]
    out.append(g("badge", circle(27, 27, BADGE / 2, bg), icon(ICON[key], 18, 18, 18, fg)))
    lines = TITLE_LINES.get(key, [u["title"]])
    assert " ".join(lines) == u["title"], key
    out.append(g("title", para(53, mid(27 - (len(lines) - 1) * 8, 12), lines, 12,
                               T.FAINT if locked else T.TEXT, 600, 16)))
    if u["max"] > 1:
        n, cnt = u["max"], f"{lvl}/{u['max']}"
        gap = 2 if n > 6 else 3
        seg = (w - 20 - text_w(cnt, 11.5) - 8 - (n - 1) * gap) / n
        bars = [rect(round(10 + i * (seg + gap), 2), 51.5, round(seg, 2), 5,
                     T.GOOD if i < lvl else T.BORDER_SOFT if locked else T.BORDER, 2) for i in range(n)]
        out.append(g("level", *bars, text(w - 10, mid(54, 11.5), cnt, 11.5, T.FAINT if locked else T.MUTED,
                                          anchor="end")))
    else:
        out.append(text(10, mid(54, 11.5), "разовая покупка", 11.5, T.FAINT))
    by, cost = h - 31, money(C.upgrade_cost(key, lvl))
    if locked:
        out.append(g("closed", icon("lock", 10, by + 4, 14, T.FAINT),
                     text(29, mid(by + 11.5, 11.5), "закрыто", 11.5, T.FAINT)))
    else:
        out.append(g("price", rect(9, by, w - 18, 23, T.ACCENT if can else T.SURFACE, 11.5,
                                   None if can else T.BORDER_SOFT),
                     text(w / 2, mid(by + 11.5, 12), f"Купить · {cost}" if can else cost, 12,
                          T.ON_ACCENT if can else T.MUTED, 600, "middle")))
    return g(f"upgrade/{key}/{st}", *out, x=x, y=y)


def shop(x, y):
    w, tw, ty = 720, 718, 109
    pos, rows, th = layout(tw)
    rx = tw / 2 - ROOT_W / 2
    root = g("root/office", rect(0, 2, ROOT_W, ROOT_H, T.SHADOW, 22, opacity=.24, name="shadow"),
             rect(.75, .75, ROOT_W - 1.5, ROOT_H - 1.5, mix(T.SURFACE_2, T.ACCENT, .18), 21.25, T.ACCENT, 1.5),
             circle(22, 22, 16, T.ACCENT), icon("office", 13, 13, 18, T.ON_ACCENT),
             text(48, mid(22, 14), "Ваш офис", 14, T.TEXT, 600), x=rx, y=PAD)
    tree = g("upgrade tree", rect(0, 0, tw, th, T.CANVAS, name="tree background"), branches(pos, rows, tw), root,
             *[node(k, *p) for k, p in pos.items()], x=1, y=ty)
    head = g("heading", text(25, mid(72, 17), "Улучшения", 17, T.TEXT, 600),
             text(695, mid(72, 17), money(MONEY), 17, T.MONEY, 600, "end"),
             text(25, mid(94, 12.5), "Покупка открывает следующие улучшения на ветке.", 12.5, T.MUTED))
    ready = sum(state(u["key"]) == "affordable" for u in C.UPGRADES)
    about = ("Ветки растут от вашего офиса: покупка открывает следующие улучшения. Наведите курсор на карточку, "
             "чтобы прочитать описание; нажмите, чтобы купить.")
    iy = ty + th + 8
    info = g("info card", rect(.5, .5, 693, 99, T.SURFACE_2, T.RADIUS_M, T.BORDER_SOFT),
             text(16, mid(21, 14), "Дерево улучшений", 14, T.TEXT, 600),
             para(16, mid(42, 12.5), wrap(about, 662, 12.5), 12.5, T.MUTED, lh=17),
             text(16, mid(83, 12), f"Куплено {len(LEVELS)} из {len(C.UPGRADES)}   ·   можно купить сейчас: {ready}",
                  12, T.ACCENT), x=13, y=iy)
    h = iy + 100 + 13
    return K.panel("shop", "Магазин", x, y, w, h, g("content", head, tree, info), "M", True), h


# ------------------------------------------------------------------ задания
def quest_card(q, y):
    out, w = [], 410
    lines = wrap(q["hint"], w - 32, 12)
    h = 106 + (len(lines) - 1) * 16
    out.append(rect(.5, .5, w - 1, h - 1, T.SURFACE_2, T.RADIUS_M, T.BORDER_SOFT, name="card"))
    out.append(f'<path id="accent" d="M3.5 {h - 3.84:g}A12 12 0 0 1 .5 {h - 12.5:g}V12.5A12 12 0 0 1 3.5 3.84Z" '
               f'fill="{T.ACCENT}"/>')
    out.append(text(16, mid(22, 14), q["title"], 14, T.TEXT, 600))
    out.append(text(w - 16, mid(22, 14), "+" + money(q["reward"]), 14, T.MONEY, 600, "end"))
    out.append(text(16, mid(43.5, 13), Q.describe(q), 13))
    out.append(g("hint", *[rich(16, mid(63 + i * 16, 12), s, 12, T.MUTED) for i, s in enumerate(lines)]))
    out.append(K.progress(16, h - 23, 246, 0, track=T.SURFACE))
    out.append(text(w - 16, mid(h - 20, 12), f"0 / {q['target']}", 12, T.MUTED, anchor="end"))
    return g(f"quest/{q['id']}", *out, x=25, y=y), h


def quests(x, y):
    body = [g("heading", text(25, mid(76, 17), "Задания", 17, T.TEXT, 600),
              text(435, mid(76, 13), f"выполнено 0 из {len(Q.QUESTS)}", 13, T.MUTED, anchor="end"),
              para(25, mid(98.5, 12.5), wrap("Выполните цель, и награда сразу придёт на счёт. "
                                             "На место выполненного задания встанет следующее.", 410, 12.5),
                   12.5, T.MUTED, lh=17))]
    cy = 135
    for q in Q.QUESTS[:Q.ACTIVE_COUNT]:
        s, h = quest_card(q, cy)
        body.append(s)
        cy += h + 8
    body.append(g("recent", text(25, mid(cy + 26, 14), "Недавно выполнено", 14, T.TEXT, 600),
                  text(25, mid(cy + 52, 12.5), "Пока ничего: первое задание уже ждёт.", 12.5, T.MUTED)))
    return K.panel("quests", "Задания", x, y, 460, 700, g("content", *body), "Q", True)


# ------------------------------------------------------------------ карьера
def career(x, y):
    body = [g("heading", text(25, mid(76, 17), "Путь к вершине", 17, T.TEXT, 600),
              para(25, mid(98.5, 12.5), wrap("Каждый новый ранг даёт +10% к доходу навсегда и новый вид офиса.",
                                             410, 12.5), 12.5, T.MUTED, lh=17))]
    rows = [rect(.5, .5, 409, 224, T.SURFACE_2, T.RADIUS_M, T.BORDER_SOFT, name="card")]
    for i, (need, name) in enumerate(C.RANKS):
        cur = i == RANK
        rows.append(g(f"rank/{name}" + ("/current" if cur else ""),
                      rect(0, 0, 402, 31, T.ACCENT_SOFT, T.RADIUS_S) if cur else "",
                      icon("ring" if cur else "circle", 12, 7.5, 16, T.ACCENT if cur else T.FAINT),
                      text(36, mid(15.5, 13), name, 13, T.ACCENT if cur else T.TEXT, 600),
                      text(390, mid(15.5, 12.5), money(need), 12.5, T.TEXT if cur else T.MUTED, anchor="end"),
                      x=4, y=4 + i * 31))
    body.append(g("ranks", *rows, x=25, y=135))
    # значения начала игры с одним уровнем моторов, как в игре при тех же условиях
    stats = [("Всего заработано", money(0)), ("Задач сдано", "0  (быстро 0%)"), ("Ботов", str(LEVELS["hire"])),
             ("Столов", f"1 из {len(C.DESK_SLOTS)}"), ("Множитель дохода", "×1.00"), ("Скорость ходьбы", "×1.20"),
             ("Скорость работы", "×1.00"),
             ("Задача каждые", f"{C.BASE_SPAWN_INTERVAL / C.TICKS_PER_SEC:.1f} с")]
    body.append(text(25, mid(396, 17), "Статистика", 17, T.TEXT, 600))
    body.append(g("stats", *[g(f"stat/{n}", text(25, mid(423.5 + i * 23, 12.5), n, 12.5, T.MUTED),
                               text(435, mid(423.5 + i * 23, 13), v, 13, T.TEXT, 600, "end"))
                             for i, (n, v) in enumerate(stats)]))
    body.append(rect(25, 608, 410, 1, T.BORDER_SOFT, name="divider"))
    body.append(btn(25, 621, "Сбросить прогресс", "danger", 172, "reset"))
    return K.panel("career", "Карьера", x, y, 460, 812, g("content", *body), "K", True)


# ------------------------------------------------------------------ справка
def code_line(x, y, size):
    """Пример из раздела «Как это работает», раскрашенный как в редакторе."""
    src = next(c for k, c in D.SECTIONS[0]["body"] if k == "code")
    parts = [("bot", "api"), (".", "fg"), ("say", "api"), ("(", "fg"), ('"Я бот номер "', "string"), (" + ", "fg"),
             ("str", "builtin"), ("(", "fg"), ("bot", "api"), (".", "fg"), ("id", "api"), ("))", "fg")]
    assert "".join(p for p, _ in parts) == src.strip()
    # одна строка с раскраской: tspan сохраняет цвета в Figma и не зависит от ширины знака
    first = text(x, y, "", size, T.EDITOR["fg"], mono=True)
    spans = "".join(f'<tspan fill="{T.EDITOR[c]}">{K.escape(s)}</tspan>' for s, c in parts)
    return first.replace("</text>", spans + "</text>")


def help_window(x, y):
    w = 860
    side = [rect(1, 49, 249, 657, mix(T.SURFACE, T.CANVAS, .3), name="sidebar background"),
            rect(250, 49, 1, 657, T.BORDER_SOFT, name="sidebar border")]
    ry = 57
    for i, s in enumerate(D.SECTIONS):
        u = s["unlock"]
        locked = bool(u) and not (isinstance(u, str) and LEVELS.get(u))
        out, h = [], 31
        if i == 0:
            out.append(rect(0, 0, 232, 31, T.ACCENT_SOFT, T.RADIUS_S))
        if locked:
            lines = wrap(D.unlock_hint(u), 208, 12)
            h = 33 + 16 * len(lines)
            out += [icon("lock", 12, 8.5, 14, T.FAINT), text(32, mid(15.5, 12.5), s["title"], 12.5, T.MUTED),
                    para(12, mid(34, 12), lines, 12, T.MUTED, lh=16)]
        else:
            out.append(text(12, mid(15.5, 12.5), s["title"], 12.5, T.ACCENT if i == 0 else T.TEXT, 600))
        st = "locked" if locked else "selected" if i == 0 else "open"
        side.append(g(f"section/{s['id']}/{st}", *out, x=9, y=ry))
        ry += h + 2
    assert ry < 706

    sec, tx, tw = D.SECTIONS[0], 275, 560
    art = [text(tx, mid(87, 20), sec["title"], 20, T.TEXT, 600), text(tx, mid(110.5, 13), sec["summary"], 13, T.MUTED)]
    cy = 139
    for n, (kind, content) in enumerate(sec["body"], 1):
        if kind == "p":
            lines = wrap(content, tw, 13)
            art.append(g(f"paragraph {n}", para(tx, mid(cy, 13), lines, 13, lh=21)))
            cy += len(lines) * 21 + 8
        elif kind == "list":
            items = []
            for it in content:
                items.append(circle(308, cy, 2.6, T.TEXT))
                for s in wrap(it, tx + tw - 317, 13):
                    items.append(rich(317, mid(cy, 13), s, 13, T.TEXT))
                    cy += 18
                cy += 4
            art.append(g("list", *items))
            cy += 5
        else:
            top = cy - 10
            art.append(g("code example", rect(tx, top, tw, 35, T.EDITOR["bg"]), code_line(tx + 10, mid(top + 17.5, 12.5), 12.5)))
            cy += 44
    return K.panel("help", "Справка", x, y, w, 720, g("content", g("sections", *side), g("article", *art)), "H", True)


# ------------------------------------------------------------------ подсказка и вопрос
def hint(x, y):
    _, title, paras = D.HINTS[0]
    out, cy = [text(25, mid(72, 17), title, 17, T.TEXT, 600)], 99.5
    for n, s in enumerate(paras, 1):
        lines = wrap(s, 390, 13)
        out.append(g(f"paragraph {n}", para(25, mid(cy, 13), lines, 13, lh=18)))
        cy += len(lines) * 18 + 8
    return K.panel("hint", "Подсказка", x, y, 440, 250, g("content", *out), None, True)


def confirm(x, y):
    """app.ConfirmDialog с текстом из reset_progress."""
    w, h = 388, 156
    s = "Начать игру заново? Деньги, улучшения и ранг пропадут. Ваш код останется."
    ok_w, no_w = [round(text_w(t, 13, 600) + 26) for t in ("Сбросить", "Отмена")]
    return g("dialog/reset progress", rect(.5, .5, w - 1, h - 1, T.SURFACE, T.RADIUS_L, T.BORDER, name="surface", filt="shadow"),
             text(24, mid(35, 16.5), "Сброс прогресса", 16.5, T.TEXT, 600),
             para(24, mid(62.5, 13), wrap(s, 340, 13), 13, T.MUTED, lh=17),
             btn(w - 24 - ok_w - 8 - no_w, 108, "Отмена", "secondary", no_w),
             btn(w - 24 - ok_w, 108, "Сбросить", "danger", ok_w, focus=True), x=x, y=y)


# ------------------------------------------------------------------ доска
M, CAP = 64, 32         # поля доски и место под подпись окна


def caption(x, y, s):
    return g(f"caption/{s}", text(x, y + 14, s, 16, T.MUTED, 600))


top = M + CAP
x2 = M + 720 + M                    # колонка справки, под ней подсказка и вопрос
x3 = x2 + 440 + M + 388 + M         # задания
x4 = x3 + 460 + M                   # карьера
low = top + 720 + M                 # второй ряд
shop_svg, shop_h = shop(M, top)
W, H = x4 + 460 + M, max(top + shop_h, low + CAP + 250) + M
K.save("05-windows", W, H,
       caption(M, M, "Магазин"), shop_svg,
       caption(x2, M, "Справка"), help_window(x2, top),
       caption(x2, low, "Подсказка"), hint(x2, low + CAP),
       caption(x2 + 440 + M, low, "Подтверждение сброса"), confirm(x2 + 440 + M, low + CAP),
       caption(x3, M, "Задания"), quests(x3, top),
       caption(x4, M, "Карьера"), career(x4, top), bg=T.CANVAS)
