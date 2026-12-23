"""Foydalanuvchi oqimi: kod, qidiruv, katalog, premium, to‘lov, profil."""
import logging
from aiogram import Router, F, Bot
from aiogram.types import Message, CallbackQuery, ChatJoinRequest, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
import db, keyboards, texts
from channels import check_subscription
from config import OWNER_ID
from states import UserFlow
from utils import e, Btn, fmt_dt

log = logging.getLogger(__name__)
router = Router()


# ───────── yordamchilar ─────────
async def gate(msg, bot):
    uid = msg.from_user.id
    u = await db.touch_user(uid)
    if u and u.get("is_banned"):
        await msg.answer("⛔ Hisobingiz vaqtincha bloklangan.")
        return False
    if await db.is_admin(uid) or await check_subscription(bot, uid):
        return True
    await msg.answer("📢 Botdan foydalanish uchun avval quyidagi manbalarga obuna bo‘ling:", reply_markup=await keyboards.join())
    return False


async def check_access(uid, m, v=None):
    """(ruxsat bormi, tur). Admin hamma narsani ko‘radi; muddat real vaqtda tekshiriladi."""
    if await db.is_admin(uid):
        return True, "admin"
    item = v or m
    access = item.get("access_type") or ("premium" if m.get("is_paid") else "free")
    if access == "free":
        return True, "free"
    if access == "paid":
        ok = await db.has_movie_access(uid, m["id"]) or (v is not None and await db.has_variant_access(uid, v["id"]))
        return ok, "paid"
    if access == "contact":
        return False, "contact"
    if await db.get_setting("premium_on", "1") != "1":
        return True, access          # Premium tizimi o‘chirilgan: hamma ochiq
    p, vip = await db.sub_state(uid)
    if access == "vip":
        return vip, "vip"
    return (p or vip), "premium"


async def send_ad(bot, uid, placement):
    ad = await db.active_ad(placement)
    if not ad:
        return
    markup = None
    if ad.get("button_text") and (ad.get("button_url") or "").startswith(("https://", "http://")):
        markup = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=ad["button_text"], url=ad["button_url"])]])
    try:
        await bot.send_message(uid, "📢 " + ad["body"], reply_markup=markup)
    except Exception:
        pass


async def card(msg, m, bot, uid=None):
    uid = uid or msg.from_user.id
    ok, kind = await check_access(uid, m)
    ps = await db.parts(m["id"])
    vs = await db.variants(m["id"])
    access = m.get("access_type") or ("premium" if m.get("is_paid") else "free")
    lines = []
    if kind == "admin" and access != "free":
        lines.append("👑 <i>Siz admin bo‘lganingiz uchun bu kontentni ko‘ra olasiz.</i>\n")
    ctype = m.get("content_type") or "🎬 Kino"
    lines += [f"<b>{e(m.get('title') or 'Nomsiz kino')}</b>", "━━━━━━━━━━━━━━", f"{e(ctype)}  •  🔢 Kod: <code>{e(m['code'])}</code>"]
    if m.get("year"): lines.append(f"📅 Yil: <b>{e(m['year'])}</b>")
    if m.get("genre"): lines.append(f"🎭 Janr: <b>{e(m['genre'])}</b>")
    if ps: lines.append(f"📺 Qismlar: <b>{len(ps) + (1 if (m.get('video_file_id') or m.get('source_message_id')) else 0)} ta</b>")
    if vs: lines.append(f"🎚 Variantlar: <b>{len(vs)} ta</b> (til / sifat)")
    lines.append("🆓 <b>Bepul</b>" if access == "free" else
                 "📞 <b>Admin bilan kelishiladi</b>" if access == "contact" else
                 "💎 <b>Pullik kontent</b>" + (f" — {m.get('price', 0):,} so‘m" if access == "paid" else f" ({access.upper()})"))
    if m.get("description"): lines.append(f"\n📝 <i>{e(m['description'][:600])}</i>")
    me = await bot.me()
    markup = keyboards.movie_card(m, ok, kind, me.username, await db.get_setting("movie_channel", ""),
                                  await db.get_setting("share_on", "1") == "1")
    caption = "\n".join(lines)
    if m.get("cover_file_id"):
        await msg.answer_photo(m["cover_file_id"], caption=caption, reply_markup=markup)
    else:
        await msg.answer(caption, reply_markup=markup)


