from dataclasses import dataclass, replace
import json

import pytest
from PySide6.QtCore import QObject, Signal

from app.backend.assistant.controller import AssistantController
from app.backend.assistant.context import compact_json
from app.backend.assistant.credentials import CredentialStore
from app.backend.assistant.deepseek_client import ApiFailure, MODEL
from app.backend.assistant.response_parser import ProtocolError, ResponseParser
from app.backend.assistant.tools import DETAIL, PROPOSE, VALIDATE
from app.backend.contracts import SessionState, TutorStatus
from app.backend.session.session_manager import SessionManager, SimulationFacade
from app.backend.storage.programs import ProgramRepository

TEST_KEY = "credencial-ficticia-tiku"


@dataclass
class Call:
    number: int
    endpoint: str
    payload: dict | None


class MockDeepSeek(QObject):
    completed = Signal(int, object)
    failed = Signal(int, object)
    progress = Signal(int, str)

    def __init__(self):
        super().__init__()
        self.calls = []
        self.active = None

    def get_balance(self, key):
        return self._send(key, "balance")

    def post_chat(self, key, payload):
        return self._send(key, "chat", payload)

    def _send(self, key, endpoint, payload=None):
        assert key == TEST_KEY
        assert self.active is None
        self.active = len(self.calls) + 1
        self.calls.append(Call(self.active, endpoint, payload))
        return self.active

    def cancel(self):
        self.active = None

    def respond(self, payload):
        number, self.active = self.active, None
        self.completed.emit(number, payload)

    def fault(self, code):
        number, self.active = self.active, None
        self.failed.emit(number, ApiFailure(code, f"Error de prueba {code}"))


def answer(text):
    return {"choices": [{"finish_reason": "stop", "message": {"role": "assistant", "content": text}}],
            "usage": {"prompt_tokens": 240, "completion_tokens": 24, "total_tokens": 264}}


def call_tool(name, data, call_id="call_1"):
    return {"id": call_id, "type": "function",
            "function": {"name": name, "arguments": json.dumps(data)}}


def tool_calls(*calls):
    return {"choices": [{"finish_reason": "tool_calls",
                         "message": {"role": "assistant", "content": None, "tool_calls": list(calls)}}]}


def proposal(tiles=None, mode="replace"):
    return {"mode": mode, "explanation_es": "Cargar un entero en x3 para comprobar la ejecución.",
            "tiles": [{"mnemonic": "addi", "rd": 3, "rs1": 0, "imm": 12}] if tiles is None else tiles}


@pytest.fixture
def tutor_fixture(qapp, tmp_path):
    session = SessionManager(ProgramRepository(tmp_path / "programs"))
    session.load_draft(session.examples()[0].draft)
    session.prepare()
    client = MockDeepSeek()
    store = CredentialStore(tmp_path / "deepseek.dpapi")
    tutor = AssistantController(SimulationFacade(session), client, store)
    yield tutor, session, client, store
    tutor.cancel()
    session.pause()


def test_local_knowledge_and_unconfigured_queries_make_no_requests(tutor_fixture):
    tutor, session, client, _ = tutor_fixture
    for spec in session.catalog():
        assert tutor.ask(f"¿Qué hace {spec.mnemonic.upper()}?")
        assert tutor.transcript[-1].source == "TukiTuki AI"
        assert spec.syntax in tutor.transcript[-1].text
    assert tutor.ask("¿Por qué x0 nunca cambia?")
    assert "cableado a cero" in tutor.transcript[-1].text
    assert not tutor.ask("Explícame lo que ocurre durante este paso")
    assert tutor.status == TutorStatus.UNCONFIGURED and not client.calls


def test_dpapi_and_key_replacement(tutor_fixture):
    tutor, session, client, store = tutor_fixture
    if not store.supported:
        pytest.skip("DPAPI requiere Windows")
    assert tutor.configure(TEST_KEY, remember=True)
    assert TEST_KEY.encode() not in store.path.read_bytes()
    restored = AssistantController(SimulationFacade(session), MockDeepSeek(), store)
    assert restored.has_key and restored.remembered and restored.status == TutorStatus.CONFIGURED
    assert not client.calls
    assert tutor.configure(TEST_KEY, remember=False) and not store.path.exists()
    assert tutor.remove_key() and not tutor.has_key


def test_balance_and_secret_not_in_message_or_body(tutor_fixture):
    tutor, _session, client, store = tutor_fixture
    assert not tutor.configure("mal\r\nclave", remember=False)
    assert not tutor.has_key
    assert tutor.configure(TEST_KEY, remember=False)
    assert not tutor.ask(f"La clave es {TEST_KEY}")
    assert not client.calls and TEST_KEY not in repr(tutor.transcript)
    assert tutor.verify_balance()
    assert client.calls[-1].endpoint == "balance"
    client.respond({"is_available": False})
    assert tutor.status == TutorStatus.ERROR and tutor.balance_available is False
    assert "Saldo insuficiente" in tutor.notice
    tutor.verify_balance()
    client.respond({"is_available": True})
    assert tutor.status == TutorStatus.CONNECTED and tutor.balance_available is True
    tutor.ask("Explica el programa")
    assert TEST_KEY not in repr(client.calls[-1].payload)
    assert not store.path.exists()


