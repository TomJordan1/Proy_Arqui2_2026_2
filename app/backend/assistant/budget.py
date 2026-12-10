"""Presupuesto local persistente para solicitudes de TIKU."""
from contextlib import contextmanager
from dataclasses import asdict, dataclass, fields, replace
from datetime import date
import json
from pathlib import Path

from PySide6.QtCore import QIODevice, QLockFile, QSaveFile


class BudgetError(ValueError):
    """Una solicitud no puede reservarse con los límites vigentes."""


LIMIT_RANGES = {
    "input_tokens": (4096, 16_384),
    "output_tokens": (256, 2048),
    "model_calls": (1, 3),
    "retries": (0, 1),
    "daily_tokens": (1000, 1_000_000),
    "tool_calls": (1, 2),
    "automatic_steps": (1, 10_000),
    "automatic_seconds": (1, 180),
    "result_chars": (512, 4096),
}


@dataclass(frozen=True, slots=True)
class TutorLimits:
    input_tokens: int = 8192
    output_tokens: int = 1024
    model_calls: int = 3
    retries: int = 1
    daily_tokens: int = 50_000
    enabled: bool = True
    tool_calls: int = 2
    automatic_steps: int = 256
    automatic_seconds: int = 30
    result_chars: int = 2048

    def __post_init__(self) -> None:
        for name, (low, high) in LIMIT_RANGES.items():
            value = getattr(self, name)
            if type(value) is not int or not low <= value <= high:
                raise ValueError("Un límite del tutor está fuera del intervalo admitido.")
        if type(self.enabled) is not bool:
            raise ValueError("Estado del tutor inválido.")


@dataclass(frozen=True, slots=True)
class Usage:
    prompt: int = 0
    output: int = 0
    reasoning: int = 0
    requests: int = 0
    estimated: int = 0
    tools: int = 0
    retries: int = 0

    @property
    def total(self) -> int:
        return self.prompt + self.output

    @classmethod
    def from_api(cls, raw: object) -> "Usage | None":
        if not isinstance(raw, dict):
            return None
        prompt = raw.get("prompt_tokens")
        output = raw.get("completion_tokens")
        if any(type(n) is not int or not 0 <= n <= 1_000_000 for n in (prompt, output)):
            return None
        total = raw.get("total_tokens", prompt + output)
        if type(total) is not int or total != prompt + output:
            return None
        details = raw.get("completion_tokens_details")
        reasoning = details.get("reasoning_tokens", 0) if isinstance(details, dict) else 0
        return cls(prompt, output, reasoning if type(reasoning) is int and 0 <= reasoning <= output else 0, 1)

    def adjust(self, add: "Usage", subtract: "Usage") -> "Usage":
        return Usage(*(getattr(self, f.name) + getattr(add, f.name) - getattr(subtract, f.name)
                       for f in fields(Usage)))


@dataclass(frozen=True, slots=True)
class Reservation:
    day: str
    usage: Usage


class UsageLedger:
    """Preautoriza tokens de entrada estimados y la salida máxima antes de transmitir."""
    def __init__(self, path: Path, *, today=date.today) -> None:
        self.path = path
        self._today = today
        self.session = Usage()
        self._inflight = QLockFile(str(path.with_suffix(".request.lock")))
        self._inflight.setStaleLockTime(0)

    def _read(self) -> tuple[TutorLimits, dict[str, Usage]]:
        try:
            with self.path.open("rb") as source:
                raw = source.read(16385)
            if len(raw) > 16384:
                raise ValueError()
            data = json.loads(raw)
            if data["version"] != 1:
                raise ValueError()
            limits = TutorLimits(**data["limits"])
            totals = {day: Usage(**value) for day, value in data["days"].items()}
            for day, total in totals.items():
                date.fromisoformat(day)
                if (any(type(value) is not int or value < 0 for value in asdict(total).values())
                        or total.reasoning > total.output or total.estimated > total.requests):
                    raise ValueError()
            return limits, totals
        except FileNotFoundError:
            return TutorLimits(), {}
        except (AttributeError, KeyError, OSError, TypeError, ValueError, RecursionError) as error:
            raise BudgetError("No se pudo leer el consumo local. Se detuvieron las solicitudes.") from error

    def _save(self, limits: TutorLimits, totals: dict[str, Usage]) -> None:
        days = sorted(totals)[-14:]
        data = {"version": 1, "limits": asdict(limits), "days": {key: asdict(totals[key]) for key in days}}
        payload = json.dumps(data, separators=(",", ":")).encode("utf-8")
        out = QSaveFile(str(self.path))
        if not out.open(QIODevice.OpenModeFlag.WriteOnly) or out.write(payload) != len(payload) or not out.commit():
            raise BudgetError("No se pudo guardar el consumo local de DeepSeek.")

    @contextmanager
    def _writing(self):
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
        except OSError as error:
            raise BudgetError("No se pudo abrir el directorio del presupuesto local.") from error
        lock = QLockFile(str(self.path.with_suffix(".lock")))
        if not lock.tryLock(0):
            raise BudgetError("El presupuesto está ocupado en otra ventana TIKU.")
        try:
            yield
        finally:
            lock.unlock()

    def current(self) -> tuple[TutorLimits, Usage]:
        limits, totals = self._read()
        return limits, totals.get(self._today().isoformat(), Usage())

    def configure(self, limits: TutorLimits) -> None:
        with self._writing():
            _, totals = self._read()
            self._save(limits, totals)

    def reserve(self, prompt: int, output: int, *, retry: bool = False) -> Reservation:
        if type(prompt) is not int or type(output) is not int or min(prompt, output) < 0:
            raise BudgetError("La reserva del tutor es inválida.")
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
        except OSError as error:
            raise BudgetError("No se pudo abrir el directorio del presupuesto local.") from error
        if not self._inflight.tryLock(0):
            raise BudgetError("Hay una solicitud de DeepSeek en curso en otra ventana TIKU.")
        charge = Usage(prompt, output, requests=1, estimated=int(prompt + output > 0), retries=int(retry))
        day = self._today().isoformat()
        try:
            with self._writing():
                limits, totals = self._read()
                current = totals.get(day, Usage())
                if not limits.enabled:
                    raise BudgetError("La conexión de TukiTuki AI está desactivada.")
                if prompt > limits.input_tokens or output > limits.output_tokens:
                    raise BudgetError("La solicitud supera los límites configurados de entrada o salida.")
                if current.total + charge.total > limits.daily_tokens:
                    raise BudgetError("El presupuesto diario local no alcanza para esta solicitud. Revisa Consumo.")
                totals[day] = current.adjust(charge, Usage())
                self._save(limits, totals)
                self.session = self.session.adjust(charge, Usage())
        except Exception:
            self._inflight.unlock()
            raise
        return Reservation(day, charge)

    def close(self, reservation: Reservation, actual: Usage | None) -> None:
        try:
            if actual is not None:
                actual = replace(actual, retries=reservation.usage.retries)
                with self._writing():
                    limits, totals = self._read()
                    recorded = totals[reservation.day]
                    totals[reservation.day] = recorded.adjust(actual, reservation.usage)
                    self._save(limits, totals)
                    self.session = self.session.adjust(actual, reservation.usage)
        finally:
            self._inflight.unlock()
