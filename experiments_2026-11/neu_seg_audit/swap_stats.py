"""Swap experiment: effect of copies = mean over halves of seen - unseen mIoU (defect classes), paired by seed. -> swap_stats.json"""
import os, json
import numpy as np
from scipy import stats
H = os.path.dirname(os.path.abspath(__file__)); out = {}
def g(a, m, s, h):
    p = os.path.join(H, "..", "runs", f"neuswap-{a}_{m}_s{s}.json")
    return json.load(open(p))["test"][h]["miou_defects"] if os.path.exists(p) else np.nan
for m in ["UNet", "MSBANetV2c", "DeepLabV3Plus", "SegFormerB1"]:
    E = []
    for s in (42, 100, 2026):
        seen = (g("A", m, s, "H1") + g("B", m, s, "H2")) / 2; un = (g("B", m, s, "H1") + g("A", m, s, "H2")) / 2
        if np.isfinite(seen + un): E.append((s, seen, un, g("A", m, s, "H1") - g("B", m, s, "H1"), g("B", m, s, "H2") - g("A", m, s, "H2")))
    if not E: continue
    e = np.array(E); d = e[:, 1] - e[:, 2]; p = float(stats.ttest_1samp(d, 0).pvalue) if len(d) > 1 else None
    out[m] = dict(seeds=e[:, 0].tolist(), seen=e[:, 1].tolist(), unseen=e[:, 2].tolist(), effect=d.tolist(), effect_mean=float(d.mean()), p=p, H1=e[:, 3].tolist(), H2=e[:, 4].tolist())
    print(f"{m:14s} n={len(d)} seen {e[:,1].mean():.2f} unseen {e[:,2].mean():.2f} effect {d.mean():+.2f} per seed {d.round(2)} p={p} | H1 {e[:,3].round(2)} H2 {e[:,4].round(2)}")
json.dump(out, open(os.path.join(H, "swap_stats.json"), "w"), indent=1)
