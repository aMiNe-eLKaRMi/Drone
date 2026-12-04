#!/usr/bin/env python3
"""Independent evaluation of a YOLO detector on REAL crack patches (Phase 6).

Dataset: Özgenel 2019, "Concrete Crack Images for Classification" (CC BY 4.0),
20 000 positive / 20 000 negative 227x227 patches of real building walls.
The dataset has image-level labels only (no boxes), so this script measures
IMAGE-LEVEL detection: an image is predicted "crack" when the detector returns
at least one `crack` box with confidence >= t. mAP cannot be computed here.

Reported, all measured (nothing estimated):
* precision / recall / F1 / accuracy / FPR per threshold, and PR-AUC / ROC-AUC
  of the max crack score;
* false positives on negative patches, per predicted class (any class);
* results per brightness tertile (mean luminance of the patch, a proxy for
  illumination; the dataset gives no capture conditions or distances);
* inference latency (per image, batch 1 and batched), peak GPU memory, RSS.

Deterministic: fixed file order, optional fixed-seed subsample.
"""
import argparse
import json
import os
import platform
import random
import resource
import statistics
import time
from pathlib import Path

import numpy as np

THRESHOLDS = (0.05, 0.10, 0.15, 0.20, 0.25, 0.30, 0.40, 0.50)


def luminance(path):
    from PIL import Image
    with Image.open(path) as image:
        return float(np.asarray(image.convert('L'), dtype=np.float32).mean())


def area_under(xs, ys):
    order = np.argsort(xs)
    return float(np.trapz(np.asarray(ys)[order], np.asarray(xs)[order]))


def curves(scores, labels):
    scores, labels = np.asarray(scores), np.asarray(labels).astype(bool)
    cuts = np.unique(np.concatenate([[0.0, 1.01], scores]))[::-1]
    tpr, fpr, precision, recall = [], [], [], []
    positives, negatives = labels.sum(), (~labels).sum()
    for cut in cuts:
        predicted = scores >= cut
        tp = int((predicted & labels).sum())
        fp = int((predicted & ~labels).sum())
        tpr.append(tp / positives if positives else 0.)
        fpr.append(fp / negatives if negatives else 0.)
        recall.append(tp / positives if positives else 0.)
        precision.append(tp / (tp + fp) if tp + fp else 1.)
    return dict(roc_auc=area_under(fpr, tpr), pr_auc=area_under(recall, precision))


