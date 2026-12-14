"""Admin panel handlerlari"""
import asyncio
import logging
from datetime import datetime, timedelta
from aiogram import Router, F, Bot
from aiogram.types import Message, CallbackQuery
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup

import db
import texts
import keyboards
from config import is_admin, is_owner, ADMIN_IDS

router = Router()
log = logging.getLogger(__name__)

class AdminStates(StatesGroup):
    m_title = State()
    m_code = State()
    m_year = State()
    m_genre = State()
    m_desc = State()
    m_video = State()
    m_price = State()
    reject_reason = State()
    broadcast_text = State()
    del_code = State()

# === ENTRY ===
@router.message(Command("admin"))
async def cmd_admin(msg: Message):
    if not is_admin(msg.from_user.id):
        await msg.answer(texts.NOT_ADMIN)
        return
    await msg.answer(texts.ADMIN_PANEL_OPENED, reply_markup=keyboards.admin_menu())

@router.message(F.text == "⬅️ Chiqish")
async def exit_admin(msg: Message, state: FSMContext):
    await state.clear()
    await msg.answer(texts.BACK_TO_MENU, reply_markup=keyboards.main_menu())

# === STATS ===
@router.message(F.text == "📊 Statistika")
async def admin_stats(msg: Message):
    if not is_admin(msg.from_user.id): return
    s = await db.get_stats()
    await msg.answer(
        f"📊 *Statistika*\n\n"
        f"👥 Foydalanuvchilar: *{s['users']}*\n"
        f"🎬 Kinolar: *{s['movies']}*\n"
        f"⏳ Kutilayotgan to'lovlar: *{s['pending']}*\n"
        f"✅ Tasdiqlangan: *{s['approved']}*",
        parse_mode="Markdown"
    )

# === MOVIES ===
@router.message(F.text == "🎬 Kinolar")
async def admin_movies(msg: Message):
    if not is_admin(msg.from_user.id): return
    await msg.answer("🎬 *Kinolar boshqaruvi*", parse_mode="Markdown",
                     reply_markup=keyboards.movies_admin_kb())

@router.callback_query(F.data == "m_add")
async def m_add_start(call: CallbackQuery, state: FSMContext):
    if not is_admin(call.from_user.id):
        await call.answer("⛔", show_alert=True); return
    await state.set_state(AdminStates.m_title)
    await call.message.answer("📝 Kino *nomini* yozing:", parse_mode="Markdown",
                              reply_markup=keyboards.cancel_kb())
    await call.answer()

@router.message(AdminStates.m_title)
async def m_title(msg: Message, state: FSMContext):
    await state.update_data(title=msg.text)
    await state.set_state(AdminStates.m_code)
    await msg.answer("🔢 Kino *kodini* yozing (masalan `101`):", parse_mode="Markdown")

@router.message(AdminStates.m_code)
async def m_code(msg: Message, state: FSMContext):
    code = msg.text.strip()
    if await db.get_movie_by_code(code):
        await msg.answer("❌ Bu kod mavjud. Boshqa kod:")
        return
    await state.update_data(code=code)
    await state.set_state(AdminStates.m_year)
    await msg.answer("📅 *Yil* (yoki `-`):", parse_mode="Markdown")

@router.message(AdminStates.m_year)
async def m_year(msg: Message, state: FSMContext):
    await state.update_data(year="" if msg.text == "-" else msg.text)
    await state.set_state(AdminStates.m_genre)
    await msg.answer("🎭 *Janr* (yoki `-`):", parse_mode="Markdown")

@router.message(AdminStates.m_genre)
async def m_genre(msg: Message, state: FSMContext):
    await state.update_data(genre="" if msg.text == "-" else msg.text)
    await state.set_state(AdminStates.m_desc)
    await msg.answer("📄 *Tavsif* (yoki `-`):", parse_mode="Markdown")

@router.message(AdminStates.m_desc)
async def m_desc(msg: Message, state: FSMContext):
    await state.update_data(desc="" if msg.text == "-" else msg.text)
    await state.set_state(AdminStates.m_video)
    await msg.answer("🎥 *Videoni* yuboring (yoki `-`):", parse_mode="Markdown")

