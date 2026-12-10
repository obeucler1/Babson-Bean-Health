"""Fetches real nutrition facts from the USDA FoodData Central API for every
product and option on the Babson Bean menu, and writes them to
db/data/nutrition.csv.

Source: USDA FoodData Central API, https://fdc.nal.usda.gov/api-guide.html
Downloaded: see the date next to this script's first commit.

Run it with: uv run python db/fetch_nutrition.py

Each row in CATALOG below names the USDA food (by its FDC ID) that is the
closest real match for one of our products or options. USDA does not have
every drink or food by its exact name (there is no "cortado" or "cold brew"
entry, for example), so the note explains which real USDA food stands in,
and why. These FDC IDs were found and checked by hand against USDA's search
results before being hardcoded here, so this script always looks up the
same, verified food, instead of trusting a live keyword search that can
return an unrelated food (searching "avocado on toast" once returned a
sushi roll, because both words contain "avocado").
"""

import os
import time

import polars as pl
import requests
from dotenv import load_dotenv

load_dotenv()  # reads your .env file, so os.environ below picks up USDA_API_KEY

USDA_API_KEY = os.environ.get("USDA_API_KEY")
if not USDA_API_KEY:
    raise SystemExit("Set USDA_API_KEY in your .env file before running this script.")

# Each row: which product or option this is for, the USDA food (by FDC ID)
# that is the closest real match, which of that food's own reported serving
# sizes to use, and a note when the match is not exact.
CATALOG = [
    # item_type, item_id, name, fdc_id, measure_hint, note
    ("product", 1, "Drip Coffee", 2710375, "cup (8 fl oz)", ""),
    ("product", 2, "Americano", 2710375, "cup (8 fl oz)",
        "USDA has no Americano entry; using brewed coffee, its closest match"),
    ("product", 3, "Latte", 2710386, "cup (8 fl oz)", ""),
    ("product", 4, "Cappuccino", 2710472, "cup (8 fl oz)", ""),
    ("product", 5, "Cortado", 2710472, "cup (8 fl oz)",
        "USDA has no Cortado entry; using Cappuccino, though a real cortado's pour is smaller"),
    ("product", 6, "Mocha", 2710410, "cup (8 fl oz)", ""),
    ("product", 7, "Espresso Shot", 2710378, "1 fl oz", ""),
    ("product", 8, "Cold Brew", 2710375, "cup (8 fl oz)",
        "USDA has no Cold Brew entry; using brewed coffee, its closest match"),
    ("product", 9, "Iced Latte", 2710431, "cup (8 fl oz)", ""),
    ("product", 10, "Green Tea", 2710490, "1 cup", ""),
    ("product", 11, "Black Tea", 2710488, "1 cup", ""),
    ("product", 12, "Chai Latte", 2710506, "1 cup",
        "USDA has no Chai Latte entry; using hot tea with milk"),
    ("product", 13, "Matcha Latte", 2710490, "1 cup",
        "USDA has no Matcha entry; using hot green tea"),
    ("product", 14, "Herbal Tea", 2710502, "1 cup", ""),
    ("product", 15, "Croissant", 2707678, "medium croissant", ""),
    ("product", 16, "Blueberry Muffin", 2707830, "1 large",
        "USDA has no blueberry-specific muffin; using its general fruit muffin"),
    ("product", 17, "Bagel with Cream Cheese", 2707684, "1 regular",
        "USDA value is for the bagel only; USDA has no bagel-with-cream-cheese entry"),
    ("product", 18, "Avocado Toast", 2710248, "regular sandwich",
        "USDA value is for the avocado portion only, not the bread"),
    ("product", 19, "Granola Yogurt Cup", 2705450, "parfait",
        "USDA has no granola-specific parfait; using its yogurt-and-fruit parfait"),
    ("product", 20, "Breakfast Sandwich", 2707335, "1 regular", ""),
    ("product", 21, "Chocolate Chip Cookie", 2707909, "large cookie", ""),
    ("product", 22, "Bottled Water", 2710708, "bottle (20", ""),
    # Babson Bean Mug (23) and Bag of Whole Bean Coffee (24) are not eaten or
    # drunk as sold, so they are left out of the nutrition table on purpose.
    ("option", 1, "Oat Milk", 2705412, "1 fl oz", "modeled as a 1 fl oz splash added to a drink"),
    ("option", 2, "Almond Milk", 2705409, "1 fl oz", "modeled as a 1 fl oz splash added to a drink"),
    ("option", 3, "Whole Milk", 2705385, "1 fl oz", "modeled as a 1 fl oz splash added to a drink"),
    ("option", 4, "Extra Shot", 2710378, "1 fl oz", "modeled as one 1 fl oz espresso shot"),
    ("option", 5, "Whipped Cream", 170860, "",
        "USDA gives no serving label for this food; using its smallest reported amount"),
    ("option", 6, "Vanilla Syrup", 2084057, "",
        "a real sugar-free vanilla syrup; uses USDA's per-serving label instead of a per-100g value"),
    ("option", 7, "Caramel Syrup", 2710284, "tablespoon", ""),
    ("option", 8, "Hazelnut Syrup", 2119795, "",
        "a real hazelnut syrup; uses USDA's per-serving label instead of a per-100g value"),
    ("option", 9, "Extra Sweetener", 2710262, "1 teaspoon", ""),
    ("option", 10, "Cinnamon Powder", 171320, "",
        "USDA gives no serving label for this food; using its smallest reported amount"),
]

