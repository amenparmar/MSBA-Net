"""Final runs after the fast recipe search (2026-11-19). Waits for search_selected.json, then trains with that exact
configuration: MSBA-Net (pretrained) and the pretrained U-Net control with the same encoder, recipe and schedule,
5 seeds on NEU-Seg and on KolektorSDD2 (40 epochs, the dataset's protocol). Runs two jobs at once when the GPU has
room (>= 6.5 GB free), otherwise one."""
import os, sys, json, subprocess, time
H = os.path.dirname(os.path.abspath(__file__))
ENV = dict(os.environ, EPOCH_LOG="search_epochs.log", PYTHONDONTWRITEBYTECODE="1")
SEL = os.path.join(H, "search_selected.json")
while not os.path.exists(SEL):
    time.sleep(30)
sel = json.load(open(SEL)); M, E, R = sel["model"], sel["epochs"], sel["recipe"]
U = "UNetR34x15" if M.endswith("x15") else "UNetR34"
log = lambda s: (print(time.strftime("%H:%M:%S"), s, flush=True))
log(f"final: {M} {E} ep recipe '{R}'; control {U}")
eargs = [str(E) if E != 30 else "-"] + ([R] if R else [])
neu_rid = lambda m, s: f"neu_{m}_s{s}" + (f"_e{E}" if E != 30 else "") + (f"_r{R}" if R else "")
ks_rid = lambda m, s: f"ksdd2_{m}_s{s}" + (f"_r{R}" if R else "")
jobs = []
for m in (M, U):
    for s in (42, 100, 2026, 7, 123):
        if not os.path.exists(os.path.join(H, "runs", neu_rid(m, s) + ".json")):
            jobs.append(("neu", [sys.executable, "-B", "dev_v2.py", "neu", m, str(s)] + eargs))
for m in (M, U):
    for s in (42, 100, 2026, 7, 123):
        if not os.path.exists(os.path.join(H, "runs", ks_rid(m, s) + ".json")):
            jobs.append(("ksdd2", [sys.executable, "-B", "ksdd2.py", "D:/scratch/kolektorsdd2", "--seeds", str(s), "--models", m]
                         + (["--recipe", R] if R else [])))


def free_mb():
    out = subprocess.run(["nvidia-smi", "--query-gpu=memory.used,memory.total", "--format=csv,noheader,nounits"],
                         capture_output=True, text=True).stdout.split(",")
    return int(out[1]) - int(out[0])


running = []
while jobs or running:
    running = [p for p in running if p.poll() is None]
    can = (len(running) == 0) or (len(running) < 2 and free_mb() >= 6500 and not M.endswith("x15"))
    if jobs and can:
        kind, cmd = jobs.pop(0)
        log("start " + " ".join(cmd[2:]))
        running.append(subprocess.Popen(cmd, cwd=H, env=ENV, stdout=open(os.path.join(H, "final_search.stdout"), "a"), stderr=subprocess.STDOUT))
        time.sleep(90)                                    # let it allocate memory before checking again
    else:
        time.sleep(30)
subprocess.run([sys.executable, "-B", "ksdd2_postproc.py"], cwd=H, env=ENV, stdout=open(os.path.join(H, "final_search.stdout"), "a"))
log("final: ALL DONE")
