"""Importa fichas y resuelve símbolos en dos pasadas."""
import json
import re
from dataclasses import dataclass, field, replace

from app.backend.contracts import (
    AssemblyListing, DATA_BASE, DATA_SIZE, Diagnostic, Format, InstructionSpec, ListingRow, MAX_INSTRUCTIONS,
    MAX_SOURCE_BYTES, Mnemonic, Operand, ParseResult, ProgramDraft, TileNode, WORD_BYTES, WORD_MASK,
)
from app.backend.core.catalog import INSTRUCTION_CATALOG, default_tile
from app.backend.core.encoding import DecodedInstruction, decode, encode

_LABEL = re.compile(r"[A-Za-z_][A-Za-z_0-9.]*")
_REGISTER = re.compile(r"x([0-9]{1,2})", re.IGNORECASE)
_NUMBER = re.compile(r"[+-]?(?:0x[0-9a-f]+|[0-9]+)", re.IGNORECASE)
_INDIRECT = re.compile(r"([^()]+)\(\s*([a-z][a-z0-9]*)\s*\)", re.IGNORECASE)
_LABEL_PREFIX = re.compile(r"([A-Za-z_][A-Za-z_0-9.]*)\s*:\s*")
_COMMENT = re.compile(r'("(?:[^"\\]|\\.)*")|(#.*$)')
_ABI_REGISTERS = {name: number for number, name in enumerate((
    "zero", "ra", "sp", "gp", "tp", "t0", "t1", "t2", "s0", "s1",
    "a0", "a1", "a2", "a3", "a4", "a5", "a6", "a7", "s2", "s3",
    "s4", "s5", "s6", "s7", "s8", "s9", "s10", "s11", "t3", "t4", "t5", "t6",
))}
_ABI_REGISTERS["fp"] = 8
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
    initial_data: bytes = b""
    decoded: tuple[DecodedInstruction | ValueError | None, ...] = field(init=False, repr=False, compare=False)
    end_pc: int = field(init=False)

    def __post_init__(self) -> None:
        if not isinstance(self.initial_data, bytes) or len(self.initial_data) > DATA_SIZE:
            raise ValueError("La imagen inicial de DMEM debe contener hasta 1024 bytes.")
        object.__setattr__(self, "decoded", tuple(_try_decode(row.word) for row in self.rows))
        object.__setattr__(self, "end_pc", len(self.rows) * WORD_BYTES)


def new_tile(mnemonic: Mnemonic, target: str = "") -> TileNode:
    return TileNode(mnemonic, target=target, **default_tile(mnemonic))


def parse_immediate(text: str) -> int:
    if not _NUMBER.fullmatch(text):
        raise ValueError("Usa un entero decimal o hexadecimal (0x…).")
    return int(text, 16 if "x" in text.lower() else 10)


def _assembly_text(tile: TileNode, spec: InstructionSpec) -> str:
    if not spec.operands:
        return tile.mnemonic.value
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
        return (Diagnostic("E_MNEMONIC", "El mnemónico no pertenece al catálogo de TIKU."),)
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
    if not isinstance(draft.data, bytes) or len(draft.data) > DATA_SIZE:
        return AssemblyListing((), (Diagnostic("E_DATA_SIZE", "La sección de datos supera 1 KiB."),))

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


def _register(text: str) -> int:
    if text.casefold() in _ABI_REGISTERS:
        return _ABI_REGISTERS[text.casefold()]
    match = _REGISTER.fullmatch(text)
    if match is None or int(match[1]) > 31:
        raise ValueError(f"Registro inválido «{text}». Usa x0 a x31 o su nombre ABI.")
    return int(match[1])


def _parse_operands(spec: InstructionSpec, arguments: str) -> dict:
    parts = [part.strip() for part in arguments.split(",")] if arguments else []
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
            fields[role.value] = _register(text)
        elif role == Operand.IMM:
            fields[role.value] = parse_immediate(text)
        else:
            fields[role.value] = text
    return fields


def _load_immediate(reg: int, value: int, *, pair: bool = False) -> tuple[TileNode, ...]:
    if not -(1 << 31) <= value <= WORD_MASK:
        raise ValueError("La constante debe caber en una palabra de 32 bits.")
    if not pair and -2048 <= value <= 2047:
        return (TileNode(Mnemonic.ADDI, rd=reg, rs1=0, imm=value),)
    low = ((value + 2048) & 4095) - 2048
    high = ((value - low) >> 12) & 0xFFFFF
    upper = TileNode(Mnemonic.LUI, rd=reg, imm=high)
    return (upper, TileNode(Mnemonic.ADDI, rd=reg, rs1=reg, imm=low)) if low or pair else (upper,)


def _data_bytes(directive: str, arguments: str, remaining: int, offset: int) -> bytes:
    if directive in (".asciz", ".asciiz", ".string", ".ascii"):
        if not arguments.startswith('"'):
            raise ValueError("Escribe la cadena entre comillas dobles.")
        payload = json.loads(arguments).encode("utf-8")
        return payload if directive == ".ascii" else payload + b"\0"
    if directive == ".space":
        count = parse_immediate(arguments)
        if not 0 <= count <= remaining:
            raise ValueError("La reserva debe caber en los 1024 bytes de DMEM.")
        return bytes(count)
    if directive == ".align":
        power = parse_immediate(arguments)
        if not 0 <= power <= 10:
            raise ValueError("La potencia de alineación debe estar entre 0 y 10.")
        return bytes((-offset) % (1 << power))
    if directive in (".byte", ".word"):
        size = 1 if directive == ".byte" else WORD_BYTES
        mask = (1 << (size * 8)) - 1
        fields = arguments.split(",")
        if len(fields) * size > remaining:
            raise ValueError("La sección de datos debe caber en DMEM.")
        result = bytearray()
        for field in fields:
            value = parse_immediate(field.strip())
            if not -(1 << (size * 8 - 1)) <= value <= mask:
                raise ValueError("El valor queda fuera del tamaño de la directiva.")
            result.extend((value & mask).to_bytes(size, "little"))
        return bytes(result)
    raise ValueError(f"Directiva de datos no admitida «{directive}».")


