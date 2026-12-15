"""Muddatlarni tekshirish."""
import asyncio,logging
from datetime import datetime
import db
log=logging.getLogger(__name__)
async def tariff_checker(bot):
    while True:
        try:
            rows=await db._all("SELECT user_id FROM users WHERE tariff_until IS NOT NULL AND tariff_until<=CURRENT_TIMESTAMP")
            for r in rows:
                await db._run("UPDATE users SET tariff_until=NULL WHERE user_id=?",(r["user_id"],))
                try: await bot.send_message(r["user_id"],"⌛ Premium tarifingiz muddati tugadi.")
                except Exception: pass
        except Exception: log.exception("Tarif tekshirishda xato")
        await asyncio.sleep(3600)
