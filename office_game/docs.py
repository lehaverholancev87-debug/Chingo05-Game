"""Стартовый код и справка, привязанная к прогрессу.

Справка состоит из разделов SECTIONS. Каждый раздел — словарь:

    {
        "id":      "go_to",                 # уникальный, стабильный (хранится в сохранении)
        "title":   "Навигатор: bot.go_to",  # строка в левом списке
        "summary": "Дойти до клетки ...",   # одна строка: подзаголовок / подсказка
        "unlock":  None | "gps" | 1 | "quest:first",
        "body":    [блоки],
    }

`unlock`:
    None            открыт всегда;
    str             ключ улучшения из config.UPGRADES (открыт при уровне > 0);
    int             индекс ранга из config.RANKS (открыт при world.rank_index >= N);
    "quest:<id>"    открыт, когда задание <id> выполнено (world.quests.done).

Блоки тела — кортежи (тип, содержимое):
    ("p", "текст")             абзац обычного текста;
    ("code", "код Python")     пример кода: моноширинный шрифт на фоне редактора;
                               каждый пример компилируется (проверяется тестом);
    ("list", ["...", "..."])   маркированный список.

API
    help_sections(world) -> list[dict]
        Копии разделов с полями "locked" (bool), "unlock_hint" (str, пусто если
        открыт) и "new" (bool: открыт, но ещё не просмотрен — см. ниже). Чтобы
        получить "new", передайте seen_ids: help_sections(world, seen_ids).
    is_new(section_id, seen_ids) -> bool
        True, если раздел ЗАКРЫВАЕТСЯ прогрессом (unlock не None) и его id нет в
        seen_ids. Разделы, открытые с самого начала, «новыми» не считаются,
        иначе точка на вкладке горела бы у каждого нового игрока.
        Состояние замка is_new не проверяет — для этого newly_unlocked().
    newly_unlocked(world, seen_ids) -> list[str]
        id разделов, которые уже открыты и при этом is_new(): именно они дают
        бейдж «новое» и точку на вкладке «Справка».
    section_text(section) -> str, HELP_TEXT
        Тот же текст простыми строками (запасной вариант без разметки).

Сохранение: UI хранит просмотренные id в сохранении под ключом "help_seen"
(список строк), например save["help_seen"] = sorted(self.help_seen). При загрузке
неизвестные id просто игнорируются (is_new их не встретит).

Как ui.py рисует справку (окно «Справка», ui._build_help):
  * Слева — список заголовков разделов в порядке SECTIONS.
      - Открытый раздел: T.TEXT, выбранный подсвечен фоном T.ACCENT_SOFT (или
        аналогом из theme.py).
      - Закрытый (locked): заголовок приглушён (T.MUTED), перед ним глиф замка
        «🔒» (или «⚿»), под заголовком мелко unlock_hint. Клик по нему
        показывает справа заголовок, summary и unlock_hint, но не тело.
      - Новый (new): справа от заголовка бейдж «новое» цветом T.ACCENT
        (текст T.ON_ACCENT/белый на T.ACCENT или акцентный текст на светлом фоне).
  * Справа — выбранный раздел: заголовок (T.FAMILY_SEMI, крупно), summary
    приглушённым цветом, затем блоки:
      - "p": обычный текст T.TEXT, перенос по словам;
      - "list": строки с маркером «•» и отступом;
      - "code": моноширинный шрифт (self.mono), цвет T.EDITOR["fg"] (при желании —
        подсветка синтаксиса цветами T.EDITOR), фон T.EDITOR["gutter_bg"]
        (= T.SURFACE_ALT; сам T.EDITOR["bg"] белый и сливается с окном), поля
        T.SP3, отступ сверху/снизу. Удобно: tk.Text с tag_configure для "code"
        (lmargin1/lmargin2/rmargin + background).
  * Открытие раздела (клик или выбор по умолчанию при открытии окна) добавляет
    его id в help_seen — бейдж «новое» пропадает.
  * На кнопке/вкладке «Справка» в навигации — точка (как у «Заданий»), пока
    newly_unlocked(world, help_seen) не пуст. Проверять удобно там же, где
    обновляется точка заданий (раз в тик UI) — функция дешёвая.
"""

from . import config as C

