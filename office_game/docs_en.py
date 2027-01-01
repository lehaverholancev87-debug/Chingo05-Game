"""Английская справка, подсказки и примеры кода. Разделы, их порядок и виды блоков те же, что в docs.py
(проверяет tests/test_i18n.py); id и условия открытия берутся оттуда."""

from . import config as C

STARTER_CODE = '''# A program for the bot: commands run from top to bottom.
# To start it, press the Run button or Ctrl+Enter.

bot.move("left")    # one step to the Inbox
bot.take()          # take a task

# Now write the rest yourself:
# 1. Walk to the desk at cell (3, 2).
#    Three steps to the right: bot.move("right", 3)
# 2. Do the task: bot.work()
# 3. Walk to the Outbox at (13, 4)
#    and deliver the task: bot.deliver()
'''

DEFAULT_CODE = '''# EVERY bot runs this code at the same time.
# The variable bot is the bot itself, office is the office.
# Run: the ▶ button in this window's title bar (or Ctrl+Enter).  Stop: ■.

def walk(x, y):
    """Simple walking: first left or right, then up or down."""
    while bot.x < x:
        bot.move("right")
    while bot.x > x:
        bot.move("left")
    while bot.y < y:
        bot.move("down")
    while bot.y > y:
        bot.move("up")


while True:
    # 1. Go to the Inbox and take a task
    walk(*office.inbox)
    if not bot.take():
        bot.wait(0.5)          # no tasks, wait a little
        continue

    # 2. Go to a desk of the right type and work
    desk = office.desks(bot.task)[0]
    walk(*desk)
    while not bot.work():      # the desk is busy: wait for our turn
        bot.wait(0.3)

    # 3. Carry the result to the Outbox and get paid
    walk(*office.outbox)
    money = bot.deliver()
    print("Earned", money)
'''

_TIRED = f"{C.TIRED_FACTOR:g}"
_NAMES = {"doc": "Documents", "code": "Code", "design": "Design", "ai": "AI"}

