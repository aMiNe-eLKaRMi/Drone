"""Prometheus exporter for the parts of Residia that expose no metrics themselves.

Read-only: it opens the executor database in read-only mode, reads the flight logs,
asks Docker for the container statistics and NVML for the GPU. It never calls the
executor API, whose ``/health`` route also schedules queued missions.
"""

from __future__ import annotations

import argparse
import json
import re
import socket
import sqlite3
import subprocess
import time
from contextlib import closing
from pathlib import Path

import psutil
from prometheus_client import start_http_server
from prometheus_client.core import REGISTRY, GaugeMetricFamily

ACTIVE = ("queued", "running", "stop_requested", "recovery_required")
STATES = (*ACTIVE, "planned", "finished", "failed", "stopped", "interrupted_sitl")
PROJECTS = ("residia", "residia-e2e", "residia-mlops", "residia-monitoring")
EXTRA_CONTAINERS = ("uas_sim", "sonarqube-docker-sonarqube-1")
BATTERY = re.compile(rb'"battery_percent": ([0-9.]+)')
TAIL_BYTES = 262_144


def gauge(name: str, text: str, value: float) -> GaugeMetricFamily:
    """Build a metric without label."""
    return GaugeMetricFamily(name, text, value=value)


def last_battery(log: Path) -> float | None:
    """Return the last battery level written by the navigation node."""
    if not log.is_file():
        return None
    with log.open("rb") as stream:
        stream.seek(max(0, log.stat().st_size - TAIL_BYTES))
        found = BATTERY.findall(stream.read())
    return float(found[-1]) if found else None


def parse_size(text: str) -> float:
    """Convert a Docker size such as ``12.5MiB`` to bytes."""
    number, unit = re.fullmatch(r"([0-9.]+)\s*([A-Za-z]+)", text.strip()).groups()
    factor = {"b": 1, "kib": 2**10, "mib": 2**20, "gib": 2**30, "tib": 2**40}
    return float(number) * factor[unit.lower()]


class SimulatorCollector:
    """State of the executor, of the missions and of the current flight."""

    def __init__(self, root: Path, port: int = 8765):
        self.database = root / "rosbags/app_missions/executor.sqlite3"
        self.port = port

    def executor_up(self) -> bool:
        try:
            with socket.create_connection(("127.0.0.1", self.port), 2):
                return True
        except OSError:
            return False

    def rows(self) -> list[dict]:
        uri = f"file:{self.database}?mode=ro"
        with closing(sqlite3.connect(uri, uri=True, timeout=2)) as connection:
            connection.row_factory = sqlite3.Row
            query = "SELECT state, updated, snapshot FROM missions ORDER BY updated"
            return [dict(row) for row in connection.execute(query)]

    def collect(self):
        yield gauge(
            "residia_executor_up", "Simulator executor reachable", self.executor_up()
        )
        rows = self.rows()
        states = GaugeMetricFamily(
            "residia_missions", "Missions by state", labels=["state"]
        )
        counts = dict.fromkeys(STATES, 0)
        for row in rows:
            counts[row["state"]] = counts.get(row["state"], 0) + 1
        for state, count in counts.items():
            states.add_metric([state], count)
        yield states
        active = [row for row in rows if row["state"] in ACTIVE]
        yield gauge("residia_mission_active", "A mission is in progress", bool(active))
        if not rows:
            return
        snapshot = json.loads((active or rows)[-1]["snapshot"] or "{}")
        flight = snapshot.get("flight") or {}
        for key in ("planned", "captured", "failed"):
            if isinstance(flight.get(key), (int, float)):
                text = f"Photo points {key} in the latest mission"
                yield gauge(f"residia_mission_points_{key}", text, flight[key])
        runs = snapshot.get("runs") or []
        if runs and runs[-1].get("path"):
            level = last_battery(Path(runs[-1]["path"]) / "navigation.log")
            if level is not None:
                yield gauge(
                    "residia_drone_battery_percent", "Last simulated battery", level
                )


