"""Запуск программы игрока: у каждого бота свой поток с объектами bot и office."""

import ast
import builtins
import sys
import threading
import time
import traceback
import types

from . import config as C
from . import explain, lessons
from .engine import StopScript
from .i18n import tr

CODE_FILENAME = "<ваш код>"


def script_filename(name):
    """Имя «файла» для кода окна: по нему находим, в каком окне ошибка."""
    return CODE_FILENAME if name is None else f"<{name}>"

# --- потоки ботов и интерфейс делят один интерпретатор (GIL) ---
SLICE_S = 0.001             # столько бот считает подряд, потом отдыхает
REST_S = 0.002              # отдых: пустой цикл не съедает процессор
CLOCK_LINES = 16            # раз в столько строк бот смотрит на часы
UI_WAIT_S = 0.03            # дольше этого бот не ждёт, пока интерфейс занят кадром
TURN_WAIT_S = 0.05          # столько бот ждёт очереди считать; дольше — считает без очереди
SOON_S = 0.005              # столько ждём интерфейс, который обещал проснуться; не проснулся — считаем дальше
GRACE_S = 0.002             # столько считает, если не дождался: программа не стоит и при медленных кадрах

DIRECTIONS = {
    "up": (0, -1), "down": (0, 1), "left": (-1, 0), "right": (1, 0),
    "вверх": (0, -1), "вниз": (0, 1), "влево": (-1, 0), "вправо": (1, 0),
}


def _with_original(why, original):
    """Объяснение простыми словами и рядом текст Python; без объяснения — только текст Python."""
    return f"{why}  [Python: {original}]" if why else original


class RunContext:
    """Связывает поток бота с конкретным запуском программы."""

    def __init__(self, runner, gen, bot):
        self.runner = runner
        self.world = runner.world
        self.gen = gen
        self.bot = bot
        self.until = time.perf_counter() + SLICE_S      # до какого времени считать без отдыха
        self.grace = 0.0            # до какого времени не обращать внимания на занятый интерфейс
        self.has_turn = False       # держит runner._turn
        self.thread = None          # номер потока бота (threading.get_ident)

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
        cmd = ctx.world.submit(self._bot, name, args, alive=ctx.alive, where=ctx.runner.current_line(self._bot.id))
        ctx.runner._end_turn(ctx)
        while not cmd.event.wait(1.0):      # остановка будит сама (cancel_all), это на всякий случай
            ctx.check()
        ctx.check()
        ctx.until = time.perf_counter() + SLICE_S       # пока ждал команду, уже отдохнул
        return cmd.result

    # --- действия ---
    def move(self, direction, steps=1):
        """steps: сколько шагов сделать. Дошёл до стены раньше — остановился там, вернул False."""
        d = DIRECTIONS.get(str(direction).lower())
        if d is None:
            raise ValueError(tr('Неизвестное направление {direction!r}. '
                                'Используйте "up", "down", "left" или "right"', direction=direction))
        b, n = self._bot, int(steps)
        room = max((C.GRID_W - 1 - b.x) * d[0], -b.x * d[0], (C.GRID_H - 1 - b.y) * d[1], -b.y * d[1])
        if n > 1 and room == 0:
            return False                # длинный ход от стены: идти некуда, но это не ошибка
        for _ in range(n if n == 1 else min(n, room)):
            if not self._act("move", d):
                return False
        return n <= room

    def go_to(self, x, y=None):
        if y is None:              # можно передать кортеж: bot.go_to(office.inbox)
            x, y = x
        if not self._ctx.world.has("gps"):
            raise PermissionError(tr("bot.go_to() требует улучшение «Навигатор GPS» (вкладка «Магазин»)"))
        x, y = int(x), int(y)
        if not (0 <= x < C.GRID_W and 0 <= y < C.GRID_H):
            raise ValueError(tr("Клетка ({x}, {y}) за пределами офиса", x=x, y=y))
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
            raise ValueError(tr("Неизвестный тип задачи {kind!r}. Есть: {kinds}", kind=kind,
                                kinds=", ".join(C.TASK_TYPES)))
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
        self._ctx.world.bot_say(self._bot, str(text))      # __str__ игрока выполняем до world.lock

    def find_desk(self, kind=None):
        if not self._ctx.world.has("scanner"):
            raise PermissionError(tr("bot.find_desk() требует улучшение «Сканер столов» (вкладка «Магазин»)"))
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
        return tr("<Бот #{id} в ({x}, {y}), задача={task}, энергия={energy}>", id=self.id, x=self.x, y=self.y,
                  task=self.task, energy=self.energy)


