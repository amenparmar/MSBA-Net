"""Do different NEU-Seg 'scenes' (neu_scenes.json: rotations/flips only) still overlap after a SHIFT? (Reason: the NEU-DET audit
github.com/bigovennnn/steel-defect-benchmark-audit screens quarter turns + translations and reports 223 such pairs.)
CPU only. One image per scene; every pair, 4 quarter turns, shifts up to +-50 px of 200 (overlap >= 60 %).
Stage 1: 50x50 area-downsampled, NCC over the overlap for every shift (grid 4 px), keep >= 0.80.
Stage 2: native 200x200 pixels, shifts +-4 px around the stage-1 optimum: pixel NCC and high-pass NCC (image minus 15x15 box blur).
An overlap = pixel NCC >= 0.95 and high-pass NCC >= 0.90. Reports pairs that cross the parts of the scene split / official split."""
import os, sys, json, time
sys.dont_write_bytecode = True
H = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.dirname(H))
import numpy as np, torch, torch.nn.functional as F
import common as C
torch.set_num_threads(10); t0 = time.time()
S = json.load(open(os.path.join(H, "neu_scenes.json"))); scene = np.array(S["scene"])
tr = torch.load(C.NEU_TRAIN, map_location="cpu"); te = torch.load(C.NEU_TEST, map_location="cpu")
X = torch.cat([tr["images"], te["images"]]).float()[:, None]; assert len(X) == 4470
rep = np.array([np.nonzero(scene == g)[0][0] for g in range(scene.max() + 1)]); n = len(rep)
full = F.interpolate(X[rep], size=(200, 200), mode="area")          # tensors are 256x256 resized copies of the 200x200 originals
hp = full - F.avg_pool2d(full, 15, 1, 7, count_include_pad=False)
lo = F.interpolate(full, size=(50, 50), mode="area")[:, 0]
nz = lambda v: F.normalize(v - v.mean(1, keepdim=True), dim=1)
best = torch.full((4, n, n), -1.0); arg = torch.zeros((4, n, n), dtype=torch.int16)
shifts = [(dy, dx) for dy in range(-12, 13) for dx in range(-12, 13) if (50 - abs(dy)) * (50 - abs(dx)) >= 0.6 * 2500]
cut = lambda z, dy, dx, s: z[..., max(dy, 0):s + min(dy, 0), max(dx, 0):s + min(dx, 0)]
for k in range(4):
    R = torch.rot90(lo, k, (1, 2))
    for q, (dy, dx) in enumerate(shifts):          # a[y+dy, x+dx] ~ b[y, x]
        s = nz(cut(lo, dy, dx, 50).flatten(1)) @ nz(cut(R, -dy, -dx, 50).flatten(1)).T
        m = s > best[k]; best[k][m] = s[m]; arg[k][m] = q
v, kk = best.max(0); cand = [(i, j) for i, j in (v >= 0.80).nonzero().tolist() if i < j]
print(f"{n} scenes, {len(shifts)} shifts; {len(cand)} candidate pairs ({time.time() - t0:.0f}s)", flush=True)


def ncc(a, b):
    a = a - a.mean(); b = b - b.mean(); return float((a * b).sum() / (a.norm() * b.norm() + 1e-6))


out = []
for i, j in cand:
    k = int(kk[i, j]); dy0, dx0 = (4 * z for z in shifts[int(arg[k, i, j])]); r = (-1, 0, 0, 0)
    rb, rh = torch.rot90(full[j, 0], k, (0, 1)), torch.rot90(hp[j, 0], k, (0, 1))
    for dy in range(dy0 - 4, dy0 + 5):
        for dx in range(dx0 - 4, dx0 + 5):
            if abs(dy) > 50 or abs(dx) > 50: continue
            h = ncc(cut(hp[i, 0], dy, dx, 200), cut(rh, -dy, -dx, 200))
            if h > r[0]: r = (h, dy, dx, 0)
    h, dy, dx, _ = r
    out.append((i, j, k * 90, dy, dx, round(ncc(cut(full[i, 0], dy, dx, 200), cut(rb, -dy, -dx, 200)), 4), round(h, 4)))
np_h = np.array([o[6] for o in out]); ov = [o for o in out if o[5] >= .95 and o[6] >= .90]
part = {}
for p, ix in S["split_scene"].items():
    for i in ix: part[int(scene[i])] = p
off = {g: {("test" if i >= 3630 else "train") for i in np.nonzero(scene == g)[0]} for g in range(n)}
cnt = np.bincount(scene)
cross = [o for o in ov if (part[o[0]] == "test") != (part[o[1]] == "test")]
ts = {o[0] if part[o[0]] == "test" else o[1] for o in cross}
print("high-pass NCC quantiles of candidates", np.quantile(np_h, [.1, .5, .9, .99]).round(3) if len(np_h) else None)
print("counts by high-pass threshold", {t: int((np_h >= t).sum()) for t in (.3, .5, .7, .8, .9, .95)})
res = {"rule": __doc__, "n_scenes": n, "candidates": len(cand), "overlapping_scene_pairs": len(ov),
       "scene_split_pairs_test_vs_trainval": len(cross), "scene_split_test_scenes_affected": len(ts),
       "scene_split_test_images_affected": int(sum(cnt[g] for g in ts)), "pairs": ov, "all_candidates": out}
json.dump(res, open(os.path.join(H, "neu_shift_overlap.json"), "w"))
print({k: v for k, v in res.items() if k not in ("rule", "pairs", "all_candidates")}); print(ov[:15]); print(f"{time.time() - t0:.0f}s")
