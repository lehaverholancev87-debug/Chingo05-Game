"""Полоса внизу экрана: вкладки всех окон кода (свёрнутых тоже) и «+» для нового окна."""

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QFontMetrics, QPainter
from PySide6.QtWidgets import QAbstractButton, QHBoxLayout, QSizePolicy, QWidget

from ..i18n import tr
from . import icons
from . import style as S
from . import theme as T
from .widgets import Button, label

BAR_H = 44


class CodeTab(QAbstractButton):
    """Вкладка окна кода. Закрашена, если окно на экране; точка зелёная, если код работает."""

    def __init__(self, name):
        super().__init__()
        self.name = name
        self.bot = None                     # (номер, цвет) бота, которому отдано окно
        self.shown = self.active = self.running = False
        self._f = S.mono(9.5)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.NoFocus)     # щелчок не уводит курсор из редактора
        self.setAttribute(Qt.WA_Hover)
        self.setFixedHeight(32)
        self.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
        self.setMinimumWidth(56)

    def sizeHint(self):
        return QSize(min(190, QFontMetrics(self._f).horizontalAdvance(self.name) + 48), 32)

    def set_state(self, bot, shown, active, running):
        if (bot, shown, active, running) == (self.bot, self.shown, self.active, self.running):
            return
        self.bot, self.shown, self.active, self.running = bot, shown, active, running
        who = tr("бот {n}", n=bot[0]) if bot else tr("все боты без своего окна")
        self.setToolTip(f"{self.name}: {who}. " + (tr("Щелчок — свернуть") if active else
                                                   tr("Щелчок — показать") if shown else tr("Щелчок — открыть")))
        self.update()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect())
        p.setPen(Qt.NoPen)
        if self.shown or self.underMouse():
            p.setBrush(S.qc(T.SURFACE_3 if self.underMouse() else T.SURFACE_2))
            p.drawRoundedRect(r, T.RADIUS_S, T.RADIUS_S)
        if self.active:
            p.setBrush(S.qc(T.ACCENT))
            p.drawRoundedRect(QRectF(12, r.height() - 3, r.width() - 24, 2.4), 1.2, 1.2)
        text = T.TEXT if self.shown else T.MUTED
        icons.draw(p, "bot" if self.bot else "code", QRectF(10, 9, 14, 14), self.bot[1] if self.bot else text)
        if self.running:
            p.setPen(Qt.NoPen)
            p.setBrush(S.qc(T.GOOD))
            p.drawEllipse(QPointF(24, 9), 3, 3)
        p.setFont(self._f)
        p.setPen(S.qc(text))
        room = r.adjusted(32, 0, -10, 0)
        p.drawText(room, Qt.AlignVCenter | Qt.AlignLeft,
                   QFontMetrics(self._f).elidedText(self.name, Qt.ElideRight, int(room.width()) + 1))


class CodeBar(QWidget):
    def __init__(self, on_tab, on_new):
        super().__init__()
        self.on_tab = on_tab
        self.setFixedHeight(BAR_H)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(T.SP4, 1, T.SP4, 0)
        lay.setSpacing(T.SP1)
        self.tabs = {}
        self._row = QHBoxLayout()
        self._row.setSpacing(T.SP1)
        lay.addLayout(self._row)
        self.btn_new = Button("", "plus", "ghost", height=30, tip=tr("Новое окно кода: для всех или для одного бота"))
        self.btn_new.setFocusPolicy(Qt.NoFocus)
        self.btn_new.clicked.connect(lambda: on_new())
        lay.addWidget(self.btn_new)
        lay.addStretch(1)
        self.lbl_fps = label("", tone="faint", size=8.5)        # счётчик кадров, включается в настройках
        self.lbl_fps.hide()
        lay.addWidget(self.lbl_fps)

    def show_fps(self, fps):
        """Сколько кадров в секунду; None — счётчик выключен."""
        self.lbl_fps.setVisible(fps is not None)
        if fps is not None:
            self.lbl_fps.setText(f"{fps:.0f} FPS")

    def refresh(self, items):
        """items: [(имя, бот, на экране, активно, работает)]."""
        if [i[0] for i in items] != list(self.tabs):
            for tab in self.tabs.values():
                self._row.removeWidget(tab)
                tab.hide()
                tab.deleteLater()
            self.tabs = {}
            for name, *_ in items:
                tab = CodeTab(name)
                tab.clicked.connect(lambda _=False, n=name: self.on_tab(n))
                self._row.addWidget(tab)
                self.tabs[name] = tab
        for name, *state in items:
            self.tabs[name].set_state(*state)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.fillRect(self.rect(), S.qc(T.SURFACE))
        p.fillRect(0, 0, self.width(), 1, S.qc(T.BORDER_SOFT))
