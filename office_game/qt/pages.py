"""Содержимое окон: «Вывод», «Задания», «Карьера», «Справка» и панель отладки."""

import html

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPen, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import (QGridLayout, QHBoxLayout, QPlainTextEdit, QTextBrowser, QVBoxLayout,
                               QWidget)

from .. import config as C
from .. import docs as D
from .. import i18n
from .. import quests as Q
from .. import trials as R
from ..debugger import where_text
from ..i18n import tr
from . import style as S
from . import theme as T
from .editor import tokens
from .office import bot_color
from .widgets import (Button, Card, Clickable, Divider, IconLabel, Progress, ScrollPage,
                      label, set_tone)

LOG_COLORS = {"info": T.MUTED, "warn": T.WARN, "error": T.BAD, "print": T.TEXT,
              "rank": T.GOLD, "buy": T.ACCENT, "quest": T.ACCENT, "hint": T.ACCENT}


def section_head(lay, title, sub=None, right=None):
    """Заголовок раздела: крупное название, справа значение, ниже пояснение."""
    row = QHBoxLayout()
    row.setSpacing(T.SP2)
    row.addWidget(label(title, size=13, weight=QFont.DemiBold))
    row.addStretch(1)
    lbl_right = None
    if right is not None:
        lbl_right = label("", tone=right, size=10)
        row.addWidget(lbl_right)
    lay.addLayout(row)
    if sub:
        lay.addSpacing(3)
        lay.addWidget(label(sub, tone="muted", size=9.5, wrap=True))
    lay.addSpacing(T.SP3)
    return lbl_right


# ------------------------------------------------------------------ вывод
class Console(QPlainTextEdit):
    """Журнал игры: строки окрашены по виду сообщения. Строка с адресом (третий элемент
    в add) — ссылка: нажатие на неё посылает link_clicked(адрес)."""

    link_clicked = Signal(str)
    KEEP = 500                          # столько последних строк храним

    def __init__(self):
        super().__init__()
        self.setObjectName("console")
        self.setReadOnly(True)
        self.setFont(S.mono(9.5))
        self.setMaximumBlockCount(self.KEEP)
        self.setFrameShape(QPlainTextEdit.NoFrame)
        self.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.document().setDocumentMargin(T.SP3)
        self.fmts = {}
        for k, col in LOG_COLORS.items():
            f = QTextCharFormat()
            f.setForeground(QColor(col))
            if k in ("error", "rank"):
                f.setFontWeight(QFont.DemiBold)
            self.fmts[k] = f
        self.viewport().setMouseTracking(True)
        self._press_link = None

    def add(self, items):
        sb = self.verticalScrollBar()
        at_end = sb.value() >= sb.maximum() - 4
        c = QTextCursor(self.document())
        c.movePosition(QTextCursor.End)
        c.beginEditBlock()
        first = self.document().isEmpty() and len(items) <= self.KEEP
        run, run_fmt = [], None         # соседние строки одного вида вставляем одним куском: так в разы быстрее
        for item in items[-self.KEEP:]:         # что было раньше, всё равно вытеснят эти
            text, kind = item[0], item[1]
            if first and not text:
                continue
            href = item[2] if len(item) > 2 else None
            fmt = self.fmts.get(kind, self.fmts["info"])
            if run and (href or fmt is not run_fmt):
                c.insertText("\n".join(run), run_fmt)
                run = []
            if not first and not run:
                c.insertBlock()
            first = False
            if not href:
                run.append(text)
                run_fmt = fmt
            else:
                body = text.lstrip(" ›")             # отступ и «›» не подчёркиваем
                c.insertText(text[:len(text) - len(body)], fmt)
                text = body
                fmt = QTextCharFormat(fmt)
                fmt.setAnchor(True)
                fmt.setAnchorHref(href)
                fmt.setFontUnderline(True)
                fmt.setUnderlineColor(S.qc(T.ACCENT, 110))
                c.insertText(text, fmt)
        if run:
            c.insertText("\n".join(run), run_fmt)
        c.endEditBlock()
        if at_end:
            sb.setValue(sb.maximum())

    def lines(self):
        return self.toPlainText().split("\n") if not self.document().isEmpty() else []

    def mouseMoveEvent(self, e):
        link = self.anchorAt(e.position().toPoint())
        self.viewport().setCursor(Qt.PointingHandCursor if link else Qt.IBeamCursor)
        super().mouseMoveEvent(e)

    def mousePressEvent(self, e):
        self._press_link = self.anchorAt(e.position().toPoint()) if e.button() == Qt.LeftButton else None
        super().mousePressEvent(e)

    def mouseReleaseEvent(self, e):
        link, self._press_link = self._press_link, None
        super().mouseReleaseEvent(e)
        if link and link == self.anchorAt(e.position().toPoint()) and not self.textCursor().hasSelection():
            self.link_clicked.emit(link)


