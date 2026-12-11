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
_MAP = ("TIKU usa x0 a x31 (todos, incluido sp/x2, y DMEM inician en 0), máx. 256 instrucciones (IMEM 0x0000–0x03FF) "
        "y 1024 B en DMEM little-endian 0x1000–0x13FF (4096–5116), palabras alineadas a 4 bytes y módulo 2³². "
        "El inmediato de lw/sw es de 12 bits (-2048..2047): NUNCA uses lw/sw con base x0 (0(x0) falla con E_DATA_RANGE); "
        "carga primero la base con lui rd, 0x1 (0x1000) o li rd, 0x1000. "
        "Los saltos directos usan etiquetas, JALR pone a cero el bit 0 y un salto tomado exige una instrucción cargada. "
        "ECALL lee a7 (x17): 1=PrintInt(a0), 4=PrintStr(a0), 5=ReadInt→a0, 8=ReadStr(a0=dir,a1=cap), 10=Exit, 11=PrintChar(a0), 12=ReadChar→a0. "
        "Con a7=0 falla (E_ECALL): para salir pon a7=10 (addi x17, x0, 10 o li a7, 10) o termina sin ecall. "
        "En el chat muestra solo las 19 instrucciones base y x0–x31; en propose_assembly_preview sí admite li, la, mv, j, nop, ret, "
        "alias ABI y .data/.text/.asciz/.space/.word (valida en ejecución hasta 512 pasos; usa mode=\"replace\" si hay .data con etiquetas). "
        "Usa # para comentarios (nunca //). "
        "NO existen en TIKU: mul, div, rem, lb, lh, sb, sh, blt, bge, auipc, slli, srli, sra, xori, slti ni punto flotante.")


def compact_json(value: object, *, sort_keys: bool = False) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False, sort_keys=sort_keys)


