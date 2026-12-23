"""Qo‘shimcha admin bo‘limlari: foydalanuvchilar, reklama, matnlar, tugmalar, sozlamalar, adminlar, postlar, janrlar, so‘rovlar."""
import re
from aiogram import Router, F, Bot
from aiogram.types import Message, CallbackQuery
from aiogram.fsm.context import FSMContext
import db, keyboards, texts
from config import OWNER_ID, WEBAPP_URL
from states import UserSearch, AdFlow, TextEdit, BtnEdit, RefEdit, AdminAdd, PostFlow, GenreFlow
from utils import e, Perm, IsAdmin, parse_int, fmt_dt
from admin import send_many, spawn

router = Router()


# ───────── foydalanuvchini topish va boshqarish ─────────
def user_kb(u):
    uid = u["user_id"]
    return keyboards.ik([
        [("✅ Blokdan chiqarish", f"u:unban:{uid}") if u["is_banned"] else ("🚫 Bloklash", f"u:ban:{uid}")],
        [("⭐ Premium +", f"u:grant:premium:{uid}"), ("💎 VIP +", f"u:grant:vip:{uid}")],
        [("♻️ Muddatni bekor qilish", f"u:clear:{uid}"), ("✉️ Xabar", f"u:msg:{uid}")],
    ])


async def user_card(target, u):
    cnt = await db.referral_count(u["user_id"])
    await target.answer(f"👤 <b>{e(u.get('full_name') or '—')}</b> {e('@' + u['username'] if u.get('username') else '')}\n🆔 <code>{u['user_id']}</code>\n"
                        f"📅 Ro‘yxatdan: {fmt_dt(u['created_at'])}\n⭐ Premium: {fmt_dt(u.get('tariff_until'))}\n💎 VIP: {fmt_dt(u.get('vip_until'))}\n"
                        f"👥 Takliflar: {cnt}\n🚫 Bloklangan: {'ha — ' + e(u.get('ban_reason') or '') if u['is_banned'] else 'yo‘q'}",
                        reply_markup=user_kb(u))


@router.message(F.text == "🔎 Foydalanuvchini topish", Perm("users"))
async def find_user(msg, state: FSMContext):
    await state.set_state(UserSearch.q)
    await msg.answer("Foydalanuvchi ID yoki @username ni yuboring:", reply_markup=keyboards.back())


@router.message(UserSearch.q)
async def find_user_in(msg, state: FSMContext):
    u = await db.find_user(msg.text or "")
    if not u: await msg.answer("Foydalanuvchi topilmadi."); return
    await state.clear(); await user_card(msg, u)


@router.callback_query(F.data.startswith("u:"), Perm("users"))
async def user_action(call, state: FSMContext, bot: Bot):
    parts = call.data.split(":"); act = parts[1]; uid = int(parts[-1])
    if act == "ban":
        await state.set_state(UserSearch.reason); await state.update_data(uid=uid)
        await call.message.answer("Bloklash sababini yozing:")
    elif act == "unban":
        await db.unban(uid); await call.message.answer("✅ Blokdan chiqarildi.")
    elif act == "clear":
        await db.clear_subscription(uid); await call.message.answer("♻️ Premium/VIP muddati bekor qilindi.")
    elif act == "grant":
        await state.set_state(UserSearch.days); await state.update_data(uid=uid, kind=parts[2])
        await call.message.answer("Necha kun qo‘shilsin? (1–365)")
    elif act == "msg":
        await state.set_state(UserSearch.msg); await state.update_data(uid=uid)
        await call.message.answer("Yuboriladigan xabarni yozing:")
    await call.answer()


@router.message(UserSearch.reason)
async def ban_reason(msg, state: FSMContext):
    d = await state.get_data()
    await db.ban(d["uid"], (msg.text or "").strip()[:200]); await state.clear()
    await msg.answer("🚫 Foydalanuvchi bloklandi.", reply_markup=keyboards.admin_menu())


