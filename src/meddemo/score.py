from . import normalize as N

FIELDS = ["medication", "dose", "frequency", "start_date", "prescriber", "pages"]


def _norm(m: dict) -> dict:
    return {
        "medication": N.generic(m["medication"]), "dose": N.dose(m["dose"]),
        "frequency": N.frequency(m["frequency"]), "start_date": N.date(m.get("start_date")),
        "prescriber": N.prescriber_last(m.get("prescriber")), "pages": set(m.get("pages", [])),
    }


def score_case(expected: list[dict], predicted: list[dict]) -> dict:
    """Greedy match on (generic, dose); unmatched pred = FP, unmatched expected = FN."""
    exp, pred = [_norm(m) for m in expected], [_norm(m) for m in predicted]
    free = list(range(len(pred)))
    correct = {f: 0 for f in FIELDS}
    tp = exact = 0
    for e in exp:
        j = next((j for j in free if (pred[j]["medication"], pred[j]["dose"]) == (e["medication"], e["dose"])), None)
        if j is None:
            continue
        free.remove(j)
        tp += 1
        ok = {f: pred[j][f] == e[f] for f in FIELDS}
        for f in FIELDS:
            correct[f] += ok[f]
        exact += all(ok.values())
    return {"expected": len(exp), "predicted": len(pred), "tp": tp, "exact": exact, "correct": correct}


def combine(parts: list[dict]) -> dict:
    out = {"expected": 0, "predicted": 0, "tp": 0, "exact": 0, "correct": {f: 0 for f in FIELDS}}
    for p in parts:
        for k in ("expected", "predicted", "tp", "exact"):
            out[k] += p[k]
        for f in FIELDS:
            out["correct"][f] += p["correct"][f]
    return out


def _prf(tp: int, predicted: int, expected: int) -> dict:
    p = tp / predicted if predicted else 0.0
    r = tp / expected if expected else 0.0
    return {"precision": round(p, 3), "recall": round(r, 3), "f1": round(2 * p * r / (p + r), 3) if p + r else 0.0}


def metrics(c: dict) -> dict:
    """Row P/R/F1, exact-row match, and per-field P/R/F1 (a field is correct only on a matched row)."""
    return {
        "rows": _prf(c["tp"], c["predicted"], c["expected"]),
        "exact_row_match": round(c["exact"] / c["expected"], 3) if c["expected"] else 0.0,
        "fields": {f: _prf(c["correct"][f], c["predicted"], c["expected"]) for f in FIELDS},
        "counts": {k: c[k] for k in ("expected", "predicted", "tp", "exact")},
    }


def table(results: dict[str, dict], mock: bool) -> str:
    cols = ["row F1", "exact"] + [f"{f} F1" for f in FIELDS]
    lines = ["MOCK: fixtures replay the labels; these numbers are not model accuracy." if mock else ""]
    lines.append(f"{'case':<16}" + "".join(f"{c:>14}" for c in cols))
    for name, m in results.items():
        row = [m["rows"]["f1"], m["exact_row_match"]] + [m["fields"][f]["f1"] for f in FIELDS]
        lines.append(f"{name:<16}" + "".join(f"{v:>14.3f}" for v in row))
    return "\n".join(l for l in lines if l or not mock)
