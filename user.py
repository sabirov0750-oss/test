"""Foydalanuvchi oqimi: kod, katalog, premium va Telegram manba postidan video."""
from aiogram import Router,F,Bot
from aiogram.types import Message,CallbackQuery
from aiogram.filters import Command, StateFilter
import html
import logging
import base64
from config import OWNER_ID
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State,StatesGroup
import db,keyboards,texts
from channels import check_subscription
router=Router()
log=logging.getLogger(__name__)

USER_MENU_TEXTS={
    "🔢 Kino kodi","🔍 Kino qidirish","🆕 Yangi kinolar","🔥 Top kinolar",
    "⭐ Premium","⭐️ Premium","👤 Profil","ℹ️ Yordam",
    "⬅️ Orqaga","🏠 Asosiy menyu",
}


def encode_movie_start_payload(code):
    """Kino kodini Telegram deep-link payload uchun URL-safe shaklga keltiradi."""
    raw=str(code).encode("utf-8")
    payload="m_"+base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
    return payload if len(payload)<=64 else None


def decode_movie_start_payload(payload):
    """Yangi m_ payloadni ochadi; eski oddiy start=KOD havolalari ham qo‘llanadi."""
    if not payload.startswith("m_"):
        return payload
    encoded=payload[2:]
    try:
        padded=encoded+"="*((4-len(encoded)%4)%4)
        raw=base64.urlsafe_b64decode(padded.encode("ascii"))
        code=raw.decode("utf-8")
        return code if code else None
    except (ValueError,UnicodeDecodeError):
        return None

class UserFlow(StatesGroup):
    code=State()
    search=State()
    receipt=State()

async def join_markup():
    channels=await db.get_channels()
    show_check=await db.get_setting("subscription_button_visible","1")=="1"
    return keyboards.join(channels,show_check=show_check)


async def gate(msg,bot):
    """Foydalanuvchini avval blok, keyin majburiy obuna bo‘yicha tekshiradi."""
    user=await db.get_user(msg.from_user.id)
    if user and user.get("is_banned"):
        await msg.answer("⛔ Hisobingiz vaqtincha bloklangan.")
        return False
    if await check_subscription(bot,msg.from_user.id):
        return True
    await msg.answer(
        "📢 Botdan foydalanish uchun avval quyidagi manbalarga obuna bo‘ling:",
        reply_markup=await join_markup()
    )
    return False


async def gate_call(call,bot):
    """Callback tugmalarida ham blok va majburiy obunani tekshiradi."""
    user=await db.get_user(call.from_user.id)
    if user and user.get("is_banned"):
        await call.answer("⛔ Hisobingiz bloklangan.",show_alert=True)
        return False
    if await check_subscription(bot,call.from_user.id):
        return True
    await call.message.answer(
        "📢 Davom etish uchun avval majburiy manbalarga obuna bo‘ling:",
        reply_markup=await join_markup()
    )
    await call.answer("Majburiy obuna kerak.",show_alert=True)
    return False


async def is_admin_user(uid):
    if uid==OWNER_ID:
        return True
    return bool(await db.get_admin(uid))

async def show_advertisements(target, placement="home"):
    ads = await db.active_advertisements(placement)
    for ad in ads:
        title = html.escape(str(ad.get("title") or ""))
        body = html.escape(str(ad.get("body") or ""))
        text = (f"📢 <b>{title}</b>\n\n" if title else "📢 <b>Reklama</b>\n\n") + body
        await target.answer(text, reply_markup=keyboards.advertisement(ad))


