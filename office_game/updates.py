"""Вышла ли новая версия игры: один короткий запрос к GitHub при запуске. Без Qt.

Нет интернета, GitHub не ответил или ответил непонятно — игра молчит и работает как обычно.
О самом игроке ничего не отправляется."""

import json
import re
import threading
import urllib.request

from .paths import FROZEN

VERSION = "1.8"                 # перед выпуском поставить номер новой метки: v1.5 -> "1.5"
REPO = "lehaverholancev87-debug/Chingo05-Game"
API = f"https://api.github.com/repos/{REPO}/releases/latest"
PAGE = f"https://github.com/{REPO}/releases/latest"
# Адреса постоянные, из ответа сервера их не берём. Исходникам архив с BotOffice.exe не нужен
DOWNLOAD = PAGE + "/download/BotOffice-Windows.zip" if FROZEN else PAGE
TIMEOUT_S = 6
MOST_BYTES = 1 << 20


def parse(tag):
    """«v1.10» -> (1, 10); нули в конце не важны. None: это не номер версии."""
    if not isinstance(tag, str) or not re.fullmatch(r"v?[0-9]{1,6}(\.[0-9]{1,6}){0,3}", tag):
        return None
    parts = [int(p) for p in tag.lstrip("v").split(".")]
    while len(parts) > 1 and parts[-1] == 0:
        parts.pop()
    return tuple(parts)


def newer(tag, current=None):
    """Номер новой версии, например «1.6», или None, если обновлять нечего."""
    there, here = parse(tag), parse(current or VERSION)
    return tag.lstrip("v") if there and here and there > here else None


def check():
    """Спросить GitHub. Номер новой версии или None; исключений не бывает."""
    try:
        req = urllib.request.Request(API, headers={"User-Agent": "BotOffice",
                                                   "Accept": "application/vnd.github+json"})
        with urllib.request.urlopen(req, timeout=TIMEOUT_S) as r:
            return newer(json.loads(r.read(MOST_BYTES))["tag_name"])
    except Exception:           # сеть ломается по-разному, а игре это мешать не должно
        return None


def check_later(found):
    """Проверить в фоне. found(номер) вызывается из другого потока и только если новая версия есть."""
    def work():
        version = check()
        if version:
            try:
                found(version)
            except RuntimeError:        # окно игры уже закрыли
                pass
    t = threading.Thread(target=work, name="updates", daemon=True)
    t.start()
    return t
