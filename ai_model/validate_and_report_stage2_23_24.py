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
from audit_stage2_13_readiness import DHASH_NEAR_DUP_MAX_BITS
from prepare_stage2_8b_review_system import DATASET_DIR, collect_immutable_snapshot
from sync_stage2_8b_review_progress import now_iso, read_csv_rows, sha256_file
from validate_and_report_stage2_16_19 import EXPECTED_PROTECTED_HASHES, check_html_js_syntax

AI_MODEL_DIR = Path(r"J:\Nutriscan\ai_model")
FINAL_REPORT_MD = DATASET_DIR / "reports" / "stage2_23_24_dataset_readiness_audit_report_v1.md"


def extract_inline_js(html_path: Path) -> str:
    text = html_path.read_text(encoding="utf-8")
    scripts = re.findall(r"<script[^>]*>(.*?)</script>", text, flags=re.S | re.I)
    return "\n;\n".join(scripts)


class TestStage223To24(unittest.TestCase):
    def test_protected_hashes_unchanged(self):
        for path_str, expected in EXPECTED_PROTECTED_HASHES.items():
            p = Path(path_str)
            self.assertTrue(p.exists(), f"Missing protected file: {p}")
            self.assertEqual(sha256_file(p), expected, f"Protected hash changed: {p}")

    def test_stage2_23_supplemental_v5_integrity_and_dedup(self):
        v5_dir = DATASET_DIR / "supplemental_v5"
        man_rows = read_csv_rows(v5_dir / "supplemental_v5_candidate_manifest_v1.csv")
        rev_rows = read_csv_rows(v5_dir / "human_review_supplemental_v5_v1.csv")
        aud_rows = read_csv_rows(v5_dir / "supplemental_v5_source_license_audit_v1.csv")
        self.assertEqual(len(man_rows), len(rev_rows))
        self.assertGreater(len(man_rows), 0)
        self.assertGreater(len(aud_rows), len(man_rows))

        for r in rev_rows:
            self.assertEqual(r["human_final_decision"], "pending")
            self.assertEqual(r["reviewer_status"], "pending")
            self.assertEqual(r["commercial_use_permitted"], "YES")
            self.assertTrue(r["creator_or_attribution"])
            self.assertTrue(r["license_url"])
            self.assertTrue(r["attribution_requirement"])
            lp = Path(r["local_image_path"])
            self.assertTrue(lp.exists(), f"Missing v5 image: {lp}")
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

        v5_shas = set()
        v5_dhashes = []
        for r in man_rows:
            sh = r["sha256"]
            dh = int(r["dhash"], 16)
            self.assertNotIn(sh, prior_shas, f"SHA collision vs priors: {r['filename']}")
            self.assertNotIn(sh, v5_shas, f"Internal v5 SHA collision: {r['filename']}")
            self.assertNotIn(r["original_source_url"], prior_urls, f"URL collision vs priors: {r['filename']}")
            self.assertFalse(any(hamming_distance(dh, kd) <= DHASH_NEAR_DUP_MAX_BITS for kd in prior_dhashes), f"Near dup vs priors: {r['filename']}")
            self.assertFalse(any(hamming_distance(dh, vd) <= DHASH_NEAR_DUP_MAX_BITS for vd in v5_dhashes), f"Internal near dup: {r['filename']}")
            v5_shas.add(sh)
            v5_dhashes.append(dh)

    def test_stage2_24_hub_v3_and_readiness_audit(self):
        hub_dir = DATASET_DIR / "human_review_hub_v3"
        hub_html = hub_dir / "00_master_review_workspace_v3.html"
        q_csv = hub_dir / "workspace_queues_summary_v3.csv"
        c_csv = hub_dir / "workspace_category_shortages_v3.csv"
        for p in (hub_html, q_csv, c_csv):
            self.assertTrue(p.exists(), f"Missing Stage 2.24 Hub v3 output: {p}")

        q_rows = read_csv_rows(q_csv)
        self.assertEqual(len(q_rows), 6)
        for q in q_rows:
            self.assertTrue((hub_dir / q["dashboard_href"]).resolve().exists(), f"Broken dashboard href: {q['dashboard_href']}")
            self.assertTrue((hub_dir / q["csv_href"]).resolve().exists(), f"Broken csv href: {q['csv_href']}")
            self.assertEqual(q["keep_in_csv"], "0")
            self.assertEqual(q["flag_in_csv"], "0")
            self.assertEqual(q["reject_in_csv"], "0")

        ok, msg = check_html_js_syntax(hub_html)
        self.assertTrue(ok, f"Hub v3 JS syntax check failed: {msg}")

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
  const qV5 = HUB_DATA.queues.find(q => q.queue_id === 'stage2_23_supplemental_v5');
  assert(qV5 && qV5.items.length > 0, 'v5 queue must exist and be non-empty');
  const firstV5 = qV5.items[0].fn;
  safeWriteStorage(qV5.storage_key, { [firstV5]: { d: 'KEEP', r: 'clean test' } });
  const exported = buildQueueSafeSavePayload(qV5, safeReadStorage(qV5.storage_key));
  assert.strictEqual(exported.schema_version, 'stage2_23_supp_v5');
  const snap = buildSnapshotPayload();
  assert.strictEqual(snap.schema_version, 'stage2_24_hub_snapshot_v3');
  const entries = detectAndExtractImportEntries(snap, HUB_DATA);
  assert(entries.length >= 550);
  console.log('HUB_V3_JS_FUNCTIONAL_TESTS_OK');
})();
`;
vm.runInContext(testScript, sandbox);
"""
        proc = subprocess.run(["node", "-e", func_test_js], input=js_code, text=True, capture_output=True, encoding="utf-8")
        self.assertEqual(proc.returncode, 0, f"Hub v3 JS functional test failed:\n{proc.stdout}\n{proc.stderr}")
        self.assertIn("HUB_V3_JS_FUNCTIONAL_TESTS_OK", proc.stdout)

        prep_dir = DATASET_DIR / "training_prep_v3"
        cfg = json.loads((prep_dir / "training_config_template_v3.json").read_text(encoding="utf-8"))
        self.assertEqual(cfg["overall_readiness_status"], "NOT READY")
        self.assertFalse(cfg["ready_to_execute"])
        self.assertEqual(cfg["confirmed_keep_total"], 420)
        self.assertEqual(cfg["exact_sha256_duplicates_all_active"], 0)
        self.assertEqual(cfg["exact_url_duplicates_all_active"], 0)
        self.assertEqual(cfg["near_dhash_le6_pairs_all_active"], 0)


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(TestStage223To24)
    res = unittest.TextTestRunner(verbosity=2).run(suite)
    sys.exit(0 if res.wasSuccessful() else 1)
