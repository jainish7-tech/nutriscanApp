# NutriScan Stage 2.41 — Pretrained Weights & License Verification Audit

- **Audited at:** `2026-12-07T13:07:01+05:30`
- **Network Download Performed During Audit:** `NO` (strictly read-only cache check)
- **Proposed Checkpoint Identifier:** `torchvision.models.MobileNet_V3_Large_Weights.IMAGENET1K_V2` (`torchvision 0.29.2+cpu`)
- **Canonical Upstream URL:** `https://download.pytorch.org/models/mobilenet_v3_large-5c1a4163.pth`
- **Local Cache Path:** `C:\Users\Jainish\.cache\torch\hub\checkpoints\mobilenet_v3_large-5c1a4163.pth`
- **Already Cached Locally?:** **`True`** (`22,132,113` bytes / `21.11 MB`)
- **Local Checkpoint SHA-256:** `5c1a416349c4cf298f2a6a5e2600ed0ee55e604713578f5e74e6bc8bcaef7997` (matches expected filename prefix `5c1a4163`: `True`)
- **Expected Architecture Parameters:** `5,483,032` ImageNet-1K (`1000` classes -> `4,221,247` after 15-class classifier replacement); ImageNet-1K acc@1=`75.274%`
- **Software Distribution License (`torchvision`):** `BSD` (`BSD-3-Clause` code & model weight distribution)

## License & Redistribution Risk Assessment
- TorchVision's Python implementation and checkpoint release mechanism are distributed under the **BSD-3-Clause** license (`PASS` for local research and evaluation, offline ready).
- **Uncertainty / Caveat:** The `IMAGENET1K_V2` weights were trained on **ImageNet-1K**, whose upstream dataset access terms are non-commercial academic/research. While TorchVision releases trained weights without copying raw ImageNet images, any **commercial app distribution or weight redistribution** of NutriScan derived from `IMAGENET1K_V2` should undergo explicit legal/compliance sign-off prior to commercial release.
