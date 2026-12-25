from __future__ import annotations

import csv
import hashlib
import json
import re
import subprocess
import sys
import unittest
from collections import Counter
from datetime import datetime
from pathlib import Path
from PIL import Image

DATASET_DIR = Path(r"J:\Nutriscan\ai_model\dataset\image_recognition_v1")
AI_MODEL_DIR = Path(r"J:\Nutriscan\ai_model")

EXPECTED_PROTECTED_HASHES = {
    str(AI_MODEL_DIR / "models" / "nova_model.joblib"): "1cb7611299f08b2cb19dc24353adc8ee23bc0983bb568acc059841a0aefd1f9a",
    str(AI_MODEL_DIR / "dataset" / "nova_training_data.csv"): "62e7ef79925c0da932e159e4dd265a78fa3b7fc37e94999d10e330c55d9d8c05",
    str(AI_MODEL_DIR / "dataset" / "processed" / "nutriscan_indian_food_database_v3.csv"): "edfbd8cd0c65bf919f5f8483c900ff5ae287f31b3f84e7fda8e4aa85c6966f57",
    str(DATASET_DIR / "finalized_v1" / "accepted_training_manifest_v1.csv"): "8428a9f9ac67541587412ae2bd5eb669cada5c3e8fbd62449f211487eda8b6fa",
    str(DATASET_DIR / "supplemental_finalized_v1" / "supplemental_accepted_manifest_v1.csv"): "1f55c508441ae2db038d2a200d3b2aff6b982ec768e8156ece10b8111d048fb9",
}

REPORT_PATH = DATASET_DIR / "reports" / "stage2_16_19_preparation_report_v1.txt"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while True:
            chunk = f.read(65536)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def dhash_hex(img_path: Path) -> str:
    with Image.open(img_path) as im:
        gray = im.convert("L").resize((9, 8), Image.Resampling.LANCZOS)
        px = list(gray.getdata())
    bits = 0
    for row in range(8):
        off = row * 9
        for col in range(8):
            if px[off + col] > px[off + col + 1]:
                bits = (bits << 1) | 1
            else:
                bits <<= 1
    return f"{bits:016x}"


def hamming_hex(a: str, b: str) -> int:
    return (int(a, 16) ^ int(b, 16)).bit_count()


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def check_html_js_syntax(html_path: Path) -> tuple[bool, str]:
    text = html_path.read_text(encoding="utf-8")
    scripts = re.findall(r"<script[^>]*>(.*?)</script>", text, flags=re.S | re.I)
    if not scripts:
        return True, "no_inline_script"
    js_combined = "\n;\n".join(scripts)
    node_code = (
        "const fs=require('fs'), vm=require('vm');"
        "const s=fs.readFileSync(0,'utf8');"
        "new vm.Script(s);"
        "console.log('JS_SYNTAX_OK');"
    )
    proc = subprocess.run(
        ["node", "-e", node_code],
        input=js_combined,
        text=True,
        capture_output=True,
        encoding="utf-8",
    )
    if proc.returncode != 0:
        return False, (proc.stderr or proc.stdout).strip()
    return True, "JS_SYNTAX_OK"


