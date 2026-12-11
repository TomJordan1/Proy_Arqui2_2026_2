"""Consultas acotadas y propuestas locales, validadas antes de pasar a la interfaz."""
from copy import deepcopy
from dataclasses import dataclass

from app.backend.contracts import DATA_BASE, DATA_SIZE, Mnemonic, ProgramDraft, ProposalPreview, SimulationView
from app.backend.session.session_manager import SimulationFacade
from app.backend.assistant.context import ContextManager
from app.backend.assistant.actions import Action, REMOTE_ACTIONS, remote_action
from app.backend.core.assembler import parse_assembly_to_draft
from app.backend.core.cpu import CpuFault
from app.backend.assistant.response_parser import (
    ProtocolError, ResponseParser, ToolCall, dry_run, int_field, object_fields, parse_object,
)

DETAIL = "get_simulator_detail"
VALIDATE = "validate_candidate_tiles"
PROPOSE = "propose_tiles_preview"
SOURCE = "propose_assembly_preview"
ACTION = "prepare_tiku_action"
_SCOPES = ("estado", "registros", "memoria", "historial", "programa", "instruccion", "datapath", "consola")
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
        "Lee un ámbito. Memoria: start alineado (4096–5116), words hasta 32. "
        "Historial: last_n hasta 8. Programa: índice start y count hasta 64.",
        {"scope": {"type": "string", "enum": list(_SCOPES)},
         "params": {"type": "object", "additionalProperties": False,
                    "properties": {"start": _INT, "words": _INT, "last_n": _INT, "count": _INT,
                                   "registers": {"type": "array", "maxItems": 32, "items": _INT}}}},
        ("scope",),
    ),
    VALIDATE: (
        "Comprueba fichas de un programa independiente. Proporciona solo los operandos de cada mnemónico.",
        {"tiles": _TILES},
        ("tiles",),
    ),
    PROPOSE: (
        "Vista previa de fichas RV32I (append o replace). Mnemónicos en minúsculas, índices de registro 0–31.",
        {"tiles": _TILES, "mode": {"type": "string", "enum": ["append", "replace"]},
         "explanation_es": {"type": "string", "maxLength": 560}},
        ("mode", "tiles", "explanation_es"),
    ),
    SOURCE: (
        "Prepara una edición reversible de código ensamblador RV32I. Usa # para comentarios (nunca //). "
        "Usa append para añadir instrucciones o replace para un programa íntegro (obligatorio si hay sección .data con etiquetas). "
        "TIKU valida el código en ejecución (hasta 512 pasos) antes de pedir aprobación.",
        {"source": {"type": "string", "maxLength": 4096},
         "mode": {"type": "string", "enum": ["append", "replace"]},
         "explanation_es": {"type": "string", "maxLength": 560}},
        ("source", "mode", "explanation_es"),
    ),
    ACTION: (
        "Prepara una única acción explícita del usuario para su aprobación. Cada posición en arguments corresponde "
        "al argumento de la acción: run_n(cantidad), run_to(PC hex o etiqueta), speed(Lento/Normal/Rápido), "
        "focus/block/move(bloque PC/IMEM/MUXPC/ALU/CONTROL/REGFILE/DMEM/MUXWB; move añade dx,dy), "
        "register(número), instruction(PC), route(ID bus-...; consulta antes scope=\"datapath\"), "
        "zoom(porcentaje), zoom_delta(incremento), pan(dx,dy), panel(console/tutor/listing/state,booleano), "
        "fullscreen/guide(booleano), write_register(reg_int_1..31,valor_int; prohíbe x0 y texto), "
        "write_memory(dir_int_4096..5116_mult4,valor_int). Otras acciones se envían sin argumentos. "
        "No disponibles aquí (solo comandos/botones locales del usuario): input, example, temporary y undo. "
        "Espera la confirmación del usuario. No digas que se ejecutó.",
        {"action": {"type": "string", "enum": list(REMOTE_ACTIONS)},
         "arguments": {"type": "array", "maxItems": 3,
                       "items": {"anyOf": [{"type": kind} for kind in ("integer", "string", "boolean")]}}},
        ("action", "arguments"),
    ),
}


@dataclass(frozen=True, slots=True)
class ToolResult:
    data: dict
    preview: ProposalPreview | None = None
    action: Action | None = None