def metrics(scores, labels, t):
    scores, labels = np.asarray(scores), np.asarray(labels).astype(bool)
    predicted = scores >= t
    tp = int((predicted & labels).sum()); fp = int((predicted & ~labels).sum())
    fn = int((~predicted & labels).sum()); tn = int((~predicted & ~labels).sum())
    precision = tp / (tp + fp) if tp + fp else None
    recall = tp / (tp + fn) if tp + fn else None
    f1 = (2 * precision * recall / (precision + recall)) if precision and recall else 0.0
    return dict(threshold=t, tp=tp, fp=fp, fn=fn, tn=tn, precision=precision, recall=recall, f1=f1,
                accuracy=(tp + tn) / max(1, len(labels)), fpr=fp / (fp + tn) if fp + tn else None)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--data', required=True, help='folder with Positive/ and Negative/')
    parser.add_argument('--weights', required=True)
    parser.add_argument('--out', required=True)
    parser.add_argument('--imgsz', type=int, default=640)
    parser.add_argument('--device', default='0')
    parser.add_argument('--limit', type=int, default=0, help='per class, 0 = all')
    parser.add_argument('--seed', type=int, default=20261201)
    parser.add_argument('--batch', type=int, default=32)
    parser.add_argument('--score-floor', type=float, default=0.01,
                        help='lowest confidence kept by the detector; scores below count as 0')
    args = parser.parse_args()

    import torch
    from ultralytics import YOLO
    random.seed(args.seed); np.random.seed(args.seed); torch.manual_seed(args.seed)
    data = Path(args.data)
    items = []
    for label, folder in ((1, 'Positive'), (0, 'Negative')):
        files = sorted((data / folder).glob('*.jpg'))
        if args.limit:
            files = sorted(random.Random(args.seed).sample(files, min(args.limit, len(files))))
        items += [(path, label) for path in files]
    model = YOLO(args.weights)
    names = model.names
    crack_ids = [i for i, n in names.items() if n == 'crack']
    if len(crack_ids) != 1:
        raise SystemExit(f'model classes have no single "crack": {names}')


    # Latency at batch 1 on a fixed sample (after warm-up), then batched pass.
    warm = [str(p) for p, _ in items[:8]]
    model.predict(warm, imgsz=args.imgsz, conf=args.score_floor, device=args.device, verbose=False)
    if torch.cuda.is_available():
        torch.cuda.reset_peak_memory_stats()
    single = []
    for path, _ in items[:: max(1, len(items) // 200)][:200]:
        began = time.perf_counter()
        model.predict(str(path), imgsz=args.imgsz, conf=args.score_floor, device=args.device, verbose=False)
        single.append((time.perf_counter() - began) * 1000)

    rows = []
    began = time.perf_counter()
    for start in range(0, len(items), args.batch):
        chunk = items[start:start + args.batch]
        results = model.predict([str(p) for p, _ in chunk], imgsz=args.imgsz, conf=args.score_floor,
                                device=args.device, verbose=False)
        if (start // args.batch) % 50 == 0:
            print(f'PROGRESS {start + len(chunk)}/{len(items)} {time.perf_counter() - began:.0f}s', flush=True)
        for (path, label), result in zip(chunk, results):
            classes = result.boxes.cls.cpu().numpy().astype(int) if len(result.boxes) else np.zeros(0, int)
            confs = result.boxes.conf.cpu().numpy() if len(result.boxes) else np.zeros(0)
            per_class = {names[int(c)]: float(confs[classes == c].max()) for c in set(classes.tolist())}
            rows.append(dict(file=path.name, label=label, crack_score=per_class.get('crack', 0.0),
                             class_scores=per_class, luminance=luminance(path)))
    batched_s = time.perf_counter() - began

    scores = [r['crack_score'] for r in rows]; labels = [r['label'] for r in rows]
    by_threshold = [metrics(scores, labels, t) for t in THRESHOLDS]
    negatives = [r for r in rows if r['label'] == 0]
    fp_by_class = {t: {} for t in (0.25, 0.5)}
    for t in fp_by_class:
        for r in negatives:
            for name, score in r['class_scores'].items():
                if score >= t:
                    fp_by_class[t][name] = fp_by_class[t].get(name, 0) + 1
    lum = np.asarray([r['luminance'] for r in rows])
    cuts = np.quantile(lum, [1 / 3, 2 / 3])
    tertiles = {}
    for name, mask in (('sombre', lum <= cuts[0]), ('moyen', (lum > cuts[0]) & (lum <= cuts[1])), ('clair', lum > cuts[1])):
        idx = np.flatnonzero(mask)
        tertiles[name] = dict(luminance_range=[float(lum[idx].min()), float(lum[idx].max())], images=int(len(idx)),
                              at_0_25=metrics([scores[i] for i in idx], [labels[i] for i in idx], 0.25),
                              at_0_50=metrics([scores[i] for i in idx], [labels[i] for i in idx], 0.5))
    report = dict(
        dataset=dict(name='Özgenel 2019 Concrete Crack Images for Classification', doi='10.17632/5y9wdsg2zt.2',
                     licence='CC BY 4.0', positives=sum(labels), negatives=len(labels) - sum(labels),
                     subsample_per_class=args.limit or 'all', seed=args.seed),
        model=dict(weights=os.path.basename(args.weights), classes=names, imgsz=args.imgsz, score_floor=args.score_floor),
        protocol='image-level: crack predicted if >=1 crack box with confidence >= threshold; no boxes in ground truth, no mAP',
        curves=curves(scores, labels), by_threshold=by_threshold,
        false_positives_on_negatives_by_class={str(k): v for k, v in fp_by_class.items()},
        by_brightness_tertile=tertiles,
        performance=dict(latency_ms_batch1_median=statistics.median(single),
                         latency_ms_batch1_p95=sorted(single)[int(.95 * (len(single) - 1))],
                         throughput_img_per_s_batched=len(rows) / batched_s, batch=args.batch,
                         gpu=torch.cuda.get_device_name(0) if torch.cuda.is_available() else None,
                         gpu_peak_memory_mb=(torch.cuda.max_memory_allocated() / 2**20) if torch.cuda.is_available() else None,
                         process_max_rss_mb=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024,
                         torch=torch.__version__, python=platform.python_version()))
    out = Path(args.out); out.mkdir(parents=True, exist_ok=True)
    (out / 'report.json').write_text(json.dumps(report, indent=2, ensure_ascii=False))
    with (out / 'per_image.jsonl').open('w') as handle:
        for row in rows:
            handle.write(json.dumps(row) + '\n')
    print(json.dumps(dict(curves=report['curves'], at_0_25=by_threshold[4], at_0_50=by_threshold[-1],
                          performance=report['performance']), ensure_ascii=False))


if __name__ == '__main__':
    main()
