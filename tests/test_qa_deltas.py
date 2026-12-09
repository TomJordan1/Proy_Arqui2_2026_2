from dataclasses import replace

from app.backend.contracts import CpuSnapshot
from app.frontend.inspector.state_panel import StateTable


def test_pc_changes_do_not_invalidate_tables_and_only_modified_words_emit(qapp):
    registers = StateTable(True)
    memory = StateTable(False)
    reg_changes, mem_changes = [], []
    registers.dataChanged.connect(lambda a, b, roles: reg_changes.append((a.row(), b.row())))
    memory.dataChanged.connect(lambda a, b, roles: mem_changes.append((a.row(), b.row())))

    start = CpuSnapshot(0)
    next_pc = replace(start, pc=4, step=1)
    for model in (registers, memory):
        model.update_state(next_pc, None, "Hex", False)
    assert reg_changes == mem_changes == []

    values = list(next_pc.registers)
    values[5] = 23
    data = bytearray(next_pc.memory)
    data[12:16] = b"\x17\x00\x00\x00"
    updated = replace(next_pc, registers=tuple(values), memory=bytes(data))
    for model in (registers, memory):
        model.update_state(updated, None, "Hex", False)
    assert reg_changes == [(5, 5)]
    assert mem_changes == [(3, 3)]
    assert registers.data(registers.index(5, 2)) == "0x00000017"
    assert memory.data(memory.index(3, 1)) == "17 00 00 00"
