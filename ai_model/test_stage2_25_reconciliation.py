from __future__ import annotations

import json
import re
import subprocess
import sys
import unittest
from collections import Counter
from pathlib import Path

from run_stage2_25_reconciliation_and_audit import (
    BACKUP_DIR,
    EXPECTED_EXPORT_TS,
    EXPECTED_QUEUE_COUNTS,
    EXPECTED_SCHEMA,
    EXPECTED_SNAPSHOT_SHA256,
    RECON_DECISIONS_CSV,
    RECON_KEEP_CSV,
    REPORTS_2_25_DIR,
    SNAPSHOT_PATH,
    main as run_stage2_25_main,
    validate_snapshot,
)
from prepare_stage2_8b_review_system import DATASET_DIR
from sync_stage2_8b_review_progress import read_csv_rows, sha256_file
from validate_and_report_stage2_16_19 import EXPECTED_PROTECTED_HASHES, check_html_js_syntax


REQUIRED_REPORTS_2_25 = [
    "stage2_25_snapshot_validation_report.md",
    "stage2_25_import_reconciliation_report.md",
    "stage2_25_import_conflicts.csv",
    "stage2_25_missing_records.csv",
    "stage2_25_dataset_integrity_report.md",
    "stage2_25_class_readiness_matrix.csv",
    "stage2_25_final_readiness_report.md",
    "stage2_25_file_hash_manifest.csv",
]


def extract_inline_js(html_path: Path) -> str:
    text = html_path.read_text(encoding="utf-8")
    scripts = re.findall(r"<script[^>]*>(.*?)</script>", text, flags=re.S | re.I)
    return "\n;\n".join(scripts)


