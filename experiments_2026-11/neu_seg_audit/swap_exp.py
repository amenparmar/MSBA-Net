"""Paper #1, swap (crossover) experiment, 2026-12-11. Do rotated copies in training raise the score of a test image?
400 ordinary 4-image scenes are drawn at random and halved (H1, H2, 200 scenes each). From each, 1 random image is the test
image; the other 3 are its possible training copies. Arm A trains on base + copies of H1, arm B on base + copies of H2.
Identical in both arms: base training images, validation set (scenes of its own), test set, number of training images, number
of distinct training scenes. So the effect per test image = score when its copies were trained on - score when they were not.
Primary measure (fixed before training): mean over the two halves of [mIoU(seen) - mIoU(unseen)], 3 defect classes.
Protocol as neu_split_exp.py (30 epochs, flips, best-validation checkpoint). Run ids: neuswap-<A|B>_<model>_s<seed>.
Usage: python swap_exp.py build | python swap_exp.py <A|B> <model> <seed>"""
import os, sys, json, collections
sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.dirname(HERE))
import numpy as np, torch
import common as C
SP = os.path.join(HERE, "swap_split.json")


def build():
    S = json.load(open(os.path.join(HERE, "neu_scenes.json"))); r = np.random.default_rng(20261211)
    mem = collections.defaultdict(list)
    for i, c in enumerate(S["scene"]): mem[c].append(i)
    four = [c for c in sorted(mem) if len(mem[c]) == 4]; r.shuffle(four)
    h = {"H1": four[:200], "H2": four[200:400]}; val = [i for c in four[400:491] for i in mem[c]]
    base = [i for c in sorted(mem) if c not in set(four[:491]) for i in mem[c]]
    out = {"rule": __doc__.split("Usage")[0], "ids": S["ids"], "val": val, "base": base}
    for k, cs in h.items():
        t = [int(r.integers(4)) for _ in cs]
        out["test_" + k] = [mem[c][j] for c, j in zip(cs, t)]
        out["copies_" + k] = [i for c, j in zip(cs, t) for q, i in enumerate(mem[c]) if q != j]
    out["train_A"] = base + out["copies_H1"]; out["train_B"] = base + out["copies_H2"]
    sc = S["scene"]; s = lambda k: {sc[i] for i in out[k]}
    assert s("train_A") & s("test_H1") == s("test_H1") and not s("train_A") & s("test_H2")
    assert s("train_B") & s("test_H2") == s("test_H2") and not s("train_B") & s("test_H1")
    assert not s("val") & (s("train_A") | s("train_B") | s("test_H1") | s("test_H2"))
    for a in "AB": assert not set(out["train_" + a]) & set(out["test_H1"] + out["test_H2"] + val)
    assert len(out["train_A"]) == len(out["train_B"]) and len(s("train_A")) == len(s("train_B"))
    json.dump(out, open(SP, "w"))
    print({k: len(v) for k, v in out.items() if isinstance(v, list)}, "train scenes", len(s("train_A")), len(s("train_B")))


def data(arm):
    P = json.load(open(SP))
    tr = torch.load(C.NEU_TRAIN, map_location="cpu"); te = torch.load(C.NEU_TEST, map_location="cpu")
    I = torch.cat([tr["images"], te["images"]]); M = torch.cat([tr["masks"], te["masks"]]); B = torch.cat([tr["boundaries"], te["boundaries"]])
    assert len(I) == len(P["ids"]) == 4470
    mk = lambda ix: {"image": I[ix].unsqueeze(1).float() / 255.0, "mask": M[ix].long(), "boundary": B[ix].unsqueeze(1).float() / 255.0}
    return {"train": mk(P["train_" + arm]), "val": mk(P["val"]), "H1": mk(P["test_H1"]), "H2": mk(P["test_H2"])}


if __name__ == "__main__":
    if sys.argv[1] == "build": build(); sys.exit()
    arm, m, s = sys.argv[1], sys.argv[2], int(sys.argv[3]); assert arm in "AB"
    d = data(arm); rid = f"neuswap-{arm}_{m}_s{s}"
    r = C.train_run(rid, m, {"train": d["train"], "val": d["val"]}, 30, s, nc=4, flips=True, test_sets={"H1": d["H1"], "H2": d["H2"]})
    print(f"{rid}: best ep {r['best_epoch']} val {r['best_val']:.2f} H1 {r['test']['H1']['miou_defects']:.2f} H2 {r['test']['H2']['miou_defects']:.2f}", flush=True)
