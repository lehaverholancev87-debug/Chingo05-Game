"""Настройки и баланс игры «Бот-Офис»."""

from . import i18n

# --- Поле офиса -----------------------------------------------------------
GRID_W = 14
GRID_H = 9
CELL = 52          # размер клетки в пикселях
MARGIN = 22        # отступ под координатные подписи

# --- Время ----------------------------------------------------------------
TICK_MS = 50               # один игровой тик при скорости x1 (20 тиков в секунду)
TICKS_PER_SEC = 1000 // TICK_MS

# --- Объекты офиса --------------------------------------------------------
INBOX_POS = (0, 4)
OUTBOX_POS = (13, 4)
COFFEE_POS = (7, 0)
DESK_SLOTS = [
    (3, 2), (5, 2), (7, 2), (9, 2), (11, 2),
    (3, 6), (5, 6), (7, 6), (9, 6), (11, 6),
    (4, 8), (9, 8),
]
BOT_START = [(1, 4), (1, 3), (1, 5), (2, 3), (2, 5), (2, 4), (1, 2), (1, 6)]
BOT_COLORS = ["#ffcc4d", "#5bc0eb", "#9bc53d", "#fa7921",
              "#ff6b9d", "#c879ff", "#4ecdc4", "#e55934"]

INBOX_CAPACITY = 15
BASE_SPAWN_INTERVAL = 100   # тиков между новыми задачами (5 секунд)
START_MONEY = 20

# --- Задачи ---------------------------------------------------------------
TASK_TYPES = i18n.data({
    "doc":    {"name": "Документы", "reward": 12,  "work": 50,  "color": "#4f8fe0"},
    "code":   {"name": "Код",       "reward": 35,  "work": 80,  "color": "#4cc27a"},
    "design": {"name": "Дизайн",    "reward": 90,  "work": 120, "color": "#f08a4b"},
    "ai":     {"name": "Нейросети", "reward": 260, "work": 180, "color": "#b06de0"},
})
TASK_ORDER = ["doc", "code", "design", "ai"]

FAST_BONUS = 1.5      # множитель за молниеносную сдачу
SLOW_MIN = 0.4        # минимальный множитель за сильное опоздание


def deadline(kind):
    """Сколько тиков даётся на задачу с момента её появления."""
    return 300 + TASK_TYPES[kind]["work"] * 4


# --- Длительность действий (в тиках) ---------------------------------------
MOVE_TICKS = 8
TAKE_TICKS = 3
DELIVER_TICKS = 3
DRINK_TICKS = 30
FAIL_TICKS = 2

# --- Энергия --------------------------------------------------------------
ENERGY_MAX = 100
ENERGY_MOVE = 1
ENERGY_WORK = 6
TIRED_FACTOR = 2.5    # во столько раз медленнее работает уставший бот