class TestStage225Reconciliation(unittest.TestCase):
    def test_01_protected_hashes_unchanged(self):
        for p_str, exp in EXPECTED_PROTECTED_HASHES.items():
            p = Path(p_str)
            self.assertTrue(p.exists(), f"Missing protected file: {p}")
            self.assertEqual(sha256_file(p).lower(), exp.lower(), f"Protected hash mismatch: {p}")

    def test_02_snapshot_schema_counts_and_hash(self):
        valid_labels = {r["food_label"] for r in read_csv_rows(DATASET_DIR / "labels" / "indian_food_image_label_map_v1.csv")}
        self.assertTrue(SNAPSHOT_PATH.is_file())
        self.assertEqual(sha256_file(SNAPSHOT_PATH).upper(), EXPECTED_SNAPSHOT_SHA256)
        _, summary = validate_snapshot(valid_labels)
        self.assertTrue(summary["passed"])
        self.assertEqual(summary["schema_version"], EXPECTED_SCHEMA)
        self.assertEqual(summary["exported_at"], EXPECTED_EXPORT_TS)
        self.assertEqual(summary["total_records"], 771)
        self.assertEqual(len(summary["malformed_entries"]), 0)
        self.assertEqual(len(summary["cross_queue_duplicate_filenames"]), 0)
        for q in summary["queues"]:
            exp = EXPECTED_QUEUE_COUNTS[q["queue_id"]]
            self.assertEqual(q["total"], exp["total"])
            self.assertEqual(q["KEEP"], exp["KEEP"])
            self.assertEqual(q["FLAG"], exp["FLAG"])
            self.assertEqual(q["REJECT"], exp["REJECT"])
            self.assertEqual(q["pending"], exp["pending"])

    def test_03_required_reports_and_backup_integrity(self):
        for fname in REQUIRED_REPORTS_2_25:
            rp = REPORTS_2_25_DIR / fname
            self.assertTrue(rp.is_file(), f"Missing Stage 2.25 report: {rp}")
            self.assertGreater(rp.stat().st_size, 0, f"Empty report: {rp}")

        hm = read_csv_rows(REPORTS_2_25_DIR / "stage2_25_file_hash_manifest.csv")
        self.assertGreater(len(hm), 20)
        self.assertTrue(BACKUP_DIR.is_dir())
        for r in hm:
            self.assertEqual(r["verified_match"], "True")
            bp = r["backup_path"]
            if bp not in ("UNCHANGED_IN_PLACE", "GENERATED_STAGE2_25"):
                self.assertTrue(Path(bp).is_file(), f"Missing backup file: {bp}")
                self.assertEqual(sha256_file(Path(bp)).upper(), r["sha256"].upper())

    def test_04_reconciled_decisions_pending_and_conflicts_preservation(self):
        recon_rows = read_csv_rows(RECON_DECISIONS_CSV)
        self.assertEqual(len(recon_rows), 771)
        keys = [(r["queue_id"], r["filename"]) for r in recon_rows]
        self.assertEqual(len(keys), len(set(keys)), "Duplicate (queue_id, filename) in reconciled CSV")

        by_key = {(r["queue_id"], r["filename"]): r for r in recon_rows}
        # Verify the 2 pending v5 records remain pending
        for fn, lbl in [("pani_puri_v5_0014.jpg", "pani_puri"), ("naan_v5_0010.jpg", "naan")]:
            rec = by_key[("stage2_23_supplemental_v5", fn)]
            self.assertEqual(rec["food_label"], lbl)
            self.assertEqual(rec["reconciled_decision"], "pending")

        # Verify v5 FLAG preserved
        self.assertEqual(by_key[("stage2_23_supplemental_v5", "kofta_v5_0002.jpg")]["reconciled_decision"], "FLAG")

        # Verify all image paths exist and Stage 2.18 rejections excluded from active KEEP manifest
        keep_rows = read_csv_rows(RECON_KEEP_CSV)
        self.assertEqual(len(keep_rows), 849)
        keep_fns = {r["filename"] for r in keep_rows}
        for rejected_218 in ("kofta_0031.jpg", "pani_puri_0002.jpg", "paneer_dish_0004.jpg", "paneer_dish_0042.jpg", "dhokla_0029.jpg", "vada_pav_0008.jpg", "vada_pav_0032.jpg"):
            self.assertNotIn(rejected_218, keep_fns)
        for r in recon_rows:
            self.assertTrue(Path(r["image_path"]).is_file(), f"Missing image on disk: {r['image_path']}")

        conflicts = read_csv_rows(REPORTS_2_25_DIR / "stage2_25_import_conflicts.csv")
        missing = read_csv_rows(REPORTS_2_25_DIR / "stage2_25_missing_records.csv")
        self.assertEqual(len(conflicts), 0)
        self.assertEqual(len(missing), 0)

    def test_05_idempotency_rerun_preserves_decisions(self):
        before_sha = sha256_file(RECON_KEEP_CSV)
        before_cnt = len(read_csv_rows(RECON_DECISIONS_CSV))
        res = run_stage2_25_main()
        after_sha = sha256_file(RECON_KEEP_CSV)
        after_rows = read_csv_rows(RECON_DECISIONS_CSV)
        self.assertEqual(before_cnt, len(after_rows))
        self.assertEqual(before_sha, after_sha)
        self.assertEqual(res["reconciled_total"], 771)
        self.assertEqual(res["reconciled_keep"], 849)
        self.assertEqual(res["pending"], 2)
        self.assertEqual(res["conflicts"], 0)
        self.assertEqual(res["missing"], 0)
        self.assertEqual(res["readiness"], "NOT READY")
        self.assertTrue(all(r["reconciliation_status"] == "RECONCILED_IDEMPOTENT" for r in after_rows))

    def test_06_hub_v4_structure_syntax_and_conflict_vm(self):
        hub4_dir = DATASET_DIR / "human_review_hub_v4"
        hub4_html = hub4_dir / "00_master_review_workspace_v4.html"
        q4_csv = hub4_dir / "workspace_queues_summary_v4.csv"
        c4_csv = hub4_dir / "workspace_category_shortages_v4.csv"
        for p in (hub4_html, q4_csv, c4_csv):
            self.assertTrue(p.is_file(), f"Missing Hub v4 artifact: {p}")

        # Verify Hub v3 untouched
        self.assertTrue((DATASET_DIR / "human_review_hub_v3" / "00_master_review_workspace_v3.html").is_file())

        q_rows = read_csv_rows(q4_csv)
        self.assertEqual(len(q_rows), 6)
        self.assertEqual(sum(int(r["total_items"]) for r in q_rows), 771)
        self.assertEqual(sum(int(r["keep_reconciled"]) for r in q_rows), 471)
        self.assertEqual(sum(int(r["flag_reconciled"]) for r in q_rows), 8)
        self.assertEqual(sum(int(r["reject_reconciled"]) for r in q_rows), 290)
        self.assertEqual(sum(int(r["pending_reconciled"]) for r in q_rows), 2)

        ok, msg = check_html_js_syntax(hub4_html)
        self.assertTrue(ok, f"Hub v4 JS syntax error: {msg}")

        js_code = extract_inline_js(hub4_html)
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
  const qV5 = HUB_DATA.queues.find(q => q.queue_id === 'stage2_23_supplemental_v5');
  const st5 = computeQueueStats(qV5, safeReadStorage(qV5.storage_key));
  assert.strictEqual(st5.KEEP, 146);
  assert.strictEqual(st5.FLAG, 1);
  assert.strictEqual(st5.REJECT, 69);
  assert.strictEqual(st5.pending, 2);

  // Conflict preservation check: incoming conflicting decision for vada_pav_v5_0001.jpg must be blocked unless overwrite=true
  const incoming = {
    schema_version: 'stage2_23_supp_v5',
    decisions: {
      'vada_pav_v5_0001.jpg': { food_label: 'vada_pav', human_final_decision: 'REJECT', human_reason: 'conflict', reviewer_status: 'confirmed' },
      'pani_puri_v5_0014.jpg': { food_label: 'pani_puri', human_final_decision: 'KEEP', human_reason: 'resolved pending', reviewer_status: 'confirmed' }
    }
  };
  const entries = detectAndExtractImportEntries(incoming, HUB_DATA);
  const analysis = analyzeImportConflicts(entries, safeReadStorage);
  assert.strictEqual(analysis.conflicts.length, 1);
  assert.strictEqual(analysis.additions.length, 1);
  const mergeRes = applySafeImport(analysis, false, safeReadStorage, safeWriteStorage);
  assert.strictEqual(mergeRes.skippedConflicts, 1);
  assert.strictEqual(mergeRes.appliedAdditions, 1);
  assert.strictEqual(safeReadStorage(qV5.storage_key)['vada_pav_v5_0001.jpg'].d, 'KEEP');

  const snap = buildSnapshotPayload();
  assert.strictEqual(snap.schema_version, 'stage2_25_hub_snapshot_v4');
  console.log('HUB_V4_VM_TESTS_OK');
})();
`;
vm.runInContext(testScript, sandbox);
"""
        proc = subprocess.run(["node", "-e", func_test_js], input=js_code, text=True, capture_output=True, encoding="utf-8")
        self.assertEqual(proc.returncode, 0, f"Hub v4 JS VM test failed:\n{proc.stdout}\n{proc.stderr}")
        self.assertIn("HUB_V4_VM_TESTS_OK", proc.stdout)

    def test_07_readiness_remains_not_ready_due_to_dabeli_and_gaps(self):
        mat = read_csv_rows(REPORTS_2_25_DIR / "stage2_25_class_readiness_matrix.csv")
        self.assertEqual(len(mat), 15)
        by_c = {r["food_label"]: r for r in mat}
        self.assertEqual(by_c["dabeli"]["confirmed_keep"], "15")
        self.assertEqual(by_c["dabeli"]["meets_min_25"], "False")
        self.assertEqual(by_c["dal"]["confirmed_keep"], "49")
        self.assertEqual(by_c["vada_pav"]["confirmed_keep"], "43")
        self.assertEqual(by_c["kofta"]["confirmed_keep"], "40")
        self.assertEqual(by_c["kathi_roll"]["confirmed_keep"], "33")
        final_txt = (REPORTS_2_25_DIR / "stage2_25_final_readiness_report.md").read_text(encoding="utf-8")
        self.assertIn("**`NOT READY`**", final_txt)


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(TestStage225Reconciliation)
    res = unittest.TextTestRunner(verbosity=2).run(suite)
    sys.exit(0 if res.wasSuccessful() else 1)
