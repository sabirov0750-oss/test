"""Kirish nuqtasi"""
import asyncio
import logging
from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage

from config import BOT_TOKEN, OWNER_ID, LOG_LEVEL
import db
import user
import admin
from scheduler import tariff_checker

logging.basicConfig(level=LOG_LEVEL, format="%(asctime)s - %(levelname)s - %(message)s")
log = logging.getLogger(__name__)

async def main():
    if not BOT_TOKEN:
        print("❌ BOT_TOKEN .env da yo'q!"); return
    if not OWNER_ID:
        print("⚠️ OWNER_ID .env da yo'q!")

    await db.init_db()

    bot = Bot(token=BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = Dispatcher(storage=MemoryStorage())

    # Admin router birinchi
    dp.include_router(admin.router)
    dp.include_router(user.router)

    asyncio.create_task(tariff_checker(bot))

    log.info("🚀 Bot ishga tushdi!")
    try:
        await dp.start_polling(bot)
    finally:
        await bot.session.close()

if __name__ == "__main__":
    asyncio.run(main())