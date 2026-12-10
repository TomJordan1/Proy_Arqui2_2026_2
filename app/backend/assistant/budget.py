"""Consumo informado por DeepSeek y preferencias locales de TukiTuki AI."""
from contextlib import contextmanager
from dataclasses import asdict, dataclass, fields, replace
from datetime import date
import json
from pathlib import Path

from PySide6.QtCore import QIODevice, QLockFile, QSaveFile


class BudgetError(ValueError):
    """No pudo aplicarse una preferencia o escribirse el registro local."""


class DailyLimit(BudgetError):
    """El usuario alcanzó su tope diario voluntario."""


LIMIT_RANGES = {
    "output_tokens": (256, 4096),
    "model_calls": (1, 6),
    "retries": (0, 1),
    "tool_calls": (1, 8),
    "automatic_steps": (1, 10_000),
    "automatic_seconds": (1, 180),
    "result_chars": (512, 12_000),
}


@dataclass(frozen=True, slots=True)
class TutorLimits:
    output_tokens: int = 4096
    model_calls: int = 6
    retries: int = 1
    daily_tokens: int | None = None
    enabled: bool = True
    tool_calls: int = 8
    automatic_steps: int = 256
    automatic_seconds: int = 30
    result_chars: int = 8000

    def __post_init__(self) -> None:
        for name, (low, high) in LIMIT_RANGES.items():
            value = getattr(self, name)
            if type(value) is not int or not low <= value <= high:
                raise ValueError("Un límite del tutor está fuera del intervalo admitido.")
        if self.daily_tokens is not None and (type(self.daily_tokens) is not int or not 1000 <= self.daily_tokens <= 1_000_000):
            raise ValueError("El límite diario voluntario está fuera del intervalo admitido.")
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
    cached: int = 0
    unreported: int = 0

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
        cached = raw.get("prompt_cache_hit_tokens", 0)
        return cls(prompt, output, reasoning if type(reasoning) is int and 0 <= reasoning <= output else 0,
                   requests=1, cached=cached if type(cached) is int and 0 <= cached <= prompt else 0)

    def adjust(self, add: "Usage", subtract: "Usage") -> "Usage":
        return Usage(*(getattr(self, f.name) + getattr(add, f.name) - getattr(subtract, f.name)
                       for f in fields(Usage)))


@dataclass(frozen=True, slots=True)
class Reservation:
    day: str
    usage: Usage
    saved: bool
    locked: bool


class UsageLedger:
    """Contabiliza solicitudes y concilia el uso confirmado por el proveedor."""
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
            version = data["version"]
            if version not in (1, 2):
                raise ValueError()
            settings = data["limits"]
            if version == 1:
                # V1 no distinguía un tope heredado del predeterminado de uno elegido.
                settings = {name: settings[name] for name in ("enabled", "automatic_steps", "automatic_seconds",
                            "daily_tokens") if name in settings}
                if settings.get("daily_tokens") == 50_000:
                    settings["daily_tokens"] = None
            limits = TutorLimits(**settings)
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
            raise BudgetError("El registro local de consumo no está disponible.") from error

    def _save(self, limits: TutorLimits, totals: dict[str, Usage]) -> None:
        days = sorted(totals)[-14:]
        data = {"version": 2, "limits": asdict(limits), "days": {key: asdict(totals[key]) for key in days}}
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

    def statistics(self) -> tuple[TutorLimits, Usage, Usage]:
        limits, totals = self._read()
        accumulated = Usage()
        for day in totals.values():
            accumulated = accumulated.adjust(day, Usage())
        return limits, totals.get(self._today().isoformat(), Usage()), accumulated

    def configure(self, limits: TutorLimits) -> None:
        with self._writing():
            _, totals = self._read()
            self._save(limits, totals)

    def reserve(self, *, retry: bool = False, enforce: bool = True) -> Reservation:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
        except OSError:
            pass
        locked = self._inflight.tryLock(0)
        if not locked and self._inflight.error() == QLockFile.LockError.LockFailedError:
            raise BudgetError("Hay una solicitud de DeepSeek en curso en otra ventana TIKU.")
        charge = Usage(requests=1, retries=int(retry))
        day = self._today().isoformat()
        saved = False
        try:
            try:
                with self._writing():
                    limits, totals = self._read()
                    current = totals.get(day, Usage())
                    if enforce and limits.daily_tokens is not None and current.total >= limits.daily_tokens:
                        raise DailyLimit("Se alcanzó el límite diario voluntario. Puedes cambiarlo en Consumo.")
                    totals[day] = current.adjust(charge, Usage())
                    self._save(limits, totals)
                    saved = True
            except DailyLimit:
                raise
            except BudgetError:
                pass
            self.session = self.session.adjust(charge, Usage())
            return Reservation(day, charge, saved, locked)
        except Exception:
            if locked:
                self._inflight.unlock()
            raise

    def close(self, reservation: Reservation, actual: Usage | None, *, unreported: bool = True) -> None:
        charge = reservation.usage
        actual = replace(actual, retries=charge.retries) if actual is not None else (
            replace(charge, unreported=int(unreported)))
        self.session = self.session.adjust(actual, charge)
        try:
            if reservation.saved:
                with self._writing():
                    limits, totals = self._read()
                    recorded = totals.get(reservation.day, charge)
                    totals[reservation.day] = recorded.adjust(actual, charge)
                    self._save(limits, totals)
        finally:
            if reservation.locked:
                self._inflight.unlock()
