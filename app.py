"""Cooking Guide — Flask application.

Visitors can browse and search. Anyone can create an account with an e-mail and then add their own
recipes, keep favourites and chat with the cooking assistant (all saved to their account). Only the
administrator can manage every recipe, add/remove categories and reach the dashboard (secret login:
five clicks on the logo). Data lives in SQLite."""
import hmac
import os
import re
import secrets
import time
from contextlib import closing
from datetime import datetime, timedelta
from functools import wraps
from pathlib import Path

from flask import Flask, Response, abort, g, jsonify, render_template, request, session
from werkzeug.security import check_password_hash, generate_password_hash

import art
import bot
import database
import services as sv

BASE = Path(__file__).parent
UPLOADS = BASE / "static" / "uploads"
MAX_BYTES = 4 * 1024 * 1024
MAX_FAILS, LOCK_SECONDS = 5, 300                   # login throttling: 5 wrong attempts -> locked for 5 minutes
EMAIL_RE = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,180}\.[^@\s]{2,}$")

app = Flask(__name__)
app.config.update(MAX_CONTENT_LENGTH=6 * 1024 * 1024, SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax",
                  PERMANENT_SESSION_LIFETIME=timedelta(hours=8), JSON_AS_ASCII=False)


def _secret_key():
    """SECRET_KEY from the environment, otherwise a random key generated once and kept in instance/secret.key."""
    if os.getenv("SECRET_KEY"):
        return os.environ["SECRET_KEY"]
    p = BASE / "instance" / "secret.key"
    p.parent.mkdir(exist_ok=True)
    if not p.exists():
        p.write_text(secrets.token_hex(32))
        try:
            p.chmod(0o600)
        except OSError:
            pass
    return p.read_text().strip()


app.secret_key = _secret_key()
app.config["SEND_FILE_MAX_AGE_DEFAULT"] = 0        # never let the browser hold on to an old CSS/JS file


@app.after_request
def _fresh(resp):
    """Every page is fetched again, so a change is visible as soon as the page is reloaded —
    the browser and the installed app can never show a stale copy."""
    if resp.mimetype == "text/html":
        resp.headers["Cache-Control"] = "no-store"
    elif request.path.startswith(("/static/photos/", "/art/")):
        # heavy images: their URL carries ?v=<mtime>, so a replaced photo is fetched again while the
        # browser can keep the others for a month instead of asking for them on every single page.
        resp.headers["Cache-Control"] = "public, max-age=2592000, immutable"
    return resp


DEFAULT_ADMIN_KEY = "123456789"                    # used only the first time instance/admin_key.txt is created


def _admin_key():
    """The secret word that opens the dashboard straight away.

    It is never stored in the database: set ADMIN_SECRET_WORD in the environment, or simply edit
    instance/admin_key.txt (UTF-8, one word)."""
    if os.getenv("ADMIN_SECRET_WORD"):
        return os.environ["ADMIN_SECRET_WORD"].strip()
    p = BASE / "instance" / "admin_key.txt"
    try:
        if not p.exists():
            p.parent.mkdir(exist_ok=True)
            p.write_text(DEFAULT_ADMIN_KEY, encoding="utf-8")
            try:
                p.chmod(0o600)
            except OSError:
                pass
        return p.read_text(encoding="utf-8").strip()
    except OSError:
        return DEFAULT_ADMIN_KEY

