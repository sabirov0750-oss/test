"""Admin panel. Boshqaruv tugmalar orqali; matn faqat ma'lumot kiritish uchun so'raladi."""
from aiogram import Router,F,Bot
from aiogram.types import Message,CallbackQuery
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State,StatesGroup
import db,keyboards
from config import OWNER_ID
router=Router()
PERMS={"🎬 Kinolar":"movies","📢 Obuna kanallari":"channels","💳 To‘lovlar":"payments","⭐ Tariflar":"settings","👥 Foydalanuvchilar":"users","📊 Statistika":"stats","📣 Xabar yuborish":"broadcast","⚙️ Sozlamalar":"settings"}
class AddMovie(StatesGroup):
    code=State(); video=State(); title=State(); year=State(); desc=State(); genre=State(); cover=State(); paid=State(); price=State()
class Input(StatesGroup):
    value=State()
async def allowed(uid,perm):
    if uid==OWNER_ID: return True
    a=await db.get_admin(uid)
    return bool(a and perm in a["permissions"].split(","))
async def denied(call): await call.answer("⛔ Sizda bu amal uchun ruxsat yo‘q.",show_alert=True)
@router.message(Command("admin"))
async def admin_home(msg):
    if msg.from_user.id!=OWNER_ID and not await db.get_admin(msg.from_user.id): await msg.answer("Admin ruxsati yo‘q."); return
    await msg.answer("🛠 <b>Admin boshqaruv paneli</b>",reply_markup=keyboards.admin_menu())
@router.callback_query(F.data=="adm:home")
async def adm_home(call):
    await call.message.answer("🛠 Admin panel",reply_markup=keyboards.admin_menu()); await call.answer()
@router.callback_query(F.data=="back")
async def back(call): await call.message.answer("🔙 Orqaga",reply_markup=keyboards.admin_menu()); await call.answer()
@router.callback_query(F.data=="home")
async def home(call): await call.message.answer("🏠 Asosiy menyu"); await call.answer()
@router.callback_query(F.data=="adm:movies")
async def movies_menu(call):
    if not await allowed(call.from_user.id,"movies"): return await denied(call)
    await call.message.answer("🎬 <b>Kino boshqaruvi</b>",reply_markup=keyboards.movie_admin()); await call.answer()
@router.callback_query(F.data=="m:add")
async def add_start(call,state):
    if not await allowed(call.from_user.id,"movies"): return await denied(call)
    await state.set_state(AddMovie.code); await call.message.answer("🔢 Takrorlanmaydigan kino kodini kiriting:",reply_markup=keyboards.skip()); await call.answer()
@router.message(AddMovie.code)
async def add_code(msg,state):
    code=msg.text.strip()
    if not code or await db.get_movie(code): await msg.answer("Kod bo‘sh yoki band. Boshqa kod yuboring."); return
    await state.update_data(code=code); await state.set_state(AddMovie.video); await msg.answer("🎥 Asosiy video faylni yuboring (Telegram video yoki video hujjat).")
@router.message(AddMovie.video)
async def add_video(msg,state):
    f=msg.video or msg.document
    if not f: await msg.answer("Video yuboring."); return
    await state.update_data(video=f.file_id); await state.set_state(AddMovie.title); await msg.answer("📝 Kino nomini yozing yoki o‘tkazib yuboring:",reply_markup=keyboards.skip())
@router.message(AddMovie.title)
async def add_title(msg,state):
    await state.update_data(title=None if msg.text=="⏭ O‘tkazib yuborish" else msg.text.strip()); await state.set_state(AddMovie.year); await msg.answer("📅 Yilini kiriting yoki o‘tkazib yuboring:",reply_markup=keyboards.skip())
@router.message(AddMovie.year)
async def add_year(msg,state):
    await state.update_data(year=None if msg.text=="⏭ O‘tkazib yuborish" else msg.text.strip()); await state.set_state(AddMovie.desc); await msg.answer("📄 Opisaniya yozing yoki o‘tkazib yuboring:",reply_markup=keyboards.skip())
@router.message(AddMovie.desc)
async def add_desc(msg,state):
    await state.update_data(desc=None if msg.text=="⏭ O‘tkazib yuborish" else msg.text.strip()); await state.set_state(AddMovie.genre); await msg.answer("🎭 Janrni tugmadan tanlang:",reply_markup=keyboards.genre())
@router.callback_query(AddMovie.genre,F.data.startswith("genre:"))
async def add_genre(call,state):
    val=call.data.split(":",1)[1]
    if val=="custom": await call.message.answer("Janr nomini yozing yoki ⏭ O‘tkazib yuborish tugmasini bosing."); await state.set_state(AddMovie.genre); await call.answer(); return
    await state.update_data(genre=val); await state.set_state(AddMovie.cover); await call.message.answer("🖼 Muqova rasmini yuboring yoki o‘tkazib yuboring:",reply_markup=keyboards.skip()); await call.answer()
