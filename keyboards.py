"""Foydalanuvchi va admin menyulari."""
from aiogram.types import InlineKeyboardMarkup,InlineKeyboardButton,ReplyKeyboardMarkup,KeyboardButton

def ik(rows):
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=t,callback_data=d) for t,d in row] for row in rows])
def main_menu():
    return ReplyKeyboardMarkup(keyboard=[[KeyboardButton(text="🔢 Kino kodi"),KeyboardButton(text="🔍 Kino qidirish")],[KeyboardButton(text="🆕 Yangi kinolar"),KeyboardButton(text="🔥 Top kinolar")],[KeyboardButton(text="⭐ Premium"),KeyboardButton(text="👤 Profil")],[KeyboardButton(text="ℹ️ Yordam")]],resize_keyboard=True)
def admin_menu():
    return ik([[("🎬 Kinolar","adm:movies"),("📢 Majburiy obuna","adm:channels")],[("💳 To‘lovlar","adm:payments"),("⭐ Tariflar","adm:tariffs")],[("👥 Foydalanuvchilar","adm:users"),("📊 Statistika","adm:stats")],[("📣 Xabar yuborish","adm:broadcast"),("⚙️ Sozlamalar","adm:settings")]])
def back(): return ik([[("🔙 Orqaga","user:back"),("🏠 Asosiy menyu","home")]])
def skip(): return ik([[("⏭ O‘tkazib yuborish","skip")],[("❌ Bekor qilish","cancel")]])
def genre():
    names=["Jangari","Komediya","Drama","Qo‘rqinchli","Fantastika","Sarguzasht","Romantik","Multfilm","Triller","Tarixiy"]
    rows=[[(n,"genre:"+n) for n in names[i:i+2]] for i in range(0,len(names),2)]
    rows += [[("⏭ O‘tkazib yuborish","genre:skip")],[("✍️ Boshqa janr yozish","genre:custom")],[("❌ Bekor qilish","cancel")]]
    return ik(rows)
def paid(): return ik([[("🆓 Bepul","paid:free"),("💎 Premium","paid:premium")],[("⭐ VIP","paid:vip")],[("❌ Bekor qilish","cancel")]])
def pay_review(pid): return ik([[("✅ Tasdiqlash",f"pay:ok:{pid}"),("❌ Rad etish",f"pay:no:{pid}")]])
def join(channels):
    rows=[]
    for c in channels:
        url=c.get("url") or ""
        if url.startswith(("https://","http://")):
            rows.append([InlineKeyboardButton(text=c["title"][:60],url=url)])
    rows.append([InlineKeyboardButton(text="✅ Obunani tekshirish",callback_data="sub:check")])
    return InlineKeyboardMarkup(inline_keyboard=rows)
def movie_card(mid): return ik([[("▶️ Kinoni ko‘rish",f"watch:{mid}")],[("🏠 Asosiy menyu","home")]])
def movie_admin():
    return ik([[("➕ Kino qo‘shish","m:add"),("➕ Qism qo‘shish","m:part")],[("📋 Kinolar ro‘yxati","m:list"),("✏️ Tahrirlash","m:edit")],[("🗑 O‘chirish","m:delete")],[("🔙 Orqaga","adm:home"),("🏠 Asosiy menyu","home")]])
