"""Дерево улучшений: карточки улучшений, связанные стрелками «что открывает что».

Данные берутся из config.UPGRADES (поле requires) и из engine.World (уровни, деньги,
режим бесконечных денег). Модуль только рисует: покупку делает тот, кто передал on_buy.

Как встроить в окно магазина (ui.py):

    from . import techtree

    self.tree = techtree.TechTree(panel.body, self.world, on_buy=self.buy)
    self.tree.pack(fill="both", expand=True)
    ...
    # при каждом обновлении интерфейса (дёшево: перерисовка только при изменениях)
    self.tree.refresh()

TechTree сам прокручивается колесом мыши и перетаскиванием, если дерево не
помещается, и гасит событие колеса ("break"), поэтому scroll_canvas окну задавать не нужно.
Внизу виджета есть полоса описания: она показывает улучшение под курсором.

Вспомогательные функции без Tk (их можно звать откуда угодно):
    requirements_met(world, key)  -> bool: улучшение открыто (или уже куплено)
    missing(world, key)           -> list[str]: названия некупленных предшественников
    node_state(world, key)        -> dict: state, level, max, cost, missing (см. ниже)
    depth(key)                    -> int: глубина в дереве (0 у корней)
    children(key)                 -> list[str]: что открывает это улучшение

Состояния (node_state()["state"]):
    locked        предшественники не куплены
    noroom        стол: в офисе нет свободного места
    unaffordable  открыто, но не хватает денег
    affordable    можно купить сейчас
    maxed         куплен максимальный уровень
"""

import tkinter as tk

from PIL import Image, ImageDraw, ImageTk

from . import config as C
from . import theme as T

# --------------------------------------------------------------------- данные


def _levels(world):
    return getattr(world, "levels", {})


def missing_keys(world, key):
    """Ключи некупленных предшественников. Купленное улучшение открыто всегда."""
    lv = _levels(world)
    if lv.get(key, 0) > 0:
        return []
    return [r for r in C.UPGRADE_BY_KEY[key].get("requires", ()) if lv.get(r, 0) < 1]


def requirements_met(world, key):
    return not missing_keys(world, key)


def missing(world, key):
    """Названия улучшений, которые нужно купить, чтобы открыть key."""
    return [C.UPGRADE_BY_KEY[k]["title"] for k in missing_keys(world, key)]


_DEPTH = {}


def depth(key):
    if key not in _DEPTH:
        req = C.UPGRADE_BY_KEY[key].get("requires", ())
        _DEPTH[key] = 1 + max(depth(r) for r in req) if req else 0
    return _DEPTH[key]


def children(key):
    return [u["key"] for u in C.UPGRADES if key in u.get("requires", ())]


def money_str(v):
    return f"${v:,.0f}".replace(",", " ")


def node_state(world, key):
    """Состояние карточки так же, как его считает магазин в ui._refresh_shop."""
    u = C.UPGRADE_BY_KEY[key]
    lvl = _levels(world).get(key, 0)
    out = {"key": key, "level": lvl, "max": u["max"], "cost": None, "missing": missing(world, key)}
    if lvl >= u["max"]:
        out["state"] = "maxed"
        return out
    out["cost"] = C.upgrade_cost(key, lvl)
    if out["missing"]:
        out["state"] = "locked"
    elif key.startswith("desk_") and len(getattr(world, "desks", ())) >= len(C.DESK_SLOTS):
        out["state"] = "noroom"
    elif getattr(world, "infinite_money", False) or world.money >= out["cost"]:
        out["state"] = "affordable"
    else:
        out["state"] = "unaffordable"
    return out


# ---------------------------------------------------------------- рисование

SS = 3              # сглаживание: рисуем в SS раз крупнее и уменьшаем
PAD_X = T.SP4       # поля вокруг дерева
PAD_Y = T.SP4
GAP_X = T.SP3       # между карточками в ряду
GAP_Y = 40          # между рядами: здесь идут стрелки
CARD_H = 88
CARD_MIN_W = 118
CARD_MAX_W = 168
INFO_H = 104

TITLE_FONT = (T.FAMILY_SEMI, 9)
SMALL_FONT = (T.FAMILY, 8)
PILL_FONT = (T.FAMILY_SEMI, 9)


def _rgb(c, a=255):
    c = c.lstrip("#")
    return (int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16), a)