DEFAULT_CODE = '''# Этот код выполняет КАЖДЫЙ бот одновременно.
# Переменная bot — это сам бот, office — офис.
# Запуск: кнопка ▶ в заголовке этого окна (или Ctrl+Enter).  Стоп: ■.

def walk(x, y):
    """Простая ходьба: сначала по горизонтали, потом по вертикали."""
    while bot.x < x:
        bot.move("right")
    while bot.x > x:
        bot.move("left")
    while bot.y < y:
        bot.move("down")
    while bot.y > y:
        bot.move("up")


while True:
    # 1. Идём ко «Входящим» и берём задачу
    walk(*office.inbox)
    if not bot.take():
        bot.wait(0.5)          # задач нет, немного ждём
        continue

    # 2. Идём к столу нужного типа и работаем
    desk = office.desks(bot.task)[0]
    walk(*desk)
    while not bot.work():      # стол занят: ждём своей очереди
        bot.wait(0.3)

    # 3. Несём результат в «Отправку» и получаем деньги
    walk(*office.outbox)
    money = bot.deliver()
    print("Заработал", money)
'''


def _task_rows():
    rows = []
    for kind, t in C.TASK_TYPES.items():
        rows.append(f'"{kind}" — {t["name"]}, ${t["reward"]}')
    return rows


_TIRED = str(C.TIRED_FACTOR).rstrip("0").rstrip(".")

