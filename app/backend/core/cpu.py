"""Ejecución atómica de instrucciones sobre una instantánea de RV32I."""
from dataclasses import dataclass, replace
from functools import lru_cache
from operator import add, and_, or_, sub, xor

from app.backend.contracts import (
    ControlSignals, CpuSnapshot, DATA_BASE, DATA_SIZE, Diagnostic, ListingRow, MemoryAccess,
    Mnemonic, StepTrace, WORD_BYTES, WORD_MASK,
)
from app.backend.core.assembler import Program
from app.backend.core.encoding import DecodedInstruction, sign_extend
from app.backend.core.environment import ConsoleFault, environment_call
from app.backend.core.step_guide import build_trace


class CpuFault(Exception):
    def __init__(self, diagnostic: Diagnostic):
        super().__init__(diagnostic.message)
        self.diagnostic = diagnostic


@dataclass(frozen=True, slots=True)
class Effects:
    next_pc: int
    operation: str
    inputs: tuple[int, ...] = ()
    result: int | None = None
    write_value: int | None = None
    access: MemoryAccess | None = None
    target: int | None = None
    taken: bool | None = None


_ALU = {
    Mnemonic.ADD: (add, "+"), Mnemonic.ADDI: (add, "+"), Mnemonic.SUB: (sub, "−"),
    Mnemonic.AND: (and_, "AND"), Mnemonic.ANDI: (and_, "AND"), Mnemonic.OR: (or_, "OR"),
    Mnemonic.ORI: (or_, "OR"), Mnemonic.XOR: (xor, "XOR"),
}

_signals = lru_cache(maxsize=16)(ControlSignals)


def _fault(row: ListingRow, code: str, message: str, address: int) -> CpuFault:
    return CpuFault(Diagnostic(code, message, row.line, tile_index=row.pc // WORD_BYTES,
                               pc=row.pc, address=address))


def _effects(ins: DecodedInstruction, row: ListingRow, snapshot: CpuSnapshot, end_pc: int) -> Effects:
    mn = ins.spec.mnemonic
    imm = ins.immediate or 0
    left = snapshot.registers[ins.rs1] if ins.rs1 is not None else 0
    right = snapshot.registers[ins.rs2] if ins.rs2 is not None else imm
    pc = row.pc
    next_pc = pc + WORD_BYTES

    if mn in _ALU:
        op, symbol = _ALU[mn]
        value = op(left, right) & WORD_MASK
        return Effects(next_pc, symbol, (left, right), value, value)
    if mn == Mnemonic.SLT:
        inputs = (sign_extend(left, 32), sign_extend(right, 32))
        value = int(inputs[0] < inputs[1])
        return Effects(next_pc, "< con signo", inputs, value, value)
    if mn in (Mnemonic.SLL, Mnemonic.SRL, Mnemonic.LUI):
        shift = right & 31
        if mn == Mnemonic.LUI:
            value = imm << 12
            return Effects(next_pc, "LUI", (imm, 12), value, value)
        value = (left << shift) & WORD_MASK if mn == Mnemonic.SLL else left >> shift
        return Effects(next_pc, mn.upper(), (left, shift), value, value)
    if mn in (Mnemonic.LW, Mnemonic.SW):
        addr = (left + imm) & WORD_MASK
        if addr % WORD_BYTES:
            raise _fault(row, "E_DATA_ALIGNMENT", f"{mn} exige una dirección múltiplo de 4 (0x{addr:04X}).", addr)
        start = addr - DATA_BASE
        if not 0 <= start <= DATA_SIZE - WORD_BYTES:
            raise _fault(row, "E_DATA_RANGE", f"Dirección 0x{addr:04X} fuera de 0x1000–0x13FF.", addr)
        old = int.from_bytes(snapshot.memory[start:start + WORD_BYTES], "little")
        store = mn == Mnemonic.SW
        access = MemoryAccess(addr, store, old, right if store else old)
        return Effects(next_pc, "Dirección (+)", (left, imm), addr, None if store else old, access)

    conditional = mn in (Mnemonic.BEQ, Mnemonic.BNE)
    taken = (left == right) == (mn == Mnemonic.BEQ) if conditional else True
    target = ((left + imm) & WORD_MASK & ~1) if mn == Mnemonic.JALR else pc + imm
    if taken and target % WORD_BYTES:
        raise _fault(row, "E_JUMP_ALIGNMENT", f"Destino 0x{target:04X} desalineado. Se requiere múltiplo de 4.", target)
    if taken and not 0 <= target < end_pc:
        raise _fault(row, "E_JUMP_RANGE", f"El destino 0x{target:04X} no contiene una instrucción.", target)
    inputs = (left, right) if conditional else ((left, imm) if mn == Mnemonic.JALR else (pc, imm))
    return Effects(target if taken else next_pc, mn.upper(), inputs,
                   int(taken) if conditional else target, None if conditional else next_pc,
                   target=target, taken=taken)


