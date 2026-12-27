"""Игра не запустилась: объяснить простыми словами, что случилось и что сделать.

Модуль читает и старый Python, поэтому здесь нет нового синтаксиса и нет импорта Qt."""

import os
import sys
import threading
import traceback

from . import i18n
from .i18n import tr
from .paths import DATA_DIR, FROZEN

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOG = os.path.join(DATA_DIR, "error.log")
MIN_PYTHON = (3, 10)
VC_REDIST = "https://aka.ms/vs/17/release/vc_redist.x64.exe"
LINUX_LIBS = "sudo apt install libgl1 libegl1 libdbus-1-3 libfontconfig1 libxkbcommon-x11-0 libxcb-cursor0"


def install_command():
    """Команда для того самого Python, которым запустили игру: частая ошибка — поставить не в тот."""
    return '"%s" -m pip install -r "%s"' % (sys.executable or "python", os.path.join(ROOT, "requirements.txt"))


def old_python(version=None):
    """Подсказка, если Python слишком старый, иначе None."""
    v = tuple(version or sys.version_info)[:2]
    if v >= MIN_PYTHON:
        return None
    return (tr("Python слишком старый: {have}, а нужен {need} или новее", have="%d.%d" % v, need="%d.%d" % MIN_PYTHON),
            [tr("Установите новый Python: {url}", url="https://www.python.org/downloads/"),
             tr("Удалите папку .venv рядом с игрой, если она есть: в ней остался старый Python"),
             tr("Запустите игру ещё раз")])


def explain(e):
    """(что случилось, [что сделать]) по ошибке запуска."""
    text, name = str(e), (getattr(e, "name", None) or "")
    top = name.split(".")[0]
    if FROZEN and not isinstance(e, PermissionError):       # в сборке нет ни Python, ни pip
        return (tr("Игра не запустилась"),
                [tr("Распакуйте архив целиком и запускайте BotOffice.exe из распакованной папки"),
                 tr("Попробуйте плоский офис: BotOffice-2D.bat"),
                 tr("Обновите драйвер видеокарты")])
    if isinstance(e, ImportError):
        if top == "office_game":
            return (tr("Не хватает файлов игры"),
                    [tr("Распакуйте архив целиком: main.py и папка office_game должны лежать рядом"),
                     tr("Запускайте игру из распакованной папки, а не из архива")])
        if top in ("tkinter", "_tkinter"):
            return (tr("Не установлен ни PySide6, ни Tkinter"),
                    [tr("Поставьте библиотеки: {command}", command=install_command())])
        if "DLL" in text:
            return (tr("Windows не смогла загрузить библиотеку игры"),
                    [tr("Установите Visual C++ для x64: {url}", url=VC_REDIST),
                     tr("Проверьте, что Python 64-битный"),
                     tr("Поставьте библиотеки заново: {command}", command=install_command() + " --force-reinstall")])
        if ".so" in text and sys.platform.startswith("linux"):
            return (tr("В Linux не хватает системной библиотеки"),
                    [tr("Для Ubuntu и Debian: {command}", command=LINUX_LIBS)])
        if top in ("PIL", "PySide6", "shiboken6"):
            return (tr("Не хватает библиотеки {name}", name="Pillow" if top == "PIL" else "PySide6"),
                    [tr("Поставьте библиотеки: {command}", command=install_command()),
                     tr("Если не помогло, удалите папку .venv рядом с игрой и запустите run.bat ещё раз")
                     if sys.platform == "win32" else
                     tr("Если pip отказывает, сначала создайте окружение: python3 -m venv .venv")])
    if isinstance(e, PermissionError):
        return (tr("Нет доступа к файлу: {path}", path=getattr(e, "filename", None) or "?"),
                [tr("Перенесите папку игры туда, где можно писать, например в «Документы»"),
                 tr("Проверьте, что игра не запущена второй раз")])
    if type(e).__name__ == "TclError" and "display" in text:
        return (tr("Не найден экран"), [tr("Запускайте игру на рабочем столе, а не через удалённую консоль")])
    return (tr("Игра не запустилась"),
            [tr("Попробуйте плоский офис: python main.py --2d"),
             tr("Обновите драйвер видеокарты"),
             tr("Поставьте библиотеки заново: {command}", command=install_command())])