async def card(target,m):
    # Poster caption limiti buzilmasligi uchun tavsif alohida xabar qilib yuboriladi.
    title=html.escape(str(m.get("title") or "Nomsiz kino")[:200])
    code=html.escape(str(m.get("code") or "")[:64])
    caption=f"🎬 <b>{title}</b>\n🔢 Kod: <code>{code}</code>"
    if m.get("year"):
        caption+=f"\n📅 {html.escape(str(m['year'])[:10])}"
    if m.get("genre"):
        caption+=f"\n🎭 {html.escape(str(m['genre'])[:100])}"
    if m.get("access_type") in ("premium","vip","paid") or m.get("is_paid"):
        caption+="\n\n💎 Pullik kontent"
    description=str(m.get("description") or "").strip()
    if len(description)>3500:
        description=description[:3500].rstrip()+"…"
    share_enabled=await db.get_setting("share_enabled","0")=="1"
    markup=keyboards.movie_card(m["id"],share_enabled)
    if m.get("cover_file_id"):
        await target.answer_photo(m["cover_file_id"],caption=caption,reply_markup=markup)
    else:
        await target.answer(caption,reply_markup=markup)
    if description:
        await target.answer("📄 <b>Tavsif:</b>\n"+html.escape(description))

@router.message(Command("start"))
async def start(msg:Message,bot:Bot,state:FSMContext):
    # /start har doim yangi oqimni boshlaydi: avvalgi qidiruv/xarid holati qolib ketmasin.
    await state.clear()
    args=(msg.text or "").split(maxsplit=1); ref=None; start_payload=None
    if len(args)>1:
        start_payload=args[1].strip()
        if start_payload.startswith("ref_"):
            try: ref=int(start_payload[4:])
            except ValueError: ref=None
    await db.add_user(msg.from_user.id,msg.from_user.username,msg.from_user.full_name,ref)
    if not await gate(msg,bot): return
    welcome=await db.get_setting("welcome_text",texts.WELCOME)
    await msg.answer(welcome,reply_markup=keyboards.main_menu())
    await show_advertisements(msg, "home")
    # Yangi m_ payload va eski oddiy /start=KOD havolalari qo‘llab-quvvatlanadi.
    if start_payload and not start_payload.startswith("ref_"):
        movie_code=decode_movie_start_payload(start_payload)
        if movie_code:
            await show_code(msg,movie_code)
        elif start_payload.startswith("m_"):
            await msg.answer("❌ Kino havolasi noto‘g‘ri yoki buzilgan. Kino kodini qo‘lda yuboring.")

async def show_code(msg,code):
    m=await db.get_movie(code)
    if not m:
        not_found=await db.get_setting("not_found_text",texts.NOT_FOUND)
        await msg.answer(not_found)
        return
    await card(msg,m)

@router.message(F.text=="🔢 Kino kodi")
async def ask_code(msg:Message,state:FSMContext,bot:Bot):
    await state.clear()
    if not await gate(msg,bot):
        return
    await state.set_state(UserFlow.code)
    await msg.answer("🔢 Kino kodini yuboring:",reply_markup=keyboards.back())


@router.message(UserFlow.code,F.text & ~F.text.in_(USER_MENU_TEXTS))
async def code_input(msg:Message,state:FSMContext,bot:Bot):
    code=(msg.text or "").strip()
    if not code:
        await msg.answer("❗ Kino kodini matn ko‘rinishida yuboring.")
        return
    if len(code)>64:
        await msg.answer("❗ Kino kodi 64 ta belgidan oshmasin.")
        return
    if not await gate(msg,bot):
        return
    await show_code(msg,code)
    await state.clear()


@router.message(UserFlow.code, ~F.text)
async def code_input_invalid_type(msg:Message):
    await msg.answer("❗ Kino kodini oddiy matn yoki raqam ko‘rinishida yuboring.")


@router.message(F.text=="🔍 Kino qidirish")
async def ask_search(msg:Message,state:FSMContext,bot:Bot):
    await state.clear()
    if not await gate(msg,bot):
        return
    await state.set_state(UserFlow.search)
    await msg.answer("🔍 Kino nomini yozing:",reply_markup=keyboards.back())


