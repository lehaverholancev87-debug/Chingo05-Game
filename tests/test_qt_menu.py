"""Тесты главного меню и настроек Qt-версии. Без экрана: QT_QPA_PLATFORM=offscreen.
Сохранение и настройки — во временной папке."""

import json
import os
import sys
import tempfile
import time
import unittest

from office_game import lessons

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32" and os.environ.get("QT_QPA_PLATFORM") == "offscreen":
    os.environ.setdefault("QT_QPA_FONTDIR", "C:/Windows/Fonts")

try:
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication
    HAS_QT = True
except ImportError:
    HAS_QT = False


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
class QtMenuTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from office_game.qt import app as A
        from office_game.qt.menu import MenuScreen
        from office_game.qt.panel import Panel
        cls.A = A
        cls.qapp = A.setup_qapp([])
        Panel.animate = False
        MenuScreen.animate = False

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.tmp.name, "save.json")
        self.spath = os.path.join(self.tmp.name, "settings.json")
        self.app = None

    def tearDown(self):
        if self.app is not None:
            self.close_app()
        self.tmp.cleanup()

    def close_app(self):
        self.app.shutdown()
        self.app.close()
        self.app.deleteLater()
        pump()
        self.app = None

    def write_save(self, data):
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)

    def make(self, menu=True):
        fresh = not os.path.exists(self.path)
        app = self.A.App(save_path=self.path, settings_path=self.spath, menu=menu)
        if fresh:
            lessons.unlock_all(app.world)       # новая игра начинается почти без команд
        app.ask = lambda *a, **k: True
        app.resize(1400, 900)
        app.show()
        pump(60)
        self.app = app
        return app

    def key(self, w, k):
        from PySide6.QtTest import QTest
        QTest.keyClick(w, k)
        pump(10)

    # ------------------------------------------------------------ новая версия
    def test_update_notice(self):
        from unittest import mock

        from office_game import i18n, updates
        from office_game.qt import menu as M
        a = self.make()
        m, n = a.menu.main, a.menu.notice
        self.assertFalse(n.isVisible())                 # пока новой версии нет, нет и карточки
        self.assertNotIn(n.b_get, m.visible_buttons())
        before = m.current
        with mock.patch.object(updates, "check", return_value="9.1"):
            updates.check_later(a.menu.update_found.emit).join(5)       # сигнал приходит из другого потока
        self.assertTrue(pump_until(n.isVisible))
        self.assertIn("9.1", n.title.text())
        self.assertIn(updates.VERSION, n.note.text())
        pump(20)
        for w in (n.title, n.note, n.b_get):            # карточка не обрезана с первого же показа
            self.assertTrue(n.rect().contains(w.geometry()), w)
            self.assertGreaterEqual(w.height(), w.heightForWidth(w.width()))
        self.assertIs(m.current, before)                # выбор под руками не прыгает
        a.resize(960, 640)                              # самое маленькое окно
        pump(20)
        self.assertTrue(a.menu.rect().contains(n.geometry()))
        self.assertFalse(n.geometry().intersects(m.geometry()))
        self.key(a.menu, Qt.Key_Up)                     # до кнопки доходят и стрелки
        self.assertIs(m.current, n.b_get)
        with mock.patch.object(M.QDesktopServices, "openUrl") as opened:
            self.key(a.menu, Qt.Key_Return)
        self.assertEqual(opened.call_args[0][0].toString(), updates.DOWNLOAD)
        a.menu.show_settings()
        self.assertFalse(n.isVisible())
        a.menu.show_main()
        self.assertTrue(n.isVisible())
        self.addCleanup(i18n.set_language, "ru")
        a.change_setting("language", "en")
        self.assertEqual((n.title.text(), n.b_get.text()), ("Version 9.1 is out", "Download"))

    # ------------------------------------------------------------ меню при запуске
    def test_menu_shows_first(self):
        self.write_save({"money": 123})
        a = self.make()
        self.assertTrue(a.in_menu)
        self.assertTrue(a.menu.isVisible())
        self.assertFalse(a.timer.isActive())
        self.assertFalse(a.autosave_timer.isActive())
        m = a.menu.main
        self.assertTrue(m.cont_box.isVisibleTo(m))
        self.assertIn("$123", m.caption.text())
        self.assertIn("сохранено", m.caption.text())
        self.assertIs(m.current, m.b_continue)
        m.b_continue.click()
        pump(10)
        self.assertFalse(a.in_menu)
        self.assertFalse(a.menu.isVisible())
        self.assertTrue(a.timer.isActive())
        self.assertEqual(a.world.money, 123)

    def test_continue_hidden_without_save(self):
        a = self.make()
        m = a.menu.main
        self.assertFalse(m.cont_box.isVisibleTo(m))
        self.assertIs(m.current, m.b_new)
        self.assertEqual([b.text() for b in m.visible_buttons()], ["Новая игра", "Настройки", "Выход"])
        # выход из меню без игры не создаёт сохранение
        self.close_app()
        self.assertFalse(os.path.exists(self.path))

    def test_keyboard_navigation(self):
        a = self.make()
        m = a.menu.main
        self.key(a.menu, Qt.Key_Down)
        self.assertIs(m.current, m.b_settings)
        self.key(a.menu, Qt.Key_Return)
        self.assertEqual(a.menu.page, "settings")
        self.key(QApplication.focusWidget() or a.menu, Qt.Key_Escape)
        self.assertEqual(a.menu.page, "main")
        self.assertIs(m.current, m.b_settings)
        self.key(a.menu, Qt.Key_Up)
        self.key(a.menu, Qt.Key_Up)              # по кругу: с первой на последнюю
        self.assertIs(m.current, m.b_exit)
        self.key(a.menu, Qt.Key_Down)
        self.assertIs(m.current, m.b_new)
        self.key(a.menu, Qt.Key_Return)          # без сохранения — сразу в игру
        self.assertFalse(a.in_menu)

    def test_new_game_backs_up_and_resets(self):
        self.write_save({"money": 5000, "total_earned": 9000, "code": "print(1)",
                         "scripts": [["main", "print(1)"], ["код2", "x = 2"]]})
        a = self.make()
        self.assertEqual(a.world.money, 5000)
        a.menu.main.b_new.click()
        pump(10)
        self.assertTrue(a.in_menu)                  # сначала окно со старыми играми
        self.assertEqual(a.menu.page, "new")
        self.assertEqual(a.world.money, 5000)
        a.menu.new_card.page.b_main.click()
        pump(10)
        self.assertEqual([d["money"] for _, _, d in a.saves.list()], [5000])
        self.assertFalse(a.in_menu)
        from office_game import config as C
        from office_game.docs import STARTER_CODE
        self.assertEqual(a.world.money, C.START_MONEY)
        self.assertEqual(list(a.scripts), ["main"])
        self.assertEqual(a.editor.get(), STARTER_CODE)
        self.assertFalse(a.world.has("loops"))
        with open(self.path, encoding="utf-8") as f:
            self.assertEqual(json.load(f)["money"], C.START_MONEY)

    def test_new_game_cancel_keeps_everything(self):
        self.write_save({"money": 5000})
        a = self.make()
        a.menu.main.b_new.click()
        pump(10)
        self.key(QApplication.focusWidget() or a.menu, Qt.Key_Escape)
        self.assertEqual(a.menu.page, "main")
        self.assertFalse(a.menu.new_card.isVisibleTo(a.menu))
        self.assertTrue(a.in_menu)
        self.assertEqual(a.world.money, 5000)
        self.assertEqual(a.saves.list(), [])

    # ---------------------------------------------------------- сохранения
    OLD = {"money": 5000, "total_earned": 9000, "code": "print(1)", "levels": {"loops": 1, "windows": 1, "hire": 2},
           "scripts": [["main", "print(1)"], ["код2", "x = 2"]], "script_bots": {"код2": 2}, "wide_shop": True,
           "layout": {"output": [40, 50, 400, 260, True], "code": [500, 60, 600, 500, True],
                      "code:код2": [60, 400, 500, 300, False]}, "help_seen": ["start"]}

    def saves_tab(self, a):
        if not a.in_menu:
            a.open_menu()
        a.menu.main.b_saves.click()
        pump(10)
        return a.menu.saves_card.page

    def test_switch_between_old_and_new_game(self):
        self.write_save(self.OLD)
        a = self.make()
        shown = {n: p.layout_data() for n, p in a.panels.items() if p.placed}
        a.menu.main.b_new.click()
        a.menu.new_card.page.b_main.click()
        pump(10)
        a.editor.set("print('new')")
        page = self.saves_tab(a)
        (sid, (b_open, _)), = page.rows.items()
        b_open.click()
        pump(10)
        self.assertFalse(a.in_menu)
        self.assertEqual((a.world.money, len(a.world.bots)), (5000, 3))
        self.assertIs(a.runner.world, a.world)
        self.assertEqual({n: cw.editor.get() for n, cw in a.scripts.items()}, {"main": "print(1)", "код2": "x = 2"})
        self.assertEqual(a.scripts["код2"].bot_id, 2)
        self.assertEqual(a.help_seen, {"start"})
        self.assertEqual({n: p.layout_data() for n, p in a.panels.items() if p.placed}, shown)
        # новая игра заняла в списке место старой, вместе с кодом
        (sid2, _, data), = a.saves.list()
        self.assertNotEqual(sid, sid2)
        self.assertEqual(data["code"], "print('new')")
        page = self.saves_tab(a)
        page.rows[sid2][0].click()
        pump(10)
        self.assertEqual(a.editor.get(), "print('new')")
        self.assertEqual(list(a.scripts), ["main"])
        self.assertEqual([d["money"] for _, _, d in a.saves.list()], [5000])

    def test_add_and_delete_save(self):
        self.write_save(self.OLD)
        a = self.make()
        page = self.saves_tab(a)
        page.b_main.click()
        page.b_main.click()
        self.assertEqual(len(page.rows), 2)
        a.ask = lambda *args, **kw: False
        list(page.rows.values())[0][1].click()
        self.assertEqual(len(page.rows), 2)
        a.ask = lambda *args, **kw: True
        sid = list(page.rows)[0]
        page.rows[sid][1].click()
        self.assertNotIn(sid, page.rows)
        self.assertEqual(len(a.saves.list()), 1)
        self.assertEqual(a.world.money, 5000)

    def test_saves_page_without_a_game_and_with_a_broken_file(self):
        os.makedirs(os.path.join(self.tmp.name, "saves"))
        with open(os.path.join(self.tmp.name, "saves", "bad.json"), "w") as f:
            f.write("{")
        a = self.make()
        page = self.saves_tab(a)
        self.assertFalse(page.b_main.isEnabled())
        self.assertFalse(page.rows["bad"][0].isEnabled())
        self.assertTrue(page.rows["bad"][1].isEnabled())

    def test_failed_save_keeps_the_game(self):
        self.write_save(self.OLD)
        a = self.make()
        page = self.saves_tab(a)
        page.b_main.click()
        old = a.world

        def fail(*_):
            raise OSError("нет места")
        a.saves._copy = fail
        list(page.rows.values())[0][0].click()
        self.assertIs(a.world, old)
        self.assertTrue(a.in_menu)
        self.assertIn("нет места", page.note.text())
        a.menu.show_main()
        a.menu.main.b_new.click()
        a.menu.new_card.page.b_main.click()
        self.assertIs(a.world, old)
        self.assertIn("нет места", a.menu.new_card.page.note.text())

    def test_double_click_on_open_does_not_reach_the_fading_menu(self):
        """Второй щелчок по «Открыть» попадал в тающее меню: открывался ещё один сейв, а клавиши
        оставались у скрытой кнопки, и игра казалась зависшей."""
        from PySide6.QtTest import QTest
        self.write_save({"money": 1})
        a = self.make(menu=False)
        for _ in range(2):
            a.saves.add()
        type(a.menu).animate = True
        try:
            a.open_menu()
            a.menu.show_saves()
            pump(400)
            b = next(iter(a.menu.saves_card.page.rows.values()))[0]
            at = b.mapTo(a, b.rect().center())
            QTest.mouseClick(b, Qt.LeftButton)
            world = a.world
            self.assertTrue(a.menu.isVisible())         # меню ещё тает
            w = a.childAt(at)
            QTest.mouseClick(w, Qt.LeftButton, Qt.NoModifier, w.mapFrom(a, at))
            self.assertIs(a.world, world)
            self.assertTrue(pump_until(lambda: not a.menu.isVisible()))
        finally:
            type(a.menu).animate = False
        self.assertFalse(a.menu.isAncestorOf(QApplication.focusWidget()))
        self.assertTrue(a.timer.isActive())
        a.open_menu()                                   # в новый раз меню снова отвечает мыши
        self.assertTrue(a.menu.shield.isHidden())

    def test_game_runs_even_if_a_window_fails_to_refresh(self):
        from unittest import mock
        a = self.make(menu=False)
        a.open_menu()
        with mock.patch.object(a, "refresh_all", side_effect=RuntimeError), self.assertRaises(RuntimeError):
            a.resume_game()
        self.assertTrue(a.timer.isActive())

    def test_new_game_window_opens_old_saves(self):
        self.write_save(self.OLD)
        a = self.make()
        a.menu.main.b_new.click()
        a.menu.new_card.page.b_main.click()
        pump(10)
        a.open_menu()
        a.menu.main.b_new.click()
        pump(10)
        page = a.menu.new_card.page
        self.assertEqual(len(page.rows), 1)
        page.b_resume.click()                       # текущая игра стоит в списке первой
        pump(10)
        self.assertFalse(a.in_menu)
        self.assertEqual(a.world.total_earned, 0)
        a.open_menu()
        self.assertFalse(a.menu.new_card.isVisibleTo(a.menu))
        a.menu.main.b_new.click()
        list(page.rows.values())[0][0].click()
        pump(10)
        self.assertFalse(a.in_menu)
        self.assertEqual(a.world.money, 5000)

    def test_old_backup_moves_to_saves(self):
        self.write_save({"money": 20})
        backup = os.path.join(self.tmp.name, "save.backup.json")
        with open(backup, "w", encoding="utf-8") as f:
            json.dump(self.OLD, f)
        a = self.make()
        self.assertFalse(os.path.exists(backup))
        self.assertEqual([d["money"] for _, _, d in a.saves.list()], [5000])

    def test_reset_progress_keeps_a_save(self):
        self.write_save(self.OLD)
        a = self.make(menu=False)
        a.reset_progress()
        self.assertEqual(a.world.total_earned, 0)
        self.assertEqual([d["money"] for _, _, d in a.saves.list()], [5000])

    # ------------------------------------------------------------ настройки
    def test_settings_persist_and_reload(self):
        a = self.make()
        a.menu.main.b_settings.click()
        pump(10)
        card = a.menu.settings_card
        self.assertTrue(card.isVisibleTo(a.menu))
        card.ctrls["fps"].set_value(30, emit=True)
        card.ctrls["autosave"].set_value(60, emit=True)
        card.ctrls["editor_font"].set_value(15, emit=True)
        card.ctrls["animations"].setChecked(False)
        card.ctrls["ui_scale"].set_value(125, emit=True)
        self.assertTrue(card.b_restart.isVisibleTo(card))     # масштаб — после перезапуска
        with open(self.spath, encoding="utf-8") as f:
            data = json.load(f)
        self.assertEqual((data["fps"], data["autosave"], data["editor_font"], data["animations"],
                          data["ui_scale"]), (30, 60, 15, False, 125))
        self.assertFalse(os.path.exists(self.path))          # настройки отдельно от сохранения
        self.close_app()
        a = self.make()
        self.assertEqual(a.settings["fps"], 30)
        self.assertEqual(a.ui_scale_applied, 125)
        self.assertFalse(a.animations)
        self.assertAlmostEqual(a.editor.font().pointSizeF(), 15)
        a.menu.show_settings()
        self.assertEqual(a.menu.settings_card.ctrls["autosave"].value, 60)
        a.menu.settings_card.b_reset.click()
        self.assertEqual(a.settings["fps"], 0)
        self.assertEqual(a.menu.settings_card.ctrls["autosave"].value, 20)
        self.assertTrue(a.animations)

    def test_palette_waits_for_restart(self):
        a = self.make()
        a.menu.show_settings()
        card = a.menu.settings_card
        self.assertFalse(card.b_restart.isVisibleTo(card))
        card.ctrls["palette"].set_value("rose", emit=True)
        self.assertTrue(card.b_restart.isVisibleTo(card))
        with open(self.spath, encoding="utf-8") as f:
            self.assertEqual(json.load(f)["palette"], "rose")
        card.ctrls["palette"].set_value("night", emit=True)
        self.assertFalse(card.b_restart.isVisibleTo(card))

    def test_bad_settings_file_falls_back_to_defaults(self):
        with open(self.spath, "w", encoding="utf-8") as f:
            json.dump({"fps": 144, "autosave": "x", "editor_font": 12, "zzz": 1}, f)
        a = self.make()
        self.assertEqual(a.settings["fps"], 0)
        self.assertEqual(a.settings["autosave"], 20)
        self.assertEqual(a.settings["editor_font"], 12)

    def test_fps_and_autosave_take_effect(self):
        a = self.make(menu=False)
        self.assertEqual(a._period, 0)
        self.assertEqual(a.autosave_timer.interval(), 20_000)
        a.change_setting("fps", 30)
        a.change_setting("autosave", 10)
        self.assertAlmostEqual(a._period, 1 / 30)
        self.assertTrue(a.timer.isActive())
        self.assertEqual(a.autosave_timer.interval(), 10_000)
        self.assertTrue(a.autosave_timer.isActive())
        a.change_setting("editor_font", 14)
        self.assertAlmostEqual(a.editor.font().pointSizeF(), 14)
        cw = a.new_script()
        self.assertAlmostEqual(cw.editor.font().pointSizeF(), 14)

    def test_every_saved_frame_rate_is_accepted(self):
        for fps in (30, 60, 120, 0):            # 30 и 60 были и раньше
            with open(self.spath, "w", encoding="utf-8") as f:
                json.dump({"fps": fps, "show_fps": False}, f)
            a = self.make(menu=False)
            self.assertEqual(a.settings["fps"], fps)
            self.assertFalse(a.settings["show_fps"])
            self.close_app()

    def test_old_default_frame_rate_becomes_unlimited(self):
        for fps, want in ((60, 0), (30, 30)):   # в прежней версии 60 стояло у всех, 30 выбирали сами
            with open(self.spath, "w", encoding="utf-8") as f:
                json.dump({"fps": fps, "ui_scale": 90}, f)
            a = self.make(menu=False)
            self.assertEqual((a.settings["fps"], a.settings["ui_scale"]), (want, 90))
            self.close_app()

    def test_frame_counter_is_optional(self):
        a = self.make(menu=False)
        lbl = a.codebar.lbl_fps
        self.assertFalse(lbl.isVisibleTo(a))
        a.change_setting("show_fps", True)
        self.assertTrue(lbl.isVisibleTo(a))
        self.assertRegex(lbl.text(), r"^\d+ FPS$")
        a.change_setting("show_fps", False)
        self.assertFalse(lbl.isVisibleTo(a))

    def test_settings_fit_into_the_card(self):
        a = self.make()
        a.menu.show_settings()
        pump(20)
        page = a.menu.settings_card.page
        self.assertLessEqual(page.widget().minimumSizeHint().width(), page.viewport().width())

    def test_animations_setting_disables_panel_animation(self):
        from office_game.qt.panel import Panel
        a = self.make(menu=False)
        a.change_setting("animations", False)
        Panel.animate = True
        try:
            p = a.panels["career"]
            p.show(focus=False)
            self.assertTrue(p.opaque)           # без анимации окно сразу на месте
        finally:
            Panel.animate = False

    # ------------------------------------------------------------ из игры в меню
    def test_escape_opens_menu_and_continue_resumes(self):
        a = self.make(menu=False)
        a.panels["shop"].show()
        a.world.money = 777
        a.setFocus()
        a.handle_key(Qt.Key_Escape)              # сначала Esc закрывает окна
        self.assertFalse(a.in_menu)
        self.assertEqual([n for n, p in a.panels.items() if p.visible], ["code"])      # код всегда на экране
        a.panels["code"].show(focus=False)
        a.close_all()
        a.setFocus()
        a.handle_key(Qt.Key_Escape)              # открытых окон нет: Esc — меню
        self.assertTrue(a.in_menu)
        self.assertTrue(a.menu.isVisible())
        self.assertTrue(a.menu.from_game)
        with open(self.path, encoding="utf-8") as f:
            self.assertEqual(json.load(f)["money"], 777)     # меню сохраняет игру
        # горячие клавиши игры не работают под меню
        self.assertFalse(a.handle_key(0, "m", 77))
        self.assertFalse(a.panels["shop"].visible)
        self.key(a.menu, Qt.Key_Escape)          # Esc в меню из игры — назад в игру
        self.assertFalse(a.in_menu)
        self.assertEqual(a.world.money, 777)
        self.assertTrue(a.timer.isActive())

    def test_menu_button_in_topbar(self):
        a = self.make(menu=False)
        a.topbar.btn_menu.click()
        self.assertTrue(a.in_menu)
        a.menu.main.b_continue.click()
        self.assertFalse(a.in_menu)

    def test_world_does_not_tick_in_menu_and_program_pauses(self):
        a = self.make(menu=False)
        a.close_all()
        a.editor.set("while True:\n    bot.move('right')\n    bot.move('left')\n")
        a.run_code()
        self.assertTrue(a.runner.running)
        pump(200)
        a.open_menu()
        self.assertTrue(a.runner.paused)
        self.assertTrue(a.runner.running)               # программа не остановлена
        tick = a.world.tick
        pump(400)
        self.assertEqual(a.world.tick, tick)
        a.resume_game()
        self.assertFalse(a.runner.paused)
        self.assertTrue(a.runner.running)
        self.assertTrue(pump_until(lambda: a.world.tick > tick))

    def test_user_pause_survives_menu(self):
        a = self.make(menu=False)
        a.editor.set("while True:\n    bot.wait(0.1)\n")
        a.run_code()
        a.debugger.pause()
        a.open_menu()
        a.resume_game()
        self.assertTrue(a.runner.paused)          # пауза игрока остаётся, меню её не снимает
        a.debugger.resume()

    def test_background_renders(self):
        self.write_save({"money": 10})
        a = self.make()
        a.menu.refresh_bg()
        self.assertIsNotNone(a.menu._bg)
        self.assertGreater(a.menu._bg.width(), a.menu.width())
        img = a.grab()
        self.assertFalse(img.isNull())

    def test_background_appears_after_opening_minimized(self):
        """Меню открыли в свёрнутом окне: фон рисуется, когда окно развернули до прежнего размера."""
        m = self.make().menu
        m._bg = None
        m._fit_bg()
        self.assertIsNotNone(m._bg)
        ready = m._bg
        m._fit_bg()                             # размер тот же: второй раз не рисуем
        self.assertIs(m._bg, ready)


@unittest.skipUnless(HAS_QT, "нет PySide6")
class SavedWhenTest(unittest.TestCase):
    def test_format(self):
        from office_game.qt.menu import saved_when
        now = time.mktime((2026, 12, 22, 15, 0, 0, 0, 0, -1))
        self.assertEqual(saved_when(now - 600, now), "сегодня в 14:50")
        self.assertTrue(saved_when(now - 86400, now).startswith("вчера в"))
        self.assertTrue(saved_when(now - 86400 * 5, now).startswith("17 декабря"))


if __name__ == "__main__":
    unittest.main()
