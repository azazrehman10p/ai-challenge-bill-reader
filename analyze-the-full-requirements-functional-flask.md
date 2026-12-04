# Pakistan Electricity Bill Reader: Foundation Plan

## Context

This is 10P App Challenge 001, the Utility Bill Decoder. The deadline is **Sun 06/12/2026 11:59 PM PKT**, and today is 05/12. The repo is empty apart from `README.md`, `LICENSE`, `prompts/initial_promp.md` and `challenge_detail/` (the guide, 5 train bills, 10 test bills, and the `level1.csv`/`level2.csv` templates).

The solution has three graded parts. All three must share the same logic:
1. **Level 1:** extract the bill fields into JSON and write `output/level1.csv` (10 rows).
2. **Level 2:** answer 12 fixed questions per bill and write `output/level2.csv` (120 rows).
3. **The app:** upload a bill, see the original image and the extracted fields, then ask questions.

The user added these product rules on top of the guide:
- Only PNG and JPG are accepted.
- A **local OCR gate** must confirm the image is a Pakistani electricity bill before it is accepted. The image never goes to an AI service.
- Extracted data is stored exactly as printed.
- A **local relevance gate** rejects unrelated questions without calling the LLM.
- **All numbers come from deterministic code**, never from the LLM.

Decisions confirmed with the user:
- **Extraction modes:** both `local` (PaddleOCR + OpenCV + rule parsers, no LLM) and `hybrid` (the same, plus an LLM fallback that sees **OCR text only**, never the image). The mode is set in `.env` and can be overridden per CLI run or per upload.
- **LLM providers:** `anthropic` (Claude API), `gemini` (Google AI Studio) and `claude_code` (Claude Agent SDK on a local Claude Code login), all behind one interface.
- **LLM settings in the UI:** the provider, model, effort and default extraction mode are chosen in a settings panel and saved on the server. API keys stay in the backend `.env` and never reach the browser. The UI only shows whether each provider is configured.
- **Stack:** a FastAPI backend and a Next.js frontend. The code stays lean, with no unnecessary comments and no speculative abstractions.

What the bills look like (seen in the train images):
- **KE:** clean 1653×2339 renders. The 13-month usage history is a **bar chart with numbers rotated 90°**. There is a "Bill Calculation" table, and the late payment tiers are 5% and 10%.
- **LESCO and IESCO:** both use the same PITC/WAPDA template (consumer detail, meter info, bill charges breakdown, a two-column 12-month bill history, L.P. surcharge). Some are **low-res JPGs (698px wide)** or **tilted phone photos**.
- Names, addresses and IDs are covered by grey boxes, and some text is Urdu. The Urdu can be ignored because every required field has an English label.

## Repository layout (matches guide §8.1)

```
output/level1.csv, output/level2.csv     generated, committed
source/
  README.md  .env.example
  backend/
    requirements.txt  (pinned ==, Python 3.12, managed with uv)
    billreader/
      config.py        pydantic-settings, all env vars
      errors.py        typed app errors mapped to HTTP codes and messages
      models.py        Level1, ChargeLine, TaxLine, HistoryEntry, BillRecord, OcrToken
      imaging.py       byte validation (magic bytes, size, dimensions, Pillow bomb guard) and OpenCV preprocessing
      ocr.py           PaddleOCR singleton, returns tokens (text, bbox, conf), plus a rotated-crop pass
      layout.py        Page helper: rows, label lookup (fuzzy), value right of / below, header-anchored tables
      validation.py    rule-scored "is this a Pakistani electricity bill" gate
      normalize.py     amounts, CR to negative, dates to YYYY-MM-DD, months to YYYY-MM
      parsers/         __init__ (detect provider, dispatch), ke.py, pitc.py (LESCO and IESCO)
      checks.py        arithmetic consistency checks
      extraction.py    the local and hybrid pipelines, and the LLM text fallback with grounding
      facts.py         deterministic derived metrics (the "fact sheet")
      calculator.py    safe AST evaluator used as the LLM's only calculation tool
      relevance.py     local question gate
      answering.py     prompt, tool loop, numeric-grounding verifier
      llm/             base.py (protocol, PROVIDERS registry, factory), anthropic.py, gemini.py, claude_code.py, prompts.py
      settings.py      runtime LLM and extraction settings, stored in SQLite and seeded from .env
      storage.py       SQLite and original-bytes file store
      service.py       BillService, the single entry point used by both the API and the CLI
      api.py           FastAPI app
      cli.py           generate | extract | ask | eval
    tests/  fixtures/ (ground truth for the 5 train bills, cached OCR dumps)
  frontend/            Next.js (App Router, TypeScript, Tailwind)
demo/demo.mp4
prompts/              coding-agent prompts and trajectory export (guide §8.4)
```

