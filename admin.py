"""Admin panel: kontent, obuna, tarif, chek, foydalanuvchi va broadcast."""
from aiogram import Router,F,Bot
from aiogram.types import Message
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.dispatcher.event.bases import SkipHandler
from aiogram.fsm.state import State,StatesGroup
import re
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
    await msg.answer("🛠 <b>Admin boshqaruv paneli</b>\n\nKerakli bo‘limni tanlang:",reply_markup=admin_kb())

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
    await state.update_data(video=file.file_id if file else None,media_type=("document" if msg.document else "video"),source_chat_id=source_chat,source_message_id=source_mid)
    await state.set_state(MovieFlow.title); await msg.answer("📝 Kino nomini kiriting yoki ⏭ O‘tkazib yuborish tugmasini bosing:",reply_markup=keyboards.skip())

@router.message(MovieFlow.title)
async def add_title(msg,state):
    await state.update_data(title=None if msg.text=="⏭ O‘tkazib yuborish" else (msg.text or "").strip())
    await state.set_state(MovieFlow.year); await msg.answer("📅 Chiqqan yilini kiriting yoki o‘tkazing:",reply_markup=keyboards.skip())
@router.message(MovieFlow.year)
async def add_year(msg,state):
    await state.update_data(year=None if msg.text=="⏭ O‘tkazib yuborish" else (msg.text or "").strip())
    await state.set_state(MovieFlow.genre); await msg.answer("🎭 Janrni tanlang:",reply_markup=keyboards.genre())
@router.message(MovieFlow.genre)
async def add_genre(msg,state):
    value=(msg.text or "").strip()
    if value=="➕ Janr qo‘shish":
        await msg.answer("Janr nomini yozing:")
        await state.update_data(awaiting_custom_genre=True)
        return
    data=await state.get_data()
    if data.get("awaiting_custom_genre"):
        await state.update_data(genre=value,awaiting_custom_genre=False)
    elif value=="⬅️ Orqaga":
        await state.clear()
        await msg.answer("🎬 Kino boshqaruvi",reply_markup=keyboards.movie_admin())
        return
    else:
        await state.update_data(genre=value.removeprefix("🎭 ").strip() or None)
    await state.set_state(MovieFlow.description)
    await msg.answer("📄 Tavsif yozing yoki ⏭ O‘tkazib yuborish tugmasini bosing:",reply_markup=keyboards.skip())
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
@router.message(MovieFlow.access)
async def access_type(msg,state):
    choices={
        "🆓 Bepul — hamma uchun":"free",
        "💰 Alohida pullik — bir martalik":"paid",
        "⭐ Premium tarif bilan":"premium",
        "💎 VIP tarif bilan":"vip",
    }
    access=choices.get((msg.text or "").strip())
    if not access:
        await msg.answer("Quyidagi tugmalardan birini tanlang:",reply_markup=keyboards.paid())
        return
    await state.update_data(access=access)
    if access=="paid":
        await state.set_state(MovieFlow.price)
        await msg.answer("💰 Shu kinoni alohida sotib olish narxini so‘mda kiriting:")
    else:
        await save_movie(msg,state,0)
@router.message(MovieFlow.price)
async def add_price(msg,state):
    try: price=int((msg.text or "").replace(" ",""))
    except ValueError: await msg.answer("Narxni raqamda kiriting."); return
    if price<0: await msg.answer("Narx manfiy bo‘lishi mumkin emas."); return
    await save_movie(msg,state,price)
async def save_movie(msg,state,price):
    d=await state.get_data()
    mid=await db.add_movie(d["code"],d.get("title"),d.get("year"),d.get("genre"),d.get("description"),d.get("video"),d.get("cover"),d.get("access")!="free",price,d.get("source_chat_id"),d.get("source_message_id"),d.get("access"),d.get("media_type","video"))
    labels={"free":"🆓 Bepul","paid":f"💰 Alohida pullik · {price:,} so‘m","premium":"⭐ Premium tarif","vip":"💎 VIP tarif"}
    await msg.answer(f"✅ Kino saqlandi!\nKod: <code>{d['code']}</code>\nNom: {d.get('title') or 'Kiritilmagan'}\nKirish turi: {labels.get(d.get('access'),'🆓 Bepul')}\n\nAgar shu kodga boshqa qismlar ham bo‘lsa, qo‘shishingiz mumkin.",reply_markup=keyboards.movie_saved(mid))
    await state.clear()

@router.callback_query(F.data=="m:list")
async def list_movies(call):
    if not await allowed(call.from_user.id,"movies"): return await denied(call)
    rows=await db.movie_list(30)
    if not rows: await call.message.answer("Kino bazasi bo‘sh.")
    for m in rows:
        access=m.get("access_type") or "free"
        if access=="free" and m.get("is_paid"): access="paid"
        label={"free":"🆓 Bepul","paid":"💰 Alohida pullik","premium":"⭐ Premium","vip":"💎 VIP"}.get(access,access)
        await call.message.answer(
            f"🎬 {m.get('title') or 'Nomsiz'}\nKod: <code>{m['code']}</code> · Ko‘rish: {m['views_count']}\nKirish: {label}",
            reply_markup=keyboards.ik([[("🔐 Kirish turini o‘zgartirish",f"movie:access:{m['id']}")]])
        )
    await call.answer()
@router.callback_query(F.data.startswith("movie:access:"))
async def movie_access_menu(call):
    if not await allowed(call.from_user.id,"movies"): return await denied(call)
    mid=int(call.data.rsplit(":",1)[1])
    m=await db.movie_id(mid)
    if not m: return await call.answer("Kino topilmadi.",show_alert=True)
    rows=[
        [("🆓 Bepul",f"movie:setaccess:{mid}:free")],
        [("💰 Alohida pullik",f"movie:setaccess:{mid}:paid")],
        [("⭐ Premium tarif",f"movie:setaccess:{mid}:premium")],
        [("💎 VIP tarif",f"movie:setaccess:{mid}:vip")],
    ]
    await call.message.answer(f"🎬 {m.get('title') or m['code']}\nYangi kirish turini tanlang:",reply_markup=keyboards.ik(rows))
    await call.answer()

@router.callback_query(F.data.startswith("movie:setaccess:"))
async def movie_set_access(call,state):
    if not await allowed(call.from_user.id,"movies"): return await denied(call)
    _,_,mid,access=call.data.split(":")
    mid=int(mid)
    if access not in ("free","paid","premium","vip"):
        return await call.answer("Noto‘g‘ri kirish turi.",show_alert=True)
    m=await db.movie_id(mid)
    if not m: return await call.answer("Kino topilmadi.",show_alert=True)
    if access=="paid":
        await state.set_state(AdminInput.value)
        await state.update_data(action="movie_price",movie_id=mid)
        await call.message.answer("💰 Ushbu kino uchun yangi bir martalik narxni so‘mda yuboring:")
        await call.answer()
        return
    if access in ("premium","vip"):
        await db._run("UPDATE movies SET access_type=?,is_paid=TRUE WHERE id=?",(access,mid))
    else:
        await db._run("UPDATE movies SET access_type='free',is_paid=FALSE WHERE id=?",(mid,))
    await call.message.answer("✅ Kino kirish turi yangilandi.")
    await call.answer("Saqlandi")

@router.callback_query(F.data=="m:delete")
async def delete_start(call,state):
    if not await allowed(call.from_user.id,"movies"): return await denied(call)
    await state.set_state(AdminInput.value); await state.update_data(action="delete_movie")
    await call.message.answer("O‘chiriladigan kino kodini yuboring:"); await call.answer()
@router.callback_query(F.data.startswith("part:add:"))
async def part_add_inline(call,state):
    if not await allowed(call.from_user.id,"movies"): return await denied(call)
    mid=int(call.data.rsplit(":",1)[1])
    if not await db.movie_id(mid): await call.answer("Kino topilmadi.",show_alert=True); return
    await state.set_state(AdminInput.value)
    await state.update_data(action="part_media",movie_id=mid)
    await call.message.answer("Shu kodga navbatdagi qism videosini yoki kanal postini yuboring.")
    await call.answer()

@router.callback_query(F.data=="part:done")
async def part_done(call,state):
    await state.clear()
    await call.message.answer("✅ Kino qismlari saqlandi.",reply_markup=keyboards.movie_admin())
    await call.answer()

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
    elif p.get("movie_id"):
        await db.grant_movie_access(p["user_id"],p["movie_id"],pid)
    try:
        if p.get("tariff_id"):
            await bot.send_message(p["user_id"],"✅ To‘lovingiz tasdiqlandi! Tanlagan tarifingiz faollashtirildi. Endi tarif muddati davomida tegishli kinolarni ko‘rishingiz mumkin.")
        else:
            await bot.send_message(p["user_id"],"✅ To‘lovingiz tasdiqlandi! Sotib olgan kinongiz endi profilingizga biriktirildi. Uni istalgan vaqtda ko‘rishingiz mumkin.")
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
    if not await allowed(msg.from_user.id,"broadcast"):
        await state.clear(); return
    data=await state.get_data()
    mode=data.get("broadcast_mode","💬 Oddiy")
    users=await db.all_users(); sent=failed=0
    for u in users:
        try:
            if mode=="📨 Forward":
                await bot.forward_message(u["user_id"],msg.chat.id,msg.message_id)
            else:
                await bot.copy_message(u["user_id"],msg.chat.id,msg.message_id)
            sent+=1
        except Exception:
            failed+=1
    await msg.answer(f"📣 Yuborish yakunlandi.\n✅ Yuborildi: {sent}\n⚠️ Yuborilmadi: {failed}")
    await state.clear()

@router.callback_query(F.data=="cancel")
async def cancel_flow(call,state):
    await state.clear()
    await call.message.answer("❌ Amal bekor qilindi.",reply_markup=keyboards.admin_menu())
    await call.answer()

@router.message(F.text=="⏭ O‘tkazib yuborish")
async def skip_flow(msg,state):
    current=await state.get_state()
    transitions={
        MovieFlow.title.state: (MovieFlow.year,"title",None,"📅 Chiqqan yilini kiriting yoki o‘tkazing:",keyboards.skip()),
        MovieFlow.year.state: (MovieFlow.genre,"year",None,"🎭 Janrni tanlang:",keyboards.genre()),
        MovieFlow.description.state: (MovieFlow.cover,"description",None,"🖼 Poster yuboring yoki o‘tkazing:",keyboards.skip()),
        MovieFlow.cover.state: (MovieFlow.access,"cover",None,"🔐 Kontent turini tanlang:",keyboards.paid()),
    }
    item=transitions.get(current)
    if not item:
        await msg.answer("Bu bosqichda o‘tkazib bo‘lmaydi.")
        return
    next_state,key,value,prompt,markup=item
    await state.update_data(**{key:value})
    await state.set_state(next_state)
    await msg.answer(prompt,reply_markup=markup)

# Admin paneldagi menyu tugmalari FSM ichidagi matn sifatida qabul qilinmasin.
# Masalan, karta raqami kiritish bosqichida boshqa bo‘lim tanlansa,
# eski karta_number holati bekor qilinadi va tegishli menyu handleriga o‘tiladi.
ADMIN_MENU_TEXTS = {
    "🎬 Kinolar", "📊 Statistika", "📨 Xabar yuborish", "📬 Kanalga post",
    "🔎 Foydalanuvchini topish", "🔐 Majburiy kanallar", "📥 Zayavkalar",
    "💎 Premium/VIP sozlash", "💳 To‘lov tizimlari", "📢 Botdagi reklama",
    "👋 Start xabari", "📝 Bot matnlari", "🏷 Tugma nomlari", "⌨️ Pastki menyu",
    "🗂 Kino katalogi (Web ilova)", "↗️ Ulashishga ruxsat", "🔗 Referal",
    "👮 Adminlar", "✨ Qo‘shimcha funksiyalar", "🌐 Web Panel",
    "◀️ Orqaga", "⬅️ Orqaga", "🏠 Asosiy menyu", "⬅️ Admin panel",
    "➕ Kino / Serial / Drama yuklash", "📋 Kinolar ro‘yxati",
    "🔎 Topish / tahrirlash", "➕ Qism qo‘shish", "🗑 Kino o‘chirish",
    "➕ Kanal qo‘shish", "📋 Ro‘yxatni ko‘rish", "🗑 Kanalni o‘chirish",
    "🔀 Tartib", "🌐 Web katalogda obuna: Yoniq", "⚪ Obuna tugmasi ko‘rinishi",
    "💡 Holat o‘zgartirish", "👥 Premium foydalanuvchilar ro‘yxati",
    "📋 Premium tariflar", "➕ Premium berish / Muddatni boshqarish",
    "🔐 Premium kanal / guruh", "⏰ Tugash eslatmasi",
    "➕ Karta qo‘shish", "📨 Forward", "💬 Oddiy",
    "📌 Bitta kino", "🎚 Bitta kodga variantlar", "📦 Ko‘p kino (alohida kodlar)",
    "🎬 Kino", "📺 Serial", "🎭 Drama", "🍥 Anime", "❌ Bekor qilish",
    "⏭ O‘tkazib yuborish"
}

@router.message(F.text.in_(ADMIN_MENU_TEXTS) | F.text.startswith("/"))
async def reset_fsm_before_admin_menu(msg,state):
    # Menyu tugmasi hech qachon oldingi matn kiritish bosqichiga tushmasin.
    if await state.get_state():
        await state.clear()
    raise SkipHandler


@router.message(AdminInput.value)
async def admin_input(msg,state,bot):
    d=await state.get_data(); action=d.get("action"); value=(msg.text or "").strip()
    permission=("movies" if action in ("delete_movie","part_movie","part_media","edit_movie","edit_title","movie_price") else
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
        await db.add_part(d["movie_id"],f.file_id if f else None,chat,mid,"document" if msg.document else "video")
        await msg.answer("✅ Kino qismi qo‘shildi."); await state.clear()
    elif action=="edit_movie":
        m=await db.get_movie(value)
        if not m: await msg.answer("Kod topilmadi."); await state.clear(); return
        await state.update_data(movie_id=m["id"],action="edit_title")
        await msg.answer("Yangi kino nomini yozing:")
    elif action=="edit_title":
        await db._run("UPDATE movies SET title=? WHERE id=?",(value,d["movie_id"]))
        await msg.answer("✅ Kino nomi yangilandi."); await state.clear()
    elif action=="movie_price":
        try:
            price=int(value.replace(" ","").replace(",",""))
            if price<=0: raise ValueError
        except ValueError:
            await msg.answer("Narx 0 dan katta butun son bo‘lishi kerak. Qayta yuboring.")
            return
        await db._run("UPDATE movies SET price=$1,access_type='paid',is_paid=TRUE WHERE id=$2",(price,d["movie_id"]))
        await msg.answer(f"✅ Kino alohida pullik qilindi. Yangi narx: <b>{price:,} so‘m</b>.")
        await state.clear()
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
        raw=value.strip()
        if kind=="telegram":
            # A'zolik tekshiruvi uchun t.me URL emas, Telegram chat username yoki -100 ID saqlanadi.
            target=raw
            if "t.me/" in raw:
                tail=raw.split("t.me/",1)[1].split("?",1)[0].strip("/")
                if tail.startswith("+") or tail.startswith("joinchat/"):
                    await msg.answer("🔐 Yopiq kanal taklif havolasi a'zolikni tekshirish uchun yetarli emas. Bot admin bo‘lgan kanalning -100... chat ID sini yuboring.")
                    return
                target=tail.split("/",1)[0]
            if target.startswith("@"): target=target[1:]
            if not (target.startswith("-100") and target[1:].isdigit()) and not re.fullmatch(r"[A-Za-z0-9_]{5,}",target):
                await msg.answer("Kanal username (@kanal), t.me/kanal havolasi yoki -100... chat ID yuboring.")
                return
            chat_id=target if target.startswith("-100") else "@"+target
            url=raw if raw.startswith(("https://","http://")) else "https://t.me/"+target.lstrip("@")
            await db.add_channel(d["title"],chat_id,url,"telegram")
        else:
            url=raw if raw.startswith(("https://","http://")) else "https://t.me/"+raw.lstrip("@")
            await db.add_channel(d["title"],None,url,"external" if kind=="external" else "bot")
        await msg.answer("✅ Obuna tugmasi qo‘shildi."); await state.clear()
    else:
        await msg.answer("Bu amal uchun ma'lumot kiritish oqimi topilmadi."); await state.clear()


# ── Screenshot uslubidagi ReplyKeyboard menyu yo‘naltirishlari ──
@router.message(F.text=="🎬 Kinolar")
async def movie_root_text(msg):
    if not await allowed(msg.from_user.id,"movies"): return await msg.answer("⛔ Ruxsat yo‘q.")
    await msg.answer("🎬 <b>Kinolar bo‘limi</b>\n\nJami kinolar va videolarni shu yerdan boshqaring.",reply_markup=keyboards.movie_admin())

@router.message(F.text=="⬅️ Admin panel")
async def return_admin(msg):
    await msg.answer("🛠 <b>Admin panel</b>",reply_markup=keyboards.admin_menu())

@router.message(F.text=="📊 Statistika")
async def stats_text(msg):
    if not await allowed(msg.from_user.id,"stats"): return await msg.answer("⛔ Ruxsat yo‘q.")
    s=await db.stats()
    await msg.answer(f"📊 <b>Statistika</b>\n\n👥 Jami foydalanuvchilar: {s['users']}\n🟢 Faol: {s['active']}\n🚫 Bloklangan: {s['banned']}\n🎬 Kinolar: {s['movies']}\n👁 Ko‘rishlar: {s['views']}\n💳 Kutilayotgan cheklar: {s['pending']}\n✅ Tasdiqlangan to‘lovlar: {s['approved']}\n💎 Premium/VIP: {s['vip']}",reply_markup=keyboards.admin_menu())

@router.message(F.text=="➕ Kino / Serial / Drama yuklash")
async def upload_type_start(msg,state):
    if not await allowed(msg.from_user.id,"movies"): return await msg.answer("⛔ Ruxsat yo‘q.")
    await state.clear()
    await state.update_data(action="choose_upload_type")
    await msg.answer("➕ <b>Nima yuklaysiz?</b>",reply_markup=keyboards.upload_types())

@router.message(F.text.in_({"🎬 Kino","📺 Serial","🎭 Drama","🍥 Anime"}))
async def upload_type_chosen(msg,state):
    d=await state.get_data()
    if d.get("action")!="choose_upload_type":
        return
    await state.update_data(content_type=msg.text,action="choose_upload_mode")
    await msg.answer("Yuklash turini tanlang:\n\n📌 Bitta kino — bitta kodga bitta video.\n🎚 Bitta kodga variantlar — til yoki sifat variantlari.\n📦 Ko‘p kino — har biriga alohida kod.",reply_markup=keyboards.upload_modes())

@router.message(F.text.in_({"📌 Bitta kino","🎚 Bitta kodga variantlar","📦 Ko‘p kino (alohida kodlar)"}))
async def upload_mode_chosen(msg,state):
    d=await state.get_data()
    if d.get("action")!="choose_upload_mode":
        return
    await state.update_data(upload_mode=msg.text)
    await state.set_state(MovieFlow.code)
    await msg.answer("🔢 Kino kodini yozing:",reply_markup=keyboards.back())

@router.message(F.text=="📋 Kinolar ro‘yxati")
async def movies_list_text(msg):
    if not await allowed(msg.from_user.id,"movies"): return await msg.answer("⛔ Ruxsat yo‘q.")
    rows=await db.movie_list(30)
    if not rows: return await msg.answer("📋 Kino bazasi hozircha bo‘sh.",reply_markup=keyboards.movie_admin())
    body=["📋 <b>Kinolar ro‘yxati</b>"]
    for i,m in enumerate(rows,1):
        body.append(f"{i}. <code>{m['code']}</code> · {m.get('title') or 'Nomsiz'} · 👁 {m['views_count']}")
    await msg.answer("\n".join(body),reply_markup=keyboards.movie_admin())

@router.message(F.text=="🔎 Topish / tahrirlash")
async def find_movie_text(msg,state):
    if not await allowed(msg.from_user.id,"movies"): return await msg.answer("⛔ Ruxsat yo‘q.")
    await state.set_state(AdminInput.value); await state.update_data(action="edit_movie")
    await msg.answer("🔎 Kino kodi yoki nomini yozing — topilgan kino ma’lumotlarini shu yerdan tahrirlaysiz.",reply_markup=keyboards.back())

@router.message(F.text=="➕ Qism qo‘shish")
async def add_part_text(msg,state):
    if not await allowed(msg.from_user.id,"movies"): return await msg.answer("⛔ Ruxsat yo‘q.")
    await state.set_state(AdminInput.value)
    await state.update_data(action="part_movie")
    await msg.answer("Qism qo‘shiladigan kino kodini yuboring:",reply_markup=keyboards.back())

@router.message(F.text=="🗑 Kino o‘chirish")
async def delete_movie_text(msg,state):
    if not await allowed(msg.from_user.id,"movies"): return await msg.answer("⛔ Ruxsat yo‘q.")
    await state.set_state(AdminInput.value); await state.update_data(action="delete_movie")
    await msg.answer("🗑 O‘chiriladigan kino kodini yuboring:",reply_markup=keyboards.back())

@router.message(F.text=="🔐 Majburiy kanallar")
async def channel_root_text(msg):
    if not await allowed(msg.from_user.id,"channels"): return await msg.answer("⛔ Ruxsat yo‘q.")
    rows=await db.get_channels()
    await msg.answer(f"🔐 <b>Majburiy obuna kanallari</b>\n\nJami: {len(rows)} ta",reply_markup=keyboards.channel_menu())

@router.message(F.text=="➕ Kanal qo‘shish")
async def channel_add_text(msg):
    if not await allowed(msg.from_user.id,"channels"): return await msg.answer("⛔ Ruxsat yo‘q.")
    await msg.answer("Qaysi turdagi obuna manbasini qo‘shamiz?",reply_markup=keyboards.ik([
        [("📣 Telegram kanal/guruh","channel:telegram")],
        [("🌐 Oddiy tashqi havola","channel:external")],
        [("🤖 Telegram bot","channel:bot")]
    ]))

@router.message(F.text=="📋 Ro‘yxatni ko‘rish")
async def channel_list_text(msg):
    if not await allowed(msg.from_user.id,"channels"): return await msg.answer("⛔ Ruxsat yo‘q.")
    rows=await db.get_channels()
    if not rows: return await msg.answer("Hozircha majburiy kanal yo‘q.",reply_markup=keyboards.channel_menu())
    for ch in rows:
        await msg.answer(f"#{ch['id']} · {ch['title']}\n{ch['url']}",reply_markup=keyboards.ik([[("🗑 O‘chirish",f"channel:del:{ch['id']}")]]))

@router.message(F.text=="🗑 Kanalni o‘chirish")
async def channel_delete_text(msg):
    if not await allowed(msg.from_user.id,"channels"): return await msg.answer("⛔ Ruxsat yo‘q.")
    rows=await db.get_channels()
    if not rows: return await msg.answer("O‘chirish uchun kanal yo‘q.")
    for ch in rows:
        await msg.answer(f"{ch['id']} — {ch['title']}",reply_markup=keyboards.ik([[("🗑 O‘chirish",f"channel:del:{ch['id']}")]]))

@router.message(F.text=="💎 Premium/VIP sozlash")
async def premium_root_text(msg):
    if not await allowed(msg.from_user.id,"settings"): return await msg.answer("⛔ Ruxsat yo‘q.")
    ts=await db.tariffs(False)
    await msg.answer(f"💎 <b>Premium/VIP sozlamalari</b>\n\nTariflar: {len(ts)} ta\nQuyidagi tugmalardan boshqaring.",reply_markup=keyboards.premium_menu())

@router.message(F.text=="📋 Premium tariflar")
async def premium_tariffs_text(msg):
    if not await allowed(msg.from_user.id,"settings"): return await msg.answer("⛔ Ruxsat yo‘q.")
    ts=await db.tariffs(False)
    if not ts: return await msg.answer("Tariflar hali yaratilmagan.")
    lines=["📋 <b>Premium/VIP tariflari</b>"]
    for t in ts: lines.append(f"• {t['title']} — {t['days']} kun — {t['price']:,} so‘m — {t['kind']}")
    await msg.answer("\n".join(lines),reply_markup=keyboards.premium_menu())

@router.message(F.text=="💳 To‘lov tizimlari")
async def payment_systems_text(msg):
    if not await allowed(msg.from_user.id,"settings"): return await msg.answer("⛔ Ruxsat yo‘q.")
    cs=await db.cards()
    lines=["💳 <b>To‘lov tizimlari</b>"]
    lines += [f"• {x['number']} — {x['holder']}" for x in cs] or ["Hali karta qo‘shilmagan."]
    await msg.answer("\n".join(lines),reply_markup=keyboards.rk([["➕ Karta qo‘shish"],["⬅️ Orqaga"]]))

@router.message(F.text=="➕ Karta qo‘shish")
async def card_add_text(msg,state):
    if not await allowed(msg.from_user.id,"settings"): return await msg.answer("⛔ Ruxsat yo‘q.")
    await state.set_state(AdminInput.value); await state.update_data(action="card_number")
    await msg.answer("Karta raqamini yuboring:",reply_markup=keyboards.back())

@router.message(F.text=="📥 Zayavkalar")
async def requests_text(msg):
    if not await allowed(msg.from_user.id,"channels"): return await msg.answer("⛔ Ruxsat yo‘q.")
    await msg.answer("📥 Join-request arizalari ro‘yxati Telegram bot API imkoniyatlari doirasida ko‘rsatiladi.")

@router.message(F.text=="📨 Xabar yuborish")
async def broadcast_menu_text(msg):
    if not await allowed(msg.from_user.id,"broadcast"): return await msg.answer("⛔ Ruxsat yo‘q.")
    await msg.answer("📨 Xabar foydalanuvchilarga qanday yuborilsin?",reply_markup=keyboards.broadcast_types())

@router.message(F.text.in_({"💬 Oddiy","📨 Forward"}))
async def broadcast_type_text(msg,state):
    if not await allowed(msg.from_user.id,"broadcast"): return await msg.answer("⛔ Ruxsat yo‘q.")
    await state.set_state(AdminInput.broadcast)
    await state.update_data(broadcast_mode=msg.text)
    await msg.answer("✍️ Foydalanuvchilarga yuboriladigan xabarni shu yerga yuboring.")

@router.message(F.text=="📬 Kanalga post")
async def channel_post_text(msg):
    if not await allowed(msg.from_user.id,"broadcast"): return await msg.answer("⛔ Ruxsat yo‘q.")
    await msg.answer("📬 <b>Postlar bo‘limi</b>\nKanal yoki guruhga post yaratish funksiyasi alohida sozlanadi.")

@router.message(F.text=="👮 Adminlar")
async def admins_text(msg):
    if not await allowed(msg.from_user.id,"settings"): return await msg.answer("⛔ Ruxsat yo‘q.")
    rows=await db._all("SELECT user_id,permissions FROM admins ORDER BY user_id")
    await msg.answer("👮 <b>Adminlar</b>\n"+"\n".join(f"• {x['user_id']} — {x['permissions']}" for x in rows) if rows else "Hozircha qo‘shimcha admin yo‘q.")

@router.message(F.text=="🌐 Web Panel")
async def web_panel_text(msg):
    from config import WEBAPP_URL
    if WEBAPP_URL:
        await msg.answer("🌐 Web Panel: "+WEBAPP_URL)
    else:
        await msg.answer("🌐 Web Panel manzili hali sozlanmagan.")

@router.message(F.text=="🔗 Referal")
async def referral_text(msg):
    await msg.answer(f"🔗 Referal havolangiz:\nhttps://t.me/{(await msg.bot.get_me()).username}?start=ref_{msg.from_user.id}")

@router.message(F.text=="🏠 Asosiy menyu")
async def main_menu_text(msg):
    await msg.answer("🏠 Asosiy menyu",reply_markup=keyboards.main_menu())

@router.message(F.text=="◀️ Orqaga")
async def root_back_text(msg):
    await msg.answer("🛠 <b>Admin panel</b>",reply_markup=keyboards.admin_menu())
