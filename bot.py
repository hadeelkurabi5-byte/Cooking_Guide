"""The cooking assistant.

Flow for every question:
  1. A greeting / thanks / help message gets a small text reply.
  2. Otherwise the database is searched: an existing recipe is answered as a real recipe card
     that links back to its page (with step timers, exactly like a recipe page).
  3. Otherwise the offline knowledge base (bot_knowledge.py) is matched.
  4. Otherwise, if an AI key is configured (see settings below), a real LLM writes the recipe.
  5. Otherwise a generic, honest step-by-step guide is produced so the user is never stuck.

Timers: steps are plain Arabic text that contain durations ("لمدة 20 دقيقة"); the browser turns
each duration into a timer button with the same code used by the recipe pages.
"""
import json
import os
import re
import urllib.request

from bot_knowledge import DISHES
from database import norm_ar

import services as sv

# ------------------------------------------------------------------ optional online AI
AI_KEY = os.getenv("AI_API_KEY") or os.getenv("OPENAI_API_KEY") or ""
AI_BASE = (os.getenv("AI_BASE_URL") or "https://api.openai.com/v1").rstrip("/")
AI_MODEL = os.getenv("AI_MODEL") or "gpt-4o-mini"


def online_ready():
    return bool(AI_KEY)


SYSTEM_PROMPT = (
    "أنت مساعد طبخ عربي محترف. عندما يسألك المستخدم عن طبخة أعطِه وصفة عملية كاملة بالعربية.\n"
    "أعد الإجابة بصيغة JSON فقط دون أي نص إضافي، بالمخطط التالي:\n"
    '{"title":"اسم الطبخة","summary":"وصف قصير","servings":4,"prep":15,"cook":30,"oven":null,'
    '"ingredients":[{"name":"المكوّن","quantity":2,"unit":"كوب"}],'
    '"steps":["خطوة تتضمّن مدة زمنية صريحة مثل: اتركه على نار هادئة لمدة 20 دقيقة","..."]}\n'
    "اكتب كل خطوة بحيث تحتوي على مدة زمنية واضحة بالدقائق أو الساعات ليتمكّن المستخدم من تشغيل مؤقّت. "
    "لا تُضف أي شرح خارج JSON."
)


def _ask_llm(question):
    """Calls an OpenAI-compatible chat endpoint. Returns a recipe dict or None on any failure."""
    payload = json.dumps({
        "model": AI_MODEL,
        "temperature": 0.6,
        "messages": [{"role": "system", "content": SYSTEM_PROMPT},
                     {"role": "user", "content": question}],
    }).encode("utf-8")
    req = urllib.request.Request(f"{AI_BASE}/chat/completions", data=payload, method="POST",
                                 headers={"Content-Type": "application/json", "Authorization": f"Bearer {AI_KEY}"})
    try:
        with urllib.request.urlopen(req, timeout=25) as resp:
            content = json.loads(resp.read().decode("utf-8"))["choices"][0]["message"]["content"]
    except Exception:
        return None
    content = re.sub(r"^```(?:json)?|```$", "", content.strip(), flags=re.MULTILINE).strip()
    try:
        d = json.loads(content)
    except Exception:
        return None
    return _normalise(d, source="ai")


# ------------------------------------------------------------------ text helpers
_STOP = ("وصفة", "طريقة", "كيف", "كيفية", "أعمل", "اعمل", "أسوي", "اسوي", "أطبخ", "اطبخ", "طبخ", "تحضير",
         "مقادير", "مكوّنات", "مكونات", "بدي", "أريد", "اريد", "من", "فضلك", "لو", "سمحت", "على", "عن",
         "هل", "ما", "هي", "هو", "بوصفة", "أعطني", "اعطني", "عطيني", "علمني", "بس", "شو", "وش")


def _core(text):
    """The meaningful part of the question: normalised, punctuation and question words removed."""
    s = re.sub(r"[؟?\.!,،؛;:\(\)\"]+", " ", str(text or ""))
    words = [w for w in norm_ar(s).split() if w and w not in _STOP]
    return " ".join(words)


def _tokens(text):
    return [w for w in norm_ar(text).split() if len(w) >= 3]


def _overlap(a, b):
    """How many significant words a and b share (0..1)."""
    ta, tb = set(_tokens(a)), set(_tokens(b))
    if not ta or not tb:
        return 0
    return len(ta & tb) / min(len(ta), len(tb))


GREET = ("مرحبا", "السلام", "اهلا", "أهلا", "هلا", "صباح", "مساء", "كيفك", "كيف حالك")
THANKS = ("شكرا", "شكرًا", "مشكور", "الله يعطيك", "تسلم", "ممتاز", "رائع")


def _greeting(msg):
    n = norm_ar(msg)
    if any(g in n for g in GREET) and len(n.split()) <= 4:
        return "وعليكم السلام ورحمة الله 🌿 أنا مساعد الطبخ الذكي. اسألني عن أي طبخة وسأعطيك الوصفة كاملة بالمقادير والخطوات مع مؤقّت لكل خطوة. مثلاً: «كيف أعمل شاورما؟» أو «أريد وصفة تيراميسو»."
    if any(t in n for t in THANKS) and len(n.split()) <= 5:
        return "على الرحب والسعة! 🍽 إن أردت طبخة أخرى أو تفاصيل لمكوّن معيّن فأنا جاهز."
    return None


def _help():
    return ("أنا مساعد الطبخ 🌿 اسألني عن أي طبخة لم تجدها في الموقع وسأشرحها لك خطوة بخطوة مع مؤقّتات. "
            "جرّب مثلاً: «برياني دجاج»، «لازانيا بالبشامشيل»، «تيراميسو»، أو «كيف أعمل كيك الشوكولاتة».")


