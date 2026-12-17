"""Telegram ReplyKeyboard menyulari — namuna skrinshotlaridagi tartib va ko‘rinish."""
from aiogram.types import ReplyKeyboardMarkup,KeyboardButton,InlineKeyboardMarkup,InlineKeyboardButton

def rk(rows,resize=True,one_time=False):
    return ReplyKeyboardMarkup(keyboard=[[KeyboardButton(text=x) for x in row] for row in rows],
        resize_keyboard=resize,one_time_keyboard=one_time,selective=False)

def ik(rows):
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=t,callback_data=d) for t,d in row] for row in rows])

def main_menu():
    return rk([
        ["🔢 Kino kodi","🔍 Kino qidirish"],
        ["🆕 Yangi kinolar","🔥 Top kinolar"],
        ["⭐ Premium","👤 Profil"],
        ["ℹ️ Yordam"]
    ])

def admin_menu():
    # Screenshot_1–4: ikki ustun, muhim bo‘limlar to‘liq qatorlarda.
    return rk([
        ["🎬 Kinolar","📊 Statistika"],
        ["📨 Xabar yuborish","📬 Kanalga post"],
        ["🔎 Foydalanuvchini topish"],
        ["🔐 Majburiy kanallar","📥 Zayavkalar"],
        ["💎 Premium/VIP sozlash"],
        ["💳 To‘lov tizimlari","📢 Botdagi reklama"],
        ["👋 Start xabari","📝 Bot matnlari"],
        ["🏷 Tugma nomlari","⌨️ Pastki menyu"],
        ["🗂 Kino katalogi (Web ilova)"],
        ["↗️ Ulashishga ruxsat"],
        ["🔗 Referal","👮 Adminlar"],
        ["✨ Qo‘shimcha funksiyalar"],
        ["🌐 Web Panel"],
        ["◀️ Orqaga","🔀 Eski/yangi panel"]
    ])

def movie_admin():
    return rk([
        ["➕ Kino / Serial / Drama yuklash"],
        ["✍️ Post yasash","📢 Kanal posti"],
        ["🔎 Topish / tahrirlash","➕ Qism qo‘shish"],
        ["📋 Kinolar ro‘yxati","🏷 Janrlar"],
        ["🎛 Ommaviy holat","🔔 Yangi kino xabari"],
        ["✉️ So‘ralgan kinolar"],
        ["⬅️ Admin panel","🗑 Kino o‘chirish"]
    ])

def upload_types():
    return rk([
        ["🎬 Kino","📺 Serial"],
        ["🎭 Drama","🍥 Anime"],
        ["❌ Bekor qilish"]
    ])

def upload_modes():
    return rk([
        ["📌 Bitta kino"],
        ["🎚 Bitta kodga variantlar"],
        ["📦 Ko‘p kino (alohida kodlar)"],
        ["⬅️ Orqaga"]
    ])

def channel_menu():
    return rk([
        ["➕ Kanal qo‘shish"],
        ["📋 Ro‘yxatni ko‘rish"],
        ["🗑 Kanalni o‘chirish"],
        ["🔀 Tartib"],
        ["🌐 Web katalogda obuna: Yoniq"],
        ["⚪ Obuna tugmasi ko‘rinishi"],
        ["⬅️ Orqaga"]
    ])

def subscription_types():
    return rk([
        ["📣 Ommaviy / Shaxsiy (Kanal · Guruh)"],
        ["🔐 Shaxsiy / So‘rovli havola"],
        ["🌐 Oddiy havola"],
        ["🤖 Telegram Bot"],
        ["⬅️ Orqaga"]
    ])

def premium_menu():
    return rk([
        ["💡 Holat o‘zgartirish"],
        ["👥 Premium foydalanuvchilar ro‘yxati"],
        ["📋 Premium tariflar"],
        ["➕ Premium berish / Muddatni boshqarish"],
        ["🔐 Premium kanal / guruh"],
        ["⏰ Tugash eslatmasi"],
        ["⬅️ Orqaga"]
    ])

def broadcast_types():
    return rk([["💬 Oddiy","📨 Forward"],["⬅️ Orqaga"]])

def back():
    return rk([["⬅️ Orqaga","🏠 Asosiy menyu"]])

def skip():
    return rk([["⏭ O‘tkazib yuborish"],["❌ Bekor qilish"]])

def genre():
    names=["Jangari","Komediya","Drama","Melodrama","Qo‘rqinchli","Fantastika","Sarguzasht","Detektiv","Tarixiy","Multfilm","Hind kino","Turk seriali","Koreys dramasi","Anime","TRILLER"]
    rows=[[f"🎭 {names[i]}",f"🎭 {names[i+1]}"] for i in range(0,len(names)-1,2)]
    if len(names)%2: rows.append([f"🎭 {names[-1]}"])
    rows += [["➕ Janr qo‘shish"],["⬅️ Orqaga"]]
    return rk(rows)

def paid():
    return rk([
        ["🆓 Bepul — hamma uchun"],
        ["💰 Alohida pullik — bir martalik"],
        ["⭐ Premium tarif bilan"],
        ["💎 VIP tarif bilan"],
        ["❌ Bekor qilish"]
    ])

def pay_review(pid):
    return ik([[("✅ Tasdiqlash",f"pay:ok:{pid}"),("❌ Rad etish",f"pay:no:{pid}")]])

def join(channels, show_check=True):
    rows=[]
    for c in channels:
        url=c.get("url") or ""
        if url.startswith(("https://","http://")):
            rows.append([InlineKeyboardButton(text=c["title"][:60],url=url)])
    if show_check:
        rows.append([InlineKeyboardButton(text="✅ Tekshirish",callback_data="sub:check")])
    return InlineKeyboardMarkup(inline_keyboard=rows)

def movie_card(mid, share=False):
    row=[("▶️ Ko‘rish",f"watch:{mid}")]
    if share:
        row.append(("🔗 Ulashish",f"share:{mid}"))
    return ik([row])

def user_back():
    return rk([["⬅️ Orqaga","🏠 Asosiy menyu"]])

def movie_saved(mid):
    return ik([[("➕ Shu kodga yana qism qo‘shish",f"part:add:{mid}")],[("✅ Yakunlash","part:done")]])



def advertisement(ad):
    text = ad.get("button_text")
    url = ad.get("button_url")
    if text and url and str(url).startswith(("https://", "http://")):
        return InlineKeyboardMarkup(inline_keyboard=[[
            InlineKeyboardButton(text=str(text)[:64], url=str(url))
        ]])
    return None
