"""Persistencia atómica, versionada y local de «Mis programas»."""
import json
from dataclasses import asdict, replace
from pathlib import Path
from stat import FILE_ATTRIBUTE_REPARSE_POINT, S_ISDIR, S_ISREG
from tempfile import NamedTemporaryFile
from uuid import UUID, uuid4

from app.backend.contracts import DATA_SIZE, MAX_INSTRUCTIONS, Mnemonic, ProgramDraft, SavedProgram, TileNode


class ProgramRepository:
    VERSION = 1
    MAX_FILE_BYTES = 512 * 1024

    def __init__(self, directory: Path):
        self.directory = directory.absolute()

    def _base(self) -> Path:
        expected = self.directory.parent.resolve() / self.directory.name
        try:
            info = expected.lstat()
        except FileNotFoundError:
            return expected
        if not S_ISDIR(info.st_mode) or getattr(info, "st_file_attributes", 0) & FILE_ATTRIBUTE_REPARSE_POINT:
            raise ValueError("La biblioteca de TIKU debe ser un directorio local sin redirecciones.")
        return expected

    def _path(self, program_id: str) -> Path:
        identifier = UUID(program_id).hex
        return self._base() / f"{identifier}.json"

    @staticmethod
    def _regular(path: Path):
        info = path.lstat()
        if (not S_ISREG(info.st_mode) or info.st_nlink != 1
                or getattr(info, "st_file_attributes", 0) & FILE_ATTRIBUTE_REPARSE_POINT):
            raise ValueError("El archivo de programa debe ser un archivo local regular.")
        return info

    def list(self) -> tuple[SavedProgram, ...]:
        result = []
        for path in self._base().glob("*.json"):
            try:
                if UUID(path.stem).hex == path.stem:
                    result.append(self._load(path))
            except (OSError, ValueError):
                continue
        return tuple(sorted(result, key=lambda item: (item.draft.title.casefold(), item.program_id)))

    def load(self, program_id: str) -> SavedProgram:
        return self._load(self._path(program_id))

    def _load(self, path: Path) -> SavedProgram:
        self._regular(path)
        try:
            with path.open("rb") as source:
                raw = source.read(self.MAX_FILE_BYTES + 1)
            if len(raw) > self.MAX_FILE_BYTES:
                raise ValueError("El archivo excede el tamaño admitido.")
            record = json.loads(raw)
            if record["version"] != self.VERSION:
                raise ValueError("Versión de almacenamiento desconocida.")
            data = record["tiles"]
            title = record["title"]
            if not isinstance(data, list) or len(data) > MAX_INSTRUCTIONS or not isinstance(title, str):
                raise ValueError("Estructura de programa inválida.")
            tiles = tuple(self._tile(item) for item in data)
            encoded = record.get("data", "")
            if not isinstance(encoded, str) or len(encoded) > DATA_SIZE * 2:
                raise ValueError("Datos iniciales inválidos.")
            initial = bytes.fromhex(encoded)
        except (KeyError, TypeError, ValueError, RecursionError) as error:
            raise ValueError(f"El archivo «{path.name}» no contiene un programa TIKU válido.") from error
        return SavedProgram(path.stem, ProgramDraft(title, tiles, initial))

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
        original = None
        if program_id is not None:
            original = self._regular(path)
            self._load(path)
        return self._write(path, draft, original)

    def rename(self, program_id: str, title: str) -> SavedProgram:
        path = self._path(program_id)
        original = self._regular(path)
        current = self._load(path)
        return self._write(path, replace(current.draft, title=title), original)

    def _write(self, path: Path, draft: ProgramDraft, original) -> SavedProgram:
        path.parent.mkdir(parents=True, exist_ok=True)
        record = {"version": self.VERSION, "title": draft.title, "tiles": [asdict(tile) for tile in draft.tiles]}
        if draft.data:
            if not isinstance(draft.data, bytes) or len(draft.data) > DATA_SIZE:
                raise ValueError("Los datos iniciales deben caber en DMEM.")
            record["data"] = draft.data.hex()
        document = (json.dumps(record, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
        if len(document) > self.MAX_FILE_BYTES:
            raise ValueError("El programa excede el tamaño admitido para la biblioteca.")
        temp = None
        try:
            with NamedTemporaryFile(mode="wb", dir=path.parent, suffix=".tmp", delete=False) as file:
                temp = Path(file.name)
                file.write(document)
            if original is not None:
                self._verify_unchanged(path, original)
            elif self._base() != path.parent or path.exists() or path.is_symlink():
                raise ValueError("La ubicación del programa cambió.")
            temp.replace(path)
        finally:
            if temp is not None:
                temp.unlink(missing_ok=True)
        return SavedProgram(path.stem, draft)

    def delete(self, program_id: str) -> None:
        path = self._path(program_id)
        original = self._regular(path)
        self._load(path)
        self._verify_unchanged(path, original)
        path.unlink()

    def _verify_unchanged(self, path: Path, original) -> None:
        current = self._regular(path)
        if (self._base() != path.parent
                or (current.st_ino, current.st_mtime_ns, current.st_size)
                != (original.st_ino, original.st_mtime_ns, original.st_size)):
            raise ValueError("El programa cambió en el disco. Vuelve a abrir la biblioteca.")
