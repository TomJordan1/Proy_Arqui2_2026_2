"""Historial visual incremental del tutor, con Markdown interpretado localmente."""
from collections import deque
import re

from PySide6.QtCore import QUrl, Qt
from PySide6.QtGui import (
    QColor, QDesktopServices, QFont, QPalette, QTextBlockFormat, QTextCharFormat, QTextCursor,
    QTextDocument, QTextDocumentFragment, QTextFormat,
)
from PySide6.QtWidgets import QApplication, QTextBrowser

from app.backend.contracts import Mnemonic, TutorMessage
from app.frontend.styles.theme import COLORS

_MARKDOWN = (QTextDocument.MarkdownFeature.MarkdownDialectGitHub | QTextDocument.MarkdownFeature.MarkdownNoHTML)
_CODE = re.compile(r"(?ms)^ {0,3}(`{3,}|~{3,})[^\n]*\n(.*?)\n {0,3}\1[ \t]*$")
_LOCAL_LIMIT = 160
_ASM_TOKENS = re.compile(
    r"(?P<comment>\x23.*$)|(?P<instruction>\b(?:" + "|".join(Mnemonic)
    + r"|li|la|mv|j|nop|ret)\b)|(?P<register>\b(?:x(?:[0-9]|[12][0-9]|3[01])|zero|ra|sp|[ast][0-7])\b)"
      r"|(?P<literal>(?<!\w)-?(?:0x[\da-f]+|\d+)\b)", re.I
)
_ASM_COLORS = {"comment": "#A6B7CE", "instruction": "#7DD3FC", "register": "#6EE7B7", "literal": "#FDE68A"}


class LocalDocument(QTextDocument):
    """Los recursos referenciados por el texto del modelo se mantienen fuera del navegador."""
    def loadResource(self, resource_type, name):
        return None