@router.message(UserFlow.search,F.text & ~F.text.in_(USER_MENU_TEXTS))
async def search(msg:Message,state:FSMContext,bot:Bot):
    query=(msg.text or "").strip()
    if not query:
        await msg.answer("❗ Kino nomini matn ko‘rinishida yuboring.")
        return
    if len(query)>100:
        await msg.answer("❗ Qidiruv matni 100 ta belgidan oshmasin.")
        return
    if not await gate(msg,bot):
        return
    found=await db.search_movies(query,limit=11,offset=0)
    if not found:
        not_found=await db.get_setting("not_found_text",texts.NOT_FOUND)
        await msg.answer(
            not_found+"\n\nBoshqa kino nomini yozib ko‘ring.",
            reply_markup=keyboards.back()
        )
        await state.update_data(search_query=query,search_offset=0)
        return
    has_more=len(found)>10
    page=found[:10]
    for movie in page:
        await card(msg,movie)
    if has_more:
        next_offset=len(page)
        await state.update_data(search_query=query,search_offset=next_offset)
        await msg.answer(
            "Qidiruv natijalari davom etadi:",
            reply_markup=keyboards.ik([[("➡️ Keyingi natijalar",f"search:next:{next_offset}")]])
        )
    else:
        await state.clear()


@router.callback_query(F.data.startswith("search:next:"))
async def search_next(call:CallbackQuery,state:FSMContext,bot:Bot):
    if not await gate_call(call,bot):
        return
    try:
        requested_offset=int(call.data.rsplit(":",1)[1])
    except ValueError:
        await call.answer("Sahifa raqami noto‘g‘ri.",show_alert=True)
        return
    data=await state.get_data()
    query=data.get("search_query")
    expected_offset=data.get("search_offset")
    if not query or expected_offset is None or requested_offset!=int(expected_offset):
        await call.answer("Qidiruv sessiyasi tugagan. Qayta qidiring.",show_alert=True)
        await state.clear()
        return
    rows=await db.search_movies(query,limit=11,offset=requested_offset)
    if not rows:
        await call.answer("Boshqa natija topilmadi.",show_alert=True)
        await state.clear()
        return
    has_more=len(rows)>10
    page=rows[:10]
    for movie in page:
        await card(call.message,movie)
    if has_more:
        next_offset=requested_offset+len(page)
        await state.update_data(search_offset=next_offset)
        await call.message.answer(
            "Qidiruv natijalari davom etadi:",
            reply_markup=keyboards.ik([[("➡️ Keyingi natijalar",f"search:next:{next_offset}")]])
        )
    else:
        await state.clear()
    await call.answer()


@router.message(UserFlow.search, ~F.text)
async def search_invalid_type(msg:Message):
    await msg.answer("❗ Kino nomini matn ko‘rinishida yuboring.")


@router.message(F.text=="🆕 Yangi kinolar")
async def newest(msg:Message,state:FSMContext,bot:Bot):
    await state.clear()
    if not await gate(msg,bot):
        return
    rows=await db.new_movies()
    if not rows:
        await msg.answer(
            "Hozircha yangi kinolar yo‘q.",
            reply_markup=keyboards.back()
        )
        return
    await msg.answer("🆕 Eng yangi kinolar:",reply_markup=keyboards.back())
    for movie in rows:
        await card(msg,movie)


@router.message(F.text=="🔥 Top kinolar")
async def top(msg:Message,state:FSMContext,bot:Bot):
    await state.clear()
    if not await gate(msg,bot):
        return
    rows=await db.top_movies()
    if not rows:
        await msg.answer(
            "Hozircha statistika yo‘q.",
            reply_markup=keyboards.back()
        )
        return
    await msg.answer("🔥 Eng ko‘p ko‘rilgan kinolar:",reply_markup=keyboards.back())
    for movie in rows:
        await card(msg,movie)


@router.message(F.text=="👤 Profil")
async def profile(msg:Message,state:FSMContext,bot:Bot):
    await state.clear()
    if not await gate(msg,bot):
        return
    user=await db.get_user(msg.from_user.id) or {}
    premium=user.get("tariff_until")
    vip=user.get("vip_until")
    premium_text=premium.strftime("%d.%m.%Y %H:%M") if premium else "Faol emas"
    vip_text=vip.strftime("%d.%m.%Y %H:%M") if vip else "Faol emas"
    await msg.answer(
        f"👤 <b>Profil</b>\n🆔 ID: <code>{msg.from_user.id}</code>"
        f"\n⭐ Premium: {premium_text}\n💎 VIP: {vip_text}",
        reply_markup=keyboards.back()
    )