# --- Улучшения --------------------------------------------------------------
# key, название, описание, базовая цена, рост цены, максимальный уровень,
# requires: какие улучшения нужно купить хотя бы раз, чтобы открыть это (дерево улучшений),
# code: что это открывает в программе (проверяет lessons.py)
UPGRADES = i18n.data([
    {"key": "loops", "title": "Циклы", "code": "while, for",
     "desc": "Открывает while и for: программа повторяется сама", "base": 40, "growth": 1, "max": 1,
     "requires": []},
    {"key": "coffee", "title": "Кофемашина", "code": "bot.drink",
     "desc": "Открывает bot.drink(): энергия снова полная", "base": 30, "growth": 1, "max": 1,
     "requires": ["loops"]},
    {"key": "logic", "title": "Условия", "code": "if, not, сравнения, bot.wait",
     "desc": "Открывает if, else, not, сравнения и bot.wait()", "base": 40, "growth": 1, "max": 1,
     "requires": ["loops"]},
    {"key": "sensors", "title": "Датчики бота", "code": "bot.x, bot.y, bot.task, bot.energy",
     "desc": "Бот знает, где он, что несёт и сколько у него энергии", "base": 50, "growth": 1, "max": 1,
     "requires": ["logic"]},
    {"key": "functions", "title": "Переменные и функции", "code": "x = 1, def",
     "desc": "Открывает переменные и свои команды через def", "base": 70, "growth": 1, "max": 1,
     "requires": ["sensors"]},
    {"key": "office", "title": "Карта офиса", "code": "office и списки [ ]",
     "desc": "Открывает office: где столы и лотки, какие задачи ждут. И списки", "base": 100, "growth": 1,
     "max": 1, "requires": ["functions"]},
    {"key": "windows", "title": "Окна кода", "code": "import и новые окна",
     "desc": "Новые окна кода, import и своя программа для каждого бота", "base": 120, "growth": 1, "max": 1,
     "requires": ["functions"]},
    {"key": "hire", "title": "Нанять бота",
     "desc": "Ещё один бот. Он сразу выполняет вашу программу", "base": 60, "growth": 2.2, "max": 7,
     "requires": ["sensors"]},
    {"key": "desk_doc", "title": "Стол «Документы»",
     "desc": "Ещё одно место для задач «Документы» ($12)", "base": 45, "growth": 1.9, "max": 3,
     "requires": []},
    {"key": "desk_code", "title": "Стол «Код»",
     "desc": "Открывает задачи «Код» ($35)", "base": 300, "growth": 1.8, "max": 4,
     "requires": ["desk_doc"]},
    {"key": "desk_design", "title": "Стол «Дизайн»",
     "desc": "Открывает задачи «Дизайн» ($90)", "base": 2500, "growth": 1.9, "max": 2,
     "requires": ["desk_code", "cpu"]},
    {"key": "desk_ai", "title": "Стол «Нейросети»",
     "desc": "Открывает задачи «Нейросети» ($260)", "base": 20000, "growth": 1.9, "max": 2,
     "requires": ["desk_design"]},
    {"key": "motors", "title": "Быстрые моторы",
     "desc": "+20% к скорости ходьбы ботов", "base": 80, "growth": 1.9, "max": 6,
     "requires": ["hire"]},
    {"key": "cpu", "title": "Мощные процессоры",
     "desc": "+25% к скорости работы за столом", "base": 100, "growth": 1.9, "max": 6,
     "requires": ["desk_doc"]},
    {"key": "contracts", "title": "Выгодные контракты",
     "desc": "+20% к доходу с каждой задачи", "base": 150, "growth": 1.75, "max": 10,
     "requires": ["desk_code"]},
    {"key": "marketing", "title": "Маркетинг",
     "desc": "Задачи приходят на 25% чаще", "base": 120, "growth": 1.8, "max": 8,
     "requires": ["contracts"]},
    {"key": "battery", "title": "Аккумуляторы",
     "desc": "+50% к запасу энергии ботов", "base": 90, "growth": 2.0, "max": 4,
     "requires": ["hire"]},
    {"key": "gps", "title": "Навигатор GPS",
     "desc": "Открывает команду bot.go_to(x, y)", "base": 150, "growth": 1, "max": 1,
     "requires": ["motors", "office"]},
    {"key": "scanner", "title": "Сканер столов",
     "desc": "Открывает bot.find_desk(): ближайший свободный стол", "base": 400, "growth": 1, "max": 1,
     "requires": ["gps", "desk_code"]},
])
UPGRADE_BY_KEY = {u["key"]: u for u in UPGRADES}

# --- Ранги ----------------------------------------------------------------
# (сколько всего нужно заработать, название)
RANKS = i18n.data([
    (0, "Гараж"),
    (1_000, "Стартап"),
    (5_000, "Малый бизнес"),
    (25_000, "Компания"),
    (100_000, "Корпорация"),
    (400_000, "Техногигант"),
    (1_500_000, "Самые крутые"),
])
RANK_BONUS = 0.10   # +10% к доходу за каждый ранг


def upgrade_cost(key, level):
    u = UPGRADE_BY_KEY[key]
    return int(round(u["base"] * (u["growth"] ** level)))
