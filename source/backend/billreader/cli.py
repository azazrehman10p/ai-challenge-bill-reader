import argparse
import asyncio
import csv
import json
import logging
import sys
from pathlib import Path

from .config import get_settings
from .errors import AppError
from .models import LEVEL1_KEYS
from .service import BillService

log = logging.getLogger("billreader.cli")
IMAGE_EXTS = (".png", ".jpg", ".jpeg")


def _find_image(bills: Path, bill_id: str) -> Path | None:
    return next((bills / f"{bill_id}{ext}" for ext in IMAGE_EXTS if (bills / f"{bill_id}{ext}").exists()), None)


def _read_csv(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    with path.open(newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        return list(reader.fieldnames or []), list(reader)


def _write_csv(path: Path, fields: list[str], rows: list[dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields, quoting=csv.QUOTE_MINIMAL)
        writer.writeheader()
        writer.writerows(rows)


async def _ingest(service: BillService, image: Path, mode: str) -> dict | None:
    try:
        return await service.ingest(image.read_bytes(), image.name, mode)
    except AppError as e:
        log.error("%s: %s", image.name, e.message)
        return None


async def generate(args: argparse.Namespace) -> int:
    service = BillService(get_settings())
    if args.provider or args.model:
        rt = service.runtime()
        service.runtime = lambda: rt.model_copy(update={k: v for k, v in (("provider", args.provider), ("model", args.model)) if v})
    mode = args.mode or service.runtime().extraction_mode
    bills, templates, out = Path(args.bills), Path(args.templates), Path(args.out)
    l1_fields, l1_rows = _read_csv(templates / "level1.csv")
    l2_fields, l2_rows = _read_csv(templates / "level2.csv")

    records: dict[str, dict | None] = {}
    for row in l1_rows:
        bill_id = row["bill_id"]
        image = _find_image(bills, bill_id)
        records[bill_id] = await _ingest(service, image, mode) if image else None
        level1 = records[bill_id]["level1"] if records[bill_id] else {k: ([] if k in ("charges", "taxes") else None) for k in LEVEL1_KEYS}
        row["json"] = json.dumps(level1, ensure_ascii=False, separators=(",", ":"))
        print(f"level1 {bill_id}: {'ok' if records[bill_id] else 'FAILED'}", flush=True)
    _write_csv(out / "level1.csv", l1_fields, l1_rows)

    sem = asyncio.Semaphore(args.concurrency)
    failures = unverified = 0

    async def answer(row: dict[str, str]) -> None:
        nonlocal failures, unverified
        rec = records.get(row["bill_id"])
        if rec is None:
            row["answer"] = "The bill image could not be processed, so this question could not be answered."
            failures += 1
            return
        async with sem:
            try:
                result = await service.ask(rec["bill_id"], row["question"])
                row["answer"] = result.answer.replace("\r", " ").strip()
                unverified += int(not result.verified)
            except AppError as e:
                row["answer"] = f"The answer could not be generated ({e.message})."
                failures += 1
        print(f"level2 {row['bill_id']} {row['question_id']}: done", flush=True)

    await asyncio.gather(*(answer(r) for r in l2_rows))
    _write_csv(out / "level2.csv", l2_fields, l2_rows)
    assert len(l1_rows) == 10 or not args.strict, "level1.csv must have 10 rows"
    assert all(r["json"] for r in l1_rows) and all(r["answer"] for r in l2_rows), "empty cells"
    print(f"Wrote {out / 'level1.csv'} ({len(l1_rows)} rows) and {out / 'level2.csv'} ({len(l2_rows)} rows); "
          f"{failures} failed answers, {unverified} answers with unverified numbers.")
    return 0


async def extract_cmd(args: argparse.Namespace) -> int:
    service = BillService(get_settings())
    path = Path(args.image)
    try:
        result = await service.ingest(path.read_bytes(), path.name, args.mode)
    except AppError as e:
        print(f"error ({e.code}): {e.message}", file=sys.stderr)
        return 1
    print(json.dumps(result if args.full else result["level1"], indent=2, ensure_ascii=False))
    return 0


async def ask_cmd(args: argparse.Namespace) -> int:
    service = BillService(get_settings())
    path = Path(args.image)
    try:
        rec = await service.ingest(path.read_bytes(), path.name, args.mode)
        result = await service.ask(rec["bill_id"], args.question)
    except AppError as e:
        print(f"error ({e.code}): {e.message}", file=sys.stderr)
        return 1
    print(result.answer)
    if result.calculations:
        print("\ncalculations:", json.dumps(result.calculations))
    if not result.verified:
        print("unverified numbers:", result.unverified)
    return 0


def _same(a, b) -> bool:
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(a - b) < 0.011
    if isinstance(a, list) and isinstance(b, list):
        key = lambda xs: sorted((x["type"], round(x["amount"], 2)) for x in xs)
        return key(a) == key(b)
    return a == b


async def eval_cmd(args: argparse.Namespace) -> int:
    service = BillService(get_settings())
    truth_dir, bills = Path(args.truth), Path(args.bills)
    totals: dict[str, list[int]] = {k: [0, 0] for k in LEVEL1_KEYS}
    for truth_file in sorted(truth_dir.glob("*.json")):
        bill_id = truth_file.stem
        truth = json.loads(truth_file.read_text(encoding="utf-8"))
        image = _find_image(bills, bill_id)
        rec = await _ingest(service, image, args.mode) if image else None
        got = rec["level1"] if rec else {}
        wrong = []
        for k in LEVEL1_KEYS:
            ok = _same(got.get(k), truth.get(k))
            totals[k][0] += ok
            totals[k][1] += 1
            if not ok:
                wrong.append(f"{k}: got {got.get(k)!r} want {truth.get(k)!r}")
        print(f"{bill_id}: {len(LEVEL1_KEYS) - len(wrong)}/{len(LEVEL1_KEYS)}")
        for w in wrong:
            print("   ", w)
    correct = sum(v[0] for v in totals.values())
    count = sum(v[1] for v in totals.values())
    print(f"\nmode={args.mode}: {correct}/{count} fields correct ({100 * correct / max(1, count):.1f}%)")
    for k, (c, n) in totals.items():
        if c < n:
            print(f"  {k}: {c}/{n}")
    return 0


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
    parser = argparse.ArgumentParser(prog="billreader")
    sub = parser.add_subparsers(dest="cmd", required=True)

    g = sub.add_parser("generate", help="Generate level1.csv and level2.csv for a folder of bills")
    g.add_argument("--bills", required=True)
    g.add_argument("--templates", required=True)
    g.add_argument("--out", required=True)
    g.add_argument("--mode", choices=["local", "hybrid"])
    g.add_argument("--provider", choices=["anthropic", "gemini", "claude_code"])
    g.add_argument("--model")
    g.add_argument("--concurrency", type=int, default=4)
    g.add_argument("--strict", action="store_true")

    e = sub.add_parser("extract", help="Extract Level 1 fields from one bill image")
    e.add_argument("image")
    e.add_argument("--mode", choices=["local", "hybrid"])
    e.add_argument("--full", action="store_true")

    a = sub.add_parser("ask", help="Ask a question about one bill image")
    a.add_argument("image")
    a.add_argument("question")
    a.add_argument("--mode", choices=["local", "hybrid"])

    v = sub.add_parser("eval", help="Compare extraction with hand-labelled ground truth")
    v.add_argument("--bills", required=True)
    v.add_argument("--truth", default="fixtures/ground_truth")
    v.add_argument("--mode", choices=["local", "hybrid"], default="local")

    args = parser.parse_args()
    handler = {"generate": generate, "extract": extract_cmd, "ask": ask_cmd, "eval": eval_cmd}[args.cmd]
    sys.exit(asyncio.run(handler(args)))


if __name__ == "__main__":
    main()
