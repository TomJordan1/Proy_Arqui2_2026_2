from pathlib import Path

import pytest

from app.backend.contracts import SessionState
from app.backend.core.assembler import parse_assembly_to_draft
from app.backend.session.session_manager import DraftUndoStack, SessionManager, SimulationFacade
from app.backend.storage.programs import ProgramRepository


@pytest.fixture
def session(qapp, tmp_path: Path):
    controller = SessionManager(ProgramRepository(tmp_path))
    yield controller
    controller.pause()


def test_step_phase_update_and_history_without_mutation(session):
    session.load_draft(session.examples()[0].draft)
    phase_pc = []
    for _ in range(8):
        result = session.step_phase()
        phase_pc.append((result.phase_index, session.visual_pc(), result.snapshot.step))
    assert phase_pc == [(0, 0, 1), (1, 0, 1), (2, 0, 1), (3, 4, 1),
                        (0, 4, 2), (1, 4, 2), (2, 4, 2), (3, 8, 2)]
    live = session.snapshot
    session.navigate_history(-1)
    assert session.visible_snapshot.step == 1
    assert session.visible_snapshot.registers[2] == 0
    assert session.snapshot is live
    session.show_phase(0)
    assert session.visual_pc() == 0
    assert session.step_phase().trace.snapshot.step == 3
    for _ in range(3):
        session.step_phase()
    assert session.state == SessionState.FINISHED
    assert session.visual_pc() == 12
    assert session.step_phase().snapshot.step == 3


@pytest.mark.parametrize("number", range(6))
def test_batch_and_manual_give_same_state(session, number):
    session.load_draft(session.examples()[number].draft)
    for _ in range(48):
        session.step_phase()
        if session.state == SessionState.FINISHED:
            break
    manual = session.snapshot
    session.reset()
    session.run_batch()
    assert session.state == SessionState.FINISHED
    assert session.snapshot == manual


def test_limits_history_and_rearming(session):
    result = parse_assembly_to_draft("loop: jal x0, loop")
    session.load_draft(result.draft)
    prepared = session.prepare()
    assert prepared.state == SessionState.READY
    for _ in range(625):
        outcome = session.run_batch()
    assert outcome.state == SessionState.PAUSED and outcome.limit_reached
    assert outcome.snapshot.step == 10000
    history = session.get_trace_history()
    assert len(history) == 256 and history[0].snapshot.step == 9745
    assert session.run_batch(1).snapshot.step == 10001
    session.reset()
    assert session.snapshot.step == 0 and session.get_trace_history() == ()


def test_run_finishes_when_last_instruction_already_confirmed(session):
    result = parse_assembly_to_draft("addi x1, x0, 7")
    session.load_draft(result.draft)
    first = session.step_phase()
    assert first.phase_index == 0 and first.state == SessionState.PAUSED
    assert session.start_run("Rápido")
    finished = session.run_batch()
    assert finished.state == SessionState.FINISHED and not finished.steps
    assert finished.snapshot.pc == 4 and finished.snapshot.registers[1] == 7


def test_runtime_error_keeps_last_step_and_reset_restores_ready(session):
    result = parse_assembly_to_draft("lui x1, 1\nlw x3, 2(x1)")
    session.load_draft(result.draft)
    for _ in range(4):
        session.step_phase()
    before = session.snapshot
    failed = session.step_phase()
    assert failed.diagnostic.code == "E_DATA_ALIGNMENT"
    assert failed.snapshot is before and failed.state == SessionState.ERROR
    assert session.visual_pc() == 4
    session.reset()
    assert session.state == SessionState.READY and session.snapshot.pc == 0


def test_facade_and_draft_undo(session):
    draft = session.examples()[0].draft
    session.load_draft(draft)
    saved_version = session.program_version
    session.set_draft(session.examples()[1].draft, record_undo=True)
    assert session.undo_draft() == draft
    assert session.program_version > saved_version
    facade = SimulationFacade(session)
    assert facade.get_memory_slice(0x13F8, 2) == bytes(8)
    assert facade.get_compact_context()[0] == draft
    assert facade.get_trace_slice(10) == ()
    assert not facade.validate_draft(draft).diagnostics
    with pytest.raises(ValueError):
        facade.get_memory_slice(0x13FC, 2)
    stack = DraftUndoStack()
    for _ in range(31):
        stack.push(draft)
    assert [stack.pop() for _ in range(31)] == [draft] * 30 + [None]


def test_s_file_import_preserves_draft_on_failures(session, tmp_path):
    source = tmp_path / "entrada.s"
    source.write_bytes(b"\xef\xbb\xbfstart: addi x1, x0, 1")
    assert session.import_program(source).draft.tiles[0].labels == ("start",)
    source.write_bytes(bytes(64 * 1024 + 1))
    assert session.import_program(source).diagnostics[0].code == "E_FILE_SIZE"
    source.write_bytes(b"\xff")
    assert session.import_program(source).diagnostics[0].code == "E_FILE_ENCODING"
    assert session.state == SessionState.DRAFT
