"""Final statistics for MSBA-Net v3 (validation-selected variant MSBANetV3width) against the current pretrained
MSBA-Net (MSBANetR34) and the same-encoder pretrained U-Net (UNetR34); 5 seeds, paired t-tests over seeds,
Holm correction over the three datasets for each pair of models. Reads runs/*.json only; writes v3_stats.json."""
import os, sys, json
sys.dont_write_bytecode = True
import numpy as np
from scipy import stats

H = os.path.dirname(os.path.abspath(__file__))
S5 = [42, 100, 2026, 7, 123]
M = {"v3": "MSBANetV3width", "msba": "MSBANetR34", "unet": "UNetR34"}
R = lambda rid: json.load(open(os.path.join(H, "runs", rid + ".json")))
RID = {"neu": lambda m, s: f"neu_{m}_s{s}_e100", "ksdd2": lambda m, s: f"ksdd2_{m}_s{s}", "sev": lambda m, s: f"sev_{m}_s{s}"}
MET = {"neu": lambda t: t["miou_defects"], "ksdd2": lambda t: t["iou"], "sev": lambda t: t["miou_defects"]}
ms = lambda x: {"mean": float(np.mean(x)), "sd": float(np.std(x, ddof=1)), "values": [float(v) for v in x]}


def holm(ps):
    o = np.argsort(ps); adj = np.empty(len(ps)); run = 0.0
    for i, k in enumerate(o):
        run = max(run, min(1.0, (len(ps) - i) * ps[k])); adj[k] = run
    return adj.tolist()


out = {"seeds": S5, "models": M, "datasets": {}}
vals = {}
for d in ("neu", "ksdd2", "sev"):
    vals[d] = {w: [MET[d](R(RID[d](m, s))["test"]["test"]) for s in S5] for w, m in M.items()}
    out["datasets"][d] = {w: ms(v) for w, v in vals[d].items()}
for a, b in (("v3", "unet"), ("v3", "msba"), ("msba", "unet")):
    ps = [float(stats.ttest_rel(vals[d][a], vals[d][b]).pvalue) for d in ("neu", "ksdd2", "sev")]
    adj = holm(ps)
    out[f"{a}_vs_{b}"] = {d: {"diff": float(np.mean(np.array(vals[d][a]) - np.array(vals[d][b]))), "p": p, "p_holm": ph}
                          for d, p, ph in zip(("neu", "ksdd2", "sev"), ps, adj)}
# per-class NEU-Seg and KolektorSDD2 size bins (v3 against the U-Net)
for k, name in ((1, "inclusion"), (2, "patches"), (3, "scratches")):
    a = [R(RID["neu"](M["v3"], s))["test"]["test"]["iou_per_class"][k] for s in S5]
    u = [R(RID["neu"](M["unet"], s))["test"]["test"]["iou_per_class"][k] for s in S5]
    out[f"neu_{name}"] = {"v3": ms(a), "unet": ms(u), "diff": float(np.mean(np.array(a) - np.array(u))), "p": float(stats.ttest_rel(a, u).pvalue)}
for bi, name in enumerate(["<=256", "257-1024", "1025-4096", ">4096"]):
    f = lambda m: [(lambda c: c["found"][bi] / max(c["total"][bi], 1) * 100)(R(RID["ksdd2"](m, s))["test"]["test"]["components"]) for s in S5]
    a, u, o_ = f(M["v3"]), f(M["unet"]), f(M["msba"])
    out[f"ks_recall_{name}"] = {"v3": ms(a), "unet": ms(u), "msba": ms(o_), "v3_vs_unet": {"diff": float(np.mean(np.array(a) - np.array(u))), "p": float(stats.ttest_rel(a, u).pvalue)}}
json.dump(out, open(os.path.join(H, "v3_stats.json"), "w"), indent=1)
f2 = lambda x: f"{x['mean']:.2f}±{x['sd']:.2f}"
for d in ("neu", "ksdd2", "sev"):
    D = out["datasets"][d]
    print(f"{d:6s} v3 {f2(D['v3'])} | current {f2(D['msba'])} | U-Net {f2(D['unet'])}")
for k in ("v3_vs_unet", "v3_vs_msba", "msba_vs_unet"):
    print(k, {d: f"{v['diff']:+.2f} (p={v['p']:.3f}, holm {v['p_holm']:.3f})" for d, v in out[k].items()})
for k in ("neu_inclusion", "neu_patches", "neu_scratches"):
    print(k, f"v3 {f2(out[k]['v3'])} U-Net {f2(out[k]['unet'])} diff {out[k]['diff']:+.2f} p={out[k]['p']:.3f}")
for n in ("<=256", "257-1024", "1025-4096", ">4096"):
    o_ = out[f"ks_recall_{n}"]
    print(f"ks {n:10s} v3 {f2(o_['v3'])} current {f2(o_['msba'])} U-Net {f2(o_['unet'])} | v3-U {o_['v3_vs_unet']['diff']:+.2f} p={o_['v3_vs_unet']['p']:.3f}")
