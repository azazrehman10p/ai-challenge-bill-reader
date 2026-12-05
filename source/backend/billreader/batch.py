import asyncio
import csv
import io
import json
import logging
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .errors import AppError, ConflictError, InvalidRequestError, NotFoundError
from .models import LEVEL1_KEYS
from .service import BillService

EMPTY_LEVEL1 = {k: ([] if k in ("charges", "taxes") else None) for k in LEVEL1_KEYS}
UNREADABLE_ANSWER = "The bill image could not be processed, so this question could not be answered."
LEVEL1_COLUMNS = {"bill_id", "json"}
LEVEL2_COLUMNS = {"bill_id", "question_id", "question", "answer"}

Progress = Callable[[int, int], None]
log = logging.getLogger(__name__)


def read_csv(text: str, required: set[str]) -> tuple[list[str], list[dict[str, str]]]:
    reader = csv.DictReader(io.StringIO(text.lstrip("﻿")))
    fields = list(reader.fieldnames or [])
    if missing := required - set(fields):
        raise InvalidRequestError(f"The template is missing the column(s): {', '.join(sorted(missing))}.")
    return fields, list(reader)


def to_csv(fields: list[str], rows: list[dict[str, str]]) -> str:
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=fields)
    writer.writeheader()
    writer.writerows(rows)
    return buffer.getvalue()


def verify(template: str, output: str, value_column: str) -> None:
    t_fields, t_rows = read_csv(template, set())
    o_fields, o_rows = read_csv(output, set())
    keys = [f for f in t_fields if f != value_column]
    problems = []
    if o_fields != t_fields:
        problems.append("column names differ from the template")
    if len(o_rows) != len(t_rows):
        problems.append(f"{len(o_rows)} rows instead of {len(t_rows)}")
    elif any(o[k] != t[k] for o, t in zip(o_rows, t_rows) for k in keys):
        problems.append(f"{', '.join(keys)} changed or reordered")
    if any(not o[value_column].strip() or "\n" in o[value_column] for o in o_rows):
        problems.append(f"empty or multi-line {value_column} cells")
    if value_column == "json" and any(list(json.loads(o["json"])) != list(LEVEL1_KEYS) for o in o_rows):
        problems.append("a json cell does not have the 18 Level 1 keys in order")
    if problems:
        raise ValueError(f"Output check failed for {value_column}: " + "; ".join(problems))


def render(level1_template: str, level2_template: str, l1: tuple, l2: tuple) -> dict[str, str]:
    files = {"level1.csv": to_csv(*l1), "level2.csv": to_csv(*l2)}
    verify(level1_template, files["level1.csv"], "json")
    verify(level2_template, files["level2.csv"], "answer")
    return files


async def fill_templates(
    service: BillService,
    level1_rows: list[dict[str, str]],
    level2_rows: list[dict[str, str]],
    records: dict[str, dict[str, Any] | None],
    concurrency: int = 4,
    on_answer: Progress | None = None,
) -> dict[str, int]:
    for row in level1_rows:
        record = records.get(row["bill_id"])
        row["json"] = json.dumps(record["level1"] if record else EMPTY_LEVEL1, ensure_ascii=False, separators=(",", ":"))

    stats = {"done": 0, "failed": 0, "unverified": 0}
    semaphore = asyncio.Semaphore(concurrency)

    async def answer(row: dict[str, str]) -> None:
        record = records.get(row["bill_id"])
        if record is None:
            row["answer"] = UNREADABLE_ANSWER
            stats["failed"] += 1
        else:
            async with semaphore:
                try:
                    result = await service.ask(record["bill_id"], row["question"])
                    row["answer"] = " ".join(result.answer.split()) or "The model returned an empty answer."
                    stats["unverified"] += int(not result.verified)
                except AppError as e:
                    row["answer"] = f"The answer could not be generated ({e.message})."
                    stats["failed"] += 1
        stats["done"] += 1
        if on_answer:
            on_answer(stats["done"], len(level2_rows))

    await asyncio.gather(*(answer(row) for row in level2_rows))
    return stats


class GenerationJob:
    def __init__(self) -> None:
        self._task: asyncio.Task | None = None
        self._state: dict[str, Any] = {"state": "idle"}
        self.files: dict[str, str] = {}

    def status(self) -> dict[str, Any]:
        return dict(self._state)

    def start(
        self, service: BillService, level1_template: str, level2_template: str, bills: dict[str, str], output_dir: Path
    ) -> dict[str, Any]:
        if self._task and not self._task.done():
            raise ConflictError("A generation run is already in progress.")
        l1_fields, l1_rows = read_csv(level1_template, LEVEL1_COLUMNS)
        l2_fields, l2_rows = read_csv(level2_template, LEVEL2_COLUMNS)
        records = {row["bill_id"]: self._record(service, bills.get(row["bill_id"])) for row in l1_rows}
        templates = (level1_template, level2_template)
        self._task = asyncio.create_task(self._run(service, templates, (l1_fields, l1_rows), (l2_fields, l2_rows), records, output_dir))
        self.files = {}
        self._state = {
            "state": "running", "total": len(l2_rows), "done": 0, "failed": 0, "unverified": 0, "error": None,
            "bills": len(l1_rows), "bills_read": sum(r is not None for r in records.values()),
            "started_at": datetime.now(UTC).isoformat(timespec="seconds"), "finished_at": None,
        }
        return self.status()

    @staticmethod
    def _record(service: BillService, bill_id: str | None) -> dict[str, Any] | None:
        try:
            return service.get(bill_id) if bill_id else None
        except NotFoundError:
            return None

    async def _run(self, service, templates, l1, l2, records, output_dir: Path) -> None:
        def progress(done: int, _: int) -> None:
            self._state["done"] = done

        try:
            stats = await fill_templates(service, l1[1], l2[1], records, on_answer=progress)
            self.files = render(*templates, l1, l2)
            output_dir.mkdir(parents=True, exist_ok=True)
            for name, text in self.files.items():
                (output_dir / name).write_text(text, encoding="utf-8", newline="")
            self._state.update(stats, state="done", saved_to=str(output_dir.resolve()))
        except Exception as e:
            log.exception("Generation run failed")
            self._state.update(state="failed", error=str(e) or type(e).__name__)
        self._state["finished_at"] = datetime.now(UTC).isoformat(timespec="seconds")
