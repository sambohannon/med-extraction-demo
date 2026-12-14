"""Re-merge and re-score stored runs/<config>/ outputs with the current normaliser. No model calls.

Usage: uv run python scripts/remerge_runs.py .
"""
import json, sys
from pathlib import Path
from meddemo.extract import merge
from meddemo.schema import PageMed
from meddemo import score
root = Path(sys.argv[1])
for cfg in ["haiku-vision", "sonnet-vision", "sonnet-rapidocr"]:
    src, dst = root/"runs"/cfg, root/"runs"/f"{cfg}-remerged"
    dst.mkdir(exist_ok=True)
    per_case, parts = {}, []
    for exp in sorted((root/"cases").glob("*/expected.json")):
        cid = exp.parent.name
        run = json.loads((src/f"{cid}.json").read_text(encoding="utf-8"))
        per_page = {}
        for m in run["medications"]:
            quotes = {e["page"]: e["quote"] for e in m.get("evidence", [])}
            for p in m["pages"]:
                per_page.setdefault(p, []).append(PageMed(medication=m["medication"], dose=m["dose"],
                    frequency=m["frequency"], start_date=m["start_date"], prescriber=m["prescriber"],
                    status=m["status"], quote=quotes.get(p, "")))
        run["medications"] = [x.model_dump() for x in merge(per_page)]
        (dst/f"{cid}.json").write_text(json.dumps(run, indent=2), encoding="utf-8")
        c = score.score_case(json.loads(exp.read_text(encoding="utf-8"))["medications"], run["medications"])
        per_case[cid] = score.metrics(c); parts.append(c)
    per_case["TOTAL"] = score.metrics(score.combine(parts))
    (dst/"scores.json").write_text(json.dumps({"mock": False, "remerged_from": cfg, "scores": per_case}, indent=2), encoding="utf-8")
    t = score.table(per_case, False)
    (root/"runs"/f"score-{cfg}-remerged.txt").write_text(t, encoding="utf-8")
    print("##", cfg); print(t)
