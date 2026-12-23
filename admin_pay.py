"""To‘lov tizimlari va Premium/VIP tariflar: inline, bosqichma-bosqich 'Orqaga' (bir pog‘ona)."""
import re
from aiogram import Router, F
from aiogram.filters import BaseFilter
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton as B
from aiogram.fsm.context import FSMContext
import db, keyboards
from states import PaySys, TNew, TEdit, Grant, PremChat
from utils import e, allowed, parse_int, fmt_dt


class SettingsAdmin(BaseFilter):
    async def __call__(self, event):
        return bool(event.from_user) and await allowed(event.from_user.id, "settings")


router = Router()
router.message.filter(SettingsAdmin())
router.callback_query.filter(SettingsAdmin())


def kb(*rows): return InlineKeyboardMarkup(inline_keyboard=list(rows))
def back(to): return [B(text="⬅️ Orqaga", callback_data=f"go:{to}")]
def icon(t): return "💎" if t["kind"] == "vip" else "⭐"


async def put(target, text, markup):
    if isinstance(target, CallbackQuery):
        try: await target.message.edit_text(text, reply_markup=markup)
        except Exception: await target.message.answer(text, reply_markup=markup)
    else:
        await target.answer(text, reply_markup=markup)


async def screen(name):
    if name == "pay":
        n = len(await db.payment_systems()); pend = len(await db.pending_payments())
        return f"💳 <b>To‘lov tizimlari</b>\nJami: {n} ta", kb(
            [B(text="➕ To‘lov tizimi qo‘shish", callback_data="ps:add")],
            [B(text="📋 Ro‘yxat", callback_data="go:pay:list")],
            [B(text=f"🧾 Kutilayotgan cheklar ({pend})", callback_data="adm:pending")],
            back("home"))
    if name == "pay:list":
        lines, rows = ["📋 <b>To‘lov tizimlari</b>"], []
        for p in await db.payment_systems():
            lines.append(f"• <b>{e(p['name'])}</b> — <code>{e(p['number'])}</code>")
            rows.append([B(text=f"🗑 {p['name']}", callback_data=f"ps:del:{p['id']}")])
        if len(lines) == 1: lines.append("Hali qo‘shilmagan.")
        rows.append(back("pay"))
        return "\n".join(lines), kb(*rows)
    if name == "tar":
        rows = []
        for t in await db.tariffs(False):
            mark = "" if t["active"] else "🔴 "
            rows.append([B(text=f"{mark}{icon(t)} {t['title']} · {t['days']} kun · {t['price']:,}", callback_data=f"go:tar:{t['id']}")])
        rows += [[B(text="➕ Tarif qo‘shish", callback_data="tn:title")],
                 [B(text="👤 Foydalanuvchiga muddat berish", callback_data="tg:uid")], back("home")]
        return "⭐ <b>Premium / VIP tariflar</b>\nMuddat: 1–365 kun.", kb(*rows)
    if name.startswith("tar:"):
        t = await db.tariff(int(name[4:]))
        if not t: return await screen("tar")
        text = (f"{icon(t)} <b>{e(t['title'])}</b>\n🗓 Muddat: {t['days']} kun\n💰 Narx: {t['price']:,} so‘m\n🔖 Tur: {t['kind']}\n"
                f"📌 Holat: {'faol' if t['active'] else 'o‘chirilgan'}")
        return text, kb(
            [B(text="✏️ Narxni o‘zgartirish", callback_data=f"te:price:{t['id']}"), B(text="🗓 Muddatni o‘zgartirish", callback_data=f"te:days:{t['id']}")],
            [B(text="🔴 O‘chirish" if t["active"] else "🟢 Yoqish", callback_data=f"te:toggle:{t['id']}")], back("tar"))
    return "🛠 Admin panel", None


async def show(target, name):
    text, markup = await screen(name)
    await put(target, text, markup)


# ── kirish ──
@router.message(F.text == "💳 To‘lov tizimlari")
async def pay_root(msg: Message, state: FSMContext):
    await state.clear(); await show(msg, "pay")


