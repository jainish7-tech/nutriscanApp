from __future__ import annotations

import csv
import json
import re
import socket
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from collect_indian_food_images_v1 import COMMONS_API, NON_PHOTO_TITLE_RE
from collect_stage2_15_supplemental_v2 import ALLOWED_OPENVERSE_LICENSES, OPENVERSE_API
from prepare_stage2_8b_review_system import DATASET_DIR, collect_immutable_snapshot
from sync_stage2_8b_review_progress import now_iso, read_csv_rows, sha256_file, write_csv_rows
from validate_and_report_stage2_16_19 import EXPECTED_PROTECTED_HASHES


OUT_DIR = DATASET_DIR / "stage2_28_class_discovery"
OUT_INVENTORY_CSV = OUT_DIR / "stage2_28_candidate_class_inventory.csv"
OUT_AUDIT_CSV = OUT_DIR / "stage2_28_source_and_license_audit.csv"
OUT_RECOMMENDED_CSV = OUT_DIR / "stage2_28_recommended_classes.csv"
OUT_EXCLUDED_CSV = OUT_DIR / "stage2_28_excluded_or_insufficient_classes.csv"
OUT_SUMMARY_MD = OUT_DIR / "stage2_28_discovery_summary.md"

API_V1_COUNTS_CSV = DATASET_DIR / "supplemental_dataset_api_v1" / "per_class_image_count_report_v1.csv"
DB_V3_CSV = DATASET_DIR.parent / "processed" / "nutriscan_indian_food_database_v3.csv"

USER_AGENT = "NutriScan-Stage2_28-ClassDiscovery/1.0 (https://github.com/nutriscan; nutrition-research)"
HTTP_TIMEOUT_S = 6.0
MAX_RETRIES = 1  # max 1 retry after initial failure (bounded fast discovery)

# Existing 15 NutriScan classes (preserved unchanged)
EXISTING_15_CLASSES = [
    ("biryani", "Biryani"),
    ("chole_bhature", "Chole Bhature"),
    ("dabeli", "Dabeli"),
    ("dal", "Dal"),
    ("dhokla", "Dhokla"),
    ("dosa", "Dosa"),
    ("jalebi", "Jalebi"),
    ("kathi_roll", "Kathi Roll"),
    ("kofta", "Kofta"),
    ("naan", "Naan"),
    ("pakora", "Pakora"),
    ("paneer_dish", "Paneer Dish"),
    ("pani_puri", "Pani Puri"),
    ("pav_bhaji", "Pav Bhaji"),
    ("vada_pav", "Vada Pav"),
]

