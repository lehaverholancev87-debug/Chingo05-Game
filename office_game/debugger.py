"""Пошаговое выполнение кода ботов: пауза, шаг, продолжить и подсветка текущей строки.

Логика живёт в ScriptRunner (scripting.py): трассировка в потоке каждого бота
запоминает его строку (runner.current_line) и на паузе держит бота на границе строк.
Debugger — удобная обёртка для интерфейса: какой бот «в фокусе», снимок состояния
на кадр, раскраска окон кода. DebugBar — маленькая панель с кнопками для версии
на Tkinter, она лежит отдельно в debugbar.py: Qt-версии Tkinter не нужен.

Как подключить в ui.py (App)
----------------------------
1. Создать один отладчик на игру, рядом с runner:

       from .debugbar import DebugBar
       from .debugger import Debugger
       self.debugger = Debugger(self.runner, self.world)

   После «Новой игры»/загрузки, когда self.world и self.runner заменяются,
   создать Debugger заново (или присвоить debugger.runner / debugger.world).

2. Одна общая панель DebugBar — в шапке главного окна кода (CodeWindow «main»)
   или в нижней панели под офисом; по одной на окно тоже можно, все они смотрят
   на один Debugger:

       self.debug_bar = DebugBar(parent, self.debugger, on_select_bot=self._focus_bot)
       self.debug_bar.pack(fill="x")

   on_select_bot(bot_id) вызывается, когда игрок выбрал бота (можно подсветить
   его в офисе). Выбранный бот хранится в debugger.selected_bot.

3. Игровой цикл (App.loop): мир тикает, только если отладчик разрешает —
   иначе боты встанут на паузе, а таймеры их команд будут идти дальше:

       while self.acc >= C.TICK_MS:
           if self.debugger.world_should_tick():
               self.world.step()
           self.acc -= C.TICK_MS

   (world_should_tick() == False, только пока есть пауза, программа запущена
   и не идёт шаг. На время шага мир тикает, чтобы бот мог доделать bot.move и т.п.)

4. Каждый кадр (или каждый 2–3-й):

       st = self.debugger.poll()
       self.debugger.apply(st, {name: cw.editor for name, cw in self.scripts.items()})
       self.debug_bar.refresh(st)

   apply() подсвечивает строку выбранного бота в окне, чей скрипт сейчас
   выполняется (окно определяется по имени: st.script — имя окна кода, ключ
   self.scripts), снимает подсветку в остальных и на паузе прокручивает к строке.
   Если запуск безымянный (name=None), st.script is None — передайте
   {None: editor}. Подсветка обновляется дёшево: повтор той же строки ничего
   не перерисовывает.

5. Горячие клавиши (по желанию): F6 — debugger.toggle(), F10 — debugger.step().
   Кнопка «■ Стоп» и «▶ Запустить» работают как раньше: runner.stop() будит
   и завершает ботов, стоящих на паузе. Пауза переживает перезапуск: можно
   нажать «Пауза», затем «Запустить» и пройти программу с первой строки.
"""

from dataclasses import dataclass

from .i18n import tr


def __getattr__(name):
    """debugger.DebugBar по-прежнему работает, но Tkinter загружается только с ней."""
    if name == "DebugBar":
        from .debugbar import DebugBar
        return DebugBar
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


@dataclass(frozen=True)
class DebugState:
    """Снимок отладчика на один кадр."""
    running: bool          # программа запущена
    paused: bool           # пауза включена
    stepping: bool         # идёт шаг
    bot_id: object         # бот в фокусе (или None, если ботов нет)
    script: object         # окно, где он сейчас (имя или None)
    line: object           # номер строки или None
    waiting: bool          # бот стоит перед этой строкой и ждёт шага
    bot_ids: tuple         # все боты по порядку


class Debugger:
    def __init__(self, runner, world=None):
        self.runner = runner
        self.world = world if world is not None else runner.world
        self.selected_bot = None    # id бота, за которым следит редактор (None — первый)
        self._shown = {}            # окно -> строка, подсвеченная в нём сейчас

    # ------------------------------------------------------------ управление
    @property
    def paused(self):
        return self.runner.paused

    def pause(self):
        self.runner.pause()

    def resume(self):
        self.runner.resume()

    def toggle(self):
        if self.paused:
            self.resume()
        else:
            self.pause()

    def step(self):
        """Выполнить одну строку кода бота в фокусе. Если паузы не было, просто ставит
        паузу (боты встанут на ближайшей строке). Возвращает True, если шаг начат."""
        if not self.paused:
            self.pause()
            return False
        bot = self.bot_id()
        return bot is not None and self.runner.step(bot)

    def world_should_tick(self):
        """False, пока пауза и программа запущена (и не идёт шаг): UI пропускает world.step()."""
        return self.runner.world_should_tick()

    # --------------------------------------------------------------- состояние
    def bot_ids(self):
        return tuple(b.id for b in list(self.world.bots))

    def bot_id(self):
        """Бот в фокусе: выбранный, а если его нет — первый."""
        ids = self.bot_ids()
        if self.selected_bot in ids:
            return self.selected_bot
        return ids[0] if ids else None

    def select(self, bot_id):
        self.selected_bot = bot_id

    def poll(self):
        r = self.runner
        bot = self.bot_id()
        where = r.current_line(bot) if bot is not None and r.running else None
        script, line = where if where else (None, None)
        return DebugState(
            running=r.running, paused=r.paused, stepping=r.stepping, bot_id=bot,
            script=script, line=line, waiting=bot is not None and r.is_waiting(bot),
            bot_ids=self.bot_ids(),
        )

    def apply(self, state, editors):
        """Подсветить строку бота в фокусе в редакторе его окна, убрать в остальных.
        editors: {имя окна: CodeEditor}."""
        for name, ed in editors.items():
            line = state.line if (state.line is not None and name == state.script) else None
            key = (line, state.paused)
            if self._shown.get(name) != key or ed.exec_line != line:
                self._shown[name] = key
                # прокручиваем к строке только при её смене на паузе, чтобы не мешать
                # игроку листать код, пока бот стоит
                ed.set_exec_line(line, see=line is not None and state.paused)


def where_text(state):
    """«Бот 2 · main:14» для подписи; пусто, если показывать нечего."""
    if state.bot_id is None:
        return tr("Нет ботов")
    if not state.running:
        return tr("Бот {n} · не запущен", n=state.bot_id)
    if state.line is None:
        return tr("Бот {n} · закончил", n=state.bot_id)
    name = state.script if state.script is not None else tr("код")
    return tr("Бот {n} · {name}:{line}", n=state.bot_id, name=name, line=state.line)