def linux_warning():
    """Без этой библиотеки Qt завершает программу сам, и поймать ошибку нельзя: предупреждаем заранее."""
    if not sys.platform.startswith("linux") or os.environ.get("WAYLAND_DISPLAY") or not os.environ.get("DISPLAY"):
        return None
    from ctypes.util import find_library
    if find_library("xcb-cursor"):
        return None
    return tr("Если окно не появится: {command}", command="sudo apt install libxcb-cursor0")


def wake_driver():
    """Windows грузит драйвер видеокарты при первом обращении к OpenGL, это десятая доля секунды.
    Спрашиваем заранее, в отдельном потоке: пока он грузится, игра читает свои модули."""
    if sys.platform != "win32" or os.environ.get("QT_QPA_PLATFORM") == "offscreen" or \
            os.environ.get("OFFICE_VIEW", "3d") != "3d":
        return None
    t = threading.Thread(target=_ask_driver, name="driver", daemon=True)
    t.start()
    return t


def _ask_driver():
    try:
        import ctypes as ct
        user, gdi, ptr = ct.WinDLL("user32"), ct.WinDLL("gdi32"), ct.c_void_p
        user.GetDC.restype, user.GetDC.argtypes = ptr, [ptr]
        user.ReleaseDC.argtypes = [ptr, ptr]
        gdi.DescribePixelFormat.argtypes = [ptr, ct.c_int, ct.c_uint, ptr]
        dc = user.GetDC(None)
        if dc:
            gdi.DescribePixelFormat(dc, 1, 0, None)     # только вопрос: сколько форматов умеет экран
            user.ReleaseDC(None, dc)
    except (ImportError, OSError, AttributeError):      # не вышло — драйвер загрузит сам Qt, как обычно
        pass


def message(title, steps, log=None):
    lines = ["", tr("Не получилось запустить Бот-Офис"), "", title, "", tr("Что сделать:")]
    lines += ["  %d. %s" % (i, s) for i, s in enumerate(steps, 1)]
    if log:
        lines += ["", tr("Подробности для разработчика: {path}", path=log)]
    return "\n".join(lines) + "\n"


def write_log(e):
    """Полный текст ошибки в error.log. None, если записать нельзя."""
    try:
        with open(LOG, "w", encoding="utf-8") as f:
            f.write("Python %s, %s\n\n" % (sys.version, sys.platform))
            f.write("".join(traceback.format_exception(type(e), e, e.__traceback__)))
        return LOG
    except OSError:
        return None


def show(text):
    """В консоль; без консоли (pythonw) — окошком. Консоль, открытую двойным щелчком, придержать."""
    if sys.stderr is None:
        if sys.platform == "win32":
            import ctypes
            ctypes.windll.user32.MessageBoxW(None, text.strip(), tr("Бот-Офис"), 0x10)
        return
    try:
        print(text, file=sys.stderr)
    except UnicodeEncodeError:              # консоль не знает русских букв
        enc = sys.stderr.encoding or "ascii"
        print(text.encode(enc, "replace").decode(enc), file=sys.stderr)
    if own_console():
        try:
            input(tr("Нажмите Enter, чтобы закрыть"))
        except (EOFError, OSError):
            pass


def own_console():
    """Окно консоли закроется вместе с игрой. run.bat ждёт сам и сообщает об этом в BOTOFFICE_BAT."""
    if sys.platform != "win32" or os.environ.get("BOTOFFICE_BAT") or sys.stdin is None or not sys.stdin.isatty():
        return False
    import ctypes
    ids = (ctypes.c_uint * 8)()
    return 0 < ctypes.windll.kernel32.GetConsoleProcessList(ids, 8) <= 2      # только py.exe и python.exe


def speak():
    """Подсказки до запуска игры — на языке системы: настройки ещё не прочитаны."""
    i18n.apply(i18n.pick(i18n.system_locale()))


def too_old():
    speak()
    show(message(*old_python()))
    return 1


def fallback(e):
    """Qt не загрузился: сказать почему. Дальше откроется версия на Tkinter."""
    speak()
    try:
        print(message(*explain(e)) + "\n" + tr("А пока запускаю упрощённую версию на Tkinter."), file=sys.stderr)
    finally:
        i18n.apply("ru")                    # справка и таблицы запоминают русские тексты при загрузке


def failed(e):
    """Показать объяснение ошибки. Возвращает код выхода."""
    speak()
    title, steps = explain(e)
    show(message(title, steps, write_log(e)))
    return 1
