"""Rough nutrition estimate and a "rare ingredient" heuristic.

Calories are only ever an approximation: each known ingredient is matched by keyword and its
kilocalories per 100 g are applied to the (converted) weight of the quantity written in the recipe.
Unknown ingredients contribute nothing, so the figure is a sensible lower bound rather than a
made-up precision. The whole dish total scales with the number of servings (see services._build
and static/features.js)."""
from database import norm_ar

# grams for one unit (very rough cooking averages)
_UNIT_G = {
    "غرام": 1, "غ": 1, "g": 1, "غرامات": 1,
    "كغ": 1000, "كيلو": 1000, "كيلوغرام": 1000, "kg": 1000, "كيلو غرام": 1000,
    "مل": 1, "ملل": 1, "مليلتر": 1, "ml": 1,
    "لتر": 1000, "ل": 1000, "ليتر": 1000, "l": 1000,
    "كوب": 240, "كأس": 240, "كاسة": 240, "cup": 240,
    "ملعقة كبيرة": 15, "ملعقة": 15, "ملعقه": 15, "tbsp": 15,
    "ملعقة صغيرة": 5, "ملعقه صغيره": 5, "tsp": 5,
    "رشة": 1, "رشه": 1, "قطرة": 1, "drop": 1,
    "حبة": 100, "حبه": 100, "حبات": 100, "قطعة": 100, "قطعه": 100, "piece": 100,
    "رغيف": 90, "خبزة": 90, "فص": 4, "سن": 4, "عود": 3, "ورقة": 1, "ورقه": 1,
    "علبة": 300, "علبه": 300, "ظرف": 10, "مغلف": 10, "مقدار": 100, "كيس": 100,
}
DEFAULT_G = 100.0

# kilocalories per 100 g of the ingredient (keyword -> kcal)
_KCAL_100G = {
    "لحمة": 250, "لحم": 250, "دجاج": 165, "فروج": 165, "سلمون": 208, "سمك": 200, "تونة": 132,
    "جمبري": 99, "روبيان": 99, "قريدس": 99, "كبد": 135, "شاورما": 250, "كباب": 260, "بيض": 155,
    "حليب": 61, "لبنة": 150, "لبن": 61, "زبادي": 59, "روب": 59, "قشطة": 340, "قشده": 340,
    "جبنة": 300, "جبن": 300, "زبدة": 717, "سمن": 900, "مارجرين": 717, "موزاريلا": 300,
    "طحين": 364, "دقيق": 364, "سميد": 360, "أرز": 130, "رز": 130, "برغل": 342, "فريكة": 350,
    "مكرونة": 157, "معكرونة": 157, "شعيرية": 138, "كسكسي": 112, "خبز": 265, "توست": 265, "رقاق": 300,
    "نشا": 381, "بيكنج": 53, "خميرة": 105, "شوفان": 389,
    "سكر": 387, "عسل": 304, "دبس": 290, "شوكولا": 546, "شوكولاتة": 546, "كاكاو": 228,
    "مربى": 278, "حلاوة": 500, "فانيلا": 288, "جلاتين": 335,
    "مكسرات": 600, "لوز": 579, "جوز الهند": 660, "جوز": 654, "فستق": 560, "كاجو": 553, "بندق": 628,
    "سمسم": 573, "طحينة": 595, "زبيب": 299, "تمر": 282, "عجوة": 282,
    "بطاطا": 77, "بطاطس": 77, "بصل": 40, "ثوم": 149, "طماطم": 18, "بندورة": 18, "خيار": 15, "جزر": 41,
    "فلفل حلو": 31, "فلفل رومي": 31, "باذنجان": 25, "كوسة": 17, "كوسا": 17, "ملفوف": 25, "كرنب": 25,
    "سبانخ": 23, "خس": 15, "جرجير": 25, "بقدونس": 36, "كزبرة": 23, "نعنع": 70, "ريحان": 23,
    "ليمون": 29, "فجل": 16, "شمندر": 43, "بازلاء": 81, "ذرة": 86, "قرنبيط": 25, "بروكلي": 34,
    "مشروم": 22, "زيتون": 115, "بطيخ": 30, "تفاح": 52, "موز": 89, "برتقال": 47, "عنب": 69,
    "فراولة": 33, "مانجا": 60, "رمان": 83, "تين": 74, "مشمش": 48, "خوخ": 39,
    "عدس": 116, "حمص": 164, "فاصولياء": 127, "فاصوليا": 127, "فول": 110, "لوبيا": 127, "باقلاء": 88,
    "بهار": 251, "فلفل أسود": 251, "قرفة": 247, "كمون": 375, "كركم": 354, "زعفران": 310,
    "زنجبيل": 80, "هيل": 311, "قرنفل": 274, "جوزة الطيب": 525, "سماق": 240,
    "خل": 20, "صويا": 53, "مايونيز": 680, "كاتشب": 100, "مستردة": 66, "مرق": 10,
    "ماء": 0, "شاي": 1, "قهوة": 2, "عصير": 45, "زيت": 884,
}

# ingredients that are hard to find in a normal pantry
_RARE = {
    "زعفران", "كمأة", "كاماه", "ترافل", "كافيار", "استاكوزا", "لانغوستين", "محار", "أويستر",
    "سلمون", "سالمون", "بارميزان", "موزاريلا طازجة", "باسترما", "بريسكيت", "بيكون", "تشوريزو",
    "واسابي", "ميسو", "نوري", "أعشاب بحرية", "ريحان طازج", "زعتر طازج", "ليمونادة", "كاري",
}

# normalise once at import; longest keyword first so "زيتون" beats "زيت" and "فلفل حلو" beats "فلفل"
_KC = sorted(((norm_ar(k), v) for k, v in _KCAL_100G.items()), key=lambda kv: -len(kv[0]))
_RARE_N = [norm_ar(k) for k in _RARE]
_UNIT = sorted(((norm_ar(k), v) for k, v in _UNIT_G.items()), key=lambda kv: -len(kv[0]))


def _grams(quantity, unit):
    u = norm_ar(unit).strip()
    factor = next((v for k, v in _UNIT if k and k in u), None)
    return max(0.0, float(quantity or 0)) * (factor if factor is not None else DEFAULT_G)


def _kcal_100(name):
    n = norm_ar(name)
    for k, v in _KC:
        if k in n:
            return v
    return 0


def _is_rare(name):
    n = norm_ar(name)
    return any(k in n for k in _RARE_N)


def estimate(ingredients):
    """iterable of ingredients (dicts / D objects with name, quantity, unit).
    Returns {'total': kcal for the whole dish as written, 'rare_count': number of rare ingredients}."""
    total, rare = 0.0, 0
    for i in ingredients:
        name = i["name"] if isinstance(i, dict) else getattr(i, "name", "")
        if not str(name or "").strip():
            continue
        qty = i["quantity"] if isinstance(i, dict) else getattr(i, "quantity", 0)
        unit = i["unit"] if isinstance(i, dict) else getattr(i, "unit", "")
        if _is_rare(name):
            rare += 1
        k = _kcal_100(name)
        if k:
            total += k * _grams(qty, unit) / 100.0
    return {"total": int(round(total)), "rare_count": rare}


def has_rare(ingredients):
    return estimate(ingredients)["rare_count"] > 0
