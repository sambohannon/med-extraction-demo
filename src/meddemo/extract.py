import asyncio
from collections.abc import Callable
from pathlib import Path

from . import normalize as N
from .llm import LLMClient
from .ocr import ocr_page
from .pdf import Page, load
from .schema import Evidence, Medication, PageMed, Usage


def merge(per_page: dict[int, list[PageMed]]) -> list[Medication]:
    """Group by normalised (generic, dose, frequency); union pages; earliest start; longest prescriber."""
    groups: dict[tuple, Medication] = {}
    for page in sorted(per_page):
        for m in per_page[page]:
            key = (N.generic(m.medication), N.dose(m.dose), N.frequency(m.frequency))
            start, presc = N.date(m.start_date), m.prescriber
            g = groups.get(key)
            if g is None:
                groups[key] = Medication(
                    medication=key[0], dose=key[1], frequency=key[2], start_date=start,
                    prescriber=presc, status=m.status, pages=[page],
                    evidence=[Evidence(page=page, quote=m.quote)])
                continue
            if page not in g.pages:
                g.pages.append(page)
            if start and (not g.start_date or start < g.start_date):
                g.start_date = start
            if presc and (not g.prescriber or len(presc) > len(g.prescriber)):
                g.prescriber = presc
            if m.status == "discontinued":
                g.status = "discontinued"
            g.evidence.append(Evidence(page=page, quote=m.quote))
    return sorted(groups.values(), key=lambda g: (g.start_date or "", g.medication, g.dose))


async def extract_pages(pages: list[Page], client: LLMClient, ocr: str, concurrency: int = 4,
                        on_page: Callable[[int], None] | None = None) -> tuple[list[Medication], Usage]:
    sem = asyncio.Semaphore(concurrency)
    usage = Usage()

    async def one(p: Page) -> tuple[int, list[PageMed]]:
        async with sem:
            text, png = p.text, None
            if p.scanned:
                if ocr == "vision":
                    text, png = None, p.png
                else:
                    text = await asyncio.to_thread(ocr_page, p.png)
            meds, u = await client.extract_page(p.number, text, png)
            usage.add(u)
            if on_page:
                on_page(p.number)
            return p.number, meds

    results = await asyncio.gather(*(one(p) for p in pages))
    return merge(dict(results)), usage


async def extract_pdf(source: Path | bytes, client: LLMClient, ocr: str = "vision", concurrency: int = 4,
                      on_page: Callable[[int], None] | None = None) -> tuple[list[Medication], Usage]:
    return await extract_pages(load(source), client, ocr, concurrency, on_page)
