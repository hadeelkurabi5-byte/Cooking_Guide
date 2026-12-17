"""Chooses the MAIN ingredients of a recipe (shown flying around the photo)."""
import re

SKIP = ("هيل", "حوائج", "للتزيين", "للتقديم", "اختياري", "أداة", "للقلي", "لتتبيل", "لتغميس", "لدهن", "لتشويح", "للتتبيلة")
SEASON = ("ملح", "فلفل", "بهار", "كمون", "كزبرة جافة", "قرفة", "كاري", "ماء", "زيت غزير", "ثلج", "مكعبات ثلج")

def _group(name):
    m = re.search(r"\((ل[^)]*)\)", name)
    return m.group(1) if m else ""

def pick_main(ingredients, limit=6):
    """ingredients: objects with .name/.quantity/.unit. Round-robin across groups
    (e.g. dough / filling / sauce) so every part of the dish is represented."""
    keep = []
    for i in ingredients:
        n = i.name.strip()
        if i.unit and "أداة" in i.unit:
            continue
        if any(k in n for k in SKIP) or n.startswith(SEASON):
            continue
        keep.append(i)
    if len(keep) < 3:                       # tiny recipes: fall back to the first few
        keep = list(ingredients)[:4]
    groups = {}
    for i in keep:
        groups.setdefault(_group(i.name), []).append(i)
    out, queues = [], list(groups.values())
    while queues and len(out) < limit:
        for q in list(queues):
            if q and len(out) < limit:
                out.append(q.pop(0))
            if not q:
                queues.remove(q)
    order = {id(i): k for k, i in enumerate(ingredients)}
    return sorted(out, key=lambda i: order[id(i)])
