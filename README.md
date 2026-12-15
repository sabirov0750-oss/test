# Kinolar Telegram Bot

Aiogram 3 asosidagi kino katalogi boti. Barcha menyular tugmalar orqali boshqariladi. Kino kodi va videodan tashqari nom, yil, opisaniya, janr va muqova ixtiyoriy kiritiladi — har bir bosqichda **O‘tkazib yuborish** tugmasi bor.

## Ishga tushirish
1. Python 3.10+ o‘rnating.
2. Repozitoriydan nusxa oling va terminalda loyiha papkasiga kiring.
3. `pip install -r requirements.txt`
4. `.env.example` faylidan `.env` yarating.
5. `BOT_TOKEN` va `OWNER_ID` qiymatlarini kiriting.
6. `python bot.py`

## Railway / Render
Worker service sifatida ishga tushiring. SQLite fayl doimiy diskda saqlanishi kerak; vaqtinchalik fayl tizimida ma'lumot yo'qolishi mumkin. Ushbu versiyada PostgreSQL adapteri hali ulanmagan — Railway'da PostgreSQL ishlatish uchun keyingi migratsiya zarur.

## Kino qo‘shish
Admin `/admin` yuboradi → Kinolar → Kino qo‘shish. Kod va video majburiy; nom, yil, opisaniya, janr va muqova ixtiyoriy. Video serverga yuklab olinmaydi, faqat Telegram `file_id` saqlanadi. Bir kodga qo‘shimcha qismlar biriktirish mumkin.

## Muhim
- Token va admin ID'larni GitHub'ga joylamang.
- Bot faqat o'zingiz tarqatish huquqiga ega bo'lgan kontent bilan ishlatilishi kerak.
- FSM hozircha xotirada saqlanadi; restart vaqtida tugallanmagan kiritish jarayoni qayta boshlanishi mumkin.
- Ushbu commit ishlaydigan asosiy bot oqimini beradi, lekin TZdagi barcha bandlar (PostgreSQL, doimiy FSM, backup/restore, kengaytirilgan ruxsatlar, 4 tur obuna, to‘liq tahrirlash, rejalashtirilgan broadcast va Web Panel) hali yakuniy testdan o‘tmagan.
