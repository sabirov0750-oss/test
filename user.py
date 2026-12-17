"""Foydalanuvchi oqimi: kod, katalog, premium va Telegram manba postidan video."""
from aiogram import Router,F,Bot
from aiogram.types import Message
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State,StatesGroup
import db,keyboards,texts
from channels import check_subscription
router=Router()

class UserFlow(StatesGroup):
    code=State()
    search=State()
    receipt=State()

async def gate(msg,bot):
    if await check_subscription(bot,msg.from_user.id):
        u=await db.get_user(msg.from_user.id)
        if u and u.get("is_banned"):
            await msg.answer("⛔ Hisobingiz vaqtincha bloklangan.")
            return False
        return True
    await msg.answer("📢 Botdan foydalanish uchun avval quyidagi manbalarga obuna bo‘ling:",reply_markup=keyboards.join(await db.get_channels()))
    return False

async def card(target,m):
    title=m.get("title") or "Nomsiz kino"
    caption=f"🎬 <b>{title}</b>\n🔢 Kod: <code>{m['code']}</code>"
    if m.get("year"): caption+=f"\n📅 {m['year']}"
    if m.get("genre"): caption+=f"\n🎭 {m['genre']}"
    if m.get("description"): caption+=f"\n\n{m['description']}"
    if m.get("access_type") in ("premium","vip") or m.get("is_paid"): caption+="\n\n💎 Pullik kontent"
    if m.get("cover_file_id"):
        await target.answer_photo(m["cover_file_id"],caption=caption,reply_markup=keyboards.movie_card(m["id"]))
    else:
        await target.answer(caption,reply_markup=keyboards.movie_card(m["id"]))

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
    if not m:
        await msg.answer(texts.NOT_FOUND)
        return
    await card(msg,m)

@router.message(F.text=="🔢 Kino kodi")
async def ask_code(msg,state:FSMContext):
    await state.set_state(UserFlow.code)
    await msg.answer("🔢 Kino kodini yuboring:",reply_markup=keyboards.back())

@router.message(UserFlow.code)
async def code_input(msg,state:FSMContext,bot:Bot):
    if msg.text=="🏠 Asosiy menyu":
        await state.clear(); await msg.answer("Asosiy menyu",reply_markup=keyboards.main_menu()); return
    if not await gate(msg,bot): return
    await show_code(msg,(msg.text or "").strip())
    await state.clear()

@router.message(F.text=="🔍 Kino qidirish")
async def ask_search(msg,state:FSMContext):
    await state.set_state(UserFlow.search)
    await msg.answer("🔍 Kino nomini yozing:",reply_markup=keyboards.back())

@router.message(UserFlow.search)
async def search(msg,state:FSMContext,bot:Bot):
    if msg.text=="🏠 Asosiy menyu":
        await state.clear(); await msg.answer("Asosiy menyu",reply_markup=keyboards.main_menu()); return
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
async def profile(msg,bot):
    if not await gate(msg,bot): return
    u=await db.get_user(msg.from_user.id)
    premium=u.get("tariff_until").strftime("%d.%m.%Y %H:%M") if u and u.get("tariff_until") else "Faol emas"
    vip=u.get("vip_until").strftime("%d.%m.%Y %H:%M") if u and u.get("vip_until") else "Faol emas"
    await msg.answer(f"👤 <b>Profil</b>\n🆔 ID: <code>{msg.from_user.id}</code>\n⭐ Premium: {premium}\n💎 VIP: {vip}",reply_markup=keyboards.back())

@router.message(F.text=="ℹ️ Yordam")
async def help_msg(msg): await msg.answer(texts.HELP,reply_markup=keyboards.back())

@router.message(F.text=="⭐ Premium")
async def premium(msg,bot):
    if not await gate(msg,bot): return
    ts=await db.tariffs()
    if not ts: await msg.answer("Hozircha tariflar mavjud emas."); return
    rows=[[(f"{'💎 VIP' if t.get('kind')=='vip' else '⭐ Premium'} · {t['title']} — {t['days']} kun / {t['price']:,} so‘m",f"tariff:{t['id']}")] for t in ts]
    rows.append([("🏠 Asosiy menyu","home")])
    await msg.answer("⭐ Premium yoki VIP tarifini tanlang:",reply_markup=keyboards.ik(rows))

