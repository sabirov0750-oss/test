"""Foydalanuvchi menyusi: kino kodi, nom bo‘yicha qidiruv va premium."""
from aiogram import Router,F,Bot
from aiogram.types import Message
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State,StatesGroup
import db,keyboards,texts
from channels import check_subscription
router=Router()
class UserFlow(StatesGroup): code=State(); search=State(); receipt=State()
async def gate(msg,bot):
    if await check_subscription(bot,msg.from_user.id): return True
    ch=await db.get_channels()
    await msg.answer("📢 Botdan foydalanish uchun avval quyidagi kanallarga obuna bo‘ling:",reply_markup=keyboards.join(ch))
    return False
async def card(target,m):
    title=m["title"] or "Nomsiz kino"
    caption=f"🎬 <b>{title}</b>\n🔢 Kod: <code>{m['code']}</code>"
    if m["year"]: caption+=f"\n📅 {m['year']}"
    if m["genre"]: caption+=f"\n🎭 {m['genre']}"
    if m["description"]: caption+=f"\n\n{m['description']}"
    if m["is_paid"]: caption+="\n\n💎 Premium kino"
    if m["cover_file_id"]: await target.answer_photo(m["cover_file_id"],caption=caption,reply_markup=keyboards.movie_card(m["id"]))
    else: await target.answer(caption,reply_markup=keyboards.movie_card(m["id"]))
@router.message(Command("start"))
async def start(msg:Message,bot:Bot):
    args=msg.text.split(maxsplit=1); ref=None
    if len(args)>1 and args[1].startswith("ref_"):
        try: ref=int(args[1][4:])
        except ValueError: pass
    await db.add_user(msg.from_user.id,msg.from_user.username,msg.from_user.full_name,ref)
    if not await gate(msg,bot): return
    await msg.answer(texts.WELCOME,reply_markup=keyboards.main_menu())
    if len(args)>1 and args[1].isdigit(): await show_code(msg,args[1])
async def show_code(msg,code):
    m=await db.get_movie(code)
    if not m: await msg.answer(texts.NOT_FOUND); return
    await card(msg,m)
@router.message(F.text=="🔢 Kino kodi")
async def ask_code(msg,state: FSMContext):
    await state.set_state(UserFlow.code); await msg.answer("🔢 Kino kodini yuboring:",reply_markup=keyboards.back())
@router.message(UserFlow.code)
async def code_input(msg,state: FSMContext,bot:Bot):
    if msg.text=="🏠 Asosiy menyu": await state.clear(); await msg.answer("Asosiy menyu",reply_markup=keyboards.main_menu()); return
    if not await gate(msg,bot): return
    await show_code(msg,(msg.text or "").strip()); await state.clear()
@router.message(F.text=="🔍 Kino qidirish")
async def ask_search(msg,state: FSMContext):
    await state.set_state(UserFlow.search); await msg.answer("🔍 Kino nomini yozing:",reply_markup=keyboards.back())
@router.message(UserFlow.search)
async def search(msg,state: FSMContext,bot:Bot):
    if msg.text=="🏠 Asosiy menyu": await state.clear(); await msg.answer("Asosiy menyu",reply_markup=keyboards.main_menu()); return
    if not await gate(msg,bot): return
    found=await db.search_movies((msg.text or "").strip())
    if not found: await msg.answer(texts.NOT_FOUND)
    else:
        for m in found: await card(msg,m)
    await state.clear()
@router.message(F.text=="🆕 Yangi kinolar")
async def newest(msg,bot):
    if not await gate(msg,bot): return
    rows=await db.new_movies()
    if not rows: await msg.answer("Hozircha yangi kinolar yo‘q.")
    for m in rows: await card(msg,m)
@router.message(F.text=="🔥 Top kinolar")
async def top(msg,bot):
    if not await gate(msg,bot): return
    rows=await db.top_movies()
    if not rows: await msg.answer("Hozircha statistika yo‘q.")
    for m in rows: await card(msg,m)