@pytest.mark.parametrize("code,state", [
    ("auth", TutorStatus.ERROR), ("limit", TutorStatus.ERROR), ("balance", TutorStatus.ERROR),
    ("timeout", TutorStatus.ERROR), ("offline", TutorStatus.OFFLINE), ("response", TutorStatus.ERROR),
])
def test_failed_requests_leave_the_simulator_unchanged(tutor_fixture, code, state):
    tutor, session, client, _ = tutor_fixture
    tutor.configure(TEST_KEY, False)
    before = session.snapshot
    assert tutor.ask("Describe la ejecución actual")
    client.fault(code)
    assert not tutor.busy and tutor.status == state
    assert session.snapshot is before and tutor.transcript[-1].source == "TukiTuki AI"
    assert tutor.ask("Describe el estado preparado")


def test_context_uses_one_snapshot_across_network_turn(tutor_fixture):
    tutor, session, client, _ = tutor_fixture
    tutor.configure(TEST_KEY, False)
    assert tutor.configure_limits(replace(tutor.limits, tool_calls=2))
    for _ in range(8):
        session.step_phase()
    session.navigate_history(-1)
    session.show_phase(1)
    observed = []
    tutor.tool_used.connect(observed.append)
    assert tutor.ask("Explica este paso y x1", DETAIL)
    payload = client.calls[-1].payload
    assert payload["model"] == MODEL and payload["thinking"]["type"] == "disabled"
    assert payload["tool_choice"]["function"]["name"] == DETAIL
    text = payload["messages"][-1]["content"]
    assert '"fase":"ID"' in text and '"pc_visible":"0x0000"' in text and '"memoria_relevante"' not in text
    assert '"registros_relevantes":{"x1":7,"x0":0}' in text
    session.step_phase()
    client.respond(tool_calls(call_tool(DETAIL, {"scope": "historial", "params": {"last_n": 8}}),
                              call_tool(DETAIL, {"scope": "memoria", "params": {"start": 4100, "words": 1}}, "c2")))
    followup = client.calls[-1].payload
    assert "tools" not in followup
    assert [m["tool_call_id"] for m in followup["messages"][-2:]] == ["call_1", "c2"]
    recent, memory = [json.loads(m["content"]) for m in followup["messages"][-2:]]
    assert [item["paso"] for item in recent["historial"]] == [1]
    assert memory["memoria"] == [{"direccion": "0x1004", "bytes_le": "00 00 00 00", "palabra": 0}]
    client.respond(answer("En el paso 1, x1 recibió 7 y la fase ID conserva el PC en 0x0000."))
    assert observed == [DETAIL, DETAIL]
    assert tutor.transcript[-1].source == "TukiTuki AI"
    assert "paso 1, versión 1" in tutor.transcript[-2].text
    assert session.snapshot.step == 3


def test_repeated_tool_stops_without_another_request(tutor_fixture):
    tutor, _session, client, _ = tutor_fixture
    tutor.configure(TEST_KEY, False)
    tutor.ask("Dame detalle del PC")
    client.respond(tool_calls(call_tool(DETAIL, {"scope": "estado"}, "c1")))
    client.respond(tool_calls(call_tool(DETAIL, {"scope": "estado"}, "c2")))
    assert tutor.status == TutorStatus.ERROR and len(client.calls) == 2
    assert "repitió una herramienta" in tutor.notice


def test_proposal_is_immutable_until_user_decides_with_version_check(tutor_fixture):
    tutor, session, client, _ = tutor_fixture
    tutor.configure(TEST_KEY, False)
    original = session.draft
    memory = session.snapshot
    tutor.ask("Crea un programa para x3", PROPOSE)
    client.respond(tool_calls(call_tool(PROPOSE, proposal())))
    assert tutor.preview is None and session.draft is original
    client.respond(answer("Puedes revisar la vista previa."))
    preview = tutor.preview
    assert preview.rows[0].assembly == "addi x3, x0, 12" and preview.rows[0].word == 0x00C00193
    assert session.draft is original and session.snapshot is memory
    assert session.accept_proposal(preview)
    tutor.dismiss_preview(accepted=True)
    assert session.draft.tiles == preview.tiles and tutor.preview is None
    assert not session.accept_proposal(preview)
    assert session.undo_draft() == original