@router.callback_query(F.data=="sub:check")
async def sub_check(call,bot):
    u=await db.get_user(call.from_user.id)
    if u and u.get("is_banned"):
        await call.answer("Hisobingiz bloklangan.",show_alert=True); return
    if await check_subscription(bot,call.from_user.id):
        await call.message.answer(texts.WELCOME,reply_markup=keyboards.main_menu())
        await call.answer("✅ Obuna tasdiqlandi")
    else:
        await call.message.answer("📢 Hali barcha majburiy Telegram kanallarga obuna bo‘lmagansiz.",reply_markup=keyboards.join(await db.get_channels()))
        await call.answer("Obunani tekshirib bo‘lmadi.",show_alert=True)

@router.callback_query(F.data=="home")
async def user_home(call):
    await call.message.answer("🏠 Asosiy menyu",reply_markup=keyboards.main_menu())
    await call.answer()

async def send_source(bot,chat_id,message_id,user_id,protect=False):
    await bot.copy_message(chat_id=user_id,from_chat_id=chat_id,message_id=message_id,protect_content=protect)

@router.callback_query(F.data.startswith("watch:"))
async def watch(call,bot:Bot):
    user=await db.get_user(call.from_user.id)
    if user and user.get("is_banned"):
        await call.answer("Hisobingiz bloklangan.",show_alert=True); return
    if not await check_subscription(bot,call.from_user.id):
        await call.message.answer("📢 Kinoni ko‘rish uchun avval majburiy manbalarga obuna bo‘ling:",reply_markup=keyboards.join(await db.get_channels()))
        await call.answer("Majburiy obuna kerak.",show_alert=True); return
    mid=int(call.data.split(":")[1]); m=await db.movie_id(mid)
    if not m: await call.answer("Kino topilmadi",show_alert=True); return
    u=await db.get_user(call.from_user.id)
    access=m.get("access_type") or "free"
    # Eski bazadagi is_paid=True va access_type='free' yozuvlarini pullik deb talqin qilamiz.
    if access=="free" and m.get("is_paid"):
        access="paid"
    premium_active=await db.has_tariff(call.from_user.id,"premium")
    vip_active=await db.has_tariff(call.from_user.id,"vip")
    if access=="paid" and not await db.has_movie_access(call.from_user.id,mid):
        if not await db.cards():
            await call.message.answer("💳 To‘lov kartasi hozircha sozlanmagan. Admin bilan bog‘laning.")
        else:
            await call.message.answer(f"💰 Bu kino pullik. Narxi: <b>{m.get('price',0):,} so‘m</b>.",reply_markup=keyboards.ik([[("💳 Sotib olish",f"buy_movie:{mid}")]]))
        await call.answer(); return
    if access=="premium" and not premium_active:
        await call.message.answer("⭐ Bu kino uchun faol Premium tarifi kerak. Tarifni tanlash uchun ⭐ Premium bo‘limiga kiring.")
        await call.answer(); return
    if access=="vip" and not vip_active:
        await call.message.answer("💎 Bu kino uchun faol VIP tarifi kerak. VIP tarifini olish uchun ⭐ Premium bo‘limiga kiring.")
        await call.answer(); return
    sent=False
    try:
        # Saqlangan Telegram file_id manba kanalga bog‘liq emas; avval shuni ishlatamiz.
        if m.get("video_file_id"):
            if m.get("media_type")=="document":
                await bot.send_document(call.from_user.id,m["video_file_id"],protect_content=access!="free")
            else:
                await bot.send_video(call.from_user.id,m["video_file_id"],protect_content=access!="free")
            sent=True
        elif m.get("source_chat_id") and m.get("source_message_id"):
            await bot.copy_message(call.from_user.id,m["source_chat_id"],m["source_message_id"],protect_content=access!="free")
            sent=True
        for p in await db.parts(mid):
            try:
                if p.get("video_file_id"):
                    if p.get("media_type")=="document":
                        await bot.send_document(call.from_user.id,p["video_file_id"],caption=f"{p['part_no']}-qism",protect_content=access!="free")
                    else:
                        await bot.send_video(call.from_user.id,p["video_file_id"],caption=f"{p['part_no']}-qism",protect_content=access!="free")
                    sent=True
                elif p.get("source_chat_id") and p.get("source_message_id"):
                    await bot.copy_message(call.from_user.id,p["source_chat_id"],p["source_message_id"],protect_content=access!="free")
                    sent=True
            except Exception:
                # Bir qismdagi xato qolgan qismlarni yuborishni to‘xtatmasin.
                continue
        if sent: await db.record_view(call.from_user.id,mid)
        else: await call.message.answer("Bu kinoga hali video biriktirilmagan.")
    except Exception:
        # file_id ishlamasa, kanal postidan nusxa olishga urinib ko‘ramiz.
        if m.get("source_chat_id") and m.get("source_message_id") and m.get("video_file_id"):
            try:
                await bot.copy_message(call.from_user.id,m["source_chat_id"],m["source_message_id"],protect_content=access!="free")
                await db.record_view(call.from_user.id,mid)
            except Exception:
                await call.message.answer("Videoni yuborib bo‘lmadi. Fayl yoki kanal postini qayta biriktiring.")
        else:
            await call.message.answer("Videoni yuborib bo‘lmadi. Fayl yoki kanal postini qayta biriktiring.")
    await call.answer()