@router.message(UserSearch.days)
async def grant_days(msg, state: FSMContext):
    v = parse_int(msg.text, 1, 365)
    if v is None: await msg.answer("1 dan 365 gacha son kiriting."); return
    d = await state.get_data()
    await db.activate_tariff(d["uid"], v, d["kind"]); await state.clear()
    try: await msg.bot.send_message(d["uid"], f"🎁 Sizga {v} kunlik {d['kind'].upper()} muddat qo‘shildi.")
    except Exception: pass
    await msg.answer("✅ Muddat qo‘shildi.", reply_markup=keyboards.admin_menu())


@router.message(UserSearch.msg)
async def user_msg(msg, state: FSMContext):
    d = await state.get_data(); await state.clear()
    try:
        await msg.bot.copy_message(d["uid"], msg.chat.id, msg.message_id)
        await msg.answer("✅ Yuborildi.", reply_markup=keyboards.admin_menu())
    except Exception:
        await msg.answer("⚠️ Yuborib bo‘lmadi (foydalanuvchi botni bloklagan bo‘lishi mumkin).", reply_markup=keyboards.admin_menu())


# ───────── zayavkalar (join request) ─────────
@router.message(F.text == "📥 Zayavkalar", Perm("channels"))
async def join_requests(msg):
    rows = await db.pending_join_requests()
    if not rows: await msg.answer("📥 Kutilayotgan arizalar yo‘q."); return
    for r in rows:
        await msg.answer(f"👤 <code>{r['user_id']}</code> · chat <code>{e(r['chat_id'])}</code>",
                         reply_markup=keyboards.ik([[("✅ Qabul", f"jr:ok:{r['user_id']}:{r['chat_id']}"), ("❌ Rad", f"jr:no:{r['user_id']}:{r['chat_id']}")]]))


@router.callback_query(F.data.startswith("jr:"), Perm("channels"))
async def join_action(call, bot: Bot):
    _, act, uid, chat = call.data.split(":", 3)
    try:
        if act == "ok": await bot.approve_chat_join_request(chat, int(uid))
        else: await bot.decline_chat_join_request(chat, int(uid))
        await db.set_join_status(int(uid), chat, "approved" if act == "ok" else "declined")
        await call.message.edit_text(("✅ Qabul qilindi" if act == "ok" else "❌ Rad etildi") + f": {uid}")
    except Exception as ex:
        await call.message.answer(f"⚠️ Bajarilmadi: {e(str(ex)[:150])}")
    await call.answer()


# ───────── reklama ─────────
async def ads_screen(target):
    rows = []
    for a in await db.ads():
        rows.append([(f"{'🟢' if a['active'] else '⚪'} #{a['id']} {a['placement']} · {a['body'][:18]}", f"ad:t:{a['id']}"), ("🗑", f"ad:d:{a['id']}")])
    rows.append([("➕ Reklama qo‘shish", "ad:new")])
    await target.answer("📢 <b>Botdagi reklama</b>\nBoshlang‘ich (home) yoki kino ko‘rilgandan so‘ng (movie) chiqadi.", reply_markup=keyboards.ik(rows))


@router.message(F.text == "📢 Botdagi reklama", Perm("settings"))
async def ads_root(msg, state: FSMContext):
    await state.clear(); await ads_screen(msg)


@router.callback_query(F.data.startswith("ad:"), Perm("settings"))
async def ad_action(call, state: FSMContext):
    parts = call.data.split(":"); act = parts[1]
    if act == "new":
        await state.set_state(AdFlow.body); await call.message.answer("Reklama matnini yozing:")
    elif act == "t":
        await db.toggle_ad(int(parts[2])); await ads_screen(call.message)
    elif act == "d":
        await db.delete_ad(int(parts[2])); await ads_screen(call.message)
    elif act == "p":
        d = await state.get_data()
        if not d.get("body"):
            await call.answer("Reklama oqimi eskirgan. «➕ Reklama qo‘shish» dan qaytadan boshlang.", show_alert=True)
            return
        else:
            await db.add_ad(d["body"], d.get("btn"), d.get("url"), parts[2]); await state.clear()
            await call.message.answer("✅ Reklama saqlandi."); await ads_screen(call.message)
    await call.answer()


@router.message(AdFlow.body)
async def ad_body(msg, state: FSMContext):
    t = (msg.text or "").strip()
    if not t: await msg.answer("Matn yuboring."); return
    await state.update_data(body=t[:1000]); await state.set_state(AdFlow.button)
    await msg.answer("Tugma nomini yozing (tugma kerak bo‘lmasa «-»):")


