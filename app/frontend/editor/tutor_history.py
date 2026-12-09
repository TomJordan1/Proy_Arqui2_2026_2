"""Historial visual incremental del tutor, con Markdown interpretado localmente."""
from collections import deque
import re

from PySide6.QtCore import QUrl, Qt
from PySide6.QtGui import (
    QColor, QDesktopServices, QFont, QPalette, QTextBlockFormat, QTextCharFormat, QTextCursor,
    QTextDocument, QTextDocumentFragment, QTextFormat,
)
from PySide6.QtWidgets import QApplication, QTextBrowser

from app.backend.contracts import TutorMessage
from app.frontend.styles.theme import COLORS

_MARKDOWN = (QTextDocument.MarkdownFeature.MarkdownDialectGitHub | QTextDocument.MarkdownFeature.MarkdownNoHTML)
_CODE = re.compile(r"(?ms)^ {0,3}(`{3,}|~{3,})[^\n]*\n(.*?)\n {0,3}\1[ \t]*$")
_LOCAL_LIMIT = 160


class LocalDocument(QTextDocument):
    """Los recursos referenciados por el texto del modelo se mantienen fuera del navegador."""
    def loadResource(self, resource_type, name):
        return None


def _formatted(text: str) -> QTextDocumentFragment:
    document = LocalDocument()
    document.setDefaultFont(QFont("Segoe UI", 10))
    document.setMarkdown(text, _MARKDOWN)
    block = document.begin()
    while block.isValid():
        block_format = block.blockFormat()
        if (block_format.hasProperty(QTextFormat.Property.BlockCodeLanguage)
                or block_format.hasProperty(QTextFormat.Property.BlockCodeFence)):
            block_format.setBackground(QColor(COLORS["code-bg"]))
            block_format.setLeftMargin(10)
            code_cursor = QTextCursor(block)
            code_cursor.mergeBlockFormat(block_format)
        item = block.begin()
        images = []
        links = []
        while not item.atEnd():
            fragment = item.fragment()
            if fragment.isValid():
                span = (fragment.position(), fragment.length())
                if fragment.charFormat().isImageFormat():
                    images.append(span)
                elif fragment.charFormat().isAnchor():
                    links.append(span)
            item += 1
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
        self.setAccessibleName("Historial del Tutor IA")
        self.setPlaceholderText("Tutor RV32I listo. Consulta una instrucción, explica el paso o propone un programa.")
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
        style.setForeground(QColor(COLORS["technical-text"]))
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
        if message.source == "DeepSeek":
            cursor.insertFragment(_formatted(message.text))
            code = _CODE.findall(message.text)
            if code:
                self.latest_code = code[-1][1]
        else:
            cursor.insertText(message.text)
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
            self._header(cursor, "DeepSeek · Generando")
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
        self.clear()

    def copy_code(self) -> None:
        if self.latest_code:
            QApplication.clipboard().setText(self.latest_code)
