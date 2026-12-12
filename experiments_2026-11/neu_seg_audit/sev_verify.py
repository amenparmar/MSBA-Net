"""Stricter check of the Severstal near-duplicate candidates: Pearson r of HIGH-PASS images (image minus a 15x15 box
blur, i.e. fine texture only, illumination removed) at 128x800, best of the 4 shape-preserving transforms.
Candidates = each image's best whole-image match from ksdd2_sev_audit.py (recomputed here, r >= 0.95).
Reference: the same high-pass r for random image pairs. Writes sev_verify.json and a montage of top / borderline pairs."""
import os, sys, json
sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.dirname(HERE))
import numpy as np, torch, torch.nn.functional as F
import common as C
imgs = np.load(os.path.join(C.CACHE, "severstal_images.npy"), mmap_mode="r")
split = json.load(open(os.path.join(C.CACHE, "severstal_split.json"))); names = split["names"]
part = np.empty(len(names), dtype=object)
for k in ("train", "val", "test"):
    part[split[k]] = k
T4 = [lambda x: x, lambda x: x.flip(-1), lambda x: x.flip(-2), lambda x: x.flip(-1).flip(-2)]
def lowv(x):
    y = F.interpolate(x[:, None].float(), size=(32, 200), mode="area").flatten(1); return F.normalize(y - y.mean(1, keepdim=True), dim=1)
V = torch.cat([lowv(torch.from_numpy(np.ascontiguousarray(imgs[i:i + 256]))) for i in range(0, len(imgs), 256)]).half().to(C.DEV)
V4 = torch.stack([torch.cat([lowv(t(torch.from_numpy(np.ascontiguousarray(imgs[i:i + 256])))) for i in range(0, len(imgs), 256)]) for t in T4], 1).half().to(C.DEV)
cand = []
for a in range(0, len(V), 256):
    s = torch.einsum("jd,itd->jit", V[a:a + 256], V4).amax(-1); s[torch.arange(s.shape[0]), torch.arange(a, a + s.shape[0])] = -2
    m, i = s.max(1)
    cand += [(a + j, int(i[j])) for j in range(len(m)) if m[j] >= 0.95]
del V, V4; torch.cuda.empty_cache()
def hp(i):
    x = torch.from_numpy(np.ascontiguousarray(imgs[i])).float()[None, None]
    x = F.interpolate(x, size=(128, 800), mode="area"); x = x - F.avg_pool2d(x, 15, 1, 7, count_include_pad=False)
    return x[0, 0]
def hpr(i, j):
    a = hp(i).flatten(); a = (a - a.mean()) / (a.norm() + 1e-6)
    best = -1
    for t in T4:
        b = t(hp(j)).flatten(); b = (b - b.mean()) / (b.norm() + 1e-6); best = max(best, float((a * b).sum()))
    return best
pairs = {tuple(sorted(p)) for p in cand}
res = [(i, j, hpr(i, j)) for i, j in pairs]
rng = np.random.default_rng(0); ref = [hpr(int(i), int(j)) for i, j in rng.integers(0, len(names), (300, 2)) if i != j]
r = np.array([x[2] for x in res]); refa = np.array(ref)
dup = [(i, j, v) for i, j, v in res if v >= 0.9]
inv = {}
for i, j, v in dup:
    inv.setdefault(i, set()).add(j); inv.setdefault(j, set()).add(i)
test_dup = {k for k in inv if part[k] == "test" and any(part[o] != "test" for o in inv[k])}
out = {"candidate_pairs_lowres_r_ge_0.95": len(pairs), "highpass_r_quantiles_candidates": {q: float(np.quantile(r, q)) for q in (0.1, 0.5, 0.9, 0.99)},
       "highpass_r_quantiles_random_pairs": {q: float(np.quantile(refa, q)) for q in (0.5, 0.9, 0.99, 1.0)},
       "pairs_highpass_r_ge": {str(t): int((r >= t).sum()) for t in (0.5, 0.7, 0.9, 0.95)},
       "images_in_highpass_dup_pairs_r_ge_0.9": len(inv), "our_test_images_with_dup_in_train_or_val": len(test_dup),
       "top_pairs": [(names[i], names[j], round(v, 4), part[i], part[j]) for i, j, v in sorted(res, key=lambda x: -x[2])[:20]]}
json.dump(out, open(os.path.join(HERE, "sev_verify.json"), "w"), indent=1)
print(json.dumps({k: v for k, v in out.items() if k != "top_pairs"}, indent=1)); print(out["top_pairs"][:8])
from PIL import Image
srt = sorted(res, key=lambda x: -x[2]); pick = [srt[0], srt[min(50, len(srt) - 1)], srt[min(200, len(srt) - 1)], srt[len(srt) // 2], srt[-1]]
rows = []
for i, j, v in pick:
    a = np.asarray(imgs[i])[:, :800]; b = np.asarray(imgs[j])[:, :800]
    rows += [a, b, np.full((8, 800), 255, np.uint8)]
Image.fromarray(np.concatenate(rows, 0)).resize((800, sum(x.shape[0] for x in rows) // 2)).save(os.path.join(HERE, "sev_pairs.png"))
print("montage rows (high-pass r):", [round(v, 3) for _, _, v in pick])