@router.message(AddMovie.genre)
async def custom_genre(msg,state):
    await state.update_data(genre=None if msg.text=="⏭ O‘tkazib yuborish" else msg.text.strip()); await state.set_state(AddMovie.cover); await msg.answer("🖼 Muqova rasmini yuboring yoki o‘tkazib yuboring:",reply_markup=keyboards.skip())
@router.message(AddMovie.cover)
async def add_cover(msg,state):
    cover=msg.photo[-1].file_id if msg.photo else None
    if msg.text=="⏭ O‘tkazib yuborish": cover=None
    elif not cover: await msg.answer("Rasm yuboring yoki tugmani bosing."); return
    await state.update_data(cover=cover); await state.set_state(AddMovie.paid); await msg.answer("💰 Kino turi:",reply_markup=keyboards.paid())
@router.callback_query(AddMovie.paid,F.data.startswith("paid:"))
async def add_paid(call,state):
    paid=int(call.data.split(":")[1]); await state.update_data(paid=paid)
    if paid: await state.set_state(AddMovie.price); await call.message.answer("💰 Narxini so‘mda kiriting:")
    else: await save_movie(call.message,state,0)
    await call.answer()
@router.message(AddMovie.price)
async def add_price(msg,state):
    try: p=int(msg.text.replace(" ",""))
    except: await msg.answer("Narxni raqamda yozing."); return
    if p<=0: await msg.answer("Narx 0 dan katta bo‘lishi kerak."); return
    await save_movie(msg,state,p)
async def save_movie(msg,state,price):
    d=await state.get_data()
    await db.add_movie(d["code"],d.get("title"),d.get("year"),d.get("genre"),d.get("desc"),d["video"],d.get("cover"),d.get("paid",0),price)
    await msg.answer(f"✅ Kino qo‘shildi!\nKod: <code>{d['code']}</code>\nNom: {d.get('title') or 'Kiritilmagan'}")
    await state.clear()
@router.callback_query(F.data=="m:list")
async def list_movies(call):
    if not await allowed(call.from_user.id,"movies"): return await denied(call)
    ms=await db.movie_list()
    if not ms: await call.message.answer("Kino bazasi bo‘sh.")
    for m in ms: await call.message.answer(f"🎬 {m['title'] or 'Nomsiz'}\nKod: <code>{m['code']}</code> | Ko‘rish: {m['views_count']}")
    await call.answer()
@router.callback_query(F.data=="m:delete")
async def del_start(call,state):
    if not await allowed(call.from_user.id,"movies"): return await denied(call)
    await state.set_state(Input.value); await state.update_data(action="delete"); await call.message.answer("O‘chiriladigan kino kodini yuboring:"); await call.answer()
@router.callback_query(F.data=="m:part")
async def part_start(call,state):
    if not await allowed(call.from_user.id,"movies"): return await denied(call)
    await state.set_state(Input.value); await state.update_data(action="part_code"); await call.message.answer("Qism qo‘shiladigan kino kodini yuboring:"); await call.answer()
@router.callback_query(F.data=="m:edit")
async def edit_start(call,state):
    if not await allowed(call.from_user.id,"movies"): return await denied(call)
    await state.set_state(Input.value); await state.update_data(action="edit_code"); await call.message.answer("Tahrirlanadigan kino kodini yuboring:"); await call.answer()
@router.message(Input.value)
async def generic_input(msg,state):
    d=await state.get_data(); action=d.get("action"); code=msg.text.strip()
    m=await db.get_movie(code)
    if action=="delete":
        if not m: await msg.answer("Kod topilmadi.")
        else: await db.delete_movie(m["id"]); await msg.answer("🗑 Kino o‘chirildi.")
        await state.clear()
    elif action=="part_code":
        if not m: await msg.answer("Kod topilmadi."); await state.clear(); return
        await state.update_data(movie_id=m["id"]); await state.set_state(AddMovie.video); await msg.answer("Qo‘shimcha qism videosini yuboring.")
    elif action=="edit_code":
        if not m: await msg.answer("Kod topilmadi."); await state.clear(); return
        await msg.answer("Tahrirlash funksiyasi uchun kino nomini yangi qiymat bilan yuboring."); await state.update_data(movie_id=m["id"],action="edit_title"); 
    elif action=="edit_title":
        await db._run("UPDATE movies SET title=? WHERE id=?",(msg.text,d["movie_id"])); await msg.answer("✅ Kino nomi yangilandi."); await state.clear()
    else: await state.clear()