class OfficeAPI:
    """Объект `office` в коде игрока."""

    width = C.GRID_W
    height = C.GRID_H

    def __init__(self, ctx):
        self._ctx = ctx

    @property
    def inbox(self):
        return self._ctx.world.inbox_pos

    @property
    def inboxes(self):
        """Координаты всех лотков «Входящих»: задачи в них общие."""
        return list(self._ctx.world.inboxes)

    @property
    def outbox(self):
        return self._ctx.world.outbox_pos

    @property
    def coffee(self):
        return self._ctx.world.coffee_pos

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


# --- слежение за кодом игрока ---
# Python 3.12+: sys.monitoring включает события только в коде игрока. sys.settrace в любом потоке
# включает их во всей программе: пока боты работают, код интерфейса идёт в 2–3 раза медленнее.
# Останавливать и придерживать бота хватает на повторах цикла и на выходе из функций: без них
# программа долго не считает. События на каждой строке нужны только на паузе.
_watched = {}               # поток бота -> его RunContext
_tool = None                # номер инструмента sys.monitoring; None — работаем через sys.settrace


def _on_jump(code, offset, dest, ident=threading.get_ident, clock=time.perf_counter):
    """Повтор цикла. Вызывается на каждом круге: держим как можно короче."""
    if dest > offset:
        return sys.monitoring.DISABLE       # прыжок вперёд — не цикл
    ctx = _watched.get(ident())
    if ctx is None:
        return
    runner = ctx.runner
    if runner.gen != ctx.gen:
        raise StopScript()
    if runner.paused and dest < offset and _line_at(code, offset) == _line_at(code, dest):
        runner._gate(ctx)                   # цикл в одну строку: события новой строки в нём нет
    now = clock()
    if now >= ctx.until or (runner.ui_busy and now >= ctx.grace) or 0 <= now - runner._ui_at < SOON_S:
        runner._rest(ctx)


def _on_leave(code, offset, _value):
    """Выход из функции или yield: так останавливаются рекурсия и бесконечные генераторы."""
    _on_jump(code, offset, offset)


def _on_line(code, _line):
    ctx = _watched.get(threading.get_ident())
    if ctx is not None and ctx.runner.paused:
        ctx.runner._gate(ctx)


def _on_start(code, _offset):
    ctx = _watched.get(threading.get_ident())
    if ctx is not None:
        ctx.runner._lines.setdefault(ctx.bot.id, sys._getframe(1))


def _line_at(code, offset):
    return next((line for start, end, line in code.co_lines() if start <= offset < end), None)


def _start_monitoring():
    """Занять номер в sys.monitoring. False: Python старше 3.12 или все номера заняты."""
    global _tool
    mon = getattr(sys, "monitoring", None)
    if mon is None or _tool is not None:
        return _tool is not None
    tool = next((n for n in (4, 3, 5) if mon.get_tool(n) is None), None)    # 0–2: отладчик, coverage, профилировщик
    if tool is None:
        return False
    mon.use_tool_id(tool, "bot-office")
    ev = mon.events
    for event, fn in ((ev.JUMP, _on_jump), (ev.PY_RETURN, _on_leave), (ev.PY_YIELD, _on_leave),
                      (ev.LINE, _on_line), (ev.PY_START, _on_start)):
        mon.register_callback(tool, event, fn)
    _tool = tool
    return True


def _nested(code):
    """Код модуля и всего, что в нём объявлено: функций, классов, lambda."""
    out = [code]
    for c in out:
        out += [k for k in c.co_consts if isinstance(k, types.CodeType)]
    return out


