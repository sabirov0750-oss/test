"""Markaziy router: barcha bo‘lim routerlarini yagona tartibda yig‘adi.

Tartib muhim — yuqoridagi router mos keladigan yangilanishni birinchi bo‘lib
ushlaydi. Shu sababli admin navigatsiyasi, to‘lov/tariflar va qo‘shimcha
bo‘limlar foydalanuvchi oqimidan oldin ro‘yxatdan o‘tadi.
"""
import logging
import time

from aiogram import BaseMiddleware, Bot, Dispatcher, Router
from aiogram.types import ErrorEvent, Message
from pg_storage import PostgresStorage

import admin
import admin_pay
import admin_extra
import user
import db
import keyboards
import texts
from config import OWNER_ID
from utils import allowed

log = logging.getLogger(__name__)

# Navigatsiya tugmalari holatni o‘zi boshqaradi (qayerga qaytishni holatdan biladi) — ularga tegilmaydi.
_NAV = {"⬅️ Orqaga", "❌ Bekor qilish", "⬅️ Admin panel", "◀️ Orqaga", "🏠 Asosiy menyu", "🔀 Eski/yangi panel", "⏭ O‘tkazib yuborish"}


def admin_root_texts() -> set:
    out = set()
    for fn in (keyboards.admin_menu, keyboards.movie_admin, keyboards.premium_menu):
        for row in fn().keyboard:
            out.update(b.text for b in row)
    return out - _NAV


ADMIN_STATE_PERMISSIONS = {
    "MovieFlow": "movies", "VariantFlow": "movies", "EditMovie": "movies",
    "ChannelFlow": "channels", "UserSearch": "users", "AdFlow": "settings",
    "TextEdit": "settings", "BtnEdit": "settings", "RefEdit": "settings",
    "GenreFlow": "movies",
    "PaySys": "settings", "TNew": "settings", "TEdit": "settings",
    "Grant": "settings", "PremChat": "settings",
}


def required_admin_permission(state_name, state_data=None):
    """Admin FSM holati uchun har safar tekshiriladigan ruxsatni aniqlaydi."""
    if not state_name:
        return None
    group, _, step = state_name.partition(":")
    if group == "AdminAdd":
        return "owner"
    if group == "AdminInput":
        if step == "broadcast":
            return "broadcast"
        return "payments" if (state_data or {}).get("action") == "reject_payment" else "movies"
    if group == "PostFlow":
        return "broadcast" if step == "content" else "movies"
    return ADMIN_STATE_PERMISSIONS.get(group)


class MenuResetMiddleware(BaseMiddleware):
    """Admin FSM davomida ham ruxsatni qayta tekshiradi va menyu tanlanganda holatni tozalaydi."""

    async def __call__(self, handler, event, data):
        state = data.get("state")
        text = (event.text or "") if isinstance(event, Message) else ""
        if state is not None and event.from_user:
            current = await state.get_state()
            if current:
                perm = required_admin_permission(current, await state.get_data())
                if perm:
                    uid = event.from_user.id
                    permitted = uid == OWNER_ID if perm == "owner" else await allowed(uid, perm)
                    if not permitted:
                        await state.clear()
                        data["raw_state"] = None
                        if isinstance(event, Message):
                            await event.answer("⛔ Bu amal uchun admin ruxsatingiz yo‘q. Suhbat bekor qilindi.")
                        return None
                if text:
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
    # PostgreSQL pool bot.py da init_db() orqali avval ishga tushiriladi.
    # Xotira storage o‘rniga persistent storage ishlatiladi.
    dp = Dispatcher(storage=storage if storage is not None else PostgresStorage())
    dp.message.outer_middleware(MenuResetMiddleware())
    dp.errors.register(on_error)
    for router in get_routers():
        dp.include_router(router)
    return dp