INTRO = {
    "seafood": "أطباق من البحر بنكهات متوسطية وآسيوية وشرقية: سلمون، جمبري، سوشي، صيادية وطاجن مشكّل.",
    "western": "كلاسيكيات المطبخ الغربي بمكوّنات بسيطة وتقنيات دقيقة: مكرونة، ستيك، بيتزا وبرغر.",
    "eastern": "موائد الكرم الشرقية بأرزّها ولحومها وحشواتها، من المنسف إلى الكبة والمقلوبة.",
    "appetizers": "مقبلات باردة وساخنة تفتح المائدة: حمص، تبولة، متبّل، سمبوسك وفلافل.",
    "drinks": "مشروبات منعشة من الفواكه والأعشاب، تُحضَّر في دقائق وتُقدَّم باردة.",
    "pastries": "عجائن مخبوزة ومقلية بقوام هش ونكهة غنية: كروسان، فطائر، بيتزا وسميت.",
    "desserts": "حلويات شرقية وغربية تختم المائدة: كنافة، بسبوسة، تشيز كيك، أم علي ومهلبية.",
}
INTRO_EN = {
    "seafood": "Dishes from the sea with Mediterranean, Asian and Eastern flavours: salmon, shrimp, sushi, sayadieh and seafood tagine.",
    "western": "Western classics with simple ingredients and precise techniques: pasta, steak, pizza and burgers.",
    "eastern": "Generous Eastern tables with rice, meat and stuffed dishes, from mansaf to kibbeh and maqluba.",
    "appetizers": "Cold and hot starters that open the table: hummus, tabbouleh, baba ghanoush, sambousek and falafel.",
    "drinks": "Refreshing fruit and herb drinks, ready in minutes and served cold.",
    "pastries": "Baked and fried doughs with a crisp texture and rich flavour: croissant, fatayer, pizza and simit.",
    "desserts": "Eastern and Western sweets to end the meal: kunafa, basbousa, cheesecake, om ali and muhallabia.",
}


# ------------------------------------------------------------------ database per request
def conn():
    if "conn" not in g:
        g.conn = database.connect()
    return g.conn


@app.teardown_appcontext
def close_conn(_exc):
    c = g.pop("conn", None)
    if c is not None:
        c.close()


def setup():
    UPLOADS.mkdir(parents=True, exist_ok=True)
    (BASE / "static" / "photos").mkdir(parents=True, exist_ok=True)
    with closing(database.connect()) as c:
        database.init_db(c)
        database.seed(c)


setup()


# ------------------------------------------------------------------ security: sessions, CSRF, guards
FAILS = {}                                         # ip -> {"n": wrong attempts, "until": lock end}
DUMMY_HASH = generate_password_hash("not-a-real-password")


def current_user():
    """The signed-in user row (mapping), or None."""
    uid = session.get("uid")
    if not uid:
        return None
    return conn().execute("SELECT * FROM users WHERE id = ?", (uid,)).fetchone()


def is_admin():
    u = current_user()
    return u is not None and u["role"] == "admin"


@app.context_processor
def inject_globals():
    if "csrf" not in session:
        session["csrf"] = secrets.token_hex(16)
    u = current_user()
    return {"is_admin": u is not None and u["role"] == "admin", "current": u,
            "csrf_token": session["csrf"], "admin_name": session.get("uname", ""), "ai_ready": bot.online_ready()}


@app.before_request
def csrf_protect():
    if request.method in ("POST", "PUT", "DELETE", "PATCH") and request.path.startswith("/api/"):
        token = request.headers.get("X-CSRF-Token", "")
        if not session.get("csrf") or not hmac.compare_digest(token, session["csrf"]):
            return jsonify(detail="رمز الأمان غير صالح، حدّث الصفحة وحاول مجددًا"), 403


def login_required(fn):
    """Any signed-in account (administrator or regular user)."""
    @wraps(fn)
    def wrapper(*a, **k):
        if current_user() is None:
            return jsonify(detail="يلزم تسجيل الدخول لهذا الإجراء"), 401
        return fn(*a, **k)
    return wrapper


def admin_required(fn):
    @wraps(fn)
    def wrapper(*a, **k):
        if not is_admin():
            return jsonify(detail="يلزم تسجيل دخول المدير"), 401
        return fn(*a, **k)
    return wrapper


def _can_manage(rid):
    """True when the current account may edit/delete this recipe: the admin, or its own author."""
    u = current_user()
    if u is None:
        return False
    if u["role"] == "admin":
        return True
    return sv.recipe_owner(conn(), rid) == u["id"]


@app.after_request
def security_headers(resp):
    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
    resp.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    resp.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    if request.path.startswith(("/admin", "/api/")):
        resp.headers["Cache-Control"] = "no-store"
    return resp


# ------------------------------------------------------------------ accounts
def _sign_in(user):
    session.clear()                                # new session after login (prevents session fixation)
    name = user["email"] or user["username"]
    session.update(uid=user["id"], uname=name, csrf=secrets.token_hex(16))
    session.permanent = True
    return session["csrf"]