@router.message(F.text=="ℹ️ Yordam")
async def help_msg(msg:Message,state:FSMContext,bot:Bot):
    await state.clear()
    if not await gate(msg,bot):
        return
    help_text=await db.get_setting("help_text",texts.HELP)
    await msg.answer(help_text,reply_markup=keyboards.back())


@router.message(F.text.in_({"⭐ Premium","⭐️ Premium"}))
async def premium(msg:Message,state:FSMContext,bot:Bot):
    await state.clear()
    if not await gate(msg,bot):
        return
    tariffs=await db.tariffs()
    if not tariffs:
        await msg.answer(
            "Hozircha tariflar mavjud emas.",
            reply_markup=keyboards.back()
        )
        return
    rows=[]
    for tariff in tariffs:
        kind=tariff.get("kind") or "premium"
        label="💎 VIP" if kind=="vip" else "⭐ Premium"
        rows.append([(
            f"{label} · {tariff['title']} — {tariff['days']} kun / {tariff['price']:,} so‘m",
            f"tariff:{tariff['id']}"
        )])
    rows.append([("🏠 Asosiy menyu","home")])
    # ReplyKeyboard pastki navigatsiyasi doim ko‘rinadi; tariflar alohida inline ro‘yxatda.
    await msg.answer(
        "⭐ Premium yoki VIP tarifini tanlang:",
        reply_markup=keyboards.back()
    )
    await msg.answer("👇 Mavjud tariflar:",reply_markup=keyboards.ik(rows))

@router.callback_query(F.data=="sub:check")
async def sub_check(call:CallbackQuery,bot:Bot,state:FSMContext):
    await state.clear()
    user=await db.get_user(call.from_user.id)
    if user and user.get("is_banned"):
        await call.answer("Hisobingiz bloklangan.",show_alert=True)
        return
    if await check_subscription(bot,call.from_user.id):
        welcome=await db.get_setting("welcome_text",texts.WELCOME)
        await call.message.answer(welcome,reply_markup=keyboards.main_menu())
        await show_advertisements(call.message, "home")
        await call.answer("✅ Obuna tasdiqlandi")
    else:
        await call.message.answer(
            "📢 Hali barcha majburiy Telegram manbalariga obuna bo‘lmagansiz.",
            reply_markup=await join_markup()
        )
        await call.answer("Obunani tekshirib bo‘lmadi.",show_alert=True)


@router.callback_query(F.data=="home")
async def user_home(call:CallbackQuery,state:FSMContext,bot:Bot):
    await state.clear()
    if not await gate_call(call,bot):
        return
    await call.message.answer("🏠 Asosiy menyu",reply_markup=keyboards.main_menu())
    await call.answer()


async def _deliver_record(bot:Bot,user_id:int,record:dict,protect:bool,part_no=None)->bool:
    """Bitta video uchun file_id, ishlamasa Telegram manba postidan nusxa oladi."""
    caption=f"{part_no}-qism" if part_no is not None else None
    file_id=record.get("video_file_id")
    if file_id:
        try:
            if record.get("media_type")=="document":
                await bot.send_document(
                    user_id,file_id,caption=caption,protect_content=protect
                )
            else:
                await bot.send_video(
                    user_id,file_id,caption=caption,protect_content=protect
                )
            return True
        except Exception:
            log.warning("Video file_id orqali yuborilmadi; manba post sinab ko‘riladi.",exc_info=True)
    chat_id=record.get("source_chat_id")
    message_id=record.get("source_message_id")
    if chat_id and message_id:
        try:
            await bot.copy_message(
                chat_id=user_id,from_chat_id=chat_id,
                message_id=message_id,caption=caption,
                protect_content=protect
            )
            return True
        except Exception:
            log.warning("Manba postidan video nusxalanmadi.",exc_info=True)
    return False



