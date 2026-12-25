# NutriScan Stage 2.39 — Updated 15-Class V2 Readiness Report

- **Generated at:** `2026-12-07T12:57:24+05:30`
- **Dataset Readiness Determination:** **`READY FOR TRAINING REVIEW`**
- **Classes Meeting `>= 50` Verified Eligible KEEP Gate:** **`15 / 15`**
- **Total Verified Eligible V2 Images:** **`1045`** (range `51..92`, max/min balance ratio `1.8x`)
- **Training / Splitting / Augmentation / ONNX Export Started?:** `NO`

## 1. Per-Class Eligible KEEP Counts (Proposed 15-Class V2 Dataset)

| # | Class | Scope | Hist KEEP (S2.29) | S2.37 KEEP | S2.38 KEEP | Quality `<224` Excl | **Final Eligible KEEP** | FLAG Excl | REJECT Excl | Gate (`>=50`) |
|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| 1 | `biryani` | `RETAINED_V2_CLASS` | 70 | 11 | 0 | 0 | **81** | 0 | 52 | **YES** |
| 2 | `chole_bhature` | `RETAINED_V2_CLASS` | 67 | 3 | 0 | 0 | **70** | 0 | 2 | **YES** |
| 3 | `samosa` | `PROPOSED_V2_REPLACEMENT` | 0 | 56 | 0 | 0 | **56** | 6 | 38 | **YES** |
| 4 | `dal` | `RETAINED_V2_CLASS` | 49 | 4 | 0 | 0 | **53** | 0 | 108 | **YES** |
| 5 | `dhokla` | `RETAINED_V2_CLASS` | 69 | 23 | 0 | 0 | **92** | 0 | 26 | **YES** |
| 6 | `dosa` | `RETAINED_V2_CLASS` | 70 | 0 | 0 | 0 | **70** | 0 | 0 | **YES** |
| 7 | `jalebi` | `RETAINED_V2_CLASS` | 73 | 0 | 0 | 0 | **73** | 0 | 0 | **YES** |
| 8 | `poha` | `PROPOSED_V2_REPLACEMENT` | 0 | 66 | 0 | 0 | **66** | 5 | 19 | **YES** |
| 9 | `gulab_jamun` | `PROPOSED_V2_REPLACEMENT` | 0 | 77 | 0 | 0 | **77** | 0 | 13 | **YES** |
| 10 | `naan` | `RETAINED_V2_CLASS` | 66 | 9 | 0 | 0 | **75** | 0 | 53 | **YES** |
| 11 | `pakora` | `RETAINED_V2_CLASS` | 57 | 7 | 0 | 0 | **64** | 0 | 72 | **YES** |
| 12 | `paneer_dish` | `RETAINED_V2_CLASS` | 60 | 20 | 0 | 0 | **80** | 0 | 40 | **YES** |
| 13 | `pani_puri` | `RETAINED_V2_CLASS` | 75 | 0 | 0 | 0 | **75** | 0 | 1 | **YES** |
| 14 | `pav_bhaji` | `RETAINED_V2_CLASS` | 62 | 0 | 0 | 0 | **62** | 0 | 3 | **YES** |
| 15 | `vada_pav` | `RETAINED_V2_CLASS` | 42 | 6 | 4 | 1 | **51** | 0 | 7 | **YES** |

## 2. Archived V1 Comparison Classes (Preserved Untouched, Not Included in V2 Candidate Manifest)

| Class | Scope | Eligible KEEP Baseline | FLAG | REJECT |
|---|---|---:|---:|---:|
| `kathi_roll` | `ARCHIVED_V1_PRESERVED_FOR_COMPARISON` | 33 | 0 | 36 |
| `kofta` | `ARCHIVED_V1_PRESERVED_FOR_COMPARISON` | 40 | 2 | 47 |
| `dabeli` | `ARCHIVED_V1_PRESERVED_FOR_COMPARISON` | 15 | 0 | 34 |
