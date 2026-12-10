"""Peticiones asíncronas al servicio oficial de DeepSeek."""
from dataclasses import dataclass, field
import json

from PySide6.QtCore import QByteArray, QObject, QTimer, Qt, QUrl, Signal
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest

from app.backend.assistant.stream import SseCompletion

MODEL = "deepseek-flash"
API_BASE = "https://api.deepseek.com"
TIMEOUT_MS = 50_000
_MAX_RESPONSE = 384 * 1024
_ATTR = QNetworkRequest.Attribute
_ENDPOINTS = {"chat": "/chat/completions", "balance": "/user/balance"}


@dataclass(frozen=True, slots=True)
class ApiFailure:
    code: str
    message: str


_HTTP_ERRORS = {
    400: ApiFailure("request", "TukiTuki AI rechazó la solicitud. Intenta una consulta más breve."),
    401: ApiFailure("auth", "TukiTuki AI rechazó la clave. Comprueba o sustituye tu clave."),
    402: ApiFailure("balance", "La cuenta configurada no dispone de saldo para consultas."),
    403: ApiFailure("auth", "TukiTuki AI denegó el acceso. Comprueba la clave y los permisos de la cuenta."),
    408: ApiFailure("timeout", "TukiTuki AI tardó demasiado en responder. Puedes volver a intentarlo."),
    413: ApiFailure("request", "La consulta supera el tamaño admitido. Reduce el alcance."),
    422: ApiFailure("request", "TukiTuki AI no pudo procesar el formato de la solicitud."),
    429: ApiFailure("limit", "TukiTuki AI alcanzó un límite de uso. Espera antes de intentar de nuevo."),
    504: ApiFailure("timeout", "TukiTuki AI tardó demasiado en responder. Puedes volver a intentarlo."),
}
TIMEOUT = ApiFailure("timeout", "Se agotó el tiempo de espera de TukiTuki AI. Puedes volver a intentarlo.")
INVALID = ApiFailure("response", "TukiTuki AI devolvió una respuesta inválida. Intenta otra consulta.")
_OFFLINE = ApiFailure("offline", "No se pudo conectar con TukiTuki AI. Comprueba la conexión a Internet.")
_UNAVAILABLE = ApiFailure("service", "El servicio de TukiTuki AI no está disponible en este momento.")


@dataclass(slots=True)
class _Request:
    number: int
    reply: QNetworkReply
    body: bytearray = field(default_factory=bytearray)
    stream: SseCompletion | None = None
    received: int = 0


class DeepSeekClient(QObject):
    completed = Signal(int, object)
    failed = Signal(int, object)
    progress = Signal(int, str)

    def __init__(self, parent: QObject | None = None, *, network: QNetworkAccessManager | None = None,
                 timeout_ms: int = TIMEOUT_MS):
        super().__init__(parent)
        self._network = network if network is not None else QNetworkAccessManager(self)
        self._timeout_ms = max(1, min(TIMEOUT_MS, timeout_ms))
        self._pending: _Request | None = None
        self._serial = 0
        self._timer = QTimer(self, singleShot=True, timerType=Qt.TimerType.PreciseTimer)
        self._timer.timeout.connect(self._expire)

    def post_chat(self, key: str, payload: dict) -> int:
        body = json.dumps(payload, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")
        return self._send("chat", key, body, stream=payload.get("stream") is True)

    def get_balance(self, key: str) -> int:
        return self._send("balance", key)

    def _send(self, endpoint: str, key: str, body: bytes | None = None, *, stream: bool = False) -> int:
        if self._pending is not None:
            raise RuntimeError("Hay una solicitud de DeepSeek en curso.")
        request = QNetworkRequest(QUrl(API_BASE + _ENDPOINTS[endpoint]))
        request.setAttribute(_ATTR.RedirectPolicyAttribute, QNetworkRequest.RedirectPolicy.ManualRedirectPolicy)
        for attribute in (_ATTR.CookieLoadControlAttribute, _ATTR.CookieSaveControlAttribute,
                          _ATTR.AuthenticationReuseAttribute):
            request.setAttribute(attribute, QNetworkRequest.LoadControl.Manual)
        request.setRawHeader(b"Authorization", b"Bearer " + key.encode("ascii"))
        request.setRawHeader(b"Accept", b"text/event-stream" if stream else b"application/json")
        if body is not None:
            request.setRawHeader(b"Content-Type", b"application/json; charset=utf-8")
            reply = self._network.post(request, QByteArray(body))
        else:
            reply = self._network.get(request)
        self._serial += 1
        number = self._serial
        self._pending = _Request(number, reply, stream=SseCompletion() if stream else None)
        reply.readyRead.connect(lambda: self._consume(number))
        reply.finished.connect(lambda: self._finish(number))
        self._timer.start(self._timeout_ms)
        if reply.isFinished():
            QTimer.singleShot(0, self, lambda: self._finish(number))
        return number

    def _consume(self, number: int) -> bool:
        pending = self._pending
        if pending is None or pending.number != number:
            return False
        available = pending.reply.bytesAvailable()
        if available > _MAX_RESPONSE - pending.received:
            self._fail(number, INVALID)
            return False
        if available:
            incoming = bytes(pending.reply.readAll())
            pending.received += len(incoming)
            if pending.stream is not None and pending.reply.attribute(_ATTR.HttpStatusCodeAttribute) == 200:
                try:
                    text = pending.stream.feed(incoming)
                except (AttributeError, IndexError, KeyError, TypeError, ValueError, RecursionError):
                    self._fail(number, INVALID)
                    return False
                if text:
                    self.progress.emit(number, text)
            else:
                pending.body.extend(incoming)
        return self._pending is pending

    def _finish(self, number: int) -> None:
        if not self._consume(number):
            return
        pending = self._pending
        reply = pending.reply
        status = reply.attribute(_ATTR.HttpStatusCodeAttribute)
        if status in _HTTP_ERRORS:
            self._fail(number, _HTTP_ERRORS[status])
        elif status is not None and status != 200:
            self._fail(number, _UNAVAILABLE if status >= 500 else INVALID)
        elif reply.error() != QNetworkReply.NetworkError.NoError:
            self._fail(number, _OFFLINE)
        else:
            try:
                payload = pending.stream.finish() if pending.stream is not None else json.loads(pending.body)
                if not isinstance(payload, dict):
                    raise ValueError()
            except (AttributeError, IndexError, KeyError, TypeError, ValueError, RecursionError):
                self._fail(number, INVALID)
                return
            self._retire()
            self.completed.emit(number, payload)

    def _fail(self, number: int, failure: ApiFailure) -> None:
        if self._pending is not None and self._pending.number == number:
            self._retire()
            self.failed.emit(number, failure)

    def _expire(self) -> None:
        if self._pending is not None:
            self._fail(self._pending.number, TIMEOUT)

    def cancel(self) -> None:
        if self._pending is not None:
            self._retire()

    def _retire(self) -> None:
        pending, self._pending = self._pending, None
        self._timer.stop()
        if not pending.reply.isFinished():
            pending.reply.abort()
        pending.reply.deleteLater()
