"""Generate the Grafana dashboards and alert rules: ``python grafana/build.py``.

Keeping them in code makes them reviewable and identical on every machine.
"""

import json
from pathlib import Path

HERE = Path(__file__).parent
SOURCE = {"type": "prometheus", "uid": "prometheus"}
# Colour-blind safe series order (dark surface); status colours stay reserved.
SERIES = "#338ced #e76624 #00a888 #d28e05 #e24d8b #0aac23 #9887ef #eb6263".split()
GOOD, WARNING, CRITICAL = "#0aac23", "#fbb315", "#dc3c3d"
CLASSES = ["crack", "leakage", "abscission", "corrosion", "bulge"]


def steps(warning=None, critical=None, inverse=False):
    """Thresholds; ``inverse`` means that low values are bad."""
    if inverse:
        values = [(None, CRITICAL), (critical, GOOD)]
    else:
        values = [(None, GOOD), (warning, WARNING), (critical, CRITICAL)]
    keep = [
        {"value": v, "color": c}
        for i, (v, c) in enumerate(values)
        if i == 0 or v is not None
    ]
    return {"mode": "absolute", "steps": keep}


def panel(title, kind, queries, width=12, height=8, unit="short", **extra):
    """Build a panel; ``queries`` is a list of (PromQL, legend)."""
    instant = kind != "timeseries"
    targets = [
        {
            "refId": chr(65 + i),
            "datasource": SOURCE,
            "expr": expression,
            "legendFormat": legend,
            "instant": instant,
            "range": not instant,
        }
        for i, (expression, legend) in enumerate(queries)
    ]
    defaults = {"unit": unit, "noValue": extra.get("empty", "aucune donnée")}
    for key in ("min", "max", "decimals", "mappings", "thresholds"):
        if key in extra:
            defaults[key] = extra[key]
    options = {}
    overrides = []
    if kind == "timeseries":
        defaults["custom"] = {
            "lineWidth": 2,
            "fillOpacity": 0,
            "showPoints": "never",
            "thresholdsStyle": {"mode": "dashed" if "thresholds" in extra else "off"},
        }
        defaults["color"] = {"mode": "fixed", "fixedColor": SERIES[0]}
        if len(queries) > 1 or extra.get("many"):
            defaults["color"] = {"mode": "palette-classic"}
        for name, color in zip(extra.get("names", []), SERIES):
            overrides.append(fixed_color(name, color))
        options = {
            "tooltip": {"mode": "multi", "sort": "desc"},
            "legend": {
                "displayMode": "list",
                "placement": "bottom",
                "showLegend": len(queries) > 1 or bool(extra.get("many")),
            },
        }
    elif kind in ("stat", "gauge", "bargauge"):
        if "thresholds" not in extra:
            # Without this, Grafana paints plain values with its red default.
            defaults["color"] = {"mode": "fixed", "fixedColor": SERIES[0]}
        options = {"reduceOptions": {"calcs": ["lastNotNull"]}}
        if kind == "stat":
            options |= {
                "graphMode": "none",
                "colorMode": "value" if "thresholds" in extra else "none",
            }
        if kind == "bargauge":
            options |= {"orientation": "horizontal", "displayMode": "basic"}
    elif kind == "piechart":
        options = {
            "reduceOptions": {"calcs": ["lastNotNull"]},
            "pieType": "donut",
            "displayLabels": ["name", "value"],
            "legend": {
                "displayMode": "table",
                "placement": "right",
                "showLegend": True,
            },
        }
        overrides = [fixed_color(n, c) for n, c in zip(CLASSES, SERIES)]
    return {
        "title": title,
        "type": kind,
        "datasource": SOURCE,
        "description": extra.get("help", ""),
        "targets": targets,
        "fieldConfig": {"defaults": defaults, "overrides": overrides},
        "options": options,
        "gridPos": {"w": width, "h": height},
    }


def fixed_color(name, color):
    """Bind a colour to a series name, whatever its rank."""
    return {
        "matcher": {"id": "byName", "options": name},
        "properties": [
            {"id": "color", "value": {"mode": "fixed", "fixedColor": color}}
        ],
    }


