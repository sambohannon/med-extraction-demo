import io

from PIL import Image

_engine = None


def _run(png: bytes) -> tuple[str, float]:
    global _engine
    if _engine is None:
        from rapidocr_onnxruntime import RapidOCR
        _engine = RapidOCR()
    result, _ = _engine(png)
    if not result:
        return "", 0.0
    items = []  # (y_center, x, height, text, score)
    for box, text, score in result:
        ys = [pt[1] for pt in box]
        items.append(((min(ys) + max(ys)) / 2, box[0][0], max(ys) - min(ys), text, float(score)))
    items.sort()
    rows: list[list[tuple]] = []
    for it in items:
        if rows and abs(it[0] - rows[-1][-1][0]) < 0.6 * it[2]:
            rows[-1].append(it)
        else:
            rows.append([it])
    lines = [" | ".join(i[3] for i in sorted(r, key=lambda i: i[1])) for r in rows]
    return "\n".join(lines), sum(i[4] for i in items) / len(items)


def ocr_page(png: bytes) -> str:
    """OCR a page image; a sideways page is detected by trying 90-degree turns."""
    best_text, best_conf = _run(png)
    if len(best_text) >= 40 and best_conf > 0.8:
        return best_text
    img = Image.open(io.BytesIO(png))
    for angle in (90, 270):
        buf = io.BytesIO()
        img.rotate(angle, expand=True).save(buf, "PNG")
        text, conf = _run(buf.getvalue())
        if len(text) * conf > len(best_text) * best_conf:
            best_text, best_conf = text, conf
    return best_text