SECTIONS = [
    {
        "id": "basics",
        "title": "Как это работает",
        "summary": "Боты выполняют вашу программу на Python. Ваша задача — написать её.",
        "unlock": None,
        "body": [
            ("p", "Вы управляете офисом, но сами ничего не делаете: работают боты, а вы пишете "
                  "им программу. Задачи приходят во «Входящие» (лоток слева). Бот должен взять "
                  "задачу, выполнить её за столом нужного типа и сдать в «Отправку» (лоток справа)."),
            ("p", "Одна и та же программа запускается на КАЖДОМ боте одновременно. В ней есть две "
                  "готовые переменные: bot — этот бот, office — весь офис. Чтобы боты вели себя "
                  "по-разному, используйте bot.id (1, 2, 3...)."),
            ("list", [
                "Запуск: кнопка ▶ в заголовке окна кода или Ctrl+Enter.",
                "Стоп: кнопка ■. Боты бросают текущее действие.",
                "Ошибка в коде останавливает бота, а строка с ошибкой и текст появятся в окне «Вывод».",
            ]),
            ("p", "Чем быстрее задачу сдали после появления, тем больше денег: за первую половину "
                  "срока ×1.5 (БЫСТРО!), в срок ×1.0, с опозданием меньше, вплоть до ×0.4. "
                  f"Каждый новый ранг даёт +{int(C.RANK_BONUS * 100)}% к доходу."),
            ("p", f"Координаты: x растёт вправо (0..{C.GRID_W - 1}), y растёт вниз (0..{C.GRID_H - 1}). "
                  "Наведите мышь на клетку, чтобы увидеть её координаты."),
            ("code", 'bot.say("Я бот номер " + str(bot.id))'),
        ],
    },
    {
        "id": "windows",
        "title": "Окна кода и import",
        "summary": "Несколько окон кода; код из одного окна подключается в другом через import.",
        "unlock": None,
        "body": [
            ("p", "Кнопка «＋ Окно кода» (или Ctrl+N) открывает новое окно со своим кодом. "
                  "Кнопка ▶ в заголовке окна запускает на всех ботах код ИМЕННО ЭТОГО окна, "
                  "■ останавливает."),
            ("p", "Код из других окон подключается как модуль по имени окна. Двойной щелчок по "
                  "названию окна переименовывает его (имя окна = имя модуля). Все окна кода "
                  "открываются из меню «Окна»."),
            ("code", "import код2\nкод2.привет()"),
            ("p", "Вывод print() попадает в окно «Вывод» (клавиша O)."),
        ],
    },
    {
        "id": "movement",
        "title": "Движение",
        "summary": "bot.move(направление), координаты бота bot.x, bot.y, bot.pos.",
        "unlock": None,
        "body": [
            ("p", 'bot.move("up" | "down" | "left" | "right") — сделать шаг. Можно и по-русски: '
                  '"вверх", "вниз", "влево", "вправо". Возвращает False, если впереди стена.'),
            ("list", [
                "bot.x, bot.y — координаты бота;",
                "bot.pos — то же кортежем (x, y);",
                "bot.id — номер бота.",
            ]),
            ("p", "Простая ходьба до клетки — сначала по горизонтали, потом по вертикали:"),
            ("code", 'def walk(x, y):\n'
                     '    while bot.x < x:\n'
                     '        bot.move("right")\n'
                     '    while bot.x > x:\n'
                     '        bot.move("left")\n'
                     '    while bot.y < y:\n'
                     '        bot.move("down")\n'
                     '    while bot.y > y:\n'
                     '        bot.move("up")\n'
                     '\n'
                     'walk(*office.inbox)'),
        ],
    },
    {
        "id": "tasks",
        "title": "Задачи: взять, сделать, сдать",
        "summary": "bot.take(), bot.work(), bot.deliver() и типы задач.",
        "unlock": None,
        "body": [
            ("list", [
                "bot.take() — взять первую задачу (стоя на «Входящих»). True или False, если задач нет.",
                'bot.take("code") — взять первую задачу заданного типа.',
                "bot.work() — выполнить задачу, стоя на столе того же типа. "
                "False, если стол занят или он другого типа.",
                "bot.deliver() — сдать готовую задачу, стоя на «Отправке». Возвращает заработанные деньги.",
                'bot.task — тип задачи в руках: "doc", "code", "design", "ai" или None.',
                "bot.task_done — True, если задача в руках уже выполнена.",
            ]),
            ("p", "Типы задач и награда:"),
            ("list", _task_rows()),
            ("p", "Задачи приходят только тех типов, для которых у вас есть столы. Новые столы — в «Магазине»."),
            ("code", "if bot.take():\n"
                     "    desk = office.desks(bot.task)[0]\n"
                     "    walk(*desk)\n"
                     "    while not bot.work():\n"
                     "        bot.wait(0.3)"),
        ],
    },
    {
        "id": "office",
        "title": "Сведения об офисе",
        "summary": "Объект office: где лотки и столы, какие задачи ждут, сколько денег.",
        "unlock": None,
        "body": [
            ("list", [
                "office.inbox, office.outbox, office.coffee — координаты (x, y);",
                "office.width, office.height — размер офиса;",
                'office.tasks() — типы задач во «Входящих», например ["doc", "code"];',
                'office.desks() — координаты всех столов, office.desks("code") — столов типа "code";',
                "office.desk_busy(x, y) — True, если за столом кто-то работает;",
                "office.bots() — позиции всех ботов, office.bot_count — сколько их;",
                "office.money — сколько денег, office.time — игровое время в секундах.",
            ]),
            ("code", 'if "ai" in office.tasks():\n'
                     '    bot.take("ai")\n'
                     'else:\n'
                     '    bot.take()'),
        ],
    },
    {
        "id": "energy",
        "title": "Энергия и кофе",
        "summary": "Уставший бот работает медленнее. bot.drink() у кофемашины — полная энергия.",
        "unlock": None,
        "body": [
            ("p", f"Шаг стоит {C.ENERGY_MOVE} энергии, выполнение задачи — {C.ENERGY_WORK}. "
                  f"При нуле энергии бот работает в {_TIRED} раза медленнее."),
            ("p", f"Кофемашина стоит на клетке {C.COFFEE_POS} (office.coffee): bot.drink() "
                  "восстанавливает энергию полностью. bot.energy — текущая энергия, "
                  "bot.max_energy — максимум (растёт с улучшением «Аккумуляторы»)."),
            ("code", "if bot.energy < 15:\n"
                     "    walk(*office.coffee)\n"
                     "    bot.drink()"),
        ],
    },
    {
        "id": "talk",
        "title": "Сообщения: say и print",
        "summary": "bot.say() — облачко над ботом, print() — строка в окне «Вывод».",
        "unlock": None,
        "body": [
            ("p", 'bot.say("текст") показывает облачко с текстом над ботом. Удобно, чтобы видеть, '
                  "что бот сейчас делает."),
            ("p", "print(...) пишет в окно «Вывод» (клавиша O). Каждая строка подписана номером бота."),
            ("code", 'bot.say("Иду за кофе")\n'
                     'print("Энергия:", bot.energy, "из", bot.max_energy)'),
        ],
    },
    {
        "id": "waiting",
        "title": "Ожидание",
        "summary": "bot.wait(секунды) — пауза, если делать нечего.",
        "unlock": None,
        "body": [
            ("p", "bot.wait(секунды) — подождать (по умолчанию 0.5 с). Используйте, когда задач нет "
                  "или стол занят: так бот не крутит цикл впустую."),
            ("code", "while not bot.take():\n"
                     "    bot.wait(0.5)"),
        ],
    },
    {
        "id": "go_to",
        "title": "Навигатор: bot.go_to",
        "summary": "Дойти до клетки одной командой.",
        "unlock": "gps",
        "body": [
            ("p", "bot.go_to(x, y) ведёт бота до клетки (сначала по горизонтали, потом по "
                  "вертикали). Можно передать кортеж: bot.go_to(office.inbox). "
                  "Возвращает False, если путь упёрся в стену."),
            ("p", "Своя функция walk() больше не нужна:"),
            ("code", "bot.go_to(office.inbox)\n"
                     "if bot.take():\n"
                     "    bot.go_to(office.desks(bot.task)[0])\n"
                     "    while not bot.work():\n"
                     "        bot.wait(0.3)\n"
                     "    bot.go_to(office.outbox)\n"
                     "    bot.deliver()"),
        ],
    },
    {
        "id": "find_desk",
        "title": "Сканер: bot.find_desk",
        "summary": "Ближайший свободный стол для текущей задачи.",
        "unlock": "scanner",
        "body": [
            ("p", "bot.find_desk() возвращает координаты (x, y) ближайшего свободного стола для "
                  'задачи в руках или None. Можно указать тип: bot.find_desk("code").'),
            ("p", "Найденный стол бронируется за ботом, поэтому другие боты его не получат — "
                  "больше никаких очередей у одного стола."),
            ("code", "desk = bot.find_desk()\n"
                     "while desk is None:\n"
                     "    bot.wait(0.3)\n"
                     "    desk = bot.find_desk()\n"
                     "walk(*desk)\n"
                     "bot.work()"),
        ],
    },
    {
        "id": "tips",
        "title": "Скорость и стратегия",
        "summary": "Как не мешать ботам друг другу и зарабатывать больше.",
        "unlock": None,
        "body": [
            ("list", [
                "Боты с одним кодом толпятся у одного стола. Раздайте столы по bot.id.",
                "Пусть уставший бот пьёт кофе, когда идёт мимо кофемашины.",
                "Покупайте «Навигатор GPS» и «Сканер столов»: код станет короче.",
                "Быстрые моторы и мощные процессоры ускоряют всё сразу, без правки кода.",
            ]),
            ("code", "desks = office.desks(bot.task)\n"
                     "desk = desks[bot.id % len(desks)]"),
        ],
    },
    {
        "id": "tips_pro",
        "title": "Стратегия для роста",
        "summary": "Приоритет дорогих задач и обход занятых столов.",
        "unlock": 1,
        "body": [
            ("p", "Дорогие задачи выгоднее: берите их первыми, если они есть во «Входящих»."),
            ("code", 'for kind in ("ai", "design", "code", "doc"):\n'
                     '    if kind in office.tasks() and bot.take(kind):\n'
                     '        break'),
            ("p", "Не стойте в очереди к занятому столу — найдите свободный через office.desk_busy:"),
            ("code", "free = [d for d in office.desks(bot.task) if not office.desk_busy(*d)]\n"
                     "desk = free[0] if free else office.desks(bot.task)[0]"),
            ("p", "Опаздывать дорого: следите, чтобы ботов хватало на поток задач. "
                  "«Маркетинг» ускоряет поток — покупайте его вместе с новыми ботами."),
        ],
    },
    {
        "id": "debug",
        "title": "Отладка: пауза и шаг",
        "summary": "Остановите программу на месте и пройдите её по шагам.",
        "unlock": None,
        "body": [
            ("p", "Кнопки Пауза и Шаг в окне кода помогают понять, что делают боты. Пауза "
                  "замораживает программу, не сбрасывая её. Шаг выполняет одно действие и снова "
                  "ставит на паузу."),
            ("p", "Пока программа работает, строка, которую сейчас выполняет бот, подсвечивается "
                  "в редакторе. Если бот остановился с ошибкой, подсвечивается строка ошибки."),
            ("p", "Добавьте bot.say() или print() в подозрительное место, чтобы видеть значения "
                  "переменных."),
            ("code", 'print("задача:", bot.task, "готова:", bot.task_done, "клетка:", bot.pos)'),
        ],
    },
    {
        "id": "quests",
        "title": "Задания",
        "summary": "Цели с наградой: окно «Задания» (клавиша Q).",
        "unlock": None,
        "body": [
            ("p", "Окно «Задания» показывает три цели сразу: сдать столько-то задач, не опаздывать, "
                  "выпить кофе, выйти на нужный доход. Выполнили цель — награда сразу приходит на "
                  "счёт, а на её место встаёт следующая."),
            ("p", "Подсказка под каждой целью говорит, какую команду попробовать. Когда задание "
                  "выполнено, а окно закрыто, на кнопке «Задания» появляется точка."),
        ],
    },
    {
        "id": "keys",
        "title": "Горячие клавиши",
        "summary": "Окна, запуск, отладка и камера с клавиатуры и мышью.",
        "unlock": None,
        "body": [
            ("list", [
                "C — главное окно кода «main»",
                "O — окно «Вывод»",
                "M — окно «Магазин»",
                "Q — окно «Задания»",
                "H — окно «Справка»",
                "K — окно «Карьера»",
                "Ctrl+N — новое окно кода",
                "Esc — закрыть окно",
                "Ctrl+Enter — запустить код окна, в котором вы печатаете",
                "Ctrl+S — сохранить игру",
                "Tab / Shift+Tab — отступ / убрать отступ (в редакторе)",
                "F6 — пауза / продолжить программу",
                "F10 — шаг: выбранный бот выполняет одну строку",
                "F или Home — вписать офис в окно",
                "+ / − — приблизить / отдалить офис",
                "Колесо мыши над офисом — масштаб к курсору",
                "Правая или средняя кнопка, или левая на полу — двигать офис",
            ]),
            ("p", "Буквы работают и в русской раскладке."),
        ],
    },
]

