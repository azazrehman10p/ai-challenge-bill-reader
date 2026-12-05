# Pakistan Electricity Bill Reader

Upload a Pakistani electricity bill (KE, LESCO, IESCO and other DISCOs that use the PITC bill template), see the bill exactly as uploaded with its extracted details, and ask questions about it. The same code generates `output/level1.csv` and `output/level2.csv`.

- **Backend:** Python 3.12, FastAPI (`source/backend`)
- **Frontend:** Next.js 16 / React 19 / Tailwind 4 (`source/frontend`)
- **OCR:** PP-OCRv6 models on ONNX Runtime (RapidOCR), running locally
- **LLM (questions, optional extraction fallback):** only models on the challenge's allowed list. That is Claude Haiku 4.5 (Claude API or Claude Code), or Gemini 3.5 Flash-Lite / Gemini 3.1 Flash-Lite (Gemini API), chosen in the UI.

## Runtime and dependencies

| Part | Runtime | Dependencies |
|---|---|---|
| Backend | Python 3.12 (3.13 also tested; 3.14 installs but is untested) | `source/backend/requirements.txt` (exact `==` versions) |
| Frontend | Node.js 24 (tested with 24.14.1; Next.js 16 needs ≥ 20.9) | `source/frontend/package.json` + `package-lock.json` |

Hardware: OCR needs about 2.4 GB of RAM at peak with the default `medium` model (about 1.3 GB with `OCR_MODEL=small`). Plan for at least 2 vCPU and 4 GB RAM.

## Run locally

You need Python 3.12 (or 3.13), Node.js 22 or newer, and Git. Use two terminals: one for the API (port 8000) and one for the UI (port 3000). Then open http://localhost:3000.

The first API start downloads the PP-OCRv6 models (about 140 MB), so it needs internet access once. The Claude API and Gemini providers need their keys in `source/.env`. The Claude Code provider needs the `claude` CLI installed and signed in instead.

### macOS / Linux

```bash
# Install prerequisites (macOS with Homebrew)
brew install python@3.12 node git

# Configure (from the repository root)
cp source/.env.example source/.env              # then add your API key(s) in source/.env

# Terminal 1: API
cd source/backend
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m uvicorn billreader.api:app --port 8000

# Terminal 2 (from the repository root): UI
cd source/frontend
npm ci
npm run dev
```

### Windows

Install the prerequisites once (`winget install Python.Python.3.12`, `winget install OpenJS.NodeJS.LTS`, `winget install Git.Git`), then open a new terminal.

**One click:** double-click `source\run-local.cmd`. It creates `source\.env`, sets up the virtual environment, installs the packages and starts the API and UI in two windows.

**Manual (PowerShell):**

```powershell
# Configure (from the repository root)
Copy-Item source\.env.example source\.env      # then add your API key(s) in source\.env

# Terminal 1: API
cd source\backend
py -3.12 -m venv .venv                         # or py -3.13 / py -3.14
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python -m uvicorn billreader.api:app --port 8000

# Terminal 2 (from the repository root): UI
cd source\frontend
npm.cmd ci
npm.cmd run dev
```

`npm.cmd` avoids PowerShell's script-execution policy, which can block `npm.ps1`. With Docker Desktop you can skip Python and Node: `cd source` then `docker compose up -d --build`.

For a production build of the UI, run `npm run build`, then `npm start`, instead of `npm run dev`. If the API is not on `http://localhost:8000`, set `BACKEND_URL` before `npm run build` (the `/api` proxy target is fixed at build time).

### Using the app

