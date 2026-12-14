"""Pick 3 Synthea patients and write cases/<case_id>/spec.json.

Synthea supplies patients, encounters, providers and medication start/stop dates.
Synthea has no dosing frequency and its RxNorm descriptions are not what a
clinician writes, so a curated table below supplies generic, strength, brand
and frequency per RxNorm code. Codes not in the table are skipped.

Usage: uv run python tools/build_specs.py [synthea_csv_dir]
"""

import csv
import json
import re
import sys
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

from meddemo.drugs import DRUGS

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CSV = ROOT / "data" / "synthea" / "output" / "csv"
CASES = ROOT / "cases"
WINDOW_START = "2015-01-01"

# Used only when a chosen patient has no natural dose change: generic -> new dose.
DOSE_STEP = {
    "lisinopril": "20 mg",
    "amlodipine": "5 mg",
    "metformin ER": "1000 mg",
    "hydrochlorothiazide": "50 mg",
    "sertraline": "150 mg",
}

KINDS = ["typed", "scanned", "mixed"]
MAX_MEDS = 8


def strip_digits(name: str) -> str:
    return re.sub(r"\d+", "", name).strip()


def read(csv_dir: Path, name: str) -> list[dict]:
    with open(csv_dir / f"{name}.csv", newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def regimens_for(rows: list[dict], enc_provider: dict, providers: dict) -> list[dict]:
    by_code: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        if r["CODE"] in DRUGS and r["START"][:10] >= WINDOW_START:
            by_code[r["CODE"]].append(r)
    out = []
    for code, rs in by_code.items():
        rs.sort(key=lambda r: r["START"])
        first, last = rs[0], rs[-1]
        generic, dose, brand, freq = DRUGS[code]
        prov = providers.get(enc_provider.get(first["ENCOUNTER"], ""), "")
        stop = last["STOP"][:10] if all(r["STOP"] for r in rs) else None
        out.append({
            "generic": generic, "dose": dose, "brand": brand, "frequency": freq,
            "start_date": first["START"][:10], "stop_date": stop,
            "status": "discontinued" if stop else "active",
            "prescriber": prov, "rxnorm": code, "source": "synthea",
        })
    out.sort(key=lambda m: m["start_date"])
    return out


def has_dose_change(meds: list[dict]) -> bool:
    seen = defaultdict(set)
    for m in meds:
        seen[m["generic"]].add(m["dose"])
    return any(len(d) > 1 for d in seen.values())


def ensure_dose_change(meds: list[dict]) -> None:
    if has_dose_change(meds):
        return
    for m in meds:
        if m["generic"] in DOSE_STEP and m["status"] == "active":
            start = date.fromisoformat(m["start_date"]) + timedelta(days=182)
            m["stop_date"] = (start - timedelta(days=1)).isoformat()
            m["status"] = "discontinued"
            meds.append({**m, "dose": DOSE_STEP[m["generic"]], "start_date": start.isoformat(),
                         "stop_date": None, "status": "active", "source": "injected-dose-change"})
            meds.sort(key=lambda x: x["start_date"])
            return


def ensure_discontinued(meds: list[dict]) -> None:
    if any(m["status"] == "discontinued" for m in meds):
        return
    m = meds[0]
    stop = date.fromisoformat(m["start_date"]) + timedelta(days=120)
    m.update(stop_date=stop.isoformat(), status="discontinued", source="injected-discontinued")


def main() -> None:
    csv_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_CSV
    patients = {p["Id"]: p for p in read(csv_dir, "patients")}
    providers = {p["Id"]: strip_digits(p["NAME"]) for p in read(csv_dir, "providers")}
    enc_provider = {e["Id"]: e["PROVIDER"] for e in read(csv_dir, "encounters")}
    meds_by_patient: dict[str, list[dict]] = defaultdict(list)
    for r in read(csv_dir, "medications"):
        meds_by_patient[r["PATIENT"]].append(r)

    scored = []
    for pid, rows in meds_by_patient.items():
        regs = regimens_for(rows, enc_provider, providers)
        generics = {m["generic"] for m in regs}
        if len(generics) >= 4 and patients[pid]["DEATHDATE"] == "":
            scored.append((has_dose_change(regs), len(generics), pid, regs))
    scored.sort(key=lambda s: (s[0], s[1], s[2]), reverse=True)
    if len(scored) < 3:
        sys.exit(f"only {len(scored)} eligible patients; raise -p in Synthea run")

    for i, (_, _, pid, regs) in enumerate(scored[:3]):
        meds = regs[:MAX_MEDS]
        ensure_dose_change(meds)
        ensure_discontinued(meds)
        p = patients[pid]
        spec = {
            "case_id": f"case{i + 1}_{KINDS[i]}",
            "kind": KINDS[i],
            "synthea_patient_id": pid,
            "patient": {
                "name": f"{strip_digits(p['FIRST'])} {strip_digits(p['LAST'])}",
                "dob": p["BIRTHDATE"],
                "sex": p["GENDER"],
            },
            "medications": meds,
        }
        out = CASES / spec["case_id"]
        out.mkdir(parents=True, exist_ok=True)
        (out / "spec.json").write_text(json.dumps(spec, indent=2) + "\n", encoding="utf-8")
        print(f"{spec['case_id']}: {len(meds)} meds, patient {spec['patient']['name']}")


if __name__ == "__main__":
    main()
