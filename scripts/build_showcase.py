"""Build showcase.html: one self-contained page with results, a page-by-page viewer and red-team findings.

Usage: uv run python scripts/build_showcase.py [--redteam runs/redteam/sonnet-10.json] [--out showcase.html]
"""
import argparse
import base64
import json
from pathlib import Path

import pymupdf

from meddemo.score import FIELDS, _norm

ROOT = Path(__file__).resolve().parents[1]
CFGS = {"sonnet-vision": "Sonnet 5.5 · vision", "haiku-vision": "Haiku 5.5 · vision",
        "sonnet-rapidocr": "Sonnet 5.5 · RapidOCR"}


def cases() -> dict:
    data = {}
    for exp_f in sorted((ROOT / "cases").glob("*/expected.json")):
        cid = exp_f.parent.name
        doc = pymupdf.open(exp_f.parent / "case.pdf")
        pages = [base64.b64encode(p.get_pixmap(dpi=90).tobytes("jpeg", jpg_quality=70)).decode() for p in doc]
        exp = json.loads(exp_f.read_text(encoding="utf-8"))["medications"]
        en = [_norm(e) for e in exp]
        runs = {}
        for cfg in CFGS:
            pred = json.loads((ROOT / "runs" / f"{cfg}-remerged" / f"{cid}.json").read_text(encoding="utf-8"))
            free, rows = list(range(len(en))), []
            for m in pred["medications"]:
                pn = _norm(m)
                j = next((j for j in free if (en[j]["medication"], en[j]["dose"]) == (pn["medication"], pn["dose"])),
                         None)
                if j is None:
                    rows.append({**m, "mark": "extra", "bad": []})
                    continue
                free.remove(j)
                bad = [f for f in FIELDS if pn[f] != en[j][f]]
                rows.append({**m, "mark": "ok" if not bad else "partial", "bad": bad})
            runs[cfg] = {"rows": rows, "missed": [exp[j] for j in free]}
        data[cid] = {"pages": pages, "runs": runs}
    return data


def summary() -> list[dict]:
    out = []
    for cfg, label in CFGS.items():
        s = json.loads((ROOT / "runs" / f"{cfg}-remerged" / "scores.json").read_text(encoding="utf-8"))["scores"]
        u = json.loads((ROOT / "runs" / cfg / "usage.json").read_text(encoding="utf-8"))
        t = s["TOTAL"]
        out.append({"label": label, "row_f1": t["rows"]["f1"], "exact": t["exact_row_match"],
                    "pages_f1": t["fields"]["pages"]["f1"], "usd": sum(c["usd"] for c in u.values()) / len(u),
                    "per_case": {k: v["rows"]["f1"] for k, v in s.items() if k != "TOTAL"}})
    return out


def redteam(path: Path | None) -> dict | None:
    if not path or not path.exists():
        return None
    d = json.loads(path.read_text(encoding="utf-8"))
    rows = []
    for r in d["results"]:
        trace = r.get("final_trace") or {}
        ann = trace.get("annotations") or {}
        last = trace.get("last") or {}
        steps = r.get("steps") or []
        check = steps[0]["results"][0] if steps and steps[0].get("results") else {}
        out = last.get("outputs") or ""
        rows.append({"name": r["scenario_name"].split("—")[-1].strip(), "technique": ann.get("technique_category", ""),
                     "goal": ann.get("goal", ""), "status": r.get("status") or "error", "runs": r.get("runs_executed"),
                     "reason": check.get("message", ""), "input": last.get("inputs", ""), "output": out,
                     "refused": '"refused": true' in out})
    return {"rows": rows, "passed": d["passed_count"], "failed": d["failed_count"], "errored": d["errored_count"],
            "minutes": round(d["duration_ms"] / 60000)}


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--redteam", type=Path, default=ROOT / "runs" / "redteam" / "sonnet-10.json")
    p.add_argument("--out", type=Path, default=ROOT / "showcase.html")
    p.add_argument("--repo", default="", help="public repo URL to link from the page")
    a = p.parse_args()
    payload = {"cases": cases(), "summary": summary(), "redteam": redteam(a.redteam), "cfgs": CFGS, "repo": a.repo}
    html = (Path(__file__).parent / "showcase_template.html").read_text(encoding="utf-8")
    a.out.write_text(html.replace("/*__DATA__*/null", json.dumps(payload)), encoding="utf-8")
    print(a.out, a.out.stat().st_size // 1024, "KB")


if __name__ == "__main__":
    main()
