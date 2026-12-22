"""Бот-Офис: запуск игры.

    python main.py        интерфейс на Qt (PySide6), офис в 3D
    python main.py --2d   плоский офис (для слабых видеокарт)
    python main.py --iso  офис в изометрии (прототип)
    python main.py --tk   прежний интерфейс на Tkinter
"""
import os
import sys


def main():
    if "--tk" in sys.argv[1:]:
        from office_game.ui import run
        return run()
    try:
        import PySide6  # noqa: F401
    except ImportError as e:            # PySide6 не установлен: запускаем Tk-версию
        print(f"Qt недоступен ({e}), запускаю версию на Tkinter. Установите: pip install PySide6-Essentials")
        from office_game.ui import run
        return run()
    for view in ("2d", "iso"):
        if f"--{view}" in sys.argv[1:]:
            os.environ["OFFICE_VIEW"] = view
    from office_game.qt.app import run as run_qt
    return run_qt([a for a in sys.argv if a not in ("--qt", "--iso", "--2d")])


if __name__ == "__main__":
    sys.exit(main())