SECTION_BY_ID = {s["id"]: s for s in SECTIONS}
QUEST_PREFIX = "quest:"


# ------------------------------------------------------------------ прогресс
def _is_unlocked(world, unlock):
    if unlock is None:
        return True
    if world is None:
        return False
    if isinstance(unlock, bool):          # на всякий случай: bool — это int
        return unlock
    if isinstance(unlock, int):
        return getattr(world, "rank_index", 0) >= unlock
    if isinstance(unlock, str) and unlock.startswith(QUEST_PREFIX):
        quests = getattr(world, "quests", None)
        return bool(quests) and unlock[len(QUEST_PREFIX):] in quests.done
    return world.has(unlock)


def unlock_hint(unlock):
    """Текст «когда откроется» для закрытого раздела."""
    if unlock is None:
        return ""
    if isinstance(unlock, int) and not isinstance(unlock, bool):
        idx = min(max(unlock, 0), len(C.RANKS) - 1)
        return f"Откроется на ранге «{C.RANKS[idx][1]}»"
    if isinstance(unlock, str) and unlock.startswith(QUEST_PREFIX):
        from .quests import QUEST_BY_ID
        q = QUEST_BY_ID.get(unlock[len(QUEST_PREFIX):])
        title = q["title"] if q else unlock[len(QUEST_PREFIX):]
        return f"Откроется после задания «{title}»"
    u = C.UPGRADE_BY_KEY.get(unlock)
    title = u["title"] if u else unlock
    return f"Откроется после покупки «{title}»"


