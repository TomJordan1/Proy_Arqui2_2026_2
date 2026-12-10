"""Ventana principal y flujo de interacción del simulador."""
from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import QEasingCurve, QEvent, QPoint, QPropertyAnimation, QRect, QSize, Qt, QTimer, QVariantAnimation
from PySide6.QtGui import QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication, QComboBox, QFileDialog, QFrame, QHBoxLayout, QInputDialog, QLabel, QMainWindow, QMenu, QMessageBox,
    QPushButton, QSizePolicy, QVBoxLayout, QWidget,
)

from app.backend.assistant.controller import AssistantController
from app.backend.assistant.tools import DETAIL
from app.backend.contracts import (
    MAX_INSTRUCTIONS, Mnemonic, ProgramDraft, ProposalPreview, SavedProgram, SessionState, TileNode,
)
from app.backend.session.session_manager import SessionManager
from app.frontend.audio.engine import ProceduralAudioEngine
from app.frontend.datapath.view import DatapathView
from app.frontend.editor.console import ConsolePanel
from app.frontend.editor.interaction import (
    HoldButton, ParticleOverlay, TileDragController, WorkspaceCleanController, animate_tile_land,
)
from app.frontend.editor.listing import AssemblyView
from app.frontend.editor.tiles import TileTrack, Toolbox
from app.frontend.editor.tutor_panel import BottomDockWidget
from app.frontend.inspector.state_panel import StatePanel
from app.frontend.overlays.cards import BlockInspectorPopover, FloatingStepGuideCard, Toast
from app.frontend.overlays.floating import FloatingPanel
from app.frontend.styles.theme import refresh_style, style_combo_popup
from app.paths import resource_path

_PHASE_LABELS = ("1. Búsqueda", "2. Decodif.", "3. Ejecución", "4. Escritura")
_PACKET_MS = {"Lento": 365, "Normal": 250, "Rápido": 120}


def _button(text: str, name: str, tip: str = "") -> QPushButton:
    button = QPushButton(text, objectName=name)
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    if tip:
        button.setToolTip(tip)
        button.setAccessibleName(tip)
    return button


