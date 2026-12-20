import pytest

from check_results import failures, percentile, summarize

THRESHOLDS = {
    "default": {"error_rate": 0.01, "p95_ms": 500},
    "labels": {"AUTH": {"error_rate": 0, "p95_ms": 1500}},
}


def rows(label, times, errors=0):
    return [
        {
            "label": label,
            "elapsed": str(t),
            "success": "false" if i < errors else "true",
        }
        for i, t in enumerate(times)
    ]


def test_percentile_is_nearest_rank():
    assert percentile(list(range(1, 101)), 0.95) == 95
    assert percentile([7], 0.95) == 7


def test_valid_results():
    assert failures(summarize(rows("GET", [100] * 100, 1)), THRESHOLDS) == []


@pytest.mark.parametrize("times, errors", [([100] * 100, 2), ([600] * 100, 0)])
def test_limits(times, errors):
    assert len(failures(summarize(rows("GET", times, errors)), THRESHOLDS)) == 1


def test_a_fast_route_does_not_hide_a_slow_one():
    samples = rows("FAST", [10] * 1000) + rows("SLOW", [900] * 20)
    assert failures(summarize(samples), THRESHOLDS) == ["SLOW: p95_ms 900 > 500"]


def test_specific_and_overridden_limits():
    summary = summarize(rows("AUTH", [900] * 4))
    assert failures(summary, THRESHOLDS) == []
    assert len(failures(summary, THRESHOLDS, max_p95=1)) == 1
