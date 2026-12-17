"""Admin panel — kino, tarif, to‘lov, obuna, foydalanuvchi va xabar boshqaruvi.

Barcha matnli menyu tugmalari FSM holatidan ustun turadi:
menyu tanlanganda avvalgi kiritish jarayoni bekor qilinadi.
"""
import re
import logging
import asyncio
import html
from urllib.parse import urlparse

from aiogram import Router, F, Bot
from aiogram.types import Message, CallbackQuery
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.dispatcher.event.bases import SkipHandler

import db
import keyboards
from config import OWNER_ID, WEBAPP_URL
from channels import check_subscription

router = Router()
log = logging.getLogger(__name__)


class MovieFlow(StatesGroup):
    code = State()
    media = State()
    title = State()
    year = State()
    genre = State()
    description = State()
    cover = State()
    access = State()
    price = State()


class AdminInput(StatesGroup):
    value = State()
    broadcast = State()


class ChannelPostFlow(StatesGroup):
    target = State()
    content = State()


PERMS = {
    "movies": "movies", "channels": "channels", "payments": "payments",
    "users": "users", "stats": "stats", "broadcast": "broadcast",
    "settings": "settings",
}


async def allowed(uid: int, perm: str) -> bool:
    if uid == OWNER_ID:
        return True
    admin = await db.get_admin(uid)
    if not admin:
        return False
    permissions = {x.strip() for x in (admin.get("permissions") or "").split(",") if x.strip()}
    return perm in permissions or "*" in permissions


async def require_message(msg: Message, perm: str) -> bool:
    if await allowed(msg.from_user.id, perm):
        return True
    await msg.answer("⛔ Sizda bu amal uchun ruxsat yo‘q.")
    return False


async def require_call(call: CallbackQuery, perm: str) -> bool:
    if await allowed(call.from_user.id, perm):
        return True
    await call.answer("⛔ Sizda bu amal uchun ruxsat yo‘q.", show_alert=True)
    return False


def admin_kb():
    return keyboards.admin_menu()



async def return_public_home(target, user_id: int, bot: Bot):
    """Oddiy foydalanuvchini asosiy menyuga qaytarishdan oldin kirish huquqini tekshiradi."""
    user = await db.get_user(user_id)
    if user and user.get("is_banned"):
        await target.answer("⛔ Hisobingiz vaqtincha bloklangan.")
        return False
    if not await check_subscription(bot, user_id):
        channels = await db.get_channels()
        show_check = await db.get_setting("subscription_button_visible", "1") == "1"
        await target.answer(
            "📢 Asosiy menyuga qaytish uchun avval majburiy manbalarga obuna bo‘ling:",
            reply_markup=keyboards.join(channels, show_check=show_check),
        )
        return False
    await target.answer("🏠 Asosiy menyu", reply_markup=keyboards.main_menu())
    return True

def _forward_source(msg: Message):
    origin = getattr(msg, "forward_origin", None)
    if origin and getattr(origin, "type", None) == "channel":
        return origin.chat.id, origin.message_id
    chat = getattr(msg, "forward_from_chat", None)
    mid = getattr(msg, "forward_from_message_id", None)
    if chat and mid:
        return chat.id, mid
    return None, None


async def require_movie_flow(msg: Message, state: FSMContext) -> bool:
    """Har bir kino yuklash bosqichida admin huquqini qayta tekshiradi."""
    if await require_message(msg, "movies"):
        return True
    await state.clear()
    return False


def _video_file(msg: Message):
    if msg.video:
        return msg.video.file_id, "video"
    if msg.document and (msg.document.mime_type or "").startswith("video/"):
        return msg.document.file_id, "document"
    return None, None


def _access_label(access, price=0):
    return {
        "free": "🆓 Bepul",
        "paid": f"💰 Alohida pullik · {price:,} so‘m",
        "premium": "⭐ Premium tarif",
        "vip": "💎 VIP tarif",
    }.get(access, "🆓 Bepul")


def _parse_telegram_post_link(value: str):
    """t.me/username/message va t.me/c/channel/message havolalarini ajratadi."""
    raw=(value or "").strip()
    if raw.startswith(("t.me/","www.t.me/","telegram.me/","www.telegram.me/")):
        raw="https://"+raw
    try:
        parsed=urlparse(raw)
        host=(parsed.netloc or "").lower().removeprefix("www.")
        if host not in {"t.me","telegram.me"}:
            return None
        parts=[part for part in parsed.path.strip("/").split("/") if part]
        if parts and parts[0]=="c":
            if len(parts)<3 or not parts[1].isdigit() or not parts[2].isdigit():
                return None
            return {"chat_id":int("-100"+parts[1]),"message_id":int(parts[2])}
        if parts and parts[0]=="s":
            parts=parts[1:]
        if len(parts)<2 or not parts[1].isdigit():
            return None
        username=parts[0]
        if not re.fullmatch(r"[A-Za-z0-9_]{5,32}",username):
            return None
        return {"username":"@"+username,"message_id":int(parts[1])}
    except (TypeError,ValueError):
        return None


async def _resolve_movie_source(msg: Message, bot: Bot):
    """Video file_id, forward yoki Telegram post linkidan kino manbasini oladi."""
    file_id,media_type=_video_file(msg)
    source_chat_id,source_message_id=_forward_source(msg)
    if file_id:
        return file_id,media_type or "video",source_chat_id,source_message_id

    link=_parse_telegram_post_link(msg.text or "")
    if not link:
        return None,None,None,None
    try:
        if link.get("username"):
            chat=await bot.get_chat(link["username"])
            source_chat_id=chat.id
        else:
            source_chat_id=link["chat_id"]
            await bot.get_chat(source_chat_id)
        me=await bot.get_me()
        member=await bot.get_chat_member(source_chat_id,me.id)
        if member.status in ("left","kicked"):
            raise RuntimeError("Bot manba kanal a'zosi emas")
        return None,"video",source_chat_id,link["message_id"]
    except Exception as exc:
        log.warning("Kanal post havolasi tekshirilmadi: %s",exc)
        await msg.answer(
            "❌ Manba kanalga kira olmadim. Botni shu kanal/guruhga administrator qilib qo‘shing, "
            "havolani tekshiring va qayta yuboring."
        )
        return None,None,None,None


# ReplyKeyboard tugmalari va komandalar faol FSM kiritish holatiga tushib qolmasin.
# SkipHandler keyingi mos handlerga o‘tishga imkon beradi.
ADMIN_MENU_TEXTS = {
    "🎬 Kinolar", "📊 Statistika", "📨 Xabar yuborish", "📬 Kanalga post",
    "🔎 Foydalanuvchini topish", "🔐 Majburiy kanallar", "📥 Zayavkalar",
    "⭐ Premium", "ℹ️ Yordam",
    "💎 Premium/VIP sozlash", "💳 To‘lov tizimlari", "📢 Botdagi reklama",
    "👋 Start xabari", "📝 Bot matnlari", "🏷 Tugma nomlari", "⌨️ Pastki menyu",
    "🗂 Kino katalogi (Web ilova)", "↗️ Ulashishga ruxsat", "🔗 Referal",
    "👮 Adminlar", "✨ Qo‘shimcha funksiyalar", "🌐 Web Panel",
    "◀️ Orqaga", "🏠 Asosiy menyu", "⬅️ Admin panel",
    "➕ Kino / Serial / Drama yuklash", "📋 Kinolar ro‘yxati",
    "🔎 Topish / tahrirlash", "➕ Qism qo‘shish", "🗑 Kino o‘chirish",
    "➕ Kanal qo‘shish", "📋 Ro‘yxatni ko‘rish", "🗑 Kanalni o‘chirish",
    "🔀 Tartib", "🌐 Web katalogda obuna: Yoniq", "⚪ Obuna tugmasi ko‘rinishi",
    "💡 Holat o‘zgartirish", "👥 Premium foydalanuvchilar ro‘yxati",
    "📋 Premium tariflar", "➕ Premium berish / Muddatni boshqarish",
    "🔐 Premium kanal / guruh", "⏰ Tugash eslatmasi", "➕ Karta qo‘shish",
    
    
    "❌ Bekor qilish", "💬 Oddiy", "📨 Forward", "🔢 Kino kodi",
    "🔍 Kino qidirish", "🆕 Yangi kinolar", "🔥 Top kinolar", "⭐️ Premium",
    "👤 Profil", "✍️ Post yasash", "📢 Kanal posti", "🏷 Janrlar",
    "🎛 Ommaviy holat", "🔔 Yangi kino xabari", "✉️ So‘ralgan kinolar",
    
}


@router.message(F.text.in_(ADMIN_MENU_TEXTS) | F.text.startswith("/"))
async def reset_fsm_for_menu(msg: Message, state: FSMContext):
    if await state.get_state():
        await state.clear()
    raise SkipHandler


# ── Adminning asosiy oynasi ────────────────────────────────────────────────

@router.message(Command("admin"))
async def admin_home(msg: Message, state: FSMContext):
    await state.clear()
    if msg.from_user.id != OWNER_ID and not await db.get_admin(msg.from_user.id):
        await msg.answer("⛔ Admin ruxsati yo‘q.")
        return
    await msg.answer("🛠 <b>Admin boshqaruv paneli</b>\n\nKerakli bo‘limni tanlang:", reply_markup=admin_kb())


@router.callback_query(F.data == "adm:home")
async def adm_home(call: CallbackQuery, state: FSMContext):
    if not await require_call(call, "settings"):
        return
    await state.clear()
    await call.message.answer("🛠 <b>Admin boshqaruv paneli</b>", reply_markup=admin_kb())
    await call.answer()


@router.callback_query(F.data == "back")
async def callback_back(call: CallbackQuery, state: FSMContext):
    await state.clear()
    if call.from_user.id != OWNER_ID and not await db.get_admin(call.from_user.id):
        return await require_call(call, "settings")
    await call.message.answer("🛠 Admin panel", reply_markup=admin_kb())
    await call.answer()


@router.callback_query(F.data == "home")
async def callback_home(call: CallbackQuery, state: FSMContext, bot: Bot):
    await state.clear()
    if call.from_user.id != OWNER_ID and not await db.get_admin(call.from_user.id):
        await return_public_home(call.message, call.from_user.id, bot)
    else:
        await call.message.answer("🏠 Asosiy menyu", reply_markup=keyboards.main_menu())
    await call.answer()


@router.message(F.text == "⬅️ Orqaga")
async def admin_back_text(msg: Message, state: FSMContext, bot: Bot):
    current = await state.get_state()
    await state.clear()
    if msg.from_user.id != OWNER_ID and not await db.get_admin(msg.from_user.id):
        # Admin router user routerdan oldin ulangan; obunani shu yerda ham tekshiramiz.
        await return_public_home(msg, msg.from_user.id, bot)
        return
    if current and current.startswith("MovieFlow:"):
        await msg.answer("🎬 Kino boshqaruvi", reply_markup=keyboards.movie_admin())
    else:
        await msg.answer("🛠 Admin panel", reply_markup=admin_kb())


@router.message(F.text == "⬅️ Admin panel")
async def return_admin(msg: Message, state: FSMContext):
    await state.clear()
    if msg.from_user.id != OWNER_ID and not await db.get_admin(msg.from_user.id):
        return await msg.answer("⛔ Admin ruxsati yo‘q.")
    await msg.answer("🛠 <b>Admin panel</b>", reply_markup=admin_kb())


