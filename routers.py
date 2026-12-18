"""Markaziy router: barcha bo‘lim routerlarini yagona tartibda yig‘adi.

Tartib muhim — yuqoridagi router mos keladigan yangilanishni birinchi bo‘lib
ushlaydi. Shu sababli admin navigatsiyasi, to‘lov/tariflar va qo‘shimcha
bo‘limlar foydalanuvchi oqimidan oldin ro‘yxatdan o‘tadi.
"""
import logging
import time

from aiogram import BaseMiddleware, Bot, Dispatcher, Router
from aiogram.types import ErrorEvent, Message
from aiogram.fsm.storage.memory import MemoryStorage

import admin
import admin_pay
import admin_extra
import user
import db
import keyboards
import texts
from config import OWNER_ID

log = logging.getLogger(__name__)

# Navigatsiya tugmalari holatni o‘zi boshqaradi (qayerga qaytishni holatdan biladi) — ularga tegilmaydi.
_NAV = {"⬅️ Orqaga", "❌ Bekor qilish", "⬅️ Admin panel", "◀️ Orqaga", "🏠 Asosiy menyu", "🔀 Eski/yangi panel", "⏭ O‘tkazib yuborish"}


def admin_root_texts() -> set:
    out = set()
    for fn in (keyboards.admin_menu, keyboards.movie_admin, keyboards.premium_menu):
        for row in fn().keyboard:
            out.update(b.text for b in row)
    return out - _NAV


class MenuResetMiddleware(BaseMiddleware):
    """Asosiy menyu tugmasi bosilsa, yarim qolgan suhbat (FSM) holati tozalanadi.

    Aks holda tugma matni kiritilayotgan qiymat sifatida yutib yuborilardi
    (masalan, kino yuklash paytida 📊 Statistika bosilsa, bot yana video so‘rardi).
    """

    async def __call__(self, handler, event, data):
        state = data.get("state")
        text = (event.text or "") if isinstance(event, Message) else ""
        if text and state is not None and event.from_user and await state.get_state():
            menu = {(await texts.label(k)) for k in texts.BTN_ORDER}
            if await db.is_admin(event.from_user.id):
                menu |= admin_root_texts()
            if text in menu:
                await state.clear()
                data["raw_state"] = None   # filtrlar eski holatni ko‘rmasligi uchun
        return await handler(event, data)


_last_report = {}


async def on_error(event: ErrorEvent, bot: Bot):
    """Kutilmagan xato: logga yozadi, foydalanuvchiga xabar beradi, egaga (1 daqiqada bir marta) bildiradi."""
    exc = event.exception
    log.error("Handlerda xato: %r", exc, exc_info=exc)
    upd = event.update
    try:
        if upd.callback_query:
            await upd.callback_query.answer("⚠️ Xatolik yuz berdi. Keyinroq urinib ko‘ring.", show_alert=True)
        elif upd.message:
            await upd.message.answer("⚠️ Xatolik yuz berdi. Keyinroq urinib ko‘ring yoki /start bosing.")
    except Exception:
        pass
    key = type(exc).__name__
    if OWNER_ID and time.monotonic() - _last_report.get(key, 0) > 60:
        _last_report[key] = time.monotonic()
        try:
            await bot.send_message(OWNER_ID, f"⚠️ Bot xatosi: <code>{key}</code>\n{str(exc)[:300]}")
        except Exception:
            pass
    return True


def get_routers() -> tuple[Router, ...]:
    """Bo‘lim routerlarini aniq tartibda qaytaradi (test/servis uchun qulay)."""
    return (
        admin.router,        # admin navigatsiyasi, kinolar, majburiy obuna, cheklar, broadcast
        admin_pay.router,    # to‘lov tizimlari va Premium/VIP tariflar
        admin_extra.router,  # foydalanuvchilar, reklama, matnlar, tugmalar, adminlar, postlar
        user.router,         # foydalanuvchi oqimi — eng oxirida (catch-all matnni ushlaydi)
    )


def build_dispatcher(storage=None) -> Dispatcher:
    """Yagona Dispatcher yaratadi va barcha routerlarni ulanadi."""
    dp = Dispatcher(storage=storage or MemoryStorage())
    dp.message.outer_middleware(MenuResetMiddleware())
    dp.errors.register(on_error)
    for router in get_routers():
        dp.include_router(router)
    return dp
