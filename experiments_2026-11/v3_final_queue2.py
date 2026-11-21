"""MSBA-Net v3 final runs, remaining jobs (2026-11-21 22:00, author: "try running parallel again").
Measured: NEU-Seg + KolektorSDD2 in parallel overflow the 12 GB GPU (KolektorSDD2 200-340 s/epoch instead of ~40 s);
NEU-Seg + Severstal fit (8.1 GB; 50 s and 183 s per epoch against 35 s and ~120 s alone, i.e. ~1.36x throughput).
Rule: Severstal jobs may run two at a time (or next to NEU-Seg) while >= 4.5 GB are free; KolektorSDD2 only alone.
Skips runs whose result file exists or which are already running (started outside this queue)."""
import os, sys, subprocess, time
H = os.path.dirname(os.path.abspath(__file__))
ENV = dict(os.environ, EPOCH_LOG="v3_epochs.log", PYTHONDONTWRITEBYTECODE="1")
W = "MSBANetV3width"
JOBS = [(f"sev_{W}_s{s}", "sev", [sys.executable, "-B", "severstal.py", "D:/scratch/severstal", "--seeds", str(s), "--models", W])
        for s in (42, 100, 2026, 7, 123)]
JOBS.append((f"ksdd2_{W}_s123", "ks", [sys.executable, "-B", "ksdd2.py", "D:/scratch/kolektorsdd2", "--seeds", "123", "--models", W]))
log = lambda m: print(time.strftime("%H:%M:%S"), m, flush=True)


def procs():
    o = subprocess.run(["powershell", "-NoProfile", "-Command",
                        "(Get-CimInstance Win32_Process -Filter \"Name='python.exe'\").CommandLine"], capture_output=True, text=True).stdout
    return [l for l in o.splitlines() if any(k in l for k in ("dev_v2.py", "ksdd2.py", "severstal.py"))]


def free_mb():
    o = subprocess.run(["nvidia-smi", "--query-gpu=memory.used,memory.total", "--format=csv,noheader,nounits"],
                       capture_output=True, text=True).stdout.split(",")
    return int(o[1]) - int(o[0])


def is_running(cmd, ps):
    key = " ".join(cmd[3:])
    return any(key in p for p in ps)


done = lambda rid: os.path.exists(os.path.join(H, "runs", rid + ".json"))
log(f"queue2: {[r for r, _, _ in JOBS if not done(r)]}")
while True:
    ps = procs()
    # each run appears twice (venv launcher + interpreter); count distinct trainings
    active = len({p.split("python.exe")[-1].strip(" \"") for p in ps})
    todo = [j for j in JOBS if not done(j[0]) and not is_running(j[2], ps)]
    if not todo and active == 0:
        break
    if todo:
        rid, kind, cmd = todo[0]
        ks_active = any("ksdd2.py" in p for p in ps)
        ok = (active == 0) if kind == "ks" else (active == 0 or (active < 2 and not ks_active and free_mb() >= 4500))
        if ok:
            log("start " + " ".join(cmd[2:]))
            subprocess.Popen(cmd, cwd=H, env=ENV, stdout=open(os.path.join(H, "v3_final.stdout"), "a"), stderr=subprocess.STDOUT)
            time.sleep(150)
            continue
    time.sleep(30)
log("queue2: ALL DONE")
