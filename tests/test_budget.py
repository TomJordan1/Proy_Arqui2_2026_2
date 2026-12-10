from datetime import date
from dataclasses import replace
import json

import pytest

from app.backend.assistant.budget import BudgetError, TutorLimits, Usage, UsageLedger


def test_usage_survives_restart_with_cached_and_reasoning_tokens_included(tmp_path):
    day = [date(2026, 12, 10)]
    path = tmp_path / "daily.json"
    ledger = UsageLedger(path, today=lambda: day[0])
    limits = replace(TutorLimits(), daily_tokens=1000)
    ledger.configure(limits)
    waiting = ledger.reserve()
    assert ledger.session.total == 0
    other = UsageLedger(path, today=lambda: day[0])
    with pytest.raises(BudgetError, match="otra ventana"):
        other.reserve()

    usage = Usage.from_api({"prompt_tokens": 980, "completion_tokens": 20, "total_tokens": 1000,
                            "prompt_cache_hit_tokens": 400, "completion_tokens_details": {"reasoning_tokens": 12}})
    ledger.close(waiting, usage)
    assert ledger.session == Usage(980, 20, 12, requests=1, cached=400)
    restored = UsageLedger(path, today=lambda: day[0])
    assert restored.current() == (limits, usage)
    with pytest.raises(BudgetError, match="límite diario voluntario"):
        restored.reserve()
    restored.close(restored.reserve(enforce=False), Usage(requests=1))
    day[0] = date(2026, 12, 11)
    restored.close(restored.reserve(), None)
    assert restored.current()[1] == Usage(requests=1, unreported=1)


@pytest.mark.parametrize("old_limit,new_limit", [(50_000, None), (81_000, 81_000)])
def test_migration_uses_legacy_preferences_and_preserves_qa_totals(tmp_path, old_limit, new_limit):
    path = tmp_path / "daily.json"
    day = date(2026, 12, 10)
    path.write_text(json.dumps({
        "version": 1,
        "limits": {"daily_tokens": old_limit, "enabled": True, "automatic_steps": 72,
                   "input_tokens": 4096, "output_tokens": 1024, "tool_calls": 2},
        "days": {day.isoformat(): {"prompt": 42445, "output": 2609, "requests": 22}},
    }), encoding="utf-8")
    ledger = UsageLedger(path, today=lambda: day)
    limits, usage = ledger.current()
    assert limits.daily_tokens == new_limit and limits.automatic_steps == 72
    assert limits.tool_calls > 2 and usage.total == 45054
    ledger.close(ledger.reserve(), Usage(100, 20, requests=1))
    restored = UsageLedger(path, today=lambda: day)
    assert restored.current() == (limits, Usage(42545, 2629, requests=23))
    assert json.loads(path.read_text(encoding="utf-8"))["version"] == 2


def test_unavailable_statistics_do_not_block_requests_or_overwrite_the_record(tmp_path):
    path = tmp_path / "daily.json"
    malformed = '{"version":1,"days":[]}'
    path.write_text(malformed, encoding="utf-8")
    ledger = UsageLedger(path)
    ledger.close(ledger.reserve(), Usage(30, 15, requests=1))
    with pytest.raises(BudgetError, match="registro local"):
        ledger.current()
    assert ledger.session.total == 45
    assert path.read_text(encoding="utf-8") == malformed
