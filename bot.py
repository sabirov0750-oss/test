"""Kinolar bot — polling entrypoint (+ ixtiyoriy WebApp/Web Panel serveri)."""
import asyncio, logging
from aiogram import Bot
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiohttp import web
from config import BOT_TOKEN, OWNER_ID, LOG_LEVEL, PORT, WEBAPP_URL
import db
from routers import build_dispatcher
from scheduler import background_jobs
from web import create_app


async def main():
    logging.basicConfig(level=LOG_LEVEL, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    if not BOT_TOKEN:
        raise RuntimeError("BOT_TOKEN .env yoki hosting variables ichida kiritilmagan")
    if not OWNER_ID:
        raise RuntimeError("OWNER_ID kiritilmagan")

    bot = None
    task = None
    runner = None
    try:
        await db.init_db()
        bot = Bot(BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
        dp = build_dispatcher()
        task = asyncio.create_task(background_jobs(bot), name="background-jobs")

        if PORT:
            runner = web.AppRunner(create_app(bot))
            await runner.setup()
            await web.TCPSite(runner, "0.0.0.0", PORT).start()
            logging.getLogger(__name__).info(
                "Web server :%s ishga tushdi (WEBAPP_URL=%s)", PORT, WEBAPP_URL or "-"
            )

        await bot.delete_webhook(drop_pending_updates=False)
        await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
    finally:
        if task:
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass
        try:
            if runner:
                await runner.cleanup()
        finally:
            try:
                await db.close()
            finally:
                if bot:
                    await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