def state(title, expression, legend="", width=4, up="UP", down="DOWN", fault=True):
    """Status tile: text and colour, never colour alone.

    fault=False: 0 is a normal state (no mission in progress), not a failure.
    """
    mapping = {
        "type": "value",
        "options": {
            "0": (
                {"text": f"✖ {down}", "color": CRITICAL}
                if fault
                else {"text": down, "color": "text"}
            ),
            "1": {"text": f"✔ {up}", "color": GOOD},
        },
    }
    return panel(
        title,
        "stat",
        [(expression, legend)],
        width,
        4,
        mappings=[mapping],
        thresholds=steps(critical=1, inverse=True),
    )


def dashboard(uid, title, panels, variables=()):
    """Lay the panels out from left to right on the 24-column grid."""
    x = y = row = 0
    for number, item in enumerate(panels, 1):
        size = item["gridPos"]
        if x + size["w"] > 24:
            x, y, row = 0, y + row, 0
        size.update(x=x, y=y)
        item["id"] = number
        x += size["w"]
        row = max(row, size["h"])
    return {
        "uid": uid,
        "title": title,
        "tags": ["residia"],
        "timezone": "browser",
        "refresh": "30s",
        "time": {"from": "now-1h", "to": "now"},
        "schemaVersion": 41,
        "templating": {"list": list(variables)},
        "panels": panels,
    }


def ratio(job, handler=""):
    """Share of 5xx answers, 0 when there is no error."""
    by = f'job=~"{job}"{handler}'
    return (
        f'100 * (sum(rate(http_requests_total{{{by},status=~"5.."}}[5m])) or vector(0))'
        f" / sum(rate(http_requests_total{{{by}}}[5m]))"
    )


def quantile(job, handler="", metric="http_request_duration_seconds"):
    """P95 of a latency histogram."""
    by = f'job=~"{job}"{handler}'
    return f"histogram_quantile(0.95, sum by (le) (rate({metric}_bucket{{{by}}}[5m])))"


def mean(job, handler="", metric="http_request_duration_seconds"):
    by = f'job=~"{job}"{handler}'
    return (
        f"sum(rate({metric}_sum{{{by}}}[5m])) / sum(rate({metric}_count{{{by}}}[5m]))"
    )


PREDICT = ',handler="/predict"'
JOB = {
    "name": "job",
    "label": "Environnement",
    "type": "query",
    "datasource": SOURCE,
    "query": 'label_values(up{job=~"residia-inference.*"}, job)',
    "refresh": 2,
    "current": {"text": "residia-inference", "value": "residia-inference"},
}


