"""Importa fichas y resuelve símbolos en dos pasadas."""
import re
from dataclasses import dataclass, field, replace

from app.backend.contracts import (
    AssemblyListing, Diagnostic, Format, InstructionSpec, ListingRow, MAX_INSTRUCTIONS,
    MAX_SOURCE_BYTES, Mnemonic, Operand, ParseResult, ProgramDraft, TileNode, WORD_BYTES,
)
from app.backend.core.catalog import INSTRUCTION_CATALOG, default_tile
from app.backend.core.encoding import DecodedInstruction, decode, encode

_LABEL = re.compile(r"[A-Za-z_][A-Za-z_0-9.]*")
_REGISTER = re.compile(r"x([0-9]{1,2})", re.IGNORECASE)
_NUMBER = re.compile(r"[+-]?(?:0x[0-9a-f]+|[0-9]+)", re.IGNORECASE)
_INDIRECT = re.compile(r"([^()]+)\(\s*(x[0-9]{1,2})\s*\)", re.IGNORECASE)
_REGISTER_ROLES = (Operand.RD, Operand.RS1, Operand.RS2)
_OFFSET_LIMITS = {Format.B: (-4096, 4094), Format.J: (-1048576, 1048574)}


def _try_decode(word: int | None) -> DecodedInstruction | ValueError | None:
    if word is None:
        return None
    try:
        return decode(word)
    except ValueError as error:
        return error


@dataclass(frozen=True, slots=True)
class Program:
    version: int
    rows: tuple[ListingRow, ...]
    decoded: tuple[DecodedInstruction | ValueError | None, ...] = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "decoded", tuple(_try_decode(row.word) for row in self.rows))

    @property
    def end_pc(self) -> int:
        return len(self.rows) * WORD_BYTES


def new_tile(mnemonic: Mnemonic, target: str = "") -> TileNode:
    return TileNode(mnemonic, target=target, **default_tile(mnemonic))


def parse_immediate(text: str) -> int:
    if not _NUMBER.fullmatch(text):
        raise ValueError("Usa un entero decimal o hexadecimal (0x…).")
    return int(text, 16 if "x" in text.lower() else 10)


def _assembly_text(tile: TileNode, spec: InstructionSpec) -> str:
    values = []
    for role in spec.operands:
        value = getattr(tile, role.value)
        if value is None or value == "":
            values.append("?")
        elif role in _REGISTER_ROLES:
            values.append(f"x{value}")
        elif role == Operand.IMM and spec.format == Format.U and value >= 0:
            values.append(f"0x{value:X}")
        else:
            values.append(str(value))
    operands = f"{values[0]}, {values[1]}({values[2]})" if spec.indirect else ", ".join(values)
    return f"{tile.mnemonic.value} {operands}"


def validate_tile(tile: TileNode, labels: set[str]) -> tuple[Diagnostic, ...]:
    spec = INSTRUCTION_CATALOG.get(tile.mnemonic)
    if spec is None:
        return (Diagnostic("E_MNEMONIC", "El mnemónico no pertenece a las 18 instrucciones."),)
    diagnostics = []
    for label in tile.labels:
        if not _LABEL.fullmatch(label):
            diagnostics.append(Diagnostic("E_LABEL", f"Etiqueta inválida: «{label}»."))
    for role in spec.operands:
        value = getattr(tile, role.value)
        if role in _REGISTER_ROLES and (type(value) is not int or not 0 <= value <= 31):
            diagnostics.append(Diagnostic("E_REGISTER", f"{role} debe ser un registro entre x0 y x31."))
        if role == Operand.IMM and spec.immediate_range:
            low, high = spec.immediate_range
            if type(value) is not int or not low <= value <= high:
                diagnostics.append(Diagnostic("E_IMMEDIATE", f"El inmediato debe estar entre {low} y {high}."))
        if role == Operand.TARGET and value not in labels:
            message = f"Etiqueta «{value}» no definida." if value else "Selecciona una etiqueta de destino."
            diagnostics.append(Diagnostic("E_TARGET", message))
    return tuple(diagnostics)


