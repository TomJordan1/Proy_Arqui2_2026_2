"""Servicios de consola del entorno educativo. Todos operan sobre la DMEM simulada."""
from dataclasses import dataclass
import re

from app.backend.contracts import ConsoleEffect, ConsoleRequest, CpuSnapshot, DATA_BASE, DATA_SIZE, WORD_MASK
from app.backend.core.encoding import sign_extend

SERVICES = {
    1: "PrintInt", 4: "PrintString", 5: "ReadInt", 8: "ReadString",
    10: "Exit", 11: "PrintChar", 12: "ReadChar",
}
_INTEGER = re.compile(r"[+-]?[0-9]{1,10}")


class ConsoleWait(Exception):
    def __init__(self, request: ConsoleRequest):
        super().__init__(request.prompt)
        self.request = request


class ConsoleFault(ValueError):
    """El programa solicitó un servicio inválido o un acceso fuera de DMEM."""


class InputError(ValueError):
    """La entrada no se consumió y el programa sigue en espera."""


@dataclass(frozen=True, slots=True)
class Reply:
    effect: ConsoleEffect
    result: int | None = None
    data: bytes = b""
    halt: bool = False


def _range(address: int, length: int = 1) -> int:
    start = address - DATA_BASE
    if length < 1 or not 0 <= start <= DATA_SIZE - length:
        raise ConsoleFault(f"Búfer de consola inválido en 0x{address:04X} para {length} bytes.")
    return start


def _read_int(text: str) -> int:
    value = text.strip()
    if not _INTEGER.fullmatch(value) or not -(1 << 31) <= int(value) < (1 << 31):
        raise InputError("Introduce un entero decimal entre −2147483648 y 2147483647.")
    return int(value) & WORD_MASK


def _read_string(text: str, capacity: int) -> bytes:
    if len(text) > DATA_SIZE or "\0" in text or "\n" in text or "\r" in text:
        raise InputError("Introduce una sola línea de texto sin caracteres nulos.")
    raw = text.encode("utf-8")
    data = raw[:capacity - 1].decode("utf-8", errors="ignore").encode("utf-8")
    if len(raw) < capacity - 1:
        data += b"\n"
    return data + b"\0"


def environment_call(snapshot: CpuSnapshot, entered: str | None) -> Reply:
    a0, a1, service = snapshot.registers[10], snapshot.registers[11], snapshot.registers[17]
    if service not in SERVICES:
        raise ConsoleFault(f"El servicio ECALL {service} no está disponible en el entorno de TIKU.")
    if service == 1:
        return Reply(ConsoleEffect(service, "La consola imprime el entero con signo de a0.",
                                   output=str(sign_extend(a0, 32))))
    if service == 11:
        return Reply(ConsoleEffect(service, "La consola imprime el byte bajo de a0.", output=chr(a0 & 255)))
    if service == 4:
        start = _range(a0)
        end = snapshot.memory.find(0, start)
        if end < 0:
            raise ConsoleFault("PrintString necesita un byte nulo antes del final de DMEM.")
        text = snapshot.memory[start:end].decode("utf-8", errors="replace")
        return Reply(ConsoleEffect(service, "La consola imprime una cadena UTF-8 de DMEM.",
                                   output=text, address=a0, size=end - start + 1))
    if service == 10:
        return Reply(ConsoleEffect(service, "Exit finaliza el programa con código 0."), halt=True)

    if service == 8:
        _range(a0, a1)
    if entered is None:
        raise ConsoleWait(ConsoleRequest(service, snapshot.pc, a0 if service == 8 else 0, a1 if service == 8 else 0))
    if service == 5:
        value = _read_int(entered)
        return Reply(ConsoleEffect(service, "La consola entrega el entero leído en a0.",
                                   entered=str(sign_extend(value, 32))), result=value)
    if service == 12:
        if len(entered) != 1 or ord(entered) > 255 or entered in "\r\n\0":
            raise InputError("Introduce un solo carácter del juego de 8 bits.")
        return Reply(ConsoleEffect(service, "La consola entrega el carácter leído en a0.",
                                   entered=entered), result=ord(entered))
    try:
        data = _read_string(entered, a1)
    except UnicodeEncodeError as exc:
        raise InputError("Introduce caracteres de texto UTF-8 válidos.") from exc
    return Reply(ConsoleEffect(service, f"La consola escribe {len(data)} bytes en DMEM.",
                               entered=data.rstrip(b"\0\n").decode("utf-8"), address=a0, size=len(data)), data=data)
