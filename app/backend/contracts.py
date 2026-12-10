"""Valores compartidos por el motor, la sesión y la interfaz."""
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import StrEnum
from types import MappingProxyType
from typing import Literal, Mapping

WORD_BYTES = 4
WORD_MASK = 0xFFFFFFFF
DATA_BASE = 0x1000
DATA_SIZE = 1024
MAX_INSTRUCTIONS = 256
MAX_SOURCE_BYTES = 64 * 1024
AUTOMATIC_LIMIT = 10_000
HISTORY_LIMIT = 256


class Mnemonic(StrEnum):
    ADD = "add"
    SUB = "sub"
    AND = "and"
    OR = "or"
    XOR = "xor"
    SLL = "sll"
    SRL = "srl"
    SLT = "slt"
    ADDI = "addi"
    ANDI = "andi"
    ORI = "ori"
    LW = "lw"
    JALR = "jalr"
    SW = "sw"
    BEQ = "beq"
    BNE = "bne"
    LUI = "lui"
    JAL = "jal"
    ECALL = "ecall"


class Format(StrEnum):
    R = "R"
    I = "I"
    S = "S"
    B = "B"
    U = "U"
    J = "J"
    SYSTEM = "SYS"


class Family(StrEnum):
    ARITHMETIC = "Aritmética"
    LOGIC = "Lógica"
    SHIFT = "Desplaz. y comp."
    MEMORY = "Memoria y const."
    FLOW = "Control de flujo"


class Operand(StrEnum):
    RD = "rd"
    RS1 = "rs1"
    RS2 = "rs2"
    IMM = "imm"
    TARGET = "target"


class BlockId(StrEnum):
    MUXPC = "MUXPC"
    PC = "PC"
    IMEM = "IMEM"
    CONTROL = "CONTROL"
    REGFILE = "REGFILE"
    ALU = "ALU"
    DMEM = "DMEM"
    MUXWB = "MUXWB"


class SessionState(StrEnum):
    DRAFT = "Borrador"
    READY = "Preparado"
    RUNNING = "En ejecución"
    PAUSED = "En pausa"
    WAITING = "Esperando entrada"
    FINISHED = "Finalizado"
    ERROR = "Error"


@dataclass(frozen=True, slots=True)
class InstructionSpec:
    mnemonic: Mnemonic
    format: Format
    family: Family
    opcode: int
    funct3: int | None
    funct7: int | None
    operands: tuple[Operand, ...]
    syntax: str
    description: str
    indirect: bool = False
    immediate_range: tuple[int, int] | None = None


@dataclass(frozen=True, slots=True)
class TileNode:
    mnemonic: Mnemonic
    rd: int | None = None
    rs1: int | None = None
    rs2: int | None = None
    imm: int | None = None
    target: str = ""
    labels: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class ProgramDraft:
    title: str = "Sin título"
    tiles: tuple[TileNode, ...] = ()
    data: bytes = b""


@dataclass(frozen=True, slots=True)
class Diagnostic:
    code: str
    message: str
    line: int | None = None
    column: int | None = None
    tile_index: int | None = None
    pc: int | None = None
    address: int | None = None


@dataclass(frozen=True, slots=True)
class ParseResult:
    draft: ProgramDraft | None
    diagnostics: tuple[Diagnostic, ...] = ()


@dataclass(frozen=True, slots=True)
class ListingRow:
    pc: int
    line: int
    assembly: str
    word: int | None
    labels: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class AssemblyListing:
    rows: tuple[ListingRow, ...]
    diagnostics: tuple[Diagnostic, ...] = ()


@dataclass(frozen=True, slots=True)
class ControlSignals:
    reg_write: bool = False
    mem_read: bool = False
    mem_write: bool = False
    branch_jump: bool = False


@dataclass(frozen=True, slots=True)
class BusTransfer:
    bus_id: str
    label: str
    role: Literal["data", "ctrl", "alu", "mem"]
    target_block: BlockId
    hop: int
    sound_kind: Literal["addr", "ctrl", "op1", "op2", "mem", "wb", "branch"]


@dataclass(frozen=True, slots=True)
class PhaseGuideEntry:
    code: Literal["IF", "ID", "EX", "WB"]
    label: str
    body_es: str
    tip_es: str
    accent: str


@dataclass(frozen=True, slots=True)
class PhaseTrace:
    phase_index: int
    active_blocks: tuple[BlockId, ...]
    active_buses: tuple[str, ...]
    packets: tuple[BusTransfer, ...]
    explanation_es: str


@dataclass(frozen=True, slots=True)
class MemoryAccess:
    address: int
    write: bool
    before: int
    value: int


@dataclass(frozen=True, slots=True)
class CpuSnapshot:
    program_version: int
    step: int = 0
    pc: int = 0
    registers: tuple[int, ...] = (0,) * 32
    memory: bytes = bytes(DATA_SIZE)
    used_registers: frozenset[int] = frozenset({0})
    halted: bool = False


@dataclass(frozen=True, slots=True)
class ConsoleRequest:
    service: int
    pc: int
    address: int = 0
    capacity: int = 0

    @property
    def prompt(self) -> str:
        if self.service == 8:
            return f"Escribe una cadena. El búfer admite {self.capacity} bytes incluido el terminador."
        return "Escribe un entero de 32 bits." if self.service == 5 else "Escribe un carácter."