@router.message(AdminStates.m_video)
async def m_video(msg: Message, state: FSMContext):
    vid = msg.video.file_id if msg.video else ""
    await state.update_data(video=vid)
    await state.set_state(AdminStates.m_price)
    await msg.answer("💰 Bepul yoki pullik?", reply_markup=keyboards.paid_kb())

@router.callback_query(F.data.startswith("paid:"))
async def m_paid(call: CallbackQuery, state: FSMContext):
    val = int(call.data.split(":")[1])
    await state.update_data(is_paid=val)
    await call.answer()
    if val:
        await call.message.answer("💰 *Narxni* yozing (so'm):", parse_mode="Markdown")
    else:
        await state.update_data(price=0)
        await save_movie(call.message, state)

@router.message(AdminStates.m_price)
async def m_price(msg: Message, state: FSMContext):
    try:
        price = int(msg.text.replace(" ", ""))
    except ValueError:
        await msg.answer("❌ Faqat raqam:")
        return
    await state.update_data(price=price)
    await save_movie(msg, state)

async def save_movie(msg: Message, state: FSMContext):
    d = await state.get_data()
    await db.add_movie(
        d["code"], d["title"], d.get("year", ""), d.get("genre", ""),
        d.get("desc", ""), d.get("video", ""), d.get("is_paid", 0), d.get("price", 0)
    )
    await msg.answer(f"✅ Kino qo'shildi!\nKod: `{d['code']}`", parse_mode="Markdown")
    await state.clear()

@router.callback_query(F.data == "m_list")
async def m_list(call: CallbackQuery):
    movies = await db.get_all_movies()
    if not movies:
        await call.message.answer(texts.NO_MOVIES)
        await call.answer(); return
    text = "📃 *Kinolar:*\n\n"
    for m in movies[:30]:
        text += f"`{m['code']}` — {m['title']}\n"
    await call.message.answer(text, parse_mode="Markdown")
    await call.answer()

@router.callback_query(F.data == "m_del")
async def m_del_start(call: CallbackQuery, state: FSMContext):
    if not is_admin(call.from_user.id):
        await call.answer("⛔", show_alert=True); return
    await state.set_state(AdminStates.del_code)
    await call.message.answer("🗑 O'chirish uchun *kino kodini* yozing:", parse_mode="Markdown",
                              reply_markup=keyboards.cancel_kb())
    await call.answer()

@router.message(AdminStates.del_code)
async def m_del_code(msg: Message, state: FSMContext):
    code = msg.text.strip()
    m = await db.get_movie_by_code(code)
    if not m:
        await msg.answer("❌ Bunday kod topilmadi.")
        return
    await db.delete_movie(m["id"])
    await msg.answer(f"✅ `{code}` o'chirildi", parse_mode="Markdown")
    await state.clear()

# === PAYMENTS ===
@router.message(F.text == "💳 To'lovlar")
async def admin_payments(msg: Message):
    if not is_admin(msg.from_user.id): return
    pending = await db.get_pending_payments()
    if not pending:
        await msg.answer("✅ Kutilayotgan to'lovlar yo'q.")
        return
    for p in pending:
        try:
            await msg.answer_photo(
                p["receipt_file_id"],
                caption=(
                    f"💳 *To'lov* #{p['id']}\n"
                    f"👤 Foydalanuvchi: `{p['user_id']}`\n"
                    f"💰 Summa: `{p['amount']} so'm`\n"
                    f"🎬 Kino ID: `{p['movie_id']}`"
                ),
                parse_mode="Markdown", reply_markup=keyboards.pay_kb(p["id"])
            )
        except Exception:
            await msg.answer(f"💳 To'lov #{p['id']} (rasm yo'q)", reply_markup=keyboards.pay_kb(p["id"]))

