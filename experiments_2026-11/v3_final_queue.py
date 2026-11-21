"""MSBA-Net v3 final runs (2026-11-21): the validation winner from v3_selection.json, 5 seeds, same protocols as the
existing pretrained MSBA-Net / U-Net runs: NEU-Seg 100 epochs, KolektorSDD2 40 epochs, Severstal 30 epochs.
One job at a time (2026-11-21 21:50: two jobs overflowed the 12 GB GPU into system memory and slowed
KolektorSDD2 to 200-340 s per epoch); waits for any training already running (the NEU seed-123 run) to finish."""
import os, sys, json, subprocess, time
H = os.path.dirname(os.path.abspath(__file__))
ENV = dict(os.environ, EPOCH_LOG="v3_epochs.log", PYTHONDONTWRITEBYTECODE="1")
W = json.load(open(os.path.join(H, "v3_selection.json")))["winner"]
S5 = (42, 100, 2026, 7, 123)
ORDER = []
for s in S5:
    ORDER.append((f"neu_{W}_s{s}_e100", [sys.executable, "-B", "dev_v2.py", "neu", W, str(s), "100"]))
    ORDER.append((f"ksdd2_{W}_s{s}", [sys.executable, "-B", "ksdd2.py", "D:/scratch/kolektorsdd2", "--seeds", str(s), "--models", W]))
for s in S5:
    ORDER.append((f"sev_{W}_s{s}", [sys.executable, "-B", "severstal.py", "D:/scratch/severstal", "--seeds", str(s), "--models", W]))
jobs = [c for rid, c in ORDER if not os.path.exists(os.path.join(H, "runs", rid + ".json"))]
log = lambda m: print(time.strftime("%H:%M:%S"), m, flush=True)
log(f"final: winner {W}, {len(jobs)} jobs")


def free_mb():
    o = subprocess.run(["nvidia-smi", "--query-gpu=memory.used,memory.total", "--format=csv,noheader,nounits"],
                       capture_output=True, text=True).stdout.split(",")
    return int(o[1]) - int(o[0])


def other_training():
    o = subprocess.run(["powershell", "-NoProfile", "-Command",
                        "(Get-CimInstance Win32_Process -Filter \"Name='python.exe'\").CommandLine"], capture_output=True, text=True).stdout
    return any(k in o for k in ("dev_v2.py", "ksdd2.py", "severstal.py"))


running = []
while jobs or running:
    running = [p for p in running if p.poll() is None]
    if jobs and not running and not other_training():
        cmd = jobs.pop(0); log("start " + " ".join(cmd[2:]))
        running.append(subprocess.Popen(cmd, cwd=H, env=ENV, stdout=open(os.path.join(H, "v3_final.stdout"), "a"), stderr=subprocess.STDOUT))
        time.sleep(100)
    else:
        time.sleep(20)
log("final: ALL DONE")