Fix `.gitignore` first. The current uncommitted change **removed all the Python ignores, so `.env` is no longer ignored**. Restore the Python template and add `.env`, `data/`, `node_modules/`, `.next/` and `source/backend/fixtures/ocr_cache/`. Keep `challenge_detail/` ignored.

## Core design

### 1. Upload and storage (requirement 1, 5)
- Check that the extension is `.png`, `.jpg` or `.jpeg` **and** that the magic bytes match. Reject anything else with 415. Also enforce a size limit (413), a minimum resolution, and `Image.MAX_IMAGE_PIXELS`.
- Save the **original bytes unchanged** as `data/uploads/{sha256}.{ext}`. `GET /api/bills/{id}/image` serves those bytes with their original content type, so the UI shows the bill exactly as uploaded. Uploads are deduplicated by hash, so a repeat upload reuses the stored OCR and extraction.
- SQLite tables:
  - `bills`: id, sha256, filename, mime, provider, mode, created_at.
  - `ocr_results`: raw tokens with bboxes and confidences, plus the engine/model version.
  - `extractions`: the `level1` JSON, `extended` (history, late-payment tiers, FPA month, net-metering evidence), `raw` (the printed string for every field, e.g. `{"arrears": {"raw": "38209CR", "value": -38209}}`) and the `checks` results.
  - `qa_log`: question, related flag, answer, provider, model, tokens, verified flag.
- Storing both the printed string and the normalized value is what "stored exactly as it appears" means in practice.

### 2. OCR and preprocessing (requirement 6)
- Use **PaddleOCR 3.x**. The model is configurable through `OCR_MODEL` (PP-OCRv6 if the installed package ships it, otherwise PP-OCRv5). It runs on CPU on the M2 and loads once in the FastAPI lifespan. Calls run in a threadpool.
- OpenCV steps:
  - Apply EXIF orientation.
  - Upscale images narrower than about 1400px. This matters for the 698px IESCO JPG.
  - Deskew with `minAreaRect` on a text mask, but only when the angle is above 0.5°.
  - Use light CLAHE for photos only.
- Do **not** binarize aggressively, because it hurts PaddleOCR.
- For the KE history chart, locate the "Usage History" header, crop the chart, rotate the crop 90° and OCR it again. Then match each number to its month label by x-centre.
- The **first task is a spike**: run OCR on all 15 bills, dump the tokens to `fixtures/ocr_cache/*.json` and record timing. Parser work then iterates on the cached tokens without re-running OCR.

### 3. Bill validation gate (requirement 6)
`validation.py` scores the OCR tokens and never sends anything to an LLM. It returns `ValidationResult(valid, score, provider, signals)`.
- **Provider signature** (high weight): KE, K-Electric, LESCO, IESCO, the other DISCOs (MEPCO, FESCO, GEPCO, PESCO, HESCO, SEPCO, QESCO, TESCO), "Electric Supply Company", "Electricity Consumer Bill".
- **Billing vocabulary groups** (at least 4 required): units/kWh, previous/present/current reading, due date, bill month, tariff, sanctioned load, payable within/after due date, GST/sales tax, electricity duty, FPA/FCA, arrears, meter.
- **Numeric structure:** at least 2 parseable dates, at least 5 amount-like numbers, and a plausible reading pair.
- **Negative markers:** gas utilities (SNGPL, SSGC, MMBTU, hm³) and receipt or invoice vocabulary.
- **Unreadable vs not a bill:** a low token count or low mean confidence returns *"The image could not be read clearly…"*. A failed score returns exactly *"The uploaded image does not appear to be a valid Pakistani electricity bill."*
- Calibrate the threshold so that all 15 bills pass and a set of negatives in `tests/fixtures/negatives/` fails. The negatives are rendered with PIL: blank, a text document, a gas bill and a receipt.

### 4. Level 1 extraction
- **Parsers:** `parsers/ke.py` and `parsers/pitc.py` use `layout.Page` lookups (label → value on the same row or below, with rapidfuzz for OCR typos) and header-anchored tables. They only read values that are **printed**. Anything they can't read with confidence becomes `null`, because the guide scores a correct null as correct.
- **Normalization rules from guide §5.2:**
  - Strip commas and currency symbols.
  - `CR` and trailing `-` become negative numbers.
  - Charges and taxes are classified **by the section they're printed in**.
  - Zero and blank lines are skipped.
  - `payable_after_due_date` takes the highest of the late amounts.
  - Identifiers are never extracted.