@router.callback_query(F.data.startswith("buy_movie:"))
async def buy_movie(call,state:FSMContext):
    mid=int(call.data.split(":")[1]); m=await db.movie_id(mid)
    if not m: await call.answer("Kino topilmadi.",show_alert=True); return
    if await db.has_movie_access(call.from_user.id,mid):
        await call.answer("Bu kino sizda allaqachon mavjud.",show_alert=True); return
    cards=await db.cards()
    if not cards: await call.answer("To‘lov kartasi sozlanmagan.",show_alert=True); return
    await state.set_state(UserFlow.receipt)
    await state.update_data(movie_id=mid,tariff_id=None,amount=m["price"])
    for c in cards:
        await call.message.answer(f"💳 <b>{m.get('title') or 'Kino'}</b>\nKarta: <code>{c['number']}</code>\nEgasi: {c['holder']}\nSumma: <b>{m['price']:,} so‘m</b>\n\nTo‘lovdan so‘ng chek rasmini yuboring.")
    await call.answer()

@router.callback_query(F.data.startswith("tariff:"))
async def choose_tariff(call,state:FSMContext):
    tid=int(call.data.split(":")[1]); ts=await db.tariffs(); t=next((x for x in ts if x["id"]==tid),None); cs=await db.cards()
    if not t or not cs: await call.answer("Tarif yoki karta sozlanmagan.",show_alert=True); return
    await state.set_state(UserFlow.receipt); await state.update_data(tariff_id=tid,amount=t["price"])
    for c in cs:
        await call.message.answer(f"💳 <b>{t['title']}</b>\nKarta: <code>{c['number']}</code>\nEgasi: {c['holder']}\nSumma: <b>{t['price']:,} so‘m</b>\n\nTo‘lovdan so‘ng chek rasmini yuboring.")
    await call.answer()

@router.message(UserFlow.receipt,F.photo)
async def receipt(msg,state:FSMContext):
    d=await state.get_data()
    pidrow=await db.payment(msg.from_user.id,d.get("tariff_id"),d.get("movie_id"),d["amount"],msg.photo[-1].file_id)
    pid=pidrow["id"]
    admins=await db._all("SELECT user_id FROM admins")
    from config import OWNER_ID
    targets={OWNER_ID}|{a["user_id"] for a in admins}
    for uid in targets:
        try: await msg.bot.send_photo(uid,msg.photo[-1].file_id,caption=f"Chek #{pid}\nUser: {msg.from_user.id}\nSumma: {d['amount']} so‘m",reply_markup=keyboards.pay_review(pid))
        except Exception: pass
    await msg.answer("✅ Chek qabul qilindi. Admin tasdiqlashini kuting.")
    await state.clear()

@router.message(F.text.regexp(r"^\d+$"))
async def raw_code(msg,bot):
    if await gate(msg,bot): await show_code(msg,msg.text.strip())


# ReplyKeyboard pastki menyu navigatsiyasi
@router.message(F.text=="⬅️ Orqaga")
async def user_back_text(msg,state):
    await state.clear()
    await msg.answer("🏠 Asosiy menyu",reply_markup=keyboards.main_menu())

@router.message(F.text=="🏠 Asosiy menyu")
async def user_main_text(msg,state):
    await state.clear()
    await msg.answer("🏠 Asosiy menyu",reply_markup=keyboards.main_menu())
