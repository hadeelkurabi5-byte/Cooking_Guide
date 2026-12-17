-- Cooking Guide database schema (SQLite)
-- categories 1 ──< recipes 1 ──< ingredients
-- users 1 ──< recipes (owner) · users 1 ──< favorites · users 1 ──< chat_messages
CREATE TABLE IF NOT EXISTS categories (
    id      INTEGER PRIMARY KEY AUTOINCREMENT,
    slug    TEXT NOT NULL UNIQUE,          -- used in the URL: /category/<slug>
    name_ar TEXT NOT NULL,
    name_en TEXT NOT NULL,
    icon    TEXT NOT NULL DEFAULT '🍽',
    is_builtin INTEGER NOT NULL DEFAULT 0 -- 1 = shipped with the site, 0 = added by the admin
);

CREATE TABLE IF NOT EXISTS recipes (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    title         TEXT    NOT NULL,
    summary       TEXT    NOT NULL DEFAULT '',
    image_url     TEXT    NOT NULL DEFAULT '',          -- uploaded photo (optional)
    base_servings INTEGER NOT NULL DEFAULT 4,           -- quantities are written for this many people
    prep_minutes  INTEGER NOT NULL,
    cook_minutes  INTEGER NOT NULL,
    oven_temp_c   INTEGER,                              -- NULL when no oven is used
    steps         TEXT    NOT NULL,                     -- one step per line
    category_id   INTEGER NOT NULL REFERENCES categories(id),
    is_builtin    INTEGER NOT NULL DEFAULT 0,           -- 1 = shipped with the site, 0 = added by a user
    photo_key     TEXT,                                 -- links a built-in recipe to its photo / English text
    edited        INTEGER NOT NULL DEFAULT 0,           -- 1 = a built-in recipe the user has edited (seed will not overwrite it)
    owner_id      INTEGER REFERENCES users(id) ON DELETE SET NULL,  -- who added it (NULL for built-ins)
    created_at    TEXT    NOT NULL DEFAULT '',          -- ISO timestamp of when it was added
    youtube       TEXT    NOT NULL DEFAULT '',          -- optional YouTube video id (watch link + embed)
    difficulty    TEXT    NOT NULL DEFAULT '',          -- '' | 'easy' | 'medium' | 'hard'
    calories      INTEGER,                              -- optional manual total kcal override for base_servings (NULL = estimate)
    status        TEXT    NOT NULL DEFAULT 'approved'   -- 'approved' | 'pending' | 'rejected' (user recipes need approval)
);

CREATE TABLE IF NOT EXISTS ingredients (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    recipe_id INTEGER NOT NULL REFERENCES recipes(id) ON DELETE CASCADE,
    position  INTEGER NOT NULL DEFAULT 0,
    name      TEXT NOT NULL,
    quantity  REAL NOT NULL DEFAULT 0,                  -- 0 means "to taste"
    unit      TEXT NOT NULL DEFAULT ''
);

CREATE INDEX IF NOT EXISTS idx_recipes_category   ON recipes(category_id);
CREATE INDEX IF NOT EXISTS idx_ingredients_recipe ON ingredients(recipe_id);

-- Registered accounts. The administrator has role='admin'; every visitor who signs up has role='user'.
-- Passwords are stored as salted hashes, never as plain text.
CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    username      TEXT NOT NULL UNIQUE,             -- admin username, or the e-mail address for regular users
    password_hash TEXT NOT NULL,
    email         TEXT UNIQUE,                      -- unique e-mail (used to sign in and to keep favourites / chat history)
    role          TEXT NOT NULL DEFAULT 'user',     -- 'admin' | 'user'
    display_name  TEXT,                             -- the name shown on the profile / on reviews (falls back to the e-mail)
    bio           TEXT NOT NULL DEFAULT '',         -- short "about me" (max 80 characters) shown on the profile page
    avatar        TEXT NOT NULL DEFAULT '',         -- an emoji used as the profile picture (fallback)
    photo         TEXT NOT NULL DEFAULT '',         -- uploaded profile photo (/static/uploads/...)
    created_at    TEXT NOT NULL DEFAULT ''
);

-- Recipes a user saved to their favourites (kept in the database so they survive a change of device).
CREATE TABLE IF NOT EXISTS favorites (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id   INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    recipe_id INTEGER NOT NULL REFERENCES recipes(id) ON DELETE CASCADE,
    created_at TEXT NOT NULL DEFAULT '',
    UNIQUE(user_id, recipe_id)
);

-- The AI assistant conversation, one row per message, kept per account.
CREATE TABLE IF NOT EXISTS chat_messages (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    role       TEXT NOT NULL,                       -- 'user' | 'assistant'
    content    TEXT NOT NULL DEFAULT '',            -- the plain text of the message
    payload    TEXT NOT NULL DEFAULT '',            -- JSON answer for assistant recipe replies ('' when plain text)
    created_at TEXT NOT NULL DEFAULT ''
);

CREATE INDEX IF NOT EXISTS idx_favorites_user ON favorites(user_id);
CREATE INDEX IF NOT EXISTS idx_chat_user      ON chat_messages(user_id);

-- Ratings and comments. One row per user per recipe (a user can edit their own review).
CREATE TABLE IF NOT EXISTS reviews (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    recipe_id  INTEGER NOT NULL REFERENCES recipes(id) ON DELETE CASCADE,
    user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    rating     INTEGER NOT NULL DEFAULT 0,          -- 1..5 stars
    comment    TEXT NOT NULL DEFAULT '',            -- the optional written review
    created_at TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL DEFAULT '',
    UNIQUE(recipe_id, user_id)
);

CREATE INDEX IF NOT EXISTS idx_reviews_recipe ON reviews(recipe_id);
CREATE INDEX IF NOT EXISTS idx_reviews_user   ON reviews(user_id);

-- Built-in recipes the admin deleted: the seed must not bring them back at the next start.
CREATE TABLE IF NOT EXISTS suppressed_seed (
    photo_key TEXT PRIMARY KEY
);

-- In-app notifications (a recipe was added, a recipe was approved/rejected, a new review).
CREATE TABLE IF NOT EXISTS notifications (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,   -- the recipient
    kind       TEXT NOT NULL DEFAULT '',            -- 'recipe_added' | 'approved' | 'rejected' | 'review'
    text       TEXT NOT NULL DEFAULT '',
    link       TEXT NOT NULL DEFAULT '',            -- where to go when the notification is clicked
    is_read    INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT ''
);

CREATE INDEX IF NOT EXISTS idx_notifications_user ON notifications(user_id, is_read);