class HintPage(QWidget):
    """Окно одной подсказки: заголовок и абзацы текста."""

    def __init__(self):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(T.SP5, T.SP3, T.SP5, T.SP4)
        lay.setSpacing(T.SP2)
        self.title = label("", size=13, weight=QFont.DemiBold, wrap=True)
        lay.addWidget(self.title)
        self.text = label("", size=10, wrap=True)
        self.text.setTextFormat(Qt.RichText)
        lay.addWidget(self.text)
        lay.addStretch(1)
        self.hint_id = None

    def show_hint(self, hint):
        hid, title, paras = hint
        self.hint_id = hid
        self.title.setText(title)
        self.text.setText("".join(f"<p style='margin:0 0 8px 0'>{html.escape(t)}</p>" for t in paras))


# ------------------------------------------------------------------ задания
class QuestCard(Card):
    def __init__(self):
        super().__init__(accent=T.ACCENT)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(T.SP4, T.SP3, T.SP4, T.SP3)
        lay.setSpacing(3)
        top = QHBoxLayout()
        self.title = label("", size=10.5, weight=QFont.DemiBold)
        self.reward = label("", tone="money", size=10.5, weight=QFont.DemiBold)
        top.addWidget(self.title)
        top.addStretch(1)
        top.addWidget(self.reward)
        lay.addLayout(top)
        self.goal = label("", size=10)
        lay.addWidget(self.goal)
        self.hint = label("", tone="muted", size=9, wrap=True)
        lay.addWidget(self.hint)
        lay.addSpacing(5)
        prog = QHBoxLayout()
        prog.setSpacing(T.SP3)
        self.bar = Progress(height=6, track=T.SURFACE)
        self.amount = label("", tone="muted", size=9)
        self.amount.setMinimumWidth(120)
        self.amount.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        prog.addWidget(self.bar, 1)
        prog.addWidget(self.amount)
        lay.addLayout(prog)
        self.qid = None


