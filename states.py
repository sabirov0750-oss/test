"""Markaziy FSM tizimi: barcha suhbat holatlari (StatesGroup) shu yerda saqlanadi.

Har bir bo‘lim o‘z holat guruhini shu moduldan import qiladi. Holat nomi
``<GuruhNomi>:<qadam>`` ko‘rinishida bo‘ladi (aiogram standarti), shuning uchun
guruhlarni bir joyga yig‘ish mavjud navigatsiya mantiqini o‘zgartirmaydi.
"""
from aiogram.fsm.state import State, StatesGroup


# ───────── admin: navigatsiya va kino yuklash ─────────
class MovieFlow(StatesGroup):
    """Bitta kino / ko‘p kino yuklash oqimi."""
    code = State(); media = State(); title = State(); year = State(); genre = State()
    description = State(); cover = State(); access = State(); price = State()


class VariantFlow(StatesGroup):
    """Bitta kodga til/sifat variantlarini qo‘shish oqimi."""
    media = State(); lang = State(); quality = State(); price = State()


class EditMovie(StatesGroup):
    """Kinoning bitta maydonini tahrirlash."""
    value = State()


class AdminInput(StatesGroup):
    """Admin uchun umumiy matn/media kiritish holati."""
    value = State(); broadcast = State()


class ChannelFlow(StatesGroup):
    """Majburiy obuna manbasini qo‘shish oqimi."""
    title = State(); target = State(); url = State()


# ───────── admin: foydalanuvchilar va sozlamalar ─────────
class UserSearch(StatesGroup):
    q = State(); reason = State(); days = State(); msg = State()


class AdFlow(StatesGroup):
    body = State(); button = State(); url = State(); placement = State()


class TextEdit(StatesGroup):
    value = State()


class BtnEdit(StatesGroup):
    value = State()


class RefEdit(StatesGroup):
    days = State()


class AdminAdd(StatesGroup):
    uid = State()


class PostFlow(StatesGroup):
    content = State(); code = State()


class GenreFlow(StatesGroup):
    name = State()


# ───────── admin: to‘lov va tariflar ─────────
class PaySys(StatesGroup):
    name = State(); number = State()


class TNew(StatesGroup):
    title = State(); days = State(); price = State(); kind = State()


class TEdit(StatesGroup):
    price = State(); days = State()


class Grant(StatesGroup):
    uid = State(); kind = State(); days = State()


class PremChat(StatesGroup):
    value = State()


# ───────── foydalanuvchi oqimi ─────────
class UserFlow(StatesGroup):
    code = State(); search = State(); receipt = State(); request = State()
