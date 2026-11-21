"""Why does MSBA-Net (pretrained) beat the pretrained U-Net on NEU-Seg but lose on KolektorSDD2? (2026-11-20)
Uses only stored run results (runs/*.json): per-class IoU (NEU-Seg), pixel precision/recall, component recall by
size, false components, image-level detection (KolektorSDD2), and training stability (validation collapses).
Writes why_analysis.json."""
import os, sys, json
sys.dont_write_bytecode = True
import numpy as np
from scipy import stats

H = os.path.dirname(os.path.abspath(__file__))
run = lambda rid: json.load(open(os.path.join(H, "runs", rid + ".json")))
S5 = [42, 100, 2026, 7, 123]
ms = lambda x: {"mean": float(np.mean(x)), "sd": float(np.std(x, ddof=1))}
pair = lambda a, b: {"diff": float(np.mean(np.array(a) - np.array(b))), "p": float(stats.ttest_rel(a, b).pvalue)}
out = {}
# ---------------- NEU-Seg: per class (1 inclusion, 2 patches, 3 scratches)
NEU = {"msba": [run(f"neu_MSBANetR34_s{s}_e100") for s in S5], "unet": [run(f"neu_UNetR34_s{s}_e100") for s in S5]}
for k, name in ((1, "inclusion"), (2, "patches"), (3, "scratches")):
    a = [r["test"]["test"]["iou_per_class"][k] for r in NEU["msba"]]; b = [r["test"]["test"]["iou_per_class"][k] for r in NEU["unet"]]
    out[f"neu_{name}"] = {"msba": ms(a), "unet": ms(b), "test": pair(a, b)}
import common                                                # defect geometry of the NEU-Seg test masks, per class
from scipy import ndimage
M = common.neu_split("test")["mask"].numpy()
for k, name in ((1, "inclusion"), (2, "patches"), (3, "scratches")):
    areas, widths, cov = [], [], []
    for m in M:
        b = m == k
        if not b.any():
            continue
        cov.append(b.mean() * 100)
        lab, n = ndimage.label(b)
        for c in range(1, n + 1):
            cc = lab == c; a = int(cc.sum()); areas.append(a)
            widths.append(2 * float(ndimage.distance_transform_edt(cc).max()))   # max inscribed diameter (px)
    out[f"neu_geom_{name}"] = {"images": len(cov), "components": len(areas), "median_area": float(np.median(areas)),
                               "median_width": float(np.median(widths)), "mean_coverage_pct": float(np.mean(cov))}
for who in ("msba", "unet"):                                 # training stability
    vs = [r["history"]["val_iou"] for r in NEU[who]]
    out[f"neu_{who}_val_drops"] = int(sum(sum(1 for i in range(1, len(v)) if v[i] < v[i - 1] - 5) for v in vs))
# ---------------- KolektorSDD2
KS = {"msba": [run(f"ksdd2_MSBANetR34_s{s}") for s in S5], "unet": [run(f"ksdd2_UNetR34_s{s}") for s in S5]}
g = lambda who, f: [f(r["test"]["test"]) for r in KS[who]]
for key, f in (("precision", lambda t: t["precision"]), ("recall", lambda t: t["recall"]), ("iou", lambda t: t["iou"]),
               ("img_recall", lambda t: t["image_detection_recall"]), ("false_alarm", lambda t: t["image_false_alarm_rate"]),
               ("false_blobs", lambda t: t["false_components"]),
               ("mean_iou_defective_images", lambda t: t["mean_iou_defective_images"])):
    a, b = g("msba", f), g("unet", f)
    out[f"ks_{key}"] = {"msba": ms(a), "unet": ms(b), "test": pair(a, b)}
for bi, name in enumerate(["<=256", "257-1024", "1025-4096", ">4096"]):
    a = g("msba", lambda t: t["components"]["found"][bi] / max(t["components"]["total"][bi], 1) * 100)
    b = g("unet", lambda t: t["components"]["found"][bi] / max(t["components"]["total"][bi], 1) * 100)
    out[f"ks_recall_{name}"] = {"msba": ms(a), "unet": ms(b), "test": pair(a, b), "n": KS["msba"][0]["test"]["test"]["components"]["total"][bi]}
for who in ("msba", "unet"):
    vs = [r["history"]["val_iou"] for r in KS[who]]
    out[f"ks_{who}_collapse_epochs"] = int(sum(sum(1 for v in vv if v < 5) for vv in vs))
    out[f"ks_{who}_best_epoch"] = [r["best_epoch"] for r in KS[who]]
    out[f"ks_{who}_val_best"] = ms([r["best_val"] for r in KS[who]])
json.dump(out, open(os.path.join(H, "why_analysis.json"), "w"), indent=1)
f = lambda d: f"{d['mean']:.2f}±{d['sd']:.2f}"
for k, v in out.items():
    if isinstance(v, dict) and "msba" in v:
        print(f"{k:32s} MSBA {f(v['msba'])} | U-Net {f(v['unet'])} | diff {v['test']['diff']:+.2f} p={v['test']['p']:.3f}" + (f" n={v['n']}" if "n" in v else ""))
    else:
        print(f"{k:32s} {v}")
