"""SQLite access layer: connection, schema creation and seeding with the built-in recipes."""
import os
import re
import sqlite3
from pathlib import Path

import photos
from recipes_data import RECIPES, REMOVED_TITLES

BASE = Path(__file__).parent
DB_PATH = Path(os.environ.get("COOKING_DB", BASE / "cooking.db"))

CATEGORIES = [
    ("seafood", "المأكولات البحرية", "Seafood", "🐟"),
    ("western", "المأكولات الغربية", "Western", "🍝"),
    ("eastern", "المأكولات الشرقية", "Eastern", "🍛"),
    ("appetizers", "المقبلات", "Appetizers", "🥗"),
    ("drinks", "المشروبات", "Drinks", "🍹"),
    ("pastries", "المعجنات", "Pastries", "🥐"),
    ("desserts", "الحلويات", "Desserts", "🍰"),
]


def norm_ar(text):
    """Normalise Arabic so that أرز / ارز, ة / ه and diacritics all match in searches."""
    s = str(text or "").lower()
    s = re.sub(r"[\u064B-\u0652\u0640]", "", s)
    return s.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا").replace("ى", "ي").replace("ة", "ه")


def connect(path=None):
    conn = sqlite3.connect(str(path or DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")                      # enables ON DELETE CASCADE
    conn.create_function("norm", 1, norm_ar, deterministic=True)  # usable inside SQL: norm(title) LIKE ...
    return conn


def init_db(conn):
    conn.executescript((BASE / "schema.sql").read_text(encoding="utf-8"))
    _add_columns(conn, "recipes", (("is_builtin", "INTEGER NOT NULL DEFAULT 0"), ("photo_key", "TEXT"),
                                   ("edited", "INTEGER NOT NULL DEFAULT 0"), ("owner_id", "INTEGER"),
                                   ("created_at", "TEXT NOT NULL DEFAULT ''"), ("youtube", "TEXT NOT NULL DEFAULT ''"),
                                   ("difficulty", "TEXT NOT NULL DEFAULT ''"), ("calories", "INTEGER"),
                                   ("status", "TEXT NOT NULL DEFAULT 'approved'")))
    _add_columns(conn, "categories", (("is_builtin", "INTEGER NOT NULL DEFAULT 0"),))
    _add_columns(conn, "users", (("email", "TEXT"), ("role", "TEXT NOT NULL DEFAULT 'user'"),
                                 ("created_at", "TEXT NOT NULL DEFAULT ''")))
    _add_columns(conn, "users", (("display_name", "TEXT"), ("bio", "TEXT NOT NULL DEFAULT ''"),
                                 ("avatar", "TEXT NOT NULL DEFAULT ''"), ("photo", "TEXT NOT NULL DEFAULT ''")))
    conn.commit()


def _add_columns(conn, table, columns):
    """Add the given columns to a table created by an older version of the app (SQLite has no IF NOT EXISTS for columns)."""
    have = {r["name"] for r in conn.execute(f"PRAGMA table_info({table})")}
    for name, ddl in columns:
        if name not in have:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}")


def seed(conn):
    """Idempotent: creates missing categories and inserts/updates the built-in recipes.
    Built-ins are matched by photo_key (so renaming one does not create a duplicate).
    Recipes added by users, and built-ins the user has edited, are never overwritten."""
    for slug, ar, en, icon in CATEGORIES:
        conn.execute("INSERT OR IGNORE INTO categories(slug, name_ar, name_en, icon, is_builtin) VALUES (?,?,?,?,1)", (slug, ar, en, icon))
    conn.execute("UPDATE categories SET is_builtin = 1 WHERE slug IN (%s)" % ",".join("?" * len(CATEGORIES)),
                 [c[0] for c in CATEGORIES])
    # Accounts created by create_admin.py have no e-mail: they are the administrator(s).
    conn.execute("UPDATE users SET role = 'admin' WHERE email IS NULL AND role <> 'admin'")
    cat = {r["slug"]: r["id"] for r in conn.execute("SELECT id, slug FROM categories")}
    for title in REMOVED_TITLES:
        conn.execute("DELETE FROM recipes WHERE title = ?", (title,))
    hidden = {r[0] for r in conn.execute("SELECT photo_key FROM suppressed_seed")}
    for d in RECIPES:
        key = photos.find(d["title"])[0]
        if key in hidden:                                           # deleted by the admin on purpose
            continue
        row = (conn.execute("SELECT id, edited FROM recipes WHERE photo_key = ?", (key,)).fetchone()
               or conn.execute("SELECT id, edited FROM recipes WHERE title = ? AND photo_key IS NULL", (d["title"],)).fetchone())
        values = (d["summary"], d["servings"], d["prep"], d["cook"], d["temp"], "\n".join(d["steps"]), cat[d["slug"]])
        if row is not None and row["edited"]:                       # the user changed it: keep their version
            conn.execute("UPDATE recipes SET is_builtin=1, photo_key=? WHERE id=?", (key, row["id"]))
            continue
        if row is None:
            rid = conn.execute(
                "INSERT INTO recipes(title, summary, base_servings, prep_minutes, cook_minutes, oven_temp_c, steps, category_id, is_builtin, photo_key)"
                " VALUES (?,?,?,?,?,?,?,?,1,?)", (d["title"],) + values + (key,)).lastrowid
        else:
            rid = row["id"]
            conn.execute("UPDATE recipes SET title=?, summary=?, base_servings=?, prep_minutes=?, cook_minutes=?, oven_temp_c=?, steps=?,"
                         " category_id=?, is_builtin=1, photo_key=? WHERE id=?", (d["title"],) + values + (key, rid))
            conn.execute("DELETE FROM ingredients WHERE recipe_id = ?", (rid,))
        conn.executemany("INSERT INTO ingredients(recipe_id, position, name, quantity, unit) VALUES (?,?,?,?,?)",
                         [(rid, k, n, q, u) for k, (n, q, u) in enumerate(d["ings"])])
    conn.commit()