@router.message(F.text == "💎 Premium/VIP sozlash")
async def prem_root(msg: Message, state: FSMContext):
    await state.clear()
    on = await db.get_setting("premium_on", "1") == "1"
    ts = await db.tariffs(False)
    await msg.answer(f"💎 <b>Premium/VIP sozlamalari</b>\n\nTizim: {'🟢 yoqilgan' if on else '🔴 o‘chiq (kontent hamma uchun ochiq)'}\nTariflar: {len(ts)} ta",
                     reply_markup=keyboards.premium_menu())


@router.message(F.text == "📋 Premium tariflar")
async def prem_tariffs(msg: Message, state: FSMContext):
    await state.clear(); await show(msg, "tar")


@router.message(F.text == "💡 Holat o‘zgartirish")
async def prem_toggle(msg: Message):
    on = await db.toggle_setting("premium_on", "1")
    await msg.answer("🟢 Premium tizimi yoqildi." if on else "🔴 Premium tizimi o‘chirildi: Premium/VIP kontent hamma uchun ochiq.")


@router.message(F.text == "⏰ Tugash eslatmasi")
async def prem_remind(msg: Message):
    on = await db.toggle_setting("remind_on", "1")
    await msg.answer("⏰ Tugashdan 1 kun oldin eslatma: " + ("🟢 yoqilgan" if on else "🔴 o‘chirilgan"))


@router.message(F.text == "👥 Premium foydalanuvchilar ro‘yxati")
async def prem_users(msg: Message):
    rows = await db.premium_users()
    if not rows: await msg.answer("Faol Premium/VIP foydalanuvchilar yo‘q."); return
    lines = ["👥 <b>Faol Premium/VIP</b>"]
    for u in rows:
        lines.append(f"• <code>{u['user_id']}</code> {e('@' + u['username'] if u.get('username') else u.get('full_name') or '')}\n   ⭐ {fmt_dt(u.get('tariff_until'))} · 💎 {fmt_dt(u.get('vip_until'))}")
    await msg.answer("\n".join(lines))


@router.message(F.text == "➕ Premium berish / Muddatni boshqarish")
async def prem_grant(msg: Message, state: FSMContext):
    await state.set_state(Grant.uid)
    await msg.answer("Foydalanuvchi Telegram ID sini yuboring:", reply_markup=kb(back("tar")))


@router.message(F.text == "🔐 Premium kanal / guruh")
async def prem_chat(msg: Message, state: FSMContext):
    cur = await db.get_setting("premium_chat", "") or "belgilanmagan"
    await state.set_state(PremChat.value)
    await msg.answer(f"Hozirgi: {e(cur)}\n\nPremium foydalanuvchilarga profilda ko‘rsatiladigan kanal/guruh havolasini yuboring (https://t.me/...). O‘chirish uchun «-» yuboring.")


@router.message(PremChat.value)
async def prem_chat_in(msg: Message, state: FSMContext):
    v = (msg.text or "").strip()
    if v != "-" and not v.startswith("https://t.me/"):
        await msg.answer("https://t.me/ bilan boshlanadigan havola yuboring."); return
    await db.set_setting("premium_chat", "" if v == "-" else v); await state.clear()
    await msg.answer("✅ Saqlandi.", reply_markup=keyboards.premium_menu())


@router.callback_query(F.data.startswith("go:"))
async def go(call: CallbackQuery, state: FSMContext):
    await state.clear()
    name = call.data[3:]
    if name == "home":
        try: await call.message.delete()
        except Exception: pass
        await call.message.answer("🛠 <b>Admin panel</b>", reply_markup=keyboards.admin_menu())
    else:
        await show(call, name)
    await call.answer()


# ── To‘lov tizimi qo‘shish (FSM: nom → raqam → DB) ──
@router.callback_query(F.data == "ps:add")
async def ps_add(call: CallbackQuery, state: FSMContext):
    await state.set_state(PaySys.name)
    await put(call, "Iltimos, to‘lov tizimi nomini kiriting\n(Masalan: Click, Payme, Humo, Uzcard...)", kb(back("pay")))
    await call.answer()


