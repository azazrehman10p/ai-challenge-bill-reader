import asyncio
from pathlib import Path

import pytest

from billreader.answering import AnswerResult
from billreader.errors import LLMError
from billreader.llm.base import LLMJson
from billreader.models import Extended, Extraction, Level1
from billreader.service import RecordingClient
from billreader.storage import Store


def test_bill_history_lists_reopens_and_deletes(tmp_path: Path):
    store = Store(tmp_path / "db.sqlite", tmp_path / "uploads")
    bill = store.add_bill("abc123", "LESCO_0006.png", "image/png", b"\x89PNG\r\n\x1a\nfake")
    ex = Extraction(level1=Level1(provider="LESCO", bill_month="2026-08", units_consumed=65, payable_within_due_date=44912),
                    extended=Extended())
    store.save_extraction(bill["id"], ex, {"valid": True})
    store.set_provider(bill["id"], "LESCO")
    store.log_qa(bill["id"], "How much of my bill is taxes?", AnswerResult(related=True, answer="PKR 1,723.51.", provider="fake", model="m"))

    [row] = store.list_bills()
    assert row["bill_id"] == bill["id"] and row["bill_month"] == "2026-08" and row["payable_within_due_date"] == 44912
    assert row["questions"] == 1
    assert store.qa_history(bill["id"])[0]["answer"] == "PKR 1,723.51."

    store.delete_bill(bill["id"])
    assert store.list_bills() == [] and store.get_bill(bill["id"]) is None
    assert not Path(bill["path"]).exists()


def test_every_llm_call_is_recorded_with_totals(tmp_path: Path):
    class Inner:
        provider, model = "anthropic", "claude-opus-5-5"

        async def generate_json(self, system, prompt, schema):
            return LLMJson({"x": 1}, {"input_tokens": 1200, "output_tokens": 40, "cache_read_tokens": 300})

        async def answer(self, system, prompt, tools, run_tool):
            raise LLMError("rate limited")

    store = Store(tmp_path / "db.sqlite", tmp_path / "uploads")
    client = RecordingClient(Inner(), store, "extract", "bill-1")
    asyncio.run(client.generate_json("s", "p", {}))
    asyncio.run(client.generate_json("s", "p", {}))
    with pytest.raises(LLMError):
        asyncio.run(client.answer("s", "p", [], None))

    usage = store.llm_usage()
    assert usage["totals"]["calls"] == 3 and usage["totals"]["failed"] == 1
    assert usage["totals"]["input_tokens"] == 2400 and usage["totals"]["cache_read_tokens"] == 600
    assert usage["by_model"][0]["model"] == "claude-opus-5-5" and usage["by_model"][0]["calls"] == 3
    assert usage["calls"][0]["error"] == "rate limited" and usage["calls"][0]["ok"] == 0
