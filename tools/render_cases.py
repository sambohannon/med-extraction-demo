"""Render cases/<id>/spec.json -> case.pdf + expected.json (deterministic).

Labels come from the spec plus page tracking: every sentence/row that mentions
a regimen records its page. No model is involved.

Usage: uv run python tools/render_cases.py
"""

import io
import json
import random
from pathlib import Path

import pymupdf
from PIL import Image, ImageChops
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas
from reportlab.lib.utils import simpleSplit

ROOT = Path(__file__).resolve().parents[1]
W, H = letter
ABBR = {
    "once daily": "qd", "twice daily": "BID", "three times daily": "TID", "at bedtime": "qhs",
    "as needed": "PRN", "every 6 hours as needed": "q6h PRN", "every 8 hours as needed": "q8h PRN",
    "twice daily as needed": "BID PRN",
}

# (scanned, name style, frequency style) per 1-based page
PROFILES = {
    "typed": {p: (False, "generic", "full") for p in range(1, 7)},
    "scanned": {p: (True, "brand", "abbr") for p in range(1, 7)},
    "mixed": {
        1: (False, "generic", "full"), 2: (True, "generic", "abbr"), 3: (False, "generic", "full"),
        4: (False, "generic", "full"), 5: (True, "brand", "abbr"), 6: (False, "generic", "full"),
    },
}
ROTATED_PAGE = {"scanned": 4}


def last(name: str) -> str:
    return name.split()[-1]


def build_pages(spec: dict) -> tuple[list[dict], list[dict], list[set[int]]]:
    meds = sorted(spec["medications"], key=lambda m: m["start_date"])
    prof = PROFILES[spec["kind"]]
    pages = [{"title": t, "items": []} for t in (
        "Patient Face Sheet", "Current Medication List", "Progress Note",
        "Progress Note", "Pharmacy Fill Log", "Discharge Summary")]
    seen: list[set[int]] = [set() for _ in meds]

    def nm(i, p):
        return meds[i]["brand"] if prof[p][1] == "brand" else meds[i]["generic"]

    def fq(i, p):
        f = meds[i]["frequency"]
        return ABBR[f] if prof[p][2] == "abbr" else f

    def add(p, item, idxs=()):
        pages[p - 1]["items"].append(item)
        for i in idxs:
            seen[i].add(p)

    pt = spec["patient"]
    add(1, ("p", f"Patient: {pt['name']}"))
    add(1, ("p", f"DOB: {pt['dob']}    Sex: {pt['sex']}"))
    add(1, ("p", "Primary problems: hypertension, hyperlipidemia, coronary artery disease."))
    add(1, ("p", "Allergies: none recorded. Synthetic demo record, no real patient data."))

    pred = {}  # successor idx -> predecessor idx (dose change)
    for j, m in enumerate(meds):
        for i in range(j):
            if meds[i]["generic"] == m["generic"] and meds[i]["dose"] != m["dose"] and meds[i]["start_date"] <= m["start_date"]:
                pred[j] = i
    superseded = set(pred.values())
    for o in superseded:  # a replaced dose is no longer active, whatever the source says
        meds[o] = {**meds[o], "status": "discontinued"}

    add(2, ("row", ["Medication", "Dose", "Frequency", "Start", "Prescriber", "Status"], True))
    for i, m in enumerate(meds):
        add(2, ("row", [nm(i, 2), m["dose"], fq(i, 2), m["start_date"], m["prescriber"], m["status"]], False), [i])

    half = (len(meds) + 1) // 2
    for i, m in enumerate(meds):
        p = 3 if i < half else 4
        dr = f"Dr. {last(m['prescriber'])}"
        if i in pred:
            o = pred[i]
            add(p, ("s", m["start_date"], f"{m['start_date']}: {dr} increased {nm(i, p)} from "
                    f"{meds[o]['dose']} to {m['dose']}, {fq(i, p)}."), [i, o])
        else:
            add(p, ("s", m["start_date"], f"{m['start_date']}: {dr} started {nm(i, p)} {m['dose']} {fq(i, p)}."), [i])
        if m["stop_date"] and i not in superseded:
            add(4, ("s", m["stop_date"], f"{m['stop_date']}: {nm(i, 4)} {m['dose']} was discontinued by {dr}."), [i])
    for p, filler in ((3, "Seen for follow-up. Blood pressure and lipids reviewed."),
                      (4, "Seen for follow-up. No new complaints; medication adherence discussed.")):
        pages[p - 1]["items"].sort(key=lambda it: it[1] if it[0] == "s" else "")
        pages[p - 1]["items"].insert(0, ("p", filler))

    add(5, ("row", ["Filled", "Drug", "Qty", "Sig", "Prescriber"], True))
    for i, m in enumerate(meds):
        if i % 3 != 1:
            add(5, ("row", [m["start_date"], f"{nm(i, 5)} {m['dose']}", "30", f"1 tab {fq(i, 5)}", m["prescriber"]], False), [i])

    add(6, ("p", "Discharge medications (continue):"))
    for i, m in enumerate(meds):
        if m["status"] == "active":
            add(6, ("p", f"- {nm(i, 6)} {m['dose']} {fq(i, 6)}"), [i])
    add(6, ("p", "Follow up with primary care in 4 weeks."))
    return pages, meds, seen