@pytest.mark.parametrize("bad", [
    [{"mnemonic": "mul", "rd": 3, "rs1": 0, "rs2": 2}],
    [{"mnemonic": "addi", "rd": 3, "rs1": 0, "imm": 2048}],
    [{"mnemonic": "jal", "rd": 0, "target": "ausente"}],
    [{"mnemonic": "addi", "rd": True, "rs1": 0, "imm": 2}],
    [{"mnemonic": "addi", "rd": 3, "rs1": 0, "imm": 1, "python": "print(2)"}],
])
def test_invalid_program_never_becomes_a_preview(tutor_fixture, bad):
    tutor, session, client, _ = tutor_fixture
    tutor.configure(TEST_KEY, False)
    before = session.draft
    tutor.ask("Crea fichas", PROPOSE)
    client.respond(tool_calls(call_tool(VALIDATE, {"tiles": bad}), call_tool(PROPOSE, proposal(bad), "c2")))
    assert len(client.calls) == 2
    result = json.loads(client.calls[-1].payload["messages"][-1]["content"])
    assert "error" in result or result["valida"] is False
    client.respond(answer("Revisa el diagnóstico del ensamblador."))
    assert tutor.preview is None and session.draft is before


def test_cancel_and_old_completion_do_not_mutate_new_turn(tutor_fixture):
    tutor, _session, client, _ = tutor_fixture
    tutor.configure(TEST_KEY, False)
    tutor.ask("Explica el registro actual")
    old = client.active
    tutor.cancel()
    tutor.ask("Ahora explica los registros del paso")
    client.completed.emit(old, answer("Texto atrasado de una solicitud cancelada."))
    assert tutor.busy
    client.respond(answer("Consulta actual."))
    assert tutor.transcript[-1].text == "Consulta actual."
    assert not any("Texto atrasado" in item.text for item in tutor.transcript)


def test_history_prioritizes_recent_turns_and_recovers_an_older_reference(tutor_fixture):
    tutor, _session, client, _ = tutor_fixture
    tutor.configure(TEST_KEY, False)
    for n in range(9):
        tutor.ask(f"Explica los registros {n}" if n else "¿Qué hace el registro x17?")
        client.respond(answer(f"Explicación breve del turno {n}." if n else "x17 recibe el servicio de ECALL."))
    tutor.ask("Retoma lo que dijiste acerca de x17")
    sent = client.calls[-1].payload["messages"]
    assert len(sent) == 20 and sent[1]["content"] == "¿Qué hace el registro x17?"
    assert sent[-3]["content"] == "Explica los registros 8"
    assert len(tutor.transcript) == 19


def test_optional_limit_checks_confirmed_totals_and_keeps_charges(tutor_fixture):
    tutor, session, client, store = tutor_fixture
    assert tutor.configure(TEST_KEY, False)
    assert tutor.configure_limits(replace(tutor.limits, daily_tokens=4200, output_tokens=256))
    assert tutor.ask("Interpreta la captura actual", preferred=DETAIL)
    payload = client.calls[-1].payload
    assert payload["max_tokens"] == 256
    result = tool_calls(call_tool(DETAIL, {"scope": "estado"}))
    result["usage"] = {"prompt_tokens": 4000, "completion_tokens": 70, "total_tokens": 4070}
    client.respond(result)
    assert tutor.busy and len(client.calls) == 2
    client.respond(answer("El programa está preparado."))
    assert not tutor.ask("Dame otro detalle del procesador")
    assert "límite diario voluntario" in tutor.notice
    assert tutor.daily_usage.total == 4334 == tutor.session_usage.total
    tutor.new_conversation()
    assert tutor.transcript == () and tutor.daily_usage.total == 4334
    restarted = AssistantController(SimulationFacade(session), MockDeepSeek(), store)
    assert restarted.daily_usage.total == 4334 and restarted.session_usage.total == 0
    assert TEST_KEY not in store.path.with_name("deepseek-usage.json").read_text(encoding="utf-8")


def test_conceptual_reasoning_is_context_free_and_the_current_exchange_survives_restart(tutor_fixture):
    tutor, session, client, store = tutor_fixture
    assert tutor.configure(TEST_KEY, False)
    prompt = "Explica por qué se representan enteros negativos con complemento a dos"
    assert tutor.ask(prompt)
    payload = client.calls[-1].payload
    assert payload["thinking"]["type"] == "disabled"
    assert DETAIL in [tool["function"]["name"] for tool in payload["tools"]]
    assert prompt in payload["messages"][-1]["content"]
    assert "Referencia interna de TIKU" in payload["messages"][-1]["content"]
    client.respond(answer("El complemento permite reutilizar el sumador."))
    tutor.flush_conversation()
    restarted_client = MockDeepSeek()
    restarted = AssistantController(SimulationFacade(session), restarted_client, store)
    assert restarted.configure(TEST_KEY, False)
    assert restarted.ask("¿Puedes desarrollar el ejemplo del complemento?")
    messages = restarted_client.calls[-1].payload["messages"]
    assert messages[1]["content"] == prompt
    assert messages[2]["content"] == "El complemento permite reutilizar el sumador."
    restarted.cancel()
    restarted.new_conversation()
    assert not restarted.transcript
    assert any("reutilizar el sumador" in message.text for message in restarted.previous_transcript)
    assert restarted.ask("Explica una representación de enteros")
    assert len(restarted_client.calls[-1].payload["messages"]) == 2
    restarted.cancel()