@router.message(AdFlow.button)
async def ad_button(msg, state: FSMContext):
    t = (msg.text or "").strip()
    if t == "-":
        await state.update_data(btn=None, url=None); await state.set_state(AdFlow.placement); await ask_placement(msg); return
    await state.update_data(btn=t[:40]); await state.set_state(AdFlow.url)
    await msg.answer("Tugma havolasini yuboring (https://...):")


@router.message(AdFlow.url)
async def ad_url(msg, state: FSMContext):
    u = (msg.text or "").strip()
    if not u.startswith(("https://", "http://")): await msg.answer("To‘liq havola yuboring."); return
    await state.update_data(url=u); await state.set_state(AdFlow.placement); await ask_placement(msg)


async def ask_placement(msg):
    await msg.answer("Qayerda chiqsin?", reply_markup=keyboards.ik([[("🏠 /start da", "ad:p:home"), ("🎬 Kinodan keyin", "ad:p:movie")]]))


# ───────── matnlar, tugma nomlari, pastki menyu ─────────
@router.message(F.text == "👋 Start xabari", Perm("settings"))
async def start_text(msg, state: FSMContext):
    await state.set_state(TextEdit.value); await state.update_data(key="welcome")
    await msg.answer(f"Hozirgi start xabari:\n\n{await texts.get('welcome')}\n\nYangisini yuboring (HTML teglar ruxsat: &lt;b&gt;, &lt;i&gt;). Standartga qaytarish: «-»", reply_markup=keyboards.back())


@router.message(F.text == "📝 Bot matnlari", Perm("settings"))
async def texts_root(msg, state: FSMContext):
    await state.clear()
    await msg.answer("Qaysi matnni tahrirlaymiz?", reply_markup=keyboards.ik([[(t, f"tx:{k}")] for k, t in texts.TEXT_TITLES.items()]))


@router.callback_query(F.data.startswith("tx:"), Perm("settings"))
async def text_pick(call, state: FSMContext):
    key = call.data[3:]
    await state.set_state(TextEdit.value); await state.update_data(key=key)
    await call.message.answer(f"Hozirgi:\n\n{await texts.get(key)}\n\nYangisini yuboring («-» = standart):"); await call.answer()


@router.message(TextEdit.value)
async def text_save(msg, state: FSMContext):
    d = await state.get_data(); v = (msg.text or "").strip()
    if not v: await msg.answer("Matn yuboring."); return
    await db.set_setting("text:" + d["key"], texts.DEFAULTS[d["key"]] if v == "-" else v); await state.clear()
    await msg.answer("✅ Saqlandi.", reply_markup=keyboards.admin_menu())


@router.message(F.text == "🏷 Tugma nomlari", Perm("settings"))
async def btn_root(msg, state: FSMContext):
    await state.clear()
    rows = [[(await texts.label(k), f"bn:{k}")] for k in texts.BTN_ORDER]
    await msg.answer("Qaysi tugma nomini o‘zgartiramiz?", reply_markup=keyboards.ik(rows))


@router.callback_query(F.data.startswith("bn:"), Perm("settings"))
async def btn_pick(call, state: FSMContext):
    await state.set_state(BtnEdit.value); await state.update_data(key=call.data[3:])
    await call.message.answer("Yangi nomni yuboring (emoji bilan, 30 belgigacha). Standart: «-»"); await call.answer()


@router.message(BtnEdit.value)
async def btn_save(msg, state: FSMContext):
    d = await state.get_data(); v = (msg.text or "").strip()
    if not v or len(v) > 30: await msg.answer("1–30 belgi kiriting."); return
    new = texts.BTN_DEFAULTS[d["key"]] if v == "-" else v
    for k in texts.BTN_ORDER:
        if k != d["key"] and (await texts.label(k)) == new:
            await msg.answer("Bu nom boshqa tugmada ishlatilgan."); return
    await db.set_setting("btn:" + d["key"], new); await state.clear()
    await msg.answer("✅ Saqlandi.", reply_markup=await keyboards.user_menu())