def _make_tracer(ctx):
    """То же для Python 3.10 и 3.11. Трассировка кода игрока в потоке бота:
    - останавливает даже бесконечный цикл без команд бота;
    - помнит самый глубокий кадр кода игрока (runner.current_line берёт из него
      f_lineno, так что на каждой строке писать ничего не нужно);
    - на границе строк держит бота, пока отладчик стоит на паузе.
    Функция `local` вызывается на каждой строке: держим её как можно короче."""
    runner = ctx.runner
    filenames = runner.filenames
    lines = runner._lines
    bot_id = ctx.bot.id
    gen = ctx.gen
    clock = time.perf_counter
    count = 0

    def local(frame, event, arg):
        nonlocal count
        if runner.gen != gen:
            raise StopScript()
        if runner.paused and event == "line":
            runner._gate(ctx)
        elif event == "return":
            back = frame.f_back       # вернулись в код игрока: показываем строку вызова
            if back is not None and back.f_code.co_filename in filenames:
                lines[bot_id] = back
        count += 1
        if count >= CLOCK_LINES or runner.ui_busy:
            count = 0
            now = clock()
            if now >= ctx.until or (runner.ui_busy and now >= ctx.grace) \
                    or 0 <= now - runner._ui_at < SOON_S:
                runner._rest(ctx)
        return local

    def global_trace(frame, event, arg):
        if frame.f_code.co_filename in filenames:
            lines[bot_id] = frame       # вошли в функцию (или модуль) игрока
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
        self.own = {}              # id бота -> (окно, код): боты со своей программой
        self.modules = {}          # другие окна: имя -> исходный код, их можно import
        self.filenames = {CODE_FILENAME: None}
        self._compiled = {}
        self._compile_lock = threading.Lock()
        self.ui_busy = False           # см. ui_begin
        self._ui_free = threading.Event()
        self._ui_at = 0.0              # когда интерфейс собирался проснуться
        self._turn = threading.Lock()  # чья очередь считать, см. _rest
        # --- пошаговое выполнение (см. office_game/debugger.py) ---
        self._lines = {}               # id бота -> кадр кода игрока, см. current_line
        self._codes = []               # весь код запуска: на паузе в нём включаем события строк
        self._dbg = threading.Condition()
        self.paused = False            # на паузе боты ждут на границе строк
        self._waiting = set()          # id ботов, которые стоят на паузе прямо сейчас
        self._step_bot = None          # id бота, которому разрешён один шаг
        self._step_state = None        # None | "go" (ждёт старта) | "run" (выполняет строку)
        self._alive = {}               # id бота -> RunContext его живого потока

    # ------------------------------------------------------ уступаем интерфейсу
    def ui_begin(self):
        """Интерфейс занят (рисует кадр, отвечает мыши): боты ждут на границе строк."""
        self._ui_free.clear()
        self.ui_busy = True

    def ui_end(self, wake_at=0.0):
        """Интерфейсу нечего делать: очередь ботов. wake_at (по perf_counter) — когда он проснётся сам:
        к этому времени боты замолчат, иначе он ждал бы, пока кто-нибудь из них отдаст интерпретатор."""
        self._ui_at = wake_at
        self.ui_busy = False
        self._ui_free.set()

    def _end_turn(self, ctx):
        if ctx.has_turn:
            ctx.has_turn = False
            self._turn.release()

    def _rest(self, ctx):
        """Из потока бота: передышка между порциями счёта. Долгие расчёты боты ведут по очереди:
        иначе интерфейс, проснувшись, ждал бы интерпретатор вместе со всеми."""
        self._end_turn(ctx)
        now = time.perf_counter
        if not self.ui_busy:
            time.sleep(REST_S)
        if 0 <= now() - self._ui_at < SOON_S:
            time.sleep(0.001)
        if self.ui_busy and not self._ui_free.wait(UI_WAIT_S):
            ctx.grace = now() + GRACE_S
        ctx.has_turn = self._turn.acquire(timeout=TURN_WAIT_S)
        ctx.until = now() + SLICE_S

    # ------------------------------------------------------ слежение за кодом
    def _watch(self, code):
        """Включить события в коде игрока до его запуска. Возвращает этот же код."""
        if _start_monitoring():
            codes = _nested(code)
            with self._dbg:                     # чтобы пауза не проскочила мимо нового окна
                self._codes += codes
                self._line_events(codes)
        return code

    def _line_events(self, codes):
        """Под _dbg: события каждой строки нужны только на паузе, остальные — всегда."""
        if _tool is None:
            return
        ev = sys.monitoring.events
        events = ev.JUMP | ev.PY_RETURN | ev.PY_YIELD | ev.PY_START | (ev.LINE if self.paused else 0)
        for code in codes:
            sys.monitoring.set_local_events(_tool, code, events)

    # ------------------------------------------------------ отладка: API
    def current_line(self, bot_id):
        """(окно, строка), которую бот `bot_id` выполняет сейчас, или None.
        Окно — имя окна кода (None у безымянного запуска)."""
        ctx = self._alive.get(bot_id)
        if ctx is None:
            return None
        frame = self._lines.get(bot_id)         # settrace: самый глубокий кадр, monitoring: кадр модуля
        if frame is None:
            return None
        if _tool is not None:
            ident = ctx.thread
            f = sys._getframe() if ident == threading.get_ident() else sys._current_frames().get(ident)
            while f is not None and f.f_code.co_filename not in self.filenames:
                f = f.f_back
            frame = f or frame
        return self.filenames.get(frame.f_code.co_filename), frame.f_lineno

    def is_waiting(self, bot_id):
        """Бот стоит на паузе на границе строки (ещё не выполнил current_line)."""
        return bot_id in self._waiting

    def pause(self):
        """Поставить ботов на паузу: каждый остановится перед следующей строкой своего кода."""
        with self._dbg:
            self.paused = True
            self._line_events(self._codes)

    def resume(self):
        """Снять паузу: все боты продолжают работу."""
        with self._dbg:
            self.paused = False
            self._step_bot = self._step_state = None
            self._line_events(self._codes)
            self._dbg.notify_all()

    def step(self, bot_id):
        """На паузе: дать боту `bot_id` выполнить одну строку и снова остановиться.
        Если бот сейчас внутри команды (bot.move и т.п.), он доделает её и встанет
        на следующей строке. Пока шаг не закончен, stepping == True и мир должен тикать.
        Вернёт False, если шаг сделать нельзя (нет паузы или бот не работает)."""
        with self._dbg:
            if not self.paused or not self._bot_alive(bot_id):
                return False
            self._step_bot = bot_id
            self._step_state = "go"
            self._dbg.notify_all()
            return True

    @property
    def stepping(self):
        """Идёт шаг: бот ещё не дошёл до следующей строки."""
        if self._step_state is None:
            return False
        if not self._bot_alive(self._step_bot):     # программа бота кончилась посреди шага
            with self._dbg:
                self._step_bot = self._step_state = None
            return False
        return True

    def world_should_tick(self):
        """Должен ли игровой цикл крутить мир (world.step): нет, пока стоим на паузе
        и не идёт шаг. Без запущенной программы пауза мир не держит."""
        return not (self.paused and self.running) or self.stepping

    def _bot_alive(self, bot_id):
        return bot_id in self._alive

    def _gate(self, ctx):
        """Вызывается из потока бота на каждой строке, пока paused == True."""
        me = ctx.bot.id
        with self._dbg:
            if self._step_bot == me and self._step_state is not None:
                self._step_bot = self._step_state = None   # шаг сделан: дошли до новой строки
            self._waiting.add(me)
            try:
                while self.paused:
                    if self.gen != ctx.gen:
                        raise StopScript()
                    if self._step_bot == me and self._step_state == "go":
                        self._step_state = "run"
                        return
                    self._dbg.wait(0.1)
            finally:
                self._waiting.discard(me)
        if self.gen != ctx.gen:
            raise StopScript()

    def _log_error(self, text, line, script):
        if script is None:
            self.log(text, "error", line)
        else:
            self.log(text, "error", line, script)

    def start(self, source, modules=None, name=None, own=None):
        """Запустить код окна `name` на всех ботах. Код других окон из `modules`
        можно подключить в нём через `import имя_окна`.
        own: {id бота: имя окна из modules} — эти боты выполняют код своего окна."""
        self.stop(quiet=True)
        filename = script_filename(name)
        modules, compiled = modules or {}, {}
        sources = {name: source, **{n: modules[n] for n in (own or {}).values() if n != name}}
        for n, src in sources.items():
            try:
                compiled[n] = compile(src, script_filename(n), "exec")
            except SyntaxError as e:
                text = "Синтаксическая ошибка в «{name}», строка {line}: {msg}" if n else \
                    "Синтаксическая ошибка в строке {line}: {msg}"
                msg = _with_original(explain.syntax(e), e.msg)
                self._log_error(tr(text, name=n, line=e.lineno, msg=msg), e.lineno, n)
                return False
            locked = lessons.problem(self.world, src)
            if locked:
                text = "«{name}», строка {line}: {text}" if n else "Строка {line}: {text}"
                self._log_error(tr(text, name=n, line=locked[0], text=locked[1]), locked[0], n)
                return False
        self.name = name
        self.own = {bot_id: (n, compiled[n]) for bot_id, n in (own or {}).items()}
        self.modules = dict(modules)
        self.filenames = {filename: name}
        self.filenames.update({script_filename(k): k for k in self.modules})
        self._compiled = {}
        self._codes = []
        for code in compiled.values():
            self._watch(code)
        self.code_obj = compiled[name]
        self.running = True
        self.world.reset_errors()
        if not self.world.has("sensors"):       # без датчиков бот не знает, где он: начинает со своего места
            self.world.bots_home()
        for b in list(self.world.bots):
            self._spawn(b)
        self.log(tr("▶ Программа запущена"), "info")
        for n, src in sources.items():
            for line, command in explain.missing_calls(ast.parse(src), {"bot": BotAPI, "office": OfficeAPI}):
                text = "«{name}», строка {line}: {text}" if n else "Строка {line}: {text}"
                self.log(tr(text, name=n, line=line, text=tr(
                    "{command} без скобок ничего не делает. Нужны скобки: {command}()", command=command)), "warn")
        return True

    def stop(self, quiet=False):
        was = self.running
        with self._dbg:              # будим ботов, стоящих на паузе: они увидят новый gen
            self.gen += 1
            self.running = False
            self._step_bot = self._step_state = None
            self._alive.clear()
            self._lines.clear()
            self._dbg.notify_all()
        self._ui_free.set()          # и тех, кто уступил интерфейсу
        self.world.cancel_all()
        for t in self.threads:
            t.join(0.3)
        self.threads = [t for t in self.threads if t.is_alive()]
        if was and not quiet:
            self.log(tr("■ Программа остановлена"), "info")

    def bot_added(self, bot):
        if self.running and self.code_obj is not None:
            self._spawn(bot)

    def _spawn(self, bot):
        ctx = RunContext(self, self.gen, bot)
        self._alive[bot.id] = ctx
        name, code_obj = self.own.get(bot.id, (self.name, self.code_obj))
        t = threading.Thread(target=self._run, args=(ctx, name, code_obj), daemon=True)
        self.threads.append(t)
        t.start()

    def _module_code(self, name):
        with self._compile_lock:
            if name not in self._compiled:
                locked = lessons.problem(self.world, self.modules[name])
                if locked:
                    raise PermissionError(tr("окно «{name}», строка {line}: {text}", name=name,
                                             line=locked[0], text=locked[1]))
                self._compiled[name] = self._watch(compile(self.modules[name], script_filename(name), "exec"))
            return self._compiled[name]

    def _make_import(self, ns, own_name):
        """`import окно` в коде игрока: код другого окна выполняется для этого же бота."""
        loaded = {}
        real_import = builtins.__import__

        def player_import(name, globals=None, locals=None, fromlist=(), level=0):
            if level == 0 and name in self.modules and name != own_name:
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

    def _run(self, ctx, name, code_obj):
        bot = ctx.bot

        def bot_print(*args, sep=" ", end="\n", **_):
            if ctx.alive():
                self.log(tr("[Бот {id}] ", id=bot.id) + sep.join(str(a) for a in args), "print")

        own_builtins = dict(builtins.__dict__)
        ns = {
            "__builtins__": own_builtins,
            "__name__": "__bot__",
            "bot": BotAPI(ctx),
            "office": OfficeAPI(ctx),
            "print": bot_print,
        }
        own_builtins["__import__"] = self._make_import(ns, name)
        if _tool is None:
            sys.settrace(_make_tracer(ctx))
        else:
            ctx.thread = threading.get_ident()
            _watched[ctx.thread] = ctx
        try:
            exec(code_obj, ns)
            if ctx.alive():
                self.log(tr("Бот {id}: программа закончилась", id=bot.id), "info")
                self.world.say(bot, tr("Я всё!"))
        except StopScript:
            pass
        except Exception as e:  # ошибка в коде игрока
            if ctx.alive():
                if isinstance(e, SyntaxError) and e.filename in self.filenames:
                    script, line = self.filenames[e.filename], e.lineno
                else:
                    frames = [f for f in traceback.extract_tb(e.__traceback__) if f.filename in self.filenames]
                    script = self.filenames[frames[-1].filename] if frames else name
                    line = frames[-1].lineno if frames else None
                where = tr("строка {line}", line=line) if line else "?"
                if script is not None and script != self.name:
                    where = tr("«{name}», {where}", name=script, where=where)
                original = f"{type(e).__name__}: {e.msg if isinstance(e, SyntaxError) else e}"
                why = explain.syntax(e) if isinstance(e, SyntaxError) else explain.runtime(
                    e, {"bot": ns["bot"], "office": ns["office"]}, DIRECTIONS, [k for k in ns if k.isidentifier()])
                self._log_error(tr("Бот {id}: ошибка ({where}) {error}", id=bot.id, where=where,
                                   error=_with_original(why, original)), line, script)
                self.world.set_error(bot)
        finally:
            if _tool is None:
                sys.settrace(None)
            else:
                _watched.pop(ctx.thread, None)
            self._end_turn(ctx)
            with self._dbg:
                if self._alive.get(bot.id) is ctx:
                    del self._alive[bot.id]
                    self._lines.pop(bot.id, None)