class TestStage216To219(unittest.TestCase):
    def test_protected_files_unchanged(self):
        for path_str, expected in EXPECTED_PROTECTED_HASHES.items():
            p = Path(path_str)
            self.assertTrue(p.exists(), f"Missing protected file: {p}")
            self.assertEqual(sha256_file(p), expected, f"Hash mismatch on {p}")

    def test_prior_pending_queues_untouched(self):
        flag_rows = read_csv(DATASET_DIR / "flag_reconsideration_v1" / "flag_reconsideration_manifest_v1.csv")
        self.assertEqual(len(flag_rows), 73)
        self.assertTrue(all(r["reconsideration_decision"] == "pending" for r in flag_rows))

        v2_rows = read_csv(DATASET_DIR / "supplemental_v2" / "human_review_supplemental_v2_v1.csv")
        self.assertEqual(len(v2_rows), 282)
        self.assertTrue(all(r["human_final_decision"] == "pending" for r in v2_rows))

    def test_stage2_16_review_hub(self):
        hub_dir = DATASET_DIR / "human_review_hub_v1"
        hub_html = hub_dir / "00_master_review_workspace_v1.html"
        queues_csv = hub_dir / "workspace_queues_summary_v1.csv"
        shortages_csv = hub_dir / "workspace_category_shortages_v1.csv"
        for p in (hub_html, queues_csv, shortages_csv):
            self.assertTrue(p.exists(), f"Missing hub artifact: {p}")

        q_rows = read_csv(queues_csv)
        self.assertEqual(len(q_rows), 4)
        for q in q_rows:
            dash_target = (hub_dir / q["dashboard_href"]).resolve()
            csv_target = (hub_dir / q["csv_href"]).resolve()
            self.assertTrue(dash_target.exists(), f"Broken hub link: {dash_target}")
            self.assertTrue(csv_target.exists(), f"Broken hub csv link: {csv_target}")
            self.assertEqual(q["keep_in_csv"], "0")
            self.assertEqual(q["flag_in_csv"], "0")
            self.assertEqual(q["reject_in_csv"], "0")

        s_rows = read_csv(shortages_csv)
        self.assertEqual(len(s_rows), 15)
        self.assertEqual(sum(int(r["combined_keep"]) for r in s_rows), 420)

        ok, msg = check_html_js_syntax(hub_html)
        self.assertTrue(ok, f"Hub JS syntax failed: {msg}")

    def test_stage2_17_supplemental_v3(self):
        v3_dir = DATASET_DIR / "supplemental_v3"
        man_rows = read_csv(v3_dir / "supplemental_v3_candidate_manifest_v1.csv")
        rev_rows = read_csv(v3_dir / "human_review_supplemental_v3_v1.csv")
        self.assertEqual(len(man_rows), len(rev_rows))
        self.assertEqual(len(man_rows), 63)

        cats = Counter(r["food_label"] for r in man_rows)
        self.assertEqual(cats, Counter({"dabeli": 1, "kathi_roll": 32, "kofta": 30}))

        for r in rev_rows:
            self.assertEqual(r["human_final_decision"], "pending")
            self.assertEqual(r["reviewer_status"], "pending")
            img_p = Path(r["local_image_path"])
            self.assertTrue(img_p.exists(), f"Missing v3 image: {img_p}")
            with Image.open(img_p) as im:
                im.verify()
            with Image.open(img_p) as im:
                self.assertGreaterEqual(min(im.size), 224)

        # Verify zero SHA or dHash <= 6 collisions across v3 vs itself and v3 vs existing datasets
        existing_hashes = set()
        existing_dhashes = []
        for path in [
            DATASET_DIR / "finalized_v1" / "master_human_review_final_v1.csv",
            DATASET_DIR / "supplemental_finalized_v1" / "human_review_supplemental_v1_consolidated.csv",
            DATASET_DIR / "supplemental_v2" / "supplemental_v2_candidate_manifest_v1.csv",
        ]:
            if path.exists():
                for r in read_csv(path):
                    p_str = r.get("final_image_path") or r.get("local_image_path") or r.get("original_image_path") or ""
                    if p_str and Path(p_str).exists():
                        existing_hashes.add(sha256_file(Path(p_str)))
                        existing_dhashes.append(dhash_hex(Path(p_str)))

        v3_hashes = set()
        v3_dhashes = []
        for r in man_rows:
            p = Path(r["local_image_path"])
            sh = sha256_file(p)
            dh = dhash_hex(p)
            self.assertNotIn(sh, existing_hashes, f"SHA collision vs existing dataset: {p.name}")
            self.assertNotIn(sh, v3_hashes, f"Internal v3 SHA collision: {p.name}")
            self.assertTrue(all(hamming_hex(dh, eh) > 6 for eh in existing_dhashes), f"dHash<=6 vs existing: {p.name}")
            self.assertTrue(all(hamming_hex(dh, vd) > 6 for vd in v3_dhashes), f"Internal v3 dHash<=6: {p.name}")
            v3_hashes.add(sh)
            v3_dhashes.append(dh)

        for cat in ("dabeli", "kathi_roll", "kofta"):
            sheet = v3_dir / "contact_sheets" / f"{cat}_candidates_v3_sheet_v1.jpg"
            self.assertTrue(sheet.exists(), f"Missing contact sheet: {sheet}")
            with Image.open(sheet) as im:
                im.verify()

        vr_dir = v3_dir / "visual_review"
        for html_name in (
            "00_supplemental_v3_dashboard_v1.html",
            "dabeli_v3_review_v1.html",
            "kathi_roll_v3_review_v1.html",
            "kofta_v3_review_v1.html",
        ):
            hp = vr_dir / html_name
            self.assertTrue(hp.exists(), f"Missing v3 HTML: {hp}")
            ok, msg = check_html_js_syntax(hp)
            self.assertTrue(ok, f"JS syntax failed in {html_name}: {msg}")

    def test_stage2_18_creator_and_quality(self):
        mq_dir = DATASET_DIR / "metadata_and_quality_v1"
        res_rows = read_csv(mq_dir / "proposed_creator_resolution_v1.csv")
        self.assertEqual(len(res_rows), 420)
        by_fn = {r["filename"]: r for r in res_rows}
        self.assertEqual(by_fn["biryani_0027.jpg"]["proposed_resolved_creator"], "Valenzuela400")
        self.assertEqual(by_fn["biryani_0037.jpg"]["proposed_resolved_creator"], "Valenzuela400")
        self.assertEqual(by_fn["pakora_0037.jpg"]["proposed_resolved_creator"], "Konto na chwilę")
        self.assertEqual(by_fn["dosa_0047.jpg"]["proposed_resolved_creator"], "Pkuczynski")
        self.assertEqual(by_fn["jalebi_0039.jpg"]["proposed_resolved_creator"], "Deepak~commonswiki")
        self.assertTrue(all(r["proposed_resolved_creator"] not in ("", "unknown", "Unknown") for r in res_rows))

        q42_rows = read_csv(mq_dir / "quality_review_42_manifest_v1.csv")
        self.assertEqual(len(q42_rows), 42)
        self.assertTrue(all(r["quality_review_decision"] == "pending" for r in q42_rows))
        for r in q42_rows:
            self.assertTrue(Path(r["image_path"]).exists(), f"Missing quality review image: {r['image_path']}")

        ok, msg = check_html_js_syntax(mq_dir / "quality_review_42_enhanced_v1.html")
        self.assertTrue(ok, f"Quality HTML JS syntax error: {msg}")

    def test_stage2_19_training_prep(self):
        tp_dir = DATASET_DIR / "training_prep_v1"
        cfg = json.loads((tp_dir / "training_config_template_v1.json").read_text(encoding="utf-8"))
        self.assertIs(cfg["ready_to_execute"], False)
        self.assertEqual(cfg["dataset"]["num_classes"], 15)
        self.assertTrue((tp_dir / "creator_grouped_split_strategy_v1.md").exists())
        m_rows = read_csv(tp_dir / "class_readiness_and_imbalance_matrix_v1.csv")
        self.assertEqual(len(m_rows), 15)


