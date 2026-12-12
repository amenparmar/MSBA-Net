"""NEU-Seg train/test overlap audit on the OFFICIAL release files (github.com/DHW-Master/NEU_Seg, commit da8cebe;
local clone verified byte-identical with git hash-object). Read-only on the dataset folder.
For every test image: best-matching training image over the 8 dihedral transforms (search on 50x50 area-downsampled,
zero-mean, unit-norm intensities; verified at the native 200x200 resolution by Pearson r and max |difference|),
and agreement of the two annotation masks after the same transform (pixel accuracy, class-wise IoU, same classes?).
Reference: best match of every test image among the OTHER test images. Writes neu_official_audit.json/.csv."""
import os, sys, json, glob, csv
sys.dont_write_bytecode = True
import numpy as np, torch, torch.nn.functional as F
from PIL import Image
ROOT = sys.argv[1] if len(sys.argv) > 1 else os.environ.get("NEU_SEG_DIR", "data/NEU_Seg")
H = os.path.dirname(os.path.abspath(__file__))
def load(split):
    ids = sorted(os.path.basename(p)[:-4] for p in glob.glob(os.path.join(ROOT, "images", split, "*.jpg")))
    X = np.stack([np.asarray(Image.open(os.path.join(ROOT, "images", split, i + ".jpg")).convert("L")) for i in ids])
    M = np.stack([np.asarray(Image.open(os.path.join(ROOT, "annotations", split, i + ".png"))) for i in ids])
    return ids, X, M
Itr, Xtr, Mtr = load("training"); Ite, Xte, Mte = load("test")
d8 = lambda a: [np.rot90(a, k) for k in range(4)] + [np.rot90(a[:, ::-1], k) for k in range(4)]
dev = "cuda" if torch.cuda.is_available() else "cpu"
def vec(X):
    y = F.interpolate(torch.from_numpy(np.ascontiguousarray(X)).float()[:, None], size=(50, 50), mode="area").flatten(1)
    return F.normalize(y - y.mean(1, keepdim=True), dim=1)
Vtr = torch.stack([vec(np.stack([d8(a)[t] for a in Xtr])) for t in range(8)], 1).to(dev)   # (Ntr, 8, 2500)
Vte = vec(Xte).to(dev)
S = torch.einsum("jd,itd->jit", Vte, Vtr)                       # (Nte, Ntr, 8)
best, idx = S.flatten(1).max(1); bi, bt = (idx // 8).cpu().numpy(), (idx % 8).cpu().numpy()
Vte8 = torch.stack([vec(np.stack([d8(a)[t] for a in Xte])) for t in range(8)], 1).to(dev)
R = torch.einsum("jd,itd->jit", Vte, Vte8).amax(-1); R.fill_diagonal_(-2); ref = R.max(1).values.cpu().numpy()
rows = []
for j in range(len(Ite)):
    a = Xte[j].astype(float); b = d8(Xtr[bi[j]])[bt[j]].astype(float)
    r = np.corrcoef(a.ravel(), b.ravel())[0, 1]; md = np.abs(a - b).max(); mad = np.abs(a - b).mean()
    ma, mb = Mte[j], d8(Mtr[bi[j]])[bt[j]]
    ca, cb = sorted(int(v) for v in set(np.unique(ma)) - {0}), sorted(int(v) for v in set(np.unique(mb)) - {0})
    fa, fb = ma > 0, mb > 0; u = (fa | fb).sum()
    rows.append({"test": Ite[j], "train": Itr[bi[j]], "transform": int(bt[j]), "pearson_r": round(float(r), 5),
                 "mean_abs_diff": round(float(mad), 3), "max_abs_diff": int(md), "test_classes": ca, "train_classes": cb,
                 "same_classes": ca == cb, "defect_iou": round(float((fa & fb).sum() / u), 4) if u else 1.0,
                 "pixel_label_agreement": round(float((ma == mb).mean()), 4), "ref_best_test_r50": round(float(ref[j]), 4)})
r = np.array([x["pearson_r"] for x in rows]); mad = np.array([x["mean_abs_diff"] for x in rows])
dup = r >= 0.95
out = {"source": "github.com/DHW-Master/NEU_Seg commit da8cebe (local clone, files verified with git hash-object)",
       "n_train": len(Itr), "n_test": len(Ite), "image_size": list(Xte.shape[1:]),
       "n_test_r_ge": {str(t): int((r >= t).sum()) for t in (0.9, 0.95, 0.98, 0.99, 0.999)},
       "n_test_ref_r50_ge": {str(t): int((ref >= t).sum()) for t in (0.9, 0.95, 0.98, 0.99)},
       "n_test_mean_abs_diff_le_1": int((mad <= 1).sum()), "n_test_mean_abs_diff_le_3": int((mad <= 3).sum()),
       "transform_of_duplicates": {int(k): int(((np.array([x["transform"] for x in rows]) == k) & dup).sum()) for k in range(8)},
       "distinct_train_images_matched": int(len({x["train"] for x, d in zip(rows, dup) if d})),
       "duplicates_same_classes": int(sum(x["same_classes"] for x, d in zip(rows, dup) if d)),
       "duplicates_defect_iou_quantiles": {q: float(np.quantile([x["defect_iou"] for x, d in zip(rows, dup) if d], q)) for q in (0.05, 0.1, 0.25, 0.5)},
       "duplicates_defect_iou_lt_0.9": int(sum(x["defect_iou"] < 0.9 for x, d in zip(rows, dup) if d)),
       "duplicates_defect_iou_lt_0.5": int(sum(x["defect_iou"] < 0.5 for x, d in zip(rows, dup) if d))}
json.dump({**out, "pairs": rows}, open(os.path.join(H, "neu_official_audit.json"), "w"), indent=1)
with open(os.path.join(H, "neu_official_audit.csv"), "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
print(json.dumps(out, indent=1))
