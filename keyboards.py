"""Barcha menyular tugmalar orqali boshqariladi."""
from aiogram.types import InlineKeyboardMarkup,InlineKeyboardButton,ReplyKeyboardMarkup,KeyboardButton
def ik(rows): return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=t,callback_data=d) for t,d in row] for row in rows])
def main_menu():
    return ReplyKeyboardMarkup(keyboard=[[KeyboardButton(text="🔢 Kino kodi"),KeyboardButton(text="🔍 Kino qidirish")],[KeyboardButton(text="🆕 Yangi kinolar"),KeyboardButton(text="🔥 Top kinolar")],[KeyboardButton(text="⭐ Premium"),KeyboardButton(text="👤 Profil")],[KeyboardButton(text="ℹ️ Yordam")]],resize_keyboard=True)
def admin_menu():
    return ik([[("🎬 Kinolar","adm:movies"),("📢 Obuna kanallari","adm:channels")],[("💳 To‘lovlar","adm:payments"),("⭐ Tariflar","adm:tariffs")],[("👥 Foydalanuvchilar","adm:users"),("📊 Statistika","adm:stats")],[("📣 Xabar yuborish","adm:broadcast"),("⚙️ Sozlamalar","adm:settings")]])
def back(): return ik([[("🔙 Orqaga","back"),("🏠 Asosiy menyu","home")]])
def movie_admin(): return ik([[("➕ Kino qo‘shish","m:add"),("➕ Qism qo‘shish","m:part")],[("📋 Kinolar ro‘yxati","m:list"),("✏️ Tahrirlash","m:edit")],[("🗑 O‘chirish","m:delete")],[("🔙 Orqaga","adm:home"),("🏠 Asosiy menyu","home")]])
def skip(): return ik([[("⏭ O‘tkazib yuborish","skip")],[("❌ Bekor qilish","cancel")]])
def paid(): return ik([[("🆓 Bepul","paid:0"),("💎 Pullik","paid:1")],[("🔙 Orqaga","cancel")]])
def genre():
    names=["Jangari","Komediya","Drama","Qo‘rqinchli","Fantastika","Sarguzasht","Romantik","Multfilm","Triller","Tarixiy"]
    rows=[[ (x,"genre:"+x) for x in names[i:i+2]] for i in range(0,len(names),2)]
    rows += [[("⏭ O‘tkazib yuborish","skip")],[("✍️ Boshqa janr yozish","genre:custom")]]
    return ik(rows)
def pay_review(pid): return ik([[("✅ Tasdiqlash",f"pay:ok:{pid}"),("❌ Rad etish",f"pay:no:{pid}")]])
def join(channels):
    rows=[]
    for c in channels:
        rows.append([(c["title"][:60],c["url"])])
    rows.append([("✅ Obunani tekshirish","sub:check")])
    return ik(rows)
def movie_card(mid): return ik([[("▶️ Kinoni ko‘rish",f"watch:{mid}")],[("🔙 Orqaga","home"),("🏠 Asosiy menyu","home")]])
