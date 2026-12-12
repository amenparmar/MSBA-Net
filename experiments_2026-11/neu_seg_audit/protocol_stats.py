"""Protocol study, analysis fixed before the runs. Each effect = (changed protocol) - (base), paired by seed, per model;
mean, SD, paired t-test p, Holm over the tested effects (both models). Choosing the
checkpoint on the test set (never negative by construction) and counting background are descriptive: no test. Scores: mean IoU over the three defect classes on the
official test images. Writes protocol_stats.json."""
import os, sys, json
import numpy as np
from scipy import stats
from protocol_exp import CONFIGS, MODELS, SEEDS, rid_of, OUT, HERE


def miou(cm, bg=False):
    cm = np.array(cm, float); tp = np.diag(cm); iou = 100 * tp / np.maximum(cm.sum(0) + cm.sum(1) - tp, 1)
    return float(iou.mean() if bg else iou[1:].mean())


def scores(m, c, s):
    p = os.path.join(OUT, rid_of(m, c, s) + ".json")
    if not os.path.exists(p): return None
    d = json.load(open(p)); e = d["cm_per_epoch"]
    if len(e) < d["epochs"]: return None
    v = [miou(x["val"]) for x in e]; t = [miou(x["test"]) for x in e]; b = int(np.argmax(v))
    return {"best_val": t[b], "last": t[-1], "best_test": max(t), "with_background": miou(e[b]["test"], True),
            "best_val_epoch": b + 1, "best_test_epoch": int(np.argmax(t)) + 1}


S = {(m, c, s): scores(m, c, s) for m in MODELS for c in CONFIGS for s in SEEDS}
miss = [rid_of(*k) for k, v in S.items() if v is None]
rows = []
for m in MODELS:
    eff = {c: [(S[m, c, s], S[m, "base", s], "best_val") for s in SEEDS] for c in CONFIGS if c != "base"}
    eff.update({f"checkpoint: {k}" if k != "with_background" else "background counted":
                [(S[m, "base", s], S[m, "base", s], k) for s in SEEDS] for k in ("last", "best_test", "with_background")})
    for name, tr in eff.items():
        d = [a[k] - b["best_val"] for a, b, k in tr if a and b]
        if len(d) < 2: continue
        rows.append({"model": m, "effect": name, "n": len(d), "diffs": d, "mean": float(np.mean(d)), "sd": float(np.std(d, ddof=1)),
                     "p": None if name in ("checkpoint: best_test", "background counted") else
                     float(stats.ttest_1samp(d, 0).pvalue) if np.std(d) > 0 else 1.0, "p_holm": None})
run = 0.0; tested = [r for r in rows if r["p"] is not None]
for i, r in enumerate(sorted(tested, key=lambda r: r["p"])):
    run = max(run, min(1.0, r["p"] * (len(tested) - i))); r["p_holm"] = run
json.dump({"missing": miss, "scores": {rid_of(*k): v for k, v in S.items()}, "effects": rows}, open(os.path.join(HERE, "protocol_stats.json"), "w"), indent=1)
print("missing runs:", miss or "none")
for m in MODELS:
    b = [S[m, "base", s]["best_val"] for s in SEEDS if S[m, "base", s]]
    if b: print(f"{m} base: {np.mean(b):.2f} (n={len(b)})")
for r in rows: print(f"{r['model']:14s} {r['effect']:24s} {r['mean']:+.2f} +- {r['sd']:.2f}  n={r['n']}" +
                   (f"  p={r['p']:.4f} holm={r['p_holm']:.4f}" if r["p"] is not None else "  (descriptive)"))
