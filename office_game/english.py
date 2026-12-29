"""Английские тексты игры: русский текст из кода -> перевод (см. i18n.py).

Подстановки {имя} в обеих строках одинаковые. Справка и примеры кода — в docs_en.py."""

TEXTS = {
    # --- config.py
    "Документы": "Documents",
    "Код": "Code",
    "Дизайн": "Design",
    "Нейросети": "AI",
    "Циклы": "Loops",
    "Открывает while и for: программа повторяется сама": "Unlocks while and for: the program repeats by itself",
    "Кофемашина": "Coffee machine",
    "Открывает bot.drink(): чашка даёт четверть энергии": "Unlocks bot.drink(): a cup gives a quarter of the energy",
    "Условия": "Conditions",
    "if, not, сравнения, bot.wait": "if, not, comparisons, bot.wait",
    "Открывает if, else, not, сравнения и bot.wait()": "Unlocks if, else, not, comparisons and bot.wait()",
    "Датчики бота": "Bot sensors",
    "Бот знает, где он, что несёт и сколько у него энергии":
        "The bot knows where it is, what it carries and how much energy it has",
    "Переменные и функции": "Variables and functions",
    "Открывает переменные и свои команды через def": "Unlocks variables and your own commands with def",
    "Карта офиса": "Office map",
    "office и списки [ ]": "office and lists [ ]",
    "Открывает office: где столы и лотки, какие задачи ждут. И списки":
        "Unlocks office: where desks and trays are, which tasks are waiting. And lists",
    "Окна кода": "Code windows",
    "import и новые окна": "import and new windows",
    "Новые окна кода, import и своя программа для каждого бота":
        "New code windows, import and a separate program for each bot",
    "Нанять бота": "Hire a bot",
    "Ещё один бот. Он сразу выполняет вашу программу": "One more bot. It starts running your program right away",
    "Стол «Документы»": "Documents desk",
    "Ещё одно место для задач «Документы» ($12)": "One more place for Documents tasks ($12)",
    "Стол «Код»": "Code desk",
    "Открывает задачи «Код» ($35)": "Unlocks Code tasks ($35)",
    "Стол «Дизайн»": "Design desk",
    "Открывает задачи «Дизайн» ($90)": "Unlocks Design tasks ($90)",
    "Стол «Нейросети»": "AI desk",
    "Открывает задачи «Нейросети» ($260)": "Unlocks AI tasks ($260)",
    "Быстрые моторы": "Fast motors",
    "+20% к скорости ходьбы ботов": "Bots walk 20% faster",
    "Мощные процессоры": "Powerful processors",
    "+25% к скорости работы за столом": "Bots work 25% faster at desks",
    "ПК с RTX 5090": "RTX 5090 PC",
    "Игровой ПК у каждого стола: работа идёт в 1,5 раза быстрее":
        "A gaming PC at every desk: bots work 1.5 times faster",
    "Выгодные контракты": "Better contracts",
    "+20% к доходу с каждой задачи": "+20% income from every task",
    "Маркетинг": "Marketing",
    "Задачи приходят на 25% чаще": "Tasks arrive 25% more often",
    "Аккумуляторы": "Bigger batteries",
    "+50% к запасу энергии ботов": "Bots hold 50% more energy",
    "Навигатор GPS": "GPS navigator",
    "Открывает команду bot.go_to(x, y)": "Unlocks the bot.go_to(x, y) command",
    "Сканер столов": "Desk scanner",
    "Открывает bot.find_desk(): ближайший свободный стол": "Unlocks bot.find_desk(): the nearest free desk",
    "Гараж": "Garage",
    "Стартап": "Startup",
    "Малый бизнес": "Small business",
    "Компания": "Company",
    "Большой лоток": "Bigger tray",
    "Во «Входящие» помещается на 5 задач больше": "The Inbox holds 5 more tasks",
    "Ещё «Входящие»": "Another Inbox",
    "Второй лоток там, где удобно вам. Задачи общие, мест на 5 больше":
        "One more tray wherever you like. Tasks are shared, 5 more places",
    "Обычный": "Standard", "Тёмный орех": "Dark walnut", "Белый глянец": "White gloss", "Чёрный": "Black",
    "Неон": "Neon", "Белый": "White", "Розовый": "Pink", "Ретро": "Retro", "Золотой": "Gold",
    "Без шапки": "No hat", "Кепка": "Cap", "Наушники": "Headphones", "Пропеллер": "Propeller",
    "Колпак мага": "Wizard hat", "Корона": "Crown", "Ночь": "Night", "Ясный день": "Clear day", "Закат": "Sunset",
    "Океан": "Ocean", "Северное сияние": "Northern lights", "Космос": "Space",
    "Горшок с цветком": "Potted flower", "Щёлкните, и цветок распустится": "Click it and the flower blooms",
    "Кактус": "Cactus", "Качается и делает вид, что не колется": "Sways and pretends it has no spines",
    "Мяч": "Ball", "Подпрыгивает": "Bounces", "Торшер": "Floor lamp", "Включается и выключается": "Turns on and off",
    "Садовый гном": "Garden gnome", "Подмигивает и кланяется": "Winks and bows",
    "Граммофон": "Gramophone", "Крутит пластинку, летят ноты": "Spins a record, notes fly out",
    "Аквариум": "Aquarium", "Рыбки плывут на стук": "The fish swim up when you knock",
    "Игровой автомат": "Arcade machine", "Мигает огнями": "Flashes its lights",
    "Золотой робот": "Golden robot", "Просто стоит и сияет": "Just stands there and shines",
    "Эта клетка занята": "This cell is taken", "За столом сейчас работают": "Someone is working at this desk",
    "Куплено: {title}": "Bought: {title}", "Выбрано: {title}": "Selected: {title}",
    "Больше {n} предметов в офис не поместится": "The office cannot hold more than {n} items",
    # вкладки магазина, расстановка и название компании
    "Кастомизация": "Looks", "Декор": "Decor", "Столы": "Desks", "Компьютеры": "Computers",
    "Фон вокруг офиса": "Sky around the office",
    "Меняет только вид. Купленное остаётся у вас: переключать можно бесплатно.":
        "Only changes the look. What you buy is yours: switching is free.",
    "Предметы ни на что не влияют, зато отзываются на щелчок. Ставьте их куда угодно.":
        "These items don't affect anything, but they react to clicks. Put them anywhere.",
    "Лотки «Входящих»": "Inbox trays", "Мест во «Входящих»": "Inbox capacity",
    "Мало денег": "Not enough money", "Выбрано": "Selected", "Выбрать": "Select",
    "Предметы для офиса": "Items for the office", "в офисе: {n}  ·  на складе: {k}": "in the office: {n}  ·  in storage: {k}",
    "Со склада: {n}": "In storage: {n}",
    "Расставить": "Arrange", "Переставить столы, лотки и кофемашину (R)": "Move desks, trays and the coffee machine (R)",
    "На склад": "To storage", "Убрать предмет из офиса (Delete)": "Take the item out of the office (Delete)",
    "Как было": "Reset", "Вернуть столы, лотки и кофемашину на обычные места":
        "Put the desks, trays and coffee machine back in their usual places",
    "переименовать компанию": "rename the company", "постучать по компьютеру": "tap the computer", "потрогать": "touch it",
    "Вывеска «{name}»": "Sign \"{name}\"",
    "стол «{kind}»": "\"{kind}\" desk", "«Входящие»": "Inbox", "«Отправка»": "Outbox", "кофемашина": "coffee machine",
    "Во время испытания мебель не двигают": "You can't move furniture during a trial",
    "{name}: щёлкните по свободной клетке": "{name}: click a free cell",
    "Возьмите предмет мышью и поставьте, куда хотите": "Pick up a thing with the mouse and put it where you like",
    "Переименовать": "Rename", "Придумать название компании": "Think up a company name", "Назвать компанию": "Name your company",
    "Название компании": "Company name", "Сохранить": "Save",
    "Его увидят на вывеске у офиса. Пустое имя вернёт обычное.":
        "It appears on the sign by the office. An empty name brings back the usual one.",
    "Компания называется «{name}»": "The company is now called \"{name}\"",
    "Мебель переставлена. Если шаги в программе записаны числами, поправьте их. office.inbox, office.outbox, "
    "office.coffee и office.desks() всегда знают новые места":
        "Furniture moved. If your program has steps written as numbers, change them. office.inbox, office.outbox, "
        "office.coffee and office.desks() always know the new places",
    "Корпорация": "Corporation",
    "Техногигант": "Tech giant",
    "Самые крутые": "The very best",

    # --- quests.py
    "Первая задача": "First task",
    'Допишите программу: стол на клетке (3, 2), «Отправка» на (13, 4). Помогут bot.move("right", 3), '
    "bot.work() и bot.deliver().":
        "Finish the program: the desk is at (3, 2), the Outbox is at (13, 4). You will need "
        'bot.move("right", 3), bot.work() and bot.deliver().',
    "Голос бота": "The bot's voice",
    'Добавьте в программу bot.say("Привет!"): бот скажет это над головой.':
        'Add bot.say("Hello!") to your program: the bot will say it above its head.',
    "Пусть сам": "On its own",
    "Купите «Циклы» в магазине (M): с while True бот повторяет работу без вас.":
        'Buy "Loops" in the shop (M): with while True the bot repeats the work without you.',
    "Конвейер": "Conveyor",
    "Сдайте 10 задач. Программа в цикле while True работает сама.":
        "Deliver 10 tasks. A program inside while True works by itself.",
    "Кофе-брейк": "Coffee break",
    "Купите «Кофемашину», приведите бота на клетку (7, 0) и вызовите bot.drink().":
        'Buy the "Coffee machine", bring the bot to (7, 0) and call bot.drink().',
    "Если и когда": "If and when",
    "Купите «Условия»: if и not помогут не ходить с пустыми руками.":
        'Buy "Conditions": if and not help the bot avoid walking empty-handed.',
    "Где я?": "Where am I?",
    "Купите «Датчики бота»: while bot.x < 13 доведёт до нужной клетки откуда угодно.":
        'Buy "Bot sensors": while bot.x < 13 gets the bot to the right cell from anywhere.',
    "Свои команды": "Your own commands",
    "Купите «Переменные и функции» и напишите def walk(x, y): дальше ходить станет просто.":
        'Buy "Variables and functions" and write def walk(x, y): walking becomes easy.',
    "Команда": "Team",
    "Наймите второго бота в магазине. Он сразу выполняет вашу программу.":
        "Hire a second bot in the shop. It starts running your program right away.",
    "Купите «Карту офиса»: office.desks(bot.task) подскажет, где нужный стол.":
        'Buy the "Office map": office.desks(bot.task) tells you where the right desk is.',
    "Молния": "Lightning",
    "Сдайте 5 задач в первую половину срока. Берите задачу и сразу несите её на стол.":
        "Deliver 5 tasks in the first half of their time limit. Take a task and carry it straight to a "
        "desk.",
    "Без опозданий": "Never late",
    "15 задач подряд без опоздания. Одно опоздание, и счёт начнётся заново.":
        "15 tasks in a row on time. One late task, and the count starts over.",
    "Программисты": "Programmers",
    'Купите второй стол «Документы», затем стол «Код» и сдайте 5 задач «Код». bot.take("code") берёт '
    "именно их.":
        'Buy a second "Documents desk", then a "Code desk", and deliver 5 Code tasks. bot.take("code") '
        "takes exactly those.",
    "Навигатор": "Navigator",
    "Купите «Навигатор GPS»: bot.go_to(x, y) заменит вашу функцию walk.":
        'Buy the "GPS navigator": bot.go_to(x, y) replaces your walk function.',
    "Ровный поток": "Steady flow",
    "Выйдите на доход $300 в минуту. Раздайте ботам разные столы, чтобы не ждали друг друга.":
        "Reach an income of $300 per minute. Give the bots different desks so they don't wait for each "
        "other.",
    "Аврал": "Rush hour",
    "Сдайте 12 задач за одну минуту.": "Deliver 12 tasks in one minute.",
    "Отдел": "Department",
    "Соберите команду из 4 ботов.": "Build a team of 4 bots.",
    "Сканер": "Scanner",
    "Купите «Сканер столов»: bot.find_desk() найдёт свободный стол и забронирует его.":
        'Buy the "Desk scanner": bot.find_desk() finds a free desk and reserves it.',
    "Студия дизайна": "Design studio",
    "Откройте стол «Дизайн» и сдайте 10 задач «Дизайн».": 'Unlock the "Design desk" and deliver 10 Design tasks.',
    "Кофеманы": "Coffee lovers",
    "Боты должны выпить кофе 20 раз. Бодрый бот работает в 2,5 раза быстрее сонного.":
        "Bots must drink coffee 20 times. A fresh bot works 2.5 times faster than a sleepy one.",
    "Серьёзный бизнес": "Serious business",
    "Доход $3 000 в минуту.": "Earn $3,000 per minute.",
    "Искусственный интеллект": "Artificial intelligence",
    "Откройте стол «Нейросети» и сдайте 10 задач «Нейросети». Они самые дорогие.":
        'Unlock the "AI desk" and deliver 10 AI tasks. They pay the most.',
    "Швейцарские часы": "Like clockwork",
    "100 задач подряд без единого опоздания.": "100 tasks in a row without a single late one.",
    "Машина денег": "Money machine",
    "Доход $20 000 в минуту.": "Earn $20,000 per minute.",
    "Сдать {n} задач «{kind}»": "Deliver {n} {kind} tasks",
    "Сдать {n} задач": "Deliver {n} tasks",
    "Сдать задачу": "Deliver a task",
    "Сдать {n} задач БЫСТРО": "Deliver {n} tasks FAST",
    "{n} задач подряд без опоздания": "{n} tasks in a row on time",
    "{n} задач за {sec} секунд": "{n} tasks in {sec} seconds",
    "Выпить кофе {n} раз": "Drink coffee {n} times",
    "Выпить кофе": "Drink coffee",
    "Сказать что-нибудь через bot.say()": "Say something with bot.say()",
    "Ботов в офисе: {n}": "Bots in the office: {n}",
    "Купить «{title}»": 'Buy "{title}"',
    "Доход {money} в минуту": "Earn {money} per minute",
    "Задание! +${reward}": "Quest! +${reward}",
    "Задание «{title}» выполнено! Награда ${reward}": 'Quest "{title}" complete! Reward: ${reward}',
    "Все задания выполнены. Вы настоящий программист ботов!":
        "All quests are complete. You are a real bot programmer!",
    "Задание выполнено: {title}": "Quest complete: {title}",

    # --- engine.py
    "Бот {id}: {reason}": "Bot {id}: {reason}",
    "Бот {id} ({where}): {reason}": "Bot {id} ({where}): {reason}",
    "Я на {pos}": "I'm at {pos}",
    "стол «{kind}» на {pos}": "the {kind} desk is at {pos}",
    "Там стена!": "There's a wall!",
    "Я не у «Входящих» {pos}": "I'm not at the Inbox {pos}",
    "У меня уже есть задача": "I already have a task",
    "Задач нет": "No tasks",
    "Нет задачи в руках": "I have no task in hand",
    "Задача уже готова — несите на выход": "The task is done: take it to the Outbox",
    "Здесь нет стола": "There is no desk here",
    "Нужен стол «{need}»": "I need the {need} desk",
    "Стол занят": "The desk is busy",
    "Я не у «Отправки» {pos}": "I'm not at the Outbox {pos}",
    "Нечего сдавать": "Nothing to deliver",
    "Задача ещё не сделана!": "The task isn't done yet!",
    "Кофемашина в {pos}": "The coffee machine is at {pos}",
    "Неизвестная команда {name}": "Unknown command {name}",
    "Ммм, кофе!": "Mmm, coffee!",
    "+${amount} БЫСТРО!": "+${amount} FAST!",
    "+${amount} опоздание": "+${amount} late",
    "ПОБЕДА! Ваш офис — САМЫЙ КРУТОЙ!": "VICTORY! Your office is THE BEST!",
    "ПОБЕДА! Вы стали самой крутой компанией в мире!": "VICTORY! You are the coolest company in the world!",
    "Новый ранг: {name}!": "New rank: {name}!",
    "Новый ранг: «{name}». Доход +{bonus}% навсегда!": 'New rank: "{name}". +{bonus}% income forever!',
    "Ошибка!": "Error!",
    "Уже максимальный уровень": "Already at the maximum level",
    "«{name}»": '"{name}"',
    "«{title}» пока закрыто: сначала купите {names}": '"{title}" is still locked: first buy {names}',
    "В офисе нет места для столов": "There is no room for more desks in the office",
    "Не хватает денег: нужно ${cost}": "Not enough money: you need ${cost}",
    "Куплено: {title} (ур. {level})": "Bought: {title} (level {level})",

    # --- lessons.py
    "нужно улучшение «{title}» ({code}). Откройте его в магазине, клавиша M":
        'you need the "{title}" upgrade ({code}). Get it in the shop, key M',

    # --- scripting.py
    'Неизвестное направление {direction!r}. Используйте "up", "down", "left" или "right"':
        'Unknown direction {direction!r}. Use "up", "down", "left" or "right"',
    "bot.go_to() требует улучшение «Навигатор GPS» (вкладка «Магазин»)":
        'bot.go_to() needs the "GPS navigator" upgrade (see the shop, key M)',
    "Клетка ({x}, {y}) за пределами офиса": "Cell ({x}, {y}) is outside the office",
    "Неизвестный тип задачи {kind!r}. Есть: {kinds}": "Unknown task type {kind!r}. Choose from: {kinds}",
    "bot.find_desk() требует улучшение «Сканер столов» (вкладка «Магазин»)":
        'bot.find_desk() needs the "Desk scanner" upgrade (see the shop, key M)',
    "<Бот #{id} в ({x}, {y}), задача={task}, энергия={energy}>":
        "<Bot #{id} at ({x}, {y}), task={task}, energy={energy}>",
    "Синтаксическая ошибка в «{name}», строка {line}: {msg}": 'Syntax error in "{name}", line {line}: {msg}',
    "Синтаксическая ошибка в строке {line}: {msg}": "Syntax error on line {line}: {msg}",
    "«{name}», строка {line}: {text}": '"{name}", line {line}: {text}',
    "Строка {line}: {text}": "Line {line}: {text}",
    "▶ Программа запущена": "▶ Program started",
    "■ Программа остановлена": "■ Program stopped",
    "окно «{name}», строка {line}: {text}": 'window "{name}", line {line}: {text}',
    "[Бот {id}] ": "[Bot {id}] ",
    "Бот {id}: программа закончилась": "Bot {id}: the program has finished",
    "Я всё!": "All done!",
    "строка {line}": "line {line}",
    "«{name}», {where}": '"{name}", {where}',
    "Бот {id}: ошибка ({where}) {error}": "Bot {id}: error ({where}) {error}",
    "{command} без скобок ничего не делает. Нужны скобки: {command}()":
        "{command} does nothing without parentheses. Add them: {command}()",

    # --- explain.py
    "отступы сделаны то пробелами, то табуляцией. Оставьте что-то одно":
        "the indents mix spaces and tabs. Use only one of them",
    "после строки с двоеточием нужен отступ: сдвиньте следующую строку на 4 пробела вправо":
        "a line ending with a colon needs an indent after it: move the next line 4 spaces to the right",
    "лишний отступ в начале строки": "there is an extra indent at the start of the line",
    "отступ не совпадает со строками выше": "the indent doesn't match the lines above",
    "скобка {bracket} открыта, но не закрыта": "the bracket {bracket} is opened but never closed",
    "лишняя скобка {bracket}": "there is an extra bracket {bracket}",
    "скобка {opened} закрыта другой скобкой: {closed}": "the bracket {opened} is closed with a different one: {closed}",
    "текст в кавычках не закончен: не хватает кавычки": "the text in quotes never ends: a quote is missing",
    "текст в тройных кавычках не закончен": "the text in triple quotes never ends",
    "не хватает двоеточия в конце строки": "a colon is missing at the end of the line",
    "кавычка {char} не подходит, нужна обычная: \"": "the quote {char} won't work, use a plain one: \"",
    "символ {char} здесь не подходит": "the character {char} doesn't work here",
    "для сравнения нужны два знака равно: ==": "to compare, use two equals signs: ==",
    "возможно, пропущена запятая": "maybe a comma is missing",
    "break и continue работают только внутри цикла": "break and continue only work inside a loop",
    "return работает только внутри функции": "return only works inside a function",
    'направление пишется в кавычках: "{name}"': 'a direction goes in quotes: "{name}"',
    "имени {name} нет. Возможно, вы имели в виду {near}?": "there is no name {name}. Did you mean {near}?",
    "имени {name} нет. Если это текст, возьмите его в кавычки":
        "there is no name {name}. If it is text, put it in quotes",
    "{name} нет. Возможно, вы имели в виду {near}?": "there is no {name}. Did you mean {near}?",
    "{name} нет. Все команды есть в справке, клавиша H": "there is no {name}. All commands are in Help, key H",
    "в скобках у {name}() не хватает значения": "a value is missing in the parentheses of {name}()",
    "в скобках слишком много значений": "there are too many values in the parentheses",
    "скобки () стоят после значения, а не после команды. Уберите их":
        "the parentheses () follow a value, not a command. Remove them",
    "текст и число нельзя сложить. Превратите число в текст: str(число)":
        "text and a number can't be added. Turn the number into text: str(number)",
    "на ноль делить нельзя": "you can't divide by zero",
    "в списке нет элемента с таким номером. Возможно, список пуст":
        "the list has no item with this number. Maybe the list is empty",

    # --- news.py
    "{title}: уровень {level} из {max}": "{title}: level {level} of {max}",
    "Это последний уровень": "This is the last level",
    "Теперь в коде: {code}": "New in your code: {code}",
    "В магазине открылось: {names}": "Now available in the shop: {names}",
    "Открыто: {title}": "Unlocked: {title}",
    "Доход +{bonus}% навсегда, и у офиса новый вид": "+{bonus}% income forever, and the office has a new look",
    "В справке открылось: {names}": "New in Help: {names}",
    "Дальше «{name}»: заработать {money}": 'Next is "{name}": earn {money}',
    "Новый ранг: {name}": "New rank: {name}",

    # --- savefile.py
    "Сохранение повреждено, начата новая игра.": "The save file was damaged, so a new game has started.",
    "В сохранении были неверные значения, они заменены обычными.":
        "The save file had some wrong values. They were replaced with normal ones.",
    " Прежний файл остался в копии {copy}.": " The old file is kept as {copy}.",

    # --- docs.py
    "Откроется на ранге «{name}»": 'Opens at the "{name}" rank',
    "Откроется после задания «{title}»": 'Opens after the "{title}" quest',
    "Откроется после покупки «{title}»": 'Opens after you buy "{title}"',

    # --- debugger.py
    "Нет ботов": "No bots",
    "Бот {n} · не запущен": "Bot {n} · not running",
    "Бот {n} · закончил": "Bot {n} · finished",
    "код": "code",
    "Бот {n} · {name}:{line}": "Bot {n} · {name}:{line}",
    "Бот {n}": "Bot {n}",
    "Пауза": "Pause",
    "Шаг": "Step",
    "Продолжить": "Continue",
    "шаг…": "step…",
    "пауза": "paused",
    "доделывает команду": "finishing a command",
    "пауза при запуске": "will start paused",

    # --- qt/app.py
    "Вывод": "Output",
    "Магазин": "Shop",
    "Задания": "Quests",
    "Карьера": "Career",
    "Справка": "Help",
    "# Окно «{name}». Кнопка «Запустить» в заголовке запускает этот код на всех ботах.\n"
    "# А ещё его можно подключить из другого окна:\n"
    "#     import {name}\n"
    "#     {name}.привет()\n"
    "\n"
    "def привет():\n"
    '    bot.say("Привет из окна {name}!")\n':
        '# Window "{name}". The Run button in its title bar runs this code on all bots.\n'
        "# You can also use it from another window:\n"
        "#     import {name}\n"
        "#     {name}.hello()\n"
        "\n"
        "def hello():\n"
        '    bot.say("Hello from {name}!")\n',
    "Запустить": "Run",
    "Запустить ботов с кодом этого окна (Ctrl+Enter)": "Run the bots with the code in this window (Ctrl+Enter)",
    "Остановить программу": "Stop the program",
    "работает": "running",
    "Вернуть стартовый пример кода": "Bring back the starter example",
    "Удалить окно вместе с кодом": "Delete the window and its code",
    "Двойной щелчок — переименовать": "Double-click to rename",
    "Справка (H)": "Help (H)",
    "Развернуть на весь экран": "Full size",
    "Какой бот выполняет код этого окна": "Which bot runs the code in this window",
    "все боты, кроме {bots}": "all bots except {bots}",
    "все боты": "all bots",
    "Выполняют: {who}   ·   Ctrl+Enter — запустить": "Run by: {who}   ·   Ctrl+Enter: run",
    "   ·   Ctrl+N — новое окно": "   ·   Ctrl+N: new window",
    "Все боты": "All bots",
    "import {name} — подключить в другом окне": "import {name} to use it in another window",
    "Открыть код": "Open the code",
    "Свернуть: на экране останется шапка": "Collapse: only the title bar stays on screen",
    "Вернуть прежний размер": "Back to the previous size",
    "Отмена": "Cancel",
    "Меню": "Menu",
    "Главное меню: сохранить, настройки (Esc)": "Main menu: save, settings (Esc)",
    "Бот-Офис": "Bot Office",
    "Магазин, задания, карьера, испытания, справка и окна кода": "Shop, quests, career, trials, help and code windows",
    "Что открыть?": "What to open?",
    "Новое окно": "New window",
    "в магазине": "in the shop",
    "Стрелки и Enter: выбрать   ·   Tab или Esc: закрыть": "Arrows and Enter: select   ·   Tab or Esc: close",
    "Подсказка": "Hint",
    "Добро пожаловать в Бот-Офис!": "Welcome to Bot Office!",
    "Не удалось сохранить: {e}": "Could not save: {e}",
    "Автосохранение не работает: {e}": "Autosave is not working: {e}",
    "Игра не сохранена": "The game is not saved",
    "Если выйти сейчас, всё после последнего сохранения пропадёт.":
        "If you exit now, everything since the last save will be lost.",
    "Выйти без сохранения": "Exit without saving",
    "Файл сохранения сейчас не открывается: {e}": "The save file can't be opened right now: {e}",
    "Возможно, его держит другая программа. Ваша игра цела: закройте эту программу и повторите.":
        "Another program may be using it. Your game is safe: close that program and try again.",
    "Сохранение занято": "The save file is busy",
    "Повторить": "Try again",
    "сохранено {when}": "saved {when}",
    "Начать": "Start",
    "Или вернитесь к прежней игре. Текущая останется в списке.":
        "Or go back to an earlier game. The current one stays in the list.",
    "Начать с нуля": "Start from scratch",
    "Гараж, один бот и чистый код": "A garage, one bot and clean code",
    "Сохранение открыто": "Save loaded",
    "Новая игра": "New game",
    "Новая игра. Начинаем с гаража!": "New game. It all starts in a garage!",
    "Игра сохранена": "Game saved",
    "Да": "Yes",
    "Начать игру заново? Ваш код останется, но команды для него придётся открыть заново. "
    "Прежняя игра останется в сохранениях.":
        "Start the game over? Your code will stay, but you will have to unlock its commands again. "
        "The current game will stay in your saves.",
    "Сброс прогресса": "Reset progress",
    "Сбросить": "Reset",
    "Прогресс сброшен. Начинаем с гаража!": "Progress reset. It all starts in a garage!",
    "Подсказки (нажмите, чтобы открыть):": "Hints (click one to open it):",
    "Очистить": "Clear",
    "Очистить вывод": "Clear the output",
    "Подсказки": "Hints",
    "Показать список подсказок": "Show the list of hints",
    "Новое окно кода": "New code window",
    "Новые окна открывает улучшение «Окна кода» в магазине (M)":
        'New windows need the "Code windows" upgrade from the shop (M)',
    "код{n}": "code{n}",
    "бот{n}": "bot{n}",
    "# Этот код выполняет только бот {n}.": "# Only bot {n} runs this code.",
    "Новое окно кода «{name}»": 'New code window "{name}"',
    "Новое окно кода «{name}» для бота {n}": 'New code window "{name}" for bot {n}',
    "Чтобы боты взяли новый код, запустите программу ещё раз":
        "Run the program again so that the bots pick up the new code",
    "Бот {n}  (сейчас «{name}»)": 'Bot {n}  (now runs "{name}")',
    "Новые окна: купите «Окна кода» в магазине": 'New windows: buy "Code windows" in the shop',
    "Бот {n}: открыть «{name}»": 'Bot {n}: open "{name}"',
    "Отдельное окно для бота {n}": "A separate window for bot {n}",
    "«{new}» не подходит: имя окна должно быть именем Python (буквы, цифры, _).":
        "\"{new}\" won't work: a window name must be a Python name (letters, digits, _).",
    "Имя «{new}» уже занято.": 'The name "{new}" is already taken.',
    "Удалить окно кода «{name}» вместе с кодом?": 'Delete the code window "{name}" and its code?',
    "Удалить окно": "Delete window",
    "Удалить": "Delete",
    "Пример кода": "Example code",
    "Заменить код окна «main» стартовым примером?": 'Replace the code in the "main" window with the starter example?',
    "Заменить": "Replace",
    "до «{name}»: {money}": 'to "{name}": {money}',
    "Вершина карьеры": "Top of the career",
    "+{bonus}% к доходу": "+{bonus}% income",
    "Пауза  ·  F6 продолжить": "Paused  ·  F6 to continue",
    "Пауза при запуске": "Will start paused",
    "Работает: {name}": "Running: {name}",
    "Программа остановлена": "Program stopped",
    "Остановить": "Stop",

    # --- qt/codebar.py
    "бот {n}": "bot {n}",
    "все боты без своего окна": "all bots without their own window",
    "Щелчок — свернуть": "Click to collapse",
    "Щелчок — показать": "Click to bring to front",
    "Щелчок — открыть": "Click to open",
    "Новое окно кода: для всех или для одного бота": "New code window: for all bots or just one",

    # --- qt/menu.py
    "января": "January",
    "февраля": "February",
    "марта": "March",
    "апреля": "April",
    "мая": "May",
    "июня": "June",
    "июля": "July",
    "августа": "August",
    "сентября": "September",
    "октября": "October",
    "ноября": "November",
    "декабря": "December",
    "сегодня в {hm}": "today at {hm}",
    "вчера в {hm}": "yesterday at {hm}",
    "{day} {month} в {time}": "{month} {day} at {time}",
    "{day} {month} {year} в {time}": "{month} {day}, {year} at {time}",
    "Программируй ботов на Python и построй самую крутую компанию":
        "Program bots in Python and build the coolest company ever",
    "Настройки": "Settings",
    "Выход": "Exit",
    "Назад (Esc)": "Back (Esc)",
    "Экран": "Display",
    "Меняется сразу, перезапуск не нужен": "Changes right away, no restart needed",
    "Окно": "Window",
    "Полный экран": "Full screen",
    "Режим экрана": "Screen mode",
    "Окно во весь экран или полноэкранный режим": "A maximized window or full screen",
    "Масштаб интерфейса": "Interface scale",
    "Редактор кода": "Code editor",
    "Размер шрифта": "Font size",
    "Текст кода и номера строк": "Code text and line numbers",
    "Игра": "Game",
    "Частота кадров": "Frame rate",
    "Чем меньше кадров, тем меньше занят процессор": "Fewer frames are easier on the processor",
    "Макс.": "Max",
    "Счётчик кадров": "Frame counter",
    "Кадры в секунду в правом нижнем углу": "Frames per second in the bottom right corner",
    "10 с": "10 s",
    "20 с": "20 s",
    "60 с": "60 s",
    "Автосохранение": "Autosave",
    "Сохранить игру": "Save game",
    "Сейв добавлен. Игру можно продолжать: копия не изменится.":
        "Save added. You can keep playing: the copy will not change.",
    "Сейв удалён.": "Save deleted.",
    "Знакомство с игрой": "Introduction",
    "← → — листать   ·   Enter — дальше   ·   Esc — пропустить": "← →: turn pages   ·   Enter: next   ·   Esc: skip",
    "Сохранения": "Saves",
    "Добавить сейв": "Add save",
    "Удалить сейв": "Delete save",
    "Удалить сейв?": "Delete save?",
    "«{title}» удалится навсегда.": '"{title}" will be deleted forever.',
    "Открыть": "Open",
    "Открыта сейчас": "Open now",
    "Игра ещё не начата": "No game yet",
    "Ботов: {n}": "Bots: {n}",
    "Сохранение повреждено": "Damaged save",
    "Откроете другую игру — текущая останется в этом списке.":
        "When you open another game, the current one stays in this list.",
    "Других сохранений пока нет.": "No other saves yet.",
    "Не получилось: {e}": "It did not work: {e}",
    "Как часто игра сохраняется сама": "How often the game saves itself",
    "Звук": "Sound",
    "Сигналы о деньгах, заданиях и ошибках": "Cues for money, quests and errors",
    "Музыка": "Music",
    "Спокойная мелодия в меню и в игре": "A calm tune in the menu and in the game",
    "Выкл.": "Off",
    "Анимации": "Animations",
    "Плавные окна и меню, эффекты в офисе": "Smooth windows and menus, effects in the office",
    "Сбросить настройки": "Reset settings",
    "Перезапустить": "Restart",
    "Сохранить игру и перезапустить, чтобы применить изменения": "Save the game and restart to apply the changes",
    # палитры интерфейса
    "Палитра": "Palette",
    "Цвета окон, меню и кнопок": "Colors of windows, menus and buttons",
    "Ночь": "Night",
    "Фиалка": "Violet",
    "Океан": "Ocean",
    "Лес": "Forest",
    "Янтарь": "Amber",
    "Роза": "Rose",
    "Готово": "Done",
    "Применится после перезапуска": "Takes effect after a restart",
    "Размер текста, кнопок и окон": "Size of text, buttons and windows",
    "Tab, стрелки — выбор   ·   Esc — назад": "Tab, arrows: select   ·   Esc: back",
    "Стрелки — выбор   ·   Enter — открыть   ·   Esc — вернуться в игру":
        "Arrows: select   ·   Enter: open   ·   Esc: back to the game",
    "Стрелки — выбор   ·   Enter — открыть": "Arrows: select   ·   Enter: open",

    # --- qt/intro.py
    "Роботы работают за вас": "Robots do the work",
    "Боты носят задачи по офису и зарабатывают деньги. Сами они ничего не решают: "
    "что делать, говорит ваша программа на Python.":
        "Bots carry tasks around the office and earn money. They decide nothing on their own: "
        "your Python program tells them what to do.",
    "Взять, сделать, сдать": "Take, do, deliver",
    "Задачу берут во «Входящих», выполняют за столом и несут в «Отправку». "
    "Чем быстрее бот справится, тем больше заплатят.":
        "A bot takes a task from the Inbox, does it at a desk and brings it to the Outbox. "
        "The faster it is, the more you are paid.",
    "Программу пишете вы": "You write the program",
    "Команды идут сверху вниз, по одной в строке. Нажмите «Запустить» или Ctrl+Enter, и бот их выполнит. "
    "Опыт не нужен: первая программа уже начата, а справка всегда под рукой.":
        "Commands go from top to bottom, one per line. Press Run or Ctrl+Enter, and the bot carries them out. "
        "No experience needed: the first program is already started, and help is always at hand.",
    "Магазин открывает новое": "The shop unlocks new things",
    "За заработанные деньги вы получаете циклы, условия и другие команды, а ещё столы и новых ботов. "
    "Справка сразу покажет, как пользоваться покупкой.":
        "The money you earn buys loops, conditions and other commands, as well as desks and new bots. "
        "Help shows you at once how to use what you bought.",
    "Настроим под себя?": "Adjust a few things?",
    "Можно ничего не менять: всё это и многое другое есть в настройках.":
        "You can leave everything as it is: all this and more is in the settings.",
    "Дальше": "Next",
    "Назад": "Back",
    "Пропустить": "Skip",
    "Начать игру": "Start the game",

    # --- qt/officeview.py
    "3D на экране не заработало ({e})": "3D could not start on the screen ({e})",
    "3D недоступно ({e}), офис будет плоским.": "3D is not available ({e}), the office will be flat.",
    "Баланс": "Balance",
    "В минуту": "Per minute",
    "Входящие": "Inbox",
    "Ранг": "Rank",
    "Отдалить (−)": "Zoom out (−)",
    "Приблизить (+)": "Zoom in (+)",
    "Вписать": "Fit",
    "Вписать офис в окно (F или Home)": "Fit the office to the window (F or Home)",
    "пол": "floor",
    "«Входящие»: bot.take()": "Inbox: bot.take()",
    "«Отправка»: bot.deliver()": "Outbox: bot.deliver()",
    "кофемашина: bot.drink()": "coffee machine: bot.drink()",
    "стол «{kind}»: bot.work()": "{kind} desk: bot.work()",
    "место под новый стол": "place for a new desk",
    "   ·   боты: {bots}": "   ·   bots: {bots}",
    "   ·   щелчок: {action}": "   ·   click: {action}",
    "подобрать монету": "pick up the coin",
    "подбодрить бота {n}": "cheer on bot {n}",
    "открыть магазин": "open the shop",
    "открыть карьеру": "open the career window",
    "угостить бота {n}": "treat bot {n} to coffee",
    "клиент ответит через {n} с": "the client will answer in {n} s",
    "позвать клиента": "call a client",
    "Вы подобрали монету: +{money}": "You picked up a coin: +{money}",
    "Закрыть": "Close",
    "Привет!": "Hello!",
    "Спасибо!": "Thank you!",
    "Стараюсь!": "Doing my best!",
    "Бип-буп!": "Beep boop!",
    "Мы справимся!": "We can do it!",
    "Ускоряюсь!": "Speeding up!",
    "Кофе бы…": "I need coffee…",
    "Ой, гляньте мой код!": "Oops, check my code!",
    "Ошибка в программе": "Error in the program",
    "Работает: «{kind}»": "Working: {kind}",
    "Пьёт кофе": "Drinking coffee",
    "Несёт «{kind}» на отправку": "Taking {kind} to the outbox",
    "Несёт «{kind}» к столу": "Taking {kind} to a desk",
    "Без задачи": "No task",
    "Ждёт программу": "Waiting for a program",
    "Угостить": "Treat",
    "Кофе через {n} с": "Coffee in {n} s",
    "Чашка кофе: четверть запаса энергии": "A cup of coffee: a quarter of the energy",
    "Цвет": "Colour",
    "Перекрасить робота": "Recolour the robot",
    "Открыть программу этого бота": "Open this bot's program",
    "Роботы": "Robots",
    "Цвета роботов": "Robot colours",
    "Выберите робота и цвет. Можно и так: щёлкните по роботу в офисе и нажмите «Цвет».":
        "Pick a robot and a colour. You can also click a robot in the office and press Colour.",
    "Вернуть обычные цвета": "Restore the usual colours",
    "Клетка ({x}, {y}) — {what}{extra}": "Cell ({x}, {y}): {what}{extra}",

    # --- qt/pages.py
    "Выполните цель, и награда сразу придёт на счёт. На место выполненного задания встанет следующее.":
        "Reach a goal and the reward is yours at once. A new quest then takes its place.",
    "Все задания выполнены": "All quests are complete",
    "Недавно выполнено": "Recently completed",
    "Пока ничего: первое задание уже ждёт.": "Nothing yet: the first quest is waiting.",
    "выполнено {done} из {total}": "{done} of {total} complete",
    "Путь к вершине": "The way to the top",
    "Каждый новый ранг даёт +10% к доходу навсегда и новый вид офиса.":
        "Every new rank gives +10% income forever and a new look for the office.",
    "Статистика": "Statistics",
    "Всего заработано": "Total earned",
    "Задач сдано": "Tasks delivered",
    "Ботов": "Bots",
    "Столов": "Desks",
    "Множитель дохода": "Income multiplier",
    "Скорость ходьбы": "Walking speed",
    "Скорость работы": "Working speed",
    "Задача каждые": "New task every",
    "Сбросить прогресс": "Reset progress",
    "{n}  (быстро {pct:.0f}%)": "{n}  ({pct:.0f}% fast)",
    "{n} из {max}": "{n} of {max}",
    "{n:.1f} с": "{n:.1f} s",
    "новое": "new",
    "Следить за ботом {n}": "Follow bot {n}",
    "Пауза / продолжить (F6)": "Pause / continue (F6)",
    "Шаг: выполнить одну строку (F10)": "Step: run one line (F10)",

    # --- qt/panel.py
    "Закрыть (Esc)": "Close (Esc)",

    # --- qt/shop.py
    "Ваш офис": "Your office",
    "разовая покупка": "one-time purchase",
    "Купить · {cost}": "Buy · {cost}",
    "Нет места": "No room",
    "закрыто": "locked",
    "куплено": "bought",
    "максимум": "maximum",
    "Дерево улучшений": "Upgrade tree",
    "Стрелки ведут от вашего офиса к тому, что откроет покупка. Наведите курсор на "
    "карточку, чтобы прочитать описание; нажмите, чтобы купить. С клавиатуры: стрелки и Enter.":
        "The arrows lead from your office to what each purchase unlocks. Point at a card to read "
        "about it; click it to buy. On the keyboard: arrows and Enter.",
    "Не хватает {short}": "Need {short} more",
    "Сначала: {names}": "First: {names}",
    "Доход с задачи": "Income per task",
    "Задач в минуту": "Tasks per minute",
    "Запас энергии": "Energy capacity",
    "Боты": "Bots",
    "Столы «{kind}»": "{kind} desks",
    "В программе": "In your code",
    "   ·   накопится за {n} мин": "   ·   {n} min at your current income",
    "Куплено {owned} из {total}": "{owned} of {total} bought",
    "   ·   можно купить сейчас: {ready}": "   ·   you can buy now: {ready}",
    "ур. {level} из {max}": "level {level} of {max}",
    "Нужно купить: {names}": "Buy first: {names}",
    "В офисе нет места для новых столов": "There is no room for new desks in the office",
    "Куплено полностью": "Fully upgraded",
    "Нажмите на карточку, чтобы купить за {cost}": "Click the card to buy for {cost}",
    "Цена {cost}   ·   не хватает {short}": "Price {cost}   ·   you need {short} more",
    "Улучшения": "Upgrades",
    "Покупка открывает улучшения, к которым ведут её стрелки.":
        "Each purchase unlocks the upgrades its arrows point to.",

    # --- qt/widgets.py
    "Меньше": "Smaller",
    "Больше": "Bigger",

    # --- qt/office.py
    "ДОК": "DOC",
    "КОД": "CODE",
    "ДИЗ": "ART",
    "ИИ": "AI",
    "Отправка": "Outbox",
    "Кофе": "Coffee",

    # --- qt/office_iso.py
    "Входящие {n}/{max}": "Inbox {n}/{max}",

    # --- qt/gl3d.py
    "шейдер не собрался: {log}": "the shader did not compile: {log}",
    "видеокарте не хватило памяти на кадр": "the graphics card ran out of memory for the frame",
    "не удалось создать контекст OpenGL": "could not create an OpenGL context",
    "не удалось включить OpenGL": "could not turn on OpenGL",
    "нужен OpenGL 3.3, есть {major}.{minor}": "OpenGL 3.3 is required, this is {major}.{minor}",
    "OpenGL без видеокарты ({name})": "OpenGL runs without a graphics card ({name})",
    "видеокарта не поддерживает карту теней": "the graphics card does not support shadow maps",

    # --- techtree.py
    "Каждое улучшение открывает следующие по стрелкам. Наведите курсор на карточку, чтобы прочитать "
    "описание; нажмите, чтобы купить.":
        "Each upgrade unlocks the next ones along the arrows. Point at a card to read about it; click it "
        "to buy.",

    # --- render.py
    "КОФЕ": "COFFEE",

    # --- ui.py
    "# Окно «{name}». Кнопка ▶ в заголовке запускает этот код на всех ботах.\n"
    "# А ещё его можно подключить из другого окна:\n"
    "#     import {name}\n"
    "#     {name}.привет()\n"
    "\n"
    "def привет():\n"
    '    bot.say("Привет из окна {name}!")\n':
        '# Window "{name}". The ▶ button in its title bar runs this code on all bots.\n'
        "# You can also use it from another window:\n"
        "#     import {name}\n"
        "#     {name}.hello()\n"
        "\n"
        "def hello():\n"
        '    bot.say("Hello from {name}!")\n',
    "▶  Запустить": "▶  Run",
    "■  Стоп": "■  Stop",
    "Пример": "Example",
    "Ctrl+Enter — запустить   ·   Ctrl+N — новое окно   ·   Esc — скрыть окно":
        "Ctrl+Enter: run   ·   Ctrl+N: new window   ·   Esc: hide the window",
    "Подключить в другом окне: import {name}   ·   двойной щелчок по названию — переименовать":
        "Use it in another window: import {name}   ·   double-click the title to rename",
    "● работает": "● running",
    "Кнопка ▶ в заголовке окна кода запускает его код, ■ останавливает. «+ Новое окно» или Ctrl+N: "
    "ещё одно окно кода.":
        "The ▶ button in a code window's title bar runs its code, ■ stops it. \"+ New window\" or Ctrl+N "
        "opens one more code window.",
    "Окна можно таскать за заголовок и растягивать за правый нижний угол.":
        "Drag windows by the title bar and resize them by the bottom right corner.",
    "Офис двигается мышью, колёсико приближает, F — вписать в окно.":
        "Move the office with the mouse, zoom with the wheel, press F to fit it to the window.",
    "Загляните в «Задания» (клавиша Q): там цели с денежными наградами.":
        "Take a look at Quests (key Q): the goals there pay money.",
    "Начать игру заново? Деньги, улучшения и ранг пропадут.\n"
    "Ваш код останется, но команды для него придётся открыть заново.":
        "Start the game over? Your money, upgrades and rank will be lost.\n"
        "Your code will stay, but you will have to unlock its commands again.",
    "+  Новое окно": "+  New window",
    "Окна  ▾": "Windows  ▾",
    "   (открыто)": "   (open)",
    "+  Новое окно кода": "+  New code window",
    "Покупка открывает следующие улучшения по стрелкам. Наведите мышь на карточку, чтобы прочитать, "
    "что она даёт; щелчок по доступной — купить.":
        "Each purchase unlocks the next upgrades along the arrows. Point at a card to see what it gives; "
        "click an available one to buy it.",
    "●  Пауза  ·  F6 продолжить": "●  Paused  ·  F6 to continue",
    "●  Пауза при запуске": "●  Will start paused",
    "■  Остановить": "■  Stop",
    "●  Работает: {name}": "●  Running: {name}",
    "●  Остановлена": "●  Stopped",

    # --- main.py

    # --- startup.py, main.py
    "Python слишком старый: {have}, а нужен {need} или новее":
        "Python is too old: {have}, but {need} or newer is needed",
    "Установите новый Python: {url}":
        "Install a newer Python: {url}",
    "Удалите папку .venv рядом с игрой, если она есть: в ней остался старый Python":
        "Delete the .venv folder next to the game if there is one: it still has the old Python",
    "Запустите игру ещё раз":
        "Start the game again",
    "Не хватает файлов игры":
        "Some game files are missing",
    "Распакуйте архив целиком: main.py и папка office_game должны лежать рядом":
        "Unpack the whole archive: main.py and the office_game folder must be side by side",
    "Запускайте игру из распакованной папки, а не из архива":
        "Start the game from the unpacked folder, not from the archive",
    "Не установлен ни PySide6, ни Tkinter":
        "Neither PySide6 nor Tkinter is installed",
    "Поставьте библиотеки: {command}":
        "Install the libraries: {command}",
    "Windows не смогла загрузить библиотеку игры":
        "Windows could not load a library the game needs",
    "Установите Visual C++ для x64: {url}":
        "Install Visual C++ for x64: {url}",
    "Проверьте, что Python 64-битный":
        "Check that your Python is 64-bit",
    "Поставьте библиотеки заново: {command}":
        "Reinstall the libraries: {command}",
    "В Linux не хватает системной библиотеки":
        "A Linux system library is missing",
    "Для Ubuntu и Debian: {command}":
        "On Ubuntu and Debian: {command}",
    "Не хватает библиотеки {name}":
        "The {name} library is missing",
    "Если не помогло, удалите папку .venv рядом с игрой и запустите run.bat ещё раз":
        "If that did not help, delete the .venv folder next to the game and start run.bat again",
    "Если pip отказывает, сначала создайте окружение: python3 -m venv .venv":
        "If pip refuses, create an environment first: python3 -m venv .venv",
    "Нет доступа к файлу: {path}":
        "No access to the file: {path}",
    "Перенесите папку игры туда, где можно писать, например в «Документы»":
        "Move the game folder to a writable place, such as Documents",
    "Проверьте, что игра не запущена второй раз":
        "Check that the game is not already running",
    "Не найден экран":
        "No screen found",
    "Запускайте игру на рабочем столе, а не через удалённую консоль":
        "Start the game on a desktop, not through a remote console",
    "Игра не запустилась":
        "The game did not start",
    "Распакуйте архив целиком и запускайте BotOffice.exe из распакованной папки":
        "Unpack the whole archive and start BotOffice.exe from the unpacked folder",
    "Попробуйте плоский офис: BotOffice-2D.bat":
        "Try the flat office: BotOffice-2D.bat",
    "Попробуйте плоский офис: python main.py --2d":
        "Try the flat office: python main.py --2d",
    "Обновите драйвер видеокарты":
        "Update your video card driver",
    "Если окно не появится: {command}":
        "If no window appears: {command}",
    "Не получилось запустить Бот-Офис":
        "Bot Office could not start",
    "Что сделать:":
        "What to do:",
    "Подробности для разработчика: {path}":
        "Details for the developer: {path}",
    "Нажмите Enter, чтобы закрыть":
        "Press Enter to close",
    "А пока запускаю упрощённую версию на Tkinter.":
        "Starting the simpler Tkinter version for now.",
    # --- испытания
    "Один в поле":
        "One-bot show",
    "Один бот и два стола «Документы». Сдайте как можно больше задач.":
        "One bot and two Documents desks. Deliver as many tasks as you can.",
    "Уставший бот работает в 2,5 раза медленнее. Кофемашина стоит на клетке (7, 0).":
        "A tired bot is 2.5 times slower. The coffee machine is on cell (7, 0).",
    "Ни одного опоздания":
        "Never late",
    "Три бота. Сдавайте задачи вовремя: первое опоздание заканчивает попытку.":
        "Three bots. Deliver on time: the first late task ends the attempt.",
    "bot.take() берёт самую старую задачу. Не держите её в руках, пока пьёте кофе.":
        "bot.take() takes the oldest task. Don't hold it while you drink coffee.",
    "Тесный офис":
        "Crowded office",
    "Восемь ботов и всего два стола. Заработайте как можно больше.":
        "Eight bots and only two desks. Earn as much as you can.",
    "За столом помещается один бот. Проверяйте office.desk_busy(x, y) и берите ту задачу, чей стол свободен.":
        "Only one bot fits at a desk. Check office.desk_busy(x, y) and take the task whose desk is free.",
    "Бронза":
        "Bronze",
    "Серебро":
        "Silver",
    "Золото":
        "Gold",
    "Результат: {score}":
        "Result: {score}",
    "Задача сдана с опозданием, попытка закончилась раньше времени":
        "A task was delivered late, so the attempt ended early",
    "Это новый рекорд!":
        "This is a new record!",
    "Рекорд: {score}":
        "Record: {score}",
    "{medal}: от {score}":
        "{medal}: from {score}",
    "{medal}! Испытание «{title}»":
        "{medal}! Trial \"{title}\"",
    "Пока без медали. Испытание «{title}»":
        "No medal yet. Trial \"{title}\"",
    "Испытания":
        "Trials",
    "Испытание":
        "Trial",
    "Результат":
        "Result",
    "Осталось":
        "Time left",
    "Ещё не пройдено":
        "Not tried yet",
    "Выйти":
        "Leave",
    "Выйти из испытания":
        "Leave the trial",
    "Три минуты в готовом офисе, решает только ваша программа. Открыты все команды, даже ещё не купленные. Ваша игра на это время замирает.":
        "Three minutes in a ready-made office, and only your program matters. All commands are open, even those you haven't bought yet. Your own game stands still meanwhile.",
    "Часы идут с нажатия «Запустить». Каждый запуск начинает попытку заново, остановка её отменяет.":
        "The clock starts when you press Run. Every run starts the attempt over, stopping cancels it.",
    "золото: {n} из {total}":
        "gold: {n} of {total}",
    "Программа остановлена на время испытания":
        "Your program is stopped for the trial",
    "Испытание «{title}»: {goal}":
        "Trial \"{title}\": {goal}",
    "Проверьте код и нажмите «Запустить»: пойдут часы":
        "Check your code and press Run: the clock will start",
    "Вы снова в своём офисе. Запустите программу, чтобы боты продолжили работу":
        "You are back in your office. Run your program so the bots get back to work",
    "Попытка отменена. «Запустить» начнёт испытание заново":
        "The attempt is cancelled. Run starts the trial over",
    "Скачать":
        "Download",
    "Вышла версия {v}":
        "Version {v} is out",
    "У вас {v}. Скачайте архив, закройте игру и замените её папку. Сохранения не пропадут.":
        "You have {v}. Download the archive, close the game and replace its folder. Your saves are safe.",
    "У вас {v}. На странице выпуска написано, что нового.":
        "You have {v}. The release page tells what's new.",
}