def parse_assembly_to_draft(source_text: str, title: str = "Importado", *, base: ProgramDraft | None = None) -> ParseResult:
    # El archivo también se limita por longitud antes de leerlo desde el disco.
    if len(source_text.encode("utf-8", errors="surrogatepass")) > MAX_SOURCE_BYTES:
        return ParseResult(None, (Diagnostic("E_FILE_SIZE", "El archivo supera 64 KiB."),))
    tiles = list(base.tiles) if base else []
    lines = [row.line for row in assemble(base).rows] if base else []
    pending: list[str] = []
    label_line: int | None = None
    section = ".text"
    data = bytearray(base.data) if base else bytearray()
    symbols = {label: index * WORD_BYTES for index, tile in enumerate(tiles) for label in tile.labels}
    addresses: list[tuple[int, str, int, int]] = []

    def error(code: str, message: str, line: int | None, column: int = 1) -> ParseResult:
        return ParseResult(None, (Diagnostic(code, message, line, column),))

    for number, raw in enumerate(source_text.removeprefix("\ufeff").splitlines(), 1):
        code = _COMMENT.sub(lambda match: match[1] or "", raw).strip()
        while label := _LABEL_PREFIX.match(code):
            name = label[1]
            if name in symbols:
                return error("E_DUPLICATE_LABEL", f"La etiqueta «{name}» ya existe.", number)
            symbols[name] = DATA_BASE + len(data) if section == ".data" else len(tiles) * WORD_BYTES
            if section == ".text":
                if not pending:
                    label_line = number
                pending.append(name)
            code = code[label.end():]
        if not code:
            continue
        if re.match(r"[^\" ]+:", code):
            return error("E_LABEL", "Etiqueta inválida.", number)
        pieces = code.split(maxsplit=1)
        name = pieces[0].lower()
        arguments = pieces[1].strip() if len(pieces) > 1 else ""
        column = raw.lower().find(name) + 1
        if name in (".text", ".data") and not arguments:
            if pending and name != section:
                return error("E_DANGLING_LABEL", "La etiqueta requiere una instrucción.", label_line)
            section = name
            continue
        if name in (".globl", ".global") and _LABEL.fullmatch(arguments):
            continue
        if section == ".data":
            try:
                payload = _data_bytes(name, arguments, DATA_SIZE - len(data), len(data))
            except (ValueError, UnicodeError) as exc:
                return error("E_DATA", str(exc), number, column)
            if len(data) + len(payload) > DATA_SIZE:
                return error("E_DATA_SIZE", "La sección de datos supera 1 KiB.", number, column)
            data.extend(payload)
            continue

        spec = INSTRUCTION_CATALOG.get(name)
        try:
            if spec is not None:
                expansion = (TileNode(spec.mnemonic, **_parse_operands(spec, arguments)),)
            elif name in ("li", "la", "mv") and arguments.count(",") == 1:
                rd, operand = (value.strip() for value in arguments.split(","))
                reg = _register(rd)
                if name == "la":
                    if not _LABEL.fullmatch(operand):
                        raise ValueError("Se esperaba una etiqueta de datos o de texto.")
                    addresses.append((len(tiles), operand, number, column))
                    expansion = _load_immediate(reg, 0, pair=True)
                elif name == "mv":
                    expansion = (TileNode(Mnemonic.ADDI, rd=reg, rs1=_register(operand), imm=0),)
                else:
                    expansion = _load_immediate(reg, parse_immediate(operand))
            elif name == "j" and _LABEL.fullmatch(arguments):
                expansion = (TileNode(Mnemonic.JAL, rd=0, target=arguments),)
            elif name == "nop" and not arguments:
                expansion = (TileNode(Mnemonic.ADDI, rd=0, rs1=0, imm=0),)
            elif name == "ret" and not arguments:
                expansion = (TileNode(Mnemonic.JALR, rd=0, rs1=1, imm=0),)
            else:
                return error("E_MNEMONIC", f"Instrucción o directiva «{name}» no admitida.", number, column)
        except ValueError as exc:
            return error("E_OPERAND", str(exc), number, column + len(name) + 1)
        if len(tiles) + len(expansion) > MAX_INSTRUCTIONS:
            return error("E_PROGRAM_SIZE", "El límite es de 256 instrucciones reales.", number)
        tiles.extend((replace(expansion[0], labels=tuple(pending)), *expansion[1:]))
        lines.extend([number] * len(expansion))
        pending.clear()
    if pending:
        return error("E_DANGLING_LABEL", "La etiqueta requiere una instrucción.", label_line)
    for index, target, number, column in addresses:
        if target not in symbols:
            return error("E_TARGET", f"Etiqueta «{target}» no definida.", number, column)
        upper, lower = _load_immediate(tiles[index].rd, symbols[target], pair=True)
        tiles[index:index + 2] = (replace(upper, labels=tiles[index].labels), lower)
    draft = ProgramDraft(title=title.strip()[:80] or "Importado", tiles=tuple(tiles), data=bytes(data))
    listing = assemble(draft, tuple(lines))
    return ParseResult(None if listing.diagnostics else draft, listing.diagnostics)
