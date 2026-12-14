import argparse
import asyncio
import csv
import json
import sys
from pathlib import Path

from . import cost, score
from .extract import extract_pdf
from .llm import MODELS, AnthropicClient, ClaudeCliClient, MockClient
from .schema import CaseResult

ROOT = Path(__file__).resolve().parents[2]
CASES = ROOT / "cases"
OUTPUT = ROOT / "output"
CSV_FIELDS = ["medication", "dose", "frequency", "start_date", "prescriber", "status", "pages"]


def out_dir(mock: bool) -> Path:
    d = OUTPUT / "mock" if mock else OUTPUT
    d.mkdir(parents=True, exist_ok=True)
    return d


def case_id(pdf: Path) -> str:
    return pdf.parent.name if pdf.name == "case.pdf" else pdf.stem


async def run_case(pdf: Path, model: str, ocr: str, mock: bool, backend: str = "api") -> CaseResult:
    data = pdf.read_bytes()
    if mock:
        client = MockClient(data)
    else:
        client = ClaudeCliClient(model) if backend == "claude-cli" else AnthropicClient(model)
    meds, usage = await extract_pdf(data, client, ocr)
    model_id = "MOCK" if mock else MODELS.get(model, model)
    return CaseResult(case_id=case_id(pdf), mock=mock, model=model_id, ocr=ocr, medications=meds, usage=usage,
                      usd=0.0 if mock else cost.usd(model_id, usage))


def write_result(r: CaseResult) -> None:
    d = out_dir(r.mock)
    (d / f"{r.case_id}.json").write_text(r.model_dump_json(indent=2), encoding="utf-8")
    with open(d / f"{r.case_id}.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(CSV_FIELDS)
        for m in r.medications:
            w.writerow([getattr(m, k) if k != "pages" else " ".join(map(str, m.pages)) for k in CSV_FIELDS])
    usage_file = d / "usage.json"
    usage = json.loads(usage_file.read_text()) if usage_file.exists() else {}
    usage[r.case_id] = {"mock": r.mock, "model": r.model, "ocr": r.ocr, "usd": round(r.usd, 6),
                        **r.usage.model_dump()}
    usage_file.write_text(json.dumps(usage, indent=2), encoding="utf-8")


def cmd_extract(a: argparse.Namespace) -> None:
    pdfs = sorted(CASES.glob("*/case.pdf")) if a.all else [Path(a.pdf)]
    if a.mock:
        print("MOCK run: replaying fixtures, no model called. Not a result.")
    for pdf in pdfs:
        r = asyncio.run(run_case(pdf, a.model, a.ocr, a.mock, a.backend))
        write_result(r)
        tag = "MOCK " if r.mock else ""
        print(f"{tag}{r.case_id}: {len(r.medications)} rows, {r.usage.calls} calls, "
              f"{r.usage.input_tokens}+{r.usage.output_tokens} tokens, ${r.usd:.4f} -> {out_dir(r.mock) / (r.case_id + '.json')}")


def cmd_score(a: argparse.Namespace) -> None:
    d = out_dir(a.mock)
    per_case, parts = {}, []
    for case in sorted(CASES.glob("*/expected.json")):
        pred = d / f"{case.parent.name}.json"
        if not pred.exists():
            print(f"skip {case.parent.name}: {pred} missing (run extract first)", file=sys.stderr)
            continue
        c = score.score_case(json.loads(case.read_text(encoding="utf-8"))["medications"],
                             json.loads(pred.read_text(encoding="utf-8"))["medications"])
        per_case[case.parent.name] = score.metrics(c)
        parts.append(c)
    if not parts:
        sys.exit("nothing to score")
    per_case["TOTAL"] = score.metrics(score.combine(parts))
    (d / "scores.json").write_text(json.dumps({"mock": a.mock, "scores": per_case}, indent=2), encoding="utf-8")
    print(score.table(per_case, a.mock))


def cmd_demo(a: argparse.Namespace) -> None:
    import threading
    import webbrowser

    import uvicorn

    from .api import DIST, backend

    if not DIST.exists():
        sys.exit("web/dist missing: run `cd web && npm ci && npm run build`")
    url = f"http://localhost:{a.port}"
    live = {"api": "Anthropic API key", "claude-cli": "claude CLI (your Claude subscription)"}.get(backend(), "none")
    print(f"meddemo UI at {url}")
    print(f"live model backend: {live} (tick Mock in the UI to replay fixtures, no model call)")
    threading.Timer(1.5, webbrowser.open, [url]).start()
    uvicorn.run("meddemo.api:app", port=a.port, log_level="warning")


def main() -> None:
    p = argparse.ArgumentParser(prog="meddemo")
    sub = p.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("extract", help="extract medications from a PDF or all cases")
    e.add_argument("pdf", nargs="?")
    e.add_argument("--all", action="store_true")
    e.add_argument("--model", default="sonnet", help="sonnet | haiku | model id")
    e.add_argument("--ocr", choices=["vision", "rapidocr"], default="vision")
    e.add_argument("--mock", action="store_true", help="replay fixtures (MOCK), no API call")
    e.add_argument("--backend", choices=["api", "claude-cli"], default="api",
                   help="api: Anthropic API (ANTHROPIC_API_KEY); claude-cli: `claude -p` on your Claude subscription")
    e.set_defaults(fn=cmd_extract)
    sc = sub.add_parser("score", help="score output against cases/*/expected.json")
    sc.add_argument("--all", action="store_true")
    sc.add_argument("--mock", action="store_true", help="score output/mock instead of output")
    sc.set_defaults(fn=cmd_score)
    d = sub.add_parser("demo", help="start the web UI and open it in the browser")
    d.add_argument("--port", type=int, default=8000)
    d.set_defaults(fn=cmd_demo)
    a = p.parse_args()
    if a.cmd == "extract" and not (a.all or a.pdf):
        p.error("give a PDF or --all")
    a.fn(a)