@router.callback_query(F.data.startswith("share:"))
async def share_movie(call:CallbackQuery,bot:Bot):
    if not await gate_call(call,bot):
        return
    if await db.get_setting("share_enabled","0")!="1":
        await call.answer("Ulashish funksiyasi o‘chirilgan.",show_alert=True)
        return
    try:
        mid=int(call.data.rsplit(":",1)[1])
    except ValueError:
        await call.answer("Kino ID noto‘g‘ri.",show_alert=True)
        return
    movie=await db.movie_id(mid)
    if not movie:
        await call.answer("Kino topilmadi.",show_alert=True)
        return
    me=await bot.get_me()
    payload=encode_movie_start_payload(movie["code"])
    if not payload:
        await call.message.answer(
            f"🔢 Kino kodi: <code>{html.escape(str(movie['code']))}</code>\n"
            "Bu kod Telegram havolasi uchun juda uzun. Uni nusxalab do‘stingizga yuboring."
        )
        await call.answer()
        return
    link=f"https://t.me/{me.username}?start={payload}"
    await call.message.answer(
        f"🔗 <b>{html.escape(str(movie.get('title') or 'Kino'))}</b>\n{link}"
    )
    await call.answer("Ulashish havolasi tayyor")

@router.callback_query(F.data.startswith("watch:"))
async def watch(call:CallbackQuery,bot:Bot):
    if not await gate_call(call,bot):
        return
    try:
        mid=int(call.data.split(":",1)[1])
    except (ValueError,IndexError):
        await call.answer("Kino ID noto‘g‘ri.",show_alert=True)
        return
    movie=await db.movie_id(mid)
    if not movie:
        await call.answer("Kino topilmadi.",show_alert=True)
        return

    admin_access=await is_admin_user(call.from_user.id)
    access=movie.get("access_type") or "free"
    if access=="free" and movie.get("is_paid"):
        access="paid"

    if not admin_access:
        premium_enabled=await db.get_setting("premium_enabled","1")=="1"
        if not premium_enabled and access in {"premium","vip"}:
            access="free"
        # VIP tarifi Premium kontentga ham kirish huquqini beradi.
        premium_active=await db.has_premium(call.from_user.id)
        vip_active=await db.has_tariff(call.from_user.id,"vip")
        if access=="paid" and not await db.has_movie_access(call.from_user.id,mid):
            price=int(movie.get("price") or 0)
            if price<=0:
                await call.message.answer("💳 Bu kino narxi admin tomonidan sozlanmagan.")
            elif not await db.cards():
                await call.message.answer("💳 To‘lov kartasi hozircha sozlanmagan. Admin bilan bog‘laning.")
            else:
                await call.message.answer(
                    f"💰 Bu kino pullik. Narxi: <b>{price:,} so‘m</b>.",
                    reply_markup=keyboards.ik([[("💳 Sotib olish",f"buy_movie:{mid}")]])
                )
            await call.answer()
            return
        if access=="premium" and not premium_active:
            await call.message.answer("⭐ Bu kino uchun faol Premium tarifi kerak. Tarifni ⭐ Premium bo‘limidan tanlang.")
            await call.answer()
            return
        if access=="vip" and not vip_active:
            await call.message.answer("💎 Bu kino uchun faol VIP tarifi kerak. Tarifni ⭐ Premium bo‘limidan tanlang.")
            await call.answer()
            return

    sent=False
    failed_main=False
    failed_parts=0
    parts=await db.parts(mid)
    has_main_media=bool(
        movie.get("video_file_id")
        or (movie.get("source_chat_id") and movie.get("source_message_id"))
    )

    # Asosiy video qo‘shimcha qismlar bilan birga bo‘lsa, u 1-qism hisoblanadi.
    if has_main_media:
        main_sent=await _deliver_record(
            bot,call.from_user.id,movie,access!="free",
            part_no=1 if parts else None
        )
        sent=main_sent
        failed_main=not main_sent

    # Tartibni DB dagi part_no bo‘yicha saqlaymiz, ko‘rsatiladigan raqamni esa
    # har safar 1 dan ketma-ket beramiz (o‘chirilgan qismlardan keyin ham).
    for index,part in enumerate(parts,start=1):
        display_part_no=index+1 if has_main_media else index
        ok=await _deliver_record(
            bot,call.from_user.id,part,access!="free",display_part_no
        )
        if ok:
            sent=True
        else:
            failed_parts+=1

    if sent:
        await db.record_view(call.from_user.id,mid)
        problems=[]
        if failed_main:
            problems.append("asosiy video")
        if failed_parts:
            problems.append(f"{failed_parts} ta qo‘shimcha qism")
        if problems:
            await call.message.answer(
                "⚠️ Quyidagilarni yuborib bo‘lmadi: "+", ".join(problems)+"."
            )
    else:
        await call.message.answer(
            "❌ Bu kinoning hech bir videosini yuborib bo‘lmadi. Manba postini yoki video faylini admin tekshirishi kerak."
        )
    await call.answer()


