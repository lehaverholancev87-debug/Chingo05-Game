"""Знакомство с игрой при первом запуске и сохранения в главном меню."""
import json
import os
import unittest
from unittest import mock

from office_game import i18n
from tests import test_qt_menu as base
from tests.test_qt_menu import HAS_QT, pump

if HAS_QT:
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QImage, QPainter
    from PySide6.QtWidgets import QApplication

    from office_game.qt import intro as I
    from office_game.qt.settings import Settings


@unittest.skipUnless(HAS_QT, "нет PySide6")
class IntroCase(unittest.TestCase):
    setUpClass = classmethod(base.QtMenuTest.setUpClass.__func__)
    tearDown, close_app = base.QtMenuTest.tearDown, base.QtMenuTest.close_app
    write_save, key = base.QtMenuTest.write_save, base.QtMenuTest.key

    def setUp(self):
        base.QtMenuTest.setUp(self)
        self.addCleanup(i18n.set_language, "ru")

    def make(self, menu=True, intro=True):
        a = self.app = self.A.App(save_path=self.path, settings_path=self.spath, menu=menu, intro=intro)
        a.ask = lambda *args, **kw: True
        a.resize(1100, 700)
        a.show()
        pump(60)
        return a

    def press(self, k):
        self.key(QApplication.focusWidget() or self.app.menu, k)


class IntroTest(IntroCase):
    def test_shown_once_to_a_new_player(self):
        a = self.make()
        self.assertEqual(a.menu.page, "intro")
        a.menu.intro_card.b_skip.click()
        self.assertEqual(a.menu.page, "main")
        self.assertTrue(a.in_menu)
        self.close_app()
        self.assertFalse(os.path.exists(self.path))         # знакомство не создаёт игру
        self.assertEqual(self.make().menu.page, "main")

    def test_not_shown_to_those_who_already_play(self):
        self.write_save({"money": 50})
        a = self.make()
        self.assertEqual(a.menu.page, "main")
        self.assertTrue(a.settings["intro_seen"])

    def test_not_shown_unless_asked(self):
        self.assertEqual(self.make(intro=False).menu.page, "main")
        self.close_app()
        self.assertFalse(self.make(menu=False).in_menu)

    def test_reset_of_settings_does_not_bring_it_back(self):
        st = Settings(self.spath)
        st.set("intro_seen", True)
        st.set("fps", 30)
        self.assertEqual(st.reset(), ["fps"])
        self.assertTrue(Settings(self.spath)["intro_seen"])

    def test_keyboard(self):
        a = self.make()
        c = a.menu.intro_card
        self.press(Qt.Key_Left)                             # левее первой страницы некуда
        self.press(Qt.Key_Right)
        self.press(Qt.Key_Return)
        self.assertEqual(c.index, 2)
        self.press(Qt.Key_Left)
        self.assertEqual(c.index, 1)
        for _ in range(6):
            self.press(Qt.Key_Right)
        self.assertEqual(c.index, I.LAST)                   # стрелка с последней страницы в игру не уводит
        self.assertTrue(a.in_menu)
        self.press(Qt.Key_Return)
        self.assertFalse(a.in_menu)                         # играть ещё не во что: сразу новая игра

    def test_escape_skips_and_enter_presses_the_chosen_button(self):
        a = self.make()
        self.press(Qt.Key_Escape)
        self.assertEqual(a.menu.page, "main")
        a.menu.show_intro()
        a.menu.intro_card.b_skip.setFocus()
        self.press(Qt.Key_Return)
        self.assertEqual(a.menu.page, "main")

    def test_replay_from_settings_returns_to_the_menu(self):
        self.write_save({"money": 50})
        a = self.make()
        a.menu.show_settings()
        a.menu.settings_card.b_intro.click()
        c = a.menu.intro_card
        self.assertEqual((a.menu.page, c.index), ("intro", 0))
        self.assertFalse(a.menu.settings_card.isVisibleTo(a.menu))
        c.show_page(I.LAST)
        self.assertEqual(c.b_next.text(), "Готово")
        c.b_next.click()
        self.assertEqual(a.menu.page, "main")
        self.assertEqual(a.world.money, 50)

    def test_language_changes_inside(self):
        a = self.make()
        c = a.menu.intro_card
        c.lang_top.set_value("en", emit=True)
        self.assertEqual((c.title.text(), c.b_next.text(), c.b_skip.text()), ("Robots do the work", "Next", "Skip"))
        c.show_page(I.LAST)
        self.assertEqual(c.ctrls["language"].value, "en")
        c.ctrls["language"].set_value("ru", emit=True)
        self.assertEqual((c.b_next.text(), c.index), ("Начать игру", I.LAST))

    def test_quick_settings_are_the_usual_settings(self):
        a = self.make()
        c = a.menu.intro_card
        c.show_page(I.LAST)
        self.assertFalse(c.b_restart.isVisibleTo(c))
        c.ctrls["sound"].set_value(30, emit=True)
        c.ctrls["animations"].setChecked(False)
        c.ctrls["ui_scale"].set_value(125, emit=True)
        self.assertTrue(c.b_restart.isVisibleTo(c))
        self.assertFalse(a.animations)
        self.assertAlmostEqual(a.sounds.volume, 0.3)
        with open(self.spath, encoding="utf-8") as f:
            data = json.load(f)
        self.assertEqual((data["sound"], data["animations"], data["ui_scale"]), (30, False, 125))

    def test_scene_moves_only_when_seen_and_animated(self):
        a = self.make()
        c = a.menu.intro_card
        self.assertFalse(c.scene.timer.isActive())          # в тестах анимация меню выключена
        with mock.patch.object(type(a.menu), "animate", True):
            c.show_page(1)
            self.assertTrue(c.scene.timer.isActive())
            c.show_page(I.LAST)
            self.assertFalse(c.scene.timer.isActive())
            a.change_setting("animations", False)
            c.show_page(1)
            self.assertFalse(c.scene.timer.isActive())

    def test_every_moment_of_every_scene_draws(self):
        img = QImage(int(I.W), int(I.H), QImage.Format_ARGB32_Premultiplied)
        for lang in i18n.LANGUAGES:
            i18n.set_language(lang)
            for draw, _ in I.SCENES:
                for k in range(40):
                    img.fill(0)
                    p = QPainter(img)
                    draw(p, k * 0.23)
                    self.assertTrue(p.end())

    def test_fits_the_smallest_window(self):
        a = self.make()
        a.resize(a.minimumSize())
        pump(20)
        c = a.menu.intro_card
        for lang in i18n.LANGUAGES:
            a.change_setting("language", lang)
            for i in range(I.LAST):
                c.show_page(i)
                pump(5)
                self.assertLessEqual(c.text.heightForWidth(c.text.width()), c.text.height(), (lang, i))
            self.assertLessEqual(c.page.widget().minimumSizeHint().width(), c.page.viewport().width())
            self.assertTrue(a.menu.rect().contains(c.geometry().adjusted(c.PAD, c.PAD, -c.PAD, -c.PAD)))


