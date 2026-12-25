# NutriScan Stage 2.40 — Proposed CPU Transfer-Learning Configuration

- **Generated at:** `2026-12-07T13:02:24+05:30`
- **Training Execution Status:** `NOT STARTED` (preparation & audit only)
- **Hardware Profile (Measured):** `AMD64 Family 25 Model 80 Stepping 0, AuthenticAMD` (`12` logical cores, `cuda=False`, `15.35 GB` RAM, `torch 2.15.0+cpu`, `torchvision 0.29.2+cpu`, `onnx 1.23.2`, `onnxruntime 1.32.0`)

## 1. Backbone Comparison (Measured at `batch=16`, `224x224`, `num_threads=6`)

| Architecture | Pretrained Weights | Parameters | FP32 Size | Train Step (16 imgs) | Eval Step (16 imgs) | Est. Compute / Epoch (46 steps) |
|---|---|---:|---:|---:|---:|---:|
| **MobileNetV3-Large (Recommended)** | `IMAGENET1K_V2` | `4,221,247` | `16.10 MB` | **`0.899s`** | **`0.242s`** | **`~41.4s`** |
| EfficientNet-B0 | `IMAGENET1K_V1` | `4,026,763` | `15.36 MB` | `1.603s` | `0.369s` | `~73.7s` |

### Why MobileNetV3-Large?
- Trains **1.78x faster** and evaluates **1.52x faster** on this CPU-only Ryzen machine (`torch 2.15.0+cpu`), keeping a 25-30 epoch run comfortably practical on CPU.
- Available natively in installed `torchvision 0.29.2+cpu` (no `timm` install required) and exports cleanly to ONNX (`onnx 1.23.2` / `onnxruntime 1.32.0`).
- Well-regularized compact capacity (`~4.22M` params) for `730` training images (`~49` imgs/class average).

## 2. Recommended Training Hyperparameters

- **Image Size:** `224 x 224` (`RandomResizedCrop(224)` train, `Resize(256)+CenterCrop(224)` val/test)
- **Batch Size:** `16` (`46` train steps/epoch, `torch.set_num_threads(6)`)
- **Optimizer:** `AdamW` (`weight_decay = 1e-4`)
- **Loss:** `CrossEntropyLoss(label_smoothing=0.1)` with mild inverse-sqrt class weights (`1.8x` class ratio mitigation)
- **Epochs & Schedule (Max 30 epochs):**
  - Phase 1 (Epochs `1-5`): Freeze backbone, train classifier head (`lr = 1e-3`)
  - Phase 2 (Epochs `6-30`): Unfreeze last 4 inverted residual blocks + head (`backbone lr = 1.5e-4`, `head lr = 5e-4`, `CosineAnnealingLR(eta_min=1e-6)`, grad clip `1.0`)
- **Early Stopping:** Monitor `val_macro_f1` (tiebreak `val_loss`), `patience = 6` epochs in Phase 2, `min_delta = 0.002`, restore best checkpoint before single held-out `test` evaluation.