class QuestsPage(ScrollPage):
    def __init__(self):
        super().__init__()
        lay = self.layout_
        self.lbl_count = section_head(lay, tr("Задания"), tr("Выполните цель, и награда сразу придёт на счёт. "
                                                            "На место выполненного задания встанет следующее."),
                                      right="muted")
        self.cards = []
        for _ in range(Q.ACTIVE_COUNT):
            c = QuestCard()
            lay.addWidget(c)
            lay.addSpacing(T.SP2)
            self.cards.append(c)
        self.lbl_final = label(tr("Все задания выполнены"), tone="good", size=13, weight=QFont.DemiBold)
        lay.addWidget(self.lbl_final)
        lay.addSpacing(T.SP4)
        lay.addWidget(label(tr("Недавно выполнено"), size=10.5, weight=QFont.DemiBold))
        lay.addSpacing(T.SP2)
        self.done_rows = []
        for _ in range(3):
            row = QWidget()
            rl = QHBoxLayout(row)
            rl.setContentsMargins(0, 3, 0, 3)
            rl.setSpacing(T.SP2)
            rl.addWidget(IconLabel("check", T.GOOD, 16))
            name = label("", tone="muted")
            rew = label("", tone="muted", size=9)
            rl.addWidget(name)
            rl.addStretch(1)
            rl.addWidget(rew)
            lay.addWidget(row)
            self.done_rows.append((row, name, rew))
        self.lbl_none = label(tr("Пока ничего: первое задание уже ждёт."), tone="muted", size=9.5)
        lay.addWidget(self.lbl_none)
        lay.addStretch(1)
        self._recent = None

    def retranslate(self):
        """Забыть показанное: refresh() напишет карточки заново."""
        self._recent = None
        for card in self.cards:
            card.qid = None

    def refresh(self, world):
        with world.lock:
            qs = world.quests
            active = [(q, qs.value(q)) for q in qs.active()]
            done_ids = list(qs.done)
        self.lbl_count.setText(tr("выполнено {done} из {total}", done=len(done_ids), total=len(Q.QUESTS)))
        for i, card in enumerate(self.cards):
            if i >= len(active):
                card.setVisible(False)
                card.qid = None
                continue
            q, val = active[i]
            card.setVisible(True)
            if card.qid != q["id"]:
                card.qid = q["id"]
                card.title.setText(q["title"])
                card.reward.setText(f"+{S.money_str(q['reward'])}")
                card.goal.setText(Q.describe(q))
                card.hint.setText(q["hint"])
            card.bar.set(val / q["target"] if q["target"] else 1)
            shown = min(val, q["target"])
            if q["kind"] == "income":
                card.amount.setText(f"{S.money_str(shown)} / {S.money_str(q['target'])}")
            else:
                card.amount.setText(f"{shown} / {q['target']}")
        self.lbl_final.setVisible(not active)
        recent = tuple(reversed(done_ids[-3:]))
        if recent != self._recent:
            self._recent = recent
            for i, (row, name, rew) in enumerate(self.done_rows):
                if i < len(recent):
                    q = Q.QUEST_BY_ID[recent[i]]
                    name.setText(q["title"])
                    rew.setText(f"+{S.money_str(q['reward'])}")
                    row.setVisible(True)
                else:
                    row.setVisible(False)
            self.lbl_none.setVisible(not recent)
        return len(done_ids)


# ------------------------------------------------------------------ испытания
MEDAL_COLORS = ("#d08a55", "#c3ccd6", T.GOLD)       # бронза, серебро, золото


class TrialCard(Card):
    def __init__(self, trial, on_start):
        super().__init__(accent=T.ACCENT)
        self.trial = trial
        lay = QVBoxLayout(self)
        lay.setContentsMargins(T.SP4, T.SP3, T.SP4, T.SP3)
        lay.setSpacing(3)
        top = QHBoxLayout()
        self.title = label(trial["title"], size=10.5, weight=QFont.DemiBold)
        self.best = label("", tone="muted", size=9.5)
        top.addWidget(self.title)
        top.addStretch(1)
        top.addWidget(self.best)
        lay.addLayout(top)
        self.goal = label("", size=10, wrap=True)
        self.hint = label("", tone="muted", size=9, wrap=True)
        lay.addWidget(self.goal)
        lay.addWidget(self.hint)
        lay.addSpacing(T.SP2)
        row = QHBoxLayout()
        row.setSpacing(T.SP1)
        self.medals = []
        for _ in R.MEDALS:
            mark, need = IconLabel("circle", T.FAINT, 16), label("", tone="muted", size=9)
            row.addWidget(mark)
            row.addWidget(need)
            row.addSpacing(T.SP2)
            self.medals.append((mark, need))
        row.addStretch(1)
        self.btn = Button(tr("Начать"), "play", "primary", height=30)
        self.btn.clicked.connect(lambda: on_start(trial["id"]))
        row.addWidget(self.btn)
        lay.addLayout(row)

    def refresh(self, best, active):
        t, got = self.trial, R.medal(self.trial, best)
        self.title.setText(t["title"])
        self.goal.setText(t["goal"])
        self.hint.setText(t["hint"])
        self.best.setText(tr("Рекорд: {score}", score=R.show(t, best)) if best else tr("Ещё не пройдено"))
        for i, (mark, need) in enumerate(self.medals):
            mark.set("trophy" if i < got else "circle", MEDAL_COLORS[i])
            n = t["medals"][i]
            need.setText(S.money_str(n) if t["score"] == "earned" else str(n))
            need.setToolTip(R.MEDALS[i])
            mark.setToolTip(R.MEDALS[i])
        self.btn.setText(tr("Выйти") if active else tr("Начать"))
        self.btn.set_icon_name("exit" if active else "play")
        self.btn.set_kind("secondary" if active else "primary")


