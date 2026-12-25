"""
Verification tests for NutriScan Phase 2 (v3 Bugfix & Safety Release):
- Indian Food Database v3 integrity & preserved nutrient columns
- Bug 1: Search relevance (`Biryani` does not return unrelated `Rice & Biryani` category matches)
- Bug 2: Duplicate detection & diverse ranking (`Maggi`, `Paneer`) without deleting records
- Bug 3: PackSense dietary classification requires ingredient evidence (otherwise `unverified`)
- Bug 4: 7 INDB stock/consomme/kebab records corrected to `unverified`
- Bug 5: `nutrition_verification_status` distinguishes `verified`, `unverified`, `needs_review`
- Bug 6: Spice mixes like `PACK100G_8901774002509` categorized as condiments & not falsely non-veg
- Original NOVA training data & model intact + live `uvicorn` HTTP server roundtrip
"""

import csv
import json
import socket
import subprocess
import sys
import time
import unittest
import urllib.request
from pathlib import Path

from fastapi import HTTPException
from api import (
    ProductInput,
    health,
    indian_food_detail,
    indian_food_filters,
    indian_food_search,
    predict,
)
from indian_food_service import DEFAULT_DB_PATH, load_indian_food_index


def find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Phase2BackendTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.index = load_indian_food_index(DEFAULT_DB_PATH)

    def test_database_counts_and_preserved_columns(self):
        with DEFAULT_DB_PATH.open("r", encoding="utf-8-sig", newline="") as fh:
            reader = csv.DictReader(fh)
            fieldnames = reader.fieldnames or []
            rows = list(reader)

        self.assertEqual(len(rows), 8768)
        self.assertGreaterEqual(len(fieldnames), 115)
        for col in [
            "energy_kj",
            "carb_g",
            "freesugar_g",
            "fibre_g",
            "sfa_mg",
            "mufa_mg",
            "pufa_mg",
            "cholesterol_mg",
            "calcium_mg",
            "iron_mg",
            "potassium_mg",
            "vitc_mg",
            "servings_unit",
            "unit_serving_energy_kcal",
            "dietary_type",
            "dietary_evidence",
            "nutrition_verification_status",
            "ingredients_text",
            "barcode",
        ]:
            self.assertIn(col, fieldnames)

        indb_rows = [r for r in rows if r["dataset_source"] == "Anuvaad INDB 2024.11"]
        recipe_rows = [r for r in indb_rows if r["is_recipe_record"] == "True"]
        self.assertEqual(len(indb_rows), 1014)
        self.assertEqual(len(recipe_rows), 148)

    def test_bug1_biryani_search_relevance(self):
        res = indian_food_search(
            q="Biryani", region="", category="", dietary_type="", record_type="", basis="", include_flagged=True, dedupe=True, limit=15, offset=0
        )
        self.assertGreater(res["total"], 0)
        # Top results must actually contain biryani/biriyani, not "Boiled rice" or "Black rice kheer"
        top_names = [r["food_name"].lower() for r in res["results"][:5]]
        self.assertTrue(all("biryani" in n or "biriyani" in n for n in top_names), top_names)

    def test_bug2_duplicates_not_consecutive_identical(self):
        maggi = indian_food_search(
            q="Maggi", region="", category="", dietary_type="", record_type="", basis="", include_flagged=True, dedupe=True, limit=10, offset=0
        )
        sigs = [(r["food_name"].lower(), r["brand"].lower()) for r in maggi["results"]]
        self.assertEqual(len(sigs), len(set(sigs)), f"Duplicate (name, brand) returned: {sigs}")

        paneer = indian_food_search(
            q="Paneer", region="", category="", dietary_type="", record_type="", basis="", include_flagged=True, dedupe=True, limit=10, offset=0
        )
        # Traditional INDB paneer dishes should appear near the top rather than 6 consecutive plain "Paneer" rows
        self.assertTrue(
            any(r["dataset_source"] == "Anuvaad INDB 2024.11" for r in paneer["results"][:5]),
            [(r["record_id"], r["food_name"]) for r in paneer["results"][:5]],
        )

    def test_bug3_bug4_bug6_evidence_based_dietary_and_spice_mix(self):
        # Bug 4: 7 INDB records lacking recipe ingredients must be unverified
        for rec_id in [
            "INDB_ASC068",
            "INDB_BFP059",
            "INDB_BFP062",
            "INDB_BFP066",
            "INDB_BFP067",
            "INDB_ASC237",
            "INDB_BFP198",
        ]:
            rec = indian_food_detail(rec_id)
            self.assertEqual(rec["dietary_type"], "unverified", rec_id)

        # Bug 3: PackSense item without ingredients must be unverified
        paneer_pack = indian_food_detail("PACK100G_8901262180030")
        self.assertEqual(paneer_pack["dietary_type"], "unverified")
        self.assertEqual(paneer_pack["nutrition_verification_status"], "unverified")

        # Bug 6: Badshah Chicken Biryani Masala is condiment/spice and unverified (no ingredients)
        spice = indian_food_detail("PACK100G_8901774002509")
        self.assertEqual(spice["food_category"], "Chutneys, Pickles & Condiments")
        self.assertEqual(spice["dietary_type"], "unverified")

        # Vegetarian egg kofta curry stays vegetarian
        veg_kofta = indian_food_detail("INDB_ASC207")
        self.assertEqual(veg_kofta["dietary_type"], "vegetarian")
        self.assertEqual(veg_kofta["nutrition_verification_status"], "verified")

    def test_bug5_nutrition_verification_status_and_missing_values(self):
        clean_indb = indian_food_detail("INDB_ASC474")
        self.assertEqual(clean_indb["nutrition_verification_status"], "verified")

        flagged_soup = indian_food_detail("INDB_ASC080")
        self.assertEqual(flagged_soup["nutrition_verification_status"], "needs_review")
        self.assertIn("suspected_mg_entered_as_g_salt", flagged_soup["quality_flags"])

        missing_kcal_item = indian_food_detail("PACK100G_891597003662")
        self.assertIsNone(missing_kcal_item["energy_kcal"])
        self.assertEqual(missing_kcal_item["nutrition_verification_status"], "needs_review")

    def test_health_nova_and_live_uvicorn_http(self):
        h = health()
        self.assertTrue(h["model_loaded"])
        self.assertEqual(h["indian_food_records"], 8768)

        nova_res = predict(ProductInput(ingredients="REFINED WHEAT FLOUR, SUGAR, PALM OIL"))
        self.assertIn(nova_res["nova_group"], [1, 2, 3, 4])

        filters = indian_food_filters()
        self.assertEqual(filters["total_records"], 8768)

        with self.assertRaises(HTTPException) as ctx:
            indian_food_detail("DOES_NOT_EXIST")
        self.assertEqual(ctx.exception.status_code, 404)

        port = find_free_port()
        proc = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "api:app",
                "--host",
                "127.0.0.1",
                "--port",
                str(port),
                "--log-level",
                "warning",
            ],
            cwd=str(Path(__file__).resolve().parent),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        try:
            base = f"http://127.0.0.1:{port}"
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            ready = False
            for _ in range(50):
                if proc.poll() is not None:
                    break
                try:
                    with opener.open(f"{base}/health", timeout=1) as resp:
                        if resp.status == 200:
                            ready = True
                            break
                except Exception:
                    time.sleep(0.25)

            if not ready:
                _, err = proc.communicate(timeout=3)
                self.fail(f"uvicorn failed to start: {err.decode('utf-8', errors='ignore')}")

            with opener.open(f"{base}/indian-foods/search?q=Biryani", timeout=3) as resp:
                self.assertEqual(resp.status, 200)
                body = json.loads(resp.read().decode("utf-8"))
                self.assertGreater(body["total"], 0)
                self.assertIn("biryani", body["results"][0]["food_name"].lower())

            req = urllib.request.Request(
                f"{base}/predict",
                data=json.dumps({"ingredients": "WHEAT FLOUR, SUGAR, PALM OIL"}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with opener.open(req, timeout=3) as resp:
                self.assertEqual(resp.status, 200)
                pred = json.loads(resp.read().decode("utf-8"))
                self.assertIn(pred["nova_group"], [1, 2, 3, 4])
        finally:
            if proc.poll() is None:
                proc.terminate()
                proc.wait(timeout=5)


if __name__ == "__main__":
    unittest.main()
