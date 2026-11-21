"""MSBA-Net with an ImageNet-pretrained ResNet-34 encoder (author request 2026-11-19, option (b): compare with
published results, most of which use pretrained backbones). Fixed before any run; not tuned on test data.

Same modules as MSBA-Net v2c (MSFP, Context Aggregation, BAS, BGFF) and the same five-level layout
(E1 full resolution, E2 1/2, E3 1/4, E4 1/8, bottleneck 1/16):
  E1 = ConvBlock(3->32) + MSFP at full resolution (trained from scratch; keeps the full-resolution path)
  E2 = ResNet-34 stem conv1/bn/relu (64, 1/2) + MSFP
  E3 = maxpool + layer1 (64, 1/4) + MSFP
  E4 = layer2 (128, 1/8) + MSFP + CA
  Z  = layer3 (256, 1/16) + CA        (layer4 is not used, as the original network stops at 1/16)
Grayscale input is replicated to three channels and normalised with the ImageNet statistics. The pretrained encoder
gets a 10x lower learning rate than the new layers (param_groups)."""
import torch
import torch.nn as nn
import torch.nn.functional as F
import torchvision
from models import ConvBlock, MultiScaleFeaturePreservation, BoundaryAwareFusion
from msba_v2 import DilatedContext


class MSBANetR34(nn.Module):
    """backbone 'resnet34' (channels 64/64/128/256) or 'resnet50' (64/256/512/1024; added 2026-11-19 as a
    validation-selected candidate). Everything else identical."""
    def __init__(self, in_channels=1, num_classes=1, pretrained=True, backbone="resnet34"):
        super().__init__()
        r = getattr(torchvision.models, backbone)(weights="IMAGENET1K_V1" if pretrained else None)
        c2, c3, c4, cz = (64, 64, 128, 256) if backbone == "resnet34" else (64, 256, 512, 1024)
        self.register_buffer("mean", torch.tensor([0.485, 0.456, 0.406]).view(1, 3, 1, 1))
        self.register_buffer("std", torch.tensor([0.229, 0.224, 0.225]).view(1, 3, 1, 1))
        self.enc1, self.msfp1 = ConvBlock(3, 32), MultiScaleFeaturePreservation(32)
        self.stem, self.msfp2 = nn.Sequential(r.conv1, r.bn1, r.relu), MultiScaleFeaturePreservation(c2)
        self.pool, self.layer1, self.msfp3 = r.maxpool, r.layer1, MultiScaleFeaturePreservation(c3)
        self.layer2, self.msfp4, self.context4 = r.layer2, MultiScaleFeaturePreservation(c4), DilatedContext(c4, mid=c4 // 4)
        self.layer3, self.context = r.layer3, DilatedContext(cz, mid=cz // 4)
        self.encoder = nn.ModuleList([r.conv1, r.bn1, self.layer1, self.layer2, self.layer3])   # pretrained part
        # Boundary-Aware Stream (E3 -> E2 -> E1)
        self.b_up3, self.b_conv3 = nn.ConvTranspose2d(c3, 64, 2, 2), ConvBlock(64 + c2, 64)
        self.b_up2, self.b_conv2 = nn.ConvTranspose2d(64, 32, 2, 2), ConvBlock(64, 32)
        self.b_head = nn.Conv2d(32, 1, 1)
        # decoder
        self.up4, self.dec4 = nn.ConvTranspose2d(cz, c4, 2, 2), ConvBlock(2 * c4, c4)
        self.up3, self.dec3 = nn.ConvTranspose2d(c4, c3, 2, 2), ConvBlock(2 * c3, c3)
        self.up2, self.dec2 = nn.ConvTranspose2d(c3, c2, 2, 2), ConvBlock(2 * c2, c2)
        self.up1, self.dec1 = nn.ConvTranspose2d(c2, 32, 2, 2), ConvBlock(64, 32)
        self.bg_fusion = BoundaryAwareFusion(32, 32)
        self.seg_head = nn.Conv2d(32, num_classes, 1)

    def param_groups(self, lr):
        enc = {id(p) for p in self.encoder.parameters()}
        return [{"params": [p for p in self.parameters() if id(p) in enc], "lr": lr * 0.1},
                {"params": [p for p in self.parameters() if id(p) not in enc], "lr": lr}]

    def forward(self, x):
        x = (x.repeat(1, 3, 1, 1) - self.mean) / self.std
        e1 = self.msfp1(self.enc1(x))
        e2 = self.msfp2(self.stem(x))
        e3 = self.msfp3(self.layer1(self.pool(e2)))
        e4 = self.context4(self.msfp4(self.layer2(e3)))
        z = self.context(self.layer3(e4))
        b2 = self.b_conv3(torch.cat([self.b_up3(e3), e2], 1))
        b1 = self.b_conv2(torch.cat([self.b_up2(b2), e1], 1))
        d4 = self.dec4(torch.cat([self.up4(z), e4], 1))
        d3 = self.dec3(torch.cat([self.up3(d4), e3], 1))
        d2 = self.dec2(torch.cat([self.up2(d3), e2], 1))
        d1 = self.dec1(torch.cat([self.up1(d2), e1], 1))
        return self.seg_head(self.bg_fusion(d1, b1)), self.b_head(b1)


class UNetPretrained(nn.Module):
    """Fair pretrained baseline (2026-11-19): identical encoder (full-resolution ConvBlock + ResNet stages), decoder
    widths and training as MSBANetR34, but without MSFP, Context Aggregation, BAS and BGFF (plain U-Net decoder)."""
    def __init__(self, in_channels=1, num_classes=1, pretrained=True, backbone="resnet34"):
        super().__init__()
        r = getattr(torchvision.models, backbone)(weights="IMAGENET1K_V1" if pretrained else None)
        c2, c3, c4, cz = (64, 64, 128, 256) if backbone == "resnet34" else (64, 256, 512, 1024)
        self.register_buffer("mean", torch.tensor([0.485, 0.456, 0.406]).view(1, 3, 1, 1))
        self.register_buffer("std", torch.tensor([0.229, 0.224, 0.225]).view(1, 3, 1, 1))
        self.enc1 = ConvBlock(3, 32)
        self.stem, self.pool, self.layer1, self.layer2, self.layer3 = nn.Sequential(r.conv1, r.bn1, r.relu), r.maxpool, r.layer1, r.layer2, r.layer3
        self.encoder = nn.ModuleList([r.conv1, r.bn1, self.layer1, self.layer2, self.layer3])
        self.up4, self.dec4 = nn.ConvTranspose2d(cz, c4, 2, 2), ConvBlock(2 * c4, c4)
        self.up3, self.dec3 = nn.ConvTranspose2d(c4, c3, 2, 2), ConvBlock(2 * c3, c3)
        self.up2, self.dec2 = nn.ConvTranspose2d(c3, c2, 2, 2), ConvBlock(2 * c2, c2)
        self.up1, self.dec1 = nn.ConvTranspose2d(c2, 32, 2, 2), ConvBlock(64, 32)
        self.seg_head = nn.Conv2d(32, num_classes, 1)

    param_groups = MSBANetR34.param_groups

    def forward(self, x):
        x = (x.repeat(1, 3, 1, 1) - self.mean) / self.std
        e1 = self.enc1(x); e2 = self.stem(x); e3 = self.layer1(self.pool(e2)); e4 = self.layer2(e3); z = self.layer3(e4)
        d4 = self.dec4(torch.cat([self.up4(z), e4], 1)); d3 = self.dec3(torch.cat([self.up3(d4), e3], 1))
        d2 = self.dec2(torch.cat([self.up2(d3), e2], 1)); d1 = self.dec1(torch.cat([self.up1(d2), e1], 1))
        return self.seg_head(d1), None
