"""Downloads a real photo for every built-in recipe from Wikimedia Commons (free licences).
Run once with internet:  python fetch_photos.py          (add --force to re-download)
Photos are saved to app/static/photos/<key>.jpg and credits to credits.json (shown on the site)."""
import json, re, sys, time, urllib.error, urllib.parse, urllib.request
from pathlib import Path
from photos import PHOTOS, DIR

API = "https://commons.wikimedia.org/w/api.php"
UA = "CookingGuideUniversityProject/1.1 (educational, non-commercial; python-urllib)"
BAD = re.compile(r"(map|logo|icon|flag|diagram|chart|poster|menu|restaurant|street|market|stall|shop|package|bottle|label|stamp|painting|drawing)", re.I)
OKLIC = re.compile(r"(CC|public domain|PD)", re.I)

def get(url, tries=3):
    last = None
    for k in range(tries):                      # retry on rate-limit / temporary errors
        try:
            return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=25)
        except urllib.error.HTTPError as e:
            last = e
            if e.code not in (429, 500, 502, 503, 504): break
        except Exception as e:
            last = e
        time.sleep(2 * (k + 1))
    raise last

# extra search words tried after the ones in photos.py
EXTRA = {
 "salmon": ["grilled salmon", "salmon dill"], "dynamite-shrimp": ["shrimp tempura", "crispy shrimp", "prawns fried"],
 "sayadieh": ["fish rice brown", "rice with fish"], "seafood-tagine": ["seafood stew", "mixed seafood", "seafood casserole"],
 "macaroni-bechamel": ["pasta gratin", "baked ziti", "macaroni cheese baked"], "chicken-mushroom": ["chicken with mushrooms", "chicken breast cream sauce"],
 "mansaf": ["mansaf jordan", "lamb rice yogurt"], "kabsa": ["kabsa rice", "majboos", "machboos"], "mahshi": ["kousa mahshi", "stuffed courgette"],
 "maqluba": ["maqlooba", "upside down rice"], "kibbeh": ["kibbe", "kubba"], "baba-ghanoush": ["baba ganoush", "eggplant dip"],
 "sambousek": ["sambousek", "samosa"], "strawberry-banana-smoothie": ["smoothie strawberry", "banana strawberry smoothie"],
 "lemonade-mint": ["lemonade", "limonana"], "mango-smoothie": ["mango lassi", "mango drink"], "watermelon-mojito": ["watermelon drink", "watermelon juice"],
 "carrot-orange-juice": ["carrot juice", "orange carrot drink"], "spinach-fatayer": ["spinach triangles", "fatayer pastry"],
 "lahm-bi-ajeen": ["lahm ajeen", "meat pie levantine"], "simit": ["simit bread", "turkish bagel"], "burger": ["hamburger"], "croissant": ["croissants"],
}

def pick(pages):
    for pg in pages:
        ii = (pg.get("imageinfo") or [{}])[0]
        md = ii.get("extmetadata", {})
        lic = md.get("LicenseShortName", {}).get("value", "")
        w, h = ii.get("width", 0), ii.get("height", 1)
        if ii.get("mime") != "image/jpeg" or w < 700 or not (0.6 <= w / h <= 2.6): continue
        if BAD.search(pg["title"]) or not OKLIC.search(lic): continue
        author = re.sub(r"<[^>]+>", "", md.get("Artist", {}).get("value", "")).strip()[:80]
        return {"file": pg["title"], "url": ii.get("thumburl") or ii["url"], "page": ii.get("descriptionurl", ""),
                "author": author or "Wikimedia Commons", "license": lic}
    return None

def search(q):
    """Commons full-text search."""
    p = {"action": "query", "format": "json", "generator": "search", "gsrsearch": f"{q} filetype:bitmap",
         "gsrnamespace": 6, "gsrlimit": 25, "prop": "imageinfo", "iiprop": "url|size|mime|extmetadata", "iiurlwidth": 1280}
    data = json.load(get(API + "?" + urllib.parse.urlencode(p)))
    return pick(sorted(data.get("query", {}).get("pages", {}).values(), key=lambda x: x.get("index", 999)))

