import re
from datetime import datetime

from .drugs import DRUGS

_ALIASES: dict[str, str] = {}
for _g, _d, _b, _f in DRUGS.values():
    _ALIASES[_g.lower()] = _g.lower()
    _ALIASES[_b.lower()] = _g.lower()
    _ALIASES[_b.lower().replace(" xl", " er").replace(" xr", " er")] = _g.lower()

_FREQ = {
    "once daily": {"qd", "daily", "once daily", "once a day", "every day", "od", "1x daily", "qday"},
    "twice daily": {"bid", "twice daily", "twice a day", "2x daily", "b.i.d."},
    "three times daily": {"tid", "three times daily", "three times a day", "3x daily", "t.i.d."},
    "at bedtime": {"qhs", "hs", "at bedtime", "nightly", "at night", "every night"},
}
_FREQ_LOOKUP = {alias: canon for canon, aliases in _FREQ.items() for alias in aliases}


def generic(name: str) -> str:
    n = re.sub(r"\s+", " ", name.lower().strip())
    n = re.sub(r"\bextended[- ]release\b", "er", n)
    n = re.sub(r"\b(xl|xr)\b", "er", n)
    # Salt and route words never distinguish rows here; succinate/tartrate do, so they stay.
    n = re.sub(r"\b(sodium|potassium|hcl|hydrochloride|sublingual|oral|tablets?|tabs?|capsules?)\b", "", n)
    n = re.sub(r"\s+", " ", n).strip()
    return _ALIASES.get(n, n)


def dose(text: str) -> str:
    t = text.lower().strip().replace("µg", "mcg").replace("μg", "mcg")
    m = re.fullmatch(r"([\d.]+)\s*([a-z]+)", t)
    if not m:
        return t
    num = m.group(1)
    if "." in num:
        num = num.rstrip("0").rstrip(".")
    unit = "mcg" if m.group(2) == "ug" else m.group(2)
    return f"{num} {unit}"


def frequency(text: str) -> str:
    t = re.sub(r"[.,]", "", text.lower()).strip()
    prn = bool(re.search(r"\b(prn|as needed|as required)\b", t))
    base = re.sub(r"\b(prn|as needed|as required)\b", "", t).strip()
    base = re.sub(r"\s+", " ", base)
    m = re.fullmatch(r"(?:q|every )\s*(\d+)\s*(?:h|hr|hrs|hours)", base)
    if m:
        canon = f"every {m.group(1)} hours"
    elif base == "":
        canon = ""
    else:
        canon = _FREQ_LOOKUP.get(base, base)
    if prn:
        return f"{canon} as needed".strip()
    return canon


def date(text: str | None) -> str | None:
    if not text:
        return None
    t = text.strip()
    for fmt in ("%Y-%m-%d", "%m/%d/%Y", "%B %d, %Y", "%b %d, %Y"):
        try:
            return datetime.strptime(t, fmt).date().isoformat()
        except ValueError:
            pass
    return t


def prescriber_last(name: str | None) -> str | None:
    if not name:
        return None
    t = re.sub(r"\b(dr|md|do|np|pa)\b\.?", "", name.lower().replace(",", " "))
    parts = t.split()
    return parts[-1] if parts else None
