"""Admin panel: kontent, obuna, tarif, chek, foydalanuvchi va broadcast."""
from aiogram import Router,F,Bot
from aiogram.types import Message
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State,StatesGroup
import db,keyboards
from config import OWNER_ID
router=Router()

class MovieFlow(StatesGroup):
    code=State(); media=State(); title=State(); year=State(); genre=State(); description=State(); cover=State(); access=State(); price=State()
class AdminInput(StatesGroup):
    value=State(); broadcast=State()

PERMS={"movies":"movies","channels":"channels","payments":"payments","users":"users","stats":"stats","broadcast":"broadcast","settings":"settings"}
async def allowed(uid,perm):
    if uid==OWNER_ID: return True
    a=await db.get_admin(uid)
    return bool(a and perm in (a.get("permissions") or "").split(","))
async def denied(call): await call.answer("⛔ Sizda bu amal uchun ruxsat yo‘q.",show_alert=True)
def admin_kb(): return keyboards.admin_menu()

@router.message(Command("admin"))
async def admin_home(msg):
    if msg.from_user.id!=OWNER_ID and not await db.get_admin(msg.from_user.id):
        await msg.answer("Admin ruxsati yo‘q."); return
    await msg.answer("🛠 <b>Admin boshqaruv paneli</b>",reply_markup=admin_kb())

@router.callback_query(F.data=="adm:home")
async def adm_home(call):
    if call.from_user.id!=OWNER_ID and not await db.get_admin(call.from_user.id): return await denied(call)
    await call.message.answer("🛠 Admin panel",reply_markup=admin_kb()); await call.answer()
@router.callback_query(F.data=="back")
async def back(call): await call.message.answer("🛠 Admin panel",reply_markup=admin_kb()); await call.answer()
@router.callback_query(F.data=="home")
async def home(call): await call.message.answer("🏠 Asosiy menyu"); await call.answer()

@router.callback_query(F.data=="adm:movies")
async def movies_menu(call):
    if not await allowed(call.from_user.id,"movies"): return await denied(call)
    await call.message.answer("🎬 <b>Kino boshqaruvi</b>",reply_markup=keyboards.movie_admin()); await call.answer()

@router.callback_query(F.data=="m:add")
async def add_start(call,state):
    if not await allowed(call.from_user.id,"movies"): return await denied(call)
    await state.clear(); await state.set_state(MovieFlow.code)
    await call.message.answer("🔢 Takrorlanmaydigan kino kodini kiriting:",reply_markup=keyboards.back()); await call.answer()

@router.message(MovieFlow.code)
async def add_code(msg,state):
    code=(msg.text or "").strip()
    if not code or await db.get_movie(code): await msg.answer("Kod bo‘sh yoki band. Boshqa kod yuboring."); return
    await state.update_data(code=code); await state.set_state(MovieFlow.media)
    await msg.answer("🎥 Videoni yuboring yoki kino joylangan kanal postini botga forward qiling.")

@router.message(MovieFlow.media)
async def add_media(msg,state):
    file=msg.video or (msg.document if msg.document and (msg.document.mime_type or "").startswith("video/") else None)
    origin=getattr(msg,"forward_origin",None)
    source_chat=None; source_mid=None
    if origin and getattr(origin,"type",None)=="channel":
        source_chat=origin.chat.id; source_mid=origin.message_id
    elif getattr(msg,"forward_from_chat",None) and getattr(msg,"forward_from_message_id",None):
        source_chat=msg.forward_from_chat.id; source_mid=msg.forward_from_message_id
    if not file and not source_mid:
        await msg.answer("Video fayl yoki Telegram kanal postini forward qiling."); return
    await state.update_data(video=file.file_id if file else None,source_chat_id=source_chat,source_message_id=source_mid)
    await state.set_state(MovieFlow.title); await msg.answer("📝 Kino nomini kiriting yoki ⏭ O‘tkazib yuborish tugmasini bosing:",reply_markup=keyboards.skip())

@router.message(MovieFlow.title)
async def add_title(msg,state):
    await state.update_data(title=None if msg.text=="⏭ O‘tkazib yuborish" else (msg.text or "").strip())
    await state.set_state(MovieFlow.year); await msg.answer("📅 Chiqqan yilini kiriting yoki o‘tkazing:",reply_markup=keyboards.skip())
@router.message(MovieFlow.year)
async def add_year(msg,state):
    await state.update_data(year=None if msg.text=="⏭ O‘tkazib yuborish" else (msg.text or "").strip())
    await state.set_state(MovieFlow.genre); await msg.answer("🎭 Janrni tanlang:",reply_markup=keyboards.genre())
@router.callback_query(MovieFlow.genre,F.data.startswith("genre:"))
async def add_genre(call,state):
    value=call.data.split(":",1)[1]
    if value=="custom":
        await call.message.answer("Janr nomini yozing:"); await call.answer(); return
    await state.update_data(genre=None if value=="skip" else value)
    await state.set_state(MovieFlow.description); await call.message.answer("📄 Tavsif yozing yoki o‘tkazing:",reply_markup=keyboards.skip()); await call.answer()
@router.message(MovieFlow.genre)
async def custom_genre(msg,state):
    await state.update_data(genre=(msg.text or "").strip())
    await state.set_state(MovieFlow.description); await msg.answer("📄 Tavsif yozing yoki o‘tkazing:",reply_markup=keyboards.skip())
@router.message(MovieFlow.description)
async def add_desc(msg,state):
    await state.update_data(description=None if msg.text=="⏭ O‘tkazib yuborish" else (msg.text or "").strip())
    await state.set_state(MovieFlow.cover); await msg.answer("🖼 Poster yuboring yoki o‘tkazing:",reply_markup=keyboards.skip())
@router.message(MovieFlow.cover)
async def add_cover(msg,state):
    cover=msg.photo[-1].file_id if msg.photo else None
    if msg.text!="⏭ O‘tkazib yuborish" and not cover:
        await msg.answer("Poster rasmi yoki o‘tkazib yuborish tugmasini yuboring."); return
    await state.update_data(cover=cover); await state.set_state(MovieFlow.access)
    await msg.answer("🔐 Kontent turini tanlang:",reply_markup=keyboards.paid())
@router.callback_query(MovieFlow.access,F.data.startswith("paid:"))
async def access_type(call,state):
    access=call.data.split(":")[1]
    await state.update_data(access=access)
    if access=="free": await save_movie(call.message,state,0)
    else:
        await state.set_state(MovieFlow.price); await call.message.answer("💰 Narxni so‘mda kiriting (0 bo‘lsa tarif bilan beriladi):")
    await call.answer()
@router.message(MovieFlow.price)
async def add_price(msg,state):
    try: price=int((msg.text or "").replace(" ",""))
    except ValueError: await msg.answer("Narxni raqamda kiriting."); return
    if price<0: await msg.answer("Narx manfiy bo‘lishi mumkin emas."); return
    await save_movie(msg,state,price)
async def save_movie(msg,state,price):
    d=await state.get_data()
    await db.add_movie(d["code"],d.get("title"),d.get("year"),d.get("genre"),d.get("description"),d.get("video"),d.get("cover"),d.get("access")!="free",price,d.get("source_chat_id"),d.get("source_message_id"),d.get("access"))
    await msg.answer(f"✅ Kino saqlandi!\nKod: <code>{d['code']}</code>\nNom: {d.get('title') or 'Kiritilmagan'}")
    await state.clear()

@router.callback_query(F.data=="m:list")
async def list_movies(call):
    if not await allowed(call.from_user.id,"movies"): return await denied(call)
    rows=await db.movie_list(30)
    if not rows: await call.message.answer("Kino bazasi bo‘sh.")
    for m in rows:
        await call.message.answer(f"🎬 {m.get('title') or 'Nomsiz'}\nKod: <code>{m['code']}</code> · Ko‘rish: {m['views_count']} · {m.get('access_type','free')}")
    await call.answer()
@router.callback_query(F.data=="m:delete")
async def delete_start(call,state):
    if not await allowed(call.from_user.id,"movies"): return await denied(call)
    await state.set_state(AdminInput.value); await state.update_data(action="delete_movie")
    await call.message.answer("O‘chiriladigan kino kodini yuboring:"); await call.answer()
@router.callback_query(F.data=="m:part")
async def part_start(call,state):
    if not await allowed(call.from_user.id,"movies"): return await denied(call)
    await state.set_state(AdminInput.value); await state.update_data(action="part_movie")
    await call.message.answer("Qism qo‘shiladigan kino kodini yuboring:"); await call.answer()
@router.callback_query(F.data=="m:edit")
async def edit_start(call,state):
    if not await allowed(call.from_user.id,"movies"): return await denied(call)
    await state.set_state(AdminInput.value); await state.update_data(action="edit_movie")
    await call.message.answer("Tahrirlanadigan kino kodini yuboring:"); await call.answer()

@router.callback_query(F.data=="adm:stats")
async def stats(call):
    if not await allowed(call.from_user.id,"stats"): return await denied(call)
    s=await db.stats()
    await call.message.answer(f"📊 <b>Statistika</b>\n👥 Jami: {s['users']}\n🟢 Faol (30 kun): {s['active']}\n🚫 Bloklagan: {s['banned']}\n🎬 Kinolar: {s['movies']}\n👁 Ko‘rishlar: {s['views']}\n💳 Kutilayotgan chek: {s['pending']}\n✅ Tasdiqlangan: {s['approved']}\n⭐ Premium/VIP: {s['vip']}")
    await call.answer()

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
    if p.get("tariff_id"):
        t=next((x for x in await db.tariffs(False) if x["id"]==p["tariff_id"]),None)
        if t: await db.activate_tariff(p["user_id"],t["days"],t.get("kind","premium"))
    try: await bot.send_message(p["user_id"],"✅ To‘lov tasdiqlandi. Tarifingiz faollashtirildi. Rahmat!")
    except Exception: pass
    await call.message.edit_caption((call.message.caption or "")+"\n\n✅ TASDIQLANDI"); await call.answer("Tasdiqlandi")
@router.callback_query(F.data.startswith("pay:no:"))
async def reject_start(call,state):
    if not await allowed(call.from_user.id,"payments"): return await denied(call)
    pid=int(call.data.rsplit(":",1)[1]); await state.set_state(AdminInput.value); await state.update_data(action="reject_payment",pid=pid)
    await call.message.answer("Rad etish sababini yozing:"); await call.answer()

@router.callback_query(F.data=="adm:tariffs")
async def tariff_menu(call):
    if not await allowed(call.from_user.id,"settings"): return await denied(call)
    rows=[[(f"{t['title']} — {t['days']} kun / {t['price']:,} so‘m ({t.get('kind','premium')})",f"noop:{t['id']}")] for t in await db.tariffs(False)]
    rows.append([("➕ Premium/VIP tarif qo‘shish","tariff:add")])
    rows.append([("🔙 Orqaga","adm:home"),("🏠 Asosiy menyu","home")])
    await call.message.answer("⭐ Tariflar:",reply_markup=keyboards.ik(rows)); await call.answer()
@router.callback_query(F.data=="tariff:add")
async def tariff_add(call,state):
    if not await allowed(call.from_user.id,"settings"): return await denied(call)
    await state.set_state(AdminInput.value); await state.update_data(action="tariff_name")
    await call.message.answer("Tarif nomini yuboring:"); await call.answer()

@router.callback_query(F.data=="adm:channels")
async def channel_menu(call):
    if not await allowed(call.from_user.id,"channels"): return await denied(call)
    await call.message.answer("📢 Majburiy obuna manbalari",reply_markup=keyboards.ik([[("➕ Telegram kanal/guruh","channel:telegram"),("➕ Tashqi havola","channel:external")],[("➕ Boshqa bot","channel:bot"),("📋 Ro‘yxat","channel:list")],[("🔙 Orqaga","adm:home"),("🏠 Asosiy menyu","home")]])); await call.answer()
@router.callback_query(F.data.startswith("channel:"))
async def channel_action(call,state):
    if not await allowed(call.from_user.id,"channels"): return await denied(call)
    action=call.data.split(":")[1]
    if action=="list":
        rows=await db.get_channels()
        if not rows: await call.message.answer("Manbalar yo‘q.")
        for c in rows:
            await call.message.answer(f"#{c['id']} · {c['title']} · {c['kind']}\n{c['url']}",reply_markup=keyboards.ik([[("🗑 O‘chirish",f"channel:del:{c['id']}")]]))
    elif action=="del":
        await db.remove_channel(int(call.data.rsplit(":",1)[1])); await call.message.answer("🗑 Manba o‘chirildi.")
    else:
        await state.set_state(AdminInput.value); await state.update_data(action="channel_title",kind=action)
        await call.message.answer("Tugma nomini yozing:")
    await call.answer()

@router.callback_query(F.data=="adm:settings")
async def settings(call):
    if not await allowed(call.from_user.id,"settings"): return await denied(call)
    fake=await db.get_setting("fake_subscription","0")
    await call.message.answer("⚙️ Sozlamalar",reply_markup=keyboards.ik([[("🟢 Soxta obuna ON" if fake=="1" else "⚪ Soxta obuna OFF","setting:fake")],[("➕ Karta qo‘shish","card:add")],[("🔙 Orqaga","adm:home"),("🏠 Asosiy menyu","home")]])); await call.answer()
@router.callback_query(F.data=="setting:fake")
async def fake(call):
    if not await allowed(call.from_user.id,"settings"): return await denied(call)
    v="0" if await db.get_setting("fake_subscription","0")=="1" else "1"
    await db.set_setting("fake_subscription",v); await call.answer("Sozlama yangilandi")
@router.callback_query(F.data=="card:add")
async def card_add(call,state):
    if not await allowed(call.from_user.id,"settings"): return await denied(call)
    await state.set_state(AdminInput.value); await state.update_data(action="card_number")
    await call.message.answer("Karta raqamini yuboring:"); await call.answer()

@router.callback_query(F.data=="adm:users")
async def users(call):
    if not await allowed(call.from_user.id,"users"): return await denied(call)
    await call.message.answer("👥 Foydalanuvchini boshqarish uchun Telegram ID yuboring.")
    await call.answer()
@router.callback_query(F.data=="adm:broadcast")
async def broadcast_start(call,state):
    if not await allowed(call.from_user.id,"broadcast"): return await denied(call)
    await state.set_state(AdminInput.broadcast)
    await call.message.answer("📣 Yuboriladigan xabar, rasm yoki videoni yuboring. Forward qilingan post ham mumkin.")
    await call.answer()

@router.message(AdminInput.broadcast)
async def broadcast_send(msg,state,bot):
    if not await allowed(msg.from_user.id,"broadcast"): await state.clear(); return
    users=await db.all_users(); sent=failed=0
    for u in users:
        try:
            await bot.copy_message(u["user_id"],msg.chat.id,msg.message_id)
            sent+=1
        except Exception: failed+=1
    await msg.answer(f"📣 Yuborish yakunlandi.\n✅ Yuborildi: {sent}\n⚠️ Yuborilmadi: {failed}")
    await state.clear()

@router.callback_query(F.data=="cancel")
async def cancel_flow(call,state):
    await state.clear()
    await call.message.answer("❌ Amal bekor qilindi.",reply_markup=keyboards.admin_menu())
    await call.answer()

@router.callback_query(F.data=="skip")
async def skip_flow(call,state):
    current=await state.get_state()
    transitions={
        MovieFlow.title.state: (MovieFlow.year,"title",None,"📅 Chiqqan yilini kiriting yoki o‘tkazing:",keyboards.skip()),
        MovieFlow.year.state: (MovieFlow.genre,"year",None,"🎭 Janrni tanlang:",keyboards.genre()),
        MovieFlow.description.state: (MovieFlow.cover,"description",None,"🖼 Poster yuboring yoki o‘tkazing:",keyboards.skip()),
        MovieFlow.cover.state: (MovieFlow.access,"cover",None,"🔐 Kontent turini tanlang:",keyboards.paid()),
    }
    item=transitions.get(current)
    if not item:
        await call.answer("Bu bosqichda o‘tkazib bo‘lmaydi.",show_alert=True); return
    next_state,key,value,prompt,markup=item
    await state.update_data(**{key:value})
    await state.set_state(next_state)
    await call.message.answer(prompt,reply_markup=markup)
    await call.answer("O‘tkazildi.")

@router.message(AdminInput.value)
async def admin_input(msg,state,bot):
    d=await state.get_data(); action=d.get("action"); value=(msg.text or "").strip()
    permission=("movies" if action in ("delete_movie","part_movie","part_media","edit_movie","edit_title") else
                "payments" if action=="reject_payment" else
                "channels" if action in ("channel_title","channel_target") else "settings")
    if not await allowed(msg.from_user.id,permission):
        await state.clear(); await msg.answer("⛔ Ruxsat yo‘q."); return
    if action=="delete_movie":
        m=await db.get_movie(value)
        if m: await db.delete_movie(m["id"]); await msg.answer("🗑 Kino o‘chirildi.")
        else: await msg.answer("Kod topilmadi.")
        await state.clear()
    elif action=="part_movie":
        m=await db.get_movie(value)
        if not m: await msg.answer("Kod topilmadi."); await state.clear(); return
        await state.update_data(movie_id=m["id"],action="part_media")
        await msg.answer("Qism videosini yoki manba kanal postini forward qiling.")
    elif action=="part_media":
        f=msg.video or msg.document
        o=getattr(msg,"forward_origin",None)
        chat=o.chat.id if o and getattr(o,"type",None)=="channel" else (msg.forward_from_chat.id if getattr(msg,"forward_from_chat",None) else None)
        mid=o.message_id if o and getattr(o,"type",None)=="channel" else getattr(msg,"forward_from_message_id",None)
        if not f and not mid: await msg.answer("Video yoki kanal posti kerak."); return
        await db.add_part(d["movie_id"],f.file_id if f else None,chat,mid)
        await msg.answer("✅ Kino qismi qo‘shildi."); await state.clear()
    elif action=="edit_movie":
        m=await db.get_movie(value)
        if not m: await msg.answer("Kod topilmadi."); await state.clear(); return
        await state.update_data(movie_id=m["id"],action="edit_title")
        await msg.answer("Yangi kino nomini yozing:")
    elif action=="edit_title":
        await db._run("UPDATE movies SET title=? WHERE id=?",(value,d["movie_id"]))
        await msg.answer("✅ Kino nomi yangilandi."); await state.clear()
    elif action=="reject_payment":
        p=await db.review_payment(d["pid"],msg.from_user.id,"rejected",value)
        if p:
            try: await bot.send_message(p["user_id"],"❌ To‘lov rad etildi. Sabab: "+value)
            except Exception: pass
        await msg.answer("Rad etish yakunlandi."); await state.clear()
    elif action=="tariff_name":
        await state.update_data(name=value,action="tariff_days"); await msg.answer("Kunlar soni:")
    elif action=="tariff_days":
        try: days=int(value); assert days>0
        except Exception: await msg.answer("Musbat butun son kiriting."); return
        await state.update_data(days=days,action="tariff_price"); await msg.answer("Narxni so‘mda kiriting:")
    elif action=="tariff_price":
        try: price=int(value); assert price>=0
        except Exception: await msg.answer("0 yoki musbat raqam kiriting."); return
        await state.update_data(price=price,action="tariff_kind"); await msg.answer("Tarif turini yozing: premium yoki vip")
    elif action=="tariff_kind":
        kind=value.lower()
        if kind not in ("premium","vip"): await msg.answer("premium yoki vip deb yozing."); return
        await db.add_tariff(d["name"],d["days"],d["price"],kind)
        await msg.answer("✅ Tarif yaratildi."); await state.clear()
    elif action=="card_number":
        number=value.replace(" ","")
        if not number.isdigit() or len(number)<13 or len(number)>19: await msg.answer("Karta raqamini to‘g‘ri kiriting."); return
        await state.update_data(number=number,action="card_holder"); await msg.answer("Karta egasining ism-familiyasini yozing:")
    elif action=="card_holder":
        await db.add_card(d["number"],value); await msg.answer("✅ Karta saqlandi."); await state.clear()
    elif action=="channel_title":
        await state.update_data(title=value,action="channel_target"); await msg.answer("Telegram chat ID yoki to‘liq https:// havolani yuboring:")
    elif action=="channel_target":
        kind=d["kind"]
        if kind=="telegram":
            await db.add_channel(d["title"],value,value if value.startswith("https://") else "https://t.me/"+value.lstrip("@"),"telegram")
        else:
            url=value if value.startswith("https://") else "https://t.me/"+value.lstrip("@")
            await db.add_channel(d["title"],None,url,"external" if kind=="external" else "bot")
        await msg.answer("✅ Obuna tugmasi qo‘shildi."); await state.clear()
    else:
        await msg.answer("Bu amal uchun ma'lumot kiritish oqimi topilmadi."); await state.clear()
