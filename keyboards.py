"""Telegram klaviaturalari."""
from urllib.parse import quote
from aiogram.types import (ReplyKeyboardMarkup, KeyboardButton, InlineKeyboardMarkup,
                           InlineKeyboardButton, WebAppInfo)
import db, texts
from config import WEBAPP_URL, OWNER_ID


def rk(rows, resize=True, one_time=False):
    return ReplyKeyboardMarkup(keyboard=[[KeyboardButton(text=x) for x in row] for row in rows],
                               resize_keyboard=resize, one_time_keyboard=one_time, selective=False)


def ik(rows):
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=t, callback_data=d) for t, d in row] for row in rows])


async def user_menu():
    labels = []
    for key in texts.BTN_ORDER:
        if await db.get_setting(f"btnoff:{key}", "0") == "1":
            continue
        labels.append(await texts.label(key))
    rows = [[KeyboardButton(text=x) for x in labels[i:i + 2]] for i in range(0, len(labels), 2)]
    if WEBAPP_URL.startswith("https://") and await db.get_setting("webapp_on", "1") == "1":
        rows.append([KeyboardButton(text="🗂 Kino katalogi", web_app=WebAppInfo(url=WEBAPP_URL + "/"))])
    return ReplyKeyboardMarkup(keyboard=rows, resize_keyboard=True)


def admin_menu():
    return rk([
        ["🎬 Kinolar", "📊 Statistika"],
        ["📨 Xabar yuborish", "📬 Kanalga post"],
        ["🔎 Foydalanuvchini topish", "📥 Zayavkalar"],
        ["🔐 Majburiy kanallar", "💎 Premium/VIP sozlash"],
        ["💳 To‘lov tizimlari", "📢 Botdagi reklama"],
        ["👋 Start xabari", "📝 Bot matnlari"],
        ["🏷 Tugma nomlari", "⌨️ Pastki menyu"],
        ["🗂 Kino katalogi (Web ilova)"],
        ["↗️ Ulashishga ruxsat"],
        ["🔗 Referal", "👮 Adminlar"],
        ["✨ Qo‘shimcha funksiyalar"],
        ["🌐 Web Panel"],
        ["◀️ Orqaga", "🔀 Eski/yangi panel"],
    ])


def movie_admin():
    return rk([
        ["➕ Kino / Serial / Drama yuklash"],
        ["✍️ Post yasash", "📢 Kanal posti"],
        ["🔎 Topish / tahrirlash", "➕ Qism qo‘shish"],
        ["📋 Kinolar ro‘yxati", "🏷 Janrlar"],
        ["🎛 Ommaviy holat", "🔔 Yangi kino xabari"],
        ["✉️ So‘ralgan kinolar"],
        ["⬅️ Admin panel", "🗑 Kino o‘chirish"],
    ])


def upload_types():
    return rk([["🎬 Kino", "📺 Serial"], ["🎭 Drama", "🍥 Anime"], ["❌ Bekor qilish"]])


def upload_modes():
    return rk([["📌 Bitta kino"], ["🎚 Bitta kodga variantlar"], ["📦 Ko‘p kino (alohida kodlar)"], ["⬅️ Orqaga"]])


async def channel_menu():
    web = "Yoniq" if await db.get_setting("web_sub", "1") == "1" else "O‘chiq"
    style = "2 ustun" if await db.get_setting("sub_style", "1") == "2" else "1 ustun"
    return rk([
        ["➕ Kanal qo‘shish"], ["📋 Ro‘yxatni ko‘rish"], ["🗑 Kanalni o‘chirish"], ["🔀 Tartib"],
        [f"🌐 Web katalogda obuna: {web}"], [f"⚪ Obuna tugmasi ko‘rinishi: {style}"], ["⬅️ Orqaga"],
    ])


def subscription_types():
    return rk([
        ["📣 Ommaviy / Shaxsiy (Kanal · Guruh)"],
        ["🔐 Shaxsiy / So‘rovli havola"],
        ["🌐 Oddiy havola"],
        ["🤖 Telegram Bot"],
        ["⬅️ Orqaga"],
    ])