class HoverCleanPill(QFrame):
    """Píldora horizontal en la cabecera que revela Borrador y Limpiar todo al hacer hover o fijar."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent, objectName="cleanGroup")
        self._pinned = False
        self._eraser = False
        self._holding = False
        self._outside_filter_installed = False
        row = _line(self, (2, 2, 2, 2), 3)
        self.toggle = _button("Limpiar", "showClean", "Mostrar Borrador y Limpiar todo")
        self.toggle.setCheckable(True)
        row.addWidget(self.toggle)

        self.options = QWidget(objectName="cleanOptions")
        opt_row = _line(self.options, (0, 0, 0, 0), 3)
        self.eraser = _button("Borrador", "eraser")
        self.eraser.setCheckable(True)
        self.clear_all = HoldButton()
        self.clear_all.setCursor(Qt.CursorShape.PointingHandCursor)
        opt_row.addWidget(self.eraser)
        opt_row.addWidget(self.clear_all)
        self.options.setMaximumWidth(0)
        row.addWidget(self.options)

        self._anim = QPropertyAnimation(self.options, b"maximumWidth", self)
        self._anim.setDuration(180)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._leave_timer = QTimer(self, interval=175, singleShot=True)
        self._leave_timer.timeout.connect(self._on_leave_timeout)
        self.toggle.toggled.connect(self._on_toggled)

    def _target_width(self) -> int:
        return min(240, self.options.layout().sizeHint().width() + 2)

    def _install_outside_filter(self, active: bool) -> None:
        app = QApplication.instance()
        if app is None or active == self._outside_filter_installed:
            return
        if active:
            app.installEventFilter(self)
        else:
            app.removeEventFilter(self)
        self._outside_filter_installed = active

    def _set_expanded(self, expanded: bool, animate: bool = True) -> None:
        target = self._target_width() if expanded else 0
        self._anim.stop()
        if animate and self.isVisible():
            if self.options.maximumWidth() != target:
                self._anim.setStartValue(self.options.maximumWidth())
                self._anim.setEndValue(target)
                self._anim.start()
        else:
            self.options.setMaximumWidth(target)
            self.options.updateGeometry()
            self.updateGeometry()
            if self.parentWidget() is not None and self.parentWidget().layout() is not None:
                self.parentWidget().layout().activate()
            self.layout().activate()
            self.options.layout().activate()
        if self.property("expanded") != expanded:
            self.setProperty("expanded", expanded)
            refresh_style(self)
        self._install_outside_filter(expanded)

    def _collapse(self, animate: bool = True) -> None:
        self._leave_timer.stop()
        self._pinned = False
        if self.toggle.isChecked():
            self.toggle.blockSignals(True)
            self.toggle.setChecked(False)
            self.toggle.blockSignals(False)
        self._set_expanded(False, animate=animate)

    def _on_toggled(self, checked: bool) -> None:
        self._pinned = checked
        if checked:
            self._leave_timer.stop()
            self._set_expanded(True, animate=False)
        else:
            self.sync_state(self._eraser, self._holding)

    def sync_state(self, eraser: bool, holding: bool) -> None:
        was_active = self._eraser or self._holding
        self._eraser = eraser
        self._holding = holding
        if self.property("eraser") != eraser:
            self.setProperty("eraser", eraser)
            refresh_style(self)
        if was_active and not eraser and not holding and not self.underMouse():
            self._collapse(animate=True)
            return
        keep_open = self._pinned or eraser or holding or self.underMouse()
        if keep_open and not self._pinned and self.options.maximumWidth() == 0:
            self._set_expanded(True, animate=True)
        elif keep_open:
            self._set_expanded(True, animate=False)
        else:
            self._set_expanded(False, animate=True)

    def _on_leave_timeout(self) -> None:
        if not self.underMouse() and not (self._eraser or self._holding):
            self._collapse(animate=True)

    def eventFilter(self, watched, event) -> bool:
        if (
            self._outside_filter_installed
            and event.type() == QEvent.Type.MouseButtonPress
            and not (self._holding or self._eraser)
        ):
            pos = event.globalPosition().toPoint()
            global_rect = QRect(self.mapToGlobal(QPoint(0, 0)), self.size())
            if not global_rect.contains(pos):
                self._collapse(animate=True)
        return False

    def enterEvent(self, event) -> None:
        super().enterEvent(event)
        self._leave_timer.stop()
        if self.isEnabled():
            self._set_expanded(True, animate=True)

    def leaveEvent(self, event) -> None:
        super().leaveEvent(event)
        if not (self._eraser or self._holding):
            self._leave_timer.start()

    def hideEvent(self, event) -> None:
        super().hideEvent(event)
        self._leave_timer.stop()
        self._install_outside_filter(False)


def _line(host: QWidget, margins: tuple[int, int, int, int], spacing: int = 5) -> QHBoxLayout:
    row = QHBoxLayout(host)
    row.setContentsMargins(*margins)
    row.setSpacing(spacing)
    return row


class MainWindow(QMainWindow):
    def __init__(self, session: SessionManager, audio: ProceduralAudioEngine, tutor: AssistantController) -> None:
        super().__init__()
        self.session, self.audio = session, audio
        self.tutor = tutor
        self.tutor.setParent(self)
        self._catalogue = session.catalog()
        self._saved = {}
        self._examples = {p.program_id: p for p in session.examples()}
        self.program_id: str | None = None
        self._baseline = session.draft
        self._expanded_diagram = False
        self._was_maximized = False
        self._step_mode = False
        self._follow_guide = False
        self._guide_rendered = None
        self._last_state = None
        self._last_visual = None
        self._last_error = None
        self._last_popover_sig = None
        self._last_count: int | None = None
        self._last_diag = object()
        self._last_explanation = ""
        self._last_pc_text = ""
        self._last_history_text = ""
        self._last_phase = -2
        self._last_controls = None
        self._replay_index = 0
        self.replay_timer = QTimer(self)
        self.replay_timer.timeout.connect(self._replay_next)
        self._render_timer = QTimer(self, interval=35, singleShot=True)
        self._render_timer.timeout.connect(self._render)
        self._fit_timer = QTimer(self, interval=60, singleShot=True)
        self._fit_timer.timeout.connect(self._fit_height)
        self.setWindowTitle("TIKU: Simulador RV32I")
        self.setMinimumSize(1280, 720)
        self.resize(1440, 810)
        self.logo = QIcon(str(resource_path("public/tiku_logo.svg")))
        self.setWindowIcon(QIcon(str(resource_path("public/icons/tiku.ico"))))
        self.root = QWidget(objectName="root")
        self.setCentralWidget(self.root)
        self.root.installEventFilter(self)
        shell = QVBoxLayout(self.root)
        shell.setContentsMargins(0, 0, 0, 0)
        shell.setSpacing(0)
        self.toolbar = self._create_toolbar()
        shell.addWidget(self.toolbar)
        self.workspace = QWidget()
        areas = _line(self.workspace, (10, 10, 10, 10), 10)
        self.library = Toolbox(self._catalogue, self.audio.play)
        self.library.inserted.connect(self._add_tile)
        areas.addWidget(self.library, 2)
        self.builder = self._create_builder()
        areas.addWidget(self.builder, 4)
        areas.addWidget(self._create_processor(), 6)
        shell.addWidget(self.workspace, 1)
        self.dock = self._create_dock()
        shell.addWidget(self.dock)
        self._floating: dict[str, FloatingPanel] = {}

        self.guide = FloatingStepGuideCard(self.root)
        self.guide.step_requested.connect(self._step)
        self.guide.back_requested.connect(self._guide_back)
        self.guide.phase_requested.connect(self._manual_phase)
        self.guide.dismissed.connect(self._dismiss_guide)
        self.builder_dock.tutor_opened.connect(self._hide_guide)
        self.tutor.response_ready.connect(lambda message: self.audio.play("tutor"))
        self.popover = BlockInspectorPopover(self.root)
        self.toast = Toast(self.root)
        self.toast.undo_requested.connect(self._undo)
        self.particles = ParticleOverlay(self.root)
        self.datapath.inspect_requested.connect(self._inspect)
        self.datapath.panned.connect(self._place_inspector)
        self.cleaner = WorkspaceCleanController(self.root, self.track, self.clear_all, self.eraser,
                                               self._erase_tile, self._clear_tiles, self.audio.play,
                                               self.audio.stop, self._refresh_controls, self.particles)
        self.dragger = TileDragController(self.root, self.library, self.track, self._drop_tile,
                                         self._return_tile, self.audio.play, self._drag_enabled, self.particles)
        self.audio.triggered.connect(self._pulse_mute)
        self._esc_shortcut = QShortcut(QKeySequence(Qt.Key.Key_Escape), self)
        self._esc_shortcut.activated.connect(self._escape)
        self._undo_shortcut = QShortcut(QKeySequence.StandardKey.Undo, self)
        self._undo_shortcut.activated.connect(self._undo)
        self.session.changed.connect(self._schedule_render)
        self._refresh_programs()
        self._load_record(next(iter(self._examples.values())), prepare=True)

    def _create_toolbar(self) -> QFrame:
        bar = QFrame(objectName="toolbar")
        bar.setFixedHeight(48)
        row = _line(bar, (12, 4, 12, 4), 6)
        icon = QLabel()
        icon.setPixmap(self.logo.pixmap(QSize(28, 28)))
        row.addWidget(icon)
        brand_host = QWidget()
        brand_host.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        brand = QVBoxLayout(brand_host)
        brand.setContentsMargins(0, 0, 0, 0)
        brand.setSpacing(0)
        upper = QHBoxLayout()
        upper.setSpacing(5)
        upper.addWidget(QLabel("TIKU", objectName="brandName"))
        upper.addWidget(QLabel("RV32I", objectName="archBadge"), alignment=Qt.AlignmentFlag.AlignVCenter)
        upper.addStretch()
        brand.addLayout(upper)
        brand.addWidget(QLabel("Tiny Instructions, Knowledge Unlocked", objectName="brandSubtitle"))
        row.addWidget(brand_host)
        row.addSpacing(4)
        divider = QLabel(objectName="headerDivider")
        divider.setFixedSize(1, 22)
        row.addWidget(divider)
        row.addSpacing(4)
        self.programs = QComboBox(objectName="programSelector")
        style_combo_popup(self.programs)
        self.programs.setAccessibleName("Programa activo")
        self.programs.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.programs.setMinimumContentsLength(23)
        self.programs.setMinimumWidth(182)
        self.programs.setMaximumWidth(275)
        self.programs.activated.connect(self._choose_program)
        row.addWidget(self.programs)
        self.new = _button("Nuevo", "newProgram")
        self.save = _button("Guardar", "saveProgram")
        self.import_s = _button("Importar .s", "importProgram", "Importar archivo .s de hasta 64 KiB")
        self.delete = _button("Eliminar", "deleteProgram")
        for button, slot in ((self.new, self._new_program), (self.save, self._save_program),
                             (self.import_s, self._import_file), (self.delete, self._delete_program)):
            button.clicked.connect(slot)
            row.addWidget(button)
        self.program_actions = _button("Más", "programActions", "Más acciones del programa")
        actions = QMenu(self.program_actions)
        self.duplicate_program = actions.addAction("Duplicar como personal", self._duplicate_program)
        self.rename_program = actions.addAction("Renombrar", self._rename_program)
        self.program_actions.setMenu(actions)
        row.addWidget(self.program_actions)
        row.addStretch()
        self.speed = QComboBox(objectName="speed")
        style_combo_popup(self.speed)
        self.speed.setAccessibleName("Velocidad")
        self.speed.addItems(("Lento", "Normal", "Rápido"))
        self.speed.setCurrentText("Normal")
        self.speed.currentTextChanged.connect(self.session.set_speed)
        row.addWidget(self.speed)
        self._speed_home = row, row.indexOf(self.speed)
        self.status = QLabel(objectName="sessionState")
        row.addWidget(self.status)
        self._vol_on = QIcon(str(resource_path("public/icons/volume-on.svg")))
        self._vol_off = QIcon(str(resource_path("public/icons/volume-off.svg")))
        self.mute = _button("", "mute", "Activar o silenciar sonidos táctiles")
        self.mute.setAccessibleName("Sonido")
        self.mute.setCheckable(True)
        self.mute.setFixedSize(32, 28)
        self.mute.setIconSize(QSize(16, 16))
        self.mute.setChecked(not self.audio.muted)
        self.mute.setIcon(self._vol_on if not self.audio.muted else self._vol_off)
        self.mute.toggled.connect(self._mute)
        self._mute_pulse_timer = QTimer(self, singleShot=True)
        self._mute_pulse_timer.timeout.connect(self._end_mute_pulse)
        row.addWidget(self.mute)
        return bar

    def _create_builder(self) -> QFrame:
        panel = QFrame(objectName="panel")
        panel.setMinimumWidth(354)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(1, 1, 1, 1)
        layout.setSpacing(0)
        bar = QFrame(objectName="surfaceBar")
        bar.setProperty("top", True)
        row = _line(bar, (9, 5, 7, 5), 4)
        row.addWidget(QLabel("TU PROGRAMA", objectName="panelTitle"))
        self.count = QLabel("0 / 256", objectName="count")
        row.addWidget(self.count)
        row.addStretch()
        self.undo = _button("↶", "undo", "Deshacer (Ctrl+Z)")
        self.undo.clicked.connect(self._undo)
        self.prepare = _button(
            "Preparar",
            "prepare",
            "Ensambla el programa y carga el estado inicial de registros, PC y datos.",
        )
        self.prepare.clicked.connect(self._prepare)
        self.clean_group = HoverCleanPill()
        self.show_clean = self.clean_group.toggle
        self.eraser = self.clean_group.eraser
        self.clear_all = self.clean_group.clear_all
        self.show_clean.toggled.connect(self._toggle_clean)
        row.addWidget(self.undo)
        row.addWidget(self.prepare)
        row.addWidget(self.clean_group)
        layout.addWidget(bar)
        self.diagnostic_bar = QFrame(objectName="builderDiagnostic")
        diagnostic = _line(self.diagnostic_bar, (7, 2, 7, 2), 5)
        self.diagnostic_label = QLabel()
        self.diagnostic_label.setTextFormat(Qt.TextFormat.PlainText)
        diagnostic.addWidget(self.diagnostic_label, 1)
        ask_diagnostic = _button("Pedir pista", "askDiagnostic", "Consultar el error con el tutor")
        ask_diagnostic.clicked.connect(self._ask_diagnostic)
        diagnostic.addWidget(ask_diagnostic)
        self.diagnostic_bar.hide()
        layout.addWidget(self.diagnostic_bar)
        self.track = TileTrack(self._catalogue, self.session.parse_immediate)
        self.track.edited.connect(self._edit_tile)
        self.track.reorder.connect(self._reorder_tile)
        self.track.remove.connect(lambda index: self.cleaner.animate_remove(index, True))
        self.track.row_hovered.connect(lambda: self.audio.play("hover"))
        layout.addWidget(self.track, 1)
        self.listing = AssemblyView()
        self.listing.clicked.connect(lambda index: self.track.follow(index.row()))
        self.console = ConsolePanel(self.session)
        self.builder_dock = BottomDockWidget(self.listing, self.tutor, self._catalogue, self.audio.play,
                                             console=self.console)
        self.builder_dock.panel.accept_requested.connect(self._accept_proposal)
        layout.addWidget(self.builder_dock)
        return panel

    def _create_processor(self) -> QFrame:
        panel = QFrame(objectName="panel")
        panel.setMinimumWidth(463)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(1, 1, 1, 1)
        layout.setSpacing(0)
        bar = QFrame(objectName="processorBar")
        bars = QVBoxLayout(bar)
        bars.setContentsMargins(8, 5, 8, 5)
        bars.setSpacing(4)
        stages = QHBoxLayout()
        stages.setSpacing(5)
        proc_dot = QLabel(objectName="procDot")
        proc_dot.setFixedSize(9, 9)
        stages.addWidget(proc_dot)
        stages.addWidget(QLabel("PROCESADOR RV32I", objectName="lightTitle"))
        stages.addSpacing(4)
        self.phase_buttons = []
        for index, name in enumerate(_PHASE_LABELS):
            button = _button(name, f"phase{index}", f"Inspeccionar fase {name[3:]}")
            button.setStyleSheet("font-size: 11px; padding: 3px 7px;")
            button.setCheckable(True)
            button.clicked.connect(lambda checked=False, index=index: self._manual_phase(index))
            stages.addWidget(button)
            self.phase_buttons.append(button)
        stages.addStretch()
        bars.addLayout(stages)
        controls = QHBoxLayout()
        controls.setSpacing(6)
        self.guide_switch = _button("●  Guía", "guideSwitch", "Mostrar u ocultar la guía local")
        self.guide_switch.setCheckable(True)
        self.guide_switch.setChecked(True)
        self.guide_switch.toggled.connect(self._guide_toggled)
        controls.addWidget(self.guide_switch)
        self.zoom_out = _button("−", "zoomOut", "Alejar diagrama")
        self.zoom_reset = _button("100%", "zoomReset", "Restablecer zoom al 100 %")
        self.zoom_in = _button("+", "zoomIn", "Acercar diagrama")
        zoom_group = QHBoxLayout()
        zoom_group.setContentsMargins(0, 0, 0, 0)
        zoom_group.setSpacing(0)
        for button in (self.zoom_out, self.zoom_reset, self.zoom_in):
            zoom_group.addWidget(button)
        controls.addLayout(zoom_group)
        self._expand_icon = QIcon(str(resource_path("public/icons/expand.svg")))
        self._restore_icon = QIcon(str(resource_path("public/icons/restore.svg")))
        self.fullscreen = _button("", "fullscreen", "Ver procesador a pantalla completa (Esc para salir)")
        self.fullscreen.setIcon(self._expand_icon)
        self.fullscreen.setIconSize(QSize(13, 13))
        self.replay = _button("Reproducir fases", "replay")
        self.replay.setIcon(QIcon(str(resource_path("public/icons/replay.svg"))))
        self.replay.setIconSize(QSize(13, 13))
        self.center_view = _button("Centrar", "centerView", "Centrar el diagrama")
        self.center_view.hide()
        for button in (self.fullscreen, self.replay, self.center_view):
            controls.addWidget(button)
        controls.addStretch()
        bars.addLayout(controls)
        layout.addWidget(bar)
        self.datapath = DatapathView(self.audio.play)
        self.datapath.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.datapath.zoom_changed.connect(self._show_zoom)
        self.zoom_out.clicked.connect(lambda: self.datapath.set_zoom(self.datapath.zoom - 20))
        self.zoom_in.clicked.connect(lambda: self.datapath.set_zoom(self.datapath.zoom + 20))
        self.zoom_reset.clicked.connect(lambda: self.datapath.set_zoom(100))
        self.center_view.clicked.connect(self.datapath.center_diagram)
        self.fullscreen.clicked.connect(self._toggle_fullscreen)
        self.replay.clicked.connect(self._replay)
        layout.addWidget(self.datapath)
        self.state_panel = StatePanel()
        self.state_panel.expand_changed.connect(self._expand_state)
        self._state_home = layout
        layout.addWidget(self.state_panel, 1)
        return panel

    def _create_dock(self) -> QFrame:
        dock = QFrame(objectName="dock")
        dock.setFixedHeight(56)
        row = _line(dock, (12, 7, 12, 7), 8)
        self.reset = _button("Reiniciar", "reset")
        self.reset.setIcon(QIcon(str(resource_path("public/icons/replay.svg"))))
        self.reset.setIconSize(QSize(13, 13))
        self.reset.clicked.connect(self._reset)
        self.run = _button("▶ Ejecutar", "run")
        self.run.clicked.connect(self._run_toggle)
        self.step = _button("Paso ›", "step", "Avanzar una fase")
        self.step.clicked.connect(self._step)
        self.stop_button = _button("Detener", "stop", "Detener la ejecución en el PC actual")
        self.stop_button.clicked.connect(self._stop_execution)
        self.console_button = _button("Consola", "openConsole", "Mostrar la consola RISC-V")
        self.console_button.clicked.connect(lambda: self.open_panel("console"))
        self.agent_button = _button("TukiTuki AI", "openTukituki", "Abrir TukiTuki AI")
        self.agent_button.setIcon(QIcon(str(resource_path("public/icons/tukituki.svg"))))
        self.agent_button.clicked.connect(lambda: self.open_panel("tutor"))
        self.agent_button.hide()
        for button in (self.reset, self.run, self.step, self.stop_button, self.console_button, self.agent_button):
            row.addWidget(button)
        self._controls_row = row

        pc_pill = QFrame(objectName="pcPill")
        pc_row = _line(pc_pill, (10, 4, 10, 4), 6)
        pc_tag = QLabel("PC", objectName="lightQuiet")
        pc_tag.setStyleSheet("font-family: 'Consolas'; font-size: 11px; font-weight: bold; color: #94A3B8;")
        self.pc_value = QLabel("0x0000 → 0x0000", objectName="pcValue")
        self.pc_value.setAccessibleName("Contador de programa")
        pc_row.addWidget(pc_tag)
        pc_row.addWidget(self.pc_value)
        row.addWidget(pc_pill)

        feedback_pill = QFrame(objectName="feedbackPill")
        fb_row = _line(feedback_pill, (10, 4, 8, 4), 7)
        fb_dot = QLabel("●", objectName="feedbackDot")
        self.explanation = QLabel(objectName="lightQuiet")
        self.explanation.setWordWrap(False)
        self.explanation.setMinimumWidth(160)
        self.history_back = _button("‹", "historyBack", "Inspeccionar el paso anterior del historial")
        self.history_back.clicked.connect(lambda: self._history(-1))
        self.history_label = QLabel("Paso 0 / 0", objectName="historyCounter")
        self.history_next = _button("›", "historyNext", "Inspeccionar el paso siguiente del historial")
        self.history_next.clicked.connect(lambda: self._history(1))
        fb_row.addWidget(fb_dot)
        fb_row.addWidget(self.explanation, 1)
        fb_row.addWidget(self.history_back)
        fb_row.addWidget(self.history_label)
        fb_row.addWidget(self.history_next)
        row.addWidget(feedback_pill, 1)
        return dock

    def _refresh_programs(self) -> None:
        try:
            self._saved = {record.program_id: record for record in self.session.list_programs()}
        except (OSError, ValueError) as error:
            self._saved = {}
            self.toast.post(str(error))
        self._show_programs()

    def _show_programs(self) -> None:
        personal = sorted(self._saved.values(), key=lambda record: (record.draft.title.casefold(), record.program_id))
        self.programs.blockSignals(True)
        self.programs.clear()
        self.programs.addItem("Sin guardar", "")
        for heading, records in (("Ejemplos integrados", self._examples.values()), ("Mis programas", personal)):
            self.programs.addItem(heading, None)
            self.programs.model().item(self.programs.count() - 1).setEnabled(False)
            for index, record in enumerate(records, 1):
                prefix = f"Ej. {index} · " if record.program_id in self._examples else ""
                self.programs.addItem(prefix + record.draft.title, record.program_id)
        self._sync_selector()
        self.programs.blockSignals(False)

    def _sync_selector(self) -> None:
        self.programs.setCurrentIndex(max(0, self.programs.findData(self.program_id or "")))

    def _load_record(self, record: SavedProgram, prepare: bool = False) -> None:
        self._stop_auxiliary()
        self.program_id = record.program_id or None
        self._baseline = record.draft
        self.session.load_draft(record.draft)
        if prepare:
            self.session.prepare()
        self._sync_selector()

    def _may_leave(self) -> bool:
        self.track.flush_edits()
        if self._baseline == self.session.draft:
            return True
        options = QMessageBox.StandardButton
        answer = self._confirm_program("Cambios del programa", "¿Guardar los cambios del programa actual?",
                                       {options.Save: "Guardar", options.Discard: "Descartar",
                                        options.Cancel: "Cancelar"}, options.Cancel)
        return answer == options.Discard or (answer == options.Save and self._save_program())

    def _confirm_program(self, title, message, labels, default):
        dialog = QMessageBox(QMessageBox.Icon.Question, title, message, parent=self)
        dialog.setTextFormat(Qt.TextFormat.PlainText)
        for button, label in labels.items():
            dialog.addButton(button).setText(label)
        dialog.setDefaultButton(default)
        dialog.setEscapeButton(default)
        return dialog.exec()

    def _choose_program(self, index: int) -> None:
        key = self.programs.itemData(index)
        if (key or None) == self.program_id:
            return
        if not self._may_leave():
            self._sync_selector()
            return
        record = self._examples.get(key) or self._saved.get(key) or SavedProgram("", ProgramDraft())
        self._load_record(record, prepare=key in self._examples)

    def _new_program(self) -> None:
        if self._may_leave():
            self._load_record(SavedProgram("", ProgramDraft()))

    def _save_program(self) -> bool:
        self.track.flush_edits()
        is_saved = self.program_id in self._saved
        start = self.session.draft.title
        if self.program_id in self._examples:
            start += " (copia)"
        title, ok = QInputDialog.getText(self, "Guardar programa", "Nombre en Mis programas", text=start)
        if not ok:
            return False
        try:
            record = self.session.save_program(title, self.program_id if is_saved else None)
        except (OSError, ValueError) as error:
            self.toast.post(str(error))
            return False
        self.program_id = record.program_id
        self._baseline = record.draft
        self._saved[record.program_id] = record
        self._show_programs()
        self._render()
        self.audio.play("save")
        self.toast.post("Guardado en Mis programas.")
        return True

    def _import_file(self) -> None:
        if self._may_leave():
            path, _ = QFileDialog.getOpenFileName(self, "Importar ensamblador RV32I", "",
                                                 "Ensamblador RISC-V (*.s)", "",
                                                 QFileDialog.Option.DontUseNativeDialog)
            if path:
                self.import_path(Path(path))

    def import_path(self, path: Path) -> bool:
        result = self.session.import_program(path)
        if result.draft is None:
            first = result.diagnostics[0]
            context = f"Línea {first.line}. " if first.line is not None else ""
            self.toast.post(context + first.message)
            self.audio.play("err")
            return False
        self._load_record(SavedProgram("", result.draft))
        self._baseline = ProgramDraft()
        self.toast.post("Archivo importado como fichas.")
        return True

    def _duplicate_program(self) -> None:
        self.track.flush_edits()
        title, ok = QInputDialog.getText(self, "Duplicar programa", "Nombre de la copia en Mis programas",
                                         text=f"{self.session.draft.title} (copia)")
        if not ok:
            return
        try:
            record = self.session.duplicate_program(title)
        except (OSError, ValueError) as error:
            self.toast.post(str(error))
            return
        self._saved[record.program_id] = record
        self._show_programs()
        self._load_record(record)
        self.toast.post("Copia guardada en Mis programas.")

    def _rename_program(self) -> None:
        self.track.flush_edits()
        current = self._saved.get(self.program_id)
        if current is None:
            return
        title, ok = QInputDialog.getText(self, "Renombrar programa", "Nuevo nombre en Mis programas",
                                         text=current.draft.title)
        if not ok:
            return
        try:
            record = self.session.rename_current_program(current.program_id, title)
        except (OSError, ValueError) as error:
            self.toast.post(str(error))
            return
        self._baseline = record.draft
        self._saved[record.program_id] = record
        self._show_programs()
        self.toast.post("Programa renombrado.")

    def _delete_program(self) -> None:
        self.track.flush_edits()
        current = self._saved.get(self.program_id)
        if current is None:
            return
        message = f"¿Eliminar «{current.draft.title}» de Mis programas?"
        if self._baseline != self.session.draft:
            message += "\nTambién se perderán los cambios sin guardar de este programa."
        options = QMessageBox.StandardButton
        if self._confirm_program("Eliminar programa", message, {options.Yes: "Eliminar", options.No: "Cancelar"},
                                 options.No) != options.Yes:
            return
        try:
            self.session.delete_program(current.program_id)
        except (OSError, ValueError) as error:
            self.toast.post(str(error))
            return
        del self._saved[current.program_id]
        self._load_record(SavedProgram("", ProgramDraft()))
        self._show_programs()
        self.toast.post("Programa eliminado.")

    def _set_tiles(self, tiles: tuple[TileNode, ...], undo: bool = False) -> None:
        if tiles == self.session.draft.tiles:
            return
        self._hide_guide()
        self.replay_timer.stop()
        self.session.set_draft(replace(self.session.draft, tiles=tiles), record_undo=undo)

    def _drag_enabled(self) -> bool:
        return self.session.state not in (SessionState.RUNNING, SessionState.WAITING) and not self.cleaner.busy and not self.cleaner.eraser

    def _drop_tile(self, mnemonic: Mnemonic, origin: int | None, slot: int) -> int | None:
        self.track.flush_edits()
        tiles = list(self.session.draft.tiles)
        if origin is None:
            if len(tiles) >= MAX_INSTRUCTIONS:
                self.toast.post("El programa ya tiene 256 instrucciones.")
                return None
            label = next((t.labels[0] for t in tiles if t.labels), "")
            tile = self.session.new_tile(mnemonic, label if mnemonic in (Mnemonic.BEQ, Mnemonic.BNE, Mnemonic.JAL) else "")
        else:
            tile = tiles.pop(origin)
            slot -= int(slot > origin)
        slot = min(len(tiles), max(0, slot))
        tiles.insert(slot, tile)
        self._set_tiles(tuple(tiles))
        self.track.follow(slot)
        return slot

    def _add_tile(self, mnemonic: Mnemonic) -> None:
        self.audio.unlock()
        self.cleaner.set_eraser_mode(False)
        if self._drag_enabled():
            slot = self._drop_tile(mnemonic, None, len(self.track.rows))
            if slot is not None:
                self.audio.play("snap")
                animate_tile_land(self.root, self.track, slot, self.particles)

    def _edit_tile(self, index: int, tile: TileNode) -> None:
        tiles = list(self.session.draft.tiles)
        tiles[index] = tile
        self.audio.play("param")
        self._set_tiles(tuple(tiles))

    def _reorder_tile(self, index: int, delta: int) -> None:
        if self._drag_enabled() and 0 <= index + delta < len(self.track.tiles):
            slot = index - 1 if delta < 0 else index + 2
            new_index = self._drop_tile(self.track.tiles[index].mnemonic, index, slot)
            self.audio.play("snap")
            if new_index is not None:
                animate_tile_land(self.root, self.track, new_index, self.particles)
                self.track.rows[new_index].grip.setFocus()

    def _erase_tile(self, index: int, record: bool) -> None:
        self.track.flush_edits()
        tiles = self.session.draft.tiles
        if 0 <= index < len(tiles) and self.session.state != SessionState.RUNNING:
            self._set_tiles(tiles[:index] + tiles[index + 1:], undo=record)
            if record:
                self.toast.post("Ficha eliminada.", undo=True)

    def _return_tile(self, index: int) -> None:
        self._erase_tile(index, True)
        self.toast.post("Ficha devuelta a la caja.", undo=True)

    def _clear_tiles(self) -> None:
        self.track.flush_edits()
        self._set_tiles((), undo=True)
        self.toast.post("Todas las fichas eliminadas.", undo=True)

    def _ask_diagnostic(self) -> None:
        self.builder_dock.show_tutor(expand=True)
        self.tutor.ask("Explica la causa del diagnóstico del simulador y dame una pista para corregirlo.", DETAIL)

    def _accept_proposal(self, preview: ProposalPreview) -> None:
        self.track.flush_edits()
        if self.cleaner.busy or preview is not self.tutor.preview:
            return
        start_slot = len(self.session.draft.tiles) if preview.mode == "append" else 0
        if self.session.accept_proposal(preview):
            self._stop_auxiliary()
            self.tutor.dismiss_preview(accepted=True)
            self.audio.play("snap")
            if self.track.rows:
                target = min(start_slot, len(self.track.rows) - 1)
                self.track.follow(target)
                for row_idx in range(target, len(self.track.rows)):
                    animate_tile_land(self.root, self.track, row_idx, self.particles)
            self.toast.post("Fichas insertadas.", undo=True)
        else:
            self.toast.post("El borrador cambió o está en ejecución. Revisa la propuesta.")

    def _undo(self) -> bool:
        self.track.flush_edits()
        if self.session.state in (SessionState.RUNNING, SessionState.WAITING) or self.cleaner.busy:
            return False
        self._stop_auxiliary()
        if self.session.undo_word_edit():
            self.audio.play("undo")
            self.toast.post("Estado de la simulación restaurado.")
            return True
        if self.session.undo_draft() is None:
            return False
        self.audio.play("undo")
        self.toast.post("Programa restaurado.")
        return True

    def _toggle_clean(self, show: bool) -> None:
        if not show:
            self.cleaner.set_eraser_mode(False)
            self.cleaner.cancel_hold()

    def _stop_auxiliary(self) -> None:
        self.replay_timer.stop()
        self._hide_guide()
        self.popover.dismiss()
        self.dragger.cancel()
        self.cleaner.cancel_hold()
        self.cleaner.set_eraser_mode(False)

    def _prepare(self) -> None:
        self.track.flush_edits()
        self._stop_auxiliary()
        self.audio.play("uiClick")
        self.session.prepare()

    def _step(self) -> None:
        self.track.flush_edits()
        self.audio.unlock()
        self.replay_timer.stop()
        self.dragger.cancel()
        self.cleaner.cancel_hold()
        self.cleaner.set_eraser_mode(False)
        self._step_mode = True
        self.session.step_phase()
        self._play_phase_sound()

    def _play_phase_sound(self) -> None:
        trace, phase = self.session.current_trace, self.session.phase_index
        if trace is None or phase < 0:
            return
        if phase == 2 and (trace.signals.mem_read or trace.signals.mem_write):
            self.audio.play("phase2_mem")
        elif phase == 3 and trace.signals.branch_jump:
            self.audio.play("phase3_branch")
        else:
            self.audio.play(f"phase{phase}")

    def _run_toggle(self) -> None:
        self.track.flush_edits()
        self.audio.unlock()
        if self.session.state == SessionState.RUNNING:
            self.audio.play("pause")
            self.session.pause()
        elif self.session.pending_input is not None:
            self.open_panel("console")
        else:
            self._start_execution()

    def _start_execution(self, **limits) -> bool:
        self.track.flush_edits()
        self.audio.unlock()
        self._stop_auxiliary()
        started = self.session.start_run(self.speed.currentText(), **limits)
        if started:
            self.audio.play("runStart")
        return started

    def _stop_execution(self) -> bool:
        self._stop_auxiliary()
        return self.session.stop()

    def _reset(self) -> None:
        self._stop_auxiliary()
        self.audio.play("reset")
        self.session.reset()

    def _manual_phase(self, index: int) -> None:
        self.replay_timer.stop()
        self.session.show_phase(index)
        self._play_phase_sound()

    def _replay(self) -> None:
        if self.replay_timer.isActive():
            self.replay_timer.stop()
            return
        self.track.flush_edits()
        self.audio.unlock()
        if self.session.current_trace is None:
            if not self.session.can_step or not self.session.draft.tiles:
                return
            self.session.step_phase()
            if self.session.current_trace is None:
                return
            self._replay_index = 1
            self.replay_timer.start(_PACKET_MS[self.speed.currentText()] * 2 + 50)
            return
        self._replay_index = 0
        self._replay_next()
        self.replay_timer.start(_PACKET_MS[self.speed.currentText()] * 2 + 50)

    def _replay_next(self) -> None:
        same = self.session.phase_index == self._replay_index
        self.session.show_phase(self._replay_index)
        if same:
            self.datapath.replay_current(_PACKET_MS[self.speed.currentText()])
        self._replay_index += 1
        if self._replay_index == 4:
            self.replay_timer.stop()

    def _guide_back(self) -> None:
        if self.session.phase_index > 0:
            self._manual_phase(self.session.phase_index - 1)
        else:
            self._history(-1)

    def _history(self, delta: int) -> None:
        self.replay_timer.stop()
        self.session.navigate_history(delta)

    def _mute(self, enabled: bool) -> None:
        self.audio.set_muted(not enabled)
        self.mute.setIcon(self._vol_on if enabled else self._vol_off)

    def _pulse_mute(self) -> None:
        if self.mute.iconSize().width() != 19:
            self.mute.setIconSize(QSize(19, 19))
        self._mute_pulse_timer.start(200)

    def _end_mute_pulse(self) -> None:
        if self.mute.iconSize().width() != 16:
            self.mute.setIconSize(QSize(16, 16))

    def _hide_guide(self) -> None:
        self._step_mode = False
        self.guide.hide()

    def _dismiss_guide(self) -> None:
        self._follow_guide = False
        self._hide_guide()

    def _guide_toggled(self, enabled: bool) -> None:
        self._follow_guide = enabled
        self._refresh_guide()

    def _refresh_guide(self) -> None:
        trace, phase = self.session.current_trace, self.session.phase_index
        should_show = ((self._step_mode or self._follow_guide) and self.guide_switch.isChecked()
                       and trace and phase >= 0 and self.session.pending_input is None)
        if should_show:
            was_visible = self.guide.isVisible()
            if self._guide_rendered != (id(trace), phase):
                self._guide_rendered = (id(trace), phase)
                self.guide.render_state(trace, phase)
                self._place_guide()
            self.guide.show()
            if not was_visible:
                self.audio.play("cardPop")
                self.guide.raise_()
        else:
            self.guide.hide()

    def _place_guide(self) -> None:
        tutor_panel = self.builder_dock.panel
        minimum_left = 0
        if tutor_panel.isVisible() and tutor_panel.window() is self:
            minimum_left = tutor_panel.mapTo(self.root, tutor_panel.rect().topRight()).x() + 8
        self.guide.place(minimum_left)

    def _inspect(self, key: str, anchor: QPoint) -> None:
        self.popover.show_for(key, *self.datapath.details(key), anchor)
        self.audio.play("uiClick")

    def _place_inspector(self) -> None:
        if self.popover.key and self.popover.isVisible():
            self.popover.place(self.datapath.anchor(self.popover.key))

    def _show_zoom(self, percent: int) -> None:
        self.zoom_reset.setText(f"{percent}%")
        self.zoom_out.setEnabled(percent > 100)
        self.zoom_in.setEnabled(percent < 260)

    def _expand_state(self, active: bool) -> None:
        self.datapath.setVisible(not active)
        self.popover.dismiss()
        if not active:
            self._fit_height()

    def _toggle_fullscreen(self) -> None:
        self._expanded_diagram = not self._expanded_diagram
        self.popover.dismiss()
        self.state_panel.expand.setChecked(False)
        self.library.setVisible(not self._expanded_diagram)
        self.builder.setVisible(not self._expanded_diagram)
        self.toolbar.setVisible(not self._expanded_diagram)
        self.agent_button.setVisible(self._expanded_diagram)
        self.center_view.setVisible(self._expanded_diagram)
        if self._expanded_diagram:
            self._controls_row.insertWidget(4, self.speed)
            self.fullscreen.setIcon(self._restore_icon)
            self.fullscreen.setToolTip("Salir de pantalla completa (Esc)")
            self._was_maximized = self.isMaximized()
            self.datapath.setMaximumHeight(16777215)
            self.datapath.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
            self.showFullScreen()
        else:
            for window in self._floating.values():
                if window.panel is not None:
                    window.close()
            home, index = self._speed_home
            home.insertWidget(index, self.speed)
            self.fullscreen.setIcon(self._expand_icon)
            self.fullscreen.setToolTip("Ver procesador a pantalla completa (Esc para salir)")
            self.datapath.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            if self._was_maximized:
                self.showMaximized()
            else:
                self.showNormal()
        self.state_panel.setVisible(not self._expanded_diagram)
        if self._expanded_diagram and self.session.pending_input is not None:
            self.open_panel("console")
        self._refresh_guide()
        QTimer.singleShot(0, self, self._fit_height)

    def open_panel(self, key: str) -> None:
        if self._expanded_diagram:
            window = self._floating.get(key)
            if window is None:
                titles = {"tutor": "TukiTuki AI", "console": "Consola RISC-V",
                          "listing": "Ensamblador RV32I", "state": "Registros y memoria"}
                key_action = self.builder_dock.panel.toggle_settings if key == "tutor" else None
                window = self._floating[key] = FloatingPanel(self.root, titles[key], key_action, self.audio.play)
                if key == "tutor":
                    window.setWindowIcon(self.builder_dock.panel.avatar)
                window.dismissed.connect(lambda: self._restore_floating(key))
            widget = window.panel
            if widget is None:
                if key == "state":
                    widget = self.state_panel
                    self._state_home.removeWidget(widget)
                    self.state_panel.expand.setEnabled(False)
                elif key == "listing":
                    widget = self.listing
                    self.builder_dock.stack.removeWidget(widget)
                else:
                    widget = self.builder_dock.detach_panel(key)
            window.attach(widget)
        elif key == "tutor":
            self.builder_dock.show_tutor(expand=True, animate=False)
        elif key == "console":
            self.builder_dock.show_console()
        elif key == "listing":
            self.builder_dock.show_assembly(expand=True)
        elif key == "state":
            self.state_panel.show()
        if key == "console" and self.session.pending_input is not None:
            self.console.input.setFocus()

    def _restore_floating(self, key: str) -> None:
        widget = self._floating[key].detach()
        if widget is None:
            return
        if key == "state":
            self._state_home.addWidget(widget, 1)
            self.state_panel.expand.setEnabled(True)
            self.state_panel.setVisible(not self._expanded_diagram)
        elif key == "listing":
            self.builder_dock.stack.addWidget(widget)
        else:
            self.builder_dock.restore_panel(key, widget)

    def set_panel_visibility(self, key: str, show: bool) -> None:
        if show:
            self.open_panel(key)
        elif self._expanded_diagram:
            if key in self._floating:
                self._floating[key].close()
        elif key == "state":
            self.state_panel.expand.setChecked(False)
            self.state_panel.hide()
        elif key == "listing" and self.builder_dock.stack.currentWidget() is self.listing:
            self.open_panel("console")
        elif key in ("console", "tutor"):
            current = self.console if key == "console" else self.builder_dock.panel
            if self.builder_dock.stack.currentWidget() is current:
                self.builder_dock.show_assembly()

    def _fit_height(self) -> None:
        if not self._expanded_diagram:
            ideal = round(self.datapath.width() * 356 / 960) + 12
            self.datapath.setFixedHeight(max(178, min(ideal, self.workspace.height() - 230)))

    def _escape(self) -> None:
        if self._expanded_diagram:
            self._toggle_fullscreen()
        elif self.dragger.cancel():
            return
        elif self.cleaner.eraser:
            self.cleaner.set_eraser_mode(False)
        elif self.popover.isVisible():
            self.popover.dismiss()
        elif self.guide.isVisible():
            self._hide_guide()
        elif self.show_clean.isChecked():
            self.show_clean.setChecked(False)

    def _refresh_controls(self) -> None:
        running = self.session.state == SessionState.RUNNING
        waiting = self.session.state == SessionState.WAITING
        locked = running or waiting or self.cleaner.busy
        managed = self.program_id in self._saved
        trace_available = self.session.current_trace is not None
        holding = self.cleaner.charge.state() == QVariantAnimation.State.Running or self.clear_all.isDown()
        signature = (self.session.state, self.cleaner.busy, self.cleaner.eraser, holding, managed,
                     bool(self.track.rows), self.session.can_undo, self.session.can_step, self.session.can_back,
                     self.session.can_forward, trace_available, self.session.program_version)
        if signature == self._last_controls:
            return
        self._last_controls = signature
        for widget in (self.programs, self.new, self.save, self.import_s, self.program_actions,
                       self.prepare, self.clean_group, self.show_clean, self.track, self.library):
            widget.setEnabled(not locked)
        self.delete.setEnabled(not locked and managed)
        self.rename_program.setEnabled(not locked and managed)
        self.clean_group.sync_state(self.cleaner.eraser, holding)
        self.clear_all.setEnabled(not locked and bool(self.track.rows))
        self.undo.setEnabled(not locked and self.session.can_undo)
        self.step.setEnabled(self.session.can_step and not self.cleaner.busy)
        self.speed.setEnabled(not self.cleaner.busy)
        self.reset.setEnabled(not self.cleaner.busy)
        self.run.setEnabled(not self.cleaner.busy)
        self.stop_button.setEnabled(self.session.state in (SessionState.RUNNING, SessionState.WAITING))
        self.history_back.setEnabled(not running and self.session.can_back)
        self.history_next.setEnabled(not running and self.session.can_forward)
        can_replay = not running and not self.cleaner.busy and (
            trace_available or (self.session.can_step and bool(self.session.draft.tiles))
        )
        self.replay.setEnabled(can_replay)
        for button in self.phase_buttons:
            button.setEnabled(not running and not waiting and trace_available)
        self.builder_dock.panel.set_editable(not locked, self.session.program_version)

    def _schedule_render(self) -> None:
        if self.session.state == SessionState.RUNNING and self._last_state == SessionState.RUNNING:
            if not self._render_timer.isActive():
                self._render_timer.start()
            return
        if self._render_timer.isActive():
            self._render_timer.stop()
        self._render()

    def _render(self) -> None:
        state = self.session.state
        trace = self.session.current_trace
        phase = self.session.phase_index
        pc = self.session.visual_pc()
        executing = state == SessionState.RUNNING
        if state != self._last_state:
            self.status.setText(state.value)
            self.status.setProperty("state", state.name)
            refresh_style(self.status)
            self.run.setText("Ⅱ Pausar" if executing else "▶ Ejecutar")
            self.run.setProperty("running", executing)
            refresh_style(self.run)
            if state == SessionState.WAITING:
                if self._expanded_diagram or self.builder_dock.stack.currentWidget() is self.listing:
                    self.open_panel("console")
            if state == SessionState.FINISHED:
                self.audio.play("done")
            self._last_state = state

        tile_count = len(self.session.draft.tiles)
        if tile_count != self._last_count:
            self._last_count = tile_count
            self.count.setText(f"{tile_count} / 256")
        self.track.set_tiles(self.session.draft.tiles)
        diagnostic = self.session.diagnostic
        if diagnostic is None and self.session.draft.tiles and self.session.listing.diagnostics:
            diagnostic = self.session.listing.diagnostics[0]
        fault = diagnostic.pc if diagnostic else None
        executed = trace.pc_before if trace else None
        self.track.mark(pc, executed, fault)
        follow = not executing or self.speed.currentText() != "Rápido"
        self.listing.render_state(self.session.listing, pc, executed, fault, follow)
        if diagnostic != self._last_diag:
            self._last_diag = diagnostic
            self.builder_dock.set_diagnostic(diagnostic)
            self.diagnostic_bar.setVisible(diagnostic is not None and diagnostic.code != "E_EMPTY")
            if diagnostic:
                self.diagnostic_label.setText(diagnostic.code)
                self.diagnostic_label.setToolTip(diagnostic.message)
        next_pc = trace.pc_after if trace else pc
        pc_text = f"0x{pc:04X} → 0x{next_pc:04X}"
        if pc_text != self._last_pc_text:
            self._last_pc_text = pc_text
            self.pc_value.setText(pc_text)
            self.pc_value.setToolTip(f"Origen 0x{trace.pc_before:04X} → destino 0x{trace.pc_after:04X}" if trace else "")
        written = phase == 3
        if self.pc_value.property("written") != written:
            self.pc_value.setProperty("written", written)
            refresh_style(self.pc_value)

        if diagnostic:
            message = diagnostic.message
            if diagnostic.line is not None:
                message = f"Línea {diagnostic.line}. {message}"
            if state == SessionState.ERROR and diagnostic != self._last_error:
                self.audio.play("err")
                self.toast.post(message)
        elif self.session.pending_input is not None:
            message = self.session.pending_input.prompt
        elif self.session.limit_reached:
            message = "Pausa tras 10 000 instrucciones. Pulsa Ejecutar para continuar."
        elif trace and phase >= 0:
            message = trace.phases[phase].explanation_es
        elif state == SessionState.READY:
            message = "Programa preparado. Usa Paso para recorrer el ciclo de instrucción."
        else:
            message = "Añade fichas desde la biblioteca o carga un programa."
        self._last_error = self.session.diagnostic
        if message != self._last_explanation:
            self._last_explanation = message
            self.explanation.setText(message)
            self.explanation.setToolTip(message)
        if phase != self._last_phase:
            self._last_phase = phase
            for index, button in enumerate(self.phase_buttons):
                button.setChecked(index == phase)
                p_state = "active" if index == phase else ("done" if phase > index else "idle")
                if button.property("phaseState") != p_state:
                    button.setProperty("phaseState", p_state)
                    refresh_style(button)
        step, total = self.session.history_position
        history_text = f"Paso {step} / {total}"
        if history_text != self._last_history_text:
            self._last_history_text = history_text
            self.history_label.setText(history_text)
        if follow and (pc, executed) != self._last_visual:
            self.track.follow((pc if pc // 4 < len(self.track.rows) else executed or pc) // 4)
        self._last_visual = (pc, executed)
        if self.session.pending_input is None:
            self.datapath.render_state(trace, phase, pc, _PACKET_MS[self.speed.currentText()] if follow else 0)
        else:
            self.datapath.render_state(None, -1, pc, 0, self.session.pending_input.service)
        self.state_panel.render_state(self.session.visible_snapshot, trace, follow)
        self._refresh_guide()
        if self.popover.isVisible() and self.popover.key:
            popover_sig = (trace, phase, pc)
            if popover_sig != self._last_popover_sig:
                self._last_popover_sig = popover_sig
                key = self.popover.key
                self.popover.show_for(key, *self.datapath.details(key), self.datapath.anchor(key))
        else:
            self._last_popover_sig = None
        self._refresh_controls()

    def eventFilter(self, watched, event) -> bool:
        if watched is self.root and event.type() == QEvent.Type.Resize and hasattr(self, "guide"):
            self._fit_timer.start()
            for panel in self._floating.values():
                if panel.isVisible():
                    panel.clamp_to_parent()
            QTimer.singleShot(0, self, self._place_guide)
            self.toast.place()
            self._place_inspector()
            self.particles.setGeometry(self.root.rect())
        return False

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._show_zoom(self.datapath.zoom)
        QTimer.singleShot(0, self, self._fit_height)

    def closeEvent(self, event) -> None:
        if self._may_leave():
            self._stop_auxiliary()
            self.session.pause()
            self.datapath.animator.stop()
            self.tutor.cancel()
            self.tutor.flush_conversation()
            self.audio.close()
            event.accept()
        else:
            event.ignore()
