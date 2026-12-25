# NutriScan Stage 2.40 — Reproducible Split & Class Balance Audit Report

- **Generated at:** `2026-12-07T13:02:24+05:30`
- **Source Manifest:** `J:\Nutriscan\ai_model\dataset\stage2_39_final_reconciliation\stage2_39_v2_eligible_candidate_manifest.csv` (`1045` verified eligible images, `15` classes)
- **Random Seed:** `42` (deterministic grouped stratified split)
- **Leakage Grouping Rule:** Same-class `dHash <= 12` bits OR shared non-anonymous `creator_or_attribution` grouped atomically into the same split.
- **Overall Split Counts:** `train = 730 (69.86%)`, `val = 156 (14.93%)`, `test = 159 (15.22%)` (`total = 1045`)
- **Max Deviation from Target `70/15/15` Count Across All 15 Classes:** `0` images
- **Class Balance (Eligible Total / Train Split):** Total min=`51` (`vada_pav`), max=`92` (`dhokla`) -> `1.8x`; Train min=`36`, max=`64` -> `1.78x`

## 1. Per-Class Split & Group Audit

| Class | Total | Groups | Max Grp | Train | Val | Test | Train % | Val % | Test % | Target Dev |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `biryani` | 81 | 71 | 4 | **57** | 12 | 12 | 70.37% | 14.81% | 14.81% | 0 |
| `chole_bhature` | 70 | 64 | 4 | **49** | 10 | 11 | 70.00% | 14.29% | 15.71% | 0 |
| `samosa` | 56 | 51 | 3 | **39** | 8 | 9 | 69.64% | 14.29% | 16.07% | 0 |
| `dal` | 53 | 48 | 3 | **37** | 8 | 8 | 69.81% | 15.09% | 15.09% | 0 |
| `dhokla` | 92 | 74 | 7 | **64** | 14 | 14 | 69.57% | 15.22% | 15.22% | 0 |
| `dosa` | 70 | 66 | 2 | **49** | 10 | 11 | 70.00% | 14.29% | 15.71% | 0 |
| `jalebi` | 73 | 61 | 4 | **51** | 11 | 11 | 69.86% | 15.07% | 15.07% | 0 |
| `poha` | 66 | 54 | 5 | **46** | 10 | 10 | 69.70% | 15.15% | 15.15% | 0 |
| `gulab_jamun` | 77 | 68 | 3 | **54** | 12 | 11 | 70.13% | 15.58% | 14.29% | 0 |
| `naan` | 75 | 58 | 6 | **52** | 11 | 12 | 69.33% | 14.67% | 16.00% | 0 |
| `pakora` | 64 | 47 | 5 | **45** | 10 | 9 | 70.31% | 15.62% | 14.06% | 0 |
| `paneer_dish` | 80 | 72 | 2 | **56** | 12 | 12 | 70.00% | 15.00% | 15.00% | 0 |
| `pani_puri` | 75 | 63 | 4 | **52** | 11 | 12 | 69.33% | 14.67% | 16.00% | 0 |
| `pav_bhaji` | 62 | 57 | 2 | **43** | 9 | 10 | 69.35% | 14.52% | 16.13% | 0 |
| `vada_pav` | 51 | 50 | 2 | **36** | 8 | 7 | 70.59% | 15.69% | 13.73% | 0 |

## 2. Cross-Split Leakage & Integrity Audit

| Check | Count | Allowed | Status |
|---|---:|---:|---|
| `cross_split_exact_sha256_duplicates` | 0 | 0 | **PASS** |
| `cross_split_source_url_duplicates` | 0 | 0 | **PASS** |
| `cross_split_same_class_dhash_le_8` | 0 | 0 | **PASS** |
| `cross_split_same_class_dhash_le_12` | 0 | 0 | **PASS** |
| `cross_split_same_class_creator_overlap` | 0 | 0 | **PASS** |
| `cross_split_any_class_dhash_le_8` | 0 | 0 | **PASS** |
| `missing_or_corrupt_input_files` | 0 | 0 | **PASS** |
