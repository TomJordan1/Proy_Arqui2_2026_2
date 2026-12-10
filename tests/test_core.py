from dataclasses import FrozenInstanceError

import pytest

from app.backend.contracts import BlockId, MAX_SOURCE_BYTES, Mnemonic
from app.backend.core.assembler import Program, assemble, parse_assembly_to_draft
from app.backend.core.catalog import INSTRUCTION_CATALOG
from app.backend.core.cpu import Cpu, CpuFault
from app.backend.core.encoding import decode
from app.backend.core.examples import EXAMPLES


ENCODINGS = [
    ("add x3, x1, x2", 0x002081B3),
    ("sub x3, x1, x2", 0x402081B3),
    ("and x3, x1, x2", 0x0020F1B3),
    ("or x3, x1, x2", 0x0020E1B3),
    ("xor x3, x1, x2", 0x0020C1B3),
    ("sll x3, x1, x2", 0x002091B3),
    ("srl x3, x1, x2", 0x0020D1B3),
    ("slt x3, x1, x2", 0x0020A1B3),
    ("addi x3, x1, -16", 0xFF008193),
    ("andi x3, x1, -16", 0xFF00F193),
    ("ori x3, x1, -16", 0xFF00E193),
    ("lw x3, -4(x1)", 0xFFC0A183),
    ("jalr x3, -4(x1)", 0xFFC081E7),
    ("sw x3, -4(x1)", 0xFE30AE23),
    ("beq x1, x2, dest", 0x00208263),
    ("bne x1, x2, dest", 0x00209263),
    ("lui x3, 0xABCDF", 0xABCDF1B7),
    ("jal x3, dest", 0x004001EF),
]


def make_cpu(source: str) -> Cpu:
    parsed = parse_assembly_to_draft(source)
    assert parsed.draft, parsed.diagnostics
    listing = assemble(parsed.draft)
    return Cpu(Program(1, listing.rows))


@pytest.mark.parametrize("instruction,word", ENCODINGS, ids=[s.split()[0] for s, _ in ENCODINGS])
def test_word_and_decode(instruction, word):
    cpu = make_cpu(instruction + "\ndest: addi x0, x0, 0")
    assert cpu.program.rows[0].word == word
    decoded = decode(word)
    assert decoded.spec is INSTRUCTION_CATALOG[Mnemonic(instruction.split()[0])]


@pytest.mark.parametrize("source,code,line", [
    ("# comentario\n\nmul x1, x2, x3", "E_MNEMONIC", 3),
    (".org 4\naddi x1, x0, 1", "E_MNEMONIC", 1),
    ("addi x32, x0, 1", "E_OPERAND", 1),
    ("add x1,, x2, x3", "E_OPERAND", 1),
    ("lw x1, 4, x0", "E_OPERAND", 1),
    ("addi x1, x0, 2048", "E_IMMEDIATE", 1),
    ("addi x1, x0, -2049", "E_IMMEDIATE", 1),
    ("lui x1, 0x100000", "E_IMMEDIATE", 1),
    ("lui x1, -1", "E_IMMEDIATE", 1),
    ("\njal x0, ausente", "E_TARGET", 2),
    ("a: addi x0, x0, 0\na: jal x0, a", "E_DUPLICATE_LABEL", 2),
    ("addi x0, x0, 0\nfin:", "E_DANGLING_LABEL", 2),
    pytest.param("addi x0, x0, 0\n" * 257, "E_PROGRAM_SIZE", 257, id="program_size"),
    pytest.param("#" * (MAX_SOURCE_BYTES + 1), "E_FILE_SIZE", None, id="file_size"),
    ("# vacío", "E_EMPTY", None),
])
def test_assembler_diagnostic(source, code, line):
    parsed = parse_assembly_to_draft(source)
    assert parsed.draft is None
    assert (parsed.diagnostics[0].code, parsed.diagnostics[0].line) == (code, line)


def test_alias_labels_and_boundary_words():
    cpu = make_cpu("\ufeffinicio:\notro: addi x1, x0, -0x800 # decimal con signo\njal x0, otro")
    first = cpu.step()
    assert first.instruction.labels == ("inicio", "otro")
    assert first.snapshot.registers[1] == 0xFFFFF800
    second = cpu.step()
    assert second.pc_after == 0
    assert decode(second.instruction.word).immediate == -4
    full = make_cpu("addi x0, x0, 0\n" * 256)
    assert full.program.rows[-1].pc == 0x03FC
    assert full.program.end_pc == 0x0400


