"""Consola accesible de la máquina virtual, compartida por todas las vistas."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import QApplication, QFrame, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit, QPushButton, QVBoxLayout

from app.backend.contracts import ConsoleEntry, SessionState
from app.backend.session.session_manager import SessionManager
from app.frontend.styles.theme import COLORS


class ConsolePanel(QFrame):
    def __init__(self, session: SessionManager):
        super().__init__(objectName="tikuConsole")
        self.session = session
        self._last_state = None
        self._last_request = None
        column = QVBoxLayout(self)
        column.setContentsMargins(8, 5, 8, 6)
        column.setSpacing(4)
        header = QHBoxLayout()
        self.status = QLabel("Consola preparada.", objectName="consoleStatus")
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setWordWrap(True)
        header.addWidget(self.status, 1)
        self.copy_button = QPushButton("Copiar salida")
        self.copy_button.clicked.connect(self.copy_output)
        self.clear_button = QPushButton("Limpiar")
        self.clear_button.setAccessibleName("Limpiar la salida de la consola")
        self.clear_button.clicked.connect(session.clear_console)
        header.addWidget(self.copy_button)
        header.addWidget(self.clear_button)
        column.addLayout(header)
        self.output = QPlainTextEdit(readOnly=True, objectName="consoleOutput")
        self.output.setUndoRedoEnabled(False)
        self.output.setAccessibleName("Salida de la consola RISC-V")
        self.output.setPlaceholderText("La salida de ECALL aparece aquí.")
        self.output.setMinimumHeight(40)
        column.addWidget(self.output, 1)
        row = QHBoxLayout()
        self.input = QLineEdit(objectName="consoleInput")
        self.input.setAccessibleName("Entrada pendiente de ECALL")
        self.input.setMaxLength(1024)
        self.input.returnPressed.connect(self._submit)
        self.send = QPushButton("Enviar entrada")
        self.send.clicked.connect(self._submit)
        row.addWidget(self.input, 1)
        row.addWidget(self.send)
        column.addLayout(row)
        session.console_added.connect(self.append)
        session.console_cleared.connect(self.output.clear)
        session.changed.connect(self.sync_state)
        self.sync_state()

    def sync_state(self) -> None:
        state, request = self.session.state, self.session.pending_input
        if (state, request) == (self._last_state, self._last_request):
            return
        self._last_state, self._last_request = state, request
        self.input.setEnabled(request is not None)
        self.send.setEnabled(request is not None)
        self.input.setPlaceholderText(request.prompt if request else "Disponible al ejecutar una lectura ECALL.")
        self.status.setText(request.prompt if request else {
            SessionState.RUNNING: "Programa en ejecución.",
            SessionState.FINISHED: "Programa finalizado.",
            SessionState.ERROR: "La ejecución terminó con un error.",
            SessionState.PAUSED: "Programa en pausa.",
        }.get(state, "Consola preparada."))

    def append(self, entry: ConsoleEntry) -> None:
        bar = self.output.verticalScrollBar()
        follow = bar.maximum() - bar.value() < 9
        cursor = QTextCursor(self.output.document())
        cursor.movePosition(QTextCursor.MoveOperation.End)
        style = QTextCharFormat()
        style.setForeground(QColor(COLORS["technical-text"] if entry.kind == "output" else
                                    COLORS["console-error"] if entry.kind == "error" else COLORS["agent-accent"]))
        cursor.insertText(entry.text if entry.kind == "output" else
                          f"\n{'› ' if entry.kind == 'input' else ''}{entry.text}\n", style)
        length = self.output.document().characterCount()
        if length > 20_000:
            trim = QTextCursor(self.output.document())
            trim.setPosition(length - 16_000, QTextCursor.MoveMode.KeepAnchor)
            trim.removeSelectedText()
        if follow:
            bar.setValue(bar.maximum())

    def copy_output(self) -> None:
        text = self.output.textCursor().selectedText().replace("\u2029", "\n")
        if not text:
            text = "".join(entry.text for entry in self.session.console_entries if entry.kind == "output")
        QApplication.clipboard().setText(text)

    def _submit(self) -> None:
        if self.session.submit_input(self.input.text()):
            self.input.clear()
