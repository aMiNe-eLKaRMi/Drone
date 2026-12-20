"""MLflow Model Registry helpers (aliases ``champion`` and ``previous``)."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
from pathlib import Path

import mlflow
import yaml
from mlflow.exceptions import MlflowException
from mlflow.tracking import MlflowClient

from training.evaluate import evaluate

CONFIG = Path(__file__).with_name("config.yaml")


def load_config(path: Path = CONFIG) -> dict:
    return yaml.safe_load(path.read_text())


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def flat_metrics(prefix: str, metrics: dict) -> dict:
    """Flatten global and per-class metrics for MLflow."""
    flat = {
        f"{prefix}/{k}": v for k, v in metrics.items() if isinstance(v, (int, float))
    }
    for name, values in metrics["per_class"].items():
        flat.update({f"{prefix}/{name}/{k}": v for k, v in values.items()})
    return flat


def champion_version(client: MlflowClient, model: str):
    """Return the champion version, or None when the registry is empty."""
    try:
        return client.get_model_version_by_alias(model, "champion")
    except MlflowException:
        return None


def fetch_weights(client: MlflowClient, version, folder: Path) -> Path:
    """Download the weights of a registered version and verify their hash."""
    folder.mkdir(parents=True, exist_ok=True)
    path = client.download_artifacts(version.run_id, "model/best.pt", str(folder))
    if sha256(Path(path)) != version.tags["sha256"]:
        raise ValueError(f"Version {version.version}: weights hash mismatch")
    return Path(path)


def register(client, model: str, run_id: str, weights: Path, tags: dict):
    """Create a model version that points to the weights logged by a run."""
    try:
        client.create_registered_model(model)
    except MlflowException:
        pass  # already registered
    return client.create_model_version(
        name=model,
        source=f"{client.get_run(run_id).info.artifact_uri}/model",
        run_id=run_id,
        tags={"sha256": sha256(weights), **tags},
    )


def promote(client, model: str, version: str) -> None:
    """Move ``champion`` to a version; the old one stays available for rollback."""
    current = champion_version(client, model)
    if current is not None and current.version != str(version):
        client.set_registered_model_alias(model, "previous", current.version)
    client.set_registered_model_alias(model, "champion", version)


def rollback(client, model: str) -> str:
    """Give the ``champion`` alias back to the previous version."""
    previous = client.get_model_version_by_alias(model, "previous")
    promote(client, model, previous.version)
    return previous.version


def import_existing(weights: Path, dataset: Path, out: Path) -> None:
    """Register a historical model with metrics measured now, not copied."""
    config = load_config()
    client = MlflowClient()
    manifest = json.loads((dataset / "manifest.json").read_text())
    mlflow.set_experiment(config["experiment"])
    with mlflow.start_run(run_name=f"import-{weights.stem}") as run:
        mlflow.set_tags({"kind": "import", "original_file": weights.name})
        mlflow.log_params({"dataset_version": manifest["version"], "epochs": 0})
        results = {}
        for split in ("val", "test"):
            folder = out / split
            results[split] = evaluate(weights, dataset / "data.yaml", split, folder)
            mlflow.log_metrics(flat_metrics(split, results[split]))
            mlflow.log_artifacts(str(folder), f"evaluation/{split}")
        local = out / "best.pt"
        shutil.copy2(weights, local)
        mlflow.log_artifact(str(local), "model")
        mlflow.log_dict(results, "metrics.json")
        tags = {"dataset": manifest["version"], "origin": weights.name}
        version = register(
            client, config["registered_model"], run.info.run_id, local, tags
        )
    if champion_version(client, config["registered_model"]) is None:
        promote(client, config["registered_model"], version.version)
    print(f"registered version {version.version}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    item = commands.add_parser("import")
    item.add_argument("weights", type=Path)
    item.add_argument("--dataset", type=Path, required=True)
    item.add_argument("--out", type=Path, required=True)
    commands.add_parser("rollback")
    args = parser.parse_args()
    if args.command == "import":
        import_existing(args.weights, args.dataset, args.out)
    else:
        model = load_config()["registered_model"]
        print("champion is now version", rollback(MlflowClient(), model))


if __name__ == "__main__":
    main()