async def _send_one(bot, uid, item, caption=None, protect=False):
    if item.get("video_file_id"):
        try:
            if item.get("media_type") == "document":
                await bot.send_document(uid, item["video_file_id"], caption=caption, protect_content=protect)
            else:
                await bot.send_video(uid, item["video_file_id"], caption=caption, protect_content=protect)
            return True
        except Exception:
            log.warning("file_id yuborilmadi, manba postidan urinaman")
    if item.get("source_chat_id") and item.get("source_message_id"):
        try:
            await bot.copy_message(uid, item["source_chat_id"], item["source_message_id"], caption=caption, protect_content=protect)
            return True
        except Exception:
            return False
    return False


async def deliver(bot, uid, m, protect, v=None):
    """Kontentning barcha mavjud qismlarini yuboradi; qisman yuborishni muvaffaqiyat deb ko‘rsatmaydi."""
    if v is not None:
        sent = await _send_one(bot, uid, v, None, protect)
        if sent:
            await db.record_view(uid, m["id"])
        return sent

    items = []
    has_base = bool(m.get("video_file_id") or (m.get("source_chat_id") and m.get("source_message_id")))
    if has_base:
        items.append((m, "1-qism" if await db.parts(m["id"]) else None))
    parts = await db.parts(m["id"])
    # Bazadagi part_no qo‘shimcha qismlar uchun 1 dan boshlanadi;
    # asosiy video mavjud bo‘lsa, foydalanuvchiga 2-qismdan ko‘rsatamiz.
    items.extend((p, f"{p['part_no'] + (1 if has_base else 0)}-qism") for p in parts)
    if not items:
        return False

    results = []
    for item, caption in items:
        results.append(await _send_one(bot, uid, item, caption, protect))
    complete = all(results)
    if complete:
        await db.record_view(uid, m["id"])
    elif any(results):
        log.warning("Kino qisman yuborildi: movie_id=%s, uid=%s, success=%s/%s",
                    m["id"], uid, sum(results), len(results))
    return complete


async def show_code(msg, code, bot):
    m = await db.get_movie(code)
    if not m:
        await msg.answer(await texts.get("not_found"))
        return False
    await card(msg, m, bot)
    # Kod yuborilganda ruxsati bor foydalanuvchiga video darhol jo‘natiladi.
    # Pullik/Premium bloklangan kontentda esa faqat xarid/tarif tugmasi ko‘rsatiladi.
    if not await db.variants(m["id"]):
        allowed, kind = await check_access(msg.from_user.id, m)
        if allowed:
            access_type = m.get("access_type") or ("premium" if m.get("is_paid") else "free")
            protect = kind != "admin" and (access_type != "free" or
                                            await db.get_setting("share_on", "1") != "1")
            if not await deliver(bot, msg.from_user.id, m, protect):
                await msg.answer("Bu kinoga hali video biriktirilmagan yoki Telegram manbasidan yuborib bo‘lmadi.")
    return True


async def send_tariffs(msg):
    ts = await db.tariffs()
    if not ts:
        await msg.answer("Hozircha tariflar mavjud emas.", reply_markup=keyboards.back())
        return
    rows = [[(f"{'💎' if t['kind'] == 'vip' else '⭐'} {t['title']} — {t['days']} kun / {t['price']:,} so‘m", f"tariff:{t['id']}")] for t in ts]
    rows.append([("⬅️ Orqaga", "home"), ("🏠 Asosiy menyu", "home")])
    await msg.answer("⭐ Premium yoki VIP tarifini tanlang:", reply_markup=keyboards.ik(rows))


