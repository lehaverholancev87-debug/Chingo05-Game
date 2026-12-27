"""Бот-Офис: запуск игры.

    python main.py        интерфейс на Qt (PySide6), офис в 3D
    python main.py --2d   плоский офис (для слабых видеокарт)
    python main.py --iso  офис в изометрии (прототип)
    python main.py --tk   прежний интерфейс на Tkinter

Не запускается?

    1. Нужен Python 3.10 или новее. Проверить: python --version
    2. Поставьте библиотеки: python -m pip install -r requirements.txt
    3. Папка office_game должна лежать рядом с этим файлом. Архив распакуйте целиком.
    4. Окно пустое, мигает или сразу закрывается: python main.py --2d
    5. Не помогло: обновите драйвер видеокарты или удалите папку .venv и начните с пункта 2.

Если что-то пойдёт не так, игра сама напишет причину и что сделать, а подробности
сохранит в error.log. Тексты этих подсказок лежат в office_game/startup.py.
"""
import os
import sys


def start():
    if "--tk" in sys.argv[1:]:
        from office_game.ui import run
        return run()
    from office_game import startup
    for view in ("2d", "iso"):
        if "--" + view in sys.argv[1:]:
            os.environ["OFFICE_VIEW"] = view
    startup.wake_driver()
    try:
        from PySide6 import QtCore, QtGui, QtWidgets  # noqa: F401
    except ImportError as e:            # PySide6 не установлен или сломан: запускаем Tk-версию
        if startup.FROZEN:              # в готовой сборке её нет
            raise
        startup.fallback(e)
        from office_game.ui import run
        return run()
    warning = startup.linux_warning()
    if warning:
        print(warning, file=sys.stderr)
    from office_game.qt.app import run as run_qt
    return run_qt([a for a in sys.argv if a not in ("--qt", "--iso", "--2d")])


def main():
    try:
        from office_game import startup
    except (ImportError, SyntaxError):  # рядом нет папки игры или Python совсем древний
        print("Нужны папка office_game рядом с main.py и Python 3.10 или новее.\n"
              "The office_game folder must be next to main.py, and Python must be 3.10 or newer.", file=sys.stderr)
        return 1
    if startup.old_python():
        return startup.too_old()
    try:
        return start()
    except Exception as e:              # любая ошибка запуска: объяснить, а не показывать простыню
        return startup.failed(e)


if __name__ == "__main__":
    sys.exit(main())
