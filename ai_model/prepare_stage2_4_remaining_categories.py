from __future__ import annotations

import csv
import hashlib
from collections import Counter, defaultdict
from pathlib import Path
from PIL import Image


BASE_DIR = Path(r"J:\Nutriscan\ai_model")
DATASET_DIR = BASE_DIR / "dataset" / "image_recognition_v1"
REPORTS_DIR = DATASET_DIR / "reports"
SHEETS_DIR = REPORTS_DIR / "contact_sheets_v1"

V1_CSV = REPORTS_DIR / "manual_visual_review_v1.csv"
V2_CSV = REPORTS_DIR / "manual_visual_review_v2.csv"
S23_CSV = REPORTS_DIR / "manual_visual_review_stage2_3_v1.csv"
S23_CHECKLIST_CSV = REPORTS_DIR / "stage2_3_human_confirmation_checklist_v1.csv"
S23_GUIDE_TXT = REPORTS_DIR / "stage2_3_human_review_guide_v1.txt"

OUT_STAGE2_4_CSV = REPORTS_DIR / "stage2_4_remaining_categories_review_v1.csv"
OUT_STAGE2_4_REPORT = REPORTS_DIR / "stage2_4_remaining_categories_report_v1.txt"

PROTECTED_BASELINE_HASHES = {
    BASE_DIR / "models" / "nova_model.joblib": "1cb7611299f08b2cb19dc24353adc8ee23bc0983bb568acc059841a0aefd1f9a",
    BASE_DIR / "dataset" / "nova_training_data.csv": "62e7ef79925c0da932e159e4dd265a78fa3b7fc37e94999d10e330c55d9d8c05",
    BASE_DIR / "dataset" / "processed" / "nutriscan_indian_food_database_v3.csv": "edfbd8cd0c65bf919f5f8483c900ff5ae287f31b3f84e7fda8e4aa85c6966f57",
}

REMAINING_12_CATEGORIES = [
    "chole_bhature",
    "dabeli",
    "dhokla",
    "dosa",
    "jalebi",
    "kathi_roll",
    "kofta",
    "naan",
    "pakora",
    "pani_puri",
    "pav_bhaji",
    "vada_pav",
]

# Full-resolution visual inspection proposals for the 12 pending Dal images
DAL_PENDING_DECISIONS: dict[str, tuple[str, str]] = {
    "dal_0007.jpg": ("FLAG", "Extreme macro close-up of yellow tempered dal with chilies; lacks bowl/dish framing and appears slightly soft."),
    "dal_0016.jpg": ("KEEP", "Clear clay handi of dark cooked dal on yellow-green cloth as primary subject."),
    "dal_0017.jpg": ("KEEP", "Clear close-up bowl of creamy dark Dal Makhani garnished with cream swirl and coriander."),
    "dal_0020.jpg": ("KEEP", "Clear white bowl of yellow tempered dal tadka with red chili, green chili, and curry leaves."),
    "dal_0024.jpg": ("FLAG", "Mixed meal thali dominated by large garlic naan occupying ~65% beside a white dal bowl."),
    "dal_0043.jpg": ("FLAG", "Mixed plate dominated by folded roti/chapati, sabzi, and pickle alongside a dal-and-rice bowl."),
    "dal_0044.jpg": ("FLAG", "Dark noisy metal table thali with large lachha paratha and sabzi beside a steel dal bowl."),
    "dal_0045.jpg": ("FLAG", "Mixed plated meal dominated by stacked flatbreads/parathas in foreground; background bowl does not clearly show dal."),
    "dal_0047.jpg": ("FLAG", "Multi-dish restaurant platter with two parathas, potato sabzi, pickle, two drinks, and dal bowl."),
    "dal_0049.jpg": ("FLAG", "Full steel thali dominated by buttered paratha, curd bowl, and sliced salad alongside black dal makhani."),
    "dal_0052.jpg": ("FLAG", "Mixed thali plate with white rice, fried fish steak, tomato masala, and vegetable sabzi beside yellow dal."),
    "dal_0053.jpg": ("FLAG", "Mixed South Indian lunch plate dominated by white rice, beetroot poriyal, and avial below a yellow dal bowl."),
}

