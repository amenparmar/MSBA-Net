"""Re-score the 24 stored swap models without test images whose surface overlaps, after a SHIFT (neu_shift_overlap.json), an image that
the 'unseen' arm trained on or validated on (base training, validation, or the copies of the other half). Overlap with a scene of the
same half is kept: only the 'seen' arm trained on it. Same image set for both arms. No training. Same statistics as swap_stats.py + Holm."""
import os, sys, json
sys.dont_write_bytecode = True
H = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.dirname(H))
import numpy as np, torch
from scipy import stats
import common as C, swap_exp
torch.cuda.set_per_process_memory_fraction(0.15)       # same scoring path as training (GPU, bf16: common.predict)
P = json.load(open(swap_exp.SP)); sc = json.load(open(os.path.join(H, "neu_scenes.json")))["scene"]
nb = {}
for a, b, *_ in json.load(open(os.path.join(H, "neu_shift_overlap.json")))["pairs"]:
    nb.setdefault(a, set()).add(b); nb.setdefault(b, set()).add(a)
sn = lambda k: {sc[i] for i in P[k]}
d = swap_exp.data("A"); keep = {}
for h, o in (("H1", "copies_H2"), ("H2", "copies_H1")):
    other = sn("base") | sn("val") | sn(o)
    keep[h] = torch.tensor([not (nb.get(sc[i], set()) & other) for i in P["test_" + h]])
print("clean test images", {h: int(k.sum()) for h, k in keep.items()}, "of 200 each", flush=True)
R = {}; out = {"n_clean": {h: int(k.sum()) for h, k in keep.items()}}
ms = ["UNet", "MSBANetV2c", "DeepLabV3Plus", "SegFormerB1"]
for m in ms:
    for s in (42, 100, 2026):
        for a in "AB":
            rid = f"neuswap-{a}_{m}_s{s}"; net = C.MODELS[m](4).to(C.DEV)
            net.load_state_dict(torch.load(os.path.join(C.RUNS, rid + ".pth"), map_location="cpu")); net.eval()
            st = json.load(open(os.path.join(C.RUNS, rid + ".json")))["test"]
            for h in ("H1", "H2"):
                p = C.predict(net, d[h]["image"], 4, 8)
                f = lambda q: C.multiclass_metrics(p[q], d[h]["mask"][q])["miou_defects"]
                full = f(torch.ones(200, dtype=torch.bool)); assert abs(full - st[h]["miou_defects"]) < 0.05, (rid, h, full, st[h]["miou_defects"])
                R[a, m, s, h] = (full, f(keep[h]))
print("all 24 models reproduce their stored scores (tolerance 0.05)", flush=True)
for z, nm in ((0, "all"), (1, "clean")):
    rows = {}
    for m in ms:
        g = lambda a, s, h: R[a, m, s, h][z]
        e = np.array([[(g("A", s, "H1") + g("B", s, "H2")) / 2, (g("B", s, "H1") + g("A", s, "H2")) / 2, g("A", s, "H1") - g("B", s, "H1"), g("B", s, "H2") - g("A", s, "H2")] for s in (42, 100, 2026)])
        x = e[:, 0] - e[:, 1]; rows[m] = dict(seen=e[:, 0].tolist(), unseen=e[:, 1].tolist(), effect=x.tolist(), mean=float(x.mean()), p=float(stats.ttest_1samp(x, 0).pvalue), H1=e[:, 2].tolist(), H2=e[:, 3].tolist())
    run = 0
    for i, m in enumerate(sorted(ms, key=lambda m: rows[m]["p"])): run = max(run, min(1, rows[m]["p"] * (4 - i))); rows[m]["p_holm"] = run
    out[nm] = rows
    for m, r in rows.items(): print(f"{nm:5s} {m:14s} seen {np.mean(r['seen']):.2f} unseen {np.mean(r['unseen']):.2f} effect {r['mean']:+.2f} {np.round(r['effect'], 2)} p={r['p']:.4f} holm={r['p_holm']:.4f} positive {sum(v > 0 for v in r['H1'] + r['H2'])}/6")
json.dump(out, open(os.path.join(H, "swap_clean_eval.json"), "w"), indent=1)
