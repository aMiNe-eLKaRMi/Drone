"""Train YOLO11 candidates, track them in MLflow and apply the promotion gate.

Exit codes: 0 = a candidate was promoted, or the validated champion was kept and
still satisfies the floors; 1 = no deployable model, the pipeline must stop.
With ``--require-promotion`` a refused candidate is also a failure.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import time
from pathlib import Path

import mlflow
from mlflow.tracking import MlflowClient

from training.evaluate import evaluate
from training.gate import decide, floor_failures, select_best
from training.registry import (
    champion_version,
    fetch_weights,
    flat_metrics,
    load_config,
    promote,
    register,
)


def training_subset(dataset: Path, every: int, out: Path) -> Path:
    """Write a data.yaml whose training list keeps one photo out of ``every``."""
    if every == 1:
        return dataset / "data.yaml"
    photos = sorted((dataset / "images/train").glob("*.jpg"))
    labelled = [
        p
        for p in photos
        if (dataset / "labels/train" / f"{p.stem}.txt").read_text().strip()
    ]
    empty = sorted(set(photos) - set(labelled))
    subset = labelled[::2] + empty[:: every * 2]
    listing = out / "train_subset.txt"
    listing.write_text("\n".join(str(p) for p in subset) + "\n")
    text = (dataset / "data.yaml").read_text()
    target = out / "data.yaml"
    target.write_text(text.replace("train: images/train", f"train: {listing}"))
    return target


def train_candidate(candidate, config, mode, data, dataset, out) -> dict:
    """Train one candidate in its own MLflow run."""
    from ultralytics import YOLO

    folder = out / candidate["name"]
    with mlflow.start_run(run_name=candidate["name"], nested=True) as run:
        mlflow.set_tag("kind", "training")
        mlflow.log_params(
            {
                "candidate": candidate["name"],
                "dataset_version": dataset["version"],
                "initial_weights": candidate["weights"],
            }
        )
        started = time.time()
        # The official Ultralytics callback logs its parameters, the metrics of
        # each epoch, the curves, the confusion matrix and the checkpoints.
        model = YOLO(candidate["path"])
        model.train(
            data=str(data),
            epochs=mode["epochs"],
            patience=mode["patience"],
            batch=mode["batch"],
            lr0=candidate["lr0"],
            optimizer="SGD",
            imgsz=config["imgsz"],
            seed=config["seed"],
            deterministic=True,
            workers=4,
            project=str(out.resolve()),
            name=candidate["name"],
            exist_ok=True,
            verbose=False,
        )
        mlflow.log_metric("training_seconds", time.time() - started)
        best = folder / "weights/best.pt"
        full = dataset["path"] / "data.yaml"
        val = evaluate(best, full, "val", folder / "val")
        mlflow.log_metrics(flat_metrics("val", val))
        mlflow.log_artifacts(str(folder / "val"), "evaluation/val")
        mlflow.log_artifact(str(best), "model")
    return {
        "name": candidate["name"],
        "run_id": run.info.run_id,
        "weights": best,
        "val": val,
    }


def champion_metrics(client, version) -> dict:
    """Read the metrics measured when the champion was registered."""
    path = client.download_artifacts(version.run_id, "metrics.json")
    return json.loads(Path(path).read_text())["test"]


def run(args) -> dict:
    """Train, compare, decide; return the summary written to decision.json."""
    config = load_config(args.config)
    mode = config["modes"][args.mode]
    rules = config["gate"]
    if args.min_f1 is not None:
        rules["floors"]["f1"] = args.min_f1
    manifest = json.loads((args.dataset / "manifest.json").read_text())
    dataset = {"path": args.dataset, "version": manifest["version"]}
    args.out.mkdir(parents=True, exist_ok=True)
    client = MlflowClient()
    model_name = config["registered_model"]
    champion = champion_version(client, model_name)
    reference = champion_metrics(client, champion) if champion else None

    mlflow.set_experiment(config["experiment"])
    with mlflow.start_run(run_name=f"pipeline-{args.mode}") as parent:
        mlflow.set_tags({"kind": "pipeline", "mode": args.mode, "git_sha": args.sha})
        mlflow.log_params({"mode": args.mode, "dataset_version": dataset["version"]})
        mlflow.log_artifact(str(args.config))
        data = training_subset(args.dataset, mode["every"], args.out)
        candidates = []
        for candidate in mode["candidates"]:
            path = candidate["weights"]
            if path == "champion":
                if champion is None:
                    continue
                path = fetch_weights(client, champion, args.out / "champion")
            candidate = {**candidate, "path": str(path)}
            candidates.append(
                train_candidate(candidate, config, mode, data, dataset, args.out)
            )
        best = select_best(candidates)
        test = evaluate(
            best["weights"], args.dataset / "data.yaml", "test", args.out / "test"
        )
        decision = decide(test, reference, rules)
        results = {"val": best["val"], "test": test}
        mlflow.log_dict(decision, "decision.json")
        mlflow.set_tag("decision", "promoted" if decision["promote"] else "refused")
        client.log_dict(best["run_id"], results, "metrics.json")
        for name, value in flat_metrics("test", test).items():
            client.log_metric(best["run_id"], name, value)
        tags = {
            "dataset": dataset["version"],
            "origin": best["name"],
            "git_sha": args.sha,
            "decision": "promoted" if decision["promote"] else "refused",
        }
        version = register(client, model_name, best["run_id"], best["weights"], tags)
        if decision["promote"]:
            promote(client, model_name, version.version)
    deployable = decision["promote"] or (
        reference is not None and not floor_failures(reference, rules["floors"])
    )
    return {
        "mode": args.mode,
        "parent_run": parent.info.run_id,
        "dataset_version": dataset["version"],
        "candidates": {c["name"]: c["val"] for c in candidates},
        "best_candidate": best["name"],
        "registered_version": version.version,
        "test": test,
        "champion_before": champion.version if champion else None,
        "champion_test": reference,
        "floors": rules["floors"],
        **decision,
        "deployable": deployable,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--mode", choices=["quick", "full"], default="quick")
    parser.add_argument(
        "--config", type=Path, default=Path(__file__).with_name("config.yaml")
    )
    parser.add_argument("--min-f1", type=float, help="override the F1 floor")
    parser.add_argument("--require-promotion", action="store_true")
    parser.add_argument("--sha", default=os.environ.get("GITHUB_SHA", "local"))
    args = parser.parse_args()
    os.environ["MLFLOW_KEEP_RUN_ACTIVE"] = "True"
    from ultralytics import settings

    settings.update(mlflow=True)
    mlflow.enable_system_metrics_logging()
    if args.out.exists():
        shutil.rmtree(args.out)
    summary = run(args)
    (args.out / "decision.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary, indent=2))
    if not summary["deployable"]:
        sys.exit("Model validation failed: no model satisfies the criteria")
    if args.require_promotion and not summary["promote"]:
        sys.exit("Model validation failed: the candidate was refused")


if __name__ == "__main__":
    main()