@router.message(F.text == "◀️ Orqaga")
async def root_back_text(msg: Message, state: FSMContext):
    await state.clear()
    if msg.from_user.id != OWNER_ID and not await db.get_admin(msg.from_user.id):
        return await msg.answer("⛔ Admin ruxsati yo‘q.")
    await msg.answer("🛠 <b>Admin panel</b>", reply_markup=admin_kb())


@router.message(F.text == "🏠 Asosiy menyu")
async def main_menu_text(msg: Message, state: FSMContext, bot: Bot):
    await state.clear()
    if msg.from_user.id != OWNER_ID and not await db.get_admin(msg.from_user.id):
        await return_public_home(msg, msg.from_user.id, bot)
        return
    await msg.answer("🏠 Asosiy menyu", reply_markup=keyboards.main_menu())


# ── Kino boshqaruvi ────────────────────────────────────────────────────────

@router.callback_query(F.data == "adm:movies")
async def movies_menu(call: CallbackQuery):
    if not await require_call(call, "movies"):
        return
    await call.message.answer("🎬 <b>Kino boshqaruvi</b>", reply_markup=keyboards.movie_admin())
    await call.answer()


@router.message(F.text == "🎬 Kinolar")
async def movie_root_text(msg: Message):
    if not await require_message(msg, "movies"):
        return
    await msg.answer("🎬 <b>Kinolar bo‘limi</b>", reply_markup=keyboards.movie_admin())


@router.callback_query(F.data == "m:add")
async def add_start(call: CallbackQuery, state: FSMContext):
    if not await require_call(call, "movies"):
        return
    await state.clear()
    await state.set_state(MovieFlow.code)
    await call.message.answer("🔢 Takrorlanmaydigan kino kodini kiriting:", reply_markup=keyboards.back())
    await call.answer()


@router.message(F.text == "➕ Kino / Serial / Drama yuklash")
async def upload_type_start(msg: Message, state: FSMContext):
    if not await require_message(msg, "movies"):
        return
    await state.clear()
    await state.update_data(action="choose_upload_type")
    await msg.answer("➕ <b>Nima yuklaysiz?</b>", reply_markup=keyboards.upload_types())


@router.message(F.text.in_({"🎬 Kino", "📺 Serial", "🎭 Drama", "🍥 Anime"}))
async def upload_type_chosen(msg: Message, state: FSMContext):
    if not await require_movie_flow(msg, state):
        return
    data = await state.get_data()
    if data.get("action") != "choose_upload_type":
        return
    await state.update_data(content_type=msg.text, action="choose_upload_mode")
    await msg.answer(
        f"✅ Tanlandi: <b>{msg.text}</b>\n\nYuklash turini tanlang:\n"
        "📌 Bitta kino — bitta kodga asosiy video.\n"
        "🎚 Variantlar — til/sifat variantlari (hali yakunlanmagan).\n"
        "📦 Ko‘p kino — ommaviy yuklash (hali yakunlanmagan).",
        reply_markup=keyboards.upload_modes(),
    )


@router.message(F.text.in_({"📌 Bitta kino", "🎚 Bitta kodga variantlar", "📦 Ko‘p kino (alohida kodlar)"}))
async def upload_mode_chosen(msg: Message, state: FSMContext):
    if not await require_movie_flow(msg, state):
        return
    data = await state.get_data()
    if data.get("action") != "choose_upload_mode":
        return
    mode = msg.text
    await state.update_data(upload_mode=mode)
    if mode != "📌 Bitta kino":
        await msg.answer(
            "⚠️ Bu rejim hali to‘liq ishlab chiqilmagan. Hozircha «📌 Bitta kino» rejimidan foydalaning.",
            reply_markup=keyboards.upload_modes(),
        )
        return
    await state.set_state(MovieFlow.code)
    await msg.answer("🔢 Kino kodini kiriting:", reply_markup=keyboards.back())


@router.message(MovieFlow.code)
async def add_code(msg: Message, state: FSMContext):
    if not await require_message(msg, "movies"):
        await state.clear()
        return
    code = (msg.text or "").strip()
    if not code:
        await msg.answer("Kino kodini matn ko‘rinishida yuboring.")
        return
    if len(code) > 64:
        await msg.answer("Kino kodi 64 belgidan oshmasin.")
        return
    if await db.get_movie(code):
        await msg.answer("❌ Bu kod band. Boshqa kod kiriting.")
        return
    await state.update_data(code=code)
    await state.set_state(MovieFlow.media)
    await msg.answer("🎥 Videoni yuboring yoki kino joylangan Telegram kanal postini forward qiling.")


@router.message(MovieFlow.media)
async def add_media(msg: Message, state: FSMContext, bot: Bot):
    if not await require_movie_flow(msg, state):
        return
    file_id, media_type, chat_id, message_id = await _resolve_movie_source(msg, bot)
    if not file_id and not message_id:
        await msg.answer("❗ Video fayl yuboring, kanal postini forward qiling yoki t.me post havolasini yuboring.")
        return
    await state.update_data(
        video=file_id, media_type=media_type or "video",
        source_chat_id=chat_id, source_message_id=message_id,
    )
    await state.set_state(MovieFlow.title)
    await msg.answer("📝 Kino nomini kiriting yoki «⏭ O‘tkazib yuborish» tugmasini bosing:", reply_markup=keyboards.skip())


@router.message(MovieFlow.title)
async def add_title(msg: Message, state: FSMContext):
    if not await require_movie_flow(msg, state):
        return
    if not msg.text:
        await msg.answer("Kino nomini matn ko‘rinishida yuboring yoki o‘tkazing.")
        return
    title=None if msg.text == "⏭ O‘tkazib yuborish" else msg.text.strip()
    if title and len(title)>250:
        await msg.answer("Kino nomi 250 ta belgidan oshmasin.")
        return
    await state.update_data(title=title)
    await state.set_state(MovieFlow.year)
    await msg.answer("📅 Chiqqan yilini kiriting yoki o‘tkazing:", reply_markup=keyboards.skip())


@router.message(MovieFlow.year)
async def add_year(msg: Message, state: FSMContext):
    if not await require_movie_flow(msg, state):
        return
    if not msg.text:
        await msg.answer("Yilni matn ko‘rinishida yuboring yoki o‘tkazing.")
        return
    year = None if msg.text == "⏭ O‘tkazib yuborish" else msg.text.strip()
    if year and not re.fullmatch(r"[0-9]{4}(?:[-–][0-9]{4})?", year):
        await msg.answer("Yilni 4 raqamda kiriting. Masalan: 2025 yoki 2020-2025.")
        return
    await state.update_data(year=year)
    await state.set_state(MovieFlow.genre)
    await msg.answer("🎭 Janrni tanlang:", reply_markup=keyboards.genre())


@router.message(MovieFlow.genre)
async def add_genre(msg: Message, state: FSMContext):
    if not await require_movie_flow(msg, state):
        return
    value = (msg.text or "").strip()
    data = await state.get_data()
    if not value:
        await msg.answer("Janrni tugmalardan tanlang yoki o‘z janringizni yozing.")
        return
    if value == "➕ Janr qo‘shish":
        await state.update_data(awaiting_custom_genre=True)
        await msg.answer("✍️ Yangi janr nomini yozing:")
        return
    if data.get("awaiting_custom_genre"):
        genre = value
        if len(genre)>80:
            await msg.answer("Janr nomi 80 ta belgidan oshmasin.")
            return
        await state.update_data(awaiting_custom_genre=False)
    elif value in ("⬅️ Orqaga", "◀️ Orqaga"):
        await state.clear()
        await msg.answer("🎬 Kino boshqaruvi", reply_markup=keyboards.movie_admin())
        return
    else:
        genre = value.removeprefix("🎭 ").strip()
    await state.update_data(genre=genre or None)
    await state.set_state(MovieFlow.description)
    await msg.answer("📄 Tavsif yozing yoki o‘tkazing:", reply_markup=keyboards.skip())


@router.message(MovieFlow.description)
async def add_desc(msg: Message, state: FSMContext):
    if not await require_movie_flow(msg, state):
        return
    if not msg.text:
        await msg.answer("Tavsifni matn ko‘rinishida yuboring yoki o‘tkazing.")
        return
    description=None if msg.text == "⏭ O‘tkazib yuborish" else msg.text.strip()
    if description and len(description)>3500:
        await msg.answer("Tavsif 3500 ta belgidan oshmasin.")
        return
    await state.update_data(description=description)
    await state.set_state(MovieFlow.cover)
    await msg.answer("🖼 Poster rasmini yuboring yoki o‘tkazing:", reply_markup=keyboards.skip())


@router.message(MovieFlow.cover)
async def add_cover(msg: Message, state: FSMContext):
    if not await require_movie_flow(msg, state):
        return
    cover = msg.photo[-1].file_id if msg.photo else None
    if msg.text != "⏭ O‘tkazib yuborish" and not cover:
        await msg.answer("Poster rasmi yuboring yoki «⏭ O‘tkazib yuborish»ni bosing.")
        return
    await state.update_data(cover=cover)
    await state.set_state(MovieFlow.access)
    await msg.answer("🔐 Kontent turini tanlang:", reply_markup=keyboards.paid())


async def save_movie(msg: Message, state: FSMContext, price: int = 0):
    if not await require_movie_flow(msg, state):
        return
    data = await state.get_data()
    try:
        mid = await db.add_movie(
            data["code"], data.get("title"), data.get("year"), data.get("genre"),
            data.get("description"), data.get("video"), data.get("cover"),
            data.get("access") != "free", price, data.get("source_chat_id"),
            data.get("source_message_id"), data.get("access", "free"),
            data.get("media_type", "video"),
        )
    except Exception:
        log.exception("Kino bazaga saqlanmadi")
        await msg.answer("❌ Kino saqlanmadi. Ma’lumotlar bazasi xatosi yuz berdi. Qayta urinib ko‘ring.")
        await state.clear()
        return
    label = _access_label(data.get("access"), price)
    await msg.answer(
        f"✅ <b>Kino saqlandi!</b>\n🔢 Kod: <code>{html.escape(str(data['code']))}</code>\n"
        f"🎬 Nom: {html.escape(str(data.get('title') or 'Kiritilmagan'))}\n🔐 Kirish: {label}",
        reply_markup=keyboards.movie_saved(mid),
    )
    if await db.get_setting("new_movie_notifications", "0") == "1":
        users = await db.all_users()
        notice = (
            "🆕 <b>Yangi kino qo‘shildi!</b>\n"
            f"🎬 {html.escape(str(data.get('title') or 'Nomsiz kino'))}\n"
            f"🔢 Kod: <code>{html.escape(str(data['code']))}</code>"
        )
        for user_row in users:
            try:
                await msg.bot.send_message(user_row["user_id"], notice)
            except Exception:
                log.debug("Yangi kino xabari yuborilmadi: %s", user_row["user_id"])
            await asyncio.sleep(0.05)
    await state.clear()


