"""Tutor permanente en la base del constructor."""
from collections.abc import Callable
from dataclasses import replace
from html import escape

from PySide6.QtCore import QEasingCurve, QSize, Qt, QTimer, QVariantAnimation, Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QApplication, QButtonGroup, QCheckBox, QDialog, QDialogButtonBox, QFormLayout, QFrame, QHBoxLayout,
    QLabel, QLineEdit, QMessageBox, QPlainTextEdit, QPushButton, QScrollArea, QSpinBox, QStackedWidget, QVBoxLayout,
    QWidget,
)

from app.backend.assistant.budget import Usage
from app.backend.assistant.controller import AssistantController
from app.backend.assistant.tools import ACTION, DETAIL, PROPOSE, SOURCE, VALIDATE
from app.backend.contracts import (
    Diagnostic, Family, InstructionSpec, Mnemonic, ProposalPreview, TutorMessage, TutorStatus,
)
from app.frontend.editor.listing import AssemblyView
from app.frontend.editor.console import ConsolePanel
from app.frontend.editor.tutor_history import TutorHistory
from app.frontend.styles.theme import FAMILY_COLORS, refresh_style
from app.paths import resource_path

_DEFAULT_PROPOSAL = ("Sustituye el borrador por un programa que cargue 7 en x2 y 5 en x3 "
                     "y sume ambos en x5. Usa una vista previa y espera mi aprobación.")
_TOOL_LABELS = {
    DETAIL: "Leyendo estado del procesador...",
    VALIDATE: "Validando fichas RV32I...",
    PROPOSE: "Generando vista previa...",
    SOURCE: "Validando código ensamblador...",
    ACTION: "Preparando una acción...",
}
_ASM_NORMAL_H = 118
_ASM_EXPANDED_H = 260
_TUTOR_NORMAL_H = 220
_TUTOR_EXPANDED_H = 380

def _button(title: str, name: str, tooltip: str = "") -> QPushButton:
    button = QPushButton(title, objectName=name)
    if tooltip:
        button.setToolTip(tooltip)
    return button


class PreviewList(QFrame):
    """Contenedor visual de fichas propuestas con colores por familia RV32I."""

    def __init__(self, families: dict[Mnemonic, Family]) -> None:
        super().__init__(objectName="tutorPreviewRows")
        self._families = families
        self._rows: list[QWidget] = []
        outer = QVBoxLayout(self)
        outer.setContentsMargins(2, 2, 2, 2)
        outer.setSpacing(0)
        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll.setMaximumHeight(76)
        self._host = QWidget()
        self._host.setStyleSheet("background: transparent;")
        self._list = QVBoxLayout(self._host)
        self._list.setContentsMargins(4, 3, 4, 3)
        self._list.setSpacing(3)
        self._list.addStretch()
        self._scroll.setWidget(self._host)
        outer.addWidget(self._scroll)

    def count(self) -> int:
        return len(self._rows)

    def clear(self) -> None:
        while self._rows:
            widget = self._rows.pop()
            self._list.removeWidget(widget)
            widget.deleteLater()

    def set_preview(self, preview: ProposalPreview) -> None:
        self.clear()
        insert_at = 0
        for row, tile in zip(preview.rows, preview.tiles, strict=False):
            family = self._families.get(tile.mnemonic, Family.ARITHMETIC)
            top, bottom, bevel, _ = FAMILY_COLORS[family]
            item = QWidget()
            item.setStyleSheet("background: transparent;")
            line = QHBoxLayout(item)
            line.setContentsMargins(0, 0, 0, 0)
            line.setSpacing(6)
            addr = QLabel(f"0x{row.pc:04X}")
            addr.setStyleSheet("color: #64748B; font-family: 'Consolas'; font-size: 10.5px; font-weight: 700;")
            line.addWidget(addr)
            if row.labels:
                lbl = QLabel(" ".join(f"{name}:" for name in row.labels))
                lbl.setStyleSheet("color: #FBBF24; font-family: 'Consolas'; font-size: 10.5px; font-weight: 700;")
                line.addWidget(lbl)
            chip = QLabel(row.assembly)
            chip.setStyleSheet(
                f"background: qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 {top},stop:1 {bottom}); "
                f"color: #FFFFFF; border: 1px solid {bottom}; border-bottom: 2px solid {bevel}; "
                "border-radius: 6px; padding: 2px 8px; font-family: 'Consolas'; font-size: 11px; font-weight: 700;"
            )
            line.addWidget(chip)
            line.addStretch()
            self._list.insertWidget(insert_at, item)
            self._rows.append(item)
            insert_at += 1


