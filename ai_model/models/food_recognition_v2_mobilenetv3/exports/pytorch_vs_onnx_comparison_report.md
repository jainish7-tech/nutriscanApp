# NutriScan Stage 2.44 — PyTorch vs ONNX Verification & Android Readiness Report

- **Generated at:** `2026-12-07T15:14:35+05:30`
- **Source Checkpoint:** `J:\Nutriscan\ai_model\models\food_recognition_v2_mobilenetv3\checkpoints\best_mobilenetv3_large.pt` (`17,097,707` bytes, SHA-256 `f857fffc2055b7a24b3bed835d0db00238f443dfc2dcc789ec6afcfbbf42393d`)
- **Exported ONNX Model:** `J:\Nutriscan\ai_model\models\food_recognition_v2_mobilenetv3\exports\food_recognition_v2_mobilenetv3.onnx` (`16,875,863` bytes / `16.09 MB`, opset `17`, IR `8`, FP32, single file, SHA-256 `6bee6519a1cf534a5de57986c1fdbae63068e8a69878b1d88b77f31dd694f719`)
- **Verification Dataset:** Validation split only (`stage2_40_val_manifest.csv`, `156` images; held-out test set untouched)

## 1. PyTorch vs ONNX Runtime Numerical & Prediction Equivalence

| Metric | Value | Status |
|---|---:|---|
| Output Tensor Shape | `[156, 15]` | **PASS** |
| NaN / Inf Values | `0` | **PASS** |
| Probability Sums (`== 1.0`) & Bounds (`[0,1]`) | `sum_ok=True, bounds_ok=True` | **PASS** |
| Max Abs Logit Difference | `0.00001234` | **PASS** |
| Mean Abs Logit Difference | `0.00000148` | **PASS** |
| Max Abs Softmax Probability Diff | `0.00000197` | **PASS** |
| Top-1 Prediction Agreement (`156` val imgs) | **`100.00%`** (`156/156`) | **PASS** |
| Top-3 Ordered Agreement | **`100.00%`** (Set: `100.00%`) | **PASS** |
| PyTorch Val Acc / Macro-F1 | `0.859` / `0.8514` | **PASS** |
| ONNX Runtime Val Acc / Macro-F1 | `0.859` / `0.8514` | **PASS** |

## 2. CPU Inference Benchmark (Warmup=10, Repeated=312 single-image runs)

| Runtime | Threads | Size (MB) | Avg (ms) | p50 (ms) | p95 (ms) | Throughput (img/s) | Peak RSS (MB) |
|---|---:|---:|---:|---:|---:|---:|---:|
| PyTorch CPU (`best_mobilenetv3_large.pt`) | 6 | 16.31 | 15.538 | 15.195 | 17.821 | 64.36 | 428.15 |
| ONNX Runtime CPU | 6 | 16.09 | **3.336** | **3.438** | **4.209** | **299.72** | **178.34** |
| ONNX Runtime CPU (1 thread) | 1 | 16.09 | 6.061 | 5.945 | 6.855 | 165.0 | 177.39 |

## 3. Android Compatibility Assessment (`J:\Nutriscan\NutriScanApp` — Read-Only Inspection)
- **Project Stack Observed:** Expo (`~58.1.1`), React Native (`0.88.1`), React (`19.3.0`), `expo-camera`, `expo-image-picker`, `expo-image-manipulator`, with EAS Build (`eas.json` has `developmentClient: true` APK profile and `preview`/`production` profiles).
- **ONNX Runtime Mobile Suitability:** **Suitable via EAS Custom Dev Client / Prebuild (`onnxruntime-react-native`), NOT plain Expo Go** (Expo Go lacks native ONNX C++/JNI AAR binaries). Alternatively, FastAPI (`api.py`) can execute ONNX Runtime on the backend with zero native Android changes.
- **Required Tensor & Preprocessing Contract:** Resize short edge / square to `256`, center-crop `224x224` RGB (`[0, 1]`), normalize `mean=[0.485, 0.456, 0.406]`, `std=[0.229, 0.224, 0.225]`, layout `NCHW` `float32 [1, 3, 224, 224]` -> `logits [1, 15]` -> `softmax` over `model_metadata.json['classes']`.
- **Asset Size Note:** Single self-contained FP32 `.onnx` file (`~16.0 MB`) fits Android APK/AAB asset bundling cleanly without external `.data` files.
