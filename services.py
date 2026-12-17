"""Business logic: reads recipes from SQLite, builds the objects used by the templates,
searches, and creates / edits / deletes recipes (writes are reachable by the admin and by
signed-in users for their own recipes, see app.py)."""
import json
import re
import unicodedata
from collections import defaultdict
from datetime import datetime

import nutrition
import photos
from database import norm_ar, seed
from mainings import pick_main
from recipes_data import RECIPES
from recipes_en import EN, UNIT_EN


def _now():
    return datetime.now().isoformat(timespec="seconds")


YT_RE = re.compile(r"(?:youtu\.be/|youtube\.com/(?:watch\?v=|embed/|shorts/|v/|live/))([A-Za-z0-9_-]{11})")


def youtube_id(url):
    """The 11-character video id from any common YouTube link, or '' when the link is not a YouTube one."""
    m = YT_RE.search(str(url or ""))
    return m.group(1) if m else ""


DIFFICULTIES = ("easy", "medium", "hard")


def _youtube(value):
    """A YouTube video id from a full link, or the raw id when the admin pasted it as is."""
    v = str(value or "").strip()
    if re.fullmatch(r"[A-Za-z0-9_-]{11}", v):
        return v
    return youtube_id(v)


def _difficulty(value):
    v = str(value or "").strip().lower()
    return v if v in DIFFICULTIES else ""


class D(dict):
    """dict whose keys can also be read as attributes (r.title) — convenient inside Jinja templates."""
    def __getattr__(self, key):
        try:
            return self[key]
        except KeyError:
            raise AttributeError(key)


# ------------------------------------------------------------------ reading
def _build(row, cat, ing_rows):
    builtin, edited = bool(row["is_builtin"]), bool(row["edited"])
    key = row["photo_key"] if builtin else None
    en = EN.get(key) if (key and not edited) else None             # English text is dropped once an admin edits the Arabic
    if en and len(en["i"]) != len(ing_rows):
        en = None
    ings = [D(name=i["name"], quantity=i["quantity"], unit=i["unit"], position=i["position"],
              name_en=en["i"][k] if en else "", unit_en=UNIT_EN.get(i["unit"], "") if en else "")
            for k, i in enumerate(ing_rows)]
    steps = [s.strip() for s in row["steps"].splitlines() if s.strip()]
    en_steps = en["t"] if en and len(en["t"]) == len(steps) else [""] * len(steps)
    nut = nutrition.estimate(ings)                                  # rough kcal + rare-ingredient count
    kcal_total = row["calories"] if row["calories"] else nut["total"]
    yt = row["youtube"]
    return D(
        id=row["id"], title=row["title"], summary=row["summary"], image_url=row["image_url"], photo_key=key,
        base_servings=row["base_servings"], prep_minutes=row["prep_minutes"], cook_minutes=row["cook_minutes"],
        oven_temp_c=row["oven_temp_c"], steps=row["steps"], is_builtin=builtin, edited=edited, category=cat,
        owner_id=row["owner_id"], created_at=row["created_at"],
        youtube=yt, youtube_url=f"https://www.youtube.com/watch?v={yt}" if yt else "",
        youtube_embed=f"https://www.youtube.com/embed/{yt}" if yt else "",
        difficulty=row["difficulty"], status=row["status"] or "approved",
        calories=kcal_total, kcal_total=kcal_total, kcal_serving=round(kcal_total / max(1, row["base_servings"])),
        calories_manual=bool(row["calories"]), rare_count=nut["rare_count"], has_rare=nut["rare_count"] > 0,
        title_en=photos.title_en_key(key) if (key and not edited) else "",
        summary_en=en["s"] if en else "",
        # priority: photo uploaded by the admin > downloaded real photo > generated drawing
        cover=row["image_url"] or (photos.photo_url_key(key) if key else None) or f"/art/{row['id']}.svg",
        credit=None if row["image_url"] else (photos.credit_key(key) if key else None),
        step_list=steps, step_pairs=list(zip(steps, en_steps)),
        ingredients=ings, main_ingredients=pick_main(ings),
    )