def test_retry_dedup_cancel_and_disable_stay_within_limits(tutor_fixture):
    tutor, _, client, _ = tutor_fixture
    assert tutor.configure(TEST_KEY, False)
    assert tutor.configure_limits(replace(tutor.limits, model_calls=2))
    question = "Compara la ejecución con el punto de partida"
    assert tutor.ask(question)
    assert not tutor.ask(question)
    client.fault("service")
    assert tutor.busy and len(client.calls) == 2
    assert "tools" not in client.calls[-1].payload
    client.respond(answer("La captura muestra el punto de partida."))
    assert not tutor.ask(question) and len(client.calls) == 2
    assert tutor.session_usage.requests == 2 and tutor.session_usage.unreported == 1
    assert tutor.ask("Describe la salida de la instrucción actual")
    tutor.new_conversation()
    assert tutor.session_usage.requests == 3 and tutor.session_usage.unreported == 2
    assert tutor.configure_limits(replace(tutor.limits, enabled=False))
    assert not tutor.verify_balance() and not tutor.ask(question)
    assert tutor.ask("¿Qué hace ADDI?") and len(client.calls) == 3
    assert tutor.configure_limits(replace(tutor.limits, enabled=True))
    assert tutor.ask("😀" * 800)
    assert len(client.calls) == 4
    tutor.cancel()


def test_exercise_hints_and_result_check_use_simulated_registers(tutor_fixture):
    tutor, session, client, _ = tutor_fixture
    tutor.configure(TEST_KEY, False)
    assert tutor.new_exercise("Quiero practicar la suma")
    assert client.calls[-1].payload["response_format"] == {"type": "json_object"}
    system = client.calls[-1].payload["messages"][0]["content"]
    assert "location y value como enteros JSON" in system
    assert '"location":<0-31>,"value":<entero>' in system
    client.respond(answer(json.dumps({
        "title": "Suma", "statement": "Obtén el valor 12 en x3 al finalizar.",
        "goals": [{"kind": "register", "location": 3, "value": 12}],
    })))
    assert tutor.exercise and session.state == SessionState.READY
    assert tutor.check_exercise() is None
    assert tutor.ask_hint()
    client.respond(answer('{"hint_es":"addi x3, x0, 12"}'))
    assert tutor.hint_level == 0 and tutor.status == TutorStatus.ERROR
    for n in range(3):
        assert tutor.ask_hint()
        assert f'"pista":{n+1}' in client.calls[-1].payload["messages"][-1]["content"]
        client.respond(answer('{"hint_es":"Identifica los dos registros fuente antes de la operación."}'))
        assert tutor.hint_level == n + 1
    assert not tutor.ask_hint()
    session.run_batch()
    assert tutor.check_exercise() == (True,)
    assert session.snapshot.registers[3] == 12


@pytest.mark.parametrize("raw", [
    '{"title":"Prueba","statement":"Comprueba x0.","goals":[{"kind":"register","location":0,"value":1}]}',
    '{"title":"Suma","statement":"Obtén 12 en x5.","goals":[{"kind":"register","location":"x5","value":12}]}',
    '{"title":"Suma","statement":"Obtén 12 en x5.","goals":[{"kind":"register","location":5,"value":"12"}]}',
    '{"title":"Prueba","statement":"Prueba memoria.","goals":[{"kind":"memory","location":4098,"value":1}]}',
    '{"title":"Prueba","statement":"Prueba memoria.","goals":[{"kind":"memory","location":5120,"value":1}]}',
    '{"title":"Prueba","statement":"Prueba.","goals":[]}',
])
def test_unverifiable_exercise_is_rejected(raw):
    with pytest.raises(ProtocolError):
        ResponseParser.exercise(raw)


def test_model_cannot_advance_or_mutate_the_simulator(tutor_fixture):
    tutor, session, client, _ = tutor_fixture
    tutor.configure(TEST_KEY, False)
    original = session.snapshot
    assert tutor.ask("Avanza una fase paso a paso")
    assert all(tool["function"]["name"] != "step_simulator"
               for tool in client.calls[-1].payload["tools"])
    client.respond(tool_calls(call_tool("step_simulator", {"mode": "phase", "steps": 1})))
    assert session.snapshot == original and session.phase_index == -1
    assert "no está autorizada" in client.calls[-1].payload["messages"][-1]["content"]
    client.respond(answer("Pulsa Paso para avanzar la fase en TIKU."))
    assert session.snapshot == original