@app.post("/api/login")
def api_login():
    ip, now = request.remote_addr or "?", time.time()
    rec = FAILS.get(ip, {"n": 0, "until": 0})
    data = request.get_json(silent=True) or {}
    ident = str(data.get("email") or data.get("username") or "").strip()
    password = str(data.get("password", ""))
    secret = str(data.get("secret", ""))
    conn_ = conn()

    # alternative route: the secret word opens the dashboard at once, typed in any of the boxes.
    # It is checked first so the owner is never shut out, even after too many wrong attempts.
    word = _admin_key()
    tried = [t.strip() for t in (secret, password, ident) if t.strip()]
    admin = conn_.execute("SELECT * FROM users WHERE role = 'admin' ORDER BY id LIMIT 1").fetchone()
    if word and admin and any(hmac.compare_digest(t.encode(), word.encode()) for t in tried):
        FAILS.pop(ip, None)
        return jsonify(ok=True, csrf=_sign_in(admin), admin=True, secret=True)

    if rec["until"] > now:
        return jsonify(detail="محاولات كثيرة خاطئة. حاول بعد قليل"), 429

    user = conn_.execute("SELECT * FROM users WHERE email = ? OR username = ?", (ident, ident)).fetchone()
    ok = check_password_hash(user["password_hash"] if user else DUMMY_HASH, password)
    if user and ok:
        FAILS.pop(ip, None)
        return jsonify(ok=True, csrf=_sign_in(user), admin=user["role"] == "admin")

    rec["n"] += 1
    if rec["n"] >= MAX_FAILS:
        rec = {"n": 0, "until": now + LOCK_SECONDS}
    FAILS[ip] = rec
    return jsonify(detail="البريد الإلكتروني أو كلمة المرور غير صحيحة"), 401


@app.post("/api/register")
def api_register():
    ip, now = request.remote_addr or "?", time.time()
    rec = FAILS.get(ip, {"n": 0, "until": 0})
    if rec["until"] > now:
        return jsonify(detail="محاولات كثيرة. حاول بعد قليل"), 429
    data = request.get_json(silent=True) or {}
    email = str(data.get("email") or "").strip().lower()
    password = str(data.get("password") or "")
    if not EMAIL_RE.match(email):
        return jsonify(detail="أدخل بريدًا إلكترونيًا صحيحًا"), 422
    if len(password) < 6:
        return jsonify(detail="كلمة المرور يجب أن تكون 6 أحرف على الأقل"), 422
    if conn().execute("SELECT 1 FROM users WHERE lower(username) = ? OR lower(email) = ?", (email, email)).fetchone():
        return jsonify(detail="هذا البريد مسجّل مسبقًا، سجّل الدخول"), 409
    uid = conn().execute("INSERT INTO users(username, email, password_hash, role, created_at) VALUES (?,?,?, 'user', ?)",
                         (email, email, generate_password_hash(password), datetime.now().isoformat(timespec="seconds"))).lastrowid
    conn().commit()
    user = conn().execute("SELECT * FROM users WHERE id = ?", (uid,)).fetchone()
    return jsonify(ok=True, csrf=_sign_in(user), admin=False)


@app.post("/api/logout")
def api_logout():
    session.clear()
    return jsonify(ok=True)


@app.get("/api/me")
def api_me():
    u = current_user()
    return jsonify(admin=bool(u and u["role"] == "admin"),
                   user=None if u is None else {"id": u["id"], "name": u["email"] or u["username"],
                                                "email": u["email"], "role": u["role"]})


# ------------------------------------------------------------------ favourites (per account)
@app.get("/api/favorites")
def api_favorites():
    u = current_user()
    if u is None:
        return jsonify(ids=[])
    ids = [r[0] for r in conn().execute("SELECT recipe_id FROM favorites WHERE user_id = ? ORDER BY created_at", (u["id"],))]
    return jsonify(ids=ids)


def _fav_set(uid, rid, add):
    if conn().execute("SELECT 1 FROM recipes WHERE id = ?", (rid,)).fetchone() is None:
        return False
    if add:
        conn().execute("INSERT OR IGNORE INTO favorites(user_id, recipe_id, created_at) VALUES (?,?,?)",
                       (uid, rid, datetime.now().isoformat(timespec="seconds")))
    else:
        conn().execute("DELETE FROM favorites WHERE user_id = ? AND recipe_id = ?", (uid, rid))
    conn().commit()
    return True


