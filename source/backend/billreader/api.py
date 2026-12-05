import asyncio
import logging
from contextlib import asynccontextmanager
from dataclasses import asdict

from fastapi import FastAPI, File, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from pydantic import BaseModel, Field

from . import settings as runtime_settings
from .config import ExtractionMode, get_settings
from .errors import AppError
from .service import BillService

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("billreader")
env = get_settings()
service = BillService(env)


@asynccontextmanager
async def lifespan(_: FastAPI):
    await asyncio.to_thread(service.ocr.load)
    yield


app = FastAPI(
    title="Pakistan Electricity Bill Reader - Azaz-2879",
    lifespan=lifespan,
    telemetry={"tracing": False, "metrics": False, "logs": False},
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in env.cors_origins.split(",") if o.strip()],
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["*"],
)


@app.exception_handler(AppError)
async def app_error(_: Request, exc: AppError) -> JSONResponse:
    return JSONResponse(status_code=exc.status, content={"error": {"code": exc.code, "message": exc.message}})


@app.exception_handler(Exception)
async def unexpected_error(_: Request, exc: Exception) -> JSONResponse:
    log.exception("Unhandled error", exc_info=exc)
    return JSONResponse(
        status_code=500, content={"error": {"code": "internal", "message": "Something went wrong while processing the request."}}
    )


class Question(BaseModel):
    question: str = Field(min_length=1, max_length=1000)


@app.get("/api/health")
def health() -> dict:
    rt = service.runtime()
    return {"ocr_ready": service.ocr.ready, "ocr_engine": service.ocr.name, **rt.model_dump()}


@app.post("/api/bills", status_code=201)
async def upload(file: UploadFile = File(...), mode: ExtractionMode | None = Query(None)) -> dict:
    data = await file.read(env.max_upload_mb * 1024 * 1024 + 1)
    return await service.ingest(data, file.filename or "", mode)


@app.get("/api/bills")
def list_bills() -> dict:
    return {"bills": service.history()}


@app.get("/api/bills/{bill_id}")
def get_bill(bill_id: str) -> dict:
    return service.get(bill_id)


@app.delete("/api/bills/{bill_id}", status_code=204)
def delete_bill(bill_id: str) -> Response:
    service.delete(bill_id)
    return Response(status_code=204)


@app.get("/api/bills/{bill_id}/image")
def get_image(bill_id: str) -> FileResponse:
    path, mime = service.image(bill_id)
    return FileResponse(path, media_type=mime, headers={"Cache-Control": "private, max-age=86400"})


@app.get("/api/bills/{bill_id}/questions")
def list_questions(bill_id: str) -> dict:
    return {"questions": service.questions(bill_id)}


@app.post("/api/bills/{bill_id}/questions")
async def ask(bill_id: str, body: Question) -> dict:
    return asdict(await service.ask(bill_id, body.question))


@app.get("/api/usage")
def llm_usage() -> dict:
    return service.usage()


@app.get("/api/settings/llm")
def get_llm_settings() -> dict:
    return runtime_settings.describe(service.store, env)


@app.put("/api/settings/llm")
def put_llm_settings(body: runtime_settings.RuntimeSettings) -> dict:
    _, warning = runtime_settings.save(service.store, env, body)
    return {**runtime_settings.describe(service.store, env), "warning": warning}
