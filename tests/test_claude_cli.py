import asyncio
import json
import subprocess

import pytest

from meddemo import cost, llm
from meddemo.schema import Usage

CLI_OUTPUT = {
    "type": "result", "subtype": "success", "is_error": False, "total_cost_usd": 0.0012,
    "structured_output": {"medications": [{
        "medication": "lisinopril", "dose": "10 mg", "frequency": "once daily", "start_date": "2019-02-01",
        "prescriber": "Dr. Ann Lee", "status": "active", "quote": "lisinopril 10 mg qd"}]},
    "modelUsage": {"claude-haiku-5-5": {"inputTokens": 100, "outputTokens": 50, "cacheReadInputTokens": 20,
                                        "cacheCreationInputTokens": 30}},
}


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(llm.shutil, "which", lambda _: "claude")
    return llm.ClaudeCliClient("haiku")


def fake_run(stdout: bytes, calls: list):
    def run(args, **kw):
        calls.append((args, kw))
        return subprocess.CompletedProcess(args, 0, stdout, b"")
    return run


def test_parses_structured_output_and_usage(client, monkeypatch):
    calls = []
    monkeypatch.setattr(llm.subprocess, "run", fake_run(json.dumps(CLI_OUTPUT).encode(), calls))
    meds, usage = asyncio.run(client.extract_page(1, "lisinopril 10 mg qd", None))
    assert [m.medication for m in meds] == ["lisinopril"]
    assert (usage.input_tokens, usage.output_tokens, usage.reported_usd) == (150, 50, 0.0012)
    args, kw = calls[0]
    assert args[1] == "-p" and args[2].startswith("Page text:")  # prompt must follow -p
    assert args[args.index("--model") + 1] == "claude-haiku-5-5"
    assert "--tools" in args and args[args.index("--tools") + 1] == ""
    assert kw["timeout"] == client.timeout


def test_image_page_allows_only_read_tool(client, monkeypatch):
    calls = []
    monkeypatch.setattr(llm.subprocess, "run", fake_run(json.dumps(CLI_OUTPUT).encode(), calls))
    asyncio.run(client.extract_page(2, None, b"\x89PNG"))
    args, _ = calls[0]
    assert args[args.index("--tools") + 1] == "Read"
    assert "page.png" in args[2]


@pytest.mark.parametrize("stdout", [b"not json", json.dumps({"is_error": True, "subtype": "error"}).encode()])
def test_errors_raise(client, monkeypatch, stdout):
    monkeypatch.setattr(llm.subprocess, "run", fake_run(stdout, []))
    with pytest.raises(RuntimeError, match="page 3"):
        asyncio.run(client.extract_page(3, "x", None))


def test_timeout_raises(client, monkeypatch):
    def run(args, **kw):
        raise subprocess.TimeoutExpired(args, kw["timeout"])
    monkeypatch.setattr(llm.subprocess, "run", run)
    with pytest.raises(RuntimeError, match="timed out"):
        asyncio.run(client.extract_page(1, "x", None))


def test_reported_cost_wins_over_price_table():
    assert cost.usd("claude-haiku-5-5", Usage(input_tokens=10**6, output_tokens=0, reported_usd=0.5)) == 0.5
    assert cost.usd("claude-haiku-5-5", Usage(input_tokens=10**6, output_tokens=0)) == pytest.approx(0.10)