class TutorPanel(QFrame):
    wants_expand = Signal()
    accept_requested = Signal(object)

    def __init__(
        self,
        tutor: AssistantController,
        catalogue: tuple[InstructionSpec, ...] = (),
        sound: Callable[[str], None] | None = None,
    ):
        super().__init__(objectName="tutorPanel")
        self.tutor = tutor
        self._sound = sound or (lambda _name: None)
        self._families = {spec.mnemonic: spec.family for spec in catalogue}
        self._editable = True
        self._version = -1
        self._expanded = False
        self._tool_text = ""
        self._pulse_step = 0
        self._pulse_timer = QTimer(self)
        self._pulse_timer.setInterval(300)
        self._pulse_timer.timeout.connect(self._tick_activity)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 6, 8, 7)
        layout.setSpacing(5)

        brand = QHBoxLayout()
        brand.setSpacing(5)
        self.avatar = QIcon(str(resource_path("public/icons/tukituki.svg")))
        avatar = QLabel()
        avatar.setPixmap(self.avatar.pixmap(25, 25))
        brand.addWidget(avatar)
        name = QLabel("TukiTuki AI", objectName="tukitukiName")
        brand.addWidget(name)
        provider = QLabel("Tutor RV32I", objectName="tukitukiProvider")
        provider.setToolTip("Tutor inteligente integrado en TIKU")
        brand.addWidget(provider)
        brand.addStretch(1)
        self.new_chat = _button("Nueva", "newTutorConversation", "Archivar esta conversación e iniciar otra")
        self.new_chat.setAccessibleName("Nueva conversación de TukiTuki AI")
        self.new_chat.clicked.connect(tutor.new_conversation)
        brand.addWidget(self.new_chat)
        self.usage_button = _button("Consumo", "tutorUsage")
        self.usage_button.setAccessibleName("Consumo de TukiTuki AI")
        self.usage_button.clicked.connect(self._show_usage)
        brand.addWidget(self.usage_button)
        self.history_button = _button("Historial", "fullTutorHistory", "Ver o borrar la conversación local completa")
        self.history_button.clicked.connect(self._show_history)
        self.history_button.setVisible(self.tutor.has_history)
        brand.addWidget(self.history_button)
        self.cancel = _button("Cancelar", "cancelTutor", "Cancelar la solicitud en curso")
        self.cancel.clicked.connect(self._cancel_request)
        brand.addWidget(self.cancel)
        layout.addLayout(brand)

        self.notice = QLabel(objectName="tutorNoticePill")
        self.notice.setTextFormat(Qt.TextFormat.PlainText)
        self.notice.setWordWrap(True)
        layout.addWidget(self.notice)

        self.settings = self._settings()
        self.settings.hide()
        layout.addWidget(self.settings)

        self.exercise_card = self._exercise_card()
        self.exercise_card.hide()
        layout.addWidget(self.exercise_card)

        self.activity_bar = QFrame(objectName="tutorActivityBar")
        act_row = QHBoxLayout(self.activity_bar)
        act_row.setContentsMargins(8, 3, 8, 3)
        act_row.setSpacing(6)
        self.activity_label = QLabel(objectName="tutorActivityText")
        act_row.addWidget(self.activity_label, 1)
        self.activity_bar.hide()
        layout.addWidget(self.activity_bar)

        self.history = TutorHistory()
        layout.addWidget(self.history, 1)
        self.copy_code = _button(
            "Copiar último texto",
            "copyTutorCode",
            "Copiar el último bloque de código o texto de TukiTuki AI",
        )
        self.copy_code.clicked.connect(self.history.copy_code)
        self.copy_code.hide()
        layout.addWidget(self.copy_code, alignment=Qt.AlignmentFlag.AlignRight)
        self.proposal = self._proposal()
        self.proposal.hide()
        layout.addWidget(self.proposal)

        self.pending = QFrame(objectName="proposalPreview")
        confirmation = QVBoxLayout(self.pending)
        confirmation.setContentsMargins(7, 5, 7, 5)
        self.pending_label = QLabel(wordWrap=True)
        self.pending_label.setTextFormat(Qt.TextFormat.PlainText)
        confirmation.addWidget(self.pending_label)
        review = QHBoxLayout()
        deny = _button("Descartar", "dismissTikuAction")
        deny.clicked.connect(tutor.dismiss_action)
        self.accept_action = _button("Ejecutar acción", "confirmTikuAction")
        self.accept_action.clicked.connect(tutor.confirm_action)
        review.addStretch()
        review.addWidget(deny)
        review.addWidget(self.accept_action)
        confirmation.addLayout(review)
        layout.addWidget(self.pending)

        self.quick = QWidget()
        self.quick.setStyleSheet("background: transparent;")
        actions = QHBoxLayout(self.quick)
        actions.setContentsMargins(0, 0, 0, 0)
        actions.setSpacing(5)
        self.explain = _button("Explicar paso", "explainStep", "Explicar el paso y la fase que se están inspeccionando")
        self.explain.clicked.connect(lambda: self._ask("Explica el paso actual. Contrasta el PC y el efecto observado."))
        self.propose = _button("Proponer", "proposeProgram", "Validar una propuesta desde el texto escrito")
        self.propose.clicked.connect(lambda: self._ask(self._take_input() or _DEFAULT_PROPOSAL, PROPOSE))
        self.new_exercise = _button("Ejercicio", "newExercise", "Generar un ejercicio desde el objetivo escrito")
        self.new_exercise.clicked.connect(self._new_exercise)
        for button in (self.explain, self.propose, self.new_exercise):
            actions.addWidget(button)
        self.next_demo = _button("Siguiente", "nextTikuDemo", "Avanzar en la demostración guiada")
        self.next_demo.clicked.connect(tutor.next_demo)
        actions.addWidget(self.next_demo)
        actions.addStretch()
        layout.addWidget(self.quick)

        form = QHBoxLayout()
        form.setSpacing(5)
        self.prompt = QLineEdit(objectName="tutorPrompt")
        self.prompt.setAccessibleName("Consulta o comando para TukiTuki AI")
        self.prompt.setPlaceholderText("Pregunta sobre RV32I, pide un cambio o escribe «Dale play»…")
        self.prompt.setMaxLength(800)
        self.prompt.returnPressed.connect(self._send)
        form.addWidget(self.prompt, 1)
        self.send = _button("Enviar", "sendTutor")
        self.send.clicked.connect(self._send)
        form.addWidget(self.send)
        layout.addLayout(form)

        tutor.message_added.connect(self._append)
        tutor.status_changed.connect(self._render_status)
        tutor.exercise_changed.connect(self._render_exercise)
        tutor.exercise_checked.connect(self._render_goal_results)
        tutor.proposal_ready.connect(self._render_preview)
        tutor.response_partial.connect(self.history.set_progress)
        tutor.conversation_reset.connect(self._reset_history)
        tutor.usage_changed.connect(self._render_usage)
        tutor.interaction_changed.connect(self._render_interaction)
        for message in tutor.transcript:
            self._append(message)
        tutor.tool_used.connect(self._on_tool_used)

        self._render_exercise()
        self._render_interaction()
        self._render_usage()

    def _settings(self) -> QFrame:
        section = QFrame(objectName="tutorSettings")
        column = QVBoxLayout(section)
        column.setContentsMargins(7, 5, 7, 5)
        column.setSpacing(4)
        row = QHBoxLayout()
        row.setSpacing(5)
        self.key_input = QLineEdit(objectName="deepseekKey")
        self.key_input.setAccessibleName("Clave de DeepSeek para TukiTuki AI")
        self.key_input.setPlaceholderText("Pega tu clave de acceso")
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
        options.setSpacing(5)
        self.remember = QCheckBox("Recordar en este equipo", objectName="rememberDeepSeek")
        self.remember.setChecked(self.tutor.remembered)
        self.remember.setEnabled(self.tutor.can_remember)
        self.remember.setToolTip("Windows protege la clave con DPAPI para tu cuenta. Desmarca para usarla solo en esta sesión.")
        options.addWidget(self.remember, 1)
        self.balance = _button("Comprobar saldo", "checkDeepSeekBalance")
        self.balance.clicked.connect(self._verify_balance)
        options.addWidget(self.balance)
        self.remove_key = _button("Retirar", "removeDeepSeekKey", "Retirar la clave de TIKU y del equipo")
        self.remove_key.clicked.connect(self._remove_key)
        options.addWidget(self.remove_key)
        column.addLayout(options)

        memory_row = QHBoxLayout()
        memory_row.setSpacing(5)
        self.memory_input = QLineEdit(objectName="tutorStudyMemory")
        self.memory_input.setAccessibleName("Preferencias de estudio de TukiTuki AI")
        self.memory_input.setPlaceholderText("Preferencias de estudio (ej. respuestas breves, practicar bucles…)")
        self.memory_input.setMaxLength(400)
        self.memory_input.returnPressed.connect(self._save_memory)
        memory_row.addWidget(self.memory_input, 1)
        self.save_memory = _button("Guardar notas", "saveTutorMemory",
                                   "Guardar preferencias de estudio entre conversaciones")
        self.save_memory.clicked.connect(self._save_memory)
        memory_row.addWidget(self.save_memory)
        self.clear_memory = _button("Limpiar", "clearTutorMemory", "Borrar las preferencias de estudio guardadas")
        self.clear_memory.clicked.connect(self._clear_memory)
        memory_row.addWidget(self.clear_memory)
        column.addLayout(memory_row)
        return section

    def _exercise_card(self) -> QFrame:
        card = QFrame(objectName="tutorExerciseCard")
        column = QVBoxLayout(card)
        column.setContentsMargins(8, 5, 8, 5)
        column.setSpacing(4)
        top = QHBoxLayout()
        top.setSpacing(5)
        self.exercise_title = QLabel(objectName="exerciseTitle")
        self.exercise_title.setWordWrap(False)
        top.addWidget(self.exercise_title, 1)
        self.hint = _button("Pista", "askHint", "Solicitar la siguiente pista del ejercicio")
        self.hint.clicked.connect(self._hint)
        self.check = _button("Comprobar", "checkExercise", "Evaluar el ejercicio con los resultados del motor")
        self.check.clicked.connect(self._check_exercise)
        top.addWidget(self.hint)
        top.addWidget(self.check)
        column.addLayout(top)
        self._goal_row = QHBoxLayout()
        self._goal_row.setContentsMargins(0, 0, 0, 0)
        self._goal_row.setSpacing(4)
        self._goal_chips: list[QLabel] = []
        column.addLayout(self._goal_row)
        return card

    def _proposal(self) -> QFrame:
        section = QFrame(objectName="proposalPreview")
        column = QVBoxLayout(section)
        column.setContentsMargins(7, 5, 7, 5)
        column.setSpacing(4)
        self.proposal_title = QLabel()
        self.proposal_title.setObjectName("previewTitle")
        column.addWidget(self.proposal_title)
        self.preview_rows = PreviewList(self._families)
        self.preview_rows.setAccessibleName("Fichas propuestas y validadas")
        column.addWidget(self.preview_rows)
        self.preview_note = QLabel(objectName="previewNote")
        self.preview_note.setTextFormat(Qt.TextFormat.PlainText)
        self.preview_note.setMinimumWidth(0)
        self.preview_note.setWordWrap(False)
        column.addWidget(self.preview_note)
        buttons = QHBoxLayout()
        buttons.setSpacing(5)
        self.copy_proposal = _button("Copiar código", "copyTutorProposal",
                                     "Copiar el código ensamblador validado de esta propuesta")
        self.copy_proposal.clicked.connect(self._copy_proposal)
        self.accept = _button("Aceptar e insertar", "acceptTutorProposal")
        self.accept.clicked.connect(self._accept)
        dismiss = _button("Descartar", "discardTutorProposal")
        dismiss.clicked.connect(self._dismiss_preview)
        buttons.addWidget(self.copy_proposal)
        buttons.addStretch()
        buttons.addWidget(dismiss)
        buttons.addWidget(self.accept)
        column.addLayout(buttons)
        return section

    def toggle_settings(self) -> None:
        show = self.settings.isHidden()
        self._sound("uiClick")
        if show:
            self.wants_expand.emit()
            self.remember.setChecked(self.tutor.remembered)
            self.memory_input.setText(self.tutor.study_memory)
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
        self._sound("uiClick")
        key = self.key_input.text()
        self.key_input.clear()
        self.tutor.configure(key, self.remember.isChecked())

    def _remove_key(self) -> None:
        self._sound("uiClick")
        self.key_input.clear()
        if self.tutor.remove_key():
            self.remember.setChecked(False)

    def _verify_balance(self) -> None:
        self._sound("uiClick")
        self.tutor.verify_balance()

    def _save_memory(self) -> None:
        self._sound("uiClick")
        if self.tutor.set_study_memory(self.memory_input.text()):
            self.memory_input.setText(self.tutor.study_memory)

    def _clear_memory(self) -> None:
        self._sound("uiClick")
        if self.tutor.clear_study_memory():
            self.memory_input.clear()

    def _cancel_request(self) -> None:
        self._sound("uiClick")
        self.tutor.cancel()

    def _take_input(self) -> str:
        text = self.prompt.text()
        self.prompt.clear()
        return text

    def _send(self) -> None:
        self._ask(self._take_input())

    def _ask(self, text: str, preferred: str | None = None) -> None:
        if text.strip():
            self._sound("uiClick")
            self.close_settings()
            self.wants_expand.emit()
            self.tutor.ask(text, preferred)

    def _new_exercise(self) -> None:
        self._sound("uiClick")
        self.close_settings()
        self.wants_expand.emit()
        self.tutor.new_exercise(self._take_input())

    def _hint(self) -> None:
        self._sound("uiClick")
        self.close_settings()
        self.wants_expand.emit()
        self.tutor.ask_hint()

    def _check_exercise(self) -> None:
        self._sound("uiClick")
        self.tutor.check_exercise()

    def _copy_proposal(self) -> None:
        if self.tutor.preview is not None:
            text = self.tutor.preview.assembly_text
            if text:
                self._sound("uiClick")
                QApplication.clipboard().setText(text)

    def _accept(self) -> None:
        if self.tutor.preview is not None:
            self.accept_requested.emit(self.tutor.preview)

    def _dismiss_preview(self) -> None:
        self._sound("cardPop")
        self.tutor.dismiss_preview()

    def _append(self, message: TutorMessage) -> None:
        self.history.add_message(message)
        self.copy_code.setVisible(bool(self.history.latest_code or self.history.latest_reply) and not self.tutor.busy)
        if self.history_button.isHidden() and self.tutor.has_history:
            self.history_button.show()

    def _reset_history(self) -> None:
        self.history.reset()
        self.history_button.setVisible(self.tutor.has_history)
        self.copy_code.hide()

    def _show_history(self) -> None:
        dialog = QDialog(self.window())
        dialog.setWindowTitle("Conversación local de TukiTuki AI")
        dialog.resize(700, 480)
        column = QVBoxLayout(dialog)
        content = QPlainTextEdit(readOnly=True)
        content.setAccessibleName("Conversación local completa")
        previous = self.tutor.previous_transcript
        current = self.tutor.full_transcript
        blocks: list[str] = []
        for m in previous:
            if m.text.startswith("Chat antiguo ("):
                blocks.append(f"─────────── {m.text} ───────────")
            elif m.text in ("Conversación anterior", "--- Nueva conversación ---"):
                blocks.append("─────────── Chat antiguo ───────────")
            else:
                blocks.append(f"{m.source}\n{m.text}")
        if previous and current:
            blocks.append("───────────── Conversación actual ─────────────")
        for m in current:
            blocks.append(f"{m.source}\n{m.text}")
        messages = previous + current
        content.setPlainText("\n\n".join(blocks))
        column.addWidget(content)
        actions = QHBoxLayout()
        clear_btn = _button("Borrar historial", "clearTutorHistory",
                            "Eliminar definitivamente la conversación actual y las archivadas")
        clear_btn.setEnabled(bool(messages))
        close_btn = _button("Cerrar", "closeTutorHistory")
        close_btn.clicked.connect(dialog.accept)

        def _confirm_clear() -> None:
            reply = QMessageBox.question(
                dialog,
                "Borrar historial",
                "¿Eliminar definitivamente todo el historial de TukiTuki AI (conversación actual y archivadas)?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if reply == QMessageBox.StandardButton.Yes and self.tutor.clear_history():
                content.clear()
                clear_btn.setEnabled(False)
                dialog.accept()

        clear_btn.clicked.connect(_confirm_clear)
        actions.addWidget(clear_btn)
        actions.addStretch(1)
        actions.addWidget(close_btn)
        column.addLayout(actions)
        dialog.exec()
        dialog.deleteLater()

    @staticmethod
    def _usage_line(label: str, usage: Usage) -> str:
        requests = "solicitud" if usage.requests == 1 else "solicitudes"
        return (f"{label} · {usage.total:,} tokens, {usage.requests} {requests}\n"
                f"Entrada {usage.prompt:,} · de caché {usage.cached:,}\n"
                f"Salida {usage.output:,} · razonamiento incluido {usage.reasoning:,}\n"
                f"Herramientas {usage.tools} · reintentos {usage.retries} · sin datos de uso {usage.unreported}\n"
                f"Solicitudes con estimación histórica {usage.estimated}")

    def _render_usage(self) -> None:
        today = self.tutor.daily_usage
        self.usage_button.setToolTip(f"{today.total:,} tokens hoy · abre Consumo"
                                     if today is not None else "Consulta el registro local")

    def _show_usage(self) -> None:
        self.tutor.refresh_usage()
        dialog = QDialog(self.window())
        dialog.setWindowTitle("Consumo de TukiTuki AI")
        dialog.setMinimumWidth(440)
        column = QVBoxLayout(dialog)
        session = QLabel()
        daily = QLabel()
        for label in (session, daily):
            label.setTextFormat(Qt.TextFormat.PlainText)
            column.addWidget(label)

        def update_usage() -> None:
            session.setText(self._usage_line("Sesión", self.tutor.session_usage))
            today = self.tutor.daily_usage
            if today is None:
                daily.setText("El registro diario no está disponible.")
            else:
                overall = self.tutor.accumulated_usage
                daily.setText(self._usage_line("Hoy", today) +
                              f"\nAcumulado del registro: {overall.total:,} tokens en {overall.requests} solicitudes.")

        update_usage()
        form = QFormLayout()
        enabled = QCheckBox("Permitir consultas a DeepSeek")
        enabled.setChecked(self.tutor.limits.enabled)
        form.addRow(enabled)
        use_limit = QCheckBox("Aplicar un límite diario voluntario")
        limit = QSpinBox()
        limit.setRange(1000, 1_000_000)
        limit.setSuffix(" tokens")
        limit.setAccessibleName("Tope voluntario del día")
        daily_tokens = self.tutor.limits.daily_tokens
        use_limit.setChecked(daily_tokens is not None)
        limit.setEnabled(use_limit.isChecked())
        limit.setValue(daily_tokens if daily_tokens is not None else 50_000)
        use_limit.toggled.connect(limit.setEnabled)
        form.addRow(use_limit, limit)
        column.addLayout(form)
        balance = self.tutor.balance_summary
        note = QLabel((f"Último saldo comprobado en DeepSeek: {balance}.\n" if balance else
                       "Consulta el saldo de DeepSeek desde Clave.\n") +
                      "Si activas un tope local, se aplica al alcanzar el consumo registrado del día.")
        note.setWordWrap(True)
        column.addWidget(note)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Save).setText("Guardar")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("Cancelar")
        warning = QLabel(objectName="budgetWarning", wordWrap=True)
        column.addWidget(warning)
        column.addWidget(buttons)

        def submit() -> None:
            limits = replace(self.tutor.limits, daily_tokens=limit.value() if use_limit.isChecked() else None,
                             enabled=enabled.isChecked())
            if self.tutor.configure_limits(limits):
                dialog.accept()
            else:
                warning.setText(self.tutor.notice)

        buttons.accepted.connect(submit)
        buttons.rejected.connect(dialog.reject)
        self.tutor.usage_changed.connect(update_usage)
        try:
            dialog.exec()
        finally:
            self.tutor.usage_changed.disconnect(update_usage)
            dialog.deleteLater()

    def _on_tool_used(self, tool_name: str) -> None:
        self._tool_text = _TOOL_LABELS.get(tool_name, f"Ejecutando {tool_name}...")
        self._update_activity_text()

    def _tick_activity(self) -> None:
        self._pulse_step = (self._pulse_step + 1) % 3
        self._update_activity_text()

    def _update_activity_text(self) -> None:
        dots = "." * (self._pulse_step + 1)
        base = self.tutor.local_activity if not self.tutor.busy and self.tutor.local_activity else (
            self._tool_text or "Pensando")
        self.activity_label.setText(f"{base.rstrip('.')} {dots}")

    def _render_exercise(self) -> None:
        while self._goal_chips:
            chip = self._goal_chips.pop()
            self._goal_row.removeWidget(chip)
            chip.deleteLater()
        while self._goal_row.count():
            self._goal_row.takeAt(0)
        exercise = self.tutor.exercise
        self.exercise_card.setVisible(exercise is not None)
        if exercise is not None:
            self.exercise_title.setText(exercise.title)
            self.exercise_card.setToolTip(f"<p>{escape(exercise.statement)}</p>")
            for goal in exercise.goals:
                loc = f"x{goal.location}" if goal.kind == "register" else f"0x{goal.location:04X}"
                chip = QLabel(f"{loc} = {goal.value}", objectName="exerciseGoalChip")
                chip.setProperty("goalText", chip.text())
                chip.setProperty("goalState", "")
                self._goal_row.addWidget(chip)
                self._goal_chips.append(chip)
            self._goal_row.addStretch()
        self._render_status()

    def _render_goal_results(self, results: tuple[bool, ...] | None) -> None:
        if not results:
            return
        for chip, ok in zip(self._goal_chips, results, strict=False):
            goal = chip.property("goalText")
            chip.setText(("✓ " if ok else "! ") + goal)
            chip.setAccessibleName(f"{goal}. " + ("Correcto" if ok else "Por revisar"))
            chip.setProperty("goalState", "ok" if ok else "fail")
            refresh_style(chip)

    def _render_status(self) -> None:
        busy = self.tutor.busy
        status = self.tutor.status
        connected = self.tutor.limits.enabled
        notice_text = self.tutor.notice if connected else "Conexión desactivada. Referencia local disponible."
        self.notice.setText(notice_text)
        self.notice.setToolTip(notice_text)
        show_notice = (
            busy or not connected
            or status in (TutorStatus.ERROR, TutorStatus.OFFLINE)
            or (status == TutorStatus.CONNECTED and "Saldo" in notice_text)
        )
        self.notice.setVisible(show_notice)
        tone = ""
        if status == TutorStatus.ERROR:
            tone = "error"
        elif status == TutorStatus.OFFLINE:
            tone = "warn"
        elif status == TutorStatus.CONNECTED and "Saldo disponible" in notice_text:
            tone = "ok"
        if self.notice.property("tone") != tone:
            self.notice.setProperty("tone", tone)
            refresh_style(self.notice)

        activity = busy or bool(self.tutor.local_activity)
        self.cancel.setVisible(self.tutor.cancellable)
        self.activity_bar.setVisible(activity)
        if activity:
            self._update_activity_text()
            if not self._pulse_timer.isActive():
                self._pulse_step = 0
                self._update_activity_text()
                self._pulse_timer.start()
        else:
            self._pulse_timer.stop()
            self._tool_text = ""

        for button in (self.send, self.save_key, self.key_input):
            button.setEnabled(not busy)
        for button in (self.explain, self.propose, self.new_exercise):
            button.setEnabled(not busy and connected)
        self.balance.setEnabled(self.tutor.has_key and not busy and connected)
        self.remove_key.setEnabled(not busy and (self.tutor.has_key or status == TutorStatus.ERROR))
        self.hint.setEnabled(not busy and connected and self.tutor.exercise is not None and self.tutor.hint_level < 3)
        self.hint.setText(f"Pista {self.tutor.hint_level + 1}/3" if self.tutor.exercise and self.tutor.hint_level < 3 else "Pista")
        self.check.setEnabled(self.tutor.exercise is not None)
        self.copy_code.setVisible(bool(self.history.latest_code or self.history.latest_reply) and not busy)
        self._update_preview_access()

    def _render_interaction(self) -> None:
        self.next_demo.setVisible(self.tutor.demo_pending)
        pending = self.tutor.pending_action
        self.pending.setVisible(pending is not None)
        if pending is not None:
            self.pending_label.setText(pending[0].label)
            self.wants_expand.emit()
        self._render_status()

    def _render_preview(self, preview: ProposalPreview | None) -> None:
        self.preview_rows.clear()
        if preview is not None:
            self._sound("cardPop")
            self.close_settings()
            self.wants_expand.emit()
            action = "Añadir" if preview.mode == "append" else "Sustituir el borrador"
            data_note = f" · {len(preview.data)} B iniciales" if preview.data is not None else ""
            self.proposal_title.setText(f"{action} · {len(preview.tiles)} fichas{data_note}")
            self.preview_rows.set_preview(preview)
        self._update_preview_access()

    def _update_preview_access(self) -> None:
        preview = self.tutor.preview
        self.proposal.setVisible(preview is not None)
        if preview is not None:
            self.preview_rows.setVisible(self._expanded)
            fresh = preview.program_version == self._version
            self.accept.setEnabled(fresh and self._editable and not self.tutor.busy)
            note = preview.explanation_es if fresh else "El borrador cambió. Solicita una nueva propuesta."
            self.preview_note.setText(self.preview_note.fontMetrics().elidedText(note, Qt.TextElideMode.ElideRight,
                                                                                  max(100, self.width() - 34)))
            self.preview_note.setToolTip(f"<p>{escape(note)}</p>")
            self.preview_note.setAccessibleDescription(note)