def test_tools_by_mode_console_without_keyword_and_clear_history(tutor_fixture):
    tutor, _session, client, _ = tutor_fixture
    tutor.configure(TEST_KEY, False)
    assert not tutor.has_history

    # Siempre interactivo: envía DETAIL, SOURCE, ACTION + model_rules y permite tool calls
    from app.backend.assistant.tools import ACTION, SOURCE
    assert tutor.ask("holi") and tutor.ask("¿Qué tal?")
    assert not client.calls
    assert tutor.ask("¿Qué imprimió?")
    payload = client.calls[-1].payload
    assert [t["function"]["name"] for t in payload["tools"]] == [DETAIL, SOURCE, ACTION]
    assert "Referencia interna de TIKU" in payload["messages"][-1]["content"]
    # Permite scope="consola" sin la palabra literal "consola" en el prompt
    client.respond(tool_calls(call_tool(DETAIL, {"scope": "consola"})))
    tool_msg = json.loads(client.calls[-1].payload["messages"][-1]["content"])
    assert "error" not in tool_msg and "salida" in tool_msg
    client.respond(answer("No hay salida todavía."))

    assert tutor.ask("Dame un programa que sume")
    payload = client.calls[-1].payload
    assert [t["function"]["name"] for t in payload["tools"]] == [DETAIL, SOURCE, ACTION]
    assert payload["tool_choice"] == "auto"
    assert "Catálogo único:" in payload["messages"][0]["content"]
    client.respond(tool_calls(call_tool(SOURCE, {
        "source": "addi x1, x0, 2\naddi x2, x0, 3\nadd x3, x1, x2",
        "mode": "replace",
        "explanation_es": "Suma 2 y 3 en x3.",
    })))
    client.respond(answer("Propuesta lista."))
    assert tutor.preview is not None
    assert tutor.preview.assembly_text == "addi x1, x0, 2\naddi x2, x0, 3\nadd x3, x1, x2"

    # clear_history elimina conversación actual y archivada
    tutor.flush_conversation()
    tutor.new_conversation()
    assert tutor.has_history and tutor._chat_log.archive_path.is_file()
    assert tutor.clear_history()
    assert not tutor.has_history
    assert not tutor.transcript and not tutor.previous_transcript
    assert not tutor._chat_log.path.exists() and not tutor._chat_log.archive_path.exists()
    assert tutor.preview is None


def test_memory_window_exercise_proposal_restart_and_study_preferences(tutor_fixture):
    tutor, session, client, store = tutor_fixture
    tutor.configure(TEST_KEY, False)

    # 1. Preferencias de estudio persistentes entre conversaciones
    assert tutor.set_study_memory("Respuestas breves y paso a paso")
    assert tutor.ask("Hola, ¿qué hace PC?")
    assert "Respuestas breves y paso a paso" in client.calls[-1].payload["messages"][0]["content"]
    client.respond(answer("El PC apunta a la instrucción actual."))

    # 2. Ejercicio activo + pistas visibles en el snapshot de consulta
    assert tutor.new_exercise("Practica una suma")
    client.respond(answer('{"title":"Suma","statement":"Deja 7 en x1.","goals":[{"kind":"register","location":1,"value":7}]}'))
    assert tutor.ask_hint()
    client.respond(answer('{"hint_es":"Usa addi con x0."}'))
    assert tutor.ask("¿Voy bien?")
    user_payload = client.calls[-1].payload["messages"][-1]["content"]
    assert '"ejercicio_activo"' in user_payload and '"pistas_dadas":1' in user_payload
    client.respond(answer("Revisa x1."))

    # 3. Propuesta aceptada/descartada registrada en _turns y reconstrucción segura tras fallo
    assert tutor.ask("Propón una suma")
    client.respond(tool_calls(call_tool("propose_assembly_preview", {
        "source": "addi x1, x0, 7", "mode": "replace", "explanation_es": "Carga 7 en x1.",
    })))
    client.respond(answer("Propuesta lista."))
    tutor.dismiss_preview(accepted=False)
    assert any("Propuesta descartada" in a for _, a in tutor._turns)

    # Fallo de red no desincroniza el emparejamiento tras reiniciar
    assert tutor.ask("Consulta fallida")
    client.fault("timeout")
    tutor.flush_conversation()

    restarted = AssistantController(SimulationFacade(session), MockDeepSeek(), store)
    assert restarted.study_memory == "Respuestas breves y paso a paso"
    assert all(q != "Consulta fallida" for q, _ in restarted._turns)
    assert any("Propuesta descartada" in a for _, a in restarted._turns)

    # 4. Ventana cronológica de 10 turnos + resumen para turnos más antiguos
    restarted.configure(TEST_KEY, False)
    for idx in range(12):
        assert restarted.ask(f"Pregunta cronológica {idx}")
        restarted._client.respond(answer(f"Respuesta {idx}."))
    assert restarted.ask("Última consulta")
    msgs = restarted._client.calls[-1].payload["messages"]
    assert "Resumen de consultas anteriores" in msgs[1]["content"]
    assert msgs[-3]["content"] == "Pregunta cronológica 11"
    restarted._client.respond(answer("Ok."))
    assert restarted.clear_study_memory() and restarted.study_memory == ""


