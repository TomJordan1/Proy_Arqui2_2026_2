"""Tutor permanente en la base del constructor."""
from collections.abc import Callable
import html
import re

from PySide6.QtCore import QEasingCurve, QSize, Qt, QTimer, QUrl, QVariantAnimation, Signal
from PySide6.QtGui import QIcon, QTextCursor
from PySide6.QtWidgets import (
    QApplication, QButtonGroup, QCheckBox, QFrame, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QScrollArea, QStackedWidget, QTextBrowser, QVBoxLayout, QWidget,
)

from app.backend.assistant.controller import AssistantController
from app.backend.assistant.tools import DETAIL, PROPOSE, STEP, VALIDATE
from app.backend.contracts import (
    Diagnostic, Family, InstructionSpec, Mnemonic, ProposalPreview, TutorMessage, TutorStatus,
)
from app.frontend.editor.listing import AssemblyView
from app.frontend.styles.theme import FAMILY_COLORS, refresh_style
from app.paths import resource_path

_COLORS = {
    TutorStatus.UNCONFIGURED: "#CBD5E1", TutorStatus.CONFIGURED: "#93C5FD",
    TutorStatus.CONNECTED: "#86EFAC", TutorStatus.BUSY: "#FDE68A",
    TutorStatus.OFFLINE: "#FED7AA", TutorStatus.ERROR: "#FECDD3",
}
_DEFAULT_PROPOSAL = ("Sustituye el borrador por un programa que cargue 7 en x2 y 5 en x3 "
                     "y sume ambos en x5. Usa una vista previa y espera mi aprobación.")
_TOOL_LABELS = {
    DETAIL: "Leyendo estado del procesador...",
    VALIDATE: "Validando fichas RV32I...",
    PROPOSE: "Generando vista previa...",
    STEP: "Avanzando el simulador...",
}
_ASM_NORMAL_H = 118
_ASM_EXPANDED_H = 260
_TUTOR_NORMAL_H = 220
_TUTOR_EXPANDED_H = 380

_FENCE_RE = re.compile(r"```(?:[a-zA-Z0-9_+-]+)?\n?(.*?)```", re.DOTALL)
_CODE_RE = re.compile(r"`([^`\n]+)`")
_BOLD_RE = re.compile(r"\*\*([^\n*]+)\*\*")
_ITALIC_RE = re.compile(r"(?<!\*)\*([^\n*]+)\*(?!\*)")
_HEADING_RE = re.compile(r"^(#{1,4})\s+(.+)$")
_TABLE_SEP_RE = re.compile(r"^\s*\|?(?:\s*:?-{2,}:?\s*\|)+\s*:?-{2,}:?\s*\|?\s*$")
_ORDERED_RE = re.compile(r"^(\d+\.)\s+(.+)$")


def _button(title: str, name: str, tooltip: str = "") -> QPushButton:
    button = QPushButton(title, objectName=name)
    if tooltip:
        button.setToolTip(tooltip)
    return button


def _inline_md(text: str) -> str:
    tokens: list[str] = []

    def _stash_code(match: re.Match[str]) -> str:
        code = html.escape(match.group(1))
        idx = len(tokens)
        tokens.append(
            f'<code style="background:#1E293B; color:#7DD3FC; padding:1px 4px; '
            f'border-radius:4px; font-family:Consolas; font-size:11px;">{code}</code>'
        )
        return f"\x00INL{idx}\x00"

    safe = _CODE_RE.sub(_stash_code, text)
    safe = html.escape(safe)
    safe = _BOLD_RE.sub(r'<b style="color:#F8FAFC;">\1</b>', safe)
    safe = _ITALIC_RE.sub(r'<i>\1</i>', safe)
    for idx, tok in enumerate(tokens):
        safe = safe.replace(f"\x00INL{idx}\x00", tok)
    return safe


def _split_table_row(line: str) -> list[str]:
    trimmed = line.strip()
    if trimmed.startswith("|"):
        trimmed = trimmed[1:]
    if trimmed.endswith("|"):
        trimmed = trimmed[:-1]
    return [cell.strip() for cell in trimmed.split("|")]


