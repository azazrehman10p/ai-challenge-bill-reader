import json
from typing import Any

ANSWER_RULES = """You answer a customer's question about their Pakistani electricity bill.

Rules:
- Use only the BILL DATA and FACTS below. Never use outside tariff, rate or market information.
- Every number you write must come from BILL DATA, FACTS, or a result of the `calculate` tool. Never do arithmetic in your head: if you need a sum, difference, average, percentage or ratio that is not already in FACTS, call `calculate` with an expression over the listed variables.
- If a value needed to answer is not on the bill, say so plainly instead of guessing.
- Label estimates as estimates and say in one short clause how they were calculated (use the FACT's method).
- If the question has more than one reasonable meaning, state the interpretation you used, or answer both briefly.
- Amounts are in PKR. Write amounts like "PKR 1,234.56" and units like "151 units".
- Never mention names, addresses, CNIC, account, reference, consumer or meter numbers.
- Answer in English, in 2-5 sentences of plain text: no Markdown, bold, headings or lists."""

EXTRACT_RULES = """You fill in missing fields of a Pakistani electricity bill (K-Electric or a DISCO such as LESCO or IESCO) from its OCR text.

Rules:
- Copy values exactly as printed in the OCR text. Never calculate, round, correct or guess a value.
- Return null for any field you cannot find printed in the text.
- Amounts: plain numbers without commas or currency; credits printed with CR become negative.
- Dates as YYYY-MM-DD; bill month as YYYY-MM.
- Never return names, addresses, CNIC, account, reference, consumer or meter numbers."""


def bill_context(level1: dict[str, Any], extended: dict[str, Any], facts: dict[str, Any], variables: dict[str, Any]) -> str:
    return (
        f"{ANSWER_RULES}\n\nBILL DATA (Level 1 fields as printed):\n{json.dumps(level1, ensure_ascii=False)}"
        f"\n\nBILL DATA (history and other printed details):\n{json.dumps(extended, ensure_ascii=False)}"
        f"\n\nFACTS (pre-computed with code; prefer these):\n{json.dumps(facts, ensure_ascii=False)}"
        f"\n\nVARIABLES available to `calculate`:\n{json.dumps(variables, ensure_ascii=False)}"
    )


def retry_note(unverified: list[str]) -> str:
    return (
        "\n\nYour previous answer contained numbers that are not in BILL DATA, FACTS or a `calculate` result: "
        + ", ".join(unverified)
        + ". Rewrite the answer using only verifiable numbers; call `calculate` for any derived value."
    )


def extraction_prompt(ocr_text: str, fields: list[str], known: dict[str, Any]) -> str:
    return (
        f"Fields to fill: {', '.join(fields)}\n\nAlready extracted (do not change): {json.dumps(known)}"
        f"\n\nOCR text (rows in reading order, identifiers masked):\n{ocr_text}"
    )
