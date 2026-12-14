"""Foydalanuvchi handlerlari"""
import logging
from aiogram import Router, F, Bot
from aiogram.types import Message, CallbackQuery
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup

import db
import texts
import keyboards
from config import ADMIN_IDS, is_admin
from channels import check_subscription

router = Router()
log = logging.getLogger(__name__)

class UserStates(StatesGroup):
    waiting_receipt = State()

RESERVED = {
    "🔍 Qidiruv", "🆕 Yangi kinolar", "⭐ Top kinolar", "👤 Profil", "ℹ️ Yordam",
    "🎬 Kinolar", "📊 Statistika", "💳 To'lovlar", "👥 Foydalanuvchilar",
    "📢 Xabar yuborish", "⚙️ Sozlamalar", "⬅️ Chiqish"
}

# === MIDDLEWARE: ban ===
@router.message.middleware()
async def ban_middleware(handler, event: Message, data):
    user = await db.get_user(event.from_user.id)
    if user and user["is_banned"]:
        await event.answer(texts.BANNED)
        return
    return await handler(event, data)

# === START ===
@router.message(Command("start"))
async def cmd_start(msg: Message, bot: Bot):
    await db.add_user(msg.from_user.id, msg.from_user.username, msg.from_user.full_name)

    # Majburiy obuna
    if not await check_subscription(bot, msg.from_user.id):
        channels = await db.get_channels("mandatory")
        text = "📢 *Majburiy obunalar:*\n\n"
        for ch in channels:
            text += f"• {ch['title']}\n"
        text += "\nObuna bo'lib, /start ni qayta bosing."
        await msg.answer(text, parse_mode="Markdown")
        return

    await msg.answer(texts.WELCOME, parse_mode="Markdown", reply_markup=keyboards.main_menu())
    if is_admin(msg.from_user.id):
        await msg.answer(texts.ADMIN_PANEL_OPENED, reply_markup=keyboards.admin_menu())

# === HELP ===
@router.message(Command("help"))
@router.message(F.text == "ℹ️ Yordam")
async def cmd_help(msg: Message):
    await msg.answer(texts.HELP, parse_mode="Markdown")

# === PROFILE ===
@router.message(Command("profile"))
@router.message(F.text == "👤 Profil")
async def cmd_profile(msg: Message):
    u = await db.get_user(msg.from_user.id)
    if not u:
        await msg.answer(texts.PROFILE_NOT_FOUND)
        return
    status = "⭐ VIP" if u["tariff_until"] else "🆓 FREE"
    text = (
        f"👤 *Profil*\n\n"
        f"ID: `{u['user_id']}`\n"
        f"Ism: {u['full_name'] or 'N/A'}\n"
        f"Holat: {status}\n"
    )
    if u["tariff_until"]:
        text += f"Tarif tugashi: `{u['tariff_until']}`\n"
    await msg.answer(text, parse_mode="Markdown")

# === NEW ===
@router.message(Command("new"))
@router.message(F.text == "🆕 Yangi kinolar")
async def new_movies(msg: Message):
    movies = await db.get_new_movies()
    if not movies:
        await msg.answer(texts.NO_MOVIES)
        return
    for m in movies:
        await send_movie_card(msg, m)

# === TOP ===
@router.message(Command("top"))
@router.message(F.text == "⭐ Top kinolar")
async def top_movies(msg: Message):
    movies = await db.get_top_movies()
    if not movies:
        await msg.answer(texts.NO_MOVIES)
        return
    for m in movies:
        await send_movie_card(msg, m)

# === SEARCH ===
@router.message(F.text == "🔍 Qidiruv")
async def search_prompt(msg: Message):
    await msg.answer(texts.SEARCH_PROMPT)

async def send_movie_card(msg: Message, m):
    text = f"🎬 *{m['title']}*\n"
    if m["year"]: text += f"📅 Yil: {m['year']}\n"
    if m["genre"]: text += f"🎭 Janr: {m['genre']}\n"
    if m["description"]: text += f"\n{m['description']}\n"
    if m["is_paid"]:
        text += f"\n💰 Narx: *{m['price']} so'm*"
    await msg.answer(
        text, parse_mode="Markdown",
        reply_markup=keyboards.movie_kb(m["id"], m["is_paid"], m["price"])
    )