class DockerCollector:
    """State and resources of the containers of the project (cached)."""

    def __init__(self, ttl: float = 25):
        self.ttl = ttl
        self.cached: tuple[float, list, dict] = (0.0, [], {})

    @staticmethod
    def run(*command: str) -> list[dict]:
        output = subprocess.run(
            ["docker", *command, "--format", "{{json .}}"],
            capture_output=True,
            text=True,
            timeout=20,
            check=True,
        ).stdout
        return [json.loads(line) for line in output.splitlines()]

    @staticmethod
    def ours(container: dict) -> bool:
        labels = dict(
            pair.split("=", 1) for pair in container["Labels"].split(",") if "=" in pair
        )
        project = labels.get("com.docker.compose.project")
        return project in PROJECTS or container["Names"] in EXTRA_CONTAINERS

    def refresh(self) -> None:
        if time.monotonic() - self.cached[0] < self.ttl:
            return
        containers = [c for c in self.run("ps", "-a") if self.ours(c)]
        running = [c["Names"] for c in containers if c["State"] == "running"]
        stats = {}
        if running:
            stats = {s["Name"]: s for s in self.run("stats", "--no-stream", *running)}
        self.cached = (time.monotonic(), containers, stats)

    def collect(self):
        self.refresh()
        _, containers, stats = self.cached
        label = ["container"]
        up = GaugeMetricFamily("residia_container_running", "Running", labels=label)
        healthy = GaugeMetricFamily(
            "residia_container_healthy", "Docker health check", labels=label
        )
        cpu = GaugeMetricFamily("residia_container_cpu_percent", "CPU", labels=label)
        memory = GaugeMetricFamily(
            "residia_container_memory_bytes", "Memory", labels=label
        )
        for container in containers:
            name = [container["Names"]]
            up.add_metric(name, container["State"] == "running")
            if "health" in container["Status"]:
                healthy.add_metric(name, "(healthy)" in container["Status"])
            if container["Names"] in stats:
                item = stats[container["Names"]]
                cpu.add_metric(name, float(item["CPUPerc"].rstrip("%")))
                memory.add_metric(name, parse_size(item["MemUsage"].split("/")[0]))
        yield from (up, healthy, cpu, memory)


class HostCollector:
    """CPU, memory and disk of the WSL host, and the GPU when there is one."""

    def collect(self):
        memory = psutil.virtual_memory()
        yield gauge("residia_host_cpu_percent", "CPU use", psutil.cpu_percent())
        yield gauge("residia_host_memory_percent", "Memory use", memory.percent)
        yield gauge("residia_host_memory_bytes", "Memory used", memory.used)
        disk = psutil.disk_usage("/")
        yield gauge("residia_host_disk_percent", "Disk use", disk.percent)
        try:
            import pynvml

            pynvml.nvmlInit()
            device = pynvml.nvmlDeviceGetHandleByIndex(0)
            load = pynvml.nvmlDeviceGetUtilizationRates(device).gpu
            gpu = pynvml.nvmlDeviceGetMemoryInfo(device)
            heat = pynvml.nvmlDeviceGetTemperature(device, 0)
        except Exception:
            yield gauge("residia_gpu_up", "GPU readable", 0)
            return
        yield gauge("residia_gpu_up", "GPU readable", 1)
        yield gauge("residia_gpu_utilization_percent", "GPU use", load)
        yield gauge("residia_gpu_memory_used_bytes", "GPU memory used", gpu.used)
        yield gauge("residia_gpu_memory_total_bytes", "GPU memory", gpu.total)
        yield gauge("residia_gpu_temperature_celsius", "GPU temperature", heat)


class Safe:
    """Isolate a collector: its failure is a metric, not an empty scrape."""

    def __init__(self, name: str, collector):
        self.name = name
        self.collector = collector

    def collect(self):
        metrics, success = [], 1
        try:
            metrics = list(self.collector.collect())
        except Exception as error:
            print(f"{self.name}: {type(error).__name__}: {error}", flush=True)
            success = 0
        yield from metrics
        name = f"residia_exporter_{self.name}_success"
        yield gauge(name, "The collector works", success)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--simulator-root", type=Path, required=True)
    parser.add_argument("--port", type=int, default=9108)
    args = parser.parse_args()
    REGISTRY.register(Safe("simulator", SimulatorCollector(args.simulator_root)))
    REGISTRY.register(Safe("docker", DockerCollector()))
    REGISTRY.register(Safe("host", HostCollector()))
    start_http_server(args.port, addr="127.0.0.1")
    print(f"listening on 127.0.0.1:{args.port}", flush=True)
    while True:
        time.sleep(3600)


if __name__ == "__main__":
    main()
