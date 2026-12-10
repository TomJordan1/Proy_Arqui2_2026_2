from time import perf_counter

import pytest
from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices, QFont, QTextDocument
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLineEdit, QMessageBox

from app.backend.assistant.tools import PROPOSE
from app.backend.contracts import SessionState
from app.frontend.editor.tutor_history import external_link
from app.main import create_window
from test_tutor import TEST_KEY, MockDeepSeek, answer, call_tool, proposal, tool_calls
from test_ui import click, wait_until


@pytest.fixture
def desk(qapp, tmp_path, monkeypatch):
    client = MockDeepSeek()
    window = create_window(tmp_path / "programs", sound=False, tutor_client=client)
    monkeypatch.setattr(window, "_confirm_program", lambda *args: QMessageBox.StandardButton.Discard)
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
    click(dock.tutor_tab)
    click(dock.size_button)
    dock.panel.prompt.setText("¿Qué hace add?")
    click(dock.panel.send)
    original = dock.panel.history.toPlainText()
    assert "TukiTuki AI" in original and not client.calls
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
    assert "TukiTuki AI" in dock.panel.history.toPlainText()


def test_accept_button_is_the_only_path_from_preview_to_program(desk):
    window, client = desk
    dock, tutor = window.builder_dock, window.tutor
    assert tutor.configure(TEST_KEY, False)
    click(dock.tutor_tab)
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


def test_streaming_markdown_preserves_history_and_only_copies_code(desk, monkeypatch):
    window, client = desk
    panel = window.builder_dock.panel
    window.builder_dock.show_tutor(expand=True)
    assert window.tutor.configure(TEST_KEY, False)
    assert window.tutor.ask("¿Qué hace ADDI?")
    prior = panel.history.toPlainText()
    assert window.tutor.ask("Resume la función del registro destino de este programa")
    partials = []
    window.tutor.response_partial.connect(partials.append)
    client.progress.emit(client.active, "## Registros\n\n**Destino")
    client.progress.emit(client.active, "** y operando. " + TEST_KEY[:10])
    QTest.qWait(95)
    rendered = panel.history.toPlainText()
    assert len(partials) == 1 and TEST_KEY[:10] not in rendered
    assert "Generando" in rendered and prior in rendered
    assert "Destino" in rendered and "**Destino**" not in rendered
    body = ("## Registros\n\n**Destino** y *operando*.\n\n1. Lee `x2`.\n2. Escribe `x3`.\n\n"
            "```asm\naddi x3, x2, 1\n```\n\n---\n\n| A | B |\n|---|---|\n| x2 | x3 |\n\n"
            "![recurso](https://example.test/a.png) [manual](https://example.test/manual) "
            "<script>contenido activo</script>")
    client.respond(answer(body))
    rendered = panel.history.toPlainText()
    assert "Generando" not in rendered and rendered.count("Registros") == 1 and prior in rendered
    assert "[Imagen omitida]" in rendered and "example.test" not in rendered
    bold = panel.history.document().find("Destino", 0, QTextDocument.FindFlag.FindCaseSensitively)
    assert bold.charFormat().fontWeight() == QFont.Weight.Bold
    assert panel.copy_code.isVisible() and panel.history.latest_code == "addi x3, x2, 1"
    copied = []
    clipboard = type("Clipboard", (), {"setText": staticmethod(copied.append)})()
    monkeypatch.setattr(QApplication, "clipboard", lambda: clipboard)
    click(panel.copy_code)
    assert copied == ["addi x3, x2, 1"]
    opened = []
    monkeypatch.setattr(QDesktopServices, "openUrl", lambda url: opened.append(url.toString()) or True)
    assert not external_link(QUrl("file:///C:/private.txt"))
    assert not external_link(QUrl("javascript:alert(1)"))
    assert not external_link(QUrl("https://user:secret@example.test/manual"))
    assert external_link(QUrl("https://example.test/manual"))
    assert opened == ["https://example.test/manual"]