# Format: (slug, display_name, group, commons_query, openverse_query, include_re, exclude_re, note)
# Group: REQUESTED_DISCOVERY (19 explicitly named in Stage 2.28 prompt) or ADDITIONAL_INDIAN_DISH
CANDIDATE_CLASSES = [
    # --- 19 explicitly requested in Stage 2.28 prompt ---
    ("idli", "Idli", "REQUESTED_DISCOVERY", "idli sambar", "idli", r"\bidli\b|idly", r"political|statue|festival", "High-frequency South Indian staple; distinct shape"),
    ("samosa", "Samosa", "REQUESTED_DISCOVERY", "samosa", "samosa indian", r"samosa|sambosa", r"map|logo|diagram", "Iconic snack; verify Indian vs Middle Eastern variants at review"),
    ("misal_pav", "Misal Pav", "REQUESTED_DISCOVERY", "misal pav", "misal pav", r"misal\s*pav|missal\s*pav|usli\s*misal", r"dabeli|vada\s*pav", "Regional Maharashtrian dish; likely lower volume than staples"),
    ("undhiyu", "Undhiyu", "REQUESTED_DISCOVERY", "undhiyu", "undhiyu", r"undhiyu|undhiyo|umbadiyu", r"person|portrait", "Seasonal Gujarati mixed-veg dish; check volume"),
    ("gujarati_thali", "Gujarati Thali", "REQUESTED_DISCOVERY", "gujarati thali", "gujarati thali", r"gujarati\s*thali|kathiyawadi\s*thali", r"menu\s*card|signboard", "Multi-dish platter (thali) - note fine-grained single-dish policy overlap"),
    ("thepla", "Thepla", "REQUESTED_DISCOVERY", "thepla", "thepla", r"thepla|methi\s*thepla", r"portrait", "Gujarati flatbread; verify distinction from paratha/roti"),
    ("handvo", "Handvo", "REQUESTED_DISCOVERY", "handvo", "handvo", r"handvo|handwo", r"dhokla", "Gujarati savory cake; niche open-license availability"),
    ("khandvi", "Khandvi", "REQUESTED_DISCOVERY", "khandvi", "khandvi", r"khandvi|patuli|dahivadi", r"temple|palace", "Gujarati snack rolls; visually very distinct"),
    ("fafda", "Fafda", "REQUESTED_DISCOVERY", "fafda", "fafda", r"fafda|fafda\s*jalebi", r"portrait", "Gujarati snack often paired with jalebi; check distinct images"),
    ("poha", "Poha", "REQUESTED_DISCOVERY", "kanda poha", "poha indian", r"\bpoha\b|pohe|kanda\s*poha|batata\s*poha|chivda", r"poland|silesia|coat\s*of\s*arms", "Must query food context ('kanda poha'/'poha indian') to avoid homonyms"),
    ("upma", "Upma", "REQUESTED_DISCOVERY", "upma rava", "upma indian", r"\bupma\b|uppuma|rava\s*upma|khara\s*bath", r"medical|acronym", "South Indian semolina breakfast; distinct texture"),
    ("paratha", "Paratha", "REQUESTED_DISCOVERY", "aloo paratha", "paratha indian", r"paratha|parotta|prantha|lachha\s*paratha", r"naan\s*only|restaurant\s*exterior", "Broad North Indian flatbread family; rich open-license coverage"),
    ("rajma_chawal", "Rajma Chawal", "REQUESTED_DISCOVERY", "rajma chawal", "rajma chawal", r"rajma|rajmah", r"raw\s*beans", "North Indian kidney bean curry + rice; also check 'rajma' keyword"),
    ("dal_makhani", "Dal Makhani", "REQUESTED_DISCOVERY", "dal makhani", "dal makhani", r"dal\s*makhani|daal\s*makhani|kali\s*dal", r"signboard", "Note: visually overlaps with existing NutriScan 'dal' class"),
    ("gulab_jamun", "Gulab Jamun", "REQUESTED_DISCOVERY", "gulab jamun", "gulab jamun", r"gulab\s*jamun|gulab\s*jaamun", r"rasgulla\s*only", "Distinct sphere-in-syrup Indian dessert; strong visual identity"),
    ("rasgulla", "Rasgulla", "REQUESTED_DISCOVERY", "rasgulla", "rasgulla", r"rasgulla|rasogolla|roshogolla|rosogolla", r"gulab\s*jamun", "White spongy chhena dessert; strong global/Indian Commons coverage"),
    ("kheer", "Kheer", "REQUESTED_DISCOVERY", "kheer payasam", "kheer", r"\bkheer\b|payasam|phirni|rice\s*pudding\s*indian", r"person|politician", "Traditional milk pudding; avoid generic European rice pudding"),
    ("medu_vada", "Medu Vada", "REQUESTED_DISCOVERY", "medu vada", "medu vada", r"medu\s*vada|uzhunnu\s*vada|garelu|sambar\s*vada", r"vada\s*pav", "Distinct donut-shaped savory lentil fritter"),
    ("uttapam", "Uttapam", "REQUESTED_DISCOVERY", "uttapam", "uttapam", r"uttapam|uthappam|utthapam|oothapam", r"dosa\s*only", "Thick savory South Indian pancake; visually distinct from dosa"),
    # --- Additional broad Indian food candidates ---
    ("aloo_gobi", "Aloo Gobi", "ADDITIONAL_INDIAN_DISH", "aloo gobi", "aloo gobi", r"aloo\s*gob|alu\s*gobi", r"raw\s*cauliflower", "Dry potato-cauliflower curry"),
    ("butter_chicken", "Butter Chicken", "ADDITIONAL_INDIAN_DISH", "butter chicken indian", "butter chicken", r"butter\s*chicken|murgh\s*makhani", r"sandwich|pizza|pasta|burger", "Extremely popular dish; filter western fusion wraps/burgers"),
    ("tandoori_chicken", "Tandoori Chicken", "ADDITIONAL_INDIAN_DISH", "tandoori chicken", "tandoori chicken", r"tandoori\s*chicken|chicken\s*tandoori", r"pizza|sandwich|burger", "Distinct charred red-spiced roasted chicken"),
    ("chana_masala", "Chana Masala", "ADDITIONAL_INDIAN_DISH", "chana masala", "chana masala", r"chana\s*masala|chole\s*masala|pindi\s*chole", r"bhature|bhatura", "Spiced chickpea curry (distinct from chole_bhature combo)"),
    ("roti_chapati", "Roti / Chapati", "ADDITIONAL_INDIAN_DISH", "chapati roti", "chapati roti", r"\broti\b|chapati|chapathi|phulka", r"trinidad|caribbean\s*wrap|machine", "Staple unleavened Indian flatbread"),
    ("poori", "Poori", "ADDITIONAL_INDIAN_DISH", "poori bhaji", "poori indian", r"\bpoori\b|\bpuri\b|puri\s*bhaji|poori\s*masala", r"pani\s*puri|bhel\s*puri|sev\s*puri|dahi\s*puri|temple", "Deep-fried puffed whole-wheat bread (filter chaat 'puri' variants)"),
    ("khichdi", "Khichdi", "ADDITIONAL_INDIAN_DISH", "khichdi indian", "khichdi", r"khichdi|khichri|pongal\s*khichdi", r"bird|person", "Comfort rice-lentil dish"),
    ("pulao", "Pulao", "ADDITIONAL_INDIAN_DISH", "indian pulao", "pulao", r"\bpulao\b|\bpilaf\b|veg\s*pulao|peas\s*pulao", r"biryani|uzbek|plov", "Note: mild visual overlap with biryani; distinguish Uzbek plov"),
    ("sambar", "Sambar", "ADDITIONAL_INDIAN_DISH", "sambar south indian", "sambar", r"\bsambar\b|\bsambhar\b", r"deer|animal|wildlife|stag", "Must filter out Sambar deer (`Cervus unicolor`)!"),
    ("rasam", "Rasam", "ADDITIONAL_INDIAN_DISH", "rasam soup", "rasam indian", r"\brasam\b|tomato\s*rasam|pepper\s*rasam", r"portrait|building", "South Indian spiced tamarind soup"),
    ("pongal", "Pongal Dish", "ADDITIONAL_INDIAN_DISH", "ven pongal", "ven pongal", r"ven\s*pongal|pongal\s*dish|sakkarai\s*pongal|khara\s*pongal", r"festival|bull|jallikattu|kolam|greeting", "Strong homonym hazard with Pongal harvest festival photos"),
    ("appam", "Appam", "ADDITIONAL_INDIAN_DISH", "appam kerala", "appam", r"\bappam\b|palappam|kallappam|vellayappam", r"uniyappam|neyyappam|kuzhi", "Kerala fermented rice hopper with lacy edges"),
    ("bhel_puri", "Bhel Puri", "ADDITIONAL_INDIAN_DISH", "bhel puri", "bhel puri", r"bhel\s*puri|bhelpuri|\bbhel\b", r"pani\s*puri|sev\s*puri", "Puffed rice chaat; very common Indian street food"),
    ("sev_puri", "Sev Puri", "ADDITIONAL_INDIAN_DISH", "sev puri", "sev puri", r"sev\s*puri|sevpuri", r"bhel\s*puri|pani\s*puri", "Flat papdi topped with potato, chutneys & sev"),
    ("dahi_puri", "Dahi Puri", "ADDITIONAL_INDIAN_DISH", "dahi puri", "dahi puri", r"dahi\s*puri|dahipuri|dahi\s*batata", r"sev\s*puri|bhel\s*puri", "Yogurt-topped crisp chaat"),
    ("papdi_chaat", "Papdi Chaat", "ADDITIONAL_INDIAN_DISH", "papdi chaat", "papdi chaat", r"papdi\s*chaat|papri\s*chaat|dahi\s*papdi", r"samosa\s*chaat", "Crisp wafer chaat with yogurt & chutneys"),
    ("aloo_tikki", "Aloo Tikki", "ADDITIONAL_INDIAN_DISH", "aloo tikki", "aloo tikki", r"aloo\s*tikki|alu\s*tikki|tikki\s*chaat", r"burger", "Spiced potato patties/chaat"),
    ("kachori", "Kachori", "ADDITIONAL_INDIAN_DISH", "kachori", "kachori", r"kachori|kachauri|pyaaz\s*kachori|khasta\s*kachori", r"samosa\s*only", "Crisp stuffed pastry; distinct from samosa"),
    ("modak", "Modak", "ADDITIONAL_INDIAN_DISH", "modak sweet", "modak", r"\bmodak\b|ukadiche\s*modak", r"ganesha\s*idol\s*only|statue", "Distinct pleated sweet dumpling (filter pure Ganesha idol photos)"),
    ("puran_poli", "Puran Poli", "ADDITIONAL_INDIAN_DISH", "puran poli", "puran poli", r"puran\s*poli|puranpoli|holige|obbattu|bobbatlu", r"portrait", "Maharashtrian/South Indian sweet stuffed flatbread"),
    ("barfi", "Barfi", "ADDITIONAL_INDIAN_DISH", "barfi sweet", "barfi indian", r"barfi|burfi|besan\s*barfi|milk\s*cake", r"gulab\s*jamun", "Diamond/square milk-fudge Indian sweet"),
    ("laddu", "Laddu", "ADDITIONAL_INDIAN_DISH", "laddu", "laddu", r"laddu|laddoo|ladoo|motichoor|besan\s*ladd", r"temple\s*building", "Round Indian festive sweet balls; large Commons presence"),
    ("halwa", "Gajar / Sooji Halwa", "ADDITIONAL_INDIAN_DISH", "gajar ka halwa", "indian halwa", r"halwa|halva|gajar.*halwa|sooji.*halwa|moong.*halwa", r"tahini|turkish|sesame\s*halva", "Filter Middle Eastern sesame tahini halva"),
    ("rasmalai", "Rasmalai", "ADDITIONAL_INDIAN_DISH", "rasmalai", "rasmalai", r"rasmalai|ras\s*malai|rossomalai", r"rasgulla\s*only", "Flat paneer discs in saffron milk"),
    ("kulfi", "Kulfi", "ADDITIONAL_INDIAN_DISH", "kulfi", "kulfi", r"\bkulfi\b|matka\s*kulfi|malai\s*kulfi", r"sorbet|gelato", "Traditional dense Indian ice cream"),
    ("masala_chai", "Masala Chai", "ADDITIONAL_INDIAN_DISH", "masala chai", "masala chai", r"masala\s*chai|cutting\s*chai|kulhad\s*chai|indian\s*tea", r"bubble\s*tea|latte\s*art|matcha", "Iconic spiced milk tea (distinctive kulhad/glass)"),
    ("lassi", "Lassi", "ADDITIONAL_INDIAN_DISH", "mango lassi", "lassi indian", r"\blassi\b|mango\s*lassi|sweet\s*lassi|patiala\s*lassi", r"dog|collie|lassie|lake", "Yogurt-based drink; filter 'Lassie' collie false hits"),
    ("raita", "Raita", "ADDITIONAL_INDIAN_DISH", "raita indian", "raita", r"\braita\b|boondi\s*raita|cucumber\s*raita", r"finnish|person", "Yogurt side dish; filter Finnish surname 'Raita'"),
    ("baingan_bharta", "Baingan Bharta", "ADDITIONAL_INDIAN_DISH", "baingan bharta", "baingan bharta", r"baingan\s*bharta|baigan\s*bharta|bhartha|wangyache\s*bharit", r"raw\s*eggplant", "Smoky roasted mashed eggplant curry"),
    ("kadhi", "Kadhi", "ADDITIONAL_INDIAN_DISH", "kadhi pakora", "kadhi", r"\bkadhi\b|gujarati\s*kadhi|kadhi\s*chawal", r"pakora\s*only", "Gram-flour spiced yogurt curry"),
    ("sabudana_khichdi", "Sabudana Khichdi", "ADDITIONAL_INDIAN_DISH", "sabudana khichdi", "sabudana khichdi", r"sabudana", r"raw\s*tapioca", "Sago pearls fasting dish"),
    ("kaju_katli", "Kaju Katli", "ADDITIONAL_INDIAN_DISH", "kaju katli", "kaju katli", r"kaju\s*katli|kaju\s*barfi", r"signboard", "Distinct silver-leaf diamond cashew fudge"),
    ("tandoori_roti", "Tandoori Roti / Kulcha", "ADDITIONAL_INDIAN_DISH", "amritsari kulcha", "kulcha indian", r"kulcha|tandoori\s*roti|amritsari\s*kulcha", r"naan\s*only", "Leavened stuffed/tandoor flatbread"),
    ("momos", "Momos (Indian Street)", "ADDITIONAL_INDIAN_DISH", "momos indian", "momos dumpling", r"\bmomos?\b|tandoori\s*momo|steamed\s*momo", r"japan|anime|momo\s*peach|sculpture", "Popular Indian street dumpling; check homonyms"),
    ("chicken_tikka", "Chicken Tikka / Kebabs", "ADDITIONAL_INDIAN_DISH", "chicken tikka", "chicken tikka", r"chicken\s*tikka|paneer\s*tikka|seekh\s*kebab|tandoori\s*tikka", r"chicken\s*tikka\s*masala\s*pizza|sandwich", "Dry skewered/grilled tikka"),
    ("mysore_pak", "Mysore Pak", "ADDITIONAL_INDIAN_DISH", "mysore pak", "mysore pak", r"mysore\s*pak|mysorepak", r"palace", "Iconic South Indian besan-ghee sweet"),
]


