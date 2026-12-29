"""Чтение save.json. Файл мог испортиться или прийти от другого человека, поэтому всему, что в нём
записано, верить нельзя: неверные значения отбрасываются, а сам файл остаётся в копии."""

import json
import math
import os
import time

from . import config as C
from .i18n import tr

MONEY_MAX = 10 ** 30            # с запасом: в старых сохранениях бывают и квадриллионы
PIXELS_MAX = 100_000            # координаты и размеры окон
COPIES = 9                      # больше разных испорченных копий не храним
TRIES, PAUSE_S = 5, 0.2         # файл бывает занят антивирусом или облачной папкой: ждём около секунды


class Unreadable(OSError):
    """Сохранение есть, но прочитать его сейчас нельзя. Начинать вместо него новую игру нельзя:
    она запишется поверх."""


def _number(v, lo=0, hi=MONEY_MAX):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and lo <= v <= hi and math.isfinite(v)


def _strings(v):
    return [s for s in v if isinstance(s, str)] if isinstance(v, list) else None


def _levels(v):
    if not isinstance(v, dict):
        return None
    return {k: max(0, min(C.UPGRADE_BY_KEY[k]["max"], int(n))) if k in C.UPGRADE_BY_KEY else n
            for k, n in v.items() if _number(n, -MONEY_MAX)}


def _quests(v):
    if not isinstance(v, dict):
        return None
    progress = v.get("progress")
    progress = {k: n for k, n in progress.items() if _number(n)} if isinstance(progress, dict) else {}
    return {**v, "done": _strings(v.get("done")) or [], "progress": progress}


def _scripts(v):
    if not isinstance(v, list):
        return None
    return [s for s in v if isinstance(s, list) and len(s) == 2 and all(isinstance(x, str) for x in s)]


def _trials(v):
    if not isinstance(v, dict):
        return None
    return {k: n for k, n in v.items() if _number(n)}


def _camera(v):
    if isinstance(v, dict) and all(isinstance(x, (str, bool)) or _number(x, -1e9, 1e9) for x in v.values()):
        return v
    return None


def _layout(v):
    if not isinstance(v, dict):
        return None
    return {k: p for k, p in v.items()
            if p is None or isinstance(p, list) and all(_number(x, -PIXELS_MAX, PIXELS_MAX)
                                                        or isinstance(x, bool) for x in p)}


def _money(v):
    return v if _number(v) else None


def _dicts(v):
    return [d for d in v if isinstance(d, dict)] if isinstance(v, list) else None


# что именно в этих полях верно, проверяет World
STYLE = {"places": lambda v: v if isinstance(v, dict) else None, "looks": lambda v: v if isinstance(v, dict) else None,
         "decor": _dicts, "owned": _strings, "company": lambda v: v if isinstance(v, str) else None}

# поле -> функция: исправленное значение или None, если его не спасти
FIELDS = {
    "money": _money, "total_earned": _money, "delivered": _money, "fast_delivered": _money,
    "levels": _levels, "desk_order": _strings, "quests": _quests, "trials": _trials,
    "code": lambda v: v if isinstance(v, str) else None, "scripts": _scripts,
    "script_bots": lambda v: v if isinstance(v, dict) else None,
    "help_seen": _strings, "camera": _camera, "layout": _layout, **STYLE,
}


def clean(data):
    """Копия сохранения только с верными значениями. Незнакомые поля не трогаем."""
    out = {}
    for k, v in data.items():
        if k in FIELDS:
            v = FIELDS[k](v)
            if v is None:
                continue
        out[k] = v
    return out


def keep_copy(path, raw):
    """Копия испорченного файла рядом: save.broken.json, save.broken2.json... Возвращает имя или None."""
    base = os.path.splitext(path)[0]
    try:
        for i in range(1, COPIES + 1):
            name = f"{base}.broken{i if i > 1 else ''}.json"
            if os.path.exists(name):
                with open(name, "rb") as f:
                    if f.read() == raw:
                        return os.path.basename(name)
            elif raw:
                with open(name, "wb") as f:
                    f.write(raw)
                return os.path.basename(name)
    except OSError:
        pass
    return None


def _bytes(path):
    """Содержимое файла или None, если его нет. Unreadable, если он так и не открылся."""
    for i in range(TRIES):
        try:
            with open(path, "rb") as f:
                return f.read()
        except FileNotFoundError:
            return None
        except OSError as e:
            error = e
        if i < TRIES - 1:
            time.sleep(PAUSE_S)
    raise Unreadable(*error.args[:2], path) from error


def read(path):
    """(сохранение или None, сообщение для игрока или None). Unreadable, если файл занят."""
    raw = _bytes(path)
    if raw is None:
        return None, None
    try:
        data = json.loads(raw.decode("utf-8"))
    except (ValueError, RecursionError):
        data = None
    good = clean(data) if isinstance(data, dict) else None
    # лишнее среди отметок о прочитанной справке ни на что не влияет: игрока не беспокоим
    if good is not None and {**good, "help_seen": 0} == {**data, "help_seen": 0}:
        return good, None
    copy = keep_copy(path, raw)
    what = tr("Сохранение повреждено, начата новая игра.") if good is None else \
        tr("В сохранении были неверные значения, они заменены обычными.")
    return good, what + (tr(" Прежний файл остался в копии {copy}.", copy=copy) if copy else "")
