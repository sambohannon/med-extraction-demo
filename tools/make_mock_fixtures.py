"""MOCK fixtures: tests/fixtures/llm/<case>/page<N>.json derived from expected.json.

These replay the labels, so mock runs are not evidence of model accuracy.
Usage: uv run python tools/make_mock_fixtures.py
"""

import json
from pathlib import Path

import pymupdf

from meddemo.llm import pdf_digest

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    for case in sorted((ROOT / "cases").iterdir()):
        exp = json.loads((case / "expected.json").read_text(encoding="utf-8"))
        out = ROOT / "tests" / "fixtures" / "llm" / case.name
        out.mkdir(parents=True, exist_ok=True)
        pdf = (case / "case.pdf").read_bytes()
        (out / "sha256.txt").write_text(pdf_digest(pdf) + "\n")
        n_pages = pymupdf.open(stream=pdf).page_count
        for n in range(1, n_pages + 1):
            meds = [{k: m[k] for k in ("medication", "dose", "frequency", "start_date", "prescriber", "status")}
                    | {"quote": "MOCK fixture derived from expected.json"}
                    for m in exp["medications"] if n in m["pages"]]
            (out / f"page{n}.json").write_text(json.dumps({"medications": meds}, indent=2) + "\n", encoding="utf-8")
        print(f"{case.name}: {n_pages} fixture pages")


if __name__ == "__main__":
    main()
