"""Small numeric helpers for the eval report (FR-EV-31, NFR-EV-4, NFR-EV-5)."""

import math


def percentile(values: list[float], p: float) -> float | None:
    """Nearest rank: the smallest value with at least p percent of the values at or below it."""
    if not values:
        return None
    ordered = sorted(values)
    return ordered[max(math.ceil(p / 100 * len(ordered)), 1) - 1]


def cost_usd(input_tokens: int, output_tokens: int, price: dict) -> float:
    """Equivalent paid price of a call. `price` has input_per_million and output_per_million."""
    return (input_tokens * price["input_per_million"] + output_tokens * price["output_per_million"]) / 1_000_000
