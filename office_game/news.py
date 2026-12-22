"""Что рассказать игроку после покупки или нового ранга: заголовок и строки уведомления."""

from . import config as C
from . import docs as D


def _names(titles):
    return ", ".join(f"«{t}»" for t in titles)


def bought(world, key):
    """(заголовок, [строки]) о только что купленном улучшении."""
    u, level = C.UPGRADE_BY_KEY[key], world.levels[key]
    if level > 1:
        title = f"{u['title']}: уровень {level} из {u['max']}"
        return title, [u["desc"]] + (["Это последний уровень"] if level == u["max"] else [])
    lines = [f"Теперь в коде: {u['code']}" if u.get("code") else u["desc"]]
    opened = [n["title"] for n in C.UPGRADES if key in n["requires"] and not world.levels[n["key"]]
              and world.requirements_met(n["key"])]
    if opened:
        lines.append(f"В магазине открылось: {_names(opened)}")
    return f"Открыто: {u['title']}", lines


def ranked(world):
    """(заголовок, [строки]) о текущем ранге."""
    i = world.rank_index
    lines = [f"Доход +{int(C.RANK_BONUS * 100)}% навсегда, и у офиса новый вид"]
    fresh = [s["title"] for s in D.SECTIONS if type(s["unlock"]) is int and s["unlock"] == i]
    if fresh:
        lines.append(f"В справке открылось: {_names(fresh)}")
    if i + 1 < len(C.RANKS):
        need, name = C.RANKS[i + 1]
        lines.append(f"Дальше «{name}»: заработать ${need:,}".replace(",", " "))
    return f"Новый ранг: {C.RANKS[i][1]}", lines
