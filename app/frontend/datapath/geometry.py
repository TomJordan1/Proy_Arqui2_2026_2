"""Coordenadas del plano v7 en el espacio lógico de 960 × 356."""
from dataclasses import dataclass

from app.backend.contracts import BlockId

WIDTH = 960
HEIGHT = 356
STAGES = (
    ((8, 6, 224, 344), "1. BÚSQUEDA (IF)"),
    ((240, 6, 248, 344), "2. DECODIFICACIÓN (ID)"),
    ((496, 6, 320, 344), "3. EJECUCIÓN / MEM (EX·MEM)"),
    ((824, 6, 128, 344), "4. ESCRITURA (WB)"),
)


@dataclass(frozen=True)
class Wire:
    points: tuple[tuple[int, int], ...]
    label: str
    text_anchor: tuple[int, int]
    color: str = "#38BDF8"
    dashed: bool = False


WIRES = {
    "bus-muxpc-pc": Wire(((90, 82), (90, 132)), "next", (114, 109)),
    "bus-pc-imem": Wire(((90, 192), (90, 238)), "PC", (110, 217)),
    "bus-pc-update": Wire(((144, 164), (194, 164), (194, 67), (135, 67)), "+4", (207, 119)),
    "bus-branch-muxpc": Wire(((266, 68), (244, 68), (244, 36), (90, 36), (90, 48)), "Salto", (170, 27)),
    "bus-imem-ctrl": Wire(((204, 256), (224, 256), (224, 104), (262, 104)), "op", (234, 182), "#FB7185"),
    "bus-imem-reg": Wire(((204, 284), (244, 284), (244, 252), (262, 252)), "rs/rd", (225, 297)),
    "bus-ctrl-reg": Wire(((364, 136), (364, 190)), "ctrl", (385, 165), "#FB7185", True),
    "bus-ctrl-alu": Wire(((462, 104), (598, 104), (598, 176)), "ALUOp", (530, 96), "#FB7185", True),
    "bus-ctrl-dmem": Wire(((462, 74), (749, 74), (749, 172)), "MemR/W", (620, 65), "#FB7185", True),
    "bus-reg-alu1": Wire(((462, 208), (540, 208)), "rs1", (501, 198), "#34D399"),
    "bus-reg-alu2": Wire(((462, 262), (540, 262)), "rs2 / imm", (501, 252), "#34D399"),
    "bus-alu-dmem": Wire(((654, 228), (696, 228)), "Dir", (674, 217), "#FBBF24"),
    "bus-dmem-muxwb": Wire(((798, 228), (850, 228)), "Dato", (823, 217), "#FBBF24"),
    "bus-alu-muxwb": Wire(((654, 260), (676, 260), (676, 306), (878, 306), (878, 279)),
                         "Res. ALU", (774, 296), "#34D399"),
    "bus-wb-reg": Wire(((914, 267), (914, 336), (364, 336), (364, 302)), "Write-Back (rd)", (630, 326)),
}

ENDPOINTS = {
    "bus-muxpc-pc": (BlockId.MUXPC, BlockId.PC),
    "bus-pc-imem": (BlockId.PC, BlockId.IMEM),
    "bus-pc-update": (BlockId.PC, BlockId.MUXPC),
    "bus-branch-muxpc": (BlockId.CONTROL, BlockId.MUXPC),
    "bus-imem-ctrl": (BlockId.IMEM, BlockId.CONTROL),
    "bus-imem-reg": (BlockId.IMEM, BlockId.REGFILE),
    "bus-ctrl-reg": (BlockId.CONTROL, BlockId.REGFILE),
    "bus-ctrl-alu": (BlockId.CONTROL, BlockId.ALU),
    "bus-ctrl-dmem": (BlockId.CONTROL, BlockId.DMEM),
    "bus-reg-alu1": (BlockId.REGFILE, BlockId.ALU),
    "bus-reg-alu2": (BlockId.REGFILE, BlockId.ALU),
    "bus-alu-dmem": (BlockId.ALU, BlockId.DMEM),
    "bus-dmem-muxwb": (BlockId.DMEM, BlockId.MUXWB),
    "bus-alu-muxwb": (BlockId.ALU, BlockId.MUXWB),
    "bus-wb-reg": (BlockId.MUXWB, BlockId.REGFILE),
}


@dataclass(frozen=True)
class Node:
    rect: tuple[int, int, int, int]
    name: str
    fill: str
    accent: str
    polygon: tuple[tuple[int, int], ...] = ()


NODES = {
    BlockId.MUXPC: Node((46, 52, 88, 30), "MUX PC", "#18263A", "#8194AF",
                        ((46, 52), (134, 52), (124, 82), (56, 82))),
    BlockId.PC: Node((36, 135, 108, 57), "PC", "#0F1D36", "#38BDF8"),
    BlockId.IMEM: Node((20, 242, 184, 72), "Mem. Instrucciones", "#111C33", "#8194AF"),
    BlockId.CONTROL: Node((266, 52, 196, 84), "Unidad de Control", "#251626", "#FB7185"),
    BlockId.REGFILE: Node((266, 194, 196, 104), "Banco de Registros", "#0F1D36", "#60A5FA"),
    BlockId.ALU: Node((544, 172, 110, 124), "ALU", "#0B2922", "#34D399",
                      ((544, 172), (654, 198), (654, 270), (544, 296), (544, 250), (568, 234), (544, 218))),
    BlockId.DMEM: Node((700, 176, 98, 106), "Mem. Datos", "#2A200F", "#FBBF24"),
    BlockId.MUXWB: Node((854, 186, 84, 92), "MUX WB", "#18263A", "#8194AF",
                        ((854, 186), (938, 202), (938, 262), (854, 278))),
}