def test_tutor_html_rendering_activity_and_exercise_card(desk):
    window, client = desk
    dock, tutor = window.builder_dock, window.tutor
    assert "TukiTuki AI listo" in dock.panel.history.placeholderText()

    # size_button on asm_tab expands assembly listing without switching to Tutor
    click(dock.size_button)
    assert dock.stack.currentWidget() is window.listing and dock.size_button.text() == "Contraer"
    click(dock.size_button)
    assert dock.stack.currentWidget() is window.listing and dock.size_button.text() == "Ampliar"

    click(dock.tutor_tab)
    assert tutor.configure(TEST_KEY, False)
    click(dock.panel.explain)
    assert dock.panel.activity_bar.isVisible()
    client.respond(tool_calls(call_tool("get_simulator_detail", {"scope": "estado"})))
    assert "Leyendo estado del procesador" in dock.panel.activity_label.text()
    client.respond(answer(
        "### Estado\n"
        "Revisa **x1** con `addi x1, x0, 7`.\n\n"
        "| PC | Instrucción |\n"
        "|---|---|\n"
        "| 0x0000 | `addi x2, x0, 5` |\n"
        "- Paso siguiente: ejecuta `Paso`"
    ))
    assert not dock.panel.activity_bar.isVisible()
    html_out = dock.panel.history.toHtml()
    assert "font-weight:700" in html_out
    assert "Instrucción" in dock.panel.history.toPlainText() and "|---" not in dock.panel.history.toPlainText()

    # Pending proposal badge stays visible on tab even when collapsed
    click(dock.panel.propose)
    client.respond(tool_calls(call_tool(PROPOSE, proposal())))
    client.respond(answer("Propuesta lista."))
    assert "Propuesta" in dock.tutor_tab.text()
    click(dock.size_button)
    assert dock.panel.proposal.isVisible() and not dock.panel.preview_rows.isVisible() and "Propuesta" in dock.tutor_tab.text()

    # Exercise card & goal chip feedback
    click(dock.panel.new_exercise)
    client.respond(answer('{"title":"Carga 7","statement":"Deja 7 en x1.","goals":[{"kind":"register","location":1,"value":7}]}'))
    assert dock.panel.exercise_card.isVisible()
    assert dock.panel.exercise_title.text() == "Carga 7"
    click(window.run)
    wait_until(lambda: window.session.state == SessionState.FINISHED, seconds=3.0)
    click(dock.panel.check)
    assert dock.panel._goal_chips[0].property("goalState") == "ok"


def test_explain_step_uses_auto_tool_choice_and_continuation_omits_repeated_header(desk):
    window, client = desk
    dock, tutor = window.builder_dock, window.tutor
    click(dock.tutor_tab)
    assert tutor.configure(TEST_KEY, False)

    click(dock.panel.explain)
    assert client.calls[-1].payload["tool_choice"] == "auto"

    long_reply = (
        "Primer bloque explicando que en IF se lee la instrucción de IMEM usando el PC actual "
        "y se prepara el decodificador para identificar los registros fuente.\n\n"
        "Segundo bloque explicando que en EX la ALU calcula el resultado y en WB se escribe el "
        "valor final en el registro destino, actualizando el PC visible al destino.\n\n"
        "Tercer bloque con la conclusión final sobre el estado de los registros activos en el paso."
    )
    client.respond(answer(long_reply))
    plain = dock.panel.history.toPlainText()
    assert plain.count("TukiTuki AI") == 1
    assert "Primer bloque" in plain and "Tercer bloque" in plain
    click(dock.panel.new_chat)
    assert not dock.panel.history.toPlainText()


def test_proposal_copy_button_and_permanent_history_clear(desk, monkeypatch):
    window, client = desk
    dock, tutor = window.builder_dock, window.tutor
    panel = dock.panel
    click(dock.tutor_tab)
    assert tutor.configure(TEST_KEY, False)
    assert not panel.history_button.isVisible()
    assert panel.copy_code.text() == "Copiar último texto"

    from app.backend.assistant.tools import SOURCE
    assert not hasattr(panel, "mode")
    assert panel.propose.isEnabled()
    assert tutor.ask("Dame un programa que sume")
    client.respond(tool_calls(call_tool(SOURCE, {
        "source": "addi x1, x0, 4\naddi x2, x0, 5\nadd x3, x1, x2",
        "mode": "replace",
        "explanation_es": "Suma 4 y 5 en x3.",
    })))
    client.respond(answer("Revisa la propuesta."))
    assert panel.proposal.isVisible() and panel.copy_proposal.isVisible()
    assert panel.history_button.isVisible()

    copied = []
    clipboard = type("Clipboard", (), {"setText": staticmethod(copied.append)})()
    monkeypatch.setattr(QApplication, "clipboard", lambda: clipboard)
    click(panel.copy_proposal)
    assert copied == ["addi x1, x0, 4\naddi x2, x0, 5\nadd x3, x1, x2"]

    from PySide6.QtWidgets import QMessageBox
    monkeypatch.setattr(QMessageBox, "question", lambda *args, **kwargs: QMessageBox.StandardButton.Yes)
    assert tutor.clear_history()
    assert not panel.history_button.isVisible()
    assert not panel.proposal.isVisible()
    assert not panel.history.toPlainText()


