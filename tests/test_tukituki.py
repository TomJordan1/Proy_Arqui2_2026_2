"""Casos de aceptación de TukiTuki AI en la misma sesión y ventana que el usuario."""
from dataclasses import replace

from PySide6.QtCore import QPointF
from PySide6.QtGui import QTextCursor
from PySide6.QtTest import QTest

from app.backend.assistant.actions import InteractionMode
from app.backend.assistant.chat_log import ChatLog
from app.backend.assistant.tools import ACTION, SOURCE
from app.backend.contracts import BlockId, SessionState
from test_tutor import TEST_KEY, answer, call_tool, tool_calls
from test_tutor_ui import desk
from test_ui import click, wait_until


def test_play_pause_stop_and_exact_instruction_budget(desk):
    window, client = desk
    tutor, session = window.tutor, window.session
    assert tutor.ask("Dale play")
    assert session.state == SessionState.RUNNING and session._timer.isActive()
    assert tutor.ask("Pausa el programa")
    assert session.state == SessionState.PAUSED and not session._timer.isActive()
    window._load_record(window._examples["example-4"], prepare=True)
    assert tutor.ask("Cambia la velocidad a rápido")
    assert tutor.ask("Ejecuta tres instrucciones")
    wait_until(lambda: session.state == SessionState.PAUSED, seconds=2.0)
    assert session.snapshot.step == 3 and session.snapshot.pc == 12
    assert tutor.ask("Ejecuta hasta la etiqueta bucle")
    wait_until(lambda: session.state == SessionState.PAUSED, seconds=2.0)
    assert session.snapshot.step == 4 and session.snapshot.pc == 4
    assert tutor.ask("Dale play")
    click(window.stop_button)
    assert session.state in (SessionState.PAUSED, SessionState.FINISHED) and not client.calls


def test_alu_moves_real_ports_and_can_restore_layout(desk):
    window, client = desk
    view, tutor = window.datapath, window.tutor
    original = window.session.snapshot
    path = view._wires["bus-alu-dmem"].line.path()
    packet_start = view.animator.samples["bus-alu-dmem"][0]
    assert tutor.ask("Muéstrame la ALU")
    assert view.selected == "ALU" and view.zoom >= 150
    assert view.center == view._blocks[BlockId.ALU].shape.sceneBoundingRect().center()
    assert tutor.ask("Mueve la ALU a la derecha")
    assert view._blocks[BlockId.ALU].shape.pos() == QPointF(12, 0)
    changed = view._wires["bus-alu-dmem"].line.path()
    assert changed.elementAt(0).x == path.elementAt(0).x + 12
    assert view.animator.samples["bus-alu-dmem"][0] != packet_start
    assert not tutor.ask("Mueve la ALU a la derecha 48")
    assert view._blocks[BlockId.ALU].shape.pos() == QPointF(12, 0)
    assert tutor.ask("Resalta la ruta bus-alu-dmem")
    assert view._routes.path() == changed
    assert tutor.ask("Restaura la distribución original")
    assert view._wires["bus-alu-dmem"].line.path() == path
    assert window.session.snapshot is original and not client.calls


