import logging
import re
from typing import Any

from .checks import failed_fields, repair_ocr_digit, run_checks
from .errors import AppError
from .layout import Page
from .llm.prompts import EXTRACT_RULES, extraction_prompt
from .models import Extraction, OcrResult
from .normalize import parse_amount, parse_date, parse_month
from .parsers import page_of, parse
from .validation import assess

log = logging.getLogger(__name__)
PARSER_VERSION = "2026-12-05.3"

SCALAR_FIELDS = {
    "tariff": "string",
    "sanctioned_load_kw": "number",
    "bill_month": "month",
    "reading_date": "date",
    "issue_date": "date",
    "due_date": "date",
    "previous_reading": "number",
    "current_reading": "number",
    "units_consumed": "number",
    "total_charges": "number",
    "total_taxes": "number",
    "current_bill": "number",
    "arrears": "number",
    "payable_within_due_date": "number",
    "payable_after_due_date": "number",
}
_ID_PATTERNS = re.compile(r"\b\d{5}-\d{7}-\d\b|\b\d[\d\s]{9,}\d\b")
_PRIVATE_LABELS = re.compile(r"NAME\s*&?\s*ADDRESS|Customer\s*Name|Occupant|User\s*Name", re.I)


def extract_local(ocr: OcrResult) -> tuple[Extraction, dict[str, Any]]:
    validation = assess(ocr.tokens)
    ex = parse(ocr, validation.provider)
    repair_ocr_digit(ex)
    ex.checks = run_checks(ex.level1, ex.extended)
    ex.mode = "local"
    return ex, {"valid": validation.valid, "score": validation.score, "provider": validation.provider,
                "signals": validation.signals, "parser_version": PARSER_VERSION}


def redacted_text(page: Page) -> str:
    hidden: set[int] = set()
    for label in page.find(_PRIVATE_LABELS):
        x0, x1 = label.box[0] - label.h, label.box[2] + label.h * 6
        for t in page.within(x0, label.box[1], x1, label.box[3] + label.h * 5).tokens:
            if t is not label:
                hidden.add(id(t))
    rows = []
    for row in page.rows():
        rows.append("  ".join("[hidden]" if id(t) in hidden else _ID_PATTERNS.sub("[id]", t.text) for t in row))
    return "\n".join(rows)


def _schema(fields: list[str]) -> dict[str, Any]:
    props = {f: {"type": ["string", "null"]} for f in fields}
    return {"type": "object", "properties": props, "required": fields, "additionalProperties": False}


def _digits(s: str) -> str:
    return re.sub(r"[^\d]", "", s)


def _grounded(value: str, text: str, kind: str) -> Any:
    if kind == "string":
        return value.strip() if value.strip() and value.strip().lower() in text.lower() else None
    if kind == "number":
        n = parse_amount(value)
        if n is None:
            return None
        variants = {_digits(value), _digits(f"{abs(n):,.2f}"), _digits(f"{abs(n):g}")}
        compact = _digits(text)
        return n if any(v and v in compact for v in variants) else None
    if kind == "date":
        d = parse_date(value)
        return d if d and any(parse_date(m) == d for m in re.findall(r"[\w]+[\s\-/.]+[\w]+[\s\-/.]+\d{2,4}", text)) else None
    if kind == "month":
        m = parse_month(value)
        return m if m and any(parse_month(x) == m for x in re.findall(r"[A-Za-z]{3,9}[\s\-/.']*\d{2,4}|\d{1,2}/\d{2}", text)) else None
    return None


async def fill_with_llm(ex: Extraction, ocr: OcrResult, client_factory) -> Extraction:
    targets = sorted({f for f in SCALAR_FIELDS if getattr(ex.level1, f) is None} | (failed_fields(ex.checks) & set(SCALAR_FIELDS)))
    if not targets:
        return ex
    text = redacted_text(page_of(ocr))
    known = {k: v for k, v in ex.level1.to_output().items() if k in SCALAR_FIELDS and k not in targets}
    try:
        client = client_factory()
        result = (await client.generate_json(EXTRACT_RULES, extraction_prompt(text, targets, known), _schema(targets))).data
    except AppError as e:
        log.warning("LLM fallback skipped: %s", e.message)
        ex.raw["_llm_fallback_error"] = e.message
        return ex

    before = {c.name: c.ok for c in ex.checks}
    for field in targets:
        value = result.get(field)
        if value in (None, ""):
            continue
        grounded = _grounded(str(value), text, SCALAR_FIELDS[field])
        previous = getattr(ex.level1, field)
        if grounded is None or grounded == previous:
            continue
        setattr(ex.level1, field, grounded)
        after = {c.name: c.ok for c in run_checks(ex.level1, ex.extended)}
        if any(before.get(k) is True and after.get(k) is False for k in after):
            setattr(ex.level1, field, previous)
            continue
        ex.raw[field] = str(value)
        ex.llm_fields.append(field)
        before = after
    ex.checks = run_checks(ex.level1, ex.extended)
    return ex


async def extract(ocr: OcrResult, mode: str, client_factory) -> tuple[Extraction, dict[str, Any]]:
    ex, validation = extract_local(ocr)
    if mode == "hybrid":
        ex = await fill_with_llm(ex, ocr, client_factory)
        ex.mode = "hybrid"
    return ex, validation