# These two foods are "Branded" foods. USDA reports their nutrients per
# serving already, in "labelNutrients", instead of per 100 g like every
# other food below, so they need their own, simpler branch of code.
BRANDED_FDC_IDS = (2084057, 2119795)


def fetch_food(fdc_id):
    """Looks up one USDA food by its FDC ID and returns its full record."""
    response = requests.get(
        f"https://api.nal.usda.gov/fdc/v1/food/{fdc_id}",
        params={"api_key": USDA_API_KEY, "format": "full"},
        timeout=30,
    )
    response.raise_for_status()  # stops the script with a clear error if USDA's API fails
    return response.json()


def nutrients_per_100g(food):
    """Builds a dict of {nutrient number: amount per 100 g} from a USDA food."""
    amounts = {}
    for nutrient in food["foodNutrients"]:
        number = nutrient["nutrient"]["number"]
        amounts[number] = nutrient.get("amount", 0.0)
    return amounts


def pick_serving_grams(food, measure_hint):
    """Picks one of USDA's own reported serving sizes (in grams) for this food."""
    portions = food.get("foodPortions", [])
    for portion in portions:
        description = portion.get("portionDescription") or ""
        if measure_hint and measure_hint.lower() in description.lower():
            return portion["gramWeight"], description
    # No portion matched our hint (or we gave no hint, for the two foods with
    # no text label on their portions), so fall back to USDA's smallest
    # reported amount, since every one of these leftover foods is a small
    # add-on, not a whole drink or meal.
    if portions:
        smallest = min(portions, key=lambda p: p["gramWeight"])
        description = smallest.get("portionDescription") or "USDA's smallest reported amount"
        return smallest["gramWeight"], description
    return 100.0, "100 g (USDA gave no serving sizes for this food)"


rows = []
for item_type, item_id, name, fdc_id, measure_hint, note in CATALOG:
    print(f"Fetching {name} (fdcId {fdc_id})...")
    food = fetch_food(fdc_id)

    if fdc_id in BRANDED_FDC_IDS:
        label = food["labelNutrients"]
        serving_grams = food["servingSize"]  # reported in mL; treated as grams, since syrup is close to water's density
        serving_desc = food["householdServingFullText"]
        calories = label["calories"]["value"]
        sugar_g = label["sugars"]["value"]
        caffeine_mg = 0.0  # USDA's branded labels don't report caffeine; both of these foods are caffeine-free syrups
    else:
        amounts = nutrients_per_100g(food)
        serving_grams, serving_desc = pick_serving_grams(food, measure_hint)
        scale = serving_grams / 100.0  # USDA's amounts are per 100 g, so we scale them to our serving size
        calories = amounts.get("208", 0.0) * scale  # nutrient number 208 is Energy, in kcal
        sugar_g = amounts.get("269", 0.0) * scale  # nutrient number 269 is Total Sugars, in g
        caffeine_mg = amounts.get("262", 0.0) * scale  # nutrient number 262 is Caffeine, in mg

    rows.append(
        {
            "product_id": item_id if item_type == "product" else None,
            "option_id": item_id if item_type == "option" else None,
            "fdc_id": fdc_id,
            "usda_description": food["description"],
            "serving_desc": serving_desc,
            "serving_grams": round(serving_grams, 1),
            "calories": round(calories, 1),
            "sugar_g": round(sugar_g, 1),
            "caffeine_mg": round(caffeine_mg, 1),
            "note": note,
        }
    )
    time.sleep(1)  # a short pause between calls, to be polite to USDA's API

nutrition = pl.DataFrame(rows).with_row_index("nutrition_id", offset=1)
nutrition = nutrition.select(
    "nutrition_id", "product_id", "option_id", "fdc_id", "usda_description",
    "serving_desc", "serving_grams", "calories", "sugar_g", "caffeine_mg", "note",
)
nutrition.write_csv("db/data/nutrition.csv")

product_rows = nutrition.filter(pl.col("product_id").is_not_null()).height
option_rows = nutrition.filter(pl.col("option_id").is_not_null()).height
print()
print(f"Wrote {nutrition.height} rows to db/data/nutrition.csv")
print(f"  {product_rows} for products, {option_rows} for options")
print(f"  (out of {len(CATALOG)} items looked up; 0 were skipped)")
