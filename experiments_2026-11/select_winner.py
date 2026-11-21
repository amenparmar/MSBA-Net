"""Chooses the pretrained MSBA-Net configuration by NEU-Seg VALIDATION mIoU (mean of seeds 42 and 100; test not read).
Candidates: ResNet-34 / ResNet-50 encoder x 30 / 60 epochs. Prints '<model> <epochs> <unet-baseline>' and writes
selected_pretrained.json with all candidate scores."""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
C = [("MSBANetR34", 30, ""), ("MSBANetR34", 60, "_e60"), ("MSBANetR50", 30, ""), ("MSBANetR50", 60, "_e60")]
val = lambda m, s, suf: json.load(open(os.path.join(HERE, "runs", f"neu_{m}_s{s}{suf}.json")))["best_val"]
scores = {f"{m}_e{e}": (val(m, 42, suf) + val(m, 100, suf)) / 2 for m, e, suf in C}
best = max(scores, key=scores.get)
m, e = best.rsplit("_e", 1)
json.dump({"scores_mean_val_s42_s100": scores, "selected": best, "rule": "highest mean NEU-Seg validation mIoU"},
          open(os.path.join(HERE, "selected_pretrained.json"), "w"), indent=1)
print(m, e, "UNetR34" if m == "MSBANetR34" else "UNetR50")
for k, v in scores.items():
    print(f"# {k}: {v:.3f}", file=sys.stderr)
