"""MSBA-Net v3 vs pretrained U-Net, scene split (no shared scenes) and official split, 5 paired seeds, 100 epochs."""
import json, os, glob
import numpy as np
from scipy import stats
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "runs"); out = {}
for sp, pre in (("scene", "neusplit-scene_"), ("official", "neu_")):
    g = {}
    for m in ("MSBANetV3width", "UNetR34"):
        g[m] = [json.load(open(os.path.join(R, f"{pre}{m}_s{s}_e100.json"))) for s in (42, 100, 2026, 7, 123)]
    v = {m: np.array([d["test"]["test"]["miou_defects"] for d in x]) for m, x in g.items()}
    d = v["MSBANetV3width"] - v["UNetR34"]; ci = stats.t.interval(0.95, 4, d.mean(), stats.sem(d))
    out[sp] = {**{m: x.tolist() for m, x in v.items()}, "diff": d.tolist(), "mean_diff": d.mean(), "ci95": ci, "p": stats.ttest_rel(*v.values()).pvalue,
               "best_epochs": {m: [q["best_epoch"] for q in x] for m, x in g.items()},
               "per_class_diff": (np.mean([q["test"]["test"]["iou_per_class"] for q in g["MSBANetV3width"]], 0) - np.mean([q["test"]["test"]["iou_per_class"] for q in g["UNetR34"]], 0)).tolist()}
    print(sp, {m: f"{x.mean():.2f}+-{x.std(ddof=1):.2f}" for m, x in v.items()}, "diffs", d.round(2), f"mean {d.mean():+.2f} CI {ci[0]:.2f}..{ci[1]:.2f} p={out[sp]['p']:.4f}", out[sp]["best_epochs"], "per class", np.round(out[sp]["per_class_diff"], 2))
json.dump(out, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "v3_scene_stats.json"), "w"), indent=1, default=float)