class Cpu:
    """Conserva únicamente el estado confirmado de la última instrucción."""

    def __init__(self, program: Program):
        self.program = program
        self._snapshot = CpuSnapshot(program.version, memory=program.initial_data.ljust(DATA_SIZE, b"\0"))

    @property
    def snapshot(self) -> CpuSnapshot:
        return self._snapshot

    def edit_word(self, kind: str, location: int, value: int) -> None:
        if type(location) is not int or type(value) is not int or not -(1 << 31) <= value <= WORD_MASK:
            raise ValueError("Introduce una palabra de 32 bits válida.")
        prior = self._snapshot
        if kind == "register" and 1 <= location < 32:
            registers = (*prior.registers[:location], value & WORD_MASK, *prior.registers[location + 1:])
            self._snapshot = replace(prior, registers=registers, used_registers=prior.used_registers | {location})
        elif kind == "memory" and location % WORD_BYTES == 0 and DATA_BASE <= location <= DATA_BASE + DATA_SIZE - WORD_BYTES:
            offset = location - DATA_BASE
            word = (value & WORD_MASK).to_bytes(WORD_BYTES, "little")
            self._snapshot = replace(prior, memory=prior.memory[:offset] + word + prior.memory[offset + WORD_BYTES:])
        else:
            raise ValueError("Usa x1–x31 o una palabra alineada dentro de 0x1000–0x13FF. x0 conserva el cero.")

    def restore_word_edit(self, snapshot: CpuSnapshot) -> None:
        prior = self._snapshot
        if (snapshot.program_version, snapshot.pc, snapshot.step) != (prior.program_version, prior.pc, prior.step):
            raise ValueError("La ejecución avanzó desde la edición.")
        self._snapshot = snapshot

    def step(self, entered: str | None = None) -> StepTrace | None:
        prior = self._snapshot
        if prior.halted or prior.pc == self.program.end_pc:
            return None
        if prior.pc % WORD_BYTES or not 0 <= prior.pc < self.program.end_pc:
            raise CpuFault(Diagnostic("E_FETCH_PC", f"PC inválido: 0x{prior.pc:04X}.", pc=prior.pc))
        index = prior.pc // WORD_BYTES
        row = self.program.rows[index]
        if row.word is None:
            raise _fault(row, "E_FETCH_WORD", "Instrucción sin palabra de máquina.", prior.pc)
        ins = self.program.decoded[index]
        if isinstance(ins, ValueError):
            raise _fault(row, "E_DECODE", str(ins), prior.pc) from ins
        if ins is None:
            raise _fault(row, "E_FETCH_WORD", "Instrucción sin palabra de máquina.", prior.pc)
        if ins.spec.mnemonic == Mnemonic.ECALL:
            return self._step_environment(ins, row, prior, entered)

        effects = _effects(ins, row, prior, self.program.end_pc)
        regs = prior.registers
        write = ins.rd is not None and effects.write_value is not None
        reg_change = None
        if write and ins.rd:
            reg_change = (ins.rd, regs[ins.rd], effects.write_value)
            regs = (*regs[:ins.rd], effects.write_value, *regs[ins.rd + 1:])
        mem = prior.memory
        if effects.access is not None and effects.access.write:
            start = effects.access.address - DATA_BASE
            mem = mem[:start] + effects.access.value.to_bytes(WORD_BYTES, "little") + mem[start + WORD_BYTES:]
        touched = frozenset(r for r in (ins.rd, ins.rs1, ins.rs2) if r is not None)
        after = CpuSnapshot(prior.program_version, step=prior.step + 1, pc=effects.next_pc, registers=regs,
                            memory=mem, used_registers=prior.used_registers | touched)
        signals = _signals(write, ins.spec.mnemonic == Mnemonic.LW, ins.spec.mnemonic == Mnemonic.SW,
                           effects.taken is True)
        trace = build_trace(row, ins, prior, after, signals, effects.operation, effects.inputs,
                            effects.result, effects.target, effects.taken, reg_change,
                            effects.access, effects.write_value, write and ins.rd == 0)
        self._snapshot = after
        return trace

    def _step_environment(self, ins: DecodedInstruction, row: ListingRow,
                          prior: CpuSnapshot, entered: str | None) -> StepTrace:
        try:
            reply = environment_call(prior, entered)
        except ConsoleFault as exc:
            raise _fault(row, "E_ECALL", str(exc), prior.registers[10]) from exc
        regs, memory = prior.registers, prior.memory
        change = None
        accesses = {17}
        if reply.result is not None:
            change = (10, regs[10], reply.result)
            regs = (*regs[:10], reply.result, *regs[11:])
            accesses.add(10)
        effect = reply.effect
        if effect.service in (1, 4, 8, 11):
            accesses.add(10)
        access = None
        if effect.address is not None:
            start = effect.address - DATA_BASE
            base = start - start % WORD_BYTES
            old = int.from_bytes(memory[base:base + WORD_BYTES], "little")
            if reply.data:
                memory = memory[:start] + reply.data + memory[start + len(reply.data):]
                accesses.add(11)
            value = int.from_bytes(memory[base:base + WORD_BYTES], "little")
            access = MemoryAccess(DATA_BASE + base, bool(reply.data), old, value)
        after = replace(prior, step=prior.step + 1, pc=row.pc + WORD_BYTES, registers=regs,
                        memory=memory, used_registers=prior.used_registers | accesses, halted=reply.halt)
        signals = ControlSignals(reg_write=change is not None, mem_read=effect.service == 4,
                                 mem_write=effect.service == 8)
        trace = build_trace(row, ins, prior, after, signals, "ECALL", (prior.registers[17],), reply.result,
                            None, None, change, access, reply.result, False, console=effect)
        self._snapshot = after
        return trace
