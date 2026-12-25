# NutriScan Stage 2.45 — Android App ONNX Integration Report

- **Generated at:** `2026-12-07T15:26:15+05:30`
- **Bundled ONNX Model Asset SHA-256 Match:** `True` (`6bee6519a1cf534a5de57986c1fdbae63068e8a69878b1d88b77f31dd694f719`)
- **Protected Baseline Assets (`5/5` SHA-256):** `ALL PASS`
- **Automated Test Suite (`tests/*.test.mjs`):** `34 / 34 PASS` (`0` regressions)
- **JS vs Stage 2.44 Python ONNX Top-1 Parity (`15` classes):** `14 / 15`
- **Performance (Node CPU ONNX Runtime):** cold load=`94 ms`, first infer=`5 ms`, cached avg infer=`5 ms`, 20-scan repeat avg=`4.4 ms`, RSS=`45.9 -> 380.1 MB`
- **NOVA & Historical Assets Untouched:** `True` (Barcode + NOVA pipeline untouched in `App.js` & `foodApi.js`).
