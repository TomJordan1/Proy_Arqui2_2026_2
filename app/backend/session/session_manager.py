"""Máquina de estados de sesión y ejecución cooperativa en el hilo de Qt."""
from collections import deque
from dataclasses import dataclass, replace
from itertools import islice
from pathlib import Path
from time import monotonic

from PySide6.QtCore import QObject, QTimer, Qt, Signal

from app.backend.contracts import (
    AUTOMATIC_LIMIT, DATA_BASE, DATA_SIZE, HISTORY_LIMIT, MAX_SOURCE_BYTES,
    AssemblyListing, BatchResult, ConsoleEntry, ConsoleRequest, CpuSnapshot, Diagnostic,
    InstructionSpec, Mnemonic, ParseResult, PhaseStepResult, PrepareResult, ProgramDraft,
    ProposalPreview, RunOutcome, SavedProgram, SessionState as State, SimulationView, StepTrace, TileNode,
)
from app.backend.core import assembler
from app.backend.core.catalog import INSTRUCTION_CATALOG
from app.backend.core.cpu import Cpu, CpuFault
from app.backend.core.environment import ConsoleWait, InputError
from app.backend.core.examples import EXAMPLES
from app.backend.storage.programs import ProgramRepository

_SPEEDS = {"Lento": (800, 1), "Normal": (380, 1), "Rápido": (16, 16)}


@dataclass(frozen=True, slots=True)
class RunTarget:
    start: int
    instructions: int | None
    until: int | None
    deadline: float | None


class DraftUndoStack:
    def __init__(self) -> None:
        self._drafts: deque[ProgramDraft] = deque(maxlen=30)

    def push(self, draft: ProgramDraft) -> None:
        self._drafts.append(draft)

    def pop(self) -> ProgramDraft | None:
        return self._drafts.pop() if self._drafts else None

    def clear(self) -> None:
        self._drafts.clear()

    def rename(self, title: str) -> None:
        for index, draft in enumerate(self._drafts):
            self._drafts[index] = replace(draft, title=title)

    def __bool__(self) -> bool:
        return bool(self._drafts)


