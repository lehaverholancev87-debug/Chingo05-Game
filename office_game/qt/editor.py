"""Редактор кода на QPlainTextEdit: номера строк, подсветка Python, текущая строка,
строка с ошибкой и строка, которую выполняет бот (маркер ▶ в колонке номеров),
отступы по Tab/Shift+Tab и автоотступ после двоеточия.

Интерфейс как у Tk-редактора (office_game/editor.py), поэтому debugger.Debugger.apply()
работает с ним без изменений: get, set, mark_error, clear_error, set_exec_line, exec_line."""

import keyword
import re

from PySide6.QtCore import QPointF, QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import (QColor, QFontMetricsF, QPainter, QPainterPath, QPalette, QSyntaxHighlighter,
                           QTextCharFormat, QTextCursor, QTextFormat)
from PySide6.QtWidgets import QPlainTextEdit, QTextEdit, QWidget

from . import style as S
from . import theme as T

E = T.EDITOR

BUILTINS = ("print", "range", "len", "int", "str", "float", "list", "dict", "min", "max", "abs", "sum",
            "sorted", "enumerate", "zip", "any", "all", "round", "set", "tuple", "bool", "isinstance",
            "reversed", "True", "False", "None")
PATTERNS = [
    ("comment", r"#[^\n]*"),
    ("string", r'"""[\s\S]*?"""|\'\'\'[\s\S]*?\'\'\'|"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\''),
    ("tstart", r'"""|\'\'\''),
    ("defname", r"(?<=\bdef )\w+|(?<=\bclass )\w+"),
    ("member", r"(?<=\bbot\.)\w+|(?<=\boffice\.)\w+"),
    ("keyword", r"\b(?:" + "|".join(k for k in keyword.kwlist if k not in ("True", "False", "None")) + r")\b"),
    ("api", r"\b(?:bot|office)\b"),
    ("builtin", r"\b(?:" + "|".join(BUILTINS) + r")\b"),
    ("number", r"\b\d+(?:\.\d+)?\b"),
]
TOKEN_RE = re.compile("|".join(f"(?P<{n}>{p})" for n, p in PATTERNS))
COLOR_OF = {"comment": "comment", "string": "string", "tstart": "string", "defname": "defname",
            "member": "api", "keyword": "keyword", "api": "api", "builtin": "builtin", "number": "number"}


def tokens(text):
    """(начало, конец, вид) для однострочной подсветки (справка, примеры)."""
    for m in TOKEN_RE.finditer(text):
        yield m.start(), m.end(), COLOR_OF[m.lastgroup]


class Highlighter(QSyntaxHighlighter):
    IN_DQ, IN_SQ = 1, 2

    def __init__(self, doc):
        super().__init__(doc)
        self.fmt = {}
        for kind in set(COLOR_OF.values()):
            f = QTextCharFormat()
            f.setForeground(QColor(E[kind]))
            if kind == "comment":
                f.setFontItalic(True)
            self.fmt[kind] = f

    def highlightBlock(self, text):
        start = 0
        prev = self.previousBlockState()
        self.setCurrentBlockState(0)
        if prev in (self.IN_DQ, self.IN_SQ):
            delim = '"""' if prev == self.IN_DQ else "'''"
            end = text.find(delim)
            if end < 0:
                self.setFormat(0, len(text), self.fmt["string"])
                self.setCurrentBlockState(prev)
                return
            self.setFormat(0, end + 3, self.fmt["string"])
            start = end + 3
        for m in TOKEN_RE.finditer(text, start):
            kind = m.lastgroup
            if kind == "tstart":
                self.setFormat(m.start(), len(text) - m.start(), self.fmt["string"])
                self.setCurrentBlockState(self.IN_DQ if m.group() == '"""' else self.IN_SQ)
                return
            self.setFormat(m.start(), m.end() - m.start(), self.fmt[COLOR_OF[kind]])


