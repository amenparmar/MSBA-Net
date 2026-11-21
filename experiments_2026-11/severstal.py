"""Severstal steel defect segmentation: second real dataset (all seven models x 3 seeds).

Data (downloaded by the author from Kaggle, competition 'severstal-steel-defect-detection'):
  <SEVERSTAL_DIR>/train.csv            ImageId, ClassId (1-4), EncodedPixels (column-major RLE, 1-indexed)
  <SEVERSTAL_DIR>/train_images/*.jpg   256 x 1600 grayscale steel images (images without rows in train.csv are defect-free)
Kaggle's test labels are not public, so the 12,568 labelled images are split once (seed 0) into 70 % train,
10 % validation, 20 % test, identically for every run.

Protocol (fixed before any Severstal result was seen):
  * same models, optimiser, schedule, loss family and seeds as NEU-Seg (AdamW 1e-3/1e-4, cosine, batch 16, bf16,
    CE + mDice + 0.5 focal [+ 0.4 boundary for boundary-supervised models]), 5 classes (background + 4 defects);
  * training on 256 x 256 crops (one per image per epoch; for images with defects the crop contains a randomly chosen
    defect column, otherwise uniform), random horizontal / vertical flips; 30 epochs; best-validation checkpoint;
  * validation and test on the full 256 x 1600 images;
  * metrics: pooled per-class IoU / Dice, mIoU over the four defect classes, Kaggle mean Dice over (image, class) pairs,
    and small-defect analysis: recall of ground-truth connected components (8-connectivity, per class) in the
    pre-set area bins <=256, 257-1024, 1025-4096, >4096 px (a component counts as found when >= 50 % of its pixels
    are predicted as its class), plus the number of predicted components that touch no ground truth of their class.
Usage:  python severstal.py <SEVERSTAL_DIR> [--seeds 42,100,2026] [--models ...] [--epochs 30]
"""
import os, sys, json, time, argparse, traceback
sys.dont_write_bytecode = True
import numpy as np, torch
import torch.nn.functional as F
from PIL import Image
from scipy import ndimage
import common as C

NC = 5
BINS = [(1, 256), (257, 1024), (1025, 4096), (4097, 10 ** 9)]
BIN_NAMES = ["<=256", "257-1024", "1025-4096", ">4096"]
ALL_MODELS = ["UNet", "UNetPlusPlus", "AttUNet", "DeepLabV3Plus", "HRNetW18", "SegFormerB1", "MSBANet"]
LOG = os.path.join(C.HERE, "severstal.log")
EPOCH_LOG = os.environ.get("EPOCH_LOG")


def log(msg):
    line = time.strftime("%H:%M:%S ") + msg
    print(line, flush=True); open(LOG, "a", encoding="utf-8").write(line + "\n")


def rle_decode(rle, h=256, w=1600):
    s = np.asarray(rle.split(), dtype=np.int64); starts, lens = s[0::2] - 1, s[1::2]
    m = np.zeros(h * w, np.uint8)
    for a, l in zip(starts, lens):
        m[a:a + l] = 1
    return m.reshape((w, h)).T          # column-major


def load(root):
    """Decodes everything once into cache/severstal_{images,masks}.npy (uint8) + split index file."""
    ip, mp, sp = (os.path.join(C.CACHE, f"severstal_{k}") for k in ("images.npy", "masks.npy", "split.json"))
    if not (os.path.exists(ip) and os.path.exists(mp) and os.path.exists(sp)):
        import csv
        rows = {}
        with open(os.path.join(root, "train.csv"), newline="") as f:
            r = csv.DictReader(f)
            for row in r:
                if row["EncodedPixels"].strip():
                    rows.setdefault(row["ImageId"], []).append((int(row["ClassId"]), row["EncodedPixels"]))
        names = sorted(n for n in os.listdir(os.path.join(root, "train_images")) if n.lower().endswith(".jpg"))
        missing = set(rows) - set(names)
        if missing:
            sys.exit(f"STOP: {len(missing)} images in train.csv are missing from train_images/")
        imgs = np.lib.format.open_memmap(ip + ".tmp", "w+", np.uint8, (len(names), 256, 1600))
        msks = np.lib.format.open_memmap(mp + ".tmp", "w+", np.uint8, (len(names), 256, 1600))
        for i, n in enumerate(names):
            a = np.asarray(Image.open(os.path.join(root, "train_images", n)).convert("L"))
            if a.shape != (256, 1600):
                sys.exit(f"STOP: {n} has shape {a.shape}")
            imgs[i] = a; m = np.zeros((256, 1600), np.uint8)
            for c, rle in rows.get(n, []):
                m[rle_decode(rle) > 0] = c
            msks[i] = m
            if i % 2000 == 0:
                log(f"decoded {i}/{len(names)}")
        imgs.flush(); msks.flush(); del imgs, msks
        os.replace(ip + ".tmp", ip); os.replace(mp + ".tmp", mp)
        perm = np.random.default_rng(0).permutation(len(names)).tolist()
        ntr, nva = int(0.7 * len(names)), int(0.1 * len(names))
        json.dump({"names": names, "train": sorted(perm[:ntr]), "val": sorted(perm[ntr:ntr + nva]),
                   "test": sorted(perm[ntr + nva:]), "n_with_defects": len(rows)}, open(sp, "w"))
    split = json.load(open(sp))
    return np.load(ip, mmap_mode="r"), np.load(mp, mmap_mode="r"), split


