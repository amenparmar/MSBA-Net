"""Paper #1, protocol study: how far do ordinary protocol choices move the NEU-Seg score of the SAME network?
Fixed before any run. OFFICIAL split (common.neu_split: train 3267 / val 363 from the official training part; official
840 test images), because the published numbers use it. One factor is changed at a time from a base protocol.

Base  : ImageNet-pretrained encoder, 256x256 input, 100 epochs, best-validation checkpoint.
Runs  : base | scratch (no pretraining) | in224 | in384 | e30 (30 epochs)
Models: UNetR34 (U-Net, ResNet-34 encoder) and DeepLabV3Plus (ResNet-50). Seeds 42, 100, 2026.
From the same runs, at no cost: checkpoint choice (best validation / last epoch / best epoch ON THE TEST SET) and
counting background in the mean IoU. The test-set-chosen checkpoint is measured as an example of a bad practice; it is
never used to choose anything here.

Notes to state in the paper:
 - 'scratch' changes the weights and, as is usual, the encoder learning rate (pretrained encoder 0.1x; scratch 1x).
 - input size resizes the cached 256x256 tensors (native images are 200x200); logits are resized back, so every score is
   computed on the same 256x256 masks.
 - the official split holds rotated copies of most test scenes in training/validation (neu_scenes.json).
Training is common.train_run unchanged. predict() is wrapped: after each validation pass the test images are also
predicted (eval mode, no gradients, no random numbers) and the confusion matrix is stored in protocol_epochs/<run>.json.
Usage: python protocol_exp.py <model> <config> <seed>"""
import os, sys, json, time
sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.dirname(HERE))
import torch, torch.nn as nn, torch.nn.functional as F, torchvision
import common as C
from msba_pretrained import UNetPretrained

OUT = os.path.join(HERE, "protocol_epochs")
SEEDS, MODELS = (42, 100, 2026), ("UNetR34", "DeepLabV3Plus")
#          pretrained, input scale, epochs
CONFIGS = {"base": (True, 1.0, 100), "scratch": (False, 1.0, 100), "in224": (True, 0.875, 100),
           "in384": (True, 1.5, 100), "e30": (True, 1.0, 30)}
rid_of = lambda m, c, s: f"neuproto-{c}_{m}_s{s}"


class UNetAny(UNetPretrained):
    def __init__(self, pretrained):
        super().__init__(1, 4, pretrained=pretrained); self.pre = pretrained

    def param_groups(self, lr):
        return super().param_groups(lr) if self.pre else [{"params": list(self.parameters()), "lr": lr}]


class DeepLabAny(nn.Module):
    """common.DeepLabV3Plus with a 3-channel stem (grey image replicated, ImageNet normalisation) so that the pretrained
    and scratch versions have exactly the same architecture."""
    def __init__(self, pretrained):
        super().__init__(); self.pre = pretrained
        self.net = C.DeepLabV3Plus(3, 4)
        if pretrained:
            w = torchvision.models.resnet50(weights="IMAGENET1K_V1", replace_stride_with_dilation=[False, False, True])
            n = self.net
            n.stem[0].load_state_dict(w.conv1.state_dict()); n.stem[1].load_state_dict(w.bn1.state_dict())
            for a, b in ((n.l1, w.layer1), (n.l2, w.layer2), (n.l3, w.layer3), (n.l4, w.layer4)):
                a.load_state_dict(b.state_dict())
        self.register_buffer("mean", torch.tensor([0.485, 0.456, 0.406]).view(1, 3, 1, 1))
        self.register_buffer("std", torch.tensor([0.229, 0.224, 0.225]).view(1, 3, 1, 1))

    def param_groups(self, lr):
        if not self.pre:
            return [{"params": list(self.parameters()), "lr": lr}]
        n = self.net; enc = [p for m in (n.stem, n.l1, n.l2, n.l3, n.l4) for p in m.parameters()]; ids = {id(p) for p in enc}
        return [{"params": enc, "lr": lr * 0.1}, {"params": [p for p in self.parameters() if id(p) not in ids], "lr": lr}]

    def forward(self, x):
        return self.net((x.repeat(1, 3, 1, 1) - self.mean) / self.std)


def build(model, config):
    pre, scale, _ = CONFIGS[config]
    net = (UNetAny if model == "UNetR34" else DeepLabAny)(pre)
    return net if scale == 1.0 else C.Upscaled(net, scale)


def confusion(pred, y, nc=4):          # rows = truth, columns = prediction (as in common.multiclass_metrics)
    return torch.bincount(y.flatten() * nc + pred.flatten(), minlength=nc * nc).reshape(nc, nc).tolist()


def run(model, config, seed, data, epochs=None):
    rid = rid_of(model, config, seed); E = epochs or CONFIGS[config][2]; name = f"proto_{model}_{config}"
    if os.path.exists(os.path.join(C.RUNS, rid + ".json")):
        return print(rid, "exists, skipped", flush=True)
    C.MODELS[name] = lambda nc: build(model, config)
    os.makedirs(OUT, exist_ok=True); val, test = data["val"]["image"], data["test"]
    cms, orig = [], C.predict

    def hooked(net, images, nc, bs=16):
        p = orig(net, images, nc, bs)
        if images is val and len(cms) < E:
            cms.append({"val": confusion(p, data["val"]["mask"]), "test": confusion(orig(net, test["image"], nc, bs), test["mask"])})
            json.dump({"run_id": rid, "model": model, "config": config, "seed": seed, "epochs": E, "cm_per_epoch": cms},
                      open(os.path.join(OUT, rid + ".json"), "w"))
        return p
    C.predict = hooked; t0 = time.time()
    try:
        r = C.train_run(rid, name, {"train": data["train"], "val": data["val"]}, E, seed, nc=4, flips=True, test_sets={"test": test})
    finally:
        C.predict = orig
    assert len(cms) == E, "per-epoch log incomplete"
    mem = torch.cuda.max_memory_reserved() / 2**30
    print(f"{rid}: best ep {r['best_epoch']} val {r['best_val']:.2f} test {r['test']['test']['miou_defects']:.2f} "
          f"({(time.time() - t0) / 60:.0f} min, {mem:.1f} GB)", flush=True)
    return r


if __name__ == "__main__":
    m, c, s = sys.argv[1], sys.argv[2], int(sys.argv[3])
    assert m in MODELS and c in CONFIGS
    run(m, c, s, {k: C.neu_split(k) for k in ("train", "val", "test")})
