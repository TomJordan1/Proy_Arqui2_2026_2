from datetime import date
from dataclasses import replace

import pytest

from app.backend.assistant.budget import BudgetError, TutorLimits, Usage, UsageLedger


def test_usage_survives_close_and_restart_and_counts_reasoning_once(tmp_path):
    day = [date(2026, 12, 9)]
    path = tmp_path / "daily.json"
    ledger = UsageLedger(path, today=lambda: day[0])
    limits = replace(TutorLimits(), daily_tokens=1000, output_tokens=256)
    ledger.configure(limits)
    reservation = ledger.reserve(700, 256)
    assert ledger.session.total == 956 and ledger.session.estimated == 1
    other = UsageLedger(path, today=lambda: day[0])
    with pytest.raises(BudgetError, match="otra ventana"):
        other.reserve(10, 0)

    actual = Usage.from_api({"prompt_tokens": 170, "completion_tokens": 40, "total_tokens": 210,
                             "completion_tokens_details": {"reasoning_tokens": 13}})
    ledger.close(reservation, actual)
    assert ledger.session == Usage(170, 40, 13, 1, 0)
    pending = other.reserve(520, 256)
    other.close(pending, None)
    restored = UsageLedger(path, today=lambda: day[0])
    assert restored.session == Usage()
    assert restored.current() == (limits, Usage(690, 296, 13, 2, 1))

    with pytest.raises(BudgetError, match="presupuesto diario"):
        restored.reserve(15, 0)
    day[0] = date(2026, 12, 10)
    assert restored.current() == (limits, Usage())
    restored.close(restored.reserve(15, 0), None)
    assert restored.current()[1].total == 15


def test_oversize_and_corrupt_budget_close_access(tmp_path):
    path = tmp_path / "daily.json"
    ledger = UsageLedger(path)
    with pytest.raises(BudgetError, match="entrada o salida"):
        ledger.reserve(8193, 1024)
    with pytest.raises(BudgetError, match="entrada o salida"):
        ledger.reserve(1, 1025)
    assert ledger.current()[1] == Usage()
    path.write_text('{"version":1,"days":[]}', encoding="utf-8")
    with pytest.raises(BudgetError, match="leer el consumo"):
        ledger.reserve(10, 10)
    assert path.read_text(encoding="utf-8") == '{"version":1,"days":[]}'