def list_recipes(conn, category_slug=None, include_unapproved=False):
    """All recipes newest first. Recipes a user submitted stay hidden (status 'pending'/'rejected')
    until the administrator approves them — pass include_unapproved=True for the admin dashboard."""
    cats = {r["id"]: D(r) for r in conn.execute("SELECT * FROM categories")}
    by_recipe = defaultdict(list)
    for i in conn.execute("SELECT * FROM ingredients ORDER BY recipe_id, position, id"):
        by_recipe[i["recipe_id"]].append(i)
    out = []
    for r in conn.execute("SELECT * FROM recipes ORDER BY id DESC"):
        if not include_unapproved and (r["status"] or "approved") != "approved":
            continue
        cat = cats[r["category_id"]]
        if category_slug and cat["slug"] != category_slug:
            continue
        out.append(_build(r, cat, by_recipe[r["id"]]))
    _decorate(conn, out)
    return out


def _decorate(conn, recipes):
    """Adds the rating summary (average + number of reviews) and the author's display name to recipes,
    each with a single query so a listing stays cheap."""
    ratings = {row["recipe_id"]: row for row in
               conn.execute("SELECT recipe_id, AVG(rating) AS a, COUNT(*) AS c FROM reviews GROUP BY recipe_id")}
    owners = {row["id"]: (row["display_name"] or row["username"]) for row in
              conn.execute("SELECT id, display_name, username FROM users")}
    for r in recipes:
        agg = ratings.get(r.id)
        r["rating_avg"] = round(agg["a"], 1) if agg else 0
        r["rating_count"] = agg["c"] if agg else 0
        r["owner_name"] = owners.get(r.owner_id, "") if r.owner_id else ""
    return recipes


def get_recipe(conn, rid):
    r = conn.execute("SELECT * FROM recipes WHERE id = ?", (rid,)).fetchone()
    if r is None:
        return None
    cat = D(conn.execute("SELECT * FROM categories WHERE id = ?", (r["category_id"],)).fetchone())
    ings = conn.execute("SELECT * FROM ingredients WHERE recipe_id = ? ORDER BY position, id", (rid,)).fetchall()
    return _decorate(conn, [_build(r, cat, ings)])[0]


def categories(conn, recipes=None):
    """Categories, each carrying its recipes (used for counts and cover images)."""
    recipes = recipes if recipes is not None else list_recipes(conn)
    out = []
    for r in conn.execute("SELECT * FROM categories ORDER BY id"):
        c = D(r)
        c["recipes"] = [x for x in recipes if x.category.id == c.id]
        out.append(c)
    return out


def related(recipes, r, n=3):
    same = [x for x in recipes if x.category.id == r.category.id and x.id != r.id]
    return same[:n]


# ------------------------------------------------------------------ categories (admin)
def _slugify(text, fallback="section"):
    """A URL-friendly slug from an English name, or a transliteration-free fallback for Arabic-only names."""
    s = unicodedata.normalize("NFKD", str(text or "")).encode("ascii", "ignore").decode("ascii").lower()
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return s or fallback


def create_category(conn, name_ar, name_en, icon):
    """Adds a new category. Returns its id. Raises ValueError when the input is not valid."""
    name_ar, name_en, icon = (name_ar or "").strip(), (name_en or "").strip(), (icon or "").strip()
    if not name_ar or len(name_ar) > 60 or len(name_en) > 60:
        raise ValueError("أدخل اسم الصنف بالعربية")
    if conn.execute("SELECT 1 FROM categories WHERE name_ar = ? OR (name_en <> '' AND lower(name_en) = lower(?))",
                    (name_ar, name_en)).fetchone():
        raise ValueError("هذا الصنف موجود بالفعل")
    base = _slugify(name_en or name_ar, "category")
    slug, n = base, 1
    while conn.execute("SELECT 1 FROM categories WHERE slug = ?", (slug,)).fetchone():
        n += 1
        slug = f"{base}-{n}"
    cid = conn.execute("INSERT INTO categories(slug, name_ar, name_en, icon, is_builtin) VALUES (?,?,?,?,0)",
                       (slug, name_ar, name_en or name_ar, icon or "🍽")).lastrowid
    conn.commit()
    return cid


