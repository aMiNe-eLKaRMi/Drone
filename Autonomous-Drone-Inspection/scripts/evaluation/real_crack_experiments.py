#!/usr/bin/env python3
"""Phase 6 experiments on REAL crack photos (Özgenel segmentation set, CC BY 4.0).

Split by photo (prepare_crack_segmentation.py, seed 20261201): 320 train /
69 val / 69 test. The TEST split is used once per model, after training.

1. baseline   : yolo_saada_ft1.pt (simulation-trained) evaluated on test.
2. det_ft     : the same weights fine-tuned on the real train split.
3. seg        : YOLO11n-seg (COCO pre-trained) trained on the real masks.
Metrics: precision, recall, mAP50, mAP50-95 for `crack` (boxes; masks for
seg), plus pixel IoU/F1 of the predicted crack mask on the test photos for the
segmentation model, inference latency, GPU memory. Seeds, configs and logs
are kept in OUT. Weights are written to OUT, never over existing models.
"""
import argparse
import json
import time
from pathlib import Path

import numpy as np


def det_metrics(metrics):
    box = metrics.box
    return dict(precision_crack=float(box.p[0]) if len(box.p) else None,
                recall_crack=float(box.r[0]) if len(box.r) else None,
                map50_crack=float(box.ap50[0]) if len(box.ap50) else None,
                map50_95_crack=float(box.ap[0]) if len(box.ap) else None)


def pixel_iou(model, data_root, imgsz, device):
    from PIL import Image
    images = sorted((Path(data_root) / 'images/test').glob('*.jpg'))
    masks_root = Path('/raw/BW')
    inter = union = tp = fp = fn = 0
    latencies = []
    for path in images:
        gt_img = Image.open(masks_root / path.name).convert('L')
        with Image.open(path) as im:
            w, h = im.size
        gt = np.asarray(gt_img.resize((w, h), Image.NEAREST)) > 127
        began = time.perf_counter()
        result = model.predict(str(path), imgsz=imgsz, conf=0.25, device=device, verbose=False, retina_masks=True)[0]
        latencies.append((time.perf_counter() - began) * 1000)
        pred = np.zeros((h, w), bool)
        if result.masks is not None:
            for m in result.masks.data.cpu().numpy():
                pred |= np.asarray(Image.fromarray((m * 255).astype(np.uint8)).resize((w, h), Image.NEAREST)) > 127
        inter += int((pred & gt).sum()); union += int((pred | gt).sum())
        tp += int((pred & gt).sum()); fp += int((pred & ~gt).sum()); fn += int((~pred & gt).sum())
    return dict(pixel_iou=inter / union if union else None,
                pixel_precision=tp / (tp + fp) if tp + fp else None,
                pixel_recall=tp / (tp + fn) if tp + fn else None,
                pixel_f1=2 * tp / (2 * tp + fp + fn) if tp else 0.0,
                latency_ms_median=float(np.median(latencies)), images=len(images))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--data', default='/data')
    parser.add_argument('--weights', default='/models/yolo_saada_ft1.pt')
    parser.add_argument('--out', default='/out')
    parser.add_argument('--epochs', type=int, default=60)
    parser.add_argument('--imgsz', type=int, default=1024)
    parser.add_argument('--seed', type=int, default=20261201)
    parser.add_argument('--device', default='0')
    parser.add_argument('--only', default='baseline,det_ft,seg')
    args = parser.parse_args()
    import torch
    from ultralytics import YOLO
    out = Path(args.out); out.mkdir(parents=True, exist_ok=True)
    report_path = out / 'report.json'
    report = json.loads(report_path.read_text()) if report_path.exists() else {}
    report['protocol'] = dict(split='by photo, seed 20261201: 320/69/69', test_used_once_per_model=True,
                              seed=args.seed, epochs=args.epochs, imgsz=args.imgsz,
                              dataset='Özgenel 2019 segmentation, DOI 10.17632/jwsn7tfbrp.1, CC BY 4.0')
    steps = args.only.split(',')
    if 'baseline' in steps:
        model = YOLO(args.weights)
        metrics = model.val(data=f'{args.data}/det/data.yaml', split='test', imgsz=args.imgsz, conf=0.001,
                            device=args.device, plots=False, project=str(out), name='baseline_val', exist_ok=True)
        report['baseline_yolo_saada_ft1'] = det_metrics(metrics)
        report_path.write_text(json.dumps(report, indent=2))
    if 'det_ft' in steps:
        torch.cuda.reset_peak_memory_stats()
        model = YOLO(args.weights)
        began = time.time()
        model.train(data=f'{args.data}/det/data.yaml', epochs=args.epochs, imgsz=args.imgsz, batch=8,
                    seed=args.seed, deterministic=True, device=args.device, project=str(out), name='det_ft',
                    exist_ok=True, plots=False, patience=20, workers=2)
        best = YOLO(str(out / 'det_ft/weights/best.pt'))
        metrics = best.val(data=f'{args.data}/det/data.yaml', split='test', imgsz=args.imgsz, conf=0.001,
                           device=args.device, plots=False, project=str(out), name='det_ft_test', exist_ok=True)
        report['det_finetuned_real'] = dict(det_metrics(metrics), train_minutes=round((time.time() - began) / 60, 1),
                                            gpu_peak_mb=torch.cuda.max_memory_allocated() / 2**20)
        report_path.write_text(json.dumps(report, indent=2))
    if 'seg' in steps:
        torch.cuda.reset_peak_memory_stats()
        model = YOLO('yolo11n-seg.pt')
        began = time.time()
        model.train(data=f'{args.data}/seg/data.yaml', epochs=args.epochs, imgsz=args.imgsz, batch=8,
                    seed=args.seed, deterministic=True, device=args.device, project=str(out), name='seg',
                    exist_ok=True, plots=False, patience=20, workers=2)
        best = YOLO(str(out / 'seg/weights/best.pt'))
        metrics = best.val(data=f'{args.data}/seg/data.yaml', split='test', imgsz=args.imgsz, conf=0.001,
                           device=args.device, plots=False, project=str(out), name='seg_test', exist_ok=True)
        seg = metrics.seg
        report['segmentation_yolo11n_seg'] = dict(
            box=det_metrics(metrics),
            mask_precision=float(seg.p[0]), mask_recall=float(seg.r[0]),
            mask_map50=float(seg.ap50[0]), mask_map50_95=float(seg.ap[0]),
            pixel=pixel_iou(best, f'{args.data}/seg', args.imgsz, args.device),
            train_minutes=round((time.time() - began) / 60, 1),
            gpu_peak_mb=torch.cuda.max_memory_allocated() / 2**20)
        report_path.write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=1))


if __name__ == '__main__':
    main()
