"""Настройки Qt-версии: файл settings.json рядом с save.json, отдельно от сохранения игры.

Без Qt: только чтение, проверка и запись значений. Применяет их app.App.apply_settings."""

import json
import os

from ..paths import DATA_DIR
from . import palettes

# ключ: (значение по умолчанию, допустимые значения или (min, max) для целых)
SPEC = {
    "fullscreen": (False, (False, True)),
    "ui_scale": (100, (90, 100, 110, 125)),
    "palette": (palettes.DEFAULT, tuple(palettes.PALETTES)),     # цвета интерфейса, действуют с запуска
    "editor_font": (11, range(10, 19)),
    "fps": (0, (0, 30, 60, 120)),       # 0 — без ограничения
    "show_fps": (False, (False, True)),
    "autosave": (20, (10, 20, 60)),
    "sound": (60, range(101)),          # громкость в процентах, 0 — без звука
    "music": (30, range(101)),          # громкость музыки, отдельно от сигналов
    "animations": (True, (False, True)),
    "language": ("auto", ("auto", "ru", "en")),       # auto: язык системы
    "intro_seen": (False, (False, True)),   # знакомство с игрой уже показали
}
DEFAULTS = {k: v for k, (v, _) in SPEC.items()}
KEEP = ("intro_seen",)                  # это не выбор игрока: сброс настроек не трогает


def default_path(save_path=None):
    """BOTOFFICE_SETTINGS, иначе settings.json рядом с сохранением (по умолчанию — в корне игры)."""
    env = os.environ.get("BOTOFFICE_SETTINGS")
    if env:
        return env
    base = os.path.dirname(os.path.abspath(save_path)) if save_path else DATA_DIR
    return os.path.join(base, "settings.json")


def valid(key, value):
    if key not in SPEC:
        return False
    allowed = SPEC[key][1]
    if isinstance(SPEC[key][0], bool):
        return isinstance(value, bool)
    if isinstance(SPEC[key][0], str):
        return isinstance(value, str) and value in allowed
    return isinstance(value, int) and not isinstance(value, bool) and value in allowed


class Settings:
    def __init__(self, path):
        self.path = path
        self.values = dict(DEFAULTS)
        self.unsaved = False            # есть значение, которое ещё не записали в файл
        self.load()

    def load(self):
        try:
            with open(self.path, encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            data = None
        self.values = dict(DEFAULTS)
        if isinstance(data, dict):
            for k, v in data.items():
                if valid(k, v):
                    self.values[k] = v
            if "show_fps" not in data and self.values["fps"] == 60:
                self.values["fps"] = DEFAULTS["fps"]    # файл прежней версии: 60 было по умолчанию, а не выбором
        return self

    def save(self):
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.values, f, ensure_ascii=False, indent=1)
        os.replace(tmp, self.path)
        self.unsaved = False

    def flush(self):
        """Записать то, что set() оставил на потом."""
        if self.unsaved:
            try:
                self.save()
            except OSError:
                pass

    def __getitem__(self, key):
        return self.values[key]

    def set(self, key, value, write=True):
        """Поменять значение и записать файл. True, если значение изменилось. write=False: записать позже, в flush()."""
        if not valid(key, value):
            raise ValueError(f"{key}={value!r}")
        if self.values[key] == value:
            return False
        self.values[key] = value
        self.unsaved = True
        if write:
            self.flush()
        return True

    def reset(self):
        """Вернуть значения по умолчанию. Возвращает ключи, которые поменялись."""
        changed = [k for k, v in DEFAULTS.items() if self.values[k] != v and k not in KEEP]
        self.values = {k: self.values[k] if k in KEEP else v for k, v in DEFAULTS.items()}
        try:
            self.save()
        except OSError:
            pass
        return changed