def delete_category(conn, cid):
    """Deletes a user-created category. Built-in categories and non-empty ones are protected.
    Returns (ok, reason): ('builtin' | 'not_empty' | 'missing') when it cannot be removed."""
    row = conn.execute("SELECT is_builtin FROM categories WHERE id = ?", (cid,)).fetchone()
    if row is None:
        return False, "missing"
    if row["is_builtin"]:
        return False, "builtin"
    if conn.execute("SELECT 1 FROM recipes WHERE category_id = ? LIMIT 1", (cid,)).fetchone():
        return False, "not_empty"
    conn.execute("DELETE FROM categories WHERE id = ?", (cid,))
    conn.commit()
    return True, ""


def recipe_owner(conn, rid):
    """The owner_id of a recipe, or None when it does not exist. Used to authorise edit/delete."""
    row = conn.execute("SELECT owner_id FROM recipes WHERE id = ?", (rid,)).fetchone()
    return row["owner_id"] if row else None


def stats(recipes, cats):
    mins = [x.prep_minutes + x.cook_minutes for x in recipes]
    return {"recipes": len(recipes), "categories": len(cats), "avg": round(sum(mins) / len(mins)) if mins else 0,
            "photos": sum(1 for x in recipes if not x.cover.startswith("/art/"))}


def card(r):
    return {"id": r.id, "title": r.title, "title_en": r.title_en, "summary": r.summary, "image": r.cover,
            "icon": r.category.icon, "category": r.category.name_ar, "category_en": r.category.name_en,
            "minutes": r.prep_minutes + r.cook_minutes, "prep": r.prep_minutes, "cook": r.cook_minutes,
            "servings": r.base_servings, "url": f"/recipe/{r.id}",
            "builtin": bool(r.is_builtin), "owner_id": r.owner_id,
            "difficulty": r.difficulty, "kcal_total": r.kcal_total, "kcal_serving": r.kcal_serving,
            "has_rare": bool(r.has_rare), "rare_count": r.rare_count, "youtube": r.youtube, "status": r.status,
            "created_at": r.created_at,
            "rating_avg": r.get("rating_avg", 0), "rating_count": r.get("rating_count", 0)}


def full(r):
    d = card(r)
    d["ingredients"] = [{"name": i.name, "name_en": i.name_en, "quantity": i.quantity, "unit": i.unit, "unit_en": i.unit_en}
                        for i in r.ingredients]
    return d


def raw(conn, rid):
    """The editable (Arabic) content of a recipe, for the admin edit form."""
    r = conn.execute("SELECT * FROM recipes WHERE id = ?", (rid,)).fetchone()
    if r is None:
        return None
    ings = conn.execute("SELECT name, quantity, unit FROM ingredients WHERE recipe_id = ? ORDER BY position, id", (rid,)).fetchall()
    return {"id": r["id"], "title": r["title"], "summary": r["summary"], "category_id": r["category_id"],
            "base_servings": r["base_servings"], "prep_minutes": r["prep_minutes"], "cook_minutes": r["cook_minutes"],
            "oven_temp_c": r["oven_temp_c"], "steps": r["steps"], "image_url": r["image_url"],
            "youtube": r["youtube"], "difficulty": r["difficulty"], "calories": r["calories"], "status": r["status"],
            "is_builtin": bool(r["is_builtin"]), "edited": bool(r["edited"]), "owner_id": r["owner_id"],
            "ingredients": [{"name": i["name"], "quantity": i["quantity"], "unit": i["unit"]} for i in ings]}


# ------------------------------------------------------------------ searching
def _like(term):
    esc = term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{esc}%"


def search(conn, q, category_slug=None):
    """Search in the database. Arabic text is matched with SQL (norm() ignores أ/ا, ة/ه, diacritics);
    English text lives in the translation tables, so it is matched on the loaded recipes."""
    views = list_recipes(conn, category_slug)
    q = (q or "").strip()[:80]
    if not q:
        return views
    like = _like(norm_ar(q))
    sql = """SELECT DISTINCT r.id FROM recipes r
             JOIN categories c ON c.id = r.category_id
             LEFT JOIN ingredients i ON i.recipe_id = r.id
             WHERE norm(r.title)   LIKE ? ESCAPE '\\' OR norm(r.summary) LIKE ? ESCAPE '\\'
                OR norm(i.name)    LIKE ? ESCAPE '\\' OR norm(c.name_ar)  LIKE ? ESCAPE '\\'
                OR lower(c.name_en) LIKE ? ESCAPE '\\'"""
    ids = {row[0] for row in conn.execute(sql, [like] * 5)}
    ql = q.lower()
    for v in views:
        hay = " ".join([v.title_en, v.summary_en] + [i.name_en for i in v.ingredients]).lower()
        if ql in hay:
            ids.add(v.id)
    return [v for v in views if v.id in ids]


