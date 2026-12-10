from dataclasses import replace

import pytest

from app.backend.contracts import DATA_BASE, DATA_SIZE, SessionState
from app.backend.core.assembler import Program, assemble, parse_assembly_to_draft
from app.backend.core.cpu import Cpu, CpuFault
from app.backend.core.environment import ConsoleWait, InputError
from app.backend.session.session_manager import SessionManager
from app.backend.storage.programs import ProgramRepository


def cpu_for(source: str) -> tuple[Cpu, object]:
    result = parse_assembly_to_draft(source)
    assert result.draft, result.diagnostics
    draft = result.draft
    return Cpu(Program(1, assemble(draft).rows, draft.data)), draft


def test_rars_int_wait_keeps_snapshot_and_rejects_invalid_values():
    cpu, _ = cpu_for("li a7, 5\necall\nli a7, 1\necall\nli a7, 10\necall\nli a0, 7")
    cpu.step()
    before = cpu.snapshot
    with pytest.raises(ConsoleWait) as raised:
        cpu.step()
    assert raised.value.request.pc == before.pc == 4
    for value in ("3.14", "2147483648", "1 2", "NaN"):
        with pytest.raises(InputError):
            cpu.step(value)
        assert cpu.snapshot is before
    assert cpu.step("-2147483648").reg_change == (10, 0, 2**31)
    cpu.step()
    assert cpu.step().console.output == "-2147483648"
    cpu.step()
    assert cpu.step().snapshot.halted
    assert cpu.step() is None and cpu.snapshot.registers[0] == 0


def test_rars_utf8_string_and_char_with_bounded_buffer():
    cpu, draft = cpu_for("""
.data
label: .asciz "TIKU # RV32I"
buf: .space 6
.text
la a0, label
li a7, 4
ecall
la a0, buf
li a1, 6
li a7, 8
ecall
li a7, 4
ecall
li a7, 12
ecall
li a7, 11
ecall
""")
    assert draft.data.startswith(b"TIKU # RV32I\0")
    for _ in range(3):
        cpu.step()
    assert cpu.step().console.output == "TIKU # RV32I"
    for _ in range(4):
        cpu.step()
    before = cpu.snapshot
    with pytest.raises(ConsoleWait):
        cpu.step()
    with pytest.raises(InputError):
        cpu.step("dos\nlíneas")
    assert cpu.snapshot is before
    effect = cpu.step("aéóz").console
    assert effect.entered == "aéó" and effect.size == 6
    assert cpu.snapshot.memory[effect.address - DATA_BASE: effect.address - DATA_BASE + 6] == "aéó\0".encode()
    cpu.step()
    assert cpu.step().console.output == "aéó"
    cpu.step()
    with pytest.raises(InputError):
        cpu.step("ab")
    assert cpu.step("ñ").snapshot.registers[10] == 241
    cpu.step()
    assert cpu.step().console.output == "ñ"


@pytest.mark.parametrize("source", [
    "li a7, 64\necall",
    "li a0, 0x0ffc\nli a7, 4\necall",
    "li a0, 0x13ff\nli a1, 2\nli a7, 8\necall",
    "li a0, 0x1000\nli a1, 0\nli a7, 8\necall",
    ".data\n.space 1023\none: .byte 7\n.text\nla a0, one\nli a7, 4\necall",
])
def test_ecall_faults_are_atomic(source):
    cpu, _ = cpu_for(source)
    for _ in cpu.program.rows[:-1]:
        cpu.step()
    before = cpu.snapshot
    with pytest.raises(CpuFault) as raised:
        cpu.step()
    assert raised.value.diagnostic.code == "E_ECALL"
    assert cpu.snapshot is before and len(before.memory) == DATA_SIZE


def test_initial_data_round_trips_and_pseudoinstructions_compile(qapp, tmp_path):
    result = parse_assembly_to_draft(r"""
.data
text: .asciz "hola\n"
.align 2
words: .word 0x01020304, -1
.text
la a0, words
lw a1, 0(a0)
li t0, 0xdeadbeef
mv a2, t0
j fin
nop
fin: ecall
""")
    assert result.draft, result.diagnostics
    draft = result.draft
    assert draft.data[8:16] == bytes.fromhex("04030201 ffffffff")
    repo = ProgramRepository(tmp_path / "programs")
    saved = repo.save(draft)
    assert repo.list()[0].draft == draft
    assert repo.rename(saved.program_id, "Consola").draft == replace(draft, title="Consola")
    for invalid in (".data\n.space 1025", ".data\n.incbin prueba", ".text\nla a0, falta"):
        assert parse_assembly_to_draft(invalid).draft is None


def test_manual_read_keeps_pc_during_phases_and_publishes_once(qapp, tmp_path):
    session = SessionManager(ProgramRepository(tmp_path))
    _, draft = cpu_for("li a7, 5\necall\nli a7, 1\necall")
    session.set_draft(draft)
    for _ in range(5):
        session.step_phase()
    assert session.state == SessionState.WAITING and session.visual_pc() == 4
    assert session.snapshot.step == 1 and not session.can_step
    session.navigate_history(-1)
    assert session.visual_pc() == 4
    assert not session.submit_input("dato") and session.state == SessionState.WAITING
    assert session.submit_input("25")
    assert session.phase_index == 0 and session.visual_pc() == 4
    assert not [event for event in session.console_entries if event.kind == "input"]
    for _ in range(3):
        session.step_phase()
    assert session.visual_pc() == 8 and session.snapshot.registers[10] == 25
    assert [event.text for event in session.console_entries if event.kind == "input"] == ["25"]
    for _ in range(8):
        session.step_phase()
    session.navigate_history(-1)
    session.navigate_history(1)
    assert session.state == SessionState.FINISHED and session.console_output(16) == "25"
