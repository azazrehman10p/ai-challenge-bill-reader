import asyncio
import hashlib
from pathlib import Path
from typing import Any

from . import settings as runtime_settings
from .answering import AnswerResult, answer_question
from .config import Settings
from .errors import NotFoundError
from .extraction import extract
from .imaging import decode, prepare, validate_upload
from .llm.base import LLMClient, get_client
from .models import Extraction, OcrResult
from .ocr import OcrEngine
from .parsers import enrich_ocr
from .storage import Store
from .validation import ensure_bill


class BillService:
    def __init__(self, env: Settings):
        self.env = env
        self.store = Store(env.db_path, env.upload_dir)
        self.ocr = OcrEngine(env.ocr_model)

    def runtime(self) -> runtime_settings.RuntimeSettings:
        return runtime_settings.load(self.store, self.env)

    def client_factory(self, provider: str | None = None, model: str | None = None):
        rt = self.runtime()

        def make() -> LLMClient:
            return get_client(provider or rt.provider, model or rt.model, rt.effort, self.env)

        return make

    def read_image(self, data: bytes) -> OcrResult:
        img = prepare(decode(data))
        ocr = self.ocr.run(img)
        ensure_bill(ocr.tokens)
        return enrich_ocr(ocr, img, self.ocr)

    async def ingest(self, data: bytes, filename: str, mode: str | None = None) -> dict[str, Any]:
        mime = validate_upload(data, filename, self.env.max_upload_mb * 1024 * 1024)
        mode = mode or self.runtime().extraction_mode
        sha = hashlib.sha256(data).hexdigest()
        bill = self.store.find_by_hash(sha)
        if bill and (cached := self.store.get_extraction(bill["id"], mode)):
            return self._payload(bill, *cached)
        ocr = self.store.get_ocr(bill["id"]) if bill else None
        if ocr is None:
            ocr = await asyncio.to_thread(self.read_image, data)
        if bill is None:
            bill = self.store.add_bill(sha, filename, mime, data)
        self.store.save_ocr(bill["id"], ocr)
        ex, validation = await extract(ocr, mode, self.client_factory())
        self.store.save_extraction(bill["id"], ex, validation)
        self.store.set_provider(bill["id"], ex.level1.provider)
        return self._payload(bill, ex, validation)

    def get(self, bill_id: str) -> dict[str, Any]:
        bill = self._bill(bill_id)
        found = self.store.get_extraction(bill_id)
        if not found:
            raise NotFoundError("This bill has no extracted data.")
        return self._payload(bill, *found)

    def image(self, bill_id: str) -> tuple[Path, str]:
        bill = self._bill(bill_id)
        return Path(bill["path"]), bill["mime"]

    async def ask(self, bill_id: str, question: str) -> AnswerResult:
        self._bill(bill_id)
        ex, _ = self.store.get_extraction(bill_id) or (None, None)
        if ex is None:
            raise NotFoundError("This bill has no extracted data.")
        result = await answer_question(ex, question, self.client_factory())
        self.store.log_qa(bill_id, question, result)
        return result

    def history(self) -> list[dict[str, Any]]:
        return self.store.list_bills()

    def questions(self, bill_id: str) -> list[dict[str, Any]]:
        self._bill(bill_id)
        return [
            {**row, "related": bool(row["related"]), "verified": row["verified"] != 0, "unverified": [], "calculations": []}
            for row in self.store.qa_history(bill_id)
        ]

    def delete(self, bill_id: str) -> None:
        self._bill(bill_id)
        self.store.delete_bill(bill_id)

    def _bill(self, bill_id: str) -> dict[str, Any]:
        bill = self.store.get_bill(bill_id)
        if not bill:
            raise NotFoundError("Bill not found.")
        return bill

    @staticmethod
    def _payload(bill: dict[str, Any], ex: Extraction, validation: dict[str, Any]) -> dict[str, Any]:
        return {
            "bill_id": bill["id"],
            "filename": bill["filename"],
            "mode": ex.mode,
            "level1": ex.level1.to_output(),
            "extended": ex.extended.model_dump(),
            "raw": ex.raw,
            "checks": [c.model_dump() for c in ex.checks],
            "llm_fields": ex.llm_fields,
            "validation": validation,
        }