class TrialsPage(ScrollPage):
    def __init__(self, on_start):
        """on_start(id): начать испытание, а если оно уже идёт, выйти из него."""
        super().__init__()
        lay = self.layout_
        self.lbl_count = section_head(lay, tr("Испытания"), tr(
            "Три минуты в готовом офисе, решает только ваша программа. Открыты все команды, даже ещё не купленные. "
            "Ваша игра на это время замирает."), right="muted")
        self.cards = []
        for t in R.TRIALS:
            card = TrialCard(t, on_start)
            lay.addWidget(card)
            lay.addSpacing(T.SP2)
            self.cards.append(card)
        lay.addWidget(label(tr("Часы идут с нажатия «Запустить». Каждый запуск начинает попытку заново, "
                               "остановка её отменяет."), tone="muted", size=9.5, wrap=True))
        lay.addStretch(1)
        self._shown = None

    def retranslate(self):
        self._shown = None

    def refresh(self, home, active=None):
        """home: мир игрока, там рекорды. active: id идущего испытания."""
        look = (dict(home.trials), active)
        if look == self._shown:
            return
        self._shown = look
        for card in self.cards:
            card.refresh(home.trials.get(card.trial["id"], 0), card.trial["id"] == active)
        got = sum(R.medal(t, home.trials.get(t["id"], 0)) == len(R.MEDALS) for t in R.TRIALS)
        self.lbl_count.setText(tr("золото: {n} из {total}", n=got, total=len(R.TRIALS)))