class MenuSavesTest(IntroCase):
    def test_saves_button_only_when_there_is_something(self):
        a = self.make(intro=False)
        self.assertNotIn(a.menu.main.b_saves, a.menu.main.visible_buttons())
        self.close_app()
        self.write_save({"money": 70})
        m = self.make().menu
        self.assertIn(m.main.b_saves, m.main.visible_buttons())
        self.assertNotIn(m.main.b_save, m.main.visible_buttons())       # игру ещё не открывали: сохранять нечего
        m.main.b_saves.click()
        self.assertEqual(m.page, "saves")
        self.press(Qt.Key_Escape)
        self.assertEqual(m.page, "main")

    def test_save_from_the_menu_answers_on_the_button(self):
        a = self.make(menu=False)
        a.open_menu()
        m = a.menu.main
        a.world.money = 321
        m.b_save.click()
        with open(self.path, encoding="utf-8") as f:
            self.assertEqual(json.load(f)["money"], 321)
        self.assertEqual(m.b_save.text(), "Игра сохранена")
        self.assertIn("$321", m.caption.text())
        m._saved.setInterval(1)
        self.assertTrue(base.pump_until(lambda: m.b_save.text() == "Сохранить игру"))
        with mock.patch.object(a, "save", side_effect=OSError("нет места")):
            m.b_save.click()
        self.assertEqual(m.b_save.text(), "Сохранить игру")
        self.assertIn("нет места", m.caption.text())
        m.refresh()
        self.assertNotIn("нет места", m.caption.text())

    def test_list_says_what_was_done(self):
        self.write_save({"money": 70})
        a = self.make()
        a.menu.show_saves()
        page = a.menu.saves_card.page
        page.b_main.click()
        self.assertIn("Сейв добавлен", page.note.text())
        next(iter(page.rows.values()))[1].click()
        self.assertIn("Сейв удалён", page.note.text())
        a.menu.show_main()
        a.menu.show_saves()
        self.assertNotIn("Сейв", page.note.text())


if __name__ == "__main__":
    unittest.main()