# ------------------------------------------------------------------ writing (admin)
def _int(value, lo, hi, required=True):
    if value in (None, ""):
        if required:
            raise ValueError("تحقّق من الحقول المطلوبة")
        return None
    try:
        n = int(value)
    except (TypeError, ValueError):
        raise ValueError("تحقّق من الحقول المطلوبة")
    if not lo <= n <= hi:
        raise ValueError("تحقّق من الحقول المطلوبة")
    return n


def _parse(conn, form):
    title = (form.get("title") or "").strip()
    steps = "\n".join(s.strip() for s in (form.get("steps") or "").splitlines() if s.strip())
    summary = (form.get("summary") or "").strip()
    if not title or len(title) > 160 or len(summary) > 300 or not steps:
        raise ValueError("تحقّق من الحقول المطلوبة")
    cat_id = _int(form.get("category_id"), 1, 10**9)
    if conn.execute("SELECT 1 FROM categories WHERE id = ?", (cat_id,)).fetchone() is None:
        raise ValueError("التصنيف غير موجود")
    try:
        items = json.loads(form.get("ingredients") or "[]")
        ings = [(str(x["name"]).strip()[:120], float(x.get("quantity") or 0), str(x.get("unit", "")).strip()[:40]) for x in items]
        assert ings and all(n and q >= 0 for n, q, _ in ings)
    except Exception:
        raise ValueError("قائمة المقادير غير صالحة")
    return dict(title=title, summary=summary, steps=steps, cat=cat_id,
                servings=_int(form.get("base_servings") or 4, 1, 50), prep=_int(form.get("prep_minutes"), 0, 1440),
                cook=_int(form.get("cook_minutes"), 0, 1440), temp=_int(form.get("oven_temp_c"), 50, 300, required=False),
                yt=_youtube(form.get("youtube")), dif=_difficulty(form.get("difficulty")),
                kcal=_int(form.get("calories"), 0, 100000, required=False), ings=ings)


def create_recipe(conn, form, image_url="", owner_id=None, status="approved"):
    f = _parse(conn, form)
    rid = conn.execute(
        "INSERT INTO recipes(title, summary, image_url, base_servings, prep_minutes, cook_minutes, oven_temp_c, steps,"
        " category_id, is_builtin, owner_id, created_at, youtube, difficulty, calories, status)"
        " VALUES (?,?,?,?,?,?,?,?,?,0,?,?,?,?,?,?)",
        (f["title"], f["summary"], image_url, f["servings"], f["prep"], f["cook"], f["temp"], f["steps"], f["cat"],
         owner_id, _now(), f["yt"], f["dif"], f["kcal"], status)).lastrowid
    conn.executemany("INSERT INTO ingredients(recipe_id, position, name, quantity, unit) VALUES (?,?,?,?,?)",
                     [(rid, k, n, q, u) for k, (n, q, u) in enumerate(f["ings"])])
    conn.commit()
    return rid


def update_recipe(conn, rid, form, image_url=None, remove_image=False):
    """Edits a recipe. Returns the previous image_url (so the caller can delete the old file) or None if not found.
    Editing a built-in recipe marks it as edited, so the seed never overwrites the admin's version."""
    row = conn.execute("SELECT image_url FROM recipes WHERE id = ?", (rid,)).fetchone()
    if row is None:
        return None
    f = _parse(conn, form)
    new_img, old = row["image_url"], ""
    if image_url:
        new_img, old = image_url, row["image_url"]
    elif remove_image:
        new_img, old = "", row["image_url"]
    conn.execute("UPDATE recipes SET title=?, summary=?, image_url=?, base_servings=?, prep_minutes=?, cook_minutes=?, oven_temp_c=?,"
                 " steps=?, category_id=?, youtube=?, difficulty=?, calories=?,"
                 " edited = CASE WHEN is_builtin = 1 THEN 1 ELSE edited END WHERE id=?",
                 (f["title"], f["summary"], new_img, f["servings"], f["prep"], f["cook"], f["temp"], f["steps"], f["cat"],
                  f["yt"], f["dif"], f["kcal"], rid))
    conn.execute("DELETE FROM ingredients WHERE recipe_id = ?", (rid,))
    conn.executemany("INSERT INTO ingredients(recipe_id, position, name, quantity, unit) VALUES (?,?,?,?,?)",
                     [(rid, k, n, q, u) for k, (n, q, u) in enumerate(f["ings"])])
    conn.commit()
    return old


