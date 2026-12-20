"""Check every alert rule with Prometheus itself, on made-up series.

A low battery or a failed mission must not be caused on purpose, so promtool
replays them (see test_alerts.sh). Nothing is written to the real Prometheus.

"""

import json
import sys
from pathlib import Path

import build

API = 'http_request_duration_seconds_bucket{job="residia-api",handler="/api/x",le='
YOLO = 'http_request_duration_seconds_bucket{job="JOB",handler="/predict",le='
CODES = 'http_requests_total{job="residia-api",handler="/x",status='
FLIGHT = [("residia_mission_active", "1x40")]


def slow(prefix, job="residia-inference"):
    """Every request lasts between 0.5 s and 1 s."""
    prefix = prefix.replace("JOB", job)
    return [
        (f'{prefix}"0.5"}}', "0x40"),
        (f'{prefix}"1"}}', "0+60x40"),
        (f'{prefix}"+Inf"}}', "0+60x40"),
    ]


def fast(prefix):
    return [
        (f'{prefix}"0.5"}}', "0+60x40"),
        (f'{prefix}"1"}}', "0+60x40"),
        (f'{prefix}"+Inf"}}', "0+60x40"),
    ]


FAILED = 'residia_missions{state="failed"}'
BATTERY = "residia_drone_battery_percent"
LOCAL = YOLO.replace("JOB", "residia-inference")


def gauge(series):
    """One case for a 0/1 gauge: 0 must fire, 1 must not."""
    return [([(series, "0x40")], [(series, "1x40")])]


def errors(failed, succeeded):
    return [
        (f'{CODES}"500"}}', f"0+{failed}x40"),
        (f'{CODES}"200"}}', f"0+{succeeded}x40"),
    ]


# alert -> pairs (series that must fire, series that must not)
CASES = {
    "target-down": gauge('up{job="residia-api"}'),
    "inference-down": gauge('probe_success{service="inference"}'),
    "site-down": gauge('probe_success{service="public-site"}'),
    "executor-down": gauge("residia_executor_up"),
    "inference-p95": [
        (slow(YOLO), fast(LOCAL)),
        (slow(YOLO, "residia-inference-azure"), []),
    ],
    "api-p95": [(slow(API), fast(API))],
    "http-errors": [(errors(2, 98), errors(1, 199))],
    "memory": [
        (
            [("residia_host_memory_percent", "95x40")],
            [("residia_host_memory_percent", "60x40")],
        )
    ],
    "mission-failed": [([(FAILED, "10x24 11x15")], [(FAILED, "10x40")])],
    "battery-low": [
        ([(BATTERY, "15x40"), *FLIGHT], [(BATTERY, "60x40"), *FLIGHT]),
        # The same low battery on the ground is not an alert.
        ([(BATTERY, "19x40"), *FLIGHT], [(BATTERY, "15x40")]),
    ],
}


def documents():
    """Return the rule file and the promtool tests."""
    rules, tests = [], []
    for name, _, expression, operator, threshold, duration, *_ in build.ALERTS:
        sign = {"lt": "<", "gt": ">"}[operator]
        alert = name.replace("-", "_")
        rules.append(
            {
                "alert": alert,
                "expr": f"({expression}) {sign} {threshold}",
                "for": duration,
            }
        )
        firing = f'ALERTS{{alertstate="firing",alertname="{alert}"}}'
        for fire, quiet in CASES[name]:
            for series, expected in ((fire, 1), (quiet, 0)):
                if series:
                    tests.append(case(series, firing, expected))
    group = {"name": "residia", "interval": "30s", "rules": rules}
    return {"groups": [group]}, {
        "rule_files": ["rules.json"],
        "evaluation_interval": "30s",
        "tests": tests,
    }


def case(series, firing, expected):
    """State of one alert after 15 minutes of a made-up situation."""
    sample = {"labels": "{}", "value": expected}
    return {
        "interval": "30s",
        "input_series": [{"series": name, "values": v} for name, v in series],
        "promql_expr_test": [
            {
                "expr": f"count({firing}) or vector(0)",
                "eval_time": "15m",
                "exp_samples": [sample],
            }
        ],
    }


if __name__ == "__main__":
    for name, content in zip(("rules", "tests"), documents(), strict=True):
        (Path(sys.argv[1]) / f"{name}.json").write_text(json.dumps(content, indent=1))
