"""Statistics for the pretrained MSBA-Net (ResNet-34 encoder) section of the paper (2026-11-19). Reads runs/*.json,
ksdd2_postproc.json, selected_pretrained.json and literature_neu.json; writes pretrained_stats.json.
NEU-Seg: selected configuration (validation) = ResNet-34, 60 epochs, seeds 42, 100, 2026, 7, 123.
KolektorSDD2: ResNet-34, 40 epochs (the dataset's protocol), same five seeds."""
import os, sys, json
sys.dont_write_bytecode = True
import numpy as np
from scipy import stats

H = os.path.dirname(os.path.abspath(__file__))
J = lambda n: json.load(open(os.path.join(H, n), encoding="utf-8"))
run = lambda rid: J(os.path.join("runs", rid + ".json"))
S5, S3 = [42, 100, 2026, 7, 123], [42, 100, 2026]
ms = lambda x: {"mean": float(np.mean(x)), "sd": float(np.std(x, ddof=1)), "values": [float(v) for v in x], "n": len(x)}
sel = J("selected_pretrained.json")
assert sel["selected"] == "MSBANetR34_e60", sel["selected"]
out = {"selection": sel}
# NEU-Seg
neu = [run(f"neu_MSBANetR34_s{s}_e60")["test"]["test"] for s in S5]
out["neu"] = {"miou": ms([r["miou_defects"] for r in neu]), "miou_bg": ms([r["miou_all"] for r in neu]),
              "mdice": ms([r["mdice_defects"] for r in neu]),
              "iou_cls": [ms([r["iou_per_class"][k] for r in neu]) for k in range(4)],
              "best_epoch": [run(f"neu_MSBANetR34_s{s}_e60")["best_epoch"] for s in S5]}
r30 = [run(f"neu_MSBANetR34_s{s}")["test"]["test"]["miou_defects"] for s in S3]
out["neu_r34_e30"] = ms(r30)
v2c = [run(f"neu_MSBANetV2c_s{s}")["test"]["test"]["miou_defects"] for s in S3]
out["neu_v2c_scratch"] = ms(v2c)
out["neu_gain_vs_scratch"] = float(out["neu"]["miou"]["mean"] - np.mean(v2c))
# literature position (reported numbers only; no test)
lit = J("literature_neu.json")["rows"]
m = out["neu"]["miou"]["mean"]
out["lit_above"] = [r["method"] for r in lit if r["miou"] > m]
out["lit_below"] = [r["method"] for r in lit if r["miou"] < m]
out["pga"] = next(r for r in lit if r["method"] == "PGA-Net")
# KolektorSDD2
ks = [run(f"ksdd2_MSBANetR34_s{s}")["test"]["test"] for s in S5]
pp = J("ksdd2_postproc.json")
out["ksdd2"] = {"iou": ms([r["iou"] for r in ks]), "dice": ms([r["dice"] for r in ks]),
                "small_recall": ms([100 * r["components"]["small_le1024_found"] / r["components"]["small_le1024_total"] for r in ks]),
                "img_recall": ms([r["image_detection_recall"] for r in ks]), "false_alarm": ms([r["image_false_alarm_rate"] for r in ks]),
                "iou_filtered": ms([pp[f"ksdd2_MSBANetR34_s{s}"]["test_filtered"]["iou"] for s in S5]),
                "best_epoch": [run(f"ksdd2_MSBANetR34_s{s}")["best_epoch"] for s in S5]}
K = J("ksdd2_stats.json")["models"]
out["ksdd2_scratch_best"] = max(((k, v["iou"]["mean"]) for k, v in K.items()), key=lambda kv: kv[1])
out["ksdd2_scratch"] = {k: {"iou": v["iou"]["mean"], "small_recall": v["small_recall"]["mean"]} for k, v in K.items()}
out["efficiency"] = J("v2c_stats.json")["latency"]["MSBANetR34"]      # timed with all models in one idle session
# synthetic check is not run for the pretrained model (ImageNet features do not apply to the synthetic study)
json.dump(out, open(os.path.join(H, "pretrained_stats.json"), "w"), indent=1)
f = lambda d: f"{d['mean']:.2f} ± {d['sd']:.2f} (n={d['n']})"
print("NEU  mIoU", f(out["neu"]["miou"]), "| incl. bg", f(out["neu"]["miou_bg"]), "| mDice", f(out["neu"]["mdice"]), "| best ep", out["neu"]["best_epoch"])
print("     R34 30 ep", f(out["neu_r34_e30"]), "| v2c scratch", f(out["neu_v2c_scratch"]), "| gain", round(out["neu_gain_vs_scratch"], 2))
print("     literature above:", out["lit_above"], "| below:", out["lit_below"])
print("KSDD2 IoU", f(out["ksdd2"]["iou"]), "| small", f(out["ksdd2"]["small_recall"]), "| img", f(out["ksdd2"]["img_recall"]), "| FA", f(out["ksdd2"]["false_alarm"]))
print("      best from scratch", out["ksdd2_scratch_best"])
