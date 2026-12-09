"""Persistencia atómica, versionada y local de «Mis programas»."""
import json
from dataclasses import asdict
from pathlib import Path
from tempfile import NamedTemporaryFile
from uuid import UUID, uuid4

from app.backend.contracts import MAX_INSTRUCTIONS, Mnemonic, ProgramDraft, SavedProgram, TileNode


class ProgramRepository:
    VERSION = 1

    def __init__(self, directory: Path):
        self.directory = directory

    def _path(self, program_id: str) -> Path:
        identifier = UUID(program_id).hex
        return self.directory / f"{identifier}.json"

    def list(self) -> tuple[SavedProgram, ...]:
        result = [self.load(path.stem) for path in self.directory.glob("*.json")]
        return tuple(sorted(result, key=lambda item: (item.draft.title.casefold(), item.program_id)))

    def load(self, program_id: str) -> SavedProgram:
        path = self._path(program_id)
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
            if record["version"] != self.VERSION:
                raise ValueError("Versión de almacenamiento desconocida.")
            data = record["tiles"]
            title = record["title"]
            if not isinstance(data, list) or len(data) > MAX_INSTRUCTIONS or not isinstance(title, str):
                raise ValueError("Estructura de programa inválida.")
            tiles = tuple(self._tile(item) for item in data)
        except (KeyError, TypeError, ValueError) as error:
            raise ValueError(f"El archivo «{path.name}» no contiene un programa TIKU válido.") from error
        return SavedProgram(path.stem, ProgramDraft(title, tiles))

    @staticmethod
    def _tile(data: dict) -> TileNode:
        if not isinstance(data, dict):
            raise ValueError("Se esperaba una ficha.")
        labels = data["labels"]
        if not isinstance(labels, list) or not all(isinstance(label, str) for label in labels):
            raise ValueError("Etiquetas inválidas.")
        if not isinstance(data["target"], str):
            raise ValueError("Destino inválido.")
        if any(data[key] is not None and type(data[key]) is not int for key in ("rd", "rs1", "rs2", "imm")):
            raise ValueError("Operando inválido.")
        return TileNode(**{**data, "mnemonic": Mnemonic(data["mnemonic"]), "labels": tuple(labels)})

    def save(self, draft: ProgramDraft, program_id: str | None = None) -> SavedProgram:
        path = self._path(program_id or uuid4().hex)
        if program_id is not None and not path.is_file():
            raise FileNotFoundError("El programa guardado ya no existe.")
        self.directory.mkdir(parents=True, exist_ok=True)
        record = {"version": self.VERSION, "title": draft.title, "tiles": [asdict(tile) for tile in draft.tiles]}
        temp = None
        try:
            with NamedTemporaryFile(mode="w", encoding="utf-8", dir=self.directory,
                                    suffix=".tmp", delete=False) as file:
                temp = Path(file.name)
                json.dump(record, file, ensure_ascii=False, indent=2)
                file.write("\n")
            temp.replace(path)
        finally:
            if temp is not None:
                temp.unlink(missing_ok=True)
        return SavedProgram(path.stem, draft)

    def delete(self, program_id: str) -> None:
        self._path(program_id).unlink()
