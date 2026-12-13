import pytest

from legalrag.evaluation.run_experiment import _latency_summary


def test_latency_summary_uses_mean_and_interpolated_p95() -> None:
    summary = _latency_summary([5.0, 1.0, 4.0, 2.0, 3.0])

    assert summary == {
        "query_count": 5,
        "mean_seconds": 3.0,
        "p95_seconds": 4.8,
    }


@pytest.mark.parametrize("values", [[], [-1.0], [float("inf")]])
def test_latency_summary_rejects_invalid_values(values: list[float]) -> None:
    with pytest.raises(ValueError):
        _latency_summary(values)
