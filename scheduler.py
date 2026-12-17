"""Premium muddatlari tugashini tekshirish."""
import asyncio, logging
import db
log=logging.getLogger(__name__)
async def tariff_checker(bot):
    while True:
        try:
            rows=await db._all("""SELECT user_id FROM users
              WHERE (tariff_until IS NOT NULL AND tariff_until<=NOW())
                 OR (vip_until IS NOT NULL AND vip_until<=NOW())""")
            for r in rows:
                await db._run("UPDATE users SET tariff_until=CASE WHEN tariff_until<=NOW() THEN NULL ELSE tariff_until END, vip_until=CASE WHEN vip_until<=NOW() THEN NULL ELSE vip_until END WHERE user_id=?",(r["user_id"],))
                if await db.get_setting("expiry_notifications", "1") == "1":
                    try:
                        await bot.send_message(r["user_id"], "⌛ Premium/VIP muddatingiz tugadi.")
                    except Exception:
                        log.debug("Muddat tugashi xabari yuborilmadi: %s", r["user_id"])
        except Exception:
            log.exception("Premium muddatlarini tekshirishda xato")
        await asyncio.sleep(1800)
