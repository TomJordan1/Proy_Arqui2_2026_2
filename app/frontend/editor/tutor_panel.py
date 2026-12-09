"""Tutor permanente en la base del constructor."""
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import (
    QButtonGroup, QCheckBox, QFrame, QHBoxLayout, QLabel, QLineEdit, QListWidget, QPlainTextEdit,
    QPushButton, QStackedWidget, QVBoxLayout, QWidget,
)

from app.backend.assistant.controller import AssistantController
from app.backend.assistant.tools import DETAIL, PROPOSE
from app.backend.contracts import Diagnostic, ProposalPreview, TutorMessage, TutorStatus
from app.frontend.editor.listing import AssemblyView

_COLORS = {
    TutorStatus.UNCONFIGURED: "#CBD5E1", TutorStatus.CONFIGURED: "#93C5FD",
    TutorStatus.CONNECTED: "#86EFAC", TutorStatus.BUSY: "#FDE68A",
    TutorStatus.OFFLINE: "#FED7AA", TutorStatus.ERROR: "#FECDD3",
}
_DEFAULT_PROPOSAL = ("Sustituye el borrador por un programa que cargue 7 en x2 y 5 en x3 "
                     "y sume ambos en x5. Usa una vista previa y espera mi aprobación.")


def _button(title: str, name: str, tooltip: str = "") -> QPushButton:
    button = QPushButton(title, objectName=name)
    if tooltip:
        button.setToolTip(tooltip)
    return button


