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
        assert tutor.transcript[-1].source == "Referencia local"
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
    assert session.snapshot is before and tutor.transcript[-1].source == "TIKU"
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
    assert len(sent) == 10 and sent[1]["content"] == "¿Qué hace el registro x17?"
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
    assert payload["thinking"]["type"] == "enabled" and "tools" not in payload
    assert payload["messages"][-1] == {"role": "user", "content": prompt}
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
    assert '"location":7,"value":23' in system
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
