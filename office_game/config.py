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
INBOX_SPOTS = [(0, 1), (0, 7), (0, 2)]      # куда встают купленные лотки, пока игрок их не передвинул
DECOR_SPOTS = [(2, 0), (4, 0), (10, 0), (12, 0), (1, 8), (6, 8), (12, 8), (13, 1), (13, 7)]
BOT_START = [(1, 4), (1, 3), (1, 5), (2, 3), (2, 5), (2, 4), (1, 2), (1, 6)]
BOT_COLORS = ["#ffcc4d", "#5bc0eb", "#9bc53d", "#fa7921",
              "#ff6b9d", "#c879ff", "#4ecdc4", "#e55934"]
# из чего игрок выбирает цвет бота: сначала обычные цвета
BOT_PALETTE = BOT_COLORS + ["#e9edf5", "#97a1b8", "#49536e", "#b98a5e",
                            "#3f74e0", "#2fa36b", "#c43d86", "#cdb4ff"]

INBOX_CAPACITY = 15         # без улучшений; сколько сейчас, знает World.inbox_capacity
TRAY_STEP = 5               # на столько задач больше даёт каждый уровень «Большого лотка» и каждый новый лоток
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
DRINK_TICKS = 15
FAIL_TICKS = 2

# --- Энергия --------------------------------------------------------------
ENERGY_MAX = 100
ENERGY_MOVE = 1
ENERGY_WORK = 6
DRINK_SHARE = 0.25    # какую часть запаса энергии даёт одна чашка кофе
TIRED_FACTOR = 2.5    # во столько раз медленнее работает уставший бот
RTX_FACTOR = 1.5      # во столько раз быстрее работа за столом с RTX 5090

# --- Помощь игрока мышью ----------------------------------------------------
CHEER_CUT = 0.25      # какую долю оставшейся работы снимает «подбодрить», один раз за задачу
TREAT_S = 30          # как часто можно угостить кофе одного и того же бота, секунды
CALL_S = 20           # как часто можно позвать клиента
FIND_EVERY_S = (45, 90)     # через сколько секунд работы на полу появляется монета: от и до
FIND_LIFE_S = 20      # сколько она лежит

