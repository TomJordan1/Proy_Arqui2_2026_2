import json

import pytest
from PySide6.QtCore import QCoreApplication, QEvent, QObject, QUrl, Signal
from PySide6.QtNetwork import QNetworkReply, QNetworkRequest
from PySide6.QtTest import QTest

from app.backend.assistant.deepseek_client import DeepSeekClient


class Reply(QObject):
    readyRead = Signal()
    finished = Signal()

    def __init__(self, parent):
        super().__init__(parent)
        self.body = b""
        self.aborted = False
        self.done = False
        self.status = None
        self.problem = QNetworkReply.NetworkError.NoError

    def bytesAvailable(self):
        return len(self.body)

    def readAll(self):
        chunk, self.body = self.body, b""
        return chunk

    def attribute(self, attribute):
        assert attribute == QNetworkRequest.Attribute.HttpStatusCodeAttribute
        return self.status

    def error(self):
        return self.problem

    def isFinished(self):
        return self.done

    def abort(self):
        self.aborted = True
        self.done = True
        self.finished.emit()

    def resolve(self, status=None, body=b"", error=None):
        self.status = status
        if error is not None:
            self.problem = error
        self.body = body
        self.done = True
        self.readyRead.emit()
        self.finished.emit()


class NetworkMock(QObject):
    def __init__(self):
        super().__init__()
        self.requests = []

    def get(self, request):
        reply = Reply(self)
        self.requests.append((request, None, reply))
        return reply

    def post(self, request, data):
        reply = Reply(self)
        self.requests.append((request, bytes(data), reply))
        return reply


@pytest.fixture
def api(qapp):
    http = NetworkMock()
    client = DeepSeekClient(network=http, timeout_ms=70)
    received, errors = [], []
    client.completed.connect(lambda number, payload: received.append((number, payload)))
    client.failed.connect(lambda number, failure: errors.append((number, failure.code)))
    yield client, http.requests, received, errors
    client.cancel()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def test_http_shape_only_official_host_and_bearer_header(api):
    client, requests, received, errors = api
    dummy = "token-ficticio-para-test"
    payload = {"model": "deepseek-flash", "messages": []}
    job = client.post_chat(dummy, payload)
    header, body, reply = requests[-1]
    assert header.url() == QUrl("https://api.deepseek.com/chat/completions")
    assert header.rawHeader("Authorization") == f"Bearer {dummy}".encode()
    assert header.attribute(QNetworkRequest.Attribute.RedirectPolicyAttribute) == (
        QNetworkRequest.RedirectPolicy.ManualRedirectPolicy
    )
    assert json.loads(body)["model"] == payload["model"] and dummy.encode() not in body
    reply.resolve(200, b'{"choices":[]}')
    assert received == [(job, {"choices": []})] and not errors
    client.get_balance(dummy)
    header, body, _ = requests[-1]
    assert header.url() == QUrl("https://api.deepseek.com/user/balance") and body is None


@pytest.mark.parametrize("status,body,error,code", [
    (401, b"{}", None, "auth"), (402, b"{}", None, "balance"),
    (429, b"{}", None, "limit"), (302, b"{}", None, "response"),
    (200, b"error de formato", None, "response"),
    (200, b"0" * 400_000, None, "response"),
    (None, b"", QNetworkReply.NetworkError.HostNotFoundError, "offline"),
])
def test_http_errors_are_sanitized(api, status, body, error, code):
    client, requests, received, errors = api
    job = client.get_balance("token-ficticio-para-test")
    requests[-1][2].resolve(status, body, error)
    assert errors == [(job, code)] and not received


def test_timeout_and_cancel_release_request(api):
    client, requests, received, errors = api
    job = client.get_balance("token-ficticio-para-test")
    QTest.qWait(130)
    assert requests[-1][2].aborted and errors == [(job, "timeout")]
    client.get_balance("token-ficticio-para-test")
    reply = requests[-1][2]
    client.cancel()
    assert reply.aborted
    QTest.qWait(110)
    assert not received and errors == [(job, "timeout")]
