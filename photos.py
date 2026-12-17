"""Maps each built-in recipe to a photo key, an English title and Wikimedia Commons search queries.
A photo is used when app/static/photos/<key>.(jpg|jpeg|png|webp) exists."""
import json
from pathlib import Path

DIR = Path(__file__).parent / "static" / "photos"

# (Arabic title fragment, key, English title, search queries)
PHOTOS = [
 ("السلمون", "salmon", "Herb & Lemon Baked Salmon", ["baked salmon fillet lemon", "salmon fillet dish"]),
 ("ديناميت", "dynamite-shrimp", "Crispy Dynamite Shrimp", ["bang bang shrimp", "crispy fried shrimp", "fried shrimp sauce"]),
 ("السوشي", "maki-sushi", "Homemade Maki Sushi", ["maki sushi rolls", "hosomaki sushi"]),
 ("صيادية", "sayadieh", "Traditional Fish Sayadieh", ["sayadieh", "sayyadiyah fish rice", "fish and rice lebanese"]),
 ("طاجن", "seafood-tagine", "Mixed Seafood Tagine", ["seafood stew tomato", "seafood tajine", "mixed seafood dish"]),
 ("بالبشاميل", "macaroni-bechamel", "Macaroni Béchamel Bake", ["macaroni bechamel", "baked pasta bechamel"]),
 ("ستيك", "chicken-mushroom", "Chicken Steak with Mushroom Sauce", ["chicken breast mushroom cream sauce", "chicken mushroom sauce"]),
 ("فيتوتشيني", "fettuccine-alfredo", "Chicken Fettuccine Alfredo", ["fettuccine alfredo", "chicken alfredo pasta"]),
 ("المارغريتا", "margherita", "Classic Pizza Margherita", ["pizza margherita"]),
 ("البرغر", "burger", "Classic Homemade Burger", ["cheeseburger", "hamburger homemade"]),
 ("المنسف", "mansaf", "Jordanian Mansaf with Lamb", ["mansaf"]),
 ("الكبسة", "kabsa", "Saudi Chicken Kabsa", ["kabsa", "chicken kabsa rice"]),
 ("المحاشي", "mahshi", "Mixed Mahshi (Zucchini & Grape Leaves)", ["mahshi", "stuffed zucchini", "stuffed grape leaves dolma"]),
 ("المقلوبة", "maqluba", "Palestinian Maqluba", ["maqluba", "makloubeh"]),
 ("الكبة", "kibbeh", "Fried Levantine Kibbeh", ["kibbeh fried", "kibbeh"]),
 ("الحمص", "hummus", "Lebanese Hummus with Tahini", ["hummus"]),
 ("التبولة", "tabbouleh", "Green Levantine Tabbouleh", ["tabbouleh"]),
 ("بابا غنوج", "baba-ghanoush", "Baba Ghanoush", ["baba ghanoush", "mutabbal eggplant dip"]),
 ("السمبوسك", "sambousek", "Crispy Sambousek", ["sambusak", "sambousek cheese", "samosa fried"]),
 ("الفلافل", "falafel", "Crispy Falafel", ["falafel"]),
 ("الفراولة", "strawberry-banana-smoothie", "Creamy Strawberry-Banana Smoothie", ["strawberry banana smoothie", "strawberry smoothie"]),
 ("ليموناضة", "lemonade-mint", "Fresh Mint Lemonade", ["mint lemonade", "lemonade glass mint"]),
 ("المانجو", "mango-smoothie", "Tropical Mango Smoothie", ["mango smoothie"]),
 ("موهيتو", "watermelon-mojito", "Cold Watermelon Mojito", ["watermelon mojito", "watermelon juice glass mint"]),
 ("الجزر", "carrot-orange-juice", "Healthy Carrot & Orange Juice", ["carrot orange juice", "carrot juice glass"]),
 ("الكرواسون", "croissant", "Quick Croissant", ["croissant"]),
 ("السبانخ", "spinach-fatayer", "Levantine Spinach Fatayer", ["fatayer spinach", "spinach pie triangle", "fatayer"]),
 ("البيتزا الإيطالية", "italian-pizza", "Italian Pizza", ["pizza italian", "pizza"]),
 ("الصفيحة", "lahm-bi-ajeen", "Levantine Meat Pie (Lahm bi Ajeen)", ["sfiha", "lahm bi ajeen", "lahmacun"]),
 ("السميت", "simit", "Turkish Simit", ["simit"]),
 ("الكنافة", "kunafa", "Nabulsi Cheese Kunafa", ["kunafa", "knafeh"]),
 ("البسبوسة", "basbousa", "Basbousa with Syrup & Coconut", ["basbousa", "semolina cake"]),
 ("تشيز كيك", "cheesecake", "Baked New York Cheesecake", ["new york cheesecake", "cheesecake slice"]),
 ("أم علي", "om-ali", "Egyptian Om Ali", ["om ali", "umm ali dessert"]),
 ("المهلبية", "muhallabia", "Muhallabia with Rose Water & Pistachio", ["muhallabia", "mahalabiya", "milk pudding rose"]),
]

def find(title):
    for frag, key, en, q in PHOTOS:
        if frag in title:
            return key, en
    return None

def title_en(title):
    f = find(title)
    return f[1] if f else ""

def photo_url(title):
    f = find(title)
    if not f:
        return None
    for ext in ("jpg", "jpeg", "png", "webp"):
        p = DIR / f"{f[0]}.{ext}"
        if p.exists():
            return f"/static/photos/{f[0]}.{ext}?v={int(p.stat().st_mtime)}"
    return None

def credit(title):
    f = find(title)
    cf = DIR / "credits.json"
    if not f or not cf.exists():
        return None
    try:
        return json.loads(cf.read_text(encoding="utf-8")).get(f[0])
    except Exception:
        return None

# ---- lookups by the photo_key stored in the database (keeps working even if the title is edited)
def entry(key):
    for frag, k, en, q in PHOTOS:
        if k == key:
            return k, en
    return None

def title_en_key(key):
    e = entry(key)
    return e[1] if e else ""

def photo_url_key(key):
    if not key:
        return None
    for ext in ("jpg", "jpeg", "png", "webp"):
        p = DIR / f"{key}.{ext}"
        if p.exists():
            return f"/static/photos/{key}.{ext}?v={int(p.stat().st_mtime)}"
    return None

def credit_key(key):
    cf = DIR / "credits.json"
    if not key or not cf.exists():
        return None
    try:
        return json.loads(cf.read_text(encoding="utf-8")).get(key)
    except Exception:
        return None