@router.callback_query(F.data.startswith("buy_movie:"))
async def buy_movie(call:CallbackQuery,state:FSMContext,bot:Bot):
    if not await gate_call(call,bot):
        return
    try:
        mid=int(call.data.rsplit(":",1)[1])
    except ValueError:
        await call.answer("Kino ID noto‘g‘ri.",show_alert=True)
        return
    movie=await db.movie_id(mid)
    if not movie:
        await call.answer("Kino topilmadi.",show_alert=True)
        return
    if await db.has_movie_access(call.from_user.id,mid):
        await call.answer("Bu kino sizda allaqachon mavjud.",show_alert=True)
        return
    price=int(movie.get("price") or 0)
    if price<=0:
        await call.answer("Bu kinoning narxi sozlanmagan.",show_alert=True)
        return
    cards=await db.cards()
    if not cards:
        await call.answer("To‘lov kartasi sozlanmagan.",show_alert=True)
        return
    await state.clear()
    await state.set_state(UserFlow.receipt)
    await state.update_data(movie_id=mid,tariff_id=None,amount=price)
    for card_info in cards:
        await call.message.answer(
            f"💳 <b>{html.escape(str(movie.get('title') or 'Kino'))}</b>\n"
            f"Karta: <code>{html.escape(str(card_info['number']))}</code>\n"
            f"Egasi: {html.escape(str(card_info['holder']))}\n"
            f"Summa: <b>{price:,} so‘m</b>\n\n"
            "To‘lovdan so‘ng chek rasmini yuboring.",
            reply_markup=keyboards.back()
        )
    await call.answer()


@router.callback_query(F.data.startswith("tariff:"))
async def choose_tariff(call:CallbackQuery,state:FSMContext,bot:Bot):
    if not await gate_call(call,bot):
        return
    try:
        tariff_id=int(call.data.rsplit(":",1)[1])
    except ValueError:
        await call.answer("Tarif ID noto‘g‘ri.",show_alert=True)
        return
    tariffs=await db.tariffs()
    tariff=next((item for item in tariffs if item["id"]==tariff_id),None)
    if not tariff:
        await call.answer("Tarif topilmadi yoki faol emas.",show_alert=True)
        return
    if int(tariff["price"])<=0:
        await db.activate_tariff(
            call.from_user.id,int(tariff["days"]),tariff.get("kind") or "premium"
        )
        await call.message.answer(
            f"✅ {html.escape(str(tariff['title']))} tarifi {int(tariff['days'])} kunga bepul faollashtirildi."
        )
        await call.answer("Tarif faollashtirildi")
        return
    cards=await db.cards()
    if not cards:
        await call.answer("To‘lov kartasi sozlanmagan.",show_alert=True)
        return
    await state.clear()
    await state.set_state(UserFlow.receipt)
    await state.update_data(
        tariff_id=tariff_id,movie_id=None,amount=int(tariff["price"])
    )
    for card_info in cards:
        await call.message.answer(
            f"💳 <b>{html.escape(str(tariff['title']))}</b>\n"
            f"Karta: <code>{html.escape(str(card_info['number']))}</code>\n"
            f"Egasi: {html.escape(str(card_info['holder']))}\n"
            f"Summa: <b>{int(tariff['price']):,} so‘m</b>\n\n"
            "To‘lovdan so‘ng chek rasmini yuboring.",
            reply_markup=keyboards.back()
        )
    await call.answer()


