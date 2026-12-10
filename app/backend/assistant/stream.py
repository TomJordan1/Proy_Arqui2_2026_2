"""Reconstruye una respuesta SSE de Chat Completions sin exponer parámetros de herramientas."""
import json


class SseCompletion:
    def __init__(self) -> None:
        self._wire = bytearray()
        self._event: list[bytes] = []
        self._text: list[str] = []
        self._length = 0
        self._tools: dict[int, dict] = {}
        self._reason: str | None = None
        self._done = False
        self._usage = None

    def feed(self, data: bytes) -> str:
        self._wire.extend(data)
        new_text = []
        while (end := self._wire.find(b"\n")) >= 0:
            line = bytes(self._wire[:end]).rstrip(b"\r")
            del self._wire[:end + 1]
            if line.startswith(b"data:"):
                self._event.append(line[5:].lstrip(b" "))
            elif not line and self._event:
                fragment = self._consume(b"\n".join(self._event))
                self._event.clear()
                if fragment:
                    new_text.append(fragment)
        return "" if self._tools else "".join(new_text)

    def _consume(self, data: bytes) -> str:
        if self._done:
            raise ValueError("Datos posteriores al fin de la respuesta.")
        if data == b"[DONE]":
            self._done = True
            return ""
        payload = json.loads(data)
        if payload.get("usage") is not None:
            self._usage = payload["usage"]
        choices = payload["choices"]
        if not choices and payload.get("usage") is not None:
            return ""
        if len(choices) != 1 or choices[0].get("index", 0) != 0:
            raise ValueError("Se esperaba una sola respuesta.")
        choice = choices[0]
        delta = choice.get("delta") or {}
        if self._reason is not None:
            raise ValueError("La respuesta continuó tras indicar su motivo de fin.")
        for update in delta.get("tool_calls") or ():
            self._merge_tool(update)
        content = delta.get("content") or ""
        if not isinstance(content, str) or self._length + len(content) > 24_000:
            raise ValueError("La respuesta excede el límite de texto.")
        if content:
            self._length += len(content)
            self._text.append(content)
        self._reason = choice.get("finish_reason")
        return content

    def _merge_tool(self, update: dict) -> None:
        index = update["index"]
        if type(index) is not int or not 0 <= index < 8:
            raise ValueError("La respuesta excede el límite de herramientas.")
        tool = self._tools.setdefault(index, {"function": {"arguments": ""}})
        for key in ("id", "type"):
            value = update.get(key)
            if value:
                if key in tool and tool[key] != value:
                    raise ValueError("La herramienta cambió durante la respuesta.")
                tool[key] = value
        function = update.get("function") or {}
        name = function.get("name")
        if name:
            if "name" in tool["function"] and tool["function"]["name"] != name:
                raise ValueError("La herramienta cambió durante la respuesta.")
            tool["function"]["name"] = name
        if function.get("arguments"):
            tool["function"]["arguments"] += function["arguments"]
            if len(tool["function"]["arguments"]) > 28000:
                raise ValueError("Los argumentos superan el límite.")

    def finish(self) -> dict:
        if self._wire or self._event:
            self.feed(b"\n\n")
        if not self._done or not self._reason:
            raise ValueError("La respuesta terminó antes del cierre SSE.")
        message = {"role": "assistant", "content": "".join(self._text) or None}
        if self._tools:
            message["tool_calls"] = [self._tools[index] for index in sorted(self._tools)]
        return {"choices": [{"finish_reason": self._reason, "message": message}], "usage": self._usage}
