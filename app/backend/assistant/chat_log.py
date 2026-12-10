"""Conversación local, independiente del contexto limitado del proveedor."""
import json
from pathlib import Path

from app.backend.assistant.credentials import redact
from app.backend.contracts import TutorMessage

_CAPACITY = 4 * 1024 * 1024
_SOURCES = ("Tú", "TukiTuki AI", "Referencia local", "TIKU")


class ChatLog:
    def __init__(self, path: Path):
        self.path = path

    def read(self) -> list[TutorMessage]:
        try:
            with self.path.open("rb") as stream:
                data = stream.read(_CAPACITY)
        except OSError:
            return []
        result = []
        for line in data.splitlines():
            try:
                source, message = json.loads(line)
                if source in _SOURCES and isinstance(message, str):
                    result.append(TutorMessage(source, redact(message)[:8500]))
            except (TypeError, ValueError):
                continue
        return result

    def append(self, messages: list[TutorMessage]) -> None:
        rows = "".join(json.dumps((m.source, m.text), ensure_ascii=False) + "\n" for m in messages)
        payload = rows.encode("utf-8", "replace")
        if not self.path.parent.is_dir():
            self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("ab") as stream:
            if stream.tell() + len(payload) <= _CAPACITY:
                stream.write(payload)
            else:
                raise OSError("La conversación llegó al límite de almacenamiento local.")

    def reset(self) -> None:
        self.path.unlink(missing_ok=True)
