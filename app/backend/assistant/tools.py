"""Tres herramientas acotadas. Todas devuelven datos de consulta o una vista previa."""
from copy import deepcopy
from dataclasses import dataclass

from app.backend.contracts import DATA_BASE, DATA_SIZE, Mnemonic, ProgramDraft, ProposalPreview, SimulationView
from app.backend.session.session_manager import SimulationFacade
from app.backend.assistant.context import ContextManager
from app.backend.assistant.response_parser import (
    ProtocolError, ResponseParser, ToolCall, int_field, object_fields, parse_object,
)

DETAIL = "get_simulator_detail"
VALIDATE = "validate_candidate_tiles"
PROPOSE = "propose_tiles_preview"
STEP = "step_simulator"
_SCOPES = ("estado", "registros", "memoria", "historial", "programa")
_INT = {"type": "integer"}
_TILES = {
    "type": "array", "minItems": 1, "maxItems": 256,
    "items": {
        "type": "object", "required": ["mnemonic"], "additionalProperties": False,
        "properties": {
            "mnemonic": {"type": "string", "enum": list(Mnemonic)},
            "rd": _INT, "rs1": _INT, "rs2": _INT, "imm": _INT, "target": {"type": "string"},
            "labels": {"type": "array", "items": {"type": "string"}, "maxItems": 8},
        },
    },
}
_FIELDS = {
    DETAIL: (
        "Consulta el estado real del simulador. Para memoria usa start con dirección decimal alineada "
        "(4096 a 5116) y words entre 1 y 32. Para historial usa last_n de 1 a 8. "
        "Para programa usa start como índice de ficha y count hasta 24.",
        {"scope": {"type": "string", "enum": list(_SCOPES)},
         "params": {"type": "object", "additionalProperties": False,
                    "properties": {"start": _INT, "words": _INT, "last_n": _INT, "count": _INT,
                                   "registers": {"type": "array", "maxItems": 32, "items": _INT}}}},
        ("scope",),
    ),
    STEP: (
        "Avanza el simulador de TIKU paso a paso cuando el estudiante pida avanzar, ejecutar el siguiente paso "
        "o ir paso a paso. Usa mode='phase' (1 fase: IF/ID/EX/WB) o mode='instruction' (instrucción completa) "
        "y steps de 1 a 4.",
        {"mode": {"type": "string", "enum": ["phase", "instruction"]},
         "steps": _INT},
        ("mode",),
    ),
    VALIDATE: (
        "Comprueba fichas de un programa independiente. Proporciona solo los operandos de cada mnemónico.",
        {"tiles": _TILES},
        ("tiles",),
    ),
    PROPOSE: (
        "Valida y prepara una vista previa que requiere aprobación. Usa append para añadir o replace para sustituir. "
        "Cada ficha lleva mnemonic en minúsculas y solo los operandos requeridos. "
        "Usa índices 0–31, imm entero y labels en la ficha que define la etiqueta.",
        {"tiles": _TILES, "mode": {"type": "string", "enum": ["append", "replace"]},
         "explanation_es": {"type": "string", "maxLength": 560}},
        ("mode", "tiles", "explanation_es"),
    ),
}


@dataclass(frozen=True, slots=True)
class ToolResult:
    data: dict
    preview: ProposalPreview | None = None
    stepped_view: SimulationView | None = None


