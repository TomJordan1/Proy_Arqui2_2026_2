"""Conecta las acciones validadas con los controles de la única ventana de TIKU."""
from dataclasses import replace
from typing import TYPE_CHECKING

from PySide6.QtCore import QThread
from PySide6.QtWidgets import QTableView

from app.backend.assistant.actions import Action, ActionReply, normalize
from app.backend.assistant.budget import TutorLimits
from app.backend.contracts import BlockId, SessionState
from app.frontend.datapath.geometry import WIRES

if TYPE_CHECKING:
    from app.frontend.main_window import MainWindow


class SimulatorActions:
    def __init__(self, window: "MainWindow"):
        self.window = window
        self.session = window.session
        self.view = window.datapath
        self._handlers = {
            "play": self.run, "pause": self.pause, "stop": self.stop, "step": self.step, "reset": self.reset,
            "run_n": self.run, "run_to": self.run_to, "speed": self.speed, "input": self.enter,
            "focus": self.focus, "block": self.highlight, "register": self.register,
            "instruction": self.instruction, "route": self.route, "zoom": self.zoom, "zoom_delta": self.zoom_delta,
            "pan": self.pan, "center": self.center, "move": self.move, "panel": self.panel,
            "fullscreen": self.fullscreen, "guide": self.guide, "restore_layout": self.restore_layout,
            "example": self.example, "temporary": self.temporary, "assemble": self.assemble,
            "write_register": self.write_register, "write_memory": self.write_memory, "undo": self.undo,
        }

    def __call__(self, action: Action, limits: TutorLimits) -> ActionReply:
        if QThread.currentThread() != self.window.thread():
            return ActionReply("La acción requiere el hilo de la ventana.", False)
        if action.name in ("play", "run_n", "run_to"):
            return self._handlers[action.name](limits, *action.arguments)
        return self._handlers[action.name](*action.arguments)

    def run(self, limits: TutorLimits, count: int | None = None, until: int | None = None) -> ActionReply:
        if count is not None and count > limits.automatic_steps:
            return ActionReply(f"El límite está en {limits.automatic_steps} instrucciones por ejecución.", False)
        if self.session.pending_input:
            return ActionReply(self.session.pending_input.prompt, False)
        if self.session.state == SessionState.RUNNING or self.window.cleaner.busy:
            return ActionReply("Ya hay una operación en curso.", False)
        count = count if count is not None else limits.automatic_steps
        if self.window._start_execution(instructions=count, until=until, timeout_ms=limits.automatic_seconds * 1000):
            return ActionReply("Ejecutando instrucciones.", running=True)
        return ActionReply("No se pudo iniciar. Revisa el diagnóstico del ensamblador.", False)

    def pause(self) -> ActionReply:
        state = self.session.state
        if state not in (SessionState.RUNNING, SessionState.WAITING):
            return ActionReply("No hay una ejecución activa.", False)
        self.session.pause()
        return ActionReply("Ejecución pausada." if state == SessionState.RUNNING else
                           "La lectura sigue pendiente. La ejecución automática queda pausada.")

    def stop(self) -> ActionReply:
        return (ActionReply("Ejecución detenida.") if self.window._stop_execution()
                else ActionReply("No hay una ejecución para detener.", False))

    def step(self) -> ActionReply:
        if not self.window.step.isEnabled():
            return ActionReply("El avance por fases está ocupado, finalizado o esperando entrada.", False)
        self.window._step()
        if self.session.pending_input:
            return ActionReply(self.session.pending_input.prompt)
        if self.session.state == SessionState.ERROR:
            return ActionReply(self.session.diagnostic.message, False)
        return ActionReply(f"Fase {('IF', 'ID', 'EX/MEM', 'WB')[self.session.phase_index]} · "
                           f"PC 0x{self.session.visual_pc():04X}.")

    def reset(self) -> ActionReply:
        if self.window.cleaner.busy:
            return ActionReply("Espera a que termine la edición en curso.", False)
        self.window._reset()
        return ActionReply(f"Simulación reiniciada. PC 0x{self.session.visual_pc():04X}.")

    def _target_pc(self, target: str) -> int | None:
        rows = self.session.listing.rows
        if target == "selección":
            selected = self.window.listing.selectionModel().selectedRows()
            return rows[selected[0].row()].pc if len(selected) == 1 and 0 <= selected[0].row() < len(rows) else None
        if target.lower().startswith("0x") or target.isdecimal():
            pc = int(target, 16 if target.lower().startswith("0x") else 10)
            return pc if pc % 4 == 0 and 0 <= pc // 4 < len(rows) else None
        matches = [row.pc for row in rows if any(normalize(label) == normalize(target) for label in row.labels)]
        return matches[0] if len(matches) == 1 else None

    def run_to(self, limits: TutorLimits, target: str) -> ActionReply:
        self.window.track.flush_edits()
        pc = self._target_pc(target)
        if pc is None:
            return ActionReply("Selecciona una instrucción del listado o indica un PC alineado o una etiqueta única.", False)
        return self.run(limits, until=pc)

    def speed(self, value: str) -> ActionReply:
        self.window.speed.setCurrentText(value)
        return ActionReply(f"Velocidad {self.window.speed.currentText().lower()}.")

    def enter(self, value: str) -> ActionReply:
        pending = self.session.pending_input
        if pending is None:
            return ActionReply("La consola no está esperando un dato.", False)
        if self.session.submit_input(value):
            return ActionReply(f"Entrada aceptada por ECALL {pending.service}.")
        return ActionReply("La lectura rechazó el dato. Consulta el mensaje de la consola.", False)

    def focus(self, block: str) -> ActionReply:
        if not self.view.isVisible():
            self.window.state_panel.expand.setChecked(False)
        self.view.highlight_component(BlockId(block), focus=True)
        return ActionReply(f"{self.view.details(block)[0]} en foco.")

    def highlight(self, block: str) -> ActionReply:
        self.view.highlight_component(BlockId(block))
        return ActionReply(f"{self.view.details(block)[0]} resaltado.")

    def register(self, number: int) -> ActionReply:
        self.window.set_panel_visibility("state", True)
        self.window.state_panel.highlight_register(number)
        self.view.highlight_component(BlockId.REGFILE)
        return ActionReply(f"x{number} seleccionado. Valor visible 0x{self.session.visible_snapshot.registers[number]:08X}.")

    def instruction(self, target: str) -> ActionReply:
        self.window.track.flush_edits()
        pc = self._target_pc(target)
        if pc is None:
            return ActionReply("La instrucción solicitada no está en el listado.", False)
        self.window.set_panel_visibility("listing", True)
        table = self.window.listing
        table.selectRow(pc // 4)
        table.scrollTo(table.model().index(pc // 4, 0), QTableView.ScrollHint.EnsureVisible)
        self.view.highlight_component(BlockId.IMEM)
        return ActionReply(f"Instrucción en 0x{pc:04X} resaltada.")

    def route(self, key: str) -> ActionReply:
        if key not in WIRES:
            return ActionReply("Esa ruta no existe. Usa un ID de bus válido.", False)
        self.view.highlight_route(key)
        return ActionReply(f"Ruta {WIRES[key].label} resaltada.")

    def zoom(self, percent: int) -> ActionReply:
        self.view.set_zoom(percent)
        return ActionReply(f"Zoom al {self.view.zoom} %.")

    def zoom_delta(self, delta: int) -> ActionReply:
        return self.zoom(self.view.zoom + delta)

    def pan(self, dx: int, dy: int) -> ActionReply:
        before = self.view.center
        self.view.pan_view(dx, dy)
        return (ActionReply("Vista desplazada.") if before != self.view.center else
                ActionReply("La vista llegó al límite de desplazamiento.", False))

    def center(self) -> ActionReply:
        self.view.center_diagram()
        return ActionReply("Vista centrada.")

    def move(self, key: str, dx: int, dy: int) -> ActionReply:
        selected = self.view.selected if key == "selección" else key
        if selected not in tuple(BlockId):
            return ActionReply("Selecciona un bloque del diagrama para moverlo.", False)
        if dx == dy == 0:
            return ActionReply("Indica un desplazamiento distinto de cero.", False)
        if not self.view.move_component(BlockId(selected), dx, dy):
            return ActionReply("La posición invade otra pieza, un cable o el límite de su región. Prueba un desplazamiento menor.", False)
        self.view.highlight_component(BlockId(selected))
        return ActionReply(f"{self.view.details(selected)[0]} se movió {dx:+d} en X y {dy:+d} en Y.")

    def panel(self, key: str, show: bool) -> ActionReply:
        self.window.set_panel_visibility(key, show)
        names = {"tutor": "TukiTuki AI", "console": "Consola", "state": "Estado", "listing": "Ensamblador"}
        return ActionReply(f"{names[key]} · {'visible' if show else 'oculto'}.")

    def fullscreen(self, show: bool) -> ActionReply:
        if self.window._expanded_diagram != show:
            self.window._toggle_fullscreen()
        return ActionReply("Pantalla completa activada." if show else "Vista normal restaurada.")

    def guide(self, show: bool) -> ActionReply:
        self.window.guide_switch.setChecked(show)
        self.window._guide_toggled(show)
        return ActionReply("Guía visual activada." if show else "Guía visual oculta.")

    def restore_layout(self) -> ActionReply:
        self.view.reset_layout()
        return ActionReply("Distribución original restaurada.")

    def example(self, number: int) -> ActionReply:
        record = self.window._examples.get(f"example-{number}")
        if record is None or not self.window._drag_enabled():
            return ActionReply("El ejemplo no está disponible para cargar ahora.", False)
        if not self.window._may_leave():
            return ActionReply("Se conservó el borrador actual.", False)
        self.window._load_record(record, prepare=True)
        return ActionReply(f"Ejemplo preparado · {record.draft.title}.")

    def temporary(self, number: int) -> ActionReply:
        record = self.window._examples.get(f"example-{number}")
        if record is None or not self.window._drag_enabled():
            return ActionReply("El ejemplo no está disponible para preparar ahora.", False)
        self.window.track.flush_edits()
        self.window._stop_auxiliary()
        self.session.set_draft(replace(record.draft, title=self.session.draft.title), record_undo=True)
        self.session.prepare()
        return ActionReply(f"Ejemplo temporal preparado · {record.draft.title}. Puedes deshacer el cambio.")

    def assemble(self) -> ActionReply:
        if not self.window._drag_enabled():
            return ActionReply("Pausa o detén el programa para ensamblar.", False)
        self.window._prepare()
        if self.session.diagnostic:
            return ActionReply(self.session.diagnostic.message, False)
        return ActionReply(f"{len(self.session.listing.rows)} instrucciones ensambladas.")

    def write_register(self, register: int, value: int) -> ActionReply:
        self.session.edit_word("register", register, value)
        return ActionReply(f"x{register} = 0x{self.session.snapshot.registers[register]:08X}. Puedes deshacer el cambio.")

    def write_memory(self, address: int, value: int) -> ActionReply:
        self.session.edit_word("memory", address, value)
        return ActionReply(f"Palabra guardada en 0x{address:04X}. Puedes deshacer el cambio.")

    def undo(self) -> ActionReply:
        if self.window._undo():
            return ActionReply("Última edición deshecha.")
        return ActionReply("No hay una edición que pueda deshacerse en este estado.", False)