# id раздела: (заголовок, подзаголовок, блоки)
SECTIONS = {
    "basics": (
        "How it works",
        "Bots run your Python program. Your job is to write it.",
        [
            ("p", "You manage the office, but you do none of the work yourself: the bots work, and you write "
                  "the program for them. At first there are only a few commands; you unlock the rest in the Shop. "
                  "Tasks arrive in the Inbox (the tray on the left). A bot must take a task, do it at a desk "
                  "of the right type and deliver it to the Outbox (the tray on the right)."),
            ("p", "The same program runs on EVERY bot at the same time. In the program, bot means the bot itself: "
                  "bot.take() says \"bot, take a task\"."),
            ("list", [
                "Run: the ▶ button in the code window's title bar, or Ctrl+Enter.",
                "Stop: the ■ button. The bots drop whatever they are doing.",
                "An error in the code stops the bot. The Output window shows the message and the line number.",
            ]),
            ("p", "The sooner a task is delivered after it appears, the more it pays: ×1.5 in the first half of "
                  "the time limit (FAST!), ×1.0 on time, and less when late, down to ×0.4. "
                  f"Each new rank adds +{int(C.RANK_BONUS * 100)}% to your income."),
            ("p", f"Coordinates: x grows to the right (0..{C.GRID_W - 1}), y grows downward (0..{C.GRID_H - 1}). "
                  "Point at a cell with the mouse to see its coordinates."),
            ("code", 'bot.say("Hello!")'),
        ]),
    "movement": (
        "Moving around",
        "bot.move(direction) and bot.move(direction, steps).",
        [
            ("p", 'bot.move("up" | "down" | "left" | "right") makes one step. It returns False if there is '
                  'a wall ahead. Russian words work too: "вверх", "вниз", "влево", "вправо".'),
            ("p", 'bot.move("right", 3) makes three steps in a row. If the wall is closer, the bot stops at it, '
                  'so bot.move("left", 13) always brings it to the left wall.'),
            ("p", "Until you buy \"Bot sensors\", every run starts from the same place: "
                  f"bot 1 stands on cell {C.BOT_START[0]}."),
            ("code", 'bot.move("right", 3)\nbot.move("up", 2)'),
        ]),
    "tasks": (
        "Tasks: take, do, deliver",
        "bot.take(), bot.work(), bot.deliver() and the task types.",
        [
            ("list", [
                f"bot.take() takes the first task. The bot must stand on the Inbox, at first it is cell {C.INBOX_POS}.",
                'bot.take("code") takes the first task of the given type.',
                "bot.work() does the task. The bot must stand at a desk of the same type. "
                f"The first desk is on cell {C.DESK_SLOTS[0]}.",
                f"bot.deliver() hands in a finished task. The bot must stand on the Outbox, at first it is cell {C.OUTBOX_POS}. "
                "It returns the money you earned.",
            ]),
            ("p", "If the command can't be done (no tasks, the desk is busy or of the wrong type), "
                  "it returns False."),
            ("p", "You can move desks, trays and the coffee machine (key R). The hint under the cursor shows where "
                  "each thing is now. If your program has steps written as numbers, change them after that."),
            ("p", "Task types and rewards:"),
            ("list", [f'"{kind}": {name}, ${C.TASK_TYPES[kind]["reward"]}' for kind, name in _NAMES.items()]),
            ("p", "Only tasks that you have desks for arrive. You can buy new desks in the Shop."),
            ("code", "bot.take()       # at the Inbox\n"
                     "bot.work()       # at the desk\n"
                     "bot.deliver()    # at the Outbox"),
        ]),
    "loops": (
        "Loops: while and for",
        "Repeat commands without pressing Run every time.",
        [
            ("p", "while True: repeats everything indented below it until you press Stop. "
                  "The Tab key makes the indent."),
            ("code", 'while True:\n'
                     '    bot.say("There")\n'
                     '    bot.move("right", 5)\n'
                     '    bot.say("And back")\n'
                     '    bot.move("left", 5)'),
            ("p", "for repeats as many times as you need:"),
            ("code", 'for i in range(3):\n    bot.say("Step")\n    bot.move("up")'),
            ("p", "To keep the work going round and round, the bot must return to the Inbox at the end of "
                  'the program. From the Outbox that is bot.move("left", 13).'),
        ]),
    "logic": (
        "Conditions: if and not",
        "Do something only when it is needed.",
        [
            ("p", "bot.take() returns True if the bot took a task and False if there are none. "
                  "if runs the commands under it only when the condition is true, else runs when it is false."),
            ("code", 'if bot.take():\n    bot.move("right", 3)\nelse:\n    bot.wait(1)'),
            ("p", "not turns True into False and False into True. Here is how to wait until a desk is free:"),
            ("code", "while not bot.work():\n    bot.wait(0.3)"),
        ]),
    "sensors": (
        "Bot sensors",
        "bot.x, bot.y, bot.task, bot.energy: the bot knows all about itself.",
        [
            ("list", [
                "bot.x and bot.y are the bot's coordinates, bot.pos is the same as a pair (x, y);",
                "bot.id is the bot's number (1, 2, 3...);",
                'bot.task is the type of the task in hand: "doc", "code", "design", "ai" or None;',
                "bot.task_done is True if the task in hand is already done;",
                "bot.energy and bot.max_energy are the energy now and its limit.",
            ]),
            ("p", "Now the bot can reach a cell from anywhere. Running the program no longer puts bots back in "
                  "their places, and new bots stand on other cells, so walk by coordinates:"),
            ("code", 'while bot.x > 0:\n    bot.move("left")\nwhile bot.y < 4:\n    bot.move("down")\n'
                     'while bot.y > 4:\n    bot.move("up")\nbot.take()'),
        ]),
    "functions": (
        "Variables and functions",
        "Remember a value, and turn several commands into one of your own.",
        [
            ("p", "A variable keeps a value under a name:"),
            ("code", 'money = bot.deliver()\nprint("Earned", money)'),
            ("p", "def creates your own command. This one walks to any cell, first left or right, "
                  "then up or down:"),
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
                     'walk(0, 4)\n'
                     'bot.take()'),
        ]),
    "office": (
        "Facts about the office",
        "The office object: where trays and desks are, which tasks are waiting, how much money you have.",
        [
            ("list", [
                "office.inbox, office.outbox, office.coffee are coordinates (x, y), even after you move things;",
                "office.inboxes lists all Inbox trays if you bought more; they share the same tasks;",
                "office.width, office.height are the size of the office;",
                'office.tasks() lists the types of tasks in the Inbox, for example ["doc", "code"];',
                'office.desks() lists the coordinates of all desks, office.desks("code") only of "code" desks;',
                "office.desk_busy(x, y) is True if someone is working at that desk;",
                "office.bots() lists the positions of all bots, office.bot_count is how many there are;",
                "office.money is how much money you have, office.time is the game time in seconds.",
            ]),
            ("code", 'if "ai" in office.tasks():\n'
                     '    bot.take("ai")\n'
                     'else:\n'
                     '    bot.take()'),
        ]),
    "windows": (
        "Code windows and import",
        "Use several code windows, and bring code from one window into another with import.",
        [
            ("p", "The \"+\" button at the bottom of the screen (or Ctrl+N) opens a new window with its own code. "
                  "The ▶ button in a window's title bar runs the code of THAT window on all bots, "
                  "■ stops it."),
            ("p", "You can give a window to one bot: choose \"+\", then \"A separate window for bot 2\", or pick "
                  "the bot at the bottom of the window. From the next run, bot 2 runs the code of its own window, "
                  "and the others run the shared code."),
            ("p", "Code windows always stay on screen. The \"–\" button collapses a window into its title bar. The "
                  "same button, or the tab at the bottom, opens the code again. "
                  "The square button, or a double click on the title bar, makes the code fill the screen."),
            ("p", "Code from another window is imported as a module named after that window. Double-click the "
                  "window's title to rename it (window name = module name). All code windows are "
                  "in the Tab menu."),
            ("code", "import code2\ncode2.hello()"),
            ("p", "What you print() appears in the Output window (key O)."),
        ]),
    "energy": (
        "Energy and coffee",
        "A tired bot works slower. A cup of coffee, bot.drink(), gives a quarter of the energy.",
        [
            ("p", f"A step costs {C.ENERGY_MOVE} energy, doing a task costs {C.ENERGY_WORK}. "
                  f"With no energy left, a bot works {_TIRED} times slower."),
            ("p", f"The coffee machine is on cell {C.COFFEE_POS} at first, and office.coffee knows where it is now: bot.drink() "
                  f"pours a cup that gives {C.DRINK_SHARE:.0%} of the full energy. Need more? Drink again. From the first desk (3, 2) it is two steps up and four to the right."),
            ("code", 'bot.move("up", 2)\n'
                     'bot.move("right", 4)\n'
                     'for i in range(4):\n'
                     '    bot.drink()'),
            ("p", "With \"Bot sensors\" the bot can drink coffee only when it needs to: bot.energy is how much "
                  "energy is left, bot.max_energy is the limit (it grows with \"Bigger batteries\"). Conditions help here: "
                  "if bot.energy < 40 decides whether to go to the coffee machine, else says what a fresh bot does, "
                  "and while bot.energy < 90 pours cups until it is fresh."),
        ]),
    "talk": (
        "Messages: say and print",
        "bot.say() shows a bubble above the bot, print() writes a line in the Output window.",
        [
            ("p", 'bot.say("text") shows a speech bubble above the bot. It is a handy way to see '
                  "what the bot is doing right now."),
            ("p", "print(...) writes to the Output window (key O). Every line starts with the bot's number."),
            ("code", 'bot.say("Off to get coffee")\n'
                     'print("Delivered and got", bot.deliver())'),
        ]),
    "waiting": (
        "Waiting",
        "bot.wait(seconds) is a pause for when there is nothing to do.",
        [
            ("p", "bot.wait(seconds) makes the bot wait (0.5 s if you give no number). Use it when there are no "
                  "tasks or the desk is busy, so that the loop doesn't spin for nothing."),
            ("code", "while not bot.take():\n"
                     "    bot.wait(0.5)"),
        ]),
    "go_to": (
        "Navigator: bot.go_to",
        "Walk to a cell with one command.",
        [
            ("p", "bot.go_to(x, y) leads the bot to a cell (first left or right, then up or down). "
                  "You can also pass a pair: bot.go_to(office.inbox). "
                  "It returns False if a wall is in the way."),
            ("p", "You no longer need your own walk() function:"),
            ("code", "bot.go_to(office.inbox)\n"
                     "if bot.take():\n"
                     "    bot.go_to(office.desks(bot.task)[0])\n"
                     "    while not bot.work():\n"
                     "        bot.wait(0.3)\n"
                     "    bot.go_to(office.outbox)\n"
                     "    bot.deliver()"),
        ]),
    "find_desk": (
        "Scanner: bot.find_desk",
        "The nearest free desk for the task in hand.",
        [
            ("p", "bot.find_desk() returns the coordinates (x, y) of the nearest free desk for the task "
                  'in hand, or None. You can name the type: bot.find_desk("code").'),
            ("p", "The desk it finds is reserved for this bot, so other bots won't get it: "
                  "no more queues at the same desk."),
            ("code", "desk = bot.find_desk()\n"
                     "while desk is None:\n"
                     "    bot.wait(0.3)\n"
                     "    desk = bot.find_desk()\n"
                     "walk(*desk)\n"
                     "bot.work()"),
        ]),
    "tips": (
        "Speed and strategy",
        "How to keep bots out of each other's way and earn more.",
        [
            ("list", [
                "Bots with the same code crowd around the same desk. Share out the desks by bot.id.",
                "Let a tired bot drink coffee when it passes the coffee machine.",
                "Buy the \"GPS navigator\" and the \"Desk scanner\": your code will get shorter.",
                "Fast motors and powerful processors speed everything up without touching the code.",
            ]),
            ("code", "desks = office.desks(bot.task)\n"
                     "desk = desks[bot.id % len(desks)]"),
        ]),
    "tips_pro": (
        "Strategy for growth",
        "Take expensive tasks first and avoid busy desks.",
        [
            ("p", "Expensive tasks pay better: take them first if there are any in the Inbox."),
            ("code", 'for kind in ("ai", "design", "code", "doc"):\n'
                     '    if kind in office.tasks() and bot.take(kind):\n'
                     '        break'),
            ("p", "Don't queue for a busy desk. Find a free one with office.desk_busy:"),
            ("code", "free = [d for d in office.desks(bot.task) if not office.desk_busy(*d)]\n"
                     "desk = free[0] if free else office.desks(bot.task)[0]"),
            ("p", "Being late is expensive: make sure you have enough bots for the flow of tasks. "
                  "\"Marketing\" speeds up the flow, so buy it together with new bots."),
        ]),
    "debug": (
        "Debugging: pause and step",
        "Freeze the program and go through it step by step.",
        [
            ("p", "The Pause and Step buttons in the code window help you see what the bots are doing. Pause "
                  "freezes the program without resetting it. Step runs one line and pauses again."),
            ("p", "While the program runs, the editor highlights the line the bot is on. "
                  "If the bot stopped with an error, the line with the error is highlighted."),
            ("p", "Add bot.say() or print() where you suspect a problem to see the values of your variables."),
            ("code", 'print("reached the desk")\nprint("result:", bot.work())'),
        ]),
    "quests": (
        "Quests",
        "Goals with rewards: the Quests window (key Q).",
        [
            ("p", "The Quests window shows three goals at once: deliver some tasks, don't be late, "
                  "drink coffee, reach a certain income. When you reach a goal, you get the reward "
                  "at once and the next goal takes its place."),
            ("p", "The hint under each goal says which command to try. If a quest is completed while "
                  "the window is closed, a dot appears on the Windows button."),
        ]),
    "trials": (
        "Trials",
        "Three minutes in a ready-made office and a medal for the result: the Trials window (key T).",
        [
            ("p", "In a trial everything is the same on every attempt: bots, desks, upgrades and the order of tasks. "
                  "The result depends only on your program. All commands are open, even those you haven't bought yet."),
            ("list", [
                "Press Start and look around the office. The clock is not running yet.",
                "Run starts the attempt. Every new run starts it over.",
                "If you stop the program, the attempt does not count.",
            ]),
            ("p", "Your own game stands still meanwhile, your money and upgrades do not change. The best result "
                  "and the medal stay in your save."),
        ]),
    "keys": (
        "Keyboard shortcuts",
        "Windows, running, debugging and the camera from the keyboard and mouse.",
        [
            ("list", [
                "C: the main code window, \"main\"",
                "O: the Output window",
                "M: the Shop window",
                "Q: the Quests window",
                "H: the Help window",
                "K: the Career window",
                "T: the Trials window",
                "B: the Robots window, bot colours",
                "Click a bot: cheer it on, and it finishes its desk work sooner. Its card opens next to it",
                "Click the Inbox: call a client with a new task",
                "Click the coffee machine: treat the most tired bot",
                "Click a coin on the floor: grab it before it disappears",
                "Ctrl+N: new code window",
                "Esc: close the window",
                "Ctrl+Enter: run the code of the window you are typing in",
                "Ctrl+S: save the game",
                "Tab: windows menu (Ctrl+Tab in the editor)",
                "Tab / Shift+Tab: indent / remove the indent (in the editor)",
                "F6: pause / continue the program",
                "F10: step, the selected bot runs one line",
                "F or Home: fit the office to the window",
                "R: arrange furniture. Pick a thing up with the mouse, Esc lets it go",
                "+ / −: zoom the office in / out",
                "Mouse wheel over the office: zoom to the pointer",
                "Left button on the floor, or middle button: move the office",
                "Right button: rotate the office (in 3D)",
            ]),
            ("p", "The letter keys also work with a Russian keyboard layout."),
        ]),
}

