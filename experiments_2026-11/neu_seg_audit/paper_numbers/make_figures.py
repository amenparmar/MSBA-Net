"""Paper 1 figures. fig_copies.pdf: official NEU-Seg test images next to their rotated training copy (images read-only from
the official release). fig_protocol.pdf: effect of each protocol choice, per seed, from protocol_stats.json."""
import os, json, numpy as np, matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
from PIL import Image
A = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ""); ROOT = os.environ.get("NEU_SEG_DIR", "data/NEU_Seg")
plt.rcParams.update({"font.size": 8, "font.family": "serif"})
P = json.load(open(A + "neu_official_audit.json"))["pairs"]; dup = [p for p in P if p["pearson_r"] >= 0.95]
ok = sorted([p for p in dup if p["defect_iou"] == 1.0 and p["transform"] in (1, 2)], key=lambda p: -p["pearson_r"])[::150][:2]
bad = sorted([p for p in dup if p["defect_iou"] < 0.6 and p["transform"] in (1, 2, 3)], key=lambda p: p["defect_iou"])[:1]
pal = np.array([0, 90, 170, 255], np.uint8)
fig, ax = plt.subplots(3, 4, figsize=(4.8, 3.75))
for i, p in enumerate(ok + bad):
    a = np.asarray(Image.open(f"{ROOT}/images/test/{p['test']}.jpg").convert("L"))
    b = np.asarray(Image.open(f"{ROOT}/images/training/{p['train']}.jpg").convert("L"))
    ma = pal[np.asarray(Image.open(f"{ROOT}/annotations/test/{p['test']}.png")).clip(0, 3)]
    mb = pal[np.asarray(Image.open(f"{ROOT}/annotations/training/{p['train']}.png")).clip(0, 3)]
    for j, (im, t) in enumerate([(a, f"test {p['test']}"), (b, f"train {p['train']}"), (ma, "test mask"), (mb, "train mask")]):
        ax[i, j].imshow(im, cmap="gray", vmin=0, vmax=255); ax[i, j].set_xticks([]); ax[i, j].set_yticks([]); ax[i, j].set_title(t, fontsize=6.5, pad=2)
    ax[i, 0].set_ylabel(f"{90 * p['transform']}$^\\circ$, r={p['pearson_r']:.3f}\nmask IoU={p['defect_iou']:.2f}", fontsize=6.5)
plt.tight_layout(pad=0.3); plt.savefig("paper/fig_copies.pdf"); plt.close()
print("copies:", [(p["test"], p["train"], p["transform"], p["pearson_r"], p["defect_iou"]) for p in ok + bad])
S = json.load(open(A + "protocol_stats.json"))["effects"]
lab = {"scratch": "no pretraining", "in224": "input 224", "in384": "input 384", "e30": "30 epochs", "checkpoint: last": "last epoch",
       "checkpoint: best_test": "best epoch on test", "background counted": "background in mean"}
order = list(lab); mods = [("UNetR34", "U-Net (R34)", "o", "0.0"), ("DeepLabV3Plus", "DeepLabv3+ (R50)", "s", "0.5")]
fig, ax = plt.subplots(figsize=(4.8, 2.3))
for k, (m, name, mk, col) in enumerate(mods):
    for i, e in enumerate(order):
        r = next(x for x in S if x["model"] == m and x["effect"] == e); y = i + (k - 0.5) * 0.3
        ax.scatter(r["diffs"], [y] * len(r["diffs"]), marker=mk, s=10, facecolor="none", edgecolor=col, lw=0.7)
        ax.plot([r["mean"]] * 2, [y - 0.12, y + 0.12], color=col, lw=1.6, label=name if i == 0 else None)
ax.axvline(0, color="0.6", lw=0.6); ax.set_yticks(range(len(order))); ax.set_yticklabels([lab[e] for e in order]); ax.invert_yaxis()
ax.set_xlabel("change in test mIoU (3 defect classes), percentage points"); ax.legend(frameon=False, fontsize=7, loc="upper right", bbox_to_anchor=(1.0, 0.62))
plt.tight_layout(pad=0.3); plt.savefig("paper/fig_protocol.pdf"); plt.close()