def assemble(draft: ProgramDraft, source_lines: tuple[int, ...] = ()) -> AssemblyListing:
    """Asocia símbolos a PC y luego valida y codifica cada ficha."""
    if not draft.tiles:
        return AssemblyListing((), (Diagnostic("E_EMPTY", "El programa está vacío. Añade una instrucción."),))
    if len(draft.tiles) > MAX_INSTRUCTIONS:
        return AssemblyListing((), (Diagnostic("E_PROGRAM_SIZE", "El límite es de 256 instrucciones."),))

    symbols: dict[str, int] = {}
    invalid_labels: dict[int, list[Diagnostic]] = {}
    for index, tile in enumerate(draft.tiles):
        for label in tile.labels:
            if label in symbols:
                invalid_labels.setdefault(index, []).append(
                    Diagnostic("E_DUPLICATE_LABEL", f"La etiqueta «{label}» ya existe."))
            else:
                symbols[label] = index * WORD_BYTES

    rows = []
    diagnostics = []
    line = 0
    labels = set(symbols)
    for index, tile in enumerate(draft.tiles):
        pc = index * WORD_BYTES
        line = source_lines[index] if source_lines else line + len(tile.labels) + 1
        spec = INSTRUCTION_CATALOG.get(tile.mnemonic)
        errors = [*invalid_labels.get(index, ()), *validate_tile(tile, labels)]
        offset = 0
        if spec is not None and spec.format in _OFFSET_LIMITS and tile.target in symbols:
            offset = symbols[tile.target] - pc
            low, high = _OFFSET_LIMITS[spec.format]
            if not low <= offset <= high or offset % WORD_BYTES:
                errors.append(Diagnostic("E_OFFSET", "El desplazamiento de salto es inválido."))
        diagnostics.extend(replace(item, line=line, tile_index=index, pc=pc) for item in errors)
        word = encode(tile, spec, offset) if spec is not None and not errors else None
        text = _assembly_text(tile, spec) if spec is not None else str(tile.mnemonic)
        rows.append(ListingRow(pc, line, text, word, tile.labels))
    return AssemblyListing(tuple(rows), tuple(diagnostics))


def _parse_operands(spec: InstructionSpec, arguments: str) -> dict:
    parts = [part.strip() for part in arguments.split(",")]
    if spec.indirect:
        addressing = _INDIRECT.fullmatch(parts[1]) if len(parts) == 2 else None
        if not addressing:
            raise ValueError(f"Se esperaba «{spec.mnemonic} {spec.syntax}».")
        parts = [parts[0], addressing[1].strip(), addressing[2]]
    if len(parts) != len(spec.operands) or not all(parts):
        raise ValueError(f"Se esperaba «{spec.mnemonic} {spec.syntax}».")
    fields = {}
    for role, text in zip(spec.operands, parts, strict=True):
        if role in _REGISTER_ROLES:
            match = _REGISTER.fullmatch(text)
            if match is None or int(match[1]) > 31:
                raise ValueError(f"Registro inválido «{text}». Usa x0 a x31.")
            fields[role.value] = int(match[1])
        elif role == Operand.IMM:
            fields[role.value] = parse_immediate(text)
        else:
            fields[role.value] = text
    return fields


def parse_assembly_to_draft(source_text: str, title: str = "Importado") -> ParseResult:
    # El archivo también se limita por longitud antes de leerlo desde el disco.
    if len(source_text.encode("utf-8", errors="surrogatepass")) > MAX_SOURCE_BYTES:
        return ParseResult(None, (Diagnostic("E_FILE_SIZE", "El archivo supera 64 KiB."),))
    tiles = []
    lines = []
    pending: list[str] = []
    label_line = None
    for number, raw in enumerate(source_text.removeprefix("\ufeff").splitlines(), 1):
        code = raw.split("#", 1)[0].strip()
        if not code:
            continue
        while ":" in code:
            raw_label, code = code.split(":", 1)
            label, code = raw_label.strip(), code.strip()
            if not _LABEL.fullmatch(label):
                return ParseResult(None, (Diagnostic("E_LABEL", f"Etiqueta inválida «{label}».", number, 1),))
            if not pending:
                label_line = number
            pending.append(label)
        if not code:
            continue
        if len(tiles) >= MAX_INSTRUCTIONS:
            return ParseResult(None, (Diagnostic("E_PROGRAM_SIZE", "El límite es de 256 instrucciones.", number),))
        pieces = code.split(maxsplit=1)
        name = pieces[0]
        column = raw.find(name) + 1
        spec = INSTRUCTION_CATALOG.get(name.lower())
        if spec is None:
            diagnostic = Diagnostic("E_MNEMONIC", f"Mnemónico «{name}» fuera de las 18 RV32I.", number, column)
            return ParseResult(None, (diagnostic,))
        try:
            fields = _parse_operands(spec, pieces[1] if len(pieces) == 2 else "")
        except ValueError as error:
            diagnostic = Diagnostic("E_OPERAND", str(error), number, column + len(name) + 1)
            return ParseResult(None, (diagnostic,))
        tiles.append(TileNode(spec.mnemonic, labels=tuple(pending), **fields))
        lines.append(number)
        pending.clear()
    if pending:
        return ParseResult(None, (Diagnostic("E_DANGLING_LABEL", "La etiqueta requiere una instrucción.", label_line),))
    draft = ProgramDraft(title=title.strip()[:80] or "Importado", tiles=tuple(tiles))
    listing = assemble(draft, tuple(lines))
    return ParseResult(None if listing.diagnostics else draft, listing.diagnostics)
