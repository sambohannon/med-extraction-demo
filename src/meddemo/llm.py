import asyncio
import base64
import hashlib
import json
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Protocol

from .schema import PageMed, Usage

MODELS = {"sonnet": "claude-sonnet-5-5", "haiku": "claude-haiku-5-5"}
FREQUENCIES = [
    "once daily", "twice daily", "three times daily", "at bedtime", "every 4 hours", "every 6 hours",
    "every 8 hours", "as needed", "every 4 hours as needed", "every 6 hours as needed",
    "every 8 hours as needed", "twice daily as needed",
]

SYSTEM = """You extract medication regimens from one page of a medical case file.
Call record_medications exactly once. List every regimen (drug + dose + frequency) mentioned on this page.
Rules:
- medication: generic name, lowercase. Map brand names to generic (Zocor -> simvastatin, Toprol XL -> metoprolol succinate ER).
- dose: number and unit, e.g. "10 mg".
- frequency: one of the allowed values; expand abbreviations (qd = once daily, BID = twice daily, qhs = at bedtime, q6h PRN = every 6 hours as needed).
- A dose change (e.g. "increased X from 10 mg to 20 mg") is two regimens: the old dose with status discontinued, the new dose with status active.
- status: discontinued if the page says the drug was stopped/discontinued or replaced by a new dose, else active.
- start_date: ISO yyyy-mm-dd if the page states when this regimen started, else null.
- prescriber: name as written on the page, or null.
- quote: a short verbatim snippet from the page supporting the row.
Do not invent medications. A page with no medications gets an empty list."""

_nullable_str = {"anyOf": [{"type": "string"}, {"type": "null"}]}
TOOL = {
    "name": "record_medications",
    "description": "Record the medication regimens found on this page.",
    "strict": True,
    "input_schema": {
        "type": "object",
        "additionalProperties": False,
        "required": ["medications"],
        "properties": {"medications": {"type": "array", "items": {
            "type": "object",
            "additionalProperties": False,
            "required": ["medication", "dose", "frequency", "start_date", "prescriber", "status", "quote"],
            "properties": {
                "medication": {"type": "string"},
                "dose": {"type": "string"},
                "frequency": {"type": "string", "enum": FREQUENCIES},
                "start_date": _nullable_str,
                "prescriber": _nullable_str,
                "status": {"type": "string", "enum": ["active", "discontinued"]},
                "quote": {"type": "string"},
            },
        }}},
    },
}


class LLMClient(Protocol):
    async def extract_page(self, page: int, text: str | None, png: bytes | None) -> tuple[list[PageMed], Usage]: ...


class AnthropicClient:
    def __init__(self, model: str):
        from anthropic import AsyncAnthropic  # reads ANTHROPIC_API_KEY
        self.client = AsyncAnthropic()
        self.model = MODELS.get(model, model)

    async def extract_page(self, page: int, text: str | None, png: bytes | None) -> tuple[list[PageMed], Usage]:
        content: list[dict] = []
        if png is not None:
            content.append({"type": "image", "source": {
                "type": "base64", "media_type": "image/png", "data": base64.b64encode(png).decode()}})
        else:
            content.append({"type": "text", "text": f"Page text:\n\n{text}"})
        content.append({"type": "text", "text": "Extract the medications on this page with record_medications."})
        # Sonnet 5.5 rejects forced tool_choice, so: auto + strict schema + instruction in SYSTEM.
        resp = await self.client.messages.create(
            model=self.model, max_tokens=4096, system=SYSTEM, tools=[TOOL],
            tool_choice={"type": "auto"}, messages=[{"role": "user", "content": content}])
        usage = Usage(calls=1, input_tokens=resp.usage.input_tokens, output_tokens=resp.usage.output_tokens)
        if resp.stop_reason == "refusal":
            raise RuntimeError(f"page {page}: model refused")
        for block in resp.content:
            if block.type == "tool_use":
                return [PageMed(**m) for m in block.input["medications"]], usage
        raise RuntimeError(f"page {page}: no tool call in response (stop_reason={resp.stop_reason})")


