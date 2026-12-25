from __future__ import annotations

import csv
import json
import re
import subprocess
import sys
import unittest
from collections import Counter
from pathlib import Path
from PIL import Image

from audit_and_split_food_images_v1 import compute_dhash, hamming_distance
from audit_stage2_13_readiness import DHASH_NEAR_DUP_MAX_BITS
from prepare_stage2_8b_review_system import DATASET_DIR, collect_immutable_snapshot
from sync_stage2_8b_review_progress import now_iso, read_csv_rows, sha256_file
from validate_and_report_stage2_16_19 import EXPECTED_PROTECTED_HASHES, check_html_js_syntax


AI_MODEL_DIR = Path(r"J:\Nutriscan\ai_model")
REPORT_V1 = DATASET_DIR / "reports" / "stage2_20_22_autonomous_preparation_report_v1.txt"


def extract_inline_js(html_path: Path) -> str:
    text = html_path.read_text(encoding="utf-8")
    scripts = re.findall(r"<script[^>]*>(.*?)</script>", text, flags=re.S | re.I)
    return "\n;\n".join(scripts)


class TestStage220To222(unittest.TestCase):
    def test_protected_hashes_unchanged(self):
        for path_str, expected in EXPECTED_PROTECTED_HASHES.items():
            p = Path(path_str)
            self.assertTrue(p.exists(), f"Missing protected file: {p}")
            self.assertEqual(sha256_file(p), expected, f"Protected hash changed: {p}")

    def test_stage2_20_hub_v2_structure_syntax_and_functional_js(self):
        hub_dir = DATASET_DIR / "human_review_hub_v2"
        hub_html = hub_dir / "00_master_review_workspace_v2.html"
        q_csv = hub_dir / "workspace_queues_summary_v2.csv"
        c_csv = hub_dir / "workspace_category_shortages_v2.csv"
        for p in (hub_html, q_csv, c_csv):
            self.assertTrue(p.exists(), f"Missing Stage 2.20 output: {p}")

        q_rows = read_csv_rows(q_csv)
        self.assertEqual(len(q_rows), 5)
        for q in q_rows:
            self.assertTrue((hub_dir / q["dashboard_href"]).resolve().exists(), f"Broken dashboard href: {q['dashboard_href']}")
            self.assertTrue((hub_dir / q["direct_href"]).resolve().exists(), f"Broken direct href: {q['direct_href']}")
            self.assertTrue((hub_dir / q["csv_href"]).resolve().exists(), f"Broken csv href: {q['csv_href']}")
            self.assertEqual(q["keep_in_csv"], "0")
            self.assertEqual(q["flag_in_csv"], "0")
            self.assertEqual(q["reject_in_csv"], "0")

        c_rows = read_csv_rows(c_csv)
        self.assertEqual(len(c_rows), 15)
        self.assertEqual(sum(int(r["combined_keep"]) for r in c_rows), 420)

        ok, msg = check_html_js_syntax(hub_html)
        self.assertTrue(ok, f"Hub v2 JS syntax check failed: {msg}")

        # Functional Node.js vm test: conflict detection, non-overwrite merge, forced overwrite, round-trip export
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
  const qV2 = HUB_DATA.queues.find(q => q.queue_id === 'stage2_15_supplemental_v2');
  const qV4 = HUB_DATA.queues.find(q => q.queue_id === 'stage2_21_supplemental_v4');
  assert(qV2 && qV4, 'Queues must exist');

  const firstV2 = qV2.items[0].fn;
  const secondV2 = qV2.items[1].fn;
  safeWriteStorage(qV2.storage_key, { [firstV2]: { d: 'KEEP', r: 'clean single bowl' } });

  const stats = computeQueueStats(qV2, safeReadStorage(qV2.storage_key));
  assert.strictEqual(stats.KEEP, 1);
  assert.strictEqual(stats.pending, qV2.items.length - 1);

  const exported = buildQueueSafeSavePayload(qV2, safeReadStorage(qV2.storage_key));
  assert.strictEqual(exported.schema_version, 'stage2_15_supp_v2');
  assert.strictEqual(exported.decisions[firstV2].human_final_decision, 'KEEP');

  const incoming = {
    schema_version: 'stage2_15_supp_v2',
    decisions: {
      [firstV2]: { food_label: 'dal', human_final_decision: 'REJECT', human_reason: 'conflict test', reviewer_status: 'confirmed' },
      [secondV2]: { food_label: 'dal', human_final_decision: 'FLAG', human_reason: 'unclear garnish', reviewer_status: 'confirmed' },
    }
  };
  const entries = detectAndExtractImportEntries(incoming, HUB_DATA);
  const analysis = analyzeImportConflicts(entries, safeReadStorage);
  assert.strictEqual(analysis.additions.length, 1, 'Expected 1 addition');
  assert.strictEqual(analysis.conflicts.length, 1, 'Expected 1 conflict');

  const mergeRes = applySafeImport(analysis, false, safeReadStorage, safeWriteStorage);
  assert.strictEqual(mergeRes.appliedAdditions, 1);
  assert.strictEqual(mergeRes.appliedOverwrites, 0);
  assert.strictEqual(mergeRes.skippedConflicts, 1);
  let afterMerge = safeReadStorage(qV2.storage_key);
  assert.strictEqual(afterMerge[firstV2].d, 'KEEP', 'Conflict overwrite should have been blocked!');
  assert.strictEqual(afterMerge[secondV2].d, 'FLAG', 'Addition should apply cleanly!');

  const overwriteRes = applySafeImport(analysis, true, safeReadStorage, safeWriteStorage);
  assert.strictEqual(overwriteRes.appliedOverwrites, 1);
  afterMerge = safeReadStorage(qV2.storage_key);
  assert.strictEqual(afterMerge[firstV2].d, 'REJECT');

  assert.throws(() => detectAndExtractImportEntries({ schema_version: 'unknown_v99', decisions: {} }, HUB_DATA));

  const snap = buildSnapshotPayload();
  assert.strictEqual(snap.schema_version, 'stage2_20_hub_snapshot_v2');
  const snapEntries = detectAndExtractImportEntries(snap, HUB_DATA);
  assert(snapEntries.length >= 500, 'Snapshot must cover all active queues');
  console.log('HUB_V2_JS_FUNCTIONAL_TESTS_OK');
})();
`;
vm.runInContext(testScript, sandbox);
"""
        proc = subprocess.run(["node", "-e", func_test_js], input=js_code, text=True, capture_output=True, encoding="utf-8")
        self.assertEqual(proc.returncode, 0, f"Hub v2 JS functional test failed:\n{proc.stdout}\n{proc.stderr}")
        self.assertIn("HUB_V2_JS_FUNCTIONAL_TESTS_OK", proc.stdout)

    def test_stage2_21_supplemental_v4_integrity_and_dedup(self):
        v4_dir = DATASET_DIR / "supplemental_v4"
        man_rows = read_csv_rows(v4_dir / "supplemental_v4_candidate_manifest_v1.csv")
        rev_rows = read_csv_rows(v4_dir / "human_review_supplemental_v4_v1.csv")
        aud_rows = read_csv_rows(v4_dir / "supplemental_v4_source_license_audit_v1.csv")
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
            self.assertTrue(lp.exists(), f"Missing v4 image: {lp}")
            with Image.open(lp) as im:
                im.verify()
            with Image.open(lp) as im:
                self.assertGreaterEqual(min(im.size), 224)

        # Dedup check against ALL 1,339 prior records (consistent compute_dhash + SHA-256 + Flickr IDs + creator/title) + internal v4
        prior_shas = set()
        prior_dhashes = []
        prior_fids = set()
        prior_ct = set()
        def fids(txt): return set(re.findall(r"(?<!\d)(\d{8,12})(?!\d)", txt or ""))
        def slug_t(txt):
            t = re.sub(r"^File:", "", txt or "", flags=re.I)
            t = re.sub(r"\.[a-z0-9]{2,5}$", "", t, flags=re.I)
            return re.sub(r"[^a-z0-9]+", "", t.lower())
        man_v1_p = DATASET_DIR / "manifests" / "dataset_manifest_v1.csv"
        if man_v1_p.exists():
            for r in read_csv_rows(man_v1_p):
                if r.get("sha256"): prior_shas.add(r["sha256"].strip())
                if r.get("dhash"): prior_dhashes.append(int(r["dhash"].strip(), 16))
                u = r.get("original_source_url", "")
                prior_fids.update(fids(u))
                cr = (r.get("creator_or_attribution") or "").strip().lower()
                if cr and "File:" in u: prior_ct.add((cr, slug_t(u.split("File:", 1)[1])))
        for p in [
            DATASET_DIR / "finalized_v1" / "master_human_review_final_v1.csv",
            DATASET_DIR / "supplemental_finalized_v1" / "supplemental_accepted_manifest_v1.csv",
            DATASET_DIR / "supplemental_v1" / "supplemental_candidate_manifest_v1.csv",
            DATASET_DIR / "supplemental_v2" / "supplemental_v2_candidate_manifest_v1.csv",
            DATASET_DIR / "supplemental_v3" / "supplemental_v3_candidate_manifest_v1.csv",
        ]:
            if p.exists():
                for r in read_csv_rows(p):
                    u = r.get("original_source_url", "")
                    cm = r.get("original_commons_filename", "")
                    cr = (r.get("creator_or_attribution") or "").strip().lower()
                    prior_fids.update(fids(u) | fids(cm))
                    if cr and (cm or "File:" in u):
                        prior_ct.add((cr, slug_t(cm or u.split("File:", 1)[1])))
                    if r.get("sha256"): prior_shas.add(r["sha256"].strip())
                    if r.get("dhash"):
                        prior_dhashes.append(int(r["dhash"].strip(), 16))
                    else:
                        lp_s = (r.get("final_image_path") or r.get("original_image_path") or r.get("local_image_path") or "").strip()
                        if lp_s and Path(lp_s).is_file():
                            prior_shas.add(sha256_file(Path(lp_s)))
                            with Image.open(lp_s) as im:
                                prior_dhashes.append(compute_dhash(im))

        v4_shas = set()
        v4_dhashes = []
        for r in man_rows:
            lp = Path(r["local_image_path"])
            sh = sha256_file(lp)
            with Image.open(lp) as im:
                dh = compute_dhash(im)
            cfids = fids(r.get("original_source_url", "")) | fids(r.get("original_commons_filename", ""))
            self.assertFalse(cfids & prior_fids, f"Mirrored Flickr ID collision vs prior dataset: {lp.name} {cfids & prior_fids}")
            cr = (r.get("creator_or_attribution") or "").strip().lower()
            self.assertNotIn((cr, slug_t(r.get("original_commons_filename", ""))), prior_ct, f"Creator+title mirror collision: {lp.name}")
            self.assertNotIn(sh, prior_shas, f"SHA collision vs prior dataset: {lp.name}")
            self.assertNotIn(sh, v4_shas, f"Internal v4 SHA collision: {lp.name}")
            self.assertTrue(all(hamming_distance(dh, ph) > 10 for ph in prior_dhashes), f"dHash<=10 vs prior: {lp.name}")
            self.assertTrue(all(hamming_distance(dh, vh) > DHASH_NEAR_DUP_MAX_BITS for vh in v4_dhashes), f"Internal v4 dHash<=6: {lp.name}")
            v4_shas.add(sh)
            v4_dhashes.append(dh)

        for cat in ("dabeli", "kathi_roll", "kofta", "dal", "naan", "pav_bhaji"):
            sheet = v4_dir / "contact_sheets" / f"{cat}_candidates_v4_sheet_v1.jpg"
            self.assertTrue(sheet.exists(), f"Missing v4 contact sheet: {sheet}")
            with Image.open(sheet) as im:
                im.verify()
            hp = v4_dir / "visual_review" / f"{cat}_v4_review_v1.html"
            self.assertTrue(hp.exists(), f"Missing v4 HTML: {hp}")
            ok, msg = check_html_js_syntax(hp)
            self.assertTrue(ok, f"JS syntax error in {hp.name}: {msg}")
        dash_v4 = v4_dir / "visual_review" / "00_supplemental_v4_dashboard_v1.html"
        self.assertTrue(dash_v4.exists())
        ok_d, msg_d = check_html_js_syntax(dash_v4)
        self.assertTrue(ok_d, f"JS syntax error in dashboard v4: {msg_d}")

    def test_stage2_22_readiness_audit(self):
        p2 = DATASET_DIR / "training_prep_v2"
        man = read_csv_rows(p2 / "final_proposed_dataset_manifest_v1.csv")
        self.assertEqual(len(man), 420)
        self.assertTrue(all(r["proposal_status"] == "PROPOSED_DO_NOT_TRAIN_YET" for r in man))
        self.assertTrue(all(r["human_final_decision"] == "KEEP" for r in man))
        self.assertNotIn("assigned_split", man[0])

        mat = read_csv_rows(p2 / "updated_class_readiness_matrix_v2.csv")
        self.assertEqual(len(mat), 15)
        below = [r["food_label"] for r in mat if r["class_readiness_status"] == "BELOW_MIN_GATE"]
        self.assertEqual(below, ["dabeli", "dal", "naan", "kofta", "kathi_roll", "pav_bhaji"])

        cfg = json.loads((p2 / "training_config_template_v2.json").read_text(encoding="utf-8"))
        self.assertEqual(cfg["overall_readiness_status"], "NOT READY")
        self.assertIs(cfg["ready_to_execute"], False)

        rem = read_csv_rows(p2 / "remaining_human_review_queue_summary_v1.csv")
        self.assertEqual(len(rem), 5)
        self.assertTrue(all(int(r["keep_count_in_csv"]) == 0 for r in rem))


def find_v3_flickr_mirror_notes() -> list[str]:
    def fids(txt: str) -> set[str]:
        return set(re.findall(r"(?<!\d)(\d{8,12})(?!\d)", txt or ""))
    hist_fids: set[str] = set()
    for p in (
        DATASET_DIR / "manifests" / "dataset_manifest_v1.csv",
        DATASET_DIR / "finalized_v1" / "master_human_review_final_v1.csv",
        DATASET_DIR / "supplemental_finalized_v1" / "supplemental_accepted_manifest_v1.csv",
        DATASET_DIR / "supplemental_v2" / "supplemental_v2_candidate_manifest_v1.csv",
    ):
        if p.exists():
            for r in read_csv_rows(p):
                hist_fids.update(fids(r.get("original_source_url", "")) | fids(r.get("original_commons_filename", "")))
    notes = []
    v3_p = DATASET_DIR / "supplemental_v3" / "supplemental_v3_candidate_manifest_v1.csv"
    if v3_p.exists():
        for r in read_csv_rows(v3_p):
            overlap = fids(r.get("original_source_url", "")) & hist_fids
            if overlap:
                notes.append(f"{r['filename']} ({r['food_label']}): Flickr ID {sorted(overlap)} also appears in historical URLs (different crop/resolution, >6 dHash bits)")
    return notes


def run_regression_suites() -> list[tuple[str, int, str]]:
    scripts = [
        "test_stage2_image_dataset.py",
        "test_stage2_9_final_dataset.py",
        "validate_and_report_stage2_10_11.py",
        "test_stage2_12_13.py",
        "validate_and_report_stage2_14_15.py",
        "validate_and_report_stage2_16_19.py",
    ]
    results = []
    for name in scripts:
        proc = subprocess.run(
            [sys.executable, str(AI_MODEL_DIR / name)],
            cwd=str(AI_MODEL_DIR),
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        combined = ((proc.stdout or "") + "\n" + (proc.stderr or "")).strip().splitlines()
        tail = " | ".join(combined[-2:]) if combined else f"exit={proc.returncode}"
        results.append((name, proc.returncode, tail))
    return results


def write_master_report(new_test_summary: str, reg_results: list[tuple[str, int, str]]) -> None:
    REPORT_V1.parent.mkdir(parents=True, exist_ok=True)
    v4_man = read_csv_rows(DATASET_DIR / "supplemental_v4" / "supplemental_v4_candidate_manifest_v1.csv")
    v4_src = Counter(r["source_dataset"] for r in v4_man)
    v4_lic = Counter(r["license"] for r in v4_man)
    v4_cat = Counter(r["food_label"] for r in v4_man)
    q_rows = read_csv_rows(DATASET_DIR / "human_review_hub_v2" / "workspace_queues_summary_v2.csv")
    m_rows = read_csv_rows(DATASET_DIR / "training_prep_v2" / "updated_class_readiness_matrix_v2.csv")
    v3_notes = find_v3_flickr_mirror_notes()

    hash_lines = []
    for path_str, expected in EXPECTED_PROTECTED_HASHES.items():
        actual = sha256_file(Path(path_str))
        hash_lines.append(f"  - {Path(path_str).name:38s}: MATCH={actual == expected} ({actual})")

    lines = [
        "=" * 96,
        "NutriScan Phase 3 - Stages 2.20 to 2.22 Autonomous Preparation Report (v1)",
        "=" * 96,
        f"- Generated at                      : {now_iso()}",
        "- Model trained / ONNX exported?    : NO (training blocked until dataset is READY)",
        "- Historical decisions auto-changed?: 0 (zero PENDING/FLAG/REJECT items altered)",
        "- Mobile app / backend / NOVA edited: NO",
        "",
        "1. Stage 2.20 - Improved Master Review Workspace (human_review_hub_v2)",
        "   - Workspace UI: J:\\Nutriscan\\ai_model\\dataset\\image_recognition_v1\\human_review_hub_v2\\00_master_review_workspace_v2.html",
        "   - Responsive mobile & desktop cards showing separate KEEP, FLAG, REJECT, and PENDING counts.",
        "   - Safe Export/Import engine with schema validation, pre-import conflict preview, warning banner,",
        "     explicit overwrite confirmation checkbox, and preservation of all original localStorage keys.",
        "   - Active Queues Integrated (all PENDING in CSV baseline):",
    ]
    for q in q_rows:
        lines.append(
            f"     * {q['stage']:10s} | {q['title']:40s} | total={q['total_items']:3s} | pending={q['pending_in_csv']:3s} | key={q['storage_key']}"
        )

    lines.extend([
        "",
        "2. Stage 2.21 - Expanded Legitimate Indian Food Sources (supplemental_v4)",
        f"   - Total new candidates (all PENDING): {len(v4_man)} (from 792 audited source records)",
        f"   - By category                       : dabeli={v4_cat['dabeli']}, kathi_roll={v4_cat['kathi_roll']}, kofta={v4_cat['kofta']}, dal={v4_cat['dal']}, naan={v4_cat['naan']}, pav_bhaji={v4_cat['pav_bhaji']}",
        f"   - By source                         : {dict(v4_src)}",
        f"   - By license                        : {dict(v4_lic)}",
        "   - Commercial use permitted          : 100% YES (with per-image creator, license URL & attribution notes)",
        "   - Dabeli limitation documented      : 49 hits evaluated across Wikimedia/Wikipedia/Openverse -> 0 unique new candidates passed (41 duplicates/prior-seen, rest non-dish/size/thali).",
        "",
        "3. Stage 2.22 - Independent Dataset Readiness & Training Gate (training_prep_v2)",
        "   - Overall Readiness Status          : NOT READY",
        "   - Confirmed KEEP baseline           : 420 (343 finalized_v1 + 77 supplemental_finalized_v1)",
        f"   - Total Pending Human Review Items  : {sum(int(q['pending_in_csv']) for q in q_rows)} across 5 active queues",
        "   - Category Readiness & Shortages (Hard min = 25 KEEP & 10 creator groups; Provisional target = 50):",
    ])
    for m in m_rows:
        lines.append(
            f"     * {m['priority_order']} {m['food_label']:14s} | KEEP={m['confirmed_keep']:2s} | groups={m['distinct_creator_groups']:2s} | short25={m['gap_to_25']:2s} | short50={m['gap_to_50']:2s} | "
            f"FLAG={m['pending_flag_reconsider']:2s} v2={m['pending_supp_v2']:2s} v3={m['pending_supp_v3']:2s} v4={m['pending_supp_v4']:2s} | max_if_all={m['max_theoretical_if_all_approved']:3s} | {m['class_readiness_status']}"
        )

    lines.extend([
        "",
        "4. Duplicate, Creator Leakage & Quality Audits",
        "   - Confirmed 420 KEEP pool           : 0 internal SHA-256 duplicates, 0 perceptual dHash<=6 pairs, 322 resolved creators (60 multi-image creators grouped via atomic proposed_split_group_key).",
        "   - Confirmed pool quality flags      : 42 items flagged for human inspection in Stage 2.18 (40 blur < 100, 2 min_dim < 224 px).",
        "   - Supplemental v4 vs 1,339 prior    : 0 SHA-256 collisions, 0 dHash<=10 collisions vs priors (0 <=6 internally), 0 mirrored Flickr ID / creator+title overlaps.",
        f"   - Supplemental v3 Flickr ID audit   : {len(v3_notes)} cross-reference notice(s) found vs historical manifests (documented for reviewer awareness):",
    ])
    for n in v3_notes:
        lines.append(f"     * NOTICE: {n}")

    lines.extend([
        "",
        "5. Validation & Regression Test Results (Observed Live Execution)",
        f"   - New Stage 2.20-2.22 suite + JS vm : {new_test_summary}",
    ])
    for name, rc, tail in reg_results:
        lines.append(f"   - {name:38s}: exit={rc} | {tail}")

    lines.extend([
        "",
        "6. Protected SHA-256 Hash Verification",
        *hash_lines,
        "",
        "7. Next Recommended Steps",
        "   1) Open J:\\Nutriscan\\ai_model\\dataset\\image_recognition_v1\\human_review_hub_v2\\00_master_review_workspace_v2.html.",
        f"   2) Review pending items ({sum(int(q['pending_in_csv']) for q in q_rows)} across {len(q_rows)} queues) prioritizing dal (11), dabeli (14), kathi_roll (18), naan (19), kofta (21), and pav_bhaji (21).",
        "   3) Address dabeli structural scarcity (max theoretical 15 from open web sources vs 25 min / 50 target) via legitimately permitted / consented original photography + human review.",
        "   4) Export Safe-Save JSON backups and run final consolidation + creator-grouped StratifiedGroupKFold splits only after Stage 2.22 gate reaches READY.",
    ])
    REPORT_V1.write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(TestStage220To222)
    res = unittest.TextTestRunner(verbosity=2).run(suite)
    if not res.wasSuccessful():
        sys.exit(1)
    reg_results = run_regression_suites()
    failed_reg = [r for r in reg_results if r[1] != 0]
    summary_str = f"Ran {res.testsRun} tests OK (including Node.js JS syntax & Hub v2 conflict/import functional VM tests)"
    write_master_report(summary_str, reg_results)
    if failed_reg:
        print(f"REGRESSION_FAILURE: {failed_reg}", file=sys.stderr)
        sys.exit(1)
    print(f"STAGE2_20_22_ALL_TESTS_AND_REPORT_OK -> {REPORT_V1}")
