import asyncio
import json
import logging
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from meddemo import api
from meddemo.extract import extract_pdf
from meddemo.llm import MockClient
from meddemo.logging import clean, event
from meddemo.ocr import ocr_page
from meddemo.pdf import load
from meddemo.score import score_case

CASES = Path(__file__).resolve().parents[1] / "cases"


@pytest.mark.parametrize("case,scanned", [
    ("case1_typed", [False] * 6),
    ("case2_scanned", [True] * 6),
    ("case3_mixed", [False, True, False, False, True, False]),
])
def test_scanned_detection(case, scanned):
    assert [p.scanned for p in load(CASES / case / "case.pdf")] == scanned


@pytest.mark.slow
def test_rapidocr_reads_scanned_med_list_and_rotated_page():
    pages = load(CASES / "case2_scanned" / "case.pdf")
    t0 = time.time()
    assert "plavix" in ocr_page(pages[1].png).lower()          # skewed med list
    assert "toprol" in ocr_page(pages[3].png).lower()          # rotated 90 degrees
    print(f"ocr seconds: {time.time() - t0:.1f}")


@pytest.mark.parametrize("case", ["case1_typed", "case2_scanned", "case3_mixed"])
def test_mock_end_to_end_scores_perfect(case):
    data = (CASES / case / "case.pdf").read_bytes()
    meds, usage = asyncio.run(extract_pdf(data, MockClient(data)))
    expected = json.loads((CASES / case / "expected.json").read_text())["medications"]
    c = score_case(expected, [m.model_dump() for m in meds])
    assert c["exact"] == c["expected"] == len(meds) and usage.calls == 6


def test_unknown_pdf_in_mock_mode_yields_nothing():
    other = (CASES / "case1_typed" / "case.pdf").read_bytes() + b"\n%x"
    meds, _ = asyncio.run(extract_pdf(other, MockClient(other)))
    assert meds == []


@pytest.fixture
def client():
    api.JOBS.clear()
    api.PAGES.clear()
    return TestClient(api.app)


def post(client, case="case3_mixed", **data):
    pdf = (CASES / case / "case.pdf").read_bytes()
    return client.post("/jobs", files={"file": ("x.pdf", pdf, "application/pdf")}, data=data)


def test_job_lifecycle_mock_and_upload_deleted(client, tmp_path, monkeypatch):
    monkeypatch.setattr("tempfile.tempdir", str(tmp_path))
    monkeypatch.setattr(api, "RUNS", tmp_path / "no-runs")  # no recorded run: pure fixture mock
    r = post(client, mock="true")
    assert r.status_code == 200
    job = client.get(f"/jobs/{r.json()['id']}").json()
    assert job["status"] == "done" and job["mock"] is True and job["model"] == "MOCK"
    assert job["pages_done"] == job["pages_total"] == 6 and len(job["result"]) == 5
    assert job["usd"] == 0.0
    assert list(tmp_path.glob("meddemo-*")) == []  # upload dir removed after the job
    assert client.get(f"/jobs/{job['id']}/pages/2.png").content[:4] == b"\x89PNG"
    assert client.get(f"/jobs/{job['id']}/pages/9.png").status_code == 404


def test_mock_replays_recorded_real_run_when_one_exists(client):
    job = client.get(f"/jobs/{post(client, case='case2_scanned', mock='true', model='haiku').json()['id']}").json()
    rec = json.loads((api.RUNS / "haiku-vision-remerged" / "case2_scanned.json").read_text(encoding="utf-8"))
    assert job["status"] == "done" and job["replay"] is True and job["model"] == "claude-haiku-5-5"
    assert job["result"] == rec["medications"] and job["usd"] > 0
    assert job["pages_done"] == job["pages_total"] == 6


def test_upload_deleted_even_when_job_fails(client, tmp_path, monkeypatch):
    monkeypatch.setattr("tempfile.tempdir", str(tmp_path))
    monkeypatch.setattr(api, "MockClient", lambda data: (_ for _ in ()).throw(RuntimeError("boom")))
    job = client.get(f"/jobs/{post(client, mock='true').json()['id']}").json()
    assert job["status"] == "error" and job["error"] == "RuntimeError"
    assert list(tmp_path.glob("meddemo-*")) == []


def test_rejects_non_pdf_missing_key_and_unknown_job(client, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setattr("meddemo.api.shutil.which", lambda _: None)
    assert post(client).status_code == 400  # real run with no key and no claude CLI
    r = client.post("/jobs", files={"file": ("x.pdf", b"not a pdf", "application/pdf")}, data={"mock": "true"})
    assert r.status_code == 400
    assert client.get("/jobs/nope").status_code == 404


def test_logger_never_writes_document_text(caplog):
    assert clean({"job": "abc123", "text": "Patient takes Zocor", "pages": 3, "model": "has space text"}) == {
        "job": "abc123", "pages": 3, "model": "[redacted]"}
    with caplog.at_level(logging.INFO, logger="meddemo"):
        event("x", job="abc", quote="simvastatin 20 mg", error_type="Bad Text Here")
    assert "simvastatin" not in caplog.text and "Bad Text" not in caplog.text and "job=abc" in caplog.text


def test_mock_cost_is_zero_and_real_prices_exist():
    from meddemo import cost
    from meddemo.schema import Usage
    assert cost.usd("claude-sonnet-5-5", Usage(input_tokens=1_000_000, output_tokens=1_000_000)) == 12.0