@app.post("/api/favorites/<int:rid>")
@login_required
def api_fav_add(rid):
    return (jsonify(ok=True), 200) if _fav_set(session["uid"], rid, True) else (jsonify(detail="الوصفة غير موجودة"), 404)


@app.delete("/api/favorites/<int:rid>")
@login_required
def api_fav_del(rid):
    return (jsonify(ok=True), 200) if _fav_set(session["uid"], rid, False) else (jsonify(detail="الوصفة غير موجودة"), 404)


@app.post("/api/favorites/sync")
@login_required
def api_fav_sync():
    """Merges the favourites a guest saved on this device (localStorage) with the account's list."""
    ids = (request.get_json(silent=True) or {}).get("ids", [])
    now = datetime.now().isoformat(timespec="seconds")
    for rid in ids if isinstance(ids, list) else []:
        try:
            conn().execute("INSERT OR IGNORE INTO favorites(user_id, recipe_id, created_at) SELECT ?,?,? WHERE EXISTS (SELECT 1 FROM recipes WHERE id = ?)",
                           (session["uid"], int(rid), now, int(rid)))
        except (TypeError, ValueError):
            continue
    conn().commit()
    return api_favorites()


# ------------------------------------------------------------------ public pages
@app.get("/")
def home():
    recipes = sv.list_recipes(conn())
    cats = sv.categories(conn(), recipes)
    featured = [c.recipes[0] for c in cats if c.recipes]            # one dish per category for the 3D carousel
    quick = sorted(recipes, key=lambda r: r.prep_minutes + r.cook_minutes)[:3]
    return render_template("index.html", categories=cats, recipes=recipes, active=None, featured=featured, quick=quick,
                           stats=sv.stats(recipes, cats))


@app.get("/category/<slug>")
def category(slug):
    recipes = sv.list_recipes(conn())
    cats = sv.categories(conn(), recipes)
    active = next((c for c in cats if c.slug == slug), None)
    if active is None:
        abort(404)
    return render_template("category.html", categories=cats, recipes=active.recipes, active=active,
                           intro=INTRO.get(slug, "وصفات مختارة بعناية، مفصّلة خطوة بخطوة مع مؤقّتات. "),
                           intro_en=INTRO_EN.get(slug, "Carefully chosen recipes, explained step by step with timers."))


@app.get("/recipe/<int:rid>")
def recipe(rid):
    """A recipe page. Recipes still awaiting approval are visible only to their author and the admin."""
    recipes = sv.list_recipes(conn(), include_unapproved=True)
    r = next((x for x in recipes if x.id == rid), None)
    if r is None:
        abort(404)
    can = _can_manage(rid)
    if r.status != "approved" and not can:
        abort(404)
    public = [x for x in recipes if x.status == "approved"]
    return render_template("recipe.html", r=r, categories=sv.categories(conn(), []), active=None,
                           can_manage=can, related=sv.related(public, r))


@app.get("/guide")
def guide():
    return render_template("guide.html", categories=sv.categories(conn(), []))


@app.get("/favorites")
def favorites():
    return render_template("favorites.html", categories=sv.categories(conn(), []))


@app.get("/pantry")
def pantry():
    return render_template("pantry.html", categories=sv.categories(conn(), []))


@app.get("/assistant")
def assistant_page():
    return render_template("assistant.html", categories=sv.categories(conn(), []))


@app.get("/u/<int:uid>")
def profile_page(uid):
    """Public profile of any account: its recipes and its counters. The owner also gets an edit form."""
    p = sv.profile(conn(), uid)
    if p is None:
        abort(404)
    u = current_user()
    return render_template("profile.html", p=p, own=bool(u and u["id"] == uid), categories=sv.categories(conn(), []))


@app.get("/sw.js")
def service_worker():
    """The service worker, served from the site root so it can control the whole app (PWA, offline)."""
    resp = app.send_static_file("sw.js")
    resp.headers["Service-Worker-Allowed"] = "/"
    resp.headers["Cache-Control"] = "no-cache"
    return resp