class Gutter(QWidget):
    def __init__(self, editor):
        super().__init__(editor)
        self.ed = editor

    def sizeHint(self):
        return QSize(self.ed.gutter_width(), 0)

    def paintEvent(self, e):
        self.ed.paint_gutter(e)

    def mousePressEvent(self, e):
        # щелчок по номеру ставит курсор на строку
        block = self.ed.firstVisibleBlock()
        y = e.position().y()
        while block.isValid():
            geo = self.ed.blockBoundingGeometry(block).translated(self.ed.contentOffset())
            if geo.top() <= y < geo.bottom():
                c = self.ed.textCursor()
                c.setPosition(block.position())
                self.ed.setTextCursor(c)
                self.ed.setFocus()
                break
            block = block.next()


class CodeEditor(QPlainTextEdit):
    run_requested = Signal()
    focused = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("codeEditor")
        self.setFont(S.mono(10.5))
        self.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.setTabChangesFocus(False)
        self.setCursorWidth(2)
        self.setFrameShape(QPlainTextEdit.NoFrame)
        pal = self.palette()
        pal.setColor(QPalette.Base, QColor(E["bg"]))
        pal.setColor(QPalette.Text, QColor(E["fg"]))
        pal.setColor(QPalette.Highlight, QColor(E["selection"]))
        pal.setColor(QPalette.HighlightedText, QColor(E["fg"]))
        self.setPalette(pal)
        self.viewport().setAutoFillBackground(True)
        self.document().setDocumentMargin(6)
        self.highlighter = Highlighter(self.document())
        self.gutter = Gutter(self)
        self._exec = None
        self._error = None
        self._marks = (None, None, None)        # отмеченные строки: курсор, выполнение, ошибка
        self.scroll_to_exec = True
        self._gutter_w = 0
        self.blockCountChanged.connect(self._update_margins)
        self.updateRequest.connect(self._on_update_request)
        self.cursorPositionChanged.connect(self._update_selections)
        self._update_margins()
        self._update_selections()

    # ---------------------------------------------------------------- API
    def get(self):
        return self.toPlainText()

    def set(self, code):
        self.setPlainText(code)
        self._exec = None
        self._error = None
        self.document().clearUndoRedoStacks()
        self._update_selections()

    def mark_error(self, line):
        line = self._valid(line)
        self._error = line
        self._update_selections()
        if line is not None:
            self._ensure_visible(line)

    def clear_error(self):
        if self._error is not None:
            self._error = None
            self._update_selections()

    @property
    def error_line(self):
        return self._error

    def set_exec_line(self, line, see=False):
        line = self._valid(line)
        if line != self._exec:
            self._exec = line
            self._update_selections()
        if see and line is not None and self.scroll_to_exec:
            self._ensure_visible(line)

    @property
    def exec_line(self):
        return self._exec

    def _valid(self, line):
        if line is None:
            return None
        try:
            line = int(line)
        except (TypeError, ValueError):
            return None
        return line if 1 <= line <= self.blockCount() else None

    def _ensure_visible(self, line):
        block = self.document().findBlockByNumber(line - 1)
        if not block.isValid():
            return
        geo = self.blockBoundingGeometry(block).translated(self.contentOffset())
        vh = self.viewport().height()
        if geo.top() < 0 or geo.bottom() > vh:
            lh = max(1.0, geo.height())
            visible = int(vh / lh)
            sb = self.verticalScrollBar()
            sb.setValue(max(0, block.firstLineNumber() - visible // 3))

    # ------------------------------------------------------------ подсветка строк
    def _line_selection(self, line, color):
        sel = QTextEdit.ExtraSelection()
        sel.format.setBackground(QColor(color))
        sel.format.setProperty(QTextFormat.FullWidthSelection, True)
        c = QTextCursor(self.document().findBlockByNumber(line - 1))
        sel.cursor = c
        return sel

    def _update_selections(self):
        sels = []
        cur = self.textCursor().blockNumber() + 1
        if not self.textCursor().hasSelection():
            sels.append(self._line_selection(cur, E["current_line"]))
        if self._exec is not None:
            sels.append(self._line_selection(self._exec, E["exec_line"]))
        if self._error is not None:
            sels.append(self._line_selection(self._error, E["error_line"]))
        self.setExtraSelections(sels)
        marks = (cur, self._exec, self._error)
        for line in {n for pair in zip(marks, self._marks) if pair[0] != pair[1] for n in pair}:
            self._update_number(line)
        self._marks = marks

    def _update_number(self, line):
        """Перерисовать номер одной строки, а не всю колонку."""
        block = self.document().findBlockByNumber(line - 1) if line else None
        if block is not None and block.isValid():
            geo = self.blockBoundingGeometry(block).translated(self.contentOffset()).toAlignedRect()
            self.gutter.update(0, geo.y() - 1, self.gutter.width(), geo.height() + 2)

    def set_font_size(self, size):
        """Размер шрифта кода (настройки): текст, номера строк и ширина колонки номеров."""
        if abs(self.font().pointSizeF() - size) < 0.01:
            return
        self.setFont(S.mono(size))
        self.gutter.setFont(self.font())
        self._gutter_w = 0
        self._update_margins()
        cr = self.contentsRect()
        self.gutter.setGeometry(QRect(cr.left(), cr.top(), self._gutter_w, cr.height()))
        self.viewport().update()
        self.gutter.update()

    # ---------------------------------------------------------- колонка номеров
    def gutter_width(self):
        digits = max(2, len(str(max(1, self.blockCount()))))
        fm = QFontMetricsF(self.font())
        return int(26 + digits * fm.horizontalAdvance("9") + 14)

    def _update_margins(self, *_):
        w = self.gutter_width()
        if w != self._gutter_w:
            self._gutter_w = w
            self.setViewportMargins(w, 0, 0, 0)

    def _on_update_request(self, rect, dy):
        if dy:
            self.gutter.scroll(0, dy)
        else:
            self.gutter.update(0, rect.y(), self.gutter.width(), rect.height())

    def resizeEvent(self, e):
        super().resizeEvent(e)
        cr = self.contentsRect()
        self.gutter.setGeometry(QRect(cr.left(), cr.top(), self._gutter_w, cr.height()))

    def paint_gutter(self, e):
        p = QPainter(self.gutter)
        p.setRenderHint(QPainter.Antialiasing)
        g = self.gutter
        p.fillRect(g.rect(), QColor(E["gutter_bg"]))        # целиком: край куска при масштабе 125% вышел бы размытым
        p.fillRect(QRect(g.width() - 1, 0, 1, g.height()), S.qc(T.BORDER_SOFT))
        p.setFont(self.font())
        block = self.firstVisibleBlock()
        num = block.blockNumber() + 1
        off = self.contentOffset()
        cur = self.textCursor().blockNumber() + 1
        bottom_limit = e.rect().bottom()
        area = e.region()
        while block.isValid():
            geo = self.blockBoundingGeometry(block).translated(off)
            if geo.top() > bottom_limit:
                break
            if block.isVisible() and area.intersects(
                    QRectF(0, geo.top(), g.width(), geo.height()).toAlignedRect()):
                row = QRectF(0, geo.top(), g.width() - 1, geo.height())
                color = E["gutter_fg"]
                if num == self._exec:
                    p.fillRect(row, QColor(E["exec_line"]))
                    cy = geo.top() + (geo.height()) / 2
                    path = QPainterPath()
                    path.moveTo(7, cy - 5)
                    path.lineTo(14, cy)
                    path.lineTo(7, cy + 5)
                    path.closeSubpath()
                    p.setPen(Qt.NoPen)
                    p.setBrush(S.qc(T.ACCENT))
                    p.drawPath(path)
                    color = T.ACCENT
                elif num == self._error:
                    p.fillRect(row, QColor(E["error_line"]))
                    p.setPen(Qt.NoPen)
                    p.setBrush(S.qc(T.BAD))
                    p.drawEllipse(QPointF(10.5, geo.top() + geo.height() / 2), 3.5, 3.5)
                    color = T.BAD
                elif num == cur:
                    color = T.MUTED
                p.setPen(QColor(color))
                p.drawText(QRectF(0, geo.top(), g.width() - 12, geo.height()),
                           Qt.AlignRight | Qt.AlignVCenter, str(num))
            block = block.next()
            num += 1

    # ------------------------------------------------------------- клавиши
    def focusInEvent(self, e):
        super().focusInEvent(e)
        self.focused.emit()

    def _sel_lines(self):
        c = self.textCursor()
        if not c.hasSelection():
            return None
        doc = self.document()
        a = doc.findBlock(c.selectionStart()).blockNumber()
        endpos = c.selectionEnd()
        b_block = doc.findBlock(endpos)
        b = b_block.blockNumber()
        if endpos == b_block.position() and b > a:
            b -= 1
        return a, b

    def _indent_lines(self, a, b, dedent=False):
        doc = self.document()
        c = QTextCursor(doc)
        c.beginEditBlock()
        for n in range(a, b + 1):
            block = doc.findBlockByNumber(n)
            c.setPosition(block.position())
            if dedent:
                text = block.text()
                k = min(4, len(text) - len(text.lstrip(" ")))
                if k:
                    c.setPosition(block.position() + k, QTextCursor.KeepAnchor)
                    c.removeSelectedText()
            else:
                c.insertText("    ")
        c.endEditBlock()
        # выделить строки целиком, чтобы можно было жать Tab ещё раз
        start = doc.findBlockByNumber(a).position()
        end_block = doc.findBlockByNumber(b)
        sel = self.textCursor()
        sel.setPosition(start)
        sel.setPosition(end_block.position() + end_block.length() - 1, QTextCursor.KeepAnchor)
        self.setTextCursor(sel)

    def keyPressEvent(self, e):
        key, mods = e.key(), e.modifiers()
        ctrl = bool(mods & Qt.ControlModifier)
        if key in (Qt.Key_Return, Qt.Key_Enter) and ctrl:
            self.run_requested.emit()
            return
        if key == Qt.Key_Tab and not ctrl:
            rng = self._sel_lines()
            if rng:
                self._indent_lines(*rng)
            else:
                self.textCursor().insertText("    ")
            return
        if key == Qt.Key_Backtab:
            rng = self._sel_lines()
            if not rng:
                n = self.textCursor().blockNumber()
                rng = (n, n)
            self._indent_lines(*rng, dedent=True)
            return
        if key in (Qt.Key_Return, Qt.Key_Enter) and not (mods & Qt.ShiftModifier):
            c = self.textCursor()
            line = c.block().text()[: c.positionInBlock()]
            indent = line[: len(line) - len(line.lstrip(" "))]
            stripped = line.strip()
            if stripped.endswith(":") and not stripped.startswith("#"):
                indent += "    "
            elif stripped in ("pass", "break", "continue", "return") or stripped.startswith(("return ", "raise ")):
                indent = indent[:-4]
            c.beginEditBlock()
            c.insertText("\n" + indent)
            c.endEditBlock()
            self.setTextCursor(c)
            self.ensureCursorVisible()
            return
        if key == Qt.Key_Backspace and not ctrl:
            c = self.textCursor()
            if not c.hasSelection():
                before = c.block().text()[: c.positionInBlock()]
                if before and before.strip(" ") == "" and len(before) % 4 == 0:
                    c.movePosition(QTextCursor.Left, QTextCursor.KeepAnchor, 4)
                    c.removeSelectedText()
                    return
        super().keyPressEvent(e)