def boundary(fg):
    """Boundary target as in the author's dataset.py: dilation(2 iter) - erosion(1 iter), cross element, on GPU."""
    k = torch.tensor([[0, 1, 0], [1, 1, 1], [0, 1, 0]], dtype=fg.dtype, device=fg.device).view(1, 1, 3, 3)
    d = fg
    for _ in range(2):
        d = (F.conv2d(d, k, padding=1) > 0).to(fg.dtype)
    e = 1 - (F.conv2d(F.pad(1 - fg, (1, 1, 1, 1), value=1.0), k) > 0).to(fg.dtype)
    return (d - e).clamp(0, 1)


@torch.no_grad()
def predict_full(model, imgs, idx, bs=4):
    model.eval()
    for i in range(0, len(idx), bs):
        x = torch.from_numpy(np.stack([imgs[j] for j in idx[i:i + bs]])).to(C.DEV).unsqueeze(1).float() / 255.0
        with torch.autocast("cuda", dtype=torch.bfloat16):
            lg, _ = model(x)
        yield idx[i:i + bs], lg.float().argmax(1).to(torch.uint8).cpu().numpy()


def evaluate(model, imgs, msks, idx, small=False):
    cm = np.zeros((NC, NC), np.int64); kdice = []
    found = np.zeros((4, len(BINS)), np.int64); total = np.zeros((4, len(BINS)), np.int64); fp_comp = np.zeros(4, np.int64)
    st = np.ones((3, 3), bool)
    for ids, P in predict_full(model, imgs, idx):
        for j, p in zip(ids, P):
            y = np.asarray(msks[j])
            cm += np.bincount(y.ravel().astype(np.int64) * NC + p.ravel(), minlength=NC * NC).reshape(NC, NC)
            for c in range(1, NC):
                g, q = y == c, p == c; s = g.sum() + q.sum()
                kdice.append(1.0 if s == 0 else 2 * (g & q).sum() / s)
                if not small:
                    continue
                if g.any():
                    lab, n = ndimage.label(g, st)
                    if n:
                        area = np.bincount(lab.ravel(), minlength=n + 1)[1:]
                        hit = np.bincount(lab.ravel(), weights=q.ravel(), minlength=n + 1)[1:]
                        for b, (lo, hi) in enumerate(BINS):
                            sel = (area >= lo) & (area <= hi)
                            total[c - 1, b] += sel.sum(); found[c - 1, b] += (sel & (hit >= 0.5 * area)).sum()
                if q.any():
                    lab, n = ndimage.label(q, st)
                    if n:
                        ov = np.bincount(lab.ravel(), weights=g.ravel(), minlength=n + 1)[1:]
                        fp_comp[c - 1] += int((ov == 0).sum())
    tp = np.diag(cm).astype(float); fp = cm.sum(0) - tp; fn = cm.sum(1) - tp
    u = tp + fp + fn                                   # a class absent from both GT and prediction is not scored
    iou = np.where(u > 0, 100 * tp / np.maximum(u, 1), np.nan); dice = np.where(u > 0, 100 * 2 * tp / np.maximum(2 * tp + fp + fn, 1), np.nan)
    out = {"iou_per_class": iou.tolist(), "dice_per_class": dice.tolist(), "miou_defects": float(np.nanmean(iou[1:])),
           "mdice_defects": float(np.nanmean(dice[1:])), "kaggle_mean_dice": float(100 * np.mean(kdice))}
    if small:
        out["components"] = {"bins": BIN_NAMES, "total": total.tolist(), "found": found.tolist(),
                             "recall_all_classes": [float(100 * found[:, b].sum() / max(total[:, b].sum(), 1)) for b in range(len(BINS))],
                             "false_components": fp_comp.tolist()}
    return out


def crop_columns(msks, idx):
    """Per training image: array of columns that contain a defect (empty if defect-free)."""
    p = os.path.join(C.CACHE, "severstal_defect_cols.npy")
    if os.path.exists(p):
        return np.load(p, allow_pickle=True).tolist()
    cols = [np.flatnonzero(np.asarray(msks[j]).any(0)).astype(np.int16) for j in idx]
    np.save(p, np.array(cols, dtype=object), allow_pickle=True)
    return cols