# ───────── /start ─────────
@router.message(Command("start"))
async def start(msg: Message, bot: Bot, state: FSMContext):
    await state.clear()
    args = (msg.text or "").split(maxsplit=1)
    ref = code = None
    if len(args) > 1:
        if args[1].startswith("ref_"):
            try: ref = int(args[1][4:])
            except ValueError: pass
        else:
            code = args[1].strip()
    referrer = await db.add_user(msg.from_user.id, msg.from_user.username, msg.from_user.full_name, ref)
    if referrer:
        days = await db.reward_referrer(referrer)
        if days:
            try: await bot.send_message(referrer, f"🎁 Taklifingiz bilan yangi foydalanuvchi keldi! Sizga {days} kun Premium qo‘shildi.")
            except Exception: pass
    if not await gate(msg, bot):
        return
    await msg.answer(await texts.get("welcome"), reply_markup=await keyboards.user_menu())
    await send_ad(bot, msg.from_user.id, "home")
    if code:
        await show_code(msg, code, bot)


# ───────── kod / qidiruv ─────────
@router.message(Btn("code"))
async def ask_code(msg, state: FSMContext):
    await state.set_state(UserFlow.code)
    await msg.answer("🔢 Kino kodini yuboring:", reply_markup=keyboards.back())


@router.message(UserFlow.code)
async def code_input(msg, state: FSMContext, bot: Bot):
    if msg.text in ("⬅️ Orqaga", "🏠 Asosiy menyu"):
        await state.clear(); await msg.answer("🏠 Asosiy menyu", reply_markup=await keyboards.user_menu()); return
    if not await gate(msg, bot): return
    await show_code(msg, (msg.text or "").strip(), bot)
    await state.clear()


@router.message(Btn("search"))
async def ask_search(msg, state: FSMContext):
    await state.clear()
    await state.set_state(UserFlow.search)
    await msg.answer("🔍 Kino nomini yozing:", reply_markup=keyboards.back())


async def do_search(msg, q, bot, state=None, offset=0, uid=None):
    q = (q or "").strip()
    if not q:
        await msg.answer("🔎 Kino nomini yoki kalit so‘zni kiriting.", reply_markup=keyboards.back())
        return
    if state is not None:
        await state.update_data(search_query=q)
    found = await db.search_movies(q, 11, offset)
    if not found:
        await msg.answer(await texts.get("not_found") if offset == 0 else "Boshqa natija topilmadi.",
                         reply_markup=keyboards.back())
        return
    for m in found[:10]:
        await card(msg, m, bot, uid=uid)
    nav = []
    if offset > 0:
        nav.append(("⬅️ Oldingi", f"search_page:{max(0, offset - 10)}"))
    if len(found) > 10:
        nav.append(("Keyingi ➡️", f"search_page:{offset + 10}"))
    nav.append(("⬅️ Orqaga", "home"))
    nav.append(("🏠 Asosiy menyu", "home"))
    await msg.answer("🔎 Qidiruv natijalari", reply_markup=keyboards.ik([nav]))


@router.message(UserFlow.search)
async def search(msg, state: FSMContext, bot: Bot):
    if msg.text in ("⬅️ Orqaga", "🏠 Asosiy menyu"):
        await state.clear(); await msg.answer("🏠 Asosiy menyu", reply_markup=await keyboards.user_menu()); return
    if not await gate(msg, bot): return
    q = (msg.text or "").strip()
    await state.clear()
    await do_search(msg, q, bot, state)


@router.message(Btn("new"))
async def newest(msg, bot: Bot):
    if not await gate(msg, bot): return
    rows = await db.new_movies()
    if not rows:
        await msg.answer("Hozircha yangi kinolar yo‘q.", reply_markup=keyboards.back())
        return
    for m in rows: await card(msg, m, bot)
    await msg.answer("🆕 Yangi kinolar", reply_markup=keyboards.back())


@router.message(Btn("top"))
async def top(msg, bot: Bot):
    if not await gate(msg, bot): return
    rows = await db.top_movies()
    if not rows:
        await msg.answer("Hozircha statistika yo‘q.", reply_markup=keyboards.back())
        return
    for m in rows: await card(msg, m, bot)
    await msg.answer("🔥 Top kinolar", reply_markup=keyboards.back())


