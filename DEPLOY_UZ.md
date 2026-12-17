# Botni ishga tushirish — o‘zbekcha yo‘riqnoma

## 1. Railway loyihasini tayyorlash
1. Railway hisobingizga kiring va yangi project yarating.
2. **Deploy from GitHub Repo** orqali `sabirov0750-oss/test` reposini ulang.
3. Deploy qilinadigan branch sifatida `kinobot-final-fixes` ni tanlang. Hozircha `main` branchga o‘zgartirish kiritilmagan.
4. Project ichiga **PostgreSQL** service qo‘shing.

## 2. Environment Variables
Bot service → Variables bo‘limiga quyidagilarni kiriting:

- `BOT_TOKEN` — BotFather bergan token.
- `OWNER_ID` — Telegram raqamli user ID’ingiz.
- `DATABASE_URL` — Railway PostgreSQL service bergan connection URL.
- `TIMEZONE` — `Asia/Tashkent`.
- `LOG_LEVEL` — `INFO`.

Tokenni GitHub fayliga, README'ga yoki ommaviy chatga yozmang. Uni faqat Railway Variables ichiga kiriting.

## 3. Ishga tushirish
Repo ichidagi `Procfile` worker jarayonini `python bot.py` buyrug‘i bilan ishga tushiradi. Railway deploy tugagach, Deployments → Logs bo‘limida xatolar yo‘qligini tekshiring.

## 4. Telegram sozlamalari
1. Botga Telegram orqali `/start` yuboring.
2. `/admin` buyrug‘i bilan admin panelga kiring.
3. To‘lov tizimlari bo‘limida karta raqami va egasini kiriting.
4. Majburiy kanal/guruh qo‘shsangiz, botni o‘sha kanal/guruhga administrator qiling. A’zolikni tekshirish Telegram API orqali ishlashi uchun botda tegishli huquq bo‘lishi kerak.
5. Kino manba kanalidan post nusxalash uchun botni manba kanalga qo‘shing va postni botga forward qiling.
6. Avval test kino qo‘shib, kod orqali topish va ko‘rishni sinab ko‘ring.

## 5. Muhim
- Bot polling rejimida ishlaydi; Railway'da **Worker** sifatida ishlashi kerak.
- PostgreSQL ma’lumotlari doimiy saqlanadi. DATABASE_URL noto‘g‘ri bo‘lsa, bot ishga tushmaydi.
- Ushbu yo‘riqnoma deploy jarayonini tushuntiradi, ammo real Telegram tokeni va PostgreSQL bilan jonli sinov o‘rnini bosmaydi.
- WebApp katalogi, Web Panel, to‘liq reklama muharriri, til/sifat variantlari va referal mukofot hisobi hali alohida ishlab chiqilishi kerak.
