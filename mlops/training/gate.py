"""Promotion rules: absolute floors, then comparison with the champion."""

from __future__ import annotations


def floor_failures(metrics: dict, floors: dict) -> list[str]:
    """List the metrics below their absolute floor."""
    return [
        f"{name} {metrics[name]:.3f} < floor {floor:.3f}"
        for name, floor in floors.items()
        if metrics[name] < floor
    ]


def champion_failures(metrics: dict, champion: dict, rules: dict) -> list[str]:
    """List the regressions against the current champion."""
    failures = [
        f"{name} {metrics[name]:.3f} < champion {champion[name]:.3f}"
        for name in rules["not_below_champion"]
        if metrics[name] < champion[name]
    ]
    limit = rules["max_class_map50_drop"]
    for name, reference in champion["per_class"].items():
        value = metrics["per_class"].get(name, {"map50": 0.0})["map50"]
        if reference["map50"] - value > limit:
            failures.append(
                f"class {name}: mAP50 {value:.3f}, champion {reference['map50']:.3f}"
            )
    return failures


def select_best(candidates: list[dict]) -> dict:
    """Pick the best candidate on validation: mAP50-95, then F1."""
    if not candidates:
        raise ValueError("No candidate to compare")
    return max(candidates, key=lambda c: (c["val"]["map50_95"], c["val"]["f1"]))


def decide(candidate: dict, champion: dict | None, rules: dict) -> dict:
    """Return the promotion decision for the test metrics of a candidate."""
    reasons = floor_failures(candidate, rules["floors"])
    if champion is not None:
        reasons += champion_failures(candidate, champion, rules)
    return {"promote": not reasons, "reasons": reasons}