@router.message(MovieFlow.access)
async def access_type(msg: Message, state: FSMContext):
    if not await require_movie_flow(msg, state):
        return
    choices = {
        "🆓 Bepul — hamma uchun": "free",
        "💰 Alohida pullik — bir martalik": "paid",
        "⭐ Premium tarif bilan": "premium",
        "💎 VIP tarif bilan": "vip",
    }
    access = choices.get((msg.text or "").strip())
    if not access:
        await msg.answer("Quyidagi tugmalardan birini tanlang:", reply_markup=keyboards.paid())
        return
    await state.update_data(access=access)
    if access == "paid":
        await state.set_state(MovieFlow.price)
        await msg.answer("💰 Kino narxini so‘mda kiriting:")
    else:
        await save_movie(msg, state, 0)


@router.message(MovieFlow.price)
async def add_price(msg: Message, state: FSMContext):
    if not await require_movie_flow(msg, state):
        return
    try:
        price = int((msg.text or "").replace(" ", "").replace(",", ""))
        if price <= 0 or price > 1_000_000_000_000:
            raise ValueError
    except ValueError:
        await msg.answer("Narx 0 dan katta butun son bo‘lishi kerak. Masalan: 15000.")
        return
    await save_movie(msg, state, price)


async def send_movie_admin_list(target, offset: int = 0):
    rows = await db.movie_list(11, offset)
    if not rows and offset == 0:
        await target.answer("📋 Kino bazasi hozircha bo‘sh.", reply_markup=keyboards.movie_admin())
        return
    if not rows:
        await target.answer("Bu sahifada boshqa kino yo‘q.")
        return
    has_more = len(rows) > 10
    page = rows[:10]
    for movie in page:
        access = movie.get("access_type") or "free"
        if access == "free" and movie.get("is_paid"):
            access = "paid"
        title = html.escape(str(movie.get("title") or "Nomsiz kino"))
        code = html.escape(str(movie.get("code") or ""))
        await target.answer(
            f"🎬 <b>{title}</b>\n🔢 Kod: <code>{code}</code>\n"
            f"👁 Ko‘rish: {int(movie.get('views_count') or 0)}\n"
            f"🔐 {_access_label(access, int(movie.get('price') or 0))}",
            reply_markup=keyboards.ik([
                [
                    ("✏️ Tahrirlash", f"movie:edit:{movie['id']}"),
                    ("🔐 Kirish turi", f"movie:access:{movie['id']}")
                ],
                [
                    ("➕ Qism", f"part:add:{movie['id']}"),
                    ("🗑 O‘chirish", f"movie:delete:{movie['id']}")
                ]
            ]),
        )
    navigation = []
    if offset > 0:
        navigation.append(("⬅️ Oldingi sahifa", f"movie:list:{max(0, offset-10)}"))
    if has_more:
        navigation.append(("Keyingi sahifa ➡️", f"movie:list:{offset+10}"))
    if navigation:
        await target.answer(
            f"📋 Kino ro‘yxati · {offset+1}–{offset+len(page)}",
            reply_markup=keyboards.ik([navigation]),
        )


@router.message(F.text == "📋 Kinolar ro‘yxati")
async def movies_list_text(msg: Message):
    if not await require_message(msg, "movies"):
        return
    await send_movie_admin_list(msg, 0)


@router.callback_query(F.data == "m:list")
async def list_movies_callback(call: CallbackQuery):
    if not await require_call(call, "movies"):
        return
    await send_movie_admin_list(call.message, 0)
    await call.answer()


@router.callback_query(F.data.startswith("movie:list:"))
async def movie_list_page(call: CallbackQuery):
    if not await require_call(call, "movies"):
        return
    try:
        offset = int(call.data.rsplit(":", 1)[1])
        if offset < 0 or offset > 1_000_000:
            raise ValueError
    except ValueError:
        return await call.answer("Sahifa raqami noto‘g‘ri.", show_alert=True)
    await send_movie_admin_list(call.message, offset)
    await call.answer()


@router.callback_query(F.data.startswith("movie:edit:"))
async def movie_edit_menu(call: CallbackQuery, state: FSMContext):
    if not await require_call(call, "movies"):
        return
    try:
        mid = int(call.data.rsplit(":", 1)[1])
    except ValueError:
        return await call.answer("Kino ID noto‘g‘ri.", show_alert=True)
    movie = await db.movie_id(mid)
    if not movie:
        return await call.answer("Kino topilmadi.", show_alert=True)
    title = html.escape(str(movie.get("title") or movie.get("code") or "Kino"))
    await call.message.answer(
        f"✏️ <b>{title}</b>\nQaysi ma’lumotni tahrirlaymiz?",
        reply_markup=keyboards.ik([
            [("🎬 Nomi", f"movie:editfield:{mid}:title"), ("📅 Yili", f"movie:editfield:{mid}:year")],
            [("🎭 Janri", f"movie:editfield:{mid}:genre"), ("📄 Tavsifi", f"movie:editfield:{mid}:description")],
            [("🖼 Poster", f"movie:editfield:{mid}:cover"), ("🎥 Asosiy video", f"movie:editfield:{mid}:media")],
        ]),
    )
    await call.answer()


@router.callback_query(F.data.startswith("movie:editfield:"))
async def movie_edit_field(call: CallbackQuery, state: FSMContext):
    if not await require_call(call, "movies"):
        return
    parts = call.data.split(":")
    if len(parts) != 4:
        return await call.answer("Tahrirlash so‘rovi noto‘g‘ri.", show_alert=True)
    try:
        mid = int(parts[2])
    except ValueError:
        return await call.answer("Kino ID noto‘g‘ri.", show_alert=True)
    field = parts[3]
    if field not in {"title", "year", "genre", "description", "cover", "media"}:
        return await call.answer("Tahrirlash maydoni topilmadi.", show_alert=True)
    movie = await db.movie_id(mid)
    if not movie:
        return await call.answer("Kino topilmadi.", show_alert=True)
    await state.clear()
    await state.set_state(AdminInput.value)
    action = "movie_field_media" if field in {"cover", "media"} else "movie_field_edit"
    await state.update_data(action=action, movie_id=mid, field=field)
    prompts = {
        "title": "🎬 Yangi kino nomini yuboring (250 belgigacha):",
        "year": "📅 Yangi yilni yuboring (masalan, 2025 yoki 2020-2025):",
        "genre": "🎭 Yangi janrni yuboring (80 belgigacha):",
        "description": "📄 Yangi tavsifni yuboring (3500 belgigacha). Bo‘shatish uchun «-» yuboring:",
        "cover": "🖼 Yangi poster rasmini yuboring:",
        "media": "🎥 Yangi video fayl, Telegram kanal postini forward qiling yoki t.me post havolasini yuboring:",
    }
    await call.message.answer(prompts[field])
    await call.answer()


@router.callback_query(F.data.startswith("movie:delete:"))
async def movie_delete_confirm_menu(call: CallbackQuery):
    if not await require_call(call, "movies"):
        return
    try:
        mid = int(call.data.rsplit(":", 1)[1])
    except ValueError:
        return await call.answer("Kino ID noto‘g‘ri.", show_alert=True)
    movie = await db.movie_id(mid)
    if not movie:
        return await call.answer("Kino topilmadi.", show_alert=True)
    title = html.escape(str(movie.get("title") or movie.get("code") or "Kino"))
    await call.message.answer(
        f"⚠️ <b>{title}</b> va uning barcha qismlarini o‘chirishni tasdiqlaysizmi?",
        reply_markup=keyboards.ik([[
            ("✅ Ha, o‘chirish", f"movie:deleteconfirm:{mid}"),
            ("❌ Bekor qilish", f"movie:deletecancel:{mid}")
        ]]),
    )
    await call.answer()


@router.callback_query(F.data.startswith("movie:deleteconfirm:"))
async def movie_delete_confirm(call: CallbackQuery):
    if not await require_call(call, "movies"):
        return
    try:
        mid = int(call.data.rsplit(":", 1)[1])
    except ValueError:
        return await call.answer("Kino ID noto‘g‘ri.", show_alert=True)
    movie = await db.movie_id(mid)
    if not movie:
        return await call.answer("Kino avval o‘chirilgan yoki topilmadi.", show_alert=True)
    await db.delete_movie(mid)
    await call.message.edit_text("🗑 Kino va unga bog‘langan qismlar muvaffaqiyatli o‘chirildi.", reply_markup=None)
    await call.answer("Kino o‘chirildi")


@router.callback_query(F.data.startswith("movie:deletecancel:"))
async def movie_delete_cancel(call: CallbackQuery):
    if not await require_call(call, "movies"):
        return
    await call.message.edit_text("✅ O‘chirish bekor qilindi.", reply_markup=None)
    await call.answer()


@router.callback_query(F.data.startswith("movie:access:"))
async def movie_access_menu(call: CallbackQuery):
    if not await require_call(call, "movies"):
        return
    try:
        mid = int(call.data.rsplit(":", 1)[1])
    except ValueError:
        return await call.answer("Noto‘g‘ri kino ID.", show_alert=True)
    movie = await db.movie_id(mid)
    if not movie:
        return await call.answer("Kino topilmadi.", show_alert=True)
    rows = [
        [("🆓 Bepul", f"movie:setaccess:{mid}:free")],
        [("💰 Alohida pullik", f"movie:setaccess:{mid}:paid")],
        [("⭐ Premium", f"movie:setaccess:{mid}:premium")],
        [("💎 VIP", f"movie:setaccess:{mid}:vip")],
    ]
    await call.message.answer(f"🎬 {movie.get('title') or movie['code']}\nYangi kirish turini tanlang:", reply_markup=keyboards.ik(rows))
    await call.answer()


@router.callback_query(F.data.startswith("movie:setaccess:"))
async def movie_set_access(call: CallbackQuery, state: FSMContext):
    if not await require_call(call, "movies"):
        return
    try:
        _, _, mid, access = call.data.split(":")
        mid = int(mid)
    except (ValueError, TypeError):
        return await call.answer("Noto‘g‘ri so‘rov.", show_alert=True)
    if access not in {"free", "paid", "premium", "vip"}:
        return await call.answer("Noto‘g‘ri kirish turi.", show_alert=True)
    movie = await db.movie_id(mid)
    if not movie:
        return await call.answer("Kino topilmadi.", show_alert=True)
    if access == "paid":
        await state.clear()
        await state.set_state(AdminInput.value)
        await state.update_data(action="movie_price", movie_id=mid)
        await call.message.answer("💰 Yangi bir martalik narxni so‘mda yuboring:")
        await call.answer()
        return
    await db._run(
        "UPDATE movies SET access_type=?,is_paid=? WHERE id=?",
        (access, access != "free", mid),
    )
    await call.message.answer(f"✅ Kino kirish turi yangilandi: {_access_label(access)}.")
    await call.answer("Saqlandi")


@router.message(F.text == "🔎 Topish / tahrirlash")
async def find_movie_text(msg: Message, state: FSMContext):
    if not await require_message(msg, "movies"):
        return
    await state.clear()
    await state.set_state(AdminInput.value)
    await state.update_data(action="edit_movie")
    await msg.answer("🔎 Kino kodi yoki nomini yuboring:")


@router.callback_query(F.data == "m:edit")
async def edit_start(call: CallbackQuery, state: FSMContext):
    if not await require_call(call, "movies"):
        return
    await state.clear()
    await state.set_state(AdminInput.value)
    await state.update_data(action="edit_movie")
    await call.message.answer("Tahrirlanadigan kino kodi yoki nomini yuboring:")
    await call.answer()


