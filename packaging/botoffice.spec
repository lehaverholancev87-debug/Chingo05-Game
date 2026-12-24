# Готовая сборка для Windows, Python игроку не нужен. Из корня проекта:
#     pip install -r requirements.txt pyinstaller
#     pyinstaller packaging/botoffice.spec
# Результат: dist/BotOffice/BotOffice.exe
import os
import sys

ROOT = os.path.dirname(SPECPATH)
sys.path.insert(0, ROOT)


def make_icon():
    """Значок рисует сама игра, отдельного файла в проекте нет."""
    from office_game.qt.app import app_icon, setup_qapp
    qapp = setup_qapp(["icon"])
    path = os.path.join(workpath, "botoffice.ico")
    os.makedirs(workpath, exist_ok=True)
    assert app_icon().pixmap(64, 64).save(path), "значок не сохранился"
    return path


# Игрок может подключить в своей программе любой стандартный модуль, а не только те, что нужны игре.
# tkinter нужен и Qt-версии: его подключает techtree.py
SKIP = {"turtle", "turtledemo", "idlelib", "test", "lib2to3", "ensurepip", "venv", "this", "antigravity"}
stdlib = sorted(m for m in sys.stdlib_module_names if m not in SKIP)

a = Analysis([os.path.join(ROOT, "main.py")], pathex=[ROOT],
             datas=[(os.path.join(ROOT, "office_game", "sounds"), "office_game/sounds")],
             hiddenimports=stdlib, excludes=["office_game.ui", *sorted(SKIP)])
exe = EXE(PYZ(a.pure), a.scripts, exclude_binaries=True, name="BotOffice", console=False, upx=False,
          icon=make_icon())
COLLECT(exe, a.binaries, a.datas, name="BotOffice", upx=False)
