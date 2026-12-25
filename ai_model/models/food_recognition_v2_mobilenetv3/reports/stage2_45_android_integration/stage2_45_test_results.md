# NutriScan Stage 2.45 — Test Results & Stage 2.44 Parity

- **Generated at:** `2026-12-07T15:26:15+05:30`
- **Automated `node --test tests/*.test.mjs`:** **`34 / 34` PASSED (`0` failures)** — `30` existing regression tests (barcode, NOVA, auth, SecureStore, Indian food DB, diary, light/dark themes, navigation) + `4` new Stage 2.45 real ONNX tests.
- **JS ONNX Runtime vs Stage 2.44 Python ONNX Runtime Top-1 Agreement across 15 classes:** **`14 / 15`** (`12 / 15` Top-1 correct on these 15 validation samples; all `3` misclassifications had `< 60%` confidence and triggered `confirmed=False` manual confirmation warning!).

| Expected Class | Dims | Python ORT Pred | JS ORT Pred | Agree | Confirmed (>=60%) | Prep (ms) | Infer (ms) |
|---|---|---|---|---|---|---|---|
| `biryani` | 1600x1200 | `biryani` (64.1%) | `biryani` (40.7%) | True | False | 160 | 5 |
| `chole_bhature` | 2592x1456 | `chole_bhature` (52.0%) | `chole_bhature` (46.4%) | True | False | 202 | 6 |
| `samosa` | 3264x2448 | `samosa` (98.8%) | `samosa` (95.8%) | True | True | 456 | 5 |
| `dal` | 800x534 | `dosa` (28.3%) | `dosa` (26%) | True | False | 49 | 5 |
| `dhokla` | 2176x2176 | `dhokla` (33.0%) | `dhokla` (36%) | True | False | 236 | 5 |
| `dosa` | 2957x2898 | `dosa` (84.6%) | `dosa` (79.8%) | True | True | 724 | 5 |
| `jalebi` | 990x740 | `jalebi` (79.8%) | `jalebi` (83.8%) | True | True | 107 | 5 |
| `poha` | 4032x3024 | `poha` (76.5%) | `poha` (78.4%) | True | True | 698 | 4 |
| `gulab_jamun` | 1080x810 | `gulab_jamun` (50.3%) | `gulab_jamun` (61%) | True | True | 91 | 5 |
| `naan` | 4032x3024 | `naan` (56.6%) | `naan` (65.9%) | True | True | 746 | 6 |
| `pakora` | 1280x960 | `pakora` (58.7%) | `pakora` (48.4%) | True | False | 90 | 6 |
| `paneer_dish` | 886x960 | `paneer_dish` (40.2%) | `paneer_dish` (34.6%) | True | False | 42 | 5 |
| `pani_puri` | 960x540 | `gulab_jamun` (22.6%) | `gulab_jamun` (25.5%) | True | False | 44 | 5 |
| `pav_bhaji` | 4288x2848 | `pav_bhaji` (16.3%) | `gulab_jamun` (18.8%) | False | False | 969 | 4 |
| `vada_pav` | 2816x2112 | `vada_pav` (53.9%) | `vada_pav` (64.3%) | True | True | 386 | 4 |
