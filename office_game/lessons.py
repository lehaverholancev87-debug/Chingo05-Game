"""Код открывается постепенно: сначала боту можно дать только простые команды, а циклы, условия,
датчики и всё остальное покупаются в магазине (улучшения с полем "code" в config.UPGRADES).
Программу проверяем до запуска: игрок сразу видит строку и что нужно открыть."""

import ast

from . import config as C
from .i18n import tr
from .quests import LESSON_QUESTS

# что открывает урок: части языка (узлы ast) и команды
SYNTAX = {
    "loops": (ast.While, ast.For, ast.Break, ast.Continue),
    "logic": (ast.If, ast.IfExp, ast.Compare, ast.BoolOp, ast.Not, ast.Match),
    "functions": (ast.FunctionDef, ast.Lambda, ast.Return, ast.ClassDef, ast.Assign, ast.AugAssign,
                  ast.AnnAssign, ast.NamedExpr),
    "office": (ast.List, ast.Dict, ast.Set, ast.Subscript, ast.ListComp, ast.DictComp, ast.SetComp,
               ast.GeneratorExp),
    "windows": (ast.Import, ast.ImportFrom),
}
COMMANDS = {
    "coffee": {"bot": ("drink",)},
    "logic": {"bot": ("wait",)},
    "sensors": {"bot": ("id", "x", "y", "pos", "energy", "max_energy", "task", "task_done")},
    "office": {"office": None},         # None: любое поле объекта
}
KEYS = tuple(u["key"] for u in C.UPGRADES if u.get("code"))
_NODE = {cls: key for key, classes in SYNTAX.items() for cls in classes}


def _needs(node):
    """Какой урок нужен для этого места в коде или None."""
    if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
        for key, objs in COMMANDS.items():
            if node.value.id in objs and (objs[node.value.id] is None or node.attr in objs[node.value.id]):
                return key
    return _NODE.get(type(node))


def needed(source):
    """[(строка, урок)] по порядку строк: всё, что нужно открыть для этой программы."""
    out, stack = [], [(ast.parse(source), 1)]
    while stack:
        node, line = stack.pop()
        line = getattr(node, "lineno", line)        # у not и подобных своей строки нет
        key = _needs(node)
        if key:
            out.append((line, key))
        stack += [(n, line) for n in ast.iter_child_nodes(node)]
    return sorted(out, key=lambda v: (v[0], KEYS.index(v[1])))


def problem(world, source):
    """(строка, текст) первого места, для которого ещё не открыт урок, или None."""
    if all(world.has(k) for k in KEYS):
        return None
    for line, key in needed(source):
        if not world.has(key):
            u = C.UPGRADE_BY_KEY[key]
            return line, tr("нужно улучшение «{title}» ({code}). Откройте его в магазине, клавиша M",
                            title=u["title"], code=u["code"])
    return None


def unlock_all(world):
    """Открыть весь код. Так загружаются сохранения, сделанные до появления уроков."""
    for k in KEYS:
        world.levels[k] = 1
    done = world.quests.done            # и задания «купите урок» уже позади
    done += [q for q in LESSON_QUESTS if q not in done]