def set_image(conn, rid, image_url):
    """Changes only the photo ('' = back to the default photo / drawing). Returns the previous uploaded image or None."""
    row = conn.execute("SELECT image_url FROM recipes WHERE id = ?", (rid,)).fetchone()
    if row is None:
        return None
    conn.execute("UPDATE recipes SET image_url = ? WHERE id = ?", (image_url, rid))
    conn.commit()
    return row["image_url"]


def reset_recipe(conn, rid):
    """Restores an edited built-in recipe to its original text (and drops the uploaded photo). Returns old image or None."""
    row = conn.execute("SELECT image_url, is_builtin, edited FROM recipes WHERE id = ?", (rid,)).fetchone()
    if row is None or not row["is_builtin"] or not row["edited"]:
        return None
    conn.execute("UPDATE recipes SET edited = 0, image_url = '' WHERE id = ?", (rid,))
    seed(conn)                                                      # re-applies the original text and ingredients
    return row["image_url"]


def delete_recipe(conn, rid):
    """Deletes any recipe. A deleted built-in recipe is remembered so it is not re-created at the next start.
    Returns the uploaded image_url (maybe ''), or None if the recipe does not exist."""
    row = conn.execute("SELECT image_url, is_builtin, photo_key FROM recipes WHERE id = ?", (rid,)).fetchone()
    if row is None:
        return None
    if row["is_builtin"] and row["photo_key"]:
        conn.execute("INSERT OR IGNORE INTO suppressed_seed(photo_key) VALUES (?)", (row["photo_key"],))
    conn.execute("DELETE FROM recipes WHERE id = ?", (rid,))        # ingredients go with it (ON DELETE CASCADE)
    conn.commit()
    return row["image_url"] or ""


def deleted_builtins(conn):
    keys = {r[0] for r in conn.execute("SELECT photo_key FROM suppressed_seed")}
    out = []
    for d in RECIPES:
        k = photos.find(d["title"])[0]
        if k in keys:
            out.append({"key": k, "title": d["title"], "title_en": photos.title_en_key(k)})
    return out


def restore_builtin(conn, key):
    cur = conn.execute("DELETE FROM suppressed_seed WHERE photo_key = ?", (key,))
    conn.commit()
    if cur.rowcount:
        seed(conn)
    return bool(cur.rowcount)


# ------------------------------------------------------------------ reviews (ratings + comments)
def _review_row(row, uid=None):
    return D(id=row["id"], user_id=row["user_id"], rating=row["rating"], comment=row["comment"],
             created_at=row["created_at"], updated_at=row["updated_at"] or row["created_at"],
             name=row["display_name"] or row["email"] or row["username"], avatar=row["avatar"],
             mine=uid is not None and row["user_id"] == uid)


def reviews(conn, rid, uid=None):
    """All reviews of a recipe, newest first, each flagged with `mine` for the current account."""
    rows = conn.execute("""SELECT rv.id, rv.user_id, rv.rating, rv.comment, rv.created_at, rv.updated_at,
                                  u.email, u.username, u.display_name, u.avatar
                           FROM reviews rv JOIN users u ON u.id = rv.user_id
                           WHERE rv.recipe_id = ? ORDER BY rv.updated_at DESC, rv.id DESC""", (rid,))
    return [_review_row(row, uid) for row in rows]


def review_summary(conn, rid):
    row = conn.execute("SELECT AVG(rating) AS a, COUNT(*) AS c FROM reviews WHERE recipe_id = ?", (rid,)).fetchone()
    return {"avg": round(row["a"], 1) if row["a"] else 0, "count": row["c"] or 0}


