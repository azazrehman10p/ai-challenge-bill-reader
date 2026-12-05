import asyncio
import csv
import json

import pytest

from billreader.answering import AnswerResult, answer_question
from billreader.batch import LEVEL1_COLUMNS, UNREADABLE_ANSWER, GenerationJob, read_csv, to_csv, verify
from billreader.errors import NotABillError, UnreadableImageError, UnsupportedFileError
from billreader.extraction import fill_with_llm, redacted_text
from billreader.imaging import validate_upload
from billreader.layout import Page, align_rows
from billreader.llm.base import LLMAnswer, LLMJson
from billreader.models import Extended, Extraction, HistoryEntry, Level1, OcrResult, OcrToken
from billreader.normalize import parse_amount, parse_date, parse_month
from billreader.validation import assess, ensure_bill


def tok(text: str, x: float, y: float, w: float | None = None, h: float = 20, conf: float = 0.99) -> OcrToken:
    return OcrToken(text=text, box=(x, y, x + (w or 12 * len(text)), y + h), conf=conf)


def lines(*rows: str) -> list[OcrToken]:
    return [tok(part, 40 + 300 * i, 40 + 30 * r) for r, row in enumerate(rows) for i, part in enumerate(row.split(" | "))]


@pytest.mark.parametrize(
    ("text", "expected"),
    [("Rs. 19,964", 19964), ("38209CR", -38209), ("1,723.51", 1723.51), ("-75496", -75496), ("12.775", 12775), ("5949.08", 5949.08)],
)
def test_parse_amount(text, expected):
    assert parse_amount(text) == expected


def test_parse_dates_and_months():
    assert parse_date("22 Sep 2026") == "2026-09-22"
    assert parse_date("24 AUG 26") == "2026-08-24"
    assert parse_date("14/09/26") == "2026-09-14"
    assert parse_month("MAR 2026") == "2026-03"
    assert parse_month("AUG 26") == "2026-08"
    assert parse_month("Sep25") == "2025-09"


ELECTRICITY_BILL = lines(
    "LAHORE ELECTRIC SUPPLY COMPANY | ELECTRICITY CONSUMER BILL",
    "BILL MONTH | AUG 26 | READING DATE | 26 AUG 26",
    "ISSUE DATE | 29 AUG 26 | DUE DATE | 09 SEP 26",
    "TARIFF | A-2a(04) | SAN LOAD | 1",
    "PREVIOUS READING | 22238 | PRESENT READING | 22303",
    "UNITS | 65 | MF | 1",
    "Total Electricity Charges | 3,777.49 | Arrears | 39411",
    "Net Electricity Charges | 3,777.49 | Taxes | 1,723.51",
    "Current Bill | 5501 | Grand Total | 44912",
    "PAYABLE WITHIN DUE DATE | 44912 | GST | 590",
    "PAYABLE AFTER DUE DATE | 45263 | Electricity Duty | 57",
    "L.P SURCHARGE | 176 | FPA | 120",
)


def test_validation_accepts_electricity_bill():
    result = assess(ELECTRICITY_BILL)
    assert result.valid and result.provider == "LESCO"


@pytest.mark.parametrize(
    "rows",
    [
        ("SUI NORTHERN GAS PIPELINES LIMITED SNGPL | GAS BILL", "BILL MONTH | AUG 26 | DUE DATE | 09 SEP 26",
         "Gas Consumed MMBTU | 3.2 | hm3 | 90", "PAYABLE WITHIN DUE DATE | 4,500 | PAYABLE AFTER DUE DATE | 4,950",
         "Meter Reading | 1200 | GST | 600", "Arrears | 0 | Total | 4500", "Sales Tax | 600 | Units | 90",
         "Previous Reading | 1100 | Current Reading | 1200"),
        ("GROCERY MART | RECEIPT", "Milk 1L | 280 | Bread | 150", "Eggs | 420 | Total | 850", "Cash | 1000 | Change | 150",
         "Thank you for shopping | 05/12/26", "Items | 3 | Cashier | 2", "VAT | 0 | Discount | 0", "Card | 0 | Paid | 1000"),
        ("Meeting notes | Project kickoff", "Agenda | timeline | budget", "Owner | due next week", "Budget | 50,000 | Risks | 3",
         "Next steps | review | approve", "Attendees | 6 | Room | 4", "Decisions | 2 | Actions | 5", "Notes | draft | final"),
    ],
)
def test_validation_rejects_other_documents(rows):
    tokens = lines(*rows) * 2
    assert not assess(tokens).valid
    with pytest.raises(NotABillError, match="does not appear to be a valid Pakistani electricity bill"):
        ensure_bill(tokens)