# Category-by-category visual inspection proposals from contact sheets & full-res spot checks.
# Unlisted filenames default explicitly to ('pending', 'Uncertain from contact sheet; requires full-resolution human inspection.').
CATEGORY_RULES: dict[str, dict[str, tuple[str, str]]] = {
    "chole_bhature": {
        **{
            f"chole_bhature_{i:04d}.jpg": ("KEEP", "Clear plate of chole bhature with chickpeas bowl and puffed bhatura as primary subject.")
            for i in (1, 5, 8, 12, 14, 15, 16, 21, 22, 23, 24, 25, 28, 29, 30, 31, 33, 34, 42, 45, 46, 47, 48, 49, 53, 55)
        },
        "chole_bhature_0002.jpg": ("FLAG", "Tall multi-bowl restaurant table spread with additional beverages and side plates."),
        "chole_bhature_0003.jpg": ("FLAG", "Thali tray containing samosas and multiple curry bowls beside flatbread."),
        "chole_bhature_0004.jpg": ("FLAG", "Human hands tearing flatbread over dining table spread."),
        "chole_bhature_0006.jpg": ("FLAG", "Close-up of dark chole gravy bowl without clear full bhatura visible."),
        "chole_bhature_0007.jpg": ("FLAG", "Crowded dining table with multiple plates, glasses, and side bowls."),
        "chole_bhature_0009.png": ("FLAG", "Compartmentalized takeaway tray with salad and flatbread resembling naan/kulcha."),
        "chole_bhature_0010.jpg": ("FLAG", "Dark overhead pot of chole with separate basket of small buns/breads."),
        "chole_bhature_0013.jpg": ("FLAG", "Two diners seated at a restaurant table behind plates."),
        "chole_bhature_0017.jpg": ("FLAG", "Distant overhead dining table spread with extra bowls."),
        "chole_bhature_0019.jpg": ("FLAG", "Outdoor cafe table spread with drinks and multiple side bowls."),
        "chole_bhature_0020.jpg": ("FLAG", "Outdoor cafe table spread with drinks and extra dishes."),
        "chole_bhature_0027.jpg": ("FLAG", "Large multi-item platter featuring sliders/buns and dips rather than chole bhature."),
        "chole_bhature_0032.jpg": ("FLAG", "Compartmentalized steel mess thali with multiple unrelated dishes."),
        "chole_bhature_0036.jpg": ("FLAG", "Multi-dish red dining table showing three dosa plates alongside three chole bhature plates and diners."),
        "chole_bhature_0037.png": ("FLAG", "Pot of chole and green chilies only, without bhature visible."),
        "chole_bhature_0038.jpg": ("FLAG", "Decorated bowl of chole foregrounded with bhature barely visible in top corner."),
        "chole_bhature_0040.jpg": ("FLAG", "Red compartmentalized meal tray with multiple curries, raita, and single bhatura."),
        "chole_bhature_0041.jpg": ("FLAG", "Multi-plate overhead spread with extra curry and salad bowls."),
        "chole_bhature_0043.jpg": ("FLAG", "Extreme close-up of cooked chickpeas only without bhature."),
        "chole_bhature_0044.jpg": ("FLAG", "Close-up of masala chickpeas garnished with chilies/onion with only one bhatura edge behind."),
        "chole_bhature_0051.jpg": ("FLAG", "Meal combo plate featuring tall glass of green beverage alongside chole bhature."),
        "chole_bhature_0052.jpg": ("FLAG", "Distant tray meal with additional bowls and packaging on white table."),
    },
    "dabeli": {
        **{
            f"dabeli_{i:04d}.jpg": ("KEEP", "Clear single-dish dabeli stuffed bun with sev/pomegranate/spices as primary subject.")
            for i in (1, 2, 3, 6, 7, 8, 9, 10, 16, 18, 24, 26, 27)
        },
        **{
            f"dabeli_{i:04d}.jpg": ("REJECT", "Non-food street/botanical photo from Yopougon Rue Dabeli tree/flower series.")
            for i in (4, 11, 12, 13, 15, 20, 21, 22, 23, 29, 30, 31, 32, 33, 34, 35, 36, 37, 38, 39, 40, 41, 42, 43, 44, 45, 46, 47, 48)
        },
        "dabeli_0005.jpg": ("FLAG", "Street vendor kiosk signboard ('Jyoti...') with people; food is tiny/distant."),
        "dabeli_0014.jpg": ("FLAG", "Half of the plate is occupied by a large bowl of sev/noodle chaat beside the dabeli."),
        "dabeli_0025.jpg": ("FLAG", "Multi-bowl brass/steel plate with three separate chutney/curd bowls."),
        "dabeli_0028.jpg": ("FLAG", "Glass display case showing bulk dabeli masala and sev fillings rather than assembled dabeli."),
    },
    "dhokla": {
        **{
            f"dhokla_{i:04d}.jpg": ("KEEP", "Clear single-dish dhokla pieces/plate as primary subject.")
            for i in (1, 2, 5, 6, 9, 12, 13, 18, 20, 27, 28, 29, 31, 32, 36, 38, 39, 43, 46, 47, 51, 52, 53, 54, 55)
        },
        "dhokla_0014.png": ("KEEP", "Clear plated dhokla pieces garnished with chilies and cilantro."),
        "dhokla_0007.jpg": ("FLAG", "Wide black artificial vertical borders framing small central dhokla plate (near-duplicate of dhokla_0008.jpg)."),
        "dhokla_0008.jpg": ("FLAG", "Wide black artificial vertical borders framing small central dhokla plate (near-duplicate of dhokla_0007.jpg)."),
        "dhokla_0010.jpg": ("FLAG", "Multi-dish meal tray with curry, flatbread, and chutney bowls."),
        "dhokla_0011.jpg": ("FLAG", "Resembles two round idlis sitting in red sambar/rasam with spoon; uncertain dish identity."),
        "dhokla_0016.jpg": ("FLAG", "Street-cart catering mounds across multiple steel trays."),
        "dhokla_0017.jpg": ("FLAG", "Single square piece soaking in red gravy with plastic spoon; uncertain identity."),
        "dhokla_0019.jpg": ("FLAG", "Pan of spiced round medallions resembling fried idli or mini uttapam rather than dhokla."),
        "dhokla_0023.jpg": ("FLAG", "Distant overhead spread of multiple steel bowls on table."),
        "dhokla_0024.jpg": ("FLAG", "Mixed Gujarati snack plates featuring fafda/gathiya/papdi alongside dhokla."),
        "dhokla_0025.jpg": ("FLAG", "Round steamed mounds inside metal steamer tray; resembles idli."),
        "dhokla_0034.jpg": ("FLAG", "Full meal thali featuring pooris, chana, kheer bowl, and snacks."),
        "dhokla_0037.jpg": ("FLAG", "Prominent 'Instant Dhokla' promotional/recipe text overlay in upper-left."),
        "dhokla_0044.jpg": ("FLAG", "Photographer/blog text watermark along bottom edge."),
        "dhokla_0045.jpg": ("FLAG", "Wide white side borders framing rectangular metal baking tray."),
        "dhokla_0048.jpg": ("FLAG", "Steamer pot interior during preparation."),
        "dhokla_0050.jpg": ("FLAG", "Plate dominated by sliced watermelon beside single small dhokla piece."),
    },
    "dosa": {
        **{
            f"dosa_{i:04d}.jpg": ("KEEP", "Clear single-dish dosa plate with minor chutney/sambar accompaniments.")
            for i in (1, 4, 7, 11, 12, 14, 15, 16, 17, 19, 23, 32, 33, 40, 41, 44, 45, 46, 48, 49, 51, 52, 54, 55)
        },
        "dosa_0002.jpg": ("FLAG", "People seated behind extra-long restaurant paper dosa spread."),
        "dosa_0003.jpg": ("FLAG", "Multiple uttapam/pesarattu pancakes cooking across large griddle."),
        "dosa_0005.jpg": ("FLAG", "Vertical kitchen stove pan view with cluttered background."),
        "dosa_0006.jpg": ("FLAG", "Long restaurant table lined with numerous green dining plates."),
        "dosa_0009.jpg": ("FLAG", "Meal platter where white rice and curry bowls occupy most of foreground."),
        "dosa_0010.jpg": ("FLAG", "Plate of fried potato chips and torn wraps; unclear dosa identity."),
        "dosa_0013.jpg": ("FLAG", "Messy red masala dish obscuring dosa form."),
        "dosa_0018.jpg": ("FLAG", "Large bowl of white liquid/avial dominating foreground below small cone dosa."),
        "dosa_0020.jpg": ("FLAG", "Steel compartment plate holding rolled dosa/parotta and multiple curries."),
        "dosa_0024.jpg": ("FLAG", "Mixed South Indian platter featuring mini idlis, medu vada, flatbread, and dosa."),
        "dosa_0030.jpg": ("FLAG", "Multiple separate dosa plates across dining table."),
        "dosa_0031.jpg": ("FLAG", "Person's hand tearing banana-leaf dosa/meal."),
        "dosa_0034.jpg": ("FLAG", "Tall overhead dining table shot with drinks, coffee cup, and menu/clutter."),
        "dosa_0039.jpg": ("FLAG", "Three prominent white idlis occupy half the plate alongside masala dosa."),
        "dosa_0042.jpg": ("FLAG", "Blog text overlay ('TIFFIN SAMRAT') and website URL watermark on green backdrop."),
        "dosa_0043.jpg": ("FLAG", "Red/orange spiced tomato uttapam served with coconut chutney and sambar; verify uttapam vs dosa."),
        "dosa_0047.jpg": ("FLAG", "Dining table with shredded parotta/kothu and people in background."),
        "dosa_0050.jpg": ("FLAG", "Distant overhead shot showing diner legs, floor, and '26C' table card."),
    },
    "jalebi": {
        **{
            f"jalebi_{i:04d}.jpg": ("KEEP", "Clear single-dish jalebi spirals as primary subject (human reviewer to verify jalebi vs imarti).")
            for i in (3, 8, 11, 20, 22, 23, 26, 27, 30, 37, 38, 39, 41, 42, 47, 48, 51, 53, 54, 55)
        },
        "jalebi_0004.jpg": ("FLAG", "Active cooking scene inside deep frying pan on kitchen stove."),
        "jalebi_0013.jpg": ("FLAG", "Hands using tongs over vendor tray."),
        "jalebi_0014.png": ("FLAG", "Mixed snack box dominated by fafda and chutneys."),
        "jalebi_0018.jpg": ("FLAG", "Street vendor standing behind large deep-frying kadhai."),
        "jalebi_0021.jpg": ("FLAG", "Mixed multi-item thali plate with roti, sabzi, and snacks."),
        "jalebi_0024.jpg": ("FLAG", "Mixed fafda-jalebi platter with multiple bowls and chilies."),
        "jalebi_0028.jpg": ("FLAG", "Breakfast plate of chutneys and pongal/upma with tiny jalebi piece."),
        "jalebi_0036.jpg": ("FLAG", "Jalebi resting on printed newspaper with person holding paper."),
        "jalebi_0040.jpg": ("FLAG", "Overhead street kadhai cooking scene with person's legs/sandals visible."),
        "jalebi_0043.jpg": ("FLAG", "Mixed snack plate split between chips/papad and pale spirals."),
        "jalebi_0044.jpg": ("FLAG", "Vendor piping batter into large outdoor frying kadhai."),
        "jalebi_0045.jpg": ("FLAG", "Close-up of hand squeezing white batter spirals into frying oil."),
        "jalebi_0046.jpg": ("FLAG", "Mixed snack platter featuring fafda, fried chilies, and chutney."),
        "jalebi_0049.jpg": ("FLAG", "Street vendor stirring frying kadhai with customers/stall behind."),
        "jalebi_0050.jpg": ("FLAG", "Jalebi resting on printed newspaper on street cart."),
        "jalebi_0052.jpg": ("FLAG", "Distant outdoor scene of woman carrying tray of sweets on head along rural road."),
    },
    "kathi_roll": {
        **{
            f"kathi_roll_{i:04d}.jpg": ("KEEP", "Clear single-dish wrapped roll/kathi roll as primary subject (human reviewer to verify wrap vs shawarma).")
            for i in (1, 2, 3, 7, 9, 11, 12, 15, 18, 20, 21, 23, 26, 27)
        },
        "kathi_roll_0008.jpg": ("FLAG", "Mixed plate with two samosas alongside wrapped rolls."),
        "kathi_roll_0013.jpg": ("FLAG", "Airline seat tray with branded packaging ('IndiGo'), condiment pouch, and soda can."),
        "kathi_roll_0014.jpg": ("FLAG", "Tight partial close-up on tissue paper with wide white side borders."),
        "kathi_roll_0017.jpg": ("FLAG", "Restaurant storefront menu signboard showing printed dish photos rather than plated food."),
        "kathi_roll_0019.jpg": ("FLAG", "Wide artificial white side borders around single vertical roll."),
        "kathi_roll_0024.jpg": ("FLAG", "Street vendor cooking flatbreads/eggs on outdoor tawa with crowd."),
        "kathi_roll_0028.jpg": ("FLAG", "Commercial metal container stacked with bulk wrapped rolls."),
        "kathi_roll_0029.jpg": ("REJECT", "Non-food outdoor street photo of two women pointing at storefront window."),
        "kathi_roll_0030.jpg": ("REJECT", "Non-food outdoor photo of three people standing in front of residential house."),
        "kathi_roll_0031.jpg": ("REJECT", "Non-food outdoor photo of two women outside house."),
        "kathi_roll_0032.jpg": ("FLAG", "Camera watermark bottom-left and side portion of French fries."),
    },
    "kofta": {
        **{
            f"kofta_{i:04d}.jpg": ("KEEP", "Clear bowl/plate of Indian-style kofta curry balls as primary subject.")
            for i in (3, 4, 6, 9, 14, 15, 16, 18, 23, 31, 33, 42)
        },
        "kofta_0002.jpg": ("FLAG", "Non-Indian grilled meat kebab wrap served with French fries."),
        "kofta_0005.jpg": ("FLAG", "Grilled meat skewers on plain surface with wide white side borders."),
        "kofta_0011.jpg": ("FLAG", "Three-panel collage showing hands holding fried kofta balls."),
        "kofta_0012.jpg": ("FLAG", "Mixed meal plate half filled with rice and flatbread edge."),
        "kofta_0013.jpg": ("FLAG", "Multi-dish restaurant table with naan basket and printed placard."),
        "kofta_0017.jpg": ("FLAG", "Clear broth soup bowl with torn flatbread; kofta unclear."),
        "kofta_0020.jpg": ("REJECT", "Non-food black-and-white portrait of Polish poet Jonasz Kofta."),
        "kofta_0021.jpg": ("FLAG", "Cooking pot interior with serving ladle and dark counter."),
        "kofta_0022.jpg": ("REJECT", "Non-food archival black-and-white photo of two men at a microphone (Jonasz Kofta)."),
        "kofta_0024.jpg": ("FLAG", "Halved stuffed Nargisi/egg kofta; confirm inclusion vs pure kofta curry."),
        "kofta_0025.jpg": ("FLAG", "Plate split half white rice and halved egg kofta."),
        "kofta_0027.jpg": ("FLAG", "Mixed takeaway plastic container with fried koftas and rice/masala."),
        "kofta_0028.png": ("REJECT", "Non-English Armenian infographic showing kofta sandwich and separated ingredient icons."),
        "kofta_0029.jpg": ("FLAG", "Multi-dish dining table spread with rice, curries, flatbread, and glass."),
        "kofta_0034.png": ("FLAG", "Cafeteria meal tray with rice, curry bowls, breads, and tall beverage."),
        "kofta_0035.jpg": ("FLAG", "Large chapati/roti and raw onion dominate plate; curry obscured."),
        "kofta_0036.jpg": ("REJECT", "Non-food stone step memorial plaque reading 'JONASZ KOFTA 1942-1988 POETA'."),
        "kofta_0037.jpg": ("REJECT", "Non-food outdoor bronze statue of Jonasz Kofta on city street."),
        "kofta_0040.jpg": ("FLAG", "Large folded roti/paratha dominates plate beside small curry bowl."),
        "kofta_0043.jpg": ("FLAG", "Non-Indian grilled sausage-like meat kofta logs over lentils/rice."),
    },
    "naan": {
        **{
            f"naan_{i:04d}.jpg": ("KEEP", "Clear single-dish baked naan flatbread as primary subject.")
            for i in (2, 4, 8, 19, 51, 53)
        },
        "naan_0005.jpg": ("FLAG", "Naan wedges topped with green avocado spread; atypical preparation."),
        "naan_0006.jpg": ("FLAG", "Mixed plate with yellow curry taking large side portion."),
        "naan_0007.jpg": ("FLAG", "Wide black side borders with curry container above torn naan."),
        "naan_0010.jpg": ("FLAG", "Flatbread placed on printed text/newspaper with blue time badge (near-duplicate of naan_0011.jpg)."),
        "naan_0011.jpg": ("FLAG", "Flatbread placed on printed text/newspaper with '6:01' badge (near-duplicate of naan_0010.jpg)."),
        "naan_0012.jpg": ("FLAG", "Large bowl of green vegetable soup dominates frame beside torn flatbread."),
        "naan_0014.jpg": ("FLAG", "Chef standing beside tandoor oven in kitchen scene."),
        "naan_0015.png": ("FLAG", "Multi-dish restaurant table with rice and multiple curries surrounding naan basket."),
        "naan_0018.jpg": ("FLAG", "Large bowl of yellow dal/curry dominates top ~70% above edge of naan."),
        "naan_0022.jpg": ("FLAG", "Metal tray with curry, rice, blue beverage cup, and restaurant menu background."),
        "naan_0023.jpg": ("FLAG", "Outdoor street bakery cart and crowd scene."),
        "naan_0024.jpg": ("FLAG", "Multi-plate overhead dining spread with curries, raita, and salad."),
        "naan_0026.jpg": ("FLAG", "Human fingers holding torn naan piece in center foreground."),
        "naan_0027.jpg": ("FLAG", "Four fried eggs and ham slices dominate plate alongside torn bread."),
        "naan_0029.jpg": ("FLAG", "Three dark curry bowls dominate foreground beside stack of breads."),
        "naan_0052.jpg": ("FLAG", "Mixed meal plate with vegetables and brown bread resembling chapati/paratha."),
        "naan_0054.jpg": ("FLAG", "Large butcher cleaver resting beside naan piece on cutting board."),
        "naan_0055.jpg": ("FLAG", "Dark border frame with grilled tikka skewers in foreground blocking blurred naan."),
    },
    "pakora": {
        **{
            f"pakora_{i:04d}.jpg": ("KEEP", "Clear single-dish fried pakora fritters as primary subject.")
            for i in (6, 7, 29, 30, 33, 36, 37, 40, 41, 55)
        },
        "pakora_0005.jpg": ("FLAG", "Outdoor dining spread with GPS/date/location timestamp watermark bottom-right."),
        "pakora_0010.jpg": ("FLAG", "Ribbed crunchy snack ('The Grand Sweets & Snacks' logo top-right); verify ribbon pakoda vs fresh pakora."),
        "pakora_0027.jpg": ("FLAG", "Overhead table spread with flatbread, cap, and separate plates."),
        "pakora_0031.jpg": ("FLAG", "Multi-item vertical plate with green balls, fried snacks, and chutney."),
        "pakora_0034.jpg": ("FLAG", "Active deep-frying oil pan on stove."),
        "pakora_0035.jpg": ("FLAG", "Street portrait of woman holding snack tray and orange drink cup."),
        "pakora_0044.jpg": ("FLAG", "Multi-item platter with milk glass, white sweets, jalebi, and small pakora."),
        "pakora_0045.jpg": ("FLAG", "Large samosa co-dominates tray beside onion pakora."),
        "pakora_0047.jpg": ("FLAG", "Large samosa occupies most of frame beside partial pakora."),
        "pakora_0049.jpg": ("FLAG", "Near-duplicate plate shot with pakora_0050.jpg; review duplicate retention."),
        "pakora_0050.jpg": ("FLAG", "Near-duplicate plate shot with pakora_0049.jpg; review duplicate retention."),
        "pakora_0051.jpg": ("FLAG", "Sizzler platter featuring red paneer/chicken tikka cubes alongside fritters."),
        "pakora_0053.jpg": ("FLAG", "Fried chilies and pakoras placed directly on printed newspaper."),
        "pakora_0054.jpg": ("FLAG", "Camera watermark ('Shot on F20S') bottom-left and low visual clarity."),
    },
    "pani_puri": {
        **{
            f"pani_puri_{i:04d}.jpg": ("KEEP", "Clear single-dish pani puri plate/tray with stuffed puris and spiced pani.")
            for i in (15, 17, 20, 22, 24, 26, 27, 29, 30, 32, 33, 43, 49)
        },
        "pani_puri_0001.jpg": ("FLAG", "Nine-bowl overhead flat-lay spread with white side borders."),
        "pani_puri_0002.jpg": ("FLAG", "Street chaat plate dominated by open ragda/potato mash with two puris."),
        "pani_puri_0010.jpg": ("FLAG", "Vertical dining table shot with two separate chaat plates."),
        "pani_puri_0012.webp": ("FLAG", "Plastic bag packed with plain dry hollow puris only."),
        "pani_puri_0019.jpg": ("FLAG", "Dark tray holding sev/noodle mound alongside two pani bowls and puris."),
        "pani_puri_0021.jpg": ("FLAG", "Wooden serving board with miniature glass bottles and bowls."),
        "pani_puri_0028.jpg": ("FLAG", "Plastic takeaway/storage boxes of dry puris, chutney, and potato mash."),
        "pani_puri_0034.jpg": ("FLAG", "Multi-bowl home prep spread with spare dry puri dish."),
        "pani_puri_0036.jpg": ("FLAG", "Hanging street-cart plastic bag full of plain dry puris."),
        "pani_puri_0037.jpg": ("FLAG", "Tall cocktail/drink glass centerpiece at dining table surrounded by tiny puris."),
        "pani_puri_0041.jpg": ("FLAG", "Person's hands pouring green pani into single puri over stainless cups."),
        "pani_puri_0042.jpg": ("FLAG", "Home buffet table featuring sliced watermelon, water bottle, and bowls."),
        "pani_puri_0044.jpg": ("FLAG", "Partially messy tray with raw onion/boondi and bowls."),
        "pani_puri_0048.jpg": ("FLAG", "Mostly empty soiled steel plate with scattered onion slices and two puris."),
        "pani_puri_0050.jpg": ("FLAG", "Bulk mound of plain dry hollow puris without pani or filling."),
    },
    "pav_bhaji": {
        **{
            f"pav_bhaji_{i:04d}.jpg": ("KEEP", "Clear single-dish pav bhaji with buttered pav buns and bhaji as primary subject.")
            for i in (1, 3, 4, 5, 6, 7, 14, 16, 18, 20, 27, 34, 36, 40, 41, 44, 45, 46, 52)
        },
        "pav_bhaji_0008.jpg": ("REJECT", "Non-food outdoor Mumbai cityscape/street traffic photo with copyright watermark."),
        "pav_bhaji_0017.jpg": ("FLAG", "High-angle multi-plate table spread with extra bowls and drinks."),
        "pav_bhaji_0019.jpg": ("FLAG", "Vertical doorway background framing small yellow plate."),
        "pav_bhaji_0021.jpg": ("FLAG", "Stacked square sandwich bread slices served instead of pav buns."),
        "pav_bhaji_0029.jpg": ("FLAG", "Large dosa dominates left half of meal table beside pav bhaji plate."),
        "pav_bhaji_0030.jpg": ("FLAG", "Grilled sandwich toast strips served beside bhaji instead of pav buns."),
        "pav_bhaji_0035.jpg": ("FLAG", "Bowl of garnished bhaji only without pav buns visible."),
        "pav_bhaji_0039.jpg": ("FLAG", "Bowl of spiced potato mash/bhaji only without pav buns visible."),
        "pav_bhaji_0047.jpg": ("FLAG", "Street food vendor standing behind huge cooking tawa of bhaji."),
        "pav_bhaji_0050.jpg": ("FLAG", "Tall vertical street-stall tray view with multi-plate layout."),
        "pav_bhaji_0051.jpg": ("FLAG", "Compartmentalized metal meal tray with extra chutney, onions, and multiple items."),
    },
    "vada_pav": {
        **{
            f"vada_pav_{i:04d}.jpg": ("KEEP", "Clear single-dish vada pav sandwich with potato vada inside pav bun.")
            for i in (9, 15, 17, 18, 21, 24, 25, 29, 33, 36, 37, 38, 39, 44, 45, 47, 49, 51, 53)
        },
        "vada_pav_0035.png": ("KEEP", "Clear plate of single vada pav with green chilies and garlic chutney."),
        "vada_pav_0007.jpg": ("FLAG", "Metal tiffin/meal box resembling bhaji/curry rather than clear vada pav."),
        "vada_pav_0008.jpg": ("FLAG", "Dark, soft-focus close-up inside stall display/foil."),
        "vada_pav_0012.jpg": ("FLAG", "Backlit handheld bun with person's shoulder/head visible behind."),
        "vada_pav_0014.jpg": ("FLAG", "Vada pav resting directly on printed newspaper sheet inside tray."),
        "vada_pav_0019.jpg": ("FLAG", "Dark nighttime street photo showing person's torso/phone behind."),
        "vada_pav_0030.jpg": ("FLAG", "Two plates featuring large portion of onion pakoras/bhaji alongside vada pav."),
        "vada_pav_0031.png": ("REJECT", "White-background non-English infographic with chakra emblem and separated ingredient icons."),
        "vada_pav_0032.jpg": ("FLAG", "Very low resolution (200x200) box with prominent 'Wtf!' brand wrapper logo."),
        "vada_pav_0034.jpg": ("FLAG", "Multi-item party platter with several vada pavs and extra bowls."),
        "vada_pav_0040.jpg": ("FLAG", "Table tray holding fried chilies, loose buns, and packaged chips bags."),
        "vada_pav_0042.jpg": ("FLAG", "Plated bare potato vadas with sauce swirl without pav buns."),
        "vada_pav_0052.jpg": ("FLAG", "Row of mini slider-style vada pavs on wooden board."),
        "vada_pav_0054.jpg": ("REJECT", "Annotated numbered recipe diagram ('MUMBAI'S VADA PAV', steps 1-7) over street cart."),
    },
}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def collect_immutable_snapshot() -> dict[Path, str]:
    targets = [
        V1_CSV,
        V2_CSV,
        S23_CSV,
        S23_CHECKLIST_CSV,
        S23_GUIDE_TXT,
        REPORTS_DIR / "stage2_3_biryani_paneer_review_report_v1.txt",
        DATASET_DIR / "manifests" / "dataset_manifest_v1.csv",
        DATASET_DIR / "manifests" / "dataset_splits_v1.csv",
        DATASET_DIR / "manifests" / "raw_download_metadata_v1.csv",
        DATASET_DIR / "labels" / "indian_food_image_label_map_v1.csv",
        REPORTS_DIR / "skipped_license_or_download_v1.csv",
        SHEETS_DIR / "contact_sheet_summary_v1.csv",
    ]
    snap: dict[Path, str] = {}
    for p in targets:
        if not p.exists():
            raise FileNotFoundError(f"Missing expected previous-stage file: {p}")
        snap[p] = sha256_file(p)
    for p, expected in PROTECTED_BASELINE_HASHES.items():
        actual = sha256_file(p)
        if actual != expected:
            raise RuntimeError(f"Protected baseline hash mismatch for {p}: {actual} != {expected}")
        snap[p] = actual
    return snap


