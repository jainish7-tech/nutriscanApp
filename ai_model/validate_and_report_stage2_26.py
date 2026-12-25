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
from sync_stage2_8b_review_progress import PRIORITY_ORDER, now_iso, read_csv_rows, sha256_file
from validate_and_report_stage2_16_19 import EXPECTED_PROTECTED_HASHES, check_html_js_syntax


S226_DIR = DATASET_DIR / "supplemental_stage2_26_v1"
HUB5_DIR = DATASET_DIR / "human_review_hub_v5"
REPORTS_226_DIR = DATASET_DIR / "reports" / "stage2_26"


def extract_inline_js(html_path: Path) -> str:
    text = html_path.read_text(encoding="utf-8")
    scripts = re.findall(r"<script[^>]*>(.*?)</script>", text, flags=re.S | re.I)
    return "\n;\n".join(scripts)


class TestStage226Expanded(unittest.TestCase):
    def test_01_protected_hashes_unchanged(self):
        for p_str, exp in EXPECTED_PROTECTED_HASHES.items():
            p = Path(p_str)
            self.assertTrue(p.exists(), f"Missing protected file: {p}")
            self.assertEqual(sha256_file(p).lower(), exp.lower(), f"Protected hash changed: {p}")

    def test_02_stage2_26_manifest_integrity_licenses_and_dedup(self):
        man_rows = read_csv_rows(S226_DIR / "supplemental_stage2_26_candidate_manifest_v1.csv")
        rev_rows = read_csv_rows(S226_DIR / "human_review_supplemental_stage2_26_v1.csv")
        aud_rows = read_csv_rows(S226_DIR / "supplemental_stage2_26_source_license_audit_v1.csv")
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
            self.assertTrue(lp.is_file(), f"Missing s226 image: {lp}")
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

        s226_shas = set()
        s226_dhashes = []
        for r in man_rows:
            sh = r["sha256"]
            dh = int(r["dhash"], 16)
            self.assertNotIn(sh, prior_shas, f"SHA collision vs priors: {r['filename']}")
            self.assertNotIn(sh, s226_shas, f"Internal SHA collision: {r['filename']}")
            self.assertNotIn(r["original_source_url"], prior_urls, f"URL collision vs priors: {r['filename']}")
            self.assertFalse(any(hamming_distance(dh, kd) <= 8 for kd in prior_dhashes), f"Near dup <=8 vs priors: {r['filename']}")
            self.assertFalse(any(hamming_distance(dh, sd) <= 8 for sd in s226_dhashes), f"Internal near dup <=8: {r['filename']}")
            s226_shas.add(sh)
            s226_dhashes.append(dh)

    def test_03_hub_v5_structure_syntax_and_vm(self):
        hub_html = HUB5_DIR / "00_master_review_workspace_v5.html"
        q_csv = HUB5_DIR / "workspace_queues_summary_v5.csv"
        c_csv = HUB5_DIR / "workspace_category_shortages_v5.csv"
        for p in (hub_html, q_csv, c_csv):
            self.assertTrue(p.is_file(), f"Missing Hub v5 file: {p}")

        q_rows = read_csv_rows(q_csv)
        self.assertEqual(len(q_rows), 7)
        s226_q = next(q for q in q_rows if q["queue_id"] == "stage2_26_supplemental_v1")
        self.assertEqual(int(s226_q["keep_count"]), 0)
        self.assertEqual(int(s226_q["flag_count"]), 0)
        self.assertEqual(int(s226_q["reject_count"]), 0)
        self.assertEqual(int(s226_q["pending_count"]), int(s226_q["total_items"]))

        ok, msg = check_html_js_syntax(hub_html)
        self.assertTrue(ok, f"Hub v5 JS syntax failed: {msg}")

        js_code = extract_inline_js(hub_html)
        func_test_js = """
const assert = require('assert');
const vm = require('vm');
const fs = require('fs');
const code = fs.readFileSync(0, 'utf8');
const memStore = {};
const sandbox = {
  console,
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
  seedReconciledToStorage();
  const q26 = HUB_DATA.queues.find(q => q.queue_id === 'stage2_26_supplemental_v1');
  assert(q26 && q26.items.length > 0, 'Stage 2.26 queue must be present and non-empty');
  const st26 = computeQueueStats(q26, safeReadStorage(q26.storage_key));
  assert.strictEqual(st26.pending, q26.items.length);
  const snap = buildSnapshotPayload();
  assert.strictEqual(snap.schema_version, 'stage2_26_hub_snapshot_v5');
  const entries = detectAndExtractImportEntries(snap, HUB_DATA);
  assert.strictEqual(entries.length, 771 + q26.items.length);
  console.log('HUB_V5_VM_TESTS_OK');
})();
`;
vm.runInContext(testScript, sandbox);
"""
        proc = subprocess.run(["node", "-e", func_test_js], input=js_code, text=True, capture_output=True, encoding="utf-8")
        self.assertEqual(proc.returncode, 0, f"Hub v5 VM failed:\n{proc.stdout}\n{proc.stderr}")
        self.assertIn("HUB_V5_VM_TESTS_OK", proc.stdout)


