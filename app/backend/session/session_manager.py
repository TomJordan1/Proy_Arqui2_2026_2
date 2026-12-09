"""Máquina de estados de sesión y ejecución cooperativa en el hilo de Qt."""
from collections import deque
from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import QObject, QTimer, Qt, Signal

from app.backend.contracts import (
    AUTOMATIC_LIMIT, DATA_BASE, DATA_SIZE, HISTORY_LIMIT, MAX_SOURCE_BYTES,
    AssemblyListing, BatchResult, CpuSnapshot, Diagnostic, InstructionSpec, Mnemonic, ParseResult,
    PhaseStepResult, PrepareResult, ProgramDraft, ProposalPreview, SavedProgram, SessionState as State,
    SimulationView, StepTrace, TileNode,
)
from app.backend.core import assembler
from app.backend.core.catalog import INSTRUCTION_CATALOG
from app.backend.core.cpu import Cpu, CpuFault
from app.backend.core.examples import EXAMPLES
from app.backend.storage.programs import ProgramRepository

_SPEEDS = {"Lento": (800, 1), "Normal": (380, 1), "Rápido": (16, 16)}


class DraftUndoStack:
    def __init__(self) -> None:
        self._drafts: deque[ProgramDraft] = deque(maxlen=30)

    def push(self, draft: ProgramDraft) -> None:
        self._drafts.append(draft)

    def pop(self) -> ProgramDraft | None:
        return self._drafts.pop() if self._drafts else None

    def clear(self) -> None:
        self._drafts.clear()

    def __bool__(self) -> bool:
        return bool(self._drafts)


