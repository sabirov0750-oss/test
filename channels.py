"""Majburiy obuna. Telegram membership API faqat Telegram manbalari uchun ishonchli."""
import logging
import db

log = logging.getLogger(__name__)


async def bot_is_admin(bot, chat_id) -> bool:
    """Bot majburiy obuna manbasida admin/creator ekanini tekshiradi."""
    try:
        me = await bot.me()
        member = await bot.get_chat_member(chat_id, me.id)
        return member.status in ("administrator", "creator")
    except Exception:
        log.warning("Bot kanal/guruh adminligini tekshira olmadi: chat=%s", chat_id, exc_info=True)
        return False


async def bot_can_manage_join_requests(bot, chat_id) -> bool:
    """Join request update va invite linklar uchun admin huquqini tekshiradi."""
    try:
        me = await bot.me()
        member = await bot.get_chat_member(chat_id, me.id)
        if member.status == "creator":
            return True
        return member.status == "administrator" and bool(getattr(member, "can_invite_users", False))
    except Exception:
        log.warning("Bot join request huquqini tekshira olmadi: chat=%s", chat_id, exc_info=True)
        return False


async def check_subscription(bot, uid: int) -> bool:
    if await db.get_setting("fake_subscription", "0") == "1":
        return True
    for ch in await db.get_channels():
        kind = ch["kind"]
        if kind not in ("telegram", "request"):
            continue  # tashqi havola va bot API orqali tasdiqlanmaydi (faqat tugma)
        chat_id = (ch.get("chat_id") or "").strip()
        if not chat_id:
            return False
        ok = False
        try:
            member = await bot.get_chat_member(chat_id, uid)
            ok = member.status not in ("left", "kicked")
            if member.status == "restricted" and not getattr(member, "is_member", False):
                ok = False
        except Exception:
            log.warning("get_chat_member xato: chat=%s", chat_id)
        if not ok and kind == "request":
            ok = await db.has_join_request(uid, chat_id)   # so‘rov yuborgan bo‘lsa yetarli
        if not ok:
            return False
    return True
