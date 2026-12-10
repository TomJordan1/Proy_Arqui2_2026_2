"""Conversación local, independiente del contexto limitado del proveedor."""
import json
from pathlib import Path

from PySide6.QtCore import QIODevice, QSaveFile

from app.backend.assistant.credentials import redact
from app.backend.contracts import TutorMessage

_CAPACITY = 4 * 1024 * 1024
_SOURCES = ("Tú", "TukiTuki AI", "Referencia local", "TIKU")


class ChatLog:
    def __init__(self, path: Path):
        self.path = path
        self.archive_path = path.with_name("tukituki-anteriores.jsonl")

    def read(self) -> list[TutorMessage]:
        return self._read_file(self.path)

    def previous(self) -> list[TutorMessage]:
        return self._read_file(self.archive_path)

    @staticmethod
    def _read_file(path: Path) -> list[TutorMessage]:
        try:
            with path.open("rb") as stream:
                data = stream.read(_CAPACITY)
        except OSError:
            return []
        result = []
        for line in data.splitlines():
            try:
                source, message, *optional = json.loads(line)
                if source in _SOURCES and isinstance(message, str):
                    result.append(TutorMessage(source, redact(message)[:24_200], optional == [True]))
            except (TypeError, ValueError):
                continue
        return result

    def append(self, messages: list[TutorMessage]) -> None:
        rows = "".join(json.dumps((m.source, m.text, m.contextual), ensure_ascii=False) + "\n" for m in messages)
        payload = rows.encode("utf-8", "replace")
        if not self.path.parent.is_dir():
            self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("ab") as stream:
            if stream.tell() + len(payload) <= _CAPACITY:
                stream.write(payload)
            else:
                raise OSError("La conversación llegó al límite de almacenamiento local.")

    def reset(self) -> None:
        current = self._read_bytes(self.path)
        if not current:
            self.path.unlink(missing_ok=True)
            return
        marker = '["TIKU","Conversación anterior",false]\n'.encode("utf-8")
        combined = self._read_bytes(self.archive_path) + marker + current
        if len(combined) > _CAPACITY:
            combined = combined[-_CAPACITY:].partition(b"\n")[2]
        out = QSaveFile(str(self.archive_path))
        if (not out.open(QIODevice.OpenModeFlag.WriteOnly) or out.write(combined) != len(combined)
                or not out.commit()):
            raise OSError("No se pudo archivar la conversación.")
        self.path.unlink()

    @staticmethod
    def _read_bytes(path: Path) -> bytes:
        try:
            with path.open("rb") as stream:
                return stream.read(_CAPACITY)
        except FileNotFoundError:
            return b""