def _formatted(text: str) -> QTextDocumentFragment:
    document = LocalDocument()
    document.setDefaultFont(QFont("Segoe UI", 10))
    document.setMarkdown(text, _MARKDOWN)
    has_table = "|" in text
    block = document.begin()
    while block.isValid():
        block_format = block.blockFormat()
        is_heading = block_format.headingLevel() > 0
        if is_heading:
            block_format.setHeadingLevel(0)
            block_format.setTopMargin(4)
            block_format.setBottomMargin(2)
            block_format.setLeftMargin(6)
            block_format.setRightMargin(4)
            QTextCursor(block).mergeBlockFormat(block_format)
        cell_cursor = QTextCursor(block) if has_table else None
        table = cell_cursor.currentTable() if cell_cursor is not None else None
        if table is not None:
            block_format.setTopMargin(0)
            block_format.setBottomMargin(0)
            cell_cursor.mergeBlockFormat(block_format)
            if table.cellAt(cell_cursor).row() == 0 and block.length() > 1:
                cell_cursor.setPosition(block.position() + block.length() - 1, QTextCursor.MoveMode.KeepAnchor)
                header = QTextCharFormat()
                header.setFontWeight(QFont.Weight.Bold)
                header.setFontPointSize(10.0)
                cell_cursor.mergeCharFormat(header)
        is_code_block = (
            block_format.hasProperty(QTextFormat.Property.BlockCodeLanguage)
            or block_format.hasProperty(QTextFormat.Property.BlockCodeFence)
        )
        if is_code_block:
            block_format.setBackground(QColor(COLORS["code-bg"]))
            block_format.setLeftMargin(10)
            block_format.setRightMargin(4)
            code_cursor = QTextCursor(block)
            code_cursor.mergeBlockFormat(block_format)
            if block.length() > 1:
                code_cursor.setPosition(block.position())
                code_cursor.setPosition(block.position() + block.length() - 1, QTextCursor.MoveMode.KeepAnchor)
                code_base = QTextCharFormat()
                code_base.setFontFamilies(["Consolas", "monospace"])
                code_base.setFontPointSize(9.5)
                code_cursor.mergeCharFormat(code_base)
            language = (block_format.stringProperty(QTextFormat.Property.BlockCodeLanguage).casefold())
            if language in ("", "asm", "assembly", "riscv", "risc-v", "rv32i", "s"):
                code = block.text()
                for match in _ASM_TOKENS.finditer(code):
                    start = block.position() + len(code[:match.start()].encode("utf-16-le", "replace")) // 2
                    size = len(match[0].encode("utf-16-le", "replace")) // 2
                    code_cursor.setPosition(start)
                    code_cursor.setPosition(start + size, QTextCursor.MoveMode.KeepAnchor)
                    style = QTextCharFormat()
                    style.setForeground(QColor(_ASM_COLORS[match.lastgroup]))
                    style.setFontFamilies(["Consolas", "monospace"])
                    style.setFontPointSize(9.5)
                    code_cursor.mergeCharFormat(style)
        elif table is None and not is_heading:
            block_format.setLeftMargin(6)
            block_format.setRightMargin(4)
            QTextCursor(block).mergeBlockFormat(block_format)
        item = block.begin()
        images = []
        links = []
        inline_code = []
        uniform_text = []
        while not item.atEnd():
            fragment = item.fragment()
            if fragment.isValid():
                span = (fragment.position(), fragment.length())
                cf = fragment.charFormat()
                if cf.isImageFormat():
                    images.append(span)
                elif cf.isAnchor():
                    links.append(span)
                if not is_code_block:
                    if cf.fontFixedPitch() or any(f.lower() in ("consolas", "monospace", "courier new") for f in (cf.fontFamilies() or ())):
                        inline_code.append(span)
                    else:
                        uniform_text.append(span)
            item += 1
        for position, size in uniform_text:
            cursor = QTextCursor(document)
            cursor.setPosition(position)
            cursor.setPosition(position + size, QTextCursor.MoveMode.KeepAnchor)
            fmt = QTextCharFormat()
            fmt.setFontPointSize(10.5 if is_heading else 10.0)
            if is_heading:
                fmt.setFontWeight(QFont.Weight.Bold)
            cursor.mergeCharFormat(fmt)
        for position, size in inline_code:
            cursor = QTextCursor(document)
            cursor.setPosition(position)
            cursor.setPosition(position + size, QTextCursor.MoveMode.KeepAnchor)
            fmt = QTextCharFormat()
            fmt.setFontFamilies(["Consolas", "monospace"])
            fmt.setFontPointSize(9.5)
            cursor.mergeCharFormat(fmt)
        for position, size in links:
            cursor = QTextCursor(document)
            cursor.setPosition(position)
            cursor.setPosition(position + size, QTextCursor.MoveMode.KeepAnchor)
            link_style = QTextCharFormat()
            link_style.setForeground(QColor(COLORS["chat-link"]))
            cursor.mergeCharFormat(link_style)
        for position, size in reversed(images):
            cursor = QTextCursor(document)
            cursor.setPosition(position)
            cursor.setPosition(position + size, QTextCursor.MoveMode.KeepAnchor)
            cursor.insertText("[Imagen omitida]", QTextCharFormat())
        block = block.next()
    return QTextDocumentFragment(document)


def external_link(url: QUrl) -> bool:
    if url.isValid() and url.scheme().lower() == "https" and url.host() and not url.userInfo():
        return QDesktopServices.openUrl(url)
    return False


