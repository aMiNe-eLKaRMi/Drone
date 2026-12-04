#!/usr/bin/env python3
"""Prepare the Özgenel crack SEGMENTATION dataset (CC BY 4.0) for YOLO (Phase 6).

Input: the extracted dataset (458 RGB photos 4032x3024 + binary crack masks).
Output (never modifies the input):
  images/{train,val,test}/*.jpg   resized copies (long side --size, default 1280)
  labels_det/{split}/*.txt        YOLO boxes   (class 0 = crack), one per connected component
  labels_seg/{split}/*.txt        YOLO polygons (class 0 = crack)
  split.json                      deterministic split by PHOTO (seed), with counts
Leakage control: a photo is in exactly one split. The dataset gives no
building/wall identifier, so photos of the same wall may fall into different
splits; this limitation is written to split.json.
"""
import argparse
import json
import random
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage

MIN_COMPONENT_PX = 64          # at output resolution; smaller blobs are mask noise


def find_pairs(root):
    """Photos in rgb/, masks with the same stem in BW/ (dataset layout)."""
    def files(folder):
        return {p.stem: p for p in (root / folder).glob('*') if p.suffix.lower() in ('.jpg', '.jpeg', '.png')}
    images, masks = files('rgb'), files('BW')
    pairs = sorted((stem, images[stem], masks[stem]) for stem in images if stem in masks)
    return pairs, len(images), len(masks)


def components(mask, dilate):
    binary = mask > 127
    grown = ndimage.binary_dilation(binary, iterations=dilate) if dilate else binary
    labels, count = ndimage.label(grown)
    out = []
    for index, box in enumerate(ndimage.find_objects(labels), 1):
        if box is None:
            continue
        region = labels[box] == index
        if region.sum() < MIN_COMPONENT_PX:
            continue
        out.append((box, region))
    return out


def polygon(region, box, w, h, step=4):
    """Outer contour of a component as normalised points (simple boundary walk)."""
    ys, xs = np.nonzero(region)
    # Convex-ish envelope: per-row extremes, down then up (robust, no OpenCV needed).
    rows = sorted(set(ys.tolist()))[::step] or sorted(set(ys.tolist()))
    left = [(xs[ys == r].min() + box[1].start, r + box[0].start) for r in rows]
    right = [(xs[ys == r].max() + box[1].start, r + box[0].start) for r in rows][::-1]
    points = left + right
    return [v for x, y in points for v in (x / w, y / h)]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--src', required=True)
    parser.add_argument('--out', required=True)
    parser.add_argument('--size', type=int, default=1280)
    parser.add_argument('--seed', type=int, default=20261201)
    parser.add_argument('--dilate', type=int, default=6, help='merge nearby crack fragments into one box')
    args = parser.parse_args()
    src, out = Path(args.src), Path(args.out)
    pairs, n_images, n_masks = find_pairs(src)
    if not pairs:
        raise SystemExit(f'no image/mask pairs found ({n_images} images, {n_masks} masks)')
    order = list(range(len(pairs)))
    random.Random(args.seed).shuffle(order)
    n_test, n_val = round(.15 * len(pairs)), round(.15 * len(pairs))
    split_of = {}
    for rank, index in enumerate(order):
        split_of[pairs[index][0]] = 'test' if rank < n_test else 'val' if rank < n_test + n_val else 'train'
    stats = {s: dict(images=0, boxes=0, empty=0) for s in ('train', 'val', 'test')}
    for stem, image_path, mask_path in pairs:
        split = split_of[stem]
        with Image.open(image_path) as image, Image.open(mask_path) as mask:
            image = image.convert('RGB'); mask = mask.convert('L')
            scale = args.size / max(image.size)
            size = (round(image.width * scale), round(image.height * scale))
            image = image.resize(size, Image.BILINEAR); mask = mask.resize(size, Image.NEAREST)
        w, h = size
        for kind in ('images', 'labels_det', 'labels_seg'):
            (out / kind / split).mkdir(parents=True, exist_ok=True)
        image.save(out / 'images' / split / f'{stem}.jpg', quality=92)
        det, seg = [], []
        for box, region in components(np.asarray(mask), args.dilate):
            y0, y1, x0, x1 = box[0].start, box[0].stop, box[1].start, box[1].stop
            det.append(f'0 {(x0 + x1) / 2 / w:.6f} {(y0 + y1) / 2 / h:.6f} {(x1 - x0) / w:.6f} {(y1 - y0) / h:.6f}')
            poly = polygon(region, box, w, h)
            if len(poly) >= 6:
                seg.append('0 ' + ' '.join(f'{v:.6f}' for v in poly))
        (out / 'labels_det' / split / f'{stem}.txt').write_text('\n'.join(det) + ('\n' if det else ''))
        (out / 'labels_seg' / split / f'{stem}.txt').write_text('\n'.join(seg) + ('\n' if seg else ''))
        stats[split]['images'] += 1; stats[split]['boxes'] += len(det); stats[split]['empty'] += not det
    (out / 'split.json').write_text(json.dumps(dict(
        dataset='Özgenel 2019 Concrete Crack Segmentation Dataset, DOI 10.17632/jwsn7tfbrp.1, CC BY 4.0',
        seed=args.seed, size=args.size, dilate=args.dilate, min_component_px=MIN_COMPONENT_PX,
        pairs=len(pairs), images_found=n_images, masks_found=n_masks, stats=stats,
        split={k: v for k, v in sorted(split_of.items())},
        leakage_note='split by photo; no wall/building id in the dataset, so photos of one wall may span splits'),
        indent=1, ensure_ascii=False))
    print(json.dumps(stats))


if __name__ == '__main__':
    main()
