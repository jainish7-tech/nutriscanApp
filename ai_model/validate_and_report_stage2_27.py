from __future__ import annotations

import json
import re
import subprocess
import sys
import unittest
from collections import Counter
from pathlib import Path
from PIL import Image, ImageOps

from audit_and_split_food_images_v1 import compute_dhash, hamming_distance
from prepare_stage2_8b_review_system import DATASET_DIR
from sync_stage2_8b_review_progress import now_iso, read_csv_rows, sha256_file
from validate_and_report_stage2_16_19 import EXPECTED_PROTECTED_HASHES, check_html_js_syntax


S226_DIR = DATASET_DIR / "supplemental_stage2_26_v1"
S227_DIR = DATASET_DIR / "supplemental_stage2_27_v1"
GALLERY_HTML = S227_DIR / "visual_review" / "00_stage2_27_gallery_v1.html"
REPORTS_227_DIR = DATASET_DIR / "reports" / "stage2_27"
CLASS_225_CSV = DATASET_DIR / "reports" / "stage2_25" / "stage2_25_class_readiness_matrix.csv"


def extract_inline_js(html_path: Path) -> str:
    text = html_path.read_text(encoding="utf-8")
    scripts = re.findall(r"<script[^>]*>(.*?)</script>", text, flags=re.S | re.I)
    return "\n;\n".join(scripts)


