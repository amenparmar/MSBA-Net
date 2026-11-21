# MSBA-Net v3 — prior-art check (2026-11-21)

Idea: per-pixel routing among the MSFP branches (1x1, r = 1, 2, 4), **supervised by a width map** derived from the
mask (distance to the defect edge), plus width-gated detail/context fusion and zero-initialised residual gates.

Closest work found (web search + reading the methods sections):

| Work | What it does | Difference to v3 |
|---|---|---|
| DAMF-Net (Liu et al., Sensors 26(14) 4360, 2026; doi 10.3390/s26144360; already ref. [12]) | Kernel Selection Fusion Attention: softmax over branches **per channel** (SKNet-style), learned without geometric supervision; ordinary deep supervision (aux. segmentation heads, weight 0.4) | v3 routes **per pixel**, and the routing is **supervised by defect width**; aux. target is width, not segmentation |
| Deep Distance Transform (Wang et al., arXiv 1912.03383, CVPR 2020) | Tubular structures in CT: distances quantised into K scale classes, predicted per pixel, used to refine the segmentation | distance used for shape refinement, not to choose receptive fields inside the encoder; medical CT, not defects |
| Distance transform regression (Audebert et al., arXiv 1909.01671) | distance-map regression as a multi-task regulariser | no scale selection |
| SKNet (Li et al., CVPR 2019) | channel-wise selective kernels | unsupervised, channel-wise |
| ReZero / LayerScale | zero/small-init residual scales | used here as the safety mechanism, not claimed as new |

Claim to use (if v3 wins on validation): "To our knowledge, receptive-field routing supervised by defect width has
not been used for surface-defect segmentation." Cite DAMF-Net, Deep Distance Transform, SKNet, ReZero.
All bib entries must come from Crossref before they are used.
