"""Proyecta efectos confirmados a cuatro fases y una explicación local."""
from types import MappingProxyType

from app.backend.contracts import (
    BlockId as Block, BusTransfer, ConsoleEffect, ControlSignals, CpuSnapshot, Format, ListingRow,
    MemoryAccess, Mnemonic, PhaseGuideEntry, PhaseTrace, StepTrace,
)
from app.backend.core.encoding import DecodedInstruction, sign_extend

_PHASES = (
    ("IF", "Búsqueda", "#38BDF8"),
    ("ID", "Decodificación", "#FB7185"),
    ("EX", "Ejecución / Memoria", "#34D399"),
    ("WB", "Escritura y PC", "#38BDF8"),
)


def _hex(number: int, digits: int = 4) -> str:
    return f"0x{number:0{digits}X}"


def _dec(number: int) -> str:
    return str(sign_extend(number, 32) if number >= 0 else number)


def _phase(index: int, blocks: tuple[Block, ...], packets: tuple[BusTransfer, ...],
           explanation: str) -> PhaseTrace:
    return PhaseTrace(index, blocks, tuple(p.bus_id for p in packets), packets, explanation)


def build_trace(
    row: ListingRow, ins: DecodedInstruction, prior: CpuSnapshot, after: CpuSnapshot,
    signals: ControlSignals, operation: str, inputs: tuple[int, ...], result: int | None,
    target: int | None, taken: bool | None, change: tuple[int, int, int] | None,
    memory: MemoryAccess | None, write_value: int | None, discarded: bool,
    *, console: ConsoleEffect | None = None,
) -> StepTrace:
    def _build_details() -> tuple[tuple[PhaseTrace, ...], tuple[PhaseGuideEntry, ...], MappingProxyType]:
        pc_before = _hex(prior.pc)
        pc_after = _hex(after.pc)
        word = _hex(row.word, 8)
        mnemonic = ins.spec.mnemonic
        decode_text = ", ".join(
            f"{role}=x{index}" for role, index in (("rd", ins.rd), ("rs1", ins.rs1), ("rs2", ins.rs2))
            if index is not None
        )
        if ins.immediate is not None:
            name = "desplazamiento" if ins.spec.format in (Format.B, Format.J) else "inmediato"
            decode_text += f", {name}={ins.immediate}"
        if console is not None:
            decode_text = f"a7 (x17) = {console.service}"
        control = (f"RegW={int(signals.reg_write)}, MemR={int(signals.mem_read)}, "
                   f"MemW={int(signals.mem_write)}, Br/J={int(signals.branch_jump)}")

        fetch_text = f"El PC apunta a {pc_before}. IMEM lee {word} ({row.assembly})."
        id_text = f"Control reconoce {mnemonic.upper()} tipo {ins.spec.format} ({decode_text}). {control}."
        ex_text = console.summary if console else _execution_text(ins, operation, inputs, result, target, taken, memory)
        if discarded:
            wb = "x0 conserva el cero y descarta la escritura."
        elif change:
            index, old, new = change
            wb = f"El banco escribe x{index}: {_dec(old)} → {_dec(new)}."
        elif console and console.service == 8:
            wb = f"DMEM conserva los {console.size} bytes ingresados en {_hex(console.address)}."
        elif memory and memory.write:
            wb = f"DMEM[{_hex(memory.address)}]: {_hex(memory.before, 8)} → {_hex(memory.value, 8)}."
        else:
            wb = "El banco de registros se conserva."
        wb_text = f"{wb} PC ← {pc_after}."

        fetch = (BusTransfer("bus-pc-imem", pc_before, "data", Block.IMEM, 0, "addr"),)
        decode_packets = [
            BusTransfer("bus-imem-ctrl", mnemonic.upper(), "data", Block.CONTROL, 0, "addr"),
            BusTransfer("bus-imem-reg", decode_text, "data", Block.REGFILE, 0, "op1"),
            BusTransfer("bus-ctrl-alu", operation, "ctrl", Block.ALU, 1, "ctrl"),
            BusTransfer("bus-ctrl-reg", f"RegW={int(signals.reg_write)}", "ctrl", Block.REGFILE, 1, "ctrl"),
        ]
        if memory:
            signal = "MemW" if memory.write else "MemR"
            decode_packets.append(BusTransfer("bus-ctrl-dmem", f"{signal}=1", "ctrl", Block.DMEM, 1, "ctrl"))
        execute_packets = []
        if ins.rs1 is not None:
            first = f"x{ins.rs1}={_dec(prior.registers[ins.rs1])}"
            execute_packets.append(BusTransfer("bus-reg-alu1", first, "alu", Block.ALU, 0, "op1"))
        second = f"x{ins.rs2}={_dec(prior.registers[ins.rs2])}" if ins.rs2 is not None else str(ins.immediate)
        if ins.rs2 is not None or ins.immediate is not None:
            execute_packets.append(BusTransfer("bus-reg-alu2", second, "alu", Block.ALU, 0, "op2"))
        if memory:
            payload = f"{_hex(console.address)} · {console.size} bytes" if console else _hex(memory.address)
            if memory.write and console is None:
                payload += f" · {_dec(memory.value)}"
            execute_packets.append(BusTransfer("bus-alu-dmem", payload, "mem", Block.DMEM, 1, "mem"))

        source = "bus-branch-muxpc" if taken else "bus-pc-update"
        pc_label = "branch" if taken else "addr"
        write_packets = [
            BusTransfer(source, pc_after, "data", Block.MUXPC, 0, pc_label),
            BusTransfer("bus-muxpc-pc", pc_after, "data", Block.PC, 1, "addr"),
        ]
        write_blocks = [Block.MUXPC, Block.PC]
        if signals.reg_write:
            if console:
                write_blocks.extend((Block.MUXWB, Block.REGFILE))
            elif signals.mem_read:
                write_packets.append(
                    BusTransfer("bus-dmem-muxwb", _dec(write_value), "mem", Block.MUXWB, 0, "mem"))
            else:
                write_packets.append(
                    BusTransfer("bus-alu-muxwb", _dec(write_value), "alu", Block.MUXWB, 0, "wb"))
            if console is None:
                write_blocks.extend((Block.DMEM if signals.mem_read else Block.ALU, Block.MUXWB, Block.REGFILE))
            suffix = " se descarta" if discarded else ""
            destination = change[0] if change else ins.rd
            write_packets.append(BusTransfer("bus-wb-reg", f"x{destination}={_dec(write_value)}{suffix}",
                                             "data", Block.REGFILE, 1, "wb"))

        execute_blocks = (Block.REGFILE, Block.CONTROL) if console else (Block.REGFILE, Block.ALU)
        if memory:
            execute_blocks += (Block.DMEM,)
        phases = (
            _phase(0, (Block.PC, Block.IMEM), fetch, fetch_text),
            _phase(1, (Block.IMEM, Block.CONTROL, Block.REGFILE), tuple(decode_packets), id_text),
            _phase(2, execute_blocks, tuple(execute_packets), ex_text),
            _phase(3, tuple(write_blocks), tuple(write_packets), wb_text),
        )
        guide = tuple(
            PhaseGuideEntry(code, name, phase.explanation_es, tip, accent)
            for phase, (code, name, accent), tip in zip(
                phases, _PHASES,
                ("La instrucción ocupa cuatro bytes.", "Los campos determinan los operandos y las señales.",
                 ins.spec.description, "El indicador PC avanza en esta fase."), strict=True
            )
        )
        notes = MappingProxyType({
            Block.MUXPC: f"{'Salto' if taken else 'PC + 4'} → {pc_after}",
            Block.PC: f"{pc_before} → {pc_after}",
            Block.IMEM: f"{row.assembly} · {word}",
            Block.CONTROL: f"{mnemonic.upper()} · Tipo {ins.spec.format} · {control}",
            Block.REGFILE: f"{decode_text}. {wb}",
            Block.ALU: ex_text,
            Block.DMEM: ex_text if memory else "Sin acceso a memoria de datos en esta instrucción.",
            Block.MUXWB: ("Dato de memoria" if signals.mem_read else "Enlace PC + 4"
                          if mnemonic in (Mnemonic.JAL, Mnemonic.JALR) else "Resultado de la ALU"
                          if signals.reg_write and console is None else "Dato del entorno"
                          if signals.reg_write else "Sin escritura en registros"),
        })
        return phases, guide, notes

    return StepTrace(prior.pc, after.pc, row, signals, change, memory, after,
                     operation, inputs, result, target, taken, discarded, console,
                     _details_factory=_build_details)