CLI_SYSTEM = SYSTEM.replace("Call record_medications exactly once.", "Answer only with JSON matching the given schema.")
CLI_FLAGS = ["--output-format", "json", "--no-session-persistence", "--strict-mcp-config", "--setting-sources", "",
             "--disable-slash-commands"]


class ClaudeCliClient:
    """Runs each page through the Claude Code CLI (`claude -p`) on the signed-in subscription; no API key.

    Isolated from the user's setup: no settings, hooks, MCP servers or skills; only the Read tool, for page images.
    """

    def __init__(self, model: str, timeout: float = 180):
        self.timeout = timeout
        self.exe = shutil.which("claude")
        if not self.exe:
            raise RuntimeError("claude CLI not found on PATH")
        self.model = MODELS.get(model, model)

    async def extract_page(self, page: int, text: str | None, png: bytes | None) -> tuple[list[PageMed], Usage]:
        args = [self.exe, "-p", "--model", self.model, *CLI_FLAGS, "--system-prompt", CLI_SYSTEM,
                "--json-schema", json.dumps(TOOL["input_schema"])]
        with tempfile.TemporaryDirectory() as tmp:
            if png is not None:
                (Path(tmp) / "page.png").write_bytes(png)
                args += ["--tools", "Read", "--allowedTools", "Read"]
                prompt = "Read the page image page.png in the current directory, then extract the medications on it."
            else:
                args += ["--tools", ""]
                prompt = f"Page text:\n\n{text}\n\nExtract the medications on this page."
            # Prompt as the -p argument, not stdin (piped stdin races the CLI's 3 s wait). subprocess.run in a
            # thread, not asyncio subprocesses: cancelled asyncio children hang the event loop on Windows.
            args.insert(2, prompt)
            try:
                proc = await asyncio.to_thread(subprocess.run, args, cwd=tmp, stdin=subprocess.DEVNULL,
                                               capture_output=True, timeout=self.timeout)
            except subprocess.TimeoutExpired:
                raise RuntimeError(f"page {page}: claude CLI timed out after {self.timeout}s") from None
            out, err = proc.stdout, proc.stderr
        try:
            data = json.loads(out)
        except json.JSONDecodeError:
            raise RuntimeError(f"page {page}: claude CLI exit {proc.returncode}: {err.decode()[-300:]}") from None
        if data.get("is_error") or "structured_output" not in data:
            raise RuntimeError(f"page {page}: claude CLI {data.get('subtype')}: {str(data.get('result'))[:300]}")
        mu = data.get("modelUsage", {}).values()
        usage = Usage(calls=1,
                      input_tokens=sum(m["inputTokens"] + m["cacheReadInputTokens"] + m["cacheCreationInputTokens"]
                                       for m in mu),
                      output_tokens=sum(m["outputTokens"] for m in mu),
                      reported_usd=data.get("total_cost_usd", 0.0))
        return [PageMed(**m) for m in data["structured_output"]["medications"]], usage


FIXTURES = Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "llm"


def pdf_digest(pdf: bytes) -> str:
    return hashlib.sha256(pdf).hexdigest()


class MockClient:
    """MOCK: replays tests/fixtures/llm/<case>/page<N>.json. No model, zero usage."""

    def __init__(self, pdf: bytes, fixtures: Path = FIXTURES):
        self.dir = None
        digest = pdf_digest(pdf)
        for d in fixtures.glob("*/sha256.txt"):
            if d.read_text().strip() == digest:
                self.dir = d.parent

    async def extract_page(self, page: int, text: str | None, png: bytes | None) -> tuple[list[PageMed], Usage]:
        f = self.dir / f"page{page}.json" if self.dir else None
        meds = json.loads(f.read_text(encoding="utf-8"))["medications"] if f and f.exists() else []
        return [PageMed(**m) for m in meds], Usage(calls=1)
