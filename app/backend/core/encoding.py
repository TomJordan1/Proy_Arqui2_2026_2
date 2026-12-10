"""Empaquetado y decodificación de las palabras RV32I."""
from dataclasses import dataclass

from app.backend.contracts import Format, InstructionSpec, TileNode, WORD_MASK
from app.backend.core.catalog import INSTRUCTION_CATALOG

_DECODERS = {
    (spec.opcode, spec.funct3, spec.funct7): spec
    for spec in INSTRUCTION_CATALOG.values()
}


def sign_extend(value: int, width: int) -> int:
    sign = 1 << (width - 1)
    return (value ^ sign) - sign


def encode(tile: TileNode, spec: InstructionSpec, offset: int = 0) -> int:
    common = spec.opcode | ((spec.funct3 or 0) << 12)
    rd = (tile.rd or 0) << 7
    rs1 = (tile.rs1 or 0) << 15
    rs2 = (tile.rs2 or 0) << 20
    imm = tile.imm or 0
    match spec.format:
        case Format.R:
            return common | rd | rs1 | rs2 | ((spec.funct7 or 0) << 25)
        case Format.I:
            return common | rd | rs1 | ((imm & 0xFFF) << 20)
        case Format.S:
            return common | rs1 | rs2 | ((imm & 0x1F) << 7) | ((imm & 0xFE0) << 20)
        case Format.B:
            return (common | rs1 | rs2 | ((offset & 0x800) >> 4)
                    | ((offset & 0x1E) << 7) | ((offset & 0x7E0) << 20)
                    | ((offset & 0x1000) << 19))
        case Format.U:
            return spec.opcode | rd | (imm << 12)
        case Format.J:
            return (spec.opcode | rd | (offset & 0xFF000) | ((offset & 0x800) << 9)
                    | ((offset & 0x7FE) << 20) | ((offset & 0x100000) << 11))
        case Format.SYSTEM:
            return spec.opcode
    raise ValueError(f"Formato desconocido: {spec.format}")


@dataclass(frozen=True, slots=True)
class DecodedInstruction:
    spec: InstructionSpec
    rd: int | None
    rs1: int | None
    rs2: int | None
    immediate: int | None


def decode(word: int) -> DecodedInstruction:
    if not 0 <= word <= WORD_MASK:
        raise ValueError("La instrucción debe ocupar 32 bits.")
    opcode = word & 0x7F
    funct3 = (word >> 12) & 7
    funct7 = word >> 25
    spec = (_DECODERS.get((opcode, funct3, funct7)) or _DECODERS.get((opcode, funct3, None))
            or _DECODERS.get((opcode, None, None)))
    if spec is None:
        raise ValueError(f"Palabra de instrucción fuera del catálogo: 0x{word:08X}.")
    if spec.format == Format.SYSTEM:
        if word != spec.opcode:
            raise ValueError(f"Palabra de sistema fuera del catálogo: 0x{word:08X}.")
        return DecodedInstruction(spec, None, None, None, None)
    rd = (word >> 7) & 31
    rs1 = (word >> 15) & 31
    rs2 = (word >> 20) & 31
    match spec.format:
        case Format.R:
            return DecodedInstruction(spec, rd, rs1, rs2, None)
        case Format.I:
            return DecodedInstruction(spec, rd, rs1, None, sign_extend(word >> 20, 12))
        case Format.S:
            imm = (funct7 << 5) | rd
            return DecodedInstruction(spec, None, rs1, rs2, sign_extend(imm, 12))
        case Format.B:
            offset = ((word >> 31) << 12) | (((word >> 7) & 1) << 11)
            offset |= (funct7 & 0x3F) << 5 | (rd & 0x1E)
            return DecodedInstruction(spec, None, rs1, rs2, sign_extend(offset, 13))
        case Format.U:
            return DecodedInstruction(spec, rd, None, None, word >> 12)
        case Format.J:
            offset = ((word >> 31) << 20) | (word & 0xFF000)
            offset |= (((word >> 20) & 1) << 11) | ((word >> 20) & 0x7FE)
            return DecodedInstruction(spec, rd, None, None, sign_extend(offset, 21))
    raise ValueError(f"Formato desconocido: {spec.format}")