def is_new(section_id, seen_ids):
    """Раздел, открывающийся прогрессом, ещё не просмотрен (замок не проверяется)."""
    s = SECTION_BY_ID.get(section_id)
    if s is None or s["unlock"] is None:
        return False
    return section_id not in set(seen_ids or ())


def help_sections(world, seen_ids=()):
    """Разделы справки с состоянием для текущего мира.

    Возвращает копии SECTIONS с дополнительными полями:
      locked (bool), unlock_hint (str, пустая у открытых), new (bool).
    """
    seen = set(seen_ids or ())
    out = []
    for s in SECTIONS:
        locked = not _is_unlocked(world, s["unlock"])
        d = dict(s)
        d["locked"] = locked
        d["unlock_hint"] = unlock_hint(s["unlock"]) if locked else ""
        d["new"] = (not locked) and is_new(s["id"], seen)
        out.append(d)
    return out


def newly_unlocked(world, seen_ids):
    """id открытых, но ещё не просмотренных разделов (для бейджа и точки на вкладке)."""
    seen = set(seen_ids or ())
    return [s["id"] for s in SECTIONS
            if is_new(s["id"], seen) and _is_unlocked(world, s["unlock"])]


# --------------------------------------------------------------- простой текст
def section_text(section):
    """Раздел простым текстом: ЗАГОЛОВОК, абзацы, списки, код с отступом."""
    lines = [section["title"].upper(), ""]
    if section.get("unlock") is not None:
        lines += [unlock_hint(section["unlock"]).replace("Откроется", "Открывается"), ""]
    for kind, content in section["body"]:
        if kind == "p":
            lines.append(content)
        elif kind == "list":
            lines += [f"  • {item}" for item in content]
        elif kind == "code":
            lines += ["    " + ln if ln else "" for ln in content.split("\n")]
        lines.append("")
    return "\n".join(lines)


HELP_TEXT = "\n\n".join(section_text(s) for s in SECTIONS)