def dashboards():
    api, yolo = "residia-api", "$job"
    latency = steps(critical=0.5)
    errors = steps(warning=0.5, critical=1)
    percent = {"unit": "percent", "min": 0, "max": 100}
    yield dashboard(
        "residia-overview",
        "Résidia – 1. Vue globale",
        [
            state("Site public", 'probe_success{service="public-site"}'),
            state("API publique", 'probe_success{service="public-api"}'),
            state("Inférence YOLO", 'up{job="residia-inference"}'),
            state("API de validation", 'up{job="residia-api"}'),
            state("Exécuteur simulateur", "residia_executor_up"),
            state("MLflow", 'probe_success{service="mlflow"}'),
            panel(
                "Requêtes par seconde",
                "timeseries",
                [
                    (f'sum(rate(http_requests_total{{job="{api}"}}[5m]))', "API"),
                    (
                        'sum(rate(http_requests_total{job="residia-inference"}[5m]))',
                        "Inférence",
                    ),
                ],
                unit="reqps",
                names=["API", "Inférence"],
            ),
            panel(
                "Temps de réponse P95",
                "timeseries",
                [
                    (quantile(api), "API"),
                    (quantile("residia-inference", PREDICT), "Inférence"),
                ],
                unit="s",
                names=["API", "Inférence"],
                thresholds=latency,
            ),
            panel(
                "Missions terminées",
                "stat",
                [('residia_missions{state="finished"}', "")],
                6,
                5,
            ),
            panel(
                "Missions échouées (historique)",
                "stat",
                [('residia_missions{state="failed"}', "")],
                6,
                5,
            ),
            panel(
                "RAM de la machine",
                "gauge",
                [("residia_host_memory_percent", "")],
                6,
                5,
                thresholds=steps(80, 90),
                **percent,
            ),
            panel(
                "CPU de la machine",
                "gauge",
                [("residia_host_cpu_percent", "")],
                6,
                5,
                thresholds=steps(80, 95),
                **percent,
            ),
        ],
    )
    yield dashboard(
        "residia-backend",
        "Résidia – 2. Performances du backend",
        [
            state("API", 'up{job="residia-api"}', width=6),
            panel(
                "Requêtes par seconde",
                "stat",
                [(f'sum(rate(http_requests_total{{job="{api}"}}[5m]))', "")],
                6,
                4,
                unit="reqps",
            ),
            panel(
                "P95",
                "stat",
                [(quantile(api), "")],
                6,
                4,
                unit="s",
                thresholds=latency,
            ),
            panel(
                "Taux d'erreur 5xx",
                "stat",
                [(ratio(api), "")],
                6,
                4,
                unit="percent",
                thresholds=errors,
            ),
            panel(
                "Temps de réponse moyen",
                "timeseries",
                [(mean(api), "moyenne")],
                unit="s",
            ),
            panel(
                "Temps de réponse P95",
                "timeseries",
                [(quantile(api), "P95")],
                unit="s",
                thresholds=latency,
            ),
            panel(
                "Requêtes par code HTTP",
                "timeseries",
                [
                    (
                        'sum by (status) (rate(http_requests_total{job="residia-api"}'
                        "[5m]))",
                        "{{status}}",
                    )
                ],
                unit="reqps",
                many=True,
            ),
            panel(
                "Routes les plus lentes (P95)",
                "bargauge",
                [
                    (
                        "topk(8, histogram_quantile(0.95, sum by (le, handler) (rate("
                        f'http_request_duration_seconds_bucket{{job="{api}"}}[15m]))))',
                        "{{handler}}",
                    )
                ],
                unit="s",
                thresholds=latency,
            ),
        ],
    )
    yield dashboard(
        "residia-yolo",
        "Résidia MLOps – 3. Production Monitoring YOLO",
        [
            state("Disponibilité", 'up{job="$job"}'),
            panel(
                "Prédictions",
                "stat",
                [('sum(residia_predictions_total{job="$job"})', "")],
                4,
                4,
            ),
            panel(
                "P95 /predict",
                "stat",
                [(quantile(yolo, PREDICT), "")],
                4,
                4,
                unit="s",
                thresholds=latency,
            ),
            panel(
                "Taux d'erreur",
                "gauge",
                [(ratio(yolo, PREDICT), "")],
                4,
                4,
                unit="percent",
                min=0,
                max=10,
                thresholds=errors,
            ),
            panel(
                "Erreurs de prédiction",
                "stat",
                [
                    (
                        'sum(residia_prediction_errors_total{job="$job"}) or vector(0)',
                        "",
                    )
                ],
                4,
                4,
                help="Images refusées et échecs d'inférence",
            ),
            panel(
                "Version du modèle",
                "stat",
                [('residia_model_info{job="$job"}', "v{{version}}")],
                4,
                4,
            )
            | {"options": {"textMode": "name", "colorMode": "none"}},
            panel(
                "Prédictions par seconde",
                "timeseries",
                [('sum(rate(residia_predictions_total{job="$job"}[5m]))', "images/s")],
                8,
                unit="reqps",
            ),
            panel(
                "Temps de réponse moyen",
                "timeseries",
                [(mean(yolo, PREDICT), "moyenne")],
                8,
                unit="s",
            ),
            panel(
                "Temps de réponse P95",
                "timeseries",
                [(quantile(yolo, PREDICT), "P95")],
                8,
                unit="s",
                thresholds=latency,
            ),
            panel(
                "Distribution des classes détectées",
                "piechart",
                [
                    (
                        'sum by (classe) (residia_detections_total{job="$job"})',
                        "{{classe}}",
                    )
                ],
                8,
            ),
            panel(
                "Durée d'exécution du modèle (P95)",
                "timeseries",
                [(quantile(yolo, metric="residia_inference_seconds"), "P95")],
                8,
                unit="s",
            ),
            panel(
                "Mémoire du processus",
                "timeseries",
                [('process_resident_memory_bytes{job="$job"}', "mémoire")],
                8,
                unit="bytes",
            ),
        ],
        [JOB],
    )
    yield dashboard(
        "residia-simulator",
        "Résidia – 4. Simulateur",
        [
            state("Exécuteur", "residia_executor_up", width=6),
            state(
                "Simulateur (conteneur uas_sim)",
                'residia_container_running{container="uas_sim"}',
                width=6,
            ),
            state(
                "Mission en cours", "residia_mission_active", "", 6, "OUI", "NON", False
            ),
            panel(
                "Batterie (dernier vol)",
                "stat",
                [("residia_drone_battery_percent", "")],
                6,
                4,
                unit="percent",
                decimals=0,
                thresholds=steps(critical=20, inverse=True),
            ),
            panel(
                "Missions par état",
                "bargauge",
                [("residia_missions > 0", "{{state}}")],
                help="Compte de la base de l'exécuteur, en lecture seule",
            ),
            panel(
                "Progression de la dernière mission",
                "gauge",
                [
                    (
                        "100 * residia_mission_points_captured"
                        " / residia_mission_points_planned",
                        "",
                    )
                ],
                help="Points photographiés / points prévus",
                **percent,
            ),
            panel(
                "Batterie",
                "timeseries",
                [("residia_drone_battery_percent", "batterie")],
                **percent,
            ),
            panel(
                "Missions terminées et échouées",
                "timeseries",
                [
                    ('residia_missions{state="finished"}', "terminées"),
                    ('residia_missions{state="failed"}', "échouées"),
                ],
                names=["terminées", "échouées"],
            ),
        ],
    )
    yield dashboard(
        "residia-infrastructure",
        "Résidia – 5. Infrastructure Docker",
        [
            panel(
                "CPU",
                "gauge",
                [("residia_host_cpu_percent", "")],
                6,
                5,
                thresholds=steps(80, 95),
                **percent,
            ),
            panel(
                "RAM",
                "gauge",
                [("residia_host_memory_percent", "")],
                6,
                5,
                thresholds=steps(80, 90),
                **percent,
            ),
            panel(
                "GPU",
                "gauge",
                [("residia_gpu_utilization_percent", "")],
                6,
                5,
                thresholds=steps(90, 99),
                **percent,
            ),
            panel(
                "Mémoire GPU",
                "gauge",
                [
                    (
                        "100 * residia_gpu_memory_used_bytes"
                        " / residia_gpu_memory_total_bytes",
                        "",
                    )
                ],
                6,
                5,
                thresholds=steps(80, 95),
                **percent,
            ),
            panel(
                "Conteneurs en marche",
                "bargauge",
                [("residia_container_running", "{{container}}")],
                height=9,
                min=0,
                max=1,
                mappings=[
                    {
                        "type": "value",
                        "options": {"0": {"text": "arrêté"}, "1": {"text": "actif"}},
                    }
                ],
                thresholds=steps(critical=1, inverse=True),
            ),
            panel(
                "Mémoire par conteneur",
                "bargauge",
                [("topk(10, residia_container_memory_bytes)", "{{container}}")],
                height=9,
                unit="bytes",
            ),
            panel(
                "CPU et RAM de la machine",
                "timeseries",
                [
                    ("residia_host_cpu_percent", "CPU"),
                    ("residia_host_memory_percent", "RAM"),
                ],
                names=["CPU", "RAM"],
                **percent,
            ),
            panel(
                "Mémoire GPU utilisée",
                "timeseries",
                [("residia_gpu_memory_used_bytes", "mémoire")],
                unit="bytes",
            ),
        ],
    )
    yield dashboard(
        "residia-availability",
        "Résidia – 6. Erreurs et disponibilité",
        [
            panel(
                "Disponibilité sur 24 h",
                "bargauge",
                [("100 * avg_over_time(probe_success[24h])", "{{service}}")],
                decimals=2,
                thresholds=steps(critical=99, inverse=True),
                **percent,
            ),
            panel(
                "Temps de réponse vu de l'extérieur",
                "timeseries",
                [('probe_duration_seconds{service=~"public.*"}', "{{service}}")],
                unit="s",
                many=True,
                names=["public-api", "public-site"],
            ),
            panel(
                "Taux d'erreur 5xx",
                "timeseries",
                [
                    (ratio("residia-api"), "API"),
                    (ratio("residia-inference"), "Inférence"),
                ],
                unit="percent",
                min=0,
                names=["API", "Inférence"],
                thresholds=errors,
            ),
            panel(
                "Erreurs de prédiction par cause (1 h)",
                "bargauge",
                [
                    (
                        "sum by (reason)"
                        " (increase(residia_prediction_errors_total[1h]))",
                        "{{reason}}",
                    )
                ],
                decimals=0,
                empty="aucune erreur",
            ),
            panel(
                "Collecte : cibles et collecteurs",
                "bargauge",
                [
                    ("up", "{{job}}"),
                    (
                        '{__name__=~"residia_exporter_.*_success"}',
                        "{{__name__}}",
                    ),
                ],
                24,
                min=0,
                max=1,
                thresholds=steps(critical=1, inverse=True),
            ),
        ],
    )


