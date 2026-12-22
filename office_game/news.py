"""Что рассказать игроку после покупки или нового ранга: заголовок и строки уведомления."""

from . import config as C
from . import docs as D
from . import i18n
from .i18n import tr


def _names(titles):
    return ", ".join(tr("«{name}»", name=t) for t in titles)


def bought(world, key):
    """(заголовок, [строки]) о только что купленном улучшении."""
    u, level = C.UPGRADE_BY_KEY[key], world.levels[key]
    if level > 1:
        title = tr("{title}: уровень {level} из {max}", title=u["title"], level=level, max=u["max"])
        return title, [u["desc"]] + ([tr("Это последний уровень")] if level == u["max"] else [])
    lines = [tr("Теперь в коде: {code}", code=u["code"]) if u.get("code") else u["desc"]]
    opened = [n["title"] for n in C.UPGRADES if key in n["requires"] and not world.levels[n["key"]]
              and world.requirements_met(n["key"])]
    if opened:
        lines.append(tr("В магазине открылось: {names}", names=_names(opened)))
    return tr("Открыто: {title}", title=u["title"]), lines


def ranked(world):
    """(заголовок, [строки]) о текущем ранге."""
    i = world.rank_index
    lines = [tr("Доход +{bonus}% навсегда, и у офиса новый вид", bonus=int(C.RANK_BONUS * 100))]
    fresh = [s["title"] for s in D.SECTIONS if type(s["unlock"]) is int and s["unlock"] == i]
    if fresh:
        lines.append(tr("В справке открылось: {names}", names=_names(fresh)))
    if i + 1 < len(C.RANKS):
        need, name = C.RANKS[i + 1]
        lines.append(tr("Дальше «{name}»: заработать {money}", name=name, money=i18n.money(need)))
    return tr("Новый ранг: {name}", name=C.RANKS[i][1]), lines
