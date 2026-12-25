# NutriScan Stage 2.46 — Build & Runtime Performance Report

- **Generated at:** `2026-12-07T16:28:00+05:30`
- **Build ID:** `e6c7ce63-91e1-4a75-b012-4344caf65cbf` (`preview-lan`, universal release APK)

---

## 1. Measured Android APK Packaging & Build Metrics (Verified on Built APK)

| Metric | Measured Value | Unit / Notes |
|---|---|---|
| Total APK File Size (`app-release.apk`) | `268,745,803` (`256.30 MB`) | `1,340` ZIP entries |
| Bundled ONNX Model (`res/t5.onnx`) | `16,875,863` (`16.09 MB`) | Stored uncompressed (`0%` deflation) |
| Hermes JS Bundle (`assets/index.android.bundle`) | `1,919,492` (`1.83 MB`) | Uncompressed in APK |
| `arm64-v8a` Native ORT Libraries | `36,307,776` + `361,608` | `libonnxruntime.so` + `libonnxruntimejsi.so` |
| `armeabi-v7a` Native ORT Libraries | `25,791,800` + `232,480` | `libonnxruntime.so` + `libonnxruntimejsi.so` |
| `x86` Native ORT Libraries | `43,328,148` + `350,636` | `libonnxruntime.so` + `libonnxruntimejsi.so` |
| `x86_64` Native ORT Libraries | `44,970,176` + `351,936` | `libonnxruntime.so` + `libonnxruntimejsi.so` |
| Total Native ORT `.so` Overhead Across 4 ABIs | `151,694,560` (`144.67 MB`) | Uncompressed in universal preview APK |
| EAS Gradle Release Duration | `8m 23s` | `456` actionable Gradle tasks (`0` failed) |
| EAS Total Cloud Job Duration | `10m 20s` | `10:11:38.197Z` -> `10:21:58.334Z` |

*Note on APK Size:* Because `preview-lan` produces a universal APK with uncompressed JNI libs (`expo.useLegacyPackaging=false`) across all 4 ABIs, the APK is `256.30 MB`. Production `.aab` (`app-bundle`) delivers only the device's matching ABI (e.g., ~`34.97 MB` ORT native libs on `arm64-v8a`).

---

## 2. Host Reference Inference Benchmarks (Stage 2.45 Node CPU Baseline, NOT Android Hardware)

Reported from `stage2_45_performance_benchmark.csv` using `onnxruntime-node@1.24.3` on Windows CPU:
- Cold session load time: `94 ms`
- First inference latency: `5 ms`
- Subsequent 14-class average inference latency: `5 ms`
- 20-scan repeated cached average inference latency: `4.4 ms`
- JS pure-`jpeg-js` decode/resize/crop/normalize average: `333.33 ms`
- Node RSS memory: `45.9 MB` (before load) -> `365.4 MB` (after 15 classes) -> `380.1 MB` (after 35 total scans)

---

## 3. Android Hardware Benchmarks (Unmeasured)

- **On-Device Android Cold Model Load Time:** `NOT_MEASURED_ON_DEVICE`
- **On-Device Android Inference Latency (`arm64-v8a`):** `NOT_MEASURED_ON_DEVICE`
- **On-Device Hermes JS Preprocessing Time (`256px` short-side resize + `jpeg-js`):** `NOT_MEASURED_ON_DEVICE`
- **On-Device Peak PSS/RSS Memory:** `NOT_MEASURED_ON_DEVICE`