def test_fullscreen_consola_inputs_and_same_tutor(desk):
    window, client = desk
    session, tutor, pane = window.session, window.tutor, window.builder_dock.panel
    window._load_record(window._examples["example-7"], prepare=True)
    window.speed.setCurrentText("Rápido")
    click(window.fullscreen)
    assert window.isFullScreen() and window.dock.isAncestorOf(window.speed)
    click(window.agent_button)
    assert window._floating["tutor"].panel is pane and not window._floating["tutor"].isModal()
    assert tutor.ask("Dale play")
    wait_until(lambda: session.pending_input is not None)
    prior = session.snapshot
    QTest.qWait(90)
    assert session.snapshot is prior and window._floating["console"].panel is window.console
    assert "Primer entero" in window.console.output.toPlainText()
    assert not tutor.ask("Introduce tres")
    assert session.snapshot is prior
    assert tutor.ask("Introduce 25")
    assert session.state == SessionState.PAUSED and session.snapshot.step == prior.step + 1
    click(window.run)
    wait_until(lambda: session.pending_input is not None)
    window.console.input.setText("-8")
    click(window.console.send)
    wait_until(lambda: session.state == SessionState.FINISHED)
    assert "Suma = 17\n" in session.console_output(100)
    assert window.isFullScreen() and not client.calls
    history = pane.history.toPlainText()
    window._floating["tutor"].toggle_content()
    assert pane.isHidden()
    window._floating["tutor"].close()
    click(window.agent_button)
    assert pane.history.toPlainText() == history and not pane.isHidden()
    click(window.fullscreen)
    assert not window.isFullScreen() and window.builder_dock.stack.indexOf(pane) >= 0
    assert session.snapshot.halted and not client.calls


def test_local_edits_are_checked_reversible_and_survive_budget_exhaustion(desk):
    window, client = desk
    tutor, session = window.tutor, window.session
    original = session.draft
    assert tutor.configure(TEST_KEY, False)
    assert tutor.configure_limits(replace(tutor.limits, daily_tokens=1_000, automatic_steps=2))
    assert tutor.ask("Describe cómo funciona este programa")
    response = answer("El programa suma dos enteros.")
    response["usage"] = {"prompt_tokens": 980, "completion_tokens": 20, "total_tokens": 1000}
    client.respond(response)
    assert not tutor.ask("Explica la ejecución actual") and "límite diario" in tutor.notice
    client.calls.clear()
    assert not tutor.ask("Ejecuta tres instrucciones")
    tutor.set_mode(InteractionMode.CONSULT)
    assert not tutor.ask("Dale play")
    assert session.state == SessionState.READY
    tutor.set_mode(InteractionMode.INTERACTIVE)
    assert not tutor.ask("Cambia x0 a 1")
    assert not tutor.ask("Escribe memoria 0x13ff a 4")
    assert tutor.ask("Cambia el registro x5 a 0x123")
    assert tutor.ask("Escribe memoria 0x1004 a -1")
    assert session.snapshot.registers[5] == 291 and session.snapshot.memory[4:8] == b"\xff" * 4
    assert tutor.ask("¿Qué valor tiene x5?") and "0x00000123" in tutor.transcript[-1].text
    assert tutor.ask("Deshaz el cambio") and session.snapshot.memory[4:8] == b"\0" * 4
    assert tutor.ask("Deshaz el cambio") and session.snapshot.registers[5] == 0
    assert tutor.ask("Inserta addi x5, x0, 25")
    assert session.draft is original and tutor.preview.rows[0].assembly == "addi x5, x0, 25"
    click(window.builder_dock.panel.accept)
    assert len(session.draft.tiles) == 4 and tutor.preview is None
    assert tutor.ask("Deshaz el cambio")
    assert session.draft == original and session.snapshot.registers[0] == 0
    assert tutor.ask("Dale play")
    wait_until(lambda: session.state == SessionState.PAUSED)
    assert session.snapshot.step == 2 and not client.calls


def test_offline_guided_demonstration_has_its_own_pace(desk):
    window, client = desk
    tutor, session = window.tutor, window.session
    original = session.draft
    window.speed.setCurrentText("Rápido")
    assert tutor.ask("Enséñame visualmente cómo funciona un bucle")
    assert tutor.mode == InteractionMode.DEMO and tutor.demo_pending
    QTest.qWait(80)
    assert session.snapshot.step == 0 and session.draft != original
    assert tutor.next_demo()
    wait_until(lambda: tutor.demo_pending)
    assert session.snapshot.step == 1
    assert tutor.next_demo() and window.datapath.selected == "CONTROL"
    assert tutor.next_demo()
    wait_until(lambda: tutor.demo_pending)
    assert session.snapshot.step == 4 and session.snapshot.registers[2] == 1
    assert tutor.next_demo() and not tutor.demo_pending
    assert tutor.ask("Deshaz el cambio") and session.draft == original and not client.calls


