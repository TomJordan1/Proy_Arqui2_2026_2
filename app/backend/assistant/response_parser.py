"""Valida mensajes, argumentos y fichas antes de devolver valores tipados."""
from dataclasses import dataclass, replace
import json
import re

from app.backend.contracts import (
    CpuSnapshot, DATA_BASE, DATA_SIZE, MAX_INSTRUCTIONS, WORD_MASK, ExerciseGoal, Mnemonic,
    Operand, ProgramDraft, ProposalPreview, SimulationView, TileNode, TutorExercise,
)
from app.backend.core.assembler import Program, parse_assembly_to_draft
from app.backend.core.catalog import INSTRUCTION_CATALOG
from app.backend.core.cpu import Cpu, CpuFault
from app.backend.core.environment import ConsoleWait
from app.backend.session.session_manager import SimulationFacade

_IDENTIFIER = re.compile(r"[A-Za-z0-9_-]{1,128}", re.ASCII)
_LABEL = re.compile(r"[A-Za-z_][A-Za-z0-9_.]{0,47}", re.ASCII)
_ASM = re.compile(r"(?i)\b(?:" + "|".join(Mnemonic) + r")\s+x[0-9]+\s*,")
_NUMERIC_SOLUTION = re.compile(r"(?i)\bx\d+\s*(?:=|←|→)\s*[-+]?(?:0x[0-9a-f]+|\d+)")
_ALLOWED_PSEUDO = frozenset({"li", "la", "mv", "j", "nop", "ret"})


class ProtocolError(ValueError):
    """Incumplimiento de un contrato al interpretar una respuesta."""


def _distinct_pairs(pairs: list[tuple[str, object]]) -> dict:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ProtocolError("Se recibieron propiedades JSON repetidas.")
    return result


def _invalid_constant(value: str) -> None:
    raise ProtocolError("Se recibió un número JSON no admitido.")


def parse_object(raw: object, max_chars: int = 28_000) -> dict:
    if not isinstance(raw, str) or not raw or len(raw) > max_chars:
        raise ProtocolError("Los datos estructurados exceden los límites admitidos.")
    try:
        value = json.loads(raw, object_pairs_hook=_distinct_pairs, parse_constant=_invalid_constant)
    except (ValueError, RecursionError) as error:
        raise ProtocolError("Se esperaba un objeto JSON válido.") from error
    if not isinstance(value, dict):
        raise ProtocolError("Se esperaba un objeto JSON.")
    return value


def object_fields(value: object, required: set[str], optional: set[str] = frozenset()) -> dict:
    if not isinstance(value, dict) or required - value.keys() or value.keys() - (required | optional):
        raise ProtocolError("Los campos de la respuesta no coinciden con el contrato.")
    return value


def text_field(value: object, length: int) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > length:
        raise ProtocolError("La respuesta contiene un texto vacío o demasiado largo.")
    return value.strip()


def int_field(value: object, minimum: int, maximum: int) -> int:
    if type(value) is not int or not minimum <= value <= maximum:
        raise ProtocolError("El valor entero está fuera del intervalo admitido.")
    return value


def dry_run(rows: tuple, data: bytes, *, max_steps: int = 512) -> tuple[CpuSnapshot, bool]:
    """Ejecuta en sandbox un programa ensamblado hasta detenerse, esperar entrada o agotar pasos."""
    cpu = Cpu(Program(1, rows, data))
    for _ in range(max_steps):
        try:
            if cpu.step() is None:
                return cpu.snapshot, True
        except ConsoleWait:
            return cpu.snapshot, True
    return cpu.snapshot, False


@dataclass(frozen=True, slots=True)
class ToolCall:
    call_id: str
    name: str
    arguments: str

    def as_message(self) -> dict:
        return {"id": self.call_id, "type": "function",
                "function": {"name": self.name, "arguments": self.arguments}}


@dataclass(frozen=True, slots=True)
class Completion:
    text: str | None
    calls: tuple[ToolCall, ...]