def _render_markdown_html(text: str) -> str:
    """Convierte Markdown (tablas GFM, encabezados, listas, código y énfasis) a HTML seguro para QTextBrowser."""
    blocks: list[str] = []

    def _stash_fence(match: re.Match[str]) -> str:
        code = html.escape(match.group(1).strip("\n"))
        token = f"\x00CODEBLOCK{len(blocks)}\x00"
        blocks.append(
            f'<div style="background:#070D18; border:1px solid #1E293B; border-radius:6px; '
            f'padding:5px 7px; margin:4px 0; font-family:Consolas; font-size:11px; '
            f'color:#7DD3FC; white-space:pre-wrap;">{code}</div>'
        )
        return token

    raw = _FENCE_RE.sub(_stash_fence, text.strip())
    lines = raw.splitlines()
    rendered: list[str] = []
    i = 0
    while i < len(lines):
        line = lines[i]
        stripped = line.strip()

        if re.fullmatch(r"\x00CODEBLOCK\d+\x00", stripped):
            rendered.append(stripped)
            i += 1
            continue

        # GFM table: header row + separator row
        if "|" in stripped and i + 1 < len(lines) and _TABLE_SEP_RE.match(lines[i + 1]):
            headers = _split_table_row(line)
            i += 2
            rows: list[list[str]] = []
            while i < len(lines) and "|" in lines[i] and lines[i].strip():
                rows.append(_split_table_row(lines[i]))
                i += 1
            th_html = "".join(
                f'<th style="background:#1E293B; color:#BAE6FD; font-size:10.5px; '
                f'font-weight:700; padding:4px 7px; border:1px solid #334155; text-align:left;">'
                f'{_inline_md(cell)}</th>'
                for cell in headers
            )
            tr_html = "".join(
                "<tr>" + "".join(
                    f'<td style="background:#0B1220; color:#E2E8F0; font-size:11px; '
                    f'padding:3px 7px; border:1px solid #1E293B;">{_inline_md(cell)}</td>'
                    for cell in row
                ) + "</tr>"
                for row in rows
            )
            rendered.append(
                f'<table cellspacing="0" cellpadding="0" style="border-collapse:collapse; '
                f'margin:5px 0; width:100%; border:1px solid #334155;">'
                f'<tr>{th_html}</tr>{tr_html}</table>'
            )
            continue

        heading = _HEADING_RE.match(stripped)
        if heading:
            level = len(heading.group(1))
            size = "12.5px" if level <= 2 else "11.5px"
            rendered.append(
                f'<div style="font-size:{size}; font-weight:800; color:#BAE6FD; margin:5px 0 2px 0;">'
                f'{_inline_md(heading.group(2))}</div>'
            )
            i += 1
            continue

        if stripped in ("---", "***", "___"):
            rendered.append('<hr style="border:0; border-top:1px solid #334155; margin:5px 0;"/>')
            i += 1
            continue

        if stripped.startswith("> "):
            rendered.append(
                f'<div style="border-left:2px solid #38BDF8; padding-left:7px; color:#94A3B8; margin:2px 0;">'
                f'{_inline_md(stripped[2:])}</div>'
            )
            i += 1
            continue

        if stripped.startswith("- ") or stripped.startswith("* "):
            rendered.append(f'<div style="margin:1px 0 1px 6px;">&bull;&nbsp;{_inline_md(stripped[2:])}</div>')
            i += 1
            continue

        ordered = _ORDERED_RE.match(stripped)
        if ordered:
            rendered.append(
                f'<div style="margin:1px 0 1px 6px;">'
                f'<b style="color:#7DD3FC;">{ordered.group(1)}</b>&nbsp;{_inline_md(ordered.group(2))}</div>'
            )
            i += 1
            continue

        if not stripped:
            rendered.append('<div style="height:4px;"></div>')
        else:
            rendered.append(f'<div>{_inline_md(line)}</div>')
        i += 1

    body = "".join(rendered)
    for index, block in enumerate(blocks):
        body = body.replace(f"\x00CODEBLOCK{index}\x00", block)
    return body