def test_consult_output_tokens_reply_splitting_and_restart_merge(tutor_fixture):
    from app.backend.assistant.controller import split_reply_blocks

    tutor, session, client, store = tutor_fixture
    tutor.configure(TEST_KEY, False)
    assert tutor.ask("Explica la instrucción ADDI con detalle")
    assert client.calls[-1].payload["max_tokens"] == tutor.limits.output_tokens

    short = "Respuesta breve."
    assert split_reply_blocks(short) == (short,)

    long_text = (
        "## Introducción\n\n"
        + ("Este párrafo explica el funcionamiento básico de la ALU y sus operandos en RV32I. " * 6).strip()
        + "\n\n```asm\naddi x1, x0, 5\naddi x2, x1, 3\nadd x3, x1, x2\n```\n\n"
        + "| Registro | Valor |\n|---|---|\n| x1 | 5 |\n| x2 | 8 |\n\n"
        + "## Conclusión\n\n"
        + ("Finalmente el resultado queda almacenado en el registro destino durante la fase WB. " * 6).strip()
    )
    blocks = split_reply_blocks(long_text)
    assert len(blocks) >= 3
    assert any("```asm\naddi x1, x0, 5\naddi x2, x1, 3\nadd x3, x1, x2\n```" in b for b in blocks)
    assert any("| Registro | Valor |\n|---|---|\n| x1 | 5 |\n| x2 | 8 |" in b for b in blocks)

    client.respond(answer(long_text))
    assert len(tutor._turns) == 1
    assert tutor._turns[0][1] == long_text
    tutor.flush_conversation()

    restarted = AssistantController(SimulationFacade(session), MockDeepSeek(), store)
    assert len(restarted._turns) == 1
    assert "```asm" in restarted._turns[0][1] and "Conclusión" in restarted._turns[0][1]


def test_exercise_catalog_rotation_recent_exclusion_and_chat_routing(tutor_fixture):
    tutor, _session, client, _ = tutor_fixture
    tutor.configure(TEST_KEY, False)

    # Rechaza instrucciones fuera del catálogo nombrando la instrucción, y acepta pseudoinstrucciones
    with pytest.raises(ProtocolError, match="mul"):
        ResponseParser.exercise(
            '{"title":"Mul","statement":"Multiplica 3 por 4 en x1.","goals":[{"kind":"register","location":1,"value":12}],'
            '"allowed_instructions":["mul"]}'
        )
    valid = ResponseParser.exercise(
        '{"title":"Máscara","statement":"Aplica una máscara en x1.","goals":[{"kind":"register","location":1,"value":3}],'
        '"allowed_instructions":["li","andi","mv"],"solution_asm":"li x2, 7\\nandi x1, x2, 3"}'
    )
    assert valid.title == "Máscara"

    # Bolsa barajada: cubre los 6 temas sin repetir antes de reiniciar la bolsa, y consume el tema aunque se cancele
    from app.backend.assistant.controller import _EXERCISE_TOPICS
    seen_topics = []
    for _ in range(len(_EXERCISE_TOPICS)):
        assert tutor.new_exercise()
        prompt_text = client.calls[-1].payload["messages"][-1]["content"]
        matched = next(t for t in _EXERCISE_TOPICS if t in prompt_text)
        seen_topics.append(matched)
        tutor.cancel()
    assert len(set(seen_topics)) == len(_EXERCISE_TOPICS)

    # Autocorrección silenciosa: primer intento inválido reintenta sin mostrar error y segundo intento válido triunfa
    assert tutor.new_exercise()
    client.respond(answer(
        '{"title":"Malo","statement":"Usa mul.","goals":[{"kind":"register","location":1,"value":6}],'
        '"allowed_instructions":["mul"]}'
    ))
    assert tutor.busy and tutor.status != TutorStatus.ERROR
    retry_msg = client.calls[-1].payload["messages"][-1]["content"]
    assert "mul" in retry_msg
    client.respond(answer(
        '{"title":"Resta base","statement":"Deja 5 en x2.","goals":[{"kind":"register","location":2,"value":5}],'
        '"allowed_instructions":["addi","sub"],"solution_asm":"addi x1, x0, 8\\naddi x3, x0, 3\\nsub x2, x1, x3"}'
    ))
    assert not tutor.busy and tutor.transcript[-1].text == "**Resta base**\n\nDeja 5 en x2."

    # Excluye ejercicios recientes en la siguiente petición
    assert tutor.new_exercise()
    second_call = client.calls[-1].payload["messages"]
    assert "Resta base" in second_call[0]["content"]
    client.respond(answer('{"title":"Bits bajos","statement":"Deja 1 en x3.","goals":[{"kind":"register","location":3,"value":1}]}'))

    # Enruta pedidos de ejercicio por chat a new_exercise()
    assert tutor.ask("Dame un reto de bucles")
    routed = client.calls[-1].payload
    assert routed.get("response_format") == {"type": "json_object"}
    assert "bucles" in routed["messages"][-1]["content"].casefold()
    client.respond(answer('{"title":"Contador","statement":"Cuenta hasta 4 en x4.","goals":[{"kind":"register","location":4,"value":4}]}'))
    assert tutor.exercise is not None and tutor.exercise.title == "Contador"


