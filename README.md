<div align="center">

<img src="docs/banner.png" alt="Бот-Офис" width="100%">

<br><br>

**Вы пишете код, а роботы работают за вас.**

### [Скачать для Windows](https://github.com/lehaverholancev87-debug/Chingo05-Game/releases/latest/download/BotOffice-Windows.zip)

[![Последняя версия](https://img.shields.io/github/v/release/lehaverholancev87-debug/Chingo05-Game?label=версия)](https://github.com/lehaverholancev87-debug/Chingo05-Game/releases/latest)
[![tests](https://github.com/lehaverholancev87-debug/Chingo05-Game/actions/workflows/tests.yml/badge.svg)](https://github.com/lehaverholancev87-debug/Chingo05-Game/actions/workflows/tests.yml)

<br>

<img src="docs/gameplay.gif" alt="Игровой процесс" width="85%">

</div>

<br>

## Об игре

Роботы носят задачи по офису и зарабатывают деньги. Что им делать, решает ваш код на Python.

Начинаете с одного бота и пары простых команд. Циклы, условия и функции открываются по ходу игры.

При первом запуске игра коротко покажет, что к чему.

Игра есть на русском и английском. Язык, звук, музыка и масштаб интерфейса меняются в настройках. Сохранений может быть несколько: они в главном меню, там же между ними можно переключаться.

<br>

## Запуск

### Windows

1. [Скачайте игру](https://github.com/lehaverholancev87-debug/Chingo05-Game/releases/latest/download/BotOffice-Windows.zip), около 60 МБ
2. Распакуйте архив целиком
3. Откройте `BotOffice.exe`

Python ставить не нужно. Если Windows покажет синее окно SmartScreen, нажмите «Подробнее», затем «Выполнить в любом случае»: у игры нет платной цифровой подписи.

Если 3D тормозит, откройте `BotOffice-2D.bat`: офис будет плоским.

<details>
<summary><b>Linux, macOS и запуск из исходников</b></summary>

<br>

Нужен [Python](https://www.python.org/downloads/) 3.10 или новее. [Скачайте исходники](https://github.com/lehaverholancev87-debug/Chingo05-Game/archive/refs/heads/main.zip) и распакуйте их целиком.

На Windows откройте `run.bat`: в первый раз он сам поставит всё нужное. На Linux и macOS выполните в папке игры:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python main.py
```

Плоский офис: `python main.py --2d`

</details>

<details>
<summary><b>Как обновить и не потерять игру?</b></summary>

<br>

**BotOffice.exe:** скачайте новую версию и замените папку с игрой. Сохранения лежат отдельно, в `%LOCALAPPDATA%\BotOffice`.

**Исходники:** перенесите в новую версию из старой папки `save.json`, `settings.json` и папку `saves`.

Чтобы перейти с исходников на `BotOffice.exe`, скопируйте эти же файлы в `%LOCALAPPDATA%\BotOffice`.

</details>

<details>
<summary><b>Не запускается?</b></summary>

<br>

Игра сама напишет причину и что сделать. Если это `BotOffice.exe`, распакуйте архив целиком и попробуйте `BotOffice-2D.bat`.

Если запускаете из исходников, чаще всего помогает одно из этого:

- Проверьте версию: `python --version`, нужна 3.10 или новее.
- Поставьте библиотеки: `python -m pip install -r requirements.txt`
- Окно пустое или сразу закрывается: `python main.py --2d`, на Windows `run.bat --2d`
- Удалите папку `.venv` и запустите ещё раз.
- Ubuntu и Debian: `sudo apt install libgl1 libegl1 libxcb-cursor0`

Не помогло? Подробности лежат в файле `error.log`: рядом с игрой, а у `BotOffice.exe` в `%LOCALAPPDATA%\BotOffice`.

</details>

> [!WARNING]
> Код в игре имеет полный доступ к компьютеру. Не запускайте чужие программы и сохранения, не прочитав их.

<br>

## Первая программа

```python
bot.move("left")
bot.take()
```

Бот подходит к «Входящим» и берёт задачу. Дальше допишите сами: стол, потом «Отправка».

Подсказки уже лежат в редакторе, а готовую программу запускает одна кнопка.

<div align="center">
<br>
<img src="docs/start.png" alt="Новая игра: первая программа и гараж" width="85%">
</div>

<br>

## Новые команды

Они покупаются в магазине на заработанные деньги. Одни покупки открывают путь к другим.

<div align="center">
<br>
<img src="docs/unlock.png" alt="Магазин с деревом улучшений" width="85%">
</div>

<br>

После покупки сразу открывается короткий урок с примером.

<div align="center">
<br>
<img src="docs/lesson.png" alt="Урок про условия в справке" width="85%">
</div>

<br>

<details>
<summary>Все команды</summary>

<br>

| Команда | Что делает |
|---|---|
| `bot.move("right", 3)` | пройти три шага |
| `bot.take()` | взять задачу |
| `bot.work()` | выполнить её за столом |
| `bot.deliver()` | сдать и получить деньги |
| `bot.say("Привет")` | сказать |
| `bot.wait(1)` | подождать |
| `bot.drink()` | выпить кофе |
| `bot.go_to(x, y)` | дойти до клетки |
| `bot.find_desk()` | найти свободный стол |
| `bot.x`, `bot.y`, `bot.task`, `bot.energy` | что бот знает о себе |
| `office.inbox`, `office.outbox`, `office.coffee` | где что стоит |
| `office.desks()`, `office.tasks()` | столы и очередь задач |

Остальное есть в справке игры, клавиша <kbd>H</kbd>.

</details>

<br>

## Команда

Наймите до восьми ботов. Они выполняют одну программу, или у каждого может быть своя.

Следите, чтобы они не толпились у одного стола и вовремя пили кофе: уставший бот работает медленнее.

<div align="center">
<br>
<img src="docs/team.png" alt="Боты за работой" width="85%">
</div>

Любого бота можно перекрасить: окно «Роботы», клавиша <kbd>B</kbd>.

<br>

## Помощь мышью

Пока программа работает, ботам можно помогать. Наведите курсор на офис: подсказка внизу скажет, что будет от щелчка.

<div align="center">
<br>
<img src="docs/click.png" alt="Карточка бота, по которому щёлкнули" width="85%">
</div>

<br>

| Щелчок | Что будет |
|---|---|
| по боту | он ободрится и быстрее закончит работу за столом, а рядом откроется его карточка: энергия, кофе, цвет и код |
| по «Входящим» | клиент сразу пришлёт новую задачу |
| по кофемашине | чашка кофе самому уставшему боту |
| по монете на полу | деньги ваши, если успеете: через 20 секунд она пропадёт |

В испытаниях помощь не действует: там всё решает код.

<br>

## Ранги

Заработайте $1 500 000 и пройдите путь от гаража до самой крутой компании.
С каждым рангом офис меняется, а доход растёт на 10%.

<div align="center">
<br>
<img src="docs/themes.png" alt="Семь видов офиса" width="100%">
</div>

<br>

## Испытания

Готовый офис, три минуты и ваша программа. Условия в каждой попытке одинаковые, поэтому медаль зависит только от кода. Окно открывает клавиша <kbd>T</kbd>, ваша игра на это время замирает.

| Испытание | Условия |
|---|---|
| Один в поле | один бот и два стола |
| Ни одного опоздания | первая опоздавшая задача заканчивает попытку |
| Тесный офис | восемь ботов и всего два стола |

<br>

## Управление

| Клавиша | Действие |
|:---:|---|
| <kbd>Tab</kbd> | меню окон (в редакторе <kbd>Ctrl</kbd>+<kbd>Tab</kbd>) |
| <kbd>C</kbd> | код |
| <kbd>O</kbd> | вывод |
| <kbd>M</kbd> | магазин |
| <kbd>Q</kbd> | задания |
| <kbd>H</kbd> | справка |
| <kbd>K</kbd> | карьера |
| <kbd>T</kbd> | испытания |
| <kbd>B</kbd> | роботы и их цвета |
| <kbd>Ctrl</kbd>+<kbd>N</kbd> | новое окно кода |
| <kbd>Ctrl</kbd>+<kbd>Enter</kbd> | запустить код |
| <kbd>F6</kbd> | пауза |
| <kbd>F10</kbd> | один шаг программы |
| <kbd>F</kbd> или <kbd>Home</kbd> | показать весь офис |
| <kbd>+</kbd> / <kbd>−</kbd> или колесо мыши | масштаб |
| левая кнопка мыши | двигать офис |
| правая кнопка мыши | крутить офис (в 3D) |
| <kbd>Esc</kbd> | закрыть окно или открыть меню |
| <kbd>Ctrl</kbd>+<kbd>S</kbd> | сохранить |
