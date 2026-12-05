# ai-challenge-bill-reader

Pakistan electricity bill reader for 10P App Challenge 001: upload a KE, LESCO, IESCO or other DISCO bill, see the extracted fields and ask questions about it.

| Path | Contents |
|---|---|
| [`source/README.md`](source/README.md) | Setup, run commands, CSV generation, AI usage, design decisions and limitations |
| [`source/backend`](source/backend) | FastAPI service, local OCR and extraction pipeline, LLM providers, CLI |
| [`source/frontend`](source/frontend) | Next.js app |
| [`output/`](output) | Generated `level1.csv` and `level2.csv` for the test bills |
| [`prompts/`](prompts) | AI API prompts, coding-agent prompts and the development trajectory |

# Deploy on a VM

Target: Ubuntu 24.04, at least 2 vCPU / 4 GB RAM, inbound port 3000 open.

## 1. Code and configuration

```bash
git clone <repo-url> bill-reader && cd bill-reader
cp source/.env.example source/.env
chmod 600 source/.env
nano source/.env        # set MODEL_PROVIDER, MODEL_NAME and its API key
```

## 2a. With Docker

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

## 2b. Without Docker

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

## 3. Open

```bash
sudo ufw allow 3000/tcp
```

Browse to `http://<vm-ip>:3000`.

Data is kept in the `bill-data` Docker volume, or in `source/backend/data` without Docker. Inside Docker, use the `anthropic` or `gemini` provider; `claude_code` needs a signed-in Claude Code CLI on the host.