def test_validation_flags_unreadable_image():
    with pytest.raises(UnreadableImageError):
        ensure_bill(lines("blurry", "text"))


@pytest.mark.parametrize(
    ("data", "name"),
    [(b"%PDF-1.7", "bill.pdf"), (b"GIF89a", "bill.gif"), (b"not an image", "bill.png"), (b"\x89PNG\r\n\x1a\n", "bill.txt")],
)
def test_upload_rejects_non_images(data, name):
    with pytest.raises(UnsupportedFileError):
        validate_upload(data, name, 1024)


def test_align_rows_handles_print_offset():
    labels = [tok(name, 90, 1018 + 38 * i) for i, name in enumerate(["Total", "Subsidies", "Net", "Taxes", "Current", "Grand"])]
    values = [tok(v, 480, y) for v, y in [("17,367.77", 993), ("17,367.77", 1071), ("3,358.23", 1110), ("20726", 1149), ("54770CR", 1188)]]
    got = [t.text if t else None for t in align_rows(labels, values, 14)]
    assert got == ["17,367.77", None, "17,367.77", "3,358.23", "20726", "54770CR"]


def _ocr(tokens: list[OcrToken]) -> OcrResult:
    return OcrResult(tokens=tokens, width=1600, height=2000, engine="test")


def test_redaction_hides_name_block_and_ids():
    page = Page(
        [tok("NAME & ADDRESS", 40, 100), tok("MUHAMMAD ALI", 40, 125), tok("House 12 Street 4", 40, 150),
         tok("CNIC 35202-1234567-1", 600, 300), tok("REF 0412345678901", 600, 330), tok("Current Bill", 40, 400), tok("5501", 400, 400)],
        1600, 2000,
    )
    text = redacted_text(page)
    assert "MUHAMMAD" not in text and "House 12" not in text
    assert "35202-1234567-1" not in text and "0412345678901" not in text
    assert "Current Bill" in text and "5501" in text


class FakeClient:
    provider, model = "fake", "fake-1"

    def __init__(self, json_reply=None, answers=()):
        self.json_reply, self.answers, self.prompts = json_reply or {}, list(answers), []

    async def generate_json(self, system, prompt, schema):
        self.prompts.append(prompt)
        return LLMJson(self.json_reply, {"input_tokens": 100, "output_tokens": 10})

    async def answer(self, system, prompt, tools, run_tool):
        self.prompts.append(prompt)
        expression = self.answers.pop(0)
        if expression.startswith("calc:"):
            result = await run_tool("calculate", {"expression": expression[5:]})
            return LLMAnswer(text=f"The result is {json.loads(result)}.")
        return LLMAnswer(text=expression)


def test_hybrid_fill_accepts_only_grounded_values():
    ocr = _ocr([tok("NAME & ADDRESS", 40, 100), tok("AYESHA KHAN", 40, 125), tok("Current Bill", 40, 400), tok("5,501", 400, 400)])
    ex = Extraction(level1=Level1(provider="LESCO", total_charges=3777.49, total_taxes=1723.51), extended=Extended())
    client = FakeClient(json_reply={"current_bill": "5,501", "arrears": "99999", "tariff": "A-1a(01)"})
    asyncio.run(fill_with_llm(ex, ocr, lambda: client))
    assert ex.level1.current_bill == 5501
    assert ex.level1.arrears is None and ex.level1.tariff is None
    assert ex.llm_fields == ["current_bill"]
    assert "AYESHA" not in client.prompts[0]


def _bill() -> Extraction:
    level1 = Level1(provider="LESCO", units_consumed=65, total_charges=3777.49, total_taxes=1723.51, current_bill=5501,
                    arrears=39411, payable_within_due_date=44912, payable_after_due_date=45263, bill_month="2026-08")
    history = [HistoryEntry(month=f"2025-{m:02d}", units=100 + m, bill=1000 + m, payment=1000 + m) for m in range(9, 13)]
    return Extraction(level1=level1, extended=Extended(history=history))


def test_unrelated_question_never_builds_llm_client():
    def factory():
        raise AssertionError("LLM client must not be created for unrelated questions")

    result = asyncio.run(answer_question(_bill(), "Write me a poem about the weather", factory))
    assert result.related is False


def test_answer_numbers_are_verified():
    client = FakeClient(answers=["calc:round(total_taxes / current_bill * 100, 1)"])
    result = asyncio.run(answer_question(_bill(), "How much of my bill is taxes?", lambda: client))
    assert result.verified and result.calculations[0]["result"] == 31.3


