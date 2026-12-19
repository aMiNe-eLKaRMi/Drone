"""Registry rules, with an in-memory client instead of an MLflow server."""

import hashlib
import json
from types import SimpleNamespace

import pytest
from mlflow.exceptions import MlflowException

from training import registry


class FakeClient:
    def __init__(self):
        self.aliases, self.versions, self.files = {}, {}, {}

    def create_registered_model(self, name):
        if self.versions:
            raise MlflowException("already exists")

    def get_run(self, run_id):
        return SimpleNamespace(info=SimpleNamespace(artifact_uri=f"mem:/{run_id}"))

    def create_model_version(self, name, source, run_id, tags):
        number = str(len(self.versions) + 1)
        self.versions[number] = SimpleNamespace(
            version=number, source=source, run_id=run_id, tags=tags
        )
        return self.versions[number]

    def get_model_version_by_alias(self, name, alias):
        if alias not in self.aliases:
            raise MlflowException("no alias")
        return self.versions[self.aliases[alias]]

    def set_registered_model_alias(self, name, alias, version):
        self.aliases[alias] = str(version)

    def download_artifacts(self, run_id, path, folder):
        target = f"{folder}/best.pt"
        with open(target, "wb") as file:
            file.write(self.files[run_id])
        return target


@pytest.fixture
def client(tmp_path):
    client = FakeClient()
    for run in ("a", "b"):
        weights = tmp_path / f"{run}.pt"
        weights.write_bytes(run.encode())
        client.files[run] = run.encode()
        registry.register(client, "m", run, weights, {"origin": run})
    return client


def test_version_records_its_hash(client):
    version = client.versions["1"]
    assert version.tags["sha256"] == hashlib.sha256(b"a").hexdigest()
    assert version.source == "mem:/a/model"


def test_empty_registry_has_no_champion(client):
    assert registry.champion_version(client, "m") is None


def test_promotion_keeps_the_previous_version(client):
    registry.promote(client, "m", "1")
    assert client.aliases == {"champion": "1"}
    registry.promote(client, "m", "2")
    assert client.aliases == {"champion": "2", "previous": "1"}


def test_promoting_the_champion_again_changes_nothing(client):
    registry.promote(client, "m", "1")
    registry.promote(client, "m", "1")
    assert client.aliases == {"champion": "1"}


def test_rollback(client):
    registry.promote(client, "m", "1")
    registry.promote(client, "m", "2")
    assert registry.rollback(client, "m") == "1"
    assert client.aliases == {"champion": "1", "previous": "2"}


def test_weights_are_verified(client, tmp_path):
    folder = tmp_path / "out"
    path = registry.fetch_weights(client, client.versions["1"], folder)
    assert path.read_bytes() == b"a"
    client.files["a"] = b"altered"
    with pytest.raises(ValueError):
        registry.fetch_weights(client, client.versions["1"], folder)


def test_metrics_are_flattened():
    metrics = {"f1": 0.5, "per_class": {"crack": {"map50": 0.9}}}
    flat = registry.flat_metrics("test", metrics)
    assert flat == {"test/f1": 0.5, "test/crack/map50": 0.9}


def test_gate_configuration_is_complete():
    config = registry.load_config()
    assert set(config["modes"]) == {"quick", "full"}
    assert {"f1", "map50"} <= set(config["gate"]["floors"])


def test_import_registers_the_first_champion(client, tmp_path, monkeypatch):
    from contextlib import nullcontext

    run = SimpleNamespace(info=SimpleNamespace(run_id="b"))
    logged = {}
    fake = SimpleNamespace(
        set_experiment=lambda name: None,
        start_run=lambda run_name: nullcontext(run),
        set_tags=lambda tags: None,
        log_params=lambda params: None,
        log_metrics=logged.update,
        log_artifact=lambda *args: None,
        log_artifacts=lambda *args: None,
        log_dict=lambda *args: None,
    )
    scores = {"f1": 0.7, "per_class": {}}
    monkeypatch.setattr(registry, "mlflow", fake)
    monkeypatch.setattr(registry, "MlflowClient", lambda: client)
    monkeypatch.setattr(registry, "evaluate", lambda *args: scores)
    (tmp_path / "manifest.json").write_text(json.dumps({"version": "d1"}))
    out = tmp_path / "import"
    out.mkdir()
    registry.import_existing(tmp_path / "b.pt", tmp_path, out)
    assert client.aliases == {"champion": "3"}
    assert client.versions["3"].tags["dataset"] == "d1"
    assert logged == {"val/f1": 0.7, "test/f1": 0.7}