@router.message(Btn("help"))
async def help_msg(msg, bot: Bot):
    if not await gate(msg, bot): return
    await msg.answer(await texts.get("help"), reply_markup=keyboards.back())


@router.message(Btn("premium"))
async def premium(msg, bot: Bot):
    if await gate(msg, bot): await send_tariffs(msg)


@router.callback_query(F.data == "tariffs")
async def tariffs_cb(call, bot: Bot):
    u = await db.touch_user(call.from_user.id)
    if u and u.get("is_banned"):
        await call.answer("Hisobingiz bloklangan.", show_alert=True); return
    if not await db.is_admin(call.from_user.id) and not await check_subscription(bot, call.from_user.id):
        await call.message.answer("📢 Tariflarni ko‘rish uchun avval majburiy manbalarga obuna bo‘ling:",
                                  reply_markup=await keyboards.join())
        await call.answer("Majburiy obuna kerak.", show_alert=True); return
    await send_tariffs(call.message); await call.answer()


@router.message(Btn("profile"))
async def profile(msg, bot: Bot):
    if not await gate(msg, bot): return
    u = await db.get_user(msg.from_user.id)
    me = await bot.me()
    n = await db.referral_count(msg.from_user.id)
    text = (f"👤 <b>Profil</b>\n🆔 ID: <code>{msg.from_user.id}</code>\n"
            f"⭐ Premium: {fmt_dt(u.get('tariff_until')) if u else 'Faol emas'}\n"
            f"💎 VIP: {fmt_dt(u.get('vip_until')) if u else 'Faol emas'}\n"
            f"👥 Taklif qilinganlar: {n}\n🔗 Referal: https://t.me/{me.username}?start=ref_{msg.from_user.id}")
    pchat = await db.get_setting("premium_chat", "")
    if pchat and await db.has_premium(msg.from_user.id):
        text += f"\n\n🔐 Premium kanal/guruh: {e(pchat)}"
    await msg.answer(text, reply_markup=keyboards.back(), disable_web_page_preview=True)


@router.message(Btn("request"))
async def ask_request(msg, state: FSMContext, bot: Bot):
    if not await gate(msg, bot): return
    await state.set_state(UserFlow.request)
    await msg.answer("✉️ Qaysi kinoni qo‘shishimizni xohlaysiz? Nomini yozing:", reply_markup=keyboards.back())


@router.message(UserFlow.request)
async def save_request(msg, state: FSMContext, bot: Bot):
    if msg.text in ("⬅️ Orqaga", "🏠 Asosiy menyu"):
        await state.clear(); await msg.answer("🏠 Asosiy menyu", reply_markup=await keyboards.user_menu()); return
    if not await gate(msg, bot): return
    txt = (msg.text or "").strip()
    if not txt:
        await msg.answer("Kino nomini matn bilan yozing."); return
    await db.add_request(msg.from_user.id, txt[:300])
    await state.clear()
    await msg.answer("✅ So‘rovingiz qabul qilindi. Rahmat!", reply_markup=await keyboards.user_menu())


# ───────── obuna tekshiruvi ─────────
@router.callback_query(F.data == "sub:check")
async def sub_check(call, bot: Bot):
    u = await db.touch_user(call.from_user.id)
    if u and u.get("is_banned"):
        await call.answer("Hisobingiz bloklangan.", show_alert=True); return
    if await db.is_admin(call.from_user.id) or await check_subscription(bot, call.from_user.id):
        await call.message.answer(await texts.get("welcome"), reply_markup=await keyboards.user_menu())
        await call.answer("✅ Obuna tasdiqlandi")
    else:
        await call.message.answer("📢 Hali barcha majburiy kanallarga obuna bo‘lmagansiz.", reply_markup=await keyboards.join())
        await call.answer("Obunani tekshirib bo‘lmadi.", show_alert=True)


