"""Majburiy Telegram obunasini tekshirish."""
from aiogram import Bot
import db

async def check_subscription(bot: Bot, uid: int) -> bool:
    if await db.get_setting("fake_subscription","0")=="1":
        return True
    for ch in await db.get_channels():
        if ch["kind"]!="telegram":
            continue
        chat_id=(ch["chat_id"] or "").strip()
        if not chat_id:
            return False
        try:
            member=await bot.get_chat_member(chat_id,uid)
            if member.status in ("left","kicked"):
                return False
        except Exception:
            # Bot kanal admini bo‘lmasa yoki ID noto‘g‘ri bo‘lsa, tekshiruvni o'tkazmaydi.
            return False
    return True
