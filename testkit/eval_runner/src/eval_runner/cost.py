"""What a call costs: tokens times the price per token, from a price table.

Local models through Ollama cost nothing per call (you pay for the machine instead). Hosted prices change
often and differ by provider: the hosted rows below are placeholders to be replaced with your provider's
current list prices before you quote a number to a customer.
"""

from __future__ import annotations

# model -> (US dollars per million input tokens, per million output tokens)
PRICES_PER_MILLION: dict[str, tuple[float, float]] = {
    "qwen3:1.7b": (0.0, 0.0),
    "qwen3:4b": (0.0, 0.0),
    "fake": (0.0, 0.0),
    "hosted-small": (0.15, 0.60),  # placeholder: a small hosted model
    "hosted-large": (3.00, 15.00),  # placeholder: a frontier hosted model
}


def call_cost(model: str, input_tokens: int, output_tokens: int) -> float:
    """Unknown models fail loudly: a silent $0 would make an expensive model look free."""
    if model not in PRICES_PER_MILLION:
        raise KeyError(f"no price for model {model!r}: add it to PRICES_PER_MILLION")
    per_in, per_out = PRICES_PER_MILLION[model]
    return (input_tokens * per_in + output_tokens * per_out) / 1_000_000