# ------------------------------------------------------------------ карьера
class CareerPage(ScrollPage):
    def __init__(self, on_reset, on_rename=None):
        super().__init__()
        lay = self.layout_
        head = QHBoxLayout()
        head.setSpacing(T.SP3)
        head.addWidget(IconLabel("office", T.ACCENT, 26))
        self.lbl_company = label("", size=14, weight=QFont.DemiBold)
        head.addWidget(self.lbl_company, 1)
        self.btn_rename = Button(tr("Переименовать"), "pen", "ghost", tip=tr("Придумать название компании"))
        self.btn_rename.clicked.connect(lambda: on_rename and on_rename())
        head.addWidget(self.btn_rename)
        lay.addLayout(head)
        lay.addSpacing(T.SP4)
        section_head(lay, tr("Путь к вершине"), tr("Каждый новый ранг даёт +10% к доходу навсегда и новый вид офиса."))
        box = Card(fill=T.SURFACE_2, border=T.BORDER_SOFT)
        bl = QVBoxLayout(box)
        bl.setContentsMargins(4, 4, 4, 4)
        bl.setSpacing(0)
        self.rank_rows = []
        for need, name in C.RANKS:
            row = Card(fill=T.SURFACE_2, border=None, radius=T.RADIUS_S)
            rl = QHBoxLayout(row)
            rl.setContentsMargins(T.SP3, 7, T.SP3, 7)
            rl.setSpacing(T.SP2)
            mark = IconLabel("circle", T.FAINT, 16)
            lbl = label(name, size=10, weight=QFont.DemiBold)
            price = label(S.money_str(need), tone="muted", size=9.5)
            rl.addWidget(mark)
            rl.addWidget(lbl)
            rl.addStretch(1)
            rl.addWidget(price)
            bl.addWidget(row)
            self.rank_rows.append((row, mark, lbl, price))
        lay.addWidget(box)
        lay.addSpacing(T.SP5)
        lay.addWidget(label(tr("Статистика"), size=13, weight=QFont.DemiBold))
        lay.addSpacing(T.SP2)
        grid = QGridLayout()
        grid.setHorizontalSpacing(T.SP4)
        grid.setVerticalSpacing(6)
        names = [tr("Всего заработано"), tr("Задач сдано"), tr("Ботов"), tr("Столов"), tr("Множитель дохода"),
                 tr("Скорость ходьбы"), tr("Скорость работы"), tr("Задача каждые")]
        self.stat_labels = []
        for i, n in enumerate(names):
            grid.addWidget(label(n, tone="muted"), i, 0)
            v = label("", size=10, weight=QFont.DemiBold)
            v.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            grid.addWidget(v, i, 1)
            self.stat_labels.append(v)
        grid.setColumnStretch(1, 1)
        lay.addLayout(grid)
        lay.addSpacing(T.SP4)
        lay.addWidget(Divider())
        lay.addSpacing(T.SP3)
        self.btn_reset = Button(tr("Сбросить прогресс"), "reset", "danger", height=32)
        self.btn_reset.clicked.connect(on_reset)
        row = QHBoxLayout()
        row.addWidget(self.btn_reset)
        row.addStretch(1)
        lay.addLayout(row)
        lay.addStretch(1)
        self._shown = None                  # язык и числа, которые сейчас на экране

    def refresh(self, w):
        self.lbl_company.setText(w.company_name)
        look = (i18n.language(), w.rank_index, w.total_earned, w.delivered, w.fast_delivered, len(w.bots), len(w.desks),
                w.income_mult, w.move_mult, w.work_mult, w.spawn_interval)
        if look == self._shown:
            return
        self._shown = look
        last = len(C.RANKS) - 1
        for i, (row, mark, lbl, price) in enumerate(self.rank_rows):
            current = i == w.rank_index
            if i < w.rank_index or (current and i == last):
                mark.set("check", T.GOOD)
            elif current:
                mark.set("ring", T.ACCENT)
            else:
                mark.set("circle", T.FAINT)
            row.set_colors(fill=T.ACCENT_SOFT if current else T.SURFACE_2)
            lbl.setText(C.RANKS[i][1])              # язык могли сменить
            price.setText(S.money_str(C.RANKS[i][0]))
            set_tone(lbl, "accent" if current else None)
            set_tone(price, None if current else "muted")
        fast_pct = (w.fast_delivered / w.delivered * 100) if w.delivered else 0
        values = [S.money_str(w.total_earned), tr("{n}  (быстро {pct:.0f}%)", n=w.delivered, pct=fast_pct),
                  f"{len(w.bots)}", tr("{n} из {max}", n=len(w.desks), max=len(C.DESK_SLOTS)), f"×{w.income_mult:.2f}",
                  f"×{w.move_mult:.2f}", f"×{w.work_mult:.2f}", tr("{n:.1f} с", n=w.spawn_interval / C.TICKS_PER_SEC)]
        for lbl, v in zip(self.stat_labels, values):
            if lbl.text() != v:
                lbl.setText(v)