def _message_html(message: TutorMessage, continuation: bool = False) -> str:
    body = _render_markdown_html(message.text)
    if message.source == "Tú":
        return (
            '<table width="100%" cellpadding="0" cellspacing="0" style="margin:3px 0;">'
            '<tr><td width="16%"></td>'
            '<td style="background:#1D4ED8; color:#FFFFFF; padding:6px 9px; border-radius:8px;">'
            '<div style="font-size:10px; font-weight:700; color:#BFDBFE; margin-bottom:2px;">Tú</div>'
            f'<div style="font-size:11.5px; color:#FFFFFF;">{body}</div>'
            '</td></tr></table>'
        )
    if message.source == "Tutor TIKU":
        header = (
            ""
            if continuation
            else '<div style="font-size:10px; font-weight:700; color:#38BDF8; margin-bottom:2px;">Tutor TIKU</div>'
        )
        return (
            '<table width="100%" cellpadding="0" cellspacing="0" style="margin:3px 0;">'
            '<tr><td style="background:#131C2E; border-left:3px solid #38BDF8; '
            'padding:6px 9px; border-radius:6px;">'
            f'{header}'
            f'<div style="font-size:11.5px; color:#E2E8F0;">{body}</div>'
            '</td><td width="8%"></td></tr></table>'
        )
    if message.source == "Referencia local":
        return (
            '<table width="100%" cellpadding="0" cellspacing="0" style="margin:3px 0;">'
            '<tr><td style="background:#0F292E; border-left:3px solid #2DD4BF; '
            'padding:6px 9px; border-radius:6px;">'
            '<div style="font-size:10px; font-weight:700; color:#5EEAD4; margin-bottom:2px;">'
            'Referencia local (Manual RV32I)</div>'
            f'<div style="font-size:11.5px; color:#CCFBF1;">{body}</div>'
            '</td><td width="8%"></td></tr></table>'
        )
    lower = message.text.casefold()
    is_error = any(word in lower for word in (
        "error", "rechaz", "no se pudo", "descart", "cancelada", "no produjo",
        "no dispone", "agot", "super", "termina de ejecutar", "configura tu clave",
    ))
    is_ok = "insertada" in lower or ("objetivos cumplidos" in lower and "por revisar" not in lower)
    if is_error:
        bg, accent, fg = "#2B121D", "#FB7185", "#FECDD3"
    elif is_ok:
        bg, accent, fg = "#0B2920", "#34D399", "#A7F3D0"
    else:
        bg, accent, fg = "#131C2E", "#64748B", "#CBD5E1"
    return (
        '<table width="100%" cellpadding="0" cellspacing="0" style="margin:3px 0;">'
        f'<tr><td style="background:{bg}; border-left:3px solid {accent}; padding:5px 8px; border-radius:6px;">'
        f'<span style="font-size:10px; font-weight:700; color:{accent};">TIKU: </span>'
        f'<span style="font-size:11px; color:{fg};">{body}</span>'
        '</td></tr></table>'
    )


