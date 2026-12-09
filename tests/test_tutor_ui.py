from time import perf_counter

import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QLineEdit, QMessageBox

from app.backend.assistant.tools import PROPOSE
from app.backend.contracts import SessionState
from app.main import create_window
from test_tutor import TEST_KEY, MockDeepSeek, answer, call_tool, proposal, tool_calls
from test_ui import click, wait_until


@pytest.fixture
def desk(qapp, tmp_path, monkeypatch):
    monkeypatch.setattr(QMessageBox, "question", lambda *args, **kwargs: QMessageBox.StandardButton.Discard)
    client = MockDeepSeek()
    window = create_window(tmp_path / "programs", sound=False, tutor_client=client)
    window.resize(1280, 720)
    window.show()
    QTest.qWait(55)
    yield window, client
    window.close()
    window.deleteLater()
    qapp.processEvents()


def test_masked_credentials_and_offline_guide(desk):
    window, client = desk
    dock, tutor = window.builder_dock, window.tutor
    assert window.listing.isVisible()
    click(dock.tutor_tab)
    assert dock.panel.isVisible() and dock.badge.text() == "Sin configurar"
    click(dock.key_button)
    keyfield = dock.panel.key_input
    assert keyfield.isVisible() and keyfield.echoMode() == QLineEdit.EchoMode.Password
    QTest.keyClicks(keyfield, TEST_KEY)
    click(dock.panel.save_key)
    assert keyfield.text() == "" and not client.calls
    click(dock.panel.balance)
    assert dock.badge.text() == "Procesando"
    client.respond({"is_available": True})
    assert dock.badge.text() == "Conectado"
    assert TEST_KEY not in dock.panel.history.toPlainText()
    click(dock.panel.remove_key)
    assert dock.badge.text() == "Sin configurar" and keyfield.text() == ""
    click(window.step)
    assert window.guide.isVisible()
    assert window.session.snapshot.registers[1] == 7


def test_tutor_remains_visible_and_usable_during_clear_and_running(desk):
    window, client = desk
    dock, tutor = window.builder_dock, window.tutor
    click(dock.size_button)
    dock.panel.prompt.setText("¿Qué hace add?")
    click(dock.panel.send)
    original = dock.panel.history.toPlainText()
    assert "Referencia local" in original and not client.calls
    click(window.show_clean)
    click(window.eraser)
    click(window.track.rows[0].body)
    assert dock.panel.isVisible() and dock.panel.history.toPlainText() == original
    click(window.undo)
    QTest.mousePress(window.clear_all, Qt.MouseButton.LeftButton)
    wait_until(lambda: window.cleaner.busy, seconds=1.45)
    assert dock.tutor_tab.isEnabled() and dock.panel.send.isEnabled()
    assert dock.panel.history.toPlainText() == original
    QTest.mouseRelease(window.clear_all, Qt.MouseButton.LeftButton)
    wait_until(lambda: not window.cleaner.busy, seconds=2.0)
    assert not window.session.draft.tiles and dock.panel.history.toPlainText() == original
    click(window.undo)
    assert tutor.configure(TEST_KEY, False)
    click(dock.panel.explain)
    assert tutor.busy
    start = perf_counter()
    click(window.step)
    assert perf_counter() - start < 0.2 and window.session.snapshot.step == 1
    assert dock.panel.cancel.isEnabled()
    click(dock.panel.cancel)
    assert not tutor.busy and window.session.state == SessionState.PAUSED
    click(dock.asm_tab)
    click(dock.tutor_tab)
    assert "Referencia local" in dock.panel.history.toPlainText()


def test_accept_button_is_the_only_path_from_preview_to_program(desk):
    window, client = desk
    dock, tutor = window.builder_dock, window.tutor
    assert tutor.configure(TEST_KEY, False)
    click(dock.size_button)
    original = window.session.draft
    click(dock.panel.propose)
    client.respond(tool_calls(call_tool(PROPOSE, proposal())))
    client.respond(answer("Hay una ficha en la vista previa."))
    assert dock.panel.accept.isEnabled() and dock.panel.preview_rows.count() == 1
    assert window.track.tiles == original.tiles and window.session.snapshot.step == 0
    click(window.step)
    assert window.guide.isVisible()
    panel_right = dock.panel.mapTo(window.root, dock.panel.rect().topRight()).x()
    assert window.guide.x() > panel_right
    click(dock.panel.accept)
    assert tutor.preview is None and len(window.track.tiles) == 1
    click(window.undo)
    assert window.session.draft == original
    click(dock.panel.propose)
    client.respond(tool_calls(call_tool(PROPOSE, proposal())))
    client.respond(answer("Vista previa nuevamente."))
    click(window.library.buttons[original.tiles[0].mnemonic])
    assert tutor.preview and not dock.panel.accept.isEnabled()
    assert "El borrador cambió" in dock.panel.preview_note.text()
