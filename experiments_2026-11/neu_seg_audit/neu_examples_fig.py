"""Example figure for the NEU-Seg audit: test image | rotated training duplicate | |difference| | test mask | train mask.
Rows: three typical duplicates (r >= 0.99, masks agree) and two duplicates with disagreeing masks."""
import os, sys, json
import numpy as np
from PIL import Image, ImageDraw
ROOT = os.environ.get("NEU_SEG_DIR", "data/NEU_Seg"); H = os.path.dirname(os.path.abspath(__file__))
P = json.load(open(os.path.join(H, "neu_official_audit.json")))["pairs"]
dup = [p for p in P if p["pearson_r"] >= 0.95]
agree = sorted([p for p in dup if p["defect_iou"] == 1.0], key=lambda p: -p["pearson_r"])[::150][:3]
disagree = sorted([p for p in dup if p["defect_iou"] < 0.6], key=lambda p: p["defect_iou"])[:2]
d8 = lambda a, t: (np.rot90(a, t) if t < 4 else np.rot90(a[:, ::-1], t - 4))
pal = np.array([0, 90, 170, 255], np.uint8)
rows = []
for p in agree + disagree:
    a = np.asarray(Image.open(f"{ROOT}/images/test/{p['test']}.jpg").convert("L"))
    b = d8(np.asarray(Image.open(f"{ROOT}/images/training/{p['train']}.jpg").convert("L")), p["transform"])
    ma = pal[np.asarray(Image.open(f"{ROOT}/annotations/test/{p['test']}.png")).clip(0, 3)]
    mb = pal[d8(np.asarray(Image.open(f"{ROOT}/annotations/training/{p['train']}.png")), p["transform"]).clip(0, 3)]
    diff = np.abs(a.astype(int) - b.astype(int)).astype(np.uint8)
    sep = np.full((200, 6), 255, np.uint8)
    row = np.concatenate([a, sep, b, sep, diff, sep, ma, sep, mb], 1)
    canvas = Image.new("L", (row.shape[1], 222), 255); canvas.paste(Image.fromarray(row), (0, 0))
    ImageDraw.Draw(canvas).text((4, 204), f"test {p['test']}  vs  train {p['train']} rotated {90 * p['transform']} deg   r = {p['pearson_r']:.4f}   mask IoU = {p['defect_iou']:.2f}", fill=0)
    rows.append(np.asarray(canvas))
hdr = Image.new("L", (rows[0].shape[1], 20), 255)
for k, s in enumerate(["test image", "training image (rotated)", "|difference|", "test mask", "training mask (rotated)"]):
    ImageDraw.Draw(hdr).text((4 + k * 206, 4), s, fill=0)
Image.fromarray(np.concatenate([np.asarray(hdr)] + rows, 0)).save(os.path.join(H, "neu_leakage_examples.png"))
print([(p["test"], p["train"], p["pearson_r"], p["defect_iou"]) for p in agree + disagree])