@router.message(F.text == "🗑 Kino o‘chirish")
async def delete_movie_text(msg: Message, state: FSMContext):
    if not await require_message(msg, "movies"):
        return
    await state.clear()
    await state.set_state(AdminInput.value)
    await state.update_data(action="delete_movie")
    await msg.answer("🗑 O‘chiriladigan kino kodini yuboring:")


@router.callback_query(F.data == "m:delete")
async def delete_start(call: CallbackQuery, state: FSMContext):
    if not await require_call(call, "movies"):
        return
    await state.clear()
    await state.set_state(AdminInput.value)
    await state.update_data(action="delete_movie")
    await call.message.answer("O‘chiriladigan kino kodini yuboring:")
    await call.answer()


@router.message(F.text == "➕ Qism qo‘shish")
async def add_part_text(msg: Message, state: FSMContext):
    if not await require_message(msg, "movies"):
        return
    await state.clear()
    await state.set_state(AdminInput.value)
    await state.update_data(action="part_movie")
    await msg.answer("Qism qo‘shiladigan kino kodini yuboring:")


@router.callback_query(F.data == "m:part")
async def part_start(call: CallbackQuery, state: FSMContext):
    if not await require_call(call, "movies"):
        return
    await state.clear()
    await state.set_state(AdminInput.value)
    await state.update_data(action="part_movie")
    await call.message.answer("Qism qo‘shiladigan kino kodini yuboring:")
    await call.answer()


@router.callback_query(F.data.startswith("part:add:"))
async def part_add_inline(call: CallbackQuery, state: FSMContext):
    if not await require_call(call, "movies"):
        return
    try:
        mid = int(call.data.rsplit(":", 1)[1])
    except ValueError:
        return await call.answer("Noto‘g‘ri kino ID.", show_alert=True)
    if not await db.movie_id(mid):
        return await call.answer("Kino topilmadi.", show_alert=True)
    await state.clear()
    await state.set_state(AdminInput.value)
    await state.update_data(action="part_media", movie_id=mid)
    await call.message.answer("Shu kodga navbatdagi qism videosini yoki kanal postini yuboring.")
    await call.answer()


@router.callback_query(F.data == "part:done")
async def part_done(call: CallbackQuery, state: FSMContext):
    if not await require_call(call, "movies"):
        return
    await state.clear()
    await call.message.answer("✅ Kino qismlari saqlandi.", reply_markup=keyboards.movie_admin())
    await call.answer()


# ── Umumiy matnli kiritish jarayonlari ──────────────────────────────────────

@router.message(AdminInput.value)
async def admin_input(msg: Message, state: FSMContext, bot: Bot):
    if not msg.text:
        data = await state.get_data()
        if data.get("action") not in {"part_media", "movie_field_media"}:
            await msg.answer("Iltimos, matn yuboring.")
            return
    data = await state.get_data()
    action = data.get("action")
    value = (msg.text or "").strip()
    permission = (
        "movies" if action in {"delete_movie", "part_movie", "part_media", "edit_movie", "edit_title", "movie_price", "movie_field_edit", "movie_field_media"}
        else "payments" if action == "reject_payment"
        else "channels" if action in {"channel_title", "channel_target"}
        else "users" if action in {"find_user", "ban_user", "unban_user", "grant_premium_uid", "grant_premium_days", "grant_premium_kind"}
        else "settings"
    )
    if not action:
        await state.clear()
        await msg.answer("⚠️ Kiritish jarayoni topilmadi. Menyudan amalni qayta tanlang.", reply_markup=admin_kb())
        return
    if not await require_message(msg, permission):
        await state.clear()
        return

    if action == "delete_movie":
        movie = await db.get_movie(value)
        if not movie:
            await msg.answer("❌ Bunday kino kodi topilmadi. Qayta yuboring yoki bekor qiling.")
            return
        title = html.escape(str(movie.get("title") or movie.get("code") or "Kino"))
        await msg.answer(
            f"⚠️ <b>{title}</b> va barcha qismlarini o‘chirishni tasdiqlaysizmi?",
            reply_markup=keyboards.ik([[
                ("✅ Ha, o‘chirish", f"movie:deleteconfirm:{movie['id']}"),
                ("❌ Bekor qilish", f"movie:deletecancel:{movie['id']}")
            ]]),
        )
        await state.clear()

    elif action == "part_movie":
        movie = await db.get_movie(value)
        if not movie:
            await msg.answer("❌ Kod topilmadi. Qayta yuboring.")
            return
        await state.update_data(movie_id=movie["id"], action="part_media")
        await msg.answer("🎥 Qism videosini yuboring yoki kanal postini forward qiling.")

    elif action == "part_media":
        file_id, media_type, chat_id, message_id = await _resolve_movie_source(msg, bot)
        if not file_id and not message_id:
            await msg.answer("❗ Video yuboring, kanal postini forward qiling yoki t.me post havolasini yuboring.")
            return
        try:
            await db.add_part(
                data["movie_id"], file_id, chat_id, message_id,
                media_type or "video"
            )
        except Exception:
            log.exception("Kino qismi bazaga saqlanmadi")
            await msg.answer("❌ Qism saqlanmadi. Videoni yoki kanal postini qayta yuboring.")
            return
        await state.clear()
        await msg.answer(
            "✅ Qo‘shimcha qism saqlandi.",
            reply_markup=keyboards.movie_saved(data["movie_id"])
        )

    elif action == "movie_field_edit":
        field = data.get("field")
        if field not in {"title", "year", "genre", "description"}:
            await state.clear()
            await msg.answer("❌ Tahrirlash maydoni noto‘g‘ri.")
            return
        movie = await db.movie_id(data["movie_id"])
        if not movie:
            await state.clear()
            await msg.answer("❌ Kino topilmadi.")
            return
        if field == "title":
            if not value or len(value) > 250:
                await msg.answer("Kino nomi bo‘sh bo‘lmasin va 250 belgidan oshmasin.")
                return
            new_value = value
        elif field == "year":
            if value and not re.fullmatch(r"[0-9]{4}(?:[-–][0-9]{4})?", value):
                await msg.answer("Yilni 2025 yoki 2020-2025 shaklida kiriting.")
                return
            new_value = value or None
        elif field == "genre":
            if not value or len(value) > 80:
                await msg.answer("Janr 1–80 belgi orasida bo‘lsin.")
                return
            new_value = value.removeprefix("🎭 ").strip()[:80]
        else:
            new_value = None if value == "-" else value
            if new_value and len(new_value) > 3500:
                await msg.answer("Tavsif 3500 belgidan oshmasin.")
                return
        await db._run(f"UPDATE movies SET {field}=? WHERE id=?", (new_value, data["movie_id"]))
        await msg.answer("✅ Kino ma’lumoti yangilandi.", reply_markup=keyboards.movie_admin())
        await state.clear()

    elif action == "movie_field_media":
        field = data.get("field")
        if field not in {"cover", "media"}:
            await state.clear()
            await msg.answer("❌ Media maydoni noto‘g‘ri.")
            return
        if field == "cover":
            if not msg.photo:
                await msg.answer("🖼 Poster sifatida rasm yuboring.")
                return
            await db._run("UPDATE movies SET cover_file_id=? WHERE id=?", (msg.photo[-1].file_id, data["movie_id"]))
        else:
            file_id, media_type, chat_id, message_id = await _resolve_movie_source(msg, bot)
            if not file_id and not message_id:
                await msg.answer("🎥 Video, forward qilingan kanal posti yoki t.me post havolasini yuboring.")
                return
            await db._run(
                "UPDATE movies SET video_file_id=?,media_type=?,source_chat_id=?,source_message_id=? WHERE id=?",
                (file_id, media_type or "video", chat_id, message_id, data["movie_id"]),
            )
        await msg.answer("✅ Kino media fayli yangilandi.", reply_markup=keyboards.movie_admin())
        await state.clear()

    elif action == "edit_movie":
        movie = await db.get_movie(value)
        if not movie:
            found = await db.search_movies(value, limit=1)
            movie = found[0] if found else None
        if not movie:
            await msg.answer("❌ Kino topilmadi. Kod yoki nomni tekshiring.")
            return
        await msg.answer(
            f"✏️ <b>{html.escape(str(movie.get('title') or movie['code']))}</b>\n"
            "Qaysi ma’lumotni tahrirlaymiz?",
            reply_markup=keyboards.ik([
                [("🎬 Nomi", f"movie:editfield:{movie['id']}:title"), ("📅 Yili", f"movie:editfield:{movie['id']}:year")],
                [("🎭 Janri", f"movie:editfield:{movie['id']}:genre"), ("📄 Tavsifi", f"movie:editfield:{movie['id']}:description")],
                [("🖼 Poster", f"movie:editfield:{movie['id']}:cover"), ("🎥 Asosiy video", f"movie:editfield:{movie['id']}:media")],
            ]),
        )
        await state.clear()

    elif action == "movie_price":
        try:
            price = int(value.replace(" ", "").replace(",", ""))
            if price <= 0 or price > 1_000_000_000_000:
                raise ValueError
        except ValueError:
            await msg.answer("Narx 0 dan katta va 1 trillion so‘mdan oshmaydigan butun son bo‘lsin.")
            return
        await db._run(
            "UPDATE movies SET price=?,access_type='paid',is_paid=TRUE WHERE id=?",
            (price, data["movie_id"]),
        )
        await msg.answer(f"✅ Kino alohida pullik qilindi. Narx: <b>{price:,} so‘m</b>.")
        await state.clear()

    elif action == "reject_payment":
        payment = await db.review_payment(data["pid"], msg.from_user.id, "rejected", value or "Sabab ko‘rsatilmagan")
        if not payment:
            await msg.answer("⚠️ Chek topilmadi yoki avval ko‘rib chiqilgan.")
        else:
            try:
                await bot.send_message(payment["user_id"], "❌ To‘lov rad etildi.\nSabab: " + (value or "Sabab ko‘rsatilmagan"))
            except Exception:
                pass
            await msg.answer("✅ Chek rad etildi.")
        await state.clear()

    elif action == "grant_premium_uid":
        try:
            target_uid = int(value)
        except ValueError:
            await msg.answer("Telegram ID faqat raqamlardan iborat bo‘lsin.")
            return
        if not await db.get_user(target_uid):
            await msg.answer("Bu foydalanuvchi botni hali boshlamagan yoki bazada yo‘q.")
            await state.clear()
            return
        await state.update_data(target_uid=target_uid, action="grant_premium_days")
        await msg.answer("Necha kunga berilsin? 1–36500 oralig‘ida kun kiriting:")
    elif action == "grant_premium_days":
        try:
            days = int(value)
            if days < 1 or days > 36500:
                raise ValueError
        except ValueError:
            await msg.answer("Kunlar soni 1–36500 oralig‘ida bo‘lsin.")
            return
        await state.update_data(grant_days=days, action="grant_premium_kind")
        await msg.answer("Tarif turini yozing: premium yoki vip")
    elif action == "grant_premium_kind":
        kind = value.lower()
        if kind not in {"premium", "vip"}:
            await msg.answer("Faqat premium yoki vip deb yozing.")
            return
        await db.activate_tariff(data["target_uid"], data["grant_days"], kind)
        try:
            await bot.send_message(
                data["target_uid"],
                f"🎉 Sizga {kind.upper()} {data['grant_days']} kunga faollashtirildi!"
            )
        except Exception:
            pass
        await msg.answer("✅ Foydalanuvchiga tarif berildi.")
        await state.clear()

    elif action == "ad_title":
        if not value:
            await msg.answer("Reklama sarlavhasini kiriting.")
            return
        await state.update_data(ad_title=value[:150], action="ad_body")
        await msg.answer("📢 Reklama matnini yuboring:")
    elif action == "ad_body":
        if not value:
            await msg.answer("Reklama matni bo‘sh bo‘lmasin.")
            return
        await state.update_data(ad_body=value[:3500], action="ad_button_text")
        await msg.answer("🔗 Tugma nomini kiriting yoki tugmasiz reklama uchun «-» yuboring:")
    elif action == "ad_button_text":
        if value in {"-", "yo‘q", "yoq"}:
            await db.create_advertisement(data["ad_title"], data["ad_body"])
            await msg.answer("✅ Reklama saqlandi va bosh sahifada ko‘rsatiladi.")
            await state.clear()
        elif not value:
            await msg.answer("Tugma nomini kiriting yoki «-» yuboring.")
        else:
            await state.update_data(ad_button_text=value[:64], action="ad_button_url")
            await msg.answer("Tugma ochadigan to‘liq https:// havolani yuboring:")
    elif action == "ad_button_url":
        if not value.startswith(("https://", "http://")):
            await msg.answer("Havola https:// yoki http:// bilan boshlansin.")
            return
        await db.create_advertisement(
            data["ad_title"], data["ad_body"],
            data["ad_button_text"], value[:1000], "home"
        )
        await msg.answer("✅ Reklama va tugma saqlandi. U bosh sahifada ko‘rsatiladi.")
        await state.clear()

    elif action == "bot_text":
        text_key = data.get("text_key")
        if text_key not in {"welcome_text", "help_text", "not_found_text"}:
            await msg.answer("Matn turi topilmadi.")
            await state.clear()
            return
        if not value:
            await msg.answer("Matn bo‘sh bo‘lmasin.")
            return
        await db.set_setting(text_key, value[:4000])
        await msg.answer("✅ Bot matni yangilandi.")
        await state.clear()

    elif action == "tariff_name":
        if not value:
            await msg.answer("Tarif nomini kiriting.")
            return
        await state.update_data(name=value[:100], action="tariff_days")
        await msg.answer("📅 Tarif necha kun amal qiladi? Musbat butun son kiriting:")

    elif action == "tariff_days":
        try:
            days = int(value)
            if days <= 0 or days > 36500:
                raise ValueError
        except ValueError:
            await msg.answer("Kunlar soni 1 dan 36500 gacha bo‘lgan butun son bo‘lsin.")
            return
        await state.update_data(days=days, action="tariff_price")
        await msg.answer("💰 Tarif narxini so‘mda kiriting:")

    elif action == "tariff_price":
        try:
            price = int(value.replace(" ", "").replace(",", ""))
            if price < 0:
                raise ValueError
        except ValueError:
            await msg.answer("Narx 0 yoki undan katta butun son bo‘lsin.")
            return
        await state.update_data(price=price, action="tariff_kind")
        await msg.answer("Tarif turini tanlash uchun «premium» yoki «vip» deb yozing:")

    elif action == "tariff_kind":
        kind = value.lower()
        if kind not in {"premium", "vip"}:
            await msg.answer("Faqat premium yoki vip deb yozing.")
            return
        await db.add_tariff(data["name"], data["days"], data["price"], kind)
        await msg.answer("✅ Tarif yaratildi.", reply_markup=keyboards.premium_menu())
        await state.clear()

    elif action == "card_number":
        number = re.sub(r"[\s-]", "", value)
        if not number.isdigit() or not 13 <= len(number) <= 19:
            await msg.answer("Karta raqamini to‘g‘ri kiriting (13–19 raqam).")
            return
        await state.update_data(number=number, action="card_holder")
        await msg.answer("👤 Karta egasining ism-familiyasini kiriting:")

    elif action == "card_holder":
        if len(value) < 3:
            await msg.answer("Karta egasining ism-familiyasini to‘liq kiriting.")
            return
        await db.add_card(data["number"], value[:120])
        await msg.answer("✅ Karta saqlandi.", reply_markup=keyboards.premium_menu())
        await state.clear()

    elif action == "channel_title":
        if not value:
            await msg.answer("Tugma nomini kiriting.")
            return
        await state.update_data(title=value[:100], action="channel_target")
        await msg.answer("Telegram chat ID, @username yoki to‘liq https:// havolani yuboring:")

    elif action == "channel_target":
        kind = data.get("kind", "telegram")
        raw = value.strip()
        if not raw:
            await msg.answer("Havola yoki chat ID kiriting.")
            return
        if kind == "telegram":
            target = raw
            if "t.me/" in raw:
                tail = raw.split("t.me/", 1)[1].split("?", 1)[0].strip("/")
                if tail.startswith("+") or tail.startswith("joinchat/"):
                    await msg.answer("Yopiq taklif havolasi orqali a’zolikni tekshirib bo‘lmaydi. Bot admin bo‘lgan kanalning -100... ID sini yuboring.")
                    return
                target = tail.split("/", 1)[0]
            target = target.lstrip("@")
            if not (target.startswith("-100") and target[1:].isdigit()) and not re.fullmatch(r"[A-Za-z0-9_]{5,}", target):
                await msg.answer("Kanal @username, t.me/kanal yoki -100... chat ID yuboring.")
                return
            chat_id = target if target.startswith("-100") else "@" + target
            url = raw if raw.startswith(("https://", "http://")) else "https://t.me/" + target.lstrip("@")
            await db.add_channel(data["title"], chat_id, url, "telegram")
        else:
            if not raw.startswith(("https://", "http://")):
                await msg.answer("To‘liq https:// havolani yuboring.")
                return
            await db.add_channel(data["title"], None, raw, "external" if kind == "external" else "bot")
        await msg.answer("✅ Obuna manbasi qo‘shildi.", reply_markup=keyboards.channel_menu())
        await state.clear()

    elif action == "find_user":
        try:
            uid = int(value)
        except ValueError:
            await msg.answer("Telegram ID faqat raqamlardan iborat bo‘lishi kerak.")
            return
        user = await db.get_user(uid)
        if not user:
            await msg.answer("❌ Foydalanuvchi bazadan topilmadi.")
            await state.clear()
            return
        status = "🚫 Bloklangan" if user.get("is_banned") else "🟢 Faol"
        await msg.answer(
            f"👤 <b>Foydalanuvchi</b>\nID: <code>{uid}</code>\n"
            f"Ism: {user.get('full_name') or '—'}\nUsername: @{user.get('username') or '—'}\n"
            f"Holat: {status}",
            reply_markup=keyboards.ik([
                [("🚫 Bloklash", f"user:ban:{uid}"), ("✅ Blokdan chiqarish", f"user:unban:{uid}")],
                [("🔙 Orqaga", "adm:home")],
            ]),
        )
        await state.clear()

    else:
        await msg.answer("⚠️ Bu amal tanilmadi. Admin menyusidan qayta boshlang.")
        await state.clear()