def train(run_id, model_name, imgs, msks, split, cols, timgs, tmsks, epochs, seed):
    out_p = os.path.join(C.RUNS, run_id + ".json")
    if os.path.exists(out_p):
        return json.load(open(out_p))
    C.set_seed(seed)
    model = C.MODELS[model_name](NC).to(C.DEV)
    use_b = model_name in C.HAS_BOUNDARY
    crit = C.MultiClassComposite(NC, 0.4).to(C.DEV)
    # pretrained-encoder models: encoder at 0.1x learning rate (as for NEU-Seg / KolektorSDD2)
    opt = torch.optim.AdamW(model.param_groups(1e-3) if hasattr(model, "param_groups") else model.parameters(),
                            lr=1e-3, weight_decay=1e-4)
    sch = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=epochs)
    rng = np.random.default_rng(seed); tr = split["train"]
    hist = {"train_loss": [], "val_iou": [], "epoch_s": []}; best, best_state = -1.0, None
    for ep in range(epochs):
        t0 = time.time(); model.train(); tl = nb = 0
        order = rng.permutation(len(tr))
        for i in range(0, len(order), 16):
            xb, yb = [], []
            for k in order[i:i + 16]:
                c = cols[k]
                if len(c):
                    col = int(c[rng.integers(len(c))]); x0 = int(rng.integers(max(0, col - 255), min(col, 1600 - 256) + 1))
                else:
                    x0 = int(rng.integers(0, 1600 - 256 + 1))
                j = tr[k]; xb.append(imgs[j][:, x0:x0 + 256]); yb.append(msks[j][:, x0:x0 + 256])
            x = torch.from_numpy(np.stack(xb)).to(C.DEV).unsqueeze(1).float() / 255.0
            y = torch.from_numpy(np.stack(yb)).to(C.DEV).long()
            if rng.random() < 0.5:
                x, y = x.flip(-1), y.flip(-1)
            if rng.random() < 0.5:
                x, y = x.flip(-2), y.flip(-2)
            opt.zero_grad(set_to_none=True)
            with torch.autocast("cuda", dtype=torch.bfloat16):
                pm, pb = model(x)
            pm = pm.float()
            loss = crit(pm, y, pb.float(), boundary((y > 0).float().unsqueeze(1))) if use_b else crit(pm, y)
            if hasattr(model, "aux_loss"):                  # MSBA-Net v3 (2026-11-21): width head (+ routing) loss
                loss = loss + model.aux_loss(pb, y)
            loss.backward(); opt.step(); tl += loss.item(); nb += 1
        sch.step()
        v = evaluate(model, imgs, msks, split["val"])["miou_defects"]
        hist["train_loss"].append(tl / nb); hist["val_iou"].append(v); hist["epoch_s"].append(time.time() - t0)
        if EPOCH_LOG:
            open(EPOCH_LOG, "a").write(f"{time.strftime('%H:%M:%S')} {run_id} ep {ep + 1}/{epochs} loss {tl / nb:.4f} val {v:.2f} ({time.time() - t0:.0f}s)" + "\n")
        if v > best:
            best = v; best_state = {k: t.detach().clone() for k, t in model.state_dict().items()}
    model.load_state_dict(best_state)
    torch.save(best_state, os.path.join(C.RUNS, run_id + ".pth"))
    res = {"run_id": run_id, "model": model_name, "seed": seed, "epochs": epochs, "dataset": "severstal",
           "best_val": best, "best_epoch": int(np.argmax(hist["val_iou"])) + 1, "history": hist,
           "test": {"test": evaluate(model, timgs, tmsks, split["test"], small=True)}}
    json.dump(res, open(out_p, "w"), indent=1)
    del model, opt; torch.cuda.empty_cache()
    return res


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("root"); ap.add_argument("--seeds", default="42,100,2026")
    ap.add_argument("--models", default=",".join(ALL_MODELS)); ap.add_argument("--epochs", type=int, default=30)
    ap.add_argument("--prefix", default="sev")
    a = ap.parse_args()
    imgs, msks, split = load(a.root)
    log(f"Severstal: {len(split['names'])} images ({split['n_with_defects']} with defects); "
        f"train {len(split['train'])} / val {len(split['val'])} / test {len(split['test'])}")
    imgs = np.ascontiguousarray(imgs); msks = np.ascontiguousarray(msks)       # ~10 GB in RAM
    cols = crop_columns(msks, split["train"])
    plan = [(s, m) for s in map(int, a.seeds.split(",")) for m in a.models.split(",")]
    for i, (s, m) in enumerate(plan, 1):
        rid = f"{a.prefix}_{m}_s{s}"
        if os.path.exists(os.path.join(C.RUNS, rid + ".json")):
            continue
        t0 = time.time()
        try:
            r = train(rid, m, imgs, msks, split, cols, imgs, msks, a.epochs, s)
            t = r["test"]["test"]
            log(f"[{i}/{len(plan)}] {rid}: best ep {r['best_epoch']} val {r['best_val']:.2f} | test mIoU {t['miou_defects']:.2f} "
                f"kaggleDice {t['kaggle_mean_dice']:.2f} comp-recall {[round(x, 1) for x in t['components']['recall_all_classes']]} "
                f"({(time.time() - t0) / 60:.1f} min)")
        except Exception:
            log(f"[{i}/{len(plan)}] {rid}: FAILED\n" + traceback.format_exc())
    log("ALL DONE")
