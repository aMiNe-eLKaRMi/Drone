#!/usr/bin/env python3
"""Score benchmark results against the verified references (image-level multilabel + box IoU)."""
import json, sys, statistics
from pathlib import Path
HERE = Path(__file__).resolve().parent
CLASSES = ["crack", "leakage", "abscission", "corrosion", "bulge"]

def iou(a, b):
    ix = max(0, min(a["x"]+a["w"], b["x"]+b["w"]) - max(a["x"], b["x"])); iy = max(0, min(a["y"]+a["h"], b["y"]+b["h"]) - max(a["y"], b["y"]))
    i = ix*iy; u = a["w"]*a["h"] + b["w"]*b["h"] - i
    return i/u if u else 0

def score(set_name, results_file, binary_crack=False):
    manifest = {i["name"]: i for i in json.loads((HERE/"manifest.json").read_text())["sets"][set_name]}
    rows = [json.loads(l) for l in Path(results_file).read_text().splitlines() if l.strip()]
    per = {c: {"tp": 0, "fp": 0, "fn": 0, "tn": 0} for c in CLASSES}
    invalid = [r for r in rows if not r.get("ok")]; ok = [r for r in rows if r.get("ok")]
    statuses = {}; ious = []; lat = []; tokens = []; reqs = 0; fp_examples = []; fn_examples = []
    img_exact = 0; img_defect = {"tp": 0, "fp": 0, "fn": 0, "tn": 0}
    for r in ok:
        item = manifest[r["name"]]; a = r["answer"]; st = a["status"]; statuses[st] = statuses.get(st, 0) + 1
        gt = {g["class_name"] for g in item["gt"]}; amb = set(item["ambiguous"]); pred = {d["class_name"] for d in a["defects"]}
        if binary_crack:  # real patches: only "is there a crack-like defect" is defined
            gt_any, pred_any = bool(gt), bool(pred & {"crack"})
            k = "tp" if gt_any and pred_any else "fn" if gt_any else "fp" if pred_any else "tn"; per["crack"][k] += 1
        else:
            for c in CLASSES:
                if c in amb and c not in gt: continue  # ambiguous: neither right nor wrong
                k = "tp" if c in gt and c in pred else "fn" if c in gt else "fp" if c in pred else "tn"; per[c][k] += 1
                if k == "fp": fp_examples.append((r["name"], c))
                if k == "fn": fn_examples.append((r["name"], c))
            gt_any, pred_any = bool(gt), bool(pred - (amb - gt))
            if (pred - (amb - gt)) == gt: img_exact += 1
        img_defect["tp" if gt_any and pred_any else "fn" if gt_any else "fp" if pred_any else "tn"] += 1
        for g in item["gt"]:
            if g["bbox"]:
                cands = [d["bbox"] for d in a["defects"] if d["class_name"] == g["class_name"] and d["bbox"]]
                ious.append(max((iou(g["bbox"], c) for c in cands), default=0.0))
        lat.append(r["stats"]["processing_ms"] / 1000); tokens.append(r["stats"]["prompt_tokens"] + r["stats"]["completion_tokens"]); reqs += r["stats"]["requests"]
    def prf(d):
        p = d["tp"]/(d["tp"]+d["fp"]) if d["tp"]+d["fp"] else None; rc = d["tp"]/(d["tp"]+d["fn"]) if d["tp"]+d["fn"] else None
        f = 2*p*rc/(p+rc) if p and rc else (0.0 if p is not None and rc is not None else None)
        spec = d["tn"]/(d["tn"]+d["fp"]) if d["tn"]+d["fp"] else None
        bal = (rc+spec)/2 if rc is not None and spec is not None else None
        return {"precision": p, "recall": rc, "f1": f, "specificity": spec, "balanced_accuracy": bal, **d}
    classes = {c: prf(per[c]) for c in (["crack"] if binary_crack else CLASSES)}
    f1s = [v["f1"] for v in classes.values() if v["f1"] is not None]
    micro = prf({k: sum(per[c][k] for c in classes) for k in ("tp", "fp", "fn", "tn")})
    defect = prf(img_defect); n = len(ok)
    return {"set": set_name, "file": Path(results_file).name, "images": len(rows), "valid_answers": n, "invalid_or_errors": len(invalid),
            "statuses": statuses, "per_class": classes, "macro_f1": sum(f1s)/len(f1s) if f1s else None, "micro": micro,
            "defect_vs_clean": defect, "image_accuracy_defect_vs_clean": (defect["tp"]+defect["tn"])/n if n else None,
            "exact_label_set_rate": img_exact/n if n and not binary_crack else None,
            "box_iou_mean_over_gt": statistics.mean(ious) if ious else None, "box_iou_ge_0_3_rate": (sum(i >= .3 for i in ious)/len(ious)) if ious else None,
            "uncertain_rate": statuses.get("needs_review", 0)/n if n else None, "insufficient_rate": statuses.get("insufficient_quality", 0)/n if n else None,
            "latency_s_median": statistics.median(lat) if lat else None, "latency_s_p95": sorted(lat)[int(.95*(len(lat)-1))] if lat else None,
            "tokens_total": sum(tokens), "requests": reqs, "false_positive_examples": fp_examples[:15], "false_negative_examples": fn_examples[:15]}

if __name__ == "__main__":
    print(json.dumps(score(sys.argv[1], sys.argv[2], binary_crack=len(sys.argv) > 3), indent=1, ensure_ascii=False))