def _mix(a, b, t):
    ca, cb = _rgb(a), _rgb(b)
    return "#%02x%02x%02x" % tuple(int(round(ca[i] + (cb[i] - ca[i]) * t)) for i in range(3))


# Стиль карточки по состоянию: фон, рамка, толщина рамки, цвет заголовка, тень
STYLE = {
    "locked":       dict(fill=T.SURFACE_ALT, border=T.BORDER, bw=1, title=T.FAINT, shadow=False),
    "noroom":       dict(fill=T.SURFACE, border=T.BORDER, bw=1, title=T.TEXT, shadow=True),
    "unaffordable": dict(fill=T.SURFACE, border=T.BORDER, bw=1, title=T.TEXT, shadow=True),
    "affordable":   dict(fill=T.SURFACE, border=T.ACCENT, bw=1.5, title=T.TEXT, shadow=True),
    "maxed":        dict(fill=T.GOOD_SOFT, border=_mix(T.GOOD, "#ffffff", 0.55), bw=1, title=T.TEXT,
                         shadow=False),
}
DOT_ON = T.GOOD
DOT_OFF = T.BORDER_STRONG
EDGE_OFF = T.BORDER_STRONG
EDGE_OPEN = _mix(T.ACCENT, "#ffffff", 0.25)
EDGE_DONE = _mix(T.GOOD, "#ffffff", 0.35)