class TutorHistory(QTextBrowser):
    def __init__(self, parent=None) -> None:
        super().__init__(parent, objectName="tutorHistory")
        self.setDocument(LocalDocument(self))
        self.document().setDefaultFont(QFont("Segoe UI", 10))
        self.document().setDocumentMargin(7)
        self.setUndoRedoEnabled(False)
        self.setOpenLinks(False)
        self.setOpenExternalLinks(False)
        self.anchorClicked.connect(external_link)
        self.setAccessibleName("Conversación con TukiTuki AI")
        self.setPlaceholderText("TukiTuki AI listo. Prueba «Muéstrame la ALU» o pregunta por una instrucción.")
        palette = self.palette()
        palette.setColor(QPalette.ColorRole.Base, QColor(COLORS["technical"]))
        palette.setColor(QPalette.ColorRole.Text, QColor(COLORS["technical-text"]))
        palette.setColor(QPalette.ColorRole.PlaceholderText, QColor(COLORS["technical-muted"]))
        self.setPalette(palette)
        self.setMinimumHeight(34)
        self._starts: deque[QTextCursor] = deque()
        self._progress: QTextCursor | None = None
        self._body: QTextCursor | None = None
        self.latest_code = ""
        self.latest_reply = ""
        self._last_source = ""

    def _end(self) -> QTextCursor:
        cursor = QTextCursor(self.document())
        cursor.movePosition(QTextCursor.MoveOperation.End)
        return cursor

    def _near_bottom(self) -> bool:
        bar = self.verticalScrollBar()
        return bar.maximum() - bar.value() <= 12

    def _scroll_bottom(self, follow: bool) -> None:
        if follow:
            bar = self.verticalScrollBar()
            bar.setValue(bar.maximum())

    def _header(self, cursor: QTextCursor, source: str) -> None:
        block = QTextBlockFormat()
        block.setTopMargin(8)
        block.setBottomMargin(3)
        block.setLeftMargin(6)
        block.setBackground(QColor(COLORS["chat-user"] if source == "Tú" else COLORS["chat-reply"]))
        style = QTextCharFormat()
        style.setFontWeight(QFont.Weight.Bold)
        style.setForeground(QColor(COLORS["agent-accent"] if source.startswith("TukiTuki AI") else COLORS["technical-text"]))
        if self.document().isEmpty():
            cursor.setBlockFormat(block)
            cursor.setCharFormat(style)
        else:
            cursor.insertBlock(block, style)
        cursor.insertText(source)
        body = QTextBlockFormat()
        body.setLeftMargin(6)
        body.setRightMargin(4)
        cursor.insertBlock(body, QTextCharFormat())

    def add_message(self, message: TutorMessage) -> None:
        near = self._near_bottom()
        self.clear_progress()
        cursor = self._end()
        anchor = QTextCursor(cursor)
        anchor.setKeepPositionOnInsert(True)
        self._starts.append(anchor)
        cursor.beginEditBlock()
        self._header(cursor, message.source)
        if message.source in ("TukiTuki AI", "DeepSeek"):
            body_pos = cursor.position()
            text = message.text.lstrip("\r\n")
            cursor.insertFragment(_formatted(text))
            body_block = self.document().findBlock(body_pos)
            if body_block.isValid() and body_block.length() == 1 and body_block.next().isValid():
                nxt = body_block.next()
                nxt_fmt = nxt.blockFormat()
                nxt_list = nxt.textList()
                cleanup = QTextCursor(body_block)
                cleanup.movePosition(QTextCursor.MoveOperation.NextBlock, QTextCursor.MoveMode.KeepAnchor)
                cleanup.removeSelectedText()
                QTextCursor(body_block).setBlockFormat(nxt_fmt)
                if nxt_list is not None:
                    nxt_list.add(body_block)
            code = _CODE.findall(text)
            if self._last_source == message.source and self.latest_reply:
                self.latest_reply = f"{self.latest_reply}\n\n{message.text}"
                if code:
                    self.latest_code = code[-1][1]
            else:
                self.latest_reply = message.text
                self.latest_code = code[-1][1] if code else ""
        else:
            cursor.insertText(message.text)
        self._last_source = message.source
        if len(self._starts) > _LOCAL_LIMIT:
            self._starts.popleft()
            trim = QTextCursor(self.document())
            trim.setPosition(self._starts[0].position(), QTextCursor.MoveMode.KeepAnchor)
            trim.removeSelectedText()
        cursor.endEditBlock()
        self._scroll_bottom(near)

    def set_progress(self, text: str) -> None:
        if not text:
            self.clear_progress()
            return
        near = self._near_bottom()
        cursor = self._end()
        cursor.beginEditBlock()
        if self._progress is None:
            self._progress = QTextCursor(cursor)
            self._progress.setKeepPositionOnInsert(True)
            self._header(cursor, "TukiTuki AI · Generando")
            self._body = QTextCursor(cursor)
            self._body.setKeepPositionOnInsert(True)
        else:
            cursor.setPosition(self._body.position(), QTextCursor.MoveMode.KeepAnchor)
        cursor.insertFragment(_formatted(text))
        cursor.endEditBlock()
        self._scroll_bottom(near)

    def clear_progress(self) -> None:
        if self._progress is not None:
            cursor = self._end()
            cursor.setPosition(self._progress.position(), QTextCursor.MoveMode.KeepAnchor)
            cursor.removeSelectedText()
            self._progress = self._body = None

    def reset(self) -> None:
        self._starts.clear()
        self._progress = self._body = None
        self.latest_code = ""
        self.latest_reply = ""
        self._last_source = ""
        self.clear()

    def copy_code(self) -> None:
        text = self.latest_code or self.latest_reply
        if text:
            QApplication.clipboard().setText(text)
