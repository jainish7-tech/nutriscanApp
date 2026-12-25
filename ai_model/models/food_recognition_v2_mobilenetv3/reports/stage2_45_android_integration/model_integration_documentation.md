# NutriScan Stage 2.45 — Food Recognition Integration Documentation

## Architecture
1. **UI Layer (`src/screens/FoodRecognitionScreen.js`):** Captures photos via `ImagePicker.launchCameraAsync` or picks gallery images via `ImagePicker.launchImageLibraryAsync`. Completely isolated from barcode scanning and NOVA prediction.
2. **Preprocessing & Safety (`src/utils/foodImagePreprocess.js`):** Replicates Stage 2.43/2.44 `Resize(256)` + `CenterCrop(224)` -> `RGB [0,1]` -> ImageNet normalization (`mean=[0.485,0.456,0.406]`, `std=[0.229,0.224,0.225]`) -> `NCHW Float32Array [1,3,224,224]`. Computes Laplacian variance sharpness (`< 45.0` blurry warning) and enforces confirmation gates (`top1 >= 60%` AND `top1 - top2 >= 15% margin`). Low-confidence or blurry images never auto-confirm.
3. **ONNX Session Service (`src/services/foodRecognitionService.js`):** Caches a single `InferenceSession` instance across scans (`getOrCreateFoodSession`) avoiding repeated `16.09 MB` reloads, and resolves confirmed or manually selected dishes against the Indian Food Database (`searchIndianFoods` -> `FoodDetailsScreen` or manual fallback if absent in offline core JSON).