@app.get("/art/<int:rid>.svg")
def art_svg(rid):
    r = sv.get_recipe(conn(), rid)
    if r is None:
        abort(404)
    return Response(art.render(r.title, r.category.slug), mimetype="image/svg+xml",
                    headers={"Cache-Control": "public, max-age=86400"})


@app.get("/admin")
def admin_page():
    if not is_admin():
        abort(404)                                  # the page does not even reveal that it exists
    recipes = sv.list_recipes(conn(), include_unapproved=True)
    approved = [x for x in recipes if x.status == "approved"]
    cats = sv.categories(conn(), approved)
    return render_template("admin.html", categories=cats, recipes=recipes, active=None,
                           stats=sv.stats(approved, cats), deleted=sv.deleted_builtins(conn()),
                           pending=sv.pending_recipes(conn()), admin_stats=sv.admin_stats(conn()),
                           acct=sv.account(conn(), session["uid"]))


# ------------------------------------------------------------------ public JSON API
@app.get("/api/recipes")
def api_list():
    full = request.args.get("full") in ("1", "true")
    return jsonify([sv.full(r) if full else sv.card(r) for r in sv.list_recipes(conn())])


@app.get("/api/search")
def api_search():
    results = sv.search(conn(), request.args.get("q", ""), request.args.get("category") or None)
    return jsonify([sv.card(r) for r in results])


@app.get("/api/categories")
def api_categories():
    return jsonify([{"id": c.id, "slug": c.slug, "name_ar": c.name_ar, "name_en": c.name_en, "icon": c.icon,
                     "count": len(c.recipes), "builtin": bool(c.is_builtin)} for c in sv.categories(conn(), sv.list_recipes(conn()))])


# ------------------------------------------------------------------ recipe writing (admin + owners)
def _image_type(data):
    """Check the real file signature, not only the declared content type."""
    if data[:3] == b"\xff\xd8\xff":
        return ".jpg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return ".png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return ".webp"
    return None


def _save_upload(field="image"):
    """Returns (image_url, saved_path, error_response). All three are None/'' when no file was sent."""
    f = request.files.get(field)
    if not (f and f.filename):
        return "", None, None
    data = f.read()
    ext = _image_type(data)
    if f.mimetype not in ("image/jpeg", "image/png", "image/webp") or ext is None:
        return "", None, (jsonify(detail="صيغة الصورة يجب أن تكون JPG أو PNG أو WebP"), 422)
    if len(data) > MAX_BYTES:
        return "", None, (jsonify(detail="حجم الصورة أكبر من 4 ميغابايت"), 422)
    path = UPLOADS / (secrets.token_hex(16) + ext)
    path.write_bytes(data)
    return f"/static/uploads/{path.name}", path, None


def _remove_file(image_url):
    if image_url and image_url.startswith("/static/uploads/"):
        (UPLOADS / image_url.rsplit("/", 1)[1]).unlink(missing_ok=True)


@app.post("/api/recipes")
@login_required
def api_add():
    url, saved, err = _save_upload()
    if err:
        return err
    u = current_user()
    is_admin_user = u["role"] == "admin"
    # a recipe added by a regular user waits for the administrator's approval
    status = "approved" if is_admin_user else "pending"
    try:
        rid = sv.create_recipe(conn(), request.form, url, owner_id=session["uid"], status=status)
    except ValueError as e:
        if saved:
            saved.unlink(missing_ok=True)
        return jsonify(detail=str(e)), 422
    r = sv.get_recipe(conn(), rid)
    if not is_admin_user:
        for aid in sv.admins(conn()):                               # tell every administrator
            sv.notify(conn(), aid, "recipe_added",
                      f"وصفة جديدة بانتظار الموافقة: {r.title}||New recipe awaiting approval: {r.title}",
                      "/admin?tab=review")
        sv.notify(conn(), session["uid"], "pending",
                  f"تم إرسال وصفتك «{r.title}» وهي بانتظار موافقة المدير.||Your recipe “{r.title}” was submitted and is awaiting approval.",
                  f"/recipe/{rid}")
    return jsonify({**sv.card(r), "pending": not is_admin_user}), 201


