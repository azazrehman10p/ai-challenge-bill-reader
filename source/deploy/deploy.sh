#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
APP_USER="$(id -un)"

cd "$ROOT/source/backend"
python3 -m venv .venv
.venv/bin/pip install --upgrade pip
.venv/bin/pip install -r requirements.txt
.venv/bin/python -c "from billreader.config import get_settings; from billreader.ocr import OcrEngine; OcrEngine(get_settings().ocr_model).load()"

cd "$ROOT/source/frontend"
npm ci
npm run build

for unit in billreader-api billreader-web; do
  sed -e "s#__ROOT__#$ROOT#g" -e "s#__USER__#$APP_USER#g" "$ROOT/source/deploy/$unit.service" \
    | sudo tee "/etc/systemd/system/$unit.service" >/dev/null
done
sudo systemctl daemon-reload
sudo systemctl enable billreader-api billreader-web
sudo systemctl restart billreader-api billreader-web
echo "Bill Reader is running on port 3000"