class ToolHandlers:
    def __init__(self, facade: SimulationFacade):
        self._facade = facade

    def detail(self, args: dict, view: SimulationView) -> ToolResult:
        query = object_fields(args, {"scope"}, {"params"})
        scope, params = query["scope"], query.get("params", {})
        if scope == "estado":
            object_fields(params, set())
            return ToolResult(ContextManager.compact(view))
        if scope == "registros":
            params = object_fields(params, set(), {"registers"})
            indices = params.get("registers", sorted(view.snapshot.used_registers))
            if not isinstance(indices, list) or not 1 <= len(indices) <= 32:
                raise ProtocolError("Solicita entre 1 y 32 registros.")
            indices = [int_field(index, 0, 31) for index in indices]
            return ToolResult({"registros": {f"x{i}": view.snapshot.registers[i] for i in indices}})
        if scope == "memoria":
            params = object_fields(params, {"start"}, {"words"})
            start = int_field(params["start"], DATA_BASE, DATA_BASE + DATA_SIZE - 4)
            words = int_field(params.get("words", 1), 1, 32)
            try:
                data = self._facade.get_memory_slice(start, words, snapshot=view.snapshot)
            except ValueError as error:
                raise ProtocolError(str(error)) from error
            return ToolResult({"memoria": [
                {"direccion": f"0x{start + i:04X}",
                 "bytes_le": data[i:i + 4].hex(" ").upper(),
                 "palabra": int.from_bytes(data[i:i + 4], "little")}
                for i in range(0, len(data), 4)
            ]})
        if scope == "historial":
            params = object_fields(params, set(), {"last_n"})
            total = int_field(params.get("last_n", 4), 1, 8)
            return ToolResult({"historial": [ContextManager.trace(t) for t in view.history[-total:]]})
        if scope == "programa":
            params = object_fields(params, set(), {"start", "count"})
            start = int_field(params.get("start", 0), 0, 255)
            count = int_field(params.get("count", 12), 1, 24)
            return ToolResult({"total_fichas": len(view.draft.tiles), "desde_ficha": start,
                               "filas": [ContextManager.row(row) for row in view.listing.rows[start:start + count]]})
        raise ProtocolError("Consulta estado, registros, memoria, historial o programa.")

    def validate(self, args: dict, _view: SimulationView) -> ToolResult:
        obj = object_fields(args, {"tiles"})
        tiles = ResponseParser.tiles(obj["tiles"])
        listing = self._facade.validate_draft(ProgramDraft(tiles=tiles))
        return ToolResult(self._verdict(listing.diagnostics, len(tiles)))

    def propose(self, args: dict, view: SimulationView) -> ToolResult:
        preview = ResponseParser.preview(args, view, self._facade)
        result = self._verdict(preview.diagnostics, len(preview.tiles))
        if preview.diagnostics:
            return ToolResult(result)
        result["estado"] = "Vista previa validada. Falta aprobación del usuario."
        return ToolResult(result, preview)

    def step(self, args: dict, _view: SimulationView) -> ToolResult:
        obj = object_fields(args, {"mode"}, {"steps"})
        mode = obj["mode"]
        if mode not in ("phase", "instruction"):
            raise ProtocolError("Usa mode='phase' o mode='instruction'.")
        steps = int_field(obj.get("steps", 1), 1, 4)
        new_view = self._facade.step_simulator(mode, steps)
        return ToolResult(ContextManager.compact(new_view, include_program=False), stepped_view=new_view)

    @staticmethod
    def _verdict(diagnostics: tuple, size: int) -> dict:
        return {"valida": not diagnostics, "fichas": size, "diagnosticos": [
            {"codigo": d.code, "linea": d.line, "mensaje": d.message[:160]} for d in diagnostics[:6]
        ]}


class ToolRegistry:
    def __init__(self, handlers: ToolHandlers):
        self._handlers = {
            DETAIL: handlers.detail, VALIDATE: handlers.validate,
            PROPOSE: handlers.propose, STEP: handlers.step,
        }

    @staticmethod
    def definitions() -> list[dict]:
        return [{"type": "function", "function": {
            "name": name, "description": description, "parameters": {
                "type": "object", "properties": deepcopy(properties), "required": list(required),
                "additionalProperties": False,
            }}} for name, (description, properties, required) in _FIELDS.items()]

    def execute(self, call: ToolCall, view: SimulationView) -> ToolResult:
        handler = self._handlers.get(call.name)
        if handler is None:
            return ToolResult({"error": "Esta herramienta no está autorizada."})
        try:
            return handler(parse_object(call.arguments), view)
        except ProtocolError as error:
            return ToolResult({"error": str(error)})
