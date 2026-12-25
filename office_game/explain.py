"""«Разбор полёта»: ошибки Python простыми словами.

Подсказываем только там, где уверены: на незнакомую ошибку функции возвращают None, и игрок видит
текст Python как есть. К объяснению текст Python тоже прилагается: по нему ищут в интернете."""

import ast
import builtins
import difflib
import keyword
import re
import unicodedata

from .i18n import tr

WORDS = ("print", "range", "len", "int", "str", "min", "max", "sorted", "True", "False", "None")


def similar(name, options):
    """Самое похожее имя из options или None."""
    low = {}
    for o in options:
        low.setdefault(o.lower(), o)
    found = difflib.get_close_matches(name.lower(), low, 1, 0.65)
    return low[found[0]] if found else None


def syntax(e):
    """Объяснение SyntaxError или None."""
    msg = e.msg or ""
    if isinstance(e, TabError):
        return tr("отступы сделаны то пробелами, то табуляцией. Оставьте что-то одно")
    if isinstance(e, IndentationError):
        if msg.startswith("expected an indented block"):
            return tr("после строки с двоеточием нужен отступ: сдвиньте следующую строку на 4 пробела вправо")
        if msg == "unexpected indent":
            return tr("лишний отступ в начале строки")
        if msg.startswith("unindent does not match"):
            return tr("отступ не совпадает со строками выше")
        return None
    m = re.match(r"'(.)' was never closed", msg)
    if m:
        return tr("скобка {bracket} открыта, но не закрыта", bracket=m[1])
    m = re.match(r"unmatched '(.)'", msg)
    if m:
        return tr("лишняя скобка {bracket}", bracket=m[1])
    m = re.match(r"closing parenthesis '(.)' does not match opening parenthesis '(.)'", msg)
    if m:
        return tr("скобка {opened} закрыта другой скобкой: {closed}", opened=m[2], closed=m[1])
    if msg.startswith("unterminated string literal"):
        return tr("текст в кавычках не закончен: не хватает кавычки")
    if msg.startswith("unterminated triple-quoted string"):
        return tr("текст в тройных кавычках не закончен")
    if msg == "expected ':'":
        return tr("не хватает двоеточия в конце строки")
    m = re.match(r"invalid character '(.)'", msg)
    if m:
        if unicodedata.category(m[1]) in ("Pi", "Pf") or m[1] == "„":       # «ёлочки», “лапки”
            return tr("кавычка {char} не подходит, нужна обычная: \"", char=m[1])
        return tr("символ {char} здесь не подходит", char=m[1])
    if "Maybe you meant '=='" in msg:
        return tr("для сравнения нужны два знака равно: ==")
    if "Perhaps you forgot a comma" in msg:
        return tr("возможно, пропущена запятая")
    if msg in ("'break' outside loop", "'continue' not properly in loop"):
        return tr("break и continue работают только внутри цикла")
    if msg == "'return' outside function":
        return tr("return работает только внутри функции")
    return None


def _member(obj, name):
    """Имя команды так, как его пишут в программе: со скобками, если это команда."""
    return name + "()" if callable(getattr(type(obj), name, None)) else name


def runtime(e, api, directions, names=()):
    """Объяснение ошибки во время работы программы или None.
    api: {"bot": объект, "office": объект}; names: имена из программы игрока."""
    text = str(e)
    if type(e) is NameError and getattr(e, "name", None):
        name = e.name
        if name.lower() in directions:
            return tr('направление пишется в кавычках: "{name}"', name=name.lower())
        own = [n for n in names if not n.startswith("_") and n != name]     # bot, office и имена игрока
        near = similar(name, own) or similar(name, WORDS)
        if near:
            return tr("имени {name} нет. Возможно, вы имели в виду {near}?", name=name, near=near)
        if keyword.iskeyword(name) or hasattr(builtins, name):
            return None
        return tr("имени {name} нет. Если это текст, возьмите его в кавычки", name=name)
    if type(e) is AttributeError and getattr(e, "name", None):
        for var, obj in api.items():
            if e.obj is obj:
                near = similar(e.name, [n for n in dir(type(obj)) if not n.startswith("_")])
                if near:
                    return tr("{name} нет. Возможно, вы имели в виду {near}?", name=f"{var}.{e.name}",
                              near=f"{var}.{_member(obj, near)}")
                return tr("{name} нет. Все команды есть в справке, клавиша H", name=f"{var}.{e.name}")
        return None
    if type(e) is TypeError:
        m = re.match(r"(?:\w+\.)*(\w+)\(\) missing \d+ required", text)
        if m:
            return tr("в скобках у {name}() не хватает значения", name=m[1])
        if re.match(r"(?:\w+\.)*\w+\(\) takes .* positional arguments? but \d+ (was|were) given", text):
            return tr("в скобках слишком много значений")
        if re.match(r"'(int|float|str|tuple|list|bool|NoneType)' object is not callable", text):
            return tr("скобки () стоят после значения, а не после команды. Уберите их")
        if text.startswith("can only concatenate str"):
            return tr("текст и число нельзя сложить. Превратите число в текст: str(число)")
        return None
    if type(e) is ZeroDivisionError:
        return tr("на ноль делить нельзя")
    if type(e) is IndexError and text == "list index out of range":
        return tr("в списке нет элемента с таким номером. Возможно, список пуст")
    return None


def missing_calls(tree, api):
    """[(строка, команда)]: команды, которые написали без скобок. Python молча их пропускает.
    api: {"bot": класс, "office": класс}."""
    out = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Expr) and isinstance(node.value, ast.Attribute):
            a = node.value
            if isinstance(a.value, ast.Name) and a.value.id in api and not a.attr.startswith("_") \
                    and callable(getattr(api[a.value.id], a.attr, None)):
                out.append((node.lineno, f"{a.value.id}.{a.attr}"))
    return sorted(out)