class SessionManager(QObject):
    changed = Signal()
    console_added = Signal(object)
    console_cleared = Signal()
    run_completed = Signal(object)

    def __init__(self, repository: ProgramRepository, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._repository = repository
        self.draft = ProgramDraft()
        self.listing = assembler.assemble(self.draft)
        self.state = State.DRAFT
        self.program_version = 0
        self._cpu: Cpu | None = None
        self.revision = 0
        self._history: deque[StepTrace] = deque(maxlen=HISTORY_LIMIT)
        self._history_cursor: int | None = None
        self._live_phase = -1
        self.phase_index = -1
        self._undo = DraftUndoStack()
        self._word_undo: deque[CpuSnapshot] = deque(maxlen=30)
        self.diagnostic: Diagnostic | None = None
        self.limit_reached = False
        self.pending_input: ConsoleRequest | None = None
        self._resume_input = False
        self._input_at_wb = False
        self._console: deque[ConsoleEntry] = deque(maxlen=512)
        self._published_step = 0
        self._auto_steps = 0
        self._target: RunTarget | None = None
        self._speed = "Normal"
        self.run_id = 0
        self._timer_run_id = -1
        self._batch_size = 1
        self._timer = QTimer(self, timerType=Qt.TimerType.PreciseTimer)
        self._timer.timeout.connect(self._on_tick)
        self.changed.connect(self._bump_revision)

    def _bump_revision(self) -> None:
        self.revision += 1

    @property
    def snapshot(self) -> CpuSnapshot:
        return self._cpu.snapshot if self._cpu else CpuSnapshot(self.program_version)

    @property
    def visible_snapshot(self) -> CpuSnapshot:
        return self._history[self._history_cursor].snapshot if self._history_cursor is not None else self.snapshot

    @property
    def current_trace(self) -> StepTrace | None:
        if not self._history:
            return None
        index = self._history_cursor if self._history_cursor is not None else -1
        return self._history[index]

    @property
    def history_position(self) -> tuple[int, int]:
        trace = self.current_trace
        return (trace.snapshot.step if trace else 0, self.snapshot.step)

    @property
    def can_undo(self) -> bool:
        return bool(self._undo or self._word_undo)

    @property
    def can_back(self) -> bool:
        return self.state != State.WAITING and len(self._history) > 1 and self._history_cursor != 0

    @property
    def can_forward(self) -> bool:
        return (self.state != State.WAITING and self._history_cursor is not None
                and self._history_cursor < len(self._history) - 1)

    @property
    def can_step(self) -> bool:
        return self.state not in (State.RUNNING, State.WAITING) and (self.state != State.FINISHED or self._live_phase < 3)

    @property
    def console_entries(self) -> tuple[ConsoleEntry, ...]:
        return tuple(self._console)

    def clear_console(self) -> None:
        self._console.clear()
        self._bump_revision()
        self.console_cleared.emit()

    def console_output(self, count: int) -> str:
        fragments = []
        remaining = min(2000, max(0, count))
        for entry in islice(reversed(self._console), 32):
            if not remaining:
                break
            if entry.kind == "output":
                text = entry.text[-remaining:]
                fragments.append(text)
                remaining -= len(text)
        return "".join(reversed(fragments))

    def _console_event(self, entry: ConsoleEntry) -> None:
        self._console.append(entry)
        self.console_added.emit(entry)

    def _publish_console(self, trace: StepTrace | None) -> None:
        if trace is None or trace.console is None or trace.snapshot.step <= self._published_step:
            return
        self._published_step = trace.snapshot.step
        effect = trace.console
        if effect.output is not None:
            self._console_event(ConsoleEntry("output", effect.output))
        if effect.entered is not None:
            self._console_event(ConsoleEntry("input", effect.entered))
        if trace.snapshot.halted:
            self._console_event(ConsoleEntry("exit", "Programa finalizado con código 0."))

    @staticmethod
    def catalog() -> tuple[InstructionSpec, ...]:
        return tuple(INSTRUCTION_CATALOG.values())

    @staticmethod
    def examples() -> tuple[SavedProgram, ...]:
        return EXAMPLES

    @staticmethod
    def new_tile(mnemonic: Mnemonic, target: str = "") -> TileNode:
        return assembler.new_tile(mnemonic, target)

    @staticmethod
    def parse_immediate(text: str) -> int:
        return assembler.parse_immediate(text)

    @staticmethod
    def validate_tile(tile: TileNode, labels: set[str]) -> tuple[Diagnostic, ...]:
        return assembler.validate_tile(tile, labels)

    def list_programs(self) -> tuple[SavedProgram, ...]:
        return self._repository.list()

    def import_program(self, path: Path) -> ParseResult:
        try:
            with path.open("rb") as input_file:
                raw = input_file.read(MAX_SOURCE_BYTES + 1)
        except OSError:
            return ParseResult(None, (Diagnostic("E_FILE_READ", "No se pudo abrir el archivo seleccionado."),))
        if len(raw) > MAX_SOURCE_BYTES:
            return ParseResult(None, (Diagnostic("E_FILE_SIZE", "El archivo supera 64 KiB."),))
        try:
            source = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            return ParseResult(None, (Diagnostic("E_FILE_ENCODING", "Guarda el archivo como texto UTF-8."),))
        return assembler.parse_assembly_to_draft(source, path.stem)

    def save_program(self, title: str, program_id: str | None = None) -> SavedProgram:
        draft = replace(self.draft, title=self._program_title(title))
        saved = self._repository.save(draft, program_id)
        self.draft = draft
        self._undo.rename(draft.title)
        return saved

    def rename_current_program(self, program_id: str, title: str) -> SavedProgram:
        saved = self._repository.rename(program_id, self._program_title(title))
        self.draft = replace(self.draft, title=saved.draft.title)
        self._undo.rename(saved.draft.title)
        return saved

    def duplicate_program(self, title: str) -> SavedProgram:
        return self._repository.save(replace(self.draft, title=self._program_title(title)))

    @staticmethod
    def _program_title(title: str) -> str:
        clean = title.strip()[:80]
        if not clean:
            raise ValueError("El programa requiere un nombre.")
        return clean

    def delete_program(self, program_id: str) -> None:
        self._repository.delete(program_id)

    def set_draft(self, draft: ProgramDraft, record_undo: bool = False) -> AssemblyListing:
        if record_undo and self.draft != draft:
            self._undo.push(self.draft)
        self._stop_run("Cambió el programa.")
        self._clear_history()
        self.draft = draft
        self.program_version += 1
        self._cpu = None
        self.state = State.DRAFT
        self.listing = assembler.assemble(draft)
        self.changed.emit()
        return self.listing

    def load_draft(self, draft: ProgramDraft) -> AssemblyListing:
        self._undo.clear()
        return self.set_draft(draft)

    def undo_draft(self) -> ProgramDraft | None:
        prior = self._undo.pop()
        if prior is not None:
            self.set_draft(prior)
        return prior

    def edit_word(self, kind: str, location: int, value: int) -> None:
        if (self.state not in (State.READY, State.PAUSED) or self._history_cursor is not None
                or self._live_phase not in (-1, 3) or self._cpu is None):
            raise ValueError("Prepara o pausa el programa al terminar una instrucción para editar el estado.")
        prior = self.snapshot
        self._cpu.edit_word(kind, location, value)
        self._word_undo.append(prior)
        self.changed.emit()

    def undo_word_edit(self) -> bool:
        if not self._word_undo or self.state not in (State.READY, State.PAUSED) or self._history_cursor is not None:
            return False
        self._cpu.restore_word_edit(self._word_undo.pop())
        self.changed.emit()
        return True

    def accept_proposal(self, preview: ProposalPreview) -> bool:
        """Confirma una edición iniciada por la interfaz tras la decisión del usuario."""
        if self.state in (State.RUNNING, State.WAITING) or preview.program_version != self.program_version:
            return False
        if preview.revision is not None and preview.revision != self.revision:
            return False
        if not preview.tiles or preview.diagnostics or preview.mode not in ("append", "replace"):
            return False
        tiles = self.draft.tiles + preview.tiles if preview.mode == "append" else preview.tiles
        draft = replace(self.draft, tiles=tiles, data=self.draft.data if preview.data is None else preview.data)
        if assembler.assemble(draft).diagnostics:
            return False
        self.set_draft(draft, record_undo=True)
        return True

    def prepare(self) -> PrepareResult:
        self._stop_run("Se volvió a preparar el programa.")
        self._clear_history()
        self.listing = assembler.assemble(self.draft)
        if self.listing.diagnostics:
            self._cpu = None
            self.state = State.ERROR
            self.diagnostic = self.listing.diagnostics[0]
        else:
            self._cpu = Cpu(assembler.Program(self.program_version, self.listing.rows, self.draft.data))
            self.state = State.READY
        self.changed.emit()
        return PrepareResult(self.state, self.snapshot, self.listing)

    def _append_step(self, entered: str | None = None) -> StepTrace | None:
        try:
            trace = self._cpu.step(entered)
        except ConsoleWait as wait:
            self.pending_input = wait.request
            self._input_at_wb = self.state == State.RUNNING
            self._resume_input = self._input_at_wb and self._timer.isActive() and self._target is None
            self.state = State.WAITING
            return None
        except CpuFault as error:
            self.state = State.ERROR
            self.diagnostic = error.diagnostic
            self._console_event(ConsoleEntry("error", error.diagnostic.message))
            return None
        if trace is not None:
            if self._word_undo:
                self._word_undo.clear()
            self._history.append(trace)
            self._history_cursor = None
        return trace

    def submit_input(self, text: str) -> bool:
        if self.state != State.WAITING or self.pending_input is None:
            return False
        try:
            trace = self._append_step(text)
        except InputError as error:
            self._console_event(ConsoleEntry("error", str(error)))
            return False
        self.pending_input = None
        if trace is not None:
            self._live_phase = self.phase_index = 3 if self._input_at_wb else 0
            self.state = State.PAUSED
            if self._input_at_wb:
                self._auto_steps += 1
                self._publish_console(trace)
                if self._ended():
                    self.state = State.FINISHED
                elif self._auto_steps >= AUTOMATIC_LIMIT:
                    self.limit_reached = True
                elif self._resume_input:
                    self.state = State.RUNNING
                    self._start_timer()
        self._resume_input = self._input_at_wb = False
        self.changed.emit()
        return trace is not None

    def _ended(self) -> bool:
        snapshot = self.snapshot
        return snapshot.halted or snapshot.pc == self._cpu.program.end_pc

    def step_phase(self) -> PhaseStepResult:
        if self.state in (State.DRAFT, State.ERROR):
            self.prepare()
        if self.state in (State.READY, State.PAUSED, State.FINISHED):
            self.limit_reached = False
            self._history_cursor = None
            if 0 <= self._live_phase < 3:
                self._live_phase += 1
            elif self.state != State.FINISHED:
                if self._append_step() is not None:
                    self._live_phase = 0
                    self.state = State.PAUSED
            self.phase_index = self._live_phase
            if self._live_phase == 3:
                self._publish_console(self.current_trace)
                if self.state not in (State.ERROR, State.WAITING) and self._ended():
                    self.state = State.FINISHED
            self.changed.emit()
        return PhaseStepResult(self.state, self.visible_snapshot, self.current_trace, self.phase_index,
                               self.diagnostic)

    def visual_pc(self) -> int:
        if self.state == State.WAITING and self._history_cursor is None:
            return self.snapshot.pc
        trace = self.current_trace
        if trace and 0 <= self.phase_index < 3:
            return trace.pc_before
        return self.visible_snapshot.pc

    def show_phase(self, index: int) -> None:
        if 0 <= index < 4 and self.current_trace is not None and self.state not in (State.RUNNING, State.WAITING):
            self.phase_index = index
            self.changed.emit()

    def navigate_history(self, direction: int) -> None:
        if not self._history or self.state in (State.RUNNING, State.WAITING):
            return
        last = len(self._history) - 1
        current = last if self._history_cursor is None else self._history_cursor
        chosen = min(last, max(0, current + direction))
        if chosen != current:
            self._history_cursor = chosen if chosen < last else None
            self.phase_index = 3
            self.changed.emit()

    def run_batch(self, max_steps: int = 16) -> BatchResult:
        if not 1 <= max_steps <= 16:
            raise ValueError("Un bloque debe incluir entre 1 y 16 instrucciones.")
        steps = 0
        if self.state in (State.READY, State.PAUSED, State.RUNNING):
            if self.state != State.RUNNING:
                self._auto_steps = 0
                self.limit_reached = False
            self.state = State.RUNNING
            self._history_cursor = None
            if self.current_trace is not None:
                self._live_phase = self.phase_index = 3
                self._publish_console(self.current_trace)
            count = min(max_steps, AUTOMATIC_LIMIT - self._auto_steps)
            end_pc = self._cpu.program.end_pc
            for _ in range(count):
                if self._target and self._target_reached():
                    self.state = State.PAUSED
                    break
                trace = self._append_step()
                if trace is None:
                    if self.state not in (State.ERROR, State.WAITING):
                        self.state = State.FINISHED
                    break
                steps += 1
                self._live_phase = self.phase_index = 3
                if trace.console is not None:
                    self._publish_console(trace)
                if trace.pc_after == end_pc or trace.snapshot.halted:
                    self.state = State.FINISHED
                    break
            self._auto_steps += steps
            if self.state == State.RUNNING and self._auto_steps >= AUTOMATIC_LIMIT:
                self.state = State.PAUSED
                self.limit_reached = True
            if self.state == State.RUNNING and self._target and self._target_reached():
                self.state = State.PAUSED
            if self.state != State.RUNNING:
                reason = self._target_reached() if self._target and self.state == State.PAUSED else None
                self._stop_run(reason or self.state.value)
            self.changed.emit()
        return BatchResult(self.state, self.snapshot, steps, self.current_trace, self.diagnostic,
                           self.limit_reached)

    def start_run(self, speed: str, *, instructions: int | None = None, until: int | None = None,
                  timeout_ms: int | None = None) -> bool:
        if (speed not in _SPEEDS or (instructions is not None and not 1 <= instructions <= AUTOMATIC_LIMIT)
                or (until is not None and (until % 4 or not 0 <= until < len(self.listing.rows) * 4))
                or (timeout_ms is not None and timeout_ms < 1)):
            return False
        if self.state in (State.DRAFT, State.ERROR, State.FINISHED):
            self.prepare()
        if self.state not in (State.READY, State.PAUSED):
            return False
        self._stop_run("Se inició otra ejecución.")
        self._auto_steps = 0
        self.limit_reached = False
        self._history_cursor = None
        if self.current_trace is not None:
            self._live_phase = self.phase_index = 3
        self.state = State.RUNNING
        self._speed = speed
        if instructions is not None or until is not None or timeout_ms is not None:
            self._target = RunTarget(self.snapshot.step, instructions, until,
                                     monotonic() + timeout_ms / 1000 if timeout_ms is not None else None)
        self._start_timer()
        self.changed.emit()
        return True

    def set_speed(self, speed: str) -> None:
        if speed not in _SPEEDS:
            raise ValueError("Usa Lento, Normal o Rápido.")
        self._speed = speed
        if self.state == State.RUNNING and self._timer.isActive():
            self._start_timer()

    def _start_timer(self) -> None:
        interval, self._batch_size = _SPEEDS[self._speed]
        self._timer_run_id = self.run_id
        self._timer.start(interval)

    def _target_reached(self) -> str | None:
        target = self._target
        if target.until is not None and self.snapshot.pc == target.until:
            return "Se alcanzó el PC solicitado."
        if target.instructions is not None and self.snapshot.step - target.start >= target.instructions:
            return "Se alcanzó el número de instrucciones."
        if target.deadline is not None and monotonic() >= target.deadline:
            return "Se alcanzó el tiempo límite."
        return None

    def _on_tick(self) -> None:
        if self._timer_run_id == self.run_id and self.state == State.RUNNING:
            self.run_batch(self._batch_size)

    def _stop_run(self, reason: str) -> None:
        self.run_id += 1
        self._timer.stop()
        target, self._target = self._target, None
        if target is not None:
            view = self.snapshot
            self.run_completed.emit(RunOutcome(view.step - target.start, view.pc, reason))

    def pause(self) -> CpuSnapshot:
        self._resume_input = False
        if self.state == State.RUNNING:
            self.state = State.PAUSED
            self._stop_run("Ejecución pausada.")
            self.changed.emit()
        return self.snapshot

    def stop(self) -> bool:
        if self.state not in (State.RUNNING, State.WAITING, State.PAUSED):
            return False
        self.pending_input = None
        self._resume_input = self._input_at_wb = False
        self.state = State.PAUSED
        self._stop_run("Ejecución detenida.")
        self.changed.emit()
        return True

    def reset(self) -> CpuSnapshot:
        self._stop_run("Se reinició la simulación.")
        self._clear_history()
        if self._cpu is not None:
            self._cpu = Cpu(self._cpu.program)
            self.state = State.READY
        else:
            self.state = State.DRAFT
        self.changed.emit()
        return self.snapshot

    def _clear_history(self) -> None:
        self._history.clear()
        self._word_undo.clear()
        self._history_cursor = None
        self._live_phase = self.phase_index = -1
        self.diagnostic = None
        self.limit_reached = False
        self._auto_steps = 0
        self.pending_input = None
        self._resume_input = self._input_at_wb = False
        self._published_step = 0
        if self._console:
            self.clear_console()

    def get_trace_history(self, last_n: int | None = None) -> tuple[StepTrace, ...]:
        if last_n is None:
            return tuple(self._history)
        start = 0 if self._history_cursor is None else len(self._history) - self._history_cursor - 1
        return tuple(reversed(tuple(islice(reversed(self._history), start, start + max(0, last_n)))))


class SimulationFacade:
    """Expone consultas sobre la sesión sin acceso a sus mutadores."""

    def __init__(self, session: SessionManager) -> None:
        self._session = session

    def get_compact_context(self) -> tuple[ProgramDraft, CpuSnapshot, StepTrace | None, Diagnostic | None]:
        return (self._session.draft, self._session.visible_snapshot,
                self._session.current_trace, self._session.diagnostic)

    def capture(self) -> SimulationView:
        """Lee una versión coherente del contexto en el hilo de la sesión."""
        draft, snapshot, trace, diagnostic = self.get_compact_context()
        session = self._session
        return SimulationView(draft, session.listing, snapshot, session.snapshot, trace, diagnostic,
                              session.visual_pc(), session.phase_index, session.state, self.get_trace_slice(8),
                              session.pending_input, session.revision)

    def console_output(self, count: int = 500) -> str:
        return self._session.console_output(count)

    def get_memory_slice(self, start: int, words: int, snapshot: CpuSnapshot | None = None) -> bytes:
        offset = start - DATA_BASE
        if start % 4 or words < 0 or offset < 0 or offset + words * 4 > DATA_SIZE:
            raise ValueError("Rango de memoria no alineado o fuera de 0x1000–0x13FF.")
        view = self._session.visible_snapshot if snapshot is None else snapshot
        return view.memory[offset:offset + words * 4]

    def get_trace_slice(self, last_n: int) -> tuple[StepTrace, ...]:
        return self._session.get_trace_history(last_n)

    @staticmethod
    def validate_draft(draft: ProgramDraft) -> AssemblyListing:
        return assembler.assemble(draft)
