#!/usr/bin/env python3
"""Error analysis of the defect detector on the held-out Saada split (phase 9).

Same matching as eval_detector_operational.py (greedy by confidence, same
class, IoU >= 0.5, ambiguous 15-50 % visible defects ignored). Breaks down
recall by class x distance band x apparent box size, and classifies every
false positive: wrong class on a true defect, duplicate/poor localisation of
a matched defect, ambiguous region, or background. Light is fixed in this
simulation (one sun), so no lighting breakdown is possible from these data.

Usage: analyze_detector_errors.py PREDS.json LABELS_DIR GT_BOXES.json AMBIGUOUS.json [--conf 0.5]
"""
import argparse, collections, json, os

NAMES = ['crack', 'leakage', 'abscission', 'corrosion', 'bulge']
W, H = 1280, 720
DIST = [(0, 4), (4, 6), (6, 8), (8, 12), (12, 1e9)]
SIZE = [(0, 24), (24, 48), (48, 96), (96, 1e9)]   # sqrt(box area) in px


def iou(a, b):
    ix = max(0, min(a[2], b[2]) - max(a[0], b[0])); iy = max(0, min(a[3], b[3]) - max(a[1], b[1])); i = ix * iy
    return i / ((a[2]-a[0])*(a[3]-a[1]) + (b[2]-b[0])*(b[3]-b[1]) - i + 1e-9)


def band(v, bands):
    for lo, hi in bands:
        if lo <= v < hi:
            return f'{lo}-{hi if hi < 1e9 else "+"}'
    return '?'


def analyse(preds, labels_dir, gt_json, ambiguous, conf):
    distances = {}
    for o in gt_json:
        for i, g in enumerate(x for x in o['gt'] if x['visible_fraction'] >= .5):
            distances[(o['photo'], i)] = g['distance']
    recall = collections.defaultdict(lambda: [0, 0])
    fp_kind = collections.Counter(); fp_class = collections.Counter(); fp_conf = []
    missed = []
    for name, ps in preds.items():
        gts = []
        for line in open(os.path.join(labels_dir, name[:-4] + '.txt')).read().split('\n'):
            if line.strip():
                c, x, y, w, h = map(float, line.split())
                gts.append([(x-w/2)*W, (y-h/2)*H, (x+w/2)*W, (y+h/2)*H, int(c)])
        amb = [g['bbox'] for g in ambiguous.get(name, [])]
        used = set()
        for p in sorted((p for p in ps if p[4] >= conf), key=lambda p: -p[4]):
            best, bi = 0, None
            for i, g in enumerate(gts):
                if i not in used and g[4] == p[5] and iou(p, g) > best:
                    best, bi = iou(p, g), i
            if best >= .5:
                used.add(bi); continue
            if any(iou(p, a) >= .5 for a in amb):
                continue
            overlap = max((iou(p, g) for g in gts), default=0)
            same = max((iou(p, g) for g in gts if g[4] == p[5]), default=0)
            kind = ('wrong_class_on_true_defect' if overlap >= .5 else
                    'poor_localisation_or_duplicate' if same >= .1 else
                    'touches_ambiguous_defect' if any(iou(p, a) >= .1 for a in amb) else 'background')
            fp_kind[kind] += 1; fp_class[NAMES[p[5]]] += 1; fp_conf.append(round(p[4], 2))
        for i, g in enumerate(gts):
            d = distances.get((name, i))
            side = ((g[2]-g[0])*(g[3]-g[1])) ** .5
            for key in (('class', NAMES[g[4]]), ('distance_m', band(d, DIST) if d is not None else 'unknown'),
                        ('size_px', band(side, SIZE)), ('class_x_distance', f'{NAMES[g[4]]}|{band(d, DIST) if d is not None else "?"}')):
                recall[key][1] += 1
                if i in used:
                    recall[key][0] += 1
            if i not in used:
                missed.append(dict(photo=name, cls=NAMES[g[4]], distance_m=round(d, 2) if d is not None else None,
                                   size_px=round(side, 1)))
    table = collections.defaultdict(dict)
    for (axis, value), (found, total) in sorted(recall.items()):
        table[axis][value] = dict(found=found, total=total, recall=round(found/total, 3) if total else None)
    return dict(conf=conf, recall=table, false_positives=dict(by_kind=dict(fp_kind), by_class=dict(fp_class),
                total=sum(fp_kind.values()), confidences=sorted(fp_conf)), missed=missed)


def main():
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument('preds'); a.add_argument('labels_dir'); a.add_argument('gt_json'); a.add_argument('ambiguous_json')
    a.add_argument('--conf', type=float, default=.5)
    args = a.parse_args()
    print(json.dumps(analyse(json.load(open(args.preds)), args.labels_dir, json.load(open(args.gt_json)),
                             json.load(open(args.ambiguous_json)), args.conf), indent=1))


if __name__ == '__main__':
    main()
