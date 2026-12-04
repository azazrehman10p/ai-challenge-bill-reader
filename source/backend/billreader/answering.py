import json
import re
from dataclasses import dataclass, field
from typing import Any

from .calculator import CalculationError, evaluate
from .facts import build_facts
from .llm.base import LLMClient, ToolSpec
from .llm.prompts import bill_context, retry_note
from .models import Extraction
from .relevance import REJECTION_MESSAGE, classify

CALCULATE = ToolSpec(
    name="calculate",
    description=(
        "Evaluate an arithmetic expression over the bill VARIABLES and return the exact result. "
        "Supports + - * / ( ), sum(), mean(), min(), max(), abs(), round(x, n), len() and list indexing or "
        "slicing such as history_units[-3:]. Use it for every derived number not already in FACTS."
    ),
    parameters={
        "type": "object",
        "properties": {"expression": {"type": "string", "description": "e.g. total_taxes / current_bill * 100"}},
        "required": ["expression"],
        "additionalProperties": False,
    },
)
_NUM = re.compile(r"(?<![\w.])-?\d[\d,]*(?:\.\d+)?")


@dataclass
class AnswerResult:
    related: bool
    answer: str
    verified: bool = True
    unverified: list[str] = field(default_factory=list)
    calculations: list[dict[str, Any]] = field(default_factory=list)
    provider: str | None = None
    model: str | None = None
    usage: dict[str, int] = field(default_factory=dict)


def calc_variables(ex: Extraction) -> dict[str, Any]:
    l1, ext = ex.level1, ex.extended
    v: dict[str, Any] = {
        k: getattr(l1, k)
        for k in (
            "current_bill", "total_charges", "total_taxes", "units_consumed", "previous_reading", "current_reading",
            "arrears", "payable_within_due_date", "payable_after_due_date", "sanctioned_load_kw",
        )
    }
    for c in l1.charges:
        v[f"charge_{c.type}"] = round(v.get(f"charge_{c.type}", 0) + c.amount, 2)
    for t in l1.taxes:
        v[f"tax_{t.type}"] = round(v.get(f"tax_{t.type}", 0) + t.amount, 2)
    hist = sorted((h for h in ext.history if h.units is not None), key=lambda h: h.month)
    if hist:
        v["history_units"] = [h.units for h in hist]
        v["history_bills"] = [h.bill or 0 for h in hist]
        v["history_payments"] = [h.payment or 0 for h in hist]
        v["history_months"] = [h.month for h in hist]
    return v


def _numbers(text: str) -> list[float]:
    out = []
    for m in _NUM.finditer(text):
        try:
            out.append(float(m.group(0).replace(",", "")))
        except ValueError:
            continue
    return out


def unverified_numbers(answer: str, allowed: set[float]) -> list[str]:
    bad = []
    for m in _NUM.finditer(answer):
        raw = m.group(0)
        try:
            n = abs(float(raw.replace(",", "")))
        except ValueError:
            continue
        if n <= 12:
            continue
        decimals = len(raw.split(".")[1]) if "." in raw else 0
        tol = 0.5 * 10**-decimals + 1e-9
        if not any(abs(n - a) <= tol for a in allowed):
            bad.append(raw)
    return bad


async def answer_question(ex: Extraction, question: str, client_factory) -> AnswerResult:
    relevance = classify(question)
    if not relevance.related:
        return AnswerResult(related=False, answer=REJECTION_MESSAGE)

    client: LLMClient = client_factory()
    facts = build_facts(ex)
    variables = calc_variables(ex)
    level1 = ex.level1.to_output()
    extended = ex.extended.model_dump(exclude={"net_metering_evidence"})
    system = bill_context(level1, extended, facts, variables)
    numeric_vars = {k: v for k, v in variables.items() if k != "history_months"}

    allowed = {abs(x) for x in _numbers(json.dumps([level1, extended, facts, variables]) + " " + question)}
    calculations: list[dict[str, Any]] = []

    async def run_tool(name: str, args: dict[str, Any]) -> str:
        if name != CALCULATE.name:
            return f"Error: unknown tool {name}"
        expression = str(args.get("expression", ""))
        try:
            result = evaluate(expression, numeric_vars)
        except CalculationError as e:
            calculations.append({"expression": expression, "error": str(e)})
            return f"Error: {e}"
        values = result if isinstance(result, list) else [result]
        allowed.update(abs(x) for x in values)
        calculations.append({"expression": expression, "result": result})
        return json.dumps(result)

    reply = await client.answer(system, question, [CALCULATE], run_tool)
    bad = unverified_numbers(reply.text, allowed)
    usage = dict(reply.usage)
    if bad:
        reply = await client.answer(system, question + retry_note(bad), [CALCULATE], run_tool)
        bad = unverified_numbers(reply.text, allowed)
        for k, v in reply.usage.items():
            usage[k] = usage.get(k, 0) + v
    return AnswerResult(
        related=True,
        answer=reply.text.replace("**", "").strip(),
        verified=not bad,
        unverified=bad,
        calculations=calculations,
        provider=client.provider,
        model=client.model,
        usage=usage,
    )
