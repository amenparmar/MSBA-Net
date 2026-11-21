"""Fast greedy recipe search (author 2026-11-19: "do all at once, don't waste a minute"). Same rule as search_driver.py
(NEU-Seg VALIDATION mIoU only; test never read here), but decisions on seed 42 alone and two runs in parallel on the
GPU (5.6 GB each); the upscaled-input candidate runs alone (memory). Reference: MSBANetR34, 60 ep, flips only.
  A: geo | geophoto          B: +EMA | 100 epochs          C: EMA and 100 together (if both helped) | no boundary loss
  D: 1.5x upscaled input     -> search_selected.json"""
import os, sys, json, subprocess, time
H = os.path.dirname(os.path.abspath(__file__))
LOG = os.path.join(H, "search_log.json")
ENV = dict(os.environ, EPOCH_LOG="search_epochs.log", PYTHONDONTWRITEBYTECODE="1")
EXTERNAL = {"neu_MSBANetR34_s42_e60_rgeo"}            # already running when this driver started: wait, do not relaunch


def rid(m, e, r, s=42):
    return f"neu_{m}_s{s}" + (f"_e{e}" if e != 30 else "") + (f"_r{r}" if r else "")


def path(c):
    return os.path.join(H, "runs", rid(*c) + ".json")


def run_parallel(configs):
    procs = []
    for c in configs:
        if os.path.exists(path(c)) or rid(*c) in EXTERNAL:
            continue
        m, e, r = c
        args = [sys.executable, "-B", "dev_v2.py", "neu", m, "42", str(e) if e != 30 else "-"] + ([r] if r else [])
        procs.append(subprocess.Popen(args, cwd=H, env=ENV, stdout=open(os.path.join(H, "search.stdout"), "a"), stderr=subprocess.STDOUT))
        time.sleep(20)                                   # stagger start-up (data loading)
    for p in procs:
        p.wait()
    while not all(os.path.exists(path(c)) for c in configs):   # external runs
        time.sleep(30)
    return {c: json.load(open(path(c)))["best_val"] for c in configs}


def note(stage, scores, chosen):
    hist = json.load(open(LOG)) if os.path.exists(LOG) else []
    hist.append({"time": time.strftime("%H:%M:%S"), "stage": stage, "seed": 42,
                 "candidates": {"|".join(map(str, k)): v for k, v in scores.items()}, "chosen": list(chosen)})
    json.dump(hist, open(LOG, "w"), indent=1)
    print(time.strftime("%H:%M:%S"), "stage", stage, "->", chosen, {"|".join(map(str, k)): round(v, 3) for k, v in scores.items()}, flush=True)


def pick(stage, cur, cands):
    sc = run_parallel([cur] + cands)
    best = max(sc, key=sc.get)
    note(stage, sc, best)
    return best, sc


ema = lambda r: (r + "ema") if r else "ema"
cur = ("MSBANetR34", 60, "")
cur, _ = pick("A augmentation", cur, [("MSBANetR34", 60, "geo"), ("MSBANetR34", 60, "geophoto")])
c_ema, c_100 = (cur[0], cur[1], ema(cur[2])), (cur[0], 100, cur[2])
best, sc = pick("B EMA | 100 epochs", cur, [c_ema, c_100])
cands = [(best[0], best[1], (best[2] + "_nobl") if best[2] else "nobl")]
if sc[c_ema] > sc[cur] and sc[c_100] > sc[cur]:
    cands.append((cur[0], 100, ema(cur[2])))
cur, _ = pick("C combined | no boundary loss", best, cands)
cur, _ = pick("D upscaled input", cur, [("MSBANetR34x15", cur[1], cur[2])])
json.dump({"model": cur[0], "epochs": cur[1], "recipe": cur[2],
           "rule": "greedy, NEU-Seg validation mIoU of seed 42 (fast search)"}, open(os.path.join(H, "search_selected.json"), "w"), indent=1)
print("SEARCH DONE", cur, flush=True)