- **`checks.py` consistency checks:**
  - current − previous ≈ units (taking MF into account)
  - Σ charges ≈ total_charges
  - Σ taxes ≈ total_taxes
  - charges + taxes ≈ current_bill
  - current_bill + arrears ≈ payable_within
  - payable_after > payable_within
  - date order: reading ≤ issue ≤ due
- **Hybrid mode:**
  1. Collect the fields that are null or that failed a check.
  2. Send the **OCR text only**, rebuilt in reading order from the tokens and with identifier-like patterns masked (CNIC, 10+ digit numbers), to `LLMClient.generate_json`. Only the requested fields are asked for.
  3. Accept a returned value **only if its printed form appears in the OCR text**. This keeps "as printed" true and blocks hallucinated values.
  4. Re-run the checks. An LLM value never overwrites a value that passed its checks.
- **`extended`** holds the data that Level 2 needs: 12-month history (month, units, billed, paid, status), the late-surcharge tiers, the FPA/FCA reference month, the net-metering evidence (export/import readings, "Net Metering" or solar labels) and the meter multiplier.

### 5. Question relevance gate (requirement 2, 4)
`relevance.py` is local and costs no tokens. It returns `{related, score, matched_terms, reason}`.
- Weighted lexicon:
  - Strong terms: bill, electricity, unit(s), kWh, tariff, FPA, FCA, GST, tax, surcharge, arrears, due date, reading, meter, load, solar, net-metering, payable, consumption.
  - Medium terms: pay, month names, summer, winter, average, compare, estimate, trend, cost, more, less.
  - All Level 1 field aliases count as well.
- Typos are handled with rapidfuzz (score of 85 or more).
- **Rejected:** off-topic markers (code, recipe, weather, poem, sports, politics…), prompt-injection phrases, empty input, and input over 500 characters.
- **Accepted:** at least 1 strong term, or at least 2 medium terms with no off-topic marker.
- A rejected question returns a fixed message, and **the LLM client is never constructed**.
- Tests: all 12 challenge questions plus the guide §6.2 samples must pass, and a list of off-topic questions must be rejected.

### 6. Deterministic numbers in answers (requirement 3)
**Defense in depth.**
1. **`facts.py` fact sheet.** It is computed with `Decimal` from the stored record, and every fact carries its value and a short "method" string. The method string lets the LLM explain how an estimate was made, which guide §6.1 asks for. The facts cover:
   - tax share % and the split of each charge
   - late surcharge amount and tiers (payable after − payable within)
   - FPA amount and month
   - effective rate per unit
   - history stats: mean units, with and without the current month
   - the max and min month
   - the same month last year vs the current month (difference and %)
   - the last-3-month trend
   - summer (Jun–Aug) vs winter (Dec–Feb) totals and averages, and their difference
   - months paid vs months billed, with unpaid months listed
   - next-month estimates (same month last year, 3-month average, linear trend), each labelled as an estimate
   - 12-month billed total ÷ 12 as the monthly set-aside
   - the estimated bill if consumption repeats last month's, under both meanings of "last month", stated explicitly
   - net metering yes/no, with the evidence
2. **`calculate(expression)` tool** for one-off questions. It is a safe AST evaluator over a flat namespace of bill and fact variables (`current_bill`, `history_units`, …). It supports `+ − × ÷`, `sum`, `mean`, `min`, `max`, `round`, `abs` and list slicing. No names outside that namespace and no attribute access are allowed.
3. **Grounding verifier.** Every number in the final answer must match, after normalizing commas, `PKR` and `%` and allowing rounding to 0–2 dp, one of these: a bill value, a fact, a tool result, a date or year on the bill, or a small count of 12 or less.
   - On a miss, retry once with the unverified numbers listed.
   - If it still fails, return the answer with `verified: false`. The UI shows a warning and the CLI logs a count.
4. **Prompt rules** (`llm/prompts.py`):
   - Answer only from the provided data, and use facts or `calculate` for every number.
   - Label estimates and state the interpretation used for ambiguous questions.
   - Say when a value isn't on the bill.
   - Answer in English, never include identifiers, and keep it to 2–5 sentences.
5. The LLM only sees `level1`, `extended` and the fact sheet, never the raw OCR.

### 7. LLM abstraction
`llm/base.py` defines this protocol:

```python
class LLMClient(Protocol):
    async def generate_json(self, system: str, prompt: str, schema: dict) -> dict
    async def answer(self, system: str, prompt: str, tools: list[ToolSpec], run_tool: Callable) -> LLMAnswer  # text, tool_calls, usage
```

`get_client(llm_settings)` raises `LLMNotConfiguredError` when the provider's key or login is missing.