def _execution_text(
    ins: DecodedInstruction, operation: str, inputs: tuple[int, ...], result: int | None,
    target: int | None, taken: bool | None, memory: MemoryAccess | None,
) -> str:
    mnemonic = ins.spec.mnemonic
    if memory:
        action = "escribe" if memory.write else "lee"
        raw = memory.value.to_bytes(4, "little").hex(" ").upper()
        return f"La ALU calcula {_hex(memory.address)}. DMEM {action} {raw} en little-endian."
    if ins.spec.format == Format.B:
        symbol = "=" if mnemonic == Mnemonic.BEQ else "≠"
        if taken:
            outcome = f"bifurcación tomada a {_hex(target)}"
        else:
            outcome = f"bifurcación no tomada, destino alternativo {_hex(target)}, continúa PC + 4"
        return f"{mnemonic.upper()} compara {_dec(inputs[0])} {symbol} {_dec(inputs[1])}: {outcome}."
    if mnemonic == Mnemonic.JALR:
        return f"JALR suma x{ins.rs1} e inmediato, limpia el bit 0 y selecciona {_hex(target)}."
    if mnemonic == Mnemonic.JAL:
        return f"JAL selecciona {_hex(target)} y calcula el enlace PC + 4."
    if mnemonic == Mnemonic.LUI:
        return f"LUI desplaza 0x{inputs[0]:X} 12 bits a la izquierda y obtiene {_hex(result, 8)}."
    if mnemonic in (Mnemonic.SLL, Mnemonic.SRL):
        return f"{mnemonic.upper()} desplaza {_hex(inputs[0], 8)} {inputs[1]} posiciones y obtiene {_hex(result, 8)}."
    left, right = map(_dec, inputs)
    return f"La ALU calcula {left} {operation} {right} y obtiene {_dec(result)} ({_hex(result, 8)})."