# ── Kino janri bosqichida maxsus tugmalar ──────────────────────────────────

@router.message(F.text == "⏭ O‘tkazib yuborish")
async def skip_flow(msg: Message, state: FSMContext):
    if not await require_movie_flow(msg, state):
        return
    current = await state.get_state()
    transitions = {
        MovieFlow.title.state: (MovieFlow.year, "title", None, "📅 Chiqqan yilini kiriting yoki o‘tkazing:", keyboards.skip()),
        MovieFlow.year.state: (MovieFlow.genre, "year", None, "🎭 Janrni tanlang:", keyboards.genre()),
        MovieFlow.description.state: (MovieFlow.cover, "description", None, "🖼 Poster yuboring yoki o‘tkazing:", keyboards.skip()),
        MovieFlow.cover.state: (MovieFlow.access, "cover", None, "🔐 Kontent turini tanlang:", keyboards.paid()),
    }
    item = transitions.get(current)
    if not item:
        await msg.answer("Bu bosqichda o‘tkazib bo‘lmaydi.")
        return
    next_state, key, value, prompt, markup = item
    await state.update_data(**{key: value})
    await state.set_state(next_state)
    await msg.answer(prompt, reply_markup=markup)


# ── Statistika ─────────────────────────────────────────────────────────────

async def send_stats(target):
    stats = await db.stats()
    await target.answer(
        "📊 <b>Statistika</b>\n\n"
        f"👥 Jami foydalanuvchilar: {stats['users']}\n"
        f"🟢 Faol (30 kun): {stats['active']}\n"
        f"🚫 Bloklangan: {stats['banned']}\n"
        f"🎬 Kinolar: {stats['movies']}\n"
        f"👁 Ko‘rishlar: {stats['views']}\n"
        f"💳 Kutilayotgan cheklar: {stats['pending']}\n"
        f"✅ Tasdiqlangan to‘lovlar: {stats['approved']}\n"
        f"💎 Faol Premium/VIP: {stats['vip']}",
    )


@router.callback_query(F.data == "adm:stats")
async def stats_callback(call: CallbackQuery):
    if not await require_call(call, "stats"):
        return
    await send_stats(call.message)
    await call.answer()


@router.message(F.text == "📊 Statistika")
async def stats_text(msg: Message):
    if not await require_message(msg, "stats"):
        return
    await send_stats(msg)


# ── To‘lovlar, cheklarni ko‘rish va tasdiqlash ───────────────────────────────

@router.callback_query(F.data == "adm:payments")
async def payments(call: CallbackQuery):
    if not await require_call(call, "payments"):
        return
    pending = await db.pending_payments()
    if not pending:
        await call.message.answer("✅ Kutilayotgan cheklar yo‘q.")
    for payment in pending:
        await call.message.answer_photo(
            payment["receipt_file_id"],
            caption=f"💳 Chek #{payment['id']}\n👤 User: {payment['user_id']}\n💰 Summa: {payment['amount']:,} so‘m",
            reply_markup=keyboards.pay_review(payment["id"]),
        )
    await call.answer()


@router.callback_query(F.data.startswith("pay:ok:"))
async def approve_payment(call: CallbackQuery, bot: Bot):
    if not await require_call(call, "payments"):
        return
    try:
        pid = int(call.data.rsplit(":", 1)[1])
    except ValueError:
        return await call.answer("Chek ID noto‘g‘ri.", show_alert=True)

    try:
        payment = await db.approve_payment(pid, call.from_user.id)
    except Exception:
        log.exception("To‘lovni tasdiqlashda tranzaksiya xatosi")
        return await call.answer("To‘lovni tasdiqlashda xato. Qayta urinib ko‘ring.", show_alert=True)
    if not payment:
        return await call.answer("Chek topilmadi yoki avval ko‘rib chiqilgan.", show_alert=True)

    if payment.get("tariff_id"):
        tariff = payment.get("tariff_info") or {}
        note = (
            "✅ To‘lovingiz tasdiqlandi!\n"
            f"{tariff.get('title') or 'Premium'} tarifi "
            f"{tariff.get('days') or 0} kunga faollashtirildi."
        )
    else:
        note = "✅ To‘lovingiz tasdiqlandi! Sotib olgan kinongiz profilingizga biriktirildi."
    try:
        await bot.send_message(payment["user_id"], note)
    except Exception:
        log.exception("To‘lov tasdiqlangach foydalanuvchiga xabar yuborilmadi")
    try:
        await call.message.edit_caption(
            (call.message.caption or "") + "\n\n✅ TASDIQLANDI",
            reply_markup=None,
        )
    except Exception:
        pass
    await call.answer("To‘lov tasdiqlandi")


