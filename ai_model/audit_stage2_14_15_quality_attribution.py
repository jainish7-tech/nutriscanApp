from __future__ import annotations

import html
import json
import math
import urllib.parse
import urllib.request
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageOps

from audit_stage2_13_readiness import OUT_COMBINED_MANIFEST, OUT_QUALITY_AUDIT
from collect_indian_food_images_v1 import COMMONS_API, USER_AGENT, strip_html
from prepare_stage2_8b_review_system import BASE_DIR, DATASET_DIR, collect_immutable_snapshot
from sync_stage2_8b_review_progress import now_iso, read_csv_rows, write_csv_rows


UNKNOWN_TARGETS = [
    "biryani_0027.jpg",
    "biryani_0037.jpg",
    "pakora_0037.jpg",
    "dosa_0047.jpg",
    "jalebi_0039.jpg",
]

QUAL_DIR = DATASET_DIR / "quality_attribution_audit_v1"
OUT_UNKNOWN_CSV = QUAL_DIR / "unknown_creator_investigation_v1.csv"
OUT_QUALITY_REVIEW_CSV = QUAL_DIR / "visual_quality_review_list_v1.csv"
OUT_QUALITY_SHEET_JPG = QUAL_DIR / "visual_quality_review_sheet_v1.jpg"
OUT_QUALITY_HTML = QUAL_DIR / "visual_quality_review_v1.html"