# ------------------------------------------------------------------ recipe builders
def _from_recipe(r):
    """Turns a stored recipe object into the assistant answer format."""
    return {"type": "recipe", "source": "library", "recipe_id": r.id, "url": f"/recipe/{r.id}",
            "image": r.cover, "title": r.title, "summary": r.summary, "servings": r.base_servings,
            "prep": r.prep_minutes, "cook": r.cook_minutes, "oven": r.oven_temp_c,
            "ingredients": [{"name": i.name, "quantity": i.quantity, "unit": i.unit} for i in r.ingredients],
            "steps": [s for s in r.step_list]}


def _from_dish(d):
    return {"type": "recipe", "source": "knowledge", "title": d["title"], "summary": d["summary"],
            "servings": d["servings"], "prep": d["prep"], "cook": d["cook"], "oven": d["oven"],
            "ingredients": [{"name": n, "quantity": q, "unit": u} for n, q, u in d["ings"]],
            "steps": list(d["steps"]), "image": None}


def _normalise(d, source):
    """Validates and normalises a raw recipe dict coming from the LLM."""
    if not isinstance(d, dict) or not d.get("title"):
        return None
    try:
        ings = [{"name": str(i.get("name", "")).strip(), "quantity": float(i.get("quantity") or 0),
                 "unit": str(i.get("unit", "")).strip()} for i in d.get("ingredients", [])]
    except Exception:
        ings = []
    steps = [str(s).strip() for s in d.get("steps", []) if str(s).strip()]
    if not ings or not steps:
        return None

    def num(v, lo, hi, default):
        try:
            return max(lo, min(hi, int(float(v))))
        except (TypeError, ValueError):
            return default

    return {"type": "recipe", "source": source, "title": str(d["title"])[:160],
            "summary": str(d.get("summary", ""))[:300], "servings": num(d.get("servings"), 1, 50, 4),
            "prep": num(d.get("prep"), 0, 1440, 15), "cook": num(d.get("cook"), 0, 1440, 30),
            "oven": num(d.get("oven"), 50, 300, None) if d.get("oven") else None,
            "ingredients": ings, "steps": steps, "image": None}


def _generic(title):
    """A safe, honest fallback guide when neither the library, the knowledge base nor an AI is available."""
    t = title or "طبخة"
    return {"type": "recipe", "source": "generated", "title": t,
            "summary": f"دليل عام لتحضير {t} — عدّل المقادير حسب رغبتك.",
            "note": "لم أجد هذه الطبخة في قاعدة المعرفة التفصيلية، فهذه خطوات عامة. أخبرني بالمكوّن الرئيسي أو اربط مفتاح الذكاء الاصطناعي للحصول على وصفة دقيقة.",
            "servings": 4, "prep": 15, "cook": 30, "oven": None, "image": None,
            "ingredients": [{"name": f"المكوّن الرئيسي في {t}", "quantity": 0, "unit": "حسب الرغبة"},
                            {"name": "بصل", "quantity": 1, "unit": "حبة"}, {"name": "ثوم", "quantity": 2, "unit": "فص"},
                            {"name": "زيت", "quantity": 3, "unit": "ملعقة كبيرة"}, {"name": "بهارات", "quantity": 1, "unit": "ملعقة صغيرة"}],
            "steps": [f"جهّز مكوّنات {t} وقطّعها إلى قطع متوسطة الحجم.",
                      "سخّن الزيت في قدر على نار متوسطة ثم أضف البصل والثوم وشوّحهما لمدة 5 دقائق.",
                      f"أضف المكوّن الرئيسي في {t} وقلّبه على نار عالية لمدة 5 دقائق.",
                      "أضف الماء والبهارات واترك الطبق على نار هادئة لمدة 25 دقيقة حتى ينضج ويتكاثف.",
                      "ذُق الطعم وعدّل الملح والبهارات ثم اتركه يرتاح لمدة 5 دقائق قبل التقديم."]}


# ------------------------------------------------------------------ main entry point
def answer(conn, message, recipes=None):
    """Returns the assistant reply (a dict) for the given user message. Never raises."""
    msg = (message or "").strip()
    if not msg:
        return {"type": "text", "text": _help()}

    greet = _greeting(msg)
    if greet:
        return {"type": "text", "text": greet}

    core = _core(msg)

    # 1) an existing recipe?
    if core:
        try:
            hits = sv.search(conn, core)
        except Exception:
            hits = []
        best = max(hits, key=lambda r: _overlap(core, r.title + " " + r.title_en), default=None)
        if best and (_overlap(core, best.title + " " + best.title_en) >= 0.6 or norm_ar(best.title) in norm_ar(msg)):
            return _from_recipe(best)
        if len(hits) >= 3 and _overlap(core, " ".join(r.title for r in hits[:5])) < 0.3:
            return {"type": "suggest", "text": "وجدت أكثر من وصفة قريبة من سؤالك، اختر إحداها:",
                    "items": [sv.card(r) for r in hits[:4]]}

    # 2) the offline knowledge base?
    if core:
        match = max(DISHES, key=lambda d: max(_overlap(core, k) for k in d["keys"]), default=None)
        if match and max(_overlap(core, k) for k in match["keys"]) >= 0.5:
            return _from_dish(match)

    # 3) a real AI, if a key is configured?
    if online_ready():
        got = _ask_llm(msg)
        if got:
            return got

    # 4) an honest generic guide
    title = core or msg
    return _generic(title[:80])
