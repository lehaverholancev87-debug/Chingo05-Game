"""Запуск программы игрока: у каждого бота свой поток с объектами bot и office."""

import builtins
import sys
import threading
import time
import traceback
import types

from . import config as C
from .engine import StopScript

CODE_FILENAME = "<ваш код>"


def script_filename(name):
    """Имя «файла» для кода окна: по нему находим, в каком окне ошибка."""
    return CODE_FILENAME if name is None else f"<{name}>"

DIRECTIONS = {
    "up": (0, -1), "down": (0, 1), "left": (-1, 0), "right": (1, 0),
    "вверх": (0, -1), "вниз": (0, 1), "влево": (-1, 0), "вправо": (1, 0),
}


class RunContext:
    """Связывает поток бота с конкретным запуском программы."""

    def __init__(self, runner, gen, bot):
        self.runner = runner
        self.world = runner.world
        self.gen = gen
        self.bot = bot

    def alive(self):
        return self.runner.gen == self.gen

    def check(self):
        if self.runner.gen != self.gen:
            raise StopScript()


class BotAPI:
    """Объект `bot` в коде игрока."""

    def __init__(self, ctx):
        self._ctx = ctx
        self._bot = ctx.bot

    def _act(self, name, *args):
        ctx = self._ctx
        ctx.check()
        cmd = ctx.world.submit(self._bot, name, args, alive=ctx.alive)
        while not cmd.event.wait(0.1):
            ctx.check()
        ctx.check()
        return cmd.result

    # --- действия ---
    def move(self, direction):
        d = DIRECTIONS.get(str(direction).lower())
        if d is None:
            raise ValueError(f'Неизвестное направление {direction!r}. '
                             f'Используйте "up", "down", "left" или "right"')
        return self._act("move", d)

    def go_to(self, x, y=None):
        if y is None:              # можно передать кортеж: bot.go_to(office.inbox)
            x, y = x
        if not self._ctx.world.has("gps"):
            raise PermissionError("bot.go_to() требует улучшение «Навигатор GPS» (вкладка «Магазин»)")
        x, y = int(x), int(y)
        if not (0 <= x < C.GRID_W and 0 <= y < C.GRID_H):
            raise ValueError(f"Клетка ({x}, {y}) за пределами офиса")
        b = self._bot
        while b.x != x:
            if not self.move("right" if b.x < x else "left"):
                return False
        while b.y != y:
            if not self.move("down" if b.y < y else "up"):
                return False
        return True

    def take(self, kind=None):
        if kind is not None and kind not in C.TASK_TYPES:
            raise ValueError(f"Неизвестный тип задачи {kind!r}. Есть: {', '.join(C.TASK_TYPES)}")
        return self._act("take", kind)

    def work(self):
        return self._act("work")

    def deliver(self):
        return self._act("deliver")

    def drink(self):
        return self._act("drink")

    def wait(self, seconds=0.5):
        return self._act("wait", float(seconds))

    def say(self, text):
        self._ctx.check()
        self._ctx.world.bot_say(self._bot, text)

    def find_desk(self, kind=None):
        if not self._ctx.world.has("scanner"):
            raise PermissionError("bot.find_desk() требует улучшение «Сканер столов» (вкладка «Магазин»)")
        if kind is None:
            if self._bot.task is None:
                return None
            kind = self._bot.task.kind
        self._ctx.check()
        return self._ctx.world.find_desk(self._bot, kind)

    # --- свойства ---
    @property
    def id(self):
        return self._bot.id

    @property
    def x(self):
        return self._bot.x

    @property
    def y(self):
        return self._bot.y

    @property
    def pos(self):
        return (self._bot.x, self._bot.y)

    @property
    def energy(self):
        return self._bot.energy

    @property
    def max_energy(self):
        return self._ctx.world.max_energy

    @property
    def task(self):
        t = self._bot.task
        return t.kind if t else None

    @property
    def task_done(self):
        t = self._bot.task
        return bool(t and t.done)

    def __repr__(self):
        return f"<Бот #{self.id} в ({self.x}, {self.y}), задача={self.task}, энергия={self.energy}>"


class OfficeAPI:
    """Объект `office` в коде игрока."""

    inbox = C.INBOX_POS
    outbox = C.OUTBOX_POS
    coffee = C.COFFEE_POS
    width = C.GRID_W
    height = C.GRID_H

    def __init__(self, ctx):
        self._ctx = ctx

    def tasks(self):
        """Список типов задач во «Входящих», по порядку."""
        w = self._ctx.world
        with w.lock:
            return [t.kind for t in w.inbox]

    def desks(self, kind=None):
        """Координаты столов (всех или заданного типа)."""
        w = self._ctx.world
        with w.lock:
            return [(d.x, d.y) for d in w.desks if kind is None or d.kind == kind]

    def desk_busy(self, x, y=None):
        if y is None:
            x, y = x
        w = self._ctx.world
        with w.lock:
            d = w.desk_at(x, y)
            return bool(d and d.user is not None)

    def bots(self):
        """Позиции всех ботов."""
        w = self._ctx.world
        with w.lock:
            return [(b.x, b.y) for b in w.bots]

    @property
    def bot_count(self):
        return len(self._ctx.world.bots)

    @property
    def money(self):
        return self._ctx.world.money

    @property
    def time(self):
        return self._ctx.world.tick / C.TICKS_PER_SEC