def test_long_list_without_blank_lines_and_intro_with_code_structure():
    from app.backend.assistant.controller import split_reply_blocks

    # Lista larga (~1200 chars) sin \n\n se trocea en varios bloques
    items = "\n".join(
        f"- Paso {i}: carga el valor {i * 10} en el registro correspondiente y verifica el resultado en la ALU."
        for i in range(1, 14)
    )
    assert len(items) > 1100 and "\n\n" not in items
    list_blocks = split_reply_blocks(items)
    assert len(list_blocks) >= 3
    assert all(len(b) <= 500 for b in list_blocks)

    # Línea introductoria seguida inmediatamente por un bloque de código queda junto a la estructura
    intro_and_code = (
        "Ejemplo de bucle en RV32I:\n"
        "```asm\naddi x1, x0, 0\naddi x2, x0, 5\nbucle:\naddi x1, x1, 1\nbne x1, x2, bucle\n```\n"
        + ("Después de completar las cinco iteraciones del bucle, el registro x1 alcanza el valor 5 y el programa continúa con la siguiente instrucción secuencial. " * 4).strip()
    )
    blocks = split_reply_blocks(intro_and_code)
    assert len(blocks) >= 2
    assert "Ejemplo de bucle en RV32I:" in blocks[0] and "```asm" in blocks[0]
    assert "Después de completar" in blocks[1]


def test_runtime_dry_run_rejects_bad_dmem_base_in_exercise_and_proposal(tutor_fixture):
    tutor, session, client, _ = tutor_fixture
    tutor.configure(TEST_KEY, False)
    facade = SimulationFacade(session)

    # 1. Ejercicio con sw x7, 0(x0) falla en dry-run por E_DATA_RANGE y se autocorrige silenciosamente
    assert tutor.new_exercise("Memoria DMEM")
    client.respond(answer(
        '{"title":"DMEM malo","statement":"Guarda 25 en 0x1000.","goals":[{"kind":"memory","location":4096,"value":25}],'
        '"solution_asm":"addi x7, x0, 25\\nsw x7, 0(x0)"}'
    ))
    assert tutor.busy and tutor.status != TutorStatus.ERROR
    assert "0x1000" in client.calls[-1].payload["messages"][-1]["content"]
    client.respond(answer(
        '{"title":"DMEM correcto","statement":"Guarda 25 en 0x1000.","goals":[{"kind":"memory","location":4096,"value":25}],'
        '"solution_asm":"lui x10, 0x1\\naddi x7, x0, 25\\nsw x7, 0(x10)"}'
    ))
    assert not tutor.busy and tutor.exercise is not None and tutor.exercise.title == "DMEM correcto"

    # 2. propose_assembly_preview rechaza sw x7, 0(x0) y ecall con a7=0 antes de mostrar propuesta
    from app.backend.assistant.tools import ToolHandlers
    handlers = ToolHandlers(facade)
    view = facade.capture()
    bad_mem = handlers.propose_source({
        "source": "addi x7, x0, 25\nsw x7, 0(x0)", "mode": "replace", "explanation_es": "Prueba.",
    }, view)
    assert bad_mem.preview is None and bad_mem.data["valida"] is False
    assert bad_mem.data["diagnosticos"][0]["codigo"] == "E_DATA_RANGE"

    bad_ecall = handlers.propose_source({
        "source": "addi x5, x0, 1\necall", "mode": "replace", "explanation_es": "Prueba.",
    }, view)
    assert bad_ecall.preview is None and bad_ecall.data["valida"] is False
    assert bad_ecall.data["diagnosticos"][0]["codigo"] == "E_ECALL"

    good_mem = handlers.propose_source({
        "source": "lui x10, 0x1\naddi x7, x0, 25\nsw x7, 0(x10)", "mode": "replace", "explanation_es": "Guarda 25.",
    }, view)
    assert good_mem.preview is not None and "Edición validada" in good_mem.data["estado"]