def test_long_reply_splits_without_repeating_tutor_header(desk):
    window, client = desk
    dock, tutor = window.builder_dock, window.tutor
    click(dock.tutor_tab)
    assert tutor.configure(TEST_KEY, False)
    assert tutor.ask("Explica la ruta de datos completa")
    long_text = (
        "## Fase IF\n\n" + ("En IF se lee la instrucción desde IMEM usando el PC actual. " * 8).strip()
        + "\n\n## Fase EX\n\n" + ("En EX la ALU opera con los registros leídos en ID y calcula el resultado. " * 8).strip()
        + "\n\n## Fase WB\n\n" + ("En WB se escribe el resultado en el registro destino y avanza el PC. " * 8).strip()
    )
    client.respond(answer(long_text))
    plain = dock.panel.history.toPlainText()
    assert plain.count("TukiTuki AI") >= 2
    assert "Fase IF" in plain and "Fase EX" in plain and "Fase WB" in plain

    from app.backend.contracts import TutorMessage
    dock.panel.history.add_message(TutorMessage("TukiTuki AI", "\n\n- **Orden importa**: primero `sw`."))
    doc = dock.panel.history.document()
    item_cur = doc.find("Orden importa", 0)
    assert not item_cur.isNull()
    assert item_cur.block().textList() is not None
    assert item_cur.block().previous().text() == "TukiTuki AI"


def test_markdown_headings_have_uniform_compact_size_and_no_raw_html(desk):
    window, client = desk
    dock, tutor = window.builder_dock, window.tutor
    click(dock.tutor_tab)
    assert tutor.configure(TEST_KEY, False)
    assert tutor.ask("Resume los tamaños")
    client.respond(answer("# Título H1\n\n## Título H2\n\n### Título H3\n\nTexto normal con `addi` y <b>crudo</b>."))

    doc = dock.panel.history.document()
    sizes = []
    for label in ("Título H1", "Título H2", "Título H3"):
        cur = doc.find(label, 0)
        assert not cur.isNull()
        sizes.append(cur.charFormat().fontPointSize())
    assert sizes == [10.5, 10.5, 10.5]

    normal = doc.find("Texto normal", 0)
    assert normal.charFormat().fontPointSize() == 10.0
    inline = doc.find("addi", 0)
    assert inline.charFormat().fontPointSize() == 9.5
    assert "<b>crudo</b>" not in dock.panel.history.toHtml() or "crudo" in dock.panel.history.toPlainText()
    # Verificar que <b> no se interpretó como negrita HTML
    raw_b = doc.find("crudo", 0)
    assert not raw_b.isNull() and raw_b.charFormat().fontWeight() != QFont.Weight.Bold


def test_split_reply_preserves_latest_code_for_copy_button(desk):
    window, client = desk
    dock, tutor = window.builder_dock, window.tutor
    panel = dock.panel
    click(dock.tutor_tab)
    assert tutor.configure(TEST_KEY, False)
    assert tutor.ask("Dame un programa y explícalo en detalle")
    code = "addi x1, x0, 3\naddi x2, x1, 4"
    reply = (
        f"```asm\n{code}\n```\n\n"
        + ("La primera instrucción inicializa x1 con el valor inmediato 3 usando x0 como base fija. " * 6).strip()
        + "\n\n"
        + ("La segunda instrucción suma 4 al contenido de x1 y guarda el resultado final 7 en x2. " * 6).strip()
    )
    client.respond(answer(reply))
    assert panel.history.latest_code == code
    assert code in panel.history.latest_reply
    assert "resultado final 7 en x2" in panel.history.latest_reply
    assert panel.copy_code.isVisible()
