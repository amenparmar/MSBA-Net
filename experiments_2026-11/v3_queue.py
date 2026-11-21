"""MSBA-Net v3 selection (2026-11-21, author: "use all my GPU and run as many tasks in parallel as possible").
Validation-only selection among the v3 variants and the no-BGFF diagnostic: NEU-Seg seed 42 at 60 epochs (the
encoder/schedule selection budget used before) and KolektorSDD2 seeds 42 and 100 at 40 epochs (its protocol).
Up to 3 jobs at once while the GPU has >= 4.5 GB free."""
import os, sys, subprocess, time
H = os.path.dirname(os.path.abspath(__file__))
ENV = dict(os.environ, EPOCH_LOG="v3_epochs.log", PYTHONDONTWRITEBYTECODE="1")
KS = lambda m, s: (f"ksdd2_{m}_s{s}", [sys.executable, "-B", "ksdd2.py", "D:/scratch/kolektorsdd2", "--seeds", str(s), "--models", m])
NE = lambda m: (f"neu_{m}_s42_e60", [sys.executable, "-B", "dev_v2.py", "neu", m, "42", "60"])
# priority order (2026-11-21): the full v3 model first, then the BGFF diagnostic, then the ablation variants
ORDER = [KS("MSBANetV3full", 42), NE("MSBANetV3full"), KS("MSBANetV3full", 100),
         KS("MSBANetR34noBGFF", 42), KS("MSBANetR34noBGFF", 100),
         KS("MSBANetV3route", 42), NE("MSBANetV3route"), KS("MSBANetV3route", 100),
         KS("MSBANetV3width", 42), NE("MSBANetV3width"), KS("MSBANetV3width", 100), NE("UNetR34")]
jobs = [cmd for rid, cmd in ORDER if not os.path.exists(os.path.join(H, "runs", rid + ".json"))]
log = lambda s: print(time.strftime("%H:%M:%S"), s, flush=True)


def free_mb():
    o = subprocess.run(["nvidia-smi", "--query-gpu=memory.used,memory.total", "--format=csv,noheader,nounits"],
                       capture_output=True, text=True).stdout.split(",")
    return int(o[1]) - int(o[0])


running = []
while jobs or running:
    running = [p for p in running if p.poll() is None]
    if jobs and (not running or (len(running) < 3 and free_mb() >= 4500)):
        cmd = jobs.pop(0); log("start " + " ".join(cmd[2:]))
        running.append(subprocess.Popen(cmd, cwd=H, env=ENV, stdout=open(os.path.join(H, "v3.stdout"), "a"), stderr=subprocess.STDOUT))
        time.sleep(100)
    else:
        time.sleep(20)
log("v3 selection: ALL DONE")
