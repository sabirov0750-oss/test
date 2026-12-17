"""Majburiy obuna: Telegram membership API faqat Telegram manbalari uchun."""
import db

async def check_subscription(bot, uid: int) -> bool:
    if await db.get_setting("fake_subscription","0")=="1":
        return True
    for ch in await db.get_channels():
        if ch["kind"] != "telegram":
            continue
        chat_id=(ch.get("chat_id") or "").strip()
        if not chat_id:
            return False
        try:
            member=await bot.get_chat_member(chat_id,uid)
            if member.status in ("left","kicked"):
                return False
            if member.status=="restricted" and not getattr(member,"is_member",False):
                return False
        except Exception:
            return False
    return True