# (id, заголовок, абзацы)
HINTS = [
    ("run", "How to run your code", [
        "The Run button in a code window's title bar runs its code on all bots at once. "
        "The square next to it stops the program. From the keyboard: Ctrl+Enter.",
        "If there is an error in the code, its line turns red, and the Output window opens and tells you "
        "what happened.",
    ]),
    ("scripts", "Several code windows", [
        "The \"+\" button at the bottom of the screen makes one more code window: for all bots or for just one, "
        "for example bot 2.",
        "Next to it are the tabs of all code windows: a click collapses a window or opens it again. "
        "The square in a window's title bar makes the code fill the screen.",
        "New windows come with the \"Code windows\" upgrade from the Shop. Code from another window is imported "
        "as a module: import code2, then code2.hello(). Double-click a window's title to rename it.",
    ]),
    ("windows", "Windows on the screen", [
        "The Tab key, or the same button at the top, opens the windows menu: shop, quests, career, help "
        "and code windows. In the editor Tab makes an indent, so press Ctrl+Tab there. Each has its own key: C, O, M, Q, K, T, B, H.",
        "Drag windows by the title bar and resize them by any edge. They snap to the screen edges "
        "and to each other. Esc closes a window, but code windows stay on screen.",
    ]),
    ("office", "The office and the camera", [
        "Drag the office with the mouse, zoom to the pointer with the wheel, and hold the right button to "
        "rotate it. F or the Fit button brings back the usual view.",
        "Point at a floor cell and the game shows its coordinates. They are handy to use in your code.",
    ]),
    ("money", "Quests and upgrades", [
        "Quests (key Q) are goals that pay money. You get the reward right away.",
        "The Shop (key M) has the upgrade tree: branches grow from your office, and each purchase "
        "unlocks the next ones. New commands for your code are there too, starting with \"Loops\".",
        "The Looks tab next to it has hats for robots and backgrounds for the office.",
    ]),
    ("debug", "Pause and step-by-step debugging", [
        "F6 pauses the program and continues it. F10 is a step: the selected bot runs "
        "one line. Choose the bot with the buttons on the debug bar in the \"main\" code window.",
    ]),
]
