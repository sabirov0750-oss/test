"""Markaziy router: barcha bo‘lim routerlarini yagona tartibda yig‘adi.

Tartib muhim — yuqoridagi router mos keladigan yangilanishni birinchi bo‘lib
ushlaydi. Shu sababli admin navigatsiyasi, to‘lov/tariflar va qo‘shimcha
bo‘limlar foydalanuvchi oqimidan oldin ro‘yxatdan o‘tadi.
"""
from aiogram import Dispatcher, Router
from aiogram.fsm.storage.memory import MemoryStorage

import admin
import admin_pay
import admin_extra
import user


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
    for router in get_routers():
        dp.include_router(router)
    return dp