# ------------------------------------------------------------------ справка
class HelpRow(Clickable):
    def __init__(self, sec):
        super().__init__()
        self.sid = sec["id"]
        self.selected = False
        lay = QVBoxLayout(self)
        lay.setContentsMargins(T.SP3, 7, T.SP3, 7)
        lay.setSpacing(2)
        top = QHBoxLayout()
        top.setSpacing(6)
        self.lock = IconLabel("lock", T.FAINT, 14)
        self.title = label(sec["title"], size=10, weight=QFont.DemiBold)
        self.badge = label(tr("новое"), size=8, weight=QFont.DemiBold)
        self.badge.setStyleSheet(f"background: {T.ACCENT}; color: {T.ON_ACCENT}; border-radius: 8px;"
                                 f"padding: 1px 7px;")
        top.addWidget(self.lock)
        top.addWidget(self.title, 1)
        top.addWidget(self.badge)
        lay.addLayout(top)
        self.hint = label("", tone="muted", size=9, wrap=True)
        lay.addWidget(self.hint)

    def set_state(self, locked, new, selected, hint):
        self.selected = selected
        self.lock.setVisible(locked)
        self.badge.setVisible(new)
        self.hint.setVisible(locked)
        self.hint.setText(hint)
        set_tone(self.title, "muted" if locked else ("accent" if selected else None))
        self.title.setFont(S.font(10) if locked else S.semi(10))
        self.update()

    def paintEvent(self, _e):
        if not (self.selected or self._hover):
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(S.qc(T.ACCENT_SOFT if self.selected else T.SURFACE_3))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), T.RADIUS_S, T.RADIUS_S)


class HelpSide(QWidget):
    """Левая колонка справки на чуть более тёмном фоне."""

    def paintEvent(self, _e):
        p = QPainter(self)
        r = QRectF(self.rect())
        p.fillRect(r, S.qc(S.mix(T.SURFACE, T.CANVAS, 0.3)))
        p.fillRect(QRectF(r.right(), r.top(), 1, r.height()), S.qc(T.BORDER_SOFT))


def code_html(code):
    out = []
    pos = 0
    for a, b, kind in tokens(code):
        out.append(html.escape(code[pos:a]))
        out.append(f'<span style="color:{T.EDITOR[kind]}">{html.escape(code[a:b])}</span>')
        pos = b
    out.append(html.escape(code[pos:]))
    return "".join(out)


def section_html(sec, mono):
    parts = [f'<p style="font-size:15pt; font-weight:600; color:{T.TEXT}; margin:0 0 2px 0">'
             f'{html.escape(sec["title"])}</p>',
             f'<p style="color:{T.MUTED}; margin:0 0 12px 0">{html.escape(sec["summary"])}</p>']
    if sec["locked"]:
        parts.append(f'<p style="color:{T.WARN}; font-weight:600; margin-top:8px">'
                     f'{html.escape(sec["unlock_hint"])}</p>')
    else:
        for kind, content in sec["body"]:
            if kind == "p":
                parts.append(f'<p style="margin:4px 0 8px 0; line-height:125%">{html.escape(content)}</p>')
            elif kind == "list":
                items = "".join(f'<li style="margin-bottom:4px">{html.escape(i)}</li>' for i in content)
                parts.append(f'<ul style="margin:2px 0 8px 0; -qt-list-indent:1">{items}</ul>')
            elif kind == "code":
                code = code_html(content.rstrip("\n"))
                parts.append(
                    f'<table width="100%" cellspacing="0" cellpadding="10" bgcolor="{T.EDITOR["bg"]}" '
                    f'style="margin:6px 0 12px 0">'
                    f'<tr><td><pre style="font-family:\'{mono}\'; font-size:9.5pt; '
                    f'color:{T.EDITOR["fg"]}; margin:0">{code}</pre></td></tr></table>')
    return "".join(parts)