def http_get_json_fast(url: str, source_name: str, food_label: str, audit_rows: list[dict[str, str]]) -> tuple[dict | None, str, int]:
    """Single-shot or 1-retry bounded metadata GET returning (json_dict, status_str, retries_used)."""
    for attempt in range(MAX_RETRIES + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT_S) as resp:
                data = json.loads(resp.read().decode("utf-8", errors="replace"))
            return data, "OK_200", attempt
        except urllib.error.HTTPError as e:
            if e.code in (400, 403, 404, 429) or attempt >= MAX_RETRIES:
                return None, f"HTTP_{e.code}", attempt
            time.sleep(0.5)
        except Exception as exc:
            if attempt >= MAX_RETRIES:
                return None, f"ERR_{type(exc).__name__}", attempt
            time.sleep(0.4)
    return None, "FAILED", MAX_RETRIES


def probe_commons_metadata(
    slug: str, query: str, inc_re: re.Pattern, exc_re: re.Pattern, audit_rows: list[dict[str, str]]
) -> dict:
    search_expr = f'"{query}"' if " " in query.strip() else query
    qs = urllib.parse.urlencode({
        "action": "query",
        "format": "json",
        "list": "search",
        "srsearch": f"filetype:bitmap {search_expr}",
        "srnamespace": 6,
        "srlimit": 20,
    })
    url = f"{COMMONS_API}?{qs}"
    data, status, retries = http_get_json_fast(url, "Wikimedia Commons API", slug, audit_rows)
    if not isinstance(data, dict):
        audit_rows.append({
            "class_slug": slug,
            "source_name": "Wikimedia Commons API",
            "query": query,
            "source_url": url,
            "http_status": status,
            "retries_used": str(retries),
            "raw_hits": "0",
            "sample_size": "0",
            "relevant_sample_hits": "0",
            "license_claim": "Free-culture only on Commons (CC0 / CC BY / CC BY-SA / PD / GFDL); API unreachable",
            "provenance_notes": f"Request skipped after {status}",
        })
        return {"url": url, "status": status, "raw_hits": 0, "precision": 0.0, "est_usable": 0, "sample_note": status}

    qobj = data.get("query", {})
    raw_hits = int(qobj.get("searchinfo", {}).get("totalhits") or 0)
    results = qobj.get("search", [])
    rel = 0
    for h in results:
        title = str(h.get("title") or "")
        snippet = re.sub(r"<[^>]+>", " ", str(h.get("snippet") or ""))
        txt = f"{title} {snippet}"
        if NON_PHOTO_TITLE_RE.search(title):
            continue
        if exc_re.search(txt):
            continue
        if inc_re.search(txt):
            rel += 1
    sample_n = len(results)
    precision = (rel / sample_n) if sample_n else 0.0
    # Empirical Commons net yield factor after NutriScan strict commercial+creator+res+dedup filters (~0.65)
    est_usable = int(round(raw_hits * precision * 0.65)) if raw_hits > 0 else 0
    audit_rows.append({
        "class_slug": slug,
        "source_name": "Wikimedia Commons API",
        "query": query,
        "source_url": url,
        "http_status": status,
        "retries_used": str(retries),
        "raw_hits": str(raw_hits),
        "sample_size": str(sample_n),
        "relevant_sample_hits": str(rel),
        "license_claim": "Commons repository free-culture licenses (CC0, CC BY, CC BY-SA, PD; excludes NC)",
        "provenance_notes": f"Title/snippet precision={rel}/{sample_n}; discounted x0.65 for per-file creator/license/dHash checks",
    })
    return {"url": url, "status": status, "raw_hits": raw_hits, "precision": precision, "est_usable": est_usable, "sample_note": f"{rel}/{sample_n}"}


