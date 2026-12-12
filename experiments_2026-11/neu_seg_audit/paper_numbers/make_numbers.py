"""Paper 1: every number used in the text/tables is read here from the result files and written as LaTeX macros
(paper/numbers.tex) and JSON (numbers.json). Nothing is typed by hand."""
import json, os, itertools
import numpy as np
from scipy import stats
A = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "")
L = lambda f: json.load(open(A + f))
N = {}
def put(k, v, fmt=None):
    N[k] = v if fmt is None else (fmt.format(v))
# --- audit of the official release
o = L("neu_official_audit.json")
put("nTrain", o["n_train"]); put("nTest", o["n_test"])
put("nCopy", o["n_test_r_ge"]["0.95"]); put("nCopyNine", o["n_test_r_ge"]["0.99"]); put("nCopyNNN", o["n_test_r_ge"]["0.999"])
put("pctCopy", 100 * o["n_test_r_ge"]["0.95"] / o["n_test"], "{:.1f}")
put("nRefTestTest", o["n_test_ref_r50_ge"]["0.95"])
t = o["transform_of_duplicates"]; put("nRotZero", t["0"]); put("nRotNinety", t["1"]); put("nRotOneEighty", t["2"]); put("nRotTwoSeventy", t["3"])
put("nRotated", t["1"] + t["2"] + t["3"]); put("nFlip", sum(t[str(k)] for k in range(4, 8)))
put("nDistinctTrain", o["distinct_train_images_matched"]); put("nSameClasses", o["duplicates_same_classes"])
put("nIoULowNine", o["duplicates_defect_iou_lt_0.9"]); put("nIoULowHalf", o["duplicates_defect_iou_lt_0.5"])
put("iouMedian", o["duplicates_defect_iou_quantiles"]["0.5"], "{:.2f}"); put("iouQten", o["duplicates_defect_iou_quantiles"]["0.1"], "{:.2f}")
s = L("neu_scenes.json")["stats"]
put("nImages", s["n_images"]); put("nScenes", s["n_scenes"]); c = s["scene_size_counts"]
put("nScFour", c["4"]); put("nScEight", c["8"]); put("nScOne", c["1"]); put("nScBig", c["116"])
put("nScBoth", s["scenes_in_both_official_splits"]); put("nTestMixed", s["official_test_images_in_mixed_scenes"])
sh = L("neu_shift_overlap.json")
put("nShiftPairs", sh["overlapping_scene_pairs"]); put("nShiftTestImg", sh["scene_split_test_images_affected"]); put("nShiftTestSc", sh["scene_split_test_scenes_affected"])
# --- swap experiment (clean = without shift overlaps; all = all 400)
w = L("swap_clean_eval.json"); sp = L("swap_split.json")
put("nSwapBase", len(sp["base"])); put("nSwapTrain", len(sp["train_A"])); put("nSwapVal", len(sp["val"]))
put("nCleanHone", w["n_clean"]["H1"]); put("nCleanHtwo", w["n_clean"]["H2"]); put("nClean", w["n_clean"]["H1"] + w["n_clean"]["H2"])
MN = {"UNet": "Unet", "MSBANetV2c": "Msba", "DeepLabV3Plus": "Dlv", "SegFormerB1": "Segf"}
pos = 0; tot = 0
for m, k in MN.items():
    for part in ("all", "clean"):
        r = w[part][m]; P = "Sw" + k + ("Cl" if part == "clean" else "All")
        put(P + "Seen", np.mean(r["seen"]), "{:.2f}"); put(P + "Unseen", np.mean(r["unseen"]), "{:.2f}")
        put(P + "Eff", r["mean"], "{:+.2f}"); put(P + "Sd", np.std(r["effect"], ddof=1), "{:.2f}")
        put(P + "P", r["p"], "{:.4f}"); put(P + "Holm", r["p_holm"], "{:.3f}")
        put(P + "Min", min(r["H1"] + r["H2"]), "{:+.2f}")
        if part == "clean": pos += sum(x > 0 for x in r["H1"] + r["H2"]); tot += len(r["H1"] + r["H2"])
