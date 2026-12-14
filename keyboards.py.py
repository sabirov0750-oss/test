"""Inline va Reply klaviaturalar"""
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, ReplyKeyboardMarkup, KeyboardButton

def main_menu():
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="🔍 Qidiruv"), KeyboardButton(text="🆕 Yangi kinolar")],
            [KeyboardButton(text="⭐ Top kinolar"), KeyboardButton(text="👤 Profil")],
            [KeyboardButton(text="ℹ️ Yordam")],
        ],
        resize_keyboard=True
    )

def admin_menu():
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="🎬 Kinolar"), KeyboardButton(text="📊 Statistika")],
            [KeyboardButton(text="💳 To'lovlar"), KeyboardButton(text="👥 Foydalanuvchilar")],
            [KeyboardButton(text="📢 Xabar yuborish"), KeyboardButton(text="⚙️ Sozlamalar")],
            [KeyboardButton(text="⬅️ Chiqish")],
        ],
        resize_keyboard=True
    )

def movie_kb(mid, is_paid, price):
    text = f"▶️ Ko'rish ({price} so'm)" if is_paid else "▶️ Ko'rish"
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=text, callback_data=f"watch:{mid}")]
    ])

def pay_kb(pid):
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="✅ Tasdiqlash", callback_data=f"pay_ok:{pid}"),
        InlineKeyboardButton(text="❌ Rad etish", callback_data=f"pay_no:{pid}"),
    ]])

def cancel_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="❌ Bekor qilish", callback_data="cancel")]
    ])

def movies_admin_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="➕ Kino qo'shish", callback_data="m_add")],
        [InlineKeyboardButton(text="🗑 Kino o'chirish", callback_data="m_del")],
        [InlineKeyboardButton(text="📃 Kinolar ro'yxati", callback_data="m_list")],
    ])

def paid_kb():
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="🆓 Bepul", callback_data="paid:0"),
        InlineKeyboardButton(text="💰 Pullik", callback_data="paid:1"),
    ]])