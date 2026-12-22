"""Язык игры: русский (исходный) или английский.

Ключ перевода — сам русский текст, поэтому в коде всё читается как раньше:

    tr("Настройки")
    tr("Бот {id}: программа закончилась", id=bot.id)      # подстановки только по именам

Английские тексты лежат в english.py, большие тексты справки и примеры кода — в docs_en.py.
Данные, которые создаются при импорте (улучшения, задания, ранги), заворачивают в data():
при смене языка строки в них меняются на месте, а ключи и числа остаются. Кому нужно сделать
что-то ещё, вызывает on_change(). Без перевода показывается русский текст."""

import copy
import locale
import os
import sys

from .english import TEXTS

LANGUAGES = ("ru", "en")
RUSSIAN = ("ru", "uk", "be", "kk", "ky", "uz", "tg", "tt", "ba")    # этим языкам системы русский ближе

default = "ru"          # язык для настройки "auto": run() ставит сюда язык системы
_lang = "ru"
_data = []              # (данные, их русская копия)
_listeners = []


class Text(str):
    """Готовая надпись, которая помнит русский исходник: по нему виджеты переводят себя заново."""

    def __new__(cls, text, source):
        self = super().__new__(cls, text)
        self.source = source
        return self


def language():
    return _lang


def tr(text, /, **values):
    """Текст на языке игры."""
    out = TEXTS.get(text, text) if _lang == "en" else text
    return out.format(**values) if values else Text(out, text)


def set_language(lang):
    """Сменить язык и обновить данные. True, если язык поменялся."""
    global _lang
    if lang not in LANGUAGES:
        raise ValueError(lang)
    if lang == _lang:
        return False
    _lang = lang
    for obj, source in _data:
        _fill(obj, source)
    for fn in _listeners:
        fn()
    return True


def apply(choice):
    """Язык из настроек: "ru", "en" или "auto"."""
    return set_language(default if choice == "auto" else choice)


# ------------------------------------------------------------------ данные
def _swap(v):
    if isinstance(v, str):
        return str(tr(v))
    if isinstance(v, tuple):
        return tuple(_swap(x) for x in v)
    return v


def _fill(obj, source):
    for k, v in source.items() if isinstance(source, dict) else enumerate(source):
        if isinstance(v, (dict, list)):
            _fill(obj[k], v)
        else:
            obj[k] = _swap(v)


def data(obj):
    """Словарь или список, строки которого переводятся на месте. Возвращает его же."""
    _data.append((obj, copy.deepcopy(obj)))
    if _lang != "ru":
        _fill(obj, _data[-1][1])
    return obj


def on_change(fn):
    """Вызывать fn при каждой смене языка (и сразу, если язык уже не русский)."""
    _listeners.append(fn)
    if _lang != "ru":
        fn()
    return fn


# ------------------------------------------------------------------ числа
def number(v):
    """1 000 000 по-русски, 1,000,000 по-английски."""
    text = f"{v:,.0f}"
    return text if _lang == "en" else text.replace(",", " ")


def money(v):
    return "$" + number(v)


# ------------------------------------------------------------------ язык системы
def pick(name):
    """Язык игры для языка системы вида "ru_RU", "en-US", "uk"."""
    return "ru" if (name or "").replace("-", "_").split("_")[0].lower() in RUSSIAN else "en"


def system_locale():
    if sys.platform == "win32":
        try:
            import ctypes
            return locale.windows_locale.get(ctypes.windll.kernel32.GetUserDefaultUILanguage(), "")
        except (AttributeError, OSError):
            return ""
    for var in ("LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG"):
        if os.environ.get(var):
            return os.environ[var].split(":")[0].split(".")[0]
    return ""
