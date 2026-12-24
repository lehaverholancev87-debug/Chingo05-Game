"""Где игра хранит сохранения, настройки и error.log.

Из исходников — рядом с main.py. В готовой сборке (BotOffice.exe) — в профиле игрока: папку
с программой можно заменить новой версией, и ничего не пропадёт.

Модуль читает и старый Python, поэтому здесь нет нового синтаксиса."""

import os
import sys

FROZEN = bool(getattr(sys, "frozen", False))        # признак сборки ставит PyInstaller


def data_dir():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if not FROZEN:
        return root
    path = os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "BotOffice")
    try:
        os.makedirs(path, exist_ok=True)
    except OSError:
        pass                                        # о недоступной папке скажет само сохранение
    return path


DATA_DIR = data_dir()