def main() -> None:
    before_snapshot = collect_immutable_snapshot()

    with V2_CSV.open("r", encoding="utf-8-sig", newline="") as f:
        v2_rows = list(csv.DictReader(f))

    # Build category stats across all 15 categories in v2
    v2_by_cat: dict[str, list[dict[str, str]]] = defaultdict(list)
    for r in v2_rows:
        v2_by_cat[r["food_label"]].append(r)

    # Target rows for Stage 2.4 review sheet:
    # 1) 12 remaining pending Dal images
    # 2) All 446 images from the 12 remaining unreviewed categories
    target_rows = [
        r
        for r in v2_rows
        if (r["food_label"] == "dal" and r["visual_review_status"] == "pending")
        or (r["food_label"] in REMAINING_12_CATEGORIES)
    ]

    dal_pending_rows = [r for r in target_rows if r["food_label"] == "dal"]
    if len(dal_pending_rows) != 12:
        raise RuntimeError(f"Expected 12 pending Dal rows in v2, found {len(dal_pending_rows)}")

    out_rows: list[dict[str, str]] = []
    missing_or_unreadable: list[str] = []

    for r in target_rows:
        label = r["food_label"]
        img_rel = r["image_path"]
        img_abs = DATASET_DIR / img_rel
        filename = Path(img_rel).name

        if not img_abs.exists():
            missing_or_unreadable.append(f"{filename} (missing)")
        else:
            try:
                with Image.open(img_abs) as img:
                    img.verify()
            except Exception as exc:
                missing_or_unreadable.append(f"{filename} (unreadable: {exc})")

        actual_sha = sha256_file(img_abs) if img_abs.exists() else ""
        if actual_sha and r["sha256"] and actual_sha != r["sha256"]:
            raise RuntimeError(f"Original image SHA-256 mismatch: {img_abs}")

        if label == "dal":
            decision, reason = DAL_PENDING_DECISIONS[filename]
        else:
            rules = CATEGORY_RULES[label]
            decision, reason = rules.get(
                filename,
                ("pending", "Uncertain from contact sheet; requires full-resolution human inspection."),
            )

        out_rows.append(
            {
                "image_id": r["image_id"],
                "filename": filename,
                "food_label": label,
                "image_path": img_rel,
                "current_review_status": r["visual_review_status"],
                "proposed_decision": decision,
                "proposed_reason": reason,
                "human_confirmation_status": "pending",
                "source_dataset": r["source_dataset"],
                "original_source_url": r["original_source_url"],
                "creator_or_attribution": r["creator_or_attribution"],
                "license": r["license"],
                "sha256": r["sha256"],
            }
        )

    fieldnames = [
        "image_id",
        "filename",
        "food_label",
        "image_path",
        "current_review_status",
        "proposed_decision",
        "proposed_reason",
        "human_confirmation_status",
        "source_dataset",
        "original_source_url",
        "creator_or_attribution",
        "license",
        "sha256",
    ]
    with OUT_STAGE2_4_CSV.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(out_rows)

    # Summarize per category
    s24_by_cat: dict[str, Counter[str]] = defaultdict(Counter)
    for r in out_rows:
        s24_by_cat[r["food_label"]][r["proposed_decision"]] += 1

    total_proposed = Counter(r["proposed_decision"] for r in out_rows)

    # Needs more data assessment (<20 proposed KEEP after visual audit or tiny pool)
    needs_more_data = []
    ready_high_yield = []
    for cat in REMAINING_12_CATEGORIES:
        c = s24_by_cat[cat]
        keep_cnt = c["KEEP"]
        total_cnt = sum(c.values())
        if keep_cnt < 15 or total_cnt <= 31:
            needs_more_data.append((cat, total_cnt, keep_cnt, c["FLAG"], c["REJECT"], c["pending"]))
        else:
            ready_high_yield.append((cat, total_cnt, keep_cnt, c["FLAG"], c["REJECT"], c["pending"]))

    report_lines = [
        "======================================================================",
        "NutriScan Phase 3 - Stage 2.4: Remaining Categories Review Report",
        "======================================================================",
        "",
        "1. PREVIOUS STAGE ARTIFACT VERIFICATION",
        "---------------------------------------",
        f"- Verified exists & unchanged: {V2_CSV}",
        f"- Verified exists & unchanged: {S23_CSV}",
        f"- Verified exists & unchanged: {S23_CHECKLIST_CSV}",
        f"- Verified exists & unchanged: {S23_GUIDE_TXT}",
        "- All 15 category contact sheets already exist under:",
        f"  {SHEETS_DIR}",
        "",
        "2. CATEGORY-WISE IMAGE COUNTS (FULL 553-IMAGE ACCEPTED DATASET)",
        "---------------------------------------------------------------",
        "Category         | Total | V2 Reviewed | V2 Flagged | V2 Pending | Stage Scope",
        "-----------------+-------+-------------+------------+------------+---------------------------",
    ]
    for cat in sorted(v2_by_cat):
        cat_rows = v2_by_cat[cat]
        tot = len(cat_rows)
        flagged = sum(1 for r in cat_rows if r["visual_review_status"] == "flagged")
        prelim_keep = sum(1 for r in cat_rows if r["visual_review_status"] == "preliminary_keep")
        pend = sum(1 for r in cat_rows if r["visual_review_status"] == "pending")
        reviewed = prelim_keep + flagged
        if cat in {"biryani", "paneer_dish"}:
            scope = "Stage 2.3 / 2.3.1"
        elif cat == "dal":
            scope = "10 in V2 + 12 in Stage 2.4"
        else:
            scope = "Stage 2.4"
        report_lines.append(
            f"{cat:16s} | {tot:5d} | {reviewed:11d} | {flagged:10d} | {pend:10d} | {scope}"
        )

    report_lines.extend(
        [
            "",
            "3. DAL PENDING-IMAGE FINDINGS (12 IMAGES INSPECTED AT FULL RESOLUTION)",
            "-----------------------------------------------------------------------",
            f"- Inspected: 12 pending Dal images | KEEP={s24_by_cat['dal']['KEEP']}, "
            f"FLAG={s24_by_cat['dal']['FLAG']}, REJECT={s24_by_cat['dal']['REJECT']}, pending={s24_by_cat['dal']['pending']}",
            "- Existing Stage 2.2 Dal rows: 1 preliminary_keep, 9 flagged (untouched in v2).",
        ]
    )
    for r in out_rows:
        if r["food_label"] == "dal":
            report_lines.append(f"  * [{r['proposed_decision']}] {r['filename']}: {r['proposed_reason']}")

    report_lines.extend(
        [
            "",
            "4. STAGE 2.4 PROPOSED COUNTS ACROSS ALL 458 REMAINING ITEMS",
            "-----------------------------------------------------------",
            f"- Total rows in {OUT_STAGE2_4_CSV.name}: {len(out_rows)} (12 Dal + 446 across 12 categories)",
            f"- Combined proposed decisions: KEEP={total_proposed['KEEP']}, FLAG={total_proposed['FLAG']}, "
            f"REJECT={total_proposed['REJECT']}, pending={total_proposed['pending']}",
            "- human_confirmation_status = pending on ALL 458 rows.",
            f"- Missing / unreadable image files: {len(missing_or_unreadable)}",
            "",
            "Category         | Rows | KEEP | FLAG | REJECT | pending",
            "-----------------+------+------+------+--------+--------",
        ]
    )
    for cat in ["dal"] + REMAINING_12_CATEGORIES:
        c = s24_by_cat[cat]
        tot = sum(c.values())
        report_lines.append(
            f"{cat:16s} | {tot:4d} | {c['KEEP']:4d} | {c['FLAG']:4d} | {c['REJECT']:6d} | {c['pending']:7d}"
        )

    report_lines.extend(
        [
            "",
            "5. IMAGES NEEDING HUMAN INSPECTION (FLAGGED, REJECTED, AND UNCERTAIN PENDING)",
            "------------------------------------------------------------------------------",
            f"- Total items needing human review/confirmation: {len(out_rows)} "
            f"(especially {total_proposed['FLAG']} FLAG, {total_proposed['REJECT']} REJECT, and {total_proposed['pending']} uncertain pending).",
            "- Major non-food / wrong-dish traps verified and flagged/rejected:",
            "  * dabeli (29 REJECT): botanical trees/flowers from 'Arbres_rue_Dabeli_Yopougon_*' and 'Fleurs_rue_Dabeli_Yopougon_*'.",
            "  * kofta (5 REJECT): non-food Jonasz Kofta portraits/plaque/statue (0020, 0022, 0036, 0037) and Armenian infographic (0028.png).",
            "  * kathi_roll (3 REJECT): non-food US outdoor/residential scenes of people (0029, 0030, 0031).",
            "  * pav_bhaji (1 REJECT): outdoor Mumbai cityscape with copyright watermark (0008).",
            "  * vada_pav (2 REJECT): Armenian infographic (0031.png) and numbered street-cart recipe diagram (0054).",
            "  * multi-dish / thali / cooking-scene / watermark items: flagged across chole_bhature, dhokla, dosa, jalebi, naan, pakora, pani_puri, and dal.",
            "  * Full per-image review list is preserved in stage2_4_remaining_categories_review_v1.csv.",
            "",
            "6. CATEGORY READINESS & DATA SUFFICIENCY ASSESSMENT",
            "---------------------------------------------------",
            "- Categories ready for human review WITH existing contact sheets (higher clean-dish yield >= 17 KEEP):",
        ]
    )
    for cat, tot, k, fl, rj, pn in ready_high_yield:
        report_lines.append(
            f"  * {cat}: {tot} total -> {k} KEEP, {fl} FLAG, {rj} REJECT, {pn} pending "
            f"(contact sheet: contact_sheets_v1/{cat}_contact_sheet_v1.png)"
        )

    report_lines.append("")
    report_lines.append("- Categories ready for human review BUT NEED MORE DATA (< 15 clean KEEP or small pool):")
    report_lines.append(
        f"  * dal: 22 total -> only ~4 clean KEEP across V2 + Stage 2.4 ({s24_by_cat['dal']['KEEP']} new KEEP + 1 V2 preliminary_keep); NEEDS MORE DATA."
    )
    for cat, tot, k, fl, rj, pn in needs_more_data:
        note = ""
        if cat == "dabeli":
            note = " (~62% are non-food trees/flowers)"
        elif cat == "naan":
            note = " (heavy mixed-curry/soup/egg/bread confusion)"
        elif cat == "pakora":
            note = " (mixed samosas/ribbon crisps/duplicates)"
        elif cat == "kofta":
            note = " (5 non-food + non-Indian kofta variants)"
        elif cat == "kathi_roll":
            note = " (only 25 total; 3 non-food + shawarma lookalike risk)"
        elif cat == "pani_puri":
            note = " (many dry puri piles/prep boxes; sev/dahi puri overlap)"
        report_lines.append(
            f"  * {cat}: {tot} total -> {k} KEEP, {fl} FLAG, {rj} REJECT, {pn} pending{note}; NEEDS MORE DATA."
        )

    report_lines.extend(
        [
            "",
            "7. OUTPUT ARTIFACTS GENERATED (REVIEW PREPARATION ONLY)",
            "-------------------------------------------------------",
            f"- {OUT_STAGE2_4_CSV}",
            f"- {OUT_STAGE2_4_REPORT}",
            "",
        ]
    )

    OUT_STAGE2_4_REPORT.write_text("\n".join(report_lines), encoding="utf-8")

    # Immutability check after writes
    for p, h_before in before_snapshot.items():
        if sha256_file(p) != h_before:
            raise RuntimeError(f"Immutable file was modified: {p}")

    accepted_files = [p for p in (DATASET_DIR / "reviewed" / "accepted").rglob("*") if p.is_file()]
    if len(accepted_files) != 553:
        raise RuntimeError(f"Accepted image count changed! Expected 553, got {len(accepted_files)}")

    print(f"Wrote {OUT_STAGE2_4_CSV} ({len(out_rows)} rows)")
    print(f"Wrote {OUT_STAGE2_4_REPORT}")
    print(f"Proposed breakdown: {dict(total_proposed)}")
    print("IMMUTABILITY_AND_IMAGES_OK: 553 images intact, 0 previous review files or hashes modified.")


if __name__ == "__main__":
    main()
