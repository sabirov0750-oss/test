"""Majburiy obuna tekshiruvi"""
from aiogram import Bot
import db

async def check_subscription(bot: Bot, user_id: int) -> bool:
    channels = await db.get_channels("mandatory")
    for ch in channels:
        try:
            member = await bot.get_chat_member(ch["chat_id"], user_id)
            if member.status in ("left", "kicked"):
                return False
        except Exception:
            continue
    return True