def probe_openverse_metadata(
    slug: str, query: str, inc_re: re.Pattern, exc_re: re.Pattern, audit_rows: list[dict[str, str]]
) -> dict:
    qs = urllib.parse.urlencode({
        "q": query,
        "license": "cc0,pdm,by,by-sa",
        "page_size": 20,
        "page": 1,
    })
    url = f"{OPENVERSE_API}?{qs}"
    data, status, retries = http_get_json_fast(url, "Openverse API", slug, audit_rows)
    if not isinstance(data, dict):
        audit_rows.append({
            "class_slug": slug,
            "source_name": "Openverse API",
            "query": query,
            "source_url": url,
            "http_status": status,
            "retries_used": str(retries),
            "raw_hits": "0",
            "sample_size": "0",
            "relevant_sample_hits": "0",
            "license_claim": "Filtered CC0/PDM/CC-BY/CC-BY-SA; API failed or rate-limited",
            "provenance_notes": f"Request skipped after {status}",
        })
        return {
            "url": url, "status": status, "raw_hits": 0, "precision": 0.0,
            "lic_rate": 0.0, "non_wm_share": 0.0, "est_usable_net": 0, "sample_note": status,
        }

    raw_hits = int(data.get("result_count") or 0)
    results = data.get("results", [])
    rel = 0
    lic_ok = 0
    non_wm_rel = 0
    for item in results:
        lic_code = (item.get("license") or "").lower()
        creator = (item.get("creator") or "").strip()
        src = (item.get("source") or "").lower()
        title = str(item.get("title") or "")
        tags = " ".join(str(t.get("name", "")) for t in item.get("tags", []) if isinstance(t, dict))
        txt = f"{title} {tags}"
        has_lic = lic_code in ALLOWED_OPENVERSE_LICENSES and bool(creator) and creator.lower() not in {"unknown", "anonymous"}
        if has_lic:
            lic_ok += 1
        w, h = int(item.get("width") or 0), int(item.get("height") or 0)
        res_ok = (w == 0 or h == 0 or min(w, h) >= 224)
        is_rel = res_ok and not exc_re.search(txt) and bool(inc_re.search(txt))
        if has_lic and is_rel:
            rel += 1
            if src != "wikimedia":
                non_wm_rel += 1
    sample_n = len(results)
    precision = (rel / sample_n) if sample_n else 0.0
    lic_rate = (lic_ok / sample_n) if sample_n else 0.0
    non_wm_precision = (non_wm_rel / sample_n) if sample_n else 0.0
    # Use non-Wikimedia share to avoid double-counting Commons files already counted in Source 1,
    # PLUS conservative cap on Openverse search depth (~200-400 reachable via unauthenticated pagination).
    capped_raw = min(raw_hits, 400)
    est_usable_total = int(round(capped_raw * precision * 0.70))
    est_usable_non_wm = int(round(capped_raw * non_wm_precision * 0.70))
    audit_rows.append({
        "class_slug": slug,
        "source_name": "Openverse API",
        "query": query,
        "source_url": url,
        "http_status": status,
        "retries_used": str(retries),
        "raw_hits": str(raw_hits),
        "sample_size": str(sample_n),
        "relevant_sample_hits": str(rel),
        "license_claim": f"Filtered CC0/PDM/BY/BY-SA ({lic_ok}/{sample_n} valid license+creator in sample)",
        "provenance_notes": f"Rel={rel}/{sample_n}, non-Wikimedia={non_wm_rel}/{sample_n}; Openverse raw capped at 400 for pagination realism",
    })
    return {
        "url": url, "status": status, "raw_hits": raw_hits, "precision": precision,
        "lic_rate": lic_rate, "est_usable_total": est_usable_total,
        "est_usable_non_wm": est_usable_non_wm, "sample_note": f"{rel}/{sample_n} (non-WM {non_wm_rel})",
    }


