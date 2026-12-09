import os
from pathlib import Path
from uuid import uuid4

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
    valid = store.save(ProgramDraft("Otro programa"))
    assert store.list() == (valid,)
    with pytest.raises(ValueError, match="programa TIKU válido"):
        store.load(saved.program_id)


def test_managed_directory_rejects_hardlinks(tmp_path: Path):
    storage = tmp_path / "programs"
    store = ProgramRepository(storage)
    separate = ProgramRepository(tmp_path / "external")
    original = separate.save(ProgramDraft("Externo"))
    outside = separate.directory / f"{original.program_id}.json"
    original_text = outside.read_bytes()
    saved = store.save(ProgramDraft("Personal"))
    link = storage / f"{original.program_id}.json"
    try:
        os.link(outside, link)
    except PermissionError:
        pytest.skip("El sistema de archivos impide crear enlaces duros.")
    assert store.list() == (saved,)
    with pytest.raises(ValueError):
        store.delete(original.program_id)
    assert link.exists() and outside.read_bytes() == original_text


def test_managed_directory_rejects_oversized_program(tmp_path: Path):
    store = ProgramRepository(tmp_path)
    saved = store.save(ProgramDraft("Personal"))
    oversized = tmp_path / f"{uuid4().hex}.json"
    oversized.write_bytes(b" " * (store.MAX_FILE_BYTES + 1))
    assert store.list() == (saved,)
    with pytest.raises(ValueError):
        store.delete(oversized.stem)
    assert oversized.exists()


def test_library_directory_cannot_be_redirected(tmp_path: Path):
    outside = ProgramRepository(tmp_path / "external")
    original = outside.save(ProgramDraft("Externo"))
    redirect = tmp_path / "programs"
    try:
        redirect.symlink_to(outside.directory, target_is_directory=True)
    except OSError as error:
        if getattr(error, "winerror", None) not in (5, 1314):
            raise
        # Las uniones NTFS permiten probar un directorio redirigido sin privilegios adicionales.
        import subprocess
        result = subprocess.run(["cmd.exe", "/d", "/c", "mklink", "/J", str(redirect), str(outside.directory)],
                                capture_output=True)
        if result.returncode:
            pytest.skip("El sistema de archivos impide crear uniones NTFS.")
    with pytest.raises(ValueError, match="sin redirecciones"):
        ProgramRepository(redirect).delete(original.program_id)
    assert outside.load(original.program_id) == original