class SessionManager(QObject):
    changed = Signal()

    def __init__(self, repository: ProgramRepository, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._repository = repository
        self.draft = ProgramDraft()
        self.listing = assembler.assemble(self.draft)
        self.state = State.DRAFT
        self.program_version = 0
        self._cpu: Cpu | None = None
        self._history: deque[StepTrace] = deque(maxlen=HISTORY_LIMIT)
        self._history_cursor: int | None = None
        self._live_phase = -1
        self.phase_index = -1
        self._undo = DraftUndoStack()
        self.diagnostic: Diagnostic | None = None
        self.limit_reached = False
        self._auto_steps = 0
        self.run_id = 0
        self._timer_run_id = -1
        self._batch_size = 1
        self._timer = QTimer(self, timerType=Qt.TimerType.PreciseTimer)
        self._timer.timeout.connect(self._on_tick)

    @property
    def snapshot(self) -> CpuSnapshot:
        return self._cpu.snapshot if self._cpu else CpuSnapshot(self.program_version)

    @property
    def visible_snapshot(self) -> CpuSnapshot:
        trace = self.current_trace
        return trace.snapshot if trace is not None else self.snapshot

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
        return bool(self._undo)

    @property
    def can_back(self) -> bool:
        return len(self._history) > 1 and self._history_cursor != 0

    @property
    def can_forward(self) -> bool:
        return self._history_cursor is not None and self._history_cursor < len(self._history) - 1

    @property
    def can_step(self) -> bool:
        return self.state != State.RUNNING and (self.state != State.FINISHED or self._live_phase < 3)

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
        clean = title.strip()[:80]
        if not clean:
            raise ValueError("El programa requiere un nombre.")
        draft = replace(self.draft, title=clean)
        saved = self._repository.save(draft, program_id)
        self.draft = draft
        return saved

    def delete_program(self, program_id: str) -> None:
        self._repository.delete(program_id)

    def set_draft(self, draft: ProgramDraft, record_undo: bool = False) -> AssemblyListing:
        if record_undo and self.draft != draft:
            self._undo.push(self.draft)
        self._stop_run()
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

    def accept_proposal(self, preview: ProposalPreview) -> bool:
        """Confirma una edición iniciada por la interfaz tras la decisión del usuario."""
        if self.state == State.RUNNING or preview.program_version != self.program_version:
            return False
        if not preview.tiles or preview.diagnostics or preview.mode not in ("append", "replace"):
            return False
        tiles = self.draft.tiles + preview.tiles if preview.mode == "append" else preview.tiles
        draft = replace(self.draft, tiles=tiles)
        if assembler.assemble(draft).diagnostics:
            return False
        self.set_draft(draft, record_undo=True)
        return True

    def prepare(self) -> PrepareResult:
        self._stop_run()
        self._clear_history()
        self.listing = assembler.assemble(self.draft)
        if self.listing.diagnostics:
            self._cpu = None
            self.state = State.ERROR
            self.diagnostic = self.listing.diagnostics[0]
        else:
            self._cpu = Cpu(assembler.Program(self.program_version, self.listing.rows))
            self.state = State.READY
        self.changed.emit()
        return PrepareResult(self.state, self.snapshot, self.listing)

    def _append_step(self) -> StepTrace | None:
        try:
            trace = self._cpu.step()
        except CpuFault as error:
            self.state = State.ERROR
            self.diagnostic = error.diagnostic
            return None
        if trace is not None:
            self._history.append(trace)
            self._history_cursor = None
        return trace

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
            if self._live_phase == 3 and self.state != State.ERROR and self.snapshot.pc == self._cpu.program.end_pc:
                self.state = State.FINISHED
            self.changed.emit()
        return PhaseStepResult(self.state, self.visible_snapshot, self.current_trace, self.phase_index,
                               self.diagnostic)

    def visual_pc(self) -> int:
        trace = self.current_trace
        if trace and 0 <= self.phase_index < 3:
            return trace.pc_before
        return self.visible_snapshot.pc

    def show_phase(self, index: int) -> None:
        if 0 <= index < 4 and self.current_trace is not None and self.state != State.RUNNING:
            self.phase_index = index
            self.changed.emit()

    def navigate_history(self, direction: int) -> None:
        if not self._history or self.state == State.RUNNING:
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
            count = min(max_steps, AUTOMATIC_LIMIT - self._auto_steps)
            for _ in range(count):
                trace = self._append_step()
                if trace is None:
                    if self.state != State.ERROR:
                        self.state = State.FINISHED
                    break
                steps += 1
                self._live_phase = self.phase_index = 3
                if trace.pc_after == self._cpu.program.end_pc:
                    self.state = State.FINISHED
                    break
            self._auto_steps += steps
            if self.state == State.RUNNING and self._auto_steps >= AUTOMATIC_LIMIT:
                self.state = State.PAUSED
                self.limit_reached = True
            if self.state != State.RUNNING:
                self._stop_run()
            self.changed.emit()
        return BatchResult(self.state, self.snapshot, steps, self.current_trace, self.diagnostic,
                           self.limit_reached)

    def start_run(self, speed: str) -> bool:
        interval, self._batch_size = _SPEEDS[speed]
        if self.state in (State.DRAFT, State.ERROR, State.FINISHED):
            self.prepare()
        if self.state not in (State.READY, State.PAUSED):
            return False
        self._stop_run()
        self._auto_steps = 0
        self.limit_reached = False
        self._history_cursor = None
        if self.current_trace is not None:
            self._live_phase = self.phase_index = 3
        self.state = State.RUNNING
        self._timer_run_id = self.run_id
        self._timer.start(interval)
        self.changed.emit()
        return True

    def _on_tick(self) -> None:
        if self._timer_run_id == self.run_id and self.state == State.RUNNING:
            self.run_batch(self._batch_size)

    def _stop_run(self) -> None:
        self.run_id += 1
        self._timer.stop()

    def pause(self) -> CpuSnapshot:
        if self.state == State.RUNNING:
            self._stop_run()
            self.state = State.PAUSED
            self.changed.emit()
        return self.snapshot

    def reset(self) -> CpuSnapshot:
        self._stop_run()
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
        self._history_cursor = None
        self._live_phase = self.phase_index = -1
        self.diagnostic = None
        self.limit_reached = False
        self._auto_steps = 0

    def get_trace_history(self) -> tuple[StepTrace, ...]:
        return tuple(self._history)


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
                              session.visual_pc(), session.phase_index, session.state, self.get_trace_slice(8))

    def get_memory_slice(self, start: int, words: int, snapshot: CpuSnapshot | None = None) -> bytes:
        offset = start - DATA_BASE
        if start % 4 or words < 0 or offset < 0 or offset + words * 4 > DATA_SIZE:
            raise ValueError("Rango de memoria no alineado o fuera de 0x1000–0x13FF.")
        view = self._session.visible_snapshot if snapshot is None else snapshot
        return view.memory[offset:offset + words * 4]

    def get_trace_slice(self, last_n: int) -> tuple[StepTrace, ...]:
        if last_n <= 0:
            return ()
        visible_step = self._session.visible_snapshot.step
        traces = tuple(trace for trace in self._session.get_trace_history()
                       if trace.snapshot.step <= visible_step)
        return traces[-last_n:]

    @staticmethod
    def validate_draft(draft: ProgramDraft) -> AssemblyListing:
        return assembler.assemble(draft)

    def step_simulator(self, mode: str = "phase", count: int = 1) -> SimulationView:
        """Avanza el simulador de forma controlada por fase o por instrucción."""
        if self._session.state == State.RUNNING:
            return self.capture()
        steps = max(1, min(4, int(count)))
        if mode == "instruction":
            for _ in range(steps):
                if self._session.state == State.FINISHED:
                    break
                for _phase in range(4):
                    if self._session.state in (State.FINISHED, State.ERROR):
                        break
                    self._session.step_phase()
                    if self._session.phase_index == 3 and self._session.snapshot.step > 0:
                        break
        else:
            for _ in range(steps):
                if self._session.state in (State.FINISHED, State.ERROR):
                    break
                self._session.step_phase()
        return self.capture()