class TutorPanel(QFrame):
    wants_expand = Signal()
    accept_requested = Signal(object)

    def __init__(self, tutor: AssistantController):
        super().__init__(objectName="tutorPanel")
        self.tutor = tutor
        self._editable = True
        self._version = -1
        self._expanded = False
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 6, 8, 6)
        layout.setSpacing(5)
        top = QHBoxLayout()
        top.setSpacing(5)
        self.notice = QLabel()
        self.notice.setTextFormat(Qt.TextFormat.PlainText)
        self.notice.setWordWrap(True)
        self.notice.setObjectName("quiet")
        top.addWidget(self.notice, 1)
        self.cancel = _button("Cancelar", "cancelTutor", "Cancelar la solicitud en curso")
        self.cancel.clicked.connect(tutor.cancel)
        top.addWidget(self.cancel)
        layout.addLayout(top)

        self.settings = self._settings()
        self.settings.hide()
        layout.addWidget(self.settings)
        self.history = QPlainTextEdit(objectName="tutorHistory")
        self.history.setReadOnly(True)
        self.history.setAccessibleName("Historial del Tutor IA")
        self.history.setPlaceholderText("Consulta una instrucción, explica el paso o propone un programa.")
        self.history.setMinimumHeight(32)
        layout.addWidget(self.history, 1)
        self.proposal = self._proposal()
        self.proposal.hide()
        layout.addWidget(self.proposal)
        self.quick = QWidget()
        actions = QHBoxLayout(self.quick)
        actions.setContentsMargins(0, 0, 0, 0)
        actions.setSpacing(3)
        self.explain = _button("Explicar paso", "explainStep", "Explicar el paso y la fase que se están inspeccionando")
        self.explain.clicked.connect(lambda: self._ask("Explica el paso actual. Contrasta el PC y el efecto observado.", DETAIL))
        self.propose = _button("Proponer", "proposeProgram", "Validar una propuesta desde el texto escrito")
        self.propose.clicked.connect(lambda: self._ask(self._take_input() or _DEFAULT_PROPOSAL, PROPOSE))
        self.new_exercise = _button("Ejercicio", "newExercise", "Generar un ejercicio desde el objetivo escrito")
        self.new_exercise.clicked.connect(self._new_exercise)
        self.hint = _button("Pista", "askHint", "Solicitar la siguiente pista del ejercicio")
        self.hint.clicked.connect(self._hint)
        self.check = _button("Comprobar", "checkExercise", "Evaluar el ejercicio con los resultados del motor")
        self.check.clicked.connect(tutor.check_exercise)
        for button in (self.explain, self.propose, self.new_exercise, self.hint, self.check):
            actions.addWidget(button)
        layout.addWidget(self.quick)

        form = QHBoxLayout()
        form.setSpacing(5)
        self.prompt = QLineEdit(objectName="tutorPrompt")
        self.prompt.setAccessibleName("Consulta al Tutor IA")
        self.prompt.setPlaceholderText("Pregunta sobre RV32I o describe un programa…")
        self.prompt.setMaxLength(800)
        self.prompt.returnPressed.connect(self._send)
        form.addWidget(self.prompt, 1)
        self.send = _button("Enviar", "sendTutor")
        self.send.clicked.connect(self._send)
        form.addWidget(self.send)
        layout.addLayout(form)
        tutor.message_added.connect(self._append)
        tutor.status_changed.connect(self._render_status)
        tutor.exercise_changed.connect(self._render_status)
        tutor.proposal_ready.connect(self._render_preview)
        for message in tutor.transcript:
            self._append(message)
        self._render_status()

    def _settings(self) -> QFrame:
        section = QFrame(objectName="tutorSettings")
        column = QVBoxLayout(section)
        column.setContentsMargins(6, 4, 6, 4)
        column.setSpacing(4)
        row = QHBoxLayout()
        row.setSpacing(4)
        self.key_input = QLineEdit(objectName="deepseekKey")
        self.key_input.setAccessibleName("Clave API de DeepSeek")
        self.key_input.setPlaceholderText("Pega tu clave de DeepSeek")
        self.key_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.key_input.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        self.key_input.setMaxLength(200)
        self.key_input.returnPressed.connect(self._save_key)
        row.addWidget(self.key_input, 1)
        save = self.save_key = _button("Guardar clave", "saveDeepSeekKey")
        save.clicked.connect(self._save_key)
        row.addWidget(save)
        column.addLayout(row)

        options = QHBoxLayout()
        options.setSpacing(4)
        self.remember = QCheckBox("Recordar en este equipo", objectName="rememberDeepSeek")
        self.remember.setChecked(self.tutor.remembered)
        self.remember.setEnabled(self.tutor.can_remember)
        self.remember.setToolTip("Windows protege la clave con DPAPI para tu cuenta. Desmarca para usarla solo en esta sesión.")
        options.addWidget(self.remember, 1)
        self.balance = _button("Comprobar saldo", "checkDeepSeekBalance")
        self.balance.clicked.connect(self.tutor.verify_balance)
        options.addWidget(self.balance)
        self.remove_key = _button("Retirar", "removeDeepSeekKey", "Retirar la clave de TIKU y del equipo")
        self.remove_key.clicked.connect(self._remove_key)
        options.addWidget(self.remove_key)
        column.addLayout(options)
        return section

    def _proposal(self) -> QFrame:
        section = QFrame(objectName="proposalPreview")
        column = QVBoxLayout(section)
        column.setContentsMargins(6, 4, 6, 4)
        column.setSpacing(4)
        self.proposal_title = QLabel()
        self.proposal_title.setObjectName("previewTitle")
        column.addWidget(self.proposal_title)
        self.preview_rows = QListWidget(objectName="tutorPreviewRows")
        self.preview_rows.setAccessibleName("Fichas propuestas y validadas")
        self.preview_rows.setFixedHeight(53)
        column.addWidget(self.preview_rows)
        self.preview_note = QLabel(objectName="quiet")
        self.preview_note.setTextFormat(Qt.TextFormat.PlainText)
        self.preview_note.setWordWrap(True)
        self.preview_note.setMaximumHeight(32)
        column.addWidget(self.preview_note)
        buttons = QHBoxLayout()
        self.accept = _button("Aceptar e insertar", "acceptTutorProposal")
        self.accept.clicked.connect(self._accept)
        dismiss = _button("Descartar", "discardTutorProposal")
        dismiss.clicked.connect(lambda: self.tutor.dismiss_preview())
        buttons.addStretch()
        buttons.addWidget(dismiss)
        buttons.addWidget(self.accept)
        column.addLayout(buttons)
        return section

    def toggle_settings(self) -> None:
        show = self.settings.isHidden()
        if show:
            self.wants_expand.emit()
            self.remember.setChecked(self.tutor.remembered)
            self.settings.show()
            self.key_input.setFocus()
        else:
            self.close_settings()

    def close_settings(self) -> None:
        self.key_input.clear()
        self.settings.hide()

    def set_expanded(self, expanded: bool) -> None:
        self._expanded = expanded
        if not expanded:
            self.close_settings()
        self._update_preview_access()

    def set_editable(self, allowed: bool, version: int) -> None:
        if (allowed, version) != (self._editable, self._version):
            self._editable, self._version = allowed, version
            self._update_preview_access()

    def _save_key(self) -> None:
        key = self.key_input.text()
        self.key_input.clear()
        self.tutor.configure(key, self.remember.isChecked())

    def _remove_key(self) -> None:
        self.key_input.clear()
        if self.tutor.remove_key():
            self.remember.setChecked(False)

    def _take_input(self) -> str:
        text = self.prompt.text()
        self.prompt.clear()
        return text

    def _send(self) -> None:
        self._ask(self._take_input())

    def _ask(self, text: str, preferred: str | None = None) -> None:
        if text.strip():
            self.close_settings()
            self.wants_expand.emit()
            self.tutor.ask(text, preferred)

    def _new_exercise(self) -> None:
        self.close_settings()
        self.wants_expand.emit()
        self.tutor.new_exercise(self._take_input())

    def _hint(self) -> None:
        self.close_settings()
        self.wants_expand.emit()
        self.tutor.ask_hint()

    def _accept(self) -> None:
        if self.tutor.preview is not None:
            self.accept_requested.emit(self.tutor.preview)

    def _append(self, message: TutorMessage) -> None:
        self.history.appendPlainText(f"{message.source}\n{message.text}\n")
        self.history.moveCursor(QTextCursor.MoveOperation.End)

    def _render_status(self) -> None:
        busy = self.tutor.busy
        self.notice.setText(self.tutor.notice)
        self.notice.setToolTip(self.tutor.notice)
        self.cancel.setVisible(busy)
        for button in (self.send, self.explain, self.propose, self.new_exercise, self.save_key, self.key_input):
            button.setEnabled(not busy)
        self.balance.setEnabled(self.tutor.has_key and not busy)
        self.remove_key.setEnabled(not busy and (self.tutor.has_key or self.tutor.status == TutorStatus.ERROR))
        self.hint.setEnabled(not busy and self.tutor.exercise is not None and self.tutor.hint_level < 3)
        self.hint.setText(f"Pista {self.tutor.hint_level + 1}/3" if self.tutor.exercise and self.tutor.hint_level < 3 else "Pista")
        self.check.setEnabled(self.tutor.exercise is not None)
        self._update_preview_access()

    def _render_preview(self, preview: ProposalPreview | None) -> None:
        self.preview_rows.clear()
        if preview is not None:
            self.close_settings()
            self.wants_expand.emit()
            action = "Añadir" if preview.mode == "append" else "Sustituir el borrador"
            self.proposal_title.setText(f"{action} · {len(preview.tiles)} fichas validadas")
            for row in preview.rows:
                labels = " ".join(f"{label}:" for label in row.labels)
                self.preview_rows.addItem(f"0x{row.pc:04X}   {labels} {row.assembly}")
        self._update_preview_access()

    def _update_preview_access(self) -> None:
        preview = self.tutor.preview
        self.proposal.setVisible(preview is not None and self._expanded)
        if preview is not None:
            fresh = preview.program_version == self._version
            self.accept.setEnabled(fresh and self._editable and not self.tutor.busy)
            self.preview_note.setText(preview.explanation_es if fresh
                                      else "El borrador cambió. Solicita una nueva propuesta.")
            self.preview_note.setToolTip(self.preview_note.text())


