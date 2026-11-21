"""Greedy training-recipe search for the pretrained MSBA-Net on NEU-Seg (author request 2026-11-19: push the numbers).
Every decision uses the NEU-Seg VALIDATION mIoU (mean of seeds 42 and 100); test results are never read here.
Reference: MSBANetR34, 60 epochs, flips only (already run). Stages (each keeps a change only if validation improves):
  1 augmentation: geo | geophoto            2 + EMA weights            3 100 epochs
  4 1.5x upscaled input                      5 without the boundary loss
Writes search_log.json after every stage; finally search_selected.json = (model, epochs, recipe)."""
import os, sys, json, subprocess, time
H = os.path.dirname(os.path.abspath(__file__))
LOG = os.path.join(H, "search_log.json")
SEEDS = (42, 100)


def rid(m, s, e, r):
    return f"neu_{m}_s{s}" + (f"_e{e}" if e != 30 else "") + (f"_r{r}" if r else "")


def val(m, e, r):
    vs = []
    for s in SEEDS:
        p = os.path.join(H, "runs", rid(m, s, e, r) + ".json")
        if not os.path.exists(p):
            args = [sys.executable, "-B", "dev_v2.py", "neu", m, str(s), str(e) if e != 30 else "-"] + ([r] if r else [])
            subprocess.run(args, cwd=H, check=False, stdout=open(os.path.join(H, "search.stdout"), "a"), stderr=subprocess.STDOUT)
        vs.append(json.load(open(p))["best_val"])
    return sum(vs) / len(vs), vs


def note(stage, cands, chosen):
    hist = json.load(open(LOG)) if os.path.exists(LOG) else []
    hist.append({"time": time.strftime("%H:%M:%S"), "stage": stage, "candidates": cands, "chosen": chosen})
    json.dump(hist, open(LOG, "w"), indent=1)
    print(time.strftime("%H:%M:%S"), "stage", stage, "->", chosen, {k: round(v[0], 3) for k, v in cands.items()}, flush=True)


def stage(name, configs, cur):
    cands = {"current": val(*cur)}
    for c in configs:
        cands["|".join(map(str, c))] = val(*c)
    best = max(cands, key=lambda k: cands[k][0])
    new = cur if best == "current" else next(c for c in configs if "|".join(map(str, c)) == best)
    note(name, {k: v for k, v in cands.items()}, list(new))
    return new


join = lambda a, b: (a + b) if a else b
cur = ("MSBANetR34", 60, "")                                     # (model, epochs, recipe name)
cur = stage("1 augmentation", [(cur[0], cur[1], "geo"), (cur[0], cur[1], "geophoto")], cur)
cur = stage("2 EMA", [(cur[0], cur[1], join(cur[2], "ema") if cur[2] else "ema")], cur)
cur = stage("3 100 epochs", [(cur[0], 100, cur[2])], cur)
cur = stage("4 upscaled input", [("MSBANetR34x15", cur[1], cur[2])], cur)
cur = stage("5 no boundary loss", [(cur[0], cur[1], (cur[2] + "_nobl") if cur[2] else "nobl")], cur)
json.dump({"model": cur[0], "epochs": cur[1], "recipe": cur[2], "rule": "greedy, mean NEU-Seg validation mIoU of seeds 42 and 100"},
          open(os.path.join(H, "search_selected.json"), "w"), indent=1)
print("SEARCH DONE", cur, flush=True)