@router.message(AddMovie.video)
async def add_video_or_part(msg,state):
    d=await state.get_data()
    if d.get("action")=="part_code":
        f=msg.video or msg.document
        if not f: await msg.answer("Video yuboring."); return
        await db.add_part(d["movie_id"],f.file_id); await msg.answer("✅ Kino qismi qo‘shildi."); await state.clear()
    else:
        # Boshqa holatlar yuqoridagi handlerlar orqali boshqariladi.
        await msg.answer("Videoni yuboring.")
@router.callback_query(F.data=="adm:stats")
async def stats(call):
    if not await allowed(call.from_user.id,"stats"): return await denied(call)
    s=await db.stats(); await call.message.answer(f"📊 <b>Statistika</b>\n👥 Foydalanuvchi: {s['users']}\n🎬 Kino: {s['movies']}\n👁 Ko‘rish: {s['views']}\n💳 Kutilayotgan chek: {s['pending']}\n✅ Tasdiqlangan: {s['approved']}\n⭐ Premium: {s['vip']}"); await call.answer()
@router.callback_query(F.data=="adm:payments")
async def payments(call):
    if not await allowed(call.from_user.id,"payments"): return await denied(call)
    ps=await db.pending_payments()
    if not ps: await call.message.answer("Kutilayotgan cheklar yo‘q.")
    for p in ps:
        await call.message.answer_photo(p["receipt_file_id"],caption=f"💳 Chek #{p['id']}\nUser: {p['user_id']}\nSumma: {p['amount']} so‘m",reply_markup=keyboards.pay_review(p["id"]))
    await call.answer()
@router.callback_query(F.data.startswith("pay:ok:"))
async def approve(call,bot):
    if not await allowed(call.from_user.id,"payments"): return await denied(call)
    pid=int(call.data.rsplit(":",1)[1]); p=await db.review_payment(pid,call.from_user.id,"approved")
    if not p: await call.answer("Chek avval ko‘rib chiqilgan.",show_alert=True); return
    if p["tariff_id"]:
        t=next((x for x in await db.tariffs(False) if x["id"]==p["tariff_id"]),None)
        if t: await db.activate_tariff(p["user_id"],t["days"])
    try: await bot.send_message(p["user_id"],"✅ To‘lov tasdiqlandi. Rahmat!")
    except: pass
    await call.message.edit_caption((call.message.caption or "")+"\n\n✅ TASDIQLANDI"); await call.answer("Tasdiqlandi")
@router.callback_query(F.data.startswith("pay:no:"))
async def reject_start(call,state):
    if not await allowed(call.from_user.id,"payments"): return await denied(call)
    pid=int(call.data.rsplit(":",1)[1]); await state.set_state(Input.value); await state.update_data(action="reject",pid=pid); await call.message.answer("Rad etish sababini yozing:"); await call.answer()
@router.callback_query(F.data=="adm:tariffs")
async def tariff_menu(call):
    if not await allowed(call.from_user.id,"settings"): return await denied(call)
    rows=[[ (f"{t['title']} — {t['days']} kun / {t['price']} so‘m",f"noop:{t['id']}") ] for t in await db.tariffs(False)]
    rows.append([("➕ Tarif qo‘shish","tariff:add")]); await call.message.answer("⭐ Tariflar:",reply_markup=keyboards.ik(rows)); await call.answer()
@router.callback_query(F.data=="tariff:add")
async def tariff_add(call,state):
    await state.set_state(Input.value); await state.update_data(action="tariff_name"); await call.message.answer("Tarif nomini yuboring:"); await call.answer()
@router.callback_query(F.data=="adm:channels")
async def channel_menu(call):
    if not await allowed(call.from_user.id,"channels"): return await denied(call)
    await call.message.answer("📢 Kanal qo‘shish:",reply_markup=keyboards.ik([[("➕ Telegram kanal","channel:telegram"),("➕ Tashqi havola","channel:external")],[("📋 Ro‘yxat","channel:list")]])); await call.answer()
@router.callback_query(F.data.startswith("channel:"))
async def channel_action(call,state):
    action=call.data.split(":")[1]
    if action=="list":
        for c in await db.get_channels(): await call.message.answer(f"{c['id']}. {c['title']} — {c['url']}")
    else:
        await state.set_state(Input.value); await state.update_data(action="channel_title",kind=action); await call.message.answer("Kanal yoki tugma nomini yozing:")
    await call.answer()
@router.callback_query(F.data=="adm:settings")
async def settings(call):
    if not await allowed(call.from_user.id,"settings"): return await denied(call)
    fake=await db.get_setting("fake_subscription","0")
    await call.message.answer("⚙️ Sozlamalar",reply_markup=keyboards.ik([[("🟢 Soxta obuna ON" if fake=="1" else "⚪ Soxta obuna OFF","setting:fake")],[("➕ Karta qo‘shish","card:add")]])); await call.answer()