# === CODE SEARCH ===
@router.message(F.text.regexp(r"^\d+$"))
async def handle_code(msg: Message):
    m = await db.get_movie_by_code(msg.text.strip())
    if m:
        await send_movie_card(msg, m)
    else:
        await msg.answer(texts.NOT_FOUND)

# === TEXT SEARCH ===
@router.message(F.text & ~F.text.startswith("/"))
async def handle_text(msg: Message, state: FSMContext):
    if await state.get_state():
        return
    if msg.text in RESERVED:
        return
    movies = await db.search_movies(msg.text.strip())
    if not movies:
        await msg.answer(texts.NOT_FOUND)
        return
    for m in movies:
        await send_movie_card(msg, m)

# === WATCH ===
@router.callback_query(F.data.startswith("watch:"))
async def cb_watch(call: CallbackQuery, state: FSMContext, bot: Bot):
    mid = int(call.data.split(":")[1])
    m = await db.get_movie_by_id(mid)
    if not m:
        await call.answer("Kino topilmadi", show_alert=True)
        return

    if not await check_subscription(bot, call.from_user.id):
        await call.answer("Avval majburiy kanallarga obuna bo'ling", show_alert=True)
        return

    uid = call.from_user.id
    u = await db.get_user(uid)

    if m["is_paid"]:
        is_vip = u["tariff_until"] is not None
        purchased = await db.has_purchased(uid, mid)
        if not (is_vip or purchased):
            card = await db.get_active_card()
            if not card:
                await call.message.answer(texts.NO_CARD)
                await call.answer()
                return
            await state.set_state(UserStates.waiting_receipt)
            await state.update_data(movie_id=mid, amount=m["price"])
            await call.message.answer(
                f"💳 *To'lov uchun karta:*\n\n"
                f"Karta: `{card['card_number']}`\n"
                f"Egasi: {card['holder_name']}\n"
                f"Summa: *{m['price']} so'm*\n\n"
                f"To'lovni amalga oshirib, *chek rasmini* yuboring.",
                parse_mode="Markdown",
                reply_markup=keyboards.cancel_kb()
            )
            await call.answer()
            return

    await call.answer()
    if m["video_file_id"]:
        try:
            await call.message.answer_video(m["video_file_id"], protect_content=True)
        except Exception:
            await call.message.answer(texts.VIDEO_SEND_ERROR.format(title=m["title"]))
    else:
        await call.message.answer(texts.VIDEO_NOT_LOADED.format(title=m["title"]))
    await db.increment_views(mid)
    await db.log_view(uid, mid)

# === RECEIPT ===
@router.message(UserStates.waiting_receipt, F.photo)
async def receipt_photo(msg: Message, state: FSMContext):
    data = await state.get_data()
    mid = data.get("movie_id")
    amount = data.get("amount")
    file_id = msg.photo[-1].file_id

    if await db.count_pending_payment(msg.from_user.id) >= 3:
        await msg.answer(texts.TOO_MANY_PENDING)
        return

    pid = await db.add_payment(msg.from_user.id, mid, amount, file_id)

    for aid in ADMIN_IDS:
        try:
            await msg.bot.send_photo(
                aid, photo=file_id,
                caption=(
                    f"💳 *Yangi chek!* #{pid}\n\n"
                    f"👤 Foydalanuvchi: `{msg.from_user.id}`\n"
                    f"🎬 Kino ID: `{mid}`\n"
                    f"💰 Summa: `{amount} so'm`"
                ),
                parse_mode="Markdown", reply_markup=keyboards.pay_kb(pid)
            )
        except Exception as e:
            log.error(f"Admin {aid} ga yuborilmadi: {e}")

    await msg.answer(texts.RECEIPT_SENT)
    await state.clear()

@router.message(UserStates.waiting_receipt)
async def receipt_wrong(msg: Message):
    await msg.answer(texts.RECEIPT_WRONG, parse_mode="Markdown")

@router.callback_query(F.data == "cancel")
async def cb_cancel(call: CallbackQuery, state: FSMContext):
    await state.clear()
    await call.message.edit_text(texts.CANCELLED)
    await call.answer()