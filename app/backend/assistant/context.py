"""Contexto acotado y congelado para una consulta al tutor."""
from collections.abc import Iterable
from dataclasses import asdict
import json
import re
import unicodedata

from app.backend.contracts import DATA_BASE, DATA_SIZE, ListingRow, SimulationView, StepTrace
from app.backend.core.catalog import INSTRUCTION_CATALOG

_PHASES = ("IF", "ID", "EX", "WB")
_FIXED = {
    "x0": "x0 está cableado a cero. Leerlo devuelve 0 y escribir en él descarta el resultado. "
          "Una carga a x0 conserva la comprobación de alineación y rango.",
    "pc": "El PC contiene una dirección de byte. El avance secuencial suma cuatro. "
          "La vista de TIKU muestra el PC de origen durante IF, ID y EX y el destino durante WB.",
    "little endian": "En little-endian, la dirección más baja almacena el byte menos significativo. "
                     "Por ejemplo, la palabra 0x00000123 ocupa los bytes 23 01 00 00.",
}
_MAP = ("TIKU usa x0 a x31, IMEM 0x0000–0x03FF y DMEM little-endian 0x1000–0x13FF, "
        "con palabras alineadas a 4 bytes y módulo 2³². Los saltos directos usan etiquetas, "
        "JALR pone a cero el bit 0 y un salto tomado exige una instrucción cargada. "
        "Usa mnemónicos del catálogo, con registros numéricos y sin pseudoinstrucciones ni directivas.")


