"""Несколько игр сразу. Открытая игра всегда лежит в save.json, остальные — в папке saves рядом.

Открыть другую игру — значит поменять их местами: сначала текущая копируется в папку, потом
выбранная встаёт на место save.json и только после этого убирается из папки. Если игра
закроется посередине, останется лишняя копия, но не пропадёт ничего."""

import json
import os
import shutil
import time

from . import savefile

DIR_NAME = "saves"


class Saves:
    def __init__(self, save_path):
        self.save_path = os.path.abspath(save_path)
        self.dir = os.path.join(os.path.dirname(self.save_path), DIR_NAME)

    def path(self, sid):
        return os.path.join(self.dir, sid + ".json")

    def list(self):
        """[(имя, когда сохранено, данные или None, если файл испорчен)], новые сверху."""
        out = []
        try:
            names = os.listdir(self.dir)
        except OSError:
            return out
        for name in names:
            sid, ext = os.path.splitext(name)
            if ext != ".json":
                continue
            try:
                out.append((sid, os.path.getmtime(self.path(sid)), self.peek(sid)))
            except OSError:
                pass
        return sorted(out, key=lambda s: (s[1], s[0]), reverse=True)

    def peek(self, sid):
        try:
            with open(self.path(sid), encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError, RecursionError):
            return None
        return savefile.clean(data) if isinstance(data, dict) else None

    def _free_path(self):
        os.makedirs(self.dir, exist_ok=True)
        base = time.strftime("%Y%m%d-%H%M%S")
        sid, n = base, 1
        while os.path.exists(self.path(sid)):
            n += 1
            sid = f"{base}-{n}"
        return self.path(sid)

    def _copy(self, src, dst):
        """Через временный файл: недописанной копии в списке не будет."""
        tmp = dst + ".tmp"
        shutil.copy2(src, tmp)
        os.replace(tmp, dst)

    def add(self):
        """Копия открытой игры в папку. False, если сохранять ещё нечего."""
        if not os.path.exists(self.save_path):
            return False
        self._copy(self.save_path, self._free_path())
        return True

    def open(self, sid):
        """Поменять местами открытую игру и выбранную."""
        self.add()
        self._copy(self.path(sid), self.save_path)
        try:
            os.remove(self.path(sid))
        except OSError:
            pass                    # останется лишняя копия

    def delete(self, sid):
        os.remove(self.path(sid))

    def adopt(self, name):
        """Копия прежней игры из старых версий (save.backup.json) переезжает в общий список."""
        old = os.path.join(os.path.dirname(self.save_path), name)
        try:
            if os.path.exists(old):
                os.rename(old, self._free_path())
        except OSError:
            pass