def test_invented_numbers_are_flagged_after_retry():
    client = FakeClient(answers=["Your taxes are Rs. 9,876.", "Your taxes are Rs. 9,876."])
    result = asyncio.run(answer_question(_bill(), "How much of my bill is taxes?", lambda: client))
    assert not result.verified and result.unverified == ["9,876"]
    assert len(client.prompts) == 2


def test_level1_csv_round_trips_json(tmp_path):
    level1 = _bill().level1.to_output()
    row = {"bill_id": "LESCO_0006", "json": json.dumps(level1, separators=(",", ":"))}
    (tmp_path / "level1.csv").write_text(to_csv(["bill_id", "json"], [row]), encoding="utf-8", newline="")
    assert '""provider"":""LESCO""' in (tmp_path / "level1.csv").read_text(encoding="utf-8")
    _, rows = read_csv((tmp_path / "level1.csv").read_text(encoding="utf-8"), LEVEL1_COLUMNS)
    assert json.loads(rows[0]["json"]) == level1
    with (tmp_path / "level1.csv").open(encoding="utf-8", newline="") as f:
        assert len(list(csv.reader(f))) == 2


def test_ocr_digit_repair_needs_a_unique_fix():
    from billreader.checks import repair_ocr_digit

    ex = Extraction(
        level1=Level1(total_charges=29807, total_taxes=3516, current_bill=38323, arrears=31203, payable_within_due_date=69897),
        extended=Extended(total_fpa=370.76),
        raw={"total_charges": "29807", "total_taxes": "3516", "current_bill": "38323", "arrears": "31203",
             "payable_within_due_date": "69897"},
    )
    repair_ocr_digit(ex)
    assert ex.level1.total_taxes == 8516 and "3516" in ex.raw["_ocr_repair"]

    ambiguous = Extraction(
        level1=Level1(total_charges=100, total_taxes=13, current_bill=118),
        extended=Extended(),
        raw={"total_charges": "100", "total_taxes": "13", "current_bill": "118"},
    )
    repair_ocr_digit(ambiguous)
    assert ambiguous.level1.total_taxes == 13 and "_ocr_repair" not in ambiguous.raw


def test_generation_job_fills_both_templates(tmp_path):
    class Service:
        def get(self, bill_id):
            return {"bill_id": bill_id, "level1": _bill().level1.to_output()}

        async def ask(self, bill_id, question):
            return AnswerResult(related=True, answer="Taxes are PKR 1,723.51.")

    level1 = "bill_id,json\nLESCO_0006,\nKESC_0001,\n"
    level2 = "bill_id,question_id,question,answer\nLESCO_0006,Q1,How much of my bill is taxes?,\nKESC_0001,Q1,How much of my bill is taxes?,\n"

    async def run():
        job = GenerationJob()
        job.start(Service(), level1, level2, {"LESCO_0006": "stored-id"}, tmp_path / "output")
        await job._task
        return job

    job = asyncio.run(run())
    status = job.status()
    assert status["state"] == "done" and status["done"] == 2 and status["failed"] == 1 and status["bills_read"] == 1
    _, rows = read_csv(job.files["level2.csv"], {"answer"})
    assert rows[0]["answer"] == "Taxes are PKR 1,723.51." and rows[1]["answer"] == UNREADABLE_ANSWER
    assert (tmp_path / "output" / "level2.csv").read_bytes().decode("utf-8") == job.files["level2.csv"]
    _, l1 = read_csv(job.files["level1.csv"], LEVEL1_COLUMNS)
    assert json.loads(l1[0]["json"])["provider"] == "LESCO" and json.loads(l1[1]["json"])["provider"] is None


@pytest.mark.parametrize(
    ("output", "problem"),
    [
        ("bill_id,question_id,question,answer\r\nA,Q1,How much tax?,PKR 5.\r\n", "1 rows instead of 2"),
        ("bill_id,question_id,question,answer\r\nA,Q1,How much TAX?,PKR 5.\r\nA,Q2,Due date?,1 May.\r\n", "changed or reordered"),
        ('bill_id,question_id,question,answer\r\nA,Q1,How much tax?,"PKR\n5."\r\nA,Q2,Due date?,1 May.\r\n', "multi-line"),
        ("bill_id,question_id,question,answer\r\nA,Q1,How much tax?,\r\nA,Q2,Due date?,1 May.\r\n", "empty"),
    ],
)
def test_output_check_enforces_template_rules(output, problem):
    template = "bill_id,question_id,question,answer\nA,Q1,How much tax?,\nA,Q2,Due date?,\n"
    with pytest.raises(ValueError, match=problem):
        verify(template, output, "answer")

