from dataclasses import dataclass
import json

import pytest
from PySide6.QtCore import QObject, Signal

from app.backend.assistant.context import ContextManager, split_response_chunks
from app.backend.assistant.controller import AssistantController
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
    return {"choices": [{"finish_reason": "stop", "message": {"role": "assistant", "content": text}}]}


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
    assert '"fase":"ID"' in text and '"pc_visible":"0x0000"' in text and '"memoria_no_nula"' not in text
    assert '"registros_no_nulos":{"x1":7}' in text
    assert '"0x0000: addi x1, x0, 7"' in text
    session.step_phase()
    client.respond(tool_calls(call_tool(DETAIL, {"scope": "historial", "params": {"last_n": 8}}),
                              call_tool(DETAIL, {"scope": "memoria", "params": {"start": 4100, "words": 1}}, "c2")))
    followup = client.calls[-1].payload
    assert followup["tool_choice"] == "none"
    assert [m["tool_call_id"] for m in followup["messages"][-2:]] == ["call_1", "c2"]
    recent, memory = [json.loads(m["content"]) for m in followup["messages"][-2:]]
    assert [item["paso"] for item in recent["historial"]] == [1]
    assert memory["memoria"] == [{"direccion": "0x1004", "bytes_le": "00 00 00 00", "palabra": 0}]
    client.respond(answer("En el paso 1, x1 recibió 7 y la fase ID conserva el PC en 0x0000."))
    assert observed == [DETAIL, DETAIL]
    assert tutor.transcript[-1].source == "Tutor TIKU"
    assert "paso 1, versión 1" in tutor.transcript[-2].text
    assert session.snapshot.step == 3


def test_two_tool_calls_is_a_hard_limit_within_one_turn(tutor_fixture):
    tutor, _session, client, _ = tutor_fixture
    tutor.configure(TEST_KEY, False)
    tutor.ask("Dame detalle del PC")
    client.respond(tool_calls(call_tool(DETAIL, {"scope": "estado"}, "c1")))
    client.respond(tool_calls(call_tool(DETAIL, {"scope": "estado"}, "c2")))
    assert len(client.calls) == 3 and client.calls[-1].payload["tool_choice"] == "none"
    client.respond(tool_calls(call_tool(DETAIL, {"scope": "estado"}, "c3")))
    assert tutor.status == TutorStatus.ERROR and len(client.calls) == 3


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


def test_history_sends_four_prior_turns_at_most_and_notifies_trim_once(tutor_fixture):
    tutor, _session, client, _ = tutor_fixture
    tutor.configure(TEST_KEY, False)
    for n in range(7):
        tutor.ask(f"Explica los registros {n}")
        client.respond(answer(f"Explicación breve del turno {n}."))
    tutor.ask("Revisa el estado actual")
    sent = client.calls[-1].payload["messages"]
    assert len(sent) == 10 and sent[1]["content"] == "Explica los registros 3"
    trim_notices = [m for m in tutor.transcript if "Para ahorrar tokens" in m.text]
    assert len(trim_notices) == 1

    tutor.reset_conversation()
    assert not tutor._turns and not tutor._trimmed_notified
    assert "Memoria de la conversación reiniciada" in tutor.transcript[-1].text

    for n in range(5):
        tutor.ask(f"Nueva consulta {n}")
        client.respond(answer(f"Respuesta {n}."))
    trim_notices = [m for m in tutor.transcript if "Para ahorrar tokens" in m.text]
    assert len(trim_notices) == 2

    tutor.new_exercise("Suma básica")
    assert not tutor._turns and not tutor._trimmed_notified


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


def test_step_simulator_tool_advances_session_and_updates_turn_view(tutor_fixture):
    tutor, session, client, _ = tutor_fixture
    tutor.configure(TEST_KEY, False)
    assert session.snapshot.step == 0 and session.phase_index == -1

    assert tutor.ask("Avanza una fase paso a paso")
    client.respond(tool_calls(call_tool("step_simulator", {"mode": "phase", "steps": 1})))
    step_delta = json.loads(client.calls[-1].payload["messages"][-1]["content"])
    assert "programa" not in step_delta and step_delta["paso"] == 1
    assert session.snapshot.step == 1 and session.phase_index == 0
    client.respond(answer("Avancé a la fase IF de la primera instrucción."))
    assert not any("corresponde al paso" in msg.text for msg in tutor.transcript)

    assert tutor.ask("Completa la instrucción actual")
    client.respond(tool_calls(call_tool("step_simulator", {"mode": "instruction", "steps": 1})))
    assert session.phase_index == 3 and session.snapshot.registers[1] == 7
    client.respond(answer("Listo, ya se completó WB y x1 vale 7."))


