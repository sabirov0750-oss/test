"""Kinolar bot — ishga tushirish nuqtasi."""
import asyncio,logging
from aiogram import Bot,Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage
from config import BOT_TOKEN,OWNER_ID,LOG_LEVEL
import db,user,admin
from scheduler import tariff_checker
async def main():
    logging.basicConfig(level=LOG_LEVEL,format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    if not BOT_TOKEN: raise RuntimeError("BOT_TOKEN .env faylida kiritilmagan")
    if not OWNER_ID: raise RuntimeError("OWNER_ID .env faylida kiritilmagan")
    await db.init_db()
    bot=Bot(BOT_TOKEN,default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp=Dispatcher(storage=MemoryStorage())
    dp.include_router(admin.router); dp.include_router(user.router)
    task=asyncio.create_task(tariff_checker(bot))
    try: await dp.start_polling(bot)
    finally:
        task.cancel(); await db.close(); await bot.session.close()
if __name__=="__main__": asyncio.run(main())