class BottomDockWidget(QFrame):
    tutor_opened = Signal()

    def __init__(self, listing: AssemblyView, tutor: AssistantController):
        super().__init__(objectName="builderDock")
        self.tutor = tutor
        self.listing = listing
        self._expanded = False
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        header = QFrame(objectName="builderDockBar")
        row = QHBoxLayout(header)
        row.setContentsMargins(5, 3, 5, 3)
        row.setSpacing(4)
        self.asm_tab = _button("Ensamblador RV32I", "assemblyTab")
        self.tutor_tab = _button("Tutor IA", "tutorTab")
        group = QButtonGroup(self)
        for button in (self.asm_tab, self.tutor_tab):
            button.setCheckable(True)
            group.addButton(button)
            row.addWidget(button)
        self.asm_tab.setChecked(True)
        self.asm_tab.clicked.connect(self.show_assembly)
        self.tutor_tab.clicked.connect(self.show_tutor)
        self.badge = QLabel(objectName="tutorBadge")
        self.badge.setTextFormat(Qt.TextFormat.PlainText)
        row.addWidget(self.badge)
        row.addStretch()
        self.key_button = _button("Clave", "configureDeepSeek", "Configurar la clave de API de DeepSeek")
        self.key_button.clicked.connect(self._configure)
        row.addWidget(self.key_button)
        self.size_button = _button("Ampliar", "expandTutor", "Ampliar o contraer el tutor")
        self.size_button.clicked.connect(self._toggle_size)
        row.addWidget(self.size_button)
        layout.addWidget(header)
        self.stack = QStackedWidget()
        self.stack.setMinimumHeight(118)
        self.panel = TutorPanel(tutor)
        self.panel.wants_expand.connect(lambda: self.show_tutor(expand=True))
        self.stack.addWidget(listing)
        self.stack.addWidget(self.panel)
        layout.addWidget(self.stack)
        tutor.status_changed.connect(self._status)
        self._status()
        self.show_assembly()

    def show_assembly(self) -> None:
        self.panel.close_settings()
        self.stack.setCurrentWidget(self.listing)
        self.asm_tab.setChecked(True)
        self.key_button.hide()
        self.size_button.setText("Ampliar")
        self.stack.setFixedHeight(118)

    def show_tutor(self, checked: bool = False, *, expand: bool | None = None) -> None:
        previous = self.stack.currentWidget()
        if expand is not None:
            self._expanded = expand
        self.stack.setCurrentWidget(self.panel)
        self.tutor_tab.setChecked(True)
        self.key_button.show()
        self.size_button.setText("Contraer" if self._expanded else "Ampliar")
        self.stack.setFixedHeight(300 if self._expanded else 133)
        self.panel.set_expanded(self._expanded)
        if previous is not self.panel:
            self.tutor_opened.emit()

    def _toggle_size(self) -> None:
        self.show_tutor(expand=not self._expanded if self.stack.currentWidget() is self.panel else True)

    def _configure(self) -> None:
        self.show_tutor(expand=True)
        self.panel.toggle_settings()

    def set_diagnostic(self, diagnostic: Diagnostic | None) -> None:
        self.asm_tab.setText("Ensamblador RV32I !" if diagnostic and diagnostic.code != "E_EMPTY" else "Ensamblador RV32I")
        self.asm_tab.setToolTip(diagnostic.message if diagnostic else "Ver direcciones y palabras de máquina")

    def _status(self) -> None:
        state = self.tutor.status
        self.badge.setText(state.value)
        self.badge.setToolTip(self.tutor.notice)
        self.badge.setAccessibleName(f"Tutor IA. {state.value}")
        self.badge.setStyleSheet(f"color: {_COLORS[state]}; font-size: 10px; font-weight: 700;")