# --- Улучшения --------------------------------------------------------------
# key, название, описание, базовая цена, рост цены, максимальный уровень,
# requires: какие улучшения нужно купить хотя бы раз, чтобы открыть это (дерево улучшений),
# code: что это открывает в программе (проверяет lessons.py)
UPGRADES = i18n.data([
    {"key": "loops", "title": "Циклы", "code": "while, for",
     "desc": "Открывает while и for: программа повторяется сама", "base": 40, "growth": 1, "max": 1,
     "requires": []},
    {"key": "coffee", "title": "Кофемашина", "code": "bot.drink",
     "desc": "Открывает bot.drink(): чашка даёт четверть энергии", "base": 30, "growth": 1, "max": 1,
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
    {"key": "rtx5090", "title": "ПК с RTX 5090",
     "desc": "Игровой ПК у каждого стола: работа идёт в 1,5 раза быстрее", "base": 30000, "growth": 1, "max": 1,
     "requires": ["desk_ai", "cpu", "battery"]},
    {"key": "contracts", "title": "Выгодные контракты",
     "desc": "+20% к доходу с каждой задачи", "base": 150, "growth": 1.75, "max": 10,
     "requires": ["desk_code"]},
    {"key": "marketing", "title": "Маркетинг",
     "desc": "Задачи приходят на 25% чаще", "base": 120, "growth": 1.8, "max": 8,
     "requires": ["contracts"]},
    {"key": "tray", "title": "Большой лоток",
     "desc": "Во «Входящие» помещается на 5 задач больше", "base": 200, "growth": 2.0, "max": 5,
     "requires": ["marketing"]},
    {"key": "inbox", "title": "Ещё «Входящие»",
     "desc": "Второй лоток там, где удобно вам. Задачи общие, мест на 5 больше", "base": 900, "growth": 3.0, "max": 3,
     "requires": ["tray"]},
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

# --- Внешний вид и декор: за деньги, но на доход и скорость не влияют --------
COMPANY_MAX = 20            # букв в названии: столько помещается на вывеске
# group: что меняется. Вид с ценой 0 есть у всех и стоит с самого начала
LOOKS = i18n.data([
    {"key": "desk_plain", "group": "desk", "title": "Обычный", "price": 0},
    {"key": "desk_walnut", "group": "desk", "title": "Тёмный орех", "price": 400},
    {"key": "desk_white", "group": "desk", "title": "Белый глянец", "price": 900},
    {"key": "desk_black", "group": "desk", "title": "Чёрный", "price": 2_000},
    {"key": "desk_neon", "group": "desk", "title": "Неон", "price": 12_000},
    {"key": "pc_plain", "group": "pc", "title": "Обычный", "price": 0},
    {"key": "pc_white", "group": "pc", "title": "Белый", "price": 500},
    {"key": "pc_pink", "group": "pc", "title": "Розовый", "price": 1_200},
    {"key": "pc_retro", "group": "pc", "title": "Ретро", "price": 3_000},
    {"key": "pc_gold", "group": "pc", "title": "Золотой", "price": 25_000},
    {"key": "bot_plain", "group": "bot", "title": "Без шапки", "price": 0},
    {"key": "bot_cap", "group": "bot", "title": "Кепка", "price": 300},
    {"key": "bot_phones", "group": "bot", "title": "Наушники", "price": 800},
    {"key": "bot_propeller", "group": "bot", "title": "Пропеллер", "price": 2_500},
    {"key": "bot_wizard", "group": "bot", "title": "Колпак мага", "price": 7_000},
    {"key": "bot_crown", "group": "bot", "title": "Корона", "price": 50_000},
    {"key": "sky_night", "group": "sky", "title": "Ночь", "price": 0},
    {"key": "sky_day", "group": "sky", "title": "Ясный день", "price": 600},
    {"key": "sky_sunset", "group": "sky", "title": "Закат", "price": 1_500},
    {"key": "sky_ocean", "group": "sky", "title": "Океан", "price": 4_000},
    {"key": "sky_aurora", "group": "sky", "title": "Северное сияние", "price": 15_000},
    {"key": "sky_space", "group": "sky", "title": "Космос", "price": 40_000},
])
LOOK_BY_KEY = {v["key"]: v for v in LOOKS}
LOOK_GROUPS = ("desk", "pc", "bot", "sky")
PLAIN = {g: next(v["key"] for v in LOOKS if v["group"] == g and not v["price"]) for g in LOOK_GROUPS}

# Предметы на полу: стоят, где поставил игрок, и отзываются на щелчок.
# Пока выключены: вкладки в магазине нет, а предметы из сохранения лежат на складе
DECOR_ON = False
DECOR = i18n.data([
    {"key": "flower", "title": "Горшок с цветком", "desc": "Щёлкните, и цветок распустится", "price": 60},
    {"key": "cactus", "title": "Кактус", "desc": "Качается и делает вид, что не колется", "price": 90},
    {"key": "ball", "title": "Мяч", "desc": "Подпрыгивает", "price": 150},
    {"key": "lamp", "title": "Торшер", "desc": "Включается и выключается", "price": 250},
    {"key": "gnome", "title": "Садовый гном", "desc": "Подмигивает и кланяется", "price": 500},
    {"key": "gramophone", "title": "Граммофон", "desc": "Крутит пластинку, летят ноты", "price": 1_500},
    {"key": "aquarium", "title": "Аквариум", "desc": "Рыбки плывут на стук", "price": 3_500},
    {"key": "arcade", "title": "Игровой автомат", "desc": "Мигает огнями", "price": 9_000},
    {"key": "statue", "title": "Золотой робот", "desc": "Просто стоит и сияет", "price": 60_000},
])
DECOR_BY_KEY = {v["key"]: v for v in DECOR}
DECOR_MAX = 30              # больше предметов в офис не помещается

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
