"""Group all 4470 official NEU-Seg images (3630 training + 840 test) into 'scenes': connected components of the graph
whose edges join two images with Pearson r >= 0.95 under the best of the 8 dihedral transforms (64x64 search).
Builds two splits of equal size (seed 0):
  image : random split by image (test 840, val 363, train 3267) - same procedure as the official random split;
  scene : split by scene, all rotations of a scene in the same part, sizes matched as closely as possible.
Writes neu_scenes.json (scene id per image, statistics, both splits)."""
import os, sys, json
sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.dirname(HERE))
import numpy as np, torch, torch.nn.functional as F
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
import common as C


def d8(x):
    return torch.stack([torch.rot90(x, k, (1, 2)) for k in range(4)] + [torch.rot90(x.flip(2), k, (1, 2)) for k in range(4)], 1)


def vec(x, s=64):
    sh = x.shape; y = F.interpolate(x.reshape(-1, 1, *sh[-2:]).float(), size=(s, s), mode="area").flatten(1)
    return F.normalize(y - y.mean(1, keepdim=True), dim=1).reshape(*sh[:-2], -1)


tr = torch.load(C.NEU_TRAIN, map_location="cpu"); te = torch.load(C.NEU_TEST, map_location="cpu")
X = torch.cat([tr["images"], te["images"]]); ids = [("training", s) for s in tr["stems"]] + [("test", s) for s in te["stems"]]
N = len(ids); V = vec(X).to(C.DEV); V8 = vec(d8(X)).to(C.DEV)
rows, cols = [], []
for a in range(0, N, 256):
    s = torch.einsum("jd,itd->jit", V[a:a + 256], V8).amax(-1)
    j, i = (s >= 0.95).nonzero(as_tuple=True); rows += (j + a).tolist(); cols += i.tolist()
n, lab = connected_components(coo_matrix((np.ones(len(rows)), (rows, cols)), shape=(N, N)), directed=False)
sizes = np.bincount(lab)
is_te = np.array([p == "test" for p, _ in ids])
mixed = sum(1 for g in range(n) if is_te[lab == g].any() and (~is_te[lab == g]).any())
test_only = sum(1 for g in range(n) if is_te[lab == g].all())
stats = {"n_images": N, "n_scenes": int(n), "scene_size_counts": {int(k): int((sizes == k).sum()) for k in np.unique(sizes)},
         "scenes_in_both_official_splits": int(mixed), "scenes_only_in_official_test": int(test_only),
         "official_test_images_in_mixed_scenes": int(sum(is_te[lab == g].sum() for g in range(n) if is_te[lab == g].any() and (~is_te[lab == g]).any()))}
print(json.dumps(stats, indent=1))
rng = np.random.default_rng(0)
# image-level split (same sizes as the official protocol)
perm = rng.permutation(N).tolist(); img = {"test": perm[:840], "val": perm[840:840 + 363], "train": perm[840 + 363:]}
# scene-level split: shuffle scenes, fill test then val up to the target sizes
order = rng.permutation(n).tolist(); scn = {"test": [], "val": [], "train": []}
for g in order:
    members = np.nonzero(lab == g)[0].tolist()
    part = "test" if len(scn["test"]) + len(members) <= 840 and len(scn["test"]) < 840 else \
           "val" if len(scn["val"]) + len(members) <= 363 and len(scn["val"]) < 363 else "train"
    scn[part] += members
leak = lambda sp: int(len(set(lab[sp["test"]]) & set(lab[sp["train"] + sp["val"]])))
stats["split_sizes"] = {"image": {k: len(v) for k, v in img.items()}, "scene": {k: len(v) for k, v in scn.items()}}
stats["test_scenes_shared_with_train_or_val"] = {"image": leak(img), "scene": leak(scn)}
print(json.dumps({k: stats[k] for k in ("split_sizes", "test_scenes_shared_with_train_or_val")}, indent=1))
json.dump({"stats": stats, "rule": "connected components, Pearson r >= 0.95 over 8 dihedral transforms, 64x64",
           "ids": [f"{p}/{s}" for p, s in ids], "scene": lab.tolist(), "split_image": img, "split_scene": scn},
          open(os.path.join(HERE, "neu_scenes.json"), "w"))