@router.callback_query(F.data == "home")
async def user_home(call, bot: Bot):
    u = await db.touch_user(call.from_user.id)
    if u and u.get("is_banned"):
        await call.answer("Hisobingiz bloklangan.", show_alert=True); return
    if not await db.is_admin(call.from_user.id) and not await check_subscription(bot, call.from_user.id):
        await call.message.answer("📢 Avval majburiy manbalarga obuna bo‘ling:", reply_markup=await keyboards.join())
        await call.answer("Majburiy obuna kerak.", show_alert=True); return
    await call.message.answer("🏠 Asosiy menyu", reply_markup=await keyboards.user_menu()); await call.answer()


@router.chat_join_request()
async def on_join_request(req: ChatJoinRequest):
    await db.add_join_request(req.from_user.id, req.chat.id)


# ───────── ko‘rish ─────────
async def _guard(call, bot):
    uid = call.from_user.id
    u = await db.touch_user(uid)
    if u and u.get("is_banned"):
        await call.answer("Hisobingiz bloklangan.", show_alert=True); return False
    if not await db.is_admin(uid) and not await check_subscription(bot, uid):
        await call.message.answer("📢 Kinoni ko‘rish uchun avval majburiy manbalarga obuna bo‘ling:", reply_markup=await keyboards.join())
        await call.answer("Majburiy obuna kerak.", show_alert=True); return False
    return True


async def serve(call, bot, m, v=None):
    uid = call.from_user.id
    ok, kind = await check_access(uid, m, v)
    if not ok:
        if kind == "contact":
            if OWNER_ID:
                markup = InlineKeyboardMarkup(inline_keyboard=[[
                    InlineKeyboardButton(text="📞 Admin bilan bog‘lanish", url=f"tg://user?id={OWNER_ID}")
                ]])
                await call.message.answer("📞 Bu kino admin bilan kelishilgan holda beriladi.", reply_markup=markup)
            else:
                await call.message.answer("📞 Bu kino bo‘yicha admin bilan bog‘laning.")
        elif kind == "paid":
            item = v or m
            cb = f"buy_variant:{v['id']}" if v else f"buy_movie:{m['id']}"
            await call.message.answer(f"💰 Bu kontent pullik. Narxi: <b>{item.get('price', 0):,} so‘m</b>.",
                                      reply_markup=keyboards.ik([[("💳 Sotib olish", cb)]]))
        else:   # muddat tugagan yoki tarif yo‘q → tariflar bo‘limiga
            await call.message.answer("⌛ Bu kontent uchun faol Premium/VIP muddat kerak. Tarifni tanlang:")
            await send_tariffs(call.message)
        await call.answer(); return
    access = (v or m).get("access_type") or "free"
    share_on = await db.get_setting("share_on", "1") == "1"
    protect = kind != "admin" and (access != "free" or not share_on)
    if not await deliver(bot, uid, m, protect, v):
        await call.message.answer("Videoni yuborib bo‘lmadi yoki hali biriktirilmagan.")
    else:
        await send_ad(bot, uid, "movie")
    await call.answer()


@router.callback_query(F.data.startswith("watch:"))
async def watch(call, bot: Bot):
    if not await _guard(call, bot): return
    m = await db.movie_id(int(call.data.split(":")[1]))
    if not m: await call.answer("Kino topilmadi", show_alert=True); return
    vs = await db.variants(m["id"])
    if vs:
        rows = []
        for v in vs:
            ok, _ = await check_access(call.from_user.id, m, v)
            price = f" · {v['price']:,} so‘m" if v.get("access_type") == "paid" and not ok else ""
            rows.append([(f"{'▶️' if ok else '🔒'} {v.get('language') or '—'} · {v.get('quality') or '—'}{price}", f"wv:{v['id']}")])
        await call.message.answer("🎚 Til va sifatni tanlang:", reply_markup=keyboards.ik(rows))
        await call.answer(); return
    await serve(call, bot, m)


@router.callback_query(F.data.startswith("wv:"))
async def watch_variant(call, bot: Bot):
    if not await _guard(call, bot): return
    v = await db.variant(int(call.data.split(":")[1]))
    m = await db.movie_id(v["movie_id"]) if v else None
    if not m: await call.answer("Variant topilmadi", show_alert=True); return
    await serve(call, bot, m, v)


