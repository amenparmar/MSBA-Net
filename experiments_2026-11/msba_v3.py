"""MSBA-Net v3: width-guided scale routing (author request 2026-11-21: make the architecture novel and stronger).

Motivation (why_analysis.json): the gain of the multi-scale modules over the same-encoder U-Net depends on defect
width (largest on thin/small NEU-Seg defects, a loss on large KolektorSDD2 defects), while the boundary loss gives
no measurable gain. v3 therefore replaces the boundary stream by a WIDTH stream and lets the predicted geometry
choose the receptive field:

  * Width target (no new labels): for every defect pixel, its chessboard distance to the nearest non-defect pixel,
    computed on the GPU from the mask by repeated 3x3 erosion and capped at K = 24 px; normalised to [0, 1].
  * Width head on the last decoder features (BCE with the normalised width map), replacing BAS + boundary loss.
  * Routed MSFP: the four MSFP branches (1x1, 3x3 with r = 1, 2, 4) are mixed by per-pixel softmax weights from a
    1x1 router instead of a fixed concatenation; the router is supervised on defect pixels so that its expected
    dilation  sum_i w_i r_i  (r = 0, 1, 2, 4) matches the local half-width at that stage, min(d / stride, 4).
  * Width-gated fusion: in the last decoder stage, the predicted width map g decides per pixel between a fine
    full-resolution detail path (E1) and a wide context path (bottleneck after CA): (1 - g) detail + g context.
  * Zero-initialised residual gates: every module output enters as  x + gamma * f(x)  with gamma = 0 at the start,
    so training starts from the plain pretrained U-Net and a module is only used where it lowers the loss.

Same encoder, decoder widths, optimiser and schedule as MSBANetR34 / UNetPretrained (msba_pretrained.py).
Variants (flags) are compared on validation data only; all are reported.
"""
import torch
import torch.nn as nn
import torch.nn.functional as F
import torchvision
from models import ConvBlock, MultiScaleFeaturePreservation, BoundaryAwareFusion
from msba_v2 import DilatedContext
from msba_pretrained import MSBANetR34

K_WIDTH = 24                       # cap of the width target (px); wider regions count as "large"
RATES = (0.0, 1.0, 2.0, 4.0)        # receptive-field index of the four MSFP branches (1x1, r = 1, 2, 4)


def width_target(y):
    """y: (B,H,W) class labels or (B,1,H,W) binary mask -> (B,1,H,W) chessboard distance to background, capped."""
    fg = (y > 0).float()
    if fg.dim() == 3:
        fg = fg.unsqueeze(1)
    d = torch.zeros_like(fg); cur = fg
    for _ in range(K_WIDTH):
        cur = -F.max_pool2d(-cur, 3, 1, 1)          # 3x3 erosion
        if cur.sum() == 0:
            break
        d = d + cur
    return d + fg                                   # 1 on the outermost defect pixels, ..., up to K + 1


class Gate(nn.Module):
    """Learnable scalar, zero at initialisation (ReZero-style residual gate)."""
    def __init__(self, init=0.0):
        super().__init__(); self.g = nn.Parameter(torch.tensor(float(init)))

    def forward(self, x):
        return self.g * x


class RoutedMSFP(nn.Module):
    """MSFP branches mixed per pixel by a router; output x + gamma * fuse(sum_i w_i b_i)."""
    def __init__(self, c, route=True, gate=True):
        super().__init__()
        m = MultiScaleFeaturePreservation(c)
        self.br = nn.ModuleList([m.branch1, m.branch2, m.branch3, m.branch4]); self.route = route
        q = c // 4
        self.router = nn.Conv2d(c, 4, 1) if route else None
        self.fuse = nn.Sequential(nn.Conv2d(q if route else c, c, 1, bias=False), nn.BatchNorm2d(c), nn.ReLU(inplace=True))
        self.gate = Gate(0.0) if gate else nn.Identity()
        self.last_w = None

    def forward(self, x):
        bs = [b(x) for b in self.br]
        if self.route:
            w = self.router(x).softmax(1); self.last_w = w
            f = sum(w[:, i:i + 1] * bs[i] for i in range(4))
        else:
            f = torch.cat(bs, 1)
        return x + self.gate(self.fuse(f))