def _welcome_html() -> str:
    chip = (
        'style="background:#1E293B; color:#7DD3FC; text-decoration:none; '
        'padding:2px 6px; font-weight:600; font-size:11px;"'
    )
    return (
        '<table width="100%" cellpadding="0" cellspacing="0" style="margin:4px 0;">'
        '<tr><td style="background:#131C2E; border-left:3px solid #38BDF8; padding:8px 10px;">'
        '<div style="font-size:11.5px; font-weight:700; color:#F8FAFC; margin-bottom:3px;">'
        'Tutor TIKU listo</div>'
        '<div style="font-size:11px; color:#94A3B8; margin-bottom:6px;">'
        'Consulta cualquier instrucción offline o conecta tu clave para analizar pasos y retos.</div>'
        '<div style="font-size:11px; line-height:1.8;">'
        f'<a href="prompt:¿Qué hace lw?" {chip}>[ ¿Qué hace lw? ]</a>&nbsp;&nbsp;'
        f'<a href="prompt:Explica el paso actual. Contrasta el PC y el efecto observado." {chip}>[ Explicar paso ]</a>&nbsp;&nbsp;'
        f'<a href="prompt:exercise" {chip}>[ Proponer ejercicio ]</a>'
        '</div></td></tr></table>'
    )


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
        self._has_messages = False
        self._last_source: str | None = None
        self._reply_anchor = 0
        self._tool_text = ""
        self._pulse_step = 0
        self._pulse_timer = QTimer(self)
        self._pulse_timer.setInterval(300)
        self._pulse_timer.timeout.connect(self._tick_activity)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 6, 8, 7)
        layout.setSpacing(5)

        top = QHBoxLayout()
        top.setSpacing(5)
        self.notice = QLabel(objectName="tutorNoticePill")
        self.notice.setTextFormat(Qt.TextFormat.PlainText)
        self.notice.setWordWrap(True)
        top.addWidget(self.notice, 1)
        self.cancel = _button("Cancelar", "cancelTutor", "Cancelar la solicitud en curso")
        self.cancel.clicked.connect(self._cancel_request)
        top.addWidget(self.cancel)
        layout.addLayout(top)

        self.settings = self._settings()
        self.settings.hide()
        layout.addWidget(self.settings)

        self.exercise_card = self._exercise_card()
        self.exercise_card.hide()
        layout.addWidget(self.exercise_card)

        self.history = QTextBrowser(objectName="tutorHistory")
        self.history.setOpenLinks(False)
        self.history.setAccessibleName("Historial de Tutor TIKU")
        self.history.setMinimumHeight(60)
        self.history.anchorClicked.connect(self._on_anchor_clicked)
        layout.addWidget(self.history, 1)

        self.activity_bar = QFrame(objectName="tutorActivityBar")
        act_row = QHBoxLayout(self.activity_bar)
        act_row.setContentsMargins(8, 3, 8, 3)
        act_row.setSpacing(6)
        self.activity_label = QLabel(objectName="tutorActivityText")
        act_row.addWidget(self.activity_label, 1)
        self.activity_bar.hide()
        layout.addWidget(self.activity_bar)

        self.proposal = self._proposal()
        self.proposal.hide()
        layout.addWidget(self.proposal)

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
        self.reset_chat = _button("Reiniciar charla", "resetTutorChat", "Limpiar la memoria de la conversación actual")
        self.reset_chat.clicked.connect(self._reset_chat)
        for button in (self.explain, self.propose, self.new_exercise, self.reset_chat):
            actions.addWidget(button)
        actions.addStretch()
        layout.addWidget(self.quick)

        form = QHBoxLayout()
        form.setSpacing(5)
        self.prompt = QLineEdit(objectName="tutorPrompt")
        self.prompt.setAccessibleName("Consulta a Tutor TIKU")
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
        tutor.exercise_changed.connect(self._render_exercise)
        tutor.exercise_checked.connect(self._render_goal_results)
        tutor.proposal_ready.connect(self._render_preview)
        tutor.tool_used.connect(self._on_tool_used)

        if tutor.transcript:
            for message in tutor.transcript:
                self._append(message)
        else:
            self.history.setHtml(_welcome_html())
        self._render_exercise()
        self._render_status()

    def _settings(self) -> QFrame:
        section = QFrame(objectName="tutorSettings")
        column = QVBoxLayout(section)
        column.setContentsMargins(7, 5, 7, 5)
        column.setSpacing(4)
        row = QHBoxLayout()
        row.setSpacing(5)
        self.key_input = QLineEdit(objectName="deepseekKey")
        self.key_input.setAccessibleName("Clave de acceso del Tutor TIKU")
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
        self.preview_note.setWordWrap(True)
        self.preview_note.setMaximumHeight(32)
        column.addWidget(self.preview_note)
        buttons = QHBoxLayout()
        buttons.setSpacing(5)
        self.accept = _button("Aceptar e insertar", "acceptTutorProposal")
        self.accept.clicked.connect(self._accept)
        dismiss = _button("Descartar", "discardTutorProposal")
        dismiss.clicked.connect(self._dismiss_preview)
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

    def _reset_chat(self) -> None:
        self._sound("uiClick")
        self.tutor.reset_conversation()

    def _hint(self) -> None:
        self._sound("uiClick")
        self.close_settings()
        self.wants_expand.emit()
        self.tutor.ask_hint()

    def _check_exercise(self) -> None:
        self._sound("uiClick")
        self.tutor.check_exercise()

    def _accept(self) -> None:
        if self.tutor.preview is not None:
            self.accept_requested.emit(self.tutor.preview)

    def _dismiss_preview(self) -> None:
        self._sound("cardPop")
        self.tutor.dismiss_preview()

    def _on_anchor_clicked(self, url: QUrl) -> None:
        target = url.toString()
        if target == "prompt:exercise":
            self._new_exercise()
        elif target.startswith("prompt:"):
            self._ask(target[7:])

    def _append(self, message: TutorMessage) -> None:
        if not self._has_messages:
            self._has_messages = True
            self.history.clear()
        continuation = message.source == "Tutor TIKU" and self._last_source == "Tutor TIKU"
        self._last_source = message.source
        self.history.moveCursor(QTextCursor.MoveOperation.End)
        if message.source == "Tutor TIKU":
            if not continuation:
                self._reply_anchor = self.history.textCursor().position()
            self.history.insertHtml(_message_html(message, continuation=continuation))
            cursor = self.history.textCursor()
            cursor.setPosition(self._reply_anchor)
            self.history.setTextCursor(cursor)
            bar = self.history.verticalScrollBar()
            bar.setValue(bar.value() + self.history.cursorRect(cursor).top() - 6)
        else:
            self.history.insertHtml(_message_html(message, continuation=continuation))
            self.history.moveCursor(QTextCursor.MoveOperation.End)

    def _on_tool_used(self, tool_name: str) -> None:
        self._tool_text = _TOOL_LABELS.get(tool_name, f"Ejecutando {tool_name}...")
        self._update_activity_text()

    def _tick_activity(self) -> None:
        self._pulse_step = (self._pulse_step + 1) % 3
        self._update_activity_text()

    def _update_activity_text(self) -> None:
        dots = "." * (self._pulse_step + 1)
        base = self._tool_text or "Consultando Tutor TIKU"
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
            self.exercise_card.setToolTip(exercise.statement)
            for goal in exercise.goals:
                loc = f"x{goal.location}" if goal.kind == "register" else f"0x{goal.location:04X}"
                chip = QLabel(f"{loc} = {goal.value}", objectName="exerciseGoalChip")
                chip.setProperty("goalState", "")
                self._goal_row.addWidget(chip)
                self._goal_chips.append(chip)
            self._goal_row.addStretch()
        self._render_status()

    def _render_goal_results(self, results: tuple[bool, ...] | None) -> None:
        if not results:
            return
        for chip, ok in zip(self._goal_chips, results, strict=False):
            chip.setProperty("goalState", "ok" if ok else "fail")
            refresh_style(chip)

    def _render_status(self) -> None:
        busy = self.tutor.busy
        status = self.tutor.status
        notice_text = self.tutor.notice
        self.notice.setText(notice_text)
        self.notice.setToolTip(notice_text)
        show_notice = (
            busy
            or status in (TutorStatus.ERROR, TutorStatus.OFFLINE)
            or (status == TutorStatus.CONFIGURED and "Comprueba" in notice_text)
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

        self.cancel.setVisible(busy)
        self.activity_bar.setVisible(busy)
        if busy:
            if not self._pulse_timer.isActive():
                self._pulse_step = 0
                self._update_activity_text()
                self._pulse_timer.start()
        else:
            self._pulse_timer.stop()
            self._tool_text = ""

        for button in (self.send, self.explain, self.propose, self.new_exercise, self.reset_chat, self.save_key, self.key_input):
            button.setEnabled(not busy)
        self.balance.setEnabled(self.tutor.has_key and not busy)
        self.remove_key.setEnabled(not busy and (self.tutor.has_key or status == TutorStatus.ERROR))
        self.hint.setEnabled(not busy and self.tutor.exercise is not None and self.tutor.hint_level < 3)
        self.hint.setText(f"Pista {self.tutor.hint_level + 1}/3" if self.tutor.exercise and self.tutor.hint_level < 3 else "Pista")
        self.check.setEnabled(self.tutor.exercise is not None)
        self._update_preview_access()

    def _render_preview(self, preview: ProposalPreview | None) -> None:
        self.preview_rows.clear()
        if preview is not None:
            self._sound("cardPop")
            self.close_settings()
            self.wants_expand.emit()
            action = "Añadir" if preview.mode == "append" else "Sustituir el borrador"
            self.proposal_title.setText(f"{action}: {len(preview.tiles)} fichas validadas")
            self.preview_rows.set_preview(preview)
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

    def __init__(
        self,
        listing: AssemblyView,
        tutor: AssistantController,
        catalogue: tuple[InstructionSpec, ...] = (),
        sound: Callable[[str], None] | None = None,
    ):
        super().__init__(objectName="builderDock")
        self.tutor = tutor
        self.listing = listing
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
        self.tutor_tab = _button("Tutor TIKU", "tutorTab")
        group = QButtonGroup(self)
        for button in (self.asm_tab, self.tutor_tab):
            button.setCheckable(True)
            group.addButton(button)
            row.addWidget(button)
        self.asm_tab.setChecked(True)
        self.asm_tab.clicked.connect(lambda: self.show_assembly(play_sound=True))
        self.tutor_tab.clicked.connect(lambda: self.show_tutor(play_sound=True))
        self.badge = QLabel(objectName="tutorBadge")
        self.badge.setTextFormat(Qt.TextFormat.PlainText)
        row.addWidget(self.badge)
        row.addStretch()
        self.key_button = _button("Clave", "configureDeepSeek", "Configurar la clave de acceso del Tutor TIKU")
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
        self.panel.wants_expand.connect(lambda: self.show_tutor(expand=True))
        self.stack.addWidget(listing)
        self.stack.addWidget(self.panel)
        layout.addWidget(self.stack)
        tutor.status_changed.connect(self._status)
        tutor.proposal_ready.connect(self._update_tutor_tab_label)
        self._status()
        self._update_tutor_tab_label(tutor.preview)
        self.show_assembly()

    def _apply_stack_height(self, value: int) -> None:
        self.stack.setFixedHeight(int(value))

    def _animate_height(self, target: int) -> None:
        current = self.stack.height()
        self._height_anim.stop()
        if not self.isVisible() or QApplication.platformName() == "offscreen" or current <= 0 or current == target:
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

    def show_tutor(self, checked: bool = False, *, expand: bool | None = None, play_sound: bool = False) -> None:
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
        self._animate_height(_TUTOR_EXPANDED_H if self._tutor_expanded else _TUTOR_NORMAL_H)
        self.panel.set_expanded(self._tutor_expanded)
        if previous is not self.panel:
            self.tutor_opened.emit()

    def _toggle_size(self) -> None:
        self._sound("uiClick")
        if self.stack.currentWidget() is self.panel:
            self.show_tutor(expand=not self._tutor_expanded)
        else:
            self.show_assembly(expand=not self._asm_expanded)

    def _configure(self) -> None:
        self.show_tutor(expand=True)
        self.panel.toggle_settings()

    def _update_tutor_tab_label(self, preview: ProposalPreview | None) -> None:
        self.tutor_tab.setText("Tutor TIKU (Propuesta)" if preview is not None else "Tutor TIKU")

    def set_diagnostic(self, diagnostic: Diagnostic | None) -> None:
        self.asm_tab.setText("Ensamblador RV32I !" if diagnostic and diagnostic.code != "E_EMPTY" else "Ensamblador RV32I")
        self.asm_tab.setToolTip(diagnostic.message if diagnostic else "Ver direcciones y palabras de máquina")

    def _status(self) -> None:
        state = self.tutor.status
        self.badge.setText(state.value)
        self.badge.setToolTip(self.tutor.notice)
        self.badge.setAccessibleName(f"Tutor TIKU. {state.value}")
        self.badge.setStyleSheet(f"color: {_COLORS[state]}; font-size: 10px; font-weight: 700;")