@router.callback_query(F.data.startswith("pay:no:"))
async def reject_payment_start(call: CallbackQuery, state: FSMContext):
    if not await require_call(call, "payments"):
        return
    try:
        pid = int(call.data.rsplit(":", 1)[1])
    except ValueError:
        return await call.answer("Chek ID noto‘g‘ri.", show_alert=True)
    await state.clear()
    await state.set_state(AdminInput.value)
    await state.update_data(action="reject_payment", pid=pid)
    await call.message.answer("❌ Chekni rad etish sababini yozing:")
    await call.answer()


# ── Tariflar va Premium/VIP ─────────────────────────────────────────────────

@router.callback_query(F.data == "adm:tariffs")
async def tariff_menu_callback(call: CallbackQuery):
    if not await require_call(call, "settings"):
        return
    tariffs = await db.tariffs(False)
    rows = [[(f"{t['title']} — {t['days']} kun / {t['price']:,} so‘m ({t.get('kind', 'premium')})", f"noop:{t['id']}")] for t in tariffs]
    rows.append([("➕ Premium/VIP tarif qo‘shish", "tariff:add")])
    rows.append([("🔙 Orqaga", "adm:home"), ("🏠 Asosiy menyu", "home")])
    await call.message.answer("⭐ <b>Tariflar</b>", reply_markup=keyboards.ik(rows))
    await call.answer()


@router.callback_query(F.data == "tariff:add")
async def tariff_add(call: CallbackQuery, state: FSMContext):
    if not await require_call(call, "settings"):
        return
    await state.clear()
    await state.set_state(AdminInput.value)
    await state.update_data(action="tariff_name")
    await call.message.answer("Tarif nomini yuboring:")
    await call.answer()


@router.message(F.text == "💎 Premium/VIP sozlash")
async def premium_root_text(msg: Message):
    if not await require_message(msg, "settings"):
        return
    tariffs = await db.tariffs(False)
    await msg.answer(
        f"💎 <b>Premium/VIP sozlamalari</b>\n\nTariflar: {len(tariffs)} ta",
        reply_markup=keyboards.premium_menu(),
    )


@router.message(F.text == "📋 Premium tariflar")
async def premium_tariffs_text(msg: Message):
    if not await require_message(msg, "settings"):
        return
    tariffs = await db.tariffs(False)
    if not tariffs:
        await msg.answer("Tariflar hali yaratilmagan.", reply_markup=keyboards.premium_menu())
        return
    lines = ["📋 <b>Premium/VIP tariflari</b>"]
    for tariff in tariffs:
        lines.append(f"• {tariff['title']} — {tariff['days']} kun — {tariff['price']:,} so‘m — {tariff.get('kind', 'premium')}")
    await msg.answer("\n".join(lines), reply_markup=keyboards.premium_menu())


# ── Karta boshqaruvi ────────────────────────────────────────────────────────

async def show_cards(target):
    cards = await db.cards()
    lines = ["💳 <b>To‘lov kartalari</b>"]
    lines.extend(f"• <code>{c['number']}</code> — {c['holder']}" for c in cards)
    if not cards:
        lines.append("Hali karta qo‘shilmagan.")
    await target.answer("\n".join(lines), reply_markup=keyboards.rk([["➕ Karta qo‘shish"], ["⬅️ Orqaga"]]))


@router.message(F.text == "💳 To‘lov tizimlari")
async def payment_systems_text(msg: Message):
    if not await require_message(msg, "settings"):
        return
    await show_cards(msg)


@router.callback_query(F.data == "adm:settings")
async def settings_callback(call: CallbackQuery):
    if not await require_call(call, "settings"):
        return
    fake = await db.get_setting("fake_subscription", "0")
    await call.message.answer(
        "⚙️ <b>Sozlamalar</b>",
        reply_markup=keyboards.ik([
            [("🟢 Soxta obuna ON" if fake == "1" else "⚪ Soxta obuna OFF", "setting:fake")],
            [("➕ Karta qo‘shish", "card:add")],
            [("🔙 Orqaga", "adm:home"), ("🏠 Asosiy menyu", "home")],
        ]),
    )
    await call.answer()


@router.callback_query(F.data == "setting:fake")
async def fake_subscription_toggle(call: CallbackQuery):
    if not await require_call(call, "settings"):
        return
    value = "0" if await db.get_setting("fake_subscription", "0") == "1" else "1"
    await db.set_setting("fake_subscription", value)
    await call.answer("Soxta obuna " + ("yoqildi" if value == "1" else "o‘chirildi"))
    fake = await db.get_setting("fake_subscription", "0")
    await call.message.answer("⚙️ Sozlama yangilandi: " + ("🟢 ON" if fake == "1" else "⚪ OFF"))


@router.callback_query(F.data == "card:add")
async def card_add_callback(call: CallbackQuery, state: FSMContext):
    if not await require_call(call, "settings"):
        return
    await state.clear()
    await state.set_state(AdminInput.value)
    await state.update_data(action="card_number")
    await call.message.answer("💳 Karta raqamini yuboring:")
    await call.answer()


@router.message(F.text == "➕ Karta qo‘shish")
async def card_add_text(msg: Message, state: FSMContext):
    if not await require_message(msg, "settings"):
        return
    await state.clear()
    await state.set_state(AdminInput.value)
    await state.update_data(action="card_number")
    await msg.answer("💳 Karta raqamini yuboring:")


# ── Majburiy obuna manbalari ────────────────────────────────────────────────

@router.callback_query(F.data == "adm:channels")
async def channel_menu_callback(call: CallbackQuery):
    if not await require_call(call, "channels"):
        return
    await call.message.answer(
        "📢 <b>Majburiy obuna manbalari</b>",
        reply_markup=keyboards.ik([
            [("➕ Telegram kanal/guruh", "channel:telegram")],
            [("➕ Tashqi havola", "channel:external")],
            [("➕ Boshqa bot", "channel:bot")],
            [("📋 Ro‘yxat", "channel:list")],
            [("🔙 Orqaga", "adm:home"), ("🏠 Asosiy menyu", "home")],
        ]),
    )
    await call.answer()


@router.message(F.text == "🔐 Majburiy kanallar")
async def channel_root_text(msg: Message):
    if not await require_message(msg, "channels"):
        return
    channels = await db.get_channels()
    await msg.answer(f"🔐 <b>Majburiy obuna manbalari</b>\n\nJami: {len(channels)} ta", reply_markup=keyboards.channel_menu())


@router.message(F.text == "➕ Kanal qo‘shish")
async def channel_add_text(msg: Message):
    if not await require_message(msg, "channels"):
        return
    await msg.answer(
        "Qaysi turdagi obuna manbasini qo‘shamiz?",
        reply_markup=keyboards.ik([
            [("📣 Telegram kanal/guruh", "channel:telegram")],
            [("🌐 Oddiy tashqi havola", "channel:external")],
            [("🤖 Telegram bot", "channel:bot")],
        ]),
    )


@router.callback_query(F.data.startswith("channel:"))
async def channel_action(call: CallbackQuery, state: FSMContext):
    if not await require_call(call, "channels"):
        return
    parts = call.data.split(":")
    action = parts[1] if len(parts) > 1 else ""
    if action == "list":
        channels = await db.get_channels()
        if not channels:
            await call.message.answer("Hozircha obuna manbalari yo‘q.")
        for channel in channels:
            await call.message.answer(
                f"#{channel['id']} · {channel['title']} · {channel['kind']}\n{channel['url']}",
                reply_markup=keyboards.ik([[("🗑 O‘chirish", f"channel:del:{channel['id']}")]]),
            )
    elif action == "del" and len(parts) == 3:
        try:
            cid = int(parts[2])
        except ValueError:
            return await call.answer("Manba ID noto‘g‘ri.", show_alert=True)
        await db.remove_channel(cid)
        await call.message.answer("🗑 Obuna manbasi o‘chirildi.")
    elif action == "move" and len(parts) == 4:
        try:
            cid = int(parts[2])
        except ValueError:
            return await call.answer("Manba ID noto‘g‘ri.", show_alert=True)
        direction = parts[3]
        channels = await db.get_channels()
        index = next((i for i, item in enumerate(channels) if int(item["id"]) == cid), None)
        if index is None or direction not in {"up", "down"}:
            return await call.answer("Tartib amali noto‘g‘ri.", show_alert=True)
        target_index = index - 1 if direction == "up" else index + 1
        if target_index < 0 or target_index >= len(channels):
            return await call.answer("Bu manbani boshqa siljitib bo‘lmaydi.", show_alert=True)
        channels[index], channels[target_index] = channels[target_index], channels[index]
        for position, item in enumerate(channels):
            await db._run("UPDATE channels SET position=? WHERE id=?", (position, item["id"]))
        await call.message.answer("✅ Obuna manbalari tartibi yangilandi.")
    elif action in {"telegram", "external", "bot"}:
        await state.clear()
        await state.set_state(AdminInput.value)
        await state.update_data(action="channel_title", kind=action)
        await call.message.answer("Tugma nomini yozing:")
    else:
        await call.answer("Noma’lum amal.", show_alert=True)
        return
    await call.answer()


@router.message(F.text == "📋 Ro‘yxatni ko‘rish")
async def channel_list_text(msg: Message):
    if not await require_message(msg, "channels"):
        return
    channels = await db.get_channels()
    if not channels:
        await msg.answer("Hozircha majburiy kanal yo‘q.", reply_markup=keyboards.channel_menu())
        return
    for channel in channels:
        await msg.answer(
            f"#{channel['id']} · {channel['title']} · {channel['kind']}\n{channel['url']}",
            reply_markup=keyboards.ik([[("🗑 O‘chirish", f"channel:del:{channel['id']}")]]),
        )


@router.message(F.text == "🗑 Kanalni o‘chirish")
async def channel_delete_text(msg: Message):
    if not await require_message(msg, "channels"):
        return
    channels = await db.get_channels()
    if not channels:
        await msg.answer("O‘chirish uchun kanal yo‘q.")
        return
    for channel in channels:
        await msg.answer(
            f"{channel['id']} — {channel['title']}",
            reply_markup=keyboards.ik([[("🗑 O‘chirish", f"channel:del:{channel['id']}")]]),
        )


# ── Foydalanuvchilar va adminlar ────────────────────────────────────────────

@router.message(F.text == "🔎 Foydalanuvchini topish")
async def find_user_start(msg: Message, state: FSMContext):
    if not await require_message(msg, "users"):
        return
    await state.clear()
    await state.set_state(AdminInput.value)
    await state.update_data(action="find_user")
    await msg.answer("🔎 Foydalanuvchining Telegram ID raqamini yuboring:")