@app.get("/api/recipes/<int:rid>/raw")
@login_required
def api_raw(rid):
    if not _can_manage(rid):
        return jsonify(detail="لا تملك صلاحية تعديل هذه الوصفة"), 403
    data = sv.raw(conn(), rid)
    return (jsonify(data), 200) if data else (jsonify(detail="الوصفة غير موجودة"), 404)


@app.put("/api/recipes/<int:rid>")
@login_required
def api_update(rid):
    if not _can_manage(rid):
        return jsonify(detail="لا تملك صلاحية تعديل هذه الوصفة"), 403
    url, saved, err = _save_upload()
    if err:
        return err
    try:
        old = sv.update_recipe(conn(), rid, request.form, image_url=url or None, remove_image=request.form.get("remove_image") == "1")
    except ValueError as e:
        if saved:
            saved.unlink(missing_ok=True)
        return jsonify(detail=str(e)), 422
    if old is None:
        if saved:
            saved.unlink(missing_ok=True)
        return jsonify(detail="الوصفة غير موجودة"), 404
    _remove_file(old)
    return jsonify(sv.card(sv.get_recipe(conn(), rid)))


@app.post("/api/recipes/<int:rid>/image")
@login_required
def api_image(rid):
    """Quick photo change from the recipe page: send `image` to replace it, or `remove=1` to go back to the default."""
    if not _can_manage(rid):
        return jsonify(detail="لا تملك صلاحية تعديل هذه الوصفة"), 403
    url, saved, err = _save_upload()
    if err:
        return err
    if not url and request.form.get("remove") != "1":
        return jsonify(detail="اختر صورة أولًا"), 422
    old = sv.set_image(conn(), rid, url)
    if old is None:
        if saved:
            saved.unlink(missing_ok=True)
        return jsonify(detail="الوصفة غير موجودة"), 404
    _remove_file(old)
    return jsonify(sv.card(sv.get_recipe(conn(), rid)))


@app.post("/api/recipes/<int:rid>/reset")
@admin_required
def api_reset(rid):
    old = sv.reset_recipe(conn(), rid)
    if old is None:
        return jsonify(detail="لا توجد نسخة أصلية لهذه الوصفة"), 404
    _remove_file(old)
    return jsonify(ok=True)


@app.delete("/api/recipes/<int:rid>")
@login_required
def api_delete(rid):
    if not _can_manage(rid):
        return jsonify(detail="لا تملك صلاحية حذف هذه الوصفة"), 403
    old = sv.delete_recipe(conn(), rid)
    if old is None:
        return jsonify(detail="الوصفة غير موجودة"), 404
    _remove_file(old)
    return jsonify(deleted=rid)


@app.post("/api/restore/<key>")
@admin_required
def api_restore(key):
    return (jsonify(ok=True), 200) if sv.restore_builtin(conn(), key) else (jsonify(detail="غير موجودة"), 404)


# ------------------------------------------------------------------ reviews (ratings + comments)
def _review_json(r):
    return {"id": r.id, "user_id": r.user_id, "name": r.name, "avatar": r.avatar, "rating": r.rating,
            "comment": r.comment, "at": r.updated_at, "mine": bool(r.mine)}


@app.get("/api/recipes/<int:rid>/reviews")
def api_reviews(rid):
    if conn().execute("SELECT 1 FROM recipes WHERE id = ?", (rid,)).fetchone() is None:
        return jsonify(detail="الوصفة غير موجودة"), 404
    u = current_user()
    return jsonify(summary=sv.review_summary(conn(), rid),
                   reviews=[_review_json(r) for r in sv.reviews(conn(), rid, u["id"] if u else None)])


@app.post("/api/recipes/<int:rid>/reviews")
@login_required
def api_review_save(rid):
    data = request.get_json(silent=True) or {}
    try:
        rating = int(data.get("rating") or 0)
    except (TypeError, ValueError):
        rating = 0
    if not 1 <= rating <= 5:
        return jsonify(detail="اختر تقييمًا من 1 إلى 5 نجوم"), 422
    comment = str(data.get("comment") or "").strip()[:800]
    if not sv.save_review(conn(), rid, session["uid"], rating, comment):
        return jsonify(detail="الوصفة غير موجودة"), 404
    owner = sv.recipe_owner(conn(), rid)
    if owner and owner != session["uid"]:                           # tell the author someone rated the recipe
        title = conn().execute("SELECT title FROM recipes WHERE id = ?", (rid,)).fetchone()["title"]
        who = current_user()["display_name"] or session.get("uname", "")
        sv.notify(conn(), owner, "review",
                  f"قيّم {who} وصفتك «{title}» بـ {rating} نجوم.||{who} rated your recipe “{title}” {rating} stars.",
                  f"/recipe/{rid}")
    return jsonify(summary=sv.review_summary(conn(), rid))