@pytest.mark.parametrize("number,registers,pc,steps", [
    (0, {1: 7, 2: 5, 3: 12}, 0x000C, 3),
    (1, {3: 3, 4: 2, 5: 7, 6: 5, 7: 0, 8: 11, 9: 1, 10: 6, 11: 3}, 0x002C, 11),
    (2, {5: 291, 6: 291, 10: 0x1000}, 0x0010, 4),
    (3, {1: 0, 2: 3}, 0x0010, 10),
    (4, {3: 1, 4: 1}, 0x001C, 5),
    (5, {1: 4, 5: 9, 6: 10, 7: 10}, 0x0018, 6),
], ids=["suma", "logica", "memoria", "bucle", "bifurcacion", "subrutina"])
def test_six_reference_programs(number, registers, pc, steps):
    draft = EXAMPLES[number].draft
    cpu = Cpu(Program(8, assemble(draft).rows))
    trace_list = []
    while trace := cpu.step():
        trace_list.append(trace)
    assert cpu.snapshot.pc == pc and cpu.snapshot.step == steps
    assert cpu.snapshot.program_version == 8
    assert cpu.snapshot.registers[0] == 0
    assert {index: cpu.snapshot.registers[index] for index in registers} == registers
    assert cpu.snapshot.memory[4:8] == (b"\x23\x01\x00\x00" if number == 2 else bytes(4))
    for trace in trace_list:
        assert [phase.phase_index for phase in trace.phases] == [0, 1, 2, 3]
        assert [entry.code for entry in trace.guide] == ["IF", "ID", "EX", "WB"]
        assert all(entry.body_es and entry.tip_es for entry in trace.guide)
        assert trace.phases[0].packets[0].target_block == BlockId.IMEM
        assert any(packet.hop == 1 for packet in trace.phases[3].packets)
        assert trace.snapshot.pc == trace.pc_after


def test_wrapping_signed_comparison_bit_shift_and_x0():
    cpu = make_cpu("""
lui x1, 0x80000
addi x2, x0, -1
add x3, x2, x2
addi x4, x2, 1
slt x5, x1, x4
srl x6, x1, x2
sll x7, x5, x2
addi x0, x1, 0
andi x8, x1, -1
ori x9, x0, -2048
""")
    traces = [cpu.step() for _ in range(10)]
    assert cpu.snapshot.registers[:10] == (
        0, 0x80000000, 0xFFFFFFFF, 0xFFFFFFFE, 0, 1, 1, 0x80000000, 0x80000000, 0xFFFFF800,
    )
    assert traces[7].x0_discarded and traces[7].reg_change is None
    with pytest.raises(TypeError):
        traces[7].component_notes[BlockId.PC] = "otro"
    with pytest.raises(FrozenInstanceError):
        traces[7].snapshot.pc = 0


@pytest.mark.parametrize("source,code,address", [
    ("lw x0, 2(x1)", "E_DATA_ALIGNMENT", 0x1002),
    ("sw x1, -4(x1)", "E_DATA_RANGE", 0x0FFC),
    ("sw x1, 1024(x1)", "E_DATA_RANGE", 0x1400),
    ("jalr x2, 0(x1)", "E_JUMP_RANGE", 0x1000),
    ("jalr x2, 2(x0)", "E_JUMP_ALIGNMENT", 2),
    ("jalr x2, 8(x0)", "E_JUMP_RANGE", 8),
])
def test_faults_keep_committed_state(source, code, address):
    cpu = make_cpu("lui x1, 0x1\n" + source)
    cpu.step()
    before = cpu.snapshot
    with pytest.raises(CpuFault) as err:
        cpu.step()
    assert cpu.snapshot is before
    assert err.value.diagnostic.code == code
    assert err.value.diagnostic.address == address
    assert err.value.diagnostic.tile_index == 1


def test_little_endian_at_last_word_and_lw_x0():
    cpu = make_cpu("lui x1, 1\nlui x2, 0x12345\naddi x2, x2, 0x678\nsw x2, 1020(x1)\nlw x0, 1020(x1)")
    for _ in range(3):
        cpu.step()
    store = cpu.step()
    load = cpu.step()
    assert store.snapshot.memory[-4:] == b"\x78\x56\x34\x12"
    assert store.mem_access.before == 0
    assert store.signals.mem_write and not store.signals.reg_write
    assert load.mem_access.value == 0x12345678 and load.x0_discarded
    assert cpu.snapshot.registers[0] == 0


def test_jalr_clears_bit_zero_and_reads_before_writing():
    cpu = make_cpu("addi x1, x0, 9\njalr x1, 0(x1)\naddi x2, x0, 11")
    cpu.step()
    jump = cpu.step()
    assert jump.branch_target == jump.pc_after == 8
    assert jump.reg_change == (1, 9, 8)
    assert cpu.step().snapshot.registers[2] == 11


def test_equal_bit_patterns_and_non_taken_branch():
    cpu = make_cpu("addi x1, x0, -1\nbne x1, x1, nonzero\nnonzero: beq x1, x0, nonzero")
    cpu.step()
    bne = cpu.step()
    beq = cpu.step()
    assert not bne.branch_taken and not beq.branch_taken
    assert beq.pc_after == 12 and cpu.step() is None
