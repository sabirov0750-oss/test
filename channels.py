"""Majburiy obuna. Telegram membership API faqat Telegram manbalari uchun ishonchli."""
import logging
import db

log = logging.getLogger(__name__)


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