@router.message(UserFlow.receipt,F.photo)
async def receipt(msg:Message,state:FSMContext,bot:Bot):
    if not await gate(msg,bot):
        return
    data=await state.get_data()
    amount=data.get("amount")
    tariff_id=data.get("tariff_id")
    movie_id=data.get("movie_id")
    if amount is None or (tariff_id is None and movie_id is None):
        await state.clear()
        await msg.answer("❌ To‘lov ma’lumotlari eskirgan. Xaridni qaytadan boshlang.")
        return
    try:
        amount=int(amount)
        if amount<=0:
            raise ValueError
    except (TypeError,ValueError):
        await state.clear()
        await msg.answer("❌ To‘lov summasi noto‘g‘ri. Xaridni qaytadan boshlang.")
        return
    try:
        payment_row=await db.payment(
            msg.from_user.id,tariff_id,movie_id,amount,msg.photo[-1].file_id
        )
        if not payment_row or not payment_row.get("id"):
            raise RuntimeError("To‘lov yozuvi bazaga saqlanmadi")
        payment_id=payment_row["id"]
        admins=await db._all("SELECT user_id FROM admins")
        targets={int(row["user_id"]) for row in admins}
        if OWNER_ID:
            targets.add(OWNER_ID)
        for admin_id in targets:
            try:
                await bot.send_photo(
                    admin_id,msg.photo[-1].file_id,
                    caption=(
                        f"Chek #{payment_id}\nUser: {msg.from_user.id}"
                        f"\nSumma: {amount:,} so‘m"
                    ),
                    reply_markup=keyboards.pay_review(payment_id)
                )
            except Exception:
                log.warning("Chek admin %s ga yuborilmadi",admin_id,exc_info=True)
        await msg.answer("✅ Chek qabul qilindi. Admin tasdiqlashini kuting.")
        await state.clear()
    except Exception:
        log.exception("Foydalanuvchi cheki saqlanmadi")
        await msg.answer("❌ Chekni saqlashda xatolik yuz berdi. Iltimos, qayta urinib ko‘ring.")


@router.message(UserFlow.receipt,F.text & ~F.text.in_(USER_MENU_TEXTS))
async def receipt_text(msg:Message):
    await msg.answer("📸 To‘lovni tasdiqlash uchun chek rasmini yuboring yoki «⬅️ Orqaga» tugmasini bosing.")


@router.message(UserFlow.receipt, ~F.text)
async def receipt_invalid_type(msg:Message):
    await msg.answer("📸 Chekni rasm (Photo) ko‘rinishida yuboring. Hujjat yoki boshqa fayl qabul qilinmaydi.")


@router.message(
    StateFilter(None),
    F.text & ~F.text.startswith("/") & ~F.text.in_(USER_MENU_TEXTS)
)
async def raw_code(msg:Message,bot:Bot):
    code=(msg.text or "").strip()
    if not code:
        await msg.answer("❗ Kino kodini yuboring.")
        return
    if len(code)>64:
        await msg.answer("❗ Kino kodi 64 ta belgidan oshmasin.")
        return
    if await gate(msg,bot):
        await show_code(msg,code)


# ReplyKeyboard pastki menyu navigatsiyasi
@router.message(F.text=="⬅️ Orqaga")
async def user_back_text(msg:Message,state:FSMContext,bot:Bot):
    await state.clear()
    if not await gate(msg,bot):
        return
    await msg.answer("🏠 Asosiy menyu",reply_markup=keyboards.main_menu())


@router.message(F.text=="🏠 Asosiy menyu")
async def user_main_text(msg:Message,state:FSMContext,bot:Bot):
    await state.clear()
    if not await gate(msg,bot):
        return
    await msg.answer("🏠 Asosiy menyu",reply_markup=keyboards.main_menu())
