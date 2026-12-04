#!/usr/bin/env python3
"""Historical YOLO predictions (no new inference, no training) in the benchmark result format,
so YOLO and Groq are scored by the same score.py on exactly the same images."""
import json, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
EVAL = Path("/home/amine/Project/Autonomous-Drone-Inspection/rosbags/ai_eval_20261129")
REAL = Path("/home/amine/Project/ai_evaluation/real_world/ozgenel_ft1/per_image.jsonl")
CLASSES = ["crack", "leakage", "abscission", "corrosion", "bulge"]
W, H = 1280, 720

def record(name, defects, model):
    return {"name": name, "mode": "yolo", "model": model, "ok": True,
            "answer": {"status": "defects_found" if defects else "no_defect", "defects": defects},
            "stats": {"processing_ms": 0, "prompt_tokens": 0, "completion_tokens": 0, "requests": 0}}

def sim(preds_file, model, conf, every):
    preds = json.loads((EVAL / preds_file).read_text())
    items = json.loads((HERE / "manifest.json").read_text())["sets"]["sim"][::every]
    out = []
    for it in items:
        boxes = preds.get(it["name"], [])
        boxes = boxes[0] if boxes and isinstance(boxes[0], list) and boxes[0] and isinstance(boxes[0][0], list) else boxes
        defects = [{"class_name": CLASSES[int(c)], "bbox": {"x": x1 / W, "y": y1 / H, "w": (x2 - x1) / W, "h": (y2 - y1) / H}}
                   for x1, y1, x2, y2, s, c in boxes if s >= conf]
        out.append(record(it["name"], defects, model))
    return out

def real(conf, every):
    scores = {}
    for line in REAL.read_text().splitlines():
        r = json.loads(line); scores[(r["label"], r["file"])] = r["crack_score"]
    out = []
    for it in json.loads((HERE / "manifest.json").read_text())["sets"]["real"][::every]:
        label = 1 if it["name"].startswith("P_") else 0
        s = scores[(label, it["name"][2:])]
        out.append(record(it["name"], [{"class_name": "crack", "bbox": None}] if s >= conf else [], "yolo-ft1"))
    return out

if __name__ == "__main__":
    conf = float(sys.argv[1]) if len(sys.argv) > 1 else 0.25
    for name, rows in [("results_sim_yolo-baseline_every3", sim("preds_test_baseline.json", "yolo-baseline", conf, 3)),
                       ("results_sim_yolo-ft1_every3", sim("preds_test_ft1.json", "yolo-ft1", conf, 3)),
                       ("results_sim_yolo-ft1_all", sim("preds_test_ft1.json", "yolo-ft1", conf, 1)),
                       ("results_real_yolo-ft1_every2", real(conf, 2))]:
        (HERE / f"{name}_conf{conf}.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
        print(name, len(rows))
