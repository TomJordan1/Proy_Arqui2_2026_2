"""Codificaciones de las instrucciones RV32I y de la llamada al entorno educativo."""
from app.backend.contracts import Family, Format, InstructionSpec, Mnemonic, Operand

RD, RS1, RS2, IMM, TARGET = Operand
SIGNED_12 = (-2048, 2047)


def _r(mnemonic: Mnemonic, family: Family, funct3: int, description: str,
       funct7: int = 0) -> InstructionSpec:
    return InstructionSpec(mnemonic, Format.R, family, 0x33, funct3, funct7,
                           (RD, RS1, RS2), "rd, rs1, rs2", description)


def _i(mnemonic: Mnemonic, family: Family, opcode: int, funct3: int,
       description: str, indirect: bool = False) -> InstructionSpec:
    operands = (RD, IMM, RS1) if indirect else (RD, RS1, IMM)
    syntax = "rd, imm(rs1)" if indirect else "rd, rs1, imm"
    return InstructionSpec(mnemonic, Format.I, family, opcode, funct3, None,
                           operands, syntax, description, indirect, SIGNED_12)


INSTRUCTION_CATALOG: dict[Mnemonic, InstructionSpec] = {
    spec.mnemonic: spec for spec in (
        _r(Mnemonic.ADD, Family.ARITHMETIC, 0, "Suma dos registros módulo 2³²."),
        _r(Mnemonic.SUB, Family.ARITHMETIC, 0, "Resta rs2 de rs1 módulo 2³².", 0x20),
        _i(Mnemonic.ADDI, Family.ARITHMETIC, 0x13, 0, "Suma un inmediato con signo."),
        _r(Mnemonic.AND, Family.LOGIC, 7, "Intersección de bits mediante AND."),
        _r(Mnemonic.OR, Family.LOGIC, 6, "Unión de bits mediante OR."),
        _r(Mnemonic.XOR, Family.LOGIC, 4, "Diferencia de bits mediante XOR."),
        _i(Mnemonic.ANDI, Family.LOGIC, 0x13, 7, "AND con inmediato extendido con signo."),
        _i(Mnemonic.ORI, Family.LOGIC, 0x13, 6, "OR con inmediato extendido con signo."),
        _r(Mnemonic.SLL, Family.SHIFT, 1, "Desplaza a la izquierda según los cinco bits bajos de rs2."),
        _r(Mnemonic.SRL, Family.SHIFT, 5, "Desplaza a la derecha y rellena con ceros."),
        _r(Mnemonic.SLT, Family.SHIFT, 2, "Escribe 1 si rs1 es menor que rs2 con signo."),
        _i(Mnemonic.LW, Family.MEMORY, 0x03, 2, "Lee cuatro bytes little-endian.", True),
        InstructionSpec(Mnemonic.SW, Format.S, Family.MEMORY, 0x23, 2, None, (RS2, IMM, RS1),
                        "rs2, imm(rs1)", "Almacena cuatro bytes little-endian.", True, SIGNED_12),
        InstructionSpec(Mnemonic.LUI, Format.U, Family.MEMORY, 0x37, None, None, (RD, IMM),
                        "rd, imm20", "Coloca una constante de 20 bits en los bits 31:12.",
                        immediate_range=(0, 0xFFFFF)),
        InstructionSpec(Mnemonic.BEQ, Format.B, Family.FLOW, 0x63, 0, None, (RS1, RS2, TARGET),
                        "rs1, rs2, etiqueta", "Bifurca cuando ambos registros son iguales."),
        InstructionSpec(Mnemonic.BNE, Format.B, Family.FLOW, 0x63, 1, None, (RS1, RS2, TARGET),
                        "rs1, rs2, etiqueta", "Bifurca cuando ambos registros difieren."),
        InstructionSpec(Mnemonic.JAL, Format.J, Family.FLOW, 0x6F, None, None, (RD, TARGET),
                        "rd, etiqueta", "Salta a una etiqueta y deja PC + 4 en rd."),
        _i(Mnemonic.JALR, Family.FLOW, 0x67, 0, "Salta a rs1 + imm, limpiando el bit 0.", True),
        InstructionSpec(Mnemonic.ECALL, Format.SYSTEM, Family.FLOW, 0x73, None, None, (),
                        "", "Solicita un servicio de la consola educativa. a7 identifica el servicio."),
    )
}


def default_tile(mnemonic: Mnemonic) -> dict[str, int]:
    """Devuelve operandos iniciales válidos para registros e inmediatos."""
    defaults = {RD: 1, RS1: 0, RS2: 1, IMM: 0}
    return {role.value: defaults[role] for role in INSTRUCTION_CATALOG[mnemonic].operands
            if role in defaults}