class ResponseParser:
    @staticmethod
    def completion(payload: dict) -> Completion:
        choices = payload.get("choices")
        if not isinstance(choices, list) or len(choices) != 1 or not isinstance(choices[0], dict):
            raise ProtocolError("TukiTuki AI no devolvió una respuesta única.")
        reply = choices[0]
        reason, message = reply.get("finish_reason"), reply.get("message")
        if reason == "length":
            if (isinstance(message, dict) and message.get("role") == "assistant"
                    and not message.get("tool_calls") and isinstance(message.get("content"), str)
                    and message["content"].strip()):
                return Completion(text_field(message["content"], 24_000) +
                                  "\n\nLa respuesta se interrumpió al alcanzar el límite de salida.", ())
            raise ProtocolError("TukiTuki AI interrumpió la respuesta antes de completarla. Acota la consulta.")
        if reason not in ("stop", "tool_calls") or not isinstance(message, dict):
            raise ProtocolError("TukiTuki AI no completó la consulta.")
        if message.get("role") != "assistant":
            raise ProtocolError("TukiTuki AI devolvió un rol de mensaje inesperado.")
        raw_tools = message.get("tool_calls")
        tools = [] if raw_tools is None else raw_tools
        if not isinstance(tools, list) or len(tools) > 8 or bool(tools) != (reason == "tool_calls"):
            raise ProtocolError("La respuesta incumple el formato o el límite técnico de herramientas.")
        calls = []
        for raw in tools:
            obj = object_fields(raw, {"id", "type", "function"}, {"index"})
            function = object_fields(obj["function"], {"name", "arguments"})
            call_id = text_field(obj["id"], 128)
            name = text_field(function["name"], 128)
            if obj["type"] != "function" or not _IDENTIFIER.fullmatch(call_id) or not _IDENTIFIER.fullmatch(name):
                raise ProtocolError("La respuesta contiene una llamada a herramienta inválida.")
            calls.append(ToolCall(call_id, name, text_field(function["arguments"], 28_000)))
        if len({call.call_id for call in calls}) != len(calls):
            raise ProtocolError("TukiTuki AI repitió un identificador de herramienta.")
        content = message.get("content")
        if calls and (content is None or content == ""):
            return Completion(None, tuple(calls))
        return Completion(text_field(content, 24_000), tuple(calls))

    @staticmethod
    def tiles(values: object) -> tuple[TileNode, ...]:
        if not isinstance(values, list) or not 1 <= len(values) <= MAX_INSTRUCTIONS:
            raise ProtocolError("Una propuesta debe contener entre 1 y 256 fichas.")
        tiles = []
        for index, value in enumerate(values, 1):
            item = object_fields(value, {"mnemonic"}, {"rd", "rs1", "rs2", "imm", "target", "labels"})
            try:
                mnemonic = Mnemonic(item["mnemonic"])
            except ValueError as error:
                raise ProtocolError(f"Ficha {index}. El mnemónico no pertenece al catálogo RV32I de TIKU.") from error
            spec = INSTRUCTION_CATALOG[mnemonic]
            roles = {operand.value for operand in spec.operands}
            object_fields(item, {"mnemonic", *roles}, {"labels"})
            fields = {}
            for role in spec.operands:
                operand = item[role.value]
                if role == Operand.TARGET:
                    if not isinstance(operand, str) or not _LABEL.fullmatch(operand):
                        raise ProtocolError(f"Ficha {index}. El destino debe ser una etiqueta.")
                elif type(operand) is not int:
                    raise ProtocolError(f"Ficha {index}. Los operandos deben ser enteros.")
                fields[role.value] = operand
            labels = item.get("labels", [])
            if not isinstance(labels, list) or len(labels) > 8 or any(
                not isinstance(label, str) or not _LABEL.fullmatch(label) for label in labels
            ):
                raise ProtocolError(f"Ficha {index}. Se recibieron etiquetas inválidas.")
            tiles.append(TileNode(mnemonic, labels=tuple(labels), **fields))
        return tuple(tiles)

    @staticmethod
    def preview(args: dict, view: SimulationView, facade: SimulationFacade) -> ProposalPreview:
        value = object_fields(args, {"mode", "tiles", "explanation_es"})
        mode = value["mode"]
        if mode not in ("append", "replace"):
            raise ProtocolError("El modo de inserción debe ser append o replace.")
        tiles = ResponseParser.tiles(value["tiles"])
        explanation = text_field(value["explanation_es"], 560)
        start = len(view.draft.tiles) if mode == "append" else 0
        draft = replace(view.draft, tiles=view.draft.tiles[:start] + tiles)
        listing = facade.validate_draft(draft)
        return ProposalPreview(mode, tiles, explanation, listing.diagnostics,
                               view.snapshot.program_version, listing.rows[start:])

    @staticmethod
    def exercise(text: str, facade: SimulationFacade | None = None) -> TutorExercise:
        obj = object_fields(
            parse_object(text, 6500),
            {"title", "statement", "goals"},
            {"allowed_instructions", "solution_asm"},
        )
        allowed = obj.get("allowed_instructions")
        if allowed is not None:
            if not isinstance(allowed, list) or not allowed or len(allowed) > len(INSTRUCTION_CATALOG) + len(_ALLOWED_PSEUDO):
                raise ProtocolError("allowed_instructions debe listar mnemónicos válidos del catálogo.")
            for item in allowed:
                name = item.casefold() if isinstance(item, str) else ""
                if not name or (name not in INSTRUCTION_CATALOG and name not in _ALLOWED_PSEUDO):
                    raise ProtocolError(
                        f"El ejercicio requiere la instrucción '{item}', que está fuera del catálogo RV32I de TIKU."
                    )
        solution_asm = obj.get("solution_asm")
        if solution_asm is not None:
            if not isinstance(solution_asm, str) or not 1 <= len(solution_asm.strip()) <= 4096:
                raise ProtocolError("solution_asm debe ser una cadena de ensamblador válida.")
            parsed = parse_assembly_to_draft(solution_asm, "Verificación")
            if parsed.draft is None:
                detail = parsed.diagnostics[0].message if parsed.diagnostics else "error de sintaxis"
                raise ProtocolError(f"solution_asm no es ensamblable en TIKU: {detail}")
            if facade is not None:
                listing = facade.validate_draft(parsed.draft)
                if listing.diagnostics:
                    raise ProtocolError(f"solution_asm inválido en TIKU: {listing.diagnostics[0].message}")
        title, statement = text_field(obj["title"], 88), text_field(obj["statement"], 600)
        if "\x60\x60\x60" in statement or _ASM.search(statement):
            raise ProtocolError("El enunciado debe presentar un reto sin código que lo resuelva.")
        raw_goals = obj["goals"]
        if not isinstance(raw_goals, list) or not 1 <= len(raw_goals) <= 4:
            raise ProtocolError("El ejercicio requiere de uno a cuatro objetivos verificables.")
        goals = []
        for value in raw_goals:
            goal = object_fields(value, {"kind", "location", "value"})
            kind = goal["kind"]
            expected = int_field(goal["value"], -(2**31), WORD_MASK) & WORD_MASK
            if kind == "register":
                location = int_field(goal["location"], 0, 31)
                if location == 0 and expected:
                    raise ProtocolError("Un ejercicio no puede exigir que x0 cambie.")
            elif kind == "memory":
                location = int_field(goal["location"], DATA_BASE, DATA_BASE + DATA_SIZE - 4)
                if location % 4:
                    raise ProtocolError("El objetivo de memoria debe estar alineado a cuatro bytes.")
            else:
                raise ProtocolError("El objetivo debe ser un registro o una palabra de memoria.")
            goals.append(ExerciseGoal(kind, location, expected))
        if len({(goal.kind, goal.location) for goal in goals}) != len(goals):
            raise ProtocolError("Se recibieron objetivos duplicados.")
        if solution_asm is not None and facade is not None:
            try:
                snap, finished = dry_run(listing.rows, parsed.draft.data)
            except CpuFault as fault:
                raise ProtocolError(f"solution_asm falló en ejecución: {fault.diagnostic.message}") from fault
            if not finished:
                raise ProtocolError("solution_asm no terminó dentro del límite de 512 pasos.")
            for goal in goals:
                if goal.kind == "register":
                    actual = snap.registers[goal.location]
                    if actual != goal.value:
                        raise ProtocolError(
                            f"solution_asm dejó x{goal.location}={actual} en vez de {goal.value}."
                        )
                else:
                    offset = goal.location - DATA_BASE
                    actual = int.from_bytes(snap.memory[offset:offset + 4], "little")
                    if actual != goal.value:
                        raise ProtocolError(
                            f"solution_asm dejó [0x{goal.location:04X}]={actual} en vez de {goal.value}."
                        )
        return TutorExercise(title, statement, tuple(goals))

    @staticmethod
    def hint(text: str) -> str:
        obj = object_fields(parse_object(text, 1500), {"hint_es"})
        hint = text_field(obj["hint_es"], 300)
        if "\x60\x60\x60" in hint or _ASM.search(hint) or _NUMERIC_SOLUTION.search(hint) or hint.count("\n") > 1:
            raise ProtocolError("La pista recibida incluye una solución. Puedes pedir otra pista.")
        return hint