# name, title, PromQL, operator, threshold, duration, severity, no data state
ALERTS = [
    ("target-down", "Cible indisponible", 'up{job!="residia-exporter"}',
     "lt", 1, "1m", "critical", "OK"),
    ("inference-down", "Service d'inférence indisponible",
     'probe_success{service="inference"}', "lt", 1, "1m", "critical", "Alerting"),
    ("site-down", "Site public indisponible",
     'probe_success{service=~"public.*"}', "lt", 1, "2m", "critical", "Alerting"),
    ("inference-p95", "Latence élevée : P95 de /predict supérieur à 500 ms",
     # One value per environment: the local one must not hide a slow Azure.
     quantile("residia-inference.*", PREDICT).replace("by (le)", "by (job, le)"),
     "gt", 0.5, "2m", "warning", "OK"),
    ("api-p95", "Latence élevée : P95 de l'API supérieur à 500 ms",
     quantile("residia-api"), "gt", 0.5, "2m", "warning", "OK"),
    ("http-errors", "Erreurs serveur supérieures à 1 %",
     '100 * sum by (job) (rate(http_requests_total{status=~"5.."}[5m]))'
     " / sum by (job) (rate(http_requests_total[5m]))",
     "gt", 1, "2m", "critical", "OK"),
    ("memory", "RAM supérieure à 90 %", "residia_host_memory_percent",
     "gt", 90, "5m", "warning", "OK"),
    ("mission-failed", "Échec de mission",
     'delta(residia_missions{state="failed"}[15m])', "gt", 0.5, "0s", "warning", "OK"),
    ("battery-low", "Batterie faible en vol",
     "residia_drone_battery_percent and on() (residia_mission_active == 1)",
     "lt", 20, "0s", "warning", "OK"),
    ("executor-down", "Exécuteur du simulateur indisponible", "residia_executor_up",
     "lt", 1, "2m", "warning", "Alerting"),
]  # fmt: skip