async def menu_toggle_screen(target):
    rows = []
    for k in texts.BTN_ORDER:
        off = await db.get_setting(f"btnoff:{k}", "0") == "1"
        rows.append([(f"{'⚪' if off else '🟢'} {await texts.label(k)}", f"bt:{k}")])
    await target.answer("⌨️ Pastki menyu tugmalarini yoqish/o‘chirish:", reply_markup=keyboards.ik(rows))


@router.message(F.text == "⌨️ Pastki menyu", Perm("settings"))
async def menu_root(msg): await menu_toggle_screen(msg)


@router.callback_query(F.data.startswith("bt:"), Perm("settings"))
async def menu_toggle(call):
    await db.toggle_setting(f"btnoff:{call.data[3:]}", "0")
    try: await call.message.delete()
    except Exception: pass
    await menu_toggle_screen(call.message); await call.answer("Yangilandi")


# ───────── sozlamalar (toggle) ─────────
TOGGLES = [("premium_on", "💎 Premium tizimi", "1"), ("notify_new", "🔔 Yangi kino xabari", "0"), ("share_on", "↗️ Ulashishga ruxsat", "1"),
           ("webapp_on", "🗂 Web katalog tugmasi", "1"), ("fake_subscription", "🧪 Soxta obuna (test)", "0"), ("remind_on", "⏰ Tugash eslatmasi", "1")]


async def toggles_screen(target, edit=False):
    rows = []
    for k, title, dflt in TOGGLES:
        on = await db.get_setting(k, dflt) == "1"
        rows.append([(f"{'🟢' if on else '⚪'} {title}", f"tg2:{k}")])
    text = "✨ <b>Qo‘shimcha funksiyalar</b>"
    if edit:
        try: await target.edit_text(text, reply_markup=keyboards.ik(rows)); return
        except Exception: pass
    await target.answer(text, reply_markup=keyboards.ik(rows))


@router.message(F.text.in_({"✨ Qo‘shimcha funksiyalar", "↗️ Ulashishga ruxsat", "🗂 Kino katalogi (Web ilova)"}), Perm("settings"))
async def toggles_root(msg):
    if msg.text.startswith("🗂") and not WEBAPP_URL:
        await msg.answer("⚠️ WEBAPP_URL (https) sozlanmagan — katalog tugmasi chiqmaydi.")
    await toggles_screen(msg)


@router.callback_query(F.data.startswith("tg2:"), Perm("settings"))
async def toggle_cb(call):
    k = call.data[4:]
    if k in {t[0] for t in TOGGLES}:
        dflt = next(t[2] for t in TOGGLES if t[0] == k)
        await db.toggle_setting(k, dflt)
    await toggles_screen(call.message, edit=True); await call.answer("Yangilandi")


# ───────── referal ─────────
@router.message(F.text == "🔗 Referal", IsAdmin())
async def referral_root(msg, bot: Bot, state: FSMContext):
    me = await bot.me()
    days = await db.get_setting("ref_reward_days", "0")
    top = await db.top_referrers(5)
    lines = [f"🔗 <b>Referal tizimi</b>\nSizning havolangiz:\nhttps://t.me/{me.username}?start=ref_{msg.from_user.id}",
             f"\n🎁 Mukofot: har bir yangi taklif uchun <b>{days}</b> kun Premium" + (" (o‘chiq)" if days == "0" else "")]
    if top: lines.append("\n🏆 Eng faol:\n" + "\n".join(f"• <code>{t['referrer_id']}</code> — {t['n']} ta" for t in top))
    await msg.answer("\n".join(lines), reply_markup=keyboards.ik([[("🎁 Mukofot kunlarini o‘zgartirish", "ref:set")]]), disable_web_page_preview=True)


@router.callback_query(F.data == "ref:set", Perm("settings"))
async def ref_set(call, state: FSMContext):
    await state.set_state(RefEdit.days)
    await call.message.answer("Mukofot kunlarini kiriting (0 = o‘chirish, 1–365):"); await call.answer()


@router.message(RefEdit.days)
async def ref_days(msg, state: FSMContext):
    v = parse_int(msg.text, 0, 365)
    if v is None: await msg.answer("0 dan 365 gacha son kiriting."); return
    await db.set_setting("ref_reward_days", v); await state.clear()
    await msg.answer("✅ Saqlandi.", reply_markup=keyboards.admin_menu())