@router.message(PaySys.name)
async def ps_name(msg: Message, state: FSMContext):
    name = (msg.text or "").strip()
    if not name or len(name) > 40:
        await msg.answer("Nomni matn bilan kiriting (40 belgigacha)."); return
    await state.update_data(name=name); await state.set_state(PaySys.number)
    await msg.answer("Iltimos, to‘lov tizimi raqamini kiriting (Karta yoki hisob raqami)", reply_markup=kb([B(text="⬅️ Orqaga", callback_data="ps:add")]))


def normalize_payment_number(value):
    """Karta raqami yoki +998... telefon hisobini bir xil xavfsiz formatga keltiradi."""
    number = re.sub(r"[\s()\-]", "", value or "")
    digits = number[1:] if number.startswith("+") else number
    if not digits.isdigit() or not 8 <= len(digits) <= 24:
        return None
    return number


@router.message(PaySys.number)
async def ps_number(msg: Message, state: FSMContext):
    number = normalize_payment_number(msg.text or "")
    if not number:
        await msg.answer("Karta yoki telefon raqamini 8–24 raqam bilan kiriting. +998 formatiga ham ruxsat beriladi."); return
    d = await state.get_data()
    await db.add_payment_system(d["name"], number); await state.clear()
    await msg.answer(f"✅ <b>{e(d['name'])}</b> saqlandi: <code>{number}</code>")
    await show(msg, "pay")


@router.callback_query(F.data.startswith("ps:del:"))
async def ps_del(call: CallbackQuery):
    await db.delete_payment_system(int(call.data.rsplit(":", 1)[1]))
    await show(call, "pay:list"); await call.answer("🗑 O‘chirildi")


# ── Yangi tarif (nom → kun → narx → tur) ──
@router.callback_query(F.data == "tn:title")
async def tn_title(call: CallbackQuery, state: FSMContext):
    await state.set_state(TNew.title)
    await put(call, "Tarif nomini kiriting (masalan: 1 haftalik)", kb(back("tar"))); await call.answer()


@router.message(TNew.title)
async def tn_title_in(msg: Message, state: FSMContext):
    t = (msg.text or "").strip()
    if not t or len(t) > 60: await msg.answer("Nomni matn bilan kiriting."); return
    await state.update_data(title=t); await state.set_state(TNew.days)
    await msg.answer("Necha kun? (1 dan 365 gacha)", reply_markup=kb([B(text="⬅️ Orqaga", callback_data="tn:title")]))


@router.callback_query(F.data == "tn:days")
async def tn_days(call: CallbackQuery, state: FSMContext):
    await state.set_state(TNew.days)
    await put(call, "Necha kun? (1 dan 365 gacha)", kb([B(text="⬅️ Orqaga", callback_data="tn:title")])); await call.answer()


@router.message(TNew.days)
async def tn_days_in(msg: Message, state: FSMContext):
    v = parse_int(msg.text, 1, 365)
    if v is None: await msg.answer("1 dan 365 gacha butun son kiriting."); return
    await state.update_data(days=v); await state.set_state(TNew.price)
    await msg.answer("Narxni so‘mda kiriting:", reply_markup=kb([B(text="⬅️ Orqaga", callback_data="tn:days")]))


@router.callback_query(F.data == "tn:price")
async def tn_price(call: CallbackQuery, state: FSMContext):
    await state.set_state(TNew.price)
    await put(call, "Narxni so‘mda kiriting:", kb([B(text="⬅️ Orqaga", callback_data="tn:days")])); await call.answer()


@router.message(TNew.price)
async def tn_price_in(msg: Message, state: FSMContext):
    v = parse_int(msg.text, 0, 10**10)
    if v is None: await msg.answer("0 yoki musbat son kiriting."); return
    await state.update_data(price=v); await state.set_state(TNew.kind)
    await msg.answer("Tarif turini tanlang:", reply_markup=kb(
        [B(text="⭐ Premium", callback_data="tk:premium"), B(text="💎 VIP", callback_data="tk:vip")],
        [B(text="⬅️ Orqaga", callback_data="tn:price")]))


