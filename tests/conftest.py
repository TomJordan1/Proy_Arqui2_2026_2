import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

@pytest.fixture(autouse=True)
def block_deepseek_network(monkeypatch):
    from PySide6.QtNetwork import QNetworkAccessManager
    from app.backend.assistant.deepseek_client import DeepSeekClient

    send = DeepSeekClient._send

    def only_mock(self, *args, **kwargs):
        assert not isinstance(self._network, QNetworkAccessManager), "Las pruebas requieren un transporte simulado."
        return send(self, *args, **kwargs)

    monkeypatch.setattr(DeepSeekClient, "_send", only_mock)


@pytest.fixture(scope="session")
def qapp():
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    app.setApplicationName("TIKU Test")
    app.setStyle("Fusion")
    return app