# ───────── to‘lov ─────────
async def start_payment(call, state, title, amount, tariff_id=None, movie_id=None, variant_id=None, tariff_snapshot=None):
    systems = await db.payment_systems()
    if not systems:
        await call.answer("To‘lov tizimi hozircha sozlanmagan. Admin bilan bog‘laning.", show_alert=True); return
    await state.set_state(UserFlow.receipt)
    await state.update_data(tariff_id=tariff_id, movie_id=movie_id, variant_id=variant_id,
                             amount=amount, title=title, tariff_snapshot=tariff_snapshot)
    lines = [f"💳 <b>{e(title)}</b>", f"Summa: <b>{amount:,} so‘m</b>\n"]
    lines += [f"• {e(s['name'])}: <code>{e(s['number'])}</code>" for s in systems]
    lines.append("\nTo‘lovdan so‘ng <b>chek rasmini</b> yuboring.")
    await call.message.answer("\n".join(lines), reply_markup=keyboards.back())
    await call.answer()


@router.callback_query(F.data.startswith("buy_movie:"))
async def buy_movie(call, state: FSMContext, bot: Bot):
    if not await _guard(call, bot): return
    m = await db.movie_id(int(call.data.split(":")[1]))
    if not m: await call.answer("Kino topilmadi.", show_alert=True); return
    if (m.get("access_type") or ("premium" if m.get("is_paid") else "free")) != "paid":
        await call.answer("Bu kino alohida sotuvda emas.", show_alert=True); return
    if await db.has_movie_access(call.from_user.id, m["id"]):
        await call.answer("Bu kino sizda allaqachon mavjud.", show_alert=True); return
    await start_payment(call, state, m.get("title") or "Kino", m["price"], movie_id=m["id"])


@router.callback_query(F.data.startswith("buy_variant:"))
async def buy_variant(call, state: FSMContext, bot: Bot):
    if not await _guard(call, bot): return
    v = await db.variant(int(call.data.split(":")[1]))
    if not v: await call.answer("Variant topilmadi.", show_alert=True); return
    if v.get("access_type") != "paid":
        await call.answer("Bu variant alohida sotuvda emas.", show_alert=True); return
    if await db.has_variant_access(call.from_user.id, v["id"]):
        await call.answer("Bu variant sizda allaqachon mavjud.", show_alert=True); return
    m = await db.movie_id(v["movie_id"])
    if not m: await call.answer("Kino topilmadi.", show_alert=True); return
    await start_payment(call, state, f"{m.get('title') or 'Kino'} — {v.get('language')} {v.get('quality')}",
                        v["price"], movie_id=v["movie_id"], variant_id=v["id"])


@router.callback_query(F.data.startswith("tariff:"))
async def choose_tariff(call, state: FSMContext, bot: Bot):
    if not await _guard(call, bot): return
    t = await db.tariff(int(call.data.split(":")[1]))
    if not t or not t["active"]:
        await call.answer("Tarif topilmadi.", show_alert=True)
        return
    if int(t["price"]) == 0:
        await db.activate_tariff(call.from_user.id, int(t["days"]), t["kind"])
        await state.clear()
        await call.message.answer(
            f"✅ {e(t['title'])} tarifi bepul faollashtirildi ({t['days']} kun).",
            reply_markup=await keyboards.user_menu(),
        )
        await call.answer("Tarif faollashtirildi")
        return
    await start_payment(
        call, state, t["title"], t["price"], tariff_id=t["id"],
        tariff_snapshot={"title": t["title"], "days": t["days"], "kind": t["kind"]},
    )