**Runtime LLM settings.** The UI chooses these values; the `.env` keeps the secrets.
- `settings.py` stores `{provider, model, effort, extraction_mode}` in a one-row `app_settings` SQLite table.
- On first run, that row is seeded from the `.env` defaults (`MODEL_PROVIDER`, `MODEL_NAME`, `LLM_EFFORT`, `EXTRACTION_MODE`).
- `BillService` reads the current row on every request, so a change in the UI takes effect immediately, with no restart. The CLI `generate` uses the same row unless `--provider`, `--model` or `--mode` is passed.
- `llm/base.py` has a `PROVIDERS` registry. For each provider it records a label, suggested models (the model field is still free text) and whether effort is supported. It also has an `is_configured()` check:
  - `anthropic`: `ANTHROPIC_API_KEY` is set.
  - `gemini`: `GEMINI_API_KEY` is set.
  - `claude_code`: the `claude` CLI is on PATH.
- Validation on save rejects an unknown provider or effort value with 422. Saving a provider that isn't configured is allowed, but the response carries a warning and Q&A then returns the 503 "not configured" error.
- API keys are never accepted or returned by any endpoint, and never logged.

- **anthropic:**
  - Use the official `anthropic` SDK at its current pinned version. The locally installed 0.28 is too old.
  - The default `MODEL_NAME` is `claude-opus-5-5`. The user can configure a cheaper model such as `claude-haiku-5-5`.
  - Set `output_config.effort` from `LLM_EFFORT`.
  - Use a manual tool loop with `tool_choice` set to auto. Forced tool choice returns a 400 on Opus 5.5.
  - Put the bill context in the system prompt with `cache_control`, so the 12 batch questions per bill reuse the cache.
  - Turn on server-side refusal fallbacks (`fallbacks: "default"` with the `server-side-fallback-2026-07-01` beta). Note this in the README.
  - Use structured outputs (`output_config.format`) for `generate_json`.
  - Catch typed SDK errors and map them to app errors.
- **gemini:** use the `google-genai` SDK with function declarations and a manual function-calling loop, and `response_schema` for JSON. The model comes from `MODEL_NAME`; confirm the current model ID at implementation time.
- **claude_code:**
  - Use `claude-agent-sdk` `query()` on the local Claude Code login, so no API key is needed.
  - **Turn off built-in tools** and expose only `calculate` through an in-process SDK MCP server, with `max_turns` capped.
  - JSON output is parsed and then validated against the schema.
  - Take the exact API from code.claude.com/docs/en/agent-sdk at implementation time.
  - This provider is for local development and testing. Production uses the API providers.
- Every provider gets a timeout, bounded retries and a token-usage log.

### 8. API (FastAPI)

| Endpoint | Behaviour |
|---|---|
| `POST /api/bills?mode=local\|hybrid` (multipart) | 201 returns `{bill_id, level1, extended, checks, validation}`. Errors: 415 wrong type, 413 too large, 422 `not_a_bill` (exact message), 422 `unreadable`. |
| `GET /api/bills/{id}` | The stored record. |
| `GET /api/bills/{id}/image` | The original bytes. |
| `POST /api/bills/{id}/questions` `{question}` | `{related, answer, verified, calculations[], provider, model}`. An unrelated question returns 200 with `related:false` and no LLM call. A missing key returns 503 with a clear message. |
| `GET /api/settings/llm` | Current `{provider, model, effort, extraction_mode}` plus `providers[]` (id, label, configured, suggested models, supports_effort). No secrets. |
| `PUT /api/settings/llm` | Saves the settings after validation. Returns the saved settings and any warning. |
| `GET /api/health` | OCR readiness, the active provider and model, and the extraction mode. |

All errors use the same shape: `{error: {code, message}}`. CORS comes from `CORS_ORIGINS`. Next.js proxies `/api/*` to the backend through `next.config` rewrites.

### 9. CLI (`python -m billreader.cli`)
- **`generate`** `--bills <dir> --templates <dir> --out ../../output --mode hybrid`:
  - Reads the templates and keeps row order and the `bill_id`/`question_id`/`question` cells unchanged.
  - Writes `level1.csv` with compact single-line JSON through `csv.writer`, which doubles the quotes as §5.5 requires, then `level2.csv`.
  - Runs answers concurrently behind a semaphore.
  - **Never leaves a cell empty.** If the LLM fails after retries, it writes a fact-based fallback sentence and logs it.
  - Asserts 10 and 120 rows.
