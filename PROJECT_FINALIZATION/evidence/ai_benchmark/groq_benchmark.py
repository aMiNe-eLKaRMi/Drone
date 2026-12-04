#!/usr/bin/env python3
"""Groq vision benchmark on images with VERIFIED references (no model output used as truth).

Sets (fixed seed, written to manifest.json with SHA-256):
* dev   : simulated Saada photos, buildings B09-B10 (validation split), prompt tuning ONLY;
* sim   : simulated Saada photos, buildings B11-B16 (held-out test split of 04_AI_EVALUATION),
          references = Blender ray-cast boxes (>=50 % visible, >=6 px); "ambiguous" classes
          (15-50 % visible) are excluded from scoring for that image;
* real  : Özgenel 2019 real concrete patches (CC BY 4.0), binary crack / no crack.

The analysis goes through AppDrone's own engine (``AnalysisEngine.analyze_bytes``) with
a dedicated SQLite file for usage accounting. Every call is checkpointed to
results_<set>_<mode>.jsonl; a rerun skips what is done. Quota errors stop the run
cleanly (never retried in a loop, never recorded as "no defect").
"""
import argparse, hashlib, json, os, random, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = Path("/home/amine/Project")
EVAL = ROOT / "Autonomous-Drone-Inspection/rosbags/ai_eval_20261129"
REAL = ROOT / "ai_evaluation/datasets/ozgenel_concrete_crack_v2/extracted"
CLASSES = ["crack", "leakage", "abscission", "corrosion", "bulge"]
os.environ.setdefault("DATABASE_URL", f"sqlite:///{HERE / 'usage.db'}")
os.environ.setdefault("STORAGE_PATH", str(HERE / "storage"))
sys.path.insert(0, str(ROOT / "AppDrone/backend"))

from app.database import Base, engine as db_engine, SessionLocal  # noqa: E402
from app.ai.service import AnalysisEngine  # noqa: E402
from app.ai.provider import ProviderError, RateLimited, AuthenticationFailed  # noqa: E402
from app.ai import prompt  # noqa: E402


def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def labels(split, name):
    f = EVAL / "split/labels" / split / (name[:-4] + ".txt")
    rows = [l.split() for l in f.read_text().splitlines() if l.strip()] if f.exists() else []
    return [{"class_name": CLASSES[int(r[0])], "bbox": {"x": float(r[1]) - float(r[3]) / 2, "y": float(r[2]) - float(r[4]) / 2,
             "w": float(r[3]), "h": float(r[4])}} for r in rows]


def ambiguous():
    amb = json.loads((EVAL / "dataset/ambiguous.json").read_text())
    return {k: sorted({CLASSES[b["class_id"]] for b in v}) for k, v in amb.items()}


def build_manifest(seed=20261204):
    rnd = random.Random(seed); amb = ambiguous(); sets = {}
    for set_name, split, per_class, empties, amb_only in (("dev", "val", 2, 3, 1), ("sim", "test", 12, 25, 8)):
        imgs = sorted(os.listdir(EVAL / "split/images" / split)); chosen = []
        by_class = {c: [i for i in imgs if c in {b["class_name"] for b in labels(split, i)}] for c in CLASSES}
        for c in CLASSES:
            pool = [i for i in by_class[c] if i not in chosen]; rnd.shuffle(pool); chosen += pool[:per_class]
        empty = [i for i in imgs if not labels(split, i) and i not in amb]; rnd.shuffle(empty); chosen += empty[:empties]
        only_amb = [i for i in imgs if not labels(split, i) and i in amb]; rnd.shuffle(only_amb); chosen += only_amb[:amb_only]
        sets[set_name] = [{"image": str(EVAL / "split/images" / split / i), "name": i, "gt": labels(split, i),
                           "ambiguous": amb.get(i, []), "sha256": sha(EVAL / "split/images" / split / i)} for i in chosen]
    pos = sorted(os.listdir(REAL / "Positive")); neg = sorted(os.listdir(REAL / "Negative"))
    rnd.shuffle(pos); rnd.shuffle(neg)
    sets["real"] = ([{"image": str(REAL / "Positive" / f), "name": "P_" + f, "gt": [{"class_name": "crack", "bbox": None}],
                      "ambiguous": [], "sha256": sha(REAL / "Positive" / f)} for f in pos[:30]] +
                    [{"image": str(REAL / "Negative" / f), "name": "N_" + f, "gt": [], "ambiguous": [],
                      "sha256": sha(REAL / "Negative" / f)} for f in neg[:30]])
    return {"seed": seed, "sets": sets}


