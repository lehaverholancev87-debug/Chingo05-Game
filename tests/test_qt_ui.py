"""Тесты Qt-интерфейса (office_game/qt). Без экрана: QT_QPA_PLATFORM=offscreen.
Пропускаются, если PySide6 не установлен."""

import json
import os
import sys
import tempfile
import time
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32" and os.environ.get("QT_QPA_PLATFORM") == "offscreen":
    os.environ.setdefault("QT_QPA_FONTDIR", "C:/Windows/Fonts")

try:
    from PySide6.QtCore import QEvent, QPointF, Qt
    from PySide6.QtGui import QMouseEvent
    from PySide6.QtWidgets import QApplication
    HAS_QT = True
except ImportError:
    HAS_QT = False

from office_game import config as C
from office_game import docs as D
from office_game import lessons


def pump(ms=0):
    end = time.perf_counter() + ms / 1000
    while True:
        QApplication.processEvents()
        if time.perf_counter() >= end:
            break
        time.sleep(0.005)


def pump_until(cond, timeout_ms=3000):
    """Крутить цикл событий, пока cond() не станет истинным (на медленных машинах CI таймеры запаздывают)."""
    end = time.perf_counter() + timeout_ms / 1000
    while not cond() and time.perf_counter() < end:
        QApplication.processEvents()
        time.sleep(0.005)
    return cond()