# ───────── adminlar (faqat ega) ─────────
PERM_LIST = ["movies", "users", "channels", "payments", "broadcast", "stats", "settings"]


async def admins_screen(target):
    rows = [[(f"👮 {a['user_id']}", f"adm:{a['user_id']}")] for a in await db.list_admins()]
    rows.append([("➕ Admin qo‘shish", "adm:add")])
    await target.answer("👮 <b>Adminlar</b>", reply_markup=keyboards.ik(rows))


@router.message(F.text == "👮 Adminlar", IsAdmin())
async def admins_root(msg, state: FSMContext):
    if msg.from_user.id != OWNER_ID: await msg.answer("⛔ Faqat bot egasi adminlarni boshqaradi."); return
    await state.clear(); await admins_screen(msg)


async def admin_detail(target, uid):
    a = await db.get_admin(uid)
    if not a: await target.answer("Admin topilmadi."); return
    have = set((a["permissions"] or "").split(","))
    rows = [[(f"{'✅' if p in have else '⬜'} {p}", f"admp:{uid}:{p}")] for p in PERM_LIST]
    rows.append([("🗑 Adminlikni olib tashlash", f"admdel:{uid}")])
    await target.answer(f"👮 <code>{uid}</code> ruxsatlari:", reply_markup=keyboards.ik(rows))


@router.callback_query(F.data.startswith("adm:"), IsAdmin())
async def admin_cb(call, state: FSMContext):
    if call.from_user.id != OWNER_ID: await call.answer("Faqat bot egasi.", show_alert=True); return
    arg = call.data[4:]
    if arg == "add":
        await state.set_state(AdminAdd.uid); await call.message.answer("Yangi admin Telegram ID sini yuboring:")
    elif arg.isdigit():
        await admin_detail(call.message, int(arg))
    await call.answer()


@router.callback_query(F.data.startswith("admp:"), IsAdmin())
async def admin_perm(call):
    if call.from_user.id != OWNER_ID: await call.answer("Faqat bot egasi.", show_alert=True); return
    _, uid, perm = call.data.split(":"); uid = int(uid)
    a = await db.get_admin(uid)
    if a and perm in PERM_LIST:
        have = [p for p in (a["permissions"] or "").split(",") if p]
        have = [p for p in have if p != perm] if perm in have else have + [perm]
        await db.add_admin(uid, ",".join(have))
    try: await call.message.delete()
    except Exception: pass
    await admin_detail(call.message, uid); await call.answer()


@router.callback_query(F.data.startswith("admdel:"), IsAdmin())
async def admin_del(call):
    if call.from_user.id != OWNER_ID: await call.answer("Faqat bot egasi.", show_alert=True); return
    await db.remove_admin(int(call.data.split(":")[1]))
    await call.message.answer("🗑 Admin olib tashlandi."); await call.answer()


@router.message(AdminAdd.uid)
async def admin_add(msg, state: FSMContext):
    if msg.from_user.id != OWNER_ID: await state.clear(); return
    uid = parse_int(msg.text, 1, 10**13)
    if uid is None or not await db.get_user(uid):
        await msg.answer("Foydalanuvchi botdan foydalanmagan. U avval /start bosishi kerak."); return
    await db.add_admin(uid, "movies,users,channels,payments,broadcast,stats,settings"); await state.clear()
    await msg.answer("✅ Admin qo‘shildi. Ruxsatlarni sozlang:"); await admin_detail(msg, uid)


# ───────── web panel ─────────
@router.message(F.text == "🌐 Web Panel", IsAdmin())
async def web_panel(msg):
    if not await db.web_panel_allowed(msg.from_user.id):
        await msg.answer("⛔ Web Panel uchun Statistika va To‘lovlar ruxsati kerak.")
        return
    if not WEBAPP_URL.startswith("https://"):
        await msg.answer("🌐 Web Panel uchun hostingda WEBAPP_URL (https manzil) va PORT sozlang."); return
    token = await db.create_session(msg.from_user.id, 2)
    await msg.answer(f"🌐 Web Panel (2 soat amal qiladi, hech kimga bermang):\n{WEBAPP_URL}/panel?token={token}", disable_web_page_preview=True)


