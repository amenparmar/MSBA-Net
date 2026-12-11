"""The same models trained and tested on two splits of the 4470 NEU-Seg images with
identical sizes (train 3267 / val 363 / test 840), from neu_scenes.json:
  image : random split by image (as the official protocol: rotations of one scene land in train and test);
  scene : split by scene (all rotations of a scene in one part; no shared scenes).
Protocol as in the paper's NEU-Seg runs (common.train_run, nc=4, flips, best-validation checkpoint, 30 epochs unless
given). Run ids: neusplit-<image|scene>_<model>_s<seed>[_e<E>].
Usage: python neu_split_exp.py <image|scene> <model[,model]> <seed[,seed]> [epochs]"""
import os, sys, json
sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.dirname(HERE))
import torch
import common as C


def data(kind):
    p = os.path.join(C.CACHE, f"neusplit_{kind}.pt")
    if os.path.exists(p):
        return torch.load(p)
    S = json.load(open(os.path.join(HERE, "neu_scenes.json")))
    tr = torch.load(C.NEU_TRAIN, map_location="cpu"); te = torch.load(C.NEU_TEST, map_location="cpu")
    I = torch.cat([tr["images"], te["images"]]); M = torch.cat([tr["masks"], te["masks"]]); B = torch.cat([tr["boundaries"], te["boundaries"]])
    assert len(I) == len(S["ids"]) == 4470
    sp = S["split_" + kind]
    mk = lambda ix: {"image": I[ix].unsqueeze(1).float() / 255.0, "mask": M[ix].long(), "boundary": B[ix].unsqueeze(1).float() / 255.0,
                     "stems": [S["ids"][i] for i in ix]}
    d = {k: mk(sp[k]) for k in ("train", "val", "test")}
    torch.save(d, p); return d


if __name__ == "__main__":
    kind, models, seeds = sys.argv[1], sys.argv[2].split(","), [int(x) for x in sys.argv[3].split(",")]
    E = int(sys.argv[4]) if len(sys.argv) > 4 else 30
    assert kind in ("image", "scene")
    d = data(kind)
    print(f"{kind}: " + " / ".join(f"{k} {len(d[k]['stems'])}" for k in ("train", "val", "test")), flush=True)
    for s in seeds:
        for m in models:
            rid = f"neusplit-{kind}_{m}_s{s}" + (f"_e{E}" if E != 30 else "")
            r = C.train_run(rid, m, {"train": d["train"], "val": d["val"]}, E, s, nc=4, flips=True, test_sets={"test": d["test"]})
            print(f"{rid}: best ep {r['best_epoch']} val {r['best_val']:.2f} test mIoU {r['test']['test']['miou_defects']:.2f}", flush=True)