@router.message(UserFlow.receipt, F.photo | F.document)
async def receipt(msg, state: FSMContext, bot: Bot):
    if not await gate(msg, bot):
        return
    d = await state.get_data()
    amount = d.get("amount")
    target_ids = (d.get("tariff_id"), d.get("movie_id"), d.get("variant_id"))
    if not isinstance(amount, int) or amount < 0 or not any(target_ids):
        await state.clear()
        await msg.answer("⚠️ To‘lov jarayoni eskirgan. Iltimos, xaridni qaytadan boshlang.")
        return
    is_photo = bool(msg.photo)
    file_id = msg.photo[-1].file_id if is_photo else msg.document.file_id
    if not is_photo:
        mime = (msg.document.mime_type or "").lower()
        if mime not in ("application/pdf", "image/jpeg", "image/png", "image/webp"):
            await msg.answer("📎 Chekni rasm yoki PDF fayl sifatida yuboring.")
            return
        if msg.document.file_size and msg.document.file_size > 10 * 1024 * 1024:
            await msg.answer("⚠️ Chek hajmi 10 MB dan oshmasin.")
            return
    try:
        row = await db.payment(
            msg.from_user.id, d.get("tariff_id"), d.get("movie_id"), amount,
            file_id, d.get("variant_id"), d.get("tariff_snapshot"),
            receipt_type="photo" if is_photo else "document",
        )
    except Exception:
        log.exception("Chekni saqlashda xato: uid=%s", msg.from_user.id)
        await msg.answer("⚠️ Chekni saqlab bo‘lmadi. Birozdan keyin qayta urinib ko‘ring.")
        return
    pid = row["id"]
    caption = f"{'🔁 Yangilangan chek' if row.get('replaced') else '🧾 Yangi chek'} #{pid}\nFoydalanuvchi: {e(msg.from_user.full_name)} (<code>{msg.from_user.id}</code>)\n{e(d.get('title'))}\nSumma: {amount:,} so‘m"
    for admin_uid in await db.payment_admins():
        try:
            if is_photo:
                await bot.send_photo(admin_uid, file_id, caption=caption, reply_markup=keyboards.pay_review(pid))
            else:
                await bot.send_document(admin_uid, file_id, caption=caption, reply_markup=keyboards.pay_review(pid))
        except Exception:
            log.exception("Admin chek xabari yuborilmadi: admin=%s payment=%s", admin_uid, pid)
    await msg.answer("✅ Chek qabul qilindi. Admin tasdiqlashini kuting.", reply_markup=await keyboards.user_menu())
    await state.clear()


@router.message(UserFlow.receipt)
async def receipt_not_photo(msg, state: FSMContext):
    if msg.text in ("⬅️ Orqaga", "🏠 Asosiy menyu"):
        await state.clear(); await msg.answer("🏠 Asosiy menyu", reply_markup=await keyboards.user_menu()); return
    await msg.answer("📸 Chekni rasm yoki PDF fayl sifatida yuboring.")


# ───────── navigatsiya va umumiy matn ─────────
@router.message(F.text.in_({"⬅️ Orqaga", "🏠 Asosiy menyu"}))
async def user_nav(msg, state: FSMContext):
    await state.clear()
    await msg.answer("🏠 Asosiy menyu", reply_markup=await keyboards.user_menu())


@router.callback_query(F.data.startswith("search_page:"))
async def search_page(call: CallbackQuery, state: FSMContext, bot: Bot):
    if not await _guard(call, bot):
        return
    data = await state.get_data()
    q = (data.get("search_query") or "").strip()
    if not q:
        await call.answer("Qidiruv muddati tugagan. Qayta qidiring.", show_alert=True)
        return
    try:
        offset = max(0, int(call.data.split(":", 1)[1]))
    except (ValueError, IndexError):
        await call.answer("Sahifa noto‘g‘ri.", show_alert=True)
        return
    await do_search(call.message, q, bot, state, offset, uid=call.from_user.id)
    await call.answer()


@router.message(StateFilter(None), F.text, ~F.text.startswith("/"))
async def free_text(msg, bot: Bot, state: FSMContext):
    """Menyuga tegishli bo‘lmagan matn: avval kod, topilmasa nom bo‘yicha qidiruv."""
    if not await gate(msg, bot): return
    q = msg.text.strip()
    m = await db.get_movie(q)
    if m:
        await show_code(msg, q, bot)
    else:
        await do_search(msg, q, bot, state)