@router.message(F.text=="👤 Profil")
async def profile(msg):
    u=await db.get_user(msg.from_user.id)
    await msg.answer(f"👤 <b>Profil</b>\n🆔 ID: <code>{msg.from_user.id}</code>\n⭐ Premium: {u['tariff_until'] or 'Faol emas'}",reply_markup=keyboards.back())
@router.message(F.text=="ℹ️ Yordam")
async def help_msg(msg): await msg.answer(texts.HELP,reply_markup=keyboards.back())
@router.message(F.text=="⭐ Premium")
async def premium(msg):
    ts=await db.tariffs()
    if not ts: await msg.answer("Hozircha tariflar mavjud emas."); return
    rows=[[ (f"{t['title']} — {t['days']} kun / {t['price']:,} so‘m",f"tariff:{t['id']}") ] for t in ts]
    rows.append([("🏠 Asosiy menyu","home")])
    await msg.answer("⭐ Premium tarifni tanlang:",reply_markup=keyboards.ik(rows))
@router.callback_query(F.data=="sub:check")
async def sub_check(call,bot):
    if await check_subscription(bot,call.from_user.id):
        await call.message.answer(texts.WELCOME,reply_markup=keyboards.main_menu()); await call.answer("✅ Obuna tasdiqlandi")
    else: await call.answer("Hali barcha Telegram kanallarga obuna bo‘lmagansiz.",show_alert=True)
@router.callback_query(F.data.startswith("watch:"))
async def watch(call,bot:Bot):
    if not await check_subscription(bot,call.from_user.id): await call.answer("Avval majburiy obunani bajaring.",show_alert=True); return
    mid=int(call.data.split(":")[1]); m=await db.movie_id(mid)
    if not m: await call.answer("Kino topilmadi",show_alert=True); return
    if m["is_paid"] and not await db.has_premium(call.from_user.id):
        await call.message.answer("💎 Bu kino Premium. Premium bo‘limidan tarif tanlang."); await call.answer(); return
    try:
        if m["video_file_id"]: await call.message.answer_video(m["video_file_id"],protect_content=bool(m["is_paid"]))
        for p in await db.parts(mid): await call.message.answer_video(p["video_file_id"],caption=f"{p['part_no']}-qism",protect_content=bool(m["is_paid"]))
        await db.record_view(call.from_user.id,mid)
    except Exception: await call.message.answer("Videoni yuborishda xatolik yuz berdi.")
    await call.answer()
@router.callback_query(F.data.startswith("tariff:"))
async def choose_tariff(call,state: FSMContext):
    tid=int(call.data.split(":")[1]); ts=await db.tariffs(); t=next((x for x in ts if x["id"]==tid),None); cs=await db.cards()
    if not t or not cs: await call.answer("Tarif yoki karta sozlanmagan.",show_alert=True); return
    await state.set_state(UserFlow.receipt); await state.update_data(tariff_id=tid,amount=t["price"])
    for c in cs: await call.message.answer(f"💳 <b>{t['title']}</b>\nKarta: <code>{c['number']}</code>\nEgasi: {c['holder']}\nSumma: <b>{t['price']:,} so‘m</b>\n\nTo‘lovdan so‘ng chek rasmini yuboring.")
    await call.answer()
@router.message(UserFlow.receipt,F.photo)
async def receipt(msg,state: FSMContext):
    d=await state.get_data(); pid=await db.payment(msg.from_user.id,d["tariff_id"],None,d["amount"],msg.photo[-1].file_id)
    admins=await db._all("SELECT user_id FROM admins")
    from config import OWNER_ID
    targets={OWNER_ID}|{a["user_id"] for a in admins}
    for uid in targets:
        try: await msg.bot.send_photo(uid,msg.photo[-1].file_id,caption=f"Chek #{pid}\nUser: {msg.from_user.id}\nSumma: {d['amount']}",reply_markup=keyboards.pay_review(pid))
        except Exception: pass
    await msg.answer("✅ Chek qabul qilindi. Admin tasdiqlashini kuting."); await state.clear()
@router.message(F.text.regexp(r"^\d+$"))
async def raw_code(msg,bot):
    if await gate(msg,bot): await show_code(msg,msg.text.strip())