@dataclass(frozen=True, slots=True)
class ConsoleEffect:
    service: int
    summary: str
    output: str | None = None
    entered: str | None = None
    address: int | None = None
    size: int = 0


@dataclass(frozen=True, slots=True)
class ConsoleEntry:
    kind: Literal["output", "input", "error", "exit"]
    text: str


_EMPTY_NOTES: Mapping[BlockId, str] = MappingProxyType({})
_DetailsTuple = tuple[tuple[PhaseTrace, ...], tuple[PhaseGuideEntry, ...], Mapping[BlockId, str]]


@dataclass(frozen=True, slots=True)
class StepTrace:
    pc_before: int
    pc_after: int
    instruction: ListingRow
    signals: ControlSignals
    reg_change: tuple[int, int, int] | None
    mem_access: MemoryAccess | None
    snapshot: CpuSnapshot
    alu_operation: str
    alu_inputs: tuple[int, ...]
    alu_result: int | None
    branch_target: int | None = None
    branch_taken: bool | None = None
    x0_discarded: bool = False
    console: ConsoleEffect | None = None
    _phases: tuple[PhaseTrace, ...] | None = field(default=None, repr=False, compare=False)
    _guide: tuple[PhaseGuideEntry, ...] | None = field(default=None, repr=False, compare=False)
    _component_notes: Mapping[BlockId, str] | None = field(default=None, repr=False, compare=False)
    _details_factory: Callable[[], _DetailsTuple] | None = field(default=None, repr=False, compare=False)

    def _ensure_details(self) -> None:
        if self._phases is None:
            if self._details_factory is not None:
                phases, guide, notes = self._details_factory()
                object.__setattr__(self, "_details_factory", None)
            else:
                phases, guide, notes = (), (), _EMPTY_NOTES
            object.__setattr__(self, "_phases", phases)
            object.__setattr__(self, "_guide", guide)
            object.__setattr__(self, "_component_notes", notes)

    @property
    def phases(self) -> tuple[PhaseTrace, ...]:
        self._ensure_details()
        return self._phases  # type: ignore[return-value]

    @property
    def guide(self) -> tuple[PhaseGuideEntry, ...]:
        self._ensure_details()
        return self._guide  # type: ignore[return-value]

    @property
    def component_notes(self) -> Mapping[BlockId, str]:
        self._ensure_details()
        return self._component_notes  # type: ignore[return-value]


@dataclass(frozen=True, slots=True)
class PrepareResult:
    state: SessionState
    snapshot: CpuSnapshot
    listing: AssemblyListing


@dataclass(frozen=True, slots=True)
class PhaseStepResult:
    state: SessionState
    snapshot: CpuSnapshot
    trace: StepTrace | None
    phase_index: int
    diagnostic: Diagnostic | None = None


@dataclass(frozen=True, slots=True)
class BatchResult:
    state: SessionState
    snapshot: CpuSnapshot
    steps: int
    trace: StepTrace | None
    diagnostic: Diagnostic | None = None
    limit_reached: bool = False


@dataclass(frozen=True, slots=True)
class RunOutcome:
    steps: int
    pc: int
    reason: str


@dataclass(frozen=True, slots=True)
class SavedProgram:
    program_id: str
    draft: ProgramDraft


@dataclass(frozen=True, slots=True)
class SimulationView:
    draft: ProgramDraft
    listing: AssemblyListing
    snapshot: CpuSnapshot
    confirmed: CpuSnapshot
    trace: StepTrace | None
    diagnostic: Diagnostic | None
    visual_pc: int
    phase_index: int
    state: SessionState
    history: tuple[StepTrace, ...]
    pending_input: ConsoleRequest | None = None
    revision: int = 0


@dataclass(frozen=True, slots=True)
class ProposalPreview:
    mode: Literal["append", "replace"]
    tiles: tuple[TileNode, ...]
    explanation_es: str
    diagnostics: tuple[Diagnostic, ...]
    program_version: int
    rows: tuple[ListingRow, ...]
    data: bytes | None = None
    revision: int | None = None
    source: str | None = None

    @property
    def assembly_text(self) -> str:
        if self.source and self.source.strip():
            return self.source.strip()
        lines = []
        for row in self.rows:
            for label in row.labels:
                lines.append(f"{label}:")
            lines.append(row.assembly)
        return "\n".join(lines)


class TutorStatus(StrEnum):
    UNCONFIGURED = "Sin configurar"
    CONFIGURED = "Clave configurada"
    CONNECTED = "Conectado"
    BUSY = "Procesando"
    OFFLINE = "Sin conexión"
    ERROR = "Error"


@dataclass(frozen=True, slots=True)
class TutorMessage:
    source: Literal["Tú", "TukiTuki AI", "Referencia local", "TIKU"]
    text: str
    contextual: bool = False


@dataclass(frozen=True, slots=True)
class ExerciseGoal:
    kind: Literal["register", "memory"]
    location: int
    value: int


@dataclass(frozen=True, slots=True)
class TutorExercise:
    title: str
    statement: str
    goals: tuple[ExerciseGoal, ...]