def query_commons_creator_details(source_urls: list[str]) -> dict[str, dict[str, str]]:
    titles = []
    url_to_title: dict[str, str] = {}
    for u in source_urls:
        if "File:" in u:
            t = "File:" + urllib.parse.unquote(u.split("File:", 1)[1])
            titles.append(t)
            url_to_title[u] = t
    qs = urllib.parse.urlencode(
        {
            "action": "query",
            "format": "json",
            "titles": "|".join(titles),
            "prop": "imageinfo",
            "iiprop": "user|extmetadata|url",
        }
    )
    req = urllib.request.Request(f"{COMMONS_API}?{qs}", headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = json.loads(resp.read().decode("utf-8"))

    by_title: dict[str, dict[str, str]] = {}
    for page in data.get("query", {}).get("pages", {}).values():
        t = page.get("title", "").replace(" ", "_")
        iis = page.get("imageinfo", [])
        if not iis:
            continue
        ii = iis[0]
        ext = ii.get("extmetadata", {})
        by_title[t] = {
            "commons_uploader_user": str(ii.get("user", "")),
            "ext_artist_raw": strip_html((ext.get("Artist") or {}).get("value", "")),
            "ext_attribution": strip_html((ext.get("Attribution") or {}).get("value", "")),
            "ext_credit": strip_html((ext.get("Credit") or {}).get("value", "")),
            "ext_license": strip_html((ext.get("LicenseShortName") or {}).get("value", "")),
            "ext_license_url": strip_html((ext.get("LicenseUrl") or {}).get("value", "")),
        }

    out: dict[str, dict[str, str]] = {}
    for u, raw_t in url_to_title.items():
        norm_t = raw_t.replace(" ", "_")
        out[u] = by_title.get(norm_t, by_title.get(raw_t, {}))
    return out


def build_quality_sheet(rows: list[dict[str, str]], out_path: Path) -> None:
    cols = 4
    cell_w, cell_h = 440, 390
    pad = 16
    banner_h = 68
    grid_rows = max(1, math.ceil(max(1, len(rows)) / cols))
    canvas = Image.new("RGB", (cols * cell_w + (cols + 1) * pad, banner_h + grid_rows * (cell_h + pad) + pad), (245, 248, 246))
    draw = ImageDraw.Draw(canvas)
    font = ImageFont.load_default()
    draw.rectangle([(0, 0), (canvas.width, banner_h)], fill=(30, 64, 175))
    draw.text((18, 14), f"NutriScan Stage 2.14/2.15 Visual Quality Review ({len(rows)} Soft-Flagged KEEP Images)", fill=(255, 255, 255), font=font)
    draw.text((18, 38), "40 images blur<100 + 2 images min_dim<224px (with 5 unknown creators noted separately). Never auto-rejected.", fill=(219, 234, 254), font=font)

    for idx, r in enumerate(rows):
        gc = idx % cols
        gr = idx // cols
        x0 = pad + gc * (cell_w + pad)
        y0 = banner_h + pad + gr * (cell_h + pad)
        draw.rectangle([(x0, y0), (x0 + cell_w, y0 + cell_h)], fill=(255, 255, 255), outline=(191, 219, 254), width=2)
        with Image.open(Path(r["image_path"])) as im:
            rgb = ImageOps.exif_transpose(im).convert("RGB")
            rgb.thumbnail((cell_w - 16, 270), Image.Resampling.LANCZOS)
            canvas.paste(rgb, (x0 + (cell_w - rgb.width) // 2, y0 + 8 + (270 - rgb.height) // 2))
        ty = y0 + 286
        draw.text((x0 + 10, ty), f"#{idx + 1:02d} [{r['food_label']}] {r['filename']}", fill=(30, 64, 175), font=font)
        draw.text((x0 + 10, ty + 18), f"Pool: {r['source_pool']} | {r['image_width']}x{r['image_height']} | Blur={r['blur_score']}", fill=(55, 65, 81), font=font)
        draw.text((x0 + 10, ty + 36), f"Flags: {r['quality_flags'][:48]}", fill=(180, 83, 9), font=font)
        draw.text((x0 + 10, ty + 54), f"Creator: {r['creator_or_attribution'][:44]}", fill=(55, 65, 81), font=font)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_path, format="JPEG", quality=90)


def main() -> None:
    before_imm = collect_immutable_snapshot()
    combined = read_csv_rows(OUT_COMBINED_MANIFEST)
    by_fn = {r["filename"]: r for r in combined}

    QUAL_DIR.mkdir(parents=True, exist_ok=True)

    # 1. Investigate 5 unknown creators via Wikimedia Commons API
    unk_rows_base = [by_fn[fn] for fn in UNKNOWN_TARGETS]
    api_info = query_commons_creator_details([r["original_source_url"] for r in unk_rows_base])

    unk_out: list[dict[str, str]] = []
    for r in unk_rows_base:
        url = r["original_source_url"]
        info = api_info.get(url, {})
        uploader = info.get("commons_uploader_user", "")
        artist = info.get("ext_artist_raw", "")
        attrib = info.get("ext_attribution", "")
        credit = info.get("ext_credit", "")
        finding = (
            "extmetadata Artist empty on Wikimedia Commons; "
            + (f"uploader account '{uploader}' / credit '{credit}' present." if uploader else "no Artist or uploader returned.")
        )
        unk_out.append(
            {
                "record_id": r["record_id"],
                "food_label": r["food_label"],
                "filename": r["filename"],
                "image_path": r["image_path"],
                "original_source_url": url,
                "recorded_creator": r["creator_or_attribution"],
                "recorded_license": r["license"],
                "commons_uploader_user": uploader,
                "extmetadata_artist": artist,
                "extmetadata_attribution": attrib,
                "extmetadata_credit": credit,
                "extmetadata_license_url": info.get("ext_license_url", ""),
                "investigation_finding": finding,
            }
        )
    write_csv_rows(OUT_UNKNOWN_CSV, list(unk_out[0].keys()), unk_out)

    # 2. Build visual quality review list (all 40 blur<100 + 2 min_dim<224 KEEP images)
    qual_rows_raw = read_csv_rows(OUT_QUALITY_AUDIT)
    qual_list: list[dict[str, str]] = []
    for q in qual_rows_raw:
        flags = q["quality_flags"]
        if "blur_lt_100" not in flags and "min_dim_lt_224" not in flags:
            continue
        full_rec = by_fn[q["filename"]]
        qual_list.append(
            {
                "record_id": q["record_id"],
                "food_label": q["food_label"],
                "filename": q["filename"],
                "source_pool": q["source_pool"],
                "image_path": full_rec["image_path"],
                "image_width": q["image_width"],
                "image_height": q["image_height"],
                "blur_score": q["blur_score"],
                "creator_or_attribution": q["creator_or_attribution"],
                "license": q["license"],
                "original_source_url": full_rec["original_source_url"],
                "quality_flags": flags,
                "quality_review_decision": "pending",
                "quality_review_note": "",
            }
        )
    write_csv_rows(OUT_QUALITY_REVIEW_CSV, list(qual_list[0].keys()), qual_list)
    build_quality_sheet(qual_list, OUT_QUALITY_SHEET_JPG)

    cards_html = "".join(
        f"""<div style="background:#fff;border:1px solid #cbd5e1;border-radius:8px;padding:12px;">
          <div style="height:260px;background:#eef2f7;display:flex;align-items:center;justify-content:center;margin-bottom:8px;">
            <a href="file:///{html.escape(r['image_path'].replace(chr(92), '/'))}" target="_blank">
              <img src="file:///{html.escape(r['image_path'].replace(chr(92), '/'))}" style="max-width:100%;max-height:255px;object-fit:contain;" loading="lazy" />
            </a>
          </div>
          <strong>[{html.escape(r['food_label'])}] {html.escape(r['filename'])}</strong><br/>
          <small>Pool: {html.escape(r['source_pool'])} | {html.escape(r['image_width'])}x{html.escape(r['image_height'])} | Blur={html.escape(r['blur_score'])}</small><br/>
          <small style="color:#b45309;">Flags: {html.escape(r['quality_flags'])}</small>
        </div>"""
        for r in qual_list
    )
    OUT_QUALITY_HTML.write_text(
        f"""<!DOCTYPE html><html><head><meta charset="utf-8" /><title>Stage 2.14/15 Visual Quality Review ({len(qual_list)} KEEP Images)</title>
        <style>body{{font-family:Segoe UI,Arial,sans-serif;margin:20px;background:#f8fafc;}}.grid{{display:grid;grid-template-columns:repeat(auto-fill,minmax(340px,1fr));gap:14px;}}</style>
        </head><body><h1>Stage 2.14/2.15 Quality Review List ({len(qual_list)} Soft-Flagged KEEP Images — Never Auto-Rejected)</h1>
        <p><a href="visual_quality_review_sheet_v1.jpg" target="_blank">High-Res Sheet</a> | <a href="visual_quality_review_list_v1.csv">CSV List</a> | <a href="unknown_creator_investigation_v1.csv">5 Unknown Creators CSV</a></p>
        <div class="grid">{cards_html}</div></body></html>""",
        encoding="utf-8",
    )

    after_imm = collect_immutable_snapshot()
    for p, h_before in before_imm.items():
        if after_imm.get(p) != h_before:
            raise RuntimeError(f"Immutable file modified: {p}")

    print(f"Investigated {len(unk_out)} unknown creators and prepared {len(qual_list)} quality review items.")
    for u in unk_out:
        print(f"  {u['filename']}: uploader={u['commons_uploader_user']!r} artist={u['extmetadata_artist']!r} credit={u['extmetadata_credit']!r}")
    print("STAGE2_14_QUALITY_ATTRIBUTION_OK")


if __name__ == "__main__":
    main()
