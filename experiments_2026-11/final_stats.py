"""Final statistics after the fast recipe search (2026-11-19). Reads search_selected.json, search_log.json,
selected_pretrained.json, runs/*.json, ksdd2_postproc.json, literature_neu.json; writes final_stats.json.
MSBA-Net (pretrained, selected recipe) vs the pretrained U-Net control (same encoder, recipe, schedule): paired t-tests
over the five seeds on NEU-Seg and KolektorSDD2."""
import os, sys, json
sys.dont_write_bytecode = True
import numpy as np
from scipy import stats

H = os.path.dirname(os.path.abspath(__file__))
J = lambda n: json.load(open(os.path.join(H, n), encoding="utf-8"))
run = lambda rid: J(os.path.join("runs", rid + ".json"))
S5 = [42, 100, 2026, 7, 123]
ms = lambda x: {"mean": float(np.mean(x)), "sd": float(np.std(x, ddof=1)), "values": [float(v) for v in x], "n": len(x)}
pair = lambda a, b: {"diff": float(np.mean(np.array(a) - np.array(b))), "p": float(stats.ttest_rel(a, b).pvalue)}
sel = J("search_selected.json"); M, E, R = sel["model"], sel["epochs"], sel["recipe"]
U = "UNetR34x15" if M.endswith("x15") else "UNetR34"
nrid = lambda m, s: f"neu_{m}_s{s}" + (f"_e{E}" if E != 30 else "") + (f"_r{R}" if R else "")
krid = lambda m, s: f"ksdd2_{m}_s{s}" + (f"_r{R}" if R else "")
out = {"selected": sel, "control": U, "search_log": J("search_log.json"), "encoder_selection": J("selected_pretrained.json")}
for name, m in (("msba", M), ("unet", U)):
    nr = [run(nrid(m, s))["test"]["test"] for s in S5]
    kr = [run(krid(m, s))["test"]["test"] for s in S5]
    out[name] = {"neu_miou": ms([r["miou_defects"] for r in nr]), "neu_miou_bg": ms([r["miou_all"] for r in nr]),
                 "neu_mdice": ms([r["mdice_defects"] for r in nr]),
                 "neu_cls": [ms([r["iou_per_class"][k] for r in nr]) for k in range(4)],
                 "ks_iou": ms([r["iou"] for r in kr]), "ks_dice": ms([r["dice"] for r in kr]),
                 "ks_small": ms([100 * r["components"]["small_le1024_found"] / r["components"]["small_le1024_total"] for r in kr]),
                 "ks_img": ms([r["image_detection_recall"] for r in kr]), "ks_fa": ms([r["image_false_alarm_rate"] for r in kr])}
out["neu_vs_unet"] = pair(out["msba"]["neu_miou"]["values"], out["unet"]["neu_miou"]["values"])
out["ks_vs_unet"] = pair(out["msba"]["ks_iou"]["values"], out["unet"]["ks_iou"]["values"])
out["ks_small_vs_unet"] = pair(out["msba"]["ks_small"]["values"], out["unet"]["ks_small"]["values"])
# earlier stages for the text
base = [run(f"neu_MSBANetR34_s{s}_e60")["test"]["test"]["miou_defects"] for s in S5]
out["neu_base_recipe"] = ms(base)
out["neu_v2c_scratch"] = ms([run(f"neu_MSBANetV2c_s{s}")["test"]["test"]["miou_defects"] for s in (42, 100, 2026)])
lit = J("literature_neu.json")["rows"]; mm = out["msba"]["neu_miou"]["mean"]
out["lit_above"] = [r["method"] for r in lit if r["miou"] > mm]; out["lit_below"] = [r["method"] for r in lit if r["miou"] < mm]
K = J("ksdd2_stats.json")["models"]
out["ksdd2_scratch_best"] = max(((k, v["iou"]["mean"]) for k, v in K.items()), key=lambda kv: kv[1])
out["ksdd2_scratch_unet_small"] = K["UNet"]["small_recall"]["mean"]
lat = J("v2c_stats.json").get("latency", {})
out["efficiency"] = {k: lat[k] for k in (M, U) if k in lat}
json.dump(out, open(os.path.join(H, "final_stats.json"), "w"), indent=1)
f = lambda d: f"{d['mean']:.2f}±{d['sd']:.2f}"
print("selected", sel)
for name in ("msba", "unet"):
    o = out[name]; print(name, "NEU", f(o["neu_miou"]), "(bg", f(o["neu_miou_bg"]) + ")", "| KSDD2", f(o["ks_iou"]), "small", f(o["ks_small"]))
print("MSBA - UNet: NEU", out["neu_vs_unet"], "| KSDD2", out["ks_vs_unet"], "| small", out["ks_small_vs_unet"])
print("literature above:", out["lit_above"], "| below:", out["lit_below"])
