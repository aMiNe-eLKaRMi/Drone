"""Turn a JMeter result file into a decision: exit code 1 stops the pipeline.

Each request type must satisfy its own limits. A fast route cannot hide a slow one.
"""

import argparse
import csv
import json
import math
import sys
from collections import defaultdict
from pathlib import Path


def percentile(values: list[int], share: float) -> int:
    """Nearest-rank percentile, as in the reference TP."""
    ordered = sorted(values)
    return ordered[math.ceil(share * len(ordered)) - 1]


def summarize(rows: list[dict]) -> dict:
    """Aggregate the samples by label."""
    groups = defaultdict(list)
    for row in rows:
        groups[row["label"]].append(row)
    summary = {}
    for label, samples in sorted(groups.items()):
        times = [int(sample["elapsed"]) for sample in samples]
        errors = sum(sample["success"].lower() != "true" for sample in samples)
        summary[label] = {
            "requests": len(samples),
            "error_rate": errors / len(samples),
            "mean_ms": round(sum(times) / len(times), 1),
            "p95_ms": percentile(times, 0.95),
        }
    return summary


def failures(summary: dict, thresholds: dict, max_p95: float | None = None) -> list:
    """List the limits that are not respected."""
    found = []
    for label, values in summary.items():
        limits = dict(thresholds["labels"].get(label, thresholds["default"]))
        if max_p95 is not None:
            limits["p95_ms"] = max_p95
        for key, limit in limits.items():
            if values[key] > limit:
                found.append(f"{label}: {key} {values[key]:g} > {limit:g}")
    return found


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("results", type=Path)
    parser.add_argument(
        "--thresholds", type=Path, default=Path(__file__).with_name("thresholds.json")
    )
    parser.add_argument("--max-p95", type=float, help="override every P95 limit")
    parser.add_argument("--min-requests", type=int, default=200)
    parser.add_argument("--summary", type=Path, help="write the summary as JSON")
    args = parser.parse_args()
    with args.results.open(encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    if len(rows) < args.min_requests:
        sys.exit(f"Only {len(rows)} JMeter results, {args.min_requests} expected")
    summary = summarize(rows)
    found = failures(summary, json.loads(args.thresholds.read_text()), args.max_p95)
    for label, values in summary.items():
        print(
            f"{label}: {values['requests']} requests, "
            f"{values['error_rate']:.2%} errors, mean {values['mean_ms']} ms, "
            f"P95 {values['p95_ms']} ms"
        )
    if args.summary:
        args.summary.write_text(
            json.dumps({"labels": summary, "failures": found}, indent=2)
        )
    if found:
        sys.exit("Performance validation failed:\n  " + "\n  ".join(found))
    print("Performance validation passed")


if __name__ == "__main__":
    main()