class HelpPage(QWidget):
    def __init__(self, on_select):
        super().__init__()
        self.on_select = on_select
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        side = HelpSide()
        side.setFixedWidth(250)
        sl = QVBoxLayout(side)
        sl.setContentsMargins(0, 0, 1, 0)
        self.list = ScrollPage(margins=(T.SP2, T.SP2, T.SP2, T.SP3), spacing=2)
        sl.addWidget(self.list)
        lay.addWidget(side)
        self.rows = {}
        for s in D.SECTIONS:
            row = HelpRow(s)
            row.clicked.connect(lambda sid=s["id"]: self.on_select(sid))
            self.list.layout_.addWidget(row)
            self.rows[s["id"]] = row
        self.list.layout_.addStretch(1)
        self.text = QTextBrowser()
        self.text.setOpenLinks(False)
        self.text.setFrameShape(QTextBrowser.NoFrame)
        self.text.viewport().setAutoFillBackground(False)
        self.text.document().setDocumentMargin(T.SP5)
        self.text.setFont(S.font(10))
        lay.addWidget(self.text, 1)
        self._sig = None

    def retranslate(self):
        for s in D.SECTIONS:
            self.rows[s["id"]].title.setText(s["title"])
        self._sig = None

    def render(self, sec):
        self.text.setHtml(section_html(sec, S.mono_family()))
        self.text.verticalScrollBar().setValue(0)

    def refresh(self, secs, selected):
        sig = (selected,) + tuple((s["locked"], s["new"]) for s in secs)
        if sig == self._sig:
            return False
        prev, self._sig = self._sig, sig
        for i, s in enumerate(secs):
            self.rows[s["id"]].set_state(s["locked"], s["new"], s["id"] == selected, s["unlock_hint"])
            if s["id"] == selected and prev is not None and len(prev) == len(sig) \
                    and prev[i + 1][0] != s["locked"]:
                self.render(s)
        return True


# ------------------------------------------------------------------ отладка
class BotChip(Clickable):
    def __init__(self, bot_id, color, compact):
        super().__init__()
        self.bot_id = bot_id
        self.color = color
        self.compact = compact
        self.selected = False
        self.text = str(bot_id) if compact else tr("Бот {n}", n=bot_id)
        self.f = S.semi(9)
        w = QFontMetrics(self.f).horizontalAdvance(self.text)
        self.setFixedSize(w + (24 if compact else 30), 24)
        self.setToolTip(tr("Следить за ботом {n}", n=bot_id))

    def set_selected(self, on):
        if on != self.selected:
            self.selected = on
            self.update()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        if self.selected:
            p.setPen(QPen(S.qc(T.ACCENT), 1))
            p.setBrush(S.qc(T.ACCENT_SOFT))
            p.drawRoundedRect(r, 12, 12)
        elif self._hover:
            p.setPen(Qt.NoPen)
            p.setBrush(S.qc(T.SURFACE_3))
            p.drawRoundedRect(r, 12, 12)
        p.setPen(Qt.NoPen)
        p.setBrush(S.qc(self.color))
        x = 10 if self.compact else 12
        p.drawEllipse(QPointF(x, r.center().y()), 4, 4)
        p.setFont(self.f)
        p.setPen(S.qc(T.TEXT if self.selected else T.MUTED))
        p.drawText(r.adjusted(x + 7, 0, 0, 0), Qt.AlignVCenter | Qt.AlignLeft, self.text)


class ElidedLabel(QWidget):
    """Подпись справа: «состояние · Бот 2 · main:14», не помещается — обрезается многоточием."""

    def __init__(self):
        super().__init__()
        self.where, self.state, self.color = "", "", T.MUTED
        self.f_where = S.mono(9)
        self.f_state = S.font(9)
        self.setMinimumWidth(40)
        self.setFixedHeight(24)

    def set(self, where, state, color):
        if (where, state, color) != (self.where, self.state, self.color):
            self.where, self.state, self.color = where, state, color
            self.setToolTip(f"{state} · {where}" if state else where)
            self.update()

    def paintEvent(self, _e):
        p = QPainter(self)
        r = QRectF(self.rect())
        fw = QFontMetrics(self.f_where)
        where = fw.elidedText(self.where, Qt.ElideLeft, int(r.width()))
        ww = fw.horizontalAdvance(where)
        p.setFont(self.f_where)
        p.setPen(S.qc(T.TEXT))
        p.drawText(r, Qt.AlignRight | Qt.AlignVCenter, where)
        room = r.width() - ww - 10
        if self.state and room > 30:
            fs = QFontMetrics(self.f_state)
            st = fs.elidedText(self.state, Qt.ElideRight, int(room))
            p.setFont(self.f_state)
            p.setPen(S.qc(self.color))
            p.drawText(r.adjusted(0, 0, -(ww + 10), 0), Qt.AlignRight | Qt.AlignVCenter, st)