def test_network_suggestions_require_consent_and_reject_stale_state(desk):
    window, client = desk
    tutor, session = window.tutor, window.session
    assert tutor.configure(TEST_KEY, False)
    question = "¿Podrías resaltar la unidad lógica en el circuito?"
    # Preguntas ambiguas pueden plantearse como peticiones, con revisión explícita de la herramienta.
    question = question.removeprefix("¿").removesuffix("?")
    assert tutor.ask(question)
    names = [item["function"]["name"] for item in client.calls[-1].payload["tools"]]
    assert ACTION in names
    client.respond(tool_calls(call_tool(ACTION, {"action": "focus", "arguments": ["ALU"]})))
    assert len(client.calls) == 1
    assert tutor.pending_action and window.datapath.selected is None
    assert tutor.confirm_action() and window.datapath.selected == "ALU"
    other = "Podrías enfocar el lugar donde se guarda una instrucción"
    assert tutor.ask(other)
    client.respond(tool_calls(call_tool(ACTION, {"action": "focus", "arguments": ["IMEM"]})))
    session.step_phase()
    assert not tutor.confirm_action() and window.datapath.selected == "ALU"
    assert "cambió" in tutor.transcript[-1].text
    assert tutor.ask("Corrige mi código")
    assert client.calls[-1].payload["tool_choice"] == "auto"
    assert SOURCE in [item["function"]["name"] for item in client.calls[-1].payload["tools"]]
    client.respond(tool_calls(call_tool(SOURCE, {
        "source": ".data\ntext: .asciz \"ok\"\n.text\nla a0, text\nli a7, 4\necall",
        "mode": "replace", "explanation_es": "Añade una salida de consola.",
    })))
    session.step_phase()
    client.respond(answer("Vista previa."))
    assert tutor.preview is None and "cambió" in tutor.transcript[-1].text
    assert tutor.daily_usage.tools == 3


def test_language_conditions_are_not_executed_and_explanations_survive(desk):
    window, client = desk
    tutor, session = window.tutor, window.session
    assert tutor.ask("Hola") and not client.calls
    assert tutor.configure(TEST_KEY, False)
    before = session.snapshot
    for question in ("¿Qué hace el botón Play?", "No le des play todavía",
                     "Dale play cuando hayas comprobado que el programa funciona correctamente",
                     "¿Dale play?"):
        assert tutor.ask(question)
        client.respond(answer("Primero verifica las instrucciones y decide cuándo ejecutar."))
        assert tutor.transcript[-1].text.startswith("Primero verifica")
        assert session.state == SessionState.READY and session.snapshot is before
    assert tutor.pending_action is None


def test_streaming_uses_existing_chat_and_assembly_highlight(desk):
    window, client = desk
    tutor, pane = window.tutor, window.builder_dock.panel
    assert tutor.configure(TEST_KEY, False)
    assert tutor.ask("Explica el sumador que estoy usando")
    client.progress.emit(client.active, "### Ensamblador\n\n```asm\naddi x4, x0, 25\n```")
    click(window.fullscreen)
    click(window.agent_button)
    wait_until(lambda: "addi" in pane.history.toPlainText(), seconds=2.0)
    window._floating["tutor"].close()
    client.respond(answer("```asm\naddi x4, x0, 25\n```"))
    click(window.agent_button)
    assert pane.history.latest_code == "addi x4, x0, 25"
    cursor = pane.history.document().find("addi", 0)
    assert not cursor.isNull()
    cursor.movePosition(QTextCursor.MoveOperation.Left)
    cursor.movePosition(QTextCursor.MoveOperation.Right)
    assert cursor.charFormat().foreground().color().name() == "#7dd3fc"
    assert len(client.calls) == 1
    tutor.flush_conversation()
    restored = ChatLog(tutor._chat_log.path).read()
    assert restored[-1].source == "TukiTuki AI" and TEST_KEY not in repr(restored)