@app.delete("/api/recipes/<int:rid>/reviews")
@login_required
def api_review_delete(rid):
    sv.delete_review(conn(), rid, session["uid"])
    return jsonify(summary=sv.review_summary(conn(), rid))


@app.delete("/api/reviews/<int:review_id>")
@admin_required
def api_review_admin_delete(review_id):
    rid = sv.delete_review_by_id(conn(), review_id)
    if rid is None:
        return jsonify(detail="التقييم غير موجود"), 404
    return jsonify(summary=sv.review_summary(conn(), rid))


# ------------------------------------------------------------------ profiles
@app.put("/api/profile")
@login_required
def api_profile():
    """Updates the display name, the blurb (max 80 characters), the emoji avatar and/or the uploaded photo."""
    data = request.form if (request.form or request.files) else (request.get_json(silent=True) or {})
    photo, old = None, None
    if request.files.get("photo"):
        url, saved, err = _save_upload("photo")
        if err:
            return err
        photo = url
    elif str(data.get("remove_photo") or "") == "1":
        photo = ""
    if photo is not None:
        old = sv.profile_photo(conn(), session["uid"])
    sv.set_profile(conn(), session["uid"], str(data.get("display_name") or "").strip()[:60],
                   str(data.get("bio") or "").strip(), str(data.get("avatar") or "").strip()[:8], photo=photo)
    if photo is not None:
        _remove_file(old)
    return jsonify(ok=True, photo=sv.profile_photo(conn(), session["uid"]))


# ------------------------------------------------------------------ notifications
@app.get("/api/notifications")
@login_required
def api_notifications():
    uid = session["uid"]
    return jsonify(unread=sv.unread_count(conn(), uid),
                   items=[{"id": n.id, "kind": n.kind, "text": n.text, "link": n.link,
                           "read": n.is_read, "at": n.created_at} for n in sv.notifications(conn(), uid)])


@app.post("/api/notifications/read")
@login_required
def api_notifications_read():
    nid = (request.get_json(silent=True) or {}).get("id")
    try:
        nid = int(nid) if nid else None
    except (TypeError, ValueError):
        nid = None
    sv.mark_notifications_read(conn(), session["uid"], nid)
    return jsonify(ok=True, unread=sv.unread_count(conn(), session["uid"]))


# ------------------------------------------------------------------ approval of user recipes (admin)
def _moderate(rid, status):
    row = sv.set_status(conn(), rid, status)
    if row is None:
        return jsonify(detail="الوصفة غير موجودة"), 404
    title = row["title"]
    if status == "approved":
        sv.notify(conn(), row["owner_id"], "approved",
                  f"تمت الموافقة على وصفتك «{title}» وهي الآن منشورة.||Your recipe “{title}” was approved and is now live.",
                  f"/recipe/{rid}")
    else:
        sv.notify(conn(), row["owner_id"], "rejected",
                  f"عذرًا، لم تتم الموافقة على وصفتك «{title}».||Sorry, your recipe “{title}” was not approved.",
                  f"/recipe/{rid}")
    return jsonify(ok=True, status=status)


@app.post("/api/recipes/<int:rid>/approve")
@admin_required
def api_approve(rid):
    return _moderate(rid, "approved")


