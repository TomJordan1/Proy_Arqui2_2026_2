"""Valores compartidos por el motor, la sesión y la interfaz."""
from dataclasses import dataclass
from enum import StrEnum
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


class Format(StrEnum):
    R = "R"
    I = "I"
    S = "S"
    B = "B"
    U = "U"
    J = "J"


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


@dataclass(frozen=True, slots=True)
class StepTrace:
    pc_before: int
    pc_after: int
    instruction: ListingRow
    signals: ControlSignals
    reg_change: tuple[int, int, int] | None
    mem_access: MemoryAccess | None
    phases: tuple[PhaseTrace, ...]
    guide: tuple[PhaseGuideEntry, ...]
    component_notes: Mapping[BlockId, str]
    snapshot: CpuSnapshot
    alu_operation: str
    alu_inputs: tuple[int, ...]
    alu_result: int | None
    branch_target: int | None = None
    branch_taken: bool | None = None
    x0_discarded: bool = False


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


@dataclass(frozen=True, slots=True)
class ProposalPreview:
    mode: Literal["append", "replace"]
    tiles: tuple[TileNode, ...]
    explanation_es: str
    diagnostics: tuple[Diagnostic, ...]
    program_version: int
    rows: tuple[ListingRow, ...]


class TutorStatus(StrEnum):
    UNCONFIGURED = "Sin configurar"
    CONFIGURED = "Clave configurada"
    CONNECTED = "Conectado"
    BUSY = "Procesando"
    OFFLINE = "Sin conexión"
    ERROR = "Error"


@dataclass(frozen=True, slots=True)
class TutorMessage:
    source: Literal["Tú", "DeepSeek", "Referencia local", "TIKU"]
    text: str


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
