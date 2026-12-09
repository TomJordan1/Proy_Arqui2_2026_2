from pathlib import Path

import pytest

from app.backend.contracts import ProgramDraft
from app.backend.core.examples import EXAMPLES
from app.backend.storage.programs import ProgramRepository


def test_program_repository_crud_and_example_immutability(tmp_path: Path):
    store = ProgramRepository(tmp_path)
    assert store.list() == ()
    sample = EXAMPLES[0].draft
    saved = store.save(ProgramDraft("Clonado", sample.tiles))
    assert store.load(saved.program_id).draft.tiles == sample.tiles
    updated = store.save(ProgramDraft("Renombrado", ()), saved.program_id)
    assert store.list() == (updated,)
    assert sample.title == "Suma de enteros"
    assert not tuple(tmp_path.glob("*.tmp"))
    store.delete(saved.program_id)
    assert store.list() == ()
    with pytest.raises(FileNotFoundError):
        store.load(saved.program_id)


def test_store_rejects_invalid_ids_and_corrupt_files(tmp_path: Path):
    store = ProgramRepository(tmp_path)
    with pytest.raises(ValueError):
        store.load("../programa")
    saved = store.save(ProgramDraft("Prueba"))
    (tmp_path / f"{saved.program_id}.json").write_text('{"version":2}', encoding="utf-8")
    with pytest.raises(ValueError, match="programa TIKU válido"):
        store.list()