# ------------------------------------------------------------------ the administrator's own sign-in details
@app.post("/api/admin/account")
@admin_required
def api_admin_account():
    data = request.get_json(silent=True) or {}
    email = str(data.get("email") or "").strip().lower()
    username = str(data.get("username") or "").strip()
    password = str(data.get("password") or "")
    uid = session["uid"]
    if email and not EMAIL_RE.match(email):
        return jsonify(detail="أدخل بريدًا إلكترونيًا صحيحًا"), 422
    if not username:
        return jsonify(detail="أدخل اسم المستخدم"), 422
    for value in (email, username):                       # neither may clash with another account
        if value and sv.taken(conn(), uid, value):
            return jsonify(detail=f"«{value}» مستخدم مسبقًا"), 409
    if password and len(password) < 6:
        return jsonify(detail="كلمة المرور يجب أن تكون 6 أحرف على الأقل"), 422
    sv.set_account(conn(), uid, email or None, username, generate_password_hash(password) if password else None)
    return jsonify(ok=True, csrf=_sign_in(conn().execute("SELECT * FROM users WHERE id = ?", (uid,)).fetchone()),
                   admin=True, password_changed=bool(password))


@app.post("/api/recipes/<int:rid>/reject")
@admin_required
def api_reject(rid):
    return _moderate(rid, "rejected")


@app.get("/api/admin/stats")
@admin_required
def api_admin_stats():
    return jsonify(sv.admin_stats(conn()))


# ------------------------------------------------------------------ categories (admin only)
@app.post("/api/categories")
@admin_required
def api_cat_add():
    data = request.get_json(silent=True) or {}
    try:
        cid = sv.create_category(conn(), data.get("name_ar"), data.get("name_en"), data.get("icon"))
    except ValueError as e:
        return jsonify(detail=str(e)), 422
    return jsonify(next(x for x in api_categories().get_json() if x["id"] == cid)), 201


@app.delete("/api/categories/<int:cid>")
@admin_required
def api_cat_del(cid):
    ok, reason = sv.delete_category(conn(), cid)
    if ok:
        return jsonify(ok=True)
    msg = {"builtin": "لا يمكن حذف الأصناف الأساسية", "not_empty": "لا يمكن حذف صنف يحتوي وصفات", "missing": "الصنف غير موجود"}
    return jsonify(detail=msg.get(reason, "تعذّر الحذف")), 422


# ------------------------------------------------------------------ cooking assistant
@app.post("/api/bot/chat")
def api_bot_chat():
    data = request.get_json(silent=True) or {}
    message = str(data.get("message", ""))[:400]
    reply = bot.answer(conn(), message)
    u = current_user()
    if u is not None and message.strip():
        now = datetime.now().isoformat(timespec="seconds")
        conn().execute("INSERT INTO chat_messages(user_id, role, content, payload, created_at) VALUES (?,?,?,?,?)",
                       (u["id"], "user", message, "", now))
        conn().execute("INSERT INTO chat_messages(user_id, role, content, payload, created_at) VALUES (?,?,?,?,?)",
                       (u["id"], "assistant", reply.get("title") or reply.get("text", ""),
                        json_dumps(reply) if reply["type"] == "recipe" else "", now))
        conn().commit()
    return jsonify({**reply, "logged": u is not None})


def json_dumps(data):
    import json
    return json.dumps(data, ensure_ascii=False)


@app.get("/api/bot/history")
@login_required
def api_bot_history():
    import json
    out = []
    for m in conn().execute("SELECT role, content, payload, created_at FROM chat_messages WHERE user_id = ? ORDER BY id", (session["uid"],)):
        item = {"role": m["role"], "content": m["content"], "at": m["created_at"]}
        if m["payload"]:
            try:
                item["payload"] = json.loads(m["payload"])
            except ValueError:
                item["payload"] = None
        out.append(item)
    return jsonify(messages=out)


@app.delete("/api/bot/history")
@login_required
def api_bot_clear():
    conn().execute("DELETE FROM chat_messages WHERE user_id = ?", (session["uid"],))
    conn().commit()
    return jsonify(ok=True)


# ------------------------------------------------------------------ errors
@app.errorhandler(404)
def not_found(_e):
    if request.path.startswith("/api/"):
        return jsonify(detail="غير موجود"), 404
    return render_template("404.html"), 404


@app.errorhandler(413)
def too_large(_e):
    return jsonify(detail="حجم الملف أكبر من المسموح"), 413


if __name__ == "__main__":
    # debug is on while developing; set DEBUG=0 before sharing the site through a public tunnel
    debug = os.getenv("DEBUG", "1") != "0"
    app.run(host="127.0.0.1", port=int(os.getenv("PORT", "5000")), debug=debug, use_reloader=False)
