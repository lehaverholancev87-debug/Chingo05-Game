"""Окно «Роботы»: цвет каждого бота."""

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QFont, QPainter, QPen
from PySide6.QtWidgets import QAbstractButton, QGridLayout, QHBoxLayout

from .. import config as C
from ..i18n import tr
from . import icons
from . import style as S
from . import theme as T
from .office import bot_color
from .pages import BotChip, section_head
from .widgets import Button, IconLabel, ScrollPage, label

COLUMNS = 8


class Swatch(QAbstractButton):
    """Кружок краски. Выбранный обведён, на нём галочка."""

    def __init__(self, color):
        super().__init__()
        self.color = color                  # как в сохранении; рисуем bot_color(color)
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_Hover)
        self.setFixedSize(self.sizeHint())
        self.setAccessibleName(color)

    def sizeHint(self):
        return QSize(40, 40)

    def nextCheckState(self):
        """Отметку ставит refresh(): щелчок по выбранному цвету её не снимает."""

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        c = QPointF(QRectF(self.rect()).center())
        if self.isChecked() or self.hasFocus():
            p.setPen(QPen(S.qc(T.TEXT if self.isChecked() else T.ACCENT), 2))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(c, 18, 18)
        p.setPen(Qt.NoPen)
        p.setBrush(S.qc(bot_color(self.color)))
        r = 14.5 if self.underMouse() or self.isChecked() else 13.5
        p.drawEllipse(c, r, r)
        if self.isChecked():
            dark = S.qc(bot_color(self.color)).lightnessF() < 0.45
            icons.draw(p, "check", QRectF(c.x() - 8, c.y() - 8, 16, 16), T.TEXT if dark else T.ON_ACCENT)


class BotsPage(ScrollPage):
    def __init__(self, on_paint, on_reset):
        """on_paint(бот, цвет): перекрасить; on_reset(): вернуть всем обычные цвета."""
        super().__init__()
        self.on_paint = on_paint
        self.bot_id = 1
        self.chips = []
        self._shown = None
        lay = self.layout_
        section_head(lay, tr("Цвета роботов"), tr("Выберите робота и цвет. Можно и так: щёлкните по роботу в офисе и нажмите «Цвет»."))
        self.chips_box = QHBoxLayout()
        self.chips_box.setSpacing(2)
        self.chips_box.addStretch(1)
        lay.addLayout(self.chips_box)
        lay.addSpacing(T.SP4)
        head = QHBoxLayout()
        head.setSpacing(T.SP3)
        self.picture = IconLabel("bot", T.ACCENT, 44)
        self.lbl_name = label("", size=13, weight=QFont.DemiBold)
        head.addWidget(self.picture)
        head.addWidget(self.lbl_name)
        head.addStretch(1)
        lay.addLayout(head)
        lay.addSpacing(T.SP3)
        grid = QGridLayout()
        grid.setSpacing(4)
        self.swatches = []
        for i, color in enumerate(C.BOT_PALETTE):
            s = Swatch(color)
            s.clicked.connect(lambda _=False, c=color: self.on_paint(self.bot_id, c))
            grid.addWidget(s, i // COLUMNS, i % COLUMNS)
            self.swatches.append(s)
        grid.setColumnStretch(COLUMNS, 1)
        lay.addLayout(grid)
        lay.addSpacing(T.SP4)
        self.btn_reset = Button(tr("Вернуть обычные цвета"), "reset", "ghost")
        self.btn_reset.clicked.connect(lambda: on_reset())
        lay.addWidget(self.btn_reset, 0, Qt.AlignLeft)
        lay.addStretch(1)

    def retranslate(self):
        self._shown = None

    def select(self, bot_id):
        self.bot_id = bot_id

    def _choose(self, bot_id, world):
        self.select(bot_id)
        self.refresh(world)

    def refresh(self, world):
        """world: мир игрока, в нём боты и их цвета."""
        with world.lock:
            colors = {b.id: b.color for b in world.bots}
        if self.bot_id not in colors:       # выбрали бота из испытания, а дома его нет
            self.bot_id = 1
        look = (id(world), self.bot_id, colors)
        if look == self._shown:
            return
        old, self._shown = self._shown, look
        if old is None or old[0] != look[0] or old[2] != colors:
            for chip in self.chips:
                chip.hide()
                chip.deleteLater()
            self.chips = []
            for i, color in colors.items():
                chip = BotChip(i, bot_color(color), len(colors) > 3)
                chip.setToolTip(tr("Бот {n}", n=i))
                chip.clicked.connect(lambda i=i: self._choose(i, world))
                self.chips_box.insertWidget(len(self.chips), chip)
                self.chips.append(chip)
        for chip in self.chips:
            chip.set_selected(chip.bot_id == self.bot_id)
        now = colors[self.bot_id]
        self.picture.set(color=bot_color(now))
        self.lbl_name.setText(tr("Бот {n}", n=self.bot_id))
        for s in self.swatches:
            s.setChecked(s.color == now)
        self.btn_reset.setEnabled(bool(world.bot_colors))
