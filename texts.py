"""Bot matnlari va tugma nomlari. Admin ularni DB orqali tahrirlashi mumkin."""

DEFAULTS = {
    "welcome": "🎬 <b>Kinolar botiga xush kelibsiz!</b>\n\n🔢 Kino kodini yuboring yoki 🔍 qidiruvdan foydalaning.",
    "help": "ℹ️ Kino kodini yuboring yoki 🔍 Kino qidirish tugmasidan foydalaning. Kino topilmasa, kodni tekshiring.",
    "not_found": "❌ Bunday kino topilmadi. Kod yoki nomni tekshirib ko‘ring.",
}
TEXT_TITLES = {"welcome": "👋 Start xabari", "help": "ℹ️ Yordam matni", "not_found": "❌ Topilmadi xabari"}

BTN_DEFAULTS = {
    "code": "🔢 Kino kodi", "search": "🔍 Kino qidirish",
    "new": "🆕 Yangi kinolar", "top": "🔥 Top kinolar",
    "premium": "⭐ Premium", "profile": "👤 Profil",
    "help": "ℹ️ Yordam", "request": "✉️ Kino so‘rash",
}
BTN_ORDER = ["code", "search", "new", "top", "premium", "profile", "help", "request"]


async def get(key):
    import db
    return await db.get_setting("text:" + key, DEFAULTS[key])


async def label(key):
    import db
    return await db.get_setting("btn:" + key, BTN_DEFAULTS[key])