1. Upload a bill (PNG/JPG). The original image is shown with the extracted details: summary amounts, dates, readings, charges and taxes, late-payment tiers, usage history and consistency checks.
2. Ask questions in the chat. Unrelated questions are declined without calling the AI.
3. Every uploaded bill is saved with its extracted details and questions. **New bill** returns to the start page, which lists the saved bills; each one can be opened again (with its previous answers) or deleted.
4. **Settings** (top right) chooses the LLM provider, model and the default extraction mode. The model list contains only allowed models (see [Allowed models](#allowed-models)). The choice is stored on the server and applies immediately. API keys never leave the server.
5. **Compare:** tick two saved bills and press **Compare selected**. The bills appear side by side with a table of amounts, units, effective rate and charges, and the change from the earlier bill to the later one.
6. **Generate CSVs** (top right) runs the solution on a folder of bills from the browser. See [Generate level1.csv and level2.csv](#generate-level1csv-and-level2csv).
7. The layout adapts to phones and tablets.
8. **Settings → LLM usage** logs every AI call (answers and hybrid-extraction fallbacks) with its provider, model, tokens (input, output, cache read/write), duration and status. It also shows combined totals, overall and per model. Cost appears when the provider reports it (Claude Code does).

### Deploy to a server

See [DEPLOY.md](DEPLOY.md). It covers Docker and non-Docker deployment on a VM.

## Generate level1.csv and level2.csv

```bash
# macOS / Linux, from source/backend
.venv/bin/python -m billreader.cli generate --bills ../../challenge_detail/test/bills --templates ../../challenge_detail/test/csv --out ../../output
```

```powershell
# Windows, from source\backend
.venv\Scripts\python -m billreader.cli generate --bills ..\..\challenge_detail\test\bills --templates ..\..\challenge_detail\test\csv --out ..\..\output
```

**In the app:** press **Generate CSVs**, choose the folder that holds the bill images and the two templates (for example `challenge_detail/test`), then press **Generate**. Each bill is read like a normal upload and every template question is answered, with a progress bar. Both files are saved to `OUTPUT_DIR` (default: the repository's `output/` folder) and offered for download.

The command and the button share the same code. Before saving, the output is re-read and checked against the templates: same column names, same rows in the same order, unchanged `bill_id`, `question_id` and `question`, and no empty or multi-line `json`/`answer` cells. Each `json` cell must hold the 18 Level 1 keys in order. Nothing is saved if a check fails. Quoting uses Python's `csv` module, so quotes inside the JSON are doubled.

- `--bills` is the folder of bill images and `--templates` the folder holding the `level1.csv` and `level2.csv` templates. Rows, ids and questions are kept exactly as in the templates.
- Optional: `--mode local|hybrid` (extraction), `--provider anthropic|gemini|claude_code` and `--model <id>` override the saved settings for this run. `--concurrency 4` sets parallel questions.
- No cell is left empty. If a bill cannot be read or the LLM fails, the cell gets an explanatory sentence and the run reports how many.

Other commands (from `source/backend`, with `python` meaning `.venv/bin/python` or `.venv\Scripts\python`):

```bash
python -m billreader.cli extract path/to/bill.png [--mode local|hybrid] [--full]   # print Level 1 JSON
python -m billreader.cli ask path/to/bill.png "How much of my bill is taxes?"
python -m billreader.cli eval --bills ../../challenge_detail/train/bills --mode local  # accuracy vs fixtures/ground_truth
python -m pytest                                                                     # unit tests
```

## Environment variables

All are listed in `source/.env.example`. The backend reads `source/.env` (or `source/backend/.env`).

| Variable | Default | Purpose |
|---|---|---|
| `MODEL_PROVIDER` | `anthropic` | Initial LLM provider: `anthropic`, `gemini` or `claude_code` (changeable in the UI) |
| `MODEL_NAME` | `claude-haiku-4-5` | Initial model id; must be an allowed model (`claude-haiku-4-5`, `gemini-3.5-flash-lite`, `gemini-3.1-flash-lite`) |
| `LLM_EFFORT` | `medium` | Kept for future models; none of the allowed models takes an effort setting |
| `LLM_TIMEOUT_S` | `120` | Per-request LLM timeout |
| `ANTHROPIC_API_KEY` | – | Claude API key |
| `GEMINI_API_KEY` | – | Google AI Studio key |
| `EXTRACTION_MODE` | `hybrid` | Initial default extraction mode |
| `OCR_MODEL` | `medium` | PP-OCRv6 size: `tiny`, `small`, `medium` |
| `DATA_DIR` | `data` | SQLite database and original uploads |
| `OUTPUT_DIR` | `../../output` | Where the **Generate CSVs** button saves `level1.csv` and `level2.csv` |
| `MAX_UPLOAD_MB` | `10` | Upload size limit |
| `CORS_ORIGINS` | `http://localhost:3000` | Allowed browser origins |
| `BACKEND_URL` | `http://localhost:8000` | Frontend proxy target |

## How it works

1. **Upload checks.** Only `.png`, `.jpg` and `.jpeg` are accepted, and the file content must match (magic bytes). There is also a size limit, a minimum resolution and a decompression-bomb guard. The original bytes are stored unchanged and served back as-is, so the UI shows the bill exactly as uploaded. Uploads are deduplicated by SHA-256.
2. **Local OCR.** Images are corrected for EXIF orientation, resized, deskewed (OpenCV), then read by PP-OCRv6 on ONNX Runtime. The rotated numbers in the KE usage chart are read with a second, rotated OCR pass. **The image is never sent to any AI service.**
3. **Bill validation gate (local).** The OCR text is scored before anything is stored:
   - provider names (KE and the DISCOs);
   - billing vocabulary groups (units, readings, due date, tariff, GST, FPA…);
   - dates and amounts;
   - negative markers (gas, telecom and water utilities).

   Too little or low-confidence text gives "unreadable". A low score gives exactly *"The uploaded image does not appear to be a valid Pakistani electricity bill."*
4. **Level 1 extraction.** Layout-aware parsers read values next to or below their printed labels.
   - **Templates covered:** KE; the PITC template (LESCO, IESCO, HAZECO and other DISCOs); the legacy LESCO web bill.
   - **Print offsets:** table values printed out of line with the pre-printed labels are matched by estimating one vertical offset per table.
   - **As printed:** values are stored as printed (the raw string is kept alongside each normalised number). Anything not confidently read stays `null`.
   - **Consistency checks:** units vs readings × MF, charge and tax sums, charges + taxes vs current bill, current bill + arrears/FPA vs payable, late amount ≥ payable, date order.
   - **OCR digit repair:** if a check fails and exactly one change of a commonly confused digit (3/8, 5/6, 6/8, 1/7, 0/8) in one printed total makes every check pass, that total is corrected and the correction is shown in the UI.
5. **Hybrid mode (optional).**
   - Only fields that are missing or that fail a check are requested from the LLM.
   - The LLM sees the OCR text only: the name and address block and ID-like numbers are removed first.
   - An answer is accepted only if its printed form appears in the OCR text and it doesn't break a check that was passing.
6. **Question relevance gate (local).** Bill-related vocabulary is scored, with fuzzy matching for typos. Off-topic and prompt-injection patterns are rejected. Unrelated questions are declined without creating an LLM client, so no tokens are spent.
7. **Deterministic numbers.**
   - A fact sheet is computed in code: tax share, effective rate, history statistics, trends, seasonal comparison, payment record, set-aside amount and labelled estimates with their method.
   - The LLM also gets a safe `calculate` tool (an AST evaluator) for anything else.
   - Every number in the answer must match a bill value, a fact or a tool result. Otherwise the model is asked once to fix it, and a remaining mismatch is flagged as `verified: false` (shown in the UI).

## AI usage

| Category | Used |
|---|---|
| OCR / vision models | PP-OCRv6 (`medium` detection + recognition) via RapidOCR 3.10 on ONNX Runtime 1.32, **local**. No cloud OCR or vision API. |
| LLM models and APIs the code calls | Only models on the challenge's allowed list (see [Allowed models](#allowed-models)): **Claude Haiku 4.5** (`claude-haiku-4-5`) through the Anthropic Claude API (`anthropic` SDK) or through **Claude Code** (Claude Agent SDK, built-in tools disabled, only the `calculate` tool exposed); **Gemini 3.5 Flash-Lite** (`gemini-3.5-flash-lite`) and **Gemini 3.1 Flash-Lite** (`gemini-3.1-flash-lite`) through the Google Gemini API (`google-genai` SDK). No other model is called. |
| What the LLM receives | For answers: the extracted Level 1 values, the extended data (history, late-payment tiers) and the computed fact sheet. For hybrid extraction: OCR text with names, addresses and ID numbers removed. Never the image. |
| Model used for the submitted CSVs | Level 1: local extraction only (`--mode local`, no LLM). Level 2: Claude Haiku 4.5 (`claude-haiku-4-5`) through the Claude Code provider. |
| AI coding tools | Claude Code (Claude Opus 5.5) for design, implementation, debugging and tests. This is the coding assistant only; the solution does not call that model. Prompts and the trajectory are in `prompts/`. |
| Other AI services | none |

### Allowed models

The challenge allows only these models: Claude Haiku 4.5, Gemini 3.5 Flash, Gemini 3.5 Flash-Lite, Gemini 3.1 Flash, Gemini 3.1 Flash-Lite, GPT-4.1 mini and GPT-5 mini. The code enforces this in four places (`billreader/llm/base.py`):

- **Offered models:** each provider lists only `claude-haiku-4-5` (Claude API, Claude Code) or `gemini-3.5-flash-lite` / `gemini-3.1-flash-lite` (Gemini). `gemini-3.5-flash` is not offered because the Gemini API reroutes it to `gemini-3.6-flash`, and there is no `gemini-3.1-flash` text model ID.
- **Validation:** saving any other model in Settings, setting it in `.env` or passing it to the CLI is rejected. Stored settings that name another model fall back to `claude-haiku-4-5`.
- **Served-model check:** after every call, the model that actually answered (`model` on Claude API responses, `model_version` on Gemini responses, `model_usage` on Claude Code results) is checked, and an answer from any other model is discarded with an error.
- **No hidden models:** there is no server-side fallback to other models. Claude Code's internal Haiku/Sonnet/Opus and sub-agent model slots are pinned to the selected model, so its background calls also use `claude-haiku-4-5`. A test run showed only `claude-haiku-4-5` in Claude Code's usage report.

## Design decisions

- **Local first.** OCR, validation, extraction, relevance and all arithmetic run locally. The LLM is used where it adds the most value: phrasing grounded answers and, in hybrid mode, recovering fields the rules miss.
- **RapidOCR on ONNX Runtime instead of the PaddlePaddle runtime.** It runs the same PP-OCRv6 models at about 8 s per page instead of about 52 s on the development CPU, and about 97% of OCR time is model inference.
- **Nulls over guesses.** A wrong value scores worse than a correct null, so low-confidence tokens are ignored and LLM answers must be grounded in the text.
- **One service layer.** The API, the UI and the CSV generator share `BillService`, so the app and the CSVs come from the same logic.
- **Runtime LLM settings.** Provider, model and extraction mode are stored in SQLite and seeded from `.env`, restricted to the allowed models. Keys stay in `.env`, and the UI only shows whether each provider is configured.

## Known limitations

- Parsers were tuned on 18 bills: KE, LESCO, IESCO and HAZECO, as clean renders, screenshots and phone photos. Other DISCOs on the PITC template are expected to work but are untested, and unfamiliar layouts come back partly `null`.
- OCR can misread digits on creased, handwritten or blurred photos. A single misread total is repaired only when the printed totals allow exactly one fix. For example, one test photo's taxes, partly covered by handwriting, read as 3516 and were corrected to the printed 8516. Other misreads are flagged by the consistency checks. Hybrid mode never accepts a value that is not in the recognised text.
- On poor photos, the bill history can miss rows whose month label is unreadable, and a tariff printed into its label can come back `null`.
- Urdu text is ignored; every required field has an English label.
- Net metering is inferred from printed evidence (net-metering labels, import/export registers, negative units).
- Questions need a configured LLM provider. Without one, upload and extraction still work and questions return a clear "not configured" message.
- Single-instance storage (SQLite plus local files) with no authentication; intended for local or single-user use.