class ToolHandlers:
    def __init__(self, facade: SimulationFacade):
        self._facade = facade

    def detail(self, args: dict, view: SimulationView) -> ToolResult:
        query = object_fields(args, {"scope"}, {"params"})
        scope, params = query["scope"], query.get("params", {})
        if scope == "estado":
            object_fields(params, set())
            return ToolResult(ContextManager.compact(view, include_program=False))
        if scope == "instruccion":
            object_fields(params, set())
            row = view.visual_pc // 4
            return ToolResult({"pc": f"0x{view.visual_pc:04X}", "instruccion": ContextManager.row(view.listing.rows[row])
                               if 0 <= row < len(view.listing.rows) else None})
        if scope == "datapath":
            object_fields(params, set())
            phase = (view.trace.phases[view.phase_index] if view.trace and 0 <= view.phase_index < 4
                     and not view.pending_input else None)
            active = list(phase.active_blocks) if phase else (["PC", "IMEM", "CONTROL"] if view.pending_input else [])
            return ToolResult({"fase": view.phase_index, "bloques_activos": sorted(active),
                               "rutas_activas": sorted(phase.active_buses) if phase else []})
        if scope == "consola":
            object_fields(params, set())
            if self._facade.capture().revision != view.revision:
                raise ProtocolError("La consola cambió durante la consulta. Solicita su estado actual.")
            return ToolResult({"salida": self._facade.console_output(500), "esperando_entrada": bool(view.pending_input)})
        if scope == "registros":
            params = object_fields(params, set(), {"registers"})
            if "registers" in params:
                indices = params["registers"]
                if not isinstance(indices, list) or not 1 <= len(indices) <= 32:
                    raise ProtocolError("Solicita entre 1 y 32 registros.")
                indices = [int_field(index, 0, 31) for index in indices]
            else:
                indices = sorted(view.snapshot.used_registers)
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
            count = int_field(params.get("count", 12), 1, 64)
            return ToolResult({"total_fichas": len(view.draft.tiles), "desde_ficha": start,
                               "filas": [[row.pc, row.line, row.assembly, *row.labels]
                                         for row in view.listing.rows[start:start + count]]})
        raise ProtocolError("El ámbito de consulta no está disponible.")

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

    def propose_source(self, args: dict, view: SimulationView) -> ToolResult:
        fields = object_fields(args, {"source", "mode", "explanation_es"})
        mode = fields["mode"]
        source, explanation = fields["source"], fields["explanation_es"]
        if (mode not in ("append", "replace") or not isinstance(source, str) or not 1 <= len(source) <= 4096
                or not isinstance(explanation, str) or not 1 <= len(explanation.strip()) <= 560):
            raise ProtocolError("Describe una edición válida con hasta 4096 caracteres de ensamblador.")
        base = view.draft if mode == "append" else ProgramDraft(view.draft.title)
        parsed = parse_assembly_to_draft(source, base.title, base=base if mode == "append" else None)
        if parsed.draft is None:
            return ToolResult(self._verdict(parsed.diagnostics, 0))
        draft = parsed.draft
        tiles = draft.tiles[len(base.tiles):]
        if not tiles:
            raise ProtocolError("La propuesta debe incluir al menos una instrucción.")
        listing = self._facade.validate_draft(draft)
        if listing.diagnostics:
            return ToolResult(self._verdict(listing.diagnostics, len(tiles)))
        try:
            dry_run(listing.rows, draft.data)
        except CpuFault as fault:
            return ToolResult(self._verdict((fault.diagnostic,), len(tiles)))
        return ToolResult({"estado": "Edición validada. Falta aprobación del usuario.", "fichas": len(tiles)},
                          ProposalPreview(mode, tiles, explanation.strip(), (), view.snapshot.program_version,
                                          listing.rows[len(base.tiles):], draft.data, view.revision,
                                          source=source.strip()))

    @staticmethod
    def _verdict(diagnostics: tuple, size: int) -> dict:
        return {"valida": not diagnostics, "fichas": size, "diagnosticos": [
            {"codigo": d.code, "linea": d.line, "mensaje": d.message[:160]} for d in diagnostics[:6]
        ]}


class ToolRegistry:
    def __init__(self, handlers: ToolHandlers):
        self._handlers = {DETAIL: handlers.detail, VALIDATE: handlers.validate, PROPOSE: handlers.propose,
                          SOURCE: handlers.propose_source,
                          ACTION: lambda args, _view: ToolResult({"estado": "Falta aprobación del usuario."},
                                                                 action=remote_action(args))}

    @staticmethod
    def definitions(names: tuple[str, ...]) -> list[dict]:
        return [{"type": "function", "function": {
            "name": name, "description": description, "parameters": {
                "type": "object", "properties": deepcopy(properties), "required": list(required),
                "additionalProperties": False,
            }}} for name, (description, properties, required) in _FIELDS.items()
            if name in names]

    def execute(self, call: ToolCall, view: SimulationView, *, actions: bool = False,
                console: bool = True) -> ToolResult:
        handler = self._handlers.get(call.name)
        if handler is None or (call.name == ACTION and not actions):
            return ToolResult({"error": "Esta herramienta no está autorizada."})
        try:
            args = parse_object(call.arguments)
            if call.name == DETAIL and args.get("scope") == "consola" and not console:
                raise ProtocolError("La salida de consola se comparte solo cuando el estudiante la solicita.")
            return handler(args, view)
        except ProtocolError as error:
            return ToolResult({"error": str(error)})
