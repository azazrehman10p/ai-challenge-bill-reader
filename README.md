# ai-challenge-bill-reader

Pakistan electricity bill reader for 10P App Challenge 001: upload a KE, LESCO, IESCO or other DISCO bill, see the extracted fields and ask questions about it.

| Path | Contents |
|---|---|
| [`source/README.md`](source/README.md) | Setup, run commands, CSV generation, AI usage, design decisions and limitations |
| [`source/backend`](source/backend) | FastAPI service, local OCR and extraction pipeline, LLM providers, CLI |
| [`source/frontend`](source/frontend) | Next.js app |
| [`output/`](output) | Generated `level1.csv` and `level2.csv` for the test bills |
| [`prompts/`](prompts) | AI API prompts, coding-agent prompts and the development trajectory |

## Run locally

Prerequisites: Python 3.12 (recommended) or 3.13; 3.14 installs but is untested; Node.js 22+ and Git. The first API start downloads the OCR models (about 140 MB). Add an API key to `source/.env` for the Claude API or Gemini, or use the Claude Code provider with a signed-in `claude` CLI.

### macOS / Linux

```bash
brew install python@3.12 node git              # macOS; on Linux use your package manager
git clone <repo-url> bill-reader && cd bill-reader
cp source/.env.example source/.env             # then add your API key(s)

# Terminal 1: API on http://localhost:8000
cd source/backend
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m uvicorn billreader.api:app --port 8000

# Terminal 2 (from the repo root): UI on http://localhost:3000
cd source/frontend
npm ci
npm run dev
```

### Windows

Install the prerequisites once, then open a **new** terminal so `PATH` picks them up:

```powershell
winget install Python.Python.3.12
winget install OpenJS.NodeJS.LTS
winget install Git.Git
git clone <repo-url> bill-reader
```

**One click:** double-click `source\run-local.cmd`, or run it from a terminal. It creates `source\.env`, sets up the Python environment, installs the packages and opens the API and UI in two windows. Re-run it to start the app again; setup is skipped when already done.

**Manual (PowerShell):**

```powershell
cd bill-reader
Copy-Item source\.env.example source\.env      # then add your API key(s)

# Terminal 1: API on http://localhost:8000
cd source\backend
py -3.12 -m venv .venv                         # or py -3.13 / py -3.14
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python -m uvicorn billreader.api:app --port 8000

# Terminal 2 (from the repo root): UI on http://localhost:3000
cd source\frontend
npm.cmd ci
npm.cmd run dev
```

`npm.cmd` works even when PowerShell's execution policy blocks scripts such as `npm.ps1`.

### Docker Desktop (Windows or macOS, no Python or Node needed)

```bash
cd source
docker compose up -d --build
```

Then open http://localhost:3000. The Claude Code provider is not available inside Docker; use the Claude API or Gemini with a key in `source/.env`.

Open http://localhost:3000, upload a bill and ask questions. **Settings** chooses the LLM provider and model, and shows the LLM usage log.

### Generate the CSVs and run the tests

In the app, press **Generate CSVs**, choose the folder with the bill images and the `level1.csv`/`level2.csv` templates (for example `challenge_detail/test`), then press **Generate**. The files are saved to `output/` and offered for download. Or use the command line in `source/backend` (on Windows, replace `.venv/bin/python` with `.venv\Scripts\python`):

```bash
.venv/bin/python -m billreader.cli generate --bills ../../challenge_detail/test/bills --templates ../../challenge_detail/test/csv --out ../../output
.venv/bin/python -m pytest
```

More detail (environment variables, CLI options, design and limitations) is in [`source/README.md`](source/README.md).

## Deploy on a VM

Target: Ubuntu 24.04, at least 2 vCPU / 4 GB RAM, inbound port 3000 open.

### 1. Code and configuration

```bash
git clone <repo-url> bill-reader && cd bill-reader
cp source/.env.example source/.env
chmod 600 source/.env
nano source/.env        # set MODEL_PROVIDER, MODEL_NAME and its API key
```

### 2a. With Docker

```bash
sudo apt-get update && sudo apt-get install -y docker.io docker-compose-v2
cd source
sudo docker compose up -d --build
```

| Task | Command (from `source/`) |
|---|---|
| Update | `git pull && sudo docker compose up -d --build` |
| Logs | `sudo docker compose logs -f` |
| Stop | `sudo docker compose down` |

### 2b. Without Docker

```bash
sudo apt-get update && sudo apt-get install -y python3 python3-venv libgomp1
sudo snap install node --classic --channel=24
./source/deploy/deploy.sh
```

| Task | Command (from the repo root) |
|---|---|
| Update | `git pull && ./source/deploy/deploy.sh` |
| Logs | `journalctl -u billreader-api -u billreader-web -f` |
| Stop | `sudo systemctl stop billreader-web billreader-api` |

### 3. Open

```bash
sudo ufw allow 3000/tcp
```

Browse to `http://<vm-ip>:3000`.

Data is kept in the `bill-data` Docker volume, or in `source/backend/data` without Docker. Inside Docker, use the `anthropic` or `gemini` provider; `claude_code` needs a signed-in Claude Code CLI on the host.
