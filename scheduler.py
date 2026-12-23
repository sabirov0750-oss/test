"""Fon vazifalari: muddat tugashi/eslatma va rejalashtirilgan kanal postlari."""
import asyncio, logging
import db
from config import OWNER_ID
from utils import fmt_dt

log = logging.getLogger(__name__)


async def expire_and_remind(bot):
    if await db.get_setting("remind_on", "1") == "1":
        rows = await db._all("""SELECT user_id,tariff_until,vip_until,tariff_reminded,vip_reminded FROM users
            WHERE (tariff_until>NOW() AND tariff_until<=NOW()+INTERVAL '1 day' AND tariff_reminded IS DISTINCT FROM tariff_until)
               OR (vip_until>NOW() AND vip_until<=NOW()+INTERVAL '1 day' AND vip_reminded IS DISTINCT FROM vip_until)""")
        for r in rows:
            for col, name in (("tariff", "Premium"), ("vip", "VIP")):
                until = r[f"{col}_until"]
                if not until or r[f"{col}_reminded"] == until:
                    continue
                # Bir nechta worker ishlaganda ham eslatma faqat bitta jarayonda yuboriladi.
                claimed = await db._one(
                    f"""UPDATE users SET {col}_reminded={col}_until
                        WHERE user_id=? AND {col}_until=?
                          AND {col}_until>NOW()
                          AND {col}_until<=NOW()+INTERVAL '1 day'
                          AND {col}_reminded IS DISTINCT FROM {col}_until
                        RETURNING user_id""",
                    (r["user_id"], until),
                )
                if not claimed:
                    continue
                try:
                    await bot.send_message(
                        r["user_id"],
                        f"⏰ {name} muddatingiz {fmt_dt(until)} da tugaydi. ⭐ Premium bo‘limidan uzaytiring.",
                    )
                except Exception:
                    # Xabar yuborilmasa, keyingi siklda qayta urinish uchun claimni bo‘shatamiz.
                    await db._run(
                        f"UPDATE users SET {col}_reminded=NULL WHERE user_id=? AND {col}_until=? AND {col}_reminded=?",
                        (r["user_id"], until, until),
                    )
                    log.warning("Muddat eslatmasi yuborilmadi: uid=%s, type=%s",
                                r["user_id"], col, exc_info=True)

    # Muddati tugagan ustunlarni bitta atomik UPDATE bilan tozalaymiz.
    # RETURNING faqat bitta workerga beriladi — takroriy tugash xabarlari ketmaydi.
    expired = await db._all("""WITH due AS (
        SELECT user_id,
               (tariff_until IS NOT NULL AND tariff_until<=NOW()) AS premium_expired,
               (vip_until IS NOT NULL AND vip_until<=NOW()) AS vip_expired
        FROM users
        WHERE (tariff_until IS NOT NULL AND tariff_until<=NOW())
           OR (vip_until IS NOT NULL AND vip_until<=NOW())
    )
    UPDATE users AS u
       SET tariff_until=CASE WHEN u.tariff_until<=NOW() THEN NULL ELSE u.tariff_until END,
           vip_until=CASE WHEN u.vip_until<=NOW() THEN NULL ELSE u.vip_until END
      FROM due
     WHERE u.user_id=due.user_id
       AND ((u.tariff_until IS NOT NULL AND u.tariff_until<=NOW())
         OR (u.vip_until IS NOT NULL AND u.vip_until<=NOW()))
    RETURNING u.user_id,due.premium_expired,due.vip_expired""")
    for row in expired:
        kinds = []
        if row["premium_expired"]:
            kinds.append("Premium")
        if row["vip_expired"]:
            kinds.append("VIP")
        try:
            await bot.send_message(
                row["user_id"],
                f"⌛ {', '.join(kinds)} muddatingiz tugadi. ⭐ Premium bo‘limidan yangilashingiz mumkin.",
            )
        except Exception:
            log.debug("Muddat tugashi xabari yuborilmadi: uid=%s", row["user_id"], exc_info=True)


async def run_scheduled_posts(bot):
    for p in await db.due_posts():
        try:
            await bot.copy_message(p["chat_id"], p["from_chat"], p["message_id"])
        except Exception as exc:
            log.exception("Rejalashtirilgan post yuborilmadi: %s", p["id"])
            result = await db.post_failed(p["id"], exc)
            if result and result.get("attempts", 0) >= 8 and OWNER_ID:
                try:
                    await bot.send_message(
                        OWNER_ID,
                        f"⚠️ Rejalashtirilgan post #{p['id']} 8 marta yuborilmadi va avtomatik urinish to‘xtatildi. "
                        f"Kanal va manba postini tekshiring. Xato: {str(exc)[:250]}",
                    )
                except Exception:
                    log.warning("Post xatosi haqida egaga xabar yuborilmadi", exc_info=True)
        else:
            await db.post_done(p["id"])


async def background_jobs(bot):
    tick = 0
    while True:
        try:
            await run_scheduled_posts(bot)
            if tick % 30 == 0:
                await expire_and_remind(bot)
        except Exception:
            log.exception("Fon vazifasida xato")
        tick += 1
        await asyncio.sleep(60)