def compact_json(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


class KnowledgeBase:
    def __init__(self) -> None:
        self._definitions = dict(_FIXED)
        for spec in INSTRUCTION_CATALOG.values():
            self._definitions[spec.mnemonic.value] = (
                f"{spec.mnemonic.upper()} (formato {spec.format})\n"
                f"{spec.mnemonic} {spec.syntax}\n{spec.description}"
            )
        self.catalogue = "\n".join(
            f"{spec.mnemonic} {spec.syntax} ({spec.format}): {spec.description}"
            for spec in INSTRUCTION_CATALOG.values()
        )

    def definition(self, question: str) -> str | None:
        normalized = "".join(c for c in unicodedata.normalize("NFD", question.casefold())
                             if not unicodedata.combining(c))
        normalized = " ".join(re.sub(r"[¿?¡!.,:‹›«»\x60]", " ", normalized).split()).replace("little-endian", "little endian")
        if normalized in ("por que x0 nunca cambia", "por que x0 siempre es cero"):
            return _FIXED["x0"]
        exact = re.fullmatch(r"(?:(?:define|que es|que hace|explica)\s+)?"
                             r"(?:(?:la instruccion|el registro|el)\s+)?([a-z0-9 ]+)", normalized)
        return self._definitions.get(exact[1]) if exact else None

    @property
    def model_rules(self) -> str:
        return _MAP + "\nCatálogo único:\n" + self.catalogue


class ContextManager:
    @staticmethod
    def compact(view: SimulationView, include_program: bool = True) -> dict:
        memory = {}
        for i in range(0, DATA_SIZE, 4):
            value = int.from_bytes(view.snapshot.memory[i:i + 4], "little")
            if value:
                memory[f"0x{DATA_BASE + i:04X}"] = value
                if len(memory) == 16:
                    break
        registers = {f"x{i}": value for i, value in enumerate(view.snapshot.registers) if value}
        data: dict = {
            "estado": view.state.value,
            "version": view.snapshot.program_version,
            "paso": view.snapshot.step,
            "ultimo_paso_confirmado": view.confirmed.step,
            "pc_visible": f"0x{view.visual_pc:04X}",
            "pc_confirmado_en_esta_traza": f"0x{view.snapshot.pc:04X}",
        }
        if 0 <= view.phase_index < 4:
            data["fase"] = _PHASES[view.phase_index]
        if registers:
            data["registros_no_nulos"] = registers
        if memory:
            data["memoria_no_nula"] = memory
        if include_program:
            start = max(0, view.visual_pc // 4 - 5)
            if len(view.listing.rows) <= 12:
                start = 0
            data["programa"] = {
                "total_fichas": len(view.draft.tiles),
                "desde_ficha": start,
                "filas": [ContextManager.compact_row(row) for row in view.listing.rows[start:start + 12]],
            }
        if view.trace:
            data["traza"] = ContextManager.trace(view.trace, view.phase_index)
        diag = view.diagnostic or (view.listing.diagnostics[0] if view.listing.diagnostics else None)
        if diag:
            data["diagnostico"] = asdict(diag)
        return data

    @staticmethod
    def compact_row(row: ListingRow) -> str:
        prefix = f"0x{row.pc:04X}"
        if row.labels:
            labels = ", ".join(label[:48] for label in row.labels[:3])
            prefix += f" [{labels}]"
        return f"{prefix}: {row.assembly[:144]}"

    @staticmethod
    def row(row: ListingRow) -> dict:
        return {
            "pc": f"0x{row.pc:04X}", "linea": row.line, "asm": row.assembly[:144],
            "palabra": f"0x{row.word:08X}" if row.word is not None else None,
            "etiquetas": [label[:48] for label in row.labels[:3]],
        }

    @staticmethod
    def trace(trace: StepTrace, phase: int = 3) -> dict:
        raw = {
            "paso": trace.snapshot.step,
            "pc_origen": f"0x{trace.pc_before:04X}",
            "pc_destino": f"0x{trace.pc_after:04X}",
            "asm": trace.instruction.assembly[:144],
            "senales": asdict(trace.signals),
            "cambio_registro": trace.reg_change,
            "x0_descartado": trace.x0_discarded,
            "operacion_alu": trace.alu_operation,
            "operandos_alu": trace.alu_inputs,
            "resultado_alu": trace.alu_result,
            "salto_tomado": trace.branch_taken,
            "destino_salto": trace.branch_target,
            "acceso_memoria": asdict(trace.mem_access) if trace.mem_access else None,
            "explicacion_fase": trace.phases[max(0, min(phase, 3))].explanation_es[:280],
        }
        return {k: v for k, v in raw.items() if v is not None}

    @staticmethod
    def messages(turns: Iterable[tuple[str, str]]) -> list[dict[str, str]]:
        recent = tuple(turns)[-4:]
        selected = []
        size = 0
        for question, answer in reversed(recent):
            size += len(question) + len(answer)
            if size > 2400:
                break
            selected.append((question, answer))
        return [message for question, answer in reversed(selected)
                for message in ({"role": "user", "content": question},
                                {"role": "assistant", "content": answer})]


_TABLE_SEP_RE = re.compile(r"^\s*\|?(?:\s*:?-{2,}:?\s*\|)+\s*:?-{2,}:?\s*\|?\s*$")
_HEADING_RE = re.compile(r"^#{1,4}\s+.+$")
_ABBREVIATIONS = frozenset({
    "p", "ej", "etc", "aprox", "num", "núm", "pag", "pág", "art",
    "vs", "fig", "cap", "vol", "dr", "sr", "sra", "ud", "uds",
})


def _split_sentences(text: str) -> list[str]:
    """Divide por fin de oración respetando código en línea, negritas, numeraciones y abreviaturas."""
    parts: list[str] = []
    start = 0
    in_code = False
    in_bold = False
    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        if ch == "`":
            in_code = not in_code
            i += 1
            continue
        if not in_code and text.startswith("**", i):
            in_bold = not in_bold
            i += 2
            continue
        if not in_code and not in_bold and ch in ".!?" and i + 1 < n and text[i + 1].isspace():
            skip = False
            if ch == ".":
                j = i - 1
                while j >= start and text[j].isalnum():
                    j -= 1
                token = text[j + 1:i].casefold()
                if not token or token.isdigit() or token in _ABBREVIATIONS:
                    skip = True
            if not skip:
                end = i + 1
                parts.append(text[start:end].strip())
                i += 1
                while i < n and text[i].isspace():
                    i += 1
                start = i
                continue
        i += 1
    tail = text[start:].strip()
    if tail:
        parts.append(tail)
    return parts


def _split_long_paragraph(block: str, target: int) -> list[str]:
    """Divide un bloque de texto plano largo por saltos de línea u oraciones."""
    if len(block) <= target:
        return [block]
    parts = block.splitlines() if "\n" in block else _split_sentences(block)
    if len(parts) <= 1:
        return [block]
    sep = "\n" if "\n" in block else " "
    out: list[str] = []
    current = parts[0]
    for part in parts[1:]:
        candidate = f"{current}{sep}{part}"
        if len(candidate) <= target:
            current = candidate
        else:
            out.append(current)
            current = part
    out.append(current)
    return out


def split_response_chunks(
    text: str,
    threshold: int = 420,
    target: int = 340,
    min_tail: int = 80,
    max_chunks: int = 4,
) -> list[str]:
    """Divide respuestas largas en trozos Markdown coherentes sin cortar código, tablas ni encabezados."""
    stripped = text.strip()
    if len(stripped) <= threshold:
        return [stripped]

    lines = stripped.splitlines()
    raw_blocks: list[tuple[bool, str]] = []  # (is_heading, content)
    para: list[str] = []
    i = 0

    def _flush_para() -> None:
        if para:
            text_block = "\n".join(para).strip()
            if text_block:
                for piece in _split_long_paragraph(text_block, target):
                    raw_blocks.append((False, piece))
            para.clear()

    while i < len(lines):
        line = lines[i]
        s = line.strip()

        if s.startswith("```"):
            _flush_para()
            fence = [line]
            i += 1
            while i < len(lines):
                fence.append(lines[i])
                if lines[i].strip().startswith("```"):
                    i += 1
                    break
                i += 1
            raw_blocks.append((False, "\n".join(fence)))
            continue

        if "|" in s and i + 1 < len(lines) and _TABLE_SEP_RE.match(lines[i + 1]):
            _flush_para()
            table = [line, lines[i + 1]]
            i += 2
            while i < len(lines) and "|" in lines[i] and lines[i].strip():
                table.append(lines[i])
                i += 1
            raw_blocks.append((False, "\n".join(table)))
            continue

        if _HEADING_RE.match(s):
            _flush_para()
            raw_blocks.append((True, s))
            i += 1
            continue

        if not s:
            _flush_para()
            i += 1
            continue

        para.append(line)
        i += 1
    _flush_para()

    # Une encabezados al bloque siguiente para evitar encabezados huérfanos.
    blocks: list[str] = []
    idx = 0
    while idx < len(raw_blocks):
        is_heading, content = raw_blocks[idx]
        if is_heading and idx + 1 < len(raw_blocks):
            glued = [content]
            idx += 1
            while idx < len(raw_blocks) and raw_blocks[idx][0] and idx + 1 < len(raw_blocks):
                glued.append(raw_blocks[idx][1])
                idx += 1
            glued.append(raw_blocks[idx][1])
            blocks.append("\n\n".join(glued))
        else:
            blocks.append(content)
        idx += 1

    if not blocks:
        return [stripped]

    chunks: list[str] = []
    current = blocks[0]
    for block in blocks[1:]:
        candidate = f"{current}\n\n{block}"
        if len(candidate) <= target:
            current = candidate
        else:
            chunks.append(current)
            current = block
    chunks.append(current)

    if len(chunks) > 1 and len(chunks[-1]) < min_tail:
        chunks[-2] = f"{chunks[-2]}\n\n{chunks[-1]}"
        chunks.pop()
    if max_chunks >= 1 and len(chunks) > max_chunks:
        chunks[max_chunks - 1 :] = ["\n\n".join(chunks[max_chunks - 1 :])]
    return chunks
