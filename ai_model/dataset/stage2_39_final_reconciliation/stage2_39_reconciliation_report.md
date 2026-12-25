# NutriScan Stage 2.39 — Final V2 Reconciliation Report

- **Generated at:** `2026-12-07T12:57:24+05:30`
- **Overall Dataset Status:** **`READY FOR TRAINING REVIEW`**
- **Final Verified Eligible KEEP Images (15 Classes):** **`1045`**
- **Stage 2.38 Vada Pav Decisions Reconciled:** `7 / 7` preserved unchanged (`4 KEEP`, `0 FLAG`, `3 REJECT`)
- **Excluded Records Preserved Non-Destructively:** `446` (`11` FLAG [`6 samosa + 5 poha`], `434` REJECT, `1` `<224px` quality-gate exclusion `vada_pav_0024_RECHECK` [`297x221`])

## 1. Stage 2.38 Vada Pav Human Decisions (`stage2_38_review_queue.csv` Preserved Unchanged)

| Candidate ID | Filename | Human Decision | Dimensions | Blur | License | Reconciliation Action |
|---|---|---|---|---:|---|---|
| `vada_pav_s238_0001` | `vada_pav_s238_0001.jpg` | **REJECT** | 1024x677 | 407.01 | CC BY 2.0 | `EXCLUDED_REJECT_HUMAN_REVIEW` |
| `vada_pav_s238_0002` | `vada_pav_s238_0002.jpg` | **REJECT** | 1024x768 | 498.59 | CC BY 2.0 | `EXCLUDED_REJECT_HUMAN_REVIEW` |
| `vada_pav_s238_0003` | `vada_pav_s238_0003.jpg` | **REJECT** | 4608x3456 | 551.82 | CC0 | `EXCLUDED_REJECT_HUMAN_REVIEW` |
| `vada_pav_s238_0004` | `vada_pav_s238_0004.jpg` | **KEEP** | 2048x1536 | 546.57 | CC0 | `INCLUDED_IN_V2_MANIFEST` |
| `vada_pav_s238_0005` | `vada_pav_s238_0005.jpg` | **KEEP** | 720x540 | 74.85 | CC BY-SA 4.0 | `INCLUDED_IN_V2_MANIFEST` |
| `vada_pav_s238_0006` | `vada_pav_s238_0006.jpg` | **KEEP** | 4040x2694 | 140.97 | CC BY-SA 4.0 | `INCLUDED_IN_V2_MANIFEST` |
| `vada_pav_s238_0007` | `vada_pav_s238_0007.jpg` | **KEEP** | 1280x960 | 183.13 | CC BY-SA 4.0 | `INCLUDED_IN_V2_MANIFEST` |
| `vada_pav_0024_RECHECK` | `vada_pav_0024.jpg` | **KEEP** | 297x221 | 293.26 | CC BY-SA 4.0 | `EXCLUDED_BELOW_MIN_RES_224(297x221)` |

## 2. Integrity, Provenance, Quality & Deduplication Audit (`1,045` Eligible Candidates)

- Missing files: `0`
- Corrupt/unreadable images: `0`
- Below `<224px` quality-gate exclusions: `1` (`vada_pav_0024_RECHECK` `297x221` moved to `stage2_39_excluded_records.csv`; raw human decision `KEEP` preserved)
- SHA-256 mismatches: `0`
- Exact SHA-256 duplicates within v2 eligible set: `0`
- Near-duplicates (`dHash <= 8` bits) within v2 eligible set: `0`
- Duplicate leakage from excluded FLAG/REJECT sets: `0`
- License or required metadata failures: `0`
- Class balance: min=`51` (`vada_pav`), max=`92` (`dhokla`), max/min ratio=`1.8x`
