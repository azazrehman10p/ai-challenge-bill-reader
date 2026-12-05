import json
import sqlite3
import threading
import uuid
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .models import Extraction, OcrResult

_SCHEMA = """
CREATE TABLE IF NOT EXISTS bills (
    id TEXT PRIMARY KEY,
    sha256 TEXT UNIQUE NOT NULL,
    filename TEXT NOT NULL,
    mime TEXT NOT NULL,
    path TEXT NOT NULL,
    provider TEXT,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS ocr_results (
    bill_id TEXT PRIMARY KEY REFERENCES bills(id),
    engine TEXT NOT NULL,
    data TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS extractions (
    bill_id TEXT NOT NULL REFERENCES bills(id),
    mode TEXT NOT NULL,
    data TEXT NOT NULL,
    validation TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (bill_id, mode)
);
CREATE TABLE IF NOT EXISTS qa_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    bill_id TEXT NOT NULL,
    question TEXT NOT NULL,
    related INTEGER NOT NULL,
    answer TEXT NOT NULL,
    verified INTEGER,
    provider TEXT,
    model TEXT,
    input_tokens INTEGER,
    output_tokens INTEGER,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS llm_calls (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    purpose TEXT NOT NULL,
    bill_id TEXT,
    provider TEXT NOT NULL,
    model TEXT NOT NULL,
    ok INTEGER NOT NULL,
    input_tokens INTEGER NOT NULL DEFAULT 0,
    output_tokens INTEGER NOT NULL DEFAULT 0,
    cache_read_tokens INTEGER NOT NULL DEFAULT 0,
    cache_write_tokens INTEGER NOT NULL DEFAULT 0,
    cost_usd REAL NOT NULL DEFAULT 0,
    duration_ms INTEGER NOT NULL,
    error TEXT
);
CREATE TABLE IF NOT EXISTS app_settings (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    data TEXT NOT NULL
);
"""


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


