"""Severstal (2026-11-21): pretrained MSBA-Net vs the same-encoder pretrained U-Net, seeds 42, 100, 2026, paired t-tests.
Reads runs/sev_*.json only; writes severstal_stats.json."""
import os, sys, json
sys.dont_write_bytecode = True
import numpy as np
from scipy import stats

H = os.path.dirname(os.path.abspath(__file__))
SEEDS = [42, 100, 2026, 7, 123]
run = lambda m, s: json.load(open(os.path.join(H, "runs", f"sev_{m}_s{s}.json")))
R = {w: [run(m, s) for s in SEEDS] for w, m in (("msba", "MSBANetR34"), ("unet", "UNetR34"))}
ms = lambda x: {"mean": float(np.mean(x)), "sd": float(np.std(x, ddof=1)), "values": [float(v) for v in x]}
pair = lambda a, b: {"diff": float(np.mean(np.array(a) - np.array(b))), "p": float(stats.ttest_rel(a, b).pvalue)}
out = {"seeds": SEEDS, "protocol": "70/10/20 split (seed 0), 256x256 defect-centred training crops, 30 epochs, full 256x1600 test images"}
metrics = {"miou": lambda t: t["miou_defects"], "mdice": lambda t: t["mdice_defects"], "kaggle_dice": lambda t: t["kaggle_mean_dice"]}
for c in range(1, 5):
    metrics[f"iou_class{c}"] = (lambda c: lambda t: t["iou_per_class"][c])(c)
BN = R["msba"][0]["test"]["test"]["components"]["bins"]
for b, name in enumerate(BN):
    metrics[f"recall_{name}"] = (lambda b: lambda t: t["components"]["recall_all_classes"][b])(b)
for k, f in metrics.items():
    a = [f(r["test"]["test"]) for r in R["msba"]]; u = [f(r["test"]["test"]) for r in R["unet"]]
    out[k] = {"msba": ms(a), "unet": ms(u), "test": pair(a, u)}
tot = np.array(R["msba"][0]["test"]["test"]["components"]["total"])
out["components_total_per_bin"] = dict(zip(BN, tot.sum(0).tolist()))
out["test_components_per_class"] = tot.sum(1).tolist()
out["best_epoch"] = {w: [r["best_epoch"] for r in R[w]] for w in R}
json.dump(out, open(os.path.join(H, "severstal_stats.json"), "w"), indent=1)
for k, v in out.items():
    if isinstance(v, dict) and isinstance(v.get("msba"), dict):
        print(f"{k:18s} MSBA {v['msba']['mean']:6.2f}±{v['msba']['sd']:5.2f} | U-Net {v['unet']['mean']:6.2f}±{v['unet']['sd']:5.2f} | "
              f"diff {v['test']['diff']:+6.2f} p={v['test']['p']:.3f}")
    else:
        print(k, v)
