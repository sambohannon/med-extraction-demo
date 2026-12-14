import asyncio
import json
import os
import shutil
import tempfile
import time
import uuid
from pathlib import Path

from fastapi import BackgroundTasks, FastAPI, Form, HTTPException, UploadFile
from fastapi.responses import Response
from fastapi.staticfiles import StaticFiles

from . import cost
from .extract import extract_pages
from .llm import MODELS, AnthropicClient, ClaudeCliClient, MockClient
from .schema import Usage
from .logging import event
from .pdf import Page, load

MAX_BYTES = 20 * 1024 * 1024
DIST = Path(__file__).resolve().parents[2] / "web" / "dist"
RUNS = Path(__file__).resolve().parents[2] / "runs"

app = FastAPI(title="meddemo")
# In-memory store; production swap: Service Bus queue + Azure Functions worker + Blob/Cosmos for state.
JOBS: dict[str, dict] = {}
PAGES: dict[str, list[Page]] = {}  # rendered page images for the viewer, in memory only


def backend() -> str | None:
    """API key wins; else a signed-in `claude` CLI; else no live backend (mock only)."""
    if os.environ.get("ANTHROPIC_API_KEY"):
        return "api"
    return "claude-cli" if shutil.which("claude") else None


def recorded(data: bytes, model: str, ocr: str) -> dict | None:
    """The stored real run for this sample PDF and setup, so a visitor with no key sees real model output."""
    case = MockClient(data).dir
    if case is None:
        return None
    run, usage = RUNS / f"{model}-{ocr}-remerged" / f"{case.name}.json", RUNS / f"{model}-{ocr}" / "usage.json"
    if not (run.exists() and usage.exists()):
        return None
    meds = json.loads(run.read_text(encoding="utf-8"))
    u = json.loads(usage.read_text(encoding="utf-8"))[case.name]
    return {"result": meds["medications"], "usage": Usage(**{k: u[k] for k in Usage.model_fields}).model_dump(),
            "usd": u["usd"], "model": meds["model"]}


def _public(job: dict) -> dict:
    return {k: v for k, v in job.items() if k != "upload"}


async def run_job(job_id: str, upload: Path, model: str, ocr: str, mock: bool) -> None:
    job = JOBS[job_id]
    t0 = time.perf_counter()
    try:
        data = upload.read_bytes()
        pages = await asyncio.to_thread(load, data)
        PAGES[job_id] = pages
        job["pages_total"] = len(pages)
        job["status"] = "running"
        if mock and (rec := recorded(data, model, ocr)):
            job.update(rec, replay=True, pages_done=len(pages), status="done")
            event("job_done", job=job_id, pages=len(pages), replay=True)
            return
        client = MockClient(data) if mock else (AnthropicClient(model) if backend() == "api" else ClaudeCliClient(model))

        def tick(_: int) -> None:
            job["pages_done"] += 1

        meds, usage = await extract_pages(pages, client, ocr, on_page=tick)
        model_id = "MOCK" if mock else MODELS.get(model, model)
        job.update(result=[m.model_dump() for m in meds], usage=usage.model_dump(),
                   usd=0.0 if mock else cost.usd(model_id, usage), model=model_id, status="done")
        event("job_done", job=job_id, pages=len(pages), ms=int((time.perf_counter() - t0) * 1000),
              input_tokens=usage.input_tokens, output_tokens=usage.output_tokens, calls=usage.calls)
    except Exception as e:  # noqa: BLE001 - surfaced to the client as a short message, never document text
        job.update(status="error", error=type(e).__name__)
        event("job_failed", job=job_id, error_type=type(e).__name__)
    finally:
        shutil.rmtree(upload.parent, ignore_errors=True)


@app.post("/jobs")
async def create_job(background: BackgroundTasks, file: UploadFile, model: str = Form("sonnet"),
                     ocr: str = Form("vision"), mock: bool = Form(False)) -> dict:
    if ocr not in ("vision", "rapidocr"):
        raise HTTPException(400, "ocr must be vision or rapidocr")
    if not mock and backend() is None:
        raise HTTPException(400, "no model backend: set ANTHROPIC_API_KEY, sign in to the claude CLI, or tick 'mock'")
    data = await file.read()
    if len(data) > MAX_BYTES or not data.startswith(b"%PDF"):
        raise HTTPException(400, "upload must be a PDF under 20 MB")
    job_id = uuid.uuid4().hex[:12]
    tmp = Path(tempfile.mkdtemp(prefix="meddemo-"))
    upload = tmp / "upload.pdf"
    upload.write_bytes(data)
    JOBS[job_id] = {"id": job_id, "status": "queued", "pages_done": 0, "pages_total": 0, "mock": mock,
                    "model": "MOCK" if mock else MODELS.get(model, model), "ocr": ocr,
                    "result": None, "usage": None, "usd": None, "error": None, "replay": False}
    event("job_created", job=job_id, mock=mock, model=model, ocr=ocr)
    background.add_task(run_job, job_id, upload, model, ocr, mock)
    return {"id": job_id}


@app.get("/jobs/{job_id}")
def get_job(job_id: str) -> dict:
    if job_id not in JOBS:
        raise HTTPException(404, "unknown job")
    return _public(JOBS[job_id])


@app.get("/jobs/{job_id}/pages/{n}.png")
def get_page(job_id: str, n: int) -> Response:
    pages = PAGES.get(job_id)
    if not pages or not 1 <= n <= len(pages):
        raise HTTPException(404, "unknown page")
    return Response(pages[n - 1].png, media_type="image/png")


if DIST.exists():
    app.mount("/", StaticFiles(directory=DIST, html=True), name="ui")