class Store:
    def __init__(self, db_path: Path, upload_dir: Path):
        db_path.parent.mkdir(parents=True, exist_ok=True)
        upload_dir.mkdir(parents=True, exist_ok=True)
        self.upload_dir = upload_dir
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._lock = threading.Lock()
        with self._tx() as c:
            c.executescript(_SCHEMA)

    @contextmanager
    def _tx(self):
        with self._lock, self._conn:
            yield self._conn

    def find_by_hash(self, sha256: str) -> dict[str, Any] | None:
        with self._tx() as c:
            row = c.execute("SELECT * FROM bills WHERE sha256 = ?", (sha256,)).fetchone()
        return dict(row) if row else None

    def get_bill(self, bill_id: str) -> dict[str, Any] | None:
        with self._tx() as c:
            row = c.execute("SELECT * FROM bills WHERE id = ?", (bill_id,)).fetchone()
        return dict(row) if row else None

    def add_bill(self, sha256: str, filename: str, mime: str, data: bytes) -> dict[str, Any]:
        ext = ".png" if mime == "image/png" else ".jpg"
        path = self.upload_dir / f"{sha256}{ext}"
        if not path.exists():
            path.write_bytes(data)
        row = {"id": uuid.uuid4().hex, "sha256": sha256, "filename": filename, "mime": mime, "path": str(path),
               "provider": None, "created_at": _now()}
        with self._tx() as c:
            c.execute(
                "INSERT INTO bills VALUES (:id, :sha256, :filename, :mime, :path, :provider, :created_at)", row
            )
        return row

    def set_provider(self, bill_id: str, provider: str | None) -> None:
        with self._tx() as c:
            c.execute("UPDATE bills SET provider = ? WHERE id = ?", (provider, bill_id))

    def save_ocr(self, bill_id: str, ocr: OcrResult) -> None:
        with self._tx() as c:
            c.execute(
                "INSERT OR REPLACE INTO ocr_results VALUES (?, ?, ?)", (bill_id, ocr.engine, ocr.model_dump_json())
            )

    def get_ocr(self, bill_id: str) -> OcrResult | None:
        with self._tx() as c:
            row = c.execute("SELECT data FROM ocr_results WHERE bill_id = ?", (bill_id,)).fetchone()
        return OcrResult.model_validate_json(row["data"]) if row else None

    def save_extraction(self, bill_id: str, ex: Extraction, validation: dict[str, Any]) -> None:
        with self._tx() as c:
            c.execute(
                "INSERT OR REPLACE INTO extractions VALUES (?, ?, ?, ?, ?)",
                (bill_id, ex.mode, ex.model_dump_json(), json.dumps(validation), _now()),
            )

    def get_extraction(self, bill_id: str, mode: str | None = None) -> tuple[Extraction, dict[str, Any]] | None:
        sql = "SELECT data, validation FROM extractions WHERE bill_id = ?"
        args: tuple = (bill_id,)
        if mode:
            sql += " AND mode = ?"
            args += (mode,)
        with self._tx() as c:
            row = c.execute(sql + " ORDER BY created_at DESC LIMIT 1", args).fetchone()
        if not row:
            return None
        return Extraction.model_validate_json(row["data"]), json.loads(row["validation"])

    def log_qa(self, bill_id: str, question: str, result: Any) -> None:
        with self._tx() as c:
            c.execute(
                "INSERT INTO qa_log (bill_id, question, related, answer, verified, provider, model, input_tokens,"
                " output_tokens, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    bill_id, question, int(result.related), result.answer,
                    None if not result.related else int(result.verified), result.provider, result.model,
                    result.usage.get("input_tokens"), result.usage.get("output_tokens"), _now(),
                ),
            )

    def list_bills(self, limit: int = 500) -> list[dict[str, Any]]:
        sql = """
            SELECT b.id AS bill_id, b.filename, b.provider, b.created_at, e.mode,
                   json_extract(e.data, '$.level1.bill_month') AS bill_month,
                   json_extract(e.data, '$.level1.units_consumed') AS units_consumed,
                   json_extract(e.data, '$.level1.payable_within_due_date') AS payable_within_due_date,
                   json_extract(e.data, '$.level1.due_date') AS due_date,
                   (SELECT COUNT(*) FROM qa_log q WHERE q.bill_id = b.id) AS questions
            FROM bills b
            JOIN extractions e ON e.rowid = (
                SELECT rowid FROM extractions WHERE bill_id = b.id ORDER BY created_at DESC LIMIT 1
            )
            ORDER BY b.created_at DESC
            LIMIT ?
        """
        with self._tx() as c:
            return [dict(row) for row in c.execute(sql, (limit,))]

    def qa_history(self, bill_id: str) -> list[dict[str, Any]]:
        sql = "SELECT question, related, answer, verified, provider, model, created_at FROM qa_log WHERE bill_id = ? ORDER BY id"
        with self._tx() as c:
            return [dict(row) for row in c.execute(sql, (bill_id,))]

    def delete_bill(self, bill_id: str) -> None:
        with self._tx() as c:
            row = c.execute("SELECT path FROM bills WHERE id = ?", (bill_id,)).fetchone()
            for table, key in (("qa_log", "bill_id"), ("extractions", "bill_id"), ("ocr_results", "bill_id"), ("bills", "id")):
                c.execute(f"DELETE FROM {table} WHERE {key} = ?", (bill_id,))
        if row:
            Path(row["path"]).unlink(missing_ok=True)

    def log_llm_call(self, purpose: str, bill_id: str | None, provider: str, model: str, usage: dict[str, float],
                     duration_ms: int, error: str | None = None) -> None:
        with self._tx() as c:
            c.execute(
                "INSERT INTO llm_calls (created_at, purpose, bill_id, provider, model, ok, input_tokens, output_tokens,"
                " cache_read_tokens, cache_write_tokens, cost_usd, duration_ms, error)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    _now(), purpose, bill_id, provider, model, int(error is None),
                    int(usage.get("input_tokens", 0)), int(usage.get("output_tokens", 0)),
                    int(usage.get("cache_read_tokens", 0)), int(usage.get("cache_write_tokens", 0)),
                    float(usage.get("cost_usd", 0)), duration_ms, error,
                ),
            )

    def llm_usage(self, limit: int = 100) -> dict[str, Any]:
        sums = (
            "COUNT(*) AS calls, COALESCE(SUM(ok = 0), 0) AS failed, COALESCE(SUM(input_tokens), 0) AS input_tokens,"
            " COALESCE(SUM(output_tokens), 0) AS output_tokens, COALESCE(SUM(cache_read_tokens), 0) AS cache_read_tokens,"
            " COALESCE(SUM(cache_write_tokens), 0) AS cache_write_tokens, COALESCE(SUM(cost_usd), 0) AS cost_usd,"
            " COALESCE(SUM(duration_ms), 0) AS duration_ms"
        )
        with self._tx() as c:
            totals = dict(c.execute(f"SELECT {sums} FROM llm_calls").fetchone())
            by_model = [dict(r) for r in c.execute(
                f"SELECT provider, model, {sums} FROM llm_calls GROUP BY provider, model ORDER BY calls DESC"
            )]
            calls = [dict(r) for r in c.execute("SELECT * FROM llm_calls ORDER BY id DESC LIMIT ?", (limit,))]
        return {"totals": totals, "by_model": by_model, "calls": calls}

    def get_settings(self) -> dict[str, Any] | None:
        with self._tx() as c:
            row = c.execute("SELECT data FROM app_settings WHERE id = 1").fetchone()
        return json.loads(row["data"]) if row else None

    def put_settings(self, data: dict[str, Any]) -> None:
        with self._tx() as c:
            c.execute("INSERT OR REPLACE INTO app_settings VALUES (1, ?)", (json.dumps(data),))