def premium_menu():
    return rk([
        ["💡 Holat o‘zgartirish"],
        ["👥 Premium foydalanuvchilar ro‘yxati"],
        ["📋 Premium tariflar"],
        ["➕ Premium berish / Muddatni boshqarish"],
        ["🔐 Premium kanal / guruh"],
        ["⏰ Tugash eslatmasi"],
        ["⬅️ Orqaga"],
    ])


def broadcast_types(): return rk([["💬 Oddiy", "📨 Forward"], ["⬅️ Orqaga"]])
def back(): return rk([["⬅️ Orqaga", "🏠 Asosiy menyu"]])
def skip(): return rk([["⏭ O‘tkazib yuborish"], ["❌ Bekor qilish"]])


def genre(names):
    rows = [[f"🎭 {names[i]}", f"🎭 {names[i + 1]}"] for i in range(0, len(names) - 1, 2)]
    if len(names) % 2:
        rows.append([f"🎭 {names[-1]}"])
    rows += [["➕ Janr qo‘shish"], ["⬅️ Orqaga"]]
    return rk(rows)


def paid(): return rk([["🔒 Tekin", "⭐ Premium"], ["💎 VIP", "💰 Pullik"], ["📞 Aloqada"], ["❌ Bekor qilish"]])
def pay_review(pid): return ik([[("✅ Tasdiqlash", f"pay:ok:{pid}"), ("❌ Rad etish", f"pay:no:{pid}")]])
def user_back(): return back()


async def join(channels=None):
    channels = channels if channels is not None else await db.get_channels()
    per = 2 if await db.get_setting("sub_style", "1") == "2" else 1
    btns = [InlineKeyboardButton(text=c["title"][:60], url=c["url"]) for c in channels
            if (c.get("url") or "").startswith(("https://", "http://"))]
    rows = [btns[i:i + per] for i in range(0, len(btns), per)]
    rows.append([InlineKeyboardButton(text="✅ Tekshirish", callback_data="sub:check")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def movie_card(m, ok, kind, bot_username, channel_url=None, share_on=True):
    rows = []
    if ok:
        rows.append([InlineKeyboardButton(text="▶️ Ko‘rish", callback_data=f"watch:{m['id']}")])
    elif kind == "paid":
        rows.append([InlineKeyboardButton(text=f"💳 Sotib olish — {m.get('price', 0):,} so‘m", callback_data=f"buy_movie:{m['id']}")])
    elif kind == "contact":
        if OWNER_ID:
            rows.append([InlineKeyboardButton(text="📞 Admin bilan bog‘lanish", url=f"tg://user?id={OWNER_ID}")])
    else:
        rows.append([InlineKeyboardButton(text="⭐ Tarif tanlash", callback_data="tariffs")])
    if share_on:
        link = quote(f"https://t.me/{bot_username}?start={m['code']}", safe="")
        text = quote("🎬 " + (m.get("title") or "Kino"), safe="")
        rows.append([InlineKeyboardButton(text="📤 Ulashish", url=f"https://t.me/share/url?url={link}&text={text}")])
    if channel_url and channel_url.startswith("https://t.me/"):
        row = [InlineKeyboardButton(text="📢 Kino kanali", url=channel_url)]
        uname = channel_url.rstrip("/").rsplit("/", 1)[-1]
        if not uname.startswith("+"):
            row.append(InlineKeyboardButton(text="🚀 BOOST", url=f"https://t.me/boost/{uname}"))
        rows.append(row)
    return InlineKeyboardMarkup(inline_keyboard=rows)


def movie_saved(mid):
    return ik([[("➕ Shu kodga yana qism qo‘shish", f"part:add:{mid}")], [("🎚 Variant qo‘shish", f"me:variant:{mid}")], [("✅ Yakunlash", "part:done")]])
