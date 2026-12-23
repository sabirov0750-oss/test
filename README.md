# Telegram Kino Bot

Python 3.11 · Aiogram 3 · PostgreSQL (asyncpg). Ishga tushirish: `python bot.py`.

## Konfiguratsiya (`.env` yoki hosting Variables)
`BOT_TOKEN`, `OWNER_ID`, `DATABASE_URL` (PostgreSQL), `TIMEZONE`, `LOG_LEVEL`.
WebApp katalog va Web Panel uchun: `WEBAPP_URL` (https manzil) va hosting bergan `PORT`.
Kino kanali: botda `/setchannel @kanal` (yopiq kanal: `/setchannel -100... https://t.me/+taklif`).

## Fayllar
- `bot.py` — kirish nuqtasi va web server
- `routers.py` — markaziy router: barcha bo‘lim routerlarini yagona tartibda yig‘adi
- `states.py` — markaziy FSM: barcha suhbat holatlari (StatesGroup)
- `db.py` — sxema (idempotent migratsiya) va so‘rovlar
- `user.py` — foydalanuvchi oqimi, to‘lov, ko‘rish
- `admin.py` — kinolar, variantlar, broadcast, majburiy obuna, cheklar
- `admin_pay.py` — to‘lov tizimlari va Premium/VIP tariflar (1–365 kun)
- `admin_extra.py` — foydalanuvchilar, reklama, matnlar, tugmalar, adminlar, postlar, referal
- `web.py` — WebApp katalog va Web Panel (kuzatuv)
- `scheduler.py` — muddat tugashi, eslatma, rejalashtirilgan postlar

## Imkoniyatlar
Kod/nom qidiruv (sahifalash bilan), serial qismlari, til/sifat variantlari (alohida pullik xarid),
free/premium/vip/pullik va admin bilan kelishiladigan “Aloqada” kontenti,
chek bilan to‘lov (tranzaksion tasdiq), admin ruxsatlari (granular), majburiy obuna (kanal, so‘rovli havola,
tashqi havola, bot), broadcast, kanalga post (hozir/rejalashtirilgan), reklama, matn va tugma nomlarini tahrirlash,
referal mukofoti, WebApp katalog (initData tekshiruvi bilan), Web Panel (sessiya tokeni bilan).

## Cheklovlar (halol holat)
- Tashqi havola va boshqa bot obunasi API orqali tasdiqlanmaydi (faqat tugma).
- Variantlar butun kino uchun (alohida qism uchun variant yo‘q).
- Web Panel faqat kuzatuv uchun; cheklarni tasdiqlash botda.
- Real Telegram token bilan end-to-end sinov hosting’da bajarilishi kerak.

## Hosting
Web server kerak bo‘lsa `Procfile` dagi `web:` jarayonidan foydalaning (PORT beriladi). Faqat polling kerak bo‘lsa `worker: python bot.py`.

## Python va kutubxonalar
`requirements.txt` aiogram 3.22+ va asyncpg 0.31+ ni talab qiladi: ular Python 3.14 uchun tayyor (wheel) paketlarga ega,
shuning uchun hostingda Rust/kompilyatorsiz o‘rnatiladi. Eski `aiogram==3.13.1` + `pydantic-core 2.23` Python 3.14 da o‘rnatilmaydi.