# English Wikipedia articles whose lead photo is the dish itself (most accurate source)
WIKI = {
 "salmon": ["Salmon as food", "Baked salmon"], "dynamite-shrimp": ["Bang bang shrimp", "Shrimp and prawn as food"], "maki-sushi": ["Makizushi", "Sushi"],
 "sayadieh": ["Sayadieh"], "seafood-tagine": ["Tajine", "Seafood"], "macaroni-bechamel": ["Macaroni bechamel", "Pastitsio"], "chicken-mushroom": ["Chicken breast"],
 "fettuccine-alfredo": ["Fettuccine Alfredo"], "margherita": ["Pizza Margherita"], "burger": ["Hamburger", "Cheeseburger"], "mansaf": ["Mansaf"],
 "kabsa": ["Kabsa"], "mahshi": ["Mahshi", "Dolma"], "maqluba": ["Maqluba"], "kibbeh": ["Kibbeh"], "hummus": ["Hummus"], "tabbouleh": ["Tabbouleh"],
 "baba-ghanoush": ["Baba ghanoush", "Mutabbal"], "sambousek": ["Sambusa", "Samosa"], "falafel": ["Falafel"], "strawberry-banana-smoothie": ["Smoothie"],
 "lemonade-mint": ["Lemonade"], "mango-smoothie": ["Lassi", "Smoothie"], "watermelon-mojito": ["Mojito", "Watermelon"], "carrot-orange-juice": ["Carrot juice"],
 "croissant": ["Croissant"], "spinach-fatayer": ["Fatayer"], "italian-pizza": ["Pizza"], "lahm-bi-ajeen": ["Sfiha", "Lahmacun"], "simit": ["Simit"],
 "kunafa": ["Kunafa"], "basbousa": ["Basbousa"], "cheesecake": ["Cheesecake"], "om-ali": ["Umm Ali"], "muhallabia": ["Muhallebi"],
}

def wiki_lead(title):
    """Lead image of an English Wikipedia article, license-checked through Commons."""
    p = {"action": "query", "format": "json", "prop": "pageimages", "piprop": "name", "redirects": 1, "titles": title}
    pages = json.load(get("https://en.wikipedia.org/w/api.php?" + urllib.parse.urlencode(p))).get("query", {}).get("pages", {})
    name = next((pg.get("pageimage") for pg in pages.values() if pg.get("pageimage")), None)
    if not name:
        return None
    p = {"action": "query", "format": "json", "titles": "File:" + name, "prop": "imageinfo", "iiprop": "url|size|mime|extmetadata", "iiurlwidth": 1280}
    return pick(json.load(get(API + "?" + urllib.parse.urlencode(p))).get("query", {}).get("pages", {}).values())

def openverse(q):
    """Openverse (CC-licensed images from Flickr and others) as a last resort."""
    p = {"q": q, "page_size": 20, "license_type": "all-cc", "extension": "jpg"}
    res = json.load(get("https://api.openverse.org/v1/images/?" + urllib.parse.urlencode(p))).get("results", [])
    for r in res:
        w, h = r.get("width") or 0, r.get("height") or 0
        if w and (w < 700 or not (0.6 <= w / max(h, 1) <= 2.6)): continue
        if BAD.search(r.get("title") or ""): continue
        lic = f"CC {str(r.get('license', '')).upper()} {r.get('license_version', '')}".strip()
        return {"file": r.get("title") or q, "url": r["url"], "page": r.get("foreign_landing_url", ""),
                "author": (r.get("creator") or "Unknown")[:80], "license": lic}
    return None

def has_photo(key):
    return any((DIR / f"{key}.{e}").exists() for e in ("jpg", "jpeg", "png", "webp"))

def status():
    ok = [(k, en) for f, k, en, q in PHOTOS if has_photo(k)]
    no = [(k, en) for f, k, en, q in PHOTOS if not has_photo(k)]
    print(f"\nPhotos found: {len(ok)} / {len(PHOTOS)}")
    if no:
        print("\nMISSING (save your own image as app/static/photos/<name>.jpg):")
        for k, en in no: print(f"  {k}.jpg   <- {en}")
    else:
        print("All recipes have photos.")

def main():
    if "--status" in sys.argv:
        status(); return
    force = "--force" in sys.argv
    try:
        get(API + "?action=query&format=json&meta=siteinfo", tries=1)
    except Exception as e:
        print(f"Cannot reach Wikimedia Commons ({e}). Check your internet and run again."); status(); return
    DIR.mkdir(parents=True, exist_ok=True)
    cf = DIR / "credits.json"
    credits = json.loads(cf.read_text(encoding="utf-8")) if cf.exists() else {}
    missing = []
    for frag, key, en, queries in PHOTOS:
        dest = DIR / f"{key}.jpg"
        if not force and has_photo(key):
            print(f"= {key}: exists"); continue
        hit = None
        attempts = [(wiki_lead, t) for t in WIKI.get(key, [])] + [(search, q) for q in queries + EXTRA.get(key, [])] \
                   + [(openverse, q) for q in (queries + EXTRA.get(key, []))[:2]]
        for fn, arg in attempts:
            try:
                hit = fn(arg)
            except Exception as e:
                print(f"  ! {key} [{fn.__name__}: {arg}]: {e}")
            if hit: break
            time.sleep(0.4)
        if not hit:
            missing.append(key); print(f"x {key}: no suitable photo found"); continue
        try:
            dest.write_bytes(get(hit["url"]).read())
        except Exception as e:
            missing.append(key); print(f"x {key}: download failed ({e})"); continue
        credits[key] = {"author": hit["author"], "license": hit["license"], "url": hit["page"]}
        cf.write_text(json.dumps(credits, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"+ {key}  <-  {hit['file']}  [{hit['license']}]")
        time.sleep(0.6)
    status()

if __name__ == "__main__":
    main()
