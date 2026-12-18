"""Umumiy yordamchilar: filtrlar, ruxsatlar, formatlash."""
import html
from zoneinfo import ZoneInfo
from aiogram.filters import BaseFilter
import db, texts
from config import OWNER_ID, TIMEZONE


def e(x):
    return html.escape(str(x)) if x is not None else ""


def parse_int(text, lo, hi):
    try:
        v = int((text or "").replace(" ", "").replace(",", ""))
    except ValueError:
        return None
    return v if lo <= v <= hi else None


def fmt_dt(dt):
    if not dt:
        return "Faol emas"
    try:
        return dt.astimezone(ZoneInfo(TIMEZONE)).strftime("%d.%m.%Y %H:%M")
    except Exception:
        return dt.strftime("%d.%m.%Y %H:%M")


async def allowed(uid, perm):
    if uid == OWNER_ID:
        return True
    a = await db.get_admin(uid)
    return bool(a and perm in (a.get("permissions") or "").split(","))


class Perm(BaseFilter):
    def __init__(self, perm):
        self.perm = perm

    async def __call__(self, event):
        return bool(event.from_user) and await allowed(event.from_user.id, self.perm)


class IsAdmin(BaseFilter):
    async def __call__(self, event):
        return bool(event.from_user) and await db.is_admin(event.from_user.id)


class Btn(BaseFilter):
    """Foydalanuvchi menyusidagi (nomi o‘zgartirilishi mumkin) tugma."""
    def __init__(self, key):
        self.key = key

    async def __call__(self, event):
        t = (getattr(event, "text", None) or "").replace("\ufe0f", "")
        return bool(t) and t == (await texts.label(self.key)).replace("\ufe0f", "")