@unittest.skipUnless(HAS_QT, "нет PySide6")
class QtUiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from office_game.qt import app as A
        from office_game.qt.panel import Panel
        cls.A = A
        cls.qapp = A.setup_qapp([])
        Panel.animate = False

    def make(self, save=None):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.tmp.name, "save.json")
        if save is not None:
            with open(self.path, "w", encoding="utf-8") as f:
                json.dump(save, f, ensure_ascii=False)
        app = self.A.App(save_path=self.path)
        app.ask = lambda *a, **k: True
        app.resize(1400, 900)
        app.show()
        pump(50)
        self.app = app
        return app

    def setUp(self):
        lessons.unlock_all(self.make().world)     # новая игра начинается почти без команд
        self.app.help_seen |= D.LESSON_SECTIONS

    def tearDown(self):
        self.app.shutdown()
        self.app.close()
        self.app.deleteLater()
        pump()
        self.tmp.cleanup()

    def reopen(self):
        self.app.shutdown()
        self.app.close()
        self.app.deleteLater()
        app = self.A.App(save_path=self.path)
        app.ask = lambda *a, **k: True
        app.resize(1400, 900)
        app.show()
        pump(50)
        self.app = app
        return app

    def wait(self, cond, timeout=3.0):
        end = time.time() + timeout
        while time.time() < end:
            pump(10)
            self.app.drain_log()
            if cond():
                return True
        return False

    def test_flood_of_prints_leaves_only_the_last_lines(self):
        a = self.app
        a.timer.stop()
        a.drain_log()
        a.clear_consoles()
        for i in range(5000):
            a.log(f"строка {i}", "print" if i % 3 else "warn")
        a.drain_log()
        self.assertTrue(a.logq.empty())
        self.assertEqual(a.console.lines(), [f"строка {i}" for i in range(4500, 5000)])

    # ------------------------------------------------------------ окна
    def test_first_start_opens_code_and_output(self):
        a = self.app
        self.assertTrue(a.panels["code"].visible)
        self.assertTrue(a.panels["output"].visible)
        self.assertFalse(a.panels["shop"].visible)

    def test_hotkeys_en_and_ru(self):
        a = self.app
        a.close_all()
        a.panels["code"].hide()
        is_open = lambda p: getattr(p, "opened", p.visible)       # окно кода не исчезает, а сворачивается
        for name, (_, letter, vk, chars) in self.A.PANELS.items():
            a.setFocus()
            self.assertTrue(a.handle_key(0, letter.lower(), vk))
            self.assertTrue(is_open(a.panels[name]), name)
            a.setFocus()
            a.handle_key(0, chars[1])           # та же клавиша в русской раскладке
            self.assertFalse(is_open(a.panels[name]), name)

    def test_real_key_event_toggles_panel(self):
        from PySide6.QtTest import QTest
        a = self.app
        a.close_all()
        a.activateWindow()
        a.setFocus()
        QTest.keyClick(a, Qt.Key_M, Qt.NoModifier)
        self.assertTrue(a.panels["shop"].visible)
        QTest.keyClick(a, Qt.Key_Escape)
        self.assertEqual([n for n, p in a.panels.items() if p.visible], ["code"])

    def test_ctrl_and_typing_do_not_toggle(self):
        a = self.app
        a.close_all()
        self.assertFalse(a.handle_key(Qt.Key_M, "m", 77, Qt.ControlModifier))
        self.assertFalse(a.panels["shop"].visible)
        a.panels["code"].show()
        a.editor.setFocus()
        pump()
        if QApplication.focusWidget() is a.editor:
            self.assertFalse(a.handle_key(Qt.Key_M, "m", 77))
            self.assertFalse(a.panels["shop"].visible)

    def test_escape_closes_all(self):
        a = self.app
        for p in a.panels.values():
            p.show(focus=False)
        a.setFocus()
        a.handle_key(Qt.Key_Escape)
        self.assertEqual([n for n, p in a.panels.items() if p.visible], ["code"])      # код остаётся

    def test_nothing_piles_up(self):
        """Отыгравшие анимации окон и закрытые меню удаляются."""
        from PySide6.QtCore import QTimer, QVariantAnimation
        from PySide6.QtWidgets import QMenu
        from office_game.qt.panel import Panel
        shop = self.app.panels["shop"]
        Panel.animate = True
        try:
            for _ in range(3):
                shop.show()
                self.assertTrue(pump_until(lambda: shop.opaque))
                shop.hide()
                self.assertTrue(pump_until(lambda: not shop.isVisible()))
            QTimer.singleShot(0, lambda: self.qapp.activePopupWidget().close())
            self.app.show_new_menu()
        finally:
            Panel.animate = False
        QApplication.sendPostedEvents(None, QEvent.DeferredDelete)
        self.assertEqual(shop.findChildren(QVariantAnimation), [])
        self.assertEqual(self.app.findChildren(QMenu), [])

    def test_edge_is_painted_once(self):
        """Край окна, который офис перерисовывает каждый кадр, со второго раза берётся готовым."""
        from PySide6.QtCore import QRect
        p = self.app.panels["shop"]
        p.show()
        pump(20)
        area = QRect(0, 30, 90, 120)
        p.repaint()             # отложенная перерисовка окна иначе сольётся с первым repaint(area)
        with mock.patch.object(p, "_paint_frame", wraps=p._paint_frame) as painted:
            for _ in range(4):
                p.repaint(area)
            self.assertLessEqual(painted.call_count, 2)
        self.assertIsNotNone(p._frame[1])
        self.assertEqual(p._frame[0][0], area)
        p.set_active(not p.active)              # рамка стала другой: прежняя картинка не годится
        with mock.patch.object(p, "_paint_frame", wraps=p._paint_frame) as painted:
            p.repaint(area)
            self.assertEqual(painted.call_count, 1)

    def test_animation_finishes(self):
        from office_game.qt.panel import Panel
        a = self.app
        Panel.animate = True
        try:
            p = a.panels["career"]
            p.show(focus=False)
            self.assertTrue(p.visible)
            self.assertTrue(pump_until(lambda: p.opaque))
            p.hide()
            self.assertFalse(p.visible)
            self.assertTrue(pump_until(lambda: not p.isVisible()))
        finally:
            Panel.animate = False

    def test_drag_snap_and_clamp(self):
        a = self.app
        p = a.panels["shop"]
        p.show()
        x, y = p._snap_move(10, 300)            # у левого края прилипает к отступу
        self.assertEqual(x, 16)
        p.x, p.y = 99999, 99999
        p.clamp()
        ww, wh = a.workspace_size()
        self.assertLessEqual(p.x, ww - 80)
        self.assertLessEqual(p.y, wh - 30)

    def test_drag_by_header_and_resize_by_edge(self):
        from PySide6.QtCore import QPoint
        from PySide6.QtTest import QTest
        a = self.app
        p = a.panels["shop"]
        p.show()
        p.x, p.y = 300, 100
        p._apply()
        x0 = p.x
        start = QPoint(p.ML + 120, p.MT + 20)            # пустое место в шапке
        QTest.mousePress(p, Qt.LeftButton, Qt.NoModifier, start)
        QTest.mouseMove(p, start + QPoint(60, 30))
        QTest.mouseRelease(p, Qt.LeftButton, Qt.NoModifier, start + QPoint(60, 30))
        self.assertGreater(p.x, x0 + 40)
        w0 = p.w
        edge = QPoint(p.ML + p.w + 3, p.MT + 200)          # чуть правее карточки
        QTest.mousePress(p, Qt.LeftButton, Qt.NoModifier, edge)
        QTest.mouseMove(p, edge + QPoint(-50, 0))
        QTest.mouseRelease(p, Qt.LeftButton, Qt.NoModifier, edge + QPoint(-50, 0))
        self.assertLess(p.w, w0 - 30)

    # ------------------------------------------------------------ код
    def test_run_stop_and_error_highlight(self):
        a = self.app
        a.editor.set("x = 1\nprint(x)\n1 / 0\n")
        a.run_code()
        self.assertTrue(a.runner.running)
        self.assertTrue(self.wait(lambda: a.editor.error_line == 3))
        a.stop_code()
        self.assertFalse(a.runner.running)

    def test_logs_reach_output(self):
        a = self.app
        a.log("привет из теста", "print")
        a.drain_log()
        self.assertIn("привет из теста", a.console.lines())

    def test_new_window_rename_delete_and_import(self):
        a = self.app
        cw = a.new_script()
        self.assertIn("код2", a.scripts)
        self.assertTrue(cw.visible)
        self.assertIsNone(a.rename_script(cw, "помощь"))
        self.assertIn("помощь", a.scripts)
        self.assertIn("code:помощь", a.panels)
        self.assertIsNotNone(a.rename_script(cw, "main"))
        self.assertIsNotNone(a.rename_script(cw, "1abc"))
        cw.editor.set("def сказать():\n    print('из окна помощь')\n")
        a.editor.set("import помощь\nпомощь.сказать()\n")
        a.run_code(a.scripts["main"])
        self.assertTrue(self.wait(lambda: any("из окна помощь" in ln for ln in a.console.lines())))
        a.stop_code()
        a.delete_script(cw)
        self.assertNotIn("помощь", a.scripts)
        self.assertNotIn("code:помощь", a.panels)

    def test_rename_by_title_edit(self):
        a = self.app
        cw = a.new_script()
        cw.start_rename()
        cw._edit.setText("новое_имя")
        cw.finish_rename(True)
        self.assertIn("новое_имя", a.scripts)

    def test_editor_auto_indent_and_tab(self):
        from PySide6.QtTest import QTest
        ed = self.app.editor
        ed.set("")
        ed.setFocus()
        QTest.keyClicks(ed, "if True:")
        QTest.keyClick(ed, Qt.Key_Return)
        QTest.keyClicks(ed, "pass")
        QTest.keyClick(ed, Qt.Key_Return)
        QTest.keyClicks(ed, "x")
        self.assertEqual(ed.get(), "if True:\n    pass\nx")
        ed.selectAll()
        QTest.keyClick(ed, Qt.Key_Tab)
        self.assertEqual(ed.get(), "    if True:\n        pass\n    x")
        QTest.keyClick(ed, Qt.Key_Backtab)
        self.assertEqual(ed.get(), "if True:\n    pass\nx")

    # ------------------------------------------------------------ магазин и отладка
    def test_buying_via_tree_respects_requirements(self):
        a = self.app
        w = a.world
        w.money = 100000
        a.panels["shop"].show()
        self.assertFalse(a.tree.buy_key("desk_code"))         # нужен «Стол Документы»
        self.assertEqual(w.levels["desk_code"], 0)
        self.assertTrue(a.tree.buy_key("desk_doc"))
        self.assertEqual(w.levels["desk_doc"], 1)
        self.assertTrue(a.tree.buy_key("desk_code"))
        self.assertEqual(w.levels["desk_code"], 1)
        w.money = 0
        self.assertFalse(a.tree.buy_key("hire"))

    def test_tree_click_buys(self):
        from PySide6.QtTest import QTest
        a = self.app
        a.world.money = 1000
        a.panels["shop"].show()
        pump(20)
        tree = a.tree
        self.assertTrue(tree.pos)
        x, y, w, h = tree.pos["hire"]
        QTest.mouseClick(tree, Qt.LeftButton, Qt.NoModifier, tree.rect().topLeft() + type(tree.rect().topLeft())(x + w // 2, y + h // 2))
        self.assertEqual(a.world.levels["hire"], 1)

    def test_tree_fits_shop_window(self):
        """Дерево улучшений помещается в окно магазина стандартной ширины без прокрутки вбок."""
        from office_game.qt import shop
        from office_game.qt.app import SHOP_W
        view = SHOP_W - 16                                # минус рамка и полоса прокрутки
        pos, rows, root, (cw, _) = shop._layout(view)
        self.assertEqual(set(pos), {u["key"] for u in C.UPGRADES})
        self.assertLessEqual(cw, view)
        for k, (x, y, w, h) in pos.items():               # каждый ряд ниже корня и рядов предков
            for r in C.UPGRADE_BY_KEY[k].get("requires", ()):
                self.assertGreater(y, pos[r][1])
            self.assertGreater(y, root[1] + root[3])

    def test_rows_too_wide_for_the_window_move_down(self):
        """Лишняя карточка в ряду не заставляет прокручивать магазин вбок: конец ветки спускается ниже."""
        from office_game.qt import shop
        extra = {"key": "extra", "title": "x", "desc": "", "base": 1, "growth": 1, "max": 1,
                 "requires": ["desk_ai", "cpu"]}
        with mock.patch.object(C, "UPGRADES", [*C.UPGRADES, extra]), \
                mock.patch.dict(C.UPGRADE_BY_KEY, {"extra": extra}):
            for width in (704, 900, 1200):
                pos, rows, _, (cw, _) = shop._layout(width)
                self.assertLessEqual(cw, width)
                self.assertEqual(sorted(k for r in rows.values() for k in r), sorted(pos))
                for r in extra["requires"]:
                    self.assertGreater(pos["extra"][1], pos[r][1])

    def test_arrows_point_at_what_they_unlock(self):
        from PySide6.QtCore import QRectF
        a = self.app
        a.panels["shop"].show()
        tree = a.tree
        for width in (500, 704, 900, 1200):
            tree.set_width(width)
            links = {(e.src, e.dst) for e in tree.edges}
            self.assertEqual(links, {(r, u["key"]) for u in C.UPGRADES for r in u["requires"] or [None]})
            tips = [(e.tip.x(), e.tip.y()) for e in tree.edges]
            for i, (x, y) in enumerate(tips):               # наконечники не закрывают друг друга
                self.assertTrue(all(abs(x - x2) > 12 for x2, y2 in tips[i + 1:] if y2 == y))
            for e in tree.edges:
                x, y, w, _ = tree.pos[e.dst]
                self.assertEqual(e.tip.y(), y)
                self.assertTrue(x < e.tip.x() < x + w)
                for k, box in tree.pos.items():             # линия не проходит под чужой карточкой
                    if k != e.src:
                        self.assertFalse(e.path.intersects(QRectF(*box)) and any(
                            QRectF(*box).contains(e.path.pointAtPercent(i / 200)) for i in range(201)), (width, e.src, e.dst, k))

    def test_tree_shows_what_the_purchase_changes(self):
        from office_game.qt.shop import effects
        w = self.app.world
        self.assertEqual([x[1:] for x in effects(w, "motors")], [("100%", "120%")])
        self.assertEqual([x[1:] for x in effects(w, "hire")], [("1", "2")])
        self.assertEqual([x[1:] for x in effects(w, "battery")], [("100", "150")])
        w.levels["cpu"] = C.UPGRADE_BY_KEY["cpu"]["max"]
        self.assertEqual([x[1:] for x in effects(w, "cpu")], [("250%", None)])
        self.assertEqual(w.levels["motors"], 0)             # сам мир не тронут

    def test_tree_refuses_with_a_reason(self):
        a = self.app
        a.world.money = 0
        a.panels["shop"].show()
        heard = []
        a.sounds.play = heard.append
        self.assertFalse(a.tree.buy_key("hire"))
        self.assertEqual((a.tree.notice, heard), ("hire", ["deny"]))
        a.world.money = 1000
        self.assertTrue(a.tree.buy_key("hire"))
        self.assertIsNone(a.tree.notice)
        self.assertFalse(a.tree.buy_key("loops"))           # уже куплено: это не отказ
        self.assertIsNone(a.tree.notice)

    def test_tree_works_from_the_keyboard(self):
        from PySide6.QtTest import QTest
        a = self.app
        a.world.money = 1000
        a.panels["shop"].show()
        tree = a.tree
        self.assertIs(QApplication.focusWidget() or tree, tree)
        QTest.keyClick(tree, Qt.Key_Down)
        self.assertEqual(tree.hover, "desk_doc")            # первая, которую можно купить
        QTest.keyClick(tree, Qt.Key_Left)
        self.assertEqual(tree.hover, "loops")
        QTest.keyClick(tree, Qt.Key_Right)
        QTest.keyClick(tree, Qt.Key_Return)
        self.assertEqual(a.world.levels["desk_doc"], 1)
        QTest.keyClick(tree, Qt.Key_M, Qt.NoModifier)       # остальные клавиши — по-прежнему окна
        self.assertFalse(a.panels["shop"].visible)

    def test_tree_animation_stops_by_itself(self):
        a = self.app
        a.timer.stop()                                      # деньги и уровни меняет только тест
        a.world.levels.update({k: 0 for k in a.world.levels})
        a.world.money = 45
        a.panels["shop"].show()
        tree = a.tree
        tree.anim_on = lambda: True
        tree.set_world(a.world)
        self.assertTrue(pump_until(lambda: not tree._timer.isActive()))
        self.assertTrue(tree.buy_key("desk_doc"))
        kinds = {(kind, getattr(what, "dst", what)) for kind, what, _, _ in tree._fx}
        self.assertEqual(kinds, {("bought", "desk_doc"), ("run", "desk_code"), ("run", "cpu"),
                                 ("opened", "desk_code"), ("opened", "cpu")})
        self.assertTrue(tree._timer.isActive())
        tree._set_hover("cpu")
        self.assertTrue(pump_until(lambda: not tree._timer.isActive(), 6000))
        self.assertEqual((tree._fx, tree._lift["cpu"]), ([], 1.0))
        tree.anim_on = lambda: False                        # «Анимации» выключены: всё сразу на местах
        tree._set_hover(None)
        self.assertEqual((tree._timer.isActive(), tree._lift["cpu"]), (False, 0.0))
        tree.buy_key("motors")
        self.assertEqual(tree._fx, [])

    # ------------------------------------------------------------ подсказки
    def test_hints_listed_in_output_and_open_in_window(self):
        from PySide6.QtTest import QTest
        a = self.app
        a.panels["output"].show()
        a.drain_log()
        pump(20)
        con = a.console
        for _, title, _ in D.HINTS:
            self.assertTrue(any(title in line for line in con.lines()), title)
        blk = con.document().begin()
        while blk.isValid() and D.HINTS[2][1] not in blk.text():
            blk = blk.next()
        r = con.blockBoundingGeometry(blk).translated(con.contentOffset())
        pt = r.topLeft().toPoint()
        pt.setX(pt.x() + 60)
        pt.setY(pt.y() + int(r.height() / 2))
        QTest.mouseClick(con.viewport(), Qt.LeftButton, Qt.NoModifier, pt)
        self.assertTrue(a.panels["hint"].visible)
        self.assertEqual(a.hint_page.hint_id, D.HINTS[2][0])
        a.clear_consoles()
        a.print_hints()                                  # кнопка «Подсказки» возвращает список
        a.drain_log()
        self.assertTrue(any(D.HINTS[0][1] in line for line in con.lines()))

    def test_pause_gates_world_ticks(self):
        a = self.app
        a.editor.set("while True:\n    bot.wait(0.1)\n")
        a.debugger.pause()                     # пауза до запуска: боты встанут на первой строке
        a.run_code()
        self.assertTrue(self.wait(lambda: a.runner.is_waiting(a.debugger.bot_id())))
        t0 = a.world.tick
        a.acc = 0
        a.last_time = time.perf_counter() - 0.2
        a.tick_world()
        self.assertEqual(a.world.tick, t0)
        a.refresh_debug()
        self.assertEqual(a.debug_bar.btn_pause.text(), "Продолжить")
        self.assertIsNotNone(a.editor.exec_line)
        a.debugger.resume()
        a.last_time = time.perf_counter() - 0.2
        a.tick_world()
        self.assertGreater(a.world.tick, t0)
        a.stop_code()

    def test_no_infinite_money_switch(self):
        a = self.app
        a.panels["career"].show()
        self.assertFalse(hasattr(a.career, "switch"))
        self.assertFalse(hasattr(a, "toggle_infinite_money"))

    def test_reset_progress(self):
        a = self.app
        a.world.money = 777
        a.reset_progress()
        self.assertEqual(a.world.money, C.START_MONEY)
        self.assertIs(a.debugger.world, a.world)

    # ------------------------------------------------------------ сохранение
    def test_save_round_trip(self):
        a = self.app
        cw = a.new_script()
        cw.editor.set("print('второе окно')\n")
        a.editor.set("print('главное')\n")
        a.panels["help"].show()                      # открывает раздел и отмечает его прочитанным
        a.desk.zoom_by(1.5)
        cam = a.desk.camera_data()
        seen = set(a.help_seen)
        self.assertTrue(seen)
        a.panels["shop"].show()
        shop = a.panels["shop"]
        shop.x, shop.y = 200, 120
        a.save()
        b = self.reopen()
        pump(50)
        self.assertEqual(b.editor.get(), "print('главное')\n")
        self.assertEqual(b.scripts["код2"].editor.get(), "print('второе окно')\n")
        self.assertEqual(b.help_seen, seen)
        self.assertAlmostEqual(b.desk.cam_z, cam["zoom"], places=3)
        self.assertFalse(b.desk.cam_fit)
        self.assertTrue(b.panels["shop"].visible)
        self.assertEqual((b.panels["shop"].x, b.panels["shop"].y), (200, 120))

    def test_old_tk_save_loads(self):
        self.app.shutdown()
        self.app.close()
        self.tmp.cleanup()
        old = {"money": 500, "total_earned": 1200, "levels": {"hire": 1, "desk_doc": 2},
               "desk_order": ["doc", "doc"], "quests": {"done": [], "progress": {}},
               "code": "print('старый код')\n",
               "layout": {"code": [48, 30, 564, 688, True], "shop": [114, 168, 520, 640, True],
                          "unknown": [1, 2, 3, 4, True]},
               "camera": {"zoom": 0.9, "cx": 278.0, "cy": 255.1, "fit": False},
               "help_seen": ["go_to", 5], "something_new": 1}
        a = self.make(old)
        self.assertEqual(a.world.money, 500)
        self.assertEqual(a.world.levels["hire"], 1)
        self.assertEqual(len(a.world.bots), 2)
        self.assertEqual(a.editor.get(), "print('старый код')\n")
        a.drain_log()                       # ошибка в журнале открыла бы «Вывод»
        self.assertTrue(a.panels["shop"].visible)
        self.assertFalse(a.panels["output"].visible)
        self.assertEqual(a.help_seen, {"go_to"} | D.LESSON_SECTIONS)     # код открыт давно: не «новое»
        a.save()
        with open(self.path, encoding="utf-8") as f:
            data = json.load(f)
        self.assertEqual(data["scripts"][0][0], "main")
        self.assertEqual(len(data["layout"]["shop"]), 5)

    def test_new_game_opens_code_step_by_step(self):
        self.app.shutdown()
        self.app.close()
        self.tmp.cleanup()
        a = self.make()
        self.assertEqual(a.editor.get(), D.STARTER_CODE)
        self.assertIsNone(a.new_script())           # окна кода ещё закрыты
        self.assertEqual(list(a.scripts), ["main"])
        self.assertNotIn("Ctrl+N", a.scripts["main"].hint.text())
        a.editor.set("bot.take()\nwhile True:\n    bot.work()\n")
        a.run_code()
        self.assertFalse(a.runner.running)
        a.world.money = 1000
        a.buy("loops")
        self.assertTrue(a.panels["help"].visible)   # урок открылся сам
        self.assertEqual(a.help_selected, "loops")
        a.run_code()
        self.assertTrue(a.runner.running)
        a.stop_code()
        for k in ("logic", "sensors", "functions", "windows"):
            a.buy(k)
        self.assertIn("Ctrl+N", a.scripts["main"].hint.text())
        self.assertIsNotNone(a.new_script())
        a.reset_progress()
        self.assertFalse(a.world.has("loops"))
        self.assertEqual(list(a.scripts), ["main", "код2"])     # код остаётся

    def test_notices_about_purchases_and_rank(self):
        a = self.app
        a.animations = False
        a.world.money = 10 ** 6
        toast = a.toast
        self.assertFalse(toast.isVisible())
        a.buy("hire")
        self.assertTrue(toast.isVisible())
        self.assertIn("Нанять бота", toast.item[3])
        a.buy("hire")                               # тот же товар: заменяет, а не копится
        self.assertIn("уровень 2", toast.item[3])
        self.assertEqual(toast.queue, [])
        a.buy("motors")
        a.world.total_earned = C.RANKS[1][0]
        with a.world.lock:
            a.world._check_rank()
        a.tell_rank()
        self.assertIsNone(a.world.banner)           # надпись в офисе не дублирует уведомление
        self.assertEqual([i[0] for i in toast.queue], ["motors", "rank"])
        toast.dismiss()
        toast.dismiss()
        self.assertIn(C.RANKS[1][1], toast.item[3])
        a.tell_rank()
        self.assertEqual(toast.queue, [])           # об одном ранге говорим один раз
        toast.dismiss()
        self.assertFalse(toast.isVisible())
        a.world.money = 0
        a.buy("hire")                               # не хватило денег: сообщать не о чем
        self.assertFalse(toast.isVisible())
        a.world.money = 10 ** 6
        a.buy("hire")
        a.open_menu()
        self.assertFalse(toast.isVisible())

    def test_help_marks_seen_and_dot(self):
        a = self.app
        a.world.levels["gps"] = 1
        a.refresh_menu()
        self.assertIn("go_to", D.newly_unlocked(a.world, a.help_seen))
        self.assertIsNotNone(a.topbar.dots["help"])
        self.assertIsNotNone(a.topbar.btn_windows.dot_color)
        a.panels["help"].show()
        self.assertIn("go_to", a.help_seen)
        a.refresh_menu()
        self.assertIsNone(a.topbar.dots["help"])

    def test_tab_menu(self):
        from PySide6.QtTest import QTest
        a = self.app
        menu = a.launcher
        a.setFocus()
        QTest.keyClick(a, Qt.Key_Tab)
        QApplication.processEvents()
        self.assertTrue(menu.isVisible())
        self.assertEqual([t.name for t in menu.tiles], ["output", "shop", "quests", "career", "trials", "bots", "help"])
        rects = [i.rect for i in menu.all]
        self.assertTrue(all(menu.card.contains(r) for r in rects))
        self.assertFalse(any(p.intersects(q) for i, p in enumerate(rects) for q in rects[:i]))
        QTest.keyClick(menu, Qt.Key_Tab)                    # второй Tab закрывает
        QApplication.processEvents()
        self.assertFalse(menu.isVisible())
        a.panels["shop"].hide()
        a.show_windows_menu(keyboard=True)
        QTest.keyClick(menu, Qt.Key_Right)
        QTest.keyClick(menu, Qt.Key_Return)                 # стрелка и Enter
        self.assertFalse(menu.isVisible())
        self.assertTrue(a.panels["shop"].visible)
        a.show_windows_menu()
        QTest.mouseClick(menu, Qt.LeftButton, pos=menu.tiles[3].rect.center())
        self.assertTrue(a.panels["career"].visible)
        a.show_windows_menu()
        QTest.keyClick(menu, Qt.Key_K)                      # клавиша окна работает и в меню
        self.assertFalse(menu.isVisible() or a.panels["career"].visible)
        a.show_windows_menu()
        QTest.keyClick(menu, Qt.Key_Escape)
        self.assertFalse(menu.isVisible())
        self.assertTrue(a.panels["shop"].visible)           # Esc закрыл только меню

    def test_tab_in_editor_indents_and_ctrl_tab_opens_menu(self):
        from PySide6.QtTest import QTest
        a = self.app
        a.editor.set("")
        a.editor.setFocus()
        QTest.keyClick(a.editor, Qt.Key_Tab)
        QApplication.processEvents()
        self.assertEqual(a.editor.get().rstrip("\n"), "    ")
        self.assertFalse(a.launcher.isVisible())
        QTest.keyClick(a.editor, Qt.Key_Tab, Qt.ControlModifier)
        QApplication.processEvents()
        self.assertTrue(a.launcher.isVisible())
        a.launcher.close_menu()

    def test_bot_colors(self):
        from PySide6.QtTest import QTest
        from office_game.qt.office import bot_color
        a = self.app
        a.world.levels["hire"] = 1
        a.world._add_bot()
        page, new = a.bots_page, C.BOT_PALETTE[-1]
        a.show_bot_colors(2)                                # так открывает окно щелчок по боту
        self.assertTrue(a.panels["bots"].visible)
        self.assertEqual([c.bot_id for c in page.chips if c.selected], [2])
        QTest.mouseClick(page.swatches[-1], Qt.LeftButton)
        self.assertEqual([b.color for b in a.world.bots], [C.BOT_COLORS[0], new])
        self.assertEqual([s.color for s in page.swatches if s.isChecked()], [new])
        self.assertEqual(a.bot_color(2), bot_color(new))
        a.refresh_debug()
        self.assertEqual(a.debug_bar.chips[1].color, bot_color(new))
        a.start_trial("crowd")
        self.assertEqual(a.world.bots[1].color, new)        # в испытании тот же цвет
        a.leave_trial()
        page.btn_reset.click()
        self.assertEqual(a.world.bots[1].color, C.BOT_COLORS[1])
        self.assertFalse(page.btn_reset.isEnabled())

    def on_screen(self, x, y):
        from PySide6.QtCore import QPoint
        d = self.app.desk
        ox, oy = d.origin()
        return QPoint(round(ox + x * d.cam_z), round(oy + y * d.cam_z))

    def click_office(self, x, y):
        from PySide6.QtTest import QTest
        QTest.mouseClick(self.app.desk, Qt.LeftButton, pos=self.on_screen(x, y))

    def quiet_office(self):
        """Часы стоят, окна закрыты, бот на пустой клетке."""
        a = self.app
        a.timer.stop()
        a.close_all()
        a.world.bots[0].x, a.world.bots[0].y = 9, 4
        a.desk.grab()
        return a, a.desk

    def test_click_on_bot_opens_its_card(self):
        from PySide6.QtTest import QTest
        a, d = self.quiet_office()
        x0, y0, x1, y1 = d.renderer.spots[1]
        at = self.on_screen(x1, y1 + 6)                     # голова выше клетки, но это тоже бот
        QTest.mousePress(d, Qt.LeftButton, pos=at)
        d.mouseMoveEvent(QMouseEvent(QEvent.MouseMove, QPointF(at.x() + 60, at.y()), Qt.NoButton, Qt.LeftButton, Qt.NoModifier))
        QTest.mouseRelease(d, Qt.LeftButton, pos=at)
        self.assertFalse(d.card.isVisible())                # тащили офис, а не щёлкали
        self.click_office(x1, y1 + 6)
        self.assertTrue(d.card.isVisible())
        self.assertTrue(a.world.bots[0].speech)
        self.assertEqual(d.renderer.moments.live[-1].kind, "cheer")
        self.assertFalse(d.card.b_treat.isEnabled())        # энергия полная
        a.world.bots[0].energy = 10
        d.refresh_hover()
        d.card.b_treat.click()
        self.assertEqual(a.world.bots[0].energy, 35)
        self.assertFalse(d.card.b_treat.isEnabled())
        d.card.b_code.click()
        self.assertTrue(a.scripts["main"].visible)
        self.click_office(x1, y1 + 6)
        d.card.b_color.click()
        self.assertTrue(a.panels["bots"].visible)

    def test_card_closes(self):
        a, d = self.quiet_office()
        for close in (lambda: self.click_office(*d.renderer.cell_center(1, 7)), lambda: d.zoom_by(1.1),
                      lambda: a.handle_key(Qt.Key_Escape), d.card.b_close.click, lambda: a.start_trial("crowd")):
            d.fit_view()
            d.grab()
            x0, y0, x1, y1 = d.renderer.spots[1]
            self.click_office(x1, y1 + 6)
            self.assertTrue(d.card.isVisible())
            close()
            self.assertFalse(d.card.isVisible())
        self.assertFalse(a.in_menu)

    def test_click_on_things(self):
        a, d = self.quiet_office()
        w = a.world
        w.inbox.clear()
        inbox = d.renderer.cell_center(*C.INBOX_POS)
        self.click_office(*inbox)
        self.click_office(*inbox)                           # второй раз клиент ещё не готов
        self.assertEqual(len(w.inbox), 1)
        self.assertIn(str(C.CALL_S), d.hover_pill.text)
        w.bots[0].energy = 10
        self.click_office(*d.renderer.cell_center(*C.COFFEE_POS))
        self.assertEqual(w.bots[0].energy, 35)
        w.find = {"x": 5, "y": 4, "born": w.tick - 20, "until": w.tick + 200, "amount": 12}
        d.grab()
        money = w.money
        self.click_office(*d.renderer.cell_center(5, 4))
        self.assertEqual((w.money, w.find), (money + 12, None))
        d.grab()
        self.click_office(*d.renderer.cell_center(*C.DESK_SLOTS[-1]))
        self.assertTrue(a.panels["shop"].visible)
        a.close_all()
        d.grab()
        self.click_office(*d.renderer.cell_center(*C.OUTBOX_POS))
        self.assertTrue(a.panels["career"].visible)

    def test_pointer_shows_what_can_be_clicked(self):
        a, d = self.quiet_office()
        for pos, shape in ((C.INBOX_POS, Qt.PointingHandCursor), ((2, 7), Qt.ArrowCursor)):
            at = self.on_screen(*d.renderer.cell_center(*pos))
            d.mouseMoveEvent(QMouseEvent(QEvent.MouseMove, QPointF(at), Qt.NoButton, Qt.NoButton, Qt.NoModifier))
            self.assertEqual(d.cursor().shape(), shape)

    def test_camera_zoom_keeps_point(self):
        d = self.app.desk
        d.cam_fit = False
        at = (400.0, 300.0)
        before = d.screen_to_world(*at)
        d.zoom_by(1.3, at=at)
        after = d.screen_to_world(*at)
        self.assertAlmostEqual(before[0], after[0], places=3)
        self.assertAlmostEqual(before[1], after[1], places=3)
        d.fit_view()
        self.assertTrue(d.cam_fit)

    def test_frame_paints(self):
        a = self.app
        a.desk.repaint()
        self.assertTrue(a.desk.paint_times)


if __name__ == "__main__":
    unittest.main()
