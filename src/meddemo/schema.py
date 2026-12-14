from typing import Literal

from pydantic import BaseModel, Field

Status = Literal["active", "discontinued"]


class Evidence(BaseModel):
    page: int
    quote: str


class PageMed(BaseModel):
    """One medication regimen as found on a single page (model output)."""
    medication: str
    dose: str
    frequency: str
    start_date: str | None = None
    prescriber: str | None = None
    status: Status = "active"
    quote: str = ""


class Medication(BaseModel):
    medication: str
    dose: str
    frequency: str
    start_date: str | None = None
    prescriber: str | None = None
    status: Status = "active"
    pages: list[int]
    evidence: list[Evidence] = Field(default_factory=list)


class Usage(BaseModel):
    calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    reported_usd: float = 0.0  # cost reported by the backend itself (Claude Code CLI); 0 when not reported

    def add(self, other: "Usage") -> None:
        self.calls += other.calls
        self.input_tokens += other.input_tokens
        self.output_tokens += other.output_tokens
        self.reported_usd += other.reported_usd


class CaseResult(BaseModel):
    case_id: str
    mock: bool
    model: str
    ocr: str
    medications: list[Medication]
    usage: Usage
    usd: float
