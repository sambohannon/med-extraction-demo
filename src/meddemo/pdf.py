from dataclasses import dataclass
from pathlib import Path

import pymupdf

SCANNED_MAX_CHARS = 40
DPI = 150


@dataclass
class Page:
    number: int  # 1-based
    text: str
    scanned: bool
    png: bytes


def load(source: Path | bytes) -> list[Page]:
    doc = pymupdf.open(stream=source) if isinstance(source, bytes) else pymupdf.open(source)
    pages = []
    for i, p in enumerate(doc, 1):
        text = p.get_text().strip()
        pages.append(Page(i, text, len(text) < SCANNED_MAX_CHARS, p.get_pixmap(dpi=DPI).tobytes("png")))
    return pages