def _lock(d, x, y, s, color):
    """Замок: дужка и корпус. (x, y) — левый верх, s — масштаб (1 = 9x11 px)."""
    w = 2 * s
    d.arc([x + 2 * s, y, x + 7 * s, y + 9 * s], 180, 360, fill=color, width=int(1.4 * s))
    d.line([x + 2 * s, y + 4 * s, x + 2 * s, y + 5 * s], fill=color, width=int(1.4 * s))
    d.line([x + 7 * s, y + 4 * s, x + 7 * s, y + 5 * s], fill=color, width=int(1.4 * s))
    d.rounded_rectangle([x, y + 5 * s, x + 9 * s, y + 11 * s], radius=w // 2, fill=color)


def _check(d, x, y, s, color):
    """Галочка 10x8 px."""
    d.line([(x, y + 4 * s), (x + 3.5 * s, y + 7.5 * s), (x + 10 * s, y + s)], fill=color,
           width=int(1.8 * s), joint="curve")


class TechTree(tk.Frame):
    """Дерево улучшений на tk.Canvas. on_buy(key) зовётся при клике по доступной карточке."""

    def __init__(self, master, world, on_buy, bg=T.SURFACE, info=True, **opts):
        super().__init__(master, bg=bg, **opts)
        self.world = world
        self.on_buy = on_buy
        self.bg = bg
        self.canvas = tk.Canvas(self, bg=bg, highlightthickness=0, borderwidth=0,
                                xscrollincrement=24, yscrollincrement=24)
        self.info = None
        if info:
            self.info = tk.Canvas(self, bg=T.SURFACE_ALT, highlightthickness=0, borderwidth=0,
                                  height=INFO_H)
            self.info.pack(side="bottom", fill="x")
            tk.Frame(self, bg=T.BORDER, height=1).pack(side="bottom", fill="x")   # над описанием
        self.canvas.pack(side="top", fill="both", expand=True)

        self.pos = {}            # key -> (x, y, w, h)
        self.content = (0, 0)
        self.hover = None
        self.states = {}
        self._sig = None
        self._width = 0
        self._imgs = {}          # кэш PhotoImage карточек
        self._edge_img = None
        self._drag = None
        self._info_key = -1

        c = self.canvas
        c.bind("<Configure>", self._on_configure)
        c.bind("<Motion>", self._on_motion)
        c.bind("<Leave>", lambda e: self._set_hover(None))
        c.bind("<ButtonPress-1>", self._on_press)
        c.bind("<B1-Motion>", self._on_drag)
        c.bind("<ButtonRelease-1>", self._on_release)
        c.bind("<MouseWheel>", self._on_wheel)
        c.bind("<Shift-MouseWheel>", lambda e: self._on_wheel(e, horizontal=True))
        c.bind("<Button-4>", lambda e: self._scroll(-1))
        c.bind("<Button-5>", lambda e: self._scroll(1))
        if self.info is not None:
            self.info.bind("<Configure>", lambda e: self._draw_info(force=True))

    # ----------------------------------------------------------------- API
    def refresh(self):
        """Пересчитать состояния и перерисовать, если что-то поменялось."""
        lock = getattr(self.world, "lock", None)
        if lock is not None:
            with lock:
                states = {u["key"]: node_state(self.world, u["key"]) for u in C.UPGRADES}
                money = self.world.money
        else:
            states = {u["key"]: node_state(self.world, u["key"]) for u in C.UPGRADES}
            money = self.world.money
        self.states = states
        self._money = money
        sig = (self._width, getattr(self.world, "infinite_money", False),
               tuple((s["state"], s["level"], s["cost"]) for s in states.values()))
        if sig != self._sig:
            self._sig = sig
            self._redraw()
        self._draw_info()

    def set_world(self, world):
        self.world = world
        self._sig = None
        self.refresh()

    # -------------------------------------------------------------- раскладка
    def _layout(self, width):
        rows = {}
        for u in C.UPGRADES:
            rows.setdefault(depth(u["key"]), []).append(u["key"])
        most = max(len(r) for r in rows.values())
        avail = width - 2 * PAD_X
        cw = int((avail - (most - 1) * GAP_X) / most)
        cw = max(CARD_MIN_W, min(CARD_MAX_W, cw))
        row_w = most * cw + (most - 1) * GAP_X
        total_w = max(width, row_w + 2 * PAD_X)
        order = {u["key"]: i for i, u in enumerate(C.UPGRADES)}
        pos = {}
        for d in sorted(rows):
            keys = rows[d]
            if d > 0:       # барицентр предков: меньше пересечений стрелок
                def bary(k):
                    ps = [pos[r][0] for r in C.UPGRADE_BY_KEY[k]["requires"]]
                    return (sum(ps) / len(ps), order[k])
                keys.sort(key=bary)
            n = len(keys)
            w = n * cw + (n - 1) * GAP_X
            x0 = (total_w - w) / 2
            y = PAD_Y + d * (CARD_H + GAP_Y)
            for i, k in enumerate(keys):
                pos[k] = (int(x0 + i * (cw + GAP_X)), y, cw, CARD_H)
        # pos хранит левый край; барицентр выше считали по левым краям — для одинаковой
        # ширины карточек это то же самое, что по центрам
        self.rows = {d: rows[d] for d in rows}
        self.pos = pos
        self.content = (total_w, PAD_Y * 2 + len(rows) * CARD_H + (len(rows) - 1) * GAP_Y)

    # ------------------------------------------------------------- отрисовка
    def _redraw(self):
        c = self.canvas
        if self._width <= 1:
            return
        self._layout(self._width)
        c.delete("all")
        self._draw_edges()
        for key in self.pos:
            self._draw_node(key)
        w, h = self.content
        c.configure(scrollregion=(0, 0, w, h))

    def _edge_path(self, src, dst, port_dx):
        """Точки кривой от низа src к верху dst; длинные стрелки обходят карточки по щелям."""
        sx, sy, sw, sh = self.pos[src]
        tx, ty, tw, _ = self.pos[dst]
        x0, y0 = sx + sw / 2 + port_dx, sy + sh
        x1, y1 = tx + tw / 2, ty
        d0, d1 = depth(src), depth(dst)
        pts = [(x0, y0)]
        for d in range(d0 + 1, d1):        # промежуточные ряды
            keys = self.rows[d]
            boxes = sorted(self.pos[k] for k in keys)
            cands = [boxes[0][0] - GAP_X / 2 - 2]
            for a, b in zip(boxes, boxes[1:]):
                cands.append((a[0] + a[2] + b[0]) / 2)
            cands.append(boxes[-1][0] + boxes[-1][2] + GAP_X / 2 + 2)
            t = (d - d0) / (d1 - d0)
            want = x0 + (x1 - x0) * t
            gx = min(cands, key=lambda v: abs(v - want))
            ry = boxes[0][1]
            pts += [(gx, ry), (gx, ry + CARD_H)]
        pts.append((x1, y1))
        out = []
        for i in range(0, len(pts) - 1):
            (ax, ay), (bx, by) = pts[i], pts[i + 1]
            if i % 2 == 1:                  # вертикальный проход сквозь ряд
                out += [(ax, ay), (bx, by)]
                continue
            my = (ay + by) / 2
            out += _bezier((ax, ay), (ax, my), (bx, my), (bx, by))
        return out

    def _draw_edges(self):
        w, h = self.content
        img = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        lv = _levels(self.world)
        edges = []
        for u in C.UPGRADES:
            for r in u.get("requires", ()):
                edges.append((r, u["key"]))
        # стрелки из одного предка слегка разводим по низу карточки
        outs = {}
        for src, dst in edges:
            outs.setdefault(src, []).append(dst)
        for src in outs:
            outs[src].sort(key=lambda k: self.pos[k][0])
        # сначала бледные, потом цветные, чтобы цветные были сверху
        def rank(e):
            return 1 if lv.get(e[0], 0) > 0 else 0
        for src, dst in sorted(edges, key=rank):
            sib = outs[src]
            n = len(sib)
            port = (sib.index(dst) - (n - 1) / 2) * min(14, self.pos[src][2] / (n + 2))
            if lv.get(src, 0) < 1:
                color = EDGE_OFF
            elif lv.get(dst, 0) > 0:
                color = EDGE_DONE
            else:
                color = EDGE_OPEN
            pts = [(x * SS, y * SS) for x, y in self._edge_path(src, dst, port)]
            d.line(pts, fill=_rgb(color), width=int(1.6 * SS), joint="curve")
            # точки-«разъёмы» на концах
            for (px, py) in (pts[0], pts[-1]):
                r = 2.6 * SS
                d.ellipse([px - r, py - r, px + r, py + r], fill=_rgb(color))
        img = img.resize((w, h), Image.LANCZOS)
        self._edge_img = ImageTk.PhotoImage(img, master=self.canvas)
        self.canvas.create_image(0, 0, image=self._edge_img, anchor="nw", tags=("edges",))

    def _card_image(self, w, h, state, level, maxl, hover):
        key = (w, h, state, level, maxl, hover)
        if key in self._imgs:
            return self._imgs[key]
        st = STYLE[state]
        pad = 3                                    # место под тень
        W, H = (w + 2 * pad) * SS, (h + 2 * pad) * SS
        img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        r = T.RADIUS_M * SS
        box = [pad * SS, pad * SS, (pad + w) * SS - 1, (pad + h) * SS - 1]
        if st["shadow"] or hover:
            sh = [box[0], box[1] + 2 * SS, box[2], box[3] + 2 * SS]
            d.rounded_rectangle(sh, radius=r, fill=_rgb(T.SHADOW, 150 if hover else 110))
        border = st["border"]
        if hover and state not in ("affordable",):
            border = T.BORDER_STRONG if state != "maxed" else _mix(T.GOOD, "#ffffff", 0.3)
        bw = st["bw"] + (0.5 if hover else 0)
        d.rounded_rectangle(box, radius=r, fill=_rgb(border))
        inset = int(round(bw * SS))
        inner = [box[0] + inset, box[1] + inset, box[2] - inset, box[3] - inset]
        fill = st["fill"]
        if hover and state == "affordable":
            fill = _mix(T.ACCENT_SOFT, "#ffffff", 0.4)
        d.rounded_rectangle(inner, radius=r - inset, fill=_rgb(fill))

        x = (pad + 10) * SS
        # точки прогресса (для многоуровневых улучшений)
        if maxl > 1:
            dot, step = 6 * SS, 9 * SS
            if maxl > 8:
                dot, step = 5 * SS, 7 * SS
            y = (pad + 44) * SS
            for i in range(maxl):
                on = i < level
                col = DOT_ON if on else (T.BORDER if state == "locked" else DOT_OFF)
                if on:
                    d.ellipse([x + i * step, y, x + i * step + dot, y + dot], fill=_rgb(col))
                else:
                    d.ellipse([x + i * step, y, x + i * step + dot, y + dot], outline=_rgb(col),
                              width=max(1, int(1.2 * SS)))
        # нижняя строка: кнопка-цена или подпись с глифом
        by0, by1 = (pad + h - 30) * SS, (pad + h - 9) * SS
        bx0, bx1 = (pad + 9) * SS, (pad + w - 9) * SS
        if state == "affordable":
            col = T.ACCENT_HOVER if hover else T.ACCENT
            d.rounded_rectangle([bx0, by0, bx1, by1], radius=T.RADIUS_S * SS, fill=_rgb(col))
        elif state in ("unaffordable", "noroom"):
            d.rounded_rectangle([bx0, by0, bx1, by1], radius=T.RADIUS_S * SS, fill=_rgb(T.SURFACE_ALT),
                                outline=_rgb(T.BORDER), width=SS)
        elif state == "locked":
            _lock(d, x, (pad + h - 25) * SS, SS, _rgb(T.FAINT))
        elif state == "maxed":
            _check(d, x, (pad + h - 23) * SS, SS, _rgb(T.GOOD))
        img = img.resize((w + 2 * pad, h + 2 * pad), Image.LANCZOS)
        photo = ImageTk.PhotoImage(img, master=self.canvas)
        self._imgs[key] = photo
        return photo

    def _draw_node(self, key):
        c = self.canvas
        c.delete("n:" + key)
        s = self.states.get(key) or node_state(self.world, key)
        st = STYLE[s["state"]]
        x, y, w, h = self.pos[key]
        hover = self.hover == key
        tag = ("node", "n:" + key)
        img = self._card_image(w, h, s["state"], s["level"], s["max"], hover)
        c.create_image(x - 3, y - 3, image=img, anchor="nw", tags=tag)
        u = C.UPGRADE_BY_KEY[key]
        c.create_text(x + 10, y + 9, text=u["title"], anchor="nw", font=TITLE_FONT, fill=st["title"],
                      width=w - 20, tags=tag)
        if s["max"] > 1:
            n = s["max"]
            step = 7 if n > 8 else 9
            tx = x + 10 + n * step + 4
            col = T.FAINT if s["state"] == "locked" else T.MUTED
            c.create_text(tx, y + 47, text=f"{s['level']}/{n}", anchor="w", font=SMALL_FONT,
                          fill=col, tags=tag)
        elif s["state"] != "maxed":
            c.create_text(x + 10, y + 47, text="разовая покупка", anchor="w", font=SMALL_FONT,
                          fill=T.FAINT, tags=tag)
        cy = y + h - 19.5
        state = s["state"]
        if state == "affordable":
            txt = "Бесплатно" if getattr(self.world, "infinite_money", False) else money_str(s["cost"])
            c.create_text(x + w / 2, cy, text=txt, font=PILL_FONT, fill=T.ON_ACCENT, tags=tag)
        elif state == "unaffordable":
            c.create_text(x + w / 2, cy, text=money_str(s["cost"]), font=PILL_FONT, fill=T.MUTED, tags=tag)
        elif state == "noroom":
            c.create_text(x + w / 2, cy, text="Нет места", font=PILL_FONT, fill=T.FAINT, tags=tag)
        elif state == "locked":
            c.create_text(x + 25, cy, text="закрыто", anchor="w", font=SMALL_FONT, fill=T.FAINT, tags=tag)
        elif state == "maxed":
            txt = "куплено" if s["max"] == 1 else "максимум"
            c.create_text(x + 26, cy, text=txt, anchor="w", font=(T.FAMILY_SEMI, 9), fill=T.GOOD, tags=tag)

    # ------------------------------------------------------------ описание
    def _draw_info(self, force=False):
        ic = self.info
        if ic is None:
            return
        key = self.hover
        s = self.states.get(key) if key else None
        sig = (key, s and (s["state"], s["level"], s["cost"]), getattr(self, "_money", 0) if key else
               tuple((v["state"], v["level"]) for v in self.states.values()), ic.winfo_width())
        if not force and sig == self._info_key:
            return
        self._info_key = sig
        ic.delete("all")
        W = max(200, ic.winfo_width())
        x, wrap = T.SP5, W - 2 * T.SP5
        if key is None:
            owned = sum(1 for v in self.states.values() if v["level"] > 0)
            ready = sum(1 for v in self.states.values() if v["state"] == "affordable")
            ic.create_text(x, 14, text="Дерево улучшений", anchor="nw", font=(T.FAMILY_SEMI, 11), fill=T.TEXT)
            ic.create_text(x, 38, anchor="nw", width=wrap, font=T.FONT_SMALL, fill=T.MUTED,
                           text="Каждое улучшение открывает следующие по стрелкам. Наведите курсор на "
                                "карточку, чтобы прочитать описание; нажмите, чтобы купить.")
            summary = f"Куплено {owned} из {len(C.UPGRADES)}"
            if ready:
                summary += f"   ·   можно купить сейчас: {ready}"
            ic.create_text(x, INFO_H - 16, text=summary, anchor="w", font=T.FONT_SMALL, fill=T.FAINT)
            return
        u = C.UPGRADE_BY_KEY[key]
        t = ic.create_text(x, 14, text=u["title"], anchor="nw", font=(T.FAMILY_SEMI, 11), fill=T.TEXT)
        if s["max"] > 1:
            bx = ic.bbox(t)[2]
            ic.create_text(bx + T.SP2, 16, text=f"ур. {s['level']} из {s['max']}", anchor="nw",
                           font=T.FONT_SMALL, fill=T.MUTED)
        ic.create_text(x, 38, text=u["desc"], anchor="nw", width=wrap, font=T.FONT_SMALL, fill=T.TEXT)
        state = s["state"]
        gx, gy = x, INFO_H - 16
        if state == "locked":
            line, color = "Нужно купить: " + ", ".join(s["missing"]), T.WARN
        elif state == "noroom":
            line, color = "В офисе нет места для новых столов", T.MUTED
        elif state == "maxed":
            line, color = "Куплено полностью", T.GOOD
        elif state == "affordable":
            if getattr(self.world, "infinite_money", False):
                line = "Нажмите на карточку, чтобы получить бесплатно"
            else:
                line = f"Нажмите на карточку, чтобы купить за {money_str(s['cost'])}"
            color = T.ACCENT
        else:
            short = s["cost"] - getattr(self, "_money", 0)
            line, color = f"Цена {money_str(s['cost'])}   ·   не хватает {money_str(short)}", T.MUTED
        ic.create_text(gx, gy, text=line, anchor="w", width=wrap, font=T.FONT_SMALL, fill=color)

    # --------------------------------------------------------------- события
    def _on_configure(self, e):
        if e.width != self._width:
            self._width = e.width
            self._sig = None
            self.refresh()

    def _key_at(self, ex, ey):
        x, y = self.canvas.canvasx(ex), self.canvas.canvasy(ey)
        for k, (nx, ny, w, h) in self.pos.items():
            if nx <= x <= nx + w and ny <= y <= ny + h:
                return k
        return None

    def _set_hover(self, key):
        if key == self.hover:
            return
        old, self.hover = self.hover, key
        for k in (old, key):
            if k is not None and k in self.pos:
                self._draw_node(k)
        s = self.states.get(key) if key else None
        self.canvas.configure(cursor="hand2" if s and s["state"] == "affordable" else "")
        self._draw_info()

    def _on_motion(self, e):
        if self._drag is None:
            self._set_hover(self._key_at(e.x, e.y))

    def _overflow(self):
        w, h = self.content
        return w > self.canvas.winfo_width() + 1, h > self.canvas.winfo_height() + 1

    def _on_press(self, e):
        self._drag = (e.x, e.y, False)
        self.canvas.scan_mark(e.x, e.y)

    def _on_drag(self, e):
        if self._drag is None:
            return
        x0, y0, moved = self._drag
        if not moved and abs(e.x - x0) + abs(e.y - y0) < 5:
            return
        self._drag = (x0, y0, True)
        ox, oy = self._overflow()
        if ox or oy:
            self.canvas.scan_dragto(e.x if ox else x0, e.y if oy else y0, gain=1)

    def _on_release(self, e):
        drag, self._drag = self._drag, None
        if drag is None or drag[2]:
            return
        key = self._key_at(e.x, e.y)
        s = self.states.get(key) if key else None
        if s and s["state"] == "affordable" and self.on_buy:
            self.on_buy(key)
            self.refresh()

    def _scroll(self, units, horizontal=False):
        ox, oy = self._overflow()
        if horizontal and ox:
            self.canvas.xview_scroll(units, "units")
        elif not horizontal and oy:
            self.canvas.yview_scroll(units, "units")

    def _on_wheel(self, e, horizontal=False):
        self._scroll(int(-e.delta / 120) or (-1 if e.delta > 0 else 1), horizontal)
        self._set_hover(self._key_at(e.x, e.y))
        return "break"


def _bezier(p0, p1, p2, p3, n=18):
    pts = []
    for i in range(n + 1):
        t = i / n
        a = (1 - t) ** 3
        b = 3 * (1 - t) ** 2 * t
        c = 3 * (1 - t) * t ** 2
        d = t ** 3
        pts.append((a * p0[0] + b * p1[0] + c * p2[0] + d * p3[0],
                    a * p0[1] + b * p1[1] + c * p2[1] + d * p3[1]))
    return pts