@router.callback_query(F.data.startswith("user:ban:"))
async def user_ban(call: CallbackQuery):
    if not await require_call(call, "users"):
        return
    try:
        uid = int(call.data.rsplit(":", 1)[1])
    except ValueError:
        return await call.answer("ID noto‘g‘ri.", show_alert=True)
    await db.ban(uid, "Admin tomonidan bloklandi")
    await call.message.answer(f"🚫 {uid} bloklandi.")
    await call.answer("Bloklandi")


@router.callback_query(F.data.startswith("user:unban:"))
async def user_unban(call: CallbackQuery):
    if not await require_call(call, "users"):
        return
    try:
        uid = int(call.data.rsplit(":", 1)[1])
    except ValueError:
        return await call.answer("ID noto‘g‘ri.", show_alert=True)
    await db.unban(uid)
    await call.message.answer(f"✅ {uid} blokdan chiqarildi.")
    await call.answer("Blokdan chiqarildi")


@router.callback_query(F.data == "adm:users")
async def users_callback(call: CallbackQuery, state: FSMContext):
    if not await require_call(call, "users"):
        return
    await state.clear()
    await state.set_state(AdminInput.value)
    await state.update_data(action="find_user")
    await call.message.answer("👥 Foydalanuvchining Telegram ID raqamini yuboring:")
    await call.answer()


@router.message(F.text == "👮 Adminlar")
async def admins_text(msg: Message):
    if not await require_message(msg, "settings"):
        return
    rows = await db._all("SELECT user_id,permissions FROM admins ORDER BY user_id")
    if not rows:
        await msg.answer("Hozircha qo‘shimcha admin yo‘q.")
        return
    await msg.answer("👮 <b>Adminlar</b>\n" + "\n".join(f"• <code>{row['user_id']}</code> — {row['permissions']}" for row in rows))


# ── Broadcast: rejim tanlash alohida, kontent alohida ────────────────────────

@router.message(F.text == "📨 Xabar yuborish")
async def broadcast_menu_text(msg: Message, state: FSMContext):
    if not await require_message(msg, "broadcast"):
        return
    await state.clear()
    await msg.answer("📨 Xabar qanday yuborilsin?", reply_markup=keyboards.broadcast_types())


@router.message(F.text.in_({"💬 Oddiy", "📨 Forward"}))
async def broadcast_type_text(msg: Message, state: FSMContext):
    if not await require_message(msg, "broadcast"):
        return
    await state.clear()
    await state.set_state(AdminInput.broadcast)
    await state.update_data(broadcast_mode=msg.text)
    await msg.answer("✍️ Endi foydalanuvchilarga yuboriladigan xabar, rasm yoki videoni yuboring.")


@router.callback_query(F.data == "adm:broadcast")
async def broadcast_start(call: CallbackQuery, state: FSMContext):
    if not await require_call(call, "broadcast"):
        return
    await state.clear()
    await call.message.answer("📨 Xabar yuborish turini tanlang:", reply_markup=keyboards.broadcast_types())
    await call.answer()


@router.message(AdminInput.broadcast)
async def broadcast_send(msg: Message, state: FSMContext, bot: Bot):
    if not await require_message(msg, "broadcast"):
        await state.clear()
        return
    if msg.text and msg.text in ADMIN_MENU_TEXTS:
        await state.clear()
        raise SkipHandler
    data = await state.get_data()
    mode = data.get("broadcast_mode", "💬 Oddiy")
    users = await db.all_users()
    sent = 0
    failed = 0
    await msg.answer(f"⏳ Xabar yuborish boshlandi. Jami: {len(users)} ta foydalanuvchi.")
    for user in users:
        uid = user["user_id"]
        try:
            if mode == "📨 Forward":
                await bot.forward_message(uid, msg.chat.id, msg.message_id)
            else:
                await bot.copy_message(uid, msg.chat.id, msg.message_id)
            sent += 1
        except Exception:
            failed += 1
        await asyncio.sleep(0.05)
    await msg.answer(f"📣 <b>Yuborish yakunlandi</b>\n✅ Yuborildi: {sent}\n⚠️ Yuborilmadi: {failed}")
    await state.clear()


# ── Kanalga post ────────────────────────────────────────────────────────────

@router.message(F.text.in_({"📬 Kanalga post", "📢 Kanal posti", "✍️ Post yasash"}))
async def channel_post_start(msg: Message, state: FSMContext):
    if not await require_message(msg, "broadcast"):
        return
    await state.clear()
    await state.set_state(ChannelPostFlow.target)
    await msg.answer("📬 Post yuboriladigan kanalning @username yoki chat ID sini yuboring:")


@router.message(ChannelPostFlow.target)
async def channel_post_target(msg: Message, state: FSMContext):
    target = (msg.text or "").strip()
    if not target:
        await msg.answer("Kanal @username yoki chat ID sini yuboring.")
        return
    if target.startswith("https://t.me/"):
        target = "@" + target.rsplit("/", 1)[-1].lstrip("@")
    await state.update_data(channel_target=target)
    await state.set_state(ChannelPostFlow.content)
    await msg.answer("✍️ Kanalga joylanadigan matn, rasm yoki videoni yuboring:")


@router.message(ChannelPostFlow.content)
async def channel_post_send(msg: Message, state: FSMContext, bot: Bot):
    if not await require_message(msg, "broadcast"):
        await state.clear()
        return
    data = await state.get_data()
    target = data.get("channel_target")
    try:
        await bot.copy_message(target, msg.chat.id, msg.message_id)
        await msg.answer("✅ Post kanalga yuborildi.")
    except Exception:
        log.exception("Kanalga post yuborilmadi")
        await msg.answer("❌ Post yuborilmadi. Bot kanalga administrator qilib qo‘shilganini va chat ID to‘g‘riligini tekshiring.")
    await state.clear()


# ── So‘rovlar va qo‘shimcha menyular ────────────────────────────────────────

@router.message(F.text.in_({"📥 Zayavkalar", "✉️ So‘ralgan kinolar"}))
async def requests_text(msg: Message):
    if not await require_message(msg, "channels"):
        return
    rows = await db._all("SELECT id,user_id,request_text,status,created_at FROM movie_requests WHERE status='new' ORDER BY id DESC LIMIT 30")
    if not rows:
        await msg.answer("📥 Yangi zayavkalar yo‘q.")
        return
    for row in rows:
        await msg.answer(
            f"📥 Zayavka #{row['id']}\n👤 User: <code>{row['user_id']}</code>\n"
            f"📝 {row['request_text']}",
            reply_markup=keyboards.ik([[("✅ Bajarildi", f"request:done:{row['id']}"), ("❌ Rad etish", f"request:reject:{row['id']}")]]),
        )


@router.callback_query(F.data.startswith("request:"))
async def request_update(call: CallbackQuery):
    if not await require_call(call, "channels"):
        return
    parts = call.data.split(":")
    if len(parts) != 3 or parts[1] not in {"done", "reject"}:
        return await call.answer("Noto‘g‘ri so‘rov.", show_alert=True)
    try:
        rid = int(parts[2])
    except ValueError:
        return await call.answer("ID noto‘g‘ri.", show_alert=True)
    status = "done" if parts[1] == "done" else "rejected"
    result = await db._run("UPDATE movie_requests SET status=? WHERE id=? AND status='new'", (status, rid))
    await call.message.answer("✅ Zayavka yangilandi." if result else "Zayavka topilmadi yoki avval ko‘rilgan.")
    await call.answer()


@router.message(F.text == "🌐 Web Panel")
async def web_panel_text(msg: Message):
    if not await require_message(msg, "settings"):
        return
    from config import WEBAPP_URL
    if WEBAPP_URL:
        await msg.answer("🌐 Web Panel: " + WEBAPP_URL)
    else:
        await msg.answer("🌐 Web Panel manzili hali sozlanmagan.")


@router.message(F.text == "🔗 Referal")
async def referral_text(msg: Message):
    if not await require_message(msg, "settings"):
        return
    username = (await msg.bot.get_me()).username
    await msg.answer(f"🔗 Referal havolangiz:\nhttps://t.me/{username}?start=ref_{msg.from_user.id}")


@router.message(F.text == "📢 Botdagi reklama")
async def ads_text(msg: Message):
    if not await require_message(msg, "settings"):
        return
    ads = await db._all("SELECT id,title,placement,active FROM advertisements ORDER BY id DESC LIMIT 30")
    await msg.answer(
        "📢 <b>Reklama boshqaruvi</b>\nReklama qo‘shish yoki mavjud reklamani yoqish/o‘chirish:",
        reply_markup=keyboards.ik([[("➕ Reklama qo‘shish", "ad:add")]])
    )
    for ad in ads:
        await msg.answer(
            f"#{ad['id']} · {ad.get('title') or 'Nomsiz'} · {ad['placement']} · {'🟢 Faol' if ad['active'] else '⚪ O‘chiq'}",
            reply_markup=keyboards.ik([[
                ("⏸ O‘chirish" if ad["active"] else "▶️ Yoqish", f"ad:toggle:{ad['id']}"),
                ("🗑 O‘chirish", f"ad:delete:{ad['id']}")
            ]])
        )


@router.callback_query(F.data.startswith("ad:"))
async def advertisement_action(call: CallbackQuery, state: FSMContext):
    if not await require_call(call, "settings"):
        return
    parts = call.data.split(":")
    if len(parts) == 2 and parts[1] == "add":
        await state.clear()
        await state.set_state(AdminInput.value)
        await state.update_data(action="ad_title")
        await call.message.answer("📢 Reklama sarlavhasini kiriting:")
    elif len(parts) == 3 and parts[1] in {"toggle", "delete"}:
        try:
            ad_id = int(parts[2])
        except ValueError:
            return await call.answer("Reklama ID noto‘g‘ri.", show_alert=True)
        if parts[1] == "delete":
            await db.delete_advertisement(ad_id)
            await call.message.answer("🗑 Reklama o‘chirildi.")
        else:
            rows = await db._all("SELECT active FROM advertisements WHERE id=?", (ad_id,))
            if not rows:
                return await call.answer("Reklama topilmadi.", show_alert=True)
            await db.set_advertisement_active(ad_id, not bool(rows[0]["active"]))
            await call.message.answer("✅ Reklama holati yangilandi.")
    else:
        return await call.answer("Noto‘g‘ri reklama amali.", show_alert=True)
    await call.answer()


# ── Qo‘shimcha menyular: matnlar, ulashish, katalog va kontent boshqaruvi ──

@router.message(F.text == "👋 Start xabari")
async def start_text_settings(msg: Message, state: FSMContext):
    if not await require_message(msg, "settings"):
        return
    await state.clear()
    await state.set_state(AdminInput.value)
    await state.update_data(action="bot_text", text_key="welcome_text")
    await msg.answer("👋 Yangi /start xabarini yuboring. HTML formatidan foydalanishingiz mumkin:")


@router.message(F.text == "📝 Bot matnlari")
async def bot_texts_menu(msg: Message):
    if not await require_message(msg, "settings"):
        return
    await msg.answer(
        "📝 Qaysi matnni tahrirlaysiz?",
        reply_markup=keyboards.ik([
            [("👋 Start xabari", "bottext:welcome_text")],
            [("ℹ️ Yordam matni", "bottext:help_text")],
            [("❌ Kino topilmadi matni", "bottext:not_found_text")],
        ]),
    )