def run(set_name, mode, limit, max_requests, every=1, patience_h=0.1):
    patience_s, waited = patience_h * 3600, 0.0
    manifest = json.loads((HERE / "manifest.json").read_text())
    from app.config import settings
    effort = f"_r-{settings.groq_reasoning_effort}" if settings.groq_reasoning_effort else ""
    sample = f"_every{every}" if every > 1 else ""
    effort += "_ref" if settings.groq_reference_sheet_path else ""
    out = HERE / f"results_{set_name}_{mode}_{prompt.PROMPT_VERSION}{effort}{sample}.jsonl"
    done = {json.loads(l)["name"] for l in out.read_text().splitlines()} if out.exists() else set()
    Base.metadata.create_all(db_engine)
    eng = AnalysisEngine(session_factory=SessionLocal)
    sent = 0
    for item in manifest["sets"][set_name][::every][:limit]:
        if item["name"] in done:
            continue
        if sent >= max_requests:
            print("budget reached"); break
        started = time.time(); record = {"name": item["name"], "mode": mode, "model": eng._variant(),
                                         "prompt_version": prompt.PROMPT_VERSION}
        waits, stop = 0, False
        while True:
            try:
                answer, stats = eng.analyze_bytes(Path(item["image"]).read_bytes(), mode)
                record |= {"ok": True, "answer": answer.model_dump(), "stats": stats}
                sent += stats["requests"]
            except RateLimited as exc:
                # Respect the provider: wait at least what it asks, never retry sooner.
                # Long waits (daily token window) are allowed up to --patience hours in total.
                waits += 1
                delay = (exc.retry_after_s or 30) + 5
                if waited + delay > patience_s or waits > 200:
                    print(f"quota: {exc} — stopping cleanly (patience exhausted)"); stop = True
                else:
                    if delay > 120:
                        print(f"{time.strftime('%H:%M:%S')} waiting {int(delay)} s for the provider quota", flush=True)
                    time.sleep(delay); waited += delay; continue
            except AuthenticationFailed as exc:
                print(f"auth failed: {exc}"); stop = True
            except ProviderError as exc:  # recorded as an error, never as "no defect"
                record |= {"ok": False, "error_code": exc.code, "error": str(exc)}; sent += 1
            break
        if stop:
            break
        record["wall_s"] = round(time.time() - started, 2)
        with out.open("a") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
        print(item["name"], record.get("answer", {}).get("status", record.get("error_code")), flush=True)
    print(f"requests sent this run: {sent}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=["manifest", "run"])
    ap.add_argument("--set", default="dev"); ap.add_argument("--mode", default="standard")
    ap.add_argument("--limit", type=int, default=10**6); ap.add_argument("--max-requests", type=int, default=50)
    ap.add_argument("--every", type=int, default=1, help="deterministic class-spread sample: every K-th item")
    ap.add_argument("--patience", type=float, default=0.1, help="hours one run may wait for the provider quota")
    a = ap.parse_args()
    if a.command == "manifest":
        m = build_manifest(); (HERE / "manifest.json").write_text(json.dumps(m, indent=1, ensure_ascii=False))
        print({k: len(v) for k, v in m["sets"].items()})
    else:
        run(a.set, a.mode, a.limit, a.max_requests, a.every, a.patience)