class BottomDockWidget(QFrame):
    tutor_opened = Signal()

    def __init__(
        self,
        listing: AssemblyView,
        tutor: AssistantController,
        catalogue: tuple[InstructionSpec, ...] = (),
        sound: Callable[[str], None] | None = None,
        *,
        console: ConsolePanel | None = None,
    ):
        super().__init__(objectName="builderDock")
        self.tutor = tutor
        self.listing = listing
        self.console = console
        self._floating_tutor = False
        self._floating_console = False
        self._sound = sound or (lambda _name: None)
        self._asm_expanded = False
        self._tutor_expanded = False
        self._height_anim = QVariantAnimation(self)
        self._height_anim.setDuration(180)
        self._height_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._height_anim.valueChanged.connect(self._apply_stack_height)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        header = QFrame(objectName="builderDockBar")
        row = QHBoxLayout(header)
        row.setContentsMargins(6, 4, 6, 4)
        row.setSpacing(5)
        self.asm_tab = _button("Ensamblador RV32I", "assemblyTab")
        self.tutor_tab = _button("TukiTuki AI", "tutorTab")
        self.tutor_tab.setIcon(QIcon(str(resource_path("public/icons/tukituki.svg"))))
        self.console_tab = _button("Consola", "consoleTab")
        group = QButtonGroup(self)
        tabs = (self.asm_tab, self.tutor_tab, self.console_tab) if console is not None else (self.asm_tab, self.tutor_tab)
        for button in tabs:
            button.setCheckable(True)
            group.addButton(button)
            row.addWidget(button)
        self.asm_tab.setChecked(True)
        self.asm_tab.clicked.connect(lambda: self.show_assembly(play_sound=True))
        self.tutor_tab.clicked.connect(lambda: self.show_tutor(play_sound=True))
        self.console_tab.clicked.connect(self.show_console)
        self.badge = QLabel(objectName="tutorBadge")
        self.badge.setTextFormat(Qt.TextFormat.PlainText)
        row.addWidget(self.badge)
        row.addStretch()
        self.key_button = _button("Clave", "configureDeepSeek", "Configurar DeepSeek para TukiTuki AI")
        self.key_button.setIcon(QIcon(str(resource_path("public/icons/lock.svg"))))
        self.key_button.setIconSize(QSize(13, 13))
        self.key_button.clicked.connect(self._configure)
        row.addWidget(self.key_button)
        self._expand_icon = QIcon(str(resource_path("public/icons/expand.svg")))
        self._restore_icon = QIcon(str(resource_path("public/icons/restore.svg")))
        self.size_button = _button("Ampliar", "expandTutor", "Ampliar o contraer el panel inferior")
        self.size_button.setIcon(self._expand_icon)
        self.size_button.setIconSize(QSize(12, 12))
        self.size_button.clicked.connect(self._toggle_size)
        row.addWidget(self.size_button)
        layout.addWidget(header)
        self.stack = QStackedWidget()
        self.stack.setMinimumHeight(_ASM_NORMAL_H)
        self.listing.setMinimumHeight(_ASM_NORMAL_H)
        self.listing.setMaximumHeight(16777215)
        self.panel = TutorPanel(tutor, catalogue=catalogue, sound=self._sound)
        self.panel.wants_expand.connect(lambda: self.show_tutor(expand=True, animate=False))
        self.stack.addWidget(listing)
        self.stack.addWidget(self.panel)
        if console is not None:
            self.stack.addWidget(console)
        layout.addWidget(self.stack)
        tutor.status_changed.connect(self._status)
        tutor.proposal_ready.connect(self._update_tutor_tab_label)
        self._status()
        self._update_tutor_tab_label(tutor.preview)
        self.show_assembly()

    def _apply_stack_height(self, value: int) -> None:
        self.stack.setFixedHeight(int(value))

    def _animate_height(self, target: int, *, animate: bool = True) -> None:
        current = self.stack.height()
        self._height_anim.stop()
        if not animate or not self.isVisible() or current <= 0 or current == target:
            self.stack.setFixedHeight(target)
            return
        self._height_anim.setStartValue(current)
        self._height_anim.setEndValue(target)
        self._height_anim.start()

    def show_assembly(self, *, expand: bool | None = None, play_sound: bool = False) -> None:
        if play_sound and self.stack.currentWidget() is not self.listing:
            self._sound("uiClick")
        if expand is not None:
            self._asm_expanded = expand
        self.panel.close_settings()
        self.stack.setCurrentWidget(self.listing)
        self.asm_tab.setChecked(True)
        self.key_button.hide()
        self.size_button.setText("Contraer" if self._asm_expanded else "Ampliar")
        self.size_button.setIcon(self._restore_icon if self._asm_expanded else self._expand_icon)
        self._animate_height(_ASM_EXPANDED_H if self._asm_expanded else _ASM_NORMAL_H)

    def show_tutor(self, checked: bool = False, *, expand: bool | None = None,
                   play_sound: bool = False, animate: bool = True) -> None:
        if self._floating_tutor:
            self.panel.set_expanded(True)
            return
        previous = self.stack.currentWidget()
        if play_sound and previous is not self.panel:
            self._sound("uiClick")
        if expand is not None:
            self._tutor_expanded = expand
        self.stack.setCurrentWidget(self.panel)
        self.tutor_tab.setChecked(True)
        self.key_button.show()
        self.size_button.setText("Contraer" if self._tutor_expanded else "Ampliar")
        self.size_button.setIcon(self._restore_icon if self._tutor_expanded else self._expand_icon)
        self._animate_height(_TUTOR_EXPANDED_H if self._tutor_expanded else _TUTOR_NORMAL_H,
                             animate=animate and previous is self.panel)
        self.panel.set_expanded(self._tutor_expanded)
        if previous is not self.panel:
            self.tutor_opened.emit()

    def show_console(self) -> None:
        if self.console is None or self._floating_console:
            return
        self.panel.close_settings()
        self.stack.setCurrentWidget(self.console)
        self.console_tab.setChecked(True)
        self.key_button.hide()
        self.size_button.setText("Contraer")
        self.size_button.setIcon(self._restore_icon)
        self._animate_height(225, animate=False)

    def detach_panel(self, which: str) -> QWidget:
        if which == "tutor":
            widget = self.panel
            self._floating_tutor = True
            self.panel.set_expanded(True)
        else:
            widget = self.console
            self._floating_console = True
        self.stack.removeWidget(widget)
        return widget

    def restore_panel(self, which: str, widget: QWidget) -> None:
        self.stack.addWidget(widget)
        if which == "tutor":
            self._floating_tutor = False
            self.show_tutor(expand=True, animate=False)
        else:
            self._floating_console = False
            if self.stack.currentWidget() is self.listing:
                self.show_console()

    def _toggle_size(self) -> None:
        self._sound("uiClick")
        if self.stack.currentWidget() is self.panel:
            self.show_tutor(expand=not self._tutor_expanded)
        elif self.console is not None and self.stack.currentWidget() is self.console:
            self.show_assembly()
        else:
            self.show_assembly(expand=not self._asm_expanded)

    def _configure(self) -> None:
        self.show_tutor(expand=True, animate=False)
        self.panel.toggle_settings()

    def _update_tutor_tab_label(self, preview: ProposalPreview | None) -> None:
        self.tutor_tab.setText("TukiTuki AI (Propuesta)" if preview is not None else "TukiTuki AI")

    def set_diagnostic(self, diagnostic: Diagnostic | None) -> None:
        self.asm_tab.setText("Ensamblador RV32I !" if diagnostic and diagnostic.code != "E_EMPTY" else "Ensamblador RV32I")
        self.asm_tab.setToolTip(diagnostic.message if diagnostic else "Ver direcciones y palabras de máquina")

    def _status(self) -> None:
        state = self.tutor.status
        active = self.tutor.limits.enabled
        label = state.value if active else "Desactivado"
        self.badge.setText(label)
        self.badge.setToolTip(self.tutor.notice)
        self.badge.setAccessibleName(f"TukiTuki AI. {label}")
        self.badge.setProperty("state", state.name if active else "DISABLED")
        refresh_style(self.badge)