@router.callback_query(F.data.startswith("pay_ok:"))
async def pay_ok(call: CallbackQuery, bot: Bot):
    if not is_admin(call.from_user.id):
        await call.answer("⛔", show_alert=True); return
    pid = int(call.data.split(":")[1])
    p = await db.get_payment(pid)
    if not p or p["status"] != "pending":
        await call.answer("Bu to'lov allaqachon ko'rilgan", show_alert=True)
        return
    await db.approve_payment(pid, call.from_user.id)

    if p["movie_id"]:
        m = await db.get_movie_by_id(p["movie_id"])
        await db.add_purchase(p["user_id"], p["movie_id"])
        await bot.send_message(p["user_id"], texts.PAYMENT_APPROVED_MSG.format(title=m["title"]))
        if m["video_file_id"]:
            try:
                await bot.send_video(p["user_id"], m["video_file_id"], protect_content=True)
            except Exception:
                pass
    try:
        await call.message.edit_caption(
            caption=(call.message.caption or "") + "\n\n✅ TASDIQLANDI"
        )
    except Exception:
        pass
    await call.answer("✅ Tasdiqlandi")

@router.callback_query(F.data.startswith("pay_no:"))
async def pay_no(call: CallbackQuery, state: FSMContext):
    if not is_admin(call.from_user.id):
        await call.answer("⛔", show_alert=True); return
    pid = int(call.data.split(":")[1])
    await state.set_state(AdminStates.reject_reason)
    await state.update_data(pid=pid)
    await call.message.answer("❌ Rad etish *sababini* yozing:", parse_mode="Markdown")
    await call.answer()

@router.message(AdminStates.reject_reason)
async def reject_reason(msg: Message, state: FSMContext, bot: Bot):
    data = await state.get_data()
    pid = data["pid"]
    p = await db.get_payment(pid)
    await db.reject_payment(pid, msg.from_user.id, msg.text)
    try:
        await bot.send_message(p["user_id"], texts.PAYMENT_REJECTED_MSG.format(reason=msg.text))
    except Exception:
        pass
    await msg.answer(f"✅ To'lov #{pid} rad etildi.")
    await state.clear()

# === USERS ===
@router.message(F.text == "👥 Foydalanuvchilar")
async def admin_users(msg: Message):
    if not is_admin(msg.from_user.id): return
    users = await db.get_all_users()
    await msg.answer(
        f"👥 Faol foydalanuvchilar: *{len(users)}*\n\n"
        f"Ban: `/ban USER_ID SABAB`\n"
        f"Unban: `/unban USER_ID`\n"
        f"VIP: `/vip USER_ID KUN`",
        parse_mode="Markdown"
    )

@router.message(Command("ban"))
async def cmd_ban(msg: Message, bot: Bot):
    if not is_admin(msg.from_user.id): return
    parts = msg.text.split(maxsplit=2)
    if len(parts) < 2:
        await msg.answer("`/ban USER_ID [sabab]`", parse_mode="Markdown"); return
    try:
        uid = int(parts[1])
    except ValueError:
        await msg.answer("❌ ID raqam"); return
    reason = parts[2] if len(parts) > 2 else "Sabab ko'rsatilmagan"
    await db.ban_user(uid, reason)
    await msg.answer(f"🚫 `{uid}` ban qilindi. Sabab: {reason}", parse_mode="Markdown")
    try:
        await bot.send_message(uid, texts.BANNED_BY_ADMIN.format(reason=reason))
    except Exception:
        pass

@router.message(Command("unban"))
async def cmd_unban(msg: Message):
    if not is_admin(msg.from_user.id): return
    parts = msg.text.split()
    if len(parts) != 2:
        await msg.answer("`/unban USER_ID`", parse_mode="Markdown"); return
    try:
        uid = int(parts[1])
    except ValueError:
        await msg.answer("❌ ID raqam"); return
    await db.unban_user(uid)
    await msg.answer(f"✅ `{uid}` unban qilindi", parse_mode="Markdown")

@router.message(Command("vip"))
async def cmd_vip(msg: Message, bot: Bot):
    if not is_admin(msg.from_user.id): return
    parts = msg.text.split()
    if len(parts) != 3:
        await msg.answer("`/vip USER_ID KUN`", parse_mode="Markdown"); return
    try:
        uid = int(parts[1]); days = int(parts[2])
    except ValueError:
        await msg.answer("❌ Xato format"); return
    until = (datetime.now() + timedelta(days=days)).isoformat()
    await db.set_tariff(uid, until)
    await msg.answer(f"✅ `{uid}` ga {days} kun VIP berildi", parse_mode="Markdown")
    try:
        await bot.send_message(uid, texts.VIP_GIVEN.format(days=days))
    except Exception:
        pass