def save_review(conn, rid, uid, rating, comment):
    """Creates or updates the account's review of a recipe. Returns False when the recipe is missing."""
    if conn.execute("SELECT 1 FROM recipes WHERE id = ?", (rid,)).fetchone() is None:
        return False
    now = _now()
    conn.execute("""INSERT INTO reviews(recipe_id, user_id, rating, comment, created_at, updated_at)
                    VALUES (?,?,?,?,?,?)
                    ON CONFLICT(recipe_id, user_id) DO UPDATE SET rating = excluded.rating,
                        comment = excluded.comment, updated_at = excluded.updated_at""",
                 (rid, uid, rating, comment, now, now))
    conn.commit()
    return True


def delete_review(conn, rid, uid):
    """Removes the account's own review. Returns False when there was nothing to delete."""
    cur = conn.execute("DELETE FROM reviews WHERE recipe_id = ? AND user_id = ?", (rid, uid))
    conn.commit()
    return bool(cur.rowcount)


def delete_review_by_id(conn, review_id):
    """Admin: removes any review. Returns its recipe id, or None when it does not exist."""
    row = conn.execute("SELECT recipe_id FROM reviews WHERE id = ?", (review_id,)).fetchone()
    if row is None:
        return None
    conn.execute("DELETE FROM reviews WHERE id = ?", (review_id,))
    conn.commit()
    return row["recipe_id"]


# ------------------------------------------------------------------ profiles
def profile(conn, uid):
    """Everything the profile page needs: the account, its recipes, and its counters."""
    row = conn.execute("SELECT * FROM users WHERE id = ?", (uid,)).fetchone()
    if row is None:
        return None
    own = [r for r in list_recipes(conn) if r.owner_id == uid]
    fav = conn.execute("SELECT COUNT(*) AS c FROM favorites WHERE user_id = ?", (uid,)).fetchone()["c"]
    rev = conn.execute("SELECT COUNT(*) AS c FROM reviews WHERE user_id = ?", (uid,)).fetchone()["c"]
    return D(id=row["id"], name=row["display_name"] or row["email"] or row["username"],
             display_name=row["display_name"] or "", email=row["email"], username=row["username"],
             bio=row["bio"] or "", avatar=row["avatar"] or "", photo=row["photo"] or "", role=row["role"],
             created_at=row["created_at"] or "", recipes=own, fav_count=fav, review_count=rev)


def set_profile(conn, uid, display_name, bio, avatar, photo=None):
    """Updates the account's profile. `photo` is the uploaded image path, or None to leave it unchanged."""
    bio = (bio or "").strip()[:80]                                   # the blurb is capped at 80 characters
    if photo is None:
        conn.execute("UPDATE users SET display_name = ?, bio = ?, avatar = ? WHERE id = ?",
                     (display_name or None, bio, avatar or "", uid))
    else:
        conn.execute("UPDATE users SET display_name = ?, bio = ?, avatar = ?, photo = ? WHERE id = ?",
                     (display_name or None, bio, avatar or "", photo, uid))
    conn.commit()


def profile_photo(conn, uid):
    """The account's current uploaded photo path ('' when it has none) — used to delete the old file."""
    row = conn.execute("SELECT photo FROM users WHERE id = ?", (uid,)).fetchone()
    return row["photo"] if row else None


def account(conn, uid):
    """The sign-in details of one account (e-mail and username), for the account editor."""
    row = conn.execute("SELECT email, username, role FROM users WHERE id = ?", (uid,)).fetchone()
    return D(email=row["email"] or "", username=row["username"] or "", role=row["role"]) if row else None


def taken(conn, uid, value):
    """True when another account already uses this e-mail or username."""
    row = conn.execute("SELECT id FROM users WHERE (lower(email) = ? OR lower(username) = ?) AND id <> ?",
                       (value.lower(), value.lower(), uid)).fetchone()
    return row is not None


def set_account(conn, uid, email, username, password_hash=None):
    """Changes the sign-in details. `password_hash` is None to keep the current password."""
    if password_hash is None:
        conn.execute("UPDATE users SET email = ?, username = ? WHERE id = ?", (email, username, uid))
    else:
        conn.execute("UPDATE users SET email = ?, username = ?, password_hash = ? WHERE id = ?",
                     (email, username, password_hash, uid))
    conn.commit()


# ------------------------------------------------------------------ notifications
def notify(conn, user_id, kind, text, link=""):
    """Adds a notification for one account. Does nothing when there is no recipient."""
    if not user_id:
        return
    conn.execute("INSERT INTO notifications(user_id, kind, text, link, is_read, created_at) VALUES (?,?,?,?,0,?)",
                 (user_id, kind, text, link, _now()))
    conn.commit()


def admins(conn):
    return [r["id"] for r in conn.execute("SELECT id FROM users WHERE role = 'admin'")]


def notifications(conn, uid, limit=30):
    """The account's latest notifications, newest first."""
    rows = conn.execute("SELECT * FROM notifications WHERE user_id = ? ORDER BY id DESC LIMIT ?", (uid, limit))
    return [D(id=r["id"], kind=r["kind"], text=r["text"], link=r["link"],
              is_read=bool(r["is_read"]), created_at=r["created_at"]) for r in rows]


def unread_count(conn, uid):
    return conn.execute("SELECT COUNT(*) AS c FROM notifications WHERE user_id = ? AND is_read = 0", (uid,)).fetchone()["c"]


def mark_notifications_read(conn, uid, nid=None):
    if nid:
        conn.execute("UPDATE notifications SET is_read = 1 WHERE user_id = ? AND id = ?", (uid, nid))
    else:
        conn.execute("UPDATE notifications SET is_read = 1 WHERE user_id = ?", (uid,))
    conn.commit()


# ------------------------------------------------------------------ approval (user-submitted recipes)
def set_status(conn, rid, status):
    """Approves ('approved') or rejects ('rejected') a recipe. Returns its row (owner + title), or None if missing."""
    row = conn.execute("SELECT owner_id, title FROM recipes WHERE id = ?", (rid,)).fetchone()
    if row is None:
        return None
    conn.execute("UPDATE recipes SET status = ? WHERE id = ?", (status, rid))
    conn.commit()
    return row


def pending_recipes(conn):
    """Recipes submitted by users and still waiting for the administrator's approval."""
    return [r for r in list_recipes(conn, include_unapproved=True) if r.status == "pending"]


# ------------------------------------------------------------------ admin statistics (charts)
def admin_stats(conn):
    """Aggregates used by the administrator's charts. Only the dashboard reads this."""
    recipes = list_recipes(conn, include_unapproved=True)
    approved = [r for r in recipes if r.status == "approved"]
    cats = categories(conn, approved)
    by_cat = [{"name": c.name_ar, "name_en": c.name_en, "icon": c.icon, "count": len(c.recipes)} for c in cats]
    dif = {"easy": 0, "medium": 0, "hard": 0, "": 0}
    kcal = []
    for r in approved:
        dif[r.difficulty if r.difficulty in dif else ""] += 1
        if r.kcal_total:
            kcal.append(r.kcal_total)
    # recipes added per day over the last 14 days
    from datetime import date, timedelta
    days = [(date.today() - timedelta(days=i)).isoformat() for i in range(13, -1, -1)]
    per_day = {d: 0 for d in days}
    for r in recipes:
        d = (r.created_at or "")[:10]
        if d in per_day:
            per_day[d] += 1
    top = sorted(approved, key=lambda r: (r.get("rating_avg", 0), r.get("rating_count", 0)), reverse=True)[:6]
    return {
        "totals": {
            "recipes": len(recipes), "approved": len(approved),
            "pending": sum(1 for r in recipes if r.status == "pending"),
            "users": conn.execute("SELECT COUNT(*) AS c FROM users WHERE role <> 'admin'").fetchone()["c"],
            "reviews": conn.execute("SELECT COUNT(*) AS c FROM reviews").fetchone()["c"],
            "favorites": conn.execute("SELECT COUNT(*) AS c FROM favorites").fetchone()["c"],
            "avg_kcal": round(sum(kcal) / len(kcal)) if kcal else 0,
        },
        "by_category": by_cat,
        "difficulty": dif,
        "per_day": {"labels": days, "values": [per_day[d] for d in days]},
        "top_rated": [{"title": r.title, "title_en": r.title_en, "rating": r.get("rating_avg", 0),
                       "count": r.get("rating_count", 0), "url": f"/recipe/{r.id}"} for r in top],
    }
