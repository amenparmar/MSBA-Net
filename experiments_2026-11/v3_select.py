"""MSBA-Net v3 selection (2026-11-21), VALIDATION SCORES ONLY (best_val of each run; test results are not read).
Rule fixed before the scores were looked at: for every candidate, gain over the same-encoder pretrained U-Net on
NEU-Seg (seed 42, 60 epochs) and on KolektorSDD2 (mean of seeds 42 and 100); score = mean of the two gains.
The winner is the highest score; candidates are the current pretrained MSBA-Net, its no-BGFF variant and the
three v3 variants. Writes v3_selection.json."""
import os, json
H = os.path.dirname(os.path.abspath(__file__))
val = lambda rid: json.load(open(os.path.join(H, "runs", rid + ".json")))["best_val"]
CAND = ["MSBANetR34", "MSBANetR34noBGFF", "MSBANetV3width", "MSBANetV3route", "MSBANetV3full"]
u_neu = val("neu_UNetR34_s42_e60"); u_ks = (val("ksdd2_UNetR34_s42") + val("ksdd2_UNetR34_s100")) / 2
out = {"rule": __doc__, "unet": {"neu_val": u_neu, "ksdd2_val": u_ks}, "candidates": {}}
for m in CAND:
    n = val(f"neu_{m}_s42_e60") if os.path.exists(os.path.join(H, "runs", f"neu_{m}_s42_e60.json")) else None
    k = (val(f"ksdd2_{m}_s42") + val(f"ksdd2_{m}_s100")) / 2
    d = {"neu_val": n, "ksdd2_val": k, "ksdd2_val_s42": val(f"ksdd2_{m}_s42"), "ksdd2_val_s100": val(f"ksdd2_{m}_s100"),
         "gain_neu": None if n is None else n - u_neu, "gain_ks": k - u_ks}
    d["score"] = None if n is None else (d["gain_neu"] + d["gain_ks"]) / 2
    out["candidates"][m] = d
scored = {m: d for m, d in out["candidates"].items() if d["score"] is not None}
out["winner"] = max(scored, key=lambda m: scored[m]["score"])
json.dump(out, open(os.path.join(H, "v3_selection.json"), "w"), indent=1)
print(f"U-Net: NEU val {u_neu:.2f} | KSDD2 val {u_ks:.2f}")
for m, d in out["candidates"].items():
    nv = "  -  " if d["neu_val"] is None else f"{d['neu_val']:.2f} ({d['gain_neu']:+.2f})"
    sc = "-" if d["score"] is None else f"{d['score']:+.2f}"
    print(f"{m:18s} NEU val {nv} | KSDD2 val {d['ksdd2_val']:.2f} ({d['gain_ks']:+.2f}) [s42 {d['ksdd2_val_s42']:.2f}, s100 {d['ksdd2_val_s100']:.2f}] | score {sc}")
print("winner:", out["winner"])