@router.callback_query(F.data.startswith("bottext:"))
async def bot_text_edit(call: CallbackQuery, state: FSMContext):
    if not await require_call(call, "settings"):
        return
    key = call.data.split(":", 1)[1]
    if key not in {"welcome_text", "help_text", "not_found_text"}:
        return await call.answer("Matn turi noto‘g‘ri.", show_alert=True)
    await state.clear()
    await state.set_state(AdminInput.value)
    await state.update_data(action="bot_text", text_key=key)
    await call.message.answer("Yangi matnni yuboring (HTML qo‘llab-quvvatlanadi):")
    await call.answer()


@router.message(F.text == "↗️ Ulashishga ruxsat")
async def share_setting_text(msg: Message):
    if not await require_message(msg, "settings"):
        return
    current = await db.get_setting("share_enabled", "0")
    value = "0" if current == "1" else "1"
    await db.set_setting("share_enabled", value)
    await msg.answer("🔗 Kino ulashish funksiyasi: " + ("🟢 Yoqildi" if value == "1" else "⚪ O‘chirildi"))


@router.message(F.text == "✨ Qo‘shimcha funksiyalar")
async def extra_features_text(msg: Message):
    if not await require_message(msg, "settings"):
        return
    share = await db.get_setting("share_enabled", "0")
    fake = await db.get_setting("fake_subscription", "0")
    notice = await db.get_setting("new_movie_notifications", "0")
    await msg.answer(
        "✨ <b>Qo‘shimcha funksiyalar</b>\n"
        f"🔗 Ulashish: {'🟢 ON' if share == '1' else '⚪ OFF'}\n"
        f"🧪 Soxta obuna: {'🟢 ON' if fake == '1' else '⚪ OFF'}\n"
        f"🆕 Yangi kino xabari: {'🟢 ON' if notice == '1' else '⚪ OFF'}",
        reply_markup=keyboards.ik([
            [("🔗 Ulashishni almashtirish", "feature:share")],
            [("🧪 Soxta obunani almashtirish", "feature:fake")],
            [("🆕 Yangi kino xabarini almashtirish", "feature:notice")],
        ]),
    )


@router.callback_query(F.data.startswith("feature:"))
async def feature_toggle(call: CallbackQuery):
    if not await require_call(call, "settings"):
        return
    key = {
        "share": "share_enabled",
        "fake": "fake_subscription",
        "notice": "new_movie_notifications",
    }.get(call.data.split(":", 1)[1])
    if not key:
        return await call.answer("Funksiya topilmadi.", show_alert=True)
    value = "0" if await db.get_setting(key, "0") == "1" else "1"
    await db.set_setting(key, value)
    await call.answer("Funksiya " + ("yoqildi" if value == "1" else "o‘chirildi"))
    await call.message.answer(f"✅ Sozlama yangilandi: {'🟢 ON' if value == '1' else '⚪ OFF'}")


@router.message(F.text == "🗂 Kino katalogi (Web ilova)")
async def web_catalog_text(msg: Message):
    if not await require_message(msg, "settings"):
        return
    if WEBAPP_URL:
        await msg.answer("🗂 Web katalog manzili:\n" + WEBAPP_URL)
    else:
        await msg.answer("🗂 Web katalog hali ulanmagan. Hosting Variables ichida WEBAPP_URL manzilini kiriting.")


@router.message(F.text == "🏷 Janrlar")
async def genres_text(msg: Message):
    if not await require_message(msg, "movies"):
        return
    rows = await db._all(
        "SELECT DISTINCT genre FROM movies WHERE genre IS NOT NULL AND TRIM(genre)<>'' ORDER BY genre"
    )
    if not rows:
        await msg.answer("🏷 Kino bazasida janrlar hali yo‘q.")
        return
    await msg.answer("🏷 <b>Kino bazasidagi janrlar:</b>\n" + "\n".join(
        f"• {row['genre']}" for row in rows
    ))


@router.message(F.text == "🎛 Ommaviy holat")
async def bulk_access_menu(msg: Message):
    if not await require_message(msg, "movies"):
        return
    await msg.answer(
        "🎛 Barcha kinolarning kirish turini o‘zgartirish:",
        reply_markup=keyboards.ik([
            [("🆓 Barchasini bepul qilish", "bulkaccess:free")],
            [("⭐ Barchasini Premium qilish", "bulkaccess:premium")],
            [("💎 Barchasini VIP qilish", "bulkaccess:vip")],
            [("🔙 Orqaga", "adm:home")],
        ]),
    )


@router.callback_query(F.data.startswith("bulkaccess:"))
async def bulk_access_apply(call: CallbackQuery):
    if not await require_call(call, "movies"):
        return
    access = call.data.split(":", 1)[1]
    if access not in {"free", "premium", "vip"}:
        return await call.answer("Kirish turi noto‘g‘ri.", show_alert=True)
    await db._run(
        "UPDATE movies SET access_type=?, is_paid=FALSE",
        (access,),
    )
    await call.message.answer(
        "✅ Barcha kinolarning kirish turi yangilandi: " + _access_label(access)
    )
    await call.answer("Saqlandi")


@router.message(F.text == "🔀 Eski/yangi panel")
async def panel_mode_text(msg: Message):
    if not await require_message(msg, "settings"):
        return
    await msg.answer(
        "ℹ️ Hozir loyihada bitta admin panel dizayni faol. Eski panelning alohida ikkinchi dizayni hali kodga qo‘shilmagan."
    )


@router.message(F.text.in_({"🏷 Tugma nomlari", "⌨️ Pastki menyu"}))
async def menu_customization_status(msg: Message):
    if not await require_message(msg, "settings"):
        return
    await msg.answer(
        "ℹ️ Tugma nomlari va pastki menyuni dinamik tahrirlash uchun alohida sozlama muharriri hali to‘liq ulanmagan. Hozirgi tugmalar keyboards.py ichidagi standart nomlardan foydalanadi."
    )



@router.message(F.text == "🔔 Yangi kino xabari")
async def new_movie_notice_toggle(msg: Message):
    if not await require_message(msg, "settings"):
        return
    value = "0" if await db.get_setting("new_movie_notifications", "0") == "1" else "1"
    await db.set_setting("new_movie_notifications", value)
    await msg.answer("🆕 Yangi kino haqida xabar: " + ("🟢 Yoqildi" if value == "1" else "⚪ O‘chirildi"))


@router.message(F.text == "🔀 Tartib")
async def channel_order_menu(msg: Message):
    if not await require_message(msg, "channels"):
        return
    channels = await db.get_channels()
    if not channels:
        await msg.answer("Tartiblash uchun obuna manbalari yo‘q.")
        return
    for index, channel in enumerate(channels):
        rows = []
        if index > 0:
            rows.append(("⬆️ Yuqoriga", f"channel:move:{channel['id']}:up"))
        if index < len(channels) - 1:
            rows.append(("⬇️ Pastga", f"channel:move:{channel['id']}:down"))
        await msg.answer(
            f"{index + 1}. {channel['title']} · {channel['kind']}",
            reply_markup=keyboards.ik([rows] if rows else [[("Tartib o‘zgarmaydi", "noop")]])
        )


@router.message(F.text == "🌐 Web katalogda obuna: Yoniq")
async def web_catalog_subscription_toggle(msg: Message):
    if not await require_message(msg, "channels"):
        return
    value = "0" if await db.get_setting("web_catalog_subscription", "0") == "1" else "1"
    await db.set_setting("web_catalog_subscription", value)
    await msg.answer("🌐 Web katalog obunasi: " + ("🟢 Yoqildi" if value == "1" else "⚪ O‘chirildi"))


@router.message(F.text == "⚪ Obuna tugmasi ko‘rinishi")
async def subscription_button_toggle(msg: Message):
    if not await require_message(msg, "channels"):
        return
    value = "0" if await db.get_setting("subscription_button_visible", "1") == "1" else "1"
    await db.set_setting("subscription_button_visible", value)
    await msg.answer("🔘 Obunani tekshirish tugmasi: " + ("🟢 Ko‘rinadi" if value == "1" else "⚪ Yashiriladi"))


@router.message(F.text == "💡 Holat o‘zgartirish")
async def premium_enabled_toggle(msg: Message):
    if not await require_message(msg, "settings"):
        return
    value = "0" if await db.get_setting("premium_enabled", "1") == "1" else "1"
    await db.set_setting("premium_enabled", value)
    await msg.answer("⭐ Premium/VIP kontent talabi: " + ("🟢 Yoqildi" if value == "1" else "⚪ O‘chirildi; Premium/VIP kinolar bepul ochiladi"))


@router.message(F.text == "👥 Premium foydalanuvchilar ro‘yxati")
async def premium_users_list(msg: Message):
    if not await require_message(msg, "users"):
        return
    rows = await db._all(
        "SELECT user_id,username,full_name,tariff_until,vip_until FROM users "
        "WHERE tariff_until>NOW() OR vip_until>NOW() ORDER BY user_id LIMIT 100"
    )
    if not rows:
        await msg.answer("⭐ Hozir faol Premium/VIP foydalanuvchilar yo‘q.")
        return
    for row in rows:
        await msg.answer(
            f"👤 {row.get('full_name') or '—'} (@{row.get('username') or '—'})\n"
            f"ID: <code>{row['user_id']}</code>\n"
            f"⭐ Premium: {row.get('tariff_until') or '—'}\n💎 VIP: {row.get('vip_until') or '—'}"
        )


@router.message(F.text == "➕ Premium berish / Muddatni boshqarish")
async def grant_premium_start(msg: Message, state: FSMContext):
    if not await require_message(msg, "users"):
        return
    await state.clear()
    await state.set_state(AdminInput.value)
    await state.update_data(action="grant_premium_uid")
    await msg.answer("Premium/VIP beriladigan foydalanuvchining Telegram ID sini yuboring:")


@router.message(F.text == "🔐 Premium kanal / guruh")
async def premium_channel_status(msg: Message):
    if not await require_message(msg, "channels"):
        return
    await msg.answer("🔐 Premium kanal/guruhni alohida boshqarish hali majburiy obuna moduliga ulanmagan. Hozirgi majburiy Telegram kanal/guruh sozlamalari «Majburiy kanallar» bo‘limida.")



@router.message(F.text == "⏰ Tugash eslatmasi")
async def expiry_notice_toggle(msg: Message):
    if not await require_message(msg, "settings"):
        return
    value = "0" if await db.get_setting("expiry_notifications", "1") == "1" else "1"
    await db.set_setting("expiry_notifications", value)
    await msg.answer(
        "⏰ Premium/VIP muddati tugaganda xabar yuborish: "
        + ("🟢 Yoqildi" if value == "1" else "⚪ O‘chirildi")
    )


# ── Bekor qilish ────────────────────────────────────────────────────────────

@router.callback_query(F.data == "cancel")
async def cancel_flow(call: CallbackQuery, state: FSMContext):
    await state.clear()
    await call.message.answer("❌ Amal bekor qilindi.", reply_markup=admin_kb())
    await call.answer()


@router.message(F.text == "❌ Bekor qilish")
async def cancel_text(msg: Message, state: FSMContext):
    await state.clear()
    await msg.answer("❌ Amal bekor qilindi.", reply_markup=admin_kb())