def write_stage2_26_report() -> None:
    REPORTS_226_DIR.mkdir(parents=True, exist_ok=True)
    man_rows = read_csv_rows(S226_DIR / "supplemental_stage2_26_candidate_manifest_v1.csv")
    aud_rows = read_csv_rows(S226_DIR / "supplemental_stage2_26_source_license_audit_v1.csv")
    cat_summary = read_csv_rows(HUB5_DIR / "workspace_category_shortages_v5.csv")

    src_counts = Counter(r["source_dataset"] for r in man_rows)
    lic_counts = Counter(r["license"] for r in man_rows)
    aud_by_cat = Counter(r["food_label"] for r in aud_rows)
    rej_reasons = Counter(r["reason"] for r in aud_rows if r["audit_status"] != "SELECTED_PENDING")
    col_by_cat = Counter(r["food_label"] for r in man_rows)

    lines = [
        "# NutriScan Stage 2.26 — Expanded Multi-Source Image Collection & Readiness Report",
        "",
        f"- **Generated at:** `{now_iso()}`",
        "- **Collection Directory:** `J:\\Nutriscan\\ai_model\\dataset\\image_recognition_v1\\supplemental_stage2_26_v1`",
        "- **Human Review Hub v5:** `J:\\Nutriscan\\ai_model\\dataset\\image_recognition_v1\\human_review_hub_v5\\00_master_review_workspace_v5.html`",
        "- **Training Executed / Existing Decisions Changed:** `NO` / `0`",
        "",
        "## 1. Collection Totals & Source / License Summary",
        f"- **Total Audited Source Records (Found):** `{len(aud_rows)}`",
        f"- **Downloaded & Retained (`PENDING` Human Review):** `{len(man_rows)}`",
        f"- **Filtered Out Before Selection:** `{len(aud_rows) - len(man_rows)}`",
        f"- **Commercial-Use Compatible:** `100% ({len(man_rows)} / {len(man_rows)})`",
        f"- **Source-Wise Collection Results:** `{dict(src_counts)}`",
        f"- **Verified License Counts:** `{dict(lic_counts)}`",
        f"- **Rejection / Skip Reasons Breakdown:** `{dict(rej_reasons)}`",
        f"- **Exact SHA-256 / URL / Perceptual `dHash <= 8` Duplicates Retained:** `0` (`{rej_reasons.get('already_in_existing_datasets', 0)}` known URLs/titles/Flickr IDs + `{rej_reasons.get('exact_duplicate_sha256', 0)}` SHA-256 + `{rej_reasons.get('near_duplicate_dhash', 0)}` dHash filtered out during collection)",
        "",
        "## 2. Per-Class Collection & Shortage Matrix (Confirmed `KEEP` Strictly Separate From `PENDING`)",
        "",
        "| Prio | Food Label | Confirmed KEEP (2.25) | Found (2.26) | Downloaded `PENDING` (2.26) | Prior `PENDING` (v5) | Short to 25 (KEEP) | Short to 100 (KEEP) | Max Theoretical (`KEEP + FLAG + Pend`) |",
        "|---:|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for c in cat_summary:
        cat = c["food_label"]
        lines.append(
            f"| {c['priority_order']} | `{cat}` | **{c['confirmed_keep_reconciled']}** | {aud_by_cat[cat]} | **{col_by_cat[cat]}** | {c['prior_pending_v5']} | {c['shortage_to_25']} | {c['shortage_to_100']} | {c['max_theoretical_if_all_approved']} |"
        )
    (REPORTS_226_DIR / "stage2_26_collection_and_readiness_report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    write_stage2_26_report()
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(TestStage226Expanded)
    res = unittest.TextTestRunner(verbosity=2).run(suite)
    sys.exit(0 if res.wasSuccessful() else 1)
