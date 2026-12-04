from pathlib import Path

from billreader.answering import AnswerResult
from billreader.models import Extended, Extraction, Level1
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