class KnowledgeBase:
    def __init__(self) -> None:
        self._definitions = dict(_FIXED)
        for spec in INSTRUCTION_CATALOG.values():
            self._definitions[spec.mnemonic.value] = (
                f"{spec.mnemonic.upper()} · formato {spec.format}\n"
                f"{spec.mnemonic} {spec.syntax}\n{spec.description}"
            )
        self.catalogue = "\n".join(
            f"{spec.mnemonic} {spec.syntax} ({spec.format})"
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
    def for_prompt(view: SimulationView, question: str, *, edit: bool = False, detailed: bool = False) -> dict:
        """Selecciona datos de la misma vista; las herramientas pueden ampliar el detalle."""
        rows = view.listing.rows
        text = question.casefold()
        data = {"estado": view.state.value, "pc": f"0x{view.visual_pc:04X}"}
        full = bool(re.search(r"\b(?:todo el|completo|completa|íntegro)\b", text))
        if detailed or (not edit and re.search(r"\b(?:paso|fase|alu|operando|actual|ejecut\w*)\b", text)):
            state = ContextManager.compact(view, question, include_program=False)
            data.update({key: state[key] for key in ("fase", "pc_visible", "paso", "registros_relevantes",
                                                    "diagnostico", "traza") if state[key]})
        mentioned = [int(index) for index in re.findall(r"\bx(\d{1,2})\b", text) if int(index) < 32]
        if mentioned and "registros_relevantes" not in data:
            data["registros"] = {f"x{i}": view.snapshot.registers[i] for i in mentioned}
        if view.pending_input:
            data["entrada_pendiente"] = view.pending_input.service
        if edit or full or re.search(r"\b(?:programa|asm|ensamblador|c[oó]digo|instrucci[oó]n)\b", text):
            selected = rows
            if not full and len(rows) > 16:
                fault = view.diagnostic or next(iter(view.listing.diagnostics), None)
                focus = fault.pc if fault and fault.pc is not None else view.visual_pc
                line = re.search(r"\bl[ií]nea\s+(\d{1,4})\b", text)
                if line:
                    focus = next((row.pc for row in rows if row.line == int(line[1])), focus)
                index = max(0, min(focus // 4 - 4, len(rows) - 12))
                selected = rows[index:index + 12]
            data["programa"] = {"total": len(rows), "asm": [
                [row.pc, row.line, " ".join((*[f"{label}:" for label in row.labels], row.assembly))]
                for row in selected
            ]}
        return data

    @staticmethod
    def compact(view: SimulationView, question: str = "", *, include_program: bool = True) -> dict:
        focus_pc = view.trace.pc_before if view.trace and not view.pending_input else view.visual_pc
        start = max(0, min(focus_pc // 4 - 1, len(view.listing.rows) - 3))
        operands = view.trace.instruction.assembly if view.trace and not view.pending_input else (
            view.listing.rows[focus_pc // 4].assembly if 0 <= focus_pc // 4 < len(view.listing.rows) else "")
        register_terms = re.compile(r"\bx([0-9]|[12][0-9]|3[01])\b", re.I)
        indices = tuple(dict.fromkeys(map(int, register_terms.findall(question + "\n" + operands))))[:8]
        addresses = [int(text, 16) for text in re.findall(r"\b0x[0-9a-f]{1,8}\b", question, re.I)]
        if view.trace and view.trace.mem_access:
            addresses.append(view.trace.mem_access.address)
        if "memori" in question.casefold() or "dmem" in question.casefold():
            addresses += [int(text) for text in re.findall(r"\b[45]\d{3}\b", question)]
            if not addresses:
                addresses.extend(DATA_BASE + i for i in range(0, DATA_SIZE, 4)
                                 if view.snapshot.memory[i:i + 4] != b"\0\0\0\0")
        memory = {}
        for address in dict.fromkeys(address & ~3 for address in addresses if DATA_BASE <= address < DATA_BASE + DATA_SIZE):
            i = address - DATA_BASE
            memory[f"0x{address:04X}"] = int.from_bytes(view.snapshot.memory[i:i + 4], "little")
            if len(memory) == 4:
                break
        context = {
            "estado": view.state.value,
            "version": view.snapshot.program_version,
            "paso": view.snapshot.step,
            "ultimo_paso_confirmado": view.confirmed.step,
            "fase": _PHASES[view.phase_index] if 0 <= view.phase_index < 4 and not view.pending_input else None,
            "pc_visible": f"0x{view.visual_pc:04X}",
            "pc_confirmado_en_esta_traza": f"0x{view.snapshot.pc:04X}",
            "registros_relevantes": {f"x{i}": view.snapshot.registers[i] for i in indices},
            "memoria_relevante": memory,
            "traza": ContextManager.trace(view.trace, view.phase_index) if view.trace and not view.pending_input else None,
            "diagnostico": asdict(view.diagnostic) if view.diagnostic else (
                asdict(view.listing.diagnostics[0]) if view.listing.diagnostics else None),
        }
        if view.pending_input:
            context["entrada_pendiente"] = {"servicio": view.pending_input.service, "pc": context["pc_visible"]}
        if include_program:
            context["programa"] = {"total_fichas": len(view.draft.tiles), "desde_ficha": start,
                                   "filas": [ContextManager.row(row) for row in view.listing.rows[start:start + 3]]}
        return context

    @staticmethod
    def row(row: ListingRow) -> dict:
        return {
            "pc": f"0x{row.pc:04X}", "linea": row.line, "asm": row.assembly[:144],
            "palabra": f"0x{row.word:08X}" if row.word is not None else None,
            "etiquetas": [label[:48] for label in row.labels[:3]],
        }

    @staticmethod
    def trace(trace: StepTrace, phase: int = 3) -> dict:
        return {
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

    @staticmethod
    def messages(turns: Iterable[tuple[str, str]], window: int = 10) -> list[dict[str, str]]:
        history = tuple(turns)
        recent = history[-window:]
        older = history[:-window]
        messages: list[dict[str, str]] = []
        if older:
            topics = "; ".join(q.strip().splitlines()[0][:80] for q, _ in older[-6:] if q.strip())
            if topics:
                messages.append({"role": "user", "content": f"Resumen de consultas anteriores de esta sesión: {topics}"})
                messages.append({"role": "assistant", "content": "Entendido, tendré en cuenta ese contexto previo."})
        for question, answer in recent:
            messages.append({"role": "user", "content": question[:1600]})
            messages.append({"role": "assistant", "content": answer[:1800]})
        return messages