@router.callback_query(TNew.kind, F.data.startswith("tk:"))
async def tn_kind(call: CallbackQuery, state: FSMContext):
    d = await state.get_data()
    await db.add_tariff(d["title"], d["days"], d["price"], call.data[3:]); await state.clear()
    await call.answer("✅ Tarif yaratildi"); await show(call, "tar")


# ── Tarifni tahrirlash ──
@router.callback_query(F.data.startswith("te:"))
async def te(call: CallbackQuery, state: FSMContext):
    _, act, tid = call.data.split(":"); tid = int(tid)
    if act == "toggle":
        t = await db.tariff(tid)
        if t: await db.update_tariff(tid, active=not t["active"])
        await show(call, f"tar:{tid}")
    else:
        await state.set_state(TEdit.price if act == "price" else TEdit.days); await state.update_data(tid=tid)
        q = "Yangi narxni so‘mda kiriting:" if act == "price" else "Yangi muddatni kiriting (1–365 kun):"
        await put(call, q, kb(back(f"tar:{tid}")))
    await call.answer()


@router.message(TEdit.price)
async def te_price(msg: Message, state: FSMContext):
    v = parse_int(msg.text, 0, 10**10)
    if v is None: await msg.answer("0 yoki musbat son kiriting."); return
    tid = (await state.get_data())["tid"]
    await db.update_tariff(tid, price=v); await state.clear(); await show(msg, f"tar:{tid}")


@router.message(TEdit.days)
async def te_days(msg: Message, state: FSMContext):
    v = parse_int(msg.text, 1, 365)
    if v is None: await msg.answer("1 dan 365 gacha son kiriting."); return
    tid = (await state.get_data())["tid"]
    await db.update_tariff(tid, days=v); await state.clear(); await show(msg, f"tar:{tid}")


# ── Foydalanuvchiga muddat berish / uzaytirish ──
@router.callback_query(F.data == "tg:uid")
async def tg_uid(call: CallbackQuery, state: FSMContext):
    await state.set_state(Grant.uid)
    await put(call, "Foydalanuvchi Telegram ID sini yuboring:", kb(back("tar"))); await call.answer()


def kind_kb():
    return kb([B(text="⭐ Premium", callback_data="tg:k:premium"), B(text="💎 VIP", callback_data="tg:k:vip")],
              [B(text="⬅️ Orqaga", callback_data="tg:uid")])


@router.message(Grant.uid)
async def tg_uid_in(msg: Message, state: FSMContext):
    uid = parse_int(msg.text, 1, 10**13)
    if uid is None or not await db.get_user(uid):
        await msg.answer("Bunday foydalanuvchi bazada topilmadi. ID ni tekshiring."); return
    await state.update_data(uid=uid); await state.set_state(Grant.kind)
    await msg.answer("Qaysi turdagi muddat?", reply_markup=kind_kb())


@router.callback_query(F.data == "tg:kind")
async def tg_kind(call: CallbackQuery, state: FSMContext):
    await state.set_state(Grant.kind)
    await put(call, "Qaysi turdagi muddat?", kind_kb()); await call.answer()


@router.callback_query(Grant.kind, F.data.startswith("tg:k:"))
async def tg_kind_in(call: CallbackQuery, state: FSMContext):
    await state.update_data(kind=call.data.rsplit(":", 1)[1]); await state.set_state(Grant.days)
    await put(call, "Necha kun qo‘shilsin? (1–365)", kb([B(text="⬅️ Orqaga", callback_data="tg:kind")])); await call.answer()


@router.message(Grant.days)
async def tg_days(msg: Message, state: FSMContext):
    v = parse_int(msg.text, 1, 365)
    if v is None: await msg.answer("1 dan 365 gacha son kiriting."); return
    d = await state.get_data()
    await db.activate_tariff(d["uid"], v, d["kind"]); await state.clear()
    try: await msg.bot.send_message(d["uid"], f"🎁 Sizga {v} kunlik {d['kind'].upper()} muddat qo‘shildi.")
    except Exception: pass
    await msg.answer(f"✅ {d['uid']} uchun {v} kun {d['kind']} qo‘shildi."); await show(msg, "tar")