def _make_tracer(ctx):
    """Позволяет остановить даже бесконечный цикл без команд бота."""
    counter = [0]

    def local(frame, event, arg):
        if ctx.runner.gen != ctx.gen:
            raise StopScript()
        counter[0] += 1
        if counter[0] >= 3000:          # не даём пустому циклу съесть процессор
            counter[0] = 0
            time.sleep(0.002)
        return local

    def global_trace(frame, event, arg):
        if frame.f_code.co_filename in ctx.runner.filenames:
            return local
        return None

    return global_trace


class ScriptRunner:
    def __init__(self, world, log):
        self.world = world
        self.log = log
        self.gen = 0
        self.code_obj = None
        self.running = False
        self.threads = []
        self.name = None           # окно, которое запущено
        self.modules = {}          # другие окна: имя -> исходный код, их можно import
        self.filenames = {CODE_FILENAME: None}
        self._compiled = {}
        self._compile_lock = threading.Lock()

    def _log_error(self, text, line, script):
        if script is None:
            self.log(text, "error", line)
        else:
            self.log(text, "error", line, script)

    def start(self, source, modules=None, name=None):
        """Запустить код окна `name` на всех ботах. Код других окон из `modules`
        можно подключить в нём через `import имя_окна`."""
        self.stop(quiet=True)
        filename = script_filename(name)
        try:
            code_obj = compile(source, filename, "exec")
        except SyntaxError as e:
            where = f"«{name}», строка" if name else "строке"
            self._log_error(f"Синтаксическая ошибка в {where} {e.lineno}: {e.msg}", e.lineno, name)
            return False
        self.name = name
        self.modules = {k: v for k, v in (modules or {}).items() if k != name}
        self.filenames = {filename: name}
        self.filenames.update({script_filename(k): k for k in self.modules})
        self._compiled = {}
        self.code_obj = code_obj
        self.running = True
        self.world.reset_errors()
        for b in list(self.world.bots):
            self._spawn(b)
        self.log("▶ Программа запущена", "info")
        return True

    def stop(self, quiet=False):
        was = self.running
        self.gen += 1
        self.running = False
        self.world.cancel_all()
        for t in self.threads:
            t.join(0.3)
        self.threads = [t for t in self.threads if t.is_alive()]
        if was and not quiet:
            self.log("■ Программа остановлена", "info")

    def bot_added(self, bot):
        if self.running and self.code_obj is not None:
            self._spawn(bot)

    def _spawn(self, bot):
        ctx = RunContext(self, self.gen, bot)
        t = threading.Thread(target=self._run, args=(ctx, self.code_obj), daemon=True)
        self.threads.append(t)
        t.start()

    def _module_code(self, name):
        with self._compile_lock:
            if name not in self._compiled:
                self._compiled[name] = compile(self.modules[name], script_filename(name), "exec")
            return self._compiled[name]

    def _make_import(self, ns):
        """`import окно` в коде игрока: код другого окна выполняется для этого же бота."""
        loaded = {}
        real_import = builtins.__import__

        def player_import(name, globals=None, locals=None, fromlist=(), level=0):
            if level == 0 and name in self.modules:
                if name not in loaded:
                    mod = types.ModuleType(name)
                    mod.__dict__.update({k: ns[k] for k in ("__builtins__", "bot", "office", "print")})
                    loaded[name] = mod
                    try:
                        exec(self._module_code(name), mod.__dict__)
                    except BaseException:
                        del loaded[name]
                        raise
                return loaded[name]
            return real_import(name, globals, locals, fromlist, level)

        return player_import

    def _run(self, ctx, code_obj):
        bot = ctx.bot

        def bot_print(*args, sep=" ", end="\n", **_):
            if ctx.alive():
                self.log(f"[Бот {bot.id}] " + sep.join(str(a) for a in args), "print")

        own_builtins = dict(builtins.__dict__)
        ns = {
            "__builtins__": own_builtins,
            "__name__": "__bot__",
            "bot": BotAPI(ctx),
            "office": OfficeAPI(ctx),
            "print": bot_print,
        }
        own_builtins["__import__"] = self._make_import(ns)
        sys.settrace(_make_tracer(ctx))
        try:
            exec(code_obj, ns)
            if ctx.alive():
                self.log(f"Бот {bot.id}: программа закончилась", "info")
                self.world.say(bot, "Я всё!")
        except StopScript:
            pass
        except Exception as e:  # ошибка в коде игрока
            if ctx.alive():
                if isinstance(e, SyntaxError) and e.filename in self.filenames:
                    script, line = self.filenames[e.filename], e.lineno
                else:
                    frames = [f for f in traceback.extract_tb(e.__traceback__) if f.filename in self.filenames]
                    script = self.filenames[frames[-1].filename] if frames else self.name
                    line = frames[-1].lineno if frames else None
                where = f"строка {line}" if line else "?"
                if script is not None and script != self.name:
                    where = f"«{script}», {where}"
                self._log_error(f"Бот {bot.id}: ошибка ({where}) {type(e).__name__}: {e}", line, script)
                self.world.set_error(bot)
        finally:
            sys.settrace(None)
