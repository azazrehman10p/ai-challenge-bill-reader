# AI API prompts used by the solution

The solution calls an LLM in exactly two places. The source of truth is `source/backend/billreader/llm/prompts.py`, together with the `calculate` tool in `source/backend/billreader/answering.py`. The same prompts are used with every provider (Claude API, Gemini, Claude Code).

Nothing is sent before two local gates pass. The bill-validation gate checks the OCR text, and the question-relevance gate declines unrelated questions without creating an LLM client. Images are never sent.

## 1. Answering a question (Level 2 and the app's chat)

**System prompt.** `ANSWER_RULES` followed by the bill context:

```text
You answer a customer's question about their Pakistani electricity bill.

Rules:
- Use only the BILL DATA and FACTS below. Never use outside tariff, rate or market information.
- Every number you write must come from BILL DATA, FACTS, or a result of the `calculate` tool. Never do arithmetic in your head: if you need a sum, difference, average, percentage or ratio that is not already in FACTS, call `calculate` with an expression over the listed variables.
- If a value needed to answer is not on the bill, say so plainly instead of guessing.
- Label estimates as estimates and say in one short clause how they were calculated (use the FACT's method).
- If the question has more than one reasonable meaning, state the interpretation you used, or answer both briefly.
- Amounts are in PKR. Write amounts like "PKR 1,234.56" and units like "151 units".
- Never mention names, addresses, CNIC, account, reference, consumer or meter numbers.
- Answer in English, in 2-5 sentences of plain text: no Markdown, bold, headings or lists.

BILL DATA (Level 1 fields as printed):
{level1 JSON}

BILL DATA (history and other printed details):
{extended JSON: 12-13 month history (units, bill, payment), late-payment tiers, FPA month, net-metering evidence}

FACTS (pre-computed with code; prefer these):
{fact sheet JSON: each fact has a value and a "method" string}

VARIABLES available to `calculate`:
{flat variables: Level 1 scalars, charge_<type>/tax_<type> sums, history_units/bills/payments/months lists}
```

The facts are computed deterministically in `facts.py`. They include tax share, effective rate per unit, FPA amount and month, late-payment increase and tiers, connection type and its evidence, history max/min, averages, current vs average, same month last year, 3-month trend, summer vs winter, payment record, monthly set-aside, and next-month estimates under several methods. They also include the estimated bill for repeated consumption under both readings of "last month".

The Claude API provider marks the system prompt with `cache_control`, so the 12 questions asked about one bill reuse it.

**User message.** The question text, unchanged.

**Tool.** One tool, run by a safe AST evaluator (no names outside the variables, no attribute access):

```json
{
  "name": "calculate",
  "description": "Evaluate an arithmetic expression over the bill VARIABLES and return the exact result. Supports + - * / ( ), sum(), mean(), min(), max(), abs(), round(x, n), len() and list indexing or slicing such as history_units[-3:]. Use it for every derived number not already in FACTS.",
  "input_schema": {
    "type": "object",
    "properties": {"expression": {"type": "string", "description": "e.g. total_taxes / current_bill * 100"}},
    "required": ["expression"],
    "additionalProperties": false
  }
}
```

**Verification and retry.** Every number in the answer must match a bill value, a fact, a `calculate` result or the question, within rounding. Small counts (≤ 12) are exempt. If any number fails, the same question is asked once more with this note appended:

```text
Your previous answer contained numbers that are not in BILL DATA, FACTS or a `calculate` result: {numbers}. Rewrite the answer using only verifiable numbers; call `calculate` for any derived value.
```

If it still fails, the answer is returned with `verified: false`, shown as a warning in the UI and counted in the CLI summary.

## 2. Hybrid extraction fallback (only with `EXTRACTION_MODE=hybrid`)

This runs only for fields that local OCR and rules left empty or that fail an arithmetic consistency check.

**System prompt** (`EXTRACT_RULES`):

```text
You fill in missing fields of a Pakistani electricity bill (K-Electric or a DISCO such as LESCO or IESCO) from its OCR text.

Rules:
- Copy values exactly as printed in the OCR text. Never calculate, round, correct or guess a value.
- Return null for any field you cannot find printed in the text.
- Amounts: plain numbers without commas or currency; credits printed with CR become negative.
- Dates as YYYY-MM-DD; bill month as YYYY-MM.
- Never return names, addresses, CNIC, account, reference, consumer or meter numbers.
```

**User message:**

```text
Fields to fill: {comma-separated field names}

Already extracted (do not change): {JSON of known scalar fields}

OCR text (rows in reading order, identifiers masked):
{OCR rows; the NAME & ADDRESS block is replaced by [hidden]; CNIC and 10+ digit numbers by [id]}
```

**Output.** Structured JSON output with a schema that has one nullable string per requested field and `additionalProperties: false`. That is `output_config.format` on the Claude API, `response_json_schema` on Gemini and `output_format` on the Claude Agent SDK.

**Acceptance.** A returned value is used only if its printed form appears in the OCR text, and only if it doesn't turn a passing consistency check into a failing one. Accepted fields are listed in `llm_fields` and labelled in the UI.

## Provider settings

| Provider | Call | Notes |
|---|---|---|
| Claude API | `messages.create` with model `claude-haiku-4-5`, structured outputs (`output_config.format`) for extraction, and a manual tool loop of at most 6 rounds. | No effort setting (Haiku 4.5 has none) and no server-side fallback. The responding model is checked against the allowed list. |
| Gemini | `generate_content` with model `gemini-3.5-flash-lite` or `gemini-3.1-flash-lite`, function declarations, automatic function calling disabled, a manual loop, and `response_json_schema` for extraction. | `model_version` in each response is checked against the allowed list. |
| Claude Code | Claude Agent SDK `query()` with model `claude-haiku-4-5`, `tools=[]`, `setting_sources=[]`, `permission_mode="dontAsk"` and an in-process MCP server exposing only `calculate`. `max_turns` is 8 for answers and 2 for extraction. | Uses the local Claude Code login. Claude Code's internal model slots are pinned to `claude-haiku-4-5`, and `model_usage` is checked against the allowed list. |
