import importlib
import time

from fastapi.testclient import TestClient

from billreader.config import get_settings


def test_generate_endpoint_runs_and_serves_csvs(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("OUTPUT_DIR", str(tmp_path / "output"))
    get_settings.cache_clear()
    api = importlib.reload(importlib.import_module("billreader.api"))
    client = TestClient(api.app)

    body = {
        "level1_template": "bill_id,json\nKESC_0001,\n",
        "level2_template": "bill_id,question_id,question,answer\nKESC_0001,Q1,How much of my bill is taxes?,\n",
        "bills": {},
    }
    started = client.post("/api/generate", json=body)
    assert started.status_code == 202 and started.json()["state"] == "running"

    for _ in range(50):
        status = client.get("/api/generate").json()
        if status["state"] != "running":
            break
        time.sleep(0.05)
    assert status["state"] == "done" and status["failed"] == 1

    level2 = client.get("/api/generate/level2.csv")
    assert level2.status_code == 200 and "could not be processed" in level2.text
    assert (tmp_path / "output" / "level1.csv").exists()
    assert client.post("/api/generate", json={**body, "level2_template": "bill_id,answer\n"}).status_code == 422
    get_settings.cache_clear()


def test_model_list_falls_back_to_suggestions_without_keys(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "data"))
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setenv("GEMINI_API_KEY", "")
    get_settings.cache_clear()
    api = importlib.reload(importlib.import_module("billreader.api"))
    client = TestClient(api.app)
    gemini = client.get("/api/settings/llm/models", params={"provider": "gemini"}).json()
    assert gemini["live"] is False and all(m.startswith("gemini") for m in gemini["models"])
    assert client.get("/api/settings/llm/models", params={"provider": "claude_code"}).json()["models"] == ["sonnet", "opus", "haiku"]
    assert client.get("/api/settings/llm/models", params={"provider": "nope"}).status_code == 422
    get_settings.cache_clear()