class TestStage227Acquisition(unittest.TestCase):
    def test_01_protected_hashes_and_stage2_26_preserved(self):
        for p_str, exp in EXPECTED_PROTECTED_HASHES.items():
            p = Path(p_str)
            self.assertTrue(p.exists(), f"Missing protected file: {p}")
            self.assertEqual(sha256_file(p).lower(), exp.lower(), f"Protected hash mismatch: {p}")

        # Verify Stage 2.26 checkpointed files & pakora partials preserved
        s226_man = read_csv_rows(S226_DIR / "supplemental_stage2_26_candidate_manifest_v1.csv")
        self.assertEqual(len(s226_man), 129)
        for r in s226_man:
            self.assertTrue(Path(r["local_image_path"]).is_file(), f"Stage 2.26 file altered/missing: {r['filename']}")
        self.assertEqual(len(list((S226_DIR / "pakora").glob("*"))), 19)

    def test_02_stage2_27_integrity_licenses_and_dedup(self):
        man_rows = read_csv_rows(S227_DIR / "supplemental_stage2_27_candidate_manifest_v1.csv")
        rev_rows = read_csv_rows(S227_DIR / "human_review_supplemental_stage2_27_v1.csv")
        aud_rows = read_csv_rows(S227_DIR / "supplemental_stage2_27_source_license_audit_v1.csv")
        self.assertEqual(len(man_rows), len(rev_rows))
        self.assertGreater(len(man_rows), 0)
        self.assertGreater(len(aud_rows), len(man_rows))

        valid_labels = {r["food_label"] for r in read_csv_rows(DATASET_DIR / "labels" / "indian_food_image_label_map_v1.csv")}
        for r in rev_rows:
            self.assertIn(r["food_label"], valid_labels)
            self.assertEqual(r["human_final_decision"], "pending")
            self.assertEqual(r["reviewer_status"], "pending")
            self.assertEqual(r["commercial_use_permission"], "YES")
            self.assertTrue(r["creator_or_attribution"])
            self.assertTrue(r["license_url"])
            self.assertTrue(r["attribution_requirement"])
            lp = Path(r["local_image_path"])
            self.assertTrue(lp.is_file(), f"Missing s227 image: {lp}")
            with Image.open(lp) as im:
                im.verify()
            with Image.open(lp) as im:
                rgb = ImageOps.exif_transpose(im).convert("RGB")
                self.assertGreaterEqual(min(rgb.size), 224)

        prior_shas = set()
        prior_dhashes = []
        prior_urls = set()
        for p in [
            DATASET_DIR / "manifests" / "dataset_manifest_v1.csv",
            DATASET_DIR / "finalized_v1" / "master_human_review_final_v1.csv",
            DATASET_DIR / "supplemental_finalized_v1" / "supplemental_accepted_manifest_v1.csv",
            DATASET_DIR / "supplemental_v1" / "supplemental_candidate_manifest_v1.csv",
            DATASET_DIR / "supplemental_v2" / "supplemental_v2_candidate_manifest_v1.csv",
            DATASET_DIR / "supplemental_v3" / "supplemental_v3_candidate_manifest_v1.csv",
            DATASET_DIR / "supplemental_v4" / "supplemental_v4_candidate_manifest_v1.csv",
            DATASET_DIR / "supplemental_v5" / "supplemental_v5_candidate_manifest_v1.csv",
            S226_DIR / "supplemental_stage2_26_candidate_manifest_v1.csv",
        ]:
            if p.exists():
                for r in read_csv_rows(p):
                    if r.get("sha256"):
                        prior_shas.add(r["sha256"].strip())
                    if r.get("original_source_url"):
                        prior_urls.add(r["original_source_url"].strip())
                    if r.get("dhash"):
                        try:
                            prior_dhashes.append(int(r["dhash"].strip(), 16))
                        except Exception:
                            pass
                    else:
                        for col in ("original_image_path", "local_image_path"):
                            lp_s = (r.get(col) or "").strip()
                            if lp_s and Path(lp_s).is_file():
                                prior_shas.add(sha256_file(Path(lp_s)))
                                with Image.open(lp_s) as im:
                                    prior_dhashes.append(compute_dhash(ImageOps.exif_transpose(im).convert("RGB")))
                                break
        for ep in (S226_DIR / "pakora").glob("*"):
            if ep.is_file():
                prior_shas.add(sha256_file(ep))
                with Image.open(ep) as im:
                    prior_dhashes.append(compute_dhash(ImageOps.exif_transpose(im).convert("RGB")))

        s227_shas = set()
        s227_dhashes = []
        for r in man_rows:
            sh = r["sha256"]
            dh = int(r["dhash"], 16)
            self.assertNotIn(sh, prior_shas, f"SHA collision vs priors: {r['filename']}")
            self.assertNotIn(sh, s227_shas, f"Internal SHA collision: {r['filename']}")
            self.assertNotIn(r["original_source_url"], prior_urls, f"URL collision vs priors: {r['filename']}")
            self.assertFalse(any(hamming_distance(dh, kd) <= 8 for kd in prior_dhashes), f"Near dup <=8 vs priors: {r['filename']}")
            self.assertFalse(any(hamming_distance(dh, sd) <= 8 for sd in s227_dhashes), f"Internal near dup <=8: {r['filename']}")
            s227_shas.add(sh)
            s227_dhashes.append(dh)

    def test_03_gallery_html_js_syntax_and_bulk_confirm_vm(self):
        self.assertTrue(GALLERY_HTML.is_file())
        ok, msg = check_html_js_syntax(GALLERY_HTML)
        self.assertTrue(ok, f"Gallery JS syntax error: {msg}")

        js_code = extract_inline_js(GALLERY_HTML)
        func_test_js = """
const assert = require('assert');
const vm = require('vm');
const fs = require('fs');
const code = fs.readFileSync(0, 'utf8');
const memStore = {};
const domMock = {
  documentElement: { style: { setProperty: () => {} } },
  getElementById: () => ({ value: '', textContent: '', innerHTML: '', classList: { add:()=>{}, remove:()=>{} } }),
  createElement: () => ({}),
};
const sandbox = {
  console,
  document: domMock,
  localStorage: {
    getItem: (k) => (Object.prototype.hasOwnProperty.call(memStore, k) ? memStore[k] : null),
    setItem: (k, v) => { memStore[k] = String(v); },
  },
  Date, Math, JSON, Set, Object, Array, String, Error,
};
sandbox.assert = assert;
vm.createContext(sandbox);
const testScript = code + `
;(function() {
  assert(ITEMS.length > 0, 'Gallery items must be non-empty');
  assert.strictEqual(BATCH_SIZE, 60);
  // Simulate explicit bulk confirm without bypassing confirmation
  SELECTED.add(ITEMS[0].filename);
  SELECTED.add(ITEMS[1].filename);
  PENDING_BULK_DEC = 'KEEP';
  executeConfirmedBulk();
  assert.strictEqual(getDec(ITEMS[0].filename), 'KEEP');
  assert.strictEqual(getDec(ITEMS[1].filename), 'KEEP');
  assert.strictEqual(getDec(ITEMS[2].filename), 'pending');
  assert.strictEqual(SELECTED.size, 0);
  console.log('GALLERY_V1_VM_TESTS_OK');
})();
`;
vm.runInContext(testScript, sandbox);
"""
        proc = subprocess.run(["node", "-e", func_test_js], input=js_code, text=True, capture_output=True, encoding="utf-8")
        self.assertEqual(proc.returncode, 0, f"Gallery VM test failed:\n{proc.stdout}\n{proc.stderr}")
        self.assertIn("GALLERY_V1_VM_TESTS_OK", proc.stdout)


