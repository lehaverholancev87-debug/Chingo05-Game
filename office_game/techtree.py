"""Дерево улучшений: что открывает что и в каком состоянии сейчас каждая карточка.

Данные берутся из config.UPGRADES (поле requires) и из engine.World (уровни, деньги).
Модуль общий для обеих версий игры, поэтому Tkinter и Pillow здесь не нужны: сам виджет
прежнего интерфейса лежит в techtree_tk.py.

Функции:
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

from . import config as C


def __getattr__(name):
    """techtree.TechTree по-прежнему работает, но Tkinter загружается только с ним."""
    if name == "TechTree":
        from .techtree_tk import TechTree
        return TechTree
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def missing_keys(world, key):
    """Ключи некупленных предшественников. Купленное улучшение открыто всегда."""
    return world.missing_requirements(key)


def requirements_met(world, key):
    return world.requirements_met(key)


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


def node_state(world, key):
    """Состояние карточки магазина."""
    u = C.UPGRADE_BY_KEY[key]
    lvl = world.levels[key]
    out = {"key": key, "level": lvl, "max": u["max"], "cost": None, "missing": missing(world, key)}
    if lvl >= u["max"]:
        out["state"] = "maxed"
        return out
    out["cost"] = C.upgrade_cost(key, lvl)
    if out["missing"]:
        out["state"] = "locked"
    elif key.startswith("desk_") and len(world.desks) >= len(C.DESK_SLOTS):
        out["state"] = "noroom"
    elif world.money >= out["cost"]:
        out["state"] = "affordable"
    else:
        out["state"] = "unaffordable"
    return out
