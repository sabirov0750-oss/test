"""Scheduler — tarif muddati tekshiruvi"""
import asyncio
import logging
from datetime import datetime
from aiogram import Bot
import db
import texts

log = logging.getLogger(__name__)

async def tariff_checker(bot: Bot):
    while True:
        try:
            now = datetime.now().isoformat()
            async with db.DB.execute(
                "SELECT user_id FROM users WHERE tariff_until IS NOT NULL AND tariff_until < ?",
                (now,)
            ) as c:
                expired = await c.fetchall()
            for row in expired:
                await db.DB.execute("UPDATE users SET tariff_until=NULL WHERE user_id=?", (row["user_id"],))
                await db.DB.commit()
                try:
                    await bot.send_message(row["user_id"], texts.VIP_EXPIRED)
                except Exception:
                    pass
            if expired:
                log.info(f"Tariff expired: {len(expired)} users")
        except Exception as e:
            log.error(f"Tariff checker error: {e}")
        await asyncio.sleep(3600)