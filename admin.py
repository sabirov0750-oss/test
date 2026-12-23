"""Admin: navigatsiya, kinolar (CRUD, qism, variant), statistika, broadcast, majburiy obuna, cheklar."""
import asyncio, logging, re
from aiogram import Router, F, Bot
from aiogram.types import Message, CallbackQuery
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.exceptions import TelegramRetryAfter
import db, keyboards
from states import MovieFlow, VariantFlow, EditMovie, AdminInput, ChannelFlow
from utils import e, Perm, IsAdmin, parse_int

log = logging.getLogger(__name__)
router = Router()
_tasks = set()


def spawn(coro):
    t = asyncio.create_task(coro)
    _tasks.add(t)
    t.add_done_callback(_tasks.discard)


def extract_media(msg):
    f = msg.video or msg.document
    o = getattr(msg, "forward_origin", None)
    chat = mid = None
    if o and getattr(o, "type", None) == "channel":
        chat, mid = o.chat.id, o.message_id
    return (f.file_id if f else None), ("document" if msg.document else "video"), chat, mid


async def send_many(users, fn):
    sent = failed = 0
    for u in users:
        try:
            await fn(u["user_id"]); sent += 1
        except TelegramRetryAfter as ex:
            await asyncio.sleep(ex.retry_after)
            try: await fn(u["user_id"]); sent += 1
            except Exception: failed += 1
        except Exception:
            failed += 1
        await asyncio.sleep(0.04)
    return sent, failed


# ───────── kirish va navigatsiya ─────────
@router.message(Command("admin"))
async def admin_home(msg, state: FSMContext):
    if not await db.is_admin(msg.from_user.id):
        await msg.answer("Admin ruxsati yo‘q."); return
    await state.clear()
    await msg.answer("🛠 <b>Admin boshqaruv paneli</b>\n\nKerakli bo‘limni tanlang:", reply_markup=keyboards.admin_menu())


@router.message(F.text.in_({"⬅️ Orqaga", "❌ Bekor qilish"}), IsAdmin())
async def nav_back(msg, state: FSMContext):
    st = await state.get_state() or ""
    await state.clear()
    if st.startswith("UserFlow"):
        await msg.answer("🏠 Asosiy menyu", reply_markup=await keyboards.user_menu())
    elif st.startswith(("MovieFlow", "VariantFlow", "EditMovie")):
        await msg.answer("🎬 Kino boshqaruvi", reply_markup=keyboards.movie_admin())
    else:
        await msg.answer("🛠 <b>Admin panel</b>", reply_markup=keyboards.admin_menu())


@router.message(F.text.in_({"⬅️ Admin panel", "🔀 Eski/yangi panel"}), IsAdmin())
async def return_admin(msg, state: FSMContext):
    await state.clear()
    await msg.answer("🛠 <b>Admin panel</b>", reply_markup=keyboards.admin_menu())


@router.message(F.text.in_({"◀️ Orqaga", "🏠 Asosiy menyu"}), IsAdmin())
async def leave_admin(msg, state: FSMContext):
    await state.clear()
    await msg.answer("🏠 Asosiy menyu", reply_markup=await keyboards.user_menu())


@router.callback_query(F.data == "cancel", IsAdmin())
async def cancel_flow(call, state: FSMContext):
    await state.clear()
    await call.message.answer("❌ Amal bekor qilindi.", reply_markup=keyboards.admin_menu()); await call.answer()


@router.message(F.text == "🎬 Kinolar", Perm("movies"))
async def movie_root(msg, state: FSMContext):
    await state.clear()
    await msg.answer("🎬 <b>Kinolar bo‘limi</b>\n\nKino va videolarni shu yerdan boshqaring.", reply_markup=keyboards.movie_admin())


# ───────── kino yuklash: tur → rejim → ma’lumotlar ─────────
@router.message(F.text == "➕ Kino / Serial / Drama yuklash", Perm("movies"))
async def upload_type_start(msg, state: FSMContext):
    await state.clear()
    await state.update_data(step="type")
    await msg.answer("➕ <b>Nima yuklaysiz?</b>", reply_markup=keyboards.upload_types())


@router.message(F.text.in_({"🎬 Kino", "📺 Serial", "🎭 Drama", "🍥 Anime"}), StateFilter(None), Perm("movies"))
async def upload_type_chosen(msg, state: FSMContext):
    if (await state.get_data()).get("step") != "type":
        return
    await state.update_data(content_type=msg.text, step="mode")
    await msg.answer("Yuklash turini tanlang:\n\n📌 Bitta kino — bitta kodga bitta video.\n🎚 Bitta kodga variantlar — til yoki sifat variantlari.\n📦 Ko‘p kino — har biriga alohida kod.",
                     reply_markup=keyboards.upload_modes())


@router.message(F.text.in_({"📌 Bitta kino", "🎚 Bitta kodga variantlar", "📦 Ko‘p kino (alohida kodlar)"}), StateFilter(None), Perm("movies"))
async def upload_mode_chosen(msg, state: FSMContext):
    if (await state.get_data()).get("step") != "mode":
        return
    await state.update_data(upload_mode=msg.text, step=None)
    await state.set_state(MovieFlow.code)
    await msg.answer("🔢 Kino kodini yozing (harf, raqam, _ yoki -):", reply_markup=keyboards.back())


@router.message(MovieFlow.code)
async def add_code(msg, state: FSMContext):
    code = (msg.text or "").strip()
    if code == "❌ Bekor qilish":
        await state.clear()
        await msg.answer("✅ Ko‘p kino yuklash yakunlandi.", reply_markup=keyboards.movie_admin())
        return
    if not re.fullmatch(r"[A-Za-z0-9_\-]{1,40}", code):
        await msg.answer("Kod faqat harf, raqam, _ va - dan iborat bo‘lsin (40 belgigacha)."); return
    if await db.get_movie(code):
        await msg.answer("Bu kod band. Boshqa kod yuboring."); return
    d = await state.get_data()
    await state.update_data(code=code)
    if d.get("upload_mode") == "🎚 Bitta kodga variantlar":
        await state.set_state(MovieFlow.title)
        await msg.answer("📝 Kino nomini kiriting yoki ⏭ O‘tkazib yuborish tugmasini bosing:", reply_markup=keyboards.skip())
    else:
        await state.set_state(MovieFlow.media)
        await msg.answer("🎥 Videoni yuboring yoki kino joylangan kanal postini botga forward qiling.")


@router.message(MovieFlow.media)
async def add_media(msg, state: FSMContext):
    fid, mtype, chat, mid = extract_media(msg)
    if not fid and not mid:
        await msg.answer("Video fayl yoki Telegram kanal postini forward qiling."); return
    await state.update_data(video=fid, media_type=mtype, source_chat_id=chat, source_message_id=mid)
    await state.set_state(MovieFlow.title)
    await msg.answer("📝 Kino nomini kiriting yoki ⏭ O‘tkazib yuborish tugmasini bosing:", reply_markup=keyboards.skip())


SKIP = "⏭ O‘tkazib yuborish"


@router.message(MovieFlow.title)
async def add_title(msg, state: FSMContext):
    await state.update_data(title=None if msg.text == SKIP else (msg.text or "").strip())
    await state.set_state(MovieFlow.year)
    await msg.answer("📅 Chiqqan yilini kiriting yoki o‘tkazing:", reply_markup=keyboards.skip())


@router.message(MovieFlow.year)
async def add_year(msg, state: FSMContext):
    await state.update_data(year=None if msg.text == SKIP else (msg.text or "").strip())
    await state.set_state(MovieFlow.genre)
    await msg.answer("🎭 Janrni tanlang:", reply_markup=keyboards.genre(await db.genres()))


@router.message(MovieFlow.genre)
async def add_genre(msg, state: FSMContext):
    value = (msg.text or "").strip()
    d = await state.get_data()
    if value == "➕ Janr qo‘shish":
        await state.update_data(awaiting_custom_genre=True)
        await msg.answer("Janr nomini yozing:"); return
    if d.get("awaiting_custom_genre"):
        if not value or len(value) > 30 or "|" in value:
            await msg.answer("Janr nomi 1–30 belgidan iborat bo‘lsin va «|» belgisini ishlatmang.")
            return
        names = await db.genres()
        if value not in names:
            await db.set_genres(names + [value])
        await state.update_data(genre=value, awaiting_custom_genre=False)
    else:
        selected = value.removeprefix("🎭 ").strip()
        if selected not in await db.genres():
            await msg.answer("Janrni pastdagi tugmalardan tanlang yoki «➕ Janr qo‘shish» tugmasini bosing.",
                             reply_markup=keyboards.genre(await db.genres()))
            return
        await state.update_data(genre=selected)
    await state.set_state(MovieFlow.description)
    await msg.answer("📄 Tavsif yozing yoki ⏭ O‘tkazib yuborish tugmasini bosing:", reply_markup=keyboards.skip())


@router.message(MovieFlow.description)
async def add_desc(msg, state: FSMContext):
    await state.update_data(description=None if msg.text == SKIP else (msg.text or "").strip())
    await state.set_state(MovieFlow.cover)
    await msg.answer("🖼 Poster yuboring yoki o‘tkazing:", reply_markup=keyboards.skip())


@router.message(MovieFlow.cover)
async def add_cover(msg, state: FSMContext):
    cover = msg.photo[-1].file_id if msg.photo else None
    if msg.text != SKIP and not cover:
        await msg.answer("Poster rasmi yoki o‘tkazib yuborish tugmasini yuboring."); return
    await state.update_data(cover=cover)
    await state.set_state(MovieFlow.access)
    await msg.answer("🔐 Kontent turini tanlang:", reply_markup=keyboards.paid())


ACCESS = {"🔒 Tekin": "free", "⭐ Premium": "premium", "💎 VIP": "vip", "💰 Pullik": "paid", "📞 Aloqada": "contact"}


@router.message(MovieFlow.access)
async def access_type(msg, state: FSMContext):
    access = ACCESS.get((msg.text or "").strip())
    if not access:
        await msg.answer("Quyidagi tugmalardan birini tanlang:", reply_markup=keyboards.paid()); return
    await state.update_data(access=access)
    if access == "paid":
        await state.set_state(MovieFlow.price)
        await msg.answer("💰 Narxni so‘mda kiriting:")
    else:
        await save_movie(msg, state, 0)


@router.message(MovieFlow.price)
async def add_price(msg, state: FSMContext):
    price = parse_int(msg.text, 1, 10**10)
    if price is None:
        await msg.answer("Narxni musbat raqamda kiriting."); return
    await save_movie(msg, state, price)


async def save_movie(msg, state, price):
    d = await state.get_data()
    access = d.get("access") or "free"
    mid = await db.add_movie(d["code"], d.get("title"), d.get("year"), d.get("genre"), d.get("description"), d.get("video"),
                             d.get("cover"), access != "free", price, d.get("source_chat_id"), d.get("source_message_id"),
                             access, d.get("media_type", "video"), d.get("content_type"))
    mode, ctype = d.get("upload_mode"), d.get("content_type")
    await state.clear()
    await msg.answer(f"✅ Kino saqlandi!\nKod: <code>{e(d['code'])}</code>\nNom: {e(d.get('title') or 'Kiritilmagan')}")
    if await db.get_setting("notify_new", "0") == "1":
        spawn(notify_new_movie(msg.bot, d.get("title") or "Yangi kino", d["code"]))
    if mode == "🎚 Bitta kodga variantlar":
        await state.set_state(VariantFlow.media)
        await state.update_data(movie_id=mid, access=access, price=price, upload_mode=mode, content_type=ctype)
        await msg.answer("🎚 Birinchi variant videosini yuboring (yoki kanal postini forward qiling).", reply_markup=keyboards.back())
    elif mode == "📦 Ko‘p kino (alohida kodlar)":
        await state.set_state(MovieFlow.code)
        await state.update_data(upload_mode=mode, content_type=ctype)
        await msg.answer("📦 Keyingi kino kodini yozing (tugatish uchun ❌ Bekor qilish):", reply_markup=keyboards.skip())
    else:
        await msg.answer("Agar shu kodga boshqa qismlar yoki variantlar bo‘lsa, qo‘shishingiz mumkin.", reply_markup=keyboards.movie_saved(mid))
        await msg.answer("🎬 Kino boshqaruvi", reply_markup=keyboards.movie_admin())


async def notify_new_movie(bot, title, code):
    me = await bot.me()
    text = f"🆕 <b>Yangi kino qo‘shildi!</b>\n🎬 {e(title)}\n🔢 Kod: <code>{e(code)}</code>\n\n▶️ https://t.me/{me.username}?start={code}"
    await send_many(await db.all_users(), lambda uid: bot.send_message(uid, text))


# ───────── variantlar ─────────
LANGS = ["🇺🇿 O‘zbekcha", "🇷🇺 Ruscha", "🇬🇧 Inglizcha", "🌐 Boshqa"]
QUALITIES = ["480p", "720p", "1080p"]


@router.callback_query(F.data.startswith("me:variant:"), Perm("movies"))
async def variant_from_menu(call, state: FSMContext):
    mid = int(call.data.rsplit(":", 1)[1])
    m = await db.movie_id(mid)
    if not m: await call.answer("Kino topilmadi.", show_alert=True); return
    await state.clear()
    await state.set_state(VariantFlow.media)
    await state.update_data(movie_id=mid, access=m.get("access_type") or "free", price=m.get("price") or 0)
    await call.message.answer("🎚 Variant videosini yuboring (yoki kanal postini forward qiling).", reply_markup=keyboards.back())
    await call.answer()


@router.message(VariantFlow.media)
async def var_media(msg, state: FSMContext):
    fid, mtype, chat, mid = extract_media(msg)
    if not fid and not mid:
        await msg.answer("Video fayl yoki kanal postini yuboring."); return
    await state.update_data(v_file=fid, v_type=mtype, v_chat=chat, v_mid=mid)
    await state.set_state(VariantFlow.lang)
    await msg.answer("🗣 Tilni tanlang:", reply_markup=keyboards.ik([[(l, f"vl:{i}")] for i, l in enumerate(LANGS)]))


@router.callback_query(VariantFlow.lang, F.data.startswith("vl:"), Perm("movies"))
async def var_lang(call, state: FSMContext):
    await state.update_data(v_lang=LANGS[int(call.data[3:])].split(" ", 1)[1])
    await state.set_state(VariantFlow.quality)
    await call.message.answer("📺 Sifatni tanlang:", reply_markup=keyboards.ik([[(q, f"vq:{q}") for q in QUALITIES]]))
    await call.answer()


@router.callback_query(VariantFlow.quality, F.data.startswith("vq:"), Perm("movies"))
async def var_quality(call, state: FSMContext):
    d = await state.get_data()
    await db.add_variant(d["movie_id"], d["v_lang"], call.data[3:], d.get("access") or "free", d.get("price") or 0,
                         d.get("v_file"), d.get("v_chat"), d.get("v_mid"), d.get("v_type") or "video")
    await state.set_state(VariantFlow.media)
    await call.message.answer(f"✅ Variant saqlandi: {d['v_lang']} · {call.data[3:]}\n\nYana variant videosini yuboring yoki yakunlang.",
                              reply_markup=keyboards.ik([[("✅ Yakunlash", "part:done")]]))
    await call.answer()


# ───────── kinolar ro‘yxati, qism, o‘chirish ─────────
@router.message(F.text == "📋 Kinolar ro‘yxati", Perm("movies"))
async def movies_list_text(msg):
    rows = await db.movie_list(40)
    if not rows:
        await msg.answer("📋 Kino bazasi hozircha bo‘sh."); return
    body = ["📋 <b>Kinolar ro‘yxati</b>"]
    for i, m in enumerate(rows, 1):
        body.append(f"{i}. <code>{e(m['code'])}</code> · {e(m.get('title') or 'Nomsiz')} · {m.get('access_type', 'free')} · 👁 {m['views_count']}")
    await msg.answer("\n".join(body))


@router.message(F.text == "🗑 Kino o‘chirish", Perm("movies"))
async def delete_movie_text(msg, state: FSMContext):
    await state.set_state(AdminInput.value); await state.update_data(action="delete_movie")
    await msg.answer("🗑 O‘chiriladigan kino kodini yuboring:", reply_markup=keyboards.back())


@router.message(F.text == "➕ Qism qo‘shish", Perm("movies"))
async def add_part_text(msg, state: FSMContext):
    await state.set_state(AdminInput.value); await state.update_data(action="part_movie")
    await msg.answer("Qism qo‘shiladigan kino kodini yuboring:", reply_markup=keyboards.back())


@router.callback_query(F.data.startswith("part:add:"), Perm("movies"))
async def part_add_inline(call, state: FSMContext):
    mid = int(call.data.rsplit(":", 1)[1])
    if not await db.movie_id(mid): await call.answer("Kino topilmadi.", show_alert=True); return
    await state.set_state(AdminInput.value)
    await state.update_data(action="part_media", movie_id=mid)
    await call.message.answer("Shu kodga navbatdagi qism videosini yoki kanal postini yuboring.", reply_markup=keyboards.back())
    await call.answer()


@router.callback_query(F.data == "part:done", Perm("movies"))
async def part_done(call, state: FSMContext):
    await state.clear()
    await call.message.answer("✅ Saqlandi.", reply_markup=keyboards.movie_admin()); await call.answer()


# ───────── topish / tahrirlash ─────────
def edit_kb(mid):
    return keyboards.ik([
        [("✏️ Nom", f"me:title:{mid}"), ("📅 Yil", f"me:year:{mid}")],
        [("🎭 Janr", f"me:genre:{mid}"), ("📝 Tavsif", f"me:description:{mid}")],
        [("🖼 Poster", f"me:cover:{mid}"), ("🔐 Tur / narx", f"me:access:{mid}")],
        [("➕ Qism", f"part:add:{mid}"), ("🎚 Variant", f"me:variant:{mid}")],
        [("🗑 O‘chirish", f"me:delete:{mid}")],
    ])


async def show_edit(target, m):
    await target.answer(f"🎬 <b>{e(m.get('title') or 'Nomsiz')}</b>\n🔢 Kod: <code>{e(m['code'])}</code>\n📅 {e(m.get('year') or '—')} · 🎭 {e(m.get('genre') or '—')}\n"
                        f"🔐 {m.get('access_type')} · 💰 {m.get('price', 0):,} so‘m · 👁 {m['views_count']}", reply_markup=edit_kb(m["id"]))


@router.message(F.text == "🔎 Topish / tahrirlash", Perm("movies"))
async def find_movie_text(msg, state: FSMContext):
    await state.set_state(AdminInput.value); await state.update_data(action="find_movie")
    await msg.answer("🔎 Kino kodi yoki nomini yozing:", reply_markup=keyboards.back())


@router.callback_query(F.data.startswith("me:open:"), Perm("movies"))
async def me_open(call):
    m = await db.movie_id(int(call.data.rsplit(":", 1)[1]))
    if m: await show_edit(call.message, m)
    await call.answer()


@router.callback_query(F.data.regexp(r"^me:(title|year|genre|description|cover):\d+$"), Perm("movies"))
async def me_field(call, state: FSMContext):
    _, field, mid = call.data.split(":")
    await state.set_state(EditMovie.value); await state.update_data(field=field, mid=int(mid))
    prompt = "🖼 Yangi poster rasmini yuboring:" if field == "cover" else "Yangi qiymatni yozing (tozalash uchun «-» yuboring):"
    await call.message.answer(prompt, reply_markup=keyboards.back()); await call.answer()


@router.message(EditMovie.value)
async def me_value(msg, state: FSMContext):
    d = await state.get_data(); field = d["field"]
    if field == "price":
        v = parse_int(msg.text, 1, 10**10)
        if v is None: await msg.answer("Musbat raqam kiriting."); return
        await db.update_movie(d["mid"], access_type="paid", is_paid=True, price=v)
    elif field == "cover":
        if not msg.photo: await msg.answer("Rasm yuboring."); return
        await db.update_movie(d["mid"], cover_file_id=msg.photo[-1].file_id)
    else:
        txt = (msg.text or "").strip()
        await db.update_movie(d["mid"], **{field: None if txt == "-" else txt})
    await state.clear()
    await msg.answer("✅ Yangilandi.", reply_markup=keyboards.movie_admin())
    m = await db.movie_id(d["mid"])
    if m: await show_edit(msg, m)


@router.callback_query(F.data.regexp(r"^me:access:\d+$"), Perm("movies"))
async def me_access(call):
    mid = call.data.rsplit(":", 1)[1]
    await call.message.answer("🔐 Yangi tur:", reply_markup=keyboards.ik(
        [[("🔒 Tekin", f"ma:{mid}:free"), ("⭐ Premium", f"ma:{mid}:premium")],
         [("💎 VIP", f"ma:{mid}:vip"), ("💰 Pullik", f"ma:{mid}:paid")],
         [("📞 Aloqada", f"ma:{mid}:contact")]]))
    await call.answer()


@router.callback_query(F.data.startswith("ma:"), Perm("movies"))
async def me_access_set(call, state: FSMContext):
    _, mid, access = call.data.split(":"); mid = int(mid)
    if access not in set(ACCESS.values()):
        await call.answer("Kontent turi noto‘g‘ri.", show_alert=True)
        return
    if not await db.movie_id(mid):
        await call.answer("Kino topilmadi.", show_alert=True)
        return
    if access == "paid":
        await state.set_state(EditMovie.value); await state.update_data(field="price", mid=mid)
        await call.message.answer("💰 Narxni so‘mda kiriting:", reply_markup=keyboards.back())
    else:
        await db.update_movie(mid, access_type=access, is_paid=access != "free", price=0)
        await call.message.answer("✅ Tur o‘zgartirildi.")
    await call.answer()


@router.callback_query(F.data.regexp(r"^me:delete:\d+$"), Perm("movies"))
async def me_delete(call):
    mid = call.data.rsplit(":", 1)[1]
    await call.message.answer("⚠️ Kino va uning qismlari/variantlari o‘chiriladi. Tasdiqlaysizmi?",
                              reply_markup=keyboards.ik([[("🗑 Ha, o‘chirish", f"md:{mid}"), ("❌ Yo‘q", "cancel")]]))
    await call.answer()


@router.callback_query(F.data.startswith("md:"), Perm("movies"))
async def me_delete_ok(call):
    await db.delete_movie(int(call.data[3:]))
    await call.message.answer("🗑 Kino o‘chirildi."); await call.answer()


# ───────── umumiy matn-kiritish oqimi (AdminInput.value) ─────────
@router.message(AdminInput.value)
async def admin_input(msg, state: FSMContext, bot: Bot):
    d = await state.get_data(); action = d.get("action"); value = (msg.text or "").strip()
    perm = "payments" if action == "reject_payment" else "movies"
    if not await Perm(perm)(msg):
        await state.clear(); await msg.answer("⛔ Ruxsat yo‘q."); return
    if action == "delete_movie":
        m = await db.get_movie(value)
        if m: await db.delete_movie(m["id"]); await msg.answer("🗑 Kino o‘chirildi.", reply_markup=keyboards.movie_admin())
        else: await msg.answer("Kod topilmadi.")
        await state.clear()
    elif action == "part_movie":
        m = await db.get_movie(value)
        if not m: await msg.answer("Kod topilmadi."); return
        await state.update_data(movie_id=m["id"], action="part_media")
        await msg.answer("Qism videosini yoki manba kanal postini yuboring.")
    elif action == "part_media":
        fid, mtype, chat, mid = extract_media(msg)
        if not fid and not mid: await msg.answer("Video yoki kanal posti kerak."); return
        await db.add_part(d["movie_id"], fid, chat, mid, mtype)
        await msg.answer("✅ Kino qismi qo‘shildi. Yana yuborishingiz mumkin yoki ⬅️ Orqaga bosing.",
                         reply_markup=keyboards.ik([[("✅ Yakunlash", "part:done")]]))
    elif action == "find_movie":
        m = await db.get_movie(value)
        if m:
            await state.clear(); await show_edit(msg, m); return
        found = await db.search_movies(value, 8)
        if not found: await msg.answer("Hech narsa topilmadi."); return
        await state.clear()
        await msg.answer("Topilganlar:", reply_markup=keyboards.ik([[(f"{x.get('title') or 'Nomsiz'} ({x['code']})", f"me:open:{x['id']}")] for x in found]))
    elif action == "reject_payment":
        p = await db.review_payment(d["pid"], msg.from_user.id, "rejected", value)
        if p:
            try: await bot.send_message(p["user_id"], "❌ To‘lov rad etildi. Sabab: " + value)
            except Exception: pass
            await msg.answer("Rad etish yakunlandi.")
        else:
            await msg.answer("Chek avval ko‘rib chiqilgan.")
        await state.clear()
    else:
        await msg.answer("Bu amal uchun ma’lumot kiritish oqimi topilmadi."); await state.clear()


# ───────── statistika ─────────
@router.message(F.text == "📊 Statistika", Perm("stats"))
async def stats_text(msg):
    s = await db.stats()
    await msg.answer(f"📊 <b>Statistika</b>\n\n👥 Jami foydalanuvchilar: {s['users']}\n🟢 Faol (30 kun): {s['active']}\n🚫 Bloklangan: {s['banned']}\n"
                     f"🎬 Kinolar: {s['movies']}\n👁 Ko‘rishlar: {s['views']}\n💳 Kutilayotgan cheklar: {s['pending']}\n"
                     f"✅ Tasdiqlangan to‘lovlar: {s['approved']} ({s['revenue']:,} so‘m)\n💎 Premium/VIP: {s['vip']}\n✉️ Yangi so‘rovlar: {s['requests']}")


# ───────── broadcast ─────────
@router.message(F.text == "📨 Xabar yuborish", Perm("broadcast"))
async def broadcast_menu_text(msg, state: FSMContext):
    await state.clear()
    await msg.answer("📨 Xabar foydalanuvchilarga qanday yuborilsin?", reply_markup=keyboards.broadcast_types())


@router.message(F.text.in_({"💬 Oddiy", "📨 Forward"}), Perm("broadcast"))
async def broadcast_type_text(msg, state: FSMContext):
    await state.set_state(AdminInput.broadcast)
    await state.update_data(broadcast_mode=msg.text)
    await msg.answer("✍️ Foydalanuvchilarga yuboriladigan xabarni (matn, rasm, video yoki forward post) shu yerga yuboring.", reply_markup=keyboards.back())


async def run_broadcast(bot, admin_id, chat_id, message_id, mode):
    users = await db.all_users()
    if mode == "📨 Forward":
        fn = lambda uid: bot.forward_message(uid, chat_id, message_id)
    else:
        fn = lambda uid: bot.copy_message(uid, chat_id, message_id)
    sent, failed = await send_many(users, fn)
    try: await bot.send_message(admin_id, f"📣 Yuborish yakunlandi.\n✅ Yuborildi: {sent}\n⚠️ Yuborilmadi: {failed}", reply_markup=keyboards.admin_menu())
    except Exception: pass


@router.message(AdminInput.broadcast)
async def broadcast_send(msg, state: FSMContext, bot: Bot):
    if not await Perm("broadcast")(msg):
        await state.clear(); return
    mode = (await state.get_data()).get("broadcast_mode", "💬 Oddiy")
    await state.clear()
    await msg.answer("⏳ Yuborish boshlandi. Tugagach hisobot keladi.", reply_markup=keyboards.admin_menu())
    spawn(run_broadcast(bot, msg.from_user.id, msg.chat.id, msg.message_id, mode))


# ───────── majburiy obuna manbalari ─────────
@router.message(F.text == "🔐 Majburiy kanallar", Perm("channels"))
async def channel_root_text(msg, state: FSMContext):
    await state.clear()
    rows = await db.get_channels()
    await msg.answer(f"🔐 <b>Majburiy obuna manbalari</b>\n\nJami: {len(rows)} ta", reply_markup=await keyboards.channel_menu())


@router.message(F.text == "➕ Kanal qo‘shish", Perm("channels"))
async def channel_add_text(msg):
    await msg.answer("Qaysi turdagi obuna manbasini qo‘shamiz?", reply_markup=keyboards.subscription_types())


KINDS = {"📣 Ommaviy / Shaxsiy (Kanal · Guruh)": "telegram", "🔐 Shaxsiy / So‘rovli havola": "request",
         "🌐 Oddiy havola": "external", "🤖 Telegram Bot": "bot"}


@router.message(F.text.in_(set(KINDS)), Perm("channels"))
async def channel_kind(msg, state: FSMContext):
    await state.clear()
    await state.set_state(ChannelFlow.title)
    await state.update_data(kind=KINDS[msg.text])
    await msg.answer("Tugma nomini yozing (foydalanuvchi shuni ko‘radi):", reply_markup=keyboards.back())


@router.message(ChannelFlow.title)
async def channel_title(msg, state: FSMContext):
    t = (msg.text or "").strip()
    if not t or len(t) > 60: await msg.answer("Nomni matn bilan kiriting (60 belgigacha)."); return
    await state.update_data(title=t); await state.set_state(ChannelFlow.target)
    kind = (await state.get_data())["kind"]
    prompt = {"telegram": "Kanal username (@kanal), t.me/kanal havolasi yoki -100... chat ID yuboring.\n⚠️ Bot kanalga admin bo‘lishi shart.",
              "request": "Kanalning -100... chat ID sini yuboring (bot admin bo‘lishi shart). Keyingi qadamda taklif havolasi so‘raladi.",
              "external": "To‘liq https:// havolani yuboring:", "bot": "Bot havolasini (https://t.me/bot) yoki @username yuboring:"}[kind]
    await msg.answer(prompt)


@router.message(ChannelFlow.target)
async def channel_target(msg, state: FSMContext, bot: Bot):
    d = await state.get_data(); kind = d["kind"]; raw = (msg.text or "").strip()
    if kind == "telegram":
        target = raw
        if "t.me/" in raw:
            tail = raw.split("t.me/", 1)[1].split("?", 1)[0].strip("/")
            if tail.startswith("+") or tail.startswith("joinchat/"):
                await msg.answer("🔐 Yopiq kanal taklif havolasi a’zolikni tekshirish uchun yetarli emas. -100... chat ID yuboring yoki «So‘rovli havola» turini tanlang."); return
            target = tail.split("/", 1)[0]
        target = target.lstrip("@")
        if not (target.startswith("-100") and target[1:].isdigit()) and not re.fullmatch(r"[A-Za-z0-9_]{5,}", target):
            await msg.answer("Kanal username (@kanal), t.me/kanal havolasi yoki -100... chat ID yuboring."); return
        chat_id = target if target.startswith("-100") else "@" + target
        from channels import bot_is_admin
        if not await bot_is_admin(bot, chat_id):
            await msg.answer("❌ Bot bu kanal/guruhda admin emas yoki unga kira olmadi. Botni ADMIN qiling va qayta yuboring."); return
        url = raw if raw.startswith(("https://", "http://")) else "https://t.me/" + target.lstrip("@")
        await db.add_channel(d["title"], chat_id, url, "telegram")
    elif kind == "request":
        if not (raw.startswith("-100") and raw[1:].isdigit()):
            await msg.answer("-100... ko‘rinishidagi chat ID yuboring."); return
        from channels import bot_can_manage_join_requests
        if not await bot_can_manage_join_requests(bot, raw):
            await msg.answer("❌ Bot admin emas yoki unda «Foydalanuvchilarni taklif qilish» huquqi yo‘q. Botga shu huquqni bering va qayta yuboring."); return
        await state.update_data(chat_id=raw); await state.set_state(ChannelFlow.url)
        await msg.answer("Endi so‘rovli (join request) taklif havolasini yuboring (https://t.me/+...):"); return
    else:
        url = raw if raw.startswith(("https://", "http://")) else "https://t.me/" + raw.lstrip("@")
        if not url.startswith(("https://", "http://")) or len(url) < 12:
            await msg.answer("To‘g‘ri havola yuboring."); return
        await db.add_channel(d["title"], None, url, "external" if kind == "external" else "bot")
    await state.clear()
    await msg.answer("✅ Obuna tugmasi qo‘shildi.", reply_markup=await keyboards.channel_menu())


@router.message(ChannelFlow.url)
async def channel_url(msg, state: FSMContext):
    url = (msg.text or "").strip()
    if not (url.startswith("https://t.me/+") or url.startswith("https://t.me/joinchat/")):
        await msg.answer("So‘rovli taklif havolasi https://t.me/+... yoki https://t.me/joinchat/... ko‘rinishida bo‘lishi kerak."); return
    d = await state.get_data()
    await db.add_channel(d["title"], d["chat_id"], url, "request")
    await state.clear()
    await msg.answer("✅ So‘rovli manba qo‘shildi. Foydalanuvchi so‘rov yuborsa, obuna hisoblanadi.", reply_markup=await keyboards.channel_menu())


@router.message(F.text.in_({"📋 Ro‘yxatni ko‘rish", "🗑 Kanalni o‘chirish"}), Perm("channels"))
async def channel_list_text(msg):
    rows = await db.get_channels()
    if not rows: await msg.answer("Hozircha majburiy kanal yo‘q."); return
    for ch in rows:
        await msg.answer(f"#{ch['id']} · {e(ch['title'])} · {ch['kind']}\n{e(ch['url'])}",
                         reply_markup=keyboards.ik([[("🗑 O‘chirish", f"channel:del:{ch['id']}")]]), disable_web_page_preview=True)


@router.callback_query(F.data.startswith("channel:del:"), Perm("channels"))
async def channel_del(call):
    await db.remove_channel(int(call.data.rsplit(":", 1)[1]))
    await call.message.answer("🗑 Manba o‘chirildi."); await call.answer()


async def order_screen():
    rows = await db.get_channels()
    if not rows: return "Manbalar yo‘q.", None
    return "🔀 Tartibni o‘zgartiring:", keyboards.ik([[(f"⬆️ {c['title'][:20]}", f"chord:up:{c['id']}"), ("⬇️", f"chord:down:{c['id']}")] for c in rows])


@router.message(F.text == "🔀 Tartib", Perm("channels"))
async def channel_order(msg):
    t, k = await order_screen(); await msg.answer(t, reply_markup=k)


@router.callback_query(F.data.startswith("chord:"), Perm("channels"))
async def channel_order_cb(call):
    _, d, cid = call.data.split(":"); await db.move_channel(int(cid), d)
    t, k = await order_screen()
    try: await call.message.edit_text(t, reply_markup=k)
    except Exception: pass
    await call.answer()


@router.message(F.text.startswith("🌐 Web katalogda obuna"), Perm("channels"))
async def web_sub_toggle(msg):
    await db.toggle_setting("web_sub", "1")
    await msg.answer("✅ Sozlama yangilandi.", reply_markup=await keyboards.channel_menu())


@router.message(F.text.startswith("⚪ Obuna tugmasi ko‘rinishi"), Perm("channels"))
async def sub_style_toggle(msg):
    v = "1" if await db.get_setting("sub_style", "1") == "2" else "2"
    await db.set_setting("sub_style", v)
    await msg.answer("✅ Sozlama yangilandi.", reply_markup=await keyboards.channel_menu())


# ───────── cheklarni ko‘rib chiqish ─────────
@router.callback_query(F.data == "adm:pending", Perm("payments"))
async def pending(call):
    ps = await db.pending_payments()
    if not ps: await call.message.answer("Kutilayotgan cheklar yo‘q.")
    for p in ps:
        caption = f"💳 Chek #{p['id']}\nUser: {p['user_id']}\nSumma: {p['amount']:,} so‘m"
        markup = keyboards.pay_review(p["id"])
        if p.get("receipt_type") == "document":
            await call.message.answer_document(p["receipt_file_id"], caption=caption, reply_markup=markup)
        else:
            await call.message.answer_photo(p["receipt_file_id"], caption=caption, reply_markup=markup)
    await call.answer()


@router.callback_query(F.data.startswith("pay:ok:"), Perm("payments"))
async def approve(call, bot: Bot):
    pid = int(call.data.rsplit(":", 1)[1])
    p = await db.approve_payment(pid, call.from_user.id)
    if not p: await call.answer("Chek avval ko‘rib chiqilgan yoki xarid qilinadigan kontent o‘chirilgan. Tasdiqlanmadi.", show_alert=True); return
    text = "✅ To‘lov tasdiqlandi. Tarifingiz faollashtirildi. Rahmat!" if p.get("tariff_id") else "✅ To‘lov tasdiqlandi. Kino sizga ochildi — kodini yuboring yoki kartadan ▶️ bosing."
    try: await bot.send_message(p["user_id"], text)
    except Exception: pass
    try: await call.message.edit_caption(caption=(call.message.caption or "") + "\n\n✅ TASDIQLANDI")
    except Exception: pass
    await call.answer("Tasdiqlandi")


@router.callback_query(F.data.startswith("pay:no:"), Perm("payments"))
async def reject_start(call, state: FSMContext):
    pid = int(call.data.rsplit(":", 1)[1])
    await state.set_state(AdminInput.value); await state.update_data(action="reject_payment", pid=pid)
    await call.message.answer("Rad etish sababini yozing:"); await call.answer()


# ───────── /setchannel: kino kanali ─────────
@router.message(Command("setchannel"), Perm("settings"))
async def set_channel(msg: Message, bot: Bot):
    parts = (msg.text or "").split()
    if len(parts) < 2:
        await msg.answer("Foydalanish:\n<code>/setchannel @kanal_username</code>\nyoki yopiq kanal uchun:\n<code>/setchannel -100123456789 https://t.me/+taklif</code>"); return
    target = parts[1]
    if target.startswith("-100") and target[1:].isdigit():
        url = parts[2] if len(parts) > 2 else ""
        chat = target
    else:
        uname = target.lstrip("@").replace("https://t.me/", "")
        if not re.fullmatch(r"[A-Za-z0-9_]{5,}", uname): await msg.answer("Username noto‘g‘ri."); return
        chat, url = "@" + uname, "https://t.me/" + uname
    await db.set_setting("post_chat", chat)
    await db.set_setting("movie_channel", url)
    await msg.answer("✅ Kino kanali saqlandi.")
