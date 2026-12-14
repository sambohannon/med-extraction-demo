"""Redacting logger: only allow-listed numeric/id fields are ever written, never document text."""

import logging
import re

ALLOWED = {"job", "pages", "pages_done", "ms", "input_tokens", "output_tokens", "calls", "status", "model", "ocr",
           "mock", "error_type"}
_SAFE = re.compile(r"[\w.-]{1,64}")

log = logging.getLogger("meddemo")


def clean(fields: dict) -> dict:
    out = {}
    for k, v in fields.items():
        if k not in ALLOWED:
            continue
        ok = isinstance(v, (int, float, bool)) or (isinstance(v, str) and _SAFE.fullmatch(v))
        out[k] = v if ok else "[redacted]"
    return out


def event(name: str, **fields) -> None:
    log.info("%s %s", name, " ".join(f"{k}={v}" for k, v in clean(fields).items()))