def test_split_response_chunks_preserves_markdown_blocks_and_merges_short_tail():
    short = "x1 vale 7 tras ejecutar `addi x1, x0, 7`."
    assert split_response_chunks(short) == [short]

    long_md = (
        "En la fase IF se obtiene la instrucción desde IMEM usando el PC actual y se prepara la lectura "
        "para la etapa de decodificación donde se identifican los registros fuente y el inmediato.\n\n"
        "### Tabla de registros\n"
        "| Reg | Valor |\n"
        "|---|---|\n"
        "| x1 | 7 |\n"
        "| x2 | 5 |\n\n"
        "```asm\n"
        "addi x1, x0, 7\n"
        "addi x2, x0, 5\n"
        "add x3, x1, x2\n"
        "```\n\n"
        "Luego en EX la ALU suma los operandos y en WB escribe el resultado en el banco de registros, "
        "actualizando el PC visible al destino siguiente.\n\n"
        "Nota final."
    )
    chunks = split_response_chunks(long_md)
    assert len(chunks) >= 2
    assert any("| x1 | 7 |\n| x2 | 5 |" in c for c in chunks)
    assert any("```asm\naddi x1, x0, 7\naddi x2, x0, 5\nadd x3, x1, x2\n```" in c for c in chunks)
    assert not any(c.strip().endswith("### Tabla de registros") for c in chunks)
    assert len(chunks[-1]) >= 80


def test_chunked_response_keeps_unified_history_single_ready_and_static_prefix(tutor_fixture):
    tutor, _session, client, _ = tutor_fixture
    tutor.configure(TEST_KEY, False)
    added, ready = [], []
    tutor.message_added.connect(added.append)
    tutor.response_ready.connect(ready.append)

    tutor.ask("Explica el flujo completo")
    payload = client.calls[-1].payload
    assert payload["max_tokens"] == 900
    base_prefix = payload["messages"][0]["content"]

    long_reply = (
        "Primer párrafo con explicación detallada sobre la lectura de la instrucción en IF y la decodificación "
        "de sus campos en ID para preparar los operandos necesarios en el banco de registros.\n\n"
        "Segundo párrafo con el cálculo de la ALU en EX y la escritura final del resultado en WB sobre el "
        "registro destino x1, dejando el PC listo para la siguiente dirección secuencial.\n\n"
        "Tercer párrafo resumiendo que x0 permanece siempre en cero y no cambia nunca."
    )
    client.respond(answer(long_reply))

    deepseek_msgs = [m for m in added if m.source == "Tutor TIKU"]
    assert len(deepseek_msgs) >= 2
    assert len(ready) == 1 and ready[0] == deepseek_msgs[-1]

    tutor.ask("Propón otra variante", PROPOSE)
    followup = client.calls[-1].payload
    assert followup["messages"][0]["content"].startswith(base_prefix)
    assert followup["messages"][-2] == {"role": "assistant", "content": long_reply}


def test_split_caps_max_chunks_protects_inline_markdown_and_skips_exercise(tutor_fixture):
    many_paras = "\n\n".join(
        f"Párrafo número {i} con suficiente texto para superar el límite de trescientos cuarenta caracteres "
        f"cuando se combina con otros bloques y forzar múltiples burbujas en el panel."
        for i in range(8)
    )
    chunks = split_response_chunks(many_paras)
    assert len(chunks) == 4

    inline_text = (
        "En RV32I puedes usar p. ej. `addi x1, x0, 1. 2` o **nota. importante** sin que se corte en medio "
        "de una expresión en línea ni en 1. primer elemento cuando el párrafo supera el tamaño objetivo "
        "para dividir la respuesta en el panel inferior del simulador." * 2
    )
    inline_chunks = split_response_chunks(inline_text)
    assert all("`addi x1, x0, 1. 2`" in c for c in inline_chunks if "`addi" in c)
    assert all("**nota. importante**" in c for c in inline_chunks if "**nota" in c)
    assert not any(c.rstrip().endswith(("p.", "ej.", "1.")) for c in inline_chunks)

    tutor, _session, client, _ = tutor_fixture
    tutor.configure(TEST_KEY, False)
    added = []
    tutor.message_added.connect(added.append)
    tutor.new_exercise("Ejercicio largo")
    long_statement = "Calcula la suma iterativa paso a paso verificando cada registro intermedio. " * 7
    client.respond(answer(json.dumps({
        "title": "Ejercicio extenso",
        "statement": long_statement.strip(),
        "goals": [{"kind": "register", "location": 3, "value": 10}],
    })))
    assert len([m for m in added if m.source == "Tutor TIKU"]) == 1


def test_compact_snapshot_omits_empty_keys_and_formats_labels(tutor_fixture):
    tutor, _session, _client, _ = tutor_fixture
    compact = ContextManager.compact(tutor._facade.capture())
    assert "memoria_no_nula" not in compact
    assert "registros_no_nulos" not in compact
    assert "traza" not in compact
    assert "diagnostico" not in compact
    assert compact["programa"]["filas"][0].startswith("0x0000: ")