- **`extract <image>`** and **`ask <image> "<q>"`** are for debugging.
- **`eval --mode local|hybrid`** compares output to the ground truth for the 5 train bills (`fixtures/ground_truth/*.json`, hand-labelled from the images) and prints accuracy per field. This is how the user compares the two modes. It touches nothing in `output/`.

### 10. Frontend (Next.js)
A single page:
- **SettingsPanel** (opened from a gear icon in the header):
  - provider select, showing a configured / not-configured badge for each provider
  - model combobox with suggestions that also accepts any model ID
  - effort select, shown only when the provider supports it
  - default extraction mode, `local` or `hybrid`
  - Saving calls `PUT /api/settings/llm`.
  - The header always shows the active provider and model.
- An **upload dropzone** (`accept=".png,.jpg,.jpeg"`) with a per-upload mode override.
- A **BillImage** viewer: `<img>` of the original bytes with fit-to-width, click to zoom and a natural-size toggle.
- **ExtractedDetails:**
  - Summary cards: provider, tariff, bill month, units, current bill, payable within/after due date.
  - Dates and readings.
  - Charges and taxes tables with totals and a check-status badge.
  - History table with plain CSS bars (no chart library).
- **ChatPanel:** shows the question history, styles rejected questions differently, and gives answers "verified" and "estimate" badges.
- An **ErrorBanner** that maps API error codes to messages.

## Conventions
- No unnecessary comments, no dead code, no speculative layers. Each module has one job.
- Secrets live only in `.env`, which is read by pydantic-settings. They are never logged and never passed as CLI arguments.
- `.env.example` sets `MODEL_PROVIDER`, `MODEL_NAME`, `LLM_EFFORT`, `ANTHROPIC_API_KEY`, `GEMINI_API_KEY`, `EXTRACTION_MODE`, `OCR_MODEL`, `DATA_DIR`, `MAX_UPLOAD_MB`, `CORS_ORIGINS` and `BACKEND_URL`.

## Build order (time-boxed)
1. **Scaffold (about 1h):** fix `.gitignore`, set up the uv env and pinned deps, run the OCR spike on all 15 bills, write the OCR cache, review all 10 test-bill images, list layout variants.
2. **Extraction core (about 6h):** imaging, ocr, layout, normalize, validation, the KE and PITC parsers, checks, ground truth for the train bills, and `eval` in local mode.
3. **AI layer (about 3h):** the LLM clients and provider registry, runtime settings, the hybrid fallback, facts, the calculator, relevance, answering with the verifier, and `eval` in hybrid mode.
4. **Service, API and CLI (about 2h):** storage, service, api, and `generate` producing `output/*.csv`.
5. **UI (about 3h):** the Next.js page and components, including the SettingsPanel.
6. **Ship (about 2h):**
   - tests
   - `source/README.md` (runtime, exact commands, AI usage section, design decisions, limitations)
   - `.env.example`
   - prompts and trajectory export into `prompts/`
   - demo video
   - the guide §9.1 checklist

## Verification
- **Tests:** `pytest` in `source/backend` covers normalizers, the validation gate (15 bills accepted, negatives rejected), the relevance gate (12 challenge questions accepted, off-topic rejected), the calculator (including that unsafe expressions are rejected), the grounding verifier, and CSV writing.
- **No LLM on rejection:** a mock client asserts it was never called when a question is rejected.
- **Extraction accuracy:** `python -m billreader.cli eval --mode local` and then `--mode hybrid`, comparing field accuracy.
- **Batch run:**
  1. Run `python -m billreader.cli generate --bills ../../challenge_detail/test/bills --templates ../../challenge_detail/test/csv --out ../../output`.
  2. Assert 10 and 120 rows, no empty cells, every JSON cell parses, and all 19 keys are present.
  3. Spot-check 2 bills against their images.
- **End to end:**
  1. Run `uvicorn billreader.api:app` and `npm run dev`.
  2. Upload a KE, a LESCO photo and the low-res IESCO JPG. Check that the image matches the original and the fields render.
  3. Ask 3 challenge questions and 1 off-topic question. The off-topic one must be rejected instantly with no LLM log entry.
  4. Upload a non-bill PNG and a `.gif` and check the error messages.
  5. Unset the API key and check that upload still works while Q&A shows the "not configured" error.
  6. In the SettingsPanel, switch between `anthropic`, `gemini` and `claude_code` and change the model. Ask the same question after each switch and check that the answer's `provider` and `model` fields and the `qa_log` row show the new choice, with no restart.
  7. Select a provider with no key. Check that the badge shows not configured, that saving shows a warning, and that Q&A returns the 503 message.
  8. Check that the settings survive a backend restart, and that `GET /api/settings/llm` contains no key values.
