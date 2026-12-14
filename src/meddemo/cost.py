from .schema import Usage

# USD per 1M tokens (input, output). Source: claude-api skill model table,
# cached 2026-11-03 (Anthropic first-party API list prices). Haiku 5.5 input/output
# is $0.50 / $2.50 beyond 100K-token prompts; single pages never reach that.
PRICES: dict[str, tuple[float, float]] = {
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-haiku-5-5": (0.10, 0.50),
}


def usd(model: str, usage: Usage) -> float:
    if usage.reported_usd:
        return usage.reported_usd
    inp, out = PRICES[model]
    return (usage.input_tokens * inp + usage.output_tokens * out) / 1_000_000