# ───────── kanalga post (erkin / rejalashtirilgan) ─────────
@router.message(F.text == "📬 Kanalga post", Perm("broadcast"))
async def post_root(msg, state: FSMContext):
    if not await db.get_setting("post_chat", ""):
        await msg.answer("Avval kanalni belgilang: <code>/setchannel @kanal_username</code>"); return
    await state.set_state(PostFlow.content)
    await msg.answer("📬 Kanalga yuboriladigan postni (matn/rasm/video/forward) yuboring:", reply_markup=keyboards.back())


@router.message(PostFlow.content)
async def post_content(msg, state: FSMContext):
    await state.update_data(chat=msg.chat.id, mid=msg.message_id)
    await msg.answer("Qachon yuboramiz?", reply_markup=keyboards.ik([[("⚡ Hozir", "pf:0"), ("⏱ 10 daqiqadan so‘ng", "pf:10")], [("🕐 1 soatdan so‘ng", "pf:60"), ("🌙 6 soatdan so‘ng", "pf:360")]]))


@router.callback_query(F.data.startswith("pf:"), Perm("broadcast"))
async def post_when(call, state: FSMContext, bot: Bot):
    d = await state.get_data()
    if not d.get("mid"): await call.answer("Avval postni yuboring.", show_alert=True); return
    minutes = int(call.data[3:]); chat = await db.get_setting("post_chat", "")
    await state.clear()
    if minutes == 0:
        try:
            await bot.copy_message(chat, d["chat"], d["mid"]); await call.message.answer("✅ Kanalga yuborildi.", reply_markup=keyboards.admin_menu())
        except Exception as ex:
            await call.message.answer(f"⚠️ Yuborilmadi: {e(str(ex)[:150])}\nBot kanalda admin ekanini tekshiring.")
    else:
        await db.schedule_post(chat, d["chat"], d["mid"], minutes)
        await call.message.answer(f"🕐 Post {minutes} daqiqadan so‘ng yuboriladi.", reply_markup=keyboards.admin_menu())
    await call.answer()


# ───────── kino posti (post yasash / kanal posti) ─────────
async def build_movie_post(bot, m):
    me = await bot.me()
    cap = [f"🎬 <b>{e(m.get('title') or 'Nomsiz')}</b>", f"🔢 Kod: <code>{e(m['code'])}</code>"]
    if m.get("year"): cap.append(f"📅 {e(m['year'])}")
    if m.get("genre"): cap.append(f"🎭 {e(m['genre'])}")
    if m.get("description"): cap.append(f"\n<i>{e(m['description'][:500])}</i>")
    from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
    markup = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="▶️ Botda ko‘rish", url=f"https://t.me/{me.username}?start={m['code']}")]])
    return "\n".join(cap), markup


@router.message(F.text.in_({"✍️ Post yasash", "📢 Kanal posti"}), Perm("movies"))
async def moviepost_start(msg, state: FSMContext):
    await state.set_state(PostFlow.code); await state.update_data(direct=msg.text == "📢 Kanal posti")
    await msg.answer("Post qilinadigan kino kodini yuboring:", reply_markup=keyboards.back())


@router.message(PostFlow.code)
async def moviepost_code(msg, state: FSMContext, bot: Bot):
    d = await state.get_data(); m = await db.get_movie((msg.text or "").strip())
    if not m: await msg.answer("Kod topilmadi."); return
    await state.clear()
    cap, markup = await build_movie_post(bot, m)
    if d.get("direct"):
        chat = await db.get_setting("post_chat", "")
        if not chat: await msg.answer("Avval: <code>/setchannel @kanal_username</code>"); return
        try:
            if m.get("cover_file_id"): await bot.send_photo(chat, m["cover_file_id"], caption=cap, reply_markup=markup)
            else: await bot.send_message(chat, cap, reply_markup=markup)
            await msg.answer("✅ Kanalga yuborildi.", reply_markup=keyboards.movie_admin())
        except Exception as ex:
            await msg.answer(f"⚠️ Yuborilmadi: {e(str(ex)[:150])}")
    else:
        if m.get("cover_file_id"): await msg.answer_photo(m["cover_file_id"], caption=cap, reply_markup=markup)
        else: await msg.answer(cap, reply_markup=markup)
        await msg.answer("👆 Post ko‘rinishi. Kanalga yuborish:", reply_markup=keyboards.ik([[("📢 Kanalga yuborish", f"cp:{m['id']}")]]))


