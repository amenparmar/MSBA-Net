"""Protocol study queue (30 runs of protocol_exp.py). Waits until the given queue process has ended, then trains.
Two 256/224-pixel jobs run together; 384-pixel jobs run alone (12 GB GPU) and come last. Finished runs are skipped; a failed
run is logged and retried once, alone, at the end. Then protocol_stats.py.
Usage: python protocol_queue.py [pid-to-wait-for]"""
import os, sys, subprocess, time
from protocol_exp import CONFIGS, MODELS, SEEDS, rid_of
H = os.path.dirname(os.path.abspath(__file__)); RUNS = os.path.join(os.path.dirname(H), "runs")
ENV = dict(os.environ, EPOCH_LOG=os.path.join(H, "protocol_epochs.log"), PYTHONDONTWRITEBYTECODE="1")
OUT = os.path.join(H, "protocol.stdout")
log = lambda m: print(time.strftime("%m-%d %H:%M:%S"), m, flush=True)
done = lambda j: os.path.exists(os.path.join(RUNS, rid_of(*j) + ".json"))


def alive(pid):
    o = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/FO", "CSV", "/NH"], capture_output=True, text=True).stdout
    return f'"{pid}"' in o and "python" in o.lower()


def free_mb():
    u, t = subprocess.run(["nvidia-smi", "--query-gpu=memory.used,memory.total", "--format=csv,noheader,nounits"],
                          capture_output=True, text=True).stdout.split(",")
    return int(t) - int(u)


def start(j):
    log("start " + rid_of(*j))
    p = subprocess.Popen([sys.executable, "-B", "protocol_exp.py", j[0], j[1], str(j[2])], cwd=H, env=ENV,
                         stdout=open(OUT, "a"), stderr=subprocess.STDOUT)
    time.sleep(90); return j, p                     # let it allocate its memory before the next check


def finish(j, p):
    log(("done " if done(j) else f"FAILED exit {p.returncode} ") + rid_of(*j)); return done(j)


if len(sys.argv) > 1:
    pid = int(sys.argv[1]); log(f"waiting for process {pid}")
    while alive(pid): time.sleep(20)
    log("previous queue ended")
order = ["base", "scratch", "e30", "in224", "in384"]
jobs = [(m, c, s) for c in order[:4] for s in SEEDS for m in MODELS] + [(m, "in384", s) for s in SEEDS for m in MODELS]
jobs = [j for j in jobs if not done(j)]; log(f"{len(jobs)} jobs"); running, retry = [], []
while jobs or running:
    for j, p in [x for x in running if x[1].poll() is not None]:
        running.remove((j, p))
        if not finish(j, p): retry.append(j)
    big = bool(jobs) and jobs[0][1] == "in384"
    if jobs and (not running or (len(running) == 1 and not big and running[0][0][1] != "in384" and free_mb() >= 5500)):
        running.append(start(jobs.pop(0)))
    else: time.sleep(10)
for j in retry:
    log("retry"); j, p = start(j); p.wait(); finish(j, p)
log("stats exit " + str(subprocess.run([sys.executable, "-B", "protocol_stats.py"], cwd=H, stdout=open(OUT, "a"), stderr=subprocess.STDOUT).returncode))
log("ALL DONE")
