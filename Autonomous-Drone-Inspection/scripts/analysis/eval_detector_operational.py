#!/usr/bin/env python3
"""Operational detector metrics at a fixed confidence (the in-flight setting).

Ground truth: YOLO labels projected from the Blender defect geometry with
ray-cast visibility (>= 50 % visible). Partially visible defects (15-50 %) are
"ambiguous": a prediction matching one is neither TP nor FP. Matching is
greedy by confidence, same class, IoU >= 0.5. Outputs JSON with overall and
per-class P/R/F1, false positives per image, confusion (class-agnostic hits
with the wrong class), and recall per camera-distance band.
"""
import argparse, json, os, collections

def iou(a, b):
    ix = max(0, min(a[2], b[2]) - max(a[0], b[0])); iy = max(0, min(a[3], b[3]) - max(a[1], b[1])); i = ix * iy
    return i / ((a[2]-a[0])*(a[3]-a[1]) + (b[2]-b[0])*(b[3]-b[1]) - i + 1e-9)

def evaluate(preds, labels_dir, ambiguous, distances, conf, names, W=1280, H=720):
    tp = collections.Counter(); fp = collections.Counter(); fn = collections.Counter(); wrong = collections.Counter()
    band = collections.defaultdict(lambda: [0, 0]); fp_images = 0; amb_hits = 0
    for name, ps in preds.items():
        gts = []
        for l in open(os.path.join(labels_dir, name[:-4] + '.txt')).read().split('\n'):
            if l.strip():
                c, x, y, w, h = map(float, l.split())
                gts.append([(x-w/2)*W, (y-h/2)*H, (x+w/2)*W, (y+h/2)*H, int(c)])
        amb = [g['bbox'] + [g['class_id']] for g in ambiguous.get(name, [])]
        used = set(); image_fp = 0
        for p in sorted((p for p in ps if p[4] >= conf), key=lambda p: -p[4]):
            best, bi = 0, None
            for i, g in enumerate(gts):
                if i not in used and g[4] == p[5] and iou(p, g) > best: best, bi = iou(p, g), i
            if best >= .5:
                used.add(bi); tp[p[5]] += 1; continue
            if any(iou(p, g) >= .5 for g in amb): amb_hits += 1; continue
            if any(iou(p, g) >= .5 for g in gts): wrong[(names[p[5]], names[[g for g in gts if iou(p, g) >= .5][0][4]])] += 1
            fp[p[5]] += 1; image_fp += 1
        fp_images += image_fp > 0
        for i, g in enumerate(gts):
            d = distances.get((name, i))
            key = 'near(<8m)' if d is not None and d < 8 else 'far(>=8m)' if d is not None else 'unknown'
            band[key][1] += 1
            if i in used: band[key][0] += 1
            else: fn[g[4]] += 1
    def prf(t, f, n):
        p = t/(t+f) if t+f else 0.; r = t/(t+n) if t+n else 0.
        return dict(tp=t, fp=f, fn=n, precision=round(p, 3), recall=round(r, 3), f1=round(2*p*r/(p+r), 3) if p+r else 0.)
    T, F, N = sum(tp.values()), sum(fp.values()), sum(fn.values())
    return dict(conf=conf, overall=prf(T, F, N), per_class={names[c]: prf(tp[c], fp[c], fn[c]) for c in range(len(names))},
                images=len(preds), images_with_false_positive=fp_images, false_positives_per_image=round(F/len(preds), 4),
                ambiguous_matches_ignored=amb_hits, wrong_class_on_true_defect={f'{a}->{b}': n for (a, b), n in wrong.items()},
                recall_by_distance={k: dict(found=v[0], total=v[1], recall=round(v[0]/v[1], 3) if v[1] else None) for k, v in band.items()})

def main():
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument('preds'); a.add_argument('labels_dir'); a.add_argument('gt_json'); a.add_argument('ambiguous_json')
    a.add_argument('--conf', type=float, nargs='+', default=[.25, .5])
    args = a.parse_args()
    names = ['crack', 'leakage', 'abscission', 'corrosion', 'bulge']
    preds = json.load(open(args.preds)); amb = json.load(open(args.ambiguous_json))
    # distance of each labelled box, in label order (visible >= 0.5 only)
    distances = {}
    for o in json.load(open(args.gt_json)):
        vis = [g for g in o['gt'] if g['visible_fraction'] >= .5]
        for i, g in enumerate(vis): distances[(o['photo'], i)] = g['distance']
    print(json.dumps([evaluate(preds, args.labels_dir, amb, distances, c, names) for c in args.conf], indent=1))

if __name__ == '__main__':
    main()