def draw_page(page: dict, number: int, spec: dict) -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=letter, invariant=1)
    c.setFont("Helvetica-Bold", 11)
    c.drawString(54, H - 40, f"{spec['patient']['name']}   DOB {spec['patient']['dob']}")
    c.drawRightString(W - 54, H - 40, f"Page {number}")
    c.setFont("Helvetica-Bold", 16)
    c.drawString(54, H - 80, page["title"])
    y = H - 110
    for it in page["items"]:
        if it[0] == "row":
            cells, head = it[1], it[2]
            colw = (W - 108) / len(cells)
            c.setFont("Helvetica-Bold" if head else "Helvetica", 10)
            for k, cell in enumerate(cells):
                c.drawString(54 + k * colw, y, cell)
            c.line(54, y - 4, W - 54, y - 4)
            y -= 22
        else:
            text = it[1] if it[0] == "p" else it[2]
            c.setFont("Helvetica", 11)
            for line in simpleSplit(text, "Helvetica", 11, W - 108):
                c.drawString(54, y, line)
                y -= 16
            y -= 6
    c.save()
    return buf.getvalue()


def scan(pdf_bytes: bytes, rng: random.Random, rotate90: bool) -> bytes:
    pix = pymupdf.open(stream=pdf_bytes).load_page(0).get_pixmap(dpi=150)
    img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples).convert("L")
    img = img.rotate(rng.choice([-1, 1]) * rng.uniform(1.0, 2.0), fillcolor=255, resample=Image.BICUBIC)
    n = [Image.frombytes("L", img.size, rng.randbytes(img.width * img.height)) for _ in range(2)]
    noise = Image.blend(Image.new("L", img.size, 127), ImageChops.add(n[0], n[1], scale=2), 0.3)
    img = ImageChops.add(img, noise, scale=1, offset=-127)
    if rotate90:
        img = img.rotate(90, expand=True)
    out = io.BytesIO()
    img.save(out, "JPEG", quality=55)
    return out.getvalue()


def render(case_dir: Path) -> None:
    spec = json.loads((case_dir / "spec.json").read_text(encoding="utf-8"))
    rng = random.Random(f"meddemo-{spec['case_id']}")
    pages, meds, seen = build_pages(spec)
    prof = PROFILES[spec["kind"]]
    doc = pymupdf.open()
    for n, page in enumerate(pages, 1):
        pdf = draw_page(page, n, spec)
        if prof[n][0]:
            rot = ROTATED_PAGE.get(spec["kind"]) == n
            jpg = scan(pdf, rng, rot)
            pg = doc.new_page(width=H if rot else W, height=W if rot else H)
            pg.insert_image(pg.rect, stream=jpg)
        else:
            doc.insert_pdf(pymupdf.open(stream=pdf))
    doc.save(case_dir / "case.pdf", deflate=True)

    expected = {"case_id": spec["case_id"], "medications": [{
        "medication": m["generic"].lower(), "dose": m["dose"], "frequency": m["frequency"],
        "start_date": m["start_date"], "prescriber": m["prescriber"], "status": m["status"],
        "pages": sorted(seen[i]),
    } for i, m in enumerate(meds)]}
    assert all(e["pages"] for e in expected["medications"])
    (case_dir / "expected.json").write_text(json.dumps(expected, indent=2) + "\n", encoding="utf-8")
    print(f"{spec['case_id']}: {len(pages)} pages, {len(meds)} meds")


if __name__ == "__main__":
    for d in sorted((ROOT / "cases").iterdir()):
        if (d / "spec.json").exists():
            render(d)