def rule(name, title, expression, operator, threshold, duration, severity, no_data):
    """Grafana-managed alert rule: an instant query, then a threshold."""
    window = {"from": 600, "to": 0}
    return {
        "uid": f"residia-{name}",
        "title": title,
        "condition": "B",
        "for": duration,
        "noDataState": no_data,
        "execErrState": "Error",
        "labels": {"severity": severity},
        "annotations": {"summary": title},
        "data": [
            {
                "refId": "A",
                "relativeTimeRange": window,
                "datasourceUid": "prometheus",
                "model": {"refId": "A", "expr": expression, "instant": True},
            },
            {
                "refId": "B",
                "relativeTimeRange": window,
                "datasourceUid": "__expr__",
                "model": {
                    "refId": "B",
                    "type": "threshold",
                    "expression": "A",
                    "conditions": [
                        {"evaluator": {"type": operator, "params": [threshold]}}
                    ],
                },
            },
        ],
    }


def main():
    for item in dashboards():
        path = HERE / "dashboards" / f"{item['uid']}.json"
        path.write_text(json.dumps(item, indent=1, ensure_ascii=False) + "\n")
    group = {
        "orgId": 1,
        "name": "residia",
        "folder": "Residia",
        "interval": "30s",
        "rules": [rule(*alert) for alert in ALERTS],
    }
    # JSON is valid YAML; Grafana reads both.
    (HERE / "provisioning/alerting/residia.json").write_text(
        json.dumps({"apiVersion": 1, "groups": [group]}, indent=1, ensure_ascii=False)
        + "\n"
    )


if __name__ == "__main__":
    main()