@router.callback_query(F.data.startswith("cp:"), Perm("movies"))
async def moviepost_send(call, bot: Bot):
    m = await db.movie_id(int(call.data[3:])); chat = await db.get_setting("post_chat", "")
    if not m or not chat: await call.answer("Kanal sozlanmagan yoki kino topilmadi.", show_alert=True); return
    cap, markup = await build_movie_post(bot, m)
    try:
        if m.get("cover_file_id"): await bot.send_photo(chat, m["cover_file_id"], caption=cap, reply_markup=markup)
        else: await bot.send_message(chat, cap, reply_markup=markup)
        await call.answer("✅ Yuborildi")
    except Exception as ex:
        await call.message.answer(f"⚠️ Yuborilmadi: {e(str(ex)[:150])}"); await call.answer()


# ───────── janrlar, ommaviy holat, yangi kino xabari, so‘rovlar ─────────
async def genres_screen(target):
    names = await db.genres()
    rows = [[(f"🗑 {g}", f"gn:d:{i}")] for i, g in enumerate(names)]
    rows.append([("➕ Janr qo‘shish", "gn:add")])
    await target.answer("🏷 <b>Janrlar</b> (o‘chirish uchun bosing):", reply_markup=keyboards.ik(rows))


@router.message(F.text == "🏷 Janrlar", Perm("movies"))
async def genres_root(msg, state: FSMContext):
    await state.clear(); await genres_screen(msg)


@router.callback_query(F.data.startswith("gn:"), Perm("movies"))
async def genre_cb(call, state: FSMContext):
    parts = call.data.split(":")
    if parts[1] == "add":
        await state.set_state(GenreFlow.name); await call.message.answer("Yangi janr nomini yozing:")
    else:
        names = await db.genres(); i = int(parts[2])
        if 0 <= i < len(names): names.pop(i); await db.set_genres(names)
        await genres_screen(call.message)
    await call.answer()


@router.message(GenreFlow.name)
async def genre_add(msg, state: FSMContext):
    v = (msg.text or "").strip()
    if not v or len(v) > 30 or "|" in v: await msg.answer("1–30 belgi, «|» siz."); return
    names = await db.genres()
    if v not in names: await db.set_genres(names + [v])
    await state.clear(); await genres_screen(msg)


@router.message(F.text == "🎛 Ommaviy holat", Perm("movies"))
async def bulk_root(msg):
    await msg.answer("⚠️ Barcha kinolar turini bir yo‘la o‘zgartirasiz. Qaysi turga?", reply_markup=keyboards.ik(
        [[("🔒 Tekin", "bk:free"), ("⭐ Premium", "bk:premium")], [("💎 VIP", "bk:vip")]]))


@router.callback_query(F.data.startswith("bk:"), Perm("movies"))
async def bulk_apply(call):
    await db.bulk_access(call.data[3:]); await call.message.answer("✅ Barcha kinolar yangilandi."); await call.answer()


@router.message(F.text == "🔔 Yangi kino xabari", Perm("movies"))
async def notify_toggle(msg):
    on = await db.toggle_setting("notify_new", "0")
    await msg.answer("🔔 Yangi kino qo‘shilganda foydalanuvchilarga xabar: " + ("🟢 yoqilgan" if on else "🔴 o‘chirilgan"))


@router.message(F.text == "✉️ So‘ralgan kinolar", Perm("movies"))
async def requests_root(msg):
    rows = await db.requests_new()
    if not rows: await msg.answer("Yangi so‘rovlar yo‘q."); return
    for r in rows:
        await msg.answer(f"✉️ #{r['id']} · <code>{r['user_id']}</code>\n{e(r['request_text'])}", reply_markup=keyboards.ik([[("✅ Bajarildi", f"rq:{r['id']}")]]))


@router.callback_query(F.data.startswith("rq:"), Perm("movies"))
async def request_done_cb(call):
    await db.request_done(int(call.data[3:])); await call.message.edit_text("✅ Bajarildi"); await call.answer()
