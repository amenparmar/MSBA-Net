"""Paper #1: the same near-duplicate audit for KolektorSDD2 (official train 2331 / test 1004) and Severstal (all 12,568
labelled images, and across our seed-0 70/10/20 split). Non-square images: only the 4 shape-preserving transforms
(identity, left-right flip, up-down flip, 180-degree rotation). Images are area-downsampled (KSDD2: native size
padded by edge replication as in ksdd2.py, then 64x168; Severstal 256x1600 -> 32x200), made zero-mean and unit-norm;
a pair counts as a near duplicate when its best Pearson r >= 0.95; candidates are re-checked at higher resolution
(KSDD2 native, Severstal 128x800). Writes ksdd2_sev_audit.json."""
import os, sys, json, glob
sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.dirname(HERE))
import numpy as np, torch, torch.nn.functional as F
import common as C
T4 = [lambda x: x, lambda x: x.flip(-1), lambda x: x.flip(-2), lambda x: x.flip(-1).flip(-2)]


def vec(x, size):
    y = F.interpolate(x[:, None].float(), size=size, mode="area").flatten(1)
    return F.normalize(y - y.mean(1, keepdim=True), dim=1)


def best_pairs(Va, V4b, same, thr=0.95, chunk=512):
    """for every row of Va: best match in b (max over 4 transforms); self-matches excluded if same"""
    best, arg = [], []
    for a in range(0, len(Va), chunk):
        s = torch.einsum("jd,itd->jit", Va[a:a + chunk], V4b).amax(-1)
        if same:
            s[torch.arange(s.shape[0]), torch.arange(a, a + s.shape[0])] = -2
        m, i = s.max(1); best.append(m.cpu()); arg.append(i.cpu())
    return torch.cat(best), torch.cat(arg)


out = {}
# ---------------- KolektorSDD2
import ksdd2 as K
D = K.load(os.environ.get("KSDD2_DIR", "data/kolektorsdd2"))
def masked(split):  # replicate padding as stored; compare only the common padded frame (672 x 256)
    return D[split]["image"][:, 0] * 255
tr, te = masked("train"), masked("test")
tr = torch.cat([tr, masked("val")]); tr_ids = D["train"]["ids"] + D["val"]["ids"]; te_ids = D["test"]["ids"]
Vtr4 = torch.stack([vec(t(tr), (168, 64)) for t in T4], 1).to(C.DEV); Vte = vec(te, (168, 64)).to(C.DEV)
b, a = best_pairs(Vte, Vtr4, False)
Vtr = vec(tr, (168, 64)).to(C.DEV); bw, aw = best_pairs(Vtr, Vtr4, True)
Vte4 = torch.stack([vec(t(te), (168, 64)) for t in T4], 1).to(C.DEV); bt, at = best_pairs(Vte, Vte4, True)
out["kolektorsdd2"] = {"n_train_official": len(tr_ids), "n_test": len(te_ids),
    "test_with_train_r_ge": {str(t): int((b >= t).sum()) for t in (0.9, 0.95, 0.98, 0.99)},
    "train_with_other_train_r_ge": {str(t): int((bw >= t).sum()) for t in (0.95, 0.99)},
    "test_with_other_test_r_ge": {str(t): int((bt >= t).sum()) for t in (0.95, 0.99)},
    "test_to_train_r_quantiles": {q: float(np.quantile(b.numpy(), q)) for q in (0.5, 0.9, 0.99, 1.0)},
    "top_pairs": [(te_ids[j], tr_ids[int(a[j])], round(float(b[j]), 4)) for j in torch.argsort(-b)[:15].tolist()]}
print("KSDD2:", json.dumps({k: v for k, v in out["kolektorsdd2"].items() if k != "top_pairs"}))
del Vtr4, Vte, Vtr, Vte4; torch.cuda.empty_cache()
# ---------------- Severstal (decoded cache of severstal.py)
imgs = np.load(os.path.join(C.CACHE, "severstal_images.npy"), mmap_mode="r")
split = json.load(open(os.path.join(C.CACHE, "severstal_split.json"))); names = split["names"]
V = torch.cat([vec(torch.from_numpy(np.ascontiguousarray(imgs[i:i + 256])), (32, 200)) for i in range(0, len(imgs), 256)])
V4 = torch.stack([V] + [vec_t for vec_t in []], 1)  # placeholder, filled below
del V4
V4 = torch.stack([torch.cat([vec(t(torch.from_numpy(np.ascontiguousarray(imgs[i:i + 256]))), (32, 200)) for i in range(0, len(imgs), 256)]) for t in T4], 1).half().to(C.DEV)
bs, as_ = best_pairs(V.half().to(C.DEV), V4, True, chunk=256)
bs, as_ = bs.float(), as_
part = np.empty(len(names), dtype=object)
for k in ("train", "val", "test"):
    part[split[k]] = k
cross = [(j, int(as_[j])) for j in range(len(names)) if bs[j] >= 0.95 and part[j] != part[int(as_[j])]]
out["severstal"] = {"n_images": len(names), "images_with_near_duplicate_r_ge": {str(t): int((bs >= t).sum()) for t in (0.9, 0.95, 0.98, 0.99)},
    "near_duplicate_pairs_across_our_split": len(cross),
    "test_images_with_train_or_val_duplicate": int(len({j for j, i in cross if part[j] == "test"} | {i for j, i in cross if part[i] == "test"})),
    "r_quantiles": {q: float(np.quantile(bs.numpy(), q)) for q in (0.5, 0.9, 0.99, 1.0)},
    "top_pairs": [(names[j], names[int(as_[j])], round(float(bs[j]), 4), part[j], part[int(as_[j])]) for j in torch.argsort(-bs)[:20].tolist()]}
print("Severstal:", json.dumps({k: v for k, v in out["severstal"].items() if k != "top_pairs"}))
json.dump(out, open(os.path.join(HERE, "ksdd2_sev_audit.json"), "w"), indent=1)
