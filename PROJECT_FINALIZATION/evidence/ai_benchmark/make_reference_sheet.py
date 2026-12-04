#!/usr/bin/env python3
"""Reference sheet for few-shot prompting: one labelled crop per class, taken ONLY from the
train split (buildings B01-B08), never from dev (B09-B10) or test (B11-B16) images.
The source photographs are read, never modified."""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
EVAL = Path("/home/amine/Project/Autonomous-Drone-Inspection/rosbags/ai_eval_20261129/split")
CLASSES = ["crack", "leakage", "abscission", "corrosion", "bulge"]
LABELS = ["crack (fissure)", "leakage (infiltration)", "abscission (decollement)", "corrosion", "bulge (gonflement)"]  # ASCII: default font
best = {}
for lab in sorted((EVAL / "labels/train").glob("*.txt")):
    for row in (r.split() for r in lab.read_text().splitlines() if r.strip()):
        c, x, y, w, h = int(row[0]), *map(float, row[1:])
        if w * h > best.get(c, (0,))[0] and 0.05 < x < 0.95 and 0.1 < y < 0.9:
            best[c] = (w * h, lab.stem, x, y, w, h)
tiles = []
for c in range(5):
    _, stem, x, y, w, h = best[c]
    img = Image.open(EVAL / "images/train" / f"{stem}.jpg").convert("RGB")
    W, H = img.size
    side = max(w * W, h * H) * 1.8 + 40                   # defect plus surrounding wall
    cx, cy = x * W, y * H
    box = [int(max(0, cx - side / 2)), int(max(0, cy - side / 2)), int(min(W, cx + side / 2)), int(min(H, cy + side / 2))]
    crop = img.crop(box).resize((256, 256))
    d = ImageDraw.Draw(crop)
    bx = [(x * W - w * W / 2 - box[0]) * 256 / (box[2] - box[0]), (y * H - h * H / 2 - box[1]) * 256 / (box[3] - box[1]),
          (x * W + w * W / 2 - box[0]) * 256 / (box[2] - box[0]), (y * H + h * H / 2 - box[1]) * 256 / (box[3] - box[1])]
    d.rectangle(bx, outline=(255, 0, 0), width=3)
    tile = Image.new("RGB", (256, 290), "white"); tile.paste(crop, (0, 34))
    ImageDraw.Draw(tile).text((6, 8), LABELS[c], fill="black", font=ImageFont.load_default(size=18))
    tiles.append(tile); print(CLASSES[c], stem)
sheet = Image.new("RGB", (256 * 5 + 24, 300), "white")
for i, t in enumerate(tiles):
    sheet.paste(t, (4 + i * 260, 5))
sheet.save(Path(__file__).with_name("reference_sheet_v1.jpg"), quality=90)