put("SwPos", pos); put("SwTot", tot)
put("SwSig", sum(w["clean"][m]["p_holm"] < 0.05 for m in MN))
# --- protocol study
p = L("protocol_stats.json"); S = p["scores"]
CF = ["base", "scratch", "in224", "in384", "e30"]; PM = {"UNetR34": "U", "DeepLabV3Plus": "D"}
for m, k in PM.items():
    for cf in CF:
        v = [S[f"neuproto-{cf}_{m}_s{sd}"]["best_val"] for sd in (42, 100, 2026)]
        put("Pr" + k + cf.replace("in224", "small").replace("in384", "large").replace("e30", "short") + "M", np.mean(v), "{:.2f}")
        put("Pr" + k + cf.replace("in224", "small").replace("in384", "large").replace("e30", "short") + "S", np.std(v, ddof=1), "{:.2f}")
    allv = [S[f"neuproto-{cf}_{m}_s{sd}"][key] for cf in CF for sd in (42, 100, 2026) for key in ("best_val", "last", "best_test")]
    allbg = [S[f"neuproto-{cf}_{m}_s{sd}"]["with_background"] for cf in CF for sd in (42, 100, 2026)]
    put("Pr" + k + "Lo", min(allv), "{:.2f}"); put("Pr" + k + "Hi", max(allv), "{:.2f}"); put("Pr" + k + "HiBg", max(allbg), "{:.2f}")
    put("Pr" + k + "Span", max(allbg) - min(allv), "{:.2f}")
    bm = [np.mean([S[f"neuproto-{cf}_{m}_s{sd}"]["best_val"] for sd in (42, 100, 2026)]) for cf in CF]
    put("Pr" + k + "CfgSpan", max(bm) - min(bm), "{:.2f}")
EN = {"scratch": "Scratch", "in224": "Small", "in384": "Large", "e30": "Short", "checkpoint: last": "Last",
      "checkpoint: best_test": "BestTest", "background counted": "Bg"}
for r in p["effects"]:
    P = "Ef" + PM[r["model"]] + EN[r["effect"]]
    put(P, r["mean"], "{:+.2f}"); put(P + "Sd", r["sd"], "{:.2f}")
    if r["p"] is not None: put(P + "P", r["p"], "{:.3f}"); put(P + "Holm", r["p_holm"], "{:.2f}")
put("EfNsig", sum(1 for r in p["effects"] if r["p_holm"] is not None and r["p_holm"] < 0.05))
put("EfNtest", sum(1 for r in p["effects"] if r["p"] is not None))
gaps = {}
for cf in CF:
    d = [S[f"neuproto-{cf}_DeepLabV3Plus_s{sd}"]["best_val"] - S[f"neuproto-{cf}_UNetR34_s{sd}"]["best_val"] for sd in (42, 100, 2026)]
    gaps[cf] = float(np.mean(d))
put("GapMin", min(gaps.values()), "{:.2f}"); put("GapMax", max(gaps.values()), "{:.2f}")
put("GapMinCfg", min(gaps, key=gaps.get)); put("GapMaxCfg", max(gaps, key=gaps.get))
put("GapAllPos", int(all(v > 0 for v in gaps.values())))
# --- other datasets
k2 = L("ksdd2_sev_audit.json")["kolektorsdd2"]
put("kTrain", k2["n_train_official"]); put("kTest", k2["n_test"]); put("kMaxR", k2["test_to_train_r_quantiles"]["1.0"], "{:.2f}")
sv = L("sev_verify.json")
put("svPairs", sv["pairs_highpass_r_ge"]["0.9"]); put("svImgs", sv["images_in_highpass_dup_pairs_r_ge_0.9"]); put("svOurTest", sv["our_test_images_with_dup_in_train_or_val"])
json.dump(N, open("numbers.json", "w"), indent=1)
with open("paper/numbers.tex", "w") as f:
    f.write("% generated by make_numbers.py from the result files; do not edit\n")
    for k, v in N.items():
        assert k.isalpha(), k
        f.write("\\newcommand{\\%s}{%s}\n" % (k, str(v).replace("_", "\\_")))
print(len(N), "values"); print(json.dumps(N)[:3000])