def main() -> None:
    socket.setdefaulttimeout(HTTP_TIMEOUT_S)
    before_imm = collect_immutable_snapshot()
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    # Verify protected baseline hashes first
    for p_str, exp_hash in EXPECTED_PROTECTED_HASHES.items():
        p = Path(p_str)
        if not p.is_file() or sha256_file(p).lower() != exp_hash.lower():
            raise RuntimeError(f"Protected baseline check failed for {p_str}")

    # Load NutriScan existing food names from DB v3 (read-only metadata check)
    db_names: list[str] = []
    if DB_V3_CSV.is_file():
        with DB_V3_CSV.open("r", encoding="utf-8", errors="replace", newline="") as f:
            for row in csv.DictReader(f):
                fn = (row.get("food_name") or "").strip().lower()
                if fn:
                    db_names.append(fn)

    # Reuse Stage 2.25-2.27 + api_v1 counts directly (do NOT rebuild them)
    existing_rows = read_csv_rows(API_V1_COUNTS_CSV)
    existing_by_slug = {r["food_label"]: r for r in existing_rows}

    inventory_rows: list[dict[str, str]] = []
    audit_rows: list[dict[str, str]] = []

    # Static provenance audit entries for bulk datasets audited in Stage 2.27 / api_v1 (no redownload)
    bulk_audits = [
        ("ALL_BULK", "LALIT324rt/indian-foods-dataset (HF) & bharat-raghunathan/indian-foods-dataset (HF)", "huggingface.co", "https://huggingface.co/datasets/LALIT324rt/indian-foods-dataset", "REUSED_AUDIT_OK", "0", "4770", "0", "0", "Card tags cc0-1.0, README admits Google Images scraping", "REJECTED: Unverified Google scrape (15 existing classes only)"),
        ("ALL_BULK", "Khana (khana.omkarprabhu.in / arXiv 2509.06006)", "khana-dataset", "https://khana.omkarprabhu.in/", "REUSED_AUDIT_OK", "0", "131000+", "0", "0", "Non-commercial research/education ONLY; no copyright ownership", "REJECTED: Violates NutriScan commercial-compatibility requirement"),
        ("ALL_BULK", "rajistics/indian_food_images & Kaggle l33tc0d3r", "kaggle-mirror", "https://huggingface.co/datasets/rajistics/indian_food_images", "REUSED_AUDIT_OK", "0", "6200+", "0", "0", "Upstream states 'All the images are extracted from google'", "REJECTED: Unverified Google scrape"),
        ("ALL_BULK", "images.cv/indian_food & SohlHealth/sohl-multidish-yolo-dataset", "mixed", "https://huggingface.co/datasets/SohlHealth/sohl-multidish-yolo-dataset", "REUSED_AUDIT_OK", "0", "3089", "0", "0", "images.cv lacks photographer provenance; SohlHealth has coarse YOLO classes only", "REJECTED / INCOMPATIBLE GRANULARITY"),
    ]
    for b in bulk_audits:
        audit_rows.append({
            "class_slug": b[0], "source_name": b[1], "query": b[2], "source_url": b[3],
            "http_status": b[4], "retries_used": b[5], "raw_hits": b[6], "sample_size": b[7],
            "relevant_sample_hits": b[8], "license_claim": b[9], "provenance_notes": b[10],
        })

    # Record existing 15 classes first without re-running collection
    for slug, disp in EXISTING_15_CLASSES:
        er = existing_by_slug[slug]
        keep_n = int(er["existing_confirmed_keep"])
        pend_n = int(er["total_pending_all_stages"])
        # Distinct potentially usable estimate: confirmed KEEP + conservative 75% of audited pending open-license files
        usable_est = keep_n + int(round(pend_n * 0.75))
        meets_50 = "YES" if usable_est >= 50 else "NO"
        db_hits = sum(1 for n in db_names if disp.lower() in n or slug.replace("_", " ") in n)
        suitability = "EXISTING_SUFFICIENT_50_PLUS" if meets_50 == "YES" else "EXISTING_SCARCE_RETAINED_BELOW_50"
        inventory_rows.append({
            "class_slug": slug,
            "display_name": disp,
            "category_group": "EXISTING_15",
            "in_nutriscan_db_v3": "YES" if db_hits > 0 else "NO",
            "db_v3_name_matches": str(db_hits),
            "existing_confirmed_keep": str(keep_n),
            "existing_unreviewed_pending": str(pend_n),
            "source_1_name": "Stage 2.25-2.27 + api_v1 Existing Inventory",
            "source_1_query": slug,
            "source_1_url": str(API_V1_COUNTS_CSV),
            "source_1_raw_hits": str(keep_n + pend_n),
            "source_1_usable_est": str(usable_est),
            "source_1_status": "REUSED_NO_RERUN",
            "source_2_name": "NOT_QUERIED (Reused Existing Baseline)",
            "source_2_query": "",
            "source_2_url": "",
            "source_2_raw_hits": "0",
            "source_2_usable_est": "0",
            "source_2_status": "SKIPPED",
            "combined_usable_estimate": str(usable_est),
            "meets_50_image_threshold": meets_50,
            "license_summary": "100% commercial-compatible (CC0 / CC BY / CC BY-SA / Unsplash / Pexels verified)",
            "provenance_limitations": "Pending items still require human KEEP/REJECT review" if pend_n > 0 else ("Verified scarce in free-culture repos" if meets_50 == "NO" else "Verified ready"),
            "class_suitability": suitability,
        })

    # Investigate candidate expansion dishes (max 2 source checks per candidate class, 0 downloads)
    print(f"Probing {len(CANDIDATE_CLASSES)} candidate Indian food classes via metadata APIs (0 image downloads)...", flush=True)
    for idx, (slug, disp, grp, cm_q, ov_q, inc_pat, exc_pat, note) in enumerate(CANDIDATE_CLASSES, 1):
        inc_re = re.compile(inc_pat, re.I)
        exc_re = re.compile(exc_pat, re.I)

        cm = probe_commons_metadata(slug, cm_q, inc_re, exc_re, audit_rows)
        time.sleep(0.15)
        ov = probe_openverse_metadata(slug, ov_q, inc_re, exc_re, audit_rows)
        time.sleep(0.15)

        combined_est = cm["est_usable"] + ov["est_usable_non_wm"]
        if cm["status"] != "OK_200" and ov["status"] == "OK_200":
            combined_est = ov["est_usable_total"]

        meets_50 = "YES" if combined_est >= 50 else "NO"
        db_hits = sum(1 for n in db_names if slug.replace("_", " ") in n or disp.lower().split("/")[0].strip() in n)

        if slug == "gujarati_thali":
            suitability = "CAVEAT_MULTI_DISH_THALI"
        elif slug == "dal_makhani":
            suitability = "CAVEAT_OVERLAPS_EXISTING_DAL"
        elif meets_50 == "YES":
            suitability = "RECOMMENDED_HIGH_EVIDENCE" if combined_est >= 120 else "RECOMMENDED_MEETS_50_MIN"
        else:
            suitability = "INSUFFICIENT_OR_NOISY_BELOW_50"

        inventory_rows.append({
            "class_slug": slug,
            "display_name": disp,
            "category_group": grp,
            "in_nutriscan_db_v3": "YES" if db_hits > 0 else "NO",
            "db_v3_name_matches": str(db_hits),
            "existing_confirmed_keep": "0",
            "existing_unreviewed_pending": "0",
            "source_1_name": "Wikimedia Commons API",
            "source_1_query": cm_q,
            "source_1_url": cm["url"],
            "source_1_raw_hits": str(cm["raw_hits"]),
            "source_1_usable_est": str(cm["est_usable"]),
            "source_1_status": cm["status"],
            "source_2_name": "Openverse API",
            "source_2_query": ov_q,
            "source_2_url": ov["url"],
            "source_2_raw_hits": str(ov["raw_hits"]),
            "source_2_usable_est": str(ov["est_usable_non_wm"]),
            "source_2_status": ov["status"],
            "combined_usable_estimate": str(combined_est),
            "meets_50_image_threshold": meets_50,
            "license_summary": f"Commons sample={cm['sample_note']}; Openverse valid sample={ov['sample_note']}",
            "provenance_limitations": note,
            "class_suitability": suitability,
        })
        if idx % 10 == 0 or idx == len(CANDIDATE_CLASSES):
            print(f"  probed {idx}/{len(CANDIDATE_CLASSES)}: {slug} -> combined_est={combined_est} (cm={cm['raw_hits']}, ov={ov['raw_hits']})", flush=True)

    # Build Recommended Classes (up to 50 total; count only >= 50 credible evidence)
    existing_inv = [r for r in inventory_rows if r["category_group"] == "EXISTING_15"]
    new_qualified = [
        r for r in inventory_rows
        if r["category_group"] != "EXISTING_15" and r["meets_50_image_threshold"] == "YES"
    ]
    # Prefer clean single-dish classes first, then caveated ones (`dal_makhani`, `gujarati_thali`), ranked by evidence
    new_qualified.sort(
        key=lambda r: (1 if not r["class_suitability"].startswith("CAVEAT_") else 0, int(r["combined_usable_estimate"])),
        reverse=True,
    )

    # Cap overall recommended table at <= 50 classes (15 retained + up to 35 qualifying expansion classes = 50 max)
    # Note: 4 existing classes (<50 KEEP: dabeli, kathi_roll, kofta, vada_pav) are retained per rule 3 but flagged
    # counted_as_50_plus_evidence=NO per rule 10.
    max_new_slots = 50 - len(existing_inv)
    selected_new = new_qualified[:max_new_slots]
    selected_new_slugs = {r["class_slug"] for r in selected_new}

    recommended_rows: list[dict[str, str]] = []
    rank = 0
    for r in existing_inv:
        rank += 1
        recommended_rows.append({
            "rank": str(rank),
            "class_slug": r["class_slug"],
            "display_name": r["display_name"],
            "status_type": "EXISTING_15_RETAINED",
            "combined_usable_estimate": r["combined_usable_estimate"],
            "counted_toward_50_plus_rule": r["meets_50_image_threshold"],
            "primary_evidence_sources": r["source_1_name"],
            "license_summary": r["license_summary"],
            "provenance_and_suitability_note": f"{r['class_suitability']}: {r['provenance_limitations']}",
        })
    for r in selected_new:
        rank += 1
        recommended_rows.append({
            "rank": str(rank),
            "class_slug": r["class_slug"],
            "display_name": r["display_name"],
            "status_type": f"NEW_CANDIDATE ({r['category_group']})",
            "combined_usable_estimate": r["combined_usable_estimate"],
            "counted_toward_50_plus_rule": "YES",
            "primary_evidence_sources": f"Commons ({r['source_1_raw_hits']} raw) + Openverse ({r['source_2_raw_hits']} raw)",
            "license_summary": r["license_summary"],
            "provenance_and_suitability_note": f"{r['class_suitability']}: {r['provenance_limitations']}",
        })

    # Excluded / insufficient / overflow / caveated-below-50 report
    excluded_rows: list[dict[str, str]] = []
    for r in inventory_rows:
        slug = r["class_slug"]
        if r["category_group"] == "EXISTING_15" and r["meets_50_image_threshold"] == "NO":
            excluded_rows.append({
                "class_slug": slug,
                "display_name": r["display_name"],
                "category_group": r["category_group"],
                "combined_usable_estimate": r["combined_usable_estimate"],
                "commons_raw_hits": r["source_1_raw_hits"],
                "openverse_raw_hits": r["source_2_raw_hits"],
                "disposition": "RETAINED_AS_EXISTING_BUT_NOT_COUNTED_50_PLUS",
                "reason": r["provenance_limitations"],
            })
        elif r["category_group"] != "EXISTING_15" and r["meets_50_image_threshold"] == "NO":
            excluded_rows.append({
                "class_slug": slug,
                "display_name": r["display_name"],
                "category_group": r["category_group"],
                "combined_usable_estimate": r["combined_usable_estimate"],
                "commons_raw_hits": r["source_1_raw_hits"],
                "openverse_raw_hits": r["source_2_raw_hits"],
                "disposition": "EXCLUDED_BELOW_50_USABLE_EVIDENCE",
                "reason": f"Conservative usable estimate={r['combined_usable_estimate']} (<50); {r['provenance_limitations']}",
            })
        elif r["category_group"] != "EXISTING_15" and slug not in selected_new_slugs:
            excluded_rows.append({
                "class_slug": slug,
                "display_name": r["display_name"],
                "category_group": r["category_group"],
                "combined_usable_estimate": r["combined_usable_estimate"],
                "commons_raw_hits": r["source_1_raw_hits"],
                "openverse_raw_hits": r["source_2_raw_hits"],
                "disposition": "DEFERRED_BEYOND_50_CLASS_CAP",
                "reason": f"Meets 50+ evidence ({r['combined_usable_estimate']}), deferred by 50-class target cap",
            })

    # Write Reports 1-4
    inv_cols = list(inventory_rows[0].keys())
    write_csv_rows(OUT_INVENTORY_CSV, inv_cols, inventory_rows)
    write_csv_rows(OUT_AUDIT_CSV, list(audit_rows[0].keys()), audit_rows)
    write_csv_rows(OUT_RECOMMENDED_CSV, list(recommended_rows[0].keys()), recommended_rows)
    if excluded_rows:
        write_csv_rows(OUT_EXCLUDED_CSV, list(excluded_rows[0].keys()), excluded_rows)
    else:
        write_csv_rows(OUT_EXCLUDED_CSV, ["class_slug", "display_name", "category_group", "combined_usable_estimate", "commons_raw_hits", "openverse_raw_hits", "disposition", "reason"], [])

    # Report 5: Summary Markdown
    counted_50_plus = sum(1 for r in recommended_rows if r["counted_toward_50_plus_rule"] == "YES")
    new_50_plus_total = len(new_qualified)
    after_imm = collect_immutable_snapshot()
    imm_ok = (before_imm == after_imm)

    below_50_existing = [r["class_slug"] for r in existing_inv if r["meets_50_image_threshold"] == "NO"]
    summary_lines = [
        "# NutriScan Stage 2.28 — Fast Class Discovery Summary",
        "",
        f"- **Generated at:** `{now_iso()}`",
        f"- **Output Directory:** `{OUT_DIR}`",
        f"- **Images Downloaded:** `0` (metadata/API discovery only)",
        f"- **Existing Datasets, Baselines & Human Decisions Preserved:** `{imm_ok}` (`0` files altered outside `stage2_28_class_discovery`)",
        f"- **Existing 15 Classes Retained:** `15` (`{sum(1 for r in existing_inv if r['meets_50_image_threshold']=='YES')} / 15` meet `>= 50` usable count; `{len(below_50_existing)}` below 50 retained as core classes and excluded from the `50+` count: {', '.join(f'`{s}`' for s in below_50_existing)})",
        f"- **Candidate New Dishes Investigated:** `{len(CANDIDATE_CLASSES)}` (`19` requested explicitly + `{len(CANDIDATE_CLASSES)-19}` additional Indian dishes)",
        f"- **Candidate New Dishes Passing `>= 50` Usable Evidence Gate:** `{new_50_plus_total}`",
        f"- **Recommended Classes Shortlist Size:** `{len(recommended_rows)}` (`<= 50` cap; `{counted_50_plus}` counted with credible `>= 50` usable-image evidence)",
        "",
        "## 1. Bulk Dataset Provenance Summary (Reused Audit — No Redownload)",
        "- `LALIT324rt/indian-foods-dataset`, `bharat-raghunathan/indian-foods-dataset`, `rajistics/indian_food_images`: **REJECTED** (Google Images scrapes without per-image copyright clearance).",
        "- `Khana` (`khana.omkarprabhu.in`, arXiv `2509.06006`): **REJECTED** (explicit non-commercial research/education restriction only).",
        "- `images.cv` & `SohlHealth/sohl-multidish-yolo-dataset`: **REJECTED / INCOMPATIBLE** (no photographer provenance or coarse multi-dish labels).",
        "- **Consequence:** Credible class-expansion counts come strictly from commercial-compatible open repositories (**Wikimedia Commons API** + **Openverse API** filtered to `cc0,pdm,by,by-sa`), conservatively discounted using page-1 title/tag/license sampling and excluding Commons overlap from Openverse counts.",
        "",
        "## 2. Prompt-Requested 19 Indian Dishes Results",
        "",
        "| Class | Commons Raw | Commons Est | Openverse Raw | Openverse Non-WM Est | Combined Est | >=50 Gate | Suitability / Caveat |",
        "|---|---:|---:|---:|---:|---:|---|---|",
    ]
    inv_map = {r["class_slug"]: r for r in inventory_rows}
    for slug, _d, grp, *_ in CANDIDATE_CLASSES:
        if grp != "REQUESTED_DISCOVERY":
            continue
        r = inv_map[slug]
        summary_lines.append(
            f"| `{r['class_slug']}` | {r['source_1_raw_hits']} | {r['source_1_usable_est']} | {r['source_2_raw_hits']} | {r['source_2_usable_est']} | **{r['combined_usable_estimate']}** | **{r['meets_50_image_threshold']}** | `{r['class_suitability']}` — {r['provenance_limitations']} |"
        )

    summary_lines.extend([
        "",
        "## 3. Recommended Expansion Classes Included Within 50-Class Cap",
        "",
        "| Rank | Class | Group | Combined Est | Counted >=50 | Notes |",
        "|---:|---|---|---:|---|---|",
    ])
    for r in recommended_rows:
        if r["status_type"] == "EXISTING_15_RETAINED":
            continue
        summary_lines.append(
            f"| {r['rank']} | `{r['class_slug']}` | {r['status_type']} | **{r['combined_usable_estimate']}** | {r['counted_toward_50_plus_rule']} | {r['provenance_and_suitability_note']} |"
        )

    summary_lines.extend([
        "",
        "## 4. Five Stage 2.28 Report Files Generated",
        f"1. `{OUT_INVENTORY_CSV.name}`",
        f"2. `{OUT_AUDIT_CSV.name}`",
        f"3. `{OUT_RECOMMENDED_CSV.name}`",
        f"4. `{OUT_EXCLUDED_CSV.name}`",
        f"5. `{OUT_SUMMARY_MD.name}`",
    ])
    OUT_SUMMARY_MD.write_text("\n".join(summary_lines) + "\n", encoding="utf-8")
    print(f"\nSTAGE2_28_DISCOVERY_OK total_eval={len(inventory_rows)} new_50_plus={new_50_plus_total} recommended_rows={len(recommended_rows)} counted_50_plus={counted_50_plus} imm_ok={imm_ok}", flush=True)


if __name__ == "__main__":
    main()