@router.callback_query(F.data=="setting:fake")
async def fake(call):
    v="0" if await db.get_setting("fake_subscription","0")=="1" else "1"; await db.set_setting("fake_subscription",v); await call.answer("Sozlama yangilandi")
@router.callback_query(F.data=="card:add")
async def card_add(call,state):
    await state.set_state(Input.value); await state.update_data(action="card_number"); await call.message.answer("16 xonali karta raqamini yuboring:"); await call.answer()
@router.callback_query(F.data=="adm:users")
async def users(call):
    if not await allowed(call.from_user.id,"users"): return await denied(call)
    await call.message.answer("👥 Foydalanuvchini boshqarish uchun Telegram ID yuboring.",reply_markup=keyboards.back()); await call.answer()
@router.callback_query(F.data=="adm:broadcast")
async def broadcast_start(call,state):
    if not await allowed(call.from_user.id,"broadcast"): return await denied(call)
    await state.set_state(Input.value); await state.update_data(action="broadcast"); await call.message.answer("📣 Yuboriladigan xabar matnini yuboring:"); await call.answer()
@router.message(Input.value)
async def generic_input_router(msg,state,bot):
    d=await state.get_data(); action=d.get("action")
    if action=="reject":
        p=await db.review_payment(d["pid"],msg.from_user.id,"rejected",msg.text)
        if p:
            try: await bot.send_message(p["user_id"],"❌ To‘lov rad etildi. Sabab: "+msg.text)
            except: pass
        await msg.answer("Rad etish yakunlandi."); await state.clear()
    elif action=="tariff_name":
        await state.update_data(name=msg.text,action="tariff_days"); await msg.answer("Kunlar soni (1–367):")
    elif action=="tariff_days":
        try: days=int(msg.text); assert 1<=days<=367
        except: await msg.answer("1 dan 367 gacha butun son kiriting."); return
        await state.update_data(days=days,action="tariff_price"); await msg.answer("Narxni so‘mda kiriting:")
    elif action=="tariff_price":
        try: price=int(msg.text); assert price>0
        except: await msg.answer("Musbat raqam kiriting."); return
        await db.add_tariff(d["name"],d["days"],price); await msg.answer("✅ Tarif yaratildi."); await state.clear()
    elif action=="card_number":
        number=msg.text.replace(" ","")
        if len(number)!=16 or not number.isdigit(): await msg.answer("Karta 16 ta raqam bo‘lishi kerak."); return
        await state.update_data(number=number,action="card_holder"); await msg.answer("Karta egasining ism-familiyasini yozing:")
    elif action=="card_holder":
        await db.add_card(d["number"],msg.text); await msg.answer("✅ Karta saqlandi."); await state.clear()
    elif action=="channel_title":
        await state.update_data(title=msg.text,action="channel_chat"); await msg.answer("Telegram kanal ID yoki tashqi havolani yuboring:")
    elif action=="channel_chat":
        if d["kind"]=="telegram":
            await db.add_channel(d["title"],msg.text,msg.text,"telegram")
        else: await db.add_channel(d["title"],None,msg.text,"external")
        await msg.answer("✅ Obuna tugmasi qo‘shildi."); await state.clear()
    elif action=="broadcast":
        users=await db.all_users(); sent=0
        for u in users:
            try: await bot.send_message(u["user_id"],msg.text); sent+=1
            except: pass
        await msg.answer(f"📣 Yuborildi: {sent}/{len(users)}"); await state.clear()
    else: await state.clear()

@router.callback_query(F.data=="skip")
async def skip_field(call,state: FSMContext):
    current=await state.get_state()
    transitions={
      MovieFlow.title.state: (MovieFlow.year,{"title":None},"📅 Chiqqan yilini yozing yoki o‘tkazib yuboring:",keyboards.skip()),
      MovieFlow.year.state: (MovieFlow.description,{"year":None},"📄 Opisaniya yozing yoki o‘tkazib yuboring:",keyboards.skip()),
      MovieFlow.description.state: (MovieFlow.genre,{"desc":None},"🎭 Janrni tugmadan tanlang:",keyboards.genre()),
      MovieFlow.cover.state: (MovieFlow.paid,{"cover":None},"💰 Kino turini tanlang:",keyboards.paid()),
      MovieFlow.genre.state: (MovieFlow.cover,{"genre":None},"🖼 Muqova rasmini yuboring yoki o‘tkazib yuboring:",keyboards.skip()),
    }
    item=transitions.get(current)
    if not item:
        await call.answer("Bu bosqichda o‘tkazib bo‘lmaydi.",show_alert=True); return
    next_state,values,prompt,markup=item
    await state.update_data(**values); await state.set_state(next_state)
    if next_state==MovieFlow.paid:
        await call.message.answer(prompt,reply_markup=markup)
    else:
        await call.message.answer(prompt,reply_markup=markup)
    await call.answer("O‘tkazildi.")
