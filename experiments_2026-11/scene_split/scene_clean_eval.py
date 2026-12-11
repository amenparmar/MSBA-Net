"""Re-score the 10 stored scene-split models (v3, U-Net R34; 5 seeds) without the test images whose surface overlaps a training or
validation image after a shift (neu_shift_overlap.json). No training. Check: full-test mIoU must reproduce the stored value."""
import os, sys, json
sys.dont_write_bytecode = True
H = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.dirname(H))
import numpy as np, torch
from scipy import stats
import common as C
torch.cuda.set_per_process_memory_fraction(0.15)       # same scoring path as training (GPU, bf16: common.predict)
S = json.load(open(os.path.join(H, "neu_scenes.json"))); O = json.load(open(os.path.join(H, "neu_shift_overlap.json")))
sc = S["scene"]; ix = S["split_scene"]["test"]; part = {sc[i]: p for p, v in S["split_scene"].items() for i in v}
bad = set()
for a, b, *_ in O["pairs"]:
    if (part[a] == "test") != (part[b] == "test"): bad.add(a if part[a] == "test" else b)
d = torch.load(os.path.join(C.CACHE, "neusplit_scene.pt"))["test"]
clean = torch.tensor([sc[i] not in bad for i in ix]); print("clean test images", int(clean.sum()), "of", len(ix), flush=True)
out = {"n_clean": int(clean.sum()), "n_overlap": int((~clean).sum()), "full": {}, "clean": {}, "overlap": {}}
for m in ("MSBANetV3width", "UNetR34"):
    for s in (42, 100, 2026, 7, 123):
        rid = f"neusplit-scene_{m}_s{s}_e100"; net = C.MODELS[m](4).to(C.DEV)
        net.load_state_dict(torch.load(os.path.join(C.RUNS, rid + ".pth"), map_location="cpu")); net.eval()
        p = C.predict(net, d["image"], 4, 8)
        f = lambda q: C.multiclass_metrics(p[q], d["mask"][q])["miou_defects"]
        r = {"full": f(torch.ones(840, dtype=torch.bool)), "clean": f(clean), "overlap": f(~clean)}
        st = json.load(open(os.path.join(C.RUNS, rid + ".json")))["test"]["test"]["miou_defects"]
        for k in r: out[k].setdefault(m, []).append(r[k])
        print(rid, {k: round(v, 2) for k, v in r.items()}, f"stored {st:.2f}", flush=True); assert abs(r["full"] - st) < 0.05
for k in ("full", "clean", "overlap"):
    a, b = (np.array(out[k][m]) for m in ("MSBANetV3width", "UNetR34")); x = a - b; ci = stats.t.interval(.95, 4, x.mean(), stats.sem(x))
    out[k + "_diff"] = {"diffs": x.tolist(), "mean": x.mean(), "ci95": ci, "p": stats.ttest_rel(a, b).pvalue}
    print(f"{k:8s} v3 {a.mean():.2f}+-{a.std(ddof=1):.2f} U-Net {b.mean():.2f}+-{b.std(ddof=1):.2f} diff {x.mean():+.2f} CI {ci[0]:.2f}..{ci[1]:.2f} p={out[k + '_diff']['p']:.4f} {x.round(2)}")
json.dump(out, open(os.path.join(H, "scene_clean_eval.json"), "w"), indent=1, default=float)