class DebugBar(QWidget):
    """Пауза/Продолжить, Шаг, выбор бота и где он сейчас. Одна на игру, в окне «main»."""

    MAX_CHIPS = 8
    COMPACT_FROM = 4

    def __init__(self, debugger, on_change=None):
        super().__init__()
        self.debugger = debugger
        self.on_change = on_change
        self.setFixedHeight(44)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(T.SP3, 0, T.SP3, 1)
        lay.setSpacing(6)
        self.btn_pause = Button(tr("Пауза"), "pause", "secondary", tip=tr("Пауза / продолжить (F6)"), height=28)
        self.btn_pause.clicked.connect(self._toggle)
        self.btn_step = Button("", "step", "secondary", tip=tr("Шаг: выполнить одну строку (F10)"), height=28)
        self.btn_step.clicked.connect(self._step)
        lay.addWidget(self.btn_pause)
        lay.addWidget(self.btn_step)
        lay.addSpacing(4)
        lay.addWidget(Divider(vertical=True, length=20))
        lay.addSpacing(4)
        self.chips_box = QHBoxLayout()
        self.chips_box.setSpacing(2)
        lay.addLayout(self.chips_box)
        lay.addSpacing(T.SP2)
        self.lbl_where = ElidedLabel()
        lay.addWidget(self.lbl_where, 1)
        self.chips = []
        self._last = self._colors = None

    def _toggle(self):
        self.debugger.toggle()
        if self.on_change:
            self.on_change()

    def _step(self):
        self.debugger.step()
        if self.on_change:
            self.on_change()

    def _select(self, bot_id):
        self.debugger.select(bot_id)
        self.refresh()

    def _rebuild_chips(self, ids):
        for c in self.chips:
            c.setParent(None)
            c.deleteLater()
        self.chips = []
        compact = len(ids) >= self.COMPACT_FROM
        for i, bid in enumerate(ids[: self.MAX_CHIPS]):
            color = bot_color(self.debugger.world.bot_color(bid if isinstance(bid, int) else i + 1))
            chip = BotChip(bid, color, compact)
            chip.clicked.connect(lambda b=bid: self._select(b))
            self.chips_box.addWidget(chip)
            self.chips.append(chip)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.fillRect(QRectF(0, self.height() - 1, self.width(), 1), S.qc(T.BORDER_SOFT))

    def retranslate(self):
        self._last = None
        self.refresh()

    def refresh(self, state=None):
        st = state if state is not None else self.debugger.poll()
        colors = dict(self.debugger.world.bot_colors)
        if st == self._last and colors == self._colors:
            return
        prev, self._last = self._last, st
        if prev is None or prev.bot_ids != st.bot_ids or colors != self._colors:
            self._colors = colors
            self._rebuild_chips(st.bot_ids)
        for c in self.chips:
            c.set_selected(c.bot_id == st.bot_id)
        if st.paused:
            self.btn_pause.setText(tr("Продолжить"))
            self.btn_pause.set_icon_name("play")
            self.btn_pause.set_kind("primary")
        else:
            self.btn_pause.setText(tr("Пауза"))
            self.btn_pause.set_icon_name("pause")
            self.btn_pause.set_kind("secondary")
        self.btn_step.setEnabled(st.running and st.bot_id is not None)
        if st.paused and st.running:
            text = tr("шаг…") if st.stepping else (tr("пауза") if st.waiting else tr("доделывает команду"))
            tone = "accent" if st.waiting else "muted"
        elif st.paused:
            text, tone = tr("пауза при запуске"), "muted"
        else:
            text, tone = "", "muted"
        self.lbl_where.set(where_text(st), text, T.ACCENT if tone == "accent" else T.MUTED)
