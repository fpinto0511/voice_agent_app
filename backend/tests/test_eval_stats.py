import pytest

from evals.stats import cost_usd, percentile


def test_percentiles_use_the_nearest_rank_on_1_to_100():
    values = list(range(1, 101))
    assert percentile(values, 50) == 50
    assert percentile(values, 95) == 95


def test_percentile_does_not_need_sorted_input():
    assert percentile([30, 10, 20], 50) == 20


def test_percentile_of_nothing_is_none():
    assert percentile([], 50) is None


def test_cost_is_tokens_times_price_per_million():
    price = {"input_per_million": 0.10, "output_per_million": 0.40}
    assert cost_usd(1000, 500, price) == pytest.approx(0.0003)


def test_a_different_price_shifts_the_cost():
    price = {"input_per_million": 1.0, "output_per_million": 2.0}
    assert cost_usd(1000, 500, price) == pytest.approx(0.002)


def test_percentile_rounds_the_rank_up():
    assert percentile(list(range(1, 11)), 25) == 3  # rank 2.5 -> 3