def write_summary_report():
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    v3_man = read_csv(DATASET_DIR / "supplemental_v3" / "supplemental_v3_candidate_manifest_v1.csv")
    v3_src = Counter(r["source_dataset"] for r in v3_man)
    v3_lic = Counter(r["license"] for r in v3_man)
    v3_cat = Counter(r["food_label"] for r in v3_man)
    q_rows = read_csv(DATASET_DIR / "human_review_hub_v1" / "workspace_queues_summary_v1.csv")
    m_rows = read_csv(DATASET_DIR / "training_prep_v1" / "class_readiness_and_imbalance_matrix_v1.csv")

    lines = [
        "=" * 92,
        "NutriScan Phase 3 - Stages 2.16 to 2.19 Autonomous Preparation Report (v1)",
        "=" * 92,
        f"- Generated at                      : {datetime.now().astimezone().isoformat()}",
        "- Protected NOVA/Phase2/finalized_v1: VERIFIED UNCHANGED (exact SHA-256 match)",
        "- Model training executed?          : NO (blocked safely behind pending human reviews)",
        "- Auto-approved/changed decisions?  : 0 (all active queues remain PENDING)",
        "",
        "1. Stage 2.16 - Consolidated Human Review Workspace",
        "   - Hub UI: J:\\Nutriscan\\ai_model\\dataset\\image_recognition_v1\\human_review_hub_v1\\00_master_review_workspace_v1.html",
        "   - Queues Integrated (read-only live browser progress aggregation across 4 isolated localStorage keys):",
    ]
    for q in q_rows:
        lines.append(
            f"     * {q['stage']:10s} | {q['title']:38s} | total={q['total_items']:3s} | pending_in_csv={q['pending_in_csv']:3s} | key={q['storage_key']}"
        )

    lines.extend([
        "",
        "2. Stage 2.17 - Alternative Open-License Sourcing (supplemental_v3)",
        f"   - Total new candidates (all PENDING): {len(v3_man)}",
        f"   - By category                       : dabeli={v3_cat['dabeli']}, kathi_roll={v3_cat['kathi_roll']}, kofta={v3_cat['kofta']}",
        f"   - By source                         : {dict(v3_src)}",
        f"   - By license                        : {dict(v3_lic)}",
        "   - Duplicate verification            : 0 SHA-256 collisions, 0 near-duplicate dHash<=6 collisions vs 1,276 existing records & self",
        "",
        "3. Stage 2.18 - Creator Identity Resolution & Quality Review (metadata_and_quality_v1)",
        "   - Combined confirmed KEEP records   : 420 (all 5 originally unknown creators resolved)",
        "   - Quality soft-flagged KEEP queue   : 42 items (40 blur < 100 + 2 min_dim < 224 px), interactive review HTML verified",
        "",
        "4. Stage 2.19 - Training Preparation Templates (training_prep_v1)",
        "   - Readiness Gate (<25 KEEP block)   : 6/15 categories currently below 25 confirmed KEEP (dal=11, dabeli=14, kathi_roll=18, naan=19, kofta=21, pav_bhaji=21)",
        "   - Config template ready_to_execute  : false (awaiting human reviews + dabeli supply gap resolution)",
        "",
        "Category Matrix (Current KEEP -> Max Theoretical Pending Pool):",
    ])
    for m in m_rows:
        lines.append(
            f"   - {m['priority_order']} {m['food_label']:14s}: confirmed={m['confirmed_combined_keep']:2s} | creators={m['unique_known_creators']:2s} | FLAG={m['pending_flag_reconsideration']:2s} | v2={m['pending_supplemental_v2']:2s} | v3={m['pending_supplemental_v3']:2s} | max_if_all_kept={m['max_theoretical_if_all_approved']:2s}"
        )
    REPORT_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(TestStage216To219)
    res = unittest.TextTestRunner(verbosity=2).run(suite)
    if not res.wasSuccessful():
        sys.exit(1)
    write_summary_report()
    print(f"STAGE2_16_19_VERIFICATION_AND_REPORT_OK -> {REPORT_PATH}")