class GatedContext(nn.Module):
    def __init__(self, c, gate=True):
        super().__init__(); self.ctx = DilatedContext(c, mid=c // 4); self.gate = Gate(0.0) if gate else None

    def forward(self, x):
        y = self.ctx(x)
        return y if self.gate is None else x + self.gate(y - x)


class MSBANetV3(nn.Module):
    """route: width-supervised routing in MSFP; wfuse: width-gated detail/context fusion; gate: zero-init gates."""
    def __init__(self, in_channels=1, num_classes=1, pretrained=True, route=True, wfuse=True, gate=True,
                 lam_width=0.4, lam_route=0.1):
        super().__init__()
        r = torchvision.models.resnet34(weights="IMAGENET1K_V1" if pretrained else None)
        c2, c3, c4, cz = 64, 64, 128, 256
        self.route, self.wfuse, self.lw, self.lr_ = route, wfuse, lam_width, lam_route
        self.register_buffer("mean", torch.tensor([0.485, 0.456, 0.406]).view(1, 3, 1, 1))
        self.register_buffer("std", torch.tensor([0.229, 0.224, 0.225]).view(1, 3, 1, 1))
        self.enc1, self.msfp1 = ConvBlock(3, 32), RoutedMSFP(32, route, gate)
        self.stem, self.msfp2 = nn.Sequential(r.conv1, r.bn1, r.relu), RoutedMSFP(c2, route, gate)
        self.pool, self.layer1, self.msfp3 = r.maxpool, r.layer1, RoutedMSFP(c3, route, gate)
        self.layer2, self.msfp4, self.context4 = r.layer2, RoutedMSFP(c4, route, gate), GatedContext(c4, gate)
        self.layer3, self.context = r.layer3, GatedContext(cz, gate)
        self.encoder = nn.ModuleList([r.conv1, r.bn1, self.layer1, self.layer2, self.layer3])
        self.strides = (1, 2, 4, 8)
        self.up4, self.dec4 = nn.ConvTranspose2d(cz, c4, 2, 2), ConvBlock(2 * c4, c4)
        self.up3, self.dec3 = nn.ConvTranspose2d(c4, c3, 2, 2), ConvBlock(2 * c3, c3)
        self.up2, self.dec2 = nn.ConvTranspose2d(c3, c2, 2, 2), ConvBlock(2 * c2, c2)
        self.up1, self.dec1 = nn.ConvTranspose2d(c2, 32, 2, 2), ConvBlock(64, 32)
        self.w_head = nn.Conv2d(32, 1, 1)
        if wfuse:
            self.detail = nn.Sequential(nn.Conv2d(32, 32, 3, padding=1, bias=False), nn.BatchNorm2d(32), nn.ReLU(inplace=True))
            self.ctxp = nn.Sequential(nn.Conv2d(cz, 32, 1, bias=False), nn.BatchNorm2d(32), nn.ReLU(inplace=True))
            self.g_a, self.g_b = nn.Parameter(torch.tensor(4.0)), nn.Parameter(torch.tensor(-2.0))
            self.fgate = Gate(0.0) if gate else nn.Identity()
        self.seg_head = nn.Conv2d(32, num_classes, 1)

    param_groups = MSBANetR34.param_groups

    def forward(self, x):
        H, W = x.shape[-2:]
        x = (x.repeat(1, 3, 1, 1) - self.mean) / self.std
        e1 = self.msfp1(self.enc1(x))
        e2 = self.msfp2(self.stem(x))
        e3 = self.msfp3(self.layer1(self.pool(e2)))
        e4 = self.context4(self.msfp4(self.layer2(e3)))
        z = self.context(self.layer3(e4))
        d4 = self.dec4(torch.cat([self.up4(z), e4], 1))
        d3 = self.dec3(torch.cat([self.up3(d4), e3], 1))
        d2 = self.dec2(torch.cat([self.up2(d3), e2], 1))
        d1 = self.dec1(torch.cat([self.up1(d2), e1], 1))
        wl = self.w_head(d1)
        if self.wfuse:
            g = torch.sigmoid(self.g_a * torch.sigmoid(wl) + self.g_b)
            ctx = F.interpolate(self.ctxp(z), size=(H, W), mode="bilinear", align_corners=False)
            d1 = d1 + self.fgate((1 - g) * self.detail(e1) + g * ctx)
        return self.seg_head(d1), wl

    def aux_loss(self, wl, y):
        """Width-head loss + routing loss (training only; y = class labels or binary mask)."""
        d = width_target(y)
        t = (d / (K_WIDTH + 1)).clamp(0, 1)
        loss = self.lw * F.binary_cross_entropy_with_logits(wl.float(), t)
        if self.route:
            rates = torch.tensor(RATES, device=wl.device).view(1, 4, 1, 1)
            for m, s in zip((self.msfp1, self.msfp2, self.msfp3, self.msfp4), self.strides):
                w = m.last_w.float()
                ds = -F.max_pool2d(-d, s, s) if s > 1 else d          # min-pool: conservative half-width per cell
                fg = (ds > 0).float()
                if fg.sum() == 0:
                    continue
                tgt = (ds / s).clamp(0, 4.0)
                er = (w * rates).sum(1, keepdim=True)
                loss = loss + self.lr_ * ((er - tgt).abs() * fg).sum() / fg.sum() / 4
        return loss


class MSBANetR34NoBGFF(MSBANetR34):
    """Diagnostic: pretrained MSBA-Net without the BGFF gate (BAS and boundary loss kept)."""
    def forward(self, x):
        x = (x.repeat(1, 3, 1, 1) - self.mean) / self.std
        e1 = self.msfp1(self.enc1(x)); e2 = self.msfp2(self.stem(x))
        e3 = self.msfp3(self.layer1(self.pool(e2))); e4 = self.context4(self.msfp4(self.layer2(e3)))
        z = self.context(self.layer3(e4))
        b2 = self.b_conv3(torch.cat([self.b_up3(e3), e2], 1)); b1 = self.b_conv2(torch.cat([self.b_up2(b2), e1], 1))
        d4 = self.dec4(torch.cat([self.up4(z), e4], 1)); d3 = self.dec3(torch.cat([self.up3(d4), e3], 1))
        d2 = self.dec2(torch.cat([self.up2(d3), e2], 1)); d1 = self.dec1(torch.cat([self.up1(d2), e1], 1))
        return self.seg_head(d1), self.b_head(b1)


V3_VARIANTS = {
    "MSBANetV3width": dict(route=False, wfuse=False),     # width head + zero-init gates (MSFP unrouted)
    "MSBANetV3route": dict(route=True, wfuse=False),      # + width-supervised routing
    "MSBANetV3full": dict(route=True, wfuse=True),        # + width-gated fusion
}
