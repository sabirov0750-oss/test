"""Majburiy obuna. Tashqi saytlar faqat havola tugmasi sifatida ko'rsatiladi."""
from aiogram import Bot
import db
async def check_subscription(bot:Bot,uid:int)->bool:
    if await db.get_setting("fake_subscription","0")=="1": return True
    for ch in await db.get_channels():
        if ch["kind"]!="telegram" or not ch["chat_id"]: continue
        try:
            m=await bot.get_chat_member(int(ch["chat_id"]),uid)
            if m.status in ("left","kicked"): return False
        except Exception:
            # Tekshirib bo'lmagan kanalni yashirincha o'tkazib yubormaymiz.
            return False
    return True
