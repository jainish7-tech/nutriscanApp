# NutriScan Stage 2.38 — Updated V2 15-Class Readiness & Vada Pav Completion Report

- **Generated at:** `2026-12-07T12:43:10+05:30`
- **Human FLAG Records Excluded into `stage2_38_flag_exclusion_manifest.csv`:** `11` (`samosa=6`, `poha=5` -> marked `EXCLUDED_FLAG_HUMAN_REVIEW`, files preserved untouched)
- **New Vada Pav Candidates Collected (`PENDING_HUMAN_REVIEW`):** **`7`** (discovered `182`, downloaded `7`, target `>= 10` met: `False`)
- **Proposed V2 Classes Meeting `>= 50` Eligible KEEP Gate Right Now:** **`14 / 15`** (total human-verified eligible KEEP = **`1042`**)
- **Only Class Still Short Before Training:** **`vada_pav`** (`48 / 50` eligible `KEEP`, short by **`2`**; requires `>= 2` `KEEP` approvals from the `STAGE2_38` queue)

## 1. Per-Class Readiness Summary (Verified Directly From `stage2_37_human_decisions.csv` + `stage2_37_class_progress.csv`)

| Class | Scope | Hist KEEP | New Human KEEP | Total Eligible KEEP | FLAG Excluded | New S2.38 Pending | Gate (>=50) |
|---|---|---:|---:|---:|---:|---:|---|
| `biryani` | `RETAINED_V2_CLASS` | 70 | 11 | **81** | 0 | 0 | **PASS** |
| `chole_bhature` | `RETAINED_V2_CLASS` | 67 | 3 | **70** | 0 | 0 | **PASS** |
| `samosa` | `PROPOSED_V2_REPLACEMENT` | 0 | 56 | **56** | 6 | 0 | **PASS** |
| `dal` | `RETAINED_V2_CLASS` | 49 | 4 | **53** | 0 | 0 | **PASS** |
| `dhokla` | `RETAINED_V2_CLASS` | 69 | 23 | **92** | 0 | 0 | **PASS** |
| `dosa` | `RETAINED_V2_CLASS` | 70 | 0 | **70** | 0 | 0 | **PASS** |
| `jalebi` | `RETAINED_V2_CLASS` | 73 | 0 | **73** | 0 | 0 | **PASS** |
| `poha` | `PROPOSED_V2_REPLACEMENT` | 0 | 66 | **66** | 5 | 0 | **PASS** |
| `gulab_jamun` | `PROPOSED_V2_REPLACEMENT` | 0 | 77 | **77** | 0 | 0 | **PASS** |
| `naan` | `RETAINED_V2_CLASS` | 66 | 9 | **75** | 0 | 0 | **PASS** |
| `pakora` | `RETAINED_V2_CLASS` | 57 | 7 | **64** | 0 | 0 | **PASS** |
| `paneer_dish` | `RETAINED_V2_CLASS` | 60 | 20 | **80** | 0 | 0 | **PASS** |
| `pani_puri` | `RETAINED_V2_CLASS` | 75 | 0 | **75** | 0 | 0 | **PASS** |
| `pav_bhaji` | `RETAINED_V2_CLASS` | 62 | 0 | **62** | 0 | 0 | **PASS** |
| `vada_pav` | `RETAINED_V2_CLASS` | 42 | 6 | **48** | 0 | 7 | **FAIL (-2)** |