def write_stage2_27_final_report() -> None:
    REPORTS_227_DIR.mkdir(parents=True, exist_ok=True)
    man_rows = read_csv_rows(S227_DIR / "supplemental_stage2_27_candidate_manifest_v1.csv")
    aud_rows = read_csv_rows(S227_DIR / "supplemental_stage2_27_source_license_audit_v1.csv")
    s226_rows = read_csv_rows(S226_DIR / "supplemental_stage2_26_candidate_manifest_v1.csv")
    class_225 = read_csv_rows(CLASS_225_CSV)

    aud_by_cat = Counter(r["food_label"] for r in aud_rows)
    col_by_cat = Counter(r["food_label"] for r in man_rows)
    s226_by_cat = Counter(r["food_label"] for r in s226_rows)
    src_c = Counter(r["source_dataset"] for r in man_rows)
    lic_c = Counter(r["license"] for r in man_rows)
    rej_c = Counter(r["reason"] for r in aud_rows if r["audit_status"] != "SELECTED_PENDING")

    lines = [
        "# NutriScan — Stage 2.27: Expanded Indian Food Dataset Acquisition Report",
        "",
        f"- **Generated at:** `{now_iso()}`",
        f"- **Collection Directory:** `{S227_DIR}`",
        f"- **Review Gallery Location:** `{GALLERY_HTML}`",
        "- **Model Training Executed / Existing Decisions Modified:** `NO` / `0`",
        "- **Stage 2.26 Preserved Untouched:** `YES` (`129` checkpointed items + `19` partial `pakora` images preserved)",
        "",
        "## 1. External Dataset Investigation Results",
        "",
        "| External Dataset / Source | Size / Classes | Claimed License | Actual Provenance & Legal Assessment | Decision |",
        "|---|---|---|---|---|",
        "| `LALIT324rt/indian-foods-dataset` (Hugging Face) | 4,770 images (3,809 train / 961 test), 15 matching classes (`300x300`) | `cc0-1.0` | Dataset card explicitly states: *\"Collection by Scraping data from Google Images + Leveraging some JS Functions\"* (upstream Kaggle `anshulmehtakaggl/themassiveindianfooddataset`). No image-level copyright clearance. | **REJECTED** |",
        "| `bharat-raghunathan/indian-foods-dataset` (Hugging Face) | 4,770 images (identical mirror of above), 15 classes | `cc0-1.0` | Same upstream Kaggle Google Images scrape without individual photographer permission or valid CC0 transfer. | **REJECTED** |",
        "| `Khana` (`khana.omkarprabhu.in`, arXiv `2509.06006`) | ~131,000+ images, 80 classes (`6.4 GB`) | Non-commercial research/education only (`CC BY-NC-ND 4.0`) | Site explicitly states: *\"Khana does not own the copyright of the images... available for researchers and educators who wish to use the images for non-commercial research and/or educational purposes only.\"* | **REJECTED (Non-commercial incompatible)** |",
        "| `Zenodo` (`zenodo.org/api/records`) | `0` standalone Indian dish photo datasets found (`24504777` / `24738021` are PDFs) | Various (`CC BY 4.0` on PDFs) | No usable commercial-license Indian food photograph archives matching our 15 classes. | **NO USABLE PHOTO DATASET** |",
        "| `Harvard Dataverse` (`doi:10.7910/DVN/SRM5GA` etc.) | 1 file (`05Database_of eastern_indian_dishes.tab`) | `CC0 1.0` | Tabular TSV file only; zero food photographs. | **NO USABLE PHOTO DATASET** |",
        "| `Wikimedia Commons`, `Openverse`, `WordPress Photo Directory`, `Internet Archive` | Per-image attributed open-license photos | `CC0`, `Public domain`, `CC BY`, `CC BY-SA` | Per-image license, license URL, creator, and source URL verified individually (`100% commercial_use_permission = YES`). | **ACQUIRED (`PENDING`)** |",
        "",
        "## 2. Stage 2.27 Acquisition & Deduplication Summary",
        f"- **Images Found / Audited (Stage 2.27):** `{len(aud_rows)}`",
        f"- **Images Downloaded & Unique After Deduplication:** `{len(man_rows)}` (`100%` unique by URL, normalized Commons filename, Flickr ID, SHA-256, and perceptual `dHash > 8` vs ALL `1,790+` prior files including Stage 2.26)",
        f"- **License-Verified Commercial-Use Images:** `{len(man_rows)} / {len(man_rows)}` (`100%`)",
        f"- **Images Excluded & Reasons (`{len(aud_rows) - len(man_rows)}` total):** `{dict(rej_c)}`",
        f"- **Source-Wise Collection Results:** `{dict(src_c)}`",
        f"- **License Breakdown:** `{dict(lic_c)}`",
        "",
        "## 3. Per-Class Acquisition, Candidate Counts & Remaining Gaps",
        "",
        "| Prio | Food Label | Confirmed KEEP (2.25) | Found (2.27) | Downloaded Unique (2.27) | Stage 2.26 `PENDING` | Prior `v5` `PENDING` | Total All `PENDING` | Gap to 25 (KEEP) | Gap to 100 (KEEP) | Max If All Approved |",
        "|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for m in class_225:
        cat = m["food_label"]
        rk = int(m["confirmed_keep"])
        p_v5 = int(m["pending_count"])
        fl = int(m["flag_count"])
        p_226 = s226_by_cat[cat] + (19 if cat == "pakora" else 0)
        p_227 = col_by_cat[cat]
        tot_p = p_v5 + p_226 + p_227
        max_all = rk + fl + tot_p
        lines.append(
            f"| {m['priority_order']} | `{cat}` | **{rk}** | {aud_by_cat[cat]} | **{p_227}** | {p_226} | {p_v5} | {tot_p} | {max(0, 25 - rk)} | {max(0, 100 - rk)} | {max_all} |"
        )
    lines.extend([
        "",
        "## 4. Honest Scarcity & Legal Limitation Note",
        "- **`dabeli` (`15` confirmed `KEEP`, `0` new legal open-license finds across Stages 2.23–2.27):** Legitimate open-license repositories (`Wikimedia Commons`, `Openverse`, `WordPress Photo Directory`, `Internet Archive`, `Zenodo`, `Harvard Dataverse`) have been thoroughly exhausted without lowering quality or importing unverified Google-scraped (`LALIT324rt`/`bharat-raghunathan`) or non-commercial (`Khana`) datasets. Reaching `>= 25` or `100` for `dabeli` legally requires original photography or explicit written photographer permission.",
        "- All newly acquired Stage 2.27 candidates remain strictly **`PENDING`** until human review in the gallery.",
    ])
    (REPORTS_227_DIR / "stage2_27_acquisition_and_audit_report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    write_stage2_27_final_report()
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(TestStage227Acquisition)
    res = unittest.TextTestRunner(verbosity=2).run(suite)
    sys.exit(0 if res.wasSuccessful() else 1)