def test_streaming_enabled_when_actions_bound(tutor_fixture):
    from app.backend.assistant.actions import ActionReply

    tutor, _session, client, _ = tutor_fixture
    tutor.configure(TEST_KEY, False)

    class _Done(QObject):
        completed = Signal(object)

    done = _Done()
    tutor.bind_actions(lambda _a, _l: ActionReply("OK"), done.completed, lambda: None, lambda: None)
    assert tutor.ask("Explica qué hace addi")
    payload = client.calls[-1].payload
    assert payload["stream"] is True
    assert payload.get("stream_options") == {"include_usage": True}


def test_cancel_clears_local_running_without_run_completed(tutor_fixture):
    from app.backend.assistant.actions import ActionReply

    tutor, _session, _client, _ = tutor_fixture

    class _Done(QObject):
        completed = Signal(object)

    done = _Done()
    tutor.bind_actions(
        lambda _a, _l: ActionReply("Ejecutando instrucciones.", running=True),
        done.completed,
        lambda: None,
        lambda: None,
    )
    assert tutor.ask("dale play")
    assert tutor.cancellable and tutor.local_activity == "Ejecutando instrucciones."
    tutor.cancel()
    assert not tutor.cancellable
    assert tutor.local_activity == ""
    assert tutor.transcript[-1].text == "Secuencia local cancelada."


def test_local_action_rejects_este_componente_for_focus_and_block():
    from app.backend.assistant.actions import Action, local_action

    assert local_action("enfoca este componente") is None
    assert local_action("resalta este componente") is None
    assert local_action("mueve este componente derecha") == Action("move", ("selección", 12, 0))


def test_detail_registros_without_params_allows_empty_used_registers(tutor_fixture):
    from app.backend.assistant.tools import ToolHandlers

    _tutor, session, _client, _ = tutor_fixture
    facade = SimulationFacade(session)
    handlers = ToolHandlers(facade)
    view = facade.capture()
    assert view.snapshot.used_registers == frozenset({0})
    assert handlers.detail({"scope": "registros"}, view).data == {"registros": {"x0": 0}}
    empty_view = replace(view, snapshot=replace(view.snapshot, used_registers=frozenset()))
    assert handlers.detail({"scope": "registros"}, empty_view).data == {"registros": {}}
    with pytest.raises(ProtocolError):
        handlers.detail({"scope": "registros", "params": {"registers": []}}, view)


def test_stale_proposal_does_not_record_proposal_tag_in_memory(tutor_fixture):
    from app.backend.contracts import Mnemonic, TileNode

    tutor, session, client, _ = tutor_fixture
    tutor.configure(TEST_KEY, False)
    assert tutor.ask("Propón cargar 12 en x3", PROPOSE)
    client.respond(tool_calls(call_tool(PROPOSE, proposal())))
    session.set_draft(replace(session.draft, tiles=(TileNode(Mnemonic.ADDI, rd=1, rs1=0, imm=1),)))
    client.respond(answer("Propongo cargar 12 en x3."))
    assert tutor.preview is None
    assert "El simulador cambió" in tutor.transcript[-1].text
    assert "[Propuesta" not in tutor._turns[-1][1]


def test_prompt_contracts_ecall_and_study_memory_caching_order(tutor_fixture):
    from app.backend.assistant.context import KnowledgeBase
    from app.backend.assistant.controller import _EXERCISE_RULES, _RULES
    from app.backend.assistant.tools import ACTION, _FIELDS

    rules = KnowledgeBase().model_rules
    for snippet in (
        "sp/x2",
        "256 instrucciones",
        "1=PrintInt(a0)",
        "8=ReadStr(a0=dir,a1=cap)",
        "10=Exit",
        "En el chat muestra solo las 19 instrucciones base",
        "en propose_assembly_preview sí admite",
    ):
        assert snippet in rules

    assert PROPOSE not in _RULES
    assert "mul, div, rem" not in _EXERCISE_RULES

    action_desc = _FIELDS[ACTION][0]
    for snippet in ("1..31", "4096..5116", 'scope="datapath"', "input, example, temporary y undo"):
        assert snippet in action_desc

    tutor, _session, client, _ = tutor_fixture
    tutor.configure(TEST_KEY, False)
    assert tutor.set_study_memory("Explica con analogías")

    assert tutor.ask("Explica qué hace add")
    consult_system = client.calls[-1].payload["messages"][0]["content"]
    assert consult_system.index(rules) < consult_system.index("Explica con analogías")
    assert consult_system.endswith("Preferencias de estudio del estudiante: Explica con analogías")
    client.respond(answer("Suma dos registros."))

    assert tutor.new_exercise("Suma básica")
    exercise_system = client.calls[-1].payload["messages"][0]["content"]
    assert exercise_system.index(rules) < exercise_system.index(_EXERCISE_RULES)
    assert exercise_system.index(_EXERCISE_RULES) < exercise_system.index("Explica con analogías")
    assert exercise_system.endswith("Preferencias de estudio del estudiante: Explica con analogías")
    client.respond(answer('{"title":"Suma","statement":"Deja 3 en x1.","goals":[{"kind":"register","location":1,"value":3}]}'))