# === BROADCAST ===
@router.message(F.text == "📢 Xabar yuborish")
async def admin_broadcast(msg: Message, state: FSMContext):
    if not is_admin(msg.from_user.id): return
    await state.set_state(AdminStates.broadcast_text)
    await msg.answer("📢 Yuboriladigan *xabarni* yozing:", parse_mode="Markdown",
                     reply_markup=keyboards.cancel_kb())

@router.message(AdminStates.broadcast_text)
async def broadcast_send(msg: Message, state: FSMContext, bot: Bot):
    users = await db.get_all_users()
    sent = 0
    for uid in users:
        if uid == msg.from_user.id:
            continue
        try:
            await bot.send_message(uid, msg.text)
            sent += 1
            await asyncio.sleep(0.05)
        except Exception:
            pass
    await msg.answer(f"✅ Yuborildi: {sent}/{len(users)}")
    await state.clear()

# === SETTINGS ===
@router.message(F.text == "⚙️ Sozlamalar")
async def admin_settings(msg: Message):
    if not is_admin(msg.from_user.id): return
    card = await db.get_active_card()
    card_text = f"`{card['card_number']}` ({card['holder_name']})" if card else "❌ Yo'q"
    await msg.answer(
        f"⚙️ *Sozlamalar*\n\n"
        f"💳 Faol karta: {card_text}\n\n"
        f"Karta: `/setcard 8600... Ism Familiya`\n"
        f"VIP: `/vip USER_ID KUN`\n"
        f"Ban: `/ban USER_ID SABAB`\n"
        f"Kanal: `/addchannel CHAT_ID NOM`\n"
        f"Admin: `/addadmin USER_ID` (owner)",
        parse_mode="Markdown"
    )

@router.message(Command("setcard"))
async def cmd_setcard(msg: Message):
    if not is_admin(msg.from_user.id): return
    parts = msg.text.split(maxsplit=2)
    if len(parts) < 3:
        await msg.answer("`/setcard 8600123456789012 Ism Familiya`", parse_mode="Markdown"); return
    number = parts[1].replace(" ", "")
    if len(number) != 16 or not number.isdigit():
        await msg.answer("❌ Karta raqami 16 ta raqam bo'lishi kerak"); return
    await db.add_card(number, parts[2], msg.from_user.id)
    await msg.answer(f"✅ Karta qo'shildi: `{number[:4]}...{number[-4:]}`", parse_mode="Markdown")

@router.message(Command("addadmin"))
async def cmd_addadmin(msg: Message):
    if not is_owner(msg.from_user.id):
        await msg.answer(texts.ONLY_OWNER); return
    parts = msg.text.split()
    if len(parts) != 2:
        await msg.answer("`/addadmin USER_ID`", parse_mode="Markdown"); return
    try:
        uid = int(parts[1])
    except ValueError:
        await msg.answer("❌ Xato ID"); return
    if uid not in ADMIN_IDS:
        ADMIN_IDS.append(uid)
    await msg.answer(
        f"✅ `{uid}` admin qilindi.\n⚠️ `.env` ga qo'shib botni qayta ishga tushiring.",
        parse_mode="Markdown"
    )

@router.message(Command("addchannel"))
async def cmd_addchannel(msg: Message):
    if not is_admin(msg.from_user.id): return
    parts = msg.text.split(maxsplit=2)
    if len(parts) < 2:
        await msg.answer("`/addchannel -1001234567890 Kanal nomi`", parse_mode="Markdown"); return
    try:
        cid = int(parts[1])
    except ValueError:
        await msg.answer("❌ CHAT_ID raqam (masalan -1001234567890)"); return
    title = parts[2] if len(parts) > 2 else str(cid)
    await db.add_channel(cid, title, "mandatory")
    await msg.answer(f"✅ Majburiy kanal qo'shildi: {title}", parse_mode="Markdown")

@router.message(Command("channels"))
async def cmd_channels(msg: Message):
    if not is_admin(msg.from_user.id): return
    chs = await db.get_channels("mandatory")
    if not chs:
        await msg.answer("Kanallar yo'q"); return
    text = "📢 *Majburiy kanallar:*\n\n"
    for c in chs:
        text += f"ID: `{c['chat_id']}` — {c['title']}\n"
    await msg.answer(text, parse_mode="Markdown